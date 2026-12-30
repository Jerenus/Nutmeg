"""预审与带审票登记的唯一实现（2026-10-27 产品形态第 0 阶段）。

此前整条流水线只在 `interfaces/cli/betslip.py` 的私有函数里，decision-web 的登记端点自己
拼了半份（不记 STOP/BRAKE/DAYCAP、不收偏离理由）。CLI、期页、竞彩板现在都调这里。
登记是事实：审票与纪律只记录，从不拦登记。
"""
from __future__ import annotations

from datetime import date as _date
from datetime import datetime
from pathlib import Path

from nutmeg.decision.betslip import (
    BQC_CHANNEL,
    CHANNEL_ZH,
    JQC_CHANNEL,
    POOL_CHANNELS,
    ZUCAI_CHANNELS,
    BetSlip,
    BetslipError,
    SlipLeg,
    bqc_issue_key,
    first_kickoff,
    jqc_issue_key,
    load_slips,
    parse_faces_row,
    parse_goal_faces_row,
    parse_half_full_row,
    register_slip,
)
from nutmeg.decision.bj_time import today_bj

_SEL = {"3": "home", "1": "draw", "0": "away"}


def build_slip(*, slip_id: str, channel: str, placed_at: str, faces: str | None = None,
               legs: list[dict] | None = None, fair: dict | None = None, combo: str | None = None,
               multiplier: int = 1, issue: str = "", scheme_no: str = "", trial: bool = False,
               note: str = "", deviation: str = "", prediction: str = "", free: bool = False,
               data_dir: Path = Path(".nutmeg-data")) -> BetSlip:
    """竞彩给 `legs`（腿 JSON 数组）；足彩给 `faces`，`fair` 缺省取 legs-base 判断概率。"""
    face_map: dict[str, str] = {}
    if channel == "jczq":
        if not legs:
            raise BetslipError("竞彩票须给 --legs-file")
        slip_legs = [SlipLeg(
            key=str(x["key"]), name=x.get("name", ""),
            market=x.get("market", "had"), line=x.get("line"),
            selections=tuple(x.get("selections", ())),
            odds=tuple(x.get("odds", ())), fair=x.get("fair")) for x in legs]
    elif channel == JQC_CHANNEL:
        if not faces or not issue:
            raise BetslipError("进球彩票须给 --faces（8 格）与 --issue")
        face_map, slip_legs, issue = parse_goal_faces_row(faces), [], jqc_issue_key(issue)
    elif channel == BQC_CHANNEL:
        if not faces or not issue:
            raise BetslipError("半全场票须给 --faces（12 格）与 --issue")
        face_map, slip_legs, issue = parse_half_full_row(faces), [], bqc_issue_key(issue)
    else:
        if not faces:
            raise BetslipError("足彩票须给 --faces")
        face_map = parse_faces_row(faces)
        board = fair if fair is not None else zucai_fair(data_dir, issue)
        slip_legs = [SlipLeg(
            key=no, market="had", selections=tuple(_SEL[c] for c in f),
            fair=board.get(no)) for no, f in sorted(face_map.items(), key=lambda kv: int(kv[0]))]
    return BetSlip(
        slip_id=slip_id, channel=channel, placed_at=placed_at, legs=slip_legs,
        multiplier=multiplier,
        combo_sizes=tuple(int(c) for c in combo.split(",")) if combo else (),
        issue=issue, scheme_no=scheme_no, purchased=not trial, note=note,
        deviation=deviation, prediction=prediction, faces=face_map, free=free)


def zucai_fair(data_dir: Path, issue: str) -> dict[str, dict]:
    """足彩整板 fair：legs-base 的判断概率（CLI 不给 --fair-file 时同口径）。"""
    from nutmeg.decision.review_runner import issue_belief

    return issue_belief(data_dir, issue)


def diagnose_slip(slip: BetSlip, data_dir: Path, planned=()) -> dict:
    """登记即诊断（2026-09-30）：共享裸单（含跨渠道）与对照处方，只记录不阻断。
    `planned`：同组还没登记的计划票（整组预审时当作已购同伴一起比）。"""
    from nutmeg.decision.betslip_diagnosis import (
        DEVIATION_REASONS,
        cross_translators,
        diagnose,
        draft_faces_for,
        peers,
        prescription_for,
    )

    if slip.deviation and slip.deviation not in DEVIATION_REASONS:
        raise ValueError(f"--deviation `{slip.deviation}` 不在 {DEVIATION_REASONS}")
    slips = [*load_slips(data_dir), *planned]
    cross = cross_translators(slip, slips, data_dir)
    return diagnose(slip, peers(slip, slips, cross), prescription_for(slip, data_dir), cross,
                    draft=draft_faces_for(slip, data_dir))


