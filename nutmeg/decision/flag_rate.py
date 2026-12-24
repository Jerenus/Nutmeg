"""旧旗挂旗率：研究提示词改动前后各两周并排比（2026-12-24，三样新提问上线用）。

新提问不改旧旗的定义，但多问几句可能让研究员挂旧旗的习惯跟着变，
而 F20、F27、F21/F22 读的就是旧字段。
这里只数挂旗率，**不读赛果**，也不下结论：差的区间（Newcombe）整体不含 0 只提示「要看一眼」。
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from nutmeg.decision.files import read_json

DAYS = 14
FLAGS = (("dressing_room_turmoil", "更衣室动荡"), ("two_way_instability", "两头不稳"),
         ("undecided_second_leg", "次回合胜负未定"), ("source_disagreement", "国际盘和体彩反向"),
         ("venue_anomaly", "场地特殊"), ("information_asymmetry", "一方资料很少"))


def _flags(research: dict) -> set[str]:
    got = research.get("nondirectional_flags")
    return {str(f).split("（")[0].split("：")[0].split("(")[0].split(":")[0].strip()
            for f in (got if isinstance(got, list) else [])}


def studies(data_dir: Path | str) -> list[tuple[str, set[str]]]:
    """[(研究落盘日, 旗)]。竞彩与足彩两处存同一份研究的（落盘时刻与摘要都相同）只算一次。"""
    root, seen, out = Path(data_dir), set(), []
    for path in (*sorted(root.glob("jczq/daily/*/research-*.json")),
                 *sorted(root.glob("zucai/*-research-m*.json"))):
        doc = read_json(path, None)
        at = doc.get("captured_at") if isinstance(doc, dict) else None
        if not isinstance(at, str) or (at, doc.get("summary")) in seen:
            continue
        seen.add((at, doc.get("summary")))
        out.append((at[:10], _flags(doc)))
    return out


def _diff_ci(k0: int, n0: int, k1: int, n1: int) -> tuple[float, float]:
    from nutmeg.agent.workers.packet_stats import wilson

    p0, p1, (l0, u0), (l1, u1) = k0 / n0, k1 / n1, wilson(k0, n0), wilson(k1, n1)
    d = p1 - p0
    return (d - ((p1 - l1) ** 2 + (u0 - p0) ** 2) ** 0.5,
            d + ((u1 - p1) ** 2 + (p0 - l0) ** 2) ** 0.5)


def compare(data_dir: Path | str, since: str, *, days: int = DAYS) -> dict:
    """`since`＝上线日：之前 `days` 天对之后 `days` 天（上线日算之后）。"""
    day = date.fromisoformat(since)
    lo, hi = (day - timedelta(days=days)).isoformat(), (day + timedelta(days=days)).isoformat()
    rows = studies(data_dir)
    before = [f for d, f in rows if lo <= d < since]
    after = [f for d, f in rows if since <= d < hi]
    out = {"since": since, "days": days, "n_before": len(before), "n_after": len(after),
           "last_day": max((d for d, _ in rows if d < hi), default=None), "flags": []}
    for flag, name in FLAGS:
        k0, k1 = sum(flag in f for f in before), sum(flag in f for f in after)
        out["flags"].append({"flag": flag, "name": name, "before": k0, "after": k1,
                             "ci": _diff_ci(k0, len(before), k1, len(after))
                             if before and after else None})
    return out


def render(got: dict) -> str:
    n0, n1 = got["n_before"], got["n_after"]
    lines = [f"旧旗挂旗率：{got['since']} 上线，前后各 {got['days']} 天（不看赛果）",
             f"研究 前 {n0} 份 / 后 {n1} 份；最近一份 {got['last_day'] or '缺'}"]
    for r in got["flags"]:
        if r["ci"] is None:
            lines.append(f"  {r['name']}：前 {r['before']}/{n0}，后 {r['after']}/{n1}，"
                         "缺一侧样本，比不了")
            continue
        lo, hi = r["ci"]
        lines.append(f"  {r['name']}：前 {r['before'] / n0:.1%}（{r['before']}/{n0}）"
                     f" 后 {r['after'] / n1:.1%}（{r['after']}/{n1}）"
                     f" 差 {(r['after'] / n1 - r['before'] / n0) * 100:+.1f}pp"
                     f" [{lo * 100:+.1f}, {hi * 100:+.1f}]"
                     + ("  ← 区间不含 0，要看一眼" if lo > 0 or hi < 0 else ""))
    return "\n".join(lines)
