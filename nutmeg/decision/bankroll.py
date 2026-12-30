"""月度止损（设计系列第 7 条，2026-10-01）：期级刹车之上的账户级刹车。

宪法 §4 只有「连续两期全灭 → 次期减半或空仓」；26131–26134 十天真实净值约 −¥3,400，
两次行权都是负样本。本模块只做算术：从记分牌 `tickets` 汇总本月净值，与止损线比较，
给 `betslip preview/register` 打印状态。⛔不阻断登记（登记是事实）；2026-10-06 起止损触发
与期级刹车超帽在**预审**记否决（退出码 1），登记照收、审票结论随票入账。
"""

from __future__ import annotations

from datetime import date as _date
from pathlib import Path

from nutmeg.decision.betslip import CHANNEL_ZH, ZUCAI_CHANNELS, is_pool_key
from nutmeg.decision.files import read_json

MONTHLY_STOP_LOSS_YUAN = 15000
"""现行的月线＝月池 ¥15,000（Jun 2026-12-31 签，2027-01-01 起下单的票；宪法 §4「月池」）：实质净额
≤ −15,000 → 池子用完，当月剩下的期每期预算砍半，不停买。改数那一刻 12 月净 −11,126、含待结
−13,092，已在旧线 −8,000 以下（第三次挪线，在越线后）。12 月 31 日及以前下单的仍按旧线
`OLD_STOP_LOSS_YUAN`，旧线的来历：
月净值 ≤ −8,000 → 空仓到月底。2026-10-01 主循环提案 3,000（约等于 09-20 以来十天的真实
亏损）；2026-10-11 Jun 改为 6,000——当时 10 月净值 −2,940、距旧线 ¥60、26137 三张刚全灭；
2026-10-18 20:15 Jun 再改为 8,000——当时计入待结票后 10 月净值 −6,165、已破 6,000 线 ¥165。
改数只改这里与宪法 §4。"""

STOP_LOSS_HISTORY = (("2026-10-01", 3000), ("2026-10-11", 6000), ("2026-10-18", 8000),
                     ("2027-01-01", 15000))
"""止损线历史（生效日, 线），出处＝设计系列第 ⑦ 条与上面 docstring。最后一项必须等于
`MONTHLY_STOP_LOSS_YUAN`（测试守）；改线时两处一起改。"""

OLD_STOP_LOSS_YUAN = 8000
POOL_FROM = "2027-01-01"
"""从这天起**下单**的票按月池那套规则
（Jun 2026-12-31「签，照稿落，2027-01-01 起算，竞彩停到月底」）；
之前下单的（包括 12-31 买的 27001 期）仍按旧规则。两套按下单日分，
数都在本模块与 `free_allowance`。"""


def pool_rules(day) -> bool:
    """这一天（YYYY-MM-DD，或月份 YYYY-MM）下单按不按月池规则。"""
    text = str(day or "")
    return text[:4].isdigit() and text[:7] >= POOL_FROM[:7]


def month_line(day) -> int:
    """这一天下单看哪条月线：月池 15,000，或旧止损线 8,000（更早的月份照旧用 8,000 回看）。"""
    return MONTHLY_STOP_LOSS_YUAN if pool_rules(day) else OLD_STOP_LOSS_YUAN


# Jun 2026-12-30「可以先定一万二」「水下8000 以后每期控制到500以内」：改数只改这里与宪法 §4
# 两条都只管 2026-12-31 及以前下单的票；之后并进月池
MONTH_BUDGET_YUAN = 12000
MONTH_BUDGET_FROM = "2026-12"
"""月预算：当月所有玩法的票钱，竞彩算在内。配速目标，不是硬线——超了不拦、不记破例，只写明。"""
OLD_WATER_ISSUE_YUAN = 500
"""旧规则：水下（当月实质净额到了止损线）之后每期实票合计的上限，27001 期起。"""
WATER_ISSUE_YUAN = 750
"""月池用完后每期实票合计的上限（Jun「砍半后上限按 750」）：一期上限 1,500 的一半。"""
WATER_CHANNELS = ZUCAI_CHANNELS
"""到线后能买的玩法：任九和胜负彩；进球彩、半全场只出纸面。竞彩：旧规则不归这条管，
月池用完后停到月底，要买整张记破例。"""


