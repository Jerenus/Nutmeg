# ruff: noqa: E501  （HTML 模板一行一个元素，不折行）
"""分析包首页的换法表与洞卡的「和终审是否一致」一列（Jun 2026-12-25「把换法表和洞卡那一列的版式补上」）。

只排版：两张表都由终审会话写进旁车，本模块不判、不算概率。没写这两个字段的期整块不出，页面不变。

- `final.swaps`：首发变动时每张票怎么换 {`at`, `by`, `source`, `price`（概率用的哪一刻的价）, `tickets`（票名列表）,
  `notes`（表后的说明）, `rows`: [{`no`, `when`（触发条件）, `ask`（true＝触发时先问 Jun，不照表自动换）,
  `options`: [{`name`（写法名，只有一种写法时可缺）, `changes`: {票名: 怎么换}, `p`: {票名: 换后的全对概率}（没给的不写）,
  `any`（至少中一张；没给写 null）, `pact`（守/破）, `pact_why`}]}]}。
- `final.hole_compare`：洞卡和终审对照 {`at`, `by`, `source`, `note`, `rows`: [{`no`, `card`（洞卡读到的洞）,
  `final`（终审 T1 读到的洞）, `same`（布尔，照抄留痕）}]}。面的对照由页面拿洞卡「所以」的面与终审判断面
  （`t3.choice`，A/a/B/b 档取 `t2.face`）直接比，不另写字段。
"""
from __future__ import annotations

import html

e = html.escape

PACTS = ("守", "破")
_CN = {"3": "主胜", "1": "平", "0": "客胜"}

CSS = """
.swp-ask{display:inline-block;font-size:12.5px;font-weight:700;color:var(--bg);background:var(--hit);border-radius:3px;padding:1px 7px;margin-top:4px}
table.swp tr.ask td{background:var(--hit-soft)}
table.swp tr.ask td.when{border-left:4px solid var(--hit)}
table.swp td.num{white-space:nowrap;font-variant-numeric:tabular-nums}
table.swp .broke,.hc-diff{color:var(--hit);font-weight:700}
.swp-notes{margin:8px 0 18px;padding-left:1.2em;max-width:78ch}
.hc-cmp{margin-top:3px}
@media (max-width:640px){
  table.swp thead{display:none}
  table.swp tr{display:block;padding:8px 0;border-bottom:1px solid var(--line)}
  table.swp td{display:block;position:relative;border:0;padding:4px 8px 4px 7em}
  table.swp td::before{content:attr(data-l);position:absolute;left:8px;width:6em;color:var(--muted);font-size:12.5px}
  table.swp td.num{white-space:normal}
}
"""


def _md(x) -> str:
    from nutmeg.decision.packet_page import inline_md  # packet_page 在模块级引本模块，只能晚引

    return inline_md(x)


def _dicts(x) -> list[dict]:
    return [r for r in x if isinstance(r, dict)] if isinstance(x, list) else []


def _block(final, key: str) -> dict | None:
    block = final.get(key) if isinstance(final, dict) else None
    return block if isinstance(block, dict) and _dicts(block.get("rows")) else None


def css(final) -> str:
    return CSS if _block(final, "swaps") or _block(final, "hole_compare") else ""


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _pct(x) -> str:
    return f"{x * 100:.2f}%" if _num(x) else "—"


def _tickets(block: dict) -> list[str]:
    return [str(t) for t in block.get("tickets") or []]


def _probs(o: dict, tickets: list[str]) -> list[str]:
    p = o.get("p") if isinstance(o.get("p"), dict) else {}
    return [f"{t} {_pct(p[t])}" for t in tickets if _num(p.get(t))]


def _pact(o: dict) -> str:
    return str(o.get("pact") or "缺") + (f"（{o['pact_why']}）" if o.get("pact_why") else "")


