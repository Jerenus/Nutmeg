"""分析包的七步版式（Jun 2026-12-30，26191 起；以前的期照旧用 `packet_page.render` 的老版式）。

页面按 Jun 的阅读顺序排：最前是「分析链·主形」（旁车有 `jun_intent` 时亲定票紧跟其下），然后
1 整体结构 → 2 洞 → 3 拆结构 → 4 防平 → 5 胆 → 6 逐场卡 → 7 冲突与定稿，页尾是「复盘素材」。
每步先一句结论，再一张窄表；老版式的各块原样收进折叠条，锚点都还在，点到折叠里的内容自动打开。

Jun 2026-12-30 定的四条：①「默认收起，顶上留『全部展开』并记住你的选择」②「分析链主形在先，亲定票紧跟其下」
③「先不重算，自动标出换了读法的场」④「26191 直接用」。

只排版：档位、条件、许可、票面、概率都照旁车与 legs-base，不重算；结论句只由已有的字段拼，拼不出的写数字事实。
四样参考（同结构对照、平局判读、胆表条件数、影子卡）旁边各有一行回看小字（`LOOKBACK`，出处见 `LOOKBACK_SOURCE`）。
现算的只有两样：两份价各自落在哪一档（`tier_edge.read_tier_of`，边线读法），和亲定票与主形差在哪几格。
"""
# ruff: noqa: E501  （HTML 模板一行一个元素，不折行）
from __future__ import annotations

import html
import re

from nutmeg.decision import (
    board_difficulty,
    double_basis,
    draw_read,
    final_review,
    first_impression,
    free_allowance,
    jun_intent,
    match_shape_chart,
    packet_banker,
    packet_decisions,
    packet_final,
    packet_front,
    packet_page_style,
    packet_pick,
    packet_situ,
    packet_steps_style,
    packet_swaps,
    recommended,
    s1_library,
    two_paths,
    upset_tier,
)
from nutmeg.decision import packet_hole_card as hole_card
from nutmeg.decision import packet_page as pp
from nutmeg.decision.account import budget_text
from nutmeg.decision.bankroll import water_rule
from nutmeg.decision.hole_catch import page_html as lab_html
from nutmeg.decision.tier_edge import TIER_LINE, read_tier_of

FROM = 26191
# 逐场卡收起时要不要露「最像 N 场 热/平/冷」一行。Jun 2026-12-30 定「影子卡那行不露在卡面」：影子卡照旧折叠在卡里，
# 要再露出来只改这一处。
SHOW_NEAR_LINE = False
# 四样参考旁边的回看结果（Jun 2026-12-30「修错，每样旁边标回看结果，显示先不变」）：只加这行小字，排序、列、格都不变。
LOOKBACK_SOURCE = "docs/superpowers/evidence/2026-12-30-four-references.md"
LOOKBACK = {
    "same": "回看（2026-12-30，1,195 场）：格内分布当预测比市场价差；标差 ≥10 个点的格，实际开出贴着市场价。只当线索。",
    "draw": "回看（2026-12-30，草稿 28 期 390 场）：前两档开出的平，没有比只按平的价挑同样多的场更多；定稿只有 4 期，太少。只当线索。",
    "banker": "回看（2026-12-30，28 期）：只有 B、b 档 0/5 热门开得比价少（18 场）；1/5 与 2/5 以上分不开。只当线索。",
    "shadow": "回看（2026-12-30，1,049 场）：十场分布当预测比市场价差，十场的偏离对本场没有信息；名单只当案例看。",
}

e = html.escape
_CN = {"3": "主胜", "1": "平", "0": "客胜"}
_TIERS = "AaBbCD"
_APPENDIX = re.compile(r'<details class="fn-ruled fn-appx">.*?</details>', re.S)


def shown(issue: object) -> bool:
    return str(issue).isdigit() and int(str(issue)) >= FROM


# ---------- 小件 ----------

def _fold(title: str, body: str, *, is_open: bool = False) -> str:
    """折叠条；里面没东西就不出。"""
    return (f'<details class="pf"{" open" if is_open else ""}><summary>{e(title)}</summary>{body}</details>'
            if body.strip() else "")


def lookback(key: str) -> str:
    """四样参考旁边的一行小字。"""
    return f'<p class="sub ps-look" title="出处：{LOOKBACK_SOURCE}">{e(LOOKBACK[key])}</p>'


def _nos(nos) -> str:
    got = list(nos)
    return "场 " + "、".join(got) if got else "没有"


def _when(text) -> str:
    """2026-12-29T18:45:05+08:00 → 12-29 18:45；没有写缺。"""
    hit = re.match(r"\d{4}-(\d\d-\d\d)[T ](\d\d:\d\d)", str(text or ""))
    return f"{hit.group(1)} {hit.group(2)}" if hit else str(text or "缺")


def _strip(faces: dict, rows: list[dict]) -> str:
    """一行 14 格的票面。"""
    out = []
    for r in rows:
        face = str(faces.get(r["no"]) or "")
        kind = {1: "single", 2: "double", 3: "full"}.get(len(face), "none")
        out.append(f'<div class="cell {kind}"><span class="cn">{e(r["no"])}</span><span class="cf">{e(face) or "·"}</span></div>')
    return f'<div class="st14">{"".join(out)}</div>'


def _shape(faces: dict) -> str:
    n = [sum(1 for f in faces.values() if len(str(f)) == k) for k in (1, 2, 3)]
    return f"{n[0]}单{n[1]}双" + (f"{n[2]}包" if n[2] else "")


def _table(heads: list[str], rows: list[list[str]], *, nowrap: tuple = (), cls: str = "") -> str:
    if not rows:
        return ""
    body = "".join("<tr>" + "".join(f'<td{" class=nw" if i in nowrap else ""}>{c}</td>' for i, c in enumerate(r)) + "</tr>"
                   for r in rows)
    return f'<table class="ps {cls}"><thead><tr>{"".join(f"<th>{h}</th>" for h in heads)}</tr></thead><tbody>{body}</tbody></table>'


