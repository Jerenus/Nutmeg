"""审票（2026-10-01 定位：机器＝风控官+账房+实验员，人＝下注者）。

人出方案，机器给三类意见：**否决**（有实证的坏结构）、**警告**、**数字**。否决只有两条，
都来自 403 天回放与复盘账：
- V1 期望回报率 < 0.5——"中了也亏"的帽内 max-P 形状（任九 −58%、竞彩 max-P −20%，CI 不含 0）；
- V2 与已购票共享裸单——假分散（26122 联死 73.8%、26133 ≈60%、09-28 五票同死 004）；
  2026-10-14 起**所有票同时排掉的 ≥30% 面**计为同类项（26138 2·0、26139 3·10/8·31、26140 6·3/8·0
  四期全灭都死在这里，§8a 第 4 条连续四期 ✗）。
V3 倍投/重注只警告（证据不够硬：26121 ×50 中过一次）。
V4 渠道不可购（2026-10-12 Jun：任九 >9 场的「容错」复式目前渠道不支持）——注数算法支持 >9 场，
但买不到的票不该过预审。

足彩的期望回报用**奖金模型**（`scripts/zucai_prize_model.py`，2026-10-01）：任九奖金与板面意外度
corr 0.95、log(prize)=a+b·S 且 b≈1——市场口径下任何票面形状的期望回报都≈返奖率，差别只在
「判断溢价」Π_i Σ_{A_i} q/p（判断概率 q 与市场 p 不同的面）。全局中位数口径会把热板票高估十倍
（帽内 max-P 42 期中 11 次，中时奖金中位 ¥215 vs 全局中位 ¥4,098）。
"""
from __future__ import annotations

import json
import math
import statistics
from itertools import combinations
from pathlib import Path

from nutmeg.decision.betslip import RENJIU_PICK, ZUCAI_CHANNELS, BetSlip, SlipLeg
from nutmeg.decision.faces import FACES
from nutmeg.decision.pool_ev import TAX as PRIZE_TAX
from nutmeg.decision.pool_ev import TAX_FLOOR_YUAN as PRIZE_TAX_FLOOR_YUAN
from nutmeg.decision.reconcile import normalize_selection

VETO_RATIO = 0.5
WARN_RATIO = 0.65
WARN_MULTIPLIER = 10
WARN_STAKE_SHARE = 0.5          # 单票 > 日帽一半
BOARD_MATCHES = 14
ZUCAI = ZUCAI_CHANNELS
PACK_MIN_FACE = 0.25            # 包只给三面都 ≥25% 的硬币场（票形字典 2026-10-12）
BOLD_MODAL = 0.55               # 排掉 ≥55% 模态面＝博胆（§3a 第 3 条；26137–26147 n=5 全死）
_CN = {"home": "3", "draw": "1", "away": "0"}
# 任九奖金模型 b≈1：市场口径下 V1 几乎不随票形变（2026-11-16 回算 1,264 次预审：0.82–0.86，
# 从未低于 0.5/0.65），又高于全体平均返奖 0.64——会计上不可能每张票都 0.84。
# 证据 evidence/2026-11-16-frontier-retrofit.md 8.6；只提示，否决线不动（待 Jun 签）
RENJIU_V1_NOTE = "；任九的 V1 几乎不随票形变、又高于全体平均返奖 0.64，只能当上界读"


def prize_medians(data_dir: Path) -> dict[str, float | None]:
    """官方奖金缓存 → 任九/胜负彩一等奖每注奖金中位数（没有缓存 → None，不猜）。"""
    path = Path(data_dir) / "zucai" / "official-prizes.json"
    try:
        issues = json.loads(path.read_text(encoding="utf-8")).get("issues") or {}
    except (OSError, ValueError):
        return {"renjiu": None, "shengfucai": None}
    rj = [v["renjiu"]["stake_amount"] for v in issues.values()
          if (v.get("renjiu") or {}).get("stake_amount")]
    sfc = [v["sfc_first"]["stake_amount"] for v in issues.values()
           if (v.get("sfc_first") or {}).get("stake_amount")]
    return {"renjiu": statistics.median(rj) if rj else None,
            "shengfucai": statistics.median(sfc) if sfc else None}