def render_swaps(final) -> str:
    """首页换法表：排在终审三张票之后。先问 Jun 的几行加底色和标签。"""
    block = _block(final, "swaps")
    if block is None:
        return ""
    tickets, trs = _tickets(block), []
    for r in _dicts(block["rows"]):
        ask, options = r.get("ask") is True, _dicts(r.get("options"))
        for i, o in enumerate(options):
            when = ""
            if i == 0:
                span = f' rowspan="{len(options)}"' if len(options) > 1 else ""
                tag = '<br><span class="swp-ask">先问 Jun，不自动换</span>' if ask else ""
                when = f'<td class="when" data-l="触发条件"{span}><b>场 {e(str(r.get("no") or "-"))}</b> {_md(r.get("when"))}{tag}</td>'
            changes = o.get("changes") if isinstance(o.get("changes"), dict) else {}
            name = f'<b>{e(str(o["name"]))}</b>' if o.get("name") else "—"
            trs.append(f'<tr class="{"ask" if ask else ""}">{when}<td data-l="写法">{name}</td>'
                       + "".join(f'<td data-l="{e(t)}">{_md(changes.get(t)) or "缺"}</td>' for t in tickets)
                       + f'<td class="num" data-l="换后全对">{"<br>".join(e(x) for x in _probs(o, tickets)) or "—"}</td>'
                       f'<td class="num" data-l="至少中一张">{_pct(o.get("any"))}</td>'
                       f'<td data-l="本期承诺"{" class=broke" if o.get("pact") == "破" else ""}>{e(_pact(o))}</td></tr>')
    heads = ["触发条件", "写法", *tickets, "换后全对", "至少中一张", "本期承诺"]
    notes = "".join(f"<li>{_md(n)}</li>" for n in block.get("notes") or [])
    lead = "；".join(str(x) for x in (block.get("price"), f"写于 {block['at']}" if block.get("at") else "") if x)
    return (f'<h3 id="swaps">首发变动时怎么换</h3><p class="sub">{e(lead)}</p>'
            f'<div class="fn-wrap"><table class="fn swp"><thead><tr>{"".join(f"<th>{e(h)}</th>" for h in heads)}</tr></thead>'
            f'<tbody>{"".join(trs)}</tbody></table></div>'
            + (f'<ul class="swp-notes">{notes}</ul>' if notes else ""))


def ask_decisions(final) -> list[dict]:
    """换法表里「先问 Jun」的行，写成决策卡 `decisions` 的形状（q / matches / options）。"""
    block = _block(final, "swaps")
    if block is None:
        return []
    tickets, out = _tickets(block), []
    for r in _dicts(block["rows"]):
        if r.get("ask") is not True:
            continue
        options = []
        for o in _dicts(r.get("options")):
            changes = o.get("changes") if isinstance(o.get("changes"), dict) else {}
            bits = [f"{t} {changes[t]}" for t in tickets if changes.get(t)]
            bits += ["全对 " + "、".join(probs)] if (probs := _probs(o, tickets)) else []
            bits += [f"至少中一张 {_pct(o.get('any'))}", f"承诺{_pact(o)}"]
            options.append({"label": o.get("name") or "换法", "effect": "；".join(bits)})
        out.append({"q": f"场 {r.get('no')}：{r.get('when')}，怎么换？", "matches": [str(r.get("no"))],
                    "options": options})
    return out


def _by_no(rows) -> dict[str, dict]:
    return {str(r.get("no")): r for r in _dicts(rows)}


def _faces(x) -> str | None:
    x = str(x or "")
    return "".join(f for f in "310" if f in x) if x and set(x) <= set("310") else None


def judged_face(final: dict, no: str) -> str | None:
    """终审判断面：C/D 档 `t3.choice`，A/a/B/b 档 `t2.face`。"""
    return (_faces(_by_no(final.get("t3")).get(no, {}).get("choice"))
            or _faces(_by_no(final.get("t2")).get(no, {}).get("face")))


def _face_line(card: str | None, judged: str | None) -> str:
    if not card or not judged:
        return f'面：缺（洞卡 {card or "缺"}，终审 {judged or "缺"}）'
    if card == judged:
        return f"面：一致（{card}）"
    more = [_CN[f] for f in judged if f not in card]
    less = [_CN[f] for f in card if f not in judged]
    diff = "，".join(x for x in (f"终审多{'、'.join(more)}" if more else "", f"终审少{'、'.join(less)}" if less else "") if x)
    return f'<span class="hc-diff">面：不一致</span>（洞卡 {card}，终审 {judged}：{diff}）'


