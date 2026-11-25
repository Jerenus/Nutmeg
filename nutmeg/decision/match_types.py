"""比赛类型表——系统一的问题表（t0，Jun 2026-11-23 定稿；系统一先分类，深研分三段）。

一个类型＝一条只看比分与赛前市场价的判定规则。同一条规则用两次：
  · 赛后：`label_post` 按半场 / 全场比分打标——标签由代码出，不靠人也不靠模型；
  · 赛前：`implied` 把规则套在市场价反推的比分矩阵上，得到「市场隐含」的类型概率，
    这是系统一的零号版本，也是以后任何模型都要先赢过的基线。
要用半场比分的规则，在没有半场比分时返回 None（赛前矩阵只有全场，隐含概率也是 None）。

`classify` 出系统一的一张卡：逐类概率 + 达到门槛的类（flagged）。flagged 只决定深研第二段
（补充考虑）问哪些追问、第三段多做哪些场——**不动 belief、不拦票、不替人排票面**。
类型表有版本号；改表先写证据、再升号（与 rubric 同纪律）。

t0 的来历（`docs/superpowers/evidence/2026-11-23-match-types-t0.md`）：归纳段＝开球日 ≤2026-10-31
的前瞻深研 533 场，最新模型分五批逐场过，合并成三条互斥轴 + 可叠加标记；`flag_at` 取归纳段
市场隐含概率的前一成（每类点到约 54 场，合起来约 37% 的场至少点到一类）。11 月起的 251 场是
留出段，定表时没看。Jun 当日看过全表后定稿：「就按照现在这样定稿」。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from nutmeg.decision import dcfit

VERSION = "t0"
FACES = ("3", "1", "0")
Score = tuple[int, int]


@dataclass(frozen=True)
class Followup:
    """补充考虑里的一条封闭追问。"""

    id: str
    text: str
    options: tuple[str, ...]


@dataclass(frozen=True)
class Obs:
    """一场比赛在规则眼里的样子：半场、全场比分（[主, 客]）与赛前市场价。"""

    ht: Score | None
    ft: Score
    fair: dict | None

    @property
    def total(self) -> int:
        return self.ft[0] + self.ft[1]

    @property
    def margin(self) -> int:
        """主队净胜球。"""
        return self.ft[0] - self.ft[1]

    @property
    def face(self) -> str:
        return "3" if self.margin > 0 else "0" if self.margin < 0 else "1"

    @property
    def fav(self) -> str | None:
        got = favourite(self.fair)
        return got[0] if got else None

    @property
    def p_fav(self) -> float | None:
        got = favourite(self.fair)
        return got[1] if got else None

    @property
    def fav_won(self) -> bool | None:
        return None if self.fav is None else self.face == self.fav


Rule = Callable[[Obs], "bool | None"]


@dataclass(frozen=True)
class MatchType:
    """`axis`：result / shape / path 三条轴各自互斥且穷尽（每场每轴恰好一类）；flag 是可叠加的标记。
    `flag_at`：系统一的概率到这个数就算「点到」；None＝只打标、不点、不带追问。"""

    id: str
    name: str
    definition: str
    rule: Rule
    flag_at: float | None = None
    followups: tuple[Followup, ...] = ()
    axis: str = "flag"


HOT = 0.57
"""热门线：市场最大面 ≥57%（与可单选档 B 线同一个数）。"""
MILD = 0.45
"""小热门线：45%–57%；以下算均势。"""
YNU = ("yes", "no", "unknown")
SIDES = ("home", "away", "both", "none", "unknown")


def _band(o: Obs) -> str | None:
    if o.p_fav is None:
        return None
    return "hot" if o.p_fav >= HOT else "mild" if o.p_fav >= MILD else "even"


def _result(band: str, outcome: str) -> Rule:
    def rule(o: Obs) -> bool | None:
        if _band(o) is None:
            return None
        got = "win" if o.fav_won else "draw" if o.margin == 0 else "lose"
        want = {"win": ("win",), "draw": ("draw",), "lose": ("lose",), "miss": ("draw", "lose"),
                "split": ("win", "lose")}[outcome]
        return _band(o) == band and got in want
    return rule


def _loser_goals(o: Obs) -> int:
    return min(o.ft)


def _won_by(o: Obs) -> int:
    return abs(o.margin)


def _path(kind: str) -> Rule:
    def rule(o: Obs) -> bool | None:
        if o.ht is None:
            return None
        half = o.ht[0] - o.ht[1]
        if o.margin == 0:
            got = "level_through" if half == 0 else "pegged_back"
        else:
            sign = 1 if o.margin > 0 else -1
            lead = half * sign                       # 赢球一方半场净胜
            if lead > 0:
                got = "lead_extend" if _won_by(o) > lead else "lead_hold"
            elif lead < 0:
                got = "comeback"
            else:
                got = "deadlock_break" if o.ht == (0, 0) else "level_break"
        return got == kind
    return rule


def _needs_price(test: Callable[[Obs], bool]) -> Rule:
    return lambda o: None if o.p_fav is None else test(o)


def _needs_half(test: Callable[[Obs], bool]) -> Rule:
    return lambda o: None if o.ht is None else test(o)


def _winner_price(o: Obs) -> float:
    return float(o.fair[o.face])


def _fav_behind_at_half(o: Obs) -> bool:
    half = o.ht[0] - o.ht[1]
    return (o.fav == "3" and half < 0) or (o.fav == "0" and half > 0)


def _t(tid: str, name: str, definition: str, rule: Rule, axis: str = "flag",
       flag_at: float | None = None, followups: tuple[Followup, ...] = ()) -> MatchType:
    return MatchType(id=tid, name=name, definition=definition, rule=rule, flag_at=flag_at,
                     followups=followups, axis=axis)


TYPES: tuple[MatchType, ...] = (
    # —— 结果 × 市场（要赛前市场价）——
    _t("hot_win", "热门兑现", "热门（≥57%）赢了", _result("hot", "win"), "result"),
    _t("hot_held", "热门被逼平", "热门（≥57%）打平", _result("hot", "draw"), "result"),
    _t("hot_lost", "热门输球", "热门（≥57%）输了", _result("hot", "lose"), "result"),
    _t("mild_win", "小热门兑现", "小热门（45%–57%）赢了", _result("mild", "win"), "result"),
    _t("mild_miss", "小热门落空", "小热门（45%–57%）没赢", _result("mild", "miss"), "result"),
    _t("even_split", "均势分胜负", "没有 45% 以上的面，分出了胜负", _result("even", "split"),
       "result"),
    _t("even_draw", "均势战平", "没有 45% 以上的面，打平", _result("even", "draw"), "result"),
    # —— 比分形态（只看全场比分）——
    _t("dull_draw", "闷平", "0:0", lambda o: o.ft == (0, 0), "shape"),
    _t("low_draw", "小比分平", "1:1", lambda o: o.ft == (1, 1), "shape"),
    _t("open_draw", "对攻平", "平局且总进球 ≥4", lambda o: o.margin == 0 and o.total >= 4, "shape"),
    _t("shutout_win", "零封小胜", "净胜 1–2 球且输方没进球（1:0、2:0）",
       lambda o: 1 <= _won_by(o) <= 2 and _loser_goals(o) == 0, "shape"),
    _t("tight_win", "互进小胜", "2:1",
       lambda o: _won_by(o) == 1 and _loser_goals(o) >= 1 and o.total <= 3, "shape"),
    _t("open_win", "对攻分胜负", "净胜 1–2 球、双方都进球且总进球 ≥4（3:1、3:2、4:2…）",
       lambda o: 1 <= _won_by(o) <= 2 and _loser_goals(o) >= 1 and o.total >= 4, "shape"),
    _t("rout", "一边倒", "净胜 ≥3 球", lambda o: _won_by(o) >= 3, "shape", flag_at=0.32,
       followups=(
           Followup("dog_depleted", "弱方是否大面积减员，或主力门将、主力中卫缺阵", YNU),
           Followup("dog_held_before", "弱方近期有没有对强队守住过（输球不超过一球）", YNU),
       )),
    # —— 半场 → 全场（要半场比分）——
    _t("lead_extend", "半场领先后扩大", "赢球一方半场已领先，下半场再拉开", _path("lead_extend"),
       "path"),
    _t("lead_hold", "半场领先守住", "赢球一方半场已领先，终场分差没有扩大", _path("lead_hold"),
       "path"),
    _t("deadlock_break", "半场僵持下半场破", "半场 0:0，终场分出胜负", _path("deadlock_break"),
       "path"),
    _t("level_break", "半场互进后分胜负", "半场有进球的平局，终场分出胜负", _path("level_break"),
       "path"),
    _t("comeback", "逆转", "赢球一方半场落后", _path("comeback"), "path"),
    _t("pegged_back", "领先被追平", "半场有一方领先，终场平局", _path("pegged_back"), "path"),
    _t("level_through", "平到底", "半场平、终场也平", _path("level_through"), "path"),
    # —— 可叠加的标记 ——
    _t("upset", "翻车", "热门（≥57%）没赢",
       _needs_price(lambda o: _band(o) == "hot" and not o.fav_won),
       flag_at=0.39, followups=(
           Followup("spine_gap", "热门的门将、中卫、组织核心里有没有人缺阵或带伤出战", YNU),
           Followup("fav_rotation", "热门有没有已确认或很可能的轮换（一周双赛、杯赛前后）", YNU),
           Followup("dog_route", "弱方有没有近期兑现过的得分方式（反击、定位球）", YNU),
       )),
    _t("dog_win", "弱方取胜", "赢球一方赛前市场概率不到 30%",
       _needs_price(lambda o: o.margin != 0 and _winner_price(o) < 0.30)),
    _t("stalemate", "闷局平", "平局且总进球 ≤2（0:0、1:1）",
       lambda o: o.margin == 0 and o.total <= 2,
       flag_at=0.24, followups=(
           Followup("both_blunt", "双方近期进攻是否都低效（进球少或射正少）", YNU),
           Followup("content_side", "哪一方拿一分就满意", SIDES),
       )),
    _t("cagey", "互相保守", "总进球 ≤1", lambda o: o.total <= 1, flag_at=0.31, followups=(
        Followup("low_block", "哪一方预计全场退守", SIDES),
        Followup("blunt_vs_block", "强方近期破密集防守是否吃力", YNU),
    )),
    _t("shootout", "对攻", "双方都进球且总进球 ≥4", lambda o: min(o.ft) >= 1 and o.total >= 4,
       flag_at=0.41, followups=(
           Followup("both_leaky", "双方后防是否都有主力缺阵或近期连续失球", YNU),
           Followup("both_front_foot", "双方是否都习惯压上打，而不是一方退守", YNU),
       )),
    _t("second_half_surge", "下半场进球潮", "下半场进球 ≥3",
       _needs_half(lambda o: o.total - sum(o.ht) >= 3)),
    _t("fav_trailing_ht", "热门半场落后", "热门（≥57%）半场落后",
       lambda o: None if o.ht is None or o.p_fav is None
       else _band(o) == "hot" and _fav_behind_at_half(o)),
)


NAMES_EN: dict[str, tuple[str, str]] = {
    "hot_win": ("Favourite wins", "The favourite (>=57%) wins"),
    "hot_held": ("Favourite held", "The favourite (>=57%) draws"),
    "hot_lost": ("Favourite loses", "The favourite (>=57%) loses"),
    "mild_win": ("Slight favourite wins", "The slight favourite (45%-57%) wins"),
    "mild_miss": ("Slight favourite misses", "The slight favourite (45%-57%) fails to win"),
    "even_split": ("Even match decided", "No side at 45% or more, and there is a winner"),
    "even_draw": ("Even match drawn", "No side at 45% or more, and it is a draw"),
    "dull_draw": ("Goalless draw", "0-0"),
    "low_draw": ("Low-score draw", "1-1"),
    "open_draw": ("Open draw", "A draw with 4 or more goals"),
    "shutout_win": ("Narrow win to nil", "Won by 1-2 goals and the loser does not score"),
    "tight_win": ("Narrow win, both score", "2-1"),
    "open_win": ("Open win", "Won by 1-2 goals, both score, 4 or more goals in total"),
    "rout": ("Rout", "Won by 3 or more goals"),
    "lead_extend": ("Half-time lead extended", "The winner led at half time and pulled away"),
    "lead_hold": ("Half-time lead held", "The winner led at half time; the margin did not grow"),
    "deadlock_break": ("Deadlock broken late", "0-0 at half time, a winner at full time"),
    "level_break": ("Level at the break, then decided",
                    "A scoring draw at half time, a winner at full time"),
    "comeback": ("Comeback", "The winner trailed at half time"),
    "pegged_back": ("Lead pegged back", "One side led at half time; it ends in a draw"),
    "level_through": ("Level throughout", "Level at half time and at full time"),
    "upset": ("Upset", "The favourite (>=57%) fails to win"),
    "dog_win": ("Underdog wins", "The winner was priced below 30% before kick-off"),
    "stalemate": ("Stalemate draw", "A draw with 2 goals or fewer (0-0, 1-1)"),
    "cagey": ("Cagey match", "1 goal or fewer in total"),
    "shootout": ("Shootout", "Both sides score and there are 4 or more goals"),
    "second_half_surge": ("Second-half surge", "3 or more goals in the second half"),
    "fav_trailing_ht": ("Favourite behind at half time",
                        "The favourite (>=57%) trails at half time"),
}
"""系统一对外用的英文名与英文定义（2026-11-24 Jun 定系统一全程英文）。规则与门槛不变，仍是 t0；
中文名 `name` 只在展示层用。"""


def english(type_id: str) -> tuple[str, str]:
    return NAMES_EN[type_id]


def favourite(fair: dict | None) -> tuple[str, float] | None:
    """市场最大面与它的概率；没有价就是 None。"""
    if not fair:
        return None
    face = max(FACES, key=lambda f: fair.get(f) or 0.0)
    return face, float(fair[face])


def _pair(score) -> Score | None:
    return None if score is None else (int(score[0]), int(score[1]))


def label_post(ht, ft, fair: dict | None, *, types: tuple[MatchType, ...] | None = None) -> dict:
    """赛后标签：逐类 True / False；规则缺数据（多半是没有半场比分）记 None。"""
    obs = Obs(ht=_pair(ht), ft=_pair(ft), fair=fair)
    return {t.id: t.rule(obs) for t in (TYPES if types is None else types)}


def implied(fair: dict | None, *, ttg_fair: dict | None = None,
            types: tuple[MatchType, ...] | None = None) -> dict:
    """市场隐含的类型概率：规则在比分矩阵上成立的格子概率之和；要半场的规则是 None。"""
    table = TYPES if types is None else types
    if not fair:
        return {t.id: None for t in table}
    had = {"home": fair["3"], "draw": fair["1"], "away": fair["0"]}
    target = {"ph": had["home"], "pd": had["draw"], "pa": had["away"], "ttg": ttg_fair}
    params, _ = dcfit.fit(target, fix_rho=None if ttg_fair else -0.06)
    cells = dcfit.matrix(*params)
    out: dict = {}
    for t in table:
        total = 0.0
        for score, p in cells.items():
            hit = t.rule(Obs(ht=None, ft=score, fair=fair))
            if hit is None:
                total = None
                break
            if hit:
                total += p
        out[t.id] = None if total is None else round(total, 4)
    return out


def classify(fair: dict | None, *, at: str, ttg_fair: dict | None = None,
             types: tuple[MatchType, ...] | None = None) -> dict:
    """系统一的卡：逐类概率 + 过门槛的类。零号版本的概率来自市场隐含。"""
    table = TYPES if types is None else types
    probs = implied(fair, ttg_fair=ttg_fair, types=table)
    flagged = [t.id for t in table if t.flag_at is not None and probs[t.id] is not None
               and probs[t.id] >= t.flag_at]
    return {"version": VERSION, "source": "market_implied", "probs": probs,
            "flagged": flagged, "captured_at": at}


def followups_for(flagged: list[str], *,
                  types: tuple[MatchType, ...] | None = None) -> list[Followup]:
    """过门槛的类带出的追问，按类型表的顺序，不重复。"""
    want, seen, out = set(flagged), set(), []
    for t in (TYPES if types is None else types):
        if t.id not in want:
            continue
        for q in t.followups:
            if q.id not in seen:
                seen.add(q.id)
                out.append(q)
    return out
