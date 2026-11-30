"""路由规则（类 Super-agent S2，2026-11-17）：事件 × 线程状态卡 → 动作。纯函数
（S4 起两条慢路径规则会读 `agent/slow.json` 与预算文件，只读）。

动作只有两种：起作业（每条命令的前两段必须在 ALLOWED 里；登记在 ARG_SCHEMA 里的前缀整条 argv
精确匹配）、推一条消息（只推需要 Jun 动作的）。
下单、登记、签字、部署、改规则、装载定时器都不在白名单——路由永远做不了这些事
（`_check` 拦、测试守）。足彩线程：停售之后不起研究类作业；卡读不出（None）或没有截止时刻的卡
什么都不做。

全泳道（2026-11-19，规则表在 `docs/superpowers/plans/2026-11-19-super-agent-completion.md`
第三节）：竞彩线程按「当前业务日」判活（卡上有截止＝当日最后一场开球时再看它）——板面入库起研究、
研究作业跑完刷新并出判决页；足彩官方奖金入库后结账（官方赛果入库 + 复盘编码，任九单注读官方
奖金缓存，不读事件载荷）。固定钟点作业全部保留为兜底，新规则与它们并存时重复执行无害。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.agent.cards import Card, business_day
from nutmeg.agent.events import Event
from nutmeg.decision.bj_time import BJ, parse_bj

BASE_ALLOWED = frozenset({("research", "run"), ("research", "refresh"),
                          ("research", "fact-check"), ("judgment", "brief"),
                          # 全泳道（2026-11-19）：判决页、足彩官方赛果入库、复盘编码
                          ("research", "verdict"), ("zucai-official", "--issue"),
                          ("retro", "encode")})
# 前缀 → 整条 argv 的精确格式（逐段正则）；登记了的前缀不许多一个参数（S5，2026-11-17）：
# `packet draft` 进白名单后 `--manual`、`--mode live` 都不许带——档位只由 CLI 现读设置决定。
# 2026-11-19 新进白名单的三条都登记：`retro encode` 只许按期、必须带单注（`--date` 的竞彩编码
# 不在内）；`zucai-official` 的目录必须显式给绝对路径（默认是相对路径，会写进生产目录）
_ISSUE_RE = r"\d{5}"
_DAY_RE = r"\d{4}-\d{2}-\d{2}"
_PRIZE_RE = r"\d+(\.\d+)?"
ARG_SCHEMA: dict[tuple[str, str], tuple[str, ...]] = {
    ("packet", "draft"): ("packet", "draft", "--issue", _ISSUE_RE, "--data-dir", r"/.+"),
    ("research", "verdict"): ("research", "verdict", "--day", _DAY_RE, "--data-dir", r"/.+"),
    ("zucai-official", "--issue"): ("zucai-official", "--issue", _ISSUE_RE, "--zucai-dir",
                                    r"/.+"),
    ("retro", "encode"): ("retro", "encode", "--issue", _ISSUE_RE, "--prize-per-note",
                          _PRIZE_RE, "--data-dir", r"/.+"),
    # S5.3（2026-11-30）：批量提名只许跑本周；freeze 与 --by jun 的补跑永不进白名单
    ("rsi", "nominate"): ("rsi", "nominate", "run", "--week", r"\d{4}-W\d{2}", "--data-dir",
                          r"/.+"),
}
PACKET_DRAFT_HORIZON = timedelta(hours=3)
RESEARCH_HORIZON = timedelta(hours=36)
FACTCHECK_WINDOW = timedelta(hours=10)
ALERT_WINDOW = timedelta(hours=6)
# 慢路径（S4）：只有分诊规则能起 `agent triage`；分诊不能派分诊，前台派发也起不了它
SLOW = frozenset({("agent", "triage")})
SLOW_RULE = "triage_when_queued"


def job_key(rule: str, thread: str, now: datetime, *, slot: str = "") -> str:
    """作业键的唯一公式：路由规则与 `agent dispatch` 共用，同一件事在两条路上键相同。"""
    if rule == "research_when_priced":
        return f"research:{thread}:{slot}:{now.date()}"
    if rule == "refresh_after_research":
        return f"refresh:{thread}:{now:%Y-%m-%dT%H}"
    if rule == "factcheck_when_due":
        return f"factcheck:{thread}:{now:%Y-%m-%dT%H}"
    if rule == "jczq_research_when_board":
        return f"research:{thread}:{now:%Y-%m-%dT%H}"
    if rule == "jczq_verdict_when_ready":
        return f"verdict:{thread}:{now:%Y-%m-%dT%H}"
    if rule == "settle_when_prized":
        return f"settle:{thread}"
    raise KeyError(rule)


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
                   job_key("research_when_priced", e.thread, ctx.now,
                           slot=str(e.payload.get("slot"))),
                   (("research", "run", "--day", _pool_day(card), "--data-dir",
                     ctx.data_dir, "--jczq-dir", f"{ctx.data_dir}/jczq"),))]


def refresh_after_research(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """研究落盘且这一期研究已齐 → 刷新判读并出机器初稿（每小时最多一次）。"""
    if (e.topic != "research.done" or card is None or not e.thread.startswith("zucai:")
            or not _done(card, "研究") or _selling(card, ctx.now) is None):
        return []
    return [Action("refresh_after_research", e.thread,
                   job_key("refresh_after_research", e.thread, ctx.now),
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
        key = job_key("factcheck_when_due", e.thread, ctx.now)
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
    """看门狗说研究 / 核验没齐且可重试（S3）→ 起一次白名单作业；同类作业在跑、或已停售就不起。
    看门狗说结账迟到（2026-11-20）→ 把 `settle_when_prized` 那一对命令再起一次，条件相同
    （已停售、官方奖金 ✓、缓存里读得到单注）。每条提醒只重试一次（键＝提醒的键）。

    提醒是看门狗当时的读数：路由读到它时这一步已经就位（路由停过一阵、或正常流程补上了）
    就不再起——2026-11-17 沙盒演练里，三小时前的核验提醒在核验齐了之后还起了一次重试。"""
    if (e.topic != "watchdog.alert" or not e.payload.get("retry") or card is None
            or not e.thread.startswith("zucai:")):
        return []
    kind = e.payload.get("kind")
    if kind == "settle_late":
        if _done(card, "结账") or ctx.busy & {"settle_when_prized", "retry_after_watchdog"}:
            return []
        commands = _settle_commands(e.thread, card, ctx)
        return [Action("retry_after_watchdog", e.thread, f"retry:{e.payload.get('key')}",
                       commands)] if commands else []
    if _selling(card, ctx.now) is None:
        return []
    if kind == "research_late":
        if _done(card, "研究") or ctx.busy & {"research_when_priced", "retry_after_watchdog"}:
            return []
        argv = ("research", "run", "--day", _pool_day(card), "--data-dir", ctx.data_dir,
                "--jczq-dir", f"{ctx.data_dir}/jczq")
    elif kind == "factcheck_late":
        if _done(card, "核验") or ctx.busy & {"factcheck_when_due", "retry_after_watchdog"}:
            return []
        argv = ("research", "fact-check", "--issue", _issue(e.thread), "--data-dir", ctx.data_dir)
    else:
        return []
    return [Action("retry_after_watchdog", e.thread, f"retry:{e.payload.get('key')}", (argv,))]


def _jczq_day(thread: str, card: Card | None, now: datetime) -> str | None:
    """竞彩线程还活着 → 板面日；否则 None。活着＝是当前业务日（凌晨 7 点前仍算前一天的板）
    或今天的日历日，且卡上有截止（当日最后一场开球）时还没过。"""
    kind, _, day = thread.partition(":")
    if kind != "jczq" or card is None or not re.fullmatch(_DAY_RE, day):
        return None
    if day not in (business_day(now), now.astimezone(BJ).date().isoformat()):
        return None
    left = _left(card, now)
    return None if left is not None and left <= timedelta(0) else day


def jczq_research_when_board(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """竞彩板面入库（内核桥的判读草稿事件）、研究没齐 → 起研究，每小时最多一次。

    板面随时会加场（17:15 临场刷板）：固定的 10:00 / 16:30 研究覆盖不到的，此前靠每小时巡检的
    研究义务，入板到整点之间开球的场来不及。`research run` 自己跳过已有研究与已开球的场；
    与足彩研究撞在同一天时由当日锁挡住（后到的空跑、退出 0）。"""
    day = _jczq_day(e.thread, card, ctx.now)
    if (e.topic != "read.drafted" or day is None or not _done(card, "板面")
            or _done(card, "研究") or "jczq_research_when_board" in ctx.busy):
        return []
    return [Action("jczq_research_when_board", e.thread,
                   job_key("jczq_research_when_board", e.thread, ctx.now),
                   (("research", "run", "--day", day, "--data-dir", ctx.data_dir,
                     "--jczq-dir", f"{ctx.data_dir}/jczq"),))]


def jczq_verdict_when_ready(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """路由起的竞彩研究跑完 → 刷新判读并出判决页；别处刷新过、研究齐了还没有判决页 → 只出页。
    一小时最多一次。

    第一支接自己那条研究作业的结局（不管研究齐没齐：没齐的场下一轮板面事件再补），比研究落盘
    事件晚一轮——有足彩期同日截止时，足彩那条 `refresh_after_research` 先在研究落盘那一轮刷新，
    这里晚 30 秒再刷，不会两个刷新同时写；它还在跑就让开，等它带出的判读草稿事件走第二支。"""
    day = _jczq_day(e.thread, card, ctx.now)
    if day is None or not _done(card, "板面") or "jczq_verdict_when_ready" in ctx.busy:
        return []
    verdict = ("research", "verdict", "--day", day, "--data-dir", ctx.data_dir)
    if e.topic == "agent.job.ok" and e.payload.get("rule") == "jczq_research_when_board":
        if "refresh_after_research" in ctx.busy:
            return []
        commands = (("research", "refresh", "--day", day, "--data-dir", ctx.data_dir), verdict)
    elif e.topic == "read.drafted" and _done(card, "研究") and not _done(card, "判决页"):
        commands = (verdict,)
    else:
        return []
    return [Action("jczq_verdict_when_ready", e.thread,
                   job_key("jczq_verdict_when_ready", e.thread, ctx.now), commands)]


def _renjiu_prize(data_dir: str, issue: str) -> str | None:
    """官方奖金缓存里这一期的任九单注（元）；读不出、不是正数 → None。
    结账的钱数只认这份缓存（与状态卡「官方奖金」同源），不认事件载荷。"""
    from nutmeg.decision.retro_encoder import renjiu_prize

    amount = renjiu_prize(Path(data_dir), issue)
    text = repr(round(amount, 2)) if amount is not None else ""
    return text if re.fullmatch(_PRIZE_RE, text) else None


def _settle_commands(thread: str, card: Card, ctx: Context) -> tuple[tuple[str, ...], ...] | None:
    """结账的一对命令（官方赛果入库 → 复盘编码）；没停售、卡上官方奖金没出、缓存里读不到
    任九单注 → None。头一次（`settle_when_prized`）与看门狗重试共用，命令逐字相同。"""
    left = _left(card, ctx.now)
    if left is None or left > timedelta(0) or not _done(card, "官方奖金"):
        return None
    issue = _issue(thread)
    prize = _renjiu_prize(ctx.data_dir, issue)
    if prize is None:
        return None
    return (("zucai-official", "--issue", issue, "--zucai-dir", f"{ctx.data_dir}/zucai"),
            ("retro", "encode", "--issue", issue, "--prize-per-note", prize,
             "--data-dir", ctx.data_dir))


def settle_when_prized(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """足彩官方奖金入库、已停售 → 结账：官方赛果入库，再把实票结果编码进记分牌（每期一次）。

    两条命令都幂等（开奖串按官方原样写、记分牌按期覆盖事实字段并保留人写的字段），会话里
    再手工跑一遍无害。结了账，下一期的止损余量与刹车档才不用按待结票估。这一次没成
    （状态卡「结账」仍是 ✗）由看门狗的「结账迟到」交 `retry_after_watchdog` 再起一次。"""
    if (e.topic != "zucai.prizes.official" or card is None or not e.thread.startswith("zucai:")
            or "settle_when_prized" in ctx.busy):
        return []
    commands = _settle_commands(e.thread, card, ctx)
    if commands is None:
        return []
    return [Action("settle_when_prized", e.thread, job_key("settle_when_prized", e.thread, ctx.now),
                   commands)]


def triage_when_queued(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """慢路径（S4）：三类事件、分类开着、合格 → 起一次性分诊作业（键＝事件序号）。
    闸门（预算 / 降级）在分诊进程里判：闸门不过就按卡兜底，不调模型。"""
    from nutmeg.agent import slow, triage

    if e.topic not in triage.KINDS or not slow.enabled(ctx.data_dir, triage.CLASS_OF[e.topic]):
        return []
    if not triage.eligible(e, card, ctx.now):
        return []
    return [Action(SLOW_RULE, e.thread, f"triage:{e.sequence}",
                   (("agent", "triage", "--seq", str(e.sequence), "--data-dir", ctx.data_dir),))]


def _dispatch_outcome(e: Event, card: Card | None,
                      ctx: Context) -> tuple[Action | None, str | None]:
    """派发请求在路由侧复核 →（会起的动作, 拒绝原因）；不是派发请求 → (None, None)。"""
    if e.topic != "agent.dispatch.requested":
        return None, None
    from nutmeg.agent import budget, slow
    from nutmeg.agent.dispatch import VERBS, DispatchError, build

    if not slow.enabled(ctx.data_dir, "dispatch"):
        return None, "派发没开（慢路径开关没有 dispatch 分类）"
    verb = str(e.payload.get("verb"))
    spec = VERBS.get(verb)
    if spec is not None and spec.model_calls:
        down = budget.model_down(ctx.data_dir, now=ctx.now)
        if down:
            return None, f"降级中（{budget.REASONS.get(down, down)}）：会调模型的动作先不起"
    try:
        return build(verb, e.thread, card=card, ctx=ctx), None
    except DispatchError as exc:
        return None, str(exc)


def dispatch_requested(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """派发请求在路由侧复核：重新 build（白名单、线程、卡片状态、同类在跑），伪造的事件起不了作业；
    请求之后才降级（登录失效 / 额度用尽）的，会调模型的动作路由侧也不起。"""
    action, _ = _dispatch_outcome(e, card, ctx)
    return [action] if action is not None else []


def dispatch_refusal(e: Event, card: Card | None, ctx: Context) -> str | None:
    """这条派发请求复核不过的原因（过了、或不是派发请求 → None）。规则本身不写账：
    路由拿它记 `agent.dispatch.rejected`（2026-11-19，此前拒绝是静默的）。"""
    return _dispatch_outcome(e, card, ctx)[1]


def draft_packet_when_ready(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """S5.1：研究齐、核验完、还没有过检的包、离停售 >3 小时 → 起一份草稿（每期每日一次）。
    只在起草员开关不为 off 时注册；档位由 CLI 现读设置决定，argv 不带档位。"""
    triggers = (e.topic == "factcheck.done"
                or (e.topic == "agent.job.ok" and e.payload.get("rule") == "factcheck_when_due")
                or (e.topic == "agent.timer" and e.payload.get("kind") == "packet_draft_due"))
    if not triggers or card is None or not e.thread.startswith("zucai:"):
        return []
    left = _selling(card, ctx.now)
    if left is None or left <= PACKET_DRAFT_HORIZON:
        return []
    if not (_done(card, "研究") and _done(card, "核验")) or _done(card, "分析包"):
        return []
    if "draft_packet_when_ready" in ctx.busy:
        return []
    return [Action("draft_packet_when_ready", e.thread,
                   f"packet:{e.thread}:{ctx.now.date()}",
                   (("packet", "draft", "--issue", _issue(e.thread), "--data-dir",
                     ctx.data_dir),))]


def nominate_weekly(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """S5.3：周一 03:00 的业务日历定时器 → 跑本周一批预筛提名（只在提名开关开着时注册）。
    CLI 再查一次 `--week` 等于运行时的本周，路由时钟跨周也补跑不了别的周。"""
    if e.topic != "agent.timer" or e.payload.get("kind") != "nominate_due":
        return []
    if "nominate_weekly" in ctx.busy:
        return []
    year, week, _ = ctx.now.isocalendar()
    tag = f"{year}-W{week:02d}"
    return [Action("nominate_weekly", e.thread, f"nominate:{tag}",
                   (("rsi", "nominate", "run", "--week", tag, "--data-dir", ctx.data_dir),))]


BASE_RULES = (research_when_priced, refresh_after_research, factcheck_when_due,
              alert_anchor_contradiction, settle_when_prized, retro_ready, retry_after_watchdog,
              jczq_research_when_board, jczq_verdict_when_ready, triage_when_queued,
              dispatch_requested)


def registry(drafter_on: bool, nominate_on: bool = False) -> tuple[frozenset, tuple]:
    """白名单与规则表：起草员开关不为 off 才多 `packet draft` 与 `draft_packet_when_ready`；
    提名开关开着才多 `rsi nominate`（只认 run 本周的精确 argv）与 `nominate_weekly`。"""
    allowed = (BASE_ALLOWED | ({("packet", "draft")} if drafter_on else frozenset())
               | ({("rsi", "nominate")} if nominate_on else frozenset()))
    table = (BASE_RULES + ((draft_packet_when_ready,) if drafter_on else ())
             + ((nominate_weekly,) if nominate_on else ()))
    return frozenset(allowed), table


def _drafter_on() -> bool:
    """模块加载时读一次（路由进程启动时）；CLI 运行时再现读一次取较低档。"""
    from nutmeg.config.settings import AppSettings

    return AppSettings().agent_packet_drafter != "off"


def _nominate_on() -> bool:
    from nutmeg.config.settings import AppSettings

    return bool(AppSettings().agent_nominate)


ALLOWED, RULES = registry(_drafter_on(), _nominate_on())
RULE_NAMES = frozenset(rule.__name__ for rule in RULES)


def _argv_ok(argv, allowed: frozenset) -> bool:
    head = tuple(argv[:2])
    if head not in allowed:
        return False
    schema = ARG_SCHEMA.get(head)
    return schema is None or (len(argv) == len(schema) and all(
        re.fullmatch(p, str(a)) for p, a in zip(schema, argv, strict=True)))


def _check(action: Action) -> Action:
    allowed = ALLOWED | SLOW if action.rule == SLOW_RULE else ALLOWED
    for argv in action.commands:
        if not _argv_ok(argv, allowed):
            raise ValueError(f"动作不在白名单：{' '.join(map(str, argv))}（{action.rule}）")
    return action


def evaluate(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    return [_check(action) for rule in RULES for action in rule(e, card, ctx)]
