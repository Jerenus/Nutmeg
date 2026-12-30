# ruff: noqa: E501  （说明与表格一行一句，不折行）
"""胆分析表（Jun 2026-12-21；26189 起）：热门价 ≥45% 的场每场一行，方便判断能不能单、要不要翻、翻平还是翻负。

只展示：判断、档位、许可、默认动作、票面、推荐票都不动；每一格都从现有字段取，没有现成字段就写「缺」并在表下
列出缺的是哪个字段，不编值、不现场算新判断。现有 §2 胆表（≤5 行，只列许可的单）不动，这张表放在它下面。

- 热门与热门价：legs-base `fair` 比例去水（`packet_merged.price_of`，与档位、`flip_form`、`upset_shape` 同一份价）；
  平局最大不算热门。线取 `tier_edge.TIER_LINE["C"]`（45%），不手抄数字。
- 档：旁车行的 `tier`（边线降档带「↓」）。
- 研究强弱：legs-base `strength_balance.verdict`（研究原件同名字段，五档）。和价格比的读法固定成一条（2026-12-21）：
  研究站热门一边「明显强」对应价 ≥ 热门线 b（57%），「略强」对应 45%–57%（Jun 2026-12-21「用热门线 57%」）；
  研究写均势或站另一边＝「价强实弱」；热门一边「略强」而价 ≥57%＝「价强实弱」；「明显强」而价 <57%＝「价弱实强」；
  其余「一致」。
- 能不能单：旁车 `k`/`n`、`load_packet` 挂的 `licence`（否决项）、预警数（`packet_doc.licence_warnings`，legs-base）。
- 翻平还是翻负：正平 / 正反 / 平反的强度先读终审 `final.fav_combos`（26189 起热门 ≥45% 的场各档都写，Jun 2026-12-21），
  没有再读 `final.t3[].combos`（C/D 档）；＋ `flip_form.cover` 两法。`combos_check_lines` 给 packet-check 报缺（只报不拦）。
- 系统一：类型卡 `probs.upset`（热门 ≥57%）或 `mild_miss`（45%–57%）、`dog_win`；两个都是 0＝出卡时热门还不到 45%，
  写「翻车 缺」加原因，不写 0%；崩塌故事：先读 `final.t4[].collapse_teams`
  （F26，各档都写，26189 起：队、主客、判读），没有再读 `final.t3[].collapse` 与 `collapse_buy`、`final.t4[].verdict`。
- 停售前拿不到：旁车 `unknowable`、`lineup_at`、`lineup_before_close`；`unknowable` 里讲首发几点、停售前后的分句
  由 `lineup_at` 那一条顶替，`unknowable` 已写了同一个钟点就不再加，同一个首发时间只写一次。

三处同源：`rows_of` 出结构化行；页面（`packet_page`）、`judgment banker --issue <期>` 的 md 与 `--write` 写进旁车
`banker` 字段与 packet.md 标记块的，都是这一份。页面只照现算的行排，不读旁车里那份副本。
"""
from __future__ import annotations

import html
import re
from pathlib import Path

from nutmeg.decision import flip_form, upset_tier
from nutmeg.decision.labels_zh import STRENGTH_VERDICT
from nutmeg.decision.packet_doc import licence_warnings
from nutmeg.decision.tier_edge import TIER_LINE

FAV_MIN = TIER_LINE["C"]          # 热门价 ≥45%（Jun 2026-12-21「热门 ≥45% 的场」）
HOT_MIN = TIER_LINE["b"]          # 研究「明显强」对应的价（热门线 b 57%，Jun 2026-12-21）
COMBOS_FROM = 26189               # 这一期起热门 ≥45% 的场都要有三格强弱（`final.fav_combos`；C/D 档写在 t3 也算）
SHOW_FROM = 26189                 # 表本身从这一期起出；以前的期页面照发布时的样子，不多这张表（Jun 2026-12-24）
IMPLIED = "（市场价反推，不是独立判断）"
CARD_BELOW = "类型卡是按当时不到 45% 的价算的"
STRENGTHS = ("强", "中", "弱", "缺")
COMBOS = ("正平", "正反", "平反")
T3_MISSING = "final.t3（终审只给 C/D 档写）"
MD_BEGIN = "<!-- banker-table:begin -->"
MD_END = "<!-- banker-table:end -->"
NOTE = ("热门与价取 legs-base 比例去水（与档位同一份）。研究强弱读 strength_balance.verdict，以热门线 57% 为界："
        "价 ≥57% 要研究站热门一边「明显强」、价 45%–57% 要研究站热门一边（略强或明显强）才记「一致」；研究弱于价记「价强实弱」，"
        "研究写明显强而价 <57% 记「价弱实强」。只展示，不改许可、默认动作与票面。")