class _Page:
    """一期的共用读数：两份价、每场名字、几处价刻。"""

    def __init__(self, view: dict):
        self.view, self.packet, self.issue = view, view["packet"], view["issue"]
        self.rows = self.packet["rows"]
        self.final = self.packet.get("final") if isinstance(self.packet.get("final"), dict) else None
        self.match = {r["no"]: pp._match(view, r["no"]) for r in self.rows}
        self.main_at = view.get("price_built_at")                 # 主价刻：legs-base（定稿用的那一份价）
        self.pack_at = self.packet.get("built_at")
        fair = double_basis.fair_of(view.get("legs"))
        self.fair = {no: [f["home"] * 100, f["draw"] * 100, f["away"] * 100] for no, f in fair.items()}

    def price(self, no: str) -> list[float] | None:
        """主价刻的三面价；legs-base 没有这一场就退回出包价。"""
        return self.fair.get(no) or self.match[no]["p"]

    def link(self, no: str) -> str:
        return f'<a href="#m{e(no)}"><b>{e(no)}</b>{e(self.match[no]["name"])}</a>'

    def at(self, text: str, when) -> str:
        """一步的价刻；和主价刻不是同一刻就标出来。"""
        off = _when(when) != _when(self.main_at)
        note = f"（和主价刻 {_when(self.main_at)} 不同）" if off else "（主价刻）"
        return f'<p class="ps-at{" off" if off else ""}">{e(text)}：{e(_when(when))}{e(note)}</p>'

    def step(self, n: int, title: str, lead: str, *body: str) -> str:
        return (f'<section id="p{n}"><h2><span class="n">{n}</span>{e(title)}</h2>'
                f'<p class="ps-c">{e(lead)}</p>{"".join(body)}</section>')


def moved(rows: list[dict], legs: dict | None) -> list[dict]:
    """换价后换了读法的场：旁车 `market`（出包价）与 legs-base `fair` 各按边线读法落档，档不同、或
    ≥45% 的热门换了面就列。不改旁车的档位与条件。"""
    fair, out = double_basis.fair_of(legs), []
    for r in rows:
        quoted, now = r.get("market"), fair.get(r["no"])
        if not (isinstance(quoted, dict) and now and all(isinstance(quoted.get(f), (int, float)) for f in "310")):
            continue
        old = {f: float(quoted[f]) / 100 for f in "310"}
        new = {"3": float(now["home"]), "1": float(now["draw"]), "0": float(now["away"])}
        a, b = max("310", key=old.get), max("310", key=new.get)
        # 旁车价只留一位小数，恰在边线上时（26190 场 9：59.0）两读都可能：旁车写的档是其中一种就以它为准
        reads = {read_tier_of(old[a] + d) for d in (-0.0005, 0, 0.0005)}
        was = r["tier"] if r.get("tier") in reads else read_tier_of(old[a])
        to = read_tier_of(new[b])
        turned = a != b and max(old[a], new[b]) >= TIER_LINE["C"]
        if was != to or turned:
            out.append({"no": r["no"], "was": was, "to": to, "p_was": old[a] * 100, "p_to": new[b] * 100,
                        "turned": (a, b) if turned else None})
    return out


def _moved_text(x: dict, name: str) -> str:
    text = f"场 {x['no']} {name}：{x['was']}→{x['to']}（{x['p_was']:.1f}→{x['p_to']:.1f}）"
    return text + (f"，热门从{_CN[x['turned'][0]]}换成{_CN[x['turned'][1]]}" if x["turned"] else "")


# ---------- 最前：主形与亲定票 ----------

def _main_tickets(final: dict) -> list[tuple[str, str, dict, object]]:
    """定稿的票 → [(票号, 票名, 票面, 全对)]。"""
    out = []
    sfc = final.get("sfc") if isinstance(final.get("sfc"), dict) else {}
    if sfc.get("faces"):
        out.append((double_basis.SFC, "胜负彩", sfc["faces"], sfc.get("p")))
    rj = final.get("renjiu") if isinstance(final.get("renjiu"), dict) else {}
    out += [(f"rj{i}", f"任九 {i}", t["faces"], t.get("p")) for i, t in enumerate(rj.get("tickets") or [], 1)
            if isinstance(t, dict) and t.get("faces")]
    return [(tid, name, {str(k): str(v) for k, v in faces.items()}, p) for tid, name, faces, p in out]


def _current(pg: _Page) -> tuple[str, list[tuple[str, dict]]]:
    """现票：有亲定票用亲定票，没有用主形。→（叫什么, [(票名, 票面)]）"""
    mine = [(t["label"], t["faces"]) for t in jun_intent.tickets(pg.view.get(jun_intent.FIELD)) if t["faces"]]
    if mine:
        return "Jun 亲定票", mine
    return "分析链·主形", [(name, faces) for _, name, faces, _ in _main_tickets(pg.final or {})]


def _unruled(final: dict | None) -> list[dict]:
    return [c for c in final_review.rulings_applied(final or {}) if not c["ruled"]]


def _front(pg: _Page) -> str:
    mine = _main_tickets(pg.final or {})
    zero = double_basis.zero_cuts(pg.packet, pg.issue)
    cut: dict[str, list[str]] = {}
    for x in double_basis.rows(pg.final or {}):
        if x.get("cut") is True:
            cut.setdefault(str(x.get("ticket")), []).append(x["no"])
    blocks = []
    for tid, name, faces, p in mine:
        cost = (final_review.sfc_cost if tid == double_basis.SFC else final_review.renjiu_cost)(faces)
        price = f"¥{cost['price']:,} · {cost['notes']} 注" if cost else "注数算不出"
        blocks.append(f'<div class="ps-tk"><b>{e(name)}</b> <span>{price} · 全对 {packet_final._p(p)} · {e(_shape(faces))}</span>'
                      + _strip(faces, pg.rows)
                      + (f'<p class="sub">帽逼单：{e(_nos(sorted(cut[tid], key=int)))}</p>' if cut.get(tid) else "")
                      + double_basis.zero_ticket_html(zero, tid) + "</div>")
    if mine:
        at = (pg.final or {}).get("revised_at") or (pg.final or {}).get("at")
        lead = f"终审定稿（{_when(at)}）：" + "；".join(f"{name} {_shape(faces)}" for _, name, faces, _ in mine) + "。"
    else:
        lead = "终审定稿还没有，先看第 3 步的初稿。"
    left = len(_unruled(pg.final))
    asks = f'<p class="ps-line"><a href="#p7">还没裁的 {left} 条，看第 7 步</a></p>' if pg.final else ""
    jun = jun_intent.render_html(pg.view.get(jun_intent.FIELD), lambda f: _strip(f, pg.rows),
                                 lambda t: pg.at("亲定票的全对按", t))
    rec = recommended.render_html(pg.view.get(recommended.FIELD), pg.issue, lambda f: _strip(f, pg.rows), pg.at)
    title = "对照：分析链·主形" if rec else "先谈这个：分析链·主形"
    return (f'{rec}<section id="p0"><h2>{title}</h2><p class="ps-c">{e(lead)}</p>'
            f'{"".join(blocks)}{jun}{asks}</section>')