def water_yuan(day) -> int:
    return WATER_ISSUE_YUAN if pool_rules(day) else OLD_WATER_ISSUE_YUAN


def water_rule(day) -> str:
    """到线后那条规则的一句话；预审、账房、页面同一句，跟着上面的常量走。`day`＝下单日或月份。"""
    return (f"每期只买{'和'.join(CHANNEL_ZH[c] for c in WATER_CHANNELS)}、"
            f"实票合计 ≤¥{water_yuan(day):,}")


def stop_loss_on(day: str) -> int | None:
    """某日（YYYY-MM-DD）生效的止损线；10-01 之前没有月度止损 → None（账房曲线不画线）。"""
    line = None
    for since, value in STOP_LOSS_HISTORY:
        if str(day)[:10] >= since:
            line = value
    return line


def ticket_day(key: str, data_dir: Path) -> str | None:
    """记分牌 tickets 键 → 归属日（YYYY-MM-DD）：`jczq-YYYYMMDD` 按日期；足彩期号按
    `<issue>-issue.json` 的 sale_deadline；找不到 → None（不猜）。归月 / 归日只有这一处口径。"""
    if key.startswith("jczq-") and len(key) == 13 and key[5:].isdigit():
        return f"{key[5:9]}-{key[9:11]}-{key[11:13]}"
    if is_pool_key(key):
        # 进球彩（P-08b2406b）、半全场没有期次文件：停售日由 `encode_jqc_issue` /
        # `encode_bqc_issue` 记在记分牌条目的 `day`
        sb = read_json(Path(data_dir) / "scoreboard.json", {}) or {}
        day = str(((sb.get("tickets") or {}).get(key) or {}).get("day") or "")
        return day[:10] if len(day) >= 10 and day[4] == day[7] == "-" else None
    issue_doc = read_json(Path(data_dir) / "zucai" / f"{key}-issue.json")
    deadline = str((issue_doc or {}).get("sale_deadline") or "")
    return deadline[:10] if len(deadline) >= 10 and deadline[4] == deadline[7] == "-" else None


def ticket_month(key: str, data_dir: Path) -> str | None:
    """记分牌 tickets 键 → 所属月份（`ticket_day` 的前 7 位）；找不到 → None。"""
    day = ticket_day(key, data_dir)
    return day[:7] if day else None


def month_net(data_dir: Path, month: str, *, scoreboard_path: Path | None = None) -> dict:
    """{month, net, stake, entries:[(key, net)], unknown:[key]}，只算 net 是数字的条目。"""
    sb = read_json(scoreboard_path or Path(data_dir) / "scoreboard.json", {}) or {}
    entries, unknown = [], []
    net = stake = 0.0
    for key, doc in (sb.get("tickets") or {}).items():
        if not isinstance(doc, dict) or not isinstance(doc.get("net"), int | float):
            continue
        when = ticket_month(key, data_dir)
        if when is None:
            unknown.append(key)
            continue
        if when != month:
            continue
        entries.append((key, float(doc["net"])))
        net += float(doc["net"])
        stake += float(doc.get("stake") or 0)
    return {"month": month, "net": round(net, 2), "stake": round(stake, 2),
            "entries": entries, "unknown": unknown}


def with_pending(summary: dict, pending: dict | None, *,
                 stop_loss: int | None = None) -> dict:
    """「实质余量」的唯一推导（2026-10-30 Task 10.1）：已结净值减待结实购票注金（按全损计）。
    `tripped` / `room` 只有这一种口径——预审、各页、当日报告、账房月报都从这里出。"""
    if stop_loss is None:
        stop_loss = month_line(summary["month"])
    pend = pending or {"n": 0, "stake": 0.0}
    effective = round(summary["net"] - float(pend.get("stake") or 0), 2)
    return {**summary, "stop_loss": stop_loss, "tripped": effective <= -stop_loss,
            "pool": pool_rules(summary["month"]), "pending": pend, "effective_net": effective,
            "room": round(stop_loss + effective, 2)}