TITLE = "胆分析（热门价 ≥45% 的场，只展示）"
COLUMNS = ("场", "热门与价·档", "研究强弱 vs 价", "能不能单", "翻平还是翻负", "系统一·崩塌故事", "停售前拿不到")
_SIDE = {"3": "home", "0": "away"}
_FACE_CN = {"3": "主", "1": "平", "0": "客"}
_BLOCK = re.compile(re.escape(MD_BEGIN) + r".*?" + re.escape(MD_END), re.S)


def _by_no(items) -> dict[str, dict]:
    return {str(x.get("no")): x for x in items or [] if isinstance(x, dict) and x.get("no") is not None}


def strength_read(verdict, fav: str, p: float) -> str | None:
    """研究强弱对价格 → 一致 / 价强实弱 / 价弱实强；verdict 不是五档之一 → None。"""
    if verdict not in STRENGTH_VERDICT:
        return None
    side, _, level = str(verdict).partition("_")
    if verdict == "even" or side != _SIDE[fav]:
        return "价强实弱"
    if level == "edge" and p >= HOT_MIN * 100 - 1e-9:
        return "价强实弱"
    if level == "clear" and p < HOT_MIN * 100 - 1e-9:
        return "价弱实强"
    return "一致"


def _team(issue_doc: dict, no: str, fav: str) -> tuple[str, str]:
    doc = next((m for m in issue_doc.get("matches") or [] if str(m.get("match_no")) == no), {})
    home, away = doc.get("home_team"), doc.get("away_team")
    vs = f"{home}-{away}" if home and away else ""
    return vs, (home if fav == "3" else away) or ""


def _s1_text(card: dict | None, miss: list[str], *, implied: bool = False) -> str:
    """`implied`（26191 起，Jun 2026-12-29）：翻车 / 小热门不胜写明是市场价反推，不写「过门槛」。"""
    if not isinstance(card, dict) or not isinstance(card.get("probs"), dict):
        miss.append("系统一类型卡")
        return "系统一 缺"
    probs, flagged = card["probs"], card.get("flagged") or []
    bits = []
    upset, mild = probs.get("upset"), probs.get("mild_miss")
    if isinstance(mild, (int, float)) and mild > 0:
        bits.append(f"小热门不胜 {mild * 100:.0f}%" + (IMPLIED if implied else ""))
    elif upset == 0:              # 0 是「当时不算这一类」，不是「不会翻车」（26190 场 7、10）
        bits.append("翻车 缺" + (f"（{CARD_BELOW}）" if mild == 0 else ""))
        miss.append("类型卡 probs.upset / mild_miss" + (f"（{CARD_BELOW}）" if mild == 0 else ""))
    elif isinstance(upset, (int, float)):
        bits.append(f"翻车 {upset * 100:.0f}%" + (IMPLIED if implied else "（过门槛）" if "upset" in flagged else ""))
    else:
        bits.append("翻车 缺")
        miss.append("类型卡 probs.upset")
    dog = probs.get("dog_win")
    if dog is None:
        bits.append("弱方取胜 缺")
        miss.append("类型卡 probs.dog_win")
    else:
        bits.append("弱方取胜 " + (f"{dog * 100:.0f}%" if dog > 0 else "无 <30% 的一方"))
    return "；".join(bits)