def _money(money: dict | None) -> str:
    """钱的状态（27001 起由数据出，不再手写）：本月净、越没越线、刹车、自由额度、常规票还能买多少。"""
    if not money:
        return ""
    if money.get("error"):
        return f'<section id="money"><h2>钱的状态</h2><p class="ps-warn">算不出：{e(money["error"])}</p></section>'
    month, brake, buy = money["month"], money["brake"], money["buy_month"]

    def net(m: dict) -> str:
        pend = m["pending"]
        return (f"{int(m['month'][5:])} 月实质 {m['effective_net']:+,.0f}"
                + (f"（含待结 {pend['n']} 张 ¥{pend['stake']:,.0f}，按全损计）" if pend["n"] else "")
                + (f"，月池 ¥{m['stop_loss']:,}，" if m["pool"] else f"，止损线 −{m['stop_loss']:,}，")
                + (("已用完" if m["pool"] else "已越线") if m["tripped"] else f"还有 ¥{m['room']:,.0f}"))

    tripped = (buy or month)["tripped"]
    if money["pool"]:
        return _pool_money(money, net)
    lead = (f"水下：{water_rule(buy['month'] if buy else month['month'])}，这期还能买 ¥{money['water_left']:,}；进球彩、半全场只出纸面；要另买就整张记破例。"
            if tripped else f"自由额度还剩 ¥{money['free_left']:,}，常规票还能买 ¥{money['regular_left']:,}。")
    if buy and buy["tripped"] != month["tripped"]:
        lead += f"这是按今天下单算；{int(month['month'][5:])} 月 1 日起下单按 {int(month['month'][5:])} 月的净额重新看。"
    if buy and month["pool"]:
        lead += f"2027-01-01 起下单改按月池规则：一期 ≤¥{free_allowance.PERIOD_YUAN:,}，上限之内自动算自由票。"
    rows = [["月净额", e(net(month))],
            *([["今天下单算", e(net(buy))]] if buy else []),
            *([f"{int(b['month'][5:])} 月{'剩余额度' if 'surplus' in b else '预算'}", e(budget_text(b))] for b in money["budget"]),
            ["刹车与定额", e(f"单票 ≤¥{brake['slip_yuan']:,}、合计 ≤¥{brake['issue_yuan']:,}（{brake['reason']}）" if brake else "没有")],
            ["水下额度", e(f"剩 ¥{money['water_left']:,}／¥{money['water_yuan']:,}")] if tripped else
            ["自由额度", e(f"用了 ¥{money['free_used']:,}／¥{free_allowance.OLD_FREE_YUAN:,}，剩 ¥{money['free_left']:,}")],
            ["按期玩法合计", e(f"¥{money['total']:,}／¥{money['cap']:,}")
             + ("" if money["total"] <= money["period_cap"] else f'，<b class="ps-warn">超 ¥{money["total"] - money["period_cap"]:,}</b>')],
            ["已买", _bought(money)]]
    return (f'<section id="money"><h2>钱的状态</h2><p class="ps-c">{e(lead)}</p>'
            + _table(["项", f"截至 {_when(money['at'])}"], rows, nowrap=(0,)) + "</section>")


def _bought(money: dict) -> str:
    return e("；".join(f"{x['id']} {x['channel']} ¥{x['stake']:,}{'·自由票' if x['free'] else ''}"
                      for x in money["bought"]) or "还没有")


def _pool_money(money: dict, net) -> str:
    """2027-01-01 起下单的「钱的状态」（宪法 §4「月池」）：池子、剩余额度、一期两份各剩多少。"""
    month, buy, brake, shares = money["month"], money["buy_month"], money["brake"], money["shares"]
    now = buy or month                                    # 用没用完按下单那个月算
    lead = (f"月池已用完：{water_rule(now['month'])}，这期还能买 ¥{money['water_left']:,}；进球彩、半全场只出纸面，竞彩停到月底；"
            "要另买就整张记破例。" if now["tripped"] else
            "；".join(f"{x['name']}还能买 ¥{x['left']:,}" for x in shares) + "。上限之内审票只显示、不拦。")
    rows = [["月净额", e(net(month))],
            *([["今天下单算", e(net(buy))]] if buy else []),
            *([f"{int(b['month'][5:])} 月剩余额度", e(budget_text(b))] for b in money["budget"]),
            ["刹车", e(f"单票 ≤¥{brake['slip_yuan']:,}、合计 ≤¥{brake['issue_yuan']:,}（{brake['reason']}）" if brake else "没有")],
            *([["砍半后的额度", e(f"剩 ¥{money['water_left']:,}／¥{money['water_yuan']:,}")]] if now["tripped"] else
              [[x["name"], e(f"用了 ¥{x['used']:,}／¥{x['cap']:,}，剩 ¥{x['left']:,}")] for x in shares]),
            ["按期玩法合计", e(f"¥{money['total']:,}／¥{money['water_yuan'] if now['tripped'] else money['cap']:,}")],
            ["已买", _bought(money)]]
    return (f'<section id="money"><h2>钱的状态</h2><p class="ps-c">{e(lead)}</p>'
            + _table(["项", f"截至 {_when(money['at'])}"], rows, nowrap=(0,)) + "</section>")


# ---------- 七步 ----------

