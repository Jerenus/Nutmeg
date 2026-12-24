# ruff: noqa: E501  （SVG 一个元素一行，不折行）
"""逐场卡、竞彩判决页、网页期页与日报站里的两队坐标图（Jun 2026-12-22：把四象限图还原成坐标系，标出两队，看这场比赛会怎么踢；只作参考）。

静态内嵌 SVG：不引外部库、不用脚本，颜色走页面的变量（`packet_page_style` 的 `.ms-*`），亮暗两色跟着页面走。
数据全部来自 `match_shape.for_issue` / `for_day`（画像库里那天有效的 `match_shape` 笔记）：
两队都有坐标 → 两个点连一条细线；横轴缺的队 → 只在左侧纵轴上画三角并写「横轴缺」；两队都没有 → 不画图，只写一行「缺」。
Markdown 的初判包与当日报告放不了图，用 `day_lines` 的文字版。
"""
from __future__ import annotations

import html

from nutmeg.decision import match_shape as ms

W, H = 480, 350
LEFT, RIGHT, TOP, BOTTOM = 46, 12, 12, 42
X0, X1 = 200, 320                      # 读图横轴在 211.4–313.0 之间
FONT, GAP = 13, 11
SIDES = (("home", "主"), ("away", "客"))
e = html.escape
MISSING = '<p class="ms-none">比赛形状坐标图：缺</p>'


def _px(x: float) -> float:
    return round(LEFT + (min(max(x, X0), X1) - X0) / (X1 - X0) * (W - LEFT - RIGHT), 1)


def _py(y: float) -> float:
    return round(H - BOTTOM - min(max(y, 0), 100) / 100 * (H - TOP - BOTTOM), 1)


def _width(text: str, size: float) -> float:
    return sum(size if ord(c) > 0x2E80 else size * 0.6 for c in text)


def _overlap(a: tuple, b: tuple) -> float:
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def _place(x: float, y: float, text: str, taken: list[tuple]) -> tuple[float, float, str]:
    """队名放哪：右、左、上、下、四个斜角里和已有文字、点重叠最少的一处（并列取靠前的），不出图框。"""
    w, best = _width(text, FONT), None
    for dx, dy in ((1, 0), (-1, 0), (0, -1), (0, 1), (1, -1), (-1, -1), (1, 1), (-1, 1)):
        left = x + GAP if dx > 0 else x - GAP - w if dx < 0 else x - w / 2
        base = y + 4.5 + dy * 17
        box = (left, base - FONT + 1, left + w, base + 3)
        out = max(0, LEFT + 2 - box[0]) + max(0, box[2] - (W - RIGHT)) + max(0, TOP - box[1]) + max(0, box[3] - (H - BOTTOM))
        cost = out * 100 + sum(_overlap(box, t) for t in taken)
        if best is None or cost < best[0]:
            best = (cost, left, base, box)
    taken.append(best[3])
    return round(best[1], 1), round(best[2], 1), text