def _story_text(t3: dict | None, t4: dict | None, miss: list[str]) -> str:
    """崩塌故事一格：先读终审 t4 的 `collapse_teams`（F26，各档都写，26189 起；`collapse_team.parse` 同一读法），
    写出被说崩塌的队、主客与判读；没写（或一条合格的都没有却写了不合格的）再退回 t3.collapse ＋ t4.verdict。"""
    from nutmeg.decision.collapse_team import parse

    teams, bad = parse(t4) if isinstance(t4, dict) else (None, [])
    if teams is not None and (teams or not bad):
        if not teams:
            return "无被说崩塌的队（t4）"
        return "；".join(f"被说崩塌：{x['team']}（{x['side']}）·{x['verdict']}" for x in teams)
    bits = []
    if t3 is None:
        bits.append("t3 缺")
        miss.append(T3_MISSING)
    elif t3.get("collapse") is True:
        buy = t3.get("collapse_buy")
        bits.append("t3 有崩塌故事" + (f"（买入候选 {buy}）" if buy else ""))
    elif t3.get("collapse") is False:
        bits.append("t3 无崩塌故事")
    else:
        bits.append("t3 崩塌 缺")
        miss.append("final.t3.collapse")
    verdict = (t4 or {}).get("verdict")
    if verdict:
        bits.append(f"t4 {verdict}")
    else:
        bits.append("t4 缺")
        miss.append("final.t4.verdict")
    return "；".join(bits)


def combos_of(final: dict | None, no: str) -> tuple[dict | None, str]:
    """一场的三格强弱 → (combos, 出处)：先 `final.fav_combos`（各档），再 `final.t3[].combos`（C/D 档）；都没有 → (None, "")。"""
    final = final if isinstance(final, dict) else {}
    row = _by_no(final.get("fav_combos")).get(str(no))
    if row is not None:
        return {k: row.get(k) for k in COMBOS}, "final.fav_combos"
    t3 = _by_no(final.get("t3")).get(str(no))
    if isinstance((t3 or {}).get("combos"), dict):
        return t3["combos"], "final.t3.combos"
    return None, ""


def _combos_text(final: dict, no: str, miss: list[str]) -> str:
    combos, where = combos_of(final, no)
    if combos is None:
        miss.append("final.fav_combos")
        return "正平 / 正反 / 平反 缺"
    out = []
    for key in COMBOS:
        s = (combos.get(key) or {}).get("strength") if isinstance(combos.get(key), dict) else None
        out.append(f"{key} {s or '缺'}")
        if not s:
            miss.append(f"{where}.{key}")
    return " · ".join(out)


def fav_nos(packet: dict, legs: dict) -> list[str]:
    """热门价 ≥45% 的场号（与表的入选同一读法：legs-base 比例去水，平局最大不算热门）。"""
    out = []
    for r in packet.get("rows") or []:
        no = str(r.get("no"))
        c = flip_form.cover(r, legs.get(no) if isinstance(legs, dict) else None)
        if c["fav"] is not None and c["p"] is not None and c["p"][c["fav"]] >= FAV_MIN * 100 - 1e-9:
            out.append(no)
    return out


def combos_check_lines(packet: dict, legs: dict, issue) -> list[str]:
    """`packet-check` 的提示（只报不拦）：`COMBOS_FROM` 起，热门 ≥45% 的场缺三格强弱（`fav_combos` 与 C/D 档的
    `t3.combos` 都没有）或写得不合格式的，各一行。"""
    if not str(issue).isdigit() or int(issue) < COMBOS_FROM or not isinstance(packet.get("final"), dict):
        return []
    out = []
    for no in fav_nos(packet, legs):
        combos, where = combos_of(packet["final"], no)
        if combos is None:
            out.append(f"final.fav_combos 缺场 {no}（热门 ≥45%，正平 / 正反 / 平反三格强弱）")
            continue
        for key in COMBOS:
            c = combos.get(key) if isinstance(combos.get(key), dict) else {}
            if c.get("strength") not in STRENGTHS:
                out.append(f"{where} 场 {no} {key}.strength 只能是 {'/'.join(STRENGTHS)}")
            elif c.get("strength") != "缺" and not c.get("sources"):
                out.append(f"{where} 场 {no} {key} 要写依据来源 sources")
    return out


def _flip_text(c: dict) -> str:
    p = c["p"]

    def double(keep: str, drop: str) -> str:
        return f"双 {keep}（排{_FACE_CN[drop]} {p[drop]:.1f}）"

    price = f"价格法 {double(c['price_keep'], c['price_drop'])}"
    if c["state"] == "same":
        return f"两法同：{double(c['keep'], c['drop'])}"
    if c["state"] == "differ":
        return f"{price}｜翻车形式 {double(c['keep'], c['drop'])}"
    return f"{price}｜翻车形式 缺（{c['why']}）"


