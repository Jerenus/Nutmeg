"""对照账（2026-11-23，清单 M2）：「少亏了多少」的读数。

目标函数的第一个数此前没有任何地方能读。这里把同一批足彩期次并排成几列：Jun 实际买的、
只买没被审票否决的、只买没撞钱的纪律的、越止损线后不买、两样都听，以及机器默认动作与空仓。
每列是「如果那样做，这些期合计投多少、回多少」。它可以是负数——纪律拦掉的票里有赚钱的。

只读：登记簿（票与登记时的审票结论）、记分牌（逐票派奖）、选择账（机器默认列，同钱口径）。
不估任何数：票没结完的期整期不进表；登记时没存审票结论的票（2026-10-06 前）当作没被否决并单列张数。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.decision.account import is_pending, settled_rows, slip_stake
from nutmeg.decision.betslip import ZUCAI_CHANNELS, load_slips

REVIEW_CODES = frozenset({"V1", "V2", "V4"})
MONEY_CODES = frozenset({"STOP", "BRAKE", "DAYCAP", "TWOCAP", "POSTWIN", "SFCCAP", "SLIPCAP"})
COLUMNS = (
    ("actual", "实际"),
    ("obey_review", "听审票（V1 / V2 / V4 否决的不买）"),
    ("obey_money", "听钱的纪律（止损、刹车、日帽、两张、中奖后、胜负彩上限）"),
    ("obey_stop", "只听止损"),
    ("obey_all", "两样都听（被否决的都不买）"),
    ("machine", "听机器默认动作（同钱口径；规则 a 不出票的期记 0）"),
    ("flat", "不买"),
)


def _empty() -> dict:
    return {"issues": 0, "tickets": 0, "stake": 0.0, "payout": 0.0, "hit_issues": []}


def _keeps(column: str, review: dict | None) -> bool:
    codes = set((review or {}).get("codes") or [])
    if column == "actual":
        return True
    if column == "obey_review":
        return not codes & REVIEW_CODES
    if column == "obey_money":
        return not codes & MONEY_CODES
    if column == "obey_stop":
        return "STOP" not in codes
    return not (review or {}).get("vetoed")          # obey_all


def compare_issue(slips: list, settled: dict[str, dict]) -> dict | None:
    """一期各列的 (张, 投入, 派奖)；有票没结完 → None（整期不进表）。"""
    if any(is_pending(settled.get(s.slip_id)) for s in slips):
        return None
    out = {}
    for column in ("actual", "obey_review", "obey_money", "obey_stop", "obey_all"):
        kept = [s for s in slips if _keeps(column, (s.diagnosis or {}).get("review"))]
        out[column] = (len(kept),
                       sum(slip_stake(s, settled.get(s.slip_id)) for s in kept),
                       sum(float(settled[s.slip_id]["payout"]) for s in kept))
    return out


def build_compare(data_dir: Path | str, *, start: str, end: str | None = None) -> dict:
    from nutmeg.decision.choice_ledger import build_choices

    data_dir = Path(data_dir)
    settled = settled_rows(data_dir)
    columns = {key: _empty() for key, _ in COLUMNS}
    pending, no_review, per_issue = [], 0, []
    for row in build_choices(data_dir, start=start, end=end)["rows"]:
        issue = row["issue"]
        slips = [s for s in load_slips(data_dir, issue=issue)
                 if s.purchased and s.channel in ZUCAI_CHANNELS]
        got = compare_issue(slips, settled)
        machine = row["machine"]
        machine_open = machine.get("shape") is not None and machine.get("payout") is None
        if got is None or machine_open:
            pending.append(issue)
            continue
        no_review += sum((s.diagnosis or {}).get("review") is None for s in slips)
        nets = {}
        for key, (n, stake, payout) in got.items():
            col = columns[key]
            col["tickets"] += n
            col["stake"] += stake
            col["payout"] += payout
            col["issues"] += n > 0
            if payout > 0:
                col["hit_issues"].append(issue)
            nets[key] = round(payout - stake, 2)
        m = columns["machine"]
        if machine.get("shape") is not None and machine.get("stake"):
            m["tickets"] += 1
            m["issues"] += 1
            m["stake"] += float(machine["stake"])
            m["payout"] += float(machine["payout"])
            if machine["payout"] > 0:
                m["hit_issues"].append(issue)
        nets["machine"] = float(machine.get("net") or 0.0)
        per_issue.append({"issue": issue, **nets})
    for col in columns.values():
        col["net"] = round(col["payout"] - col["stake"], 2)
    return {"start": start, "end": end, "columns": columns, "pending_issues": pending,
            "no_review_tickets": no_review, "per_issue": per_issue}


def render_compare(report: dict) -> str:
    cols = report["columns"]
    actual = cols["actual"]["net"]
    span = f"{report['start']}–{report['end'] or '最新'}"
    lines = [f"# 对照账 · 足彩 {span}（同一批期次；每列＝如果那样做）", "",
             "| 列 | 有票的期 | 张 | 投入 | 派奖 | 净 | 比实际 | 中奖的期 |",
             "|---|---|---|---|---|---|---|---|"]
    for key, label in COLUMNS:
        c = cols[key]
        diff = "—" if key == "actual" else f"{c['net'] - actual:+,.0f}"
        hits = "、".join(c["hit_issues"]) or "—"
        lines.append(f"| {label} | {c['issues']} | {c['tickets']} | {c['stake']:,.0f} "
                     f"| {c['payout']:,.0f} | {c['net']:+,.0f} | {diff} | {hits} |")
    big = sorted(report["per_issue"], key=lambda r: -abs(r["actual"]))[:3]
    if big:
        lines += ["", "实际净值最大的三期：" + "；".join(
            f"{r['issue']} {r['actual']:+,.0f}（两样都听 {r['obey_all']:+,.0f}、"
            f"机器默认 {r['machine']:+,.0f}）" for r in big)]
    lines += ["", "读法：「比实际」为负＝那样做会比实际少赚或多亏。少数几期的中奖决定整列，"
                  "期数不到几十期时只读方向，不读大小。"]
    if report["no_review_tickets"]:
        lines.append(f"登记时没存审票结论的票 {report['no_review_tickets']} 张（2026-10-06 前），"
                     "在各「听」列里当作没被否决。")
    if report["pending_issues"]:
        lines.append("还有票或机器默认形没结完、整期没进表的："
                     + "、".join(report["pending_issues"]))
    return "\n".join(lines) + "\n"
