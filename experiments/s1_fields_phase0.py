"""结构字段重写·第 0 阶段
（设计稿：docs/superpowers/specs/2026-12-03-structure-fields-redefinition-design.md）。

离线、不碰现役：从 ≤2026-11-30 的深研场里按分析员现行洞位四类各抽 25 场（固定种子），两个读者
（Haiku、Fable 5.2 high）各自只读已有的研究文字，按新表填事实；洞位、完整度、价态、弱方标签由
本文件里写死的规则算。不联网，不补做深研。

读数（事前写定）：每格 / 每题两读一致率、kappa、AC1；规则字段在两个读者之间的一致率；
「未知」占比。过线＝kappa ≥0.67（出现率很偏的题看 AC1 ≥0.80）。

用法：
  uv run python experiments/s1_fields_phase0.py run --reader haiku
  uv run python experiments/s1_fields_phase0.py run --reader fable
  uv run python experiments/s1_fields_phase0.py eval
"""
from __future__ import annotations

import argparse
import gzip
import json
import random
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

TABLE = Path(".nutmeg-data/models/s1-samples/s1-unified-2026-12-03.jsonl.gz")
SAMPLES = Path("experiments/decision-samples-v1.jsonl")
DATA = Path(".nutmeg-data")
OUT = Path(".nutmeg-data/models/s1-fields-phase0")
SEED, PER_CLASS = 20261203, 25
POS = ("gk", "cb", "dm", "pm", "st")
UNIT = {"gk": "goalkeeper", "cb": "defense", "dm": "spine", "pm": "creation", "st": "attack"}
STATUS = ("out_confirmed", "out_likely", "doubt", "available", "unknown")
ROUTES = ("counter", "set_piece", "high_press", "individual", "low_block", "none")
EVENTS = ("coach_change", "turmoil", "venue", "playing_hurt")
YNU = ("yes", "no", "unknown")
READERS = {"haiku": (None, None), "fable": ("claude-fable-5-2", "high")}

PROMPT = """你是足球赛前事实编码员。只根据用户给的赛前材料填表：不搜索、不调用工具、不推测材料里没有写的事。
材料里没有写到的一律填 unknown；unknown 不等于「否」。只输出一个 JSON 对象，不要解释，不要代码块标记。

一、缺阵事实表。主队（home）、客队（away）各五个位置组：
gk 门将｜cb 中卫｜dm 后腰｜pm 组织核心（前腰、组织型中场）｜st 主力射手（中锋、头号得分手）。
每格只看**首发级**球员（材料写明是主力、首发、核心，或写了本季首发场次过半）。status 只写：
- out_confirmed：材料写明官方或主帅确认不出战（伤缺、停赛、未进名单）
- out_likely：材料写多家媒体报道缺阵或「预计缺阵」，但没有确认
- doubt：材料写存疑、赛前检查、出战成疑
- available：材料写明这个位置的主力可以出场，或写明该队这个位置没有缺阵
- unknown：材料没有提到
players 写涉及的球员名（没有就空数组）。first_public 写这条缺阵消息最早公开的日期 YYYY-MM-DD；
材料里没有日期就写 unknown。

二、弱势方（市场概率较低的一队）的路径：
- routes：从 counter（反击）、set_piece（定位球）、high_press（高位逼抢）、individual（个人能力）、
  low_block（低位拖平）里选材料点到的；一条都没点到写 ["none"]
- route_goals：材料写到的、这些方式本季打进的球数（整数）；没写写 unknown
- scored_last5：材料写到的、弱势方近 5 场里进过球的场数（0–5）；没写写 unknown
- points_vs_better_last5：材料写到的、弱势方近 5 场里对强队或排名更高的球队拿到分的场数；没写写 unknown

三、其他事件，主队、客队各答 yes / no / unknown：
- coach_change：近 14 天内更换主帅
- turmoil：有欠薪、罢训或更衣室冲突的报道
- venue：本场易地或空场
- playing_hurt：有首发级球员确认带伤出战

四、motivation_low：热门方本场动机不足（已提前晋级、已保级、排名无关的末轮等），yes / no / unknown。

输出格式：
{"absences":{"home":{"gk":{"status":"available","players":[],"first_public":"unknown"},"cb":{...},"dm":{...},"pm":{...},"st":{...}},
             "away":{"gk":{...},"cb":{...},"dm":{...},"pm":{...},"st":{...}}},
 "dog_path":{"routes":["counter"],"route_goals":"unknown","scored_last5":"unknown","points_vs_better_last5":"unknown"},
 "events":{"home":{"coach_change":"no","turmoil":"unknown","venue":"no","playing_hurt":"unknown"},
           "away":{"coach_change":"no","turmoil":"unknown","venue":"no","playing_hurt":"unknown"}},
 "motivation_low":"unknown"}"""  # noqa: E501