def _bar(p: list[float] | None) -> str:
    if not p:
        return '<span class="sub">缺</span>'
    return (f'<div class="ps-bar" role="img" aria-label="主胜 {p[0]:.0f}，平 {p[1]:.0f}，客胜 {p[2]:.0f}">'
            + "".join(f'<span{" class=max" if x == max(p) else ""} style="flex:{x:.0f}">{x:.0f}</span>' for x in p) + "</div>")


def _step1(pg: _Page, legend: str, notes: str) -> str:
    view, rows = pg.view, pg.rows
    counts = " · ".join(f"{t} {n}" for t in _TIERS if (n := sum(1 for r in rows if r.get("tier") == t)))
    got = packet_front.difficulty_of(view)
    p9 = board_difficulty.p9((view.get("board") or {}).get("board") or [])
    fine = (got or {}).get("fine")
    lead = "难度" + (f"{got['band'] or '缺'}" if got else "缺参考")
    lead += f"（第 {fine['rank']}/{fine['of']} 档「{fine['name']}」" if fine else "（"
    lead += (("，" if fine else "") + f"P9 {p9 * 100:.2f}%）") if p9 is not None else ("，P9 缺）" if fine else "P9 缺）")
    lead += f"。{counts or '档位缺'}。"
    if fine and (advice := dict(board_difficulty.advice_lines(fine))):
        a = fine["advice"]
        lead += (f"版型建议 {board_difficulty._short(a.get('main'))}，{'可以倍投' if a.get('mult') else '不倍投'}，"
                 f"{'可以冲 14 场' if a.get('sfc') else '不冲 14 场'}。" if advice else "")
    turned = {x["no"]: x for x in moved(rows, view.get("legs"))}
    warn = ""
    if turned:
        warn = (f'<p class="ps-warn" id="moved">换价后换了读法：{e("；".join(_moved_text(x, pg.match[no]["name"]) for no, x in turned.items()))}。'
                '下面的档位、条件和默认动作仍是出包价算的，没有重算。</p>')
    order = sorted(rows, key=lambda r: (_TIERS.find(str(r.get("tier"))) % 9, -max(pg.price(r["no"]) or [0])))
    trs = [[pg.link(r["no"]), _bar(pg.price(r["no"])),
            f'<b>{e(str(r.get("tier") or "缺"))}</b>{"↓" if r.get("edge_down") else ""}'
            + (f'<div class="ps-warn">现读 {turned[r["no"]]["to"]}</div>' if r["no"] in turned else "")] for r in order]
    tiers = upset_tier.block_html(view.get("upset_tiers"), pg.packet.get("final"))
    board = pp._board(view).removeprefix(tiers)
    whole = ('<section id="s1"><h2>14 场一览</h2><p class="lead">按档分三组，组内按把握排序；'
             "点一行跳到那一场的卡。</p>" + board
             + (f'<details class="sec"><summary>这张表怎么读</summary>{pp._prose(legend)}</details>' if legend else "")
             + pp._prose(notes) + "</section>")
    return pg.step(1, "整体结构：今天什么票型", lead, warn, tiers,
                   pg.at("三面价", pg.main_at), pg.at("档位按出包价，包写于", pg.pack_at),
                   _table(["场", "主 / 平 / 客", "档"], trs, nowrap=(2,)),
                   _fold("难度细表：七档阶梯、奖金区间、版型判据", packet_front.render_difficulty(view)),
                   _fold("14 场一览全表：各档历史分布、条件、默认动作、赛前看谁", whole))


def _hole_group(r: dict, m: dict) -> str:
    """热门有洞 / 两边都有洞 / 只有弱方有洞 / 无洞 / 没写清：读洞卡那一格，写队名的按队名对到锚方。"""
    hp, p = hole_card.hole_parts(r.get("hole")), m.get("p")
    side = hp["side"]
    if side is None and hp["who"] and p:
        home, _, away = m["name"].partition("-")
        who = hp["who"]
        at = ("home" if who == "主队" else "away" if who == "客队" else
              next((k for k, name in (("home", home), ("away", away)) if name and (name in who or who in name)), None))
        side = None if at is None else "锚方" if (at == "home") == (p[0] >= p[2]) else "弱方"
    return {"锚方": "热门有洞", "两边": "两边都有洞", "弱方": "只有弱方有洞", "无洞": "无洞"}.get(side or "", "没写清")


def _unpriced(r: dict) -> bool:
    return "洞未价" in (r.get("flags") or []) or hole_card.hole_parts(r.get("hole"))["priced"] == "未价"


def _step2(pg: _Page) -> str:
    groups: dict[str, list[dict]] = {k: [] for k in ("热门有洞", "两边都有洞", "只有弱方有洞", "无洞", "没写清")}
    for r in pg.rows:
        groups[_hole_group(r, pg.match[r["no"]])].append(r)
    open_ = [r["no"] for k, rs in groups.items() if k != "无洞" for r in rs if _unpriced(r)]
    lead = "；".join(f"{k} {len(rs)} 场：{'、'.join(r['no'] for r in rs)}" for k, rs in groups.items() if rs)
    lead += f"。价里还没算进去的洞：{_nos(open_)}。"
    body = ""
    for k, rs in groups.items():
        trs = []
        for r in rs:
            fp = hole_card.flip_parts(r.get("flip"))
            gaps = packet_decisions.four_lines(r)["gaps"]
            trs.append([pg.link(r["no"]), e(gaps) + (' <b class="hc-un">未价</b>' if _unpriced(r) else ""),
                        f"<b>{_CN[fp['face']]}</b>" if fp else "缺"])
        if trs:
            body += f"<h3>{k}<span class=count>{len(rs)} 场</span></h3>" + _table(["场", "缺口", "翻向"], trs, nowrap=(2,))
    return pg.step(2, "洞在哪", lead, pg.at("热门是哪边按出包价，包写于", pg.pack_at), body,
                   _fold("洞卡全表：读法规则、洞的长说明、逐场「所以怎么排」", hole_card.render_card(pg.view, pg.match)))


