"""结构字段重写·第 1 阶段前瞻试跑
（设计稿：docs/superpowers/specs/2026-12-03-structure-fields-redefinition-design.md）。

Jun 2026-12-03 同意试跑。做法不动现役：现役深研照旧跑、照旧落盘；这里在它之后**另起一次**联网调用，
把现役研究已经写下的材料交给分析员档模型（与深研同一个模型、同一套回退），让它按新表补查并填表，
产物只落在试跑目录 `.nutmeg-data/models/s1-fields-phase1/`，不进现役目录、不进内核、不进分析包。
然后读者 B（Haiku）只读「现役研究文字 + 试跑记下的事实条目」，独立再填一遍。

开球闸：只对还没开球的场跑；过了开球的场跳过，回来的结果也不落盘。绝不给已开球的比赛补做。

读数：新表两读一致率；「未知」占比（重点看弱方路径的三个计数、消息公开日期）；每场多花的时间与
花费；规则算出的字段 × 分析员在现役研究里的旧判断。

用法：
  uv run python experiments/s1_fields_phase1.py run --day 2026-12-03          # 竞彩日板
  uv run python experiments/s1_fields_phase1.py run --issue 26177             # 足彩期
  uv run python experiments/s1_fields_phase1.py eval
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
sys.path.insert(0, str(_HERE))

import s1_fields_phase0 as p0  # noqa: E402

from nutmeg.decision.bj_time import BJ  # noqa: E402

DATA = Path(".nutmeg-data")
OUT = Path(".nutmeg-data/models/s1-fields-phase1")

ANALYST_PROMPT = """你是足球赛前事实采集员。下面给你一场还没开球的比赛，和研究员已经写下的赛前材料。
你的任务是把一张事实表填完整：材料里已经有的直接用，材料里没有的**上网去查**。只记能核实的事实，不评价比赛、
不给概率、不写比分。查不到就填 unknown，unknown 不等于「否」。

要重点补查的四类：
1. 两队五个位置组（门将、中卫、后腰、组织核心、主力射手）的首发级球员有没有缺阵，以及这条缺阵消息
   最早公开的日期。首发级＝本季联赛首发场次不少于球队已赛场次的一半，或近 5 场联赛首发 ≥3 场。
2. 弱势方（市场概率较低的一队）的得分方式与三个计数：这些方式本季联赛打进几球；近 5 场正式比赛里
   进过球的场数；近 5 场里对积分榜排名不低于本场对手的球队拿到分的场数。
3. 四个事件，两队各答一次：近 14 天内更换主帅；欠薪、罢训或更衣室冲突的报道；本场是否不在球队
   惯用主场踢或空场；有首发级球员确认带伤出战。
4. 热门方本场动机不足（已提前晋级、已保级、排名无关的末轮等）。

先把查到的每一条事实写进 notes：一句事实、来源 URL、页面上的原句、页面日期。然后按下面的编码规则填 table。
最后只输出一个 JSON 对象：{"notes": [{"fact": "...", "url": "...", "quote": "...", "date": "YYYY-MM-DD 或 unknown"}],
"table": { …按编码规则… }}，不要代码块标记。