def review_verdict(slip: BetSlip, diagnosis: dict, data_dir: Path) -> dict:
    """审票（2026-10-01 定位）：V1 期望回报率 / V2 共享裸单 否决，V3 倍投警告。"""
    from nutmeg.decision.review import prize_model, review
    from nutmeg.decision.review_runner import issue_market

    market = issue_market(data_dir, slip.issue) if slip.channel != "jczq" else None
    got = review(slip, diagnosis, prize_model=prize_model(data_dir), market=market)
    return own_way(slip, data_dir, got)


def period_total_line(slip: BetSlip, data_dir: Path, book, *, behind=()) -> str | None:
    """27001 起的本期合计（宪法 §4「自由额度」；2027-01-01 起下单的看 `over_line`）：
    12-31 及以前下单的按期玩法一起算 ≤¥1,024，刹车或承诺更严取更严；
    单票帽只对足彩（进球彩、半全场除本期合计外不否决）。只查常规票。
    `behind`：同组排在这张后面的计划票，它们的常规部分还没轮到，不算「已占」；自由票先占。"""
    from nutmeg.decision.bankroll import issue_brake
    from nutmeg.decision.free_allowance import OLD_PERIOD_YUAN, over_line

    if book.new:
        # 2027-01-01 起：一期分两份，放不下的整张记破例；刹车与当期承诺只管这样的票
        line = over_line(slip, book)
        braked = issue_brake(data_dir, book.period.issue, standing=False) if (
            line and book.period.issue) else None
        return line and line + (f"；另有刹车：{braked['reason']} → 单票 "
                                f"≤¥{braked['slip_yuan']:,}、合计 ≤¥{braked['issue_yuan']:,}"
                                if braked else "")
    brake = issue_brake(data_dir, book.period.issue) if book.period.issue else None
    cap = min(OLD_PERIOD_YUAN, brake["issue_yuan"]) if brake else OLD_PERIOD_YUAN
    slip_cap = brake["slip_yuan"] if brake and slip.channel not in POOL_CHANNELS else None
    own = book.regular_yuan([slip])
    spent = book.total - book.regular_yuan([slip, *behind])
    over = [*([f"单票 ≤¥{slip_cap:,}"] if slip_cap and slip.stake_yuan > slip_cap else []),
            *([f"按期玩法合计 ≤¥{cap:,}"] if spent + own > cap else [])]
    if not over:
        return None
    return (f"⛔刹车／本期合计：{brake['reason'] + ' → ' if brake else ''}{book.period.label} "
            f"{'、'.join(over)}；这张 ¥{own:,}，连同本期已买 ¥{spent:,}"
            f"（含自由票 ¥{book.free_used:,}）→ 超帽（改票后再审；人坚持就登记并另立裁决）")


def issue_brake_line(slip: BetSlip, data_dir: Path, *, extra_yuan: int = 0) -> str | None:
    """期级刹车（宪法 §4，2026-10-06 起预审否决）：本期已登记实购 + extra + 这张 是否超帽。
    27001 以前的期用；之后看 `period_total_line`。"""
    if slip.channel == "jczq" or not slip.issue:
        return None
    from nutmeg.decision.bankroll import brake_check

    bought = sum(s.stake_yuan for s in load_slips(data_dir, issue=slip.issue)
                 if s.purchased and s.slip_id != slip.slip_id)
    return brake_check(data_dir, slip.issue, slip.stake_yuan, already_yuan=bought + extra_yuan)