def _step3(pg: _Page, same_md: str, s2_body: str) -> str:
    view = pg.view
    lines, d0 = "", None
    for it in packet_front.five_shapes(view):
        items = [it]
        if it["slot"].startswith("②"):
            d0 = it["shape"]
            items += [x for x in [packet_front.latest_companion(view)] if x]
        for x in items:
            s = x["shape"]
            if not s:
                lines += f'<div class="ps-tk"><b>{e(x["slot"])}</b> <span class="sub">缺：{e(x["note"])}</span></div>'
                continue
            faces = {str(k): str(v) for k, v in (s.get("faces") or {}).items()}
            price = f"¥{s['price']:,}" if isinstance(s.get("price"), (int, float)) else "价缺"
            p = f"{s['p'] * 100:.2f}%" if isinstance(s.get("p"), (int, float)) else "缺"
            lines += (f'<div class="ps-tk"><b>{e(x["slot"])}</b> <span>{price} · 全对 {p} · {e(_shape(faces))}</span>'
                      + _strip(faces, pg.rows) + (f'<p class="sub">{e(x["diff"])}</p>' if x.get("diff") else "") + "</div>")
    same = [(r, r["d1"]) for r in pg.rows if isinstance(r.get("d1"), dict) and r["d1"].get("cell")]
    wide = [r["no"] for r, d in same if isinstance(d.get("diff"), (int, float)) and abs(d["diff"]) >= final_review.D1_FLAG_PP]
    lead = "初稿 D0 缺。"
    if d0 and d0.get("faces"):
        lead = f"初稿 D0：{_nos(sorted(map(str, d0['faces']), key=int))}，{_shape(d0['faces'])}。"
    lead += (f"同结构对照 {len(same)} 场，热门开出率和市场差到 {final_review.D1_FLAG_PP} 个点的：{_nos(wide)}。" if same
             else "同结构对照缺。")
    trs = [[pg.link(r["no"]), e(str(d.get("n", "缺"))), e(str(d.get("open") or "缺")),
            f"{d['diff']:+g}" if isinstance(d.get("diff"), (int, float)) else "缺"] for r, d in same]
    cuts: dict[str, list[str]] = {}
    for x in double_basis.order_table(pg.final, view.get("legs")) if pg.final else []:
        if x["cut"]:
            cuts.setdefault(double_basis.ticket_label(x["ticket"]), []).append(x["no"])
    marks = "；".join(f"{t} 场 {'、'.join(sorted(nos, key=int))}" for t, nos in cuts.items()) or "没有"
    return pg.step(3, "拆结构：从初稿 D0 组任九", lead,
                   "<h3>五行票形</h3>", pg.at("各形的全对照抄出包与初稿时的数，包写于", pg.pack_at), lines,
                   '<h3 id="same">同结构对照：同一格历史上开了什么</h3>', lookback("same"),
                   _table(["场", "样本", "热 / 平 / 冷", "和市场差"], trs, nowrap=(1, 2, 3))
                   or '<p class="sub">缺：旁车没有 d1。</p>',
                   _fold(f"收单顺序表（帽逼单：{marks}）", double_basis.render_html(view)),
                   _fold("票形对照：同形的回测成绩", packet_front.render_shapes(view)),
                   _fold("同结构对照原表", same_md),
                   _fold("字典主形与 14 场看法稿：死在哪、包的理由", pp._ticket(view, s2_body)))


def _step4(pg: _Page) -> str:
    whose, tickets = _current(pg)

    def read(r: dict) -> dict | None:
        return r.get("draw_read") if draw_read.validate(r.get("draw_read")) is None else None

    def cover(no: str) -> str:
        return "、".join(e(name) for name, faces in tickets if "1" in faces.get(no, "")) or "没有票盖平"

    def draw(no: str) -> str:
        p = pg.price(no)
        return f"{p[1]:.0f}%" if p else "缺"

    done = sorted((r for r in pg.rows if read(r)),
                  key=lambda r: (draw_read.TIERS.index(read(r)["tier"]), -(pg.price(r["no"]) or [0, 0])[1]))
    top = [r for r in done if read(r)["tier"] in draw_read.TOP2]
    rest = [r for r in done if r not in top]
    miss = [r["no"] for r in pg.rows if not read(r)]
    bare = [r["no"] for r in top if tickets and not any("1" in f.get(r["no"], "") for _, f in tickets)]
    lead = "；".join(f"{t}：{_nos(nos)}" for t in draw_read.TOP2
                    if (nos := [r["no"] for r in top if read(r)["tier"] == t])) or "没有一场排进前两档"
    lead += f"。按「{whose}」看，" + (f"没有一张票盖平的：{_nos(bare)}。" if bare else "每场都至少有一张票盖平。") if tickets and top else "。"
    lead += f"没写判读：{_nos(miss)}。" if miss else ""
    return pg.step(4, "防平：哪几场最像平", lead, pg.at("市场平", pg.main_at), lookback("draw"),
                   _table(["场与理由", "市场平", "现票盖平"], [
                       [f'{pg.link(r["no"])}<div class="sub"><b>{e(read(r)["tier"])}</b>：{e(str(read(r)["reason"]))}</div>',
                        draw(r["no"]), cover(r["no"])] for r in top], nowrap=(1,)),
                   _table(["场", "判读", "市场平", "现票盖平"], [
                       [pg.link(r["no"]), e(read(r)["tier"]), draw(r["no"]), cover(r["no"])] for r in rest], nowrap=(2,)),
                   _fold("平局判读全表：每场的理由、市场排第几", pp._draw_section(pg.view)))


def _jun_read(r: dict) -> str:
    k = final_review.passed(r)
    if r.get("tier") == "C":
        return "条件缺" if k is None else "防平" if k == 1 else "按结构、洞和分析组合"
    return final_review.jun_default(r) or "条件缺"


def _s1_upset(card: dict | None) -> str:
    """系统一的「热门不胜」：≥57% 的热门读翻车，45–57% 读小热门不胜，没有 ≥45% 的面就写明。"""
    if card is None:
        return "缺"
    band = pp._fav_band(card)
    if band == "even":
        return "无 ≥45% 热门"
    v = card["probs"].get({"hot": "upset", "mild": "mild_miss"}.get(band or "", ""))
    return "缺" if v is None else f"{v * 100:.0f}%"


