"""深研 JSON → 样本表同一口径的研究块（唯一一处；训练样本与系统一打分共用）。

2026-12-01 从 `experiments/decision_samples_build.py` 原样挪来（只挪不改）：建表脚本与
`s1_situations.view_from_live` 都从这里取，保证训练与打分读同一份口径。
2026-12-15 只加两个键（`license_questions.q5_no_rotation_window`、`underdog_path_exists`），
供系统一 v2 标签（否决项预警、翻车两步）读；已有键不变。
"""
from __future__ import annotations

from nutmeg.decision.prospective import prospective_fields

FACES = ("3", "1", "0")
KEY = {"3": "home", "1": "draw", "0": "away"}


def prospective(captured, kickoff):
    """判断早于开球（单一来源 `nutmeg.decision.prospective`；无时区的时刻按北京时间读）。"""
    return prospective_fields(judged_at=captured, kickoff_bj=kickoff,
                              judged_at_source=None)["provably_prospective"]


def hole_from_research(rs, fav_side):
    """新旧两种 hole_location 都折算成 {side_raw, rel(fav/dog/both/none), unit, priced_in}。"""
    h = rs.get("hole_location") or rs.get("_hole") or {}
    if not isinstance(h, dict):
        return None
    if "side" in h:  # 新 schema（2026-09-26 起）
        side, unit, priced = h.get("side"), h.get("unit"), h.get("priced_in")
    else:  # 旧 schema：{opponent: unit|null, anchor: unit|null}
        opp, anc = h.get("opponent"), h.get("anchor")
        if opp and anc:
            side, unit = "both", f"{anc}/{opp}"
        elif opp:
            side, unit = "underdog", opp
        elif anc:
            side, unit = "anchor", anc
        else:
            side, unit = "none", "none"
        priced = h.get("priced_in")
    rel = side
    if side in ("home", "away"):
        rel = (
            "fav"
            if (side == "home" and fav_side == "3") or (side == "away" and fav_side == "0")
            else "dog"
        )
    elif side == "anchor":
        rel = "fav"
    elif side == "underdog":
        rel = "dog"
    return {
        "side_raw": side,
        "rel": rel,
        "unit": unit,
        "priced_in": priced,
        "schema": "v2" if "side" in h else "v1",
    }


def research_block(rs, fav_side, kickoff):
    if not rs:
        return None
    st = rs.get("stance") or {}
    sb = rs.get("strength_balance") or {}
    d3 = rs.get("death_three_proofs") or {}
    up = (
        sb.get("underdog_path") or rs.get("underdog_path") or {}
    )  # 契约位置在 strength_balance 下（09-26 起）
    lq = rs.get("license_questions") or {}
    rub = (rs.get("rubric") or {}).get("items") or {}
    cap = rs.get("captured_at") or rs.get("researched_at")
    # 翻车面标签：strength_balance.underdog_path.strength（09-26 起契约字段）；
    # 09-26 前的旧研究没有这一块，才用牌照 q2_route 作代理（机械派生，upset_label_src 标明）
    if up.get("strength"):
        label, label_src = up.get("strength"), "underdog_path.strength"
    elif "q2_route" in lq:
        label, label_src = (
            ("real" if lq.get("q2_route") else "weak"),
            "derived:license_questions.q2_route",
        )
    else:
        label, label_src = None, None
    return {
        "schema": "codex"
        if "my_action" in rs
        else ("v0" if "collapse_two_columns" in rs else ("v1" if "stance" not in rs else "v2")),
        "captured_at": cap,
        "prospective": prospective(cap, kickoff),
        "anchor_side": rs.get("anchor_side") or rs.get("anchor"),
        "anchor_integrity": rs.get("anchor_integrity"),
        "hole": hole_from_research(rs, fav_side),
        "verdict": sb.get("verdict"),
        "stance_face": st.get("face"),
        "stance_cover": st.get("cover"),
        "stance_structure": st.get("structure"),
        "stance_alt": st.get("alt_face"),
        "market_read": st.get("market_read"),
        "confidence": st.get("confidence", rs.get("confidence")),
        "tilt_zeroed": st.get("tilt_zeroed"),
        "license_questions": {
            k: lq.get(k)
            for k in (
                "q1_spine",
                "q2_route",
                "q3a_opponent_scores",
                "q3b_opponent_takes_points",
                "q4_no_context_flag",
                "q5_no_rotation_window",  # 2026-12-15 加：否决项「轮换窗口」与翻车两步要读
            )
        }
        if lq
        else None,
        "death_proofs": {
            f: (d3.get(KEY[f]) or {}).get("proof_count") or (d3.get(KEY[f]) or {}).get("proofs_met")
            for f in FACES
        }
        if d3
        else None,
        "directional_flags": rs.get("directional_flags"),
        "nondirectional_flags": rs.get("nondirectional_flags"),
        "crash_markers": rs.get("crash_markers"),
        "team_tags": rs.get("team_tags"),
        "upset_label": label,
        "upset_label_src": label_src,
        "underdog_path_side": up.get("side"),
        "underdog_path_exists": up.get("exists"),  # 2026-12-15 加：翻车两步「路线真实」要读
        "underdog_routes": (up.get("routes") or [])[:4],
        "rubric": {
            k: {
                "p": v.get("p"),
                "answer": v.get("answer"),
                "abstain": v.get("abstain"),
                "tier": v.get("source_tier"),
            }
            for k, v in rub.items()
        }
        if rub
        else None,
        "rubric_abstain_n": sum(1 for v in rub.values() if v.get("abstain")) if rub else None,
        "premise_corrections_n": len(rs.get("premise_corrections") or []),
        "schedule": rs.get("schedule"),
    }