def money_discipline_lines(slip: BetSlip, data_dir: Path, *, planned=(),
                           extra_yuan: int = 0, book=None) -> list[str]:
    """足彩人性纪律（2026-11-08 Jun 批）：中奖后三期不加码、一期最多两张且第二张增量 ≥3pp；
    2026-11-23 加胜负彩一期合计 ≤¥100（P-b3047174）；2026-11-24 Jun 改签 ≤¥512；
    2026-12-08 加同场共排承诺（P-5ca6bdc7：≥2 张票不在同一场一起排掉市场 ≥30% 的面）。
    `book`（27001 起）：中奖后不加码、张数、两种玩法各自的合计只数常规票；同场共排仍和自由票比。"""
    if slip.channel == "jczq" or not slip.issue:
        return []
    from nutmeg.decision.bankroll import post_win_check, renjiu_cap_check, sfc_cap_check
    from nutmeg.decision.betslip_diagnosis import shared_excluded_faces
    from nutmeg.decision.slip_group import (
        PACT_EXCLUDED_MIN,
        arithmetic_ready,
        shared_excluded_pact_check,
        ticket_cap_check,
    )

    bought = [s for s in load_slips(data_dir, issue=slip.issue)
              if s.purchased and s.channel != "jczq" and s.slip_id != slip.slip_id]
    everyone = [s for s in [*bought, *planned] if s.issue == slip.issue and s.channel != "jczq"
                and s is not slip]
    free = {s.slip_id for s in book.slips if book.is_free(s)} if book is not None else set()
    everyone_bought = bought
    bought = [s for s in bought if s.slip_id not in free]
    others = [s for s in everyone if s.slip_id not in free]
    if book is not None and book.new:            # 2027-01-01 起：和本期全部实票比，照算照报
        bought, others = everyone_bought, everyone
        extra_yuan = sum(s.stake_yuan for s in planned
                         if s.issue == slip.issue and s.channel != "jczq")
    lines = [post_win_check(data_dir, slip.issue, slip.stake_yuan,
                            already_yuan=sum(s.stake_yuan for s in bought) + extra_yuan)]
    if slip.channel == "shengfucai":
        lines.append(sfc_cap_check(slip.stake_yuan, already_yuan=sum(
            s.stake_yuan for s in others if s.channel == "shengfucai"), day=slip.placed_at))
    if slip.channel == "renjiu":
        lines.append(renjiu_cap_check(slip.issue, slip.stake_yuan, already_yuan=sum(
            s.stake_yuan for s in others if s.channel == "renjiu"), day=slip.placed_at))
    if arithmetic_ready(slip) and all(arithmetic_ready(s) for s in others):
        fair = {leg.key: leg.fair for s in [*others, slip] for leg in s.legs}
        lines.append(ticket_cap_check([s.faces for s in others], slip.faces, fair,
                                      issue=slip.issue))
    lines.append(shared_excluded_pact_check(
        shared_excluded_faces(slip, everyone, PACT_EXCLUDED_MIN), own=slip.slip_id))
    return [x for x in lines if x]


def free_pact_lines(slip: BetSlip, data_dir: Path, planned=()) -> list[str]:
    """自由票的两条承诺（宪法 §4）：各报一行守或破，不否决、不记码。"""
    from nutmeg.decision.betslip_diagnosis import shared_excluded_faces
    from nutmeg.decision.slip_group import PACT_EXCLUDED_MIN

    if slip.channel not in ZUCAI_CHANNELS:
        return []
    others = [s for s in [*load_slips(data_dir, issue=slip.issue), *planned]
              if s.purchased and s.issue == slip.issue and s.channel in ZUCAI_CHANNELS
              and s.slip_id != slip.slip_id]
    rows = shared_excluded_faces(slip, others, PACT_EXCLUDED_MIN)
    cells = "、".join(f"{r['key']}开{r['face']} {r['p_face'] * 100:.0f}%（与 " + "、".join(
        x.removeprefix("plan:") for x in r["slip_ids"] if x != slip.slip_id) + "）" for r in rows)
    return ["同场共排承诺：" + (f"破——{cells} 一起排掉（只报不拦）" if rows else "守"),
            *single_pact_lines(data_dir, [slip, *planned])]


def _codes(discipline: list[str]) -> list[str]:
    """纪律行 → 随票存的码。"""
    table = (("BRAKE", ("刹车", "本期上限")), ("DAYCAP", ("日帽",)), ("POSTWIN", ("中奖后不加码",)),
             ("TWOCAP", ("两张上限", "张数上限")), ("RJCAP", ("任九上限",)),
             ("SFCCAP", ("胜负彩上限",)), ("COEXCL", ("同场共排",)),
             ("STOP", ("止损", "水下", "月池", "已触发")))
    return [code for code, words in table if any(w in x for x in discipline for w in words)]


