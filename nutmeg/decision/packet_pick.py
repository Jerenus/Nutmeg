"""Nutmeg 当日推荐票（2026-12-14 Jun 拍板；分析包首页难度块之后）。

旁车顶层 `pick`，由出包的 agent 填：

```json
{"label": "2单7双", "channel": "renjiu",
 "faces": {"1": "31", "8": "3", ...},           // 任九 9 场或胜负彩 14 场，面按 310 顺序
 "price": 256, "p": 0.0772,                     // betslip preview 的数
 "summary": "一句总判断",
 "why": "为什么是这一套（综合难度档、洞卡、研究判断后最有机会）",   // 2026-12-15 起必填
 "deviations": [{"no": "6", "face": "10", "reason": "研究保平、拜仁攻防两端缺人",
                 "prediction": "霍芬海姆不输；拜仁进球 ≤1"}]}
```

骨架约定（写进 `.claude/commands/zucai-packet.md`「Nutmeg 当日推荐票」）：
- 骨架是洞卡的骨架：**单写价格最大面，双排价格最小面**，包全写。
- 偏离骨架的格（单不是最大面、双排的不是最小面）必须在 `deviations` 里带理由和**可核预测**
  （赛后能对的一句话）。
- 不许可的单（`packet_doc.licensed_single` 为假；26185 起 B/b 档＝有否决项）最多一条；优先放对手打不了的场（研究 q3a ✗）。
- 研究预警 ≥2 条（`white_line.warnings`）的场不当单。

2026-12-15（Jun：首页方案必须是 Nutmeg 当天综合判断最有机会的那一套，不然他不会看）：`why` 必填——
一句为什么选这一套（难度档、洞卡、研究判断怎么合到这张票上）；与字典主形 / 白防线形 / 初稿同面的，页面
标「与机械形同面」，why 里要写明综合判断后为什么仍是它——机械默认形不能冒充推荐。没有 pick 时页面
醒目标「缺」，`packet-check` 报缺项（`packet_doc._front_errors`）。

本模块只核对与排版：`audit` 逐格比骨架、数不许可的单与预警；不判票好不好，不改任何一格。
`judgment packet-check` 从 `PICK_REQUIRED_FROM` 起要求这个字段并读 `audit` 的错误。
"""
# ruff: noqa: E501  （HTML 模板一行一个元素，不折行）
from __future__ import annotations

import html

from nutmeg.decision.betslip import BetslipError, parse_faces

e = html.escape

PICK_REQUIRED_FROM = 26185
_AT = {"3": 0, "1": 1, "0": 2}


def market_p(row: dict, leg: dict | None) -> list[float] | None:
    """一场的市场 3/1/0（百分数）：旁车 `market`（出包时的报价）优先，再退 legs-base `fair`。"""
    quoted = row.get("market") or {}
    if all(isinstance(quoted.get(f), (int, float)) for f in "310"):
        return [float(quoted[f]) for f in "310"]
    fair = (leg or {}).get("fair") or {}
    if all(isinstance(fair.get(k), (int, float)) for k in ("home", "draw", "away")):
        return [fair[k] * 100 for k in ("home", "draw", "away")]
    return None


def skeleton(p: list[float] | None, width: int) -> str | None:
    """骨架面：单＝最大面，双＝排掉最小面，包＝310。没有价 → None。"""
    if width == 3:
        return "310"
    if not p or width not in (1, 2):
        return None
    ranked = sorted("310", key=lambda f: (-p[_AT[f]], "310".index(f)))
    keep = ranked[:width]
    return "".join(f for f in "310" if f in keep)


def _warnings(leg: dict | None) -> list[str] | None:
    from nutmeg.decision.white_line import warnings

    if not leg or not leg.get("fair"):
        return None
    try:
        return warnings(leg)
    except (KeyError, TypeError, ValueError):
        return None


