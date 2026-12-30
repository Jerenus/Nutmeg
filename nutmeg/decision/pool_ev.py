"""胜负彩滚存期望行（2026-11-16，只展示）。

规则口径（与 130 期官方数据对得上：二等奖池÷销量中位 0.192）：当期奖金＝销量×64%，
一等奖 70%（0.448）加上期滚入，二等奖 30%（0.192）。所以**奖池层面**的税前返还＝0.64＋滚入÷销量，
滚入÷销量 ≥0.36 才到 100%。税后口径：单注奖金超 1 万元扣 20%，
各奖级的计税比例取近 30 期按奖金额加权的实测。
滚入会招来销量，所以有滚入的期预计销量＝近 10 期中位＋滚入额（`SALES_PER_ROLLOVER`，2026-12-30）。
只按中位估时税后返还中位偏高 7 个百分点。改后对 26066–26188 有滚入的 24 期回看：销量误差中位 18%，
税后返还误差中位 3.4、八成在 6.8、最大 20.7 个百分点（系数是在同一批期上选的，新的期误差可能更大）。
这是全体彩民平均一注的返还，不是某张票的期望（票的期望还要看它的面是不是人群少买的面）。
"""
from __future__ import annotations

from statistics import median

RETURN_RATE, FIRST_SHARE, SECOND_SHARE = 0.64, 0.448, 0.192
TAX, TAX_FLOOR_YUAN = 0.20, 10_000.0
SALES_PER_ROLLOVER = 1.0      # 每滚入 1 元，销量比近 10 期中位多约 1 元（误差见文件头）


def carried_in(prizes: dict[str, dict], issue: str) -> float | None:
    """本期滚入＝上一期开奖后的奖池余额；上一期不在缓存或没有余额字段 → None。
    每年第一期（期号尾 001）的上一期＝缓存里上一年最大的期号。"""
    issue = str(issue)
    previous = str(int(issue) - 1)
    if issue.endswith("001"):
        last_year = [key for key in prizes if key[:2] == f"{int(issue[:2]) - 1:02d}"]
        previous = max(last_year, default=previous)
    return (prizes.get(previous) or {}).get("pool_after")


def _earlier(prizes: dict[str, dict], issue: str) -> list[dict]:
    return [prizes[key] for key in sorted(prizes) if key < str(issue)]


def sales_forecast(prizes: dict[str, dict], issue: str, k: int = 10) -> float | None:
    sales = [row["sale_amount_sfc"] for row in _earlier(prizes, issue)[-k:]
             if row.get("sale_amount_sfc")]
    return float(median(sales)) if sales else None


def taxed_share(prizes: dict[str, dict], issue: str, level: str, k: int = 30, *,
                default: float | None = 1.0) -> float | None:
    """近 k 期该奖级的奖金里，单注超 1 万元（要扣税）的那部分占比，按奖金额加权。
    缓存里没有注数 / 奖金 → `default`（奖池行按全额计税估，审票 V1 传 None＝不调整）。"""
    taxed = total = 0.0
    for row in _earlier(prizes, issue)[-k:]:
        prize = row.get(level) or {}
        money = float(prize.get("stake_count") or 0) * float(prize.get("stake_amount") or 0)
        total += money
        if float(prize.get("stake_amount") or 0) > TAX_FLOOR_YUAN:
            taxed += money
    return taxed / total if total else default


def pool_return(rollover: float, sales: float, *, taxed_first: float,
                taxed_second: float) -> tuple[float, float]:
    """(税前, 税后) 奖池层面返还率。"""
    first, second = FIRST_SHARE + rollover / sales, SECOND_SHARE
    return first + second, first * (1 - TAX * taxed_first) + second * (1 - TAX * taxed_second)


def pool_line(prizes: dict[str, dict], issue: str) -> str:
    rollover, base = carried_in(prizes, issue), sales_forecast(prizes, issue)
    if rollover is None or not base:
        return f"胜负彩奖池 {issue}：上一期奖池余额未知（先跑 `nutmeg gym prizes-cache`），不估"
    rollover = max(rollover, 0.0)
    sales = base + SALES_PER_ROLLOVER * rollover
    pre, post = pool_return(rollover, sales,
                            taxed_first=taxed_share(prizes, issue, "sfc_first"),
                            taxed_second=taxed_share(prizes, issue, "sfc_second"))
    back = (f"奖池层面税后约返还 {post:.0%}（税前 {pre:.0%}），"
            f"{'过' if post >= 1 else '不到'}保本线")
    if not rollover:
        return f"胜负彩奖池 {issue}：无滚入，{back}（估）"
    return (f"胜负彩奖池 {issue}：{back}。这是估的：滚入 ¥{rollover:,.0f}，"
            f"预计销量 ¥{sales:,.0f}（近 10 期中位＋滚入额，往期误差中位约两成），"
            "税后返还往期八成差在 7 个百分点以内；说的是全体平均一注，不是某张票")


def rollover_note(zucai_dir, issue: str) -> str | None:
    """有滚入才给奖池那一行（当日面板、停售倒计时原样带上；P-474aed15，2026-11-22）。
    无滚入、上一期未开奖或没有缓存 → None：只展示，不出声胜过出一行「未知」。"""
    from nutmeg.gym.prizes import load_prizes

    try:
        prizes = load_prizes(zucai_dir)
        rollover = carried_in(prizes, issue)
        if not (rollover and rollover > 0) or not sales_forecast(prizes, issue):
            return None               # 销量估不出时 pool_line 会回「余额未知…不估」，同样不出声
        return pool_line(prizes, issue)
    except Exception:  # noqa: BLE001 - 只展示的一行，算不出不能带掉停售倒计时推送与当日面板
        return None
