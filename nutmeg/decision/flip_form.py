# ruff: noqa: E501  （说明与备注一行一句，不折行）
"""按翻车形式盖双（Jun 2026-12-18）：只展示、只计数，不改默认动作、票形对照与初稿 D0。

Jun 12-18：每场先看优势队，再按研究信号判「翻车级别」（会不会翻）和「翻车形式」（翻成平还是翻成负），
用来决定双选盖平还是盖翻。现行票面规则不改——双选仍排价格最小面；这里只把另一种盖法摆出来、逐期记账：

- **价格法 A**：留热门 + 价格次面，排价格最小面（现行规则）。
- **翻车形式法 B**：留热门 + 研究翻车面（旁车 `flip`「→」后写的面），排另一面。

翻车面就是价格次面时两法相同；翻车面写了两个不同的面、没写、或写的是热门面 → B 判不了（记缺，不猜）。
价取 legs-base `fair` 比例去水（`packet_merged.price_of`，与 `upset_shape` 和其余机械计数同一份），
没有再用行上的 `market`。热门＝价最大面，平局最大不算热门，不比。

回测（26152–26185，`experiments/flip_form_backtest.py`，报告 `.nutmeg-data/reports/2026-12-18-flip-form-backtest.md`）：
实际双选 273 格里两法只在 34 格不同，B 比 A 少活 3 格 [−9.5, +3.5]，分不出高下。所以先只展示与计数。

- 逐场卡：每场有热门的场都写两法各盖哪面；默认是双且 B 与默认不同时，再写对全对的影响（`card_line`）。
- 期计数账（Jun 2026-12-18 同日再定「放宽到所有有热门的场」）：每场有热门的场都按两法各记一次，不管默认是单、
  双还是丢——`flip_form.cover`＝两法不同格里 B 活 / 格，`flip_form.price`＝同一批格 A 活 / 格（对照），
  `flip_form.same`＝两法相同格活 / 格（单独计数）；都带市场预期；`FLIP_FORM_FROM` 起记，旧期不回填（`tallies`）。
- 读数门槛（Jun 2026-12-18）：第一次读数要攒满 `READ_AT_CELLS` 个两法不同格；之前 `retro tally show` 与
  `retro loop` 只显示进度 n/100，不出胜负（`issue_tallies.READ_AT_N` / `BLIND_PREFIXES`）。
"""
from __future__ import annotations

from nutmeg.decision.packet_merged import fav_face, price_of
from nutmeg.decision.upset_shape import written_faces

FLIP_FORM_FROM = 26187
"""期计数账 `flip_form.*` 从这一期起记（Jun 2026-12-18「从 26187 起记」）；更早的期不回填。"""
READ_AT_CELLS = 100
"""第一次读数门槛：累计两法不同格（`flip_form.cover` 的格数）满 100（Jun 2026-12-18）。"""
FACES = "310"
FACE_CN = {"3": "主", "1": "平", "0": "客"}
_NA_WHY = {"two": "翻车面写了两个面", "none": "翻车面没写面", "fav": "翻车面写的是热门面",
           "no_fav": "平局为模态，没有热门", "no_price": "价缺"}


def _order(faces) -> str:
    return "".join(f for f in FACES if f in faces)


def _price(row: dict, leg: dict | None) -> list[float] | None:
    m = row.get("market") if isinstance(row.get("market"), dict) else {}
    page = [m.get(k) for k in FACES]
    return price_of(leg, page if all(isinstance(x, (int, float)) for x in page) else None)


def cover(row: dict, leg: dict | None) -> dict:
    """一场的两种盖法 → {state: same / differ / na, why, fav, p {面: 百分}, price_keep, price_drop,
    flip, keep, drop, default_keep}。不管默认是单、双还是丢都算（2026-12-18 放宽）；`default_keep`
    只在默认是双时有值。`keep` / `drop` 是 B 的留面与排面（na 时为 None）。"""
    default = str(row.get("default") or "")
    is_double = len(default) == 2 and set(default) <= set(FACES)
    price = _price(row, leg)
    base = {"default_keep": _order(default) if is_double else None, "fav": None, "p": None,
            "price_keep": None, "price_drop": None, "flip": None, "keep": None, "drop": None}
    if not price:
        return {**base, "state": "na", "why": _NA_WHY["no_price"]}
    by_face = dict(zip(FACES, price, strict=True))
    fav = fav_face(price)
    if fav is None:
        return {**base, "p": by_face, "state": "na", "why": _NA_WHY["no_fav"]}
    second, low = sorted((f for f in FACES if f != fav), key=lambda f: -by_face[f])
    got = {**base, "fav": fav, "p": by_face, "price_keep": _order(fav + second), "price_drop": low}
    wf = written_faces(row.get("flip"))
    if len(wf) != 1 or wf[0] == fav:
        why = "two" if len(wf) > 1 else "none" if not wf else "fav"
        return {**got, "state": "na", "why": _NA_WHY[why]}
    flip = wf[0]
    drop = next(f for f in FACES if f not in (fav, flip))
    return {**got, "flip": flip, "keep": _order(fav + flip), "drop": drop,
            "state": "same" if flip == second else "differ", "why": ""}