def brake_state(data_dir: Path, today: _date, *, stop_loss: int | None = None,
                scoreboard_path: Path | None = None, pending: dict | None = None) -> dict:
    """`pending`＝账房 `pending_ledger` 的 {n, stake}：待结实购票按注金全损计（2026-10-28；
    26149/26150 两期预审报「余 ¥766」实 ¥78，都是只读了已结账）。调用方给，本模块不读登记簿；
    要带登记簿的完整状态用 `precheck.month_brake`。"""
    month = today.strftime("%Y-%m")
    summary = month_net(data_dir, month, scoreboard_path=scoreboard_path)
    return with_pending(summary, pending, stop_loss=stop_loss)


def status_line(state: dict) -> str:
    pend = state.get("pending") or {"n": 0}
    base = (f"本月净 {state['net']:+,.0f}（{len(state['entries'])} 条入账"
            + (f"，待结 {pend['n']} 张 ¥{pend['stake']:,.0f} 按全损计 → 实质 "
               f"{state['effective_net']:+,.0f}" if pend.get("n") else "")
            + ("）／月池 ¥" if state.get("pool") else "）／止损线 −") + f"{state['stop_loss']:,}")
    if state["tripped"] and state.get("pool"):
        return (f"⛔{base} → 本月池子已用完，按宪法 §4 每期预算砍半：{water_rule(state['month'])}，"
                "在内的不拦、不记破例；其余的（含竞彩）要买按整张票记破例")
    if state["tripped"]:
        return (f"⛔{base} → 本月已越止损线，按宪法 §4 常规票停买到月底；27001 期起"
                f"{water_rule(state['month'])}，在内的不审、不记破例，其余要买按整张票记破例")
    line = f"{base} → 还有 ¥{state['room']:,.0f} 空间"
    if state.get("unknown"):
        line += f"（{len(state['unknown'])} 条无法归月未计）"
    return line


ZUCAI_SLIP_CAP_YUAN = 800
"""足彩每期单票复式基准。2026-10-12 Jun 定 400→800（那一刻 10 月净 −2,940、26137/26138 六张全灭）；
两票合计 1,600 与日总帽 2,000 不变。机器初稿帽 26190 起改用现行一张的上限 ¥512
（`zucai_draft.default_cap`），不再与它同数；gym 回放仍用 400。
改数只改这里与宪法 §4。"""

DAILY_CAP_YUAN = 2000
"""日总帽（所有渠道，按下单日 `placed_at` 合计；宪法 §4 原数）。2026-10-12 起入预审：超帽记 ⛔
（退出码 1），登记不受限。"""

BRAKE_SLIP_YUAN = ZUCAI_SLIP_CAP_YUAN // 2
BRAKE_ISSUE_YUAN = 800
"""期级刹车（宪法 §4「连续两期全灭 → 次期减半」）：复式 ≤ 单票基准的一半、
同期合计 ≤ 两票合计 1,600 的一半。单票 ¥400 是刹车期唯一的单票帽（Jun 2026-12-28），
机器初稿的刹车档也取它（`zucai_draft.build_draft`）。"""


def day_cap_check(placed_at: str, stake_yuan: int, *, already_yuan: int = 0,
                  cap: int = DAILY_CAP_YUAN) -> str | None:
    """这张票连同同一下单日已登记实购的（所有渠道）超过日总帽 → 一行 ⛔；否则 None。
    已买多少由调用方从登记簿算（本模块不读登记簿）。"""
    if already_yuan + stake_yuan <= cap:
        return None
    return (f"⛔日帽：{str(placed_at)[:10]} 已买 ¥{already_yuan:,} + 这张 ¥{stake_yuan:,} "
            f"> 日总帽 ¥{cap:,}（宪法 §4）→ 超帽（改票后再审；人坚持就登记并另立裁决）")