def shown_only(slip: BetSlip, data_dir: Path, book, *, planned=(), extra_day_yuan: int = 0) -> dict:
    """额度内的自由票（2027-01-01 起，宪法 §4）：审票、刹车、张数、加票门、日帽照算，全部只显示——
    不否决、不记破例。→ {diagnosis, verdict, lines, discipline, record}；`record` 随票存，否决与码
    放在 `shown` 里，`vetoed` / `codes` 恒为否 / 空，账房「审票否决仍买」与对照账因此不数它。"""
    from nutmeg.decision.bankroll import issue_brake
    from nutmeg.decision.review import review_record

    diagnosis = diagnose_slip(slip, data_dir, planned)
    try:
        verdict = review_verdict(slip, diagnosis, data_dir)
        record = review_record(verdict)
    except Exception as exc:  # noqa: BLE001 —— 审票自己出错不挡登记，留痕
        verdict = {"verdicts": [], "ratio": None, "lines": [f"审票失败：{exc!r}"[:160]]}
        record = {"error": repr(exc)[:200], "vetoed": False, "ratio": None, "codes": []}
    brake = issue_brake(data_dir, slip.issue, standing=False)
    total = sum(x.stake for x in book.items)
    found = [f"刹车：{brake['reason']} → 单票 ≤¥{brake['slip_yuan']:,}、合计 "
             f"≤¥{brake['issue_yuan']:,}；这张 ¥{slip.stake_yuan:,}，本期合计 ¥{total:,}"
             ] if brake and (slip.stake_yuan > brake["slip_yuan"]
                             or total > brake["issue_yuan"]) else []
    found += [x for x in [day_cap_line(slip, data_dir, extra_yuan=extra_day_yuan)] if x]
    found += money_discipline_lines(slip, data_dir, planned=planned, book=book)
    record = {**record, "vetoed": False, "codes": [], "display_only": True,
              "shown": {"vetoed": bool(record["vetoed"] or found),
                        "codes": [*record["codes"], *_codes(found)]}}

    def soft(line: str) -> str:
        return "只显示｜" + line.removeprefix("⛔").replace("（改票后再审）", "，额度内不拦")

    return {"diagnosis": diagnosis, "ratio": verdict["ratio"], "record": record,
            "verdicts": [{**v, "level": "warn", "text": f"只显示｜{v['text']}"}
                         if v["level"] == "veto" else v for v in verdict["verdicts"]],
            "lines": [soft(x) if x.startswith(("⛔", "审票结论：**否决**")) else x
                      for x in verdict["lines"]],
            "discipline": [soft(x) for x in found]}


def own_way(slip: BetSlip, data_dir: Path, verdict: dict) -> dict:
    """推荐位的票照算 V5，但注明「写法如此」，不当成要改的理由（RULEBOOK「八」V5）。"""
    from nutmeg.decision.recommended import is_recommended

    texts = [v["text"] for v in verdict["verdicts"] if v["code"] == "V5"]
    if not texts or not is_recommended(slip, data_dir):
        return verdict

    def note(line: str) -> str:
        return f"{line}——推荐位，写法如此" if any(t in line for t in texts) else line

    return {**verdict, "lines": [note(x) for x in verdict["lines"]],
            "verdicts": [{**v, "text": note(v["text"])} for v in verdict["verdicts"]]}


def estimate_safe(slip: BetSlip, data_dir: Path) -> dict | None:
    """胜负彩票的估计税后一等奖（2027-01-01 起下单）；出错不挡预审与登记，照实写。"""
    from nutmeg.decision.recommended import prize_estimate

    try:
        return prize_estimate(slip, data_dir)
    except Exception as exc:  # noqa: BLE001 —— 只报数
        return {"missing": f"{exc!r}"[:80]}


def quota_reminders(slip: BetSlip, data_dir: Path) -> list[str]:
    """先后顺序（宪法 §4，2027-01-01 起）：进球彩、半全场、竞彩只用剩余额度。只报数，不拦。"""
    from nutmeg.decision.account import budget_text, month_budget
    from nutmeg.decision.bankroll import pool_rules

    if slip.channel in ZUCAI_CHANNELS or not slip.purchased or not pool_rules(slip.placed_at):
        return []
    got = month_budget(data_dir, str(slip.placed_at)[:7])
    return [f"剩余额度（只报数，不拦）：{budget_text(got)}"] if got else []


