"""足彩分析包页的「洞卡」：页首一张 14 行的表，每场只回答谁有洞、洞在哪、价进去没有、所以怎么排
（2026-12-12 Jun 拍板固定成默认格式，照 26183 试用版；完整分析包留在下面当底稿，一段不删）。
2026-12-14 起排在首页第三块（难度、推荐票之后，推荐票就是在洞卡骨架上出的）；顶上不再放「机器默认
空仓」的大字结论框，规则 a 的许可单条数与理由照写一行（`packet_page` 负责首页顺序与「底稿」分隔条）。

只读旁车 `<期>-packet.json` 每一行已有的字段：`hole`（洞位·单位·价态）、`card.gaps`（两队缺阵）、
`flip`（弱方·标签·价态·机制 → 面(系统 P)）、`market`、`tier`、`edge_down`、`default`、`k`/`n`、
`flags`。缺的格写「缺」，不补数、不算概率；「洞卡读法」那一句是把下面第 2 条归纳机械地套在
`default` 与 `flip` 的面上，只展示，不改默认动作（双选盖哪面仍按死门 P，分家时两边都写、Jun 定）。
"""
# ruff: noqa: E501  （HTML 模板一行一个元素，不折行）
from __future__ import annotations

import html
import re

from nutmeg.decision import packet_swaps

e = html.escape

_FACE_WORD = {"3": "主胜", "1": "平", "0": "客胜"}
_FACE_AT = {"3": 0, "1": 1, "0": 2}
_SHORT = {"3": "主", "1": "平", "0": "客"}
_SIDES = ("锚方", "弱方", "两边")
_FLIP = re.compile(r"^(?P<who>[^·]+)·(?P<label>[^·]+)·(?P<priced>[^·]+)·(?P<how>.*?)\s*→\s*(?P<face>[310])\s*[（(](?P<p>[\d.]+)[)）]")

# 顶上的归纳：常量文案，出处写在每条后面；本页不为它们算任何数。
RULES = (
    ("价内的洞不改票",
     "洞已经在赔率里：「真实·价内」是研究信心已在价里，不是额外的翻车概率。双选照价格排掉最小面。",
     "出处：.claude/commands/zucai-packet.md「价内读法」（F19）"),
    ("未价的洞只往弱方加一面，不翻单",
     "洞在热门身上、市场还没动：双选把洞指向的那一面盖上，单不翻成另一面。洞不在热门就不动。",
     "出处：Jun 2026-12-12 洞卡定稿；双选盖哪面仍按死门 P，与洞卡分家时两边都写、Jun 定（zucai-packet.md「翻车面读法」）"),
    ("B/b 档没有否决项才单",
     "否决项三条：①–⑤ 全不成立（底部格）、锚方 fail、预警 ≥2（锚方 fail / 崩塌候选 / 轮换窗口任两项）；"
     "没有否决的按市场 P 从高到低取主形要的条数，许可单不够本板型要的条数，规则 a 不出票。A 档仍按条件 ≥4/5。"
     "26184 及以前的包按条数口径（≥4/5）。",
     "出处：RULEBOOK 规则 a（2026-12-14 Jun 拍板改否决项）；代码 packet_doc.licence"),
    ("热门带 60–80 别丢热门面",
     "这一档热门历史上实开高于市场（F10 前瞻成立，n=150，CI[+3.1,+16.5]），未 deploy，只作参考。",
     "出处：RULEBOOK「事前登记待检验」F10；docs/ARCHITECTURE.md F10 行"),
    ("排平的双约四分之一会死在平局",
     "只有洞指向弱方赢球时，才值得拿平局去换。",
     "出处：Jun 2026-12-12 洞卡试用版（26183）；仓库里还没有对应的回测文件，本页不算这个数"),
)


def hole_parts(hole) -> dict:
    """`hole` 字段 →（洞位、写的是谁、单位、价态、价态附注）。认不出的部分写 None，不猜。

    洞位认三种写法：锚方/弱方/两边；「无」「无洞」「无新洞」开头记无洞；第一段写的是「主队」「客队」
    或队名（26184 起见过）时洞位留空、原文放在 `who`，由页面按队名对到哪一队。"""
    text = str(hole or "").strip()
    if not text:
        return {"side": None, "who": None, "unit": None, "priced": None, "note": None}
    none = re.match(r"无(?:新洞|洞)?(?=$|[·（(\s])", text)
    if none:
        rest = text[none.end():].strip()
        segs = [x for x in rest.lstrip("·").split("·")] if rest.startswith("·") else []
        priced = next((m.group(1) for x in segs if (m := re.match(r"(价内|未价)", x))), None)
        note = rest.strip("（）() ") if rest[:1] in "（(" else None
        return {"side": "无洞", "who": None, "unit": None, "priced": priced, "note": note or None}
    segs = text.split("·")
    side = segs[0] if segs[0] in _SIDES else None
    who = None
    if side is None and len(segs) > 1 and not re.match(r"(价内|未价)", segs[0]):
        who = segs[0]
    priced, note, unit = None, None, []
    for seg in segs[1:] if (side or who) else segs:
        hit = re.match(r"(价内|未价)\s*(.*)$", seg)
        if hit and priced is None:
            priced, note = hit.group(1), hit.group(2).strip("（）() ") or None
        else:
            unit.append(seg)
    return {"side": side, "who": who, "unit": "·".join(unit) or None, "priced": priced, "note": note}