def _q3a_x(row: dict, leg: dict | None) -> bool | None:
    lq = (leg or {}).get("license_questions") or {}
    if isinstance(lq.get("q3a_opponent_scores"), bool):
        return lq["q3a_opponent_scores"] is False
    c1 = row.get("c1") if isinstance(row.get("c1"), dict) else {}
    text = str(c1.get("q3a") or "").lstrip()
    return True if text.startswith("✗") else False if text.startswith("✓") else None


def audit(pick, rows: dict[str, dict], legs: dict, *, fatigue: dict[str, dict] | None = None) -> dict:
    """→ {cells: [...], errors: [...], notes: [...]}。`rows` 是旁车 by_no，`legs` 是 legs-base legs。
    pick 不是对象 → errors 写明；格子按场号排。`fatigue` 是 {场号: 翻车两步读数}（页面传，
    `packet-check` 不传）：两步成立的场当单时提示写明为什么——只是提示，不算错。"""
    from nutmeg.decision.packet_doc import licensed_single

    if not isinstance(pick, dict):
        return {"cells": [], "errors": ["pick 要写成对象（faces、price、p、summary、deviations）"],
                "notes": []}
    errors: list[str] = []
    notes: list[str] = []
    faces = pick.get("faces")
    if not isinstance(faces, dict) or len(faces) not in (9, 14):
        errors.append("pick.faces 要写任九 9 场或胜负彩 14 场")
        faces = faces if isinstance(faces, dict) else {}
    for key, what in (("price", "票价"), ("p", "全对概率")):
        if not isinstance(pick.get(key), (int, float)) or isinstance(pick.get(key), bool):
            errors.append(f"pick.{key}（{what}）要写数（照抄 betslip preview）")
    if not str(pick.get("summary") or "").strip():
        errors.append("pick.summary 要写一句总判断")
    if not str(pick.get("why") or "").strip():
        errors.append("pick.why 要写一句为什么选这一套（综合难度档、洞卡、研究判断后最有机会）")
    devs: dict[str, dict] = {}
    for i, d in enumerate(pick.get("deviations") or [], 1):
        if not isinstance(d, dict):
            errors.append(f"pick.deviations 第 {i} 项不是对象")
            continue
        missing = [k for k in ("no", "face", "reason", "prediction") if not str(d.get(k) or "").strip()]
        if missing:
            errors.append(f"pick.deviations 第 {i} 项缺 {'、'.join(missing)}")
        devs[str(d.get("no") or "").strip()] = d
    cells = []
    for no in sorted(faces, key=lambda x: int(x) if str(x).isdigit() else 99):
        face = str(faces[no])
        try:
            canon = parse_faces(face)
        except BetslipError:
            canon = None
        if canon != face:
            errors.append(f"pick 场 {no} 面 {face} 应写成 310 顺序的不重复组合")
            continue
        no = str(no)
        row = rows.get(no)
        if row is None:
            errors.append(f"pick 场 {no} 不在决策表里")
            continue
        leg = legs.get(no) if isinstance(legs, dict) else None
        p = market_p(row, leg)
        skel = skeleton(p, len(face))
        deviates = skel is not None and face != skel
        single = len(face) == 1
        licensed = licensed_single(row, leg)
        warns = _warnings(leg)
        cell = {"no": no, "face": face, "skeleton": skel, "deviates": deviates,
                "explained": no in devs, "single": single, "licensed": licensed,
                "warnings": warns, "q3a_x": _q3a_x(row, leg), "deviation": devs.get(no)}
        cells.append(cell)
        if skel is None and len(face) < 3:
            notes.append(f"场 {no} 没有市场价，骨架核不了")
        if deviates and no not in devs:
            errors.append(f"场 {no} {face} 偏离骨架 {skel}，要在 deviations 写理由和可核预测")
        two = (fatigue or {}).get(no) or {}
        if single and two.get("state") == "yes":
            notes.append(f"场 {no} 当单，但翻车两步成立（热门疲劳高 × 对手能抓 "
                         f"{two['exploit'].get('label') or two['exploit']['level']}）——写明为什么仍单")
        if single and warns is not None and len(warns) >= 2:
            errors.append(f"场 {no} 研究预警 {len(warns)} 条（{'、'.join(warns)}），不当单")
    unlicensed = [c for c in cells if c["single"] and not c["licensed"]]
    if len(unlicensed) > 1:
        errors.append("不许可的单最多一条（现有 " + "、".join(c["no"] for c in unlicensed) + "）")
    if len(unlicensed) == 1 and unlicensed[0]["q3a_x"] is not True:
        alt = [c["no"] for c in cells if not c["single"] and c["q3a_x"] is True]
        if alt:
            notes.append(f"不许可的单放在场 {unlicensed[0]['no']}（对手能进球）；对手打不了的场 "
                         f"{'、'.join(alt)} 在票里是双——约定是优先放后者，写明为什么")
    for no in devs:
        if no not in {c["no"] for c in cells}:
            notes.append(f"deviations 写了场 {no}，但它不在推荐票里")
    return {"cells": cells, "errors": errors, "notes": notes}