def compare_cell(final, row: dict) -> str | None:
    """洞卡逐场表「和终审是否一致」一格；没写 `hole_compare` 的期返回 None（这一列不出）。"""
    block = _block(final, "hole_compare")
    if block is None:
        return None
    r = _by_no(block["rows"]).get(str(row["no"]))
    if r is None:
        hole = "洞：缺"
    elif r.get("same") is True:
        hole = f'洞：一致（{_md(r.get("final"))}）'
    else:
        hole = (f'<span class="hc-diff">洞：不一致</span><br>洞卡 {_md(r.get("card"))}'
                f'<br>终审 {_md(r.get("final"))}')
    card = _faces(row.get("default")) or _faces(row.get("sfc_default"))
    return f'<div>{hole}</div><div class="hc-cmp">{_face_line(card, judged_face(final, str(row["no"])))}</div>'


def compare_line(final, rows: list[dict]) -> str:
    """逐场表前一行：哪几场洞不一致、哪几场面不一致。"""
    block = _block(final, "hole_compare")
    if block is None:
        return ""
    holes = [str(r.get("no")) for r in _dicts(block["rows"]) if r.get("same") is False]
    faces = []
    for r in rows:
        card = _faces(r.get("default")) or _faces(r.get("sfc_default"))
        judged = judged_face(final, str(r["no"]))
        if card and judged and card != judged:
            faces.append(str(r["no"]))
    say = [f"{what}不一致 {len(nos)} 场" + (f"（{'、'.join(nos)}）" if nos else "")
           for what, nos in (("洞", holes), ("面", faces))]
    return f'<p class="sub"><b>和终审对照：{"；".join(say)}。</b>{_md(block.get("note"))}</p>'


def errors(final: dict) -> list[str]:
    """`packet-check` 用：两个字段都可选；写了结构不对报错。"""
    out = []
    swaps = final.get("swaps")
    if swaps is not None:
        if _block(final, "swaps") is None or not _tickets(swaps):
            out.append("final.swaps 要写 {at, price, tickets, notes, rows: [...]}，tickets 与 rows 至少一项（没有就别写这个字段）")
        else:
            names = set(_tickets(swaps))
            for i, r in enumerate(swaps["rows"], 1):
                at = f"final.swaps 第 {i} 行"
                if not isinstance(r, dict) or not str(r.get("when") or "").strip() or not _dicts(r.get("options")):
                    out.append(f"{at}要写 when 与 options")
                    continue
                if not isinstance(r.get("ask"), bool):
                    out.append(f"{at} ask 只能是 true/false")
                for o in _dicts(r["options"]):
                    changes = o.get("changes") if isinstance(o.get("changes"), dict) else {}
                    if set(changes) != names or not all(str(v or "").strip() for v in changes.values()):
                        out.append(f"{at} changes 要给每张票各写一句（{'、'.join(_tickets(swaps))}）")
                    if o.get("pact") not in PACTS:
                        out.append(f"{at} pact 只能是 守/破")
                    p = o.get("p") if isinstance(o.get("p"), dict) else {}
                    if not set(p) <= names or not all(
                            _num(x) and 0 <= x <= 1 for x in [*p.values(), *([o["any"]] if o.get("any") is not None else [])]):
                        out.append(f"{at} p、any 要写 0 到 1 的数，p 按票名写")
    cmp_ = final.get("hole_compare")
    if cmp_ is not None:
        if _block(final, "hole_compare") is None:
            out.append("final.hole_compare 要写 {at, source, rows: [...]}，rows 至少一行（没有就别写这个字段）")
        else:
            for i, r in enumerate(cmp_["rows"], 1):
                if (not isinstance(r, dict) or not isinstance(r.get("same"), bool)
                        or not all(str(r.get(k) or "").strip() for k in ("no", "card", "final"))):
                    out.append(f"final.hole_compare 第 {i} 行要写 no、card、final 与 same（true/false）")
    return out