def white_line_reminders(slip: BetSlip, data_dir: Path) -> list[str]:
    """白防线提醒（只提醒不否决）：线以上的双值多少钱、线以上的场有没有 ≥2 条研究预警。"""
    if slip.channel == "jczq" or not slip.faces:
        return []
    from nutmeg.decision.review_runner import _legs_base
    from nutmeg.decision.white_line import reminder_lines

    fair = {leg.key: leg.fair for leg in slip.legs if leg.fair}
    return reminder_lines(slip.faces, fair, _legs_base(data_dir, slip.issue),
                          stake_yuan=slip.stake_yuan)


def min_face_reminders(slip: BetSlip) -> list[str]:
    """双排掉的不是最小面（P-611b2b61；只提醒不否决）：同价换成排最小面后全对概率变多少。"""
    if slip.channel == "jczq" or not slip.faces:
        return []
    from nutmeg.decision.min_face import reminder_lines

    fair = {leg.key: leg.fair for leg in slip.legs if leg.fair}
    return reminder_lines(slip.faces, fair, p=slip.hit_probability)


def ttg_reminders(slip: BetSlip, data_dir: Path) -> list[str]:
    """竞彩总进球腿的水位与历史回报（2026-11-20，只提醒不否决；V1 / V2 不变）。"""
    if slip.channel != "jczq" or not any(leg.market == "ttg" for leg in slip.legs):
        return []
    from nutmeg.decision.ttg_pricing import reminder_lines

    return reminder_lines(slip, data_dir)


def day_cap_line(slip: BetSlip, data_dir: Path, *, extra_yuan: int = 0) -> str | None:
    """日总帽 ¥2,000（宪法 §4，2026-10-12 入预审）：同一下单日已登记实购（所有渠道）
    + extra + 这张 是否超帽；预审否决，登记不受限。"""
    from nutmeg.decision.bankroll import day_cap_check

    day = str(slip.placed_at)[:10]
    bought = sum(s.stake_yuan for s in load_slips(data_dir)
                 if s.purchased and s.slip_id != slip.slip_id and str(s.placed_at)[:10] == day)
    return day_cap_check(day, slip.stake_yuan, already_yuan=bought + extra_yuan)


def month_brake(data_dir: Path, placed_at: str) -> dict:
    """月度止损的「实质余量」状态（`bankroll.brake_state`）：待结实购票按全损计（2026-10-28）。
    CLI 止损行与期页止损块同一份数。"""
    from nutmeg.decision.account import pending_ledger
    from nutmeg.decision.bankroll import brake_state

    try:
        when = _date.fromisoformat(str(placed_at)[:10])   # 登记簿里有带时刻的 placed_at
    except ValueError:
        when = today_bj()
    try:   # 登记簿读不出就退回已结账口径
        pending = pending_ledger(data_dir, when.strftime("%Y-%m"))
    except Exception:  # noqa: BLE001
        pending = None
    return brake_state(data_dir, when, pending=pending)


def brake_line(data_dir: Path, placed_at: str) -> str:
    """月度止损状态（宪法 §4，2026-10-01）：只打印，不阻断——登记是事实。"""
    from nutmeg.decision.bankroll import status_line

    return status_line(month_brake(data_dir, placed_at))


def log_preview_safe(data_dir: Path, slip: BetSlip, vetoed: bool) -> str | None:
    """预审留痕（2026-10-02）：截止播报据此提醒「审过但还没登记」。失败不影响预审：
    返回告警文本（调用方负责让人看见），不抛。"""
    from nutmeg.decision.day_decisions import log_preview

    try:
        keys = [leg.key for leg in slip.legs] or list(slip.faces)
        log_preview(data_dir, placed_at=slip.placed_at, channel=slip.channel, issue=slip.issue,
                    keys=keys, stake=slip.stake_yuan, vetoed=vetoed,
                    now=datetime.now().astimezone(), faces=slip.faces or None,
                    p=slip.hit_probability)
        return None
    except Exception as exc:  # noqa: BLE001 —— 不挡预审，但截止提醒会因此漏掉，必须看得见
        return f"⚠️预审留痕写入失败（截止播报不会提醒这张票）：{exc!r}"