def _ticket(packet: dict, no: str, keep: str) -> tuple[str, float] | None:
    """含这一场、且这一场写的正是 `keep` 的票（推荐票优先，再主形）→ (名, 全对 P)。"""
    for key, name in (("pick", "推荐票"), ("main_shape", "主形")):
        t = packet.get(key) if isinstance(packet.get(key), dict) else {}
        faces = t.get("faces") if isinstance(t.get("faces"), dict) else {}
        if _order(str(faces.get(no) or "")) == keep and isinstance(t.get("p"), (int, float)):
            return name, float(t["p"])
    return None


def card_line(row: dict, leg: dict | None, packet: dict | None = None) -> str | None:
    """逐场卡默认动作下的一行（纯文字，调用方转义）：每场有热门的场都写两法各盖哪面。

    两法不同：「价格法 双XY（排某 p）｜翻车形式 双XZ（排某 q）」；默认是双、且 B 与默认的双不同时，
    再写这一格全对乘几，推荐票（或主形）里这一场正是默认的双时写那张票的全对 P 从多少变成多少。
    两法相同写一次；判不了写缺与原因，价格法照写。只展示，不改默认与票。没有价 → None。"""
    c = cover(row, leg)
    p = c["p"]
    if p is None:
        return None
    if c["fav"] is None:
        return f"两种盖法：不比（{c['why']}）"

    def double(keep: str, drop: str) -> str:
        return f"双 {keep}（排{FACE_CN[drop]} {p[drop]:.1f}）"

    price = f"价格法 {double(c['price_keep'], c['price_drop'])}"
    if c["state"] == "na":
        return f"两种盖法：{price}｜翻车形式 缺（{c['why']}）"
    if c["state"] == "same":
        return f"两种盖法相同：{double(c['keep'], c['drop'])}"
    text = f"两种盖法：{price}｜翻车形式 {double(c['keep'], c['drop'])}"
    now_keep = c["default_keep"]
    if now_keep and now_keep != c["keep"]:
        now = sum(p[f] for f in now_keep)
        ratio = sum(p[f] for f in c["keep"]) / now if now else None
        if ratio is not None:
            text += f"；默认双 {now_keep} 换成翻车形式，这一格全对 ×{ratio:.3f}"
            hit = _ticket(packet or {}, str(row.get("no")), now_keep)
            if hit:
                name, tp = hit
                text += f"，{name}全对 {tp * 100:.2f}% → {tp * ratio * 100:.2f}%"
    pick = (packet or {}).get("pick") if isinstance((packet or {}).get("pick"), dict) else {}
    if _order(str((pick.get("faces") or {}).get(str(row.get("no"))) or "")) == c["keep"]:
        text += "（推荐票这一场已是翻车形式的盖法）"
    return text


def tallies(issue: str, packet: dict, legs: dict, results: list[str], *, source: str) -> list[dict]:
    """期计数账三项（`issue_tallies.record` 的参数字典，由调用方套 `record`）。每场有热门的场都算，
    不管默认是单、双还是丢（2026-12-18 放宽）：
    - `flip_form.cover`＝两法不同格里 B 活 / 格，`flip_form.price`＝同一批格 A 活 / 格（对照）；
    - `flip_form.same`＝两法相同格活 / 格（单独计数）。
    `expected` 是各自留面的市场概率之和。一项没有格 → 记 0/0 并写明（期数照算）。判不了的场写进
    `flip_form.cover` 的备注；默认是双的格在备注里标「双选」。作废场不计。
    `FLIP_FORM_FROM` 以前 / 开奖串不是 14 场 → []。"""
    from nutmeg.decision.zucai_official import VOID

    if not str(issue).isdigit() or int(issue) < FLIP_FORM_FROM or len(results) != 14:
        return []
    legs = legs if isinstance(legs, dict) else {}
    differ, same, na = [], [], []
    for row in packet.get("rows") or []:
        if not isinstance(row, dict) or not str(row.get("no", "")).strip().isdigit():
            continue
        no = str(int(str(row["no"]).strip()))
        if int(no) > len(results) or results[int(no) - 1] == VOID:
            continue
        c = cover(row, legs.get(no) or legs.get(str(row["no"])))
        cell = (no, c, results[int(no) - 1])
        if c["state"] == "differ":
            differ.append(cell)
        elif c["state"] == "same":
            same.append(cell)
        else:
            na.append(f"{no}（{c['why']}）")

    def one(no, c, opened, keep) -> str:
        tag = "·双选" if c["default_keep"] else ""
        return f"{no}{tag} 双{keep} 开{opened}{'✓' if opened in keep else '✗'}"

    def rec(counter: str, cells: list, key: str, empty: str, extra: str = "") -> dict:
        hits = sum(opened in c[key] for _, c, opened in cells)
        exp = sum(sum(c["p"][f] for f in c[key]) / 100 for _, c, _ in cells)
        note = ("、".join(one(no, c, opened, c[key]) for no, c, opened in cells)
                + f"；市场预期 {exp:.2f}") if cells else empty
        return {"counter": counter, "hits": hits, "total": len(cells),
                "expected": exp if cells else None, "note": note + extra, "source": source}

    tail = f"；判不了 {'、'.join(na)}" if na else ""
    a = sum(opened in c["price_keep"] for _, c, opened in differ)
    vs = f"；价格法活 {a}/{len(differ)}" if differ else ""
    return [rec("flip_form.cover", differ, "keep", "本期没有两法不同的格", vs + tail),
            rec("flip_form.price", differ, "price_keep", "本期没有两法不同的格"),
            rec("flip_form.same", same, "price_keep", "本期没有两法相同的格")]