def flip_parts(flip) -> dict | None:
    hit = _FLIP.match(str(flip or "").strip())
    return hit.groupdict() if hit else None


def _team_lines(gaps, home: str, away: str) -> tuple[str | None, str | None, list[str]]:
    """`card.gaps` 按「；」拆成句，按队名归到主、客；两句里只认出一句时另一句归另一队；
    认不出的句子原样放在「另」里，不硬归。"""
    clauses = [c.strip() for c in re.split(r"[；;]", str(gaps or "")) if c.strip()]

    def needles(name: str) -> set[str]:
        return {name, name[:3]} if len(name) > 3 else {name}      # 期次文件的长队名取前三字

    def owner(clause: str) -> str | None:
        at = {side: min((clause.find(n) for n in needles(name) if n in clause), default=-1)
              for side, name in (("home", home), ("away", away)) if name}
        at = {k: v for k, v in at.items() if v >= 0}
        return min(at, key=at.get) if at else None

    owners = [owner(c) for c in clauses]
    if len(clauses) == 2 and owners.count(None) == 1:
        known = next(o for o in owners if o)
        owners = [o or ("away" if known == "home" else "home") for o in owners]
    lines: dict[str, list[str]] = {"home": [], "away": []}
    rest = []
    for c, o in zip(clauses, owners, strict=True):
        (lines[o] if o else rest).append(c)
    return ("；".join(lines["home"]) or None, "；".join(lines["away"]) or None, rest)


def _faces_of(default) -> str | None:
    d = str(default or "")
    return d if d and set(d) <= set("310") else None


def _order(faces: str) -> str:
    return "".join(f for f in "310" if f in faces)


def card_reading(r: dict, p: list[float] | None) -> str | None:
    """第 2 条归纳套到这一行：洞在锚方（或两边）且未价、冷门路径的面没被默认盖住时，
    返回洞卡读法的票面（单 → 加一面成双；双 → 留最大面、另一面换成冷门路径的面）。其余 None。"""
    hp, fp, faces = hole_parts(r.get("hole")), flip_parts(r.get("flip")), _faces_of(r.get("default"))
    priced = "未价" if "洞未价" in (r.get("flags") or []) else hp["priced"]
    if priced != "未价" or hp["side"] not in ("锚方", "两边") or not fp or not faces or not p:
        return None
    flip = fp["face"]
    if flip in faces or len(faces) == 3:
        return None
    if len(faces) == 1:
        return _order(faces + flip)
    top = max("310", key=lambda f: p[_FACE_AT[f]])
    return _order(top + flip) if top in faces else None


def _top_face(p: list[float] | None) -> str:
    if not p:
        return "最大面 缺"
    f = max("310", key=lambda x: p[_FACE_AT[x]])
    return f"{_SHORT[f]} {p[_FACE_AT[f]]:.1f}"


def _so(r: dict, p: list[float] | None) -> tuple[str, str | None]:
    """「所以」一格：默认动作原样（单/双、排哪面、许可几条），加洞卡读法（若与默认不同）。"""
    from nutmeg.decision.packet_doc import licence_of

    default, faces = r.get("default"), _faces_of(r.get("default"))
    tier, k, n = r.get("tier"), r.get("k"), r.get("n")
    lic = licence_of(r)
    veto = lic["rule"] == "veto" and tier in ("B", "b")
    kn = lic["label"] if veto else (f"{k}/{n}" if k is not None and n else None)
    if default == "丢":
        sfc = _faces_of(r.get("sfc_default"))
        text = "丢" + (f"（胜负彩 {sfc}）" if sfc else "")
    elif not faces:
        text = str(default) if default else "缺"
    elif len(faces) == 1:
        if veto:
            text = f"单 {faces}（{'许可' if lic['licensed'] else '不许可'}：{kn}）"
        else:
            word = "许可" if lic["licensed"] else "不许可"
            text = f"单 {faces}（{word}{' ' + kn if kn else ''}）"
    elif len(faces) == 2:
        drop = "".join(f for f in "310" if f not in faces)
        cover = r.get("cover_if_double") if isinstance(r.get("cover_if_double"), dict) else {}
        drop_p = cover.get("drop_p") if str(cover.get("drop")) == drop else None
        text = f"双 {_order(faces)}，排{_FACE_WORD[drop]}" + (
            f"（{drop_p:.1f}）" if isinstance(drop_p, (int, float)) else "")
        if veto:
            text += "，不单（" + ("没有否决项，可单" if lic["licensed"] else kn) + "）"
        elif tier in ("A", "B", "b"):
            text += f"，不单（{kn or '条件缺'}）"
    else:
        text = "包"
    return text, card_reading(r, p)


