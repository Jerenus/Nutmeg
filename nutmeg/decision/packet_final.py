# ruff: noqa: E501  （HTML 模板一行一个元素，不折行）
"""分析包首页的终审块（Jun 2026-12-19；契约与核对在 `final_review`）。

首页顺序（26187 起，写了 `final` 的包）：盘面难度 → **终审定稿**（胜负彩、任九、进球彩；锚点 `final`）→
**人裁清单**（锚点 `rulings`）→ 洞卡 → 票形对照。原来「Nutmeg 当日推荐票」的位置由终审定稿接替；旧包
（没有 `final`）照旧排推荐票。26191 起（或旁车写了 `two_paths`）终审定稿标成「分析链·主形」，紧跟「按价最优·只对照，
不是推荐」与交叉格（`two_paths`，锚点 `twopaths`）。逐场卡卡头加一行终审标记（T1）、规则翻车面与三种双选组合的依据强度（T3）。

只排版：注数与金额由 `final_review` 按票面现算，全对概率照抄旁车（betslip preview-set 的数）。
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

from nutmeg.decision import double_basis, match_shape, packet_swaps, two_paths, upset_tier
from nutmeg.decision import final_review as fr

e = html.escape

CSS = """
.fn-tk{border:2px solid var(--ink);padding:14px 16px;display:grid;gap:10px;max-width:760px;margin:10px 0 16px}
.fn-tk .strip9{display:grid;grid-template-columns:repeat(14,minmax(0,1fr));gap:3px}
.fn-why{margin:4px 0;max-width:78ch}
.fn-line{font-size:13.5px;color:var(--muted);margin-top:4px;line-height:1.5}
.fn-line b{color:var(--ink);font-weight:600}
.fn-unruled{color:var(--hit);font-weight:600}
.fn-line.fn-zero b,b.fn-zero{color:var(--hit)}
table.fn{width:100%;border-collapse:collapse;font-size:14px}
table.fn th{text-align:left;font-size:12.5px;color:var(--muted);font-weight:600;border-bottom:2px solid var(--ink);padding:7px 6px}
table.fn td{border-bottom:1px solid var(--line);padding:7px 6px;vertical-align:top}
.fn-wrap{overflow-x:auto}
details.fn-ruled,details.fn-gates{margin:8px 0}
details.fn-gates>summary{cursor:pointer;color:var(--accent);font-size:13.5px;padding:4px 0}
details.fn-ruled>summary{cursor:pointer;color:var(--accent);font-size:14.5px;padding:6px 0}
tr.fn-nb td{border-top:0;padding-top:0;font-size:13.5px;line-height:1.55}
.fn-catch{display:block;font-size:12.5px;color:var(--muted);margin-top:2px}
@media (max-width:640px){.fn-tk .strip9{grid-template-columns:repeat(7,minmax(0,1fr))}}
"""


def _strip(faces: dict, rows: list[dict]) -> str:
    out = []
    for r in rows:
        face = str(faces.get(r["no"]) or "")
        kind = "none" if not face else {1: "single", 2: "double", 3: "full"}.get(len(face), "none")
        out.append(f'<div class="cell {kind}"><span class="cn">{e(r["no"])}</span>'
                   f'<span class="cf">{e(face) if face else "·"}</span></div>')
    return f'<div class="strip9">{"".join(out)}</div>'


def _money(cost: dict | None) -> str:
    return f"{cost['notes']} 注 · ¥{cost['price']:,}" if cost else "缺（面写坏了，注数算不出）"


def _p(x) -> str:
    return f"{x * 100:.2f}%" if isinstance(x, (int, float)) and not isinstance(x, bool) else "缺"


def _ticket(title: str, faces: dict, rows: list[dict], cost: dict | None, p, why: str | None, cap: int,
            zero: str = "") -> str:
    over = cost is not None and cost["price"] > cap
    warn = f'<p class="fn-unruled">超过 ¥{cap} 帽</p>' if over else ""
    return (f'<div class="fn-tk"><div><b>{e(title)}</b></div>{_strip({str(k): str(v) for k, v in (faces or {}).items()}, rows)}'
            f'<div class="tkn"><span><small>注数·金额</small>{e(_money(cost))}</span><span><small>全对概率（只展示）</small>{_p(p)}</span></div>'
            f'{warn}{zero}{f"<p class=fn-why>{e(why)}</p>" if why else ""}</div>')


def _marginals(table) -> tuple[list[float], list[float]] | None:
    """JQ1 票里一场的联合比分表（主进球 × 客进球，末格＝3+）→ (主 0/1/2/3+, 客 0/1/2/3+)。"""
    if not isinstance(table, list) or not table or not all(isinstance(r, list) and r for r in table):
        return None
    try:
        home = [float(sum(r)) for r in table]
        away = [float(sum(r[j] for r in table)) for j in range(len(table[0]))]
    except (TypeError, ValueError):
        return None
    return home, away


def _dist(xs) -> str:
    if not isinstance(xs, list) or not xs:
        return "缺"
    labels = ["0", "1", "2", "3+"] if len(xs) == 4 else [str(i) for i in range(len(xs))]
    return " ".join(f"{lab}:{x * 100:.0f}%" for lab, x in zip(labels, xs, strict=False))


def _jq1_match(m: dict, priced: list[dict]) -> dict | None:
    """进球彩一场 → JQ1 纸面票里同一场（主客同向、队名同名 / 简称 / 别名表同一支队）。对不上 → None，
    页面写缺，不按位置顶上（Jun 2026-12-24 同意；此前按第几行取，场次换了顺序会接到别的场）。"""
    from nutmeg.decision.packet_crosscheck import same_team, team_resolver

    home, away = str(m.get("home") or "").strip(), str(m.get("away") or "").strip()
    if not home or not away or not priced:
        return None
    resolve = team_resolver()
    hits = [x for x in priced if same_team(home, str(x.get("home") or ""), resolve)
            and same_team(away, str(x.get("away") or ""), resolve)]
    return hits[0] if len(hits) == 1 else None


def _jqc(jqc, jq1: dict | None, shapes: list[dict] | None = None) -> str:
    """进球彩节（Jun 2026-12-19「只出分析，不出票」）：四场的进球判断 + 市场隐含分布 + JQ1 纸面票并排。"""
    priced = [m for m in (jq1 or {}).get("matches") or [] if isinstance(m, dict)]
    if not isinstance(jqc, dict):
        body = '<div class="pk-missing">缺：final.jqc（进球彩节）。</div>'
    elif str(jqc.get("missing") or "").strip():
        body = f'<p class="notice">进球彩：缺——{e(str(jqc["missing"]))}</p>'
    else:
        trs = []
        for i, m in enumerate(jqc.get("matches") or []):
            if not isinstance(m, dict):
                continue
            got = _marginals((_jq1_match(m, priced) or {}).get("table"))
            home = m.get("home_dist") or (got[0] if got else None)
            away = m.get("away_dist") or (got[1] if got else None)
            leans = ""
            if any(k in m for k in ("script", "home_lean", "away_lean")):
                bits = [f"这场：{m.get('script') or '缺'}"]
                for side, cn, dist in (("home", "主", home), ("away", "客", away)):
                    basis = m.get(f"{side}_basis") if isinstance(m.get(f"{side}_basis"), dict) else {}
                    vs = fr.jqc_vs_market(m.get(f"{side}_lean"), dist) or f"倾向 {m.get(f'{side}_lean') or '缺'} 球（市场分布缺）"
                    why = "；".join(f"{lab} {basis.get(k) or '缺'}" for k, lab in
                                   (("attack", "进攻"), ("defense", "对手防守"), ("lineup", "阵容")))
                    bits.append(f"{cn}队 {vs}（{why}）")
                leans = "<br>" + "<br>".join(e(b) for b in bits)
            if shapes is not None:
                leans += "<br>" + e("象限（只列，只作参考）：" + match_shape.line(shapes[i] if i < len(shapes) else None))
            trs.append(f'<tr><td>{e(str(m.get("no") or i + 1))} {e(str(m.get("home") or ""))}–{e(str(m.get("away") or ""))}</td>'
                       f'<td>{e(str(m.get("read") or "缺"))}{leans}</td><td>主 {e(_dist(home))}<br>客 {e(_dist(away))}</td></tr>')
        body = (f'<p class="sub">第 {e(str(jqc.get("issue") or "缺"))} 期 · 只出分析，不出票（Jun 2026-12-19）</p>'
                '<div class="fn-wrap"><table class="fn"><thead><tr><th>场</th><th>进球判断</th><th>市场隐含（JQ1 冻结模型按当期报价折出）</th></tr></thead>'
                f'<tbody>{"".join(trs)}</tbody></table></div>'
                + (f'<p class="fn-why">{e(str(jqc["why"]))}</p>' if jqc.get("why") else ""))
    if jq1:
        body += (f'<p class="fn-line">并排：JQ1 纸面票（登记过的前瞻实验，只展示，规则不动）第 {e(str(jq1.get("issue")))} 期 '
                 f'{e(str(jq1.get("notes")))} 注 ¥{e(str(jq1.get("stake_yuan")))}（纸面，不下注）。</p>')
    else:
        body += '<p class="fn-line">并排：JQ1 纸面票——本期还没有出票文件（缺）。</p>'
    return f'<h3>进球彩（只出分析）</h3>{body}'


def _caps_line(final: dict, caps: dict) -> str:
    """本期实际的帽与原因；超了逐条写（26189 起，只显示不拦）。"""
    from nutmeg.decision import final_reconcile as rc

    over = "".join(f'<br><span class="fn-unruled">⚠ {e(x)}</span>' for x in rc.cap_lines(final, caps))
    return (f'<p class="fn-line" id="caps">本期实际的帽：<b>{e(rc.caps_text(caps))}</b>；'
            f'定稿合计 ¥{sum(p for _, p in rc.costs(final)):,}。{over}</p>')


BAD_FINAL = '<section id="final" class="front"><h2>终审定稿</h2><div class="pk-missing">final 不是对象。</div></section>'


def front_parts(view: dict) -> dict:
    """终审定稿一块按小块分开（`final` 必须是对象）：标题 / 说明 / 票面与帽 / 四道门 / 换法表 / 进球彩。
    `render_front` 照原顺序连起来；七步版式（`packet_steps`）各放各的位置。"""
    final = view["packet"]["final"]
    rows = view["packet"]["rows"]
    caps = view.get("caps")                  # 本期实际的帽（`final_reconcile.caps`，26189 起；以前的期没有）
    slip_cap = caps["slip_yuan"] if caps else None
    zero = double_basis.zero_cuts(view["packet"], view.get("issue"))      # 五条全不成立的帽逼单（26190 起）
    sfc = final.get("sfc") if isinstance(final.get("sfc"), dict) else {}
    parts = [_ticket("胜负彩定稿（14 场）", sfc.get("faces") or {}, rows, fr.sfc_cost(sfc.get("faces")),
                     sfc.get("p"), sfc.get("why"), min(fr.SFC_CAP_YUAN, slip_cap or fr.SFC_CAP_YUAN),
                     double_basis.zero_ticket_html(zero, double_basis.SFC))]
    rj = final.get("renjiu") if isinstance(final.get("renjiu"), dict) else {}
    total = 0
    for i, t in enumerate(rj.get("tickets") or [], 1):
        if not isinstance(t, dict):
            continue
        cost = fr.renjiu_cost(t.get("faces"))
        total += cost["price"] if cost else 0
        parts.append(_ticket(f"任九定稿 {i}：{t.get('label') or ''}", t.get("faces") or {}, rows, cost,
                             t.get("p"), t.get("why"), min(fr.RENJIU_CAP_YUAN, slip_cap or fr.RENJIU_CAP_YUAN),
                             double_basis.zero_ticket_html(zero, f"rj{i}")))
    sk = rj.get("skeleton")
    parts.append(f'<p class="fn-line">任九选场骨架：<b>{e(str(sk or "缺"))}</b>'
                 f'（{"初稿 D0 九场" if sk == "D0" else "字典九场" if sk == "字典" else "未写"}）；'
                 f'任九合计 ¥{total:,}（帽 ¥{fr.RENJIU_CAP_YUAN}）。{e(str(rj.get("why") or ""))}</p>')
    if caps:
        parts.append(_caps_line(final, caps))
    adv = final.get("adversary") if isinstance(final.get("adversary"), dict) else {}
    head = (f'<p class="sub">终审由单独的终审会话按固定清单做完（T1 逐场标记 → T2 胆表读法 → T3 C/D 档补面 → T4 叙事检查 → '
            f'T5 人裁清单 → 定稿）；出包会话另写一份独立第二读，终审写完自己的 T1–T4 才打开，两读不同的格进人裁清单；反方复核：{e(str(adv.get("by") or "缺"))} {e(str(adv.get("at") or ""))}，'
            f'提出 {e(str(adv.get("items", "缺")))} 条。票面由 Jun 定；没裁的条目按「我的倾向」出票。</p>')
    # 两条路并排（Jun 2026-12-30；26191 起，或旁车写了 `two_paths`）：主形标名放最前，紧跟按价对照形与交叉格
    name = "分析链·主形（终审定稿）" if two_paths.shown(view) else "终审定稿"
    return {"name": name, "head": head, "tickets": "".join(parts), "gates": render_gates(final),
            "swaps": packet_swaps.render_swaps(final),      # 首发变动时怎么换（26189 起；没写的期空串）
            "jqc": _jqc(final.get("jqc"), view.get("jq1"), (view.get("shapes") or {}).get("jqc"))}


def render_front(view: dict) -> str | None:
    """终审定稿 + 人裁清单两块。没有 `final` → None（照旧排推荐票）。"""
    final = view["packet"].get("final")
    if final is None:            # 没写终审：照旧排推荐票；26187 起页首另有一行「缺 final」（packet_page）
        return None
    if not isinstance(final, dict):
        return BAD_FINAL
    p = front_parts(view)
    final_html = (f'<section id="final" class="front"><h2>{p["name"]}</h2>{p["head"]}{p["tickets"]}{p["gates"]}'
                  f'{p["swaps"]}{p["jqc"]}</section>')
    return final_html + two_paths.render_html(view) + render_rulings(view) + render_pending(final)


def render_gates(final: dict) -> str:
    """预审四道门（旁车 `final.gates`，2026-12-20 Jun「缩成一行」）：刹车帽生效时定稿块下只出一行——几道不过、
    各破在哪一格、照实记，不拦票——明细默认折叠；没生效时明细展开。只照旁车（会话当时跑的 preview-set）排版，
    不现算、不改票面。没写这个字段的期返回空串，页面不变。"""
    g = final.get("gates")
    if not isinstance(g, dict) or not isinstance(g.get("rows"), list):
        return ""
    from nutmeg.decision.packet_page import inline_md

    order = {name: i for i, name in enumerate(fr.GATES)}
    rows = sorted((r for r in g["rows"] if isinstance(r, dict)), key=lambda r: order.get(r.get("gate"), len(order)))
    failed = [r for r in rows if r.get("pass") is False]
    where = "；".join(f'{e(str(r.get("gate") or ""))}（{inline_md(r.get("where")) or "缺"}）' for r in failed)
    line = (f'预审四道门：{len(failed)} 道不过——{where}；照实记，不拦票。' if failed
            else f'预审四道门：{len(rows)} 道都过，照实记，不拦票。')
    src = "，".join(e(str(x)) for x in (g.get("at"), g.get("source")) if x)
    trs = "".join(
        f'<tr><td>{e(str(r.get("gate") or ""))}</td>'
        f'<td>{"过" if r.get("pass") is True else "<b>不过</b>" if r.get("pass") is False else "缺"}</td>'
        f'<td>{inline_md(r.get("where")) or "—"}</td></tr>' for r in rows)
    table = ('<div class="fn-wrap"><table class="fn"><thead><tr><th>门</th><th>过没过</th><th>破在哪一格</th></tr></thead>'
             f'<tbody>{trs}</tbody></table></div>')
    if g.get("brake") is True:
        return (f'<p class="fn-line" id="gates"><b>{line}</b></p><details class="fn-gates"><summary>四道门明细'
                f'{f"（{src}）" if src else ""}（点开看）</summary>{table}</details>')
    return (f'<p class="fn-line" id="gates"><b>{line}</b>{f"（{src}）" if src else ""}</p>{table}')


def render_pending(final: dict) -> str:
    """「停售前还要看的」（旁车 `final.pending`，26188 起；Jun 12-19「缺的信息要读起来是做完的」）：排在人裁清单
    之后、洞卡之前。没有这个字段的期返回空串，页面不变。"""
    pend = final.get("pending")
    if not isinstance(pend, dict) or not pend.get("rows"):
        return ""
    # 与底稿表同一套行内转换；packet_page 在模块级引本模块，这里只能晚引
    from nutmeg.decision.packet_page import inline_md

    known = {True: "能", False: "<b>拿不到</b>"}
    trs = "".join(
        f'<tr><td>{e(str(r.get("no") or "-"))}</td><td>{inline_md(r.get("what"))}</td>'
        f'<td>{inline_md(r.get("when"))}</td>'
        f'<td>{known.get(r.get("before_close"), e(str(r.get("before_close") or "缺")))}</td>'
        f'<td>{inline_md(r.get("veto"))}</td><td>{inline_md(r.get("found")) or "—"}</td></tr>'
        for r in pend["rows"] if isinstance(r, dict))
    head = (f'<p class="sub">{e(str(pend.get("rule") or ""))}'
            f'{"（截至 " + e(str(pend["at"])) + "）" if pend.get("at") else ""}</p>')
    return (f'<section id="pending" class="front"><h2>停售前还要看的</h2>{head}'
            '<div class="fn-wrap"><table class="fn"><thead><tr><th>场</th><th>看什么</th><th>几点能知道</th>'
            f'<th>停售前能知道</th><th>哪种结果否决哪一格</th><th>已查到</th></tr></thead><tbody>{trs}</tbody>'
            f'</table></div>{_pending_extra(pend)}</section>')


def _at(text) -> str:
    """裁决时刻「2026-12-25T00:15+08:00」→「12-25 00:15」；认不出格式的照原样。"""
    s = str(text or "").strip()
    hit = re.match(r"\d{4}-(\d\d-\d\d)[T ](\d\d:\d\d)", s)
    return e(f"{hit.group(1)} {hit.group(2)}" if hit else s)


def _pending_extra(pend: dict) -> str:
    """`final.pending` 里另外两格：`missing`（缺什么、为什么）与 `k1_fill`（补查的弱方战绩）；没写不出。"""
    from nutmeg.decision.packet_page import inline_md

    def table(heads: list[str], keys: list[str], rows: list[dict]) -> str:
        return ('<div class="fn-wrap"><table class="fn"><thead><tr>' + "".join(f"<th>{h}</th>" for h in heads)
                + "</tr></thead><tbody>" + "".join(
                    "<tr>" + "".join(f"<td>{inline_md(r.get(k)) or '—'}</td>" for k in keys) + "</tr>"
                    for r in rows) + "</tbody></table></div>")

    out = ""
    if missing := [r for r in pend.get("missing") or [] if isinstance(r, dict)]:
        out += "<h3>缺的信息</h3>" + table(["缺什么", "状态", "为什么"], ["what", "state", "why"], missing)
    k1 = pend.get("k1_fill") if isinstance(pend.get("k1_fill"), dict) else {}
    if rows := [r for r in k1.get("rows") or [] if isinstance(r, dict)]:
        head = "；".join(x for x in (_at(k1.get("at")), e(str(k1.get("source") or ""))) if x)
        out += (f'<h3>弱方战绩补查</h3><p class="sub">{head}</p>'
                + table(["场", "弱方", "主场或客场", "联赛近 6", "各项近 6", "K1", "影响"],
                        ["no", "dog", "venue", "league6", "all6", "k1", "effect"], rows)
                + (f'<p class="sub">{inline_md(k1["note"])}</p>' if k1.get("note") else ""))
    return out


def render_rulings(view: dict) -> str:
    final = view["packet"].get("final") or {}
    items = fr.rulings_applied(final)
    legs = view.get("legs") or {}
    mech = {m["key"]: m for m in fr.mechanical_conflicts(final, view["packet"], legs,
                                                         d0_kept=view.get("d0_kept") or {},
                                                         latest_kept=view.get("latest_kept") or None)}
    # 有代裁（by=nutmeg-delegated，26187 起）时顶上一行总数；没有代裁的期不出这一行
    n_del = sum(1 for c in items if c.get("delegated"))
    n_jun = sum(1 for c in items if c["ruled"] and not c.get("delegated"))
    # 有代裁的期，没裁的就是留给 Jun 的那几条（其余都代裁了）；旧期照旧写「未裁」
    unruled = ('<span class="fn-unruled">待 Jun 裁</span>（暂按倾向出票）' if n_del
               else '<span class="fn-unruled">未裁</span>（按倾向出票）')
    trs, ruled_trs, appx_trs = [], [], []
    for c in items:
        who = "代裁" if c.get("delegated") else "Jun 裁"
        state = (f'{who} <b>{e(c["pick"])}</b>' + (f'：{e(str(c["ruling_note"]))}' if c.get("ruling_note") else "")
                 if c["ruled"] else unruled)
        if c["ruled"] and (at := _at(c.get("ruling_at"))):
            state += f'<div class="sub">{at}</div>'
        # 清单只留三类（2026-12-20 Jun「再收：26188 留 8 条」）：未裁、亲裁、代裁换了面（pick≠lean；条目没写
        # lean 的也留）；其余代裁——含写了两种票面但按倾向裁的、结构题——一律进附录
        swapped = c.get("lean") not in fr.LEANS or c["pick"] != c.get("lean")
        dest = (trs if not c["ruled"] else ruled_trs if not c.get("delegated") or swapped else appx_trs)
        dest.append(f'<tr><td>{e(str(c.get("no") or "-"))}</td><td>{e(str(c.get("kind") or ""))}<div class="sub">{e(str(c.get("source") or ""))}</div></td>'
                   f'<td><b>a</b> {e(str(c.get("a") or ""))}<div class="sub">{e(str(c.get("a_basis") or ""))}</div></td>'
                   f'<td><b>b</b> {e(str(c.get("b") or ""))}<div class="sub">{e(str(c.get("b_basis") or ""))}</div></td>'
                   f'<td>{e(str(c.get("lean") or "缺"))}</td><td>{e(str(c.get("impact") or ""))}</td><td>{state}</td></tr>'
                   + _nobasis_row(c, final))
    missing = [m for k, m in mech.items() if k not in {str(c.get("key")) for c in items}]
    miss = "".join(f'<li class="bad">漏进清单的机械冲突：{e(m["text"])}（{e(m["key"])}）</li>' for m in missing)

    def _table(rows: list[str]) -> str:
        return ('<div class="fn-wrap"><table class="fn"><thead><tr><th>场</th><th>类</th><th>读法 a</th><th>读法 b</th>'
                f'<th>倾向</th><th>对票面的影响</th><th>裁决</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>')

    # 未裁的展开在前；已裁的（亲裁、代裁）默认收进一个折叠块（2026-12-19：26187 几十条全裁完，整张表把洞卡推得太靠下）
    n_del_kept = n_del - len(appx_trs)
    table = (_table(trs) if trs else "") + (
        f'<details class="fn-ruled"><summary>已裁 {len(ruled_trs)} 条'
        f'{f"：Jun 亲裁 {n_jun}、代裁换面 {n_del_kept}" if n_del else ""}（点开看）</summary>'
        f'{_table(ruled_trs)}</details>' if ruled_trs else "") + (
        f'<details class="fn-ruled fn-appx"><summary>附录：代裁，按倾向裁，没有换面 {len(appx_trs)} 条'
        '（每条照旧完整；点开看）</summary>'
        f'{_table(appx_trs)}</details>' if appx_trs else "")
    table = table or '<p class="sub">本期终审没有列出冲突。</p>'
    count = (f'<p class="sub">Jun 亲裁 {n_jun}、代裁 {n_del}、未裁 {len(items) - n_jun - n_del}'
             '（代裁＝Jun 委托 Nutmeg 替他裁，不算 Jun 的裁决）</p>' if n_del else "")
    return (f'<section id="rulings" class="front"><h2>人裁清单</h2>{count}{table}'
            f'{f"<ul class=pk-chk>{miss}</ul>" if miss else ""}'
            '<p class="sub">机械扫的项：默认动作对研究表态（分家）、对手能抓（终审对机械读法）、Jun 胆表读法对机器许可、终审对默认动作、'
            '终审任九留丢对初稿 D0、平局判读对排平、规则翻车面对排除面、§1d 偏差 ≥10pp、「会放弃」依据不足、选场骨架；'
            '再加模型扫与独立反方复核。裁决写回旁车 final.rulings。</p></section>')


def _nobasis_row(c: dict, final: dict) -> str:
    """「排面无据」一类（双选排掉的面没有具体依据，Jun 2026-12-22「给出我理由和洞面后人裁」）：条目下多一行
    「理由」「洞面」。别的条目 → 空串。"""
    got = double_basis.conflict_extra(c, final)
    if got is None:
        return ""
    reason, hole = got
    return (f'<tr class="fn-nb"><td></td><td colspan="6"><b>理由</b> {e(reason)}<br>'
            f'<b>洞面</b> {e(hole)}</td></tr>')


MISSING_NOTE = (f"缺：旁车没有 final（终审）。{fr.FINAL_FROM} 起分析包在 A 三屏之后、B 桥之前走终审"
                "（zucai-packet.md「终审」），胜负彩、任九定稿与进球彩分析都出在首页「终审定稿」；"
                "补上之前首页照旧排推荐票。")


def _notes(items: list[tuple[str, object]]) -> list[str]:
    """写了的说明一条一行（终审必填或契约里有、以前页面不显示的格，Jun 2026-12-24 同意补上）；没写不出。"""
    return [f'<span class="fn-catch">{e(label)}：{e(str(text).strip())}</span>'
            for label, text in items if isinstance(text, str) and text.strip()]


def _sources(combos: dict) -> str:
    """正平 / 正反 / 平反各自的依据来源（`sources`）连成一行。"""
    parts = []
    for name in fr.COMBOS:
        got = (combos.get(name) or {}).get("sources") if isinstance(combos.get(name), dict) else None
        got = [got] if isinstance(got, str) else got if isinstance(got, list) else []
        if text := "、".join(str(x) for x in got if str(x).strip()):
            parts.append(f"{name}＝{text}")
    return "；".join(parts)


def _collapse_text(t4: dict) -> str:
    """`t4.collapse_teams`（F26 同一读法）：写了队才出；空列表、没写不出。"""
    from nutmeg.decision.collapse_team import parse

    return "；".join(f"{x['team']}（{x['side']}）·{x['verdict']}" for x in parse(t4)[0] or [])


def _catch(r: dict, leg: dict | None, t1: dict, rule: dict) -> str:
    """「对手能抓：……」一句：终审或机械读法、依据，两种读法不同时并列。"""
    mech = fr.catch_mech(r, leg)
    catch = f"对手能抓：{rule['catch']}（{'终审' if rule['source'] == '终审' else '机械'}）"
    if rule["source"] == "终审" and t1.get("catch_why"):
        catch += f"——{t1['catch_why']}"
    if rule["source"] == "终审" and mech["catch"] != "不明" and mech["catch"] != rule["catch"]:
        catch += f"；机械读法 {mech['catch']}"
    return catch


def catch_fold(view: dict, r: dict) -> list[tuple[str, str]]:
    """26191 起收进逐场卡折叠块的「对手能抓」（`upset_tier.fold_html` 的条目）：判「能」的整句加逐条判据；
    判「不能」「不明」的整句留在卡头，这里只收逐条判据。"""
    final, no = view["packet"].get("final"), str(r["no"])
    if final is None and not fr.required(view.get("issue")):
        return []
    leg = (view.get("legs") or {}).get(no)
    t1 = fr._by_no((final or {}).get("t1")).get(no) or {}
    rule = fr.flip_rule(r, leg, t1)
    line = e("能不能抓·逐条：" + fr.catch_line(r, leg))
    if rule["catch"] == "能":
        return [("对手能抓", f"{e(_catch(r, leg, t1, rule))}<br>{line}")]
    return [("对手能不能抓的逐条判据", line)]


def card_line(view: dict, r: dict) -> str:
    """逐场卡卡头一行（26187 起，或写了 final 的包）：T1 标记、对手能抓与规则翻车面、T3 三组合强度与终审选面。"""
    final = view["packet"].get("final")
    if final is None and not fr.required(view.get("issue")):
        return ""
    no = str(r["no"])
    leg = (view.get("legs") or {}).get(no)
    t1 = fr._by_no((final or {}).get("t1")).get(no) or {}
    rule = fr.flip_rule(r, leg, t1)
    bits = []
    if t1:
        tags = [f"洞在{t1.get('hole_side') or '缺'}·{t1.get('hole_type') or '缺'}"]
        if t1.get("dog_big_hole"):
            tags.append("弱方大洞")
        if t1.get("quit"):
            tags.append(f"会放弃（依据 {len([b for b in t1.get('quit_basis') or [] if str(b).strip()])} 条）")
        if t1.get("direct"):
            tags.append(f"直接单 {t1['direct']}")
        bits.append("<b>终审</b> " + e(" · ".join(tags)))
    fold = upset_tier.shown(view.get("issue"))      # 26191 起：判「能」的收进折叠块（`catch_fold`）
    catch = "" if fold and rule["catch"] == "能" else _catch(r, leg, t1, rule) + "；"
    flip = ("翻车面 原 " + (fr.FACE_CN.get(rule["orig"]) or "缺") + " → 规则 " + (fr.FACE_CN.get(rule["rule"]) or "缺")
            if rule["fav"] else "没有热门面，翻车面不比")
    bits.append(e(f"{catch}{flip}"))
    if not fold:
        bits.append('<span class="fn-catch">' + e("能不能抓·逐条：" + fr.catch_line(r, leg)) + "</span>")
    if shape := match_shape.card_html(view, no):
        bits.append(shape)
    t3 = fr._by_no((final or {}).get("t3")).get(no)
    if t3:
        combos = t3.get("combos") if isinstance(t3.get("combos"), dict) else {}
        fav = rule["fav"]
        cs = []
        for name in fr.COMBOS:
            c = combos.get(name) if isinstance(combos.get(name), dict) else {}
            faces = fr.combo_faces(name, fav)
            cs.append(f"{name}{f'({faces})' if faces else ''} {c.get('strength') or '缺'}")
        extra = f"；崩塌故事，买入候选 {t3['collapse_buy']}" if t3.get("collapse") and t3.get("collapse_buy") else ""
        bits.append("<b>补面</b> " + e(" · ".join(cs) + f"；终审选 {t3.get('choice') or '缺'}{extra}"))
        bits += _notes([("洞", t3.get("hole")), ("三格依据", _sources(combos)), ("§1d 差", t3.get("d1_note"))])
    fav3 = fr._by_no((final or {}).get("fav_combos")).get(no)
    if fav3 and any(fav3.get(n) != ((t3 or {}).get("combos") or {}).get(n) for n in fr.COMBOS):
        cells = {n: fav3[n] if isinstance(fav3.get(n), dict) else {} for n in fr.COMBOS}
        bits.append("<b>三格强弱</b> " + e(" · ".join(f"{n} {c.get('strength') or '缺'}" for n, c in cells.items())))
        bits += _notes([("三格依据", _sources(cells))])
    sig = fr.model_combos(((view.get("situ") or {}).get(no) or {}).get("card"),
                          ((view.get("situ") or {}).get(no) or {}).get("near"), r)
    if sig is not None:
        cs = []
        for name in fr.COMBOS:
            c = sig["combos"][name]
            m = "缺" if c["model"] is None else f"{c['model'] * 100:.1f}"
            d = "" if c["diff"] is None else f"（{c['diff'] * 100:+.1f}）"
            nr = f" 最像{c['near']['covered']}/{c['near']['k']}" if c["near"] else ""
            ce = f" 同格{c['cell']['covered']}/{c['cell']['n']}" if c["cell"] else ""
            cs.append(f"{name} 模型{m}{d} 市场{c['market'] * 100:.1f}{nr}{ce}")
        ud = (f"{sig['upset_draw'] * 100:.0f}%" if sig["upset_draw"] is not None else fr.UPSET_DRAW_MISSING)
        udm = f"（市场 {sig['upset_draw_market'] * 100:.0f}%）" if sig["upset_draw_market"] is not None else ""
        bits.append("<b>本地模型</b> " + e(" · ".join(cs) + f"；信号最强 {sig['best'] or '缺'}；热门不胜时开平 {ud}{udm}"))
    elif t3 is not None:
        bits.append("<b>本地模型</b> 缺（没有局面卡）")
    t2 = fr._by_no((final or {}).get("t2")).get(no)
    if t2:
        bits.append("<b>胆表</b> " + e(f"Jun 读法 {t2.get('jun_read') or '缺'}（条件 {fr.passed(r) if fr.passed(r) is not None else '?'}/5）"
                                     f" · 机器许可 {'可单' if fr.machine_single(r, leg) else '不可单'}"))
        bits += _notes([("胆表说明", t2.get("note"))])
    t4 = fr._by_no((final or {}).get("t4")).get(no) or {}
    bits += _notes([("叙事", t4.get("story")), ("被说崩塌的队", _collapse_text(t4))])
    face = ((final or {}).get("sfc") or {}).get("faces", {}).get(no) if isinstance((final or {}).get("sfc"), dict) else None
    if face:
        bits.append("<b>胜负彩定稿</b> " + e(str(face)))
    if zero := double_basis.zero_card_html(double_basis.zero_cuts(view["packet"], view.get("issue")), no):
        bits.append(zero)
    return '<div class="fn-line">' + "<br>".join(bits) + "</div>"


def jq1_ticket(data_dir, final) -> dict | None:
    """JQ1 纸面票（只读；`jqc/paper/tickets/<期>.json`）。没写进球彩期号或没文件 → None。"""
    jqc = (final or {}).get("jqc") if isinstance(final, dict) else None
    issue = str((jqc or {}).get("issue") or "").strip() if isinstance(jqc, dict) else ""
    if not issue:
        return None
    path = Path(data_dir) / "jqc" / "paper" / "tickets" / f"{issue}.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None