def _later_text(r: dict, miss: list[str]) -> str:
    bits = []
    if r.get("unknowable"):
        bits += [x for x in str(r["unknowable"]).split("；")
                 if x.strip() and not (x.strip().startswith("首发") and "停售" in x)]
    else:
        miss.append("旁车 unknowable")
        bits.append("缺")
    clock = str(r.get("lineup_at") or "")[-5:]
    if clock and any(clock in x for x in bits):
        pass                      # unknowable 已写了这个首发钟点：不再写第二遍
    elif r.get("lineup_at"):
        seen = r.get("lineup_before_close")
        word = "停售前可见" if seen is True else "停售后才出" if seen is False else "停售前后 缺"
        if seen is None:
            miss.append("旁车 lineup_before_close")
        bits.append(f"首发 {r['lineup_at']} {word}")
    else:
        miss.append("旁车 lineup_at")
        bits.append("首发时刻 缺")
    return "；".join(bits)


def rows_of(packet: dict, legs: dict, issue_doc: dict, s1: dict) -> list[dict]:
    """热门价 ≥45% 的场 → 每场一行 {no, vs, fav, team, price, tier, cells {列: 文字}, missing [字段]}。"""
    final = packet.get("final") if isinstance(packet.get("final"), dict) else {}
    t3s, t4s = _by_no(final.get("t3")), _by_no(final.get("t4"))
    out = []
    for r in packet.get("rows") or []:
        no = str(r.get("no"))
        leg = legs.get(no) if isinstance(legs, dict) else None
        c = flip_form.cover(r, leg)
        fav, p = c["fav"], c["p"]
        if fav is None or p is None or p[fav] < FAV_MIN * 100 - 1e-9:
            continue
        miss: list[str] = []
        vs, team = _team(issue_doc, no, fav)
        tier = str(r.get("tier") or "缺") + ("↓边线" if r.get("edge_down") else "")
        head = f"{_FACE_CN[fav]}胜 {team or '缺'} {p[fav]:.1f}% · {tier}"
        verdict = ((leg or {}).get("strength_balance") or {}).get("verdict")
        read = strength_read(verdict, fav, p[fav])
        if read is None:
            miss.append("legs-base strength_balance.verdict")
            strength = "缺"
        else:
            strength = f"{read}（研究：{STRENGTH_VERDICT[verdict]}）"
        lic = r.get("licence") or {}
        k, n = r.get("k"), r.get("n")
        kn = f"{k}/{n}" if k is not None and n is not None else "不数条件"
        warns = licence_warnings(leg)
        if warns is None:
            miss.append("legs-base 研究转录（锚方/预警）")
        warn = "预警 缺" if warns is None else f"预警 {len(warns)}" + (f"（{'、'.join(warns)}）" if warns else "")
        word = lic.get("label") if r.get("tier") in ("A", "B", "b") else lic.get("note")
        can = f"{kn} · {word or '缺'} · {warn}"
        if not lic:
            miss.append("licence（load_packet）")
        t3 = t3s.get(no)
        flip = f"{_combos_text(final, no, miss)}；{_flip_text(c)}"
        s1_story = f"{_s1_text(s1.get(no), miss, implied=upset_tier.shown(packet.get('issue')))}；{_story_text(t3, t4s.get(no), miss)}"
        cells = dict(zip(COLUMNS, (f"{no} {vs}".strip(), head, strength, can, flip, s1_story,
                                   _later_text(r, miss)), strict=True))
        out.append({"no": no, "vs": vs, "fav": fav, "team": team, "price": round(p[fav], 1),
                    "tier": r.get("tier"), "edge_down": bool(r.get("edge_down")),
                    "strength": read, "verdict": verdict, "cells": cells,
                    "missing": list(dict.fromkeys(miss))})
    return out


def _cell_md(text: str) -> str:
    return str(text).replace("|", "／").replace("\n", " ")