def _frame() -> tuple[list[str], list[str], list[tuple]]:
    """（刻度与分界线, 象限名, 象限名占的位置）。"""
    out, names, taken = [], [], []
    right, bottom = W - RIGHT, H - BOTTOM
    for v in range(X0, X1 + 1, 20):
        out.append(f'<line class="ms-grid" x1="{_px(v)}" x2="{_px(v)}" y1="{TOP}" y2="{bottom}"/>'
                   f'<text class="ms-ax" x="{_px(v)}" y="{bottom + 15}" text-anchor="middle">{v}</text>')
    for v in range(0, 101, 25):
        out.append(f'<line class="ms-grid" x1="{LEFT}" x2="{right}" y1="{_py(v)}" y2="{_py(v)}"/>'
                   f'<text class="ms-ax" x="{LEFT - 6}" y="{_py(v) + 4}" text-anchor="end">{v}</text>')
    out.append(f'<line class="ms-ref" x1="{_px(ms.X_LINE)}" x2="{_px(ms.X_LINE)}" y1="{TOP}" y2="{bottom}"/>'
               f'<line class="ms-ref" x1="{LEFT}" x2="{right}" y1="{_py(ms.Y_LINE)}" y2="{_py(ms.Y_LINE)}"/>')
    mid = (TOP + bottom) / 2
    out.append(f'<text class="ms-ax" x="{(LEFT + right) / 2}" y="{H - 8}" text-anchor="middle">两队合计丢失球权 / 场（分界 {ms.X_LINE}）</text>'
               f'<text class="ms-ax" x="12" y="{mid}" text-anchor="middle" transform="rotate(-90 12 {mid})">节奏指数百分位（分界 {ms.Y_LINE:.0f}）</text>')
    for q in ("左上", "右上", "左下", "右下"):
        what, _, nick = ms.NAMES[q].rstrip("）").partition("（")
        lines = (f"{q} {nick}", what)
        x, anchor = (LEFT + 6, "start") if q[0] == "左" else (right - 6, "end")
        y = TOP + 14 if q[1] == "上" else bottom - 20
        for i, text in enumerate(lines):
            names.append(f'<text class="ms-q" x="{x}" y="{y + i * 14}" text-anchor="{anchor}">{e(text)}</text>')
        w = max(_width(t, 11) for t in lines)
        taken.append((x, y - 11, x + w, y + 17) if anchor == "start" else (x - w, y - 11, x, y + 17))
    return out, names, taken


def svg(pair: dict, names: dict[str, str], field: dict | None = None) -> str:
    """`pair`＝{"home"/"away": `match_shape.read_note` 的结果或 None}；`names`＝两队队名；`field`＝灰点。"""
    points = []
    for side, cn in SIDES:
        got = pair.get(side)
        if got and got.get("y") is not None:
            points.append((side, cn, None if got["x"] is None else _px(got["x"]), _py(got["y"])))
    if not points:
        return ""
    frame, quads, taken = _frame()
    own = {(pair.get(side) or {}).get("id") for side, _ in SIDES}
    grey = "".join(f"M{_px(x)} {_py(y)}h0" for k, (x, y) in sorted((field or {}).items()) if k not in own)
    both = [p for p in points if p[2] is not None]
    taken += [(x - 7, y - 7, x + 7, y + 7) for *_, x, y in ((p[2] if p[2] is not None else LEFT, p[3]) for p in points)]
    marks, labels = [], []
    for side, cn, x, y in points:
        if x is None:
            marks.append(f'<path class="ms-{side}" d="M{LEFT - 5} {y - 7}L{LEFT + 8} {y}L{LEFT - 5} {y + 7}Z"/>')
        else:
            # 主队的点大一圈：两队重合时仍露出一圈边
            marks.append(f'<circle class="ms-{side}" cx="{x}" cy="{y}" r="{8 if side == 'home' else 6}"/>')
        text = f"{names.get(side) or '缺'}（{cn}）" + ("横轴缺" if x is None else "")
        lx, ly, text = _place(LEFT if x is None else x, y, text, taken)
        labels.append(f'<text class="ms-lab" x="{lx}" y="{ly}">{e(text)}</text>')
    link = (f'<line class="ms-link" x1="{both[0][2]}" y1="{both[0][3]}" x2="{both[1][2]}" y2="{both[1][3]}"/>'
            if len(both) == 2 else "")
    aria = e(f"比赛形状坐标图：{names.get('home')}（主）{ms._side(pair.get('home'))}；{names.get('away')}（客）{ms._side(pair.get('away'))}")
    return (f'<svg class="ms-chart" viewBox="0 0 {W} {H}" role="img" aria-label="{aria}">' + "".join(frame)
            + (f'<path class="ms-ctx" d="{grey}"/>' if grey else "") + "".join(quads) + link + "".join(marks)
            + "".join(labels) + "</svg>")


def _diff(pair: dict, axis: str) -> str:
    a, b = ((pair.get(side) or {}).get(axis) for side, _ in SIDES)
    return "缺" if a is None or b is None else f"{a - b:+.1f}".replace("-", "−")


