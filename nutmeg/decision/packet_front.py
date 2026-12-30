"""分析包首页（2026-12-14 Jun 拍板）的两块：①今日盘面难度（页首第一块）、④票形对照（洞卡之后）。

首页顺序：今日盘面难度 → Nutmeg 当日推荐票（`packet_pick`）→ 洞卡（`packet_hole_card`）→ 票形对照
→ 底稿。不再用「空仓」作结论词：规则 a 的读数（许可单几条）照旧写在洞卡与底稿里，首页的结论块是
难度，不是出不出票。

只排版：P9 与它在参考分布里的位置由 `board_difficulty` 机械算（口径同回测脚本），票形历史成绩读
回测脚本落盘的小 JSON；缺价、缺参考文件就写「缺」，不补算、不建议换形。
"""
# ruff: noqa: E501  （HTML 模板一行一个元素，不折行）
from __future__ import annotations

import html
import math

from nutmeg.decision import board_difficulty as bd
from nutmeg.decision import free_allowance
from nutmeg.decision.bankroll import (
    MONTHLY_STOP_LOSS_YUAN,
    POOL_FROM,
    RENJIU_POOL_CAP_YUAN,
    SFC_POOL_CAP_YUAN,
    water_rule,
)

e = html.escape
_TIERS = "ABbCD"


def board_of(data_dir, issue: str, rows: list[dict], legs: dict) -> dict:
    """今天这一板的三面概率（0–1）与出处：zgzcw 最后一张快照（与回测同一口径）优先；没有就用旁车
    每行 `market`（出包时报价），再没有用 legs-base `fair`。→ {board: [...], source: str}"""
    from pathlib import Path

    from nutmeg.decision.crowd_source import load_board
    from nutmeg.decision.packet_pick import market_p

    try:
        loaded = load_board(Path(data_dir) / "zucai", issue)
    except (OSError, ValueError, KeyError):
        loaded = None
    if loaded is not None and len(loaded[1]) >= bd.PICK:
        fetched, board = loaded
        return {"board": [dict(m.p) for m in board],
                "source": f"zgzcw 快照 {str(fetched)[:16].replace('T', ' ')}（与回测同一口径）"}
    out = [p for r in rows if (p := market_p(r, legs.get(r["no"]) if isinstance(legs, dict) else None))]
    return {"board": [{"3": a / 100, "1": b / 100, "0": c / 100} for a, b, c in out],
            "source": "旁车 market / legs-base fair（没有 zgzcw 快照；回测用的是 zgzcw，口径略有差）"}


def _money(x: float) -> str:
    return f"¥{x:,.0f}"


def difficulty_of(view: dict) -> dict | None:
    """今天的难度读数（`board_difficulty.read`，含细档 `fine`）；价不够或没有参考 → None。"""
    board = view.get("board") or {"board": []}
    return bd.read(bd.log_p9(board["board"]), view.get("difficulty_ref"))