def _wiped(doc: dict) -> bool | None:
    """记分牌一期：全灭 True / 有派奖 False / 缺数 None（不猜）。"""
    payout, stake, net = doc.get("payout"), doc.get("stake"), doc.get("net")
    if isinstance(payout, int | float):
        return payout == 0
    if isinstance(stake, int | float) and isinstance(net, int | float) and stake > 0:
        return net == -stake
    return None


STANDING_PRECOMMIT_KEY = "precommit-standing"
"""常设期前定额在记分牌 `adjudications` 里的键（2026-12-07 Jun：「预算不用每次都问我，每个月8000，
每期 1000，单张最多520」；2026-12-14 Jun 把单票提到 ¥800，每期 1,000 与月止损不变；2026-12-19 Jun
「替换成新口径」：26187 起胜负彩一张 ≤¥512、任九 1–2 张合计 ≤¥512、一期最多 3 张、合计 ≤¥1,024——
单票与每期写成 `account standing --from-issue 26187 --slip-yuan 512 --issue-yuan 1024`，任九合计与
张数在 `renjiu_cap_check` / `slip_group.tickets_per_issue`；月止损、刹车、中奖后不加码不变）。
数只在记分牌里，改数＝再写一次，不改代码。"""


def standing_caps(adjudications: dict, issue: str) -> dict | None:
    """常设期前定额：`adjudications["precommit-standing"]["standing"]` =
    {from_issue, slip_yuan, issue_yuan}，期号 ≥ from_issue 的每一期都生效，不用再每期写。
    只进 `issue_brake` 的取更严，从不放宽。缺字段 / 期号不是数字 → None（不猜）。"""
    entry = adjudications.get(STANDING_PRECOMMIT_KEY)
    standing = entry.get("standing") if isinstance(entry, dict) else None
    if not isinstance(standing, dict) or not str(issue).isdigit():
        return None
    since = str(standing.get("from_issue") or "")
    if not since.isdigit() or int(issue) < int(since):
        return None
    try:
        slip, total = int(standing["slip_yuan"]), int(standing["issue_yuan"])
    except (KeyError, TypeError, ValueError):
        return None
    return {"reason": f"常设定额 {STANDING_PRECOMMIT_KEY}", "slip_yuan": slip, "issue_yuan": total}