def render(view: dict, matches: dict[str, dict]) -> str:
    """首页第二块（锚点 `pick`）。字段缺 → 写「缺」，只排版。"""
    pick = view["packet"].get("pick")
    head = '<section id="pick" class="front"><h2>Nutmeg 当日推荐票</h2>'
    if pick is None:
        return (head + '<div class="pk-missing" role="alert">缺：旁车没有 pick 字段——这一期没有 Nutmeg '
                "当日推荐票。推荐票是必填项：综合难度档、洞卡与研究判断后最有机会的那一套，带一句为什么选它；"
                "机械默认形（字典主形、白防线、初稿）不能顶替（见 zucai-packet.md「Nutmeg 当日推荐票」；"
                "packet-check 26185 起报缺项）。</div></section>")
    from nutmeg.decision.fatigue_upset import of_view
    from nutmeg.decision.packet_merged import fav_face

    rows = view["packet"]["by_no"]
    two = {no: of_view(view, r, fav_face((matches.get(no) or {}).get("p"))) for no, r in rows.items()}
    result = audit(pick, rows, view.get("legs") or {}, fatigue=two)
    by_no = {c["no"]: c for c in result["cells"]}
    strip = []
    for r in view["packet"]["rows"]:
        c = by_no.get(r["no"])
        kind = "none" if not c else ("single" if c["single"] else "double")
        mark = " dev" if c and c["deviates"] else ""
        strip.append(f'<div class="cell {kind}{mark}"><span class="cn">{r["no"]}</span>'
                     f'<span class="cf">{e(c["face"]) if c else "·"}</span></div>')
    price = f"¥{pick['price']:,}" if isinstance(pick.get("price"), (int, float)) else "缺"
    p = f"{pick['p'] * 100:.2f}%" if isinstance(pick.get("p"), (int, float)) else "缺"
    unl = [c["no"] for c in result["cells"] if c["single"] and not c["licensed"]]
    lic = [c["no"] for c in result["cells"] if c["single"] and c["licensed"]]
    singles = (f"许可单 {len(lic)} 条" + (f"（{'、'.join(lic)}）" if lic else "")
               + f"，不许可的单 {len(unl)} 条" + (f"（{'、'.join(unl)}）" if unl else ""))
    trs = []
    for c in result["cells"]:
        if not c["deviates"] and not c["deviation"]:
            continue
        d = c["deviation"] or {}
        name = matches.get(c["no"], {}).get("name", "")
        trs.append(f'<tr><td>{e(c["no"])} {e(name)}</td><td>{e(c["face"])}<div class="sub">骨架 {e(c["skeleton"] or "缺")}</div></td>'
                   f'<td>{e(str(d.get("reason") or "缺"))}</td><td>{e(str(d.get("prediction") or "缺"))}</td></tr>')
    devs = ('<table class="pk"><thead><tr><th>场</th><th>面</th><th>为什么偏离骨架</th><th>可核预测</th></tr></thead>'
            f'<tbody>{"".join(trs)}</tbody></table>') if trs else '<p class="sub">每一格都照骨架（单写最大面、双排最小面）。</p>'
    issues = "".join(f'<li class="bad">{e(x)}</li>' for x in result["errors"]) + "".join(
        f'<li>{e(x)}</li>' for x in result["notes"])
    label = e(str(pick.get("label") or "推荐票"))
    twin = mechanical_twin(pick, view)
    why = str(pick.get("why") or "").strip()
    why_html = (f'<p class="pk-why"><b>为什么是这一套</b>：{e(why)}</p>' if why else
                '<div class="pk-missing">缺：pick.why（为什么选这一套）没有写。</div>')
    if twin:
        why_html += (f'<p class="pk-chk bad">与{e(twin)}同面（机械形）——why 里要写明综合判断后为什么仍是它，'
                     "机械默认形不能冒充推荐。</p>")
    from nutmeg.decision.packet_front import difficulty_of

    fine = (difficulty_of(view) or {}).get("fine")
    band = (f'<p class="sub">本期难度：第 {fine["rank"]}/{fine["of"]} 档「{e(str(fine["name"]))}」，本档版型建议主形 '
            f'{e(_short(fine))}（见上一块）。</p>') if fine else ""
    return f'''{head}
<p class="pk-sum"><b>{e(str(pick.get("summary") or "缺"))}</b></p>{why_html}{band}
<div class="tk"><div class="tkh"><b>{label}</b></div><div class="strip">{"".join(strip)}</div>
<div class="tkn"><span><small>票价</small>{price}</span><span><small>全对概率</small>{p}</span><span><small>单</small>{e(singles)}</span></div></div>
{devs}{f'<ul class="pk-chk">{issues}</ul>' if issues else ""}
<p class="sub">骨架约定：单写价格最大面，双排价格最小面；偏离骨架的格带理由和可核预测；不许可的单最多一条、优先对手打不了的场（研究 q3a ✗）；预警 ≥2 条的场不当单。本节核对取自旁车 pick 与决策表行、legs-base，只排版，不改票。票面由 Jun 定。</p>
</section>'''