def prize_model(data_dir: Path) -> dict[str, dict]:
    """→ {renjiu: {median, a, b, resid_sd, n}, shengfucai: {…}}。

    有 `zucai/prize-model.json`（`scripts/zucai_prize_model.py --write`）时带系数；
    没有就只有中位数，V1 退回中位数口径并在文案里标明。
    """
    medians = prize_medians(data_dir)
    out: dict[str, dict] = {ch: {"median": medians[ch]} for ch in ZUCAI}
    path = Path(data_dir) / "zucai" / "prize-model.json"
    try:
        channels = json.loads(path.read_text(encoding="utf-8")).get("channels") or {}
    except (OSError, ValueError):
        return _with_tax(out, data_dir)
    for ch, row in channels.items():
        if ch not in out or not all(k in row for k in ("a", "b", "resid_sd")):
            continue
        out[ch].update({"a": float(row["a"]), "b": float(row["b"]),
                        "resid_sd": float(row["resid_sd"]), "n": int(row.get("n") or 0)})
        if out[ch]["median"] is None and row.get("prize_median"):
            out[ch]["median"] = float(row["prize_median"])
    return _with_tax(out, data_dir)


def _with_tax(out: dict[str, dict], data_dir: Path) -> dict[str, dict]:
    """V1 按税后口径（2026-11-16，P-6736c958，Jun 授权推进）：单注奖金超 1 万元扣 20%，
    近 30 期按奖金额加权的计税占比 → `tax_factor`。缓存里没有注数 → 不调整。

    **只用在任九**：任九只有一个奖级，模型覆盖全部派奖。胜负彩的 V1 只按一等奖建模（二等奖
    约占销量 19% 没进公式），只扣一等奖的税不补二等奖会让 V1 比真实回报严得多——回算 272 次
    胜负彩预审，否决会从 64 次涨到 158 次——所以胜负彩不动，二等奖缺口另记。"""
    from nutmeg.decision.pool_ev import taxed_share
    from nutmeg.gym.prizes import load_prizes

    share = taxed_share(load_prizes(Path(data_dir) / "zucai"), "99999", "renjiu", default=None)
    if share is not None:
        out["renjiu"]["tax_factor"] = round(1 - PRIZE_TAX * share, 4)
    return out


def _modal_odds(leg: SlipLeg) -> float | None:
    """所选面里概率最高那面的赔率（缺 fair/odds → None）。"""
    if not leg.fair or not leg.odds or len(leg.odds) != len(leg.selections):
        return None
    best, best_p = None, -1.0
    for sel, odd in zip(leg.selections, leg.odds, strict=True):
        key = normalize_selection(leg.market, sel)
        p = float(leg.fair.get(key, 0.0)) if key else 0.0
        if p > best_p:
            best, best_p = float(odd), p
    return best


def zucai_return(slip: BetSlip, *, model: dict[str, dict],
                 market: dict[str, dict] | None = None) -> dict | None:
    """足彩期望回报（奖金模型）。

    E[奖金·1{中}] = e^{a+sd²/2} · Π_i Σ_{ω∈A_i} q_i(ω)·p_i(ω)^{−b}：q = 判断概率（腿的 fair），
    p = 市场概率（`market[no]`，缺则取 q），未选的场 A_i = 三面（市场分布缺则按均匀 1/3）。
    → {ratio（判断口径）, ratio_market（q=p 时）, premium（二者之比）, basis: "model"}；
    没有系数 → {ratio: P(全对)×中位数/投入, basis: "median"}；缺数据 → None。
    """
    coeffs = model.get(slip.channel) or {}
    stake = slip.stake_yuan
    if not stake:
        return None
    if "a" not in coeffs:
        p = slip.hit_probability
        median = coeffs.get("median")
        if p is None or median is None:
            return None
        factor = float(coeffs.get("tax_factor") or 1.0)
        return {"ratio": round(p * median * slip.multiplier / stake * factor, 3),
                "basis": "median", "tax_factor": factor}
    a, b, sd = coeffs["a"], coeffs["b"], coeffs["resid_sd"]
    market = market or {}
    belief_term = market_term = 1.0
    covered: set[str] = set()
    for leg in slip.legs:
        if leg.market != "had" or not leg.fair:
            return None
        keys = list(dict.fromkeys(normalize_selection("had", s) for s in leg.selections))
        if any(k is None for k in keys):
            return None
        q, p = leg.fair, market.get(leg.key) or leg.fair
        covered.add(leg.key)
        belief_term *= sum(float(q[k]) * float(p[k]) ** (-b) for k in keys)
        market_term *= sum(float(p[k]) ** (1 - b) for k in keys)
    free = 1.0
    seen = 0
    for no, p in market.items():
        if no in covered or seen >= BOARD_MATCHES - len(covered):
            continue
        free *= sum(float(p[f]) ** (1 - b) for f in FACES)
        seen += 1
    free *= (3 ** b) ** max(0, BOARD_MATCHES - len(covered) - seen)
    factor = float(coeffs.get("tax_factor") or 1.0)
    base = math.exp(a + sd * sd / 2) * free * slip.multiplier / stake * factor
    ratio, ratio_market = base * belief_term, base * market_term
    return {"ratio": round(ratio, 3), "ratio_market": round(ratio_market, 3),
            "premium": round(ratio / ratio_market, 3) if ratio_market else None,
            "basis": "model", "tax_factor": factor}