def issue_brake(data_dir: Path, issue: str, *, scoreboard_path: Path | None = None,
                standing: bool = True) -> dict | None:
    """这一期要不要按刹车档（2026-10-06：从「只在初稿里给个刹车档」改成预审否决）。

    三个来源：① 记分牌里本期之前**有下注**的最近两期都全灭；② 记分牌 `adjudications` 里
    针对本期的事前承诺（`caps.issue == 本期`，可带 slip_yuan / issue_yuan 覆盖默认减半）；
    ③ 常设期前定额（`precommit-standing`，2026-12-07 Jun，`standing_caps`）。
    ①可被 Jun 显式行权覆盖（宪法 §4，2026-11-29 26174 起落码）：`adjudications` 里
    `override.issue == 本期` 的数换掉减半数，不越过常规帽（单票 800、合计 1,600）；
    ②③照样取更严（覆盖放不开常设定额）；没有①时覆盖不生出刹车。
    `standing=False`＝不看③：2027-01-01 起买票的上限在代码里（一期 1,500），记分牌那条
    512 / 1,024 只剩分析链主形的预算（`final_reconcile.caps`），不再管实票。
    → {"reason", "slip_yuan", "issue_yuan"} 或 None。"""
    sb = read_json(scoreboard_path or Path(data_dir) / "scoreboard.json", {}) or {}
    found = []
    tickets = sb.get("tickets") or {}
    prior = sorted((k for k, d in tickets.items()
                    if k.isdigit() and k < str(issue) and isinstance(d, dict)
                    and ((d.get("stake") or 0) > 0 or (d.get("net") or 0) < 0)), reverse=True)[:2]
    adjudications = sb.get("adjudications") or {}
    if len(prior) == 2 and all(_wiped(tickets[k]) is True for k in prior):
        wiped = {"reason": f"连续两期全灭（{prior[1]}、{prior[0]}）",
                 "slip_yuan": BRAKE_SLIP_YUAN, "issue_yuan": BRAKE_ISSUE_YUAN}
        for key, adj in adjudications.items():
            over = adj.get("override") if isinstance(adj, dict) else None
            if isinstance(over, dict) and str(over.get("issue")) == str(issue):
                wiped["slip_yuan"] = min(int(over.get("slip_yuan") or BRAKE_SLIP_YUAN),
                                         ZUCAI_SLIP_CAP_YUAN)
                wiped["issue_yuan"] = min(int(over.get("issue_yuan") or BRAKE_ISSUE_YUAN),
                                          2 * ZUCAI_SLIP_CAP_YUAN)
                wiped["reason"] += f"；Jun 覆盖 {key}"
        found.append(wiped)
    for key, adj in adjudications.items():
        caps = adj.get("caps") if isinstance(adj, dict) else None
        if isinstance(caps, dict) and str(caps.get("issue")) == str(issue):
            found.append({"reason": f"事前承诺 {key}",
                          "slip_yuan": int(caps.get("slip_yuan") or BRAKE_SLIP_YUAN),
                          "issue_yuan": int(caps.get("issue_yuan") or BRAKE_ISSUE_YUAN)})
    if standing and (always := standing_caps(adjudications, issue)) is not None:
        found.append(always)
    if not found:
        return None
    # 承诺只能收紧不能放宽（2026-11-08）：此前承诺优先，承诺 ¥800 会把刹车的 ¥400 放开
    return {"reason": "；".join(f["reason"] for f in found),
            "slip_yuan": min(f["slip_yuan"] for f in found),
            "issue_yuan": min(f["issue_yuan"] for f in found)}


def shown_brake(data_dir: Path, issue: str, day) -> dict | None:
    """页面上「刹车档」那一格：旧规则照 `issue_brake`；月池规则下只剩刹车与当期承诺，并写明它只管
    超出一期上限的票和同日竞彩（宪法 §4）。"""
    if not pool_rules(day):
        return issue_brake(data_dir, issue)
    got = issue_brake(data_dir, issue, standing=False)
    return got and {**got, "reason": got["reason"] + "；只管超出一期上限的票和同日竞彩"}


def write_precommit(data_dir: Path, issue: str, *, slip_yuan: int, issue_yuan: int,
                    note: str = "", now: str = "") -> str:
    """期前定额（2026-11-08 Jun 批）：开包前把本期单票 / 合计上限写进记分牌 `adjudications`，
    预审按刹车同级否决。同期再写覆盖上一条；只能收紧刹车（见 `issue_brake`）。"""
    from datetime import datetime

    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.scoreboard import update_scoreboard

    key = f"precommit-{issue}"
    entry = {
        "caps": {"issue": str(issue), "slip_yuan": int(slip_yuan), "issue_yuan": int(issue_yuan)},
        "note": note, "at": now or datetime.now(BJ).isoformat(timespec="seconds")}
    update_scoreboard(Path(data_dir) / "scoreboard.json",
                      lambda sb: sb.setdefault("adjudications", {}).__setitem__(key, entry))
    return key


