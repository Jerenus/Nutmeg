"""复盘编码器（Jun 2026-09-30）：把一天 / 一期的**事实**写进记分牌，判断栏留给人。

事实 = 每张实票的断腿、注金、派奖、净值；板面的市场 / 研究原判 / 主循环终判 Brier；
足彩的开奖串与处方命中数。写入 `scoreboard.json` 的 `tickets/<key>` 与 `balance_ledger/<key>`，
**只覆盖事实字段**，人写的 `key` / `board` / `note` 原样保留；同日重跑幂等。
出生事故：09-28 / 09-29 两天的这些数字都是主循环手算再手写进 JSON 的——记分牌是单一事实源，
事实部分不该靠人搬。
⛔不产生判断：链条、裁决、画像一律不碰。
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

from nutmeg.decision.betslip import BetSlip, load_slips, settle_slip
from nutmeg.decision.bj_time import aware, parse_bj
from nutmeg.decision.day_paths import PREVIEWS
from nutmeg.decision.faces import CODE_OF, FACE_OF
from nutmeg.decision.files import read_json
from nutmeg.decision.match_results import board_outcomes
from nutmeg.decision.scoreboard import update_scoreboard
from nutmeg.decision.scoring import brier
from nutmeg.decision.zucai_official import VOID, settle_results

HUMAN_FIELDS = ("key", "board", "note", "judgment", "rx")


def jczq_key(date: str) -> str:
    """记分牌里竞彩日的键沿用 `jczq-20260926` 写法（无横杠）。"""
    return f"jczq-{date.replace('-', '')}"


def results_for_board(data_dir: Path, date: str) -> dict | None:
    """板面日 D 的 90' 赛果（`match_results` 单一来源）；未封存 → None。"""
    return board_outcomes(data_dir, date) or None


def board_brier(data_dir: Path, date: str, results: dict) -> dict:
    """reads.json（prior/终判）+ overrides.jsonl（研究原判）× 赛果 → 三行 Brier。"""
    jczq_day = Path(data_dir) / "jczq" / "daily" / date
    reads = read_json(jczq_day / "reads.json", []) or []
    research: dict[str, dict] = {}
    for line in (jczq_day / "overrides.jsonl").read_text(encoding="utf-8").splitlines() \
            if (jczq_day / "overrides.jsonl").exists() else []:
        if line.strip():
            row = json.loads(line)
            research[row["research"].replace("research-", "").replace(".json", "")] = \
                row.get("research_belief") or {}
    per_match = []
    for read in reads:
        code = str(read.get("note") or "")[1:].split("|")[0]
        result = results.get(code)
        if not result or not read.get("prior") or not read.get("belief"):
            continue
        outcome = FACE_OF.get(str(result.get("outcome_90")))
        if outcome is None:
            continue
        prior, final = read["prior"], read["belief"]
        orig = research.get(code) or final
        per_match.append({
            "code": code, "outcome": CODE_OF[outcome], "tier": read.get("judgment_tier"),
            "market": round(brier(prior, outcome), 4),
            "research": round(brier(orig, outcome), 4),
            "final": round(brier(final, outcome), 4),
            "moved": any(abs(float(prior[f]) - float(final[f])) > 1e-9
                         for f in ("home", "draw", "away")),
        })
    deep = [m for m in per_match if m["tier"] == "deep_research"]

    def mean(items, key):
        return round(statistics.fmean(m[key] for m in items), 4) if items else None

    return {
        "n_matches": len(per_match), "n_deep": len(deep),
        "n_moved_final": sum(1 for m in per_match if m["moved"]),
        "market_brier": mean(per_match, "market"), "research_brier": mean(per_match, "research"),
        "final_brier": mean(per_match, "final"),
        "deep_market_brier": mean(deep, "market"), "deep_research_brier": mean(deep, "research"),
        "deep_final_brier": mean(deep, "final"),
        "per_match": per_match,
    }