def win_prize(slip: BetSlip, *, model: dict[str, dict],
              market: dict[str, dict] | None = None) -> dict | None:
    """任九票「中了大约拿多少」（2026-11-13，Jun 签 P-f3689160）。

    奖金模型 log(奖金) = a + b·S，S = −Σ ln p(赛果)（14 场，p＝市场概率）。给定这张票中了：
    选中的场只可能开在所选面里（按判断概率分摊），没选的场按市场分布；S 的分布逐场卷积
    （四舍五入到 0.001），取中位数 → 每注奖金中位数 × 倍数。带宽 ±1sd 含赛果离散与模型残差。
    `p_short`＝中了也不回本的概率（奖金 < 票价，含模型残差）；过半才算「不回本」。
    → {median, low, high, stake, p_short, pays_back}；不是任九、没有模型系数、缺任一场市场
    分布 → None。
    26162：T2 1单8双 ¥512 中了估派 ¥284，同样 9/9 的 W3 ¥128 估 +¥156——形状越宽，票价涨得
    比中时奖金快。只提醒，不否决，不改规则 a。"""
    coeffs = model.get(slip.channel) or {}
    market = market or {}
    if slip.channel != "renjiu" or "a" not in coeffs or not slip.stake_yuan \
            or len(market) < BOARD_MATCHES:
        return None
    a, b, sd = coeffs["a"], coeffs["b"], coeffs["resid_sd"]
    chosen: dict[str, tuple[dict, list[str]]] = {}
    for leg in slip.legs:
        keys = list(dict.fromkeys(normalize_selection("had", x) for x in leg.selections))
        if leg.market != "had" or not leg.fair or not keys or any(k is None for k in keys):
            return None
        chosen[leg.key] = (leg.fair, keys)
    dist: dict[float, float] = {0.0: 1.0}
    for no in sorted(market, key=str)[:BOARD_MATCHES]:
        p = market[no]
        if no in chosen:
            q, keys = chosen[no]
            total = sum(float(q[k]) for k in keys)
            if total <= 0:
                return None
            steps = [(-math.log(float(p[k])), float(q[k]) / total) for k in keys]
        else:
            steps = [(-math.log(float(p[f])), float(p[f])) for f in FACES]
        nxt: dict[float, float] = {}
        for s_now, w_now in dist.items():
            for x, w in steps:
                key = round(s_now + x, 3)
                nxt[key] = nxt.get(key, 0.0) + w_now * w
        dist = nxt
    if set(chosen) - set(market):
        return None
    mass = sum(dist.values())
    acc, s_median = 0.0, None
    for s_value in sorted(dist):
        acc += dist[s_value]
        if acc >= mass / 2:
            s_median = s_value
            break
    mean = sum(k * w for k, w in dist.items()) / mass
    var = sum((k - mean) ** 2 * w for k, w in dist.items()) / mass
    spread = math.sqrt(b * b * var + sd * sd)
    centre = a + b * mean
    median = math.exp(a + b * s_median) * slip.multiplier
    need = math.log(slip.stake_yuan / slip.multiplier)       # 每注奖金要过这条线才回本
    p_short = sum(w * 0.5 * (1 + math.erf((need - a - b * k) / (sd * math.sqrt(2))))
                  for k, w in dist.items()) / mass
    per_note = math.exp(a + b * s_median)
    return {"median": round(median), "low": round(math.exp(centre - spread) * slip.multiplier),
            "high": round(math.exp(centre + spread) * slip.multiplier),
            "stake": slip.stake_yuan, "p_short": round(p_short, 3),
            "pays_back": p_short < 0.5,
            # 单注奖金超 1 万元扣 20% 偶然所得税（2026-11-16，只展示；回本线不受影响）
            "median_after_tax": (round(median * (1 - PRIZE_TAX))
                                 if per_note > PRIZE_TAX_FLOOR_YUAN else None)}


