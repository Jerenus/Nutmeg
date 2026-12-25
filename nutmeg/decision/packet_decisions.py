"""分析包报告页·决策卡（2026-12-03 Jun：「样稿的摆法可以」「同意，开始代码开发」）。

起因：Jun 说分析包里每支球队的分析太散、内容太多、不容易跟进。决策卡是页面最上面的一屏——
先说这一期要他定的几件事，再给 14 场每场同一格式的四行；完整的分析原样留在下面，一个字不删。
样稿（26176 的材料）：https://claude.ai/artifact/QfSgXjPbyYC4QpigVcxX7F

只排版，内容取自旁车 `<期>-packet.json`，两个新字段都可以缺：
  decisions      要定的事。[{"q": 问题, "why": 一两句背景, "options": [{"label", "effect"}, …],
                 "view": 我的看法, "matches": ["3", …]}]。写了空表＝明说这一期没有。
  rows[i].card   这一场的四行。{"power": 谁强, "gaps": 谁缺人, "flip": 冷门从哪来,
                 "later": 停售前还能等到什么}，两队并成一句，每行不超过 LINE_MAX 字。
没写 `card` 的场，四行从旁车已有的字段拼（一致性 / 锚方与洞 / 翻车面 / 赛前看谁与首发时间）；
没写 `decisions` 的期，按三条机械规则列出边界场（差一条的单、分家、边线场），不代写看法。

`FINAL_SPLIT_FROM` 起，旁车有终审任九定稿时，「进九场 / 不进九场」按终审第一张任九票分，
黑格画终审的面；没有定稿的包照旧按机器默认动作分
（2026-12-25：26189 的字典九场和定稿差两场，会被当成票面看）。
"""
from __future__ import annotations

from html import escape as e

from nutmeg.decision import packet_swaps

LINES = (("power", "强弱"), ("gaps", "缺口"), ("flip", "怎么翻"), ("later", "还能等到"))
LINE_MAX = 90
"""每行的字数上限：超了就不是提炼了。`packet_doc.load_packet` 按它报错。"""
FACE_NAME = {"3": "主胜", "1": "平", "0": "客胜"}
FINAL_SPLIT_FROM = 26189
"""这一期起每场四行按终审定稿分组；更早的期重出页面要和当时一样。"""
ORDINAL = "一二三四五六七八九十"
MISSING = "旁车没写"


def _is_faces(text) -> bool:
    return bool(text) and set(str(text)) <= set("310")


def boxes(faces: str | None) -> str:
    """像彩票一样的 3 / 1 / 0 三个格子，选了的面涂黑。"""
    if not _is_faces(faces):
        return '<span class="bxdrop">不进九场</span>'
    cells = "".join(f'<span class="bx{" on" if f in faces else ""}">{f}</span>' for f in "310")
    label = "、".join(FACE_NAME[f] for f in "310" if f in faces)
    return f'<span class="bxs" role="img" aria-label="选 {label}">{cells}</span>'


def four_lines(row: dict) -> dict[str, str]:
    """这一场的四行：写了 `card` 用写的；没写的行从旁车已有字段拼，拼不出写「旁车没写」。"""
    card = row.get("card") if isinstance(row.get("card"), dict) else {}
    lineup = ""
    if row.get("lineup_at"):
        seen = "停售前能看到" if row.get("lineup_before_close") else "停售后才出"
        lineup = f"首发 {row['lineup_at']}，{seen}"
    built = {
        "power": row.get("consistency"),
        "gaps": "；".join(str(x) for x in (row.get("anchor"), row.get("hole")) if x),
        "flip": row.get("flip"),
        "later": "；".join(str(x) for x in (row.get("watch"), lineup) if x),
    }
    return {key: str(card.get(key) or built.get(key) or MISSING) for key, _ in LINES}


