"""白名单派发（类 Super-agent S4）：自然语言请求变成作业的唯一一条路。

调用方（人、前台 LLM、分诊员）只能给「动词 + 线程」，argv 全由这里生成——没人能塞
--budget / --concurrency / --all / --data-dir。动作是 S2 路由规则会做的同一件事，键由
`rules.job_key` 生成，命令前两段必须在 `rules.ALLOWED` 里。`request` 只往事件账写一条
`agent.dispatch.requested`，不起进程；路由的 `dispatch_requested` 规则再走一遍 `build`
才起作业（路由仍是唯一起作业的进程）。重研、签字、出票、登记、部署、装载都不在动词表里。

已知局限：refresh / fact-check 的键按小时分桶，下一个小时再派会再跑一次——靠卡片状态
（核验已完成就拒）、「同类作业在跑就拒」与每个北京日最多 DISPATCH_PER_DAY 条请求挡住
（三个动词都会调模型：研究 / 核验直接调，refresh 后的 judgment brief 走逻辑层）；
research-run 的键带 slot=dispatch，同一期同一天只能派一次，研究本身也跳过已研究的场。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.agent import rules

THREAD_RE = re.compile(r"zucai:\d{5}")
DISPATCH_PER_DAY = 4            # 所有来源（人、前台、分诊）合计；分诊自己的调用另有预算


class DispatchError(ValueError):
    """派不了：理由是给人看的中文。"""


@dataclass(frozen=True)
class Spec:
    rule: str
    model_calls: bool
    busy_with: frozenset
    needs_done: str | None
    refuse_done: str | None
    desc: str


VERBS: dict[str, Spec] = {
    "research-run": Spec("research_when_priced", True,
                         frozenset({"research_when_priced", "retry_after_watchdog"}),
                         None, "研究", "补跑本期还没研究的场（已研究的跳过）"),
    "refresh": Spec("refresh_after_research", True, frozenset({"refresh_after_research"}),
                    "研究", None, "研究齐后刷新判读并重出初稿"),
    "fact-check": Spec("factcheck_when_due", True,
                       frozenset({"factcheck_when_due", "retry_after_watchdog"}),
                       None, "核验", "核验本期承重事实"),
}


def _commands(verb: str, thread: str, card, data_dir: str) -> tuple[tuple[str, ...], ...]:
    """与 rules.research_when_priced / refresh_after_research / factcheck_when_due 逐字相同
    （测试钉住）。--jczq-dir 必须显式给：默认是相对路径，作业在仓库根下跑会写进生产竞彩目录。"""
    day, issue = str(card.deadline)[:10], thread.split(":", 1)[1]
    if verb == "research-run":
        return (("research", "run", "--day", day, "--data-dir", data_dir,
                 "--jczq-dir", f"{data_dir}/jczq"),)
    if verb == "refresh":
        return (("research", "refresh", "--day", day, "--data-dir", data_dir),
                ("judgment", "brief", "--issue", issue, "--write", "--data-dir", data_dir))
    return (("research", "fact-check", "--issue", issue, "--data-dir", data_dir),)


def build(verb: str, thread: str, *, card, ctx: rules.Context) -> rules.Action:
    spec = VERBS.get(verb)
    if spec is None:
        raise DispatchError(f"不在白名单：{verb!r}（可派：{'、'.join(VERBS)}；"
                            "重研、签字、出票、登记、部署都不在）")
    if not isinstance(thread, str) or not THREAD_RE.fullmatch(thread):
        raise DispatchError(f"线程键不合法：{thread!r}（只收 zucai:<五位期号>）")
    if card is None or not card.deadline:
        raise DispatchError(f"{thread} 没有状态卡或截止时刻")
    left = rules._left(card, ctx.now)
    if left is None or left <= timedelta(0):
        raise DispatchError(f"{card.title} 已停售")
    if spec.needs_done and not rules._done(card, spec.needs_done):
        raise DispatchError(f"{card.title} {spec.needs_done}还没齐，不能 {verb}")
    if spec.refuse_done and rules._done(card, spec.refuse_done):
        raise DispatchError(f"{card.title} {spec.refuse_done}已完成"
                            "（重研不在白名单，要重研请起提案）")
    if ctx.busy & spec.busy_with:
        raise DispatchError(f"同类作业在跑：{'、'.join(sorted(ctx.busy & spec.busy_with))}")
    slot = "dispatch" if spec.rule == "research_when_priced" else ""
    action = rules.Action(spec.rule, thread, rules.job_key(spec.rule, thread, ctx.now, slot=slot),
                          _commands(verb, thread, card, ctx.data_dir))
    return rules._check(action)


def requested_today(data_dir, now: datetime) -> int:
    """今天（北京日，按请求里记的 at）已记下的派发请求条数。只读。"""
    from nutmeg.agent import events

    day = now.date().isoformat()
    return sum(1 for e in events.recent(data_dir, "agent.dispatch.requested", limit=200)
               if str(e.payload.get("at") or "")[:10] == day)


def request(data_dir, verb: str, thread: str, *, origin: str, now: datetime,
            dry_run: bool = False) -> rules.Action:
    """校验后写 agent.dispatch.requested（去重键＝作业键）→ 会起的动作；不起进程。"""
    from nutmeg.agent import budget, events, jobs, slow
    from nutmeg.agent.cards import card_for

    if not dry_run and not slow.enabled(data_dir, "dispatch"):
        raise DispatchError("派发没开（慢路径开关没有 dispatch 分类）；现在只能 --dry-run")
    spec = VERBS.get(verb)
    if spec is not None and spec.model_calls and not dry_run:
        down = budget.model_down(data_dir, now=now)
        if down:
            raise DispatchError(f"降级中（{budget.REASONS.get(down, down)}）：会调模型的动作先不派")
    busy = frozenset(j.rule for j in jobs.running(data_dir))
    ok_thread = isinstance(thread, str) and THREAD_RE.fullmatch(thread)
    card = card_for(data_dir, thread, now=now) if ok_thread else None
    root = str(Path(data_dir).absolute())        # 与路由一致：作业在仓库根下跑，数据目录给绝对路径
    action = build(verb, thread, card=card, ctx=rules.Context(root, now, busy))
    if not dry_run:
        if events.has_key(data_dir, f"dispatch:{action.key}"):
            return action                              # 同键已请求过：不重记、不占当日名额
        if requested_today(data_dir, now) >= DISPATCH_PER_DAY:
            raise DispatchError(f"今天已派 {DISPATCH_PER_DAY} 条，明天再派（或让 Jun 直接跑命令）")
        try:                     # 不走旁路 emit：没记上就不能回「请求已记」（2026-11-19）
            events.append(data_dir, "agent.dispatch.requested", thread,
                          {"verb": verb, "origin": origin, "key": action.key,
                           "at": now.isoformat(timespec="seconds")},
                          source="dispatch", dedupe_key=f"dispatch:{action.key}")
        except Exception as exc:  # noqa: BLE001 —— 账写不进：路由看不到这条请求，照实报
            raise DispatchError(f"请求没记上（{type(exc).__name__}: {exc}），"
                                "路由不会开工；稍后重派或让 Jun 直接跑命令") from exc
    return action