def _row(r: dict, m: dict, fatigue: dict | None = None, final=None) -> tuple[str, dict]:
    no = r["no"]
    p = m.get("p")
    home, _, away = m["name"].partition("-")
    tier = str(r.get("tier") or "缺") + ("↓" if r.get("edge_down") else "")
    hp = hole_parts(r.get("hole"))
    priced = "未价" if "洞未价" in (r.get("flags") or []) else hp["priced"]
    fp = flip_parts(r.get("flip"))
    gaps = (r.get("card") or {}).get("gaps") if isinstance(r.get("card"), dict) else None
    h_line, a_line, rest = _team_lines(gaps, home, away)
    anchor = None if not p else ("home" if p[0] >= p[2] else "away")
    side_of = {"home": "锚方" if anchor == "home" else "弱方" if anchor else "",
               "away": "锚方" if anchor == "away" else "弱方" if anchor else ""}
    hole_at = {"锚方": {anchor}, "弱方": {"home", "away"} - {anchor}, "两边": {"home", "away"}}.get(
        hp["side"] or "", set())
    if hp["who"]:                                   # 「主队·防线」「米兰·中场插上」：按写的是谁对队
        hole_at = {"home"} if hp["who"] == "主队" else {"away"} if hp["who"] == "客队" else {
            w for w, name in (("home", home), ("away", away))
            if name and (name in hp["who"] or hp["who"] in name)}

    def team(which: str, name: str, line: str | None) -> str:
        mark = '<span class="hc-at">洞</span>' if which in hole_at else ""
        role = f"（{side_of[which]}）" if side_of[which] else ""
        return (f'<div class="hc-team"><b>{e(name)}</b>{e(role)}{mark}：'
                f'{e(line) if line else "缺"}</div>')

    where = "·".join(x for x in (hp["side"] or hp["who"], hp["unit"]) if x) or "缺"
    where_html = (f'<div class="hc-where">洞在 <b>{e(where)}</b>'
                  + (f'<span class="sub">（{e(hp["note"])}）</span>' if hp["side"] == "无洞" and hp["note"] else "")
                  + "</div>")
    holes = where_html + team("home", home, h_line) + team("away", away, a_line) + "".join(
        f'<div class="hc-team sub">另：{e(x)}</div>' for x in rest)
    price = ('<b class="hc-un">未价</b>' if priced == "未价" else e(priced) if priced
             else ("—" if hp["side"] == "无洞" else "缺"))      # 无洞而写了价内的照写
    if priced and hp["note"] and hp["side"] != "无洞":
        price += f'<div class="sub">{e(hp["note"])}</div>'
    path = (f'{e(fp["who"])}·{e(fp["label"])}：{e(fp["how"])} → <b>{e(fp["face"])} {_FACE_WORD[fp["face"]]}</b>'
            if fp else e(str(r.get("flip"))) if r.get("flip") else "缺")
    if (fatigue or {}).get("state") == "yes":         # 翻车两步成立（2026-12-15，只展示）
        path += (f'<div class="hc-un">翻车两步成立：热门疲劳 高（{e("、".join(fatigue["fav"]["signals"]))}）'
                 f'× 对手能抓 {e(fatigue["exploit"]["label"])}</div>')
    elif (fatigue or {}).get("state") and fatigue.get("yes") is None:   # 可能成立、缺数据（12-15 晚）
        miss = fatigue["fav"]["missing"] + fatigue["exploit"]["missing"]
        path += f'<div class="sub">翻车两步 缺（缺{e("、".join(miss) or "数据")}）</div>'
    so, alt = _so(r, p)
    flags = [str(f) for f in r.get("flags") or []]
    tags = "".join(f'<span class="tag">{e(f)}</span>' for f in flags if f.startswith("热门带"))
    so_html = f'<b>{e(so)}</b>{tags}' + (
        f'<div class="hc-un">洞卡读法：双 {e(alt)}（与默认分家，Jun 定）</div>' if alt else "")
    cmp_cell = packet_swaps.compare_cell(final, r)
    cmp_html = f'<td data-l="和终审一致吗">{cmp_cell}</td>' if cmp_cell is not None else ""
    cls = "drop" if r.get("default") == "丢" else ""
    cls += " un" if priced == "未价" else ""
    html_row = (f'<tr class="{cls.strip()}"><td class="hc-no" data-l="场">{e(no)}</td>'
                f'<td data-l="对阵 · 档 · 最大面"><a href="#m{e(no)}">{e(home)} <i>对</i> {e(away)}</a>'
                f'<div class="sub">{e(tier)} 档 · {e(_top_face(p))}</div></td>'
                f'<td data-l="谁有洞、洞在哪">{holes}</td><td data-l="价">{price}</td>'
                f'<td data-l="冷门路径指向">{path}</td><td data-l="所以">{so_html}</td>{cmp_html}</tr>')
    return html_row, {"priced": priced, "side": hp["side"], "alt": alt,
                      "label": f"{no} {(away if anchor == 'away' else home) if anchor else m['name']}"}


