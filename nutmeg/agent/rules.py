"""路由规则（类 Super-agent S2，2026-11-17）：事件 × 线程状态卡 → 动作。纯函数。

动作只有两种：起作业（每条命令的前两段必须在 ALLOWED 里）、推一条消息（只推需要 Jun 动作的）。
下单、登记、签字、部署、改规则、装载定时器都不在白名单——路由永远做不了这些事
（`_check` 拦、测试守）。停售之后不起任何作业；卡读不出（None）或没有截止时刻的卡什么都不做。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from nutmeg.agent.cards import Card
from nutmeg.agent.events import Event
from nutmeg.decision.bj_time import parse_bj

ALLOWED = frozenset({("research", "run"), ("research", "refresh"), ("research", "fact-check"),
                     ("judgment", "brief")})
RESEARCH_HORIZON = timedelta(hours=36)
FACTCHECK_WINDOW = timedelta(hours=10)
ALERT_WINDOW = timedelta(hours=6)


@dataclass(frozen=True)
class Action:
    rule: str
    thread: str
    key: str
    commands: tuple[tuple[str, ...], ...] = ()
    text: str = ""


@dataclass(frozen=True)
class Context:
    data_dir: str
    now: datetime
    busy: frozenset


def _left(card: Card | None, now: datetime) -> timedelta | None:
    """离停售还有多久；没有卡、没有截止时刻 → None。"""
    deadline = parse_bj(card.deadline) if card and card.deadline else None
    return None if deadline is None else deadline - now


def _selling(card: Card | None, now: datetime) -> timedelta | None:
    """还在售 → 离停售多久；否则 None。"""
    left = _left(card, now)
    return left if left is not None and left > timedelta(0) else None


def _done(card: Card, name: str) -> bool:
    return next((ok for step, ok, _ in card.steps if step == name), False)


def _issue(thread: str) -> str:
    return thread.split(":", 1)[1]


def _pool_day(card: Card) -> str:
    """`research run/refresh --day` 取期次的截止日（并集池 `closing_issues` 按它取期）。"""
    return str(card.deadline)[:10]


def research_when_priced(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """备料落盘、研究没齐、离停售 ≤36 小时 → 起研究（同类研究在跑就不再起）。"""
    if (e.topic != "zucai.prep" or card is None or not e.thread.startswith("zucai:")
            or _done(card, "研究")):
        return []
    left = _selling(card, ctx.now)
    if left is None or left > RESEARCH_HORIZON or "research_when_priced" in ctx.busy:
        return []
    # --jczq-dir 必须显式给：默认是相对路径，作业在仓库根下跑会落到生产竞彩目录
    return [Action("research_when_priced", e.thread,
                   f"research:{e.thread}:{e.payload.get('slot')}:{ctx.now.date()}",
                   (("research", "run", "--day", _pool_day(card), "--data-dir",
                     ctx.data_dir, "--jczq-dir", f"{ctx.data_dir}/jczq"),))]


def refresh_after_research(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """研究落盘且这一期研究已齐 → 刷新判读并出机器初稿（每小时最多一次）。"""
    if (e.topic != "research.done" or card is None or not e.thread.startswith("zucai:")
            or not _done(card, "研究") or _selling(card, ctx.now) is None):
        return []
    return [Action("refresh_after_research", e.thread, f"refresh:{e.thread}:{ctx.now:%Y-%m-%dT%H}",
                   (("research", "refresh", "--day", _pool_day(card), "--data-dir",
                     ctx.data_dir),
                    ("judgment", "brief", "--issue", _issue(e.thread), "--write", "--data-dir",
                     ctx.data_dir)))]


def factcheck_when_due(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """截止前 10 小时的定时器、或这之后才落盘的研究 → 核验（停售后不核）。

    定时器每小时最多一次，且已有核验在跑就不起（在跑那份会核全部没核过的研究）；
    晚到的研究每份落盘事件各起一次（键带事件号），在跑也照起——不然这一小时里后落盘的
    研究就没人核了。不重复花钱靠 `research fact-check` 的期次锁：后到的等前一份跑完，
    再按边车只核没核过的。"""
    if card is None or not e.thread.startswith("zucai:"):
        return []
    left = _selling(card, ctx.now)
    if left is None:
        return []
    if e.topic == "agent.timer" and e.payload.get("kind") == "factcheck_due":
        if "factcheck_when_due" in ctx.busy:
            return []
        key = f"factcheck:{e.thread}:{ctx.now:%Y-%m-%dT%H}"
    elif e.topic == "research.done" and left <= FACTCHECK_WINDOW:
        key = f"factcheck:{e.thread}:{e.payload.get('file')}#{e.sequence}"
    else:
        return []
    return [Action("factcheck_when_due", e.thread, key,
                   (("research", "fact-check", "--issue", _issue(e.thread), "--data-dir",
                     ctx.data_dir),))]


def alert_anchor_contradiction(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """锚方有反证、离停售 ≤6 小时 → 推一条（更早的只进状态卡）。"""
    anchor = e.payload.get("anchor")
    if (e.topic != "factcheck.done" or card is None or not e.thread.startswith("zucai:")
            or anchor not in ("home", "away")):
        return []
    hits = [h for h in e.payload.get("contradicted") or [] if h.get("side") == anchor]
    left = _selling(card, ctx.now)
    if not hits or left is None or left > ALERT_WINDOW:
        return []
    match = str(e.payload.get("file", "")).split("research-", 1)[-1].removesuffix(".json")
    text = (f"{card.title} {match} 锚方有反证（离停售 {left.total_seconds() / 3600:.1f} 小时）："
            + "；".join(str(h.get("claim")) for h in hits[:2])
            + f"。先看原句再改，只降不升（nutmeg research fact-flags --issue {_issue(e.thread)}）")
    return [Action("alert_anchor_contradiction", e.thread, f"alert:{e.thread}:{match}", text=text)]


def retro_ready(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """官方奖金出了、有分析包、复盘还没写 → 推一条提醒。"""
    if (e.topic != "zucai.prizes.official" or card is None or not e.thread.startswith("zucai:")
            or _done(card, "复盘") or not card.refs):
        return []
    issue = _issue(e.thread)
    return [Action("retro_ready", e.thread, f"retro:{e.thread}",
                   text=f"{card.title} 官方奖金已出，可以结账并写复盘 §5"
                        f"（/zucai-packet {issue} retro）")]


def retry_after_watchdog(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """看门狗说研究 / 核验没齐且可重试（S3）→ 起一次白名单作业；同类作业在跑、或已停售就不起。"""
    if (e.topic != "watchdog.alert" or not e.payload.get("retry") or card is None
            or not e.thread.startswith("zucai:") or _selling(card, ctx.now) is None):
        return []
    kind = e.payload.get("kind")
    if kind == "research_late":
        if ctx.busy & {"research_when_priced", "retry_after_watchdog"}:
            return []
        argv = ("research", "run", "--day", _pool_day(card), "--data-dir", ctx.data_dir,
                "--jczq-dir", f"{ctx.data_dir}/jczq")
    elif kind == "factcheck_late":
        if ctx.busy & {"factcheck_when_due", "retry_after_watchdog"}:
            return []
        argv = ("research", "fact-check", "--issue", _issue(e.thread), "--data-dir", ctx.data_dir)
    else:
        return []
    return [Action("retry_after_watchdog", e.thread, f"retry:{e.payload.get('key')}", (argv,))]


RULES = (research_when_priced, refresh_after_research, factcheck_when_due,
         alert_anchor_contradiction, retro_ready, retry_after_watchdog)
RULE_NAMES = frozenset(rule.__name__ for rule in RULES)


def _check(action: Action) -> Action:
    for argv in action.commands:
        if tuple(argv[:2]) not in ALLOWED:
            raise ValueError(f"动作不在白名单：{' '.join(argv[:2])}（{action.rule}）")
    return action


def evaluate(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    return [_check(action) for rule in RULES for action in rule(e, card, ctx)]
