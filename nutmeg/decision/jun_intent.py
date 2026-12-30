# ruff: noqa: E501  （HTML 模板一行一个元素，不折行）
"""旁车 `jun_intent`：Jun 亲定的票（契约见 zucai-packet.md「旁车契约」；Jun 2026-12-30「分析链主形在先，亲定票紧跟其下」）。

出包会话照 Jun 给的截图或原话写进旁车，页面排在最前「分析链·主形」下面，状态照旁车写的原文标。只排版、只核格式：
不判断、不改票、不当登记（登记只在账本里）。没有这个字段的期，页面不出这一块，`packet-check` 也不提。
"""
from __future__ import annotations

import html
import json
import re

from nutmeg.decision import final_review as fr

e = html.escape
FIELD = "jun_intent"
CHANNELS = {"shengfucai": "胜负彩", "renjiu": "任九"}
_CELL = re.compile(r"(\d+)[:：·]([310]+)")


def faces_of(ticket: dict) -> dict[str, str] | None:
    """票面 → {场号: 面}：认「1:0 2:310」一串，也认对象；写坏了 → None。"""
    raw = ticket.get("faces")
    if isinstance(raw, str):
        cells = [_CELL.fullmatch(x) for x in raw.split()]
        if not cells or not all(cells):
            return None
        pairs = [(str(int(m.group(1))), m.group(2)) for m in cells]
    elif isinstance(raw, dict) and raw:
        pairs = [(str(k), str(v)) for k, v in raw.items()]
    else:
        return None
    out = dict(pairs)
    ok = len(out) == len(pairs) and all(
        no.isdigit() and 1 <= int(no) <= 14 and face and "".join(f for f in "310" if f in face) == face
        for no, face in out.items())
    return out if ok else None


def tickets(doc) -> list[dict]:
    """写得成形的票：[{label, channel, faces, notes, price, p}]；面写坏的 `faces` 是 None，页面写缺。"""
    got = doc.get("tickets") if isinstance(doc, dict) else None
    return [{**t, "label": str(t.get("label") or "没写票名"), "faces": faces_of(t)}
            for t in got if isinstance(t, dict)] if isinstance(got, list) else []


def forced(doc: dict, label: str) -> list[str]:
    """这张票的帽逼单场号：`cap_forced_singles` 的键是票名，或票名开头那一段（「胜负彩」对「胜负彩 · 九单五包」）。"""
    got = doc.get("cap_forced_singles")
    for key, nos in (got.items() if isinstance(got, dict) else ()):
        if isinstance(nos, list) and (label == key or label.startswith(f"{key} ")):
            return [str(x) for x in nos]
    return []


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def check_lines(sidecar) -> list[str]:
    """`packet-check` 的格式提示（只报不拦）；没写这个字段 → []。"""
    if not isinstance(sidecar, dict) or sidecar.get(FIELD) is None:
        return []
    doc = sidecar[FIELD]
    if not isinstance(doc, dict):
        return [f"{FIELD} 要写成对象"]
    out = [f"{FIELD} 缺 {k}（{zh}）" for k, zh in (
        ("at", "Jun 定票的时刻"), ("status", "状态，比如「选号截图，未登记」"),
        ("price_built_at", "全对概率用的价刻")) if not str(doc.get(k) or "").strip()]
    if doc.get("by") != "jun":
        out.append(f"{FIELD}.by 要写 jun（这一块只放 Jun 亲定的票）")
    raw = doc.get("tickets")
    if not isinstance(raw, list) or not raw:
        return [*out, f"{FIELD}.tickets 要写成非空列表"]
    if bad := sum(1 for t in raw if not isinstance(t, dict)):
        out.append(f"{FIELD}.tickets 有 {bad} 项不是对象")
    labels = [t["label"] for t in tickets(doc)]
    for t in tickets(doc):
        name = f"{FIELD}「{t['label']}」"
        if not str(t.get("label")).strip() or t["label"] == "没写票名" or labels.count(t["label"]) > 1:
            out.append(f"{name} 票名（label）没写或重复")
        if t.get("channel") not in CHANNELS:
            out.append(f"{name} channel 只认 {' / '.join(CHANNELS)}")
            continue
        if t["faces"] is None:
            out.append(f"{name} faces 写法不对：要「场号:面」用空格隔开，面按 310 的顺序，场号 1–14 不重复")
            continue
        cost = (fr.sfc_cost if t["channel"] == "shengfucai" else fr.renjiu_cost)(t["faces"])
        if cost is None:
            out.append(f"{name} 场数不对：{CHANNELS[t['channel']]}写了 {len(t['faces'])} 场")
        elif t.get("notes") != cost["notes"]:
            out.append(f"{name} notes 写 {t.get('notes')}，按票面是 {cost['notes']} 注")
        elif not _num(t.get("price")) or t["price"] <= 0 or t["price"] % cost["price"]:
            out.append(f"{name} price 写 {t.get('price')}，按票面单倍是 ¥{cost['price']}（倍投写整数倍）")
        if not _num(t.get("p")) or not 0 <= t["p"] <= 100:
            out.append(f"{name} p 要写百分数（0.75 就是 0.75%）")
        if wide := [no for no in forced(doc, t["label"]) if len(t["faces"].get(no, "")) != 1]:
            out.append(f"{name} 帽逼单写了场 {'、'.join(wide)}，票面上不是单")
    keys = doc.get("cap_forced_singles")
    if keys is not None and not isinstance(keys, dict):
        out.append(f"{FIELD}.cap_forced_singles 要写成 {{票名: [场号]}}")
    elif keys and (lost := [k for k in keys if not any(x == k or x.startswith(f"{k} ") for x in labels)]):
        out.append(f"{FIELD}.cap_forced_singles 的票名对不上：{'、'.join(lost)}")
    return out