def render_difficulty(view: dict) -> str:
    rows = view["packet"]["rows"]
    board = view.get("board") or {"board": [], "source": "缺"}
    ref = view.get("difficulty_ref")
    lp9 = bd.log_p9(board["board"])
    got = bd.read(lp9, ref)
    counts = {t: sum(1 for r in rows if r.get("tier") == t) for t in _TIERS}
    comp = " · ".join(f"n{t} {counts[t]}" for t in _TIERS)
    bar = "".join(f'<span class="tbar k{t}" style="flex:{n}">{t} {n}</span>' for t, n in counts.items() if n)
    if lp9 is None:
        main = '<strong>缺</strong>'
        detail = f'<p>价不够 9 场，P9 算不出（价的出处：{e(board["source"])}）。</p>'
    else:
        p9 = bd.p9(board["board"])
        main = f'<strong>{p9 * 100:.2f}%</strong>'
        if got is None:
            detail = ("<p>参考分布缺（.nutmeg-data/reports/ 下没有 *-shape-difficulty-summary.json，"
                      "先跑 experiments/shape_difficulty_backtest.py --summary-json），分位与奖金量级写「缺」。</p>")
        else:
            sample = ref.get("sample") or {}
            cuts = ref.get("terciles") or []
            cut_txt = (f"三分位切点 P9 {math.exp(cuts[0]) * 100:.2f}% / {math.exp(cuts[1]) * 100:.2f}%"
                       if len(cuts) == 2 else "三分位切点缺")
            detail = (f'<ul class="df-list"><li><b>分位</b>：{sample.get("n", got["n"])} 期'
                      f'（{e(str(sample.get("from", "?")))}–{e(str(sample.get("to", "?")))}）里 P9 不高于今天的占 '
                      f'{got["pct"] * 100:.0f}%（越低越难）；落在<b>{e(got["band"] or "缺")}</b>段（{cut_txt}）。</li>'
                      f'<li><b>任九单注奖金（按回测回归换算）</b>：中位 {_money(got["median"])}，80% 区间 '
                      f'{_money(got["lo"])}–{_money(got["hi"])}。同一个 P9 下单注能差两个数量级。</li></ul>')
            detail += render_fine(got.get("fine"), ref, issue=view.get("issue"))
    src = f'价：{e(board["source"])}' + (f'；参考：reports/{e(ref["file"])}' if ref else "；参考：缺")
    return f'''<section id="difficulty" class="front"><h2>今日盘面难度</h2>
<div class="verdict df"><div class="vmain"><small>P9 · 最强 9 场热门全开的概率</small>{main}</div>
<div>{detail}<p class="df-note"><b>{e(bd.NOTE)}</b></p></div>
{f'<div class="tierbar" role="img" aria-label="板型构成：{e(comp)}">{bar}</div>' if bar else ""}
<p class="sub">构成（旁车档位）：{e(comp)}。P9＝按最大面从高到低取前 9 场的最大面概率连乘（A→B→b→C，D 先丢），口径同 experiments/shape_difficulty_backtest.py；{src}。</p></div>
</section>'''


def _pct(x) -> str:
    return f"{x * 100:+.0f}%" if isinstance(x, (int, float)) else "缺"


def caps_text(issue=None) -> str:
    """帽的一句（2026-12-19 Jun「替换成新口径」，26187 起；更早的期照旧文）。"""
    s = str(issue or "").strip()
    if s.isdigit() and int(s) >= free_allowance.FROM_ISSUE:
        old = (f"（2026-12-31 下单的 27001 期票仍按旧规则：按期玩法合计 ≤¥{free_allowance.OLD_PERIOD_YUAN:,}，"
               f"其中自由额度 ¥{free_allowance.OLD_FREE_YUAN}）") if int(s) == free_allowance.FROM_ISSUE else ""
        return (f"任九加胜负彩一期 ≤¥{free_allowance.MAIN_YUAN:,}（推荐位任九一张 ≤¥{RENJIU_POOL_CAP_YUAN}、"
                f"胜负彩最多两张合计 ≤¥{SFC_POOL_CAP_YUAN}），进球彩加半全场 ≤¥{free_allowance.POOL_YUAN}，倍投也不越帽；"
                f"上限之内审票只显示、不拦，放不下的整张记破例；月池 ¥{MONTHLY_STOP_LOSS_YUAN:,} 用完后"
                f"{water_rule(POOL_FROM)}。{old}")
    if s.isdigit() and int(s) >= 26187:
        return "胜负彩一张 ≤¥512、任九 1–2 张合计 ≤¥512、一期最多 3 张合计 ≤¥1,024，止损、刹车照旧，倍投也不越帽。"
    return "单票 ¥800、每期 ¥1,000 帽与止损、刹车照旧，倍投也不越帽。"


