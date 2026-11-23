"""售日复核的三件算术事（P-909094f6，2026-11-22）：档位、九场成员、每条双的排除面。

只做取数与算术：读分析包旁车 `<期>-packet.json`（出包时的档位、默认面、字典主形）与当前
`<期>-store-ids.json` 的去水价，逐场比。不重判、不改包、不动许可（六条件由会话里人判）。
起因：26167 的 14:00 复核挂在会话上没人叫就没做；26159 场 6 复核时把方向写反。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.decision.files import read_json
from nutmeg.decision.tier_edge import EDGE_PP

LINES = (("A", 80.0), ("B", 65.0), ("b", 57.0), ("C", 45.0))
FACES = (("3", "home"), ("1", "draw"), ("0", "away"))


def tier_of(top_pct: float) -> str:
    return next((name for name, line in LINES if top_pct >= line), "D")


def read_tier_of(top_pct: float) -> str:
    """边线读法：落在某条线上方 ≤EDGE_PP 的，按下一档读。"""
    names = [name for name, _ in LINES] + ["D"]
    for i, (_, line) in enumerate(LINES):
        if top_pct >= line:
            return names[i + 1] if top_pct - line <= EDGE_PP else names[i]
    return "D"


def _pct(fair: dict) -> dict[str, float]:
    return {face: float(fair[key]) * 100 for face, key in FACES}


def recheck(packet: dict, store: dict) -> dict:
    """返回 {"changes": [一行一条], "rows": [逐场读数], "checked": 场数}；changes 空＝都没变。"""
    changes: list[str] = []
    rows: list[dict] = []
    tops: dict[str, float] = {}
    for row in packet.get("rows") or []:
        no = str(row.get("no"))
        fair = (store.get(no) or {}).get("fair")
        if not fair:
            continue
        pct = _pct(fair)
        tops[no] = max(pct.values())
        # 包带 edge_down 字段＝它的「档」是边线读法（线上方 ≤2pp 按下一档读）：按同一读法比，
        # 否则每档备料都把边线场报成「有变」（26168 三处里两处是这样来的）。
        edge_read = "edge_down" in row
        now_tier = read_tier_of(tops[no]) if edge_read else tier_of(tops[no])
        tri = "/".join(f"{pct[f]:.1f}" for f in "310")
        entry = {"no": no, "tri": tri, "tier_then": row.get("tier"), "tier_now": now_tier}
        if row.get("tier") and now_tier != row["tier"]:
            how = "按边线读法；" if edge_read else ""
            changes.append(f"场 {no} 档位 {row['tier']}→{now_tier}"
                           f"（{how}3/1/0＝{tri}，最大面 {tops[no]:.1f}）")
        default = row.get("default")
        face = default if default not in (None, "丢") else row.get("sfc_default")
        if face and len(face) == 2:
            out = next(f for f in "310" if f not in face)
            smallest = min(pct, key=pct.get)
            entry.update(double=face, excluded=out, smallest=smallest)
            if out != smallest:
                changes.append(f"场 {no} 双 {face} 排的是 {out}（{pct[out]:.1f}），当前最小面是 "
                               f"{smallest}（{pct[smallest]:.1f}）；3/1/0＝{tri}")
        rows.append(entry)
    nine = set(((packet.get("main_shape") or {}).get("faces") or {}))
    inside = {no: top for no, top in tops.items() if no in nine}
    outside = {no: top for no, top in tops.items() if no not in nine}
    if inside and outside:
        low = min(inside, key=inside.get)
        high = max(outside, key=outside.get)
        if outside[high] > inside[low]:
            changes.append(f"九场成员：场外的场 {high}（最大面 {outside[high]:.1f}）"
                           f"已高过场内的场 {low}（{inside[low]:.1f}）")
    return {"changes": changes, "rows": rows, "checked": len(rows)}


def recheck_issue(data_dir: Path, issue: str) -> dict | None:
    """没有旁车或没有当前价 → None（未出包的期不核）。"""
    zdir = Path(data_dir) / "zucai"
    packet = read_json(zdir / f"{issue}-packet.json", None)
    store = read_json(zdir / f"{issue}-store-ids.json", None)
    if not isinstance(packet, dict) or not isinstance(store, dict):
        return None
    return recheck(packet, store)


def render(issue: str, result: dict) -> str:
    if not result["changes"]:
        return f"售日复核 {issue}：{result['checked']} 场，档位、九场成员、每条双的排除面都没变"
    return (f"售日复核 {issue}：{len(result['changes'])} 处有变（只报算术，不重判；改不改由你定）\n"
            + "\n".join(f"- {line}" for line in result["changes"]))