def settle_day_slips(slips: list[BetSlip], results: dict,
                     prize_per_note: float | None = None,
                     sfc_prizes: tuple[float, float] | None = None) -> list[dict]:
    """逐票结算行。`prize_per_note` 是任九单注；胜负彩只认 `sfc_prizes`（一等、二等单注），
    没给就留待结——任九的单注不能派给胜负彩。"""
    rows = []
    for slip in slips:
        if slip.channel == "shengfucai":
            s = settle_slip(slip, results, sfc_prizes=sfc_prizes)
        else:
            s = settle_slip(slip, results, prize_per_note=prize_per_note)
        dead = [line.split(" ")[1] for line in s.detail if line.startswith("✗")]
        pending = [line.split(" ")[1] for line in s.detail if line.startswith("?")]
        rows.append({
            "id": slip.slip_id, "stake": slip.stake_yuan, "payout": s.payout_yuan,
            "result": f"{s.won_legs}/{len(slip.legs)} 腿"
                      + (f"，断 {'、'.join(dead)}" if dead else "")
                      + (f"，未结 {'、'.join(pending)}" if pending else "")
                      + (f"，中 {s.combos_won}/{s.combos_total} 注" if s.payout_yuan is not None
                         else "")
                      + (f"，二等 {s.second_notes} 注" if s.second_notes else ""),
            "dead_legs": dead, "pending_legs": pending,
        })
    return rows


def _merge(section: dict, key: str, facts: dict) -> dict:
    existing = section.get(key) or {}
    kept = {k: v for k, v in existing.items() if k in HUMAN_FIELDS}
    section[key] = {**existing, **facts, **kept}
    return section[key]


def encode_jczq_day(data_dir: Path, date: str, *, scoreboard_path: Path | None = None,
                    now: str | None = None) -> dict | None:
    """板面日 date 的实票与判断记分 → scoreboard；无赛果 → None（不伪造）。"""
    data_dir = Path(data_dir)
    results = results_for_board(data_dir, date)
    if not results:
        return None
    path = scoreboard_path or data_dir / "scoreboard.json"
    slips = [s for s in load_slips(data_dir, channel="jczq")
             if s.purchased and str(s.placed_at)[:10] == date]
    rows = settle_day_slips(slips, results)
    settled = [r for r in rows if r["payout"] is not None]
    facts = {
        "draw": " ".join(str(results[c]["outcome_90"]) for c in sorted(results)),
        "slips": rows, "stake": sum(r["stake"] for r in rows),
        "payout": round(sum(r["payout"] for r in settled), 2),
        "net": round(sum(r["payout"] for r in settled) - sum(r["stake"] for r in settled), 2),
        "encoded_at": now or "",
    }
    scores = board_brier(data_dir, date, results)

    def mutate(sb: dict) -> None:
        _merge(sb.setdefault("tickets", {}), jczq_key(date), facts)
        _merge(sb.setdefault("balance_ledger", {}), jczq_key(date),
               {k: v for k, v in scores.items() if k != "per_match"} | {"encoded_at": now or ""})
        sb["updated_at"] = now or sb.get("updated_at")

    update_scoreboard(path, mutate)
    return {"date": date, "slips": len(rows), "stake": facts["stake"], "net": facts["net"],
            "n_matches": scores["n_matches"], "market_brier": scores["market_brier"],
            "final_brier": scores["final_brier"]}


def _sfc_prizes(data_dir: Path, issue: str) -> tuple[float, float] | None:
    """官方奖金缓存里这一期胜负彩的（一等, 二等）单注；一等没出 → None（票留待结）。"""
    from nutmeg.gym.prizes import load_prizes

    row = load_prizes(Path(data_dir) / "zucai").get(issue) or {}
    first = (row.get("sfc_first") or {}).get("stake_amount")
    if first is None:
        return None
    return float(first), float((row.get("sfc_second") or {}).get("stake_amount") or 0.0)


def renjiu_prize(data_dir: Path, issue: str) -> float | None:
    """官方奖金缓存里这一期的任九单注（元）；没有、读不出或不是正数 → None。
    记账与路由的结账规则都只认这份缓存，不靠人抄。"""
    from nutmeg.gym.prizes import load_prizes

    row = load_prizes(Path(data_dir) / "zucai").get(str(issue)) or {}
    try:
        amount = float((row.get("renjiu") or {}).get("stake_amount"))
    except (TypeError, ValueError):
        return None
    return amount if amount == amount and 0 < amount < float("inf") else None