def _step5(pg: _Page, table_md: str) -> str:
    view = pg.view
    rows = sorted((r for r in pg.rows if str(r.get("tier")) in "AaBbC"),
                  key=lambda r: (_TIERS.index(r["tier"]), -max(pg.price(r["no"]) or [0])))
    turned = {x["no"]: x["to"] for x in moved(pg.rows, view.get("legs"))}
    reads: dict[str, list[str]] = {}
    for r in rows:
        if r["tier"] != "C":
            reads.setdefault(_jun_read(r), []).append(r["no"])
    lead = ("B 档以上：" + "；".join(f"{k} {_nos(v)}" for k, v in reads.items()) + "。" if reads else "没有 B 档以上的场。")
    lead += "" if reads.get("单") else "按你的读法没有一条胆。"
    lead += f"C 档 {len(c)} 场：{'、'.join(c)}。" if (c := [r["no"] for r in rows if r["tier"] == "C"]) else "没有 C 档。"
    fi_rows = (view.get("fi") or {}).get("rows") or {}
    prefix = "第一印象（盲看，未验证）："
    trs, side = [], []
    for r in rows:
        no, k, fp = r["no"], final_review.passed(r), hole_card.flip_parts(r.get("flip"))
        now = f'<div class="ps-warn">现读 {turned[no]}</div>' if no in turned else ""
        trs.append([f'{pg.link(no)} <b>{e(r["tier"])}</b>{now}', f"{'缺' if k is None else k}/5", e(_jun_read(r)),
                    f"<b>{_CN[fp['face']]}</b>" if fp else "缺"])
        side.append([pg.link(no), e(_s1_upset((view.get("s1") or {}).get(no))),
                     e(first_impression.line_for(fi_rows.get(no)).removeprefix(prefix))])
    ats = sorted({str(c.get("captured_at")) for c in (view.get("s1") or {}).values() if c.get("captured_at")})
    return pg.step(5, "胆：B 档以上和 C 档", lead, pg.at("条件和档位按出包价，包写于", pg.pack_at), lookback("banker"),
                   _table(["场", "条件", "你的读法", "要防的面"], trs, nowrap=(1, 3)),
                   '<h3 id="sys">系统一，和第一印象（盲看，未验证）</h3>',
                   pg.at("系统一是市场价反推，用的价", ats[-1]) if ats else "",
                   _table(["场", "系统一：热门不胜", "第一印象（盲看，未验证）"], side, cls="side"),
                   _fold("胆表：条件与依据（正文）", pp._prose(table_md)),
                   _fold("胆分析表：能单吗、翻车面、赛前等什么", pp._banker(view)),
                   _fold("系统一整表：每场像哪种比赛", pp._s1_section(view)),
                   _fold("第一印象整表：全部场次与读法", pp._fi_section(view)))


# ---------- 第 6 步：逐场卡 ----------

def near_line(entry: dict | None) -> str:
    """「最像 N 场 热/平/冷」一行；F27 计数场照 `blind` 遮住，不算进去。没有 → 空串。"""
    near = s1_library.blind((entry or {}).get("near"))
    if not SHOW_NEAR_LINE or not near:
        return ""
    o, x, n = near["outcomes"], near.get("expected") or {}, near.get("k_shown", near["k"])
    text = f"影子卡 · 最像 {n} 场 热/平/冷 {o['fav']}/{o['draw']}/{o['dog']}"
    if all(isinstance(x.get(k), (int, float)) for k in ("fav", "draw", "dog")):
        text += f"（市场 {x['fav']:.1f}/{x['draw']:.1f}/{x['dog']:.1f}）"
    if near.get("masked"):
        text += f"（另 {near['masked']} 场遮住）"
    return f'<div class="sub ps-near">{e(text)}</div>'


def _plain(text: str) -> str:
    return re.sub(r"[\s*`_｜|]+", "", html.unescape(re.sub(r"<[^>]+>", "", text)))


def fresh_text(pre: str, others: str) -> str:
    """卡首段落里，同一张卡的其他格没有逐字写过的句子（顺序不变）。带表格、标签的段落不拆，整段留。"""
    said, out = _plain(others), []
    for para in re.split(r"\n\s*\n", pre or ""):
        if re.search(r"^\s*[|<#>-]", para, re.M):
            out.append(para)
            continue
        kept = "".join(x for x in re.split(r"(?<=[。；\n])", para) if _plain(x).rstrip("。；") not in said)
        out.append(para if kept.count("**") % 2 or kept.count("`") % 2 else kept)
    return "\n\n".join(x for x in out if x.strip())


def _card(pg: _Page, r: dict) -> str:
    view, no = pg.view, r["no"]
    m, card = pg.match[no], pg.view["cards"].get(int(no)) or {}
    home, _, away = m["name"].partition("-")
    written = {n for n, _, _ in card.get("items") or []}
    items, shadow = [], ""
    for n, block in pp._card_items(view, r):
        if n == 13:
            shadow = lookback("shadow") + f'<dl class="items">{block}</dl>'
        elif n == 8 and n not in written and draw_read.validate(r.get("draw_read")) is None and not r.get("draw_rank"):
            items.append('<dt><b>8</b>平局判读</dt><dd><a href="#draw">和第 4 步的平局判读全表是同一份</a></dd>')
        elif n == 6:
            items.append(block.removesuffix("</dd>") + lookback("same") + "</dd>")
        else:
            items.append(block)
    listed = f'<dl class="items">{"".join(items)}</dl>'
    line = packet_final.card_line(view, r)
    more = (line + pp._merged_block(view, r) + pp._lit_fold(view, r)
            + pp._prose(fresh_text(card.get("pre") or "", listed)) + listed)
    four = packet_decisions.four_lines(r)
    t1 = final_review._by_no((pg.final or {}).get("t1")).get(no) or {}
    lines = [(label, four[key]) for key, label in packet_decisions.LINES]
    if t1:
        lines.append(("终审", f"{'无洞' if t1.get('hole_side') == '无' else '洞在' + str(t1.get('hole_side') or '缺')}；对手能抓：{t1.get('catch') or '缺'}"))
    zero = double_basis.zero_card_html(double_basis.zero_cuts(pg.packet, pg.issue), no)
    return f'''<details class="card" id="m{no}"><summary><div class="ps-ch"><span class="no">{no}</span><span class="vs">{e(home)} <i>对</i> {e(away)}</span>
<span class="tier t{e(str(r.get("tier")))}">{e(str(r.get("tier")))}{"↓" if r.get("edge_down") else ""}</span>{pp._action(r.get("default"))}<span class="sub">{e(m["meta"])}</span></div>{near_line((view.get("situ") or {}).get(no))}</summary>
{upset_tier.card_html(upset_tier.by_no(view.get("upset_tiers")).get(no), pg.packet.get("final"))}
<dl class="ps-four">{"".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a, b in lines)}</dl>
{f"<p>{zero}</p>" if zero else ""}<div class="ps-px">{pp._faces(m["p"], r.get("default"))}{pp._dots(r)}{pp._reading(r)}</div>{pp._flip_form(view, r)}
{match_shape_chart.figure(view, no, home, away)}
{_fold("影子卡：亮着的局面、最像的历史场", shadow)}{_fold("本场复盘素材：条件逐条、反证矩阵、同格、损耗、人群、取证、终审依据", more)}</details>'''