def precheck(slip: BetSlip, data_dir: Path, *, planned=(), extra_issue_yuan: int = 0,
             extra_day_yuan: int = 0, ahead=(), log: bool = True) -> dict:
    """一张票的全部预审结果（CLI `betslip preview` 与 `/api/precheck` 同一份）。
    `ahead`：`planned` 里排在这张前面的票，27001 起算本期合计用；之前的期看 `extra_issue_yuan`。"""
    from nutmeg.decision.free_allowance import book_for, refusal, stamp_water, water_line
    from nutmeg.decision.recommended import estimate_line

    data_dir = Path(data_dir)
    if slip.free and (why := refusal(slip, data_dir)):
        raise BetslipError(f"不能标自由票：{why}")
    book = book_for(slip, data_dir, planned, ahead)
    is_free = book is not None and book.is_free(slip)
    quota = _quota_lines(slip, book)
    behind = [s for s in planned if not any(s is a for a in ahead)]
    period = (period_total_line(slip, data_dir, book, behind=behind)
              if book is not None and not is_free else None)
    if slip.channel == "jczq":           # 月池用完后竞彩停到月底：同组先买的票也算进去
        stamp_water(slip, data_dir, ahead_yuan=sum(
            s.stake_yuan for s in ahead
            if s.purchased and str(s.placed_at)[:7] == str(slip.placed_at)[:7]))
    water = water_line(slip, book)
    prize = [x for x in [estimate_line(estimate_safe(slip, data_dir))] if x]
    base = {"notes": slip.notes, "stake": slip.stake_yuan, "multiplier": slip.multiplier,
            "p": slip.hit_probability, "free": is_free, "diagnosis": {}, "diagnosis_lines": [],
            "verdicts": [], "ratio": None, "review_lines": quota, "discipline": [],
            "brake_line": brake_line(data_dir, slip.placed_at), "vetoed": False,
            "display_only": False, "reminders": [*prize, *quota_reminders(slip, data_dir)],
            "pact_lines": [],
            "log_warning": None}
    if is_free and book.new:
        if slip.channel in POOL_CHANNELS:
            return {**base, "p": None}
        got = shown_only(slip, data_dir, book, planned=planned, extra_day_yuan=extra_day_yuan)
        warning = log_preview_safe(data_dir, slip, False) if log else None
        return {**base, "display_only": True, "diagnosis": got["diagnosis"],
                "diagnosis_lines": got["diagnosis"].get("lines", []),
                "verdicts": got["verdicts"], "ratio": got["ratio"],
                "review_lines": [*quota, *got["lines"]], "discipline": got["discipline"],
                "reminders": [*prize, *white_line_reminders(slip, data_dir),
                              *min_face_reminders(slip)],
                "pact_lines": free_pact_lines(slip, data_dir, planned), "log_warning": warning}
    if is_free:
        # 额度内的自由票不审票、不否决（宪法 §4）：只报额度与两条承诺
        warning = log_preview_safe(data_dir, slip, False) if log else None
        return {**base, "pact_lines": free_pact_lines(slip, data_dir, planned),
                "log_warning": warning}
    if slip.channel in POOL_CHANNELS:
        # 进球彩（P-08b2406b）、半全场只入账：没有市场价，不诊断、不审票；除本期合计外不否决
        zh = CHANNEL_ZH[slip.channel]
        lines = [f"{zh}只入账：不做预审否决，注金进月净值与止损口径"]
        if book is not None:
            lines = [f"{zh}只入账：除本期合计外不做预审否决，注金进月净值与止损口径"]
        return {**base, "p": None, "review_lines": [*quota, *lines],
                "discipline": [x for x in (water, period) if x], "vetoed": bool(water or period)}
    diagnosis = diagnose_slip(slip, data_dir, planned)
    verdict = review_verdict(slip, diagnosis, data_dir)
    brake = brake_line(data_dir, slip.placed_at)
    issue_brake = period if book is not None else issue_brake_line(
        slip, data_dir, extra_yuan=extra_issue_yuan)
    if book is not None:                 # 27001 起：同组排在前面的只数常规的足彩票
        extra_issue_yuan = book.regular_yuan(ahead, ZUCAI_CHANNELS)
    day_cap = day_cap_line(slip, data_dir, extra_yuan=extra_day_yuan)
    discipline = [x for x in (water, issue_brake, day_cap) if x] + money_discipline_lines(
        slip, data_dir, planned=planned, extra_yuan=extra_issue_yuan, book=book)
    # 月度止损触发、期级刹车超帽、日帽超帽（宪法 §4）与 V1/V2 同级否决（2026-10-06）：
    # 预审否决，登记不受此限——连亏之后最需要这条线的时候，不该只靠意志力读一行字
    vetoed = bool(verdict["vetoed"] or brake.startswith("⛔") or discipline)
    warning = log_preview_safe(data_dir, slip, vetoed) if log else None
    return {**base, "diagnosis": diagnosis,
            "diagnosis_lines": diagnosis.get("lines", []), "verdicts": verdict["verdicts"],
            "ratio": verdict["ratio"], "review_lines": [*quota, *verdict["lines"]],
            "discipline": discipline, "brake_line": brake, "vetoed": vetoed,
            "reminders": [*white_line_reminders(slip, data_dir), *min_face_reminders(slip),
                          *ttg_reminders(slip, data_dir), *base["reminders"]],
            "pact_lines": single_pact_lines(data_dir, [slip, *planned]),
            "log_warning": warning}