def expected_return_ratio(slip: BetSlip, *, prize_model: dict[str, dict],
                          market: dict[str, dict] | None = None) -> float | None:
    """E[派奖]/投入。竞彩：每串 P(全中)×模态赔率连乘；足彩：奖金模型（见 `zucai_return`）。"""
    if slip.channel in ZUCAI:
        out = zucai_return(slip, model=prize_model, market=market)
        return None if out is None else out["ratio"]
    covs = [leg.coverage for leg in slip.legs]
    odds = [_modal_odds(leg) for leg in slip.legs]
    if not covs or any(c is None for c in covs) or any(o is None for o in odds):
        return None
    ev = 0.0
    idx = range(len(slip.legs))
    for m in (slip.combo_sizes or (len(slip.legs),)):
        for combo in combinations(idx, m):
            p = 1.0
            payout = 2.0 * slip.multiplier
            for i in combo:
                p *= covs[i]
                payout *= odds[i]
            ev += p * payout
    return round(ev / slip.stake_yuan, 3) if slip.stake_yuan else None


def _v1_text(ratio: float, detail: dict | None) -> str:
    text = f"期望回报率 {ratio:.2f}"
    if detail and float(detail.get("tax_factor") or 1.0) < 1.0:
        text += f"（税后，×{detail['tax_factor']:.2f}）"
    if detail and detail.get("basis") == "model":
        text += (f"（市场口径 {detail['ratio_market']:.2f} × 判断溢价 {detail['premium']:.2f}；"
                 "奖金模型）")
    elif detail and detail.get("basis") == "median":
        text += "（奖金中位数口径，热板会高估；跑 scripts/zucai_prize_model.py --write）"
    return text


def structure_notes(slip: BetSlip) -> list[dict]:
    """V5 结构警告（2026-10-23 26147 复盘，只展示不否决）：
    包放在第三面 <25% 的场（26136–26147 实票 18 处包里 7 处）；
    一张票博胆 >1（排掉 ≥55% 模态面的单/双，26137–26147 n=5 全死、期望死 3.2）。"""
    if slip.channel not in ZUCAI:
        return []
    packs, bold = [], []
    for leg in slip.legs:
        if leg.market != "had" or not leg.fair:
            continue
        keys = {normalize_selection("had", s) for s in leg.selections} - {None}
        probs = {f: float(leg.fair.get(f, 0.0)) for f in FACES}
        modal = max(probs, key=probs.get)
        if len(keys) == 3:
            low = min(probs, key=probs.get)
            if probs[low] < PACK_MIN_FACE:
                packs.append(f"{leg.key}（{_CN[low]} 只有 {probs[low] * 100:.0f}%）")
        elif modal not in keys and probs[modal] >= BOLD_MODAL:
            bold.append(f"{leg.key}排{_CN[modal]} {probs[modal] * 100:.0f}%")
    out = []
    if packs:
        out.append({"code": "V5", "level": "warn",
                    "text": "包放在非硬币场 " + "、".join(packs)
                            + "：3 倍注买一个 <25% 的面（票形字典：包只给三面 ≥25% 的场）"})
    if len(bold) > 1:
        out.append({"code": "V5", "level": "warn",
                    "text": f"博胆 {len(bold)} 条（" + "、".join(bold)
                            + "）：每票博胆 ≤1（§3a 第 3 条；26137–26147 n=5 全死）"})
    return out