def render_fine(fine: dict | None, ref: dict | None, issue=None) -> str:
    """细档（2026-12-15 Jun：难度分细、每档给版型建议）：今天在第几档、七档阶梯（本档加粗）、本档版型
    建议与样本外读数。参考文件没有细档 → 写「缺」与怎么补。只排版，数全取自回测小 JSON。"""
    bands = (ref or {}).get("bands") if isinstance(ref, dict) else None
    if not fine or not isinstance(bands, dict):
        return ('<p class="sub">细档：缺（参考文件没有 bands；跑 experiments/shape_difficulty_backtest.py '
                "--slip-cap 800 --fine-bands 7 --summary-json …）。</p>")
    lo, hi = fine.get("pct") or ["?", "?"]
    p_lo, p_hi = fine.get("p9") or [0, 0]
    head = (f'<p class="df-fine"><b>细档：第 {fine["rank"]}/{fine["of"]} 档「{e(str(fine["name"]))}」</b>'
            f'（150 期分位 {lo:.0f}–{hi:.0f}%，P9 {p_lo * 100:.2f}%–{p_hi * 100:.2f}%）</p>')
    trs = []
    for it in bands.get("items") or []:
        base = (it.get("shapes") or {}).get("R-2单7双") or {}
        nine = it.get("nine_all") or [None, None]
        q = it.get("prize_q") or [0, 0]
        adv = it.get("advice") or {}
        word = bd._short(adv.get("main")) + ("·倍投" if adv.get("mult") else "") + ("·冲14场" if adv.get("sfc") else "")
        cls = ' class="on"' if it.get("rank") == fine.get("rank") else ""
        trs.append(f'<tr{cls}><td>{it.get("rank")} {e(str(it.get("name")))}</td>'
                   f'<td class="num">{(it.get("pct") or [0, 0])[0]:.0f}–{(it.get("pct") or [0, 0])[1]:.0f}%</td>'
                   f'<td class="num">{(it.get("p9") or [0, 0])[0] * 100:.2f}–{(it.get("p9") or [0, 0])[1] * 100:.2f}%</td>'
                   f'<td class="num">{nine[0]}/{nine[1]}</td><td class="num">{base.get("hits", "缺")}/{base.get("n", "缺")}</td>'
                   f'<td class="num">{_money(it.get("prize_med") or 0)}<div class="sub">{_money(q[0])}–{_money(q[1])}</div></td>'
                   f'<td class="num">{it.get("big", "缺")}</td><td>{e(word)}</td><td>{e(str(adv.get("analysis", "缺")))}</td></tr>')
    ladder = ('<div class="scroll"><table class="df-ladder"><thead><tr><th>档</th><th>分位</th><th>P9</th>'
              '<th>9 热门全开</th><th>2单7双 中</th><th>任九单注中位<div class="sub">四分位</div></th>'
              '<th>单注 &gt;¥1万</th><th>版型建议</th><th>分析价值</th></tr></thead>'
              f'<tbody>{"".join(trs)}</tbody></table></div>')
    lines = "".join(f"<li><b>{e(k)}</b>：{e(v)}</li>" for k, v in bd.advice_lines(fine))
    oos = bands.get("oos") or {}
    by, fx = oos.get("by_band") or {}, oos.get("fixed") or {}
    oos_txt = (f'样本外（{e("–".join(oos.get("first") or []))} 定切点并按档挑形，{e("–".join(oos.get("second") or []))} 照打）：'
               f'按档择形回报率 {_pct(by.get("roi"))}、去掉最大一注 {_pct(by.get("roi_ex_top"))}；每期 2单7双 '
               f'{_pct(fx.get("roi"))}、{_pct(fx.get("roi_ex_top"))}。') if by and fx else ""
    rules = bands.get("rules") or {}
    return (head + f'<div class="df-adv"><b>本档版型建议</b><ul>{lines}</ul></div>' + ladder
            + f'<p class="sub">每档约 21 期，单档的命中与回报率噪声很大；建议按事前写定的判据从回测里机械读出：'
              f'换主形——{e(str(rules.get("switch", "缺")))}；倍投——{e(str(rules.get("mult", "缺")))}；'
              f'冲 14 场——{e(str(rules.get("sfc", "缺")))}；分析价值——{e(str(rules.get("analysis", "缺")))}。{oos_txt}'
              f'{caps_text(issue)}</p>')


def _braked(view: dict) -> bool:
    """单票上限低于这一期初稿原价的帽＝刹车生效。帽按期号取（26190 起 ¥512，以前 ¥800），所以
    Jun 另裁「不减半、照 ¥512」的期不再被当成刹车；26189 及以前的页面照旧。"""
    from nutmeg.decision.zucai_draft import default_cap

    brake = view.get("brake")
    return isinstance(brake, dict) and isinstance(brake.get("slip_yuan"), (int, float)) \
        and brake["slip_yuan"] < default_cap(view["issue"])


def _channel(s: dict) -> str:
    if s.get("channel"):
        return str(s["channel"])
    return "shengfucai" if len(s.get("faces") or {}) == 14 else "renjiu"