# ---------- 抽样与材料 ----------

def research_path(doc: dict) -> Path | None:
    src = (doc.get("research") or {}).get("src")
    cands = []
    if src:
        cands += [DATA / src, DATA / "jczq" / "daily" / str(doc.get("date")) / Path(src).name]
    if doc.get("jczq_code"):
        cands.append(DATA / "jczq" / "daily" / str(doc.get("date"))
                     / f"research-{doc['jczq_code']}.json")
    return next((p for p in cands if p.exists()), None)


def evidence(row: dict, research: dict) -> str:
    sb = research.get("strength_balance") or {}
    parts = ["比赛："
             f"{research.get('name') or (str(row.get('home')) + ' vs ' + str(row.get('away')))}"
             "（主队在前）",
             row["input"]["market_line"],
             f"研究写成时间：{research.get('captured_at')}", "", "赛前材料："]

    def add(tag, value):
        if value in (None, "", [], {}):
            return
        text = "；".join(map(str, value)) if isinstance(value, list) else (
            json.dumps(value, ensure_ascii=False) if isinstance(value, dict) else str(value))
        parts.append(f"[{tag}] {text}")

    add("summary", research.get("summary"))
    for key in ("home_state", "away_state", "style_matchup", "tactical_scenarios"):
        add(key, sb.get(key))
    for ev in sb.get("events") or []:
        if isinstance(ev, dict):          # 只留事件原文与来源；分析员给的分级、是否已定价不给读者看
            add("event", f"{ev.get('side')}｜{ev.get('event')}｜来源 {ev.get('source')}")
    add("underdog_routes", (sb.get("underdog_path") or {}).get("routes"))
    add("schedule", research.get("schedule"))
    add("hole_detail", (research.get("hole_location") or {}).get("detail"))
    add("anchor_detail", research.get("anchor_integrity_detail"))
    return "\n".join(parts)