def _excluded(row: dict) -> str:
    cover = row.get("cover_if_double") or {}
    if cover.get("drop") in FACE_NAME and isinstance(cover.get("drop_p"), (int, float)):
        return f"排{FACE_NAME[cover['drop']]} {cover['drop_p']:g}"
    return str(row.get("dead") or "")


def final_faces(packet: dict) -> tuple[dict, dict, list[str]] | None:
    """终审定稿 → (第一张任九的面, 胜负彩的面, 各张任九的名字)。

    早于期号门，或没有任九定稿，返回 None。"""
    issue, final = str(packet.get("issue") or ""), packet.get("final")
    if not issue.isdigit() or int(issue) < FINAL_SPLIT_FROM or not isinstance(final, dict):
        return None
    tickets = (final.get("renjiu") or {}).get("tickets") or []
    if not tickets or not tickets[0].get("faces"):
        return None
    nine = {str(no): str(f) for no, f in tickets[0]["faces"].items()}
    sfc = {str(no): str(f) for no, f in ((final.get("sfc") or {}).get("faces") or {}).items()}
    return nine, sfc, [str(t.get("label") or f"第 {i} 张") for i, t in enumerate(tickets, 1)]


def _final_excluded(faces: str | None, p) -> str:
    """终审的面没盖住的那几面，各带市场价。"""
    if not _is_faces(faces) or not p:
        return ""
    lost = [f"{FACE_NAME[f]} {p[i]:.1f}" for i, f in enumerate("310") if f not in faces]
    return "排" + "、".join(lost) if lost else ""


def _tier(row: dict) -> str:
    tier = str(row.get("tier") or "?")
    if row.get("k") is None or row.get("n") is None:
        return f"{tier} 档"
    return f"{tier} 档 · {row['k']}/{row['n']}"


def auto_decisions(rows: list[dict], name_of) -> list[dict]:
    """没写 `decisions` 时按规则标出的边界场：差一条就能当单的、分家的、边线场。不写看法。"""
    from nutmeg.decision.packet_doc import licence_of, licensed_single_k

    out = []
    for r in rows:
        k, n, tier = r.get("k"), r.get("n"), r.get("tier")
        title = f"{r['no']} {name_of(r['no'])}"
        lic = licence_of(r)
        if lic["rule"] == "veto" and tier in ("B", "b"):
            # 否决项口径：只差一项否决就能当单的场（底部格、锚方 fail、预警 ≥2 之一）
            if len(lic["vetoes"]) == 1 and not lic["vetoes"][0].startswith(("条件缺", "研究缺")):
                out.append({"q": f"{title} 只因一项否决不单", "matches": [r["no"]],
                            "why": f"否决项：{lic['vetoes'][0]}；现在的默认是 "
                                   f"{r.get('default') or '缺'}。"})
        elif (isinstance(k, int) and isinstance(n, int) and not licensed_single_k(tier, k, n)
                and licensed_single_k(tier, k + 1, n)):
            out.append({"q": f"{title} 差一条就能当单", "matches": [r["no"]],
                        "why": f"许可条件 {k}/{n}，再成立一条就够当单；现在的默认是 "
                               f"{r.get('default') or '缺'}。"})
        if "分家" in str(r.get("default_note") or ""):
            out.append({"q": f"{title} 的双排哪一面", "matches": [r["no"]],
                        "why": "分家：研究想防的面和按价格排掉的最小面不是同一面。"})
        if r.get("edge_down"):
            out.append({"q": f"{title} 在档位线边上", "matches": [r["no"]],
                        "why": "最大面落在档位线上方不到 2 个点，按低一档读。"})
    return out