def ensure_issue_prizes(data_dir: Path, issue: str) -> str | None:
    """已开奖而官方奖金缓存里还没有这一期 → 先刷新一次；抓不到返回一句告警，照旧记账、票留待结。
    （26168 按 official → encode 的顺序跑，任九结了、胜负彩票留在待结。）"""
    from nutmeg.gym import prizes

    zdir = Path(data_dir) / "zucai"
    if str(issue) not in (read_json(zdir / "official-results.json", {}) or {}):
        return None
    if prizes.has_prizes(prizes.load_prizes(zdir).get(str(issue))):
        return None
    try:
        prizes.build_prize_cache(zdir)
    except Exception as exc:  # noqa: BLE001 — 抓取失败不该拦住记账
        return f"官方奖金缓存刷新失败（{exc}）；票留待结"
    return None


def encode_zucai_issue(data_dir: Path, issue: str, *, prize_per_note: float | None = None,
                       scoreboard_path: Path | None = None, now: str | None = None) -> dict | None:
    """期 issue 的开奖串、处方命中、实票结果 → scoreboard；无官方开奖串 → None。
    `prize_per_note`（任九单注）没给就取官方奖金缓存（2026-11-23：此前不给就把任九票留待结，
    要人去官方页抄一个数）；缓存里也没有才留待结。"""
    data_dir = Path(data_dir)
    if prize_per_note is None:
        prize_per_note = renjiu_prize(data_dir, str(issue))
    draw = (read_json(data_dir / "zucai" / "official-results.json", {}) or {}).get(str(issue))
    if not draw:
        return None
    outcomes = str(draw).split()
    results = settle_results(str(draw))
    judgment = read_json(data_dir / "zucai" / f"{issue}-judgment-v1.json", {}) or {}
    # 作废场不是赛果：处方账里既不算命中也不进分母
    prescribed = [no for no in sorted(judgment, key=int)
                  if isinstance(judgment.get(no), dict) and judgment[no].get("action")
                  and outcomes[int(no) - 1] != VOID]
    hits = [str(judgment[no]["action"]) for no in prescribed
            if outcomes[int(no) - 1] in str(judgment[no]["action"])]
    slips = [s for s in load_slips(data_dir, issue=str(issue)) if s.purchased]
    rows = settle_day_slips(slips, results, prize_per_note=prize_per_note,
                            sfc_prizes=_sfc_prizes(data_dir, str(issue)))
    settled = [r for r in rows if r["payout"] is not None]
    path = scoreboard_path or data_dir / "scoreboard.json"
    facts = {
        "draw": str(draw),
        "prescription": f"{len(hits)}/{len(prescribed)}" if prescribed else None,
        "slips": rows, "stake": sum(r["stake"] for r in rows),
        "payout": round(sum(r["payout"] for r in settled), 2) if settled else None,
        "net": (round(sum(r["payout"] for r in settled) - sum(r["stake"] for r in settled), 2)
                if settled else None),
        "prize_per_note": prize_per_note, "encoded_at": now or "",
    }
    facts["choices"] = choice_ledger(data_dir, str(issue), outcomes, slips)

    def mutate(sb: dict) -> None:
        _merge(sb.setdefault("tickets", {}), str(issue), facts)
        sb["updated_at"] = now or sb.get("updated_at")

    update_scoreboard(path, mutate)
    return {"issue": str(issue), "slips": len(rows), "prescription": facts["prescription"],
            "net": facts["net"], "choices": facts["choices"]}


def encode_jqc_issue(data_dir: Path, issue: str, *, draw: str, day: str,
                     prize_per_note: float | None = None,
                     scoreboard_path: Path | None = None, now: str | None = None) -> dict | None:
    """进球彩一期的实票结果 → scoreboard `tickets["jqc-<期>"]`（P-08b2406b：只入账）。
    `day`＝停售日（归月用，写进条目）；`prize_per_note`＝官方一等奖单注，没中的票用不到它。
    这一期没有实购票 → None。"""
    from nutmeg.decision.betslip import JQC_CHANNEL, jqc_issue_key, settle_jqc_slip

    return _encode_pool_issue(data_dir, jqc_issue_key(issue), JQC_CHANNEL, settle_jqc_slip,
                              draw=draw, day=day, prize_per_note=prize_per_note,
                              scoreboard_path=scoreboard_path, now=now)


