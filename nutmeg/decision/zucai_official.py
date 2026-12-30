"""传统足彩官方赛果/奖金 —— 结算与回填的唯一权威源（Roadmap D3+A3）。

**D3（AET 口径守卫）**：赛果一律取官方 `lotteryDrawResult`（14 位 3/1/0 串，**90 分钟口径**）。
本模块**不接触** API-Football 的 `goals` 字段——那个字段含加时（2026-08-11 博德实测：
90' 2-2 / goals 3-2），任何用它产赛果的自动化都会把杯赛平局结算成主胜。

**A3（自动回填）**：同一接口（gameNo=90，2026-08-09 落库验证 12/12 精确）一次拿全：
赛果串、任九奖金（prizeLevelListRj）、胜负彩奖金（prizeLevelList）、销量。
产出两件事：①`official-results.json` 的本期赛果串（rsi balance / 复盘编码 / ops-status 读）；
②ledger 的 hits/prize_yuan 自动结账（26102 曾把奖金估成中位区、实际 ¥21,018——此类估计
错误从此由机器一行输出）。（`{issue}-outcomes.json` 喂的 `decision-reconcile-zucai` 已删，
`--write-outcomes` 2026-10-08 随之移除。）
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from nutmeg.decision.files import write_text_atomic

API_URL = ("https://webapi.sporttery.cn/gateway/lottery/getHistoryPageListV1.qry"
           "?gameNo=90&provinceId=0&pageSize={page_size}&isVerify=1&pageNo=1")
VALID_CODES = {"3", "1", "0"}
VOID = "*"
"""作废场（延期 / 腰斩）在官方串里的写法。开奖串层只有这一种表示——`official-results.json`、
`official-prizes.json`、`OfficialDraw.results` 都原样留 `*`；它不是赛果，读赛果的地方一律跳过。
结算时由 `settle_results` 换成 `{"void": True}`（任选都算中）。"""


@dataclass(frozen=True)
class OfficialDraw:
    """一期的官方开奖事实。results 键为场次号 1-14（str），值为 90' 口径 3/1/0，
    作废场为 `VOID`（`*`）。"""

    issue: str
    draw_date: str
    results: dict            # {"1": "3", ..., "14": "*"}
    renjiu: dict | None      # {"stake_count": int, "stake_amount": float}
    sfc_first: dict | None   # 胜负彩一等奖 同构
    sfc_second: dict | None
    sale_amount_rj: float | None
    scores: dict | None = None   # {"1": (2,1), ...} 90 分钟比分(czScore),缺则 None


def _num(raw) -> float | None:
    if raw in (None, ""):
        return None
    try:
        return float(str(raw).replace(",", ""))
    except ValueError:
        return None


def parse_draw(item: dict) -> OfficialDraw:
    """官方 list 条目 → OfficialDraw。赛果串不是 14 个合法码即抛错（宁死不猜）。

    作废场 `*` 是合法码（2026-11-19）：此前一律抛错，带作废场的期整期结不了账
    （官方历史 142 期里 5 期有）。"""
    codes = str(item.get("lotteryDrawResult") or "").split()
    if len(codes) != 14 or any(c not in VALID_CODES and c != VOID for c in codes):
        raise ValueError(
            f"官方赛果串异常({item.get('lotteryDrawNum')}): {item.get('lotteryDrawResult')!r}")
    results = {str(i + 1): c for i, c in enumerate(codes)}

    def _prize(rows, level=None):
        for p in rows or []:
            if level is None or p.get("prizeLevel") == level:
                cnt, amt = _num(p.get("stakeCount")), _num(p.get("stakeAmount"))
                if cnt is not None and amt is not None:
                    return {"stake_count": int(cnt), "stake_amount": amt}
        return None

    scores: dict = {}
    for m in item.get("matchList") or []:
        raw = str(m.get("czScore") or "")
        if ":" in raw:
            try:
                h, a = raw.split(":")
                scores[str(m.get("matchNum"))] = (int(h), int(a))
            except ValueError:
                pass                      # 比分不可解析 → 该场无 margin 数据,不猜

    return OfficialDraw(
        issue=str(item.get("lotteryDrawNum")),
        draw_date=str(item.get("lotteryDrawTime") or ""),
        results=results,
        renjiu=_prize(item.get("prizeLevelListRj")),
        sfc_first=_prize(item.get("prizeLevelList"), "一等奖"),
        sfc_second=_prize(item.get("prizeLevelList"), "二等奖"),
        sale_amount_rj=_num(item.get("totalSaleAmountRj")),
        scores=scores or None,
    )


def settle_results(draw: str) -> dict[str, dict]:
    """开奖串 → `settle_slip` 吃的逐场赛果（键＝场次号）。作废场 → `{"void": True}`：
    本腿任选都算中，注数由 `betslip.winning_notes` 算。开奖串进结算只走这里。"""
    return {str(i + 1): ({"void": True} if code == VOID
                         else {"outcome_90": code, "goals_h": None, "goals_a": None})
            for i, code in enumerate(str(draw).split())}


def fetch_history(*, page_size: int, fetcher=None, timeout: float = 20.0,
                  game_no: int = 90) -> dict:
    """官方 gameNo=90 历史页的原始响应（胜负彩 + 任九奖金 + 赛果串）。

    唯一的抓取处（2026-10-08 B5）：单期开奖与 gym 奖金缓存共用。
    `fetcher(url) -> dict` 供测试 / 离线文件注入。"""
    url = API_URL.format(page_size=page_size).replace("gameNo=90", f"gameNo={game_no}")
    if fetcher is not None:
        return fetcher(url)
    from nutmeg.data.http import SPORTTERY_REFERER, get_json

    return get_json(url, referer=SPORTTERY_REFERER, timeout=timeout)


def fetch_official(issue: str, *, fetcher=None, page_size: int = 15) -> OfficialDraw | None:
    """抓官方历史页找指定期号。未开奖/未出现在列表 → None（不是错误）。"""
    payload = fetch_history(page_size=page_size, fetcher=fetcher)
    for item in ((payload.get("value") or {}).get("list") or []):
        if str(item.get("lotteryDrawNum")) == str(issue):
            return parse_draw(item)
    return None


JQC_GAME_NO = 94


def fetch_jqc_official(issue: str, *, fetcher=None, page_size: int = 15) -> dict | None:
    """官方 4 场进球彩（gameNo=94）指定期：{issue, draw, day, prize_per_note, stake_count}。
    `draw` 是开奖串原样（8 格，`3＋`＝3 球及以上），`day`＝停售日。未开奖/不在列表 → None。"""
    payload = fetch_history(page_size=page_size, fetcher=fetcher, game_no=JQC_GAME_NO)
    for item in ((payload.get("value") or {}).get("list") or []):
        if str(item.get("lotteryDrawNum")) != str(issue):
            continue
        draw = str(item.get("lotteryDrawResult") or "").strip()
        if len(draw.split()) != 8:
            return None
        first = next((p for p in item.get("prizeLevelList") or []
                      if p.get("prizeLevel") == "一等奖"), {})
        count = _num(first.get("stakeCount"))
        day = str(item.get("lotterySaleEndtime") or item.get("lotteryDrawTime") or "")[:10]
        return {"issue": str(issue), "draw": draw, "day": day,
                "prize_per_note": _num(first.get("stakeAmount")),
                "stake_count": int(count) if count is not None else None}
    return None


BQC_GAME_NO = 98


def fetch_bqc_official(issue: str, *, fetcher=None, page_size: int = 15) -> dict | None:
    """官方 6 场半全场（gameNo=98）指定期：{issue, draw, day, prize_per_note, stake_count}。
    `draw` 12 格原样（每场先半场后全场，作废格 `*`），`day`＝停售日。未开奖/不在列表 → None。
    官方单注写 0（没有人中，或奖金还没出）→ `prize_per_note` 为 None：
    中了的票留待结，不记成没中。"""
    payload = fetch_history(page_size=page_size, fetcher=fetcher, game_no=BQC_GAME_NO)
    for item in ((payload.get("value") or {}).get("list") or []):
        if str(item.get("lotteryDrawNum")) != str(issue):
            continue
        draw = str(item.get("lotteryDrawResult") or "").strip()
        if len(draw.split()) != 12:
            return None
        first = next((p for p in item.get("prizeLevelList") or []
                      if p.get("prizeLevel") == "一等奖"), {})
        count = _num(first.get("stakeCount"))
        return {"issue": str(issue), "draw": draw,
                "day": str(item.get("lotterySaleEndtime") or "")[:10],
                "prize_per_note": _num(first.get("stakeAmount")) or None,
                "stake_count": int(count) if count is not None else None}
    return None


def record_official_result(draw: OfficialDraw, zucai_dir) -> Path:
    """把本期 90' 赛果串并入 official-results.json（{期号: "3 1 0 ..."}，幂等）。

    rsi balance / postmortem / ops-status 都读这份；v0.4.0 清理删掉了唯一的写手，
    26132 因此开奖后 F9 仍读不到赛果（2026-09-26）。
    """
    path = Path(zucai_dir) / "official-results.json"
    doc = json.loads(path.read_text("utf-8")) if path.exists() else {}
    doc[str(draw.issue)] = " ".join(draw.results[str(i)] for i in range(1, 15))
    write_text_atomic(path, json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True))
    from nutmeg.agent.emitters import official_results

    official_results(zucai_dir, draw)
    return path


def format_draw(draw: OfficialDraw) -> str:
    codes = " ".join(draw.results[str(i)] for i in range(1, 15))
    out = [f"{draw.issue} 开奖({draw.draw_date}): {codes}"]
    for label, pz in (("任九", draw.renjiu), ("胜负彩一等", draw.sfc_first),
                      ("胜负彩二等", draw.sfc_second)):
        if pz:
            out.append(f"  {label}: {pz['stake_count']:,} 注 × ¥{pz['stake_amount']:,.0f}")
    if draw.sale_amount_rj:
        out.append(f"  任九销量: ¥{draw.sale_amount_rj:,.0f}")
    return "\n".join(out)