def missing_for_delivery(packet: dict, issue: str) -> list[str]:
    """交付检查用：从 `DECISION_CARD_FROM` 这一期起，要定的事与每场四行都得写。"""
    from nutmeg.decision.packet_doc import DECISION_CARD_FROM

    if not str(issue).isdigit() or int(issue) < DECISION_CARD_FROM:
        return []
    out = []
    if packet.get("decisions") is None:
        out.append("缺「要你定的事」（旁车 decisions；这一期没有就写空表 []）")
    for r in packet.get("rows") or []:
        card = r.get("card") if isinstance(r.get("card"), dict) else {}
        lost = [label for key, label in LINES if not str(card.get(key) or "").strip()]
        if lost:
            out.append(f"场 {r['no']} 缺决策卡四行：{'、'.join(lost)}")
    return out


def validate(doc: dict, nos: set[str]) -> tuple[list | None, list[str]]:
    """旁车里的 `decisions` 与各行的 `card` → (规整后的 decisions, 错误表)。只查形状与长度。"""
    errors = []
    for r in doc.get("rows") or []:
        if not isinstance(r, dict) or "card" not in r or r["card"] is None:
            continue
        no, card = str(r.get("no")), r["card"]
        if not isinstance(card, dict):
            errors.append(f"场 {no} 决策卡不是对象")
            continue
        keys = {key for key, _ in LINES}
        for extra in sorted(set(card) - keys):
            errors.append(f"场 {no} 决策卡多了 {extra}（只认 {' / '.join(sorted(keys))}）")
        for key in sorted(keys & set(card)):
            if not isinstance(card[key], str):
                errors.append(f"场 {no} 决策卡 {key} 要写成一句话")
            elif len(card[key]) > LINE_MAX:
                errors.append(f"场 {no} 决策卡 {key} 超过 {LINE_MAX} 字（现在 {len(card[key])}）")
    raw = doc.get("decisions")
    if raw is None:
        return None, errors
    if not isinstance(raw, list):
        return None, [*errors, "要定的事（decisions）要写成列表"]
    decisions = []
    for i, d in enumerate(raw, 1):
        if not isinstance(d, dict) or not str(d.get("q") or "").strip():
            errors.append(f"要定的事第 {i} 条缺问题（q）")
            continue
        if not str(d.get("view") or "").strip():
            errors.append(f"要定的事第 {i} 条缺「我的看法」（view）")
        options = d.get("options") or []
        if not isinstance(options, list) or any(
                not isinstance(o, dict) or not o.get("label") or not o.get("effect")
                for o in options):
            errors.append(f"要定的事第 {i} 条的选项要写 label 与 effect")
        for no in d.get("matches") or []:
            if str(no) not in nos:
                errors.append(f"要定的事第 {i} 条牵涉的场 {no} 不在表里")
        decisions.append(d)
    return decisions, errors


def _decision(i: int, d: dict, *, auto: bool, label: str | None = None) -> str:
    options = "".join(f"<li><b>{e(str(o.get('label') or ''))}</b>"
                      f"<span>{e(str(o.get('effect') or ''))}</span></li>"
                      for o in d.get("options") or [] if isinstance(o, dict))
    view = "" if auto or not d.get("view") else f'<p class="dcview">{e(str(d["view"]))}</p>'
    label = label or ("边界" if auto else f"决定{ORDINAL[i] if i < len(ORDINAL) else i + 1}")
    return (f'<article class="dcq"><header><span class="dctag">{label}</span>'
            f'<h3>{e(str(d.get("q") or ""))}</h3></header>'
            + (f"<p>{e(str(d['why']))}</p>" if d.get("why") else "")
            + (f'<ul class="dcopts">{options}</ul>' if options else "") + view + "</article>")