def encode_bqc_issue(data_dir: Path, issue: str, *, draw: str, day: str,
                     prize_per_note: float | None = None,
                     scoreboard_path: Path | None = None, now: str | None = None) -> dict | None:
    """半全场一期的实票结果 → scoreboard `tickets["bqc-<期>"]`，写法同 `encode_jqc_issue`。"""
    from nutmeg.decision.betslip import BQC_CHANNEL, bqc_issue_key, settle_bqc_slip

    return _encode_pool_issue(data_dir, bqc_issue_key(issue), BQC_CHANNEL, settle_bqc_slip,
                              draw=draw, day=day, prize_per_note=prize_per_note,
                              scoreboard_path=scoreboard_path, now=now)


def _encode_pool_issue(data_dir: Path, key: str, channel: str, settle, *, draw: str, day: str,
                       prize_per_note: float | None, scoreboard_path: Path | None,
                       now: str | None) -> dict | None:
    """只入账的两种玩法（进球彩、半全场）共用的记账；`settle` 是各自的逐票结算。"""
    from datetime import date as _date

    from nutmeg.decision.betslip import CHANNEL_ZH, BetslipError

    data_dir = Path(data_dir)
    sale_day = str(day or "")[:10]
    try:        # 归月只认这一格：写坏了这张票既不在已结净值也不在待结注金里
        _date.fromisoformat(sale_day)
    except ValueError:
        raise BetslipError(
            f"{CHANNEL_ZH[channel]}停售日要写成 YYYY-MM-DD，实得「{day}」") from None
    slips = [s for s in load_slips(data_dir, issue=key) if s.purchased]
    if not slips:
        return None
    rows = []
    for slip in slips:
        done = settle(slip, draw, prize_per_note=prize_per_note)
        dead = [line.split(" ")[1] for line in done.detail if line.startswith("✗")]
        result = (f"{done.won_legs}/{done.settled_legs} 格"
                  + (f"，错 {'、'.join(dead)}" if dead else ""))
        rows.append({"id": slip.slip_id, "stake": slip.stake_yuan, "payout": done.payout_yuan,
                     "result": result,
                     "dead_legs": dead, "pending_legs": []})
    settled = [r for r in rows if r["payout"] is not None]
    path = scoreboard_path or data_dir / "scoreboard.json"
    facts = {
        "draw": str(draw), "day": sale_day, "channel": channel, "slips": rows,
        "stake": sum(r["stake"] for r in rows),
        "payout": round(sum(r["payout"] for r in settled), 2) if settled else None,
        "net": (round(sum(r["payout"] for r in settled) - sum(r["stake"] for r in settled), 2)
                if settled else None),
        "prize_per_note": prize_per_note, "encoded_at": now or "",
    }

    def mutate(sb: dict) -> None:
        _merge(sb.setdefault("tickets", {}), key, facts)
        sb["updated_at"] = now or sb.get("updated_at")

    update_scoreboard(path, mutate)
    return {"issue": key, "slips": len(rows), "net": facts["net"]}


def encode_jqc_from_official(data_dir: Path, issue: str, *, draw: str | None = None,
                             day: str | None = None, prize_per_note: float | None = None,
                             now: str | None = None) -> dict:
    """进球彩一期入账（P-08b2406b）的取数顺序：开奖串与停售日先用给的，没给全就抓官方
    gameNo=94；奖金先用给的，没给用官方一等奖单注。结果总是一个带 `issue` 的 dict，
    取不到或票面不合法时在 `status` 里说清缺什么。"""
    from nutmeg.decision import zucai_official
    from nutmeg.decision.betslip import jqc_issue_no

    # `jqc-26242` 也收；官方接口只认裸期号
    return _encode_pool_from_official(
        data_dir, jqc_issue_no(issue), zucai_official.fetch_jqc_official, encode_jqc_issue,
        "--jqc-day", draw=draw, day=day, prize_per_note=prize_per_note, now=now)


