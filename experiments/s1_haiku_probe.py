"""系统一分类环节换成 Haiku 来做会怎样——同一批赛前样本上的对照（2026-12-03，Jun 问）。

问题：结构对准表的四个研究字段（标签 / 洞位 / 价态 / 锚方完整度）与系统一的五类形态概率，
现在分别由深研分析员（Opus）与市场隐含零模型给出；本地决策模型只在影子位。Jun 问「这些环节
用 Haiku 来跑，结果大概怎样、谁更好」。

做法：Haiku 不联网、不带工具，只读深研已经写下的赛前文字段（summary / home_state / away_state /
style_matchup / tactical_scenarios 等）加一行市场价；分析员自己的分类字段（anchor_integrity、
hole_location、underdog_path、verdict、rubric 答案）不给它看。它输出五类形态的概率和四个结构字段。
这是复读已经写下的赛前证据，不是给过去的比赛补做深研。

样本：`.nutmeg-data/models/s1-t0-r4-en-2026-12/work/samples-2026-12-01.jsonl` 里有折外预测的
深研场（922 场，≤2026-11-27 的训练段；12 月测试月一场不碰）。另加 26176 的 14 场作演示（不进读数）。

读法（跑之前写定）：
  主读数＝五类合并「合成（市场隐含 + Haiku）− 市场隐含再校准」的对数损失差，
  按比赛日整簇的 95% 区间，
  算法与 `s1_round4.evaluate` 相同（本地模型在同一批场上是 +0.0006 [−0.0003, +0.0017]）。
  区间整体 < 0 → Haiku 在这一环有增量；整体 > 0 → 更差；跨 0 → 看不出差别。
  副读数：① Haiku 对本地模型的成对差（`compare`）；② 四个结构字段上 Haiku 对分析员的一致率与 kappa；
  ③ Haiku 自己两次跑的一致率（重测 150 场）；④ 按标签分组的「热门开出 − 市场热门概率」，分析员的
  标签与 Haiku 的标签各算一遍。副读数只描述，不单独下「谁更好」的结论。

用法：
  uv run python experiments/s1_haiku_probe.py run --tag run1            # 922 场
  uv run python experiments/s1_haiku_probe.py run --tag run2 --limit 150 # 重测
  uv run python experiments/s1_haiku_probe.py issue --issue 26176
  uv run python experiments/s1_haiku_probe.py eval
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
sys.path.insert(0, str(_HERE))

WORK = Path(".nutmeg-data/models/s1-t0-r4-en-2026-12/work")
SAMPLES = WORK / "samples-2026-12-01.jsonl"
OUT = Path(".nutmeg-data/models/s1-haiku-probe")
STAR = ("upset", "stalemate", "cagey", "shootout", "rout")
TEXT_KEYS = ("summary", "home_state", "away_state", "style_matchup", "tactical_scenarios",
             "home_context", "away_context", "congestion")
SEED = 20261203
LABELS = ("none", "weak", "real", "strong")
RELS = ("fav", "dog", "both", "none")
INTEGRITY = ("pass", "fail", "symmetric_damage")

PROMPT = """你是足球赛前分类员。只根据用户给你的赛前材料作答：不搜索、不调用工具、不使用任何赛后信息。
只输出一个 JSON 对象，不要解释，不要代码块标记。

一、五类形态的概率（0 到 1 之间的小数，各自独立，不要求相加为 1）：
- upset：热门（市场概率最高的一方）没有赢
- stalemate：平局且总进球不超过 2（0:0、1:1）
- cagey：全场总进球不超过 1
- shootout：双方都进球且总进球不少于 4
- rout：一方净胜 3 球或以上

二、四个结构字段：
- label：弱势方（市场非热门的一队）取胜或取分路径的强度，只写 none / weak / real / strong。
  weak＝看不到可点名的招；real＝有点名的人与招；strong＝路径能直接赢球。