def _reading(pair: dict, names: dict[str, str]) -> str:
    sides = " ｜ ".join(f"{cn} {names[side]} {ms._side(pair.get(side))}" for side, cn in SIDES)
    return f"{sides} ｜ 差（主减客）横轴 {_diff(pair, 'x')}、纵轴 {_diff(pair, 'y')}"


def _caveats(live: list[str]) -> str:
    notes = [f"读数是 {ms.CHART_DAY} 读图的约数"]
    if live:
        notes.append(f"{'、'.join(live)} 的纵轴不是读图，是本季比赛近似")
    return "；".join([*notes, "量的是这支队的比赛（两队合计），不是球队强弱", ms.REFERENCE])


def figure(view: dict, no, home: str, away: str) -> str:
    """逐场卡里的一块：图、一行读数、一行小字。26189 以前的期没有 `shapes` → 空串；两队都缺 → 一行「缺」。"""
    shapes = view.get("shapes")
    if not shapes:
        return ""
    pair = (shapes.get("rows") or {}).get(str(no)) or {}
    names, field = {"home": home, "away": away}, shapes.get("field") or {}
    chart = svg(pair, names, field)
    if not chart:
        return '<p class="sub ms-none">比赛形状坐标图：缺（两队都没有读数）</p>'
    near = [pair[side] for side, _ in SIDES if pair.get(side)]
    live = [names[side] for side, _ in SIDES if (pair.get(side) or {}).get("live")]
    others = len(set(field) - {g.get("id") for g in near})
    return (f'<figure class="ms-fig">{chart}<figcaption>{e(_reading(pair, names))}'
            f'<small>{e(_caveats(live))}。{f'灰点是画像库里另外 {others} 队。' if others else ''}</small></figcaption></figure>')


def issue_figures(data_dir, issue) -> dict[str, str]:
    """网页期页的展开抽屉：{场号: 一块 HTML}。`ms.FROM` 以前的期 → {}（页面不变）；期次文件缺、读数出错 → 每场一行「缺」，不拦整页。"""
    from nutmeg.decision.lineup_watch import issue_doc, match_names

    if not ms.required(issue):
        return {}
    out = {str(no): MISSING for no in range(1, 15)}
    try:
        doc = issue_doc(data_dir, issue) or {}
        shapes = ms.for_issue(data_dir, issue, doc, None)
        return out | {no: figure({"shapes": shapes}, no, *teams[:2]) for no, teams in match_names(doc).items()}
    except Exception:          # noqa: BLE001  只展示
        return out


def day_figures(data_dir, day: str) -> dict[str, str]:
    """竞彩判决页与日报站：{编号: 一块 HTML}。读数出错 → 空字典（页面写「缺」，不拦整页）。"""
    try:
        shapes = ms.for_day(data_dir, day)
        return {code: figure({"shapes": shapes}, code, *shapes["names"][code]) for code in shapes["rows"]}
    except Exception:          # noqa: BLE001  只展示
        return {}


def day_lines(data_dir, day: str) -> list[str]:
    """竞彩初判包、当日报告的文字版（Markdown 行）；两队都没有读数的场并成一行。空板面 → []。"""
    try:
        shapes = ms.for_day(data_dir, day)
    except Exception:          # noqa: BLE001  只展示
        return ["", "### 比赛形状（象限，只作参考）", "", "- 缺（读数没取出来）"]
    lines, none, live = [], [], []
    for code, pair in shapes["rows"].items():
        names = dict(zip(("home", "away"), shapes["names"][code], strict=True))
        if not any(pair.values()):
            none.append(f"{code} {names['home']}-{names['away']}")
            continue
        lines.append(f"- {code} {_reading(pair, names)}")
        live += [names[side] for side, _ in SIDES if (pair[side] or {}).get("live")]
    if none:
        lines.append(f"- 缺（两队都没有读数）：{'、'.join(none)}")
    return ["", "### 比赛形状（象限，只作参考）", "", *lines, "", f"> {_caveats(live)}。坐标图在判决页。"] if lines else []