def _match(row: dict, info: dict, tags: list[str], final: tuple | None = None) -> str:
    p = info.get("p")
    price = (f'<span class="dcp"><b>{p[0]:.1f}</b> / <b>{p[1]:.1f}</b> / <b>{p[2]:.1f}</b></span>'
             if p else '<span class="dcp">市场价：缺</span>')
    default, sfc = row.get("default"), row.get("sfc_default")
    excl = _excluded(row)
    if final:
        default, sfc = final[0].get(str(row["no"])), final[1].get(str(row["no"]))
        excl = _final_excluded(default or sfc, p)
    sfc_html = (f'<span class="dcsfc">胜负彩 {boxes(sfc)}</span>'
                if _is_faces(sfc) and not _is_faces(default) else "")
    tag_html = "".join(f'<span class="dctag">{e(t)}</span>' for t in tags)
    if info.get("look"):                 # 14 场看法稿的标记（2026-12-14）
        tag_html += f'<span class="dclook">看法 {e(str(info["look"]))}</span>'
    lines = four_lines(row)
    body = "".join(f"<dt>{label}</dt><dd>{e(lines[key])}</dd>" for key, label in LINES)
    return (f'<article class="dcm" id="dc{row["no"]}"><header><span class="dcno">{row["no"]}</span>'
            f'<h3><a href="#m{row["no"]}">{e(info["name"])}</a></h3>{tag_html}'
            f'<span class="dcwhen">{e(info.get("meta") or "")}</span></header>'
            f'<div class="dcstrip">{price}<span class="dctier">{e(_tier(row))}</span>'
            f'{boxes(default)}{sfc_html}'
            + (f'<span class="dcx">{e(excl)}</span>' if excl else "")
            + f"</div><dl>{body}</dl></article>")


def render(packet: dict, match_of) -> str:
    """决策卡一节的 HTML。`match_of(场号) → {"name", "meta", "p"}`，
    用的是出页代码里取名字与市场价的那一处。"""
    rows = packet.get("rows") or []
    if not rows:
        return ""
    written = packet.get("decisions")
    auto = written is None
    decisions = auto_decisions(rows, lambda no: match_of(no)["name"]) if auto else written
    tags: dict[str, list[str]] = {}
    for i, d in enumerate(decisions):
        label = "边界" if auto else f"决定{ORDINAL[i] if i < len(ORDINAL) else i + 1}"
        for no in d.get("matches") or []:
            if label not in tags.setdefault(str(no), []):
                tags[str(no)].append(label)
    if decisions:
        head = (f"<h2>要你定的 {len(decisions)} 件事</h2>" if not auto else
                "<h2>边界场</h2><p class=\"lead\">这一期没有写要你定的事，下面是机器按规则标出的"
                "边界场：差一条就能当单的、分家的、在档位线边上的。</p>")
        ask = head + "".join(_decision(i, d, auto=auto) for i, d in enumerate(decisions))
    else:
        ask = ("<h2>要你定的事</h2><p class=\"lead\">这一期没有要你单独定的事，"
               "照默认做就行。</p>" if not auto else
               "<h2>边界场</h2><p class=\"lead\">这一期没有写要你定的事，"
               "机器按规则也没有标出边界场。</p>")
    asks = packet_swaps.ask_decisions(packet.get("final"))   # 换法表里「先问 Jun」的行
    if asks:
        if not decisions and not auto:
            ask = "<h2>要你定的事</h2>"
        ask += (f'<p class="lead"><b>有 {len(asks)} 件，触发时才要你定</b>：条件出现先问你，不照'
                '<a href="#swaps">换法表</a>自动换；没触发就照原票。</p>'
                + "".join(_decision(i, d, auto=False, label="触发时定")
                          for i, d in enumerate(asks)))
    final = final_faces(packet)
    face_of = (lambda r: final[0].get(str(r["no"]))) if final else (lambda r: r.get("default"))
    kept = [r for r in rows if _is_faces(face_of(r))]
    dropped = [r for r in rows if not _is_faces(face_of(r))]
    kept_note, dropped_note = "黑格是默认选的面。", "任九不选；黑格是胜负彩的默认。"
    if final:
        kept_note = "按终审任九定稿分组，黑格是定稿选的面。"
        dropped_note = "终审任九定稿不选；黑格是终审胜负彩定稿的面。"
        if len(final[2]) > 1:
            kept_note = (f"任九定稿有 {len(final[2])} 张，这里按第一张「{e(final[2][0])}」分组，"
                         "黑格是这一张选的面。")
            dropped_note = "第一张任九定稿不选；黑格是终审胜负彩定稿的面。"

    def group(title: str, note: str, part: list[dict]) -> str:
        if not part:
            return ""
        return (f"<h3 class=\"dcgroup\">{title}</h3><p class=\"lead\">{note}</p>"
                + "".join(_match(r, match_of(r["no"]), tags.get(r["no"], []), final) for r in part))

    return ('<section id="dc" class="dc">' + ask
            + "<h2>每场四行</h2>"
            + group(f"进九场的 {len(kept)} 场", kept_note + "四行依次是：谁强、谁缺人、"
                    "冷门从哪来、停售前还能等到什么。点场名跳到这一场的完整卡。", kept)
            + group(f"不进九场的 {len(dropped)} 场", dropped_note, dropped)
            + "</section>")


