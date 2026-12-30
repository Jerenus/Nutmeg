"""自由额度与「一期」的唯一实现（宪法 §4「自由额度」）。

两套规则按**下单日**分（`bankroll.pool_rules`）：

- **2027-01-01 起下单**（Jun 2026-12-31 签）：一期按期玩法合计 ≤¥1,500，分两份——任九加胜负彩
  ≤¥1,000、进球彩加半全场 ≤¥500，不互相挪用。自由额度和一期上限一样大，放得下的自动算自由票，
  不用标：审票照算、只显示，不拦、不记破例；放不下的那张整张记破例。月池用完后
  （`BetSlip.underwater`）每期只买任九和胜负彩、合计 ≤¥750，竞彩也停。登记时定下是不是自由票，
  写在 `BetSlip.free`，之后不改。
- **2026-12-31 及以前下单**（Jun 2026-12-30 签，只剩 12-31 买的 27001 期会用到）：
  下面这几段。

一期里所有按期的玩法（胜负彩、任九、进球彩、半全场）实票合计 ≤¥1,024，其中 ¥800 是自由额度，
算在里面、不另加；竞彩按天买，不算。这里只管四件事：一张票算哪一期、能不能标自由票、标了的里面
哪几张放得下、这一期合计多少。审票、登记、账房、分析包页面都调这里，各自不再算一遍。

「一期」以足彩期为准；进球彩、半全场按停售日归到同一天停售的足彩期，当天没有足彩期停售就自成
一期（`day-<日>`）。只读实票：进球彩纸面跟踪（JQ1）的文件只借它的停售与开球时刻，不写、不计钱。

水下（下单那个月的实质净额到了止损线，Jun 2026-12-30）另一套：每期只买 `bankroll.WATER_CHANNELS`、
实票合计不超过那条线，在内的自动算自由票、不用另标；其余整张记破例。
是不是水下在首次登记那一刻定，写在票上（`BetSlip.underwater`）。

半全场 2026-12-30 起能登记（`banquanchang`），登记的票直接算。旧的备注写法——金额写进同一期任一张
实票的备注 `BQC:<金额>`（自由票 `BQC自由:<金额>`）——继续认，计入合计与额度，但派奖和注金进不了
月净值；同一期里备注和登记的票金额对得上就是同一张，只按登记的那张算一次（`_covered`）。
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from itertools import combinations
from pathlib import Path

from nutmeg.decision import bqc_insale
from nutmeg.decision.bankroll import (
    OLD_WATER_ISSUE_YUAN,
    POOL_FROM,
    WATER_CHANNELS,
    WATER_ISSUE_YUAN,
    issue_brake,
    pool_rules,
    shown_brake,
    ticket_day,
    water_rule,
    water_yuan,
)
from nutmeg.decision.betslip import (
    BQC_CHANNEL,
    CHANNEL_ZH,
    POOL_CHANNELS,
    ZUCAI_CHANNELS,
    BetSlip,
    BetslipError,
    bqc_issue_no,
    first_kickoff,
    load_slips,
)
from nutmeg.decision.bj_time import BJ, aware, parse_bj
from nutmeg.decision.files import read_json

MAIN_YUAN = 1000
POOL_YUAN = 500
PERIOD_YUAN = MAIN_YUAN + POOL_YUAN
"""2027-01-01 起下单：任九加胜负彩、进球彩加半全场各一份，合计即一期上限，也即自由额度。"""
OLD_FREE_YUAN = 800
OLD_PERIOD_YUAN = 1024
"""2026-12-31 及以前下单的 27001 期票。"""
FROM_ISSUE = 27001
FROM_DAY = "2027-01-01"
FROM_ISSUE_EVE = "2026-12-31"
"""27001 期停售那天；没有足彩期停售的日子从这天起才自成一期。改数只改这里与宪法 §4。"""

_BQC_NOTE = re.compile(r"BQC(自由)?\s*[:：]\s*[¥￥]?(\d+)", re.I)


def _now() -> datetime:
    return datetime.now(BJ)


# ---------- 一张票算哪一期 ----------

@dataclass(frozen=True)
class Period:
    key: str          # 足彩期号，或 day-YYYY-MM-DD
    issue: str = ""   # 自成一期时为空

    @property
    def label(self) -> str:
        return (f"{self.issue} 期" if self.issue
                else f"{self.key[4:]}，当天没有足彩期停售、自成一期")


def _day(value) -> str:
    text = str(value or "")[:10]
    return text if re.fullmatch(r"\d{4}-\d\d-\d\d", text) else ""


def issues_by_sale_day(data_dir: Path | str) -> dict[str, str]:
    """停售日 → 那天停售的足彩期（只看起始期以后的；同一天两期取期号小的）。

    和 `zucai_identity.closing_issues` 不是一回事：那边要期次备过料（有 store-ids）才算；
    票的钱归哪一期不能随备料先后变，所以这里只看期次文件，停售日用 `bankroll.ticket_day`。"""
    out: dict[str, str] = {}
    for path in sorted((Path(data_dir) / "zucai").glob("*-issue.json")):
        issue = path.name.removesuffix("-issue.json")
        if issue.isdigit() and int(issue) >= FROM_ISSUE and (day := ticket_day(issue, data_dir)):
            out.setdefault(day, issue)
    return out


def _paper(slip: BetSlip, data_dir: Path) -> dict:
    """这一期的停售与开球时刻（只读）：进球彩借纸面票文件，半全场读 `bqc insale --save` 存的。"""
    if slip.channel == BQC_CHANNEL:
        return bqc_insale.load(data_dir, bqc_issue_no(slip.issue))
    issue = slip.issue.removeprefix("jqc-")
    doc = read_json(data_dir / "jqc" / "paper" / "tickets" / f"{issue}.json", {})
    return doc if isinstance(doc, dict) else {}


def sale_day(slip: BetSlip, data_dir: Path | str) -> str:
    """停售日：足彩看期次文件；进球彩、半全场看记分牌 → 存过的停售时刻 → 都没有就用下单日。"""

    root = Path(data_dir)
    return _known_sale_day(slip, root) or _day(slip.placed_at)


def _known_sale_day(slip: BetSlip, root: Path) -> str:
    known = ticket_day(slip.issue, root) if slip.issue else None
    if not known and slip.channel in POOL_CHANNELS:
        known = _day(_paper(slip, root).get("sale_end"))
    return known or ""


def period_of(slip: BetSlip, data_dir: Path | str, *,
              closing: dict[str, str] | None = None) -> Period | None:
    """竞彩、起始期之前 → None（自由额度与本期合计都不适用）。"""
    if slip.channel in ZUCAI_CHANNELS:
        ok = slip.issue.isdigit() and int(slip.issue) >= FROM_ISSUE
        return Period(slip.issue, slip.issue) if ok else None
    if slip.channel not in POOL_CHANNELS:
        return None
    day = sale_day(slip, data_dir)
    issue = (issues_by_sale_day(data_dir) if closing is None else closing).get(day)
    if issue:
        return Period(issue, issue)
    return Period(f"day-{day}") if day >= FROM_DAY else None


# ---------- 这一期的钱 ----------

@dataclass(frozen=True)
class Item:
    slip: BetSlip     # 半全场备注记在哪张票上，就指哪张
    channel: str
    stake: int
    marked: bool
    fits: bool = False
    noted: bool = False   # 半全场旧备注的一笔，不是登记的票

    @property
    def new(self) -> bool:
        return pool_rules(self.slip.placed_at)

    @property
    def main(self) -> bool:
        """算任九加胜负彩那一份；否则算进球彩加半全场那一份。"""
        return self.channel in ZUCAI_CHANNELS

    @property
    def broke(self) -> bool:
        """整张记破例：放不进一期上限的（2027-01-01 起），或水下买的、又不在水下那 ¥500 里的。"""
        return not self.fits and (self.new or self.slip.underwater)


@dataclass(frozen=True)
class Book:
    """一期的实票与额度。`items` 按出票先后；`fits=True`＝自由票（标了又放得下的，或水下那
    ¥500 之内的），其余都是常规票。"""
    period: Period
    items: tuple[Item, ...]
    covered: tuple[tuple[BetSlip, bool, int], ...] = ()   # 已按登记的票算、不再计的备注
    new: bool = False                                     # 按 2027-01-01 起的规则读

    def used(self, main: bool) -> int:
        """这一份占了多少：记破例的不占。"""
        return sum(x.stake for x in self.items if x.main == main and not x.broke)

    def left(self, main: bool) -> int:
        return max(0, (MAIN_YUAN if main else POOL_YUAN) - self.used(main))

    @property
    def slips(self) -> list[BetSlip]:
        return [x.slip for x in self.items if not x.noted]

    @property
    def total(self) -> int:
        return sum(x.stake for x in self.items)

    @property
    def free_used(self) -> int:
        return sum(x.stake for x in self.items if x.fits)

    @property
    def free_left(self) -> int:
        return (PERIOD_YUAN if self.new else OLD_FREE_YUAN) - self.free_used

    @property
    def water(self) -> bool:
        """最后一张是在水下买的＝这一期现在按水下算。"""
        return bool(self.items) and self.items[-1].slip.underwater

    @property
    def water_left(self) -> int:
        """到线后那份预算还剩多少：到线前买的也占，已记破例的不再占。"""
        spent = sum(x.stake for x in self.items if not x.broke)
        return max(0, (WATER_ISSUE_YUAN if self.new else OLD_WATER_ISSUE_YUAN) - spent)

    def is_free(self, slip: BetSlip) -> bool:
        """在额度里：不审、不记破例。"""
        return any(x.fits for x in self.items if x.slip is slip and not x.noted)

    def regular_yuan(self, slips: Sequence[BetSlip] | None = None,
                     channels: tuple[str, ...] | None = None) -> int:
        """常规部分的合计；给 `slips` 只数记在这几张票上的，给 `channels` 只数这几种玩法。"""
        return sum(x.stake for x in self.items if not x.fits
                   and (slips is None or any(x.slip is s for s in slips))
                   and (channels is None or x.channel in channels))

    @property
    def text(self) -> str:
        """「本期用了多少、剩多少」一行；登记、预审、页面同一句。"""
        broke = sum(x.stake for x in self.items if x.broke)
        tail = f"，其中 ¥{broke:,} 记破例" if broke else ""
        if self.new:
            if self.water:
                return (f"月池已用完：{water_rule(POOL_FROM)}；本期（{self.period.label}）还能买 "
                        f"¥{self.water_left:,}；按期玩法合计 ¥{self.total:,}{tail}")
            shares = "；".join(f"{name}用了 ¥{self.used(m):,}／¥{cap:,}，剩 ¥{self.left(m):,}"
                              for name, m, cap in (("任九和胜负彩", True, MAIN_YUAN),
                                                   ("进球彩和半全场", False, POOL_YUAN)))
            return f"本期（{self.period.label}）{shares}；按期玩法合计 ¥{self.total:,}{tail}"
        if self.water:
            return (f"水下：{water_rule(FROM_ISSUE_EVE)}；本期（{self.period.label}）还能买 "
                    f"¥{self.water_left:,}；按期玩法合计 ¥{self.total:,}{tail}")
        line = (f"本期（{self.period.label}）自由额度用了 ¥{self.free_used:,}／¥{OLD_FREE_YUAN:,}，"
                f"剩 ¥{self.free_left:,}；按期玩法合计 ¥{self.total:,}／¥{OLD_PERIOD_YUAN:,}")
        over = self.total - OLD_PERIOD_YUAN
        return line + (f"｜⚠️超 ¥{over:,}，超的部分算在常规票上" if over > 0 else "")


def _notes(slip: BetSlip) -> list[tuple[bool, int]]:
    return [(bool(free), int(yuan)) for free, yuan in _BQC_NOTE.findall(slip.note or "")]


def _covered(slips: Sequence[BetSlip]) -> set[tuple[int, int]]:
    """哪几条半全场备注已经有登记的票：{(第几张票, 它的第几条备注)}。

    备注写的可能是一张的钱，也可能是几张的合计，所以拿还没对上的登记票凑：先找自由标记也相同的，
    再只看金额；凑不出就照计（宁可多算，不少算）。"""
    left = [i for i, s in enumerate(slips) if s.channel == BQC_CHANNEL]
    out: set[tuple[int, int]] = set()
    notes = [(i, k, free, yuan) for i, s in enumerate(slips)
             for k, (free, yuan) in enumerate(_notes(s))]
    for same_mark in (True, False):
        for i, k, free, yuan in notes:
            pool = [j for j in left if not same_mark or slips[j].free == free]
            hit = next((c for n in range(1, len(pool) + 1) for c in combinations(pool, n)
                        if sum(slips[j].stake_yuan for j in c) == yuan), None)
            if (i, k) not in out and hit:
                out.add((i, k))
                left = [j for j in left if j not in hit]
    return out


def _book(period: Period, slips: Sequence[BetSlip], *, new: bool | None = None) -> Book:
    """按出票先后放：放得下才放，放不下的跳过、后面更小的照样可以放（整张算，不切）。
    水下的票看的是本期已花的合计（越线前买的也算、已记破例的不算），不看标记。
    2027-01-01 起下单的：已登记的照登记时定的（`slip.free`），先占；没登记的按先后放进自己那一份。
    `new`＝按哪套规则读这一期（文案与余额），不给就看里面有没有新规则下的票。"""
    def order(pair):
        i, slip = pair
        return str(slip.placed_at).replace(" ", "T"), slip.registered_at or "~", i

    used = spent = 0
    if new is None:
        new = any(pool_rules(s.placed_at) for s in slips)
    settled = [s for s in slips if s.registered_at and pool_rules(s.placed_at) and s.free]
    taken = {main: sum(s.stake_yuan for s in settled if (s.channel in ZUCAI_CHANNELS) == main)
             for main in (True, False)}
    items, dropped, covered = [], [], _covered(slips)
    for i, slip in sorted(enumerate(slips), key=order):
        rows = [(slip.channel, slip.stake_yuan, slip.free, False)]
        for k, (free, yuan) in enumerate(_notes(slip)):
            if (i, k) in covered:
                dropped.append((slip, free, yuan))
            else:
                rows.append((BQC_CHANNEL, yuan, free, True))
        for channel, stake, marked, noted in rows:
            if pool_rules(slip.placed_at):
                main = channel in ZUCAI_CHANNELS
                decided = bool(slip.registered_at) and not noted
                if decided:
                    fits = slip.free
                elif slip.underwater:
                    fits = main and sum(taken.values()) + stake <= WATER_ISSUE_YUAN
                else:
                    fits = taken[main] + stake <= (MAIN_YUAN if main else POOL_YUAN)
                taken[main] += stake if fits and not decided else 0
                items.append(Item(slip, channel, stake, marked, fits, noted))
                continue
            if slip.underwater:
                fits = channel in WATER_CHANNELS and spent + stake <= OLD_WATER_ISSUE_YUAN
            else:
                fits = marked and used + stake <= OLD_FREE_YUAN
            used += stake if fits else 0
            spent += stake if fits or not slip.underwater else 0
            taken[channel in ZUCAI_CHANNELS] += stake if fits or not slip.underwater else 0
            items.append(Item(slip, channel, stake, marked, fits, noted))
    return Book(period, tuple(items), tuple(dropped), new)


def book_for(slip: BetSlip, data_dir: Path | str, planned: Sequence[BetSlip] = (),
             ahead: Sequence[BetSlip] | None = None) -> Book | None:
    """这张票所在那一期：已登记的实票（不含同票号的旧行）+ 计划票 + 这张。不适用 → None。
    `ahead`＝计划票里排在这张前面的；不给就当全部排在前面。"""
    closing = issues_by_sale_day(data_dir)
    period = period_of(slip, data_dir, closing=closing)
    if period is None:
        return None
    bought = [s for s in load_slips(data_dir) if s.purchased and s.slip_id != slip.slip_id]
    before = planned if ahead is None else ahead
    group = [*before, slip, *(s for s in planned if not any(s is a for a in before))]
    for i, one in enumerate(group):          # 同组前面的票买下去就是待结，可能把后面的推到水下
        stamp_water(one, data_dir, ahead_yuan=sum(
            s.stake_yuan for s in group[:i]
            if s.purchased and str(s.placed_at)[:7] == str(one.placed_at)[:7]))
    return _book(period, [s for s in [*bought, *group]
                          if s is slip or period_of(s, data_dir, closing=closing) == period],
                 new=pool_rules(slip.placed_at))


def books(data_dir: Path | str) -> dict[str, Book]:
    """登记簿里每一期一本（起始期以后）。"""
    closing, groups = issues_by_sale_day(data_dir), {}
    for slip in load_slips(data_dir):
        if slip.purchased and (period := period_of(slip, data_dir, closing=closing)):
            groups.setdefault(period, []).append(slip)
    return {p.key: _book(p, slips) for p, slips in groups.items()}


# ---------- 能不能标 ----------

def refusal(slip: BetSlip, data_dir: Path | str) -> str | None:
    """这张票为什么不能标自由票；能标 → None。时刻另由 `settle_mark` 查。"""
    if slip.channel == "jczq":
        return "竞彩按天买，不算在自由额度里（Jun 2026-12-30「不算，竞彩照现在的规则走」）"
    if not slip.purchased:
        return "试玩票不花钱，不占自由额度"
    if period_of(slip, data_dir) is None:
        return f"自由额度从 {FROM_ISSUE} 期（{FROM_DAY} 停售）起才有"
    if pool_rules(slip.placed_at):
        return None                    # 额度内自动算；放不下的整张记破例，标不标都一样
    stamp_water(slip, data_dir)
    if slip.underwater and slip.channel not in WATER_CHANNELS:
        return (f"{str(slip.placed_at)[:7]} 已越过月度止损线，水下{water_rule(slip.placed_at)}"
                "（Jun 2026-12-30）")
    return None


def _pool_jczq(slip: BetSlip) -> bool:
    """月池用完后竞彩也停到月底（2027-01-01 起）：竞彩不归期，但要记下是不是用完后买的。"""
    return slip.channel == "jczq" and slip.purchased and pool_rules(slip.placed_at)


def stamp_water(slip: BetSlip, data_dir: Path | str, *, ahead_yuan: int = 0) -> None:
    """定下这张票是不是水下买的（`slip.underwater`）：下单那个月的实质净额，不算这张票自己；
    `ahead_yuan`＝同组里先买的、还没登记的注金。已登记的实票沿用当时定的，不追溯。"""
    from nutmeg.decision.account import is_pending, settled_rows
    from nutmeg.decision.precheck import month_brake

    old = _registered(slip.slip_id, data_dir)
    if period_of(slip, data_dir) is None and not _pool_jczq(slip):
        slip.underwater = False
        return
    if old is not None and old.purchased and old.channel == slip.channel:
        slip.underwater = old.underwater
        return
    state = month_brake(Path(data_dir), slip.placed_at)
    own = (old.stake_yuan if old is not None and old.purchased
           and str(old.placed_at)[:7] == state["month"]
           and is_pending(settled_rows(Path(data_dir)).get(old.slip_id)) else 0)
    slip.underwater = state["effective_net"] + own - ahead_yuan <= -state["stop_loss"]


def water_line(slip: BetSlip, book: Book | None) -> str | None:
    """水下的破例一行：玩法不对或放不下；不是水下、或在 ¥500 之内 → None。"""
    if not slip.underwater or (book is not None and book.is_free(slip)):
        return None
    if _pool_jczq(slip):
        return (f"⛔月池已用完：{water_rule(slip.placed_at)}；这张竞彩 ¥{slip.stake_yuan:,}，"
                "竞彩停到月底 → 要买就整张记破例（宪法 §4）")
    if book is None:
        return None
    why = (f"还能买 ¥{book.water_left:,}，放不下" if slip.channel in WATER_CHANNELS
           else "这个玩法只出纸面")
    head = "月池已用完" if book.new else "水下"
    return (f"⛔{head}：{water_rule(slip.placed_at)}；这张{CHANNEL_ZH[slip.channel]} "
            f"¥{slip.stake_yuan:,}，{why} →  要买就整张记破例（宪法 §4）")


def over_line(slip: BetSlip, book: Book | None) -> str | None:
    """2027-01-01 起：放不进自己那一份的票整张记破例的一行；月池用完的看 `water_line`。"""
    if book is None or not book.new or slip.underwater or book.is_free(slip):
        return None
    main = slip.channel in ZUCAI_CHANNELS
    name, cap = ("任九加胜负彩", MAIN_YUAN) if main else ("进球彩加半全场", POOL_YUAN)
    return (f"⛔本期上限：{book.period.label} {name}合计 ≤¥{cap:,}，已占 ¥{book.used(main):,}，"
            f"这张 ¥{slip.stake_yuan:,} 放不下 → 要买就整张记破例（宪法 §4）")


def water_view(slip: BetSlip, data_dir: Path | str) -> dict | None:
    """登记区用：{fits, text}。2027-01-01 起每张都给（额度内自动算）；之前只在水下给，
    不是水下 → None（由人标自由票）。"""
    book = book_for(slip, data_dir)
    if book is not None and book.new:
        return {"fits": book.is_free(slip),
                "text": book.text + "；" + ("额度内审票只显示、不拦" if book.is_free(slip) else
                        (water_line(slip, book) or over_line(slip, book)).removeprefix("⛔"))}
    if book is None or not slip.underwater:
        return None
    return {"fits": book.is_free(slip), "text": water_line(slip, book) or book.text}


def _registered(slip_id: str, data_dir: Path | str) -> BetSlip | None:
    return next((s for s in load_slips(data_dir) if s.slip_id == slip_id), None)


def mark_deadline(slip: BetSlip, data_dir: Path | str) -> datetime:
    """标记最晚到票内最早开球；查不到开球就到停售那天结束。"""
    if (kick := parse_bj(first_kickoff(slip, data_dir))) is not None:
        return kick
    if slip.channel in POOL_CHANNELS:
        kicks = [k for m in _paper(slip, Path(data_dir)).get("matches") or []
                 if isinstance(m, dict) and (k := parse_bj(m.get("kickoff"))) is not None]
        if kicks:
            return min(kicks)
    return aware(f"{sale_day(slip, data_dir)}T23:59:59")


def _check_time(slip: BetSlip, data_dir: Path | str, at: datetime, what: str) -> None:
    if at >= (limit := mark_deadline(slip, data_dir)):
        raise BetslipError(f"{slip.slip_id} {what}：要在票内最早开球（{limit:%m-%d %H:%M}）之前定，"
                           f"现在给的时刻是 {at:%m-%d %H:%M}；到开球还没定的按常规票记")


def settle_mark(slip: BetSlip, data_dir: Path | str, *, said_at: str = "",
                now: datetime | None = None, carry: bool = True) -> None:
    """登记前定下自由票标记，写进 `slip.free / free_at`；不合条件抛 `BetslipError`，不写盘。

    同票号重登记没带标记：沿用原标记与原时刻（`carry=False`＝明确取消，也要在开球前）。
    `said_at`＝Jun 说这话的时刻（票常在第二天才补登记），不能晚于现在。"""
    now = now or _now()
    old = _registered(slip.slip_id, data_dir)
    stamp_water(slip, data_dir)
    if pool_rules(slip.placed_at):
        if slip.free and (why := refusal(slip, data_dir)):
            raise BetslipError(f"{slip.slip_id} 不能标自由票：{why}。"
                               "要登记就去掉自由票标记，按常规票记")
        same = (old is not None and old.purchased and pool_rules(old.placed_at)
                and (old.channel, old.issue, old.stake_yuan)
                == (slip.channel, slip.issue, slip.stake_yuan))
        slip.registered_at = old.registered_at if same else ""      # 同一张票重登记：照当时定的
        slip.free, slip.free_at = (old.free, old.free_at) if same else (False, "")
        book = book_for(slip, data_dir) if slip.purchased else None
        if not same and book is not None and book.is_free(slip):
            slip.free, slip.free_at = True, now.isoformat(timespec="seconds")
        return
    was = old is not None and old.free and old.channel == slip.channel
    if said_at and (parse_bj(said_at) is None or parse_bj(said_at) > now):
        raise BetslipError(f"--free-said-at `{said_at}` 不是一个已经过去的时刻（YYYY-MM-DD HH:MM）")
    if said_at and len(said_at.strip()) <= 10:
        raise BetslipError("--free-said-at 要写到时刻（YYYY-MM-DD HH:MM），只写日期分不出开球前后")
    at = parse_bj(said_at) or now
    if carry and was and slip.purchased:
        slip.free = True
    if was and not carry:
        _check_time(slip, data_dir, at, "取消自由票")
    if slip.free:
        if why := refusal(slip, data_dir):
            raise BetslipError(f"{slip.slip_id} 不能标自由票：{why}。"
                               "要登记就去掉自由票标记，按常规票记")
        if not was:
            _check_time(slip, data_dir, at, "标自由票")
    slip.free_at = "" if not slip.free else old.free_at if was else at.isoformat(timespec="seconds")
    # 半全场的自由票写在备注里，同样要在开球前定
    before = [x for x in _notes(old) if x[0]] if old is not None else []
    if [x for x in _notes(slip) if x[0]] != before:
        _check_time(slip, data_dir, at, "改半全场自由票备注")


def note_warning(slip: BetSlip, data_dir: Path | str) -> str | None:
    """半全场备注写在不算数的票上（竞彩、试玩、起始期之前）→ 一行提醒。"""
    if not _notes(slip) or (slip.purchased and period_of(slip, data_dir)):
        return None
    return "⚠️半全场备注没有计入：只认写在同一期按期玩法实票上的（27001 期起）"


def channel_notes(slip: BetSlip, data_dir: Path | str, book: Book | None) -> list[str]:
    """登记时多报的几行：备注没计入、备注与登记的票是不是同一张、半全场停售日有没有查到。"""
    out = [x for x in [note_warning(slip, data_dir)] if x]
    if book is None:
        return out
    if slip.channel == BQC_CHANNEL and not _known_sale_day(slip, Path(data_dir)):
        out.append(f"⚠️半全场 {bqc_issue_no(slip.issue)} 的停售日没查到，先按下单日算哪一期；"
                   "在售时跑一次 `nutmeg bqc insale --save` 再重登记")
    if slip.channel != BQC_CHANNEL and not _notes(slip):
        return out
    out += [f"备注 BQC{'自由' if free else ''}:{yuan}（{host.slip_id}）与登记的半全场票是同一笔，"
            "只按登记的票算一次；自由票标记也以登记的票为准" for host, free, yuan in book.covered]
    if any(s.channel == BQC_CHANNEL for s in book.slips):
        out += [f"⚠️备注 BQC{'自由' if x.marked else ''}:{x.stake}（{x.slip.slip_id}）和登记的"
                "半全场票对不上金额，当成另一张照计；其实是同一张就重登记那张票、去掉备注"
                for x in book.items if x.noted]
    return out


# ---------- 账房与页面 ----------

def month_split(data_dir: Path | str, month: str) -> dict:
    """`month`（下单月）里按期玩法的实票分两堆 {free, regular}，两堆加起来就是实购；
    bqc＝只记在备注里的半全场金额，进不了净额，单列；over＝合计超过 ¥1,024 的期 [(哪一期, 超多少)]——
    常规票先买、自由票后买时，超的部分在登记那一刻记不到码，靠这里看见；
    broke＝记破例的 [(票号, 玩法, 注金)]，进球彩、半全场没有审票记录，也靠这里看见；2027-01-01 起
    放不进一期上限的、月池用完后买的竞彩也在里面，over 只剩旧规则的票用。"""
    out: dict = {"free": [], "regular": [], "bqc": 0, "over": [], "broke": []}
    for book in books(data_dir).values():
        old = [x for x in book.items if not x.new]
        if (total := sum(x.stake for x in old)) > OLD_PERIOD_YUAN and any(
                str(x.slip.placed_at)[:7] == month for x in old):
            out["over"].append((book.period.issue or book.period.key[4:], total - OLD_PERIOD_YUAN))
        for x in book.items:
            if str(x.slip.placed_at)[:7] != month:
                continue
            if x.broke:
                out["broke"].append((x.slip.slip_id, CHANNEL_ZH[x.channel], x.stake))
            if x.noted:
                out["bqc"] += x.stake
            else:
                out["free" if x.fits else "regular"].append(x.slip)
    out["broke"] += [(s.slip_id, CHANNEL_ZH[s.channel], s.stake_yuan) for s in load_slips(data_dir)
                     if _pool_jczq(s) and s.underwater and str(s.placed_at)[:7] == month]
    return out


def money_view(data_dir: Path | str, issue: str, *, now: datetime | None = None) -> dict | None:
    """分析包「钱的状态」：停售那个月的净额与止损、刹车、额度与合计。起始期之前 → None。
    停售在下个月而今天还在这个月时另给 `buy_month`：越没越线按下单那个月算。"""
    from nutmeg.decision.account import month_budget
    from nutmeg.decision.precheck import month_brake

    if not str(issue).isdigit() or int(issue) < FROM_ISSUE:
        return None
    root, now = Path(data_dir), now or _now()
    today = now.astimezone(BJ).date().isoformat()
    day = ticket_day(str(issue), root) or today
    new = pool_rules(today)                       # 按今天下单读：12-31 看 27001 还是旧规则
    book = replace(books(root).get(str(issue)) or Book(Period(str(issue), str(issue)), ()), new=new)
    brake = shown_brake(root, str(issue), today) if new else issue_brake(root, str(issue))
    cap = PERIOD_YUAN if new else min(OLD_PERIOD_YUAN, brake["issue_yuan"]) if brake else (
        OLD_PERIOD_YUAN)
    months = [day[:7], *([today[:7]] if today[:7] < day[:7] else [])]
    return {"at": now.astimezone(BJ).isoformat(timespec="minutes"), "month": month_brake(root, day),
            "buy_month": month_brake(root, today) if today[:7] < day[:7] else None,
            "budget": [b for m in months if (b := month_budget(root, m, now=now))],
            "water_left": book.water_left, "pool": new, "period_cap": (
                PERIOD_YUAN if new else OLD_PERIOD_YUAN), "water_yuan": water_yuan(today),
            "shares": [{"name": n, "used": book.used(m), "left": book.left(m), "cap": c}
                       for n, m, c in (("任九和胜负彩", True, MAIN_YUAN),
                                       ("进球彩和半全场", False, POOL_YUAN))],
            "brake": brake, "cap": cap, "total": book.total, "free_used": book.free_used,
            "free_left": book.free_left, "regular_left": max(0, cap - book.total),
            "bought": [{"id": x.slip.slip_id, "channel": CHANNEL_ZH.get(x.channel, x.channel),
                        "stake": x.stake, "free": x.fits} for x in book.items]}
