"""分析包的确定性部分（类 Super-agent S5.1，2026-11-17 计划）。

全部从 `.claude/commands/zucai-packet.md` 写死的映射搬来，模型只写散文与条件逐条标记；
这里算出的值覆盖模型——升档难于降档，代码只许往下改：
- 档：最大面切档；线上方 ≤2pp 的边线场与偏差修正口径会掉档的场按下一档（规则 a 补条·边线场）；
- 默认动作：B/b 档没有否决项单（2026-12-14 起：底部格、锚方 fail、预警 ≥2，`packet_doc.licence`）、
  A 档 ≥许可门槛单，不够双并标缺；D 档或三面相差 ≤5pp 任九丢、规则 b 硬币先丢、
  读高估/锚方 fail 不反打、研究包并列两读；
- ④ 机械判：锚方有事实反证 → ✗；轮换窗口或「休 ≤4 天且名单停售后才出」→ ?（? 在许可里算 ✗）；
- 板型与规则 a：许可单按市场 P 从高到低取；热 4单5双（降到 3单6双 ¥128，许可单 <3 空仓）、
  半热 3单6双（降到 2单7双 ¥256，<2 空仓）、冷 2单7双 ¥256（<2 空仓）；票价高于刹车单票上限
  也空仓；空仓时字典主形照旧给、标未许可。

A 档许可（假设 6）：契约里 A 档七项，换算成 ≥6/7；shadow 首期由 Jun 确认，确认前以代码值为准。
"""
from __future__ import annotations

from nutmeg.decision.faces import FACE_OF, FACES
from nutmeg.decision.tier_edge import TIER_LINE, corrected, read_tier_of, tier_of
from nutmeg.decision.white_line import ratio
from nutmeg.decision.zucai_draft import (
    PRICE_PER_NOTE,
    RENJIU_PICK,
    _notes,
    _p_all,
    drop_c_reference,
)

ORDER = ("A", "B", "b", "C", "D")
N_BY_TIER = {"A": 7, "B": 5, "b": 5, "C": 5, "D": None}
# B/b ≥4/5（2026-11-23 Jun 批：⑥ 移出计数；旧口径 ≥5/6 照认）；A 七项按 ≥6/7（计划换算，shadow
# 首期 Jun 确认）。C 档也是 n=5，但它在下面先走候选博胆那条路，到不了这张表。
LICENSE_K = {7: 6, 6: 5, 5: 4}
C_BOLD_K = 4                      # C 档 ≥4/5 只是候选博胆，不是许可单
COIN_PP = 5.0
SINGLE_FLOOR = TIER_LINE["C"]      # <45 不单
SAVE_ONLY_MAX = 0.53
# 板型 → (主形单数, 最少单数, 降形价帽)
SHAPES = {"hot": (4, 3, 128), "half": (3, 2, 256), "cold": (2, 2, 256)}
BOARD_CN = {"hot": "热", "half": "半热", "cold": "冷"}
CIRCLED = "①②③④⑤⑥⑦"


def lower(a: str, b: str) -> str:
    return ORDER[max(ORDER.index(a), ORDER.index(b))]


def computed_tier(fair: dict[str, float]) -> tuple[str, bool]:
    """→ (档, 是否因边线/修正口径降档)。"""
    face = max(fair, key=fair.get)
    p = fair[face]
    raw = tier_of(p)
    tier = lower(read_tier_of(p), tier_of(corrected(fair)[face]))
    return tier, tier != raw


def _codes(fair: dict[str, float], k: int) -> str:
    top = set(sorted(FACES, key=lambda f: -fair[f])[:k])
    return "".join(d for d in "310" if FACE_OF[d] in top)


def mechanical_q4(*, contradicted: list[str], rest_days: int | None, lineup_before_close: bool,
                  rotation_window: bool) -> tuple[str, str] | None:
    """④ 机械判（只降不升）：→ (标记, 理由)；None＝不强制。"""
    if contradicted:
        return "✗", "待核（反证：" + "；".join(contradicted[:2]) + "）"
    if rotation_window:
        return "?", "研究：轮换窗口（q5_no_rotation_window=false）"
    if rest_days is not None and rest_days <= 4 and not lineup_before_close:
        return "?", f"机械判：锚方休 {rest_days} 天、名单停售后才出"
    return None