CSS = """
.dc h2{margin-top:36px}
.dc .dcgroup{margin-top:22px;font-size:17px}
.dcq{background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--hit);
  border-radius:6px;
  padding:12px 14px;margin-top:12px;display:grid;gap:8px}
.dcq header,.dcm header{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px}
.dcq h3,.dcm h3{font-size:17px;margin:0;padding:0;border:0}
.dcq p{margin:0;max-width:72ch}
.dctag{font-size:12.5px;font-weight:700;color:var(--hit);background:var(--hit-soft);border-radius:3px;
  padding:1px 6px;white-space:nowrap}
.dclook{font-size:12.5px;font-weight:600;border:1px solid var(--ink);border-radius:3px;
  padding:0 6px;white-space:nowrap}
.dcopts{margin:0;padding:0;list-style:none;display:grid}
.dcopts li{display:grid;grid-template-columns:6em 1fr;gap:10px;padding:6px 0;
  border-top:1px dashed var(--line)}
.dcview{font-weight:600}
.dcm{border:1px solid var(--line);border-radius:6px;padding:12px 14px;margin-top:10px;
  display:grid;gap:8px}
.dcm h3 a{color:inherit;text-decoration:none;border-bottom:1px solid var(--line)}
.dcno{font:600 19px/1 var(--num);color:var(--muted);min-width:1.4em}
.dcwhen{margin-left:auto;color:var(--muted);font-size:13.5px;white-space:nowrap}
.dcstrip{display:flex;flex-wrap:wrap;align-items:center;gap:6px 14px;font-size:14.5px;padding:7px 0;
  border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.dcp{font-family:var(--num);font-size:17px;font-variant-numeric:tabular-nums;color:var(--muted)}
.dcp b{color:var(--ink);font-weight:600}
.dctier{font-weight:700}
.dcx,.dcsfc{color:var(--muted)}
.dcsfc{display:inline-flex;align-items:center;gap:6px}
.bxs{display:inline-flex;gap:3px;vertical-align:middle}
.bx{font:600 15px/1 var(--num);width:24px;height:24px;display:inline-grid;place-items:center;
  border:1.5px solid var(--line);border-radius:3px;color:var(--muted)}
.bx.on{background:var(--ink);border-color:var(--ink);color:var(--bg)}
.bxdrop{font-size:13px;color:var(--muted);border:1.5px dashed var(--line);border-radius:3px;
  padding:2px 7px}
.dcm dl{margin:0;display:grid;grid-template-columns:4.8em 1fr;gap:5px 10px}
.dcm dt{color:var(--muted);font-size:14px;padding-top:2px}
.dcm dd{margin:0;max-width:72ch}
@media (max-width:480px){
  .dcm dl{grid-template-columns:1fr;gap:0}
  .dcm dt{padding-top:7px}
  .dcwhen{margin-left:0;flex-basis:100%}
  .dcopts li{grid-template-columns:1fr;gap:0}
}
"""