def _short(fine: dict) -> str:
    from nutmeg.decision.board_difficulty import _short as short

    return short((fine.get("advice") or {}).get("main"))


def mechanical_twin(pick: dict, view: dict) -> str | None:
    """推荐票的面和哪一张机械形一模一样（字典主形、draft.json 的初稿 / 白防线形）→ 那张的名字；都不同 → None。"""
    faces = pick.get("faces") if isinstance(pick, dict) else None
    if not isinstance(faces, dict) or not faces:
        return None
    mine = {str(k): str(v) for k, v in faces.items()}
    main = (view.get("packet") or {}).get("main_shape")
    cands = [("字典主形", (main or {}).get("faces"))] if isinstance(main, dict) else []
    d0 = view.get("draft_d0") if isinstance(view.get("draft_d0"), dict) else {}
    if d0.get("d0_of"):         # 只写一次的初稿 D0（2026-12-19）；与滚动版同面时先报 D0
        for c in d0.get("candidates") or []:
            if isinstance(c, dict) and c.get("label") in ("初稿", "刹车档"):
                cands.append((f"draft-d0.json「{c['label']}」", c.get("faces")))
    for c in (view.get("draft") or {}).get("candidates") or []:
        if isinstance(c, dict) and c.get("label") in ("初稿", "刹车档", "参考·白防线形"):
            cands.append((f"draft.json「{c['label']}」", c.get("faces")))
    for name, other in cands:
        if isinstance(other, dict) and {str(k): str(v) for k, v in other.items()} == mine:
            return name
    return None