def sample() -> list[dict]:
    table = {}
    for line in SAMPLES.open(encoding="utf-8"):
        doc = json.loads(line)
        for key in (doc.get("match_id"), doc.get("key"),
                    f"{doc.get('date')}|{doc.get('jczq_code')}" if doc.get("jczq_code") else None):
            if key:
                table.setdefault(key, doc)
    pools: dict = {}
    with gzip.open(TABLE, "rt", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["source"] != "own":
                continue
            doc = table.get(row["id"].split("|", 1)[1]) or {}
            path = research_path(doc)
            rel = ((row.get("judgments") or {}).get("analyst") or {}).get("hole_rel")
            if path and rel in ("fav", "dog", "both", "none"):
                row["_research"] = str(path)
                pools.setdefault(rel, []).append(row)
    rng = random.Random(SEED)
    out = []
    for rel in ("fav", "dog", "both", "none"):
        rows = sorted(pools[rel], key=lambda r: r["id"])
        rng.shuffle(rows)
        out.extend(rows[:PER_CLASS])
    return out


# ---------- 读者 ----------

def _one(value, allowed, default="unknown"):
    return value if value in allowed else default


def parse(text: str) -> dict:
    start = text.find("{")
    if start < 0:
        raise ValueError("没有 JSON")
    doc, _ = json.JSONDecoder().raw_decode(text, start)
    out = {"absences": {}, "events": {}}
    for side in ("home", "away"):
        cells = ((doc.get("absences") or {}).get(side)) or {}
        out["absences"][side] = {}
        for pos in POS:
            cell = cells.get(pos) or {}
            out["absences"][side][pos] = {
                "status": _one(cell.get("status"), STATUS),
                "players": [str(p) for p in (cell.get("players") or [])][:6],
                "first_public": str(cell.get("first_public") or "unknown")}
        ev = ((doc.get("events") or {}).get(side)) or {}
        out["events"][side] = {k: _one(ev.get(k), YNU) for k in EVENTS}
    path = doc.get("dog_path") or {}
    routes = [r for r in (path.get("routes") or []) if r in ROUTES] or ["none"]
    num = lambda v: int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None  # noqa: E731
    out["dog_path"] = {"routes": sorted(set(routes)), "route_goals": num(path.get("route_goals")),
                       "scored_last5": num(path.get("scored_last5")),
                       "points_vs_better_last5": num(path.get("points_vs_better_last5"))}
    out["motivation_low"] = _one(doc.get("motivation_low"), YNU)
    return out


def call(item: tuple[dict, str], model: str | None, effort: str | None) -> dict:
    from nutmeg.decision.claude_models import reader_model, run_claude, run_claude_json

    row, stdin = item
    last = ""
    for _ in range(2):
        if model:
            code, text, _meta = run_claude_json(PROMPT, stdin, model=model, timeout=600,
                                                extra_argv=("--effort", effort) if effort else ())
        else:
            code, text = run_claude(PROMPT, stdin, model=reader_model(), timeout=240)
        last = (text or "")[-200:]
        if code == 0:
            try:
                return {"id": row["id"], "ok": True, "read": parse(text)}
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                last = f"{exc}: {last}"
    return {"id": row["id"], "ok": False, "detail": last}


def cmd_run(args) -> None:
    from functools import partial

    model, effort = READERS[args.reader]
    rows = sample()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{args.reader}.jsonl"
    done = set()
    if path.exists():
        done = {json.loads(line)["id"] for line in path.open(encoding="utf-8")
                if json.loads(line).get("ok")}
    items = [(r, evidence(r, json.loads(Path(r["_research"]).read_text(encoding="utf-8"))))
             for r in rows if r["id"] not in done]
    print(f"{args.reader}: 样本 {len(rows)}，已有 {len(done)}，待跑 {len(items)}", flush=True)
    t0, bad = time.time(), 0
    with path.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(args.workers) as pool:
        for res in pool.map(partial(call, model=model, effort=effort), items):
            bad += 0 if res["ok"] else 1
            fh.write(json.dumps(res, ensure_ascii=False) + "\n")
            fh.flush()
    print(f"完成 {len(items)}，失败 {bad}，用时 {time.time() - t0:.0f}s", flush=True)


# ---------- 规则（设计稿 B、C 的第一稿门槛）----------

def is_out(cell: dict) -> bool:
    return cell["status"] in ("out_confirmed", "out_likely")


def derive(read: dict, row: dict) -> dict:
    fair = row["input"]["market"]["fair"]
    fav = "home" if fair["3"] >= fair["0"] else "away"
    dog = "away" if fav == "home" else "home"
    holes = {s: [p for p in POS if is_out(read["absences"][s][p])] for s in ("home", "away")}
    side = ("both" if holes["home"] and holes["away"] else "home" if holes["home"]
            else "away" if holes["away"] else "none")
    rel = {"both": "both", "none": "none", fav: "fav", dog: "dog"}[side]
    units = {UNIT[p] for p in holes[fav]}
    unit = ("none" if not units else "both"
            if units & {"attack", "creation"} and units & {"defense", "spine", "goalkeeper"}
            else sorted(units)[0])
    if not holes[fav]:
        integrity = "pass"
    elif holes[dog] and abs(len(holes[fav]) - len(holes[dog])) <= 1:
        integrity = "symmetric_damage"
    else:
        integrity = "fail"
    spine = not any(is_out(read["absences"][fav][p]) for p in ("gk", "cb", "pm"))
    cutoff = str(((row.get("judgments") or {}).get("analyst") or {}).get("at") or "")[:10]
    dates = [read["absences"][fav][p]["first_public"] for p in holes[fav]]
    if not holes[fav]:
        priced = True
    elif any(len(d) != 10 or d[4] != "-" for d in dates) or not cutoff:
        priced = None
    else:
        priced = all(d < cutoff for d in dates)
    path = read["dog_path"]
    goals, scored, pts = path["route_goals"], path["scored_last5"], path["points_vs_better_last5"]
    if path["routes"] == ["none"]:
        label = "none"
    elif (goals is not None and goals >= 2) or (scored is not None and scored >= 3):
        label = "strong" if (pts is not None and pts >= 2) else "real"
    else:
        label = "weak"
    # 标签第二稿（2026-12-03 19:20，看赛果之前写定；设计稿「标签门槛第二稿」）：
    # route_goals 退出规则；计数未知不再算成「弱」；「强」只展示，等 points_vs_better 过一致性线
    if path["routes"] == ["none"]:
        label_v2 = "none"
    elif scored is None:
        label_v2 = "unknown"
    elif scored <= 2:
        label_v2 = "weak"
    elif scored >= 4 and pts is not None and pts >= 2:
        label_v2 = "strong"
    else:
        label_v2 = "real"
    return {"hole_rel": rel, "hole_unit": unit, "anchor_integrity": integrity,
            "spine_intact": spine, "priced_in": priced, "label": label, "label_v2": label_v2}


# ---------- 一致率 ----------

def agreement(pairs: list[tuple]) -> dict:
    pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
    n = len(pairs)
    if not n:
        return {"n": 0}
    agree = sum(a == b for a, b in pairs) / n
    cats = sorted({str(x) for p in pairs for x in p})
    pa = {c: sum(str(a) == c for a, _ in pairs) / n for c in cats}
    pb = {c: sum(str(b) == c for _, b in pairs) / n for c in cats}
    pe = sum(pa[c] * pb[c] for c in cats)
    kappa = (agree - pe) / (1 - pe) if pe < 1 else None
    q = max(len(cats), 2)
    pi = {c: (pa[c] + pb[c]) / 2 for c in cats}
    pe1 = sum(pi[c] * (1 - pi[c]) for c in cats) / (q - 1)
    ac1 = (agree - pe1) / (1 - pe1) if pe1 < 1 else None
    return {"n": n, "agree": agree, "kappa": kappa, "ac1": ac1, "top": max(pi.values())}


def line(name: str, res: dict, extra: str = "") -> str:
    if not res.get("n"):
        return f"| {name} | — | — | — | — | {extra} |"
    k = "—" if res["kappa"] is None else f"{res['kappa']:+.2f}"
    a = "—" if res["ac1"] is None else f"{res['ac1']:+.2f}"
    ok = (res["kappa"] is not None and res["kappa"] >= 0.67) or (
        res["top"] >= 0.80 and res["ac1"] is not None and res["ac1"] >= 0.80)
    return f"| {name} | {res['agree']:.0%} | {k} | {a} | {'过' if ok else '不过'} | {extra} |"


def cmd_eval(_args) -> None:
    rows = {r["id"]: r for r in sample()}
    reads = {}
    for reader in READERS:
        path = OUT / f"{reader}.jsonl"
        reads[reader] = {}
        if path.exists():
            for raw in path.open(encoding="utf-8"):
                doc = json.loads(raw)
                if doc.get("ok"):
                    reads[reader][doc["id"]] = doc["read"]
    ids = sorted(set(reads["haiku"]) & set(reads["fable"]) & set(rows))
    print(f"两个读者都读成的场：{len(ids)} / {len(rows)}\n")
    h, f = reads["haiku"], reads["fable"]
    report = {"n": len(ids), "items": {}, "derived": {}}

    def unk(fn) -> str:
        vals = [fn(r[i]) for r in (h, f) for i in ids]
        flat = [v for item in vals for v in (item if isinstance(item, list) else [item])]
        return f"未知 {sum(v in ('unknown', None) for v in flat) / max(len(flat), 1):.0%}"

    print("| 题 | 一致率 | kappa | AC1 | 过线 | 备注 |\n|---|---|---|---|---|---|")
    cells = [(s, p) for s in ("home", "away") for p in POS]
    res = agreement([(h[i]["absences"][s][p]["status"], f[i]["absences"][s][p]["status"])
                     for i in ids for s, p in cells])
    report["items"]["缺阵状态（五档）"] = res
    print(line("缺阵状态（五档，1000 格）", res,
               unk(lambda r: [r["absences"][s][p]["status"] for s, p in cells])))
    res = agreement([(is_out(h[i]["absences"][s][p]), is_out(f[i]["absences"][s][p]))
                     for i in ids for s, p in cells])
    report["items"]["缺阵（缺 / 不缺）"] = res
    print(line("缺阵（缺 / 不缺）", res))
    for p in POS:
        res = agreement([(is_out(h[i]["absences"][s][p]), is_out(f[i]["absences"][s][p]))
                         for i in ids for s in ("home", "away")])
        report["items"][f"缺阵·{p}"] = res
        print(line(f"　其中 {p}", res))
    out_cells = [(i, s, p) for i in ids for s, p in cells
                 if is_out(h[i]["absences"][s][p]) and is_out(f[i]["absences"][s][p])]
    dated = sum(1 for i, s, p in out_cells for r in (h, f)
                if len(r[i]["absences"][s][p]["first_public"]) == 10)
    print(f"| 消息最早公开日期 | — | — | — | — | 两边都判缺的 {len(out_cells)} 格里，"
          f"填得出日期的占 {dated / max(2 * len(out_cells), 1):.0%} |")
    res = agreement([(tuple(h[i]["dog_path"]["routes"]), tuple(f[i]["dog_path"]["routes"]))
                     for i in ids])
    report["items"]["弱方路径（整组）"] = res
    print(line("弱方路径（整组相同）", res))
    for key in ("route_goals", "scored_last5", "points_vs_better_last5"):
        res = agreement([(str(h[i]["dog_path"][key]), str(f[i]["dog_path"][key])) for i in ids])
        report["items"][key] = res
        print(line(key, res, unk(lambda r, k=key: r["dog_path"][k])))
    for ev in EVENTS:
        res = agreement([(h[i]["events"][s][ev], f[i]["events"][s][ev])
                         for i in ids for s in ("home", "away")])
        report["items"][ev] = res
        print(line(ev, res, unk(lambda r, e=ev: [r["events"][s][e] for s in ("home", "away")])))
    res = agreement([(h[i]["motivation_low"], f[i]["motivation_low"]) for i in ids])
    report["items"]["motivation_low"] = res
    print(line("motivation_low", res, unk(lambda r: r["motivation_low"])))

    dh = {i: derive(h[i], rows[i]) for i in ids}
    df = {i: derive(f[i], rows[i]) for i in ids}
    ana = {i: (rows[i]["judgments"] or {}).get("analyst") or {} for i in ids}
    print("\n规则算出的字段\n| 字段 | 两读者之间：一致率 · kappa | 规则（Fable）× 分析员旧判断 "
          "| 规则（Haiku）× 分析员旧判断 | 规则字段的分布（Fable） |")
    print("|---|---|---|---|---|")
    fmt = lambda r: "—" if not r.get("n") else (  # noqa: E731
        f"{r['agree']:.0%} · κ {r['kappa']:+.2f} · n={r['n']}" if r["kappa"] is not None
        else f"{r['agree']:.0%} · n={r['n']}")
    for key in ("hole_rel", "hole_unit", "anchor_integrity", "priced_in", "label"):
        between = agreement([(dh[i][key], df[i][key]) for i in ids])
        old = {"hole_unit": "hole_unit"}.get(key, key)
        vs_f = agreement([(df[i][key], ana[i].get(old)) for i in ids])
        vs_h = agreement([(dh[i][key], ana[i].get(old)) for i in ids])
        dist = dict(Counter(str(df[i][key]) for i in ids))
        report["derived"][key] = {"between": between, "fable_vs_analyst": vs_f,
                                  "haiku_vs_analyst": vs_h, "dist_fable": dist}
        print(f"| {key} | {fmt(between)} | {fmt(vs_f)} | {fmt(vs_h)} | {dist} |")
    (OUT / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n报告 → {OUT / 'report.json'}")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("--reader", choices=sorted(READERS), required=True)
    run.add_argument("--workers", type=int, default=5)
    run.set_defaults(fn=cmd_run)
    sub.add_parser("eval").set_defaults(fn=cmd_eval)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