编码规则（table 的格式与取值）：
"""  # noqa: E501

VENUE_V0 = "- venue：本场易地或空场"
VENUE_V1 = "- venue：本场不在该队惯用主场踢（易地、中立场）或空场进行；主客场照常就是 no"
assert VENUE_V0 in p0.PROMPT
READER_PROMPT = p0.PROMPT.replace(VENUE_V0, VENUE_V1)
"""第 0 阶段里「易地或空场」一题两读 kappa 只有 0.28，这里换了题面；其余题与第 0 阶段逐字相同。"""


def _codebook() -> str:
    """编码手册里「一、缺阵事实表」起的部分，分析员与读者用同一套定义。"""
    return READER_PROMPT[READER_PROMPT.index("一、缺阵事实表"):]


def targets(day: str | None, issue: str | None) -> list[Path]:
    if day:
        return sorted((DATA / "jczq" / "daily" / day).glob("research-*.json"))
    return sorted((DATA / "zucai").glob(f"{issue}-research-m*.json"))


def kickoff_of(path: Path, research: dict) -> datetime | None:
    from nutmeg.decision.bj_time import parse_bj
    from nutmeg.decision.rubric_reader import research_kickoff

    return parse_bj(research_kickoff(path, research))


def market_line(research: dict) -> str:
    from nutmeg.decision.s1_model import market_line as line

    given = research.get("price_given") or {}
    fair = {"3": given["home"], "1": given["draw"], "0": given["away"]}
    return line(fair)


def row_of(path: Path, research: dict) -> dict:
    given = research["price_given"]
    return {"id": path.stem, "home": None, "away": None,
            "input": {"market": {"fair": {"3": given["home"], "1": given["draw"],
                                          "0": given["away"]}},
                      "market_line": market_line(research)},
            "judgments": {"analyst": {"at": research.get("captured_at")}}}


def analyst_call(prompt: str, stdin: str) -> tuple[int, str, dict]:
    from nutmeg.decision import claude_models as cm

    effort = cm.research_effort()
    extra = ("--effort", effort) if effort else ()
    return cm.with_limit_fallback(
        lambda model: cm.run_claude_json(prompt, stdin, model=model,
                                         allowed_tools="WebSearch,WebFetch",
                                         max_turns="24", timeout=900, extra_argv=extra),
        cm.research_model(), cm.research_fallback_model())


def one(path: Path) -> dict:
    from nutmeg.decision import claude_models as cm

    research = json.loads(path.read_text(encoding="utf-8"))
    kick = kickoff_of(path, research)
    now = datetime.now(BJ)
    if kick is None or now >= kick:
        return {"id": path.stem, "status": "skipped_kicked_off_or_unknown", "kickoff": str(kick)}
    row = row_of(path, research)
    material = p0.evidence(row, research) + f"\n开球时间（北京）：{kick.isoformat()}"
    t0 = time.time()
    code, text, meta = analyst_call(ANALYST_PROMPT + _codebook(), material)
    if datetime.now(BJ) >= kick:
        return {"id": path.stem, "status": "skipped_returned_after_kickoff"}
    out = {"id": path.stem, "src": str(path), "kickoff": kick.isoformat(),
           "at": now.isoformat(timespec="seconds"), "seconds": round(time.time() - t0, 1),
           "analyst_meta": {k: meta.get(k) for k in ("model", "cost_usd", "duration_s",
                                                     "web_searches", "num_turns")}}
    if code != 0:
        return {**out, "status": "analyst_failed", "detail": (text or "")[-200:]}
    try:
        start = text.find("{")
        doc, _ = json.JSONDecoder().raw_decode(text, start)
        out["notes"] = doc.get("notes") or []
        out["analyst"] = p0.parse(json.dumps(doc.get("table") or {}, ensure_ascii=False))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return {**out, "status": "analyst_unparsed", "detail": f"{exc}: {(text or '')[-200:]}"}
    notes = "\n".join(f"[fact] {n.get('fact')}｜来源 {n.get('url')}"
                      f"｜原句 {n.get('quote')}｜日期 {n.get('date')}"
                      for n in out["notes"] if isinstance(n, dict))
    code, text = cm.run_claude(READER_PROMPT, p0.evidence(row, research) + "\n" + notes,
                               model=cm.reader_model(), timeout=240)
    try:
        out["reader"] = p0.parse(text) if code == 0 else None
    except (ValueError, KeyError, TypeError, AttributeError):
        out["reader"] = None
    out["status"] = "done"
    out["legacy"] = {
        "hole_rel": None, "anchor_integrity": research.get("anchor_integrity"),
        "hole_side": (research.get("hole_location") or {}).get("side"),
        "hole_unit": (research.get("hole_location") or {}).get("unit"),
        "priced_in": (research.get("hole_location") or {}).get("priced_in"),
        "label": ((research.get("strength_balance") or {}).get("underdog_path")
                  or {}).get("strength")}
    out["derived"] = {"analyst": p0.derive(out["analyst"], row),
                      "reader": p0.derive(out["reader"], row) if out["reader"] else None}
    out["fair"] = row["input"]["market"]["fair"]
    return out


def cmd_run(args) -> None:
    paths = targets(args.day, args.issue)
    tag = args.day or args.issue
    folder = OUT / tag
    folder.mkdir(parents=True, exist_ok=True)
    todo = [p for p in paths if not (folder / f"{p.stem}.json").exists()]
    print(f"{tag}: 研究 {len(paths)} 份，待跑 {len(todo)}", flush=True)
    with ThreadPoolExecutor(args.workers) as pool:
        for res in pool.map(one, todo):
            if res["status"] == "done":
                (folder / f"{res['id']}.json").write_text(
                    json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
            meta = res.get("analyst_meta") or {}
            print(f"  {res['id']}: {res['status']} {res.get('seconds', '')}s "
                  f"${meta.get('cost_usd')} 检索 {meta.get('web_searches')} "
                  f"{res.get('detail', '')}", flush=True)


TRIAL = DATA / "trials" / "fields-v1"
READER_SUFFIX = ".fields-reader.json"


def live_path_of(trial_file: Path) -> Path:
    """试跑通道里的一份研究 → 现役目录里同名的那一份（竞彩按日、足彩独有场按期）。"""
    if "-research-m" in trial_file.name:
        return DATA / "zucai" / trial_file.name
    return DATA / "jczq" / "daily" / trial_file.parent.name / trial_file.name


def trial_files() -> list[Path]:
    return [p for p in sorted(TRIAL.glob("*/*.json"))
            if (p.name.startswith("research-") or "-research-m" in p.name)
            and not p.name.endswith((".rejected.json", READER_SUFFIX))
            and not p.name.startswith("research-run-")]


def cmd_read_trial(args) -> None:
    """并进同一次调用的试跑（`nutmeg research run --trial-fields`）落盘之后：读者 B 只读
    试跑研究的文字与它记下的事实条目，独立再填一遍，结果存成同目录的旁车。不联网。"""
    from nutmeg.decision import claude_models as cm

    def one_reader(path: Path) -> str:
        side = path.with_name(path.name.replace(".json", READER_SUFFIX))
        research = json.loads(path.read_text(encoding="utf-8"))
        if side.exists() or not isinstance(research.get("fact_table"), dict):
            return f"{path.name}: 跳过"
        notes = "\n".join(
            f"[fact] {n.get('fact')}｜来源 {n.get('url')}｜原句 {n.get('quote')}"
            f"｜日期 {n.get('date')}"
            for n in research.get("fact_notes") or [] if isinstance(n, dict))
        code, text = cm.run_claude(READER_PROMPT,
                                   p0.evidence(row_of(path, research), research) + "\n" + notes,
                                   model=cm.reader_model(), timeout=240)
        try:
            read = p0.parse(text) if code == 0 else None
        except (ValueError, KeyError, TypeError, AttributeError):
            read = None
        if read is None:
            return f"{path.name}: 读者失败"
        side.write_text(json.dumps(read, ensure_ascii=False, indent=1), encoding="utf-8")
        return f"{path.name}: 已读"

    with ThreadPoolExecutor(args.workers) as pool:
        for msg in pool.map(one_reader, trial_files()):
            print("  " + msg, flush=True)


def integrated_docs() -> list[dict]:
    """把并进同一次调用的试跑产物整理成与先导同形的记录，供 `eval` 一起读。"""
    out = []
    for path in trial_files():
        side = path.with_name(path.name.replace(".json", READER_SUFFIX))
        research = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(research.get("fact_table"), dict) or not side.exists():
            continue
        try:
            analyst = p0.parse(json.dumps(research["fact_table"], ensure_ascii=False))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        reader = json.loads(side.read_text(encoding="utf-8"))
        row = row_of(path, research)
        live = live_path_of(path)
        legacy_src = json.loads(live.read_text(encoding="utf-8")) if live.exists() else research
        out.append({
            "id": f"{path.parent.name}/{path.stem}", "status": "done", "form": "integrated",
            "analyst": analyst, "reader": reader, "seconds": None, "analyst_meta": {},
            "derived": {"analyst": p0.derive(analyst, row), "reader": p0.derive(reader, row)},
            "legacy": {
                "anchor_integrity": legacy_src.get("anchor_integrity"),
                "hole_side": (legacy_src.get("hole_location") or {}).get("side"),
                "hole_unit": (legacy_src.get("hole_location") or {}).get("unit"),
                "priced_in": (legacy_src.get("hole_location") or {}).get("priced_in"),
                "label": ((legacy_src.get("strength_balance") or {}).get("underdog_path")
                          or {}).get("strength"),
                "from": "live" if live.exists() else "trial"}})
    return out


def cmd_eval(_args) -> None:
    docs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(OUT.glob("*/*.json"))]
    docs = [d for d in docs if d.get("status") == "done" and d.get("reader")]
    docs += integrated_docs()
    print(f"试跑完成的场：{len(docs)}")
    if not docs:
        return
    a = {d["id"]: d["analyst"] for d in docs}
    r = {d["id"]: d["reader"] for d in docs}
    ids = sorted(a)
    cells = [(s, p) for s in ("home", "away") for p in p0.POS]
    print("| 题 | 一致率 | kappa | AC1 | 过线 | 备注 |\n|---|---|---|---|---|---|")
    print(p0.line("缺阵（缺 / 不缺）", p0.agreement(
        [(p0.is_out(a[i]["absences"][s][p]), p0.is_out(r[i]["absences"][s][p]))
         for i in ids for s, p in cells])))
    unknown = lambda vals: (  # noqa: E731
        f"分析员未知 {sum(v in ('unknown', None) for v in vals) / max(len(vals), 1):.0%}")
    print(p0.line("缺阵状态（五档）", p0.agreement(
        [(a[i]["absences"][s][p]["status"], r[i]["absences"][s][p]["status"])
         for i in ids for s, p in cells]),
        unknown([a[i]["absences"][s][p]["status"] for i in ids for s, p in cells])))
    for key in ("route_goals", "scored_last5", "points_vs_better_last5"):
        print(p0.line(key, p0.agreement([(str(a[i]["dog_path"][key]), str(r[i]["dog_path"][key]))
                                         for i in ids]),
                      unknown([a[i]["dog_path"][key] for i in ids])))
    for ev in p0.EVENTS:
        print(p0.line(ev, p0.agreement([(a[i]["events"][s][ev], r[i]["events"][s][ev])
                                        for i in ids for s in ("home", "away")]),
                      unknown([a[i]["events"][s][ev] for i in ids for s in ("home", "away")])))
    print(p0.line("motivation_low",
                  p0.agreement([(a[i]["motivation_low"], r[i]["motivation_low"]) for i in ids]),
                  unknown([a[i]["motivation_low"] for i in ids])))
    out_cells = [(i, s, p) for i in ids for s, p in cells if p0.is_out(a[i]["absences"][s][p])]
    dated = sum(1 for i, s, p in out_cells if len(a[i]["absences"][s][p]["first_public"]) == 10)
    print(f"\n分析员判缺的 {len(out_cells)} 格里，填出公开日期的 {dated} 格")
    secs = [d["seconds"] for d in docs if d.get("seconds") is not None]
    cost = [(d["analyst_meta"] or {}).get("cost_usd") or 0 for d in docs]
    if secs:        # 只有「另起一次调用」的先导有单独的时间与花费；并进同一次调用的看运行账
        print(f"先导（另起一次调用）每场多花：时间中位 {sorted(secs)[len(secs) // 2]:.0f}s，"
              f"花费合计 ${sum(cost):.2f}")
    print("\n逐场：规则字段（试跑分析员｜读者）× 现役研究里的旧判断")
    for d in docs:
        print(f"  {d['id']}: 规则 {d['derived']['analyst']}\n"
              f"      读者 {d['derived']['reader']}\n      旧 {d['legacy']}")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    group = run.add_mutually_exclusive_group(required=True)
    group.add_argument("--day")
    group.add_argument("--issue")
    run.add_argument("--workers", type=int, default=2)
    run.set_defaults(fn=cmd_run)
    read = sub.add_parser("read-trial")
    read.add_argument("--workers", type=int, default=4)
    read.set_defaults(fn=cmd_read_trial)
    sub.add_parser("eval").set_defaults(fn=cmd_eval)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