def _quota_lines(slip: BetSlip, book) -> list[str]:
    """27001 起每张按期玩法的票都报一行额度；自由票另写放没放下。"""
    if book is None:
        return []
    if book.new:
        return [f"自由票 ¥{slip.stake_yuan:,}：在本期上限里，审票只显示，不拦、不记破例"
                if book.is_free(slip) else
                f"放不进本期上限：这张 ¥{slip.stake_yuan:,} 整张记破例", book.text]
    if not book.is_free(slip) and (slip.underwater or not slip.free):
        return [book.text]
    if book.is_free(slip):
        where = "水下额度" if slip.underwater else "额度"
        return [f"自由票 ¥{slip.stake_yuan:,}：在{where}里，不审票、不记破例", book.text]
    return [f"自由额度放不下这张 ¥{slip.stake_yuan:,}（剩 ¥{book.free_left:,}）→ 按常规票走",
            book.text]


def single_pact_lines(data_dir: Path, slips) -> list[str]:
    """「本期承诺：守 / 破」（P-6b6f1c73，Jun 2026-12-11 签）：只报一行，不进 `discipline`、
    不算否决、不改退出码、不记码。读不了（坏包等）不挡预审与登记，照实写一行。"""
    from nutmeg.decision.single_pact import pact_lines

    try:
        return pact_lines(data_dir, list(slips))
    except Exception as exc:  # noqa: BLE001 —— 承诺行出错不挡预审 / 登记
        return [f"本期承诺：没核（{exc!r}）"[:160]]