def write_standing_precommit(data_dir: Path, *, from_issue: str, slip_yuan: int, issue_yuan: int,
                             said: str = "", note: str = "", now: str = "") -> str:
    """常设期前定额（2026-12-07 Jun「预算不用每次都问我」）：写一次，从 from_issue 起每期生效，
    预审按刹车同级否决；刹车、当期承诺、刹车覆盖在时各取更严。再写覆盖上一条。"""
    from datetime import datetime

    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.scoreboard import update_scoreboard

    entry = {
        "standing": {"from_issue": str(from_issue), "slip_yuan": int(slip_yuan),
                     "issue_yuan": int(issue_yuan)},
        "by": "Jun", "said": said, "note": note,
        "at": now or datetime.now(BJ).isoformat(timespec="seconds")}
    update_scoreboard(Path(data_dir) / "scoreboard.json",
                      lambda sb: sb.setdefault("adjudications", {}).__setitem__(
                          STANDING_PRECOMMIT_KEY, entry))
    return STANDING_PRECOMMIT_KEY


POST_WIN_ISSUES = 3
"""中奖后不加码（2026-11-08 Jun 批）：中奖期之后这么多期，本期合计不高于中奖前三期有下注的
均投入。依据 Jun 29 期足彩实票：中奖后下一期均 ¥750，连亏 ≥3 期 ¥639（没有追亏，有赢后加码）。"""


def issues_since(data_dir: Path, earlier: str, issue: str) -> int | None:
    """`issue` 是 `earlier` 之后的第几期（下一期＝1）。期号每年从 001 重编：同一年里官方编号连着、
    直接数；跨年＝上一年 `earlier` 之后还剩几期＋今年的序号。上一年最后一期取期次文件与官方奖金
    缓存里最大的期号（26190 的下一期是 27001）；隔了一整年以上 → None（不猜）。"""
    from nutmeg.gym.prizes import load_prizes

    earlier, issue = str(earlier), str(issue)
    years = int(issue[:2]) - int(earlier[:2])
    if years == 0:
        return int(issue) - int(earlier)
    if years != 1:
        return None
    zucai = Path(data_dir) / "zucai"
    known = {p.name.removesuffix("-issue.json") for p in zucai.glob("*-issue.json")}
    known |= set(load_prizes(zucai))
    last = max((k for k in known if k.isdigit() and k[:2] == earlier[:2]), default=earlier)
    return max(int(last) - int(earlier), 0) + int(issue[2:])


def post_win_check(data_dir: Path, issue: str, stake_yuan: int, *, already_yuan: int = 0,
                   scoreboard_path: Path | None = None) -> str | None:
    """本期在最近一次中奖之后 3 期内，且这张连同本期已买超过中奖前三期均投入 → 一行 ⛔。"""
    sb = read_json(scoreboard_path or Path(data_dir) / "scoreboard.json", {}) or {}
    tickets = {k: d for k, d in (sb.get("tickets") or {}).items()
               if k.isdigit() and isinstance(d, dict) and (d.get("stake") or 0) > 0}
    if not str(issue).isdigit():
        return None
    hits = sorted(k for k, d in tickets.items() if k < str(issue) and (d.get("payout") or 0) > 0)
    if not hits:
        return None
    hit = hits[-1]
    gap = issues_since(data_dir, hit, str(issue))
    before = sorted(k for k in tickets if k < hit)[-3:]
    if gap is None or not 1 <= gap <= POST_WIN_ISSUES or not before:
        return None
    base = sum(float(tickets[k]["stake"]) for k in before) / len(before)
    total = already_yuan + stake_yuan
    if total <= base:
        return None
    return (f"⛔中奖后不加码：{hit} 中奖后第 {gap} 期，本期合计 ¥{total:,} > 中奖前三期均 "
            f"¥{base:,.0f}（{'、'.join(before)}）→ 超额（改票后再审；人坚持就登记并另立裁决）")


# P-b3047174（26147 提案②，Jun 2026-11-23 签 ≤¥100）；
# Jun 2026-11-24 改签 ≤¥512（P-85fd1e02，26169 出票前）
SFC_ISSUE_CAP_YUAN = 512
SFC_POOL_CAP_YUAN = 768
SFC_POOL_SLIP_YUAN = 512
RENJIU_POOL_CAP_YUAN = 256
"""2027-01-01 起下单的推荐位配额（宪法 §4，Jun 2026-12-31 签）：胜负彩大奖形最多两张、合计 ≤¥768、
每张 ≤¥512；任九一张 ≤¥256。一期上限之内超了只显示、不拦。分析链主形的帽仍是两个 512。"""