def review(slip: BetSlip, diagnosis: dict, *, prize_model: dict[str, dict],
           cap_day: int = 400, market: dict[str, dict] | None = None) -> dict:
    """→ {ratio, detail, verdicts: [{code, level, text}], vetoed: bool, lines: [str]}。"""
    verdicts: list[dict] = []
    detail = zucai_return(slip, model=prize_model, market=market) \
        if slip.channel in ZUCAI else None
    ratio = (detail["ratio"] if detail else None) if slip.channel in ZUCAI \
        else expected_return_ratio(slip, prize_model=prize_model)
    if ratio is None:
        verdicts.append({"code": "V1", "level": "info",
                         "text": "期望回报率缺数据（腿缺 fair/赔率或无奖金缓存），V1 未检"})
    elif ratio < VETO_RATIO:
        verdicts.append({"code": "V1", "level": "veto",
                         "text": _v1_text(ratio, detail) + f" < {VETO_RATIO}：中了也亏的形状"
                                 "（403 天回放 max-P −20%、任九 −58%）"})
    elif ratio < WARN_RATIO:
        verdicts.append({"code": "V1", "level": "warn",
                         "text": _v1_text(ratio, detail)
                                 + "（抽水基准约 0.64–0.86），偏向大热堆叠"})
    else:
        text = _v1_text(ratio, detail)
        if slip.channel == "renjiu" and detail and detail.get("basis") == "model":
            text += RENJIU_V1_NOTE
        verdicts.append({"code": "V1", "level": "info", "text": text})
    shared = diagnosis.get("shared_naked") or []
    if shared:
        keys = "、".join(f"{r['key']}{r['face']}" for r in shared)
        joint = (diagnosis.get("joint_death") or {}).get("p_all_die_at_least")
        # 同伴是谁要说对：整组预审的计划票 id 以 `plan:` 开头（2026-10-08 一律写成「已购票」）
        others = {sid for r in shared for sid in r.get("slip_ids") or []} - {slip.slip_id}
        planned = {sid for sid in others if str(sid).startswith("plan:")}
        peer = ("同组计划票" if others and planned == others
                else "已购票/同组计划票" if planned else "已购票")
        verdicts.append({"code": "V2", "level": "veto",
                         "text": f"与{peer}共享裸单 {len(shared)} 条（{keys}）"
                                 + (f"，联死 ≥{joint * 100:.0f}%" if joint is not None else "")
                                 + "：假分散（26122/26133/09-28 三次全灭同一死法）——改双选或换场"})
    excluded = diagnosis.get("shared_excluded") or []
    if excluded:
        # 2026-10-14：所有票同时排掉的 ≥30% 面＝共享裸单同类项
        # （§8a 第 4 条；26138–26140 四期同死因）
        others = {sid for r in excluded for sid in r.get("slip_ids") or []} - {slip.slip_id}
        peer = ("同组计划票" if others and all(str(s).startswith("plan:") for s in others)
                else "已购票")
        verdicts.append({"code": "V2", "level": "veto",
                         "text": f"与{peer}共享排除面 {len(excluded)} 处（"
                                 + "、".join(f"{r['key']}开{r['face']} {r['p_face'] * 100:.0f}%"
                                             for r in excluded)
                                 + "）：所有票同时排掉 ≥30% 的面＝假分散——"
                                   "任九里直接丢这场，或一张票盖上它"})
    if slip.multiplier > WARN_MULTIPLIER:
        verdicts.append({"code": "V3", "level": "warn",
                         "text": f"倍数 {slip.multiplier}×：倍投只警告（26121 ×50 中过一次）"})
    if slip.channel == "jczq" and slip.stake_yuan > cap_day * WARN_STAKE_SHARE:
        verdicts.append({"code": "V3", "level": "warn",
                         "text": f"单票 ¥{slip.stake_yuan:,} > 日帽 ¥{cap_day} 的一半"})
    n_matches = len(slip.faces or slip.legs)          # 足彩票面在 faces，腿只是渲染/结算用
    if slip.channel == "renjiu" and n_matches > RENJIU_PICK:
        verdicts.append({"code": "V4", "level": "veto",
                         "text": f"任九选了 {n_matches} 场：>9 场的容错复式渠道不可购"
                                 "（2026-10-12）——改成 9 场"})
    verdicts.extend(structure_notes(slip))
    won = win_prize(slip, model=prize_model, market=market)
    if won:
        taxed = (f"，单注超 1 万元、税后约 ¥{won['median_after_tax']:,}"
                 if won["median_after_tax"] else "")
        text = (f"中了估派 ¥{won['median']:,}（±1sd ¥{won['low']:,}–{won['high']:,}，"
                f"奖金模型{taxed}），票价 ¥{won['stake']:,}，"
                f"中了也不回本的概率 {won['p_short'] * 100:.0f}%")
        verdicts.append({"code": "V6", "level": "info" if won["pays_back"] else "warn",
                         "text": text if won["pays_back"]
                         else text + "：多半中了也不回本（只提醒，不否决）"})
    vetoed = any(v["level"] == "veto" for v in verdicts)
    mark = {"veto": "⛔", "warn": "⚠️", "info": "ℹ️"}
    lines = [f"{mark[v['level']]}{v['code']} {v['text']}" for v in verdicts]
    verdict = "**否决**（改票后再审）" if vetoed else "可出（人定，机器只否决已知坏结构）"
    lines.append("审票结论：" + verdict)
    return {"ratio": ratio, "detail": detail, "verdicts": verdicts, "vetoed": vetoed,
            "lines": lines}


def review_record(verdict: dict) -> dict:
    """随票入账的审票结论（2026-10-06）：否决与否、期望回报率、触发的否决/警告码。"""
    return {"vetoed": bool(verdict.get("vetoed")), "ratio": verdict.get("ratio"),
            "codes": [v["code"] for v in verdict.get("verdicts") or []
                      if v.get("level") in ("veto", "warn")]}