def _from_draft(view: dict, channel: str, label: str, key: str = "draft") -> dict | None:
    """`key`＝"draft"（滚动的 draft.json）或 "draft_d0"（只写一次的 D0 文件，没有时 view 里放的是
    draft.json）。"""
    doc = view.get(key) if key in view else view.get("draft")
    src = "draft-d0.json" if (doc or {}).get("d0_of") else "draft.json"
    for c in (doc or {}).get("candidates") or []:
        if c.get("channel") == channel and c.get("label") == label and isinstance(c.get("faces"), dict):
            return {"label": label, "faces": c["faces"], "price": c.get("stake_yuan"),
                    "p": c.get("p_all"), "src": f"{src}「{label}」"}
    return None


def _draft_slot(view: dict, listed: list[dict], channel: str) -> dict | None:
    """初稿 D0（任九）/ 胜负彩初稿：默认原价，刹车生效（单票帽低于初稿原价的帽）换刹车档。旁车列了对应那一版
    （标签带不带「刹车」）就用旁车的（出包时的预审数）；没列从 draft.json 取对应那一版（任九从只写一次的
    `<期>-draft-d0.json` 取，没有才退回 draft.json，2026-12-19）；都没有才退到旁车里同通道的另一版。"""
    braked = _braked(view)
    mine = [s for s in listed if "初稿" in str(s.get("label")) and _channel(s) == channel]
    pref = [s for s in mine if ("刹车" in str(s.get("label"))) == braked]
    if pref:
        return {**pref[0], "src": "旁车"}
    got = _from_draft(view, channel, "刹车档" if braked else "初稿",
                      key="draft_d0" if channel == "renjiu" else "draft")
    return got or ({**mine[0], "src": "旁车"} if mine else None)


def latest_companion(view: dict) -> dict | None:
    """② 初稿 D0 的附行「初稿最新版」（2026-12-19）：滚动的 draft.json 任九初稿与 D0 不同时才有，
    标出差在哪几场；两版相同或没有 D0 文件 → None。不是第六形，只跟在 ② 下面。"""
    from nutmeg.decision import draft_d0

    v = view.get("draft_versions")
    if not v:
        return None
    got = _from_draft(view, "renjiu", "刹车档" if _braked(view) else "初稿")
    if not got:
        return None
    return {"slot": "② 附 初稿最新版", "shape": {**got, "label": f"初稿最新版 {v.get('latest_hash')}"},
            "note": "", "diff": f"与 D0 {v.get('d0_hash')} 不同：{draft_d0.diff_text(v)}"}


def five_shapes(view: dict) -> list[dict]:
    """票形对照的五行（2026-12-14 Jun 拍板，只留五形）：① 14 场看法稿 ② 初稿 D0 ③ 胜负彩初稿
    ④ 字典主形 ⑤ 白防线形。旁车 `alternatives` 里别的形（替代 3单6双、按研究盖平的变体、4单5双、
    1单8双、帽内 max-P、丢光 C 档形）不再显示。每项 {slot, shape|None, note}。"""
    from nutmeg.decision import view_draft

    packet = view["packet"]
    listed = [s for s in packet.get("alternatives") or [] if isinstance(s, dict)]
    doc = view.get("view_draft")
    look = None
    if doc:
        look = {"label": view_draft.LABEL, "faces": doc["faces"], "price": doc.get("sfc_yuan"),
                "p": doc.get("p"), "src": "draft.json 研究处方", "view": True}
    main = packet.get("main_shape") if isinstance(packet.get("main_shape"), dict) else None
    white = next((s for s in listed if "白防线" in str(s.get("label")) and _channel(s) == "renjiu"), None)
    white = {**white, "src": "旁车"} if white else _from_draft(view, "renjiu", "参考·白防线形")
    return [
        {"slot": "① 14 场看法稿", "shape": look, "note": "缺 draft.json 的研究处方"},
        {"slot": "② 初稿 D0", "shape": _draft_slot(view, listed, "renjiu"),
         "note": "旁车与 draft.json 都没有"},
        {"slot": "③ 胜负彩初稿", "shape": _draft_slot(view, listed, "shengfucai"),
         "note": "旁车与 draft.json 都没有"},
        {"slot": "④ 字典主形", "shape": {**main, "src": "旁车"} if main else None,
         "note": "旁车没有主形"},
        {"slot": "⑤ 白防线形", "shape": white, "note": "旁车与 draft.json 都没有"},
    ]