- hole_rel：结构上的洞（防守中轴、破门手段、门将的缺口）在谁身上，只写 fav / dog / both / none
  （fav＝热门方，dog＝弱势方）。
- priced_in：这个洞是否已经反映在市场价格里，只写 true 或 false；没有洞写 true。
- anchor_integrity：热门方自身的结构完整度，只写 pass / fail / symmetric_damage
  （symmetric_damage＝两边都有同等程度的缺口）。

输出格式：
{"upset":0.00,"stalemate":0.00,"cagey":0.00,"shootout":0.00,"rout":0.00,
 "label":"real","hole_rel":"fav","priced_in":true,"anchor_integrity":"pass"}"""  # noqa: E501


def stdin_of(row: dict) -> str:
    block = row["input"].get("research") or {}
    parts = [f"比赛：{row.get('league')} {row.get('home')} vs {row.get('away')}（主队在前）",
             row["input"]["market_line"], "", "赛前材料："]
    for key in TEXT_KEYS:
        value = block.get(key)
        if value in (None, "", [], {}):
            continue
        text = "；".join(map(str, value)) if isinstance(value, list) else str(value)
        parts.append(f"[{key}] {text}")
    return "\n".join(parts)


def parse(text: str) -> dict:
    start = text.find("{")
    if start < 0:
        raise ValueError("没有 JSON")
    doc, _ = json.JSONDecoder().raw_decode(text, start)
    out = {}
    for t in STAR:
        p = float(doc[t])
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"{t} 越界")
        out[t] = p
    out["label"] = doc.get("label") if doc.get("label") in LABELS else None
    out["hole_rel"] = doc.get("hole_rel") if doc.get("hole_rel") in RELS else None
    out["priced_in"] = doc.get("priced_in") if isinstance(doc.get("priced_in"), bool) else None
    out["anchor_integrity"] = (doc.get("anchor_integrity")
                               if doc.get("anchor_integrity") in INTEGRITY else None)
    return out


def call(row: dict, model: str | None = None, effort: str | None = None) -> dict:
    """默认＝读者 B 的模型（haiku）。给了 `model` 就走带遥测的调用，记下实际模型与花费。"""
    from nutmeg.decision.claude_models import reader_model, run_claude, run_claude_json

    last, meta = "", {}
    for _ in range(2):
        if model:
            extra = ("--effort", effort) if effort else ()
            code, text, meta = run_claude_json(PROMPT, stdin_of(row), model=model, timeout=600,
                                               extra_argv=extra)
        else:
            code, text = run_claude(PROMPT, stdin_of(row), model=reader_model(), timeout=180)
        last = (text or "")[-200:]
        if code == 0:
            try:
                out = {"id": row["id"], "ok": True, **parse(text)}
                if meta:
                    out["meta"] = {k: meta.get(k) for k in ("model", "cost_usd", "duration_s",
                                                            "output_tokens")}
                return out
            except (ValueError, KeyError, TypeError) as exc:
                last = f"{exc}: {last}"
    return {"id": row["id"], "ok": False, "detail": last}


def own_rows() -> list[dict]:
    rows = [json.loads(line) for line in SAMPLES.open(encoding="utf-8")]
    ids: set[str] = set()
    for path in sorted(WORK.glob("oof-fold*.json")):
        ids |= set(json.loads(path.read_text(encoding="utf-8"))["preds"])
    return [r for r in rows if r["source"] == "own" and r["id"] in ids]


def run_rows(rows: list[dict], path: Path, workers: int, model: str | None = None,
             effort: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if path.exists():
        done = {json.loads(line)["id"] for line in path.open(encoding="utf-8")
                if json.loads(line).get("ok")}
    todo = [r for r in rows if r["id"] not in done]
    print(f"{path.name}: 已有 {len(done)}，待跑 {len(todo)}", flush=True)
    t0, n, bad = time.time(), 0, 0
    from functools import partial

    fn = partial(call, model=model, effort=effort)
    with path.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(workers) as pool:
        for res in pool.map(fn, todo):
            n += 1
            bad += 0 if res["ok"] else 1
            fh.write(json.dumps(res, ensure_ascii=False) + "\n")
            fh.flush()
            if n % 50 == 0:
                print(f"  {n}/{len(todo)} 失败 {bad} 用时 {time.time() - t0:.0f}s", flush=True)
    print(f"完成 {n}，失败 {bad}，用时 {time.time() - t0:.0f}s", flush=True)


def cmd_run(args) -> None:
    rows = own_rows()
    if args.limit:
        random.Random(SEED).shuffle(rows)
        rows = rows[:args.limit]
    run_rows(rows, OUT / f"{args.tag}.jsonl", args.workers, args.model, args.effort)


def issue_rows(issue: str) -> list[dict]:
    from nutmeg.decision.s1_model import market_line, text_block

    zdir, day_dir = Path(".nutmeg-data/zucai"), None
    legs = json.loads((zdir / f"{issue}-legs-base.json").read_text(encoding="utf-8"))["legs"]
    from nutmeg.decision.zucai_identity import load_channel_map

    by_no = {int(no): mid for mid, no in load_channel_map(zdir, issue).items()}
    rows = []
    for key, leg in sorted(legs.items(), key=lambda kv: int(kv[0])):
        no = int(key)
        home, _, away = str(leg.get("name", "")).split("·")[0].partition("-")
        path = zdir / f"{issue}-research-m{no}.json"
        if not path.exists():
            mid = by_no.get(no)
            for cand in sorted(Path(".nutmeg-data/jczq/daily").glob("2026-12-0[1-4]/reads.json")):
                for read in json.loads(cand.read_text(encoding="utf-8")):
                    if read.get("match_id") == mid and read.get("code"):
                        day_dir = cand.parent
                        path = day_dir / f"research-{read['code']}.json"
        research = json.loads(path.read_text(encoding="utf-8"))
        given = research["price_given"]
        fair = {"3": given["home"], "1": given["draw"], "0": given["away"]}
        rows.append({"id": f"z{issue}-{no:02d}", "league": research.get("name") or "",
                     "home": home, "away": away, "src": str(path),
                     "input": {"market": {"fair": fair}, "market_line": market_line(fair),
                               "research": text_block(research)}})
    return rows


def cmd_issue(args) -> None:
    rows = issue_rows(args.issue)
    (OUT).mkdir(parents=True, exist_ok=True)
    (OUT / f"issue-{args.issue}-rows.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    run_rows(rows, OUT / f"issue-{args.issue}.jsonl", args.workers)


def _load(tag: str) -> dict:
    path = OUT / f"{tag}.jsonl"
    out = {}
    if path.exists():
        for line in path.open(encoding="utf-8"):
            doc = json.loads(line)
            if doc.get("ok"):
                out[doc["id"]] = doc
    return out


def _kappa(a: list, b: list) -> tuple[int, float, float]:
    pairs = [(x, y) for x, y in zip(a, b, strict=True) if x is not None and y is not None]
    n = len(pairs)
    if not n:
        return 0, float("nan"), float("nan")
    agree = sum(x == y for x, y in pairs) / n
    cats = {x for p in pairs for x in p}
    pe = sum((sum(x == c for x, _ in pairs) / n) * (sum(y == c for _, y in pairs) / n)
             for c in cats)
    return n, agree, (agree - pe) / (1 - pe) if pe < 1 else float("nan")


def cmd_eval(args) -> None:
    import numpy as np
    import s1_round1 as r1
    import s1_round4 as r4

    rows = own_rows()
    by_id = {r["id"]: r for r in rows}
    run1, run2 = _load("run1"), _load("run2")
    print(f"样本 {len(rows)}｜run1 成功 {len(run1)}｜run2 成功 {len(run2)}")
    base = r4.baselines28(rows, WORK / "baselines-cache-2026-12-01.json")
    haiku = {i: {k: {t: min(max(d[t], 1e-4), 1 - 1e-4) for t in STAR}
                 for k in ("full", "first", "mask")}
             for i, d in run1.items()}
    local = {i: p for i, p in r4._oof(WORK).items() if i in haiku}
    keep = [r for r in rows if r["id"] in haiku]

    def star_only(preds):          # evaluate_type 只在五类上跑：Haiku 只答了这五类
        out, diffs, days = {}, [], []
        for t in STAR:
            item = r4.evaluate_type(keep, base, preds, t)
            if not item:
                continue
            out[t] = item
            diffs.extend(item["_diff"])
            days.extend(item["_days"])
        return out, r1.cluster_ci(np.array(diffs), days), len(diffs)

    report = {"n": len(keep)}
    for name, preds in (("haiku", haiku), ("local", local)):
        per, pooled, n_rows = star_only(preds)
        report[name] = {"pooled_final_vs_ref": pooled, "n_rows": n_rows,
                        "per_type": {t: {"n": v["n"], "rate": v["rate"],
                                         "final_vs_ref": v["final_vs_ref"],
                                         "alone_vs_ref": v["mask_vs_ref"], "coef": v["coef"]}
                                     for t, v in per.items()}}
        print(f"\n[{name}] 五类合并 合成 − 市场再校准："
              f"{pooled[0]:+.4f} [{pooled[1]:+.4f}, {pooled[2]:+.4f}]"
              f"（{n_rows} 个场×类）")
        for t, v in per.items():
            a, b = v["final_vs_ref"], v["mask_vs_ref"]
            print(f"  {t:10s} n={v['n']:4d} 出现率 {v['rate']:.3f}"
                  f"｜合成−市场 {a[0]:+.4f} [{a[1]:+.4f},{a[2]:+.4f}]"
                  f"｜单独−市场 {b[0]:+.4f} [{b[1]:+.4f},{b[2]:+.4f}]"
                  f"｜系数 c={v['coef']['c']:+.3f}")
    # 成对：Haiku − 本地模型
    diffs, days = [], []
    for t in STAR:
        a, b = r4.evaluate_type(keep, base, local, t), r4.evaluate_type(keep, base, haiku, t)
        if a and b:
            diffs.extend((np.array(b["_diff"]) - np.array(a["_diff"])).tolist())
            days.extend(a["_days"])
    pair = r1.cluster_ci(np.array(diffs), days)
    report["haiku_minus_local"] = pair
    print(f"\n成对 Haiku − 本地模型（负＝Haiku 更好）："
          f"{pair[0]:+.4f} [{pair[1]:+.4f}, {pair[2]:+.4f}]")

    # 结构字段：对分析员、对自己
    table = {}
    for line in Path("experiments/decision-samples-v1.jsonl").open(encoding="utf-8"):
        doc = json.loads(line)
        for k in (doc.get("match_id"), doc.get("key"),
                  f"{doc.get('date')}|{doc.get('jczq_code')}" if doc.get("jczq_code") else None):
            if k:
                table.setdefault(k, doc)
    ana = {}
    for i in haiku:
        block = by_id[i]["input"].get("research") or {}
        doc = table.get(i.split("|", 1)[1]) or {}
        hole = ((doc.get("research") or {}).get("hole") or {})
        priced = hole.get("priced_in")
        ana[i] = {"label": (block.get("underdog_path") or {}).get("strength"),
                  "hole_rel": hole.get("rel"),
                  "priced_in": priced if isinstance(priced, bool) else None,
                  "anchor_integrity": block.get("anchor_integrity")
                  if block.get("anchor_integrity") in INTEGRITY else None,
                  "doc": doc}
    print("\n结构字段：Haiku 对分析员｜Haiku 两次跑")
    report["fields"] = {}
    for f in ("label", "hole_rel", "priced_in", "anchor_integrity"):
        ids = sorted(haiku)
        n1, ag1, k1 = _kappa([run1[i][f] for i in ids], [ana[i][f] for i in ids])
        ids2 = sorted(set(run1) & set(run2))
        n2, ag2, k2 = _kappa([run1[i][f] for i in ids2], [run2[i][f] for i in ids2])
        dist_h, dist_a = {}, {}
        for i in ids:
            dist_h[str(run1[i][f])] = dist_h.get(str(run1[i][f]), 0) + 1
            dist_a[str(ana[i][f])] = dist_a.get(str(ana[i][f]), 0) + 1
        report["fields"][f] = {"vs_analyst": [n1, ag1, k1], "retest": [n2, ag2, k2],
                               "dist_haiku": dist_h, "dist_analyst": dist_a}
        print(f"  {f:17s} 对分析员 n={n1} 一致 {ag1:.0%} kappa {k1:+.2f}"
              f"｜重测 n={n2} 一致 {ag2:.0%} kappa {k2:+.2f}")
        print(f"      分析员分布 {dist_a}\n      Haiku 分布 {dist_h}")
    # 五类概率的重测稳定性
    ids2 = sorted(set(run1) & set(run2))
    if ids2:
        for t in STAR:
            a = np.array([run1[i][t] for i in ids2])
            b = np.array([run2[i][t] for i in ids2])
            print(f"  重测 {t:10s} 相关 {np.corrcoef(a, b)[0, 1]:+.2f}"
                  f"｜平均绝对差 {np.abs(a - b).mean():.3f}")
    # 标签分组：热门开出 − 市场热门概率
    print("\n按标签分组的「热门开出 − 市场热门概率」（pp；分析员标签｜Haiku 标签）")
    report["label_groups"] = {}
    for who, pick in (("analyst", lambda i: ana[i]["label"]),
                      ("haiku", lambda i: run1[i]["label"])):
        groups: dict = {}
        for i in haiku:
            row = by_id[i]
            fair = row["input"]["market"]["fair"]
            fav = max(fair, key=fair.get)
            ft = row["post"]["ft"]
            actual = "3" if ft[0] > ft[1] else ("1" if ft[0] == ft[1] else "0")
            groups.setdefault(pick(i), []).append((float(actual == fav) - fair[fav], row["day"]))
        report["label_groups"][who] = {}
        for g, items in sorted(groups.items(), key=lambda kv: str(kv[0])):
            ci = r1.cluster_ci([d for d, _ in items], [day for _, day in items])
            report["label_groups"][who][str(g)] = [len(items), *ci]
            print(f"  {who:8s} {str(g):7s} n={len(items):4d} "
                  f"{100 * ci[0]:+.1f} [{100 * ci[1]:+.1f}, {100 * ci[2]:+.1f}]")
        if "real" in groups and "weak" in groups:
            a = np.array([d for d, _ in groups["real"]])
            b = np.array([d for d, _ in groups["weak"]])
            print(f"  {who:8s} real − weak = {100 * (a.mean() - b.mean()):+.1f}pp")
    (OUT / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n报告 → {OUT / 'report.json'}")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("--tag", required=True)
    run.add_argument("--limit", type=int, default=0)
    run.add_argument("--workers", type=int, default=6)
    run.add_argument("--model", default=None, help="缺省＝读者 B 的模型；例 claude-fable-5-2")
    run.add_argument("--effort", default=None, help="例 high；只在给了 --model 时生效")
    run.set_defaults(fn=cmd_run)
    issue = sub.add_parser("issue")
    issue.add_argument("--issue", required=True)
    issue.add_argument("--workers", type=int, default=6)
    issue.set_defaults(fn=cmd_issue)
    ev = sub.add_parser("eval")
    ev.set_defaults(fn=cmd_eval)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