def render_md(rows: list[dict]) -> str:
    lines = [f"**{TITLE}**", ""]
    if not rows:
        return "\n".join(lines + ["本期没有热门价 ≥45% 的场。", ""])
    lines += ["| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
    lines += ["| " + " | ".join(_cell_md(r["cells"][col]) for col in COLUMNS) + " |" for r in rows]
    gaps = [f"场 {r['no']}：{'、'.join(r['missing'])}" for r in rows if r["missing"]]
    lines += ["", NOTE.replace("strength_balance.verdict", "`strength_balance.verdict`")]
    if gaps:
        lines += ["", "缺的字段：" + "；".join(gaps) + "。"]
    return "\n".join(lines) + "\n"


def render_html(rows: list[dict]) -> str:
    e = html.escape
    head = f'<h3 id="banker">{e(TITLE)}</h3>'
    if not rows:
        return f'<div class="banker">{head}<p class="sub">本期没有热门价 ≥45% 的场。</p></div>'
    th = "".join(f'<th scope="col">{e(c)}</th>' for c in COLUMNS)
    body = "".join(
        "<tr>" + "".join(
            f'<td data-l="{e(col)}">' + (f'<a href="#m{e(r["no"])}">{e(r["cells"][col])}</a>' if col == "场"
                                         else e(r["cells"][col])) + "</td>" for col in COLUMNS) + "</tr>"
        for r in rows)
    gaps = [f"场 {r['no']}：{'、'.join(r['missing'])}" for r in rows if r["missing"]]
    note = f'<p class="sub">{e(NOTE)}</p>'
    if gaps:
        note += f'<p class="sub">缺的字段：{e("；".join(gaps))}。</p>'
    return (f'<div class="banker">{head}<div class="scroll"><table class="hc bk"><thead><tr>{th}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>{note}</div>")


def shown(issue: object) -> bool:
    """这一期的页面与旁车出不出胆分析表。"""
    return str(issue).isdigit() and int(str(issue)) >= SHOW_FROM


def split_after_table(body: str) -> tuple[str, str]:
    """§2 正文 → (到第一张表为止, 其后)。正文里有标记块时，标记块的位置就是表的位置（块本身去掉）。
    没有表 → (「」, 正文)：新表放在 §2 最前面。"""
    hit = _BLOCK.search(body or "")
    if hit:
        return body[:hit.start()], body[hit.end():]
    lines = (body or "").split("\n")
    start = next((i for i, x in enumerate(lines) if x.lstrip().startswith("|")), None)
    if start is None:
        return "", body or ""
    end = next((i for i in range(start, len(lines)) if not lines[i].lstrip().startswith("|")), len(lines))
    return "\n".join(lines[:end]), "\n".join(lines[end:])


def md_with_block(md: str, rows: list[dict]) -> str:
    """packet.md 放进（或换掉）标记块：有块就原位替换；没有就放在 §2 第一张表（现有胆表）后面；没有 §2 → 原样。"""
    block = f"{MD_BEGIN}\n{render_md(rows)}{MD_END}"
    if _BLOCK.search(md):
        return _BLOCK.sub(lambda _: block, md, count=1)
    hit = re.search(r"^## §2.*$", md, re.M)
    if hit is None:
        return md
    nxt = re.search(r"^## ", md[hit.end():], re.M)
    end = hit.end() + nxt.start() if nxt else len(md)
    before, after = split_after_table(md[hit.end():end])
    if not before:
        return md[:hit.end()] + "\n\n" + block + "\n" + after + md[end:]
    return md[:hit.end()] + before + "\n\n" + block + "\n" + after + md[end:]


def load(data_dir: Path | str, issue: str) -> list[dict]:
    """命令行用：读旁车、legs-base、期次文件与类型卡，出行（与页面同一函数）。"""
    from nutmeg.decision.files import read_json
    from nutmeg.decision.packet_doc import load_packet
    from nutmeg.decision.packet_page import _per_match

    zdir = Path(data_dir) / "zucai"
    packet = load_packet(Path(data_dir), issue)
    issue_doc = read_json(zdir / f"{issue}-issue.json", {}) or {}
    legs = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
    s1, _ = _per_match(Path(data_dir), issue, [r["no"] for r in packet["rows"]], issue_doc)
    return rows_of(packet, legs, issue_doc, s1)