def encode_bqc_from_official(data_dir: Path, issue: str, *, draw: str | None = None,
                             day: str | None = None, prize_per_note: float | None = None,
                             now: str | None = None) -> dict:
    """半全场一期入账：官方 gameNo=98，取数顺序与返回同 `encode_jqc_from_official`。"""
    from nutmeg.decision import zucai_official
    from nutmeg.decision.betslip import bqc_issue_no

    return _encode_pool_from_official(
        data_dir, bqc_issue_no(issue), zucai_official.fetch_bqc_official, encode_bqc_issue,
        "--bqc-day", draw=draw, day=day, prize_per_note=prize_per_note, now=now)


def _encode_pool_from_official(data_dir: Path, issue: str, fetch, encode, day_option: str, *,
                               draw: str | None, day: str | None, prize_per_note: float | None,
                               now: str | None) -> dict:
    from nutmeg.decision.betslip import BetslipError

    if not (draw and day):
        official = fetch(issue)
        if official is None and not draw:
            return {"issue": issue, "status": "no_official_draw"}
        if official is None:
            return {"issue": issue, "status": "error: 官方取不到这一期，开奖串已给，"
                                              f"还缺停售日：加 {day_option} YYYY-MM-DD"}
        draw, day = draw or official["draw"], day or official["day"]
        prize_per_note = prize_per_note if prize_per_note is not None \
            else official["prize_per_note"]
    try:
        return (encode(data_dir, issue, draw=draw, day=day,
                       prize_per_note=prize_per_note, now=now)
                or {"issue": issue, "status": "no_slips"})
    except BetslipError as exc:
        return {"issue": issue, "status": f"error: {exc}"}


def choice_ledger(data_dir: Path, issue: str, outcomes: list[str],
                  bought: list[BetSlip]) -> dict:
    """选择账（2026-10-10）：开赛前审过的票面 vs 实买的票，按渠道。

    26136 开赛前审过约 80 版任九，事后两版能中、实买的 8/9——单期不是信息（各版 P 加总约
    5.5，事后总找得到一版中的）；攒期数才答得了「最后几轮改票平均是加分还是减分」。
    p_rank＝实买那张的事前 P 在审过的版本里排第几（1＝最高）。只算事实，不判断。"""
    cutoff = _issue_first_kickoff(data_dir, issue)
    seen: dict[str, dict[tuple, float | None]] = {}
    for path in sorted((Path(data_dir) / "daily").glob(f"*/{PREVIEWS}")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if str(row.get("issue")) != issue or not row.get("faces"):
                continue
            if cutoff and aware(row["at"]) >= cutoff:
                continue
            key = tuple(sorted(row["faces"].items(), key=lambda kv: int(kv[0])))
            seen.setdefault(row["channel"], {})[key] = row.get("p")

    def hit(faces) -> bool:
        # 「这张票中不中」：作废场任选都算中（与 `settle_slip` 同口径）
        return all(outcomes[int(no) - 1] == VOID or outcomes[int(no) - 1] in str(f)
                   for no, f in faces)

    out = {}
    for channel, versions in seen.items():
        ps = [p for p in versions.values() if p is not None]
        mine = []
        for slip in (s for s in bought if s.channel == channel):
            key = tuple(sorted(slip.faces.items(), key=lambda kv: int(kv[0])))
            p = versions.get(key, slip.hit_probability)
            mine.append({"id": slip.slip_id, "p": p,
                         "p_rank": None if p is None else 1 + sum(x > p for x in ps),
                         "hit": hit(key)})
        out[channel] = {"considered": len(versions),
                        "would_hit": sum(hit(key) for key in versions),
                        "best_p": max(ps, default=None), "bought": mine}
    return out


def _issue_first_kickoff(data_dir: Path, issue: str):
    """本期最早开球；查不到 → None（不截，开球后的预审会混进来，但不伪造时间）。"""
    doc = read_json(Path(data_dir) / "zucai" / f"{issue}-issue.json", {}) or {}
    kicks = [parse_bj(m.get("kickoff_bj")) for m in doc.get("matches") or []]
    kicks = [k for k in kicks if k]
    return min(kicks) if kicks else None