def register_reviewed(slip: BetSlip, data_dir: Path, *, free_said_at: str = "",
                      carry_free: bool = True) -> dict:
    """带审票登记（宪法 §6：审票随票入账）。纪律否决记码不拦登记。
    自由票标记先过 `free_allowance.settle_mark`，不合条件抛 `BetslipError`、不写盘。

    返回 `brake_line` 是登记**之后**的月度止损状态（这张票已算进待结）。"""
    from nutmeg.decision.free_allowance import (
        book_for,
        channel_notes,
        settle_mark,
        water_line,
    )
    from nutmeg.decision.recommended import estimate_line
    from nutmeg.decision.review import review_record

    data_dir = Path(data_dir)
    settle_mark(slip, data_dir, said_at=free_said_at, carry=carry_free)
    book = book_for(slip, data_dir) if slip.purchased else None
    is_free = book is not None and book.is_free(slip)
    quota = [*_quota_lines(slip, book), *channel_notes(slip, data_dir, book)]
    period = period_total_line(slip, data_dir, book) if book is not None and not is_free else None
    water = water_line(slip, book)
    if slip.channel in POOL_CHANNELS:
        summary = register_slip(data_dir, slip)
        return {"summary": summary,
                "lines": [f"{CHANNEL_ZH[slip.channel]}只入账：结算前按全损计进实质余量", *quota,
                          *(x for x in (water, period) if x)],
                "after_kickoff": False, "brake_line": brake_line(data_dir, slip.placed_at)}
    slip.diagnosis = diagnose_slip(slip, data_dir)
    slip.first_kickoff = first_kickoff(slip, data_dir)
    if (prize := estimate_safe(slip, data_dir)) is not None:
        old = next((s for s in load_slips(data_dir) if s.slip_id == slip.slip_id), None)
        kept = (old.diagnosis.get("prize_estimate")
                if old is not None and old.faces == slip.faces else None)
        # 停售前存过的不被后来「算不了」盖掉：日后要拿它和实际奖金对
        prize = kept if "missing" in prize and kept else prize
        slip.diagnosis["prize_estimate"] = prize
        quota = [*quota, estimate_line(prize)]
    if is_free and book.new:
        got = shown_only(slip, data_dir, book)
        slip.diagnosis["review"] = got["record"]
        pact = free_pact_lines(slip, data_dir)
        summary = register_slip(data_dir, slip)
        return {"summary": summary,
                "lines": [*quota, *slip.diagnosis.get("lines", []), *got["lines"],
                          *got["discipline"], *pact],
                "after_kickoff": bool(slip.deviation_after_kickoff),
                "brake_line": brake_line(data_dir, slip.placed_at)}
    if is_free:
        slip.diagnosis["review"] = {"skipped": "free", "vetoed": False, "codes": []}
        pact = free_pact_lines(slip, data_dir)       # 登记前算：同票号的旧行被这张替换
        summary = register_slip(data_dir, slip)
        return {"summary": summary, "lines": [*quota, *pact],
                "after_kickoff": bool(slip.deviation_after_kickoff),
                "brake_line": brake_line(data_dir, slip.placed_at)}
    # 审票记录随票入账（宪法 §6）：否决了仍买是事实，账房按它出「否决仍买」一行；
    # 审票自己出错也不挡登记（登记是事实），留痕
    try:
        verdict = review_verdict(slip, slip.diagnosis, data_dir)
        slip.diagnosis["review"] = review_record(verdict)
    except Exception as exc:  # noqa: BLE001
        verdict = {"lines": [f"审票失败：{exc!r}"[:160]]}
        slip.diagnosis["review"] = {"error": repr(exc)[:200]}
    if book is None:
        period = issue_brake_line(slip, data_dir)
    discipline = [x for x in (water, period,
                              day_cap_line(slip, data_dir), brake_line(data_dir, slip.placed_at),
                              *money_discipline_lines(slip, data_dir, book=book))
                  if x and x.startswith("⛔")]
    if discipline and "error" not in slip.diagnosis["review"]:
        record = slip.diagnosis["review"]
        record["vetoed"] = True
        record["codes"] = [*record["codes"],
                           *_codes(discipline)]
    pact = single_pact_lines(data_dir, [slip])       # 登记前算：同 slip_id 的旧行被这张替换
    summary = register_slip(data_dir, slip)
    return {"summary": summary,
            "lines": [*quota, *slip.diagnosis.get("lines", []), *verdict["lines"],
                      *[x for x in discipline if not any(
                          w in x for w in ("止损", "已触发", "／月池"))], *pact],
            "after_kickoff": bool(slip.deviation_after_kickoff),
            "brake_line": brake_line(data_dir, slip.placed_at)}


def set_free(data_dir: Path, slip_id: str, *, on: bool, said_at: str = "") -> dict:
    """给已登记的票改自由票标记（开球前）：按改后的身份重过一遍带审票登记，票面与理由不动。"""
    slip = next((s for s in load_slips(data_dir) if s.slip_id == slip_id), None)
    if slip is None:
        raise BetslipError(f"登记簿里没有 {slip_id}")
    from nutmeg.decision.bankroll import pool_rules

    if pool_rules(slip.placed_at):
        raise BetslipError(f"{slip_id} 是 2027-01-01 起下单的：一期上限之内自动算自由票，"
                           "登记时定下，不用标也不改")
    if slip.free == on:
        raise BetslipError(f"{slip_id} 已经{'是' if on else '不是'}自由票")
    slip.free = on
    return register_reviewed(slip, data_dir, free_said_at=said_at, carry_free=on)