def _step6(pg: _Page, intro: str) -> str:
    jump = "".join(f'<a href="#m{r["no"]}" aria-label="场 {r["no"]}">{r["no"]}</a>' for r in pg.rows)
    lead = f"{len(pg.rows)} 张卡，点一行打开：先看四行和坐标图。影子卡只作参考，不当第二个证据。"
    return pg.step(6, "逐场卡和影子卡", lead, '<span id="cards"></span>', pg.at("卡里的三面价是出包价，包写于", pg.pack_at),
                   f'<div class="ps-nos">{jump}</div>', "".join(_card(pg, r) for r in pg.rows),
                   _fold("逐场卡的说明", pp._prose(intro)))


# ---------- 第 7 步 ----------

def _against(pg: _Page) -> list[list[str]]:
    """亲定胜负彩和主形胜负彩不同的格；任九各张没有一一对应，不比。"""
    main = next((faces for tid, _, faces, _ in _main_tickets(pg.final or {}) if tid == double_basis.SFC), None)
    mine = next((t["faces"] for t in jun_intent.tickets(pg.view.get(jun_intent.FIELD))
                 if t.get("channel") == "shengfucai" and t["faces"]), None)
    if not main or not mine:
        return []
    return [[pg.link(r["no"]), e(mine.get(r["no"]) or "没选"), e(main.get(r["no"]) or "没选")]
            for r in pg.rows if mine.get(r["no"]) != main.get(r["no"])]


def _step7(pg: _Page, jqc_md: str, slips: str) -> tuple[str, str]:
    """→（第 7 步, 移到复盘素材里的代裁附录）。"""
    view, raw = pg.view, pg.packet.get("final")
    decisions = pp._decision_card(view)
    n_ask = len(pg.packet.get("decisions") or [])
    ask_title = f"出包时要你定的 {n_ask} 件事，和每场四行" if n_ask else "决策卡：要你定的事、每场四行"
    if pg.final is None:
        whole = packet_final.BAD_FINAL if raw is not None else packet_pick.render(view, pg.match)
        return pg.step(7, "冲突、要裁的格、定稿", "终审定稿还没有，冲突清单也还没有。", whole,
                       _fold(ask_title, decisions, is_open=True), _fold("进球彩（正文）", jqc_md), slips), ""
    items = final_review.rulings_applied(pg.final)
    left, dele = _unruled(pg.final), sum(1 for c in items if c["delegated"])
    lead = (f"还没裁的 {len(left)} 条" + (f"：{_nos(dict.fromkeys(str(c.get('no') or '-') for c in left))}" if left else "")
            + f"；Jun 亲裁 {sum(1 for c in items if c['ruled']) - dele} 条，代裁 {dele} 条。")
    diff = _against(pg)
    if diff:
        lead += f"亲定胜负彩和主形差 {len(diff)} 格。"
    doc = view.get(two_paths.FIELD)
    cells = len(doc.get("cells") or []) if isinstance(doc, dict) else None
    lead += f"按价形和主形差 {cells} 格。" if cells is not None else ""
    parts = packet_final.front_parts(view)
    rulings = packet_final.render_rulings(view)
    appendix = "".join(_APPENDIX.findall(rulings))
    whole = f'<section id="final" class="front"><h2>{parts["name"]}</h2>{parts["head"]}{parts["tickets"]}{parts["gates"]}</section>'
    return pg.step(
        7, "冲突、要裁的格、定稿", lead, pg.at("定稿与按价形的价", doc.get("price_built_at")) if isinstance(doc, dict) else "",
        _APPENDIX.sub("", rulings),
        (f'<h3 id="against">亲定胜负彩和主形不同的格</h3>{_table(["场", "亲定", "主形"], diff)}' if diff else ""),
        parts["swaps"], packet_final.render_pending(pg.final),
        _fold("按价最优：只对照，不是推荐。和主形差在哪几格", two_paths.render_html(view)),
        _fold("定稿全文：每张票的说明、骨架、帽、四道门", whole),
        _fold(ask_title, decisions),
        _fold("进球彩：只出分析", parts["jqc"] + jqc_md), slips), appendix


# ---------- 整页 ----------

def _sections(md: str) -> tuple[dict, str, dict, list[tuple[str, str, str]]]:
    """正文 →（标题与状态段, 卡前说明, 逐场卡, [(锚点, 标题, 正文)]）；锚点的取法与老版式相同。"""
    parts, intro, cards, out, used, i = pp.split_packet(md), "", {}, [], set(), 0
    for sec in parts["sections"]:
        if sec["heading"].startswith("逐场卡"):
            intro, cards = pp.split_cards(sec["body"])
            continue
        hit = re.match(r"§(\d)(?=[\s（(]|$)", sec["heading"])
        sid = f"s{hit.group(1)}" if hit and f"s{hit.group(1)}" not in used else f"x{i}"
        used.add(sid)
        out.append((sid, sec["heading"], sec["body"]))
        i += 1
    return parts, intro, cards, out


