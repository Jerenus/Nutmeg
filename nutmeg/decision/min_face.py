"""双排掉的不是最小面：买前的一行算术（P-611b2b61，2026-12-07 到期按默认动作签；只提示不否决）。

起因是 26166 T1：九场对了八场，唯一死的一格是场 1 的双 30——排掉的平 7.4%，留下的客胜只有
4.3%，那场 1-1。预审当时没有任何一行指出这条双排的不是最小面；「每条双排最小面」只约束机器
自己的参考形。这里对实票上的每条双做同一个比较：被排掉的面比三面里最小的那一面大，就打印
一行，写明同价换成排最小面后全对概率变成多少。

这不是说排最小面更准（样本表 2,320 场里最小面开出 19.1%、按价 21.1%，只是按价走）；
研究保险面、博冷都是照买的理由。两面概率相同时不提示。
"""
from __future__ import annotations

from nutmeg.decision.faces import CODE_OF, FACES

_CODES = "310"


def _pct(x: float) -> str:
    """胜负彩的全对概率常在万分之一上下，两位小数看不出差别。"""
    return f"{x:.2%}" if x >= 0.001 else f"{x:.4%}"


def reminder_lines(faces: dict[str, str], fair: dict[str, dict | None], *,
                   p: float | None = None) -> list[str]:
    """一张足彩票里「排掉的面不是最小面」的双，各一行。`p` 是这张票的事前全对概率。"""
    lines = []
    for no in sorted(faces, key=int):
        pick, belief = faces[no], fair.get(no)
        if len(pick) != 2 or not belief:
            continue
        prob = {CODE_OF[f]: float(belief[f]) for f in FACES}
        out = next(c for c in _CODES if c not in pick)
        low = min(_CODES, key=lambda c: prob[c])
        if prob[out] <= prob[low]:
            continue
        swap = "".join(c for c in _CODES if c != low)
        line = (f"ℹ️最小面：场 {no} 双 {pick} 排掉的是 {out}（{prob[out]:.1%}），"
                f"最小面是 {low}（{prob[low]:.1%}）；同价改成 {swap}")
        if p:
            line += f"，全对 {_pct(p)} → {_pct(p * (1 - prob[low]) / (1 - prob[out]))}"
        lines.append(line)
    return lines