def sfc_cap_check(stake_yuan: int, *, already_yuan: int = 0, day="") -> str | None:
    """胜负彩一期合计只买 ≤¥512（原 ≤¥100，Jun 2026-11-24 改签）：
    这张连同本期已买的胜负彩超了 → 一行 ⛔。

    来由：胜负彩 14 场全对的事前概率多在千分之一上下（26168 T1 ¥512、0.11%、9/14）。
    「不与任九共享裸单」那半条由 V2 管，这里只管钱。"""
    total = already_yuan + stake_yuan
    if pool_rules(day):
        if total <= SFC_POOL_CAP_YUAN and stake_yuan <= SFC_POOL_SLIP_YUAN:
            return None
        return (f"⛔胜负彩上限：这张 ¥{stake_yuan:,}、本期胜负彩合计 ¥{total:,}；一张 "
                f"≤¥{SFC_POOL_SLIP_YUAN}、合计 ≤¥{SFC_POOL_CAP_YUAN}（Jun 2026-12-31 签）")
    if total <= SFC_ISSUE_CAP_YUAN:
        return None
    return (f"⛔胜负彩上限：本期胜负彩合计 ¥{total:,} > ¥{SFC_ISSUE_CAP_YUAN}"
            "（Jun 2026-11-24 改签；改票后再审，人坚持就登记并另立裁决）")


RENJIU_ISSUE_CAP_YUAN = 512
RENJIU_CAP_FROM = 26187
"""2026-12-19 Jun「替换成新口径」：26187 起任九 1–2 张、一期合计 ≤¥512（胜负彩一张 ≤¥512 照
`SFC_ISSUE_CAP_YUAN`；每期合计 ≤¥1,024 与单票 ≤¥512 走常设定额 `account standing`）。"""


def renjiu_cap_check(issue, stake_yuan: int, *, already_yuan: int = 0, day="") -> str | None:
    """26187 起任九一期合计 ≤¥512：这张连同本期已买的任九超了 → 一行 ⛔；更早的期不查。"""
    s = str(issue or "").strip()
    if not s.isdigit() or int(s) < RENJIU_CAP_FROM:
        return None
    total = already_yuan + stake_yuan
    if pool_rules(day):
        return None if total <= RENJIU_POOL_CAP_YUAN else (
            f"⛔任九上限：本期任九合计 ¥{total:,} > ¥{RENJIU_POOL_CAP_YUAN}（Jun 2026-12-31 签）")
    if total <= RENJIU_ISSUE_CAP_YUAN:
        return None
    return (f"⛔任九上限：本期任九合计 ¥{total:,} > ¥{RENJIU_ISSUE_CAP_YUAN}"
            "（Jun 2026-12-19 新口径；改票后再审，人坚持就登记并另立裁决）")


def brake_check(data_dir: Path, issue: str, stake_yuan: int, *,
                already_yuan: int = 0) -> str | None:
    """本期刹车生效且这张票（或连同本期已买的）超帽 → 一行 ⛔；否则 None。"""
    brake = issue_brake(data_dir, issue) if issue else None
    if not brake:
        return None
    over_slip = stake_yuan > brake["slip_yuan"]
    over_issue = already_yuan + stake_yuan > brake["issue_yuan"]
    if not (over_slip or over_issue):
        return None
    return (f"⛔刹车：{brake['reason']} → 本期复式 ≤¥{brake['slip_yuan']}、合计 "
            f"≤¥{brake['issue_yuan']}；这张 ¥{stake_yuan:,}，连同本期已买 ¥{already_yuan:,} "
            "→ 超帽（改票后再审；人坚持就登记并另立裁决）")