def render(view: dict, *, now: str = "") -> str:
    parts, intro, cards, sections = _sections(view["md"])
    view = {**view, "cards": cards}
    pg, issue = _Page(view), view["issue"]
    body = {sid: text for sid, _, text in sections}

    def raw(sid: str, head: str, text: str) -> str:
        return f'<section id="{sid}"><h2>{e(head)}</h2>{pp._prose(text) or "<p class=sub>（空）</p>"}</section>'

    legend, notes = pp._split_table(body.get("s1", ""))
    if packet_banker.shown(issue):
        table_md, s2_rest = packet_banker.split_after_table(body.get("s2", ""))
    else:
        table_md, s2_rest = body.get("s2", ""), ""
    results = pp._result_strip(view)
    opened = bool((view.get("results") or {}).get("faces"))
    same_md = jqc_md = slips = review = ""
    others = []
    for sid, head, text in sections:
        if sid in ("s0", "s1", "s2"):
            continue
        block = raw(sid, head, text)
        if head.startswith("§1d"):
            same_md += block
        elif head.startswith("进球彩"):
            jqc_md += block
        elif sid == "s4":
            slips = _fold("审票登记", block)
        elif sid == "s5" and opened:
            review = _fold("复盘", block, is_open=True)          # 开奖后复盘放最前
        else:
            others.append(_fold(head, block))
    seven, appendix = _step7(pg, jqc_md, slips)
    verdict, rest = pp._split_s0(body.get("s0", ""))
    s0 = f'<section id="s0">{pp._verdict(view)}{pp._prose(verdict)}<div class="rest">{pp._prose(rest)}</div></section>'
    head2 = next((h for sid, h, _ in sections if sid == "s2"), "胆与票")
    s2 = f'<section id="s2"><h2>{e(head2)}</h2>{pp._prose(s2_rest) or "<p class=sub>（空）</p>"}</section>'
    tail = "".join(pp._prose(re.sub(r"^## ", "#### ", view.get(key) or "", flags=re.M))
                   for key, mark in (("align", "§1d 结构对准"), ("dead", "§1e 近期死亡场"))
                   if (view.get(key) or "").strip() and mark not in view["md"])
    lab = lab_html(issue, view.get("tallies"), calm=view.get("calm"))
    status = view.get("s1_status")
    healthy = bool(status) and not status["missing"]
    archive = ('<section id="arc"><span id="base"></span><h2>复盘素材</h2><p class="ps-c">默认收起；老版式里的内容都在这里和各步的折叠条里。</p>'
               + _fold("结论屏留痕：许可单读数、三句结论、各版记录", s0)
               + _fold("本期版本与状态", f'<div class="status">{pp._prose(parts["lead"])}</div>' if parts["lead"] else "")
               + _fold("代裁：按倾向裁，没有换面", appendix) + _fold("胆与票正文：票形表、死法清单、合看表", s2)
               + "".join(others)
               + _fold("跨场底稿：结构对准、死亡同构", f'<section id="tail"><h2>跨场底稿（机器文件原样）</h2>{tail}</section>' if tail else "")
               + _fold("前瞻实验进度", lab)
               + _fold("系统一自检", pp._s1_status_html(view) if healthy else "")
               + _fold("赛果条", "" if opened else results) + f'<p class="sub">四样参考旁边的「回看」出自 {LOOKBACK_SOURCE}。</p></section>')
    notices = "".join(f'<p class="notice">{e(x)}</p>' for x in pg.packet.get("errors") or [])
    if not view["md"]:
        notices += f'<p class="notice">缺正文 {e(issue)}-packet.md，只排得出旁车里有的部分。</p>'
    if pg.packet.get("final") is None and final_review.required(issue):
        notices += f'<p class="notice">{e(packet_final.MISSING_NOTE)}</p>'
    if not healthy:
        notices += pp._s1_status_html(view)
    title, _, sub = parts["title"].partition(" · ")
    deadline = str(view["issue_doc"].get("sale_deadline") or "")
    end = deadline.replace(" ", "T") + ":00+08:00" if re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", deadline) else ""
    nav = "".join(f'<a href="#{sid}">{label}</a>' for sid, label in (
        *((("rec", "推荐"),) if recommended.required(issue) else ()), ("p0", "主形"), *((("money", "钱"),) if view.get("money") else ()), ("p1", "1 结构"), ("p2", "2 洞"), ("p3", "3 拆"), ("p4", "4 平"), ("p5", "5 胆"),
        ("p6", "6 卡"), ("p7", "7 裁"), ("arc", "素材")))
    css = "".join((packet_page_style.CSS, packet_decisions.CSS, packet_situ.CSS, packet_final.CSS, double_basis.CSS,
                   packet_swaps.css(pg.packet.get("final")), upset_tier.CSS, two_paths.CSS, packet_steps_style.CSS))
    return f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>足彩 {e(issue)} 分析包</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700&display=swap" rel="stylesheet">
<style>{css}</style></head><body>
<header class="top"><div>{f'<div class="eyebrow">{e(sub)}</div>' if sub else ""}
<h1>{e(title or f"足彩 {issue} 分析包")}</h1><p class="ps-at">主价刻 {e(_when(pg.main_at))}；哪一步用的不是这一刻的价，表头标红。</p></div>
<div class="deadline"><small>停售</small><b>{e(deadline[5:] or "缺")}</b><span id="left" data-end="{e(end)}"></span></div>
</header>
<nav class="jump steps" aria-label="七步跳转">{nav}<button type="button" id="foldall" hidden>全部展开</button></nav>
<main>{notices}{results if opened else ""}{review}
{_front(pg)}{_money(view.get("money"))}
{_step1(pg, legend, notes)}
{_step2(pg)}
{_step3(pg, same_md, body.get("s2", ""))}
{_step4(pg)}
{_step5(pg, table_md)}
{_step6(pg, intro)}
{seven}
{archive}</main>
<footer><p>本页由 <code>nutmeg judgment packet-page --issue {e(issue)}</code> 生成{f"（{e(now)}）" if now else ""}，只排版：
正文取自 {e(issue)}-packet.md，决策表取自旁车（出包时刻 {e(str(pg.pack_at or "缺"))}），系统一取自 {len(view["s1"])} 张类型卡。</p></footer>
<script>{packet_page_style.JS}{packet_steps_style.JS}</script>
</body></html>
'''