def _rest(doc: dict) -> str:
    """说明、审票、对照等其余格：原样列出，不丢字。"""
    shown = {"at", "by", "status", "price_built_at", "tickets", "cap_forced_singles", "renjiu_any", "renjiu_price", "jqc"}
    names = {"note": "说明", "preview": "审票", "compare": "对照", "co_death": "几张票一起死在"}
    items = [(names.get(k, k), v) for k, v in doc.items() if k not in shown and v not in (None, "", [], {})]
    jqc = doc.get("jqc") if isinstance(doc.get("jqc"), dict) else {}
    items += [(f"进球彩·{zh}", jqc[k]) for k, zh in (
        ("snapshot", "价"), ("deviation_reason", "偏离理由"), ("deviation_note", "偏离说明")) if jqc.get(k)]
    return "".join(f"<li><b>{e(str(k))}</b>：{e(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))}</li>"
                   for k, v in items)


def render_html(doc, strip, when) -> str:
    """「Jun 亲定票」一块。`strip(faces)` 画 14 格、`when(时刻)` 标价刻，都由出页代码给。没写 → 空串。"""
    if doc is None:
        return ""
    head = '<h3 id="junintent">Jun 亲定票</h3>'
    if not isinstance(doc, dict):
        return head + f'<p class="notice">{FIELD} 不是对象，排不出来。</p>'
    out = [head, f'<p class="ps-state"><b>{e(str(doc.get("status") or "状态：缺"))}</b>'
                 f'<span class="sub">Jun {e(str(doc.get("at") or "时刻缺")[:16].replace("T", " "))} 定</span></p>',
           when(doc.get("price_built_at"))]
    for t in tickets(doc):
        price = f"¥{t['price']:,}" if _num(t.get("price")) else "价缺"
        p = f"{t['p']:.2f}%" if _num(t.get("p")) else "缺"
        nos = forced(doc, t["label"])
        out.append(f'<div class="ps-tk"><b>{e(t["label"])}</b> <span>{price} · {e(str(t.get("notes") or "缺"))} 注 · 全对 {p}</span>'
                   + (strip(t["faces"]) if t["faces"] else '<p class="notice">票面写法不对，画不出来。</p>')
                   + (f'<p class="sub">帽逼单：场 {e("、".join(nos))}</p>' if nos else "") + "</div>")
    if _num(doc.get("renjiu_any")):
        cost = f"，合计 ¥{doc['renjiu_price']:,}" if _num(doc.get("renjiu_price")) else ""
        out.append(f'<p class="ps-line">任九至少中一张 {doc["renjiu_any"]:.2f}%{cost}</p>')
    jqc = doc.get("jqc")
    if isinstance(jqc, dict):
        price = f"¥{jqc['price']:,}" if _num(jqc.get("price")) else "价缺"
        p = f"{jqc['p']:.2f}%" if _num(jqc.get("p")) else "缺"
        out.append(f'<p class="ps-line"><b>进球彩 第 {e(str(jqc.get("issue") or "缺"))} 期</b> {price} · {e(str(jqc.get("notes") or "缺"))} 注 · 全对 {p}<br>{e(str(jqc.get("sets") or "选号缺"))}</p>')
    if rest := _rest(doc):
        out.append(f'<details class="pf"><summary>亲定票的说明与对照</summary><ul>{rest}</ul></details>')
    return "".join(out)
