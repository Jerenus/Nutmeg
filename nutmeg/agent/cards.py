"""线程状态卡（类 Super-agent S1，2026-11-17）：到哪一步、缺什么、谁在等、截止时刻。

卡从权威文件推出（期次文件、研究原件、核验侧车、分析包、登记簿、官方赛果与奖金、提案账、
运行账、账房），不从事件账推——事件账漏记不会让卡说错。路由、看门狗、你与任何会话读同一张卡。
读卡全程只读：待签卡不触发提案到期落账（那是 `/inbox` 与 `nutmeg inbox` 的事）；
实验卡用 sqlite 只读连接读内核，不建库、不跑迁移、不拿写入租约。

线程键：`zucai:<期>`、`jczq:<日>`、`inbox`、`ops`、`wallet:<月>`，以及 2026-11-19 补齐的
`slip:<票号>`、`exp:<实验>`、`arena:<日>`（设计 3.1 的七类线程）和两张聚合卡 `slips`、`exps`。
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.decision.bj_time import BJ, parse_bj
from nutmeg.decision.fact_check import issue_research
from nutmeg.decision.files import read_json
from nutmeg.decision.labels_zh import EARLY_STOP as _EARLY_ZH

ACTIVE_BEFORE = timedelta(days=4)
ACTIVE_AFTER = timedelta(days=3)
# 实票 / 实验 / 竞赛三类卡（设计 3.1，2026-11-19）
RECENT_SETTLED = timedelta(days=3)      # 聚合卡「近三天结掉」
STALE_PENDING = timedelta(days=5)       # 登记这么久还没结＝结算链可能卡住
EXPIRY_SOON = timedelta(days=14)        # 实验「临近到期」
ARENA_FREEZE = "18:40"
# 登记原件目录：与 CLI `rsi … --registry-dir` 的默认、decision-web 实验室页同一处
REGISTRY_DIR = Path(__file__).resolve().parents[2] / "experiments" / "registry"


@dataclass
class Card:
    thread: str
    title: str
    stage: str
    steps: list[tuple[str, bool, str]] = field(default_factory=list)
    waiting: list[str] = field(default_factory=list)
    deadline: str | None = None
    refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"thread": self.thread, "title": self.title, "stage": self.stage,
                "steps": [{"name": n, "done": d, "note": t} for n, d, t in self.steps],
                "waiting": self.waiting, "deadline": self.deadline, "refs": self.refs}


def _stage(steps) -> str:
    return next((name for name, done, _ in steps if not done), "已收尾")


def render(card: Card) -> str:
    head = f"{card.thread}｜{card.title}｜卡在：{card.stage}"
    if card.deadline:
        head += f"｜截止 {card.deadline}"
    lines = [head] + [f"  {'✓' if done else '·'} {name}：{note}" for name, done, note in card.steps]
    return "\n".join(lines + [f"  ⏳ {w}" for w in card.waiting])


def _retro_written(packet_md: Path) -> bool:
    """分析包 §5 复盘写了没有；判定只有一处（`iteration_loop.retro_written`）。"""
    from nutmeg.decision.iteration_loop import retro_written

    return retro_written(packet_md)


def research_files(zdir: Path, issue: str) -> list[Path]:
    """一期的研究原件 `<期>-research-m<n>.json`（不含 rejected、旧版本）。"""
    pattern = re.compile(rf"^{re.escape(str(issue))}-research-m\d+\.json$")
    return sorted(p for p in Path(zdir).glob(f"{issue}-research-m*.json")
                  if pattern.match(p.name))


def _fresh_checks(paths: list[Path]) -> int:
    """核过、且核的就是现在这份研究（侧车的 research_captured_at 与原件一致）的场数。"""
    from nutmeg.decision.fact_check import sidecar_path

    fresh = 0
    for path in paths:
        side = read_json(sidecar_path(path), None)
        research = read_json(path, {}) or {}
        if side and side.get("research_captured_at") == research.get("captured_at"):
            fresh += 1
    return fresh


def _passed(root: Path, issue: str, deadline: str) -> bool:
    """当期登记过空仓（今天页「登记不买」写截止日的 passes.jsonl）。"""
    from nutmeg.decision.day_decisions import _pass_for, read_passes

    return bool(deadline) and _pass_for(read_passes(root, deadline[:10]), "zucai",
                                        str(issue)) is not None


def zucai_settled(data_dir, issue: str, slips=None) -> tuple[bool, str]:
    """这一期结没结账（2026-11-20）：记分牌 `tickets/<期>` 里有 `retro encode` 写的结构化票行，
    且登记簿里每张实购票都在其中、都有派奖数字。空仓期编码后票行是空表，也算结了；
    官方奖金出之前编码过（派奖留空）、编码之后又补登了票 → 还没结。状态卡与看门狗共用。"""
    from nutmeg.decision.betslip import load_slips

    root = Path(data_dir)
    row = ((read_json(root / "scoreboard.json", {}) or {}).get("tickets") or {}).get(str(issue))
    if not isinstance(row, dict) or not isinstance(row.get("slips"), list):
        return False, "记分牌里还没有这一期"
    if slips is None:
        slips = [s for s in load_slips(root, issue=str(issue)) if s.purchased]
    paid = {str(r.get("id")) for r in row["slips"]
            if isinstance(r, dict) and r.get("payout") is not None}
    unpaid = [s for s in slips if s.slip_id not in paid]
    if unpaid:
        return False, f"{len(slips)} 张实票里 {len(unpaid)} 张还没派奖数字"
    when = str(row.get("encoded_at") or "")[:10]
    if not slips:
        return True, "没买的期，已编码" + (f" {when}" if when else "")
    net = row.get("net")
    return True, (f"{len(slips)} 张已结"
                  + (f"，净 {net:+,.0f}" if isinstance(net, (int, float)) else "")
                  + (f"，编码 {when}" if when else ""))


def zucai_card(data_dir, issue: str, *, now: datetime) -> Card | None:
    from nutmeg.decision.betslip import load_slips
    from nutmeg.decision.fact_check import flags, issue_candidates
    from nutmeg.decision.packet_doc import check_delivery
    from nutmeg.gym.prizes import has_prizes, load_prizes

    root = Path(data_dir)
    zdir = root / "zucai"
    doc = read_json(zdir / f"{issue}-issue.json", None)
    if not doc:
        return None
    total = len(doc.get("matches") or []) or 14
    deadline = parse_bj(doc.get("sale_deadline"))
    slots = [s for s in ("morning", "afternoon", "revision")
             if (zdir / f"{issue}-prep-{s}.json").exists()]
    research = issue_research(root, issue, doc)
    candidates = issue_candidates(root, issue, research)
    flagged = flags(candidates or [])
    fresh = _fresh_checks(candidates or [])
    anchor = [r["match"] for r in flagged["rows"] if any(h["where"] == "锚方" for h in r["hits"])]
    packet_md = zdir / f"{issue}-packet.md"
    has_packet = (zdir / f"{issue}-packet.json").exists() or packet_md.exists()
    ready = has_packet and bool(check_delivery(root, issue).get("ready"))
    slips = [s for s in load_slips(root, issue=issue) if s.purchased]
    closed = deadline is not None and now >= deadline
    results = (read_json(zdir / "official-results.json", {}) or {}).get(str(issue))
    prizes = has_prizes(load_prizes(zdir).get(str(issue)))
    retro = _retro_written(packet_md)
    if candidates is None:
        checked, check_note = False, "没有 legs-base，还定不了可单选档"
    elif len(research) < total:
        checked, check_note = False, f"研究未齐（{len(research)}/{total}），可单选档还没定全"
    else:
        checked = fresh >= len(candidates)
        stale = flagged["checked"] - fresh
        check_note = (f"可单选 {len(candidates)} 场、已核 {fresh}"
                      + (f"（另 {stale} 场核的是旧版研究）" if stale > 0 else "") + "、"
                      f"反证 {len(flagged['rows'])} 场"
                      + (f"（锚方 {'、'.join(anchor)}）" if anchor else ""))
    try:
        staked = sum(s.stake_yuan for s in slips)
    except Exception:  # noqa: BLE001 —— 旧票算不出注金不挡读卡
        staked = None
    passed = not slips and _passed(root, issue, str(doc.get("sale_deadline") or ""))
    tickets = (f"实购 {len(slips)} 张" + (f" ¥{staked:,}" if staked is not None else "")
               if slips else ("已登记不买" if passed else "未登记实票"))
    packet_note = ("packet-check 通过" if ready
                   else ("有包、packet-check 未过" if has_packet else "未出包"))
    if not has_packet:
        # S5.1：只显示 live 档草稿；shadow 停售前对谁都不可见（唯一的无锚定对照期）
        from nutmeg.agent.workers.packet_drafter import input_changed, live_ready

        draft = live_ready(root, issue)
        if draft:
            packet_note += (f"；草稿 {draft['run_id']} 就绪·check "
                            f"{'✓' if draft.get('check_ok') else '✗'}"
                            + ("·输入已变" if input_changed(draft) else ""))
    steps = [
        ("备料", bool(slots), "、".join(slots) or "未备料"),
        ("研究", len(research) >= total, f"{len(research)}/{total}"),
        ("核验", checked, check_note),
        ("分析包", ready, packet_note),
        ("停售", closed, f"截止 {doc.get('sale_deadline')}；{tickets}"),
        ("赛果", bool(results), results or "未开"),
        ("官方奖金", prizes, "已入库" if prizes else "未出"),
        # 结账排在复盘前：先有机器编码的事实（断腿、派奖、净值），人再写 §5
        ("结账", *zucai_settled(root, issue, slips)),
        ("复盘", retro, "§5 已写" if retro else "未写"),
    ]
    waiting = []
    if not closed:
        if anchor:
            waiting.append(f"复核锚方反证：{'、'.join(anchor)}（只降不升）")
        if ready and not slips and not passed:
            waiting.append(f"Jun：出票或登记不买（截止 {doc.get('sale_deadline')}）")
    elif results and has_packet and not retro:
        waiting.append("写复盘 §5")
    refs = [str(packet_md)] if has_packet else []
    return Card(f"zucai:{issue}", f"足彩 {issue}", _stage(steps), steps, waiting,
                doc.get("sale_deadline"), refs)


def active_issues(data_dir, *, now: datetime) -> list[str]:
    """截止在「现在前 3 天 ～ 后 4 天」里的期次，按截止时刻排。"""
    out = []
    for path in Path(data_dir, "zucai").glob("*-issue.json"):
        deadline = parse_bj((read_json(path, {}) or {}).get("sale_deadline"))
        if deadline and now - ACTIVE_AFTER <= deadline <= now + ACTIVE_BEFORE:
            out.append((deadline, path.name.split("-", 1)[0]))
    return [issue for _, issue in sorted(out)]


def _last_kickoff(legs: dict) -> str | None:
    """板面里最后一场的开球时刻（北京时间，与足彩卡的截止同一种写法）；一场都读不出 → None。"""
    kicks = [k for k in (parse_bj(leg.get("kickoff_bj")) for leg in legs.values()
                         if isinstance(leg, dict)) if k is not None]
    return f"{max(kicks).astimezone(BJ):%Y-%m-%d %H:%M}" if kicks else None


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def _verdict_step(page: Path, research: list[Path]) -> tuple[bool, str]:
    """判决页在、且不早于最新一份研究原件才算 ✓（2026-11-20）。按文件修改时刻比——同
    `day_brief` 判草稿过期、`day_runner` 判复盘过期的做法；页面里的生成时刻只到分钟，
    分不清同一分钟里的先后。同一时刻不算过期：刚出的页不会被反复重出。"""
    made = _mtime(page)
    if made is None:
        return False, "未生成"
    newest = max((m for m in map(_mtime, research) if m is not None), default=None)
    if newest is None or made >= newest:
        return True, "已生成"
    at = [datetime.fromtimestamp(t, tz=BJ).strftime("%H:%M") for t in (made, newest)]
    return False, f"已过期：页面 {at[0]}，最新研究 {at[1]}"


def jczq_card(data_dir, day: str, *, now: datetime) -> Card:
    from nutmeg.decision.betslip import load_slips

    root = Path(data_dir)
    ddir = root / "jczq" / "daily" / day
    legs = (read_json(ddir / "jczq-legs-base.json", {}) or {}).get("legs") or {}
    research = [p for p in ddir.glob("research-*.json")
                if not p.name.startswith("research-run") and "rejected" not in p.name]
    slips = [s for s in load_slips(root, channel="jczq")
             if str(s.placed_at)[:10] == day and s.purchased]
    results = (read_json(root / "jczq" / "jc-results.json", {}) or {}).get(day) or {}
    void = set((read_json(root / "jczq" / "void-matches.json", {}) or {}).get(day) or [])
    settled = len(set(results) | (void & set(legs)))
    steps = [
        ("板面", bool(legs), f"{len(legs)} 场" if legs else "没有板面"),
        ("研究", bool(legs) and len(research) >= len(legs), f"{len(research)}/{len(legs)}"),
        ("判决页", *_verdict_step(ddir / "verdict.html", research)),
        ("实票", True, f"{len(slips)} 张" if slips else "无"),
        ("赛果", bool(legs) and settled >= len(legs),
         f"{settled}/{len(legs)}"
         + (f"（含取消 {len(void & set(legs))}）" if void & set(legs) else "")),
    ]
    # 截止＝当日最后一场开球：过了就没有可研究、可出页的场（路由 `_jczq_day` 据此判活）
    return Card(f"jczq:{day}", f"竞彩 {day}", _stage(steps), steps,
                deadline=_last_kickoff(legs))


def _pending_proposals(data_dir, today: str, now: datetime | None = None) -> list[dict]:
    """待签：账 + 闭环里开着的 RSI 项（与 `proposals.inbox` 同一并集，但不触发到期落账）。"""
    from nutmeg.decision.proposals import lapsed, load, rsi_items

    rows = load(data_dir, today=today)
    known = {r["id"] for r in rows}
    rows += [r for r in rsi_items(data_dir, today=today) if r["id"] not in known]
    # 到期没答、带默认动作的：下一次真读收件箱就落账，不再算待签（判据在 proposals.lapsed）
    return [r for r in rows
            if r.get("status") == "pending" and not (now is not None and lapsed(r, now))]


def inbox_card(data_dir, *, now: datetime) -> Card:
    rows = _pending_proposals(data_dir, now.date().isoformat(), now)
    soon_day = (now + timedelta(days=3)).date().isoformat()
    soon = [r for r in rows if r.get("deadline") and str(r["deadline"])[:10] <= soon_day]
    oldest = max((int(r.get("age_days") or 0) for r in rows), default=0)
    steps = [("待签", not rows, f"{len(rows)} 条，最老 {oldest} 天"),
             ("三天内到期", not soon, "、".join(r["id"] for r in soon[:5]) or "无")]
    waiting = [f"{r['id']} {str(r.get('title'))[:30]}（{int(r.get('age_days') or 0)} 天）"
               for r in sorted(rows, key=lambda r: -int(r.get("age_days") or 0))[:3]]
    return Card("inbox", "待签提案", "清空" if not rows else "待签", steps, waiting)


def _slow_step(data_dir, now: datetime) -> tuple[str, bool, str]:
    """慢路径一行（S4，只读）：开关、分诊用量与降级原因、今日研究成本（研究不受分诊预算管）。"""
    from nutmeg.agent import budget, slow
    from nutmeg.decision.research_runner import research_telemetry_summary

    mode = slow.mode(data_dir)
    if mode == "off":
        return ("慢路径", True, "关闭")
    doc = budget.load(data_dir, now=now)
    try:
        research = float(research_telemetry_summary(Path(data_dir), now.date().isoformat())
                         .get("total_cost_usd") or 0)
    except (OSError, ValueError):
        research = 0.0
    head = (f"{'开启' if mode == 'on' else '只走规则'} {doc['used']}/{doc['cap']} 次 · "
            f"${float(doc['cost_usd']):.2f}｜今日研究 ${research:.2f}")
    gate = budget.gate(data_dir, now=now)
    if not gate.ok and gate.reason != "rules":
        return ("慢路径", False, f"降级中：{gate.label}｜{head}")
    return ("慢路径", True, head)


def ops_card(data_dir, *, now: datetime) -> Card:
    from nutmeg.decision.ops_run import failed_segments

    failed = failed_segments(Path(data_dir), day=now.date().isoformat())
    steps = ([(label, False, "；".join(rows[-2:])) for label, rows in sorted(failed.items())]
             or [("今天的作业", True, "没有失败段")])
    slow_step = _slow_step(data_dir, now)
    steps.append(slow_step)
    stage = "有失败段" if failed else ("慢路径降级" if not slow_step[1] else "正常")
    return Card("ops", "运维", stage, steps)


def wallet_card(data_dir, *, now: datetime) -> Card:
    """止损余量、余额快照、两次快照的对账（S3 `nutmeg.agent.wallet`）、本月泳道。只读。"""
    from nutmeg.agent.wallet import lane_line, stamp_label
    from nutmeg.agent.wallet import status as wallet_status
    from nutmeg.decision.account import lane_ledger
    from nutmeg.decision.bankroll import status_line, water_rule
    from nutmeg.decision.precheck import month_brake

    root = Path(data_dir)
    state = month_brake(root, now.date().isoformat())
    month = now.strftime("%Y-%m")
    w = wallet_status(root)
    latest, check = w["latest"], w["check"]
    steps = [
        ("月池" if state["pool"] else "止损余量", not state["tripped"], status_line(state)),
        ("余额快照", latest is not None,
         f"{stamp_label(latest['at'])} ¥{latest['balance']:,.2f}；"
         f"此刻应有 ¥{w['now']['expected']:,.2f}"
         if latest else "未报（nutmeg wallet snapshot --balance <元>）"),
        ("对账", check is None or check["ok"],
         "不足两次快照" if check is None else f"差 {check['diff']:+,.2f}"),
        ("泳道", True, lane_line(lane_ledger(root, month))),
    ]
    waiting = ([] if not state["tripped"] else
               [f"本月池子已用完，每期预算砍半：{water_rule(month)}，竞彩停到月底"] if state["pool"]
               else [f"本月已越止损线，按宪法常规票停买到月底；27001 期起{water_rule(month)}"])
    if check and not check["ok"]:
        waiting.append(f"钱包对不上 {check['diff']:+,.2f} 元：核对 500 app 流水"
                       "（nutmeg wallet status）")
    stage = "刹车" if state["tripped"] else next(
        (name for name, done, _ in steps if not done), "正常")
    return Card(f"wallet:{month}", f"钱包 {month}", stage, steps, waiting)


# ── 实票 `slip:<id>` 与聚合卡 `slips` ─────────────────────────────

def _parent(issue: str, placed_at: str) -> tuple[str, str]:
    """一张票挂在哪条线程上：(线程键, 中文名)。"""
    from nutmeg.agent.emitters import slip_thread

    thread = slip_thread(issue, placed_at)
    kind, _, key = thread.partition(":")
    zh = {"zucai": "足彩", "jqc": "进球彩", "bqc": "半全场"}.get(kind, "竞彩")
    return thread, f"{zh} {key}"


def _preview_note(root: Path, slip) -> str:
    """登记前审没审过这一张：读当天的预审流水（`betslip preview` / 期页点格每审一次记一行）。"""
    from nutmeg.decision.betslip import POOL_CHANNELS
    from nutmeg.decision.day_decisions import _previews

    if slip.channel in POOL_CHANNELS:
        return "只入账，不审票"
    rows = [r for r in _previews(root, str(slip.placed_at)[:10])
            if r.get("channel") == slip.channel and str(r.get("issue") or "") == (slip.issue or "")]
    if slip.channel == "jczq":
        keys = sorted(leg.key for leg in slip.legs)
        same = [r for r in rows if sorted(str(k) for k in r.get("keys") or []) == keys]
    else:
        same = [r for r in rows if dict(r.get("faces") or {}) == dict(slip.faces)]
    if not rows:
        return "没有预审记录（补登）"
    if not same:
        return f"当天审过 {len(rows)} 版，没有与这张相同的"
    last = same[-1]
    return f"{str(last.get('at'))[11:16]} 审过" + ("，当时被否决" if last.get("vetoed") else "")


def slip_card(data_dir, slip_id: str, *, now: datetime) -> Card | None:
    """预审 → 登记 → 结算 → 奖金。注金与派奖只读 `account.slip_book`（与钱包、账房同口径）。"""
    from nutmeg.decision.account import slip_book
    from nutmeg.decision.betslip import CHANNEL_ZH, load_slips

    root = Path(data_dir)
    slip = next((s for s in reversed(load_slips(root)) if s.slip_id == slip_id), None)
    if slip is None:
        return None
    row = next((r for r in slip_book(root) if r["slip_id"] == slip_id), None)   # 试玩票不在账上
    parent, parent_zh = _parent(slip.issue, slip.placed_at)
    try:
        stake = f"{slip.notes} 注 ¥{slip.stake_yuan:,}"
    except Exception:  # noqa: BLE001 —— 旧票算不出注金不挡读卡
        stake = "注金算不出"
    registered = (f"{str(slip.registered_at or slip.placed_at)[:16].replace('T', ' ')}｜"
                  f"{CHANNEL_ZH.get(slip.channel, slip.channel)} {stake}"
                  + ("" if slip.purchased else "（试玩）"))
    if row is None:
        settle, prize = (True, "试玩票，不进净值"), (True, "无")
    elif row["pending"]:
        settle, prize = (False, f"待结（等 {parent_zh} 的赛果与派奖）"), (False, "未出")
    elif row["payout"] is None:
        settle, prize = (True, "记分牌起点之前，散文账里结过"), (True, "见散文账")
    else:
        net = row["payout"] - row["stake"]
        when = str(row.get("settled_at") or "")[:10]
        settle = (True, f"已结 {when}" if when else "已结")
        prize = (True, "未中" if row["payout"] <= 0 else
                 f"派 ¥{row['payout']:,.0f}（净 {net:+,.0f}）；到账以钱包对账为准")
    steps = [("预审", True, _preview_note(root, slip)), ("登记", True, registered),
             ("结算", *settle), ("奖金", *prize)]
    return Card(f"slip:{slip_id}", f"实票 {slip_id}（{parent_zh}）", _stage(steps), steps,
                refs=[parent])


def _by_parent(rows: list[dict]) -> str:
    counts: dict[str, int] = {}
    for row in rows:
        name = _parent(row["issue"], row["placed_at"])[1]
        counts[name] = counts.get(name, 0) + 1
    return "、".join(f"{name} ×{n}" for name, n in counts.items())


def slips_card(data_dir, *, now: datetime) -> Card | None:
    """实票聚合卡：待结的、登记太久还没结的、近三天结掉的。只给张数与合计，不放票面；
    没有待结也没有近三天结掉的 → None（brief 不列）。"""
    from nutmeg.decision.account import slip_book

    book = slip_book(Path(data_dir))
    pending = [r for r in book if r["pending"]]
    recent = []
    for row in book:
        at = parse_bj(row.get("settled_at"))
        if at is not None and now - RECENT_SETTLED <= at <= now:
            recent.append(row)
    if not pending and not recent:
        return None
    stale = [r["slip_id"] for r in pending
             if (at := parse_bj(r["placed_at"])) is not None and now - at > STALE_PENDING]
    days = STALE_PENDING.days
    stake = sum(r["stake"] for r in recent)
    paid = sum(r["payout"] or 0 for r in recent)
    steps = [
        ("待结", not pending,
         f"{len(pending)} 张 ¥{sum(r['stake'] for r in pending):,.0f}：{_by_parent(pending)}"
         if pending else "无"),
        ("超期未结", not stale,
         f"{'、'.join(stale[:5])}（登记超过 {days} 天还没结）" if stale else "无"),
        ("近三天结掉", True,
         f"{len(recent)} 张：注金 ¥{stake:,.0f}，派 ¥{paid:,.0f}，净 {paid - stake:+,.0f}"
         f"（{_by_parent(recent)}）" if recent else "无"),
    ]
    waiting = [f"查结算：{'、'.join(stale[:5])} 登记超过 {days} 天还没结"] if stale else []
    return Card("slips", "实票", "待结" if pending else "已结清", steps, waiting)


# ── 实验 `exp:<id>` 与聚合卡 `exps` ───────────────────────────────

def _kernel_db(data_dir) -> Path:
    return Path(data_dir).resolve() / "ontology" / "ontology.db"


@contextmanager
def _rsi_reader(data_dir):
    """内核 rsi 表的只读读者：sqlite `mode=ro`，不建库、不跑迁移、不拿写入租约
    （路由每 30 秒读一轮卡，不能跟定时作业抢写锁）。给出一个只有 `.rsi` 的对象，
    够 `rsi_actions.decide_verdict` 用。库不在 → FileNotFoundError。"""
    from types import SimpleNamespace
    from urllib.parse import quote

    from sqlalchemy import create_engine

    from nutmeg.ontology.repository.rsi import RsiRepository

    db = _kernel_db(data_dir)
    if not db.exists():
        raise FileNotFoundError(f"内核库不在：{db}")
    engine = create_engine(f"sqlite:///file:{quote(str(db))}?mode=ro&uri=true")
    try:
        with engine.connect() as connection:
            yield SimpleNamespace(rsi=RsiRepository(connection))
    finally:
        engine.dispose()


def _exp_states(data_dir, *, now: datetime, only: str | None = None) -> list[dict]:
    """每个登记实验此刻的读数（内核登记顺序）。判定全部借现成的：看点与「此刻能判什么」＝
    `rsi_actions.decide_verdict`（只读），标签＝`lab.evidence_label`，出口＝登记原件 `exits`，
    开着的出口项＝待签并集里的 `rsi-loop exit:<实验>:<判决>`。"""
    from datetime import date

    from nutmeg.decision.lab import evidence_label, registry_docs
    from nutmeg.decision.rsi_loop import _VERDICT_EXIT, UNGRADED
    from nutmeg.ontology.actions.rsi_actions import (
        EXPIRY_DAYS,
        SEQ_LOOKS,
        decide_verdict,
        look_points,
    )
    from nutmeg.ontology.rsi.models import VERDICT_PROTOCOL, Falsifier

    docs = registry_docs(REGISTRY_DIR, [])
    open_exits: dict[str, dict] = {}
    for row in _pending_proposals(data_dir, now.date().isoformat(), now):
        ref = str(row.get("ref") or "")
        if ref.startswith("rsi-loop exit:"):
            open_exits[ref.split(":")[1]] = row
    out = []
    with _rsi_reader(data_dir) as uow:
        for e in uow.rsi.experiments():
            if only is not None and e.exp_id != only:
                continue
            f = Falsifier.from_dict(e.falsifier)
            g = uow.rsi.latest_grade(e.exp_id, mode="prospective", stratum=f.stratum)
            v = uow.rsi.latest_verdict(e.exp_id)
            d = uow.rsi.latest_deployment(e.exp_id)
            doc = docs.get(e.exp_id) or {}
            settled = v is not None and v.criterion_snapshot.get("protocol") == VERDICT_PROTOCOL
            retired = d is not None and d.decision == "retire"
            role = doc.get("role")
            judged = role not in ("display_only", "monitor") and e.exp_id not in UNGRADED
            n = g.n_cum if g else 0
            looks = int((e.falsifier or {}).get("looks") or SEQ_LOOKS)
            date_to = (e.window or {}).get("date_to") or (
                date.fromisoformat(str(e.registered_at)[:10])
                + timedelta(days=EXPIRY_DAYS)).isoformat()
            arrived = None
            if judged and not retired:
                try:
                    got = decide_verdict(uow, e.exp_id, now)
                except ValueError:
                    got = None      # 未到期 / 已结账 / 还没有读数：都不是「看点到达」
                if got is not None:
                    arrived = {"verdict": got["verdict"].value, "expired": got["expired"],
                               **got["sequential"]}
            action = None
            if settled:
                action = (doc.get("exits") or {}).get(_VERDICT_EXIT.get(v.verdict, ""))
            out.append({
                "exp": e, "n": n, "n_min": f.n_min, "looks": looks,
                "points": look_points(f.n_min, looks), "settled": settled, "retired": retired,
                "judged": judged, "role": role, "date_to": str(date_to), "arrived": arrived,
                "verdict": v, "deployment": d, "action": action,
                "open_exit": open_exits.get(e.exp_id) if settled else None,
                "label": evidence_label(e, v, d, g, f),
            })
    return out


def _look_text(seq: dict) -> str:
    look, looks, early = seq.get("look"), seq.get("looks"), seq.get("early")
    if early:
        return f"第 {look}/{looks} 看{_EARLY_ZH.get(early, early)}"
    return "终看"


def _next_look(state: dict) -> tuple[int, int] | None:
    """(第几看, 那一看的样本数)：样本数还没到的第一个看点；都到了 → None。"""
    for k, point in enumerate(state["points"], start=1):
        if state["n"] < point:
            return k, point
    return None


def _exit_wait(state: dict) -> str:
    row, e = state["open_exit"], state["exp"]
    return (f"Jun：签或否 {row['id']}（{e.exp_id} 判 {state['verdict'].verdict} → "
            f"`{state['action']}`）")


def _exp_card(state: dict) -> Card:
    from nutmeg.decision.rsi_loop import _HUMAN_EXITS, UNGRADED

    e, n, n_min = state["exp"], state["n"], state["n_min"]
    settled, retired, judged = state["settled"], state["retired"], state["judged"]
    closed = settled or retired
    if retired:
        look = (True, "已退役")
    elif not judged:
        look = (True, "只监测，不判决" if state["role"] else
                f"不结账：{UNGRADED.get(e.exp_id, '登记为不判决')}"[:60])
    elif state["arrived"]:
        a = state["arrived"]
        how = "到期" if a["expired"] else _look_text(a)
        look = (False, f"到达：此刻可判 {a['verdict']}（{how}），闭环下一轮记判决")
    elif settled:
        seq = state["verdict"].criterion_snapshot.get("sequential") or {}
        look = (True, f"{_look_text(seq)}结账")
    else:
        nxt = _next_look(state)
        look = (False, f"下一看 n={nxt[1]}（第 {nxt[0]}/{state['looks']} 看），还差 {nxt[1] - n}"
                if nxt else f"样本已够，等闭环结账（到期 {state['date_to']}）")
    action, row = state["action"], state["open_exit"]
    if not settled:
        leave = (closed or not judged, "退役，无出口" if retired else
                 ("不判决，无出口" if not judged else "未到（判决后按登记出口）"))
    elif row:
        leave = (False, f"待签 {row['id']}：`{action}`")
    elif not action or action == "none":
        leave = (True, "无出口（观察型）")
    elif str(action).startswith(_HUMAN_EXITS):
        leave = (True, f"`{action}`（待签里没有开着的项）")
    else:
        leave = (True, f"`{action}` 自动生效（只改展示）")
    watching = not judged and not closed       # 监测 / 运维指标：照常 grade，不走看点与判决
    steps = [
        ("登记", True, f"{str(e.registered_at)[:10]}｜{e.layer}·{e.tier}｜{str(e.claim)[:40]}"),
        # 看点到了（含中间看点提前结账、到期）样本这一步就不再是卡点；不判决的实验没有 n_min 这道门
        ("样本", n >= n_min or closed or not judged or bool(state["arrived"]),
         f"{n}/{n_min}" if judged or n else "结账读数里没有（读数见 `rsi status`）"),
        ("看点", *look),
        ("判决", closed or not judged, "不判决" if watching else state["label"]),
        ("出口", *leave),
    ]
    waiting = [_exit_wait(state)] if row else []
    live = judged and not closed
    stage = "已退役" if retired else ("只监测" if watching else _stage(steps))
    return Card(f"exp:{e.exp_id}", f"实验 {e.exp_id}", stage, steps, waiting,
                state["date_to"] if live else None)


def exp_card(data_dir, exp_id: str, *, now: datetime) -> Card | None:
    """登记 → 样本 n / n_min → 看点 → 判决 → 出口。内核读不出照实写在卡上，不抛。"""
    title = f"实验 {exp_id}"
    try:
        states = _exp_states(data_dir, now=now, only=exp_id)
    except Exception as exc:  # noqa: BLE001 —— 内核故障不该让读卡的人看到一屏堆栈
        note = str(exc) if isinstance(exc, FileNotFoundError) else f"{type(exc).__name__}: {exc}"
        return Card(f"exp:{exp_id}", title, "读不出", [("内核", False, note[:160])])
    return _exp_card(states[0]) if states else None


def exps_card(data_dir, *, now: datetime) -> Card | None:
    """实验聚合卡：只点名有事要办的（看点到达、出口待签、14 天内到期），其余只给计数。
    内核库不在或没有登记实验 → None（brief 不列）；库在但读不出 → 抛给 `_safe` 记成读不出。"""
    if not _kernel_db(data_dir).exists():
        return None
    states = _exp_states(data_dir, now=now)
    if not states:
        return None
    live = [s for s in states if not (s["settled"] or s["retired"])]
    arrived = [s for s in states if s["arrived"]]
    exits = [s for s in states if s["open_exit"]]
    horizon = (now + EXPIRY_SOON).date().isoformat()
    today = now.date().isoformat()
    soon = [s for s in live if s["judged"] and not s["arrived"]
            and today <= s["date_to"] <= horizon]
    gaps = [(nxt[1] - s["n"], s["exp"].exp_id) for s in live
            if s["judged"] and not s["arrived"] and (nxt := _next_look(s))]
    judging = sum(1 for s in live if s["judged"])
    running = (f"{len(live)} 个（待判 {judging}、只监测 {len(live) - judging}），"
               f"已结账或退役 {len(states) - len(live)} 个")
    if gaps:
        gap, name = min(gaps)
        running += f"；最近的看点：{name} 还差 {gap}"
    steps = [
        ("在跑", True, running),
        ("看点到达", not arrived,
         "、".join(f"{s['exp'].exp_id}（可判 {s['arrived']['verdict']}）"
                   for s in arrived) or "无"),
        ("出口待办", not exits,
         "、".join(f"{s['exp'].exp_id} 判 {s['verdict'].verdict} → `{s['action']}`"
                   for s in exits) or "无"),
        ("14 天内到期", not soon,
         "、".join(f"{s['exp'].exp_id}（{s['date_to']}，{s['n']}/{s['n_min']}）"
                  for s in soon) or "无"),
    ]
    stage = ("出口待办" if exits else "看点到达" if arrived else "临近到期" if soon else "正常")
    return Card("exps", "实验", stage, steps, [_exit_wait(s) for s in exits[:3]])


# ── 竞赛 `arena:<日>` ────────────────────────────────────────────

def arena_card(data_dir, day: str, *, now: datetime) -> Card | None:
    """冻结（18:40）→ 结算。全程虚拟：这张卡上的数都不是真钱。没有竞赛目录 → None。"""
    from nutmeg.decision.arena.ledger import arena_dir, read_jsonl

    root = arena_dir(data_dir)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or not root.is_dir():
        return None
    frozen = next((r for r in read_jsonl(root / "days.jsonl") if r.get("day") == day), None)
    tickets = {t["ticket_id"] for t in read_jsonl(root / "tickets.jsonl") if t.get("day") == day}
    settled = [s for s in read_jsonl(root / "settled.jsonl") if s.get("ticket_id") in tickets]
    if frozen:
        froze = (True, f"{str(frozen.get('frozen_at'))[11:16]} 冻结："
                       f"候选 {frozen.get('candidates')} 场，虚拟单 {len(tickets)} 张，"
                       f"不出单的赛道 {len(frozen.get('empty') or [])} 条")
    else:
        froze = (False, f"未冻结（每天 {ARENA_FREEZE}）" if day >= now.date().isoformat()
                 else "当天没有冻结记录")
    if not frozen:
        settle = (False, "未到")
    elif not tickets:
        settle = (True, "无单可结")
    else:
        pnl = sum(float(s.get("pnl") or 0) for s in settled)
        settle = (len(settled) >= len(tickets),
                  f"{len(settled)}/{len(tickets)}" + (f"，虚拟净 {pnl:+,.0f}" if settled else ""))
    steps = [("冻结", *froze), ("结算", *settle)]
    deadline = (f"{day} {ARENA_FREEZE}" if not frozen and day >= now.date().isoformat() else None)
    return Card(f"arena:{day}", f"竞赛 {day}（全程虚拟）", _stage(steps), steps, deadline=deadline)


def card_for(data_dir, thread: str, *, now: datetime) -> Card | None:
    kind, _, key = thread.partition(":")
    if kind == "zucai":
        return zucai_card(data_dir, key, now=now)
    if kind == "jczq" and key:
        return jczq_card(data_dir, key, now=now)
    if thread == "inbox":
        return inbox_card(data_dir, now=now)
    if thread == "ops":
        return ops_card(data_dir, now=now)
    if kind == "wallet" and key:
        at = _month_end(key, now)
        return wallet_card(data_dir, now=at) if at is not None else None
    if kind == "slip" and key:
        return slip_card(data_dir, key, now=now)
    if thread == "slips":
        return slips_card(data_dir, now=now)
    if kind == "exp" and key:
        return exp_card(data_dir, key, now=now)
    if thread == "exps":
        return exps_card(data_dir, now=now)
    if kind == "arena" and key:
        return arena_card(data_dir, key, now=now)
    return None


def _month_end(month: str, now: datetime) -> datetime | None:
    """`wallet:<YYYY-MM>` → 那个月看账的时刻：本月＝此刻，过去的月＝月末最后一刻；
    将来的月或写错 → None。"""
    import calendar

    if not re.fullmatch(r"\d{4}-\d{2}", month):
        return None
    year, mon = int(month[:4]), int(month[5:])
    if not 1 <= mon <= 12 or month > now.strftime("%Y-%m"):
        return None
    if month == now.strftime("%Y-%m"):
        return now
    last = calendar.monthrange(year, mon)[1]
    return now.replace(year=year, month=mon, day=last, hour=23, minute=59, second=59)


def business_day(now: datetime) -> str:
    """竞彩板面日：凌晨 7 点前还算前一天的板（比赛跑过午夜；同 `rsi._business_day`）。"""
    from nutmeg.decision.bj_time import BJ

    local = now.astimezone(BJ)
    return (local - timedelta(days=1) if local.hour < 7 else local).date().isoformat()


def _safe(thread: str, title: str, build) -> Card | None:
    try:
        return build()
    except Exception as exc:  # noqa: BLE001 —— 一张卡读不出不挡其余卡
        note = f"{type(exc).__name__}: {exc}"[:160]
        return Card(thread, title, "读不出", [("读卡", False, note)])


def brief(data_dir, *, now: datetime) -> list[Card]:
    """所有在跑的线程：在跑的足彩期次、今天的竞彩、待签、钱包、运维，再加三张有才列的——
    实票聚合（`slips`）、实验聚合（`exps`）、当天的竞赛（`arena:<日>`）。实票与实验不逐个列：
    单张看 `card_for(…, "slip:<id>" / "exp:<id>")`。新卡排在最后，原有顺序不动
    （分诊只取前 8 张）。CLI `agent brief`、网页 `/api/agent` 与分诊共用这一处。"""
    day = business_day(now)
    built = [_safe(f"zucai:{i}", f"足彩 {i}",
                   lambda i=i: zucai_card(data_dir, i, now=now))
             for i in active_issues(data_dir, now=now)]
    built += [_safe(f"jczq:{day}", f"竞彩 {day}", lambda: jczq_card(data_dir, day, now=now)),
              _safe("inbox", "待签提案", lambda: inbox_card(data_dir, now=now)),
              _safe(f"wallet:{now:%Y-%m}", f"钱包 {now:%Y-%m}",
                    lambda: wallet_card(data_dir, now=now)),
              _safe("ops", "运维", lambda: ops_card(data_dir, now=now)),
              _safe("slips", "实票", lambda: slips_card(data_dir, now=now)),
              _safe("exps", "实验", lambda: exps_card(data_dir, now=now)),
              _safe(f"arena:{day}", f"竞赛 {day}", lambda: arena_card(data_dir, day, now=now))]
    return [c for c in built if c is not None]