def render_shapes(view: dict) -> str:
    """票形对照：只列五形（2026-12-14），每张旁边是同形在回测里的机械重放成绩。"""
    from nutmeg.decision import view_draft

    ref = view.get("difficulty_ref")
    trs = []
    items = []
    for item in five_shapes(view):
        items.append(item)
        if item["slot"].startswith("②") and (extra := latest_companion(view)):
            items.append(extra)
    for item in items:
        s = item["shape"]
        if s is None:
            trs.append(f'<tr><td><b>{e(item["slot"])}</b></td><td colspan="6" class="sub">缺：{e(item["note"])}</td></tr>')
            continue
        if s.get("view"):
            doc = view["view_draft"]
            form = f"{view_draft.shape_text(doc)}（14 场）"
            h = '<td colspan="4" class="sub">不是票，不回测</td>'
            p_txt = f"{s['p'] * 100:.4f}%（按市场价）" if isinstance(s.get("p"), (int, float)) else "缺"
            price = (f"¥{s['price']:,}（胜负彩全买）" if isinstance(s.get("price"), (int, float)) else "缺")
        else:
            key = bd.shape_key(s.get("faces") or {})
            form = f"{key[1]}单{key[2]}双" + (f"{key[3]}包" if key[3] else "") if key else "缺"
            price = f"¥{s['price']:,}" if isinstance(s.get("price"), (int, float)) else "缺"
            p_txt = f"{s['p'] * 100:.2f}%" if isinstance(s.get("p"), (int, float)) else "缺"
            hist = bd.history_for(s, ref)
            if ref is None:
                h = '<td colspan="4" class="sub">参考文件缺</td>'
            elif hist is None:
                why = "研究处方形，机械重放不了" if "初稿" in str(s.get("label")) + str(s.get("role")) else "回测里没有同形"
                h = f'<td colspan="4" class="sub">{why}</td>'
            else:
                h = (f'<td>{e(hist["name"])}</td><td class="num">{hist["hits"]}/{hist["n"]}</td>'
                     f'<td class="num">{_pct(hist.get("roi"))}</td><td class="num">{_pct(hist.get("roi_ex_top"))}</td>')
        sub = " · ".join(x for x in (str(s.get("label") or ""), form, f"取自{s.get('src')}",
                                     item.get("diff") or "") if x)
        cls = ' class="view"' if s.get("view") else ""
        trs.append(f'<tr{cls}><td><b>{e(item["slot"])}</b><div class="sub">{e(sub)}</div></td>'
                   f'<td class="num">{price}</td><td class="num">{p_txt}</td>{h}</tr>')
    sample = (ref or {}).get("sample") or {}
    brake = "刹车生效，初稿取刹车档" if _braked(view) else "初稿取原价（刹车生效时换刹车档）"
    return f'''<section id="shapes" class="front"><h2>票形对照</h2>
<p class="lead">只列五形（2026-12-14 Jun 定）：14 场看法稿（不计成本，只看不买）、初稿 D0、胜负彩初稿、字典主形、白防线形；{brake}。{"② 下面的「初稿最新版」是附行：滚动重建的初稿与只写一次的 D0 不同时才出现。" if view.get("draft_versions") else ""}右边是同一票形在 {e(str(sample.get("n", "?")))} 期（{e(str(sample.get("from", "?")))}–{e(str(sample.get("to", "?")))}）按当期市场价机械重出（单挑最大面、双排最小面）、用官方单注奖金结算的成绩——测的是票形底色，不含研究与许可，也不是这张票本身。</p>
<div class="scroll"><table class="sh"><thead><tr><th>票形</th><th>价</th><th>全对（出包时）</th><th>历史同形</th><th>中/期</th><th>回报率</th><th>去掉最大一注</th></tr></thead>
<tbody>{"".join(trs)}</tbody></table></div>
<p class="sub">不再列：替代 3单6双、按研究盖平的变体、易段 4单5双、1单8双、帽内 max-P、丢光 C 档形（2026-12-14 Jun 淘汰；旁车里旧包写了的也不显示）。正回报率几乎都来自一两期大奖，去掉最大一注那一列更接近常态；形与形的差大多在区间里分不开（回测报告：reports/{e(str((ref or {}).get("report") or "2026-12-14-shape-difficulty-backtest.md"))}；参考文件 {e(str((ref or {}).get("file") or "缺"))}）。</p>
</section>'''