def row_default(*, tier: str, k: int | None, n: int | None, fair: dict[str, float],
                prescription: str | None, market_read: str | None, anchor_fail: bool,
                coin_rule_b: bool, vetoes: list[str] | None = None) -> dict:
    """一场的默认动作：→ {default, sfc_default, default_note, licensed, dead}。
    `vetoes`（B/b 档，`packet_doc.licence` 的否决项）给了就按否决项许可：没有否决就可单；
    不给（A 档、旧调用）按条数门槛。"""
    ps = sorted(fair.values(), reverse=True)
    spread = (ps[0] - ps[2]) * 100
    top1, top2 = _codes(fair, 1), _codes(fair, 2)
    excluded = next(d for d in "310" if d not in top2)
    dead_double = f"排 {excluded} {round(fair[FACE_OF[excluded]] * 100)}"
    if tier == "D" or spread <= COIN_PP:
        coin = spread <= COIN_PP
        return {"default": "丢", "sfc_default": "310" if coin or prescription == "310" else top2,
                "default_note": ("三面相差 ≤5pp" if coin else "D 档") + "：任九丢",
                "licensed": False, "dead": "—"}
    if tier == "C":
        if coin_rule_b:
            return {"default": "丢", "sfc_default": top2,
                    "default_note": "规则 b：无克制机制且无洞＝硬币，任九先丢",
                    "licensed": False, "dead": "—"}
        note = "C 档 ≥4/5 候选博胆（不是许可单）" if k is not None and k >= C_BOLD_K else None
        return {"default": top2, "sfc_default": "310" if prescription == "310" else None,
                "default_note": note, "licensed": False, "dead": dead_double}
    need = None if vetoes is not None else LICENSE_K.get(n or 0)
    if vetoes is not None:
        licensed = not vetoes and ps[0] >= SINGLE_FLOOR
    else:
        licensed = need is not None and k is not None and k >= need and ps[0] >= SINGLE_FLOOR
    notes: list[str] = []
    if vetoes:
        notes.append("否决：" + "；".join(vetoes))
    if licensed and (market_read == "overpriced" or anchor_fail):
        licensed = False
        notes.append("读高估/锚方 fail 不反打：单退成双")
    if licensed and ps[0] <= SAVE_ONLY_MAX:
        notes.append("≤53% 单只是省注")
    if not licensed and need is not None and k is not None and k < need:
        notes.append(f"标缺 {k}/{n}")
    sfc = None
    if prescription == "310":
        notes.append(f"死门双 {top2}（{dead_double}）／研究包 310")
        sfc = "310"
    default = top1 if licensed else top2
    dead = ("排 " + "".join(d for d in "310" if d != top1)) if licensed else dead_double
    return {"default": default, "sfc_default": sfc, "default_note": "；".join(notes) or None,
            "licensed": licensed, "dead": dead}


def board_type(rows: list[dict]) -> str:
    n_a = sum(r["tier"] == "A" for r in rows)
    n_b = sum(r["tier"] == "B" for r in rows)
    if n_a >= 3 or n_a + n_b >= 5:
        return "hot"
    return "half" if n_a + n_b >= 3 else "cold"


def _shape(board: dict, rows: list[dict], singles: list[str], label: str) -> dict | None:
    by_no = {r["no"]: r for r in rows}
    faces = {no: _codes(board[no]["belief"], 1) for no in singles}
    rest = sorted((r["no"] for r in rows if r["no"] not in faces),
                  key=lambda no: (by_no[no]["tier"] == "D" or by_no[no]["default"] == "丢",
                                  -sum(sorted(board[no]["belief"].values())[1:])))
    for no in rest[:RENJIU_PICK - len(faces)]:
        d = by_no[no]["default"]
        faces[no] = d if len(d) == 2 else _codes(board[no]["belief"], 2)
    if len(faces) != RENJIU_PICK:
        return None
    faces = dict(sorted(faces.items(), key=lambda kv: int(kv[0])))
    notes = _notes(faces)
    return {"label": label, "faces": faces, "price": notes * PRICE_PER_NOTE,
            "p": round(_p_all(board, faces), 6)}


def decide_shapes(board: dict, rows: list[dict], *, budget_yuan: int) -> dict:
    """→ {default{action, reason}, main_shape, alternatives, board, licensed}。
    `board` 是 `zucai_draft.load_board` 的板；`rows` 是逐行校验后的行
    （含 tier / default / licensed）。"""
    kind = board_type(rows)
    want, least, cap = SHAPES[kind]
    # 没有否决的候选按市场 P（最大面）从高到低取主形要的条数（2026-12-14）
    licensed = sorted((r["no"] for r in rows if r.get("licensed")),
                      key=lambda no: (-max(board[no]["belief"].values()), int(no)))
    name = BOARD_CN[kind]
    if len(licensed) >= want:
        singles, label = licensed[:want], f"{want}单{RENJIU_PICK - want}双"
    elif len(licensed) >= least:
        singles, label = licensed, f"{len(licensed)}单{RENJIU_PICK - len(licensed)}双"
    else:
        ranked = sorted((r["no"] for r in rows if r["tier"] in ("A", "B", "b")),
                        key=lambda no: -ratio(board[no]["belief"])[2])
        singles = ranked[:want]
        label = f"{len(singles)}单{RENJIU_PICK - len(singles)}双（未许可）"
    main = _shape(board, rows, singles, label)
    if len(licensed) < least:
        action, reason = "空仓", (f"许可证层：许可单 {len(licensed)} 条，{name}板最少 {least} 条"
                                  "（规则 a）；机器默认空仓")
    elif main is None:
        action, reason = "空仓", "凑不齐 9 场：机器默认空仓"
    elif main["price"] > cap:
        action, reason = "空仓", (f"降形价 ¥{main['price']} 超{name}板价帽 ¥{cap}（规则 a）；"
                                  "机器默认空仓")
    elif main["price"] > budget_yuan:
        action, reason = "空仓", (f"刹车档/期前定额单票 ≤¥{budget_yuan}，主形 ¥{main['price']}；"
                                  "机器默认空仓")
    else:
        action, reason = "出票", f"{name}板 · 许可单 {len(licensed)} 条 · 主形 {label}"
    alternatives = []
    if main is not None and singles:
        weakest = min(singles, key=lambda no: ratio(board[no]["belief"])[2])
        alt = _shape(board, rows, [s for s in singles if s != weakest],
                     f"替代·命中装置（{weakest} 改双）")
        if alt is not None:
            alternatives.append(alt | {"role": "替代"})
    ref = drop_c_reference(board, channel="renjiu", cap_yuan=800)
    if ref is not None:
        alternatives.append({"label": "丢光C档形", "faces": ref["faces"],
                             "price": ref["stake_yuan"], "p": ref["p_all"], "role": "丢光C档",
                             "note": ref.get("note") or None})
    return {"default": {"action": action, "reason": reason}, "main_shape": main,
            "alternatives": alternatives, "board": kind, "licensed": licensed}