def render_card(view: dict, matches: dict[str, dict]) -> str:
    """页首洞卡一节。`matches` 是每场的 {name, p}（与一览同一个取价顺序）。"""
    from nutmeg.decision.packet_doc import licensed_single

    rows = view["packet"]["rows"]
    if not rows:
        return ('<section id="hole" class="hole"><h2>洞卡</h2><p class="notice">旁车里没有决策表的行，'
                "洞卡出不来。</p></section>")
    from nutmeg.decision.fatigue_upset import of_view
    from nutmeg.decision.packet_merged import fav_face

    final = view["packet"].get("final")
    cmp_line = packet_swaps.compare_line(final, rows)      # 26189 起；没写对照的期这一列不出
    cmp_head = "<th>和终审是否一致</th>" if cmp_line else ""
    built = [_row(r, matches[r["no"]], of_view(view, r, fav_face(matches[r["no"]].get("p"))), final)
             for r in rows]
    info = [x for _, x in built]
    none = sum(1 for x in info if x["side"] == "无洞")         # 每场只归一类：无洞优先
    unpriced = [x["label"] for x in info if x["side"] != "无洞" and x["priced"] == "未价"]
    inside = sum(1 for x in info if x["side"] != "无洞" and x["priced"] == "价内")
    missing = len(info) - len(unpriced) - inside - none
    count = (f"14 场里价内 {inside} 场、未价 {len(unpriced)} 场"
             + (f"（{'、'.join(unpriced)}）" if unpriced else "")
             + (f"、无洞 {none} 场" if none else "") + (f"、价态缺 {missing} 场" if missing else "") + "。")
    if len(rows) != 14:
        count = count.replace("14 场", f"{len(rows)} 场")
    alts = [f"{r['no']}：默认 {r.get('default')} → 洞卡 {x['alt']}"
            for r, x in zip(rows, info, strict=True) if x["alt"]]
    alt_line = ("洞卡读法与默认不同的场：" + "；".join(alts) + "（只展示，票面由 Jun 定）。") if alts \
        else "没有一场的洞卡读法与默认动作不同。"
    default = view["packet"].get("default") or {}
    licensed = sum(1 for r in rows if licensed_single(r))
    band = [r["no"] for r in rows if any(str(f).startswith("热门带") for f in r.get("flags") or [])]
    extra = {2: "", 3: f"本期许可单 {licensed} 条。",
             4: f"本期标热门带的场：{'、'.join(band)}。" if band else "本期没有场标热门带。"}
    rules = "".join(
        f'<li><b>{i} · {e(title)}</b><span>{e(body)}{e(extra.get(i, ""))}</span><small>{e(src)}</small></li>'
        for i, (title, body, src) in enumerate(RULES, 1))
    return f'''<section id="hole" class="hole"><h2>洞卡：谁有洞、洞在哪</h2>
<div class="hc-verdict"><p><b>规则 a：本期许可单 {licensed} 条。</b>{e(str(default.get("reason") or ""))}</p><p>{e(count)}{e(alt_line)}</p></div>
<h3 class="hc-h">归纳</h3><ol class="hc-rules">{rules}</ol>
<h3 class="hc-h">逐场</h3>{cmp_line}
<table class="hc"><thead><tr><th>场</th><th>对阵 · 档 · 最大面</th><th>谁有洞、洞在哪</th><th>价</th><th>冷门路径指向</th><th>所以</th>{cmp_head}</tr></thead>
<tbody>{"".join(h for h, _ in built)}</tbody></table>
<p class="sub">全部取自 {e(view["issue"])}-packet.json 的决策表行（hole、card.gaps、flip、market、tier、default、k/n、flags）；缺的格写「缺」，本节不算概率、不改默认动作。完整分析包在下面，原样保留作底稿。</p>
</section>'''
