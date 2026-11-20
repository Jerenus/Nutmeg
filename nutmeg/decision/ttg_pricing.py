"""竞彩「总进球」腿的水位与历史回报（2026-11-20，Jun：「只做 1、2」的第 2 项）。

只陈述数字、只进预审的提醒行：不否决、不进 V1 / V2 的任何公式。数字全部现算——
- **历史回报**：`jczq/jc-history.json` 每场只存开出那一档的赔率，所以「每场都押第 k 档 1 元」的
  回报＝Σ（开出 k 的场的赔率）÷ 总场数；复选的腿每档各一注，回报＝所选各档回报的平均。
- **抽水**：当日板面这一场八档赔率的 Σ1/赔率 − 1，并列同一场胜平负的作对照。
- **串关**：回报约为各场回报相乘（预筛实测 52 个串关格的比值中位 0.98–0.99）。

出处与判读规则见 `experiments/prescreen/2026-11-20-goals-jczq-ttg-pricing.py`。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.decision.betslip import BetSlip, SlipLeg
from nutmeg.decision.files import read_json
from nutmeg.decision.reconcile import normalize_selection

BINS = tuple(str(k) for k in range(8))           # 第 7 档＝7 球及以上
HIGH = ("6", "7")
SOURCE = "experiments/prescreen/2026-11-20-goals-jczq-ttg-pricing.py"

_CACHE: dict[str, tuple[tuple[int, int], dict | None]] = {}


def _label(key: str) -> str:
    return "7+ 球" if key == "7" else f"{key} 球"


def bin_returns(data_dir) -> dict | None:
    """→ {n, first, last, returns: {"0".."7": 回报}}；历史文件缺失或没有总进球开奖赔率 → None。

    按文件修改时刻与大小做进程内缓存（文件 2 MB 多，预审一次只该读一遍）。"""
    path = Path(data_dir) / "jczq" / "jc-history.json"
    try:
        stat = path.stat()
    except OSError:
        return None
    stamp = (stat.st_mtime_ns, stat.st_size)
    hit = _CACHE.get(str(path))
    if hit and hit[0] == stamp:
        return hit[1]
    doc = read_json(path, {}) or {}
    paid = dict.fromkeys(BINS, 0.0)
    days: list[str] = []
    n = 0
    for day, rows in (doc.items() if isinstance(doc, dict) else ()):
        for rec in (rows.values() if isinstance(rows, dict) else ()):
            sp = ((rec.get("sp") or {}).get("ttg") or {}) if isinstance(rec, dict) else {}
            key = normalize_selection("ttg", str(sp.get("outcome") or ""))
            try:
                odds = float(sp.get("odds") or 0)
            except (TypeError, ValueError):
                odds = 0.0
            if key is None or odds <= 1:
                continue                          # 这场没有总进球开奖赔率：不进分母
            paid[key] += odds
            n += 1
            days.append(str(day))
    out = ({"n": n, "first": min(days), "last": max(days),
            "returns": {k: round(v / n, 6) for k, v in paid.items()}} if n else None)
    _CACHE[str(path)] = (stamp, out)
    return out


def overround(odds: dict | None, n: int) -> float | None:
    """Σ1/赔率 − 1；不是整整 `n` 档有效赔率 → None（缺档时算出来的不是抽水）。"""
    try:
        values = [float(v) for v in (odds or {}).values()]
    except (TypeError, ValueError):
        return None
    if len(values) != n or any(v <= 1 for v in values):
        return None
    return round(sum(1 / v for v in values) - 1, 4)


def _board_match(data_dir, day: str, code: str):
    from nutmeg.gym.board import load_jczq_board

    try:
        return load_jczq_board(Path(data_dir), day).lookup(code)
    except Exception:  # noqa: BLE001 —— 板面取不到只是少半句，提醒不许把预审弄挂
        return None


def _take_text(data_dir, day: str, leg: SlipLeg) -> str:
    match = _board_match(data_dir, day, leg.key)
    ttg = overround(match.ttg, len(BINS)) if match else None
    if ttg is None:
        return ""
    had = overround(match.had, 3)
    return (f"；这场体彩总进球八档合计抽水 {ttg * 100:.1f}%"
            + (f"（同场胜平负 {had * 100:.1f}%）" if had is not None else ""))


def _leg_keys(leg: SlipLeg) -> list[str | None]:
    return list(dict.fromkeys(normalize_selection("ttg", s) for s in leg.selections))


def reminder_lines(slip: BetSlip, data_dir) -> list[str]:
    """票里每条总进球腿一行（选了 6 球或 7+ 的再加一行），≥2 条且过关再加一行串关的。"""
    legs = [leg for leg in slip.legs if leg.market == "ttg"]
    if slip.channel != "jczq" or not legs:
        return []
    history = bin_returns(data_dir)
    returns = history["returns"] if history else None
    span = (f"jc-history {history['n']:,} 场，{history['first']}→{history['last']}"
            if history else "")
    day = str(slip.placed_at)[:10]
    lines: list[str] = []
    leg_returns: list[float] = []
    for leg in legs:
        keys = _leg_keys(leg)
        head = f"总进球腿 {leg.key}" + (f" {leg.name}" if leg.name else "")
        take = _take_text(data_dir, day, leg)
        if not keys or any(k is None for k in keys):
            raw = "、".join(str(s) for s in leg.selections) or "（空）"
            lines.append(f"{head} 选 {raw}：有认不出的档（只认 0–6 球与 7+），不给历史回报{take}")
            continue
        picked = "、".join(_label(k) for k in keys)
        if returns is None:
            lines.append(f"{head} 选 {picked}：历史回报读不出（jczq/jc-history.json 缺失或"
                         f"没有总进球开奖赔率）{take}")
            continue
        each = "、".join(f"{_label(k)} {returns[k]:.2f}" for k in keys)
        lines.append(f"{head} 选 {picked}：历史上每场都押这一档 1 元的回报 {each}（{span}）{take}")
        leg_returns.append(sum(returns[k] for k in keys) / len(keys))
        if set(keys) & set(HIGH):
            rest = [returns[k] for k in BINS if k not in HIGH]
            lines.append(f"{leg.key} 选了高档：6 球 {returns['6']:.2f}、7+ 球 {returns['7']:.2f}，"
                         f"其余六档 {min(rest):.2f}–{max(rest):.2f}（同一份历史）")
    parlay = max(slip.combo_sizes or (len(slip.legs),)) >= 2
    if parlay and len(legs) >= 2 and len(leg_returns) == len(legs):
        product = 1.0
        for r in leg_returns:
            product *= r
        lines.append(f"{len(legs)} 条总进球腿串关：回报约为各场回报相乘，按所选档的历史回报 "
                     + " × ".join(f"{r:.2f}" for r in leg_returns) + f" ≈ {product:.2f}"
                     "（复选的腿取所选各档的平均）")
    if lines:
        lines[-1] += f"（只提醒不否决；出处 {SOURCE}）"
    return lines
