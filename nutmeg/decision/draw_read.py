"""§1g 平局判读（2026-12-14 Jun 拍板，取代「平局面排序」）。

旧 §1g 按市场平局概率直排；它回答「价格说哪几场最像平」，不回答「研究看到了什么」。新版每场给一档：

  最像平 / 有明确平局理由 / 热门失手多半是平 / 判断低于价格 / 不像平

附一句理由，市场平局概率留作参考列。**机器先按字段出草稿（`draft`），出包的 agent 按判断改定**，
定稿写进旁车每行 `draw_read` {`tier`, `reason`}；页面只排版定稿，定稿缺时写「缺」并并列机器草稿。

草稿读的信号（都取自已有字段，不算新概率；阈值是草稿用的，不是规则）。推高因素每条只算一个：
- 推高：研究表态保平或站平（legs-base `research_stance` face/cover 为 1，或 `prescription` 该场双选
  含 1；单独只算一个，不够进档）；翻车面指向平且弱方机制是低位拖平（`flip` → 1 且机制写
  低位/收缩/铁桶/大巴/拖）；弱方研究答进不了球（q3a ✗：热门失手几乎只会是平）；两队都低产
  （rubric `S_draw_mode` 答 yes）。市场平局概率不算推高因素，只用来排名次。
- 压低：研究读热门被高估且冷门指向另一方胜（`M_market_read` overpriced 且 `flip` → 3/0）；
  系统一点到「对攻」（市场价读法，只作压低的提示）。一方本季零平局或客场无平局、双方都丢球多，
  字段里没有，出包时由 agent 核。

分档（12-14 收紧，自上而下取第一条成立的）：
- 最像平：市场平局概率排本期前 3（`market_rank`，概率相同并列同一名次），且至少一个推高因素；
- 有明确平局理由：至少两个推高因素，且没有压低因素；
- 热门失手多半是平：q3a ✗，或翻车面指向平且弱方机制是低位拖平；
- 判断低于价格：有压低因素且市场平 ≥25%；
- 不像平：其余（只有研究保平一条的场落在这里，理由照写）。

计数：`draw_read_top2`（前两档开平 / 场）与旧 `draw_rank_top7` 并排跟踪 10 期（`issue_tallies`）。
"""
# ruff: noqa: E501  （HTML 模板一行一个元素，不折行）
from __future__ import annotations

import html
import re

e = html.escape

TIERS = ("最像平", "有明确平局理由", "热门失手多半是平", "判断低于价格", "不像平")
TOP2 = TIERS[:2]
TOP_RANK = 3               # 草稿阈值：「最像平」要市场平局概率排本期前 3
MIN_UP = 2                 # 草稿阈值：「有明确平局理由」要至少两个推高因素
LOW_BLOCK = re.compile(r"低位|收缩|铁桶|大巴|拖|密集防守|死守")
_FLIP_FACE = re.compile(r"→\s*([310])")
_FACE = {"3": "主胜", "1": "平", "0": "客胜"}


def _flip_face(row: dict) -> str | None:
    hit = _FLIP_FACE.search(str(row.get("flip") or ""))
    return hit.group(1) if hit else None


def _q3a_x(row: dict, leg: dict | None) -> bool:
    """弱方研究答进不了球：legs-base `q3a_opponent_scores` 为 False，或旁车 c1.q3a 以 ✗ 开头。"""
    lq = (leg or {}).get("license_questions") or {}
    if lq.get("q3a_opponent_scores") is False:
        return True
    c1 = row.get("c1") if isinstance(row.get("c1"), dict) else {}
    return str(c1.get("q3a") or "").lstrip().startswith("✗")


def draft(row: dict, leg: dict | None, p: list[float] | None, *, draw_rank: int | None = None,
          prescription: str | None = None, s1_card: dict | None = None) -> dict:
    """一场的机器草稿 → {tier, reason, up, down}。`p` 是市场 3/1/0（百分数），`draw_rank` 是市场平局
    概率在本期的名次（`market_rank`；缺则不进「最像平」）。`up` 是推高因素（每条一个）。"""
    leg = leg or {}
    stance = leg.get("research_stance") or {}
    items = (leg.get("rubric") or {}).get("items") or {}
    flip = _flip_face(row)
    up: list[str] = []
    down: list[str] = []
    if stance.get("face") == "1" or stance.get("cover") == "1":
        up.append("研究表态" + ("站平" if stance.get("face") == "1" else "保平"))
    elif prescription and "1" in prescription and len(prescription) == 2:
        up.append(f"研究处方双 {prescription} 盖平")
    low_block = flip == "1" and bool(LOW_BLOCK.search(str(row.get("flip") or "")))
    if low_block:
        up.append("翻车面指向平，弱方机制是低位拖平")
    q3a_x = _q3a_x(row, leg)
    if q3a_x:
        up.append("弱方研究答进不了球（q3a ✗），热门失手几乎只会是平")
    if str((items.get("S_draw_mode") or {}).get("answer") or "") == "yes":
        up.append("研究判两队都低产（S_draw_mode）")
    read = str((items.get("M_market_read") or {}).get("answer") or stance.get("market_read") or "")
    if read.startswith("overpriced") and flip in ("3", "0"):
        down.append(f"研究读热门被高估，冷门指向{_FACE[flip]}")
    if s1_card and "shootout" in (s1_card.get("flagged") or []):
        down.append("系统一点到对攻（市场价读法）")
    if draw_rank is not None and draw_rank <= TOP_RANK and up:
        tier = "最像平"
    elif len(up) >= MIN_UP and not down:
        tier = "有明确平局理由"
    elif q3a_x or low_block:
        tier = "热门失手多半是平"
    elif down and p and p[1] >= 25:
        tier = "判断低于价格"
    else:
        tier = "不像平"
    reason = "；".join(up) or "没有推高平局的字段"
    if draw_rank is not None:
        reason = f"市场平第 {draw_rank} 位；" + reason
    if down:
        reason += "；压低：" + "；".join(down)
    return {"tier": tier, "reason": reason, "up": up, "down": down}


def validate(value) -> str | None:
    """`draw_read` 合规 → None，否则一句错误。"""
    if not isinstance(value, dict):
        return "draw_read 要写成 {tier, reason}"
    if value.get("tier") not in TIERS:
        return f"draw_read.tier 只能是 {' / '.join(TIERS)}（现为「{value.get('tier')}」）"
    if not str(value.get("reason") or "").strip():
        return "draw_read.reason 要写一句理由"
    return None


def market_rank(rows: list[dict], price_of) -> dict[str, int]:
    """按市场平局概率从高到低的名次（旧 §1g 的机械排序）。平局概率相同（按页面显示的一位小数比）
    的场并列同一名次，下一名跳过并列的场数（30.3、30.3、27.9、27.9 → 1、1、3、3；2026-12-14）。
    `price_of(row)` → 3/1/0 百分数或 None；没有价的场不排。"""
    draws = {r["no"]: round(float(p[1]), 1) for r in rows if (p := price_of(r))}
    return {no: 1 + sum(1 for x in draws.values() if x > d) for no, d in draws.items()}


def render(view: dict, matches: dict[str, dict]) -> str:
    """页面一节（锚点 `draw`）：每场一档 + 一句理由 + 市场平局概率（参考）。定稿缺写「缺」并并列草稿。"""
    rows = view["packet"]["rows"]
    if not rows:
        return ""
    legs = view.get("legs") or {}
    presc = view.get("prescription") or {}
    s1 = view.get("s1") or {}
    rank = market_rank(rows, lambda r: matches[r["no"]].get("p"))
    built = []
    for r in rows:
        m = matches[r["no"]]
        p = m.get("p")
        mach = draft(r, legs.get(r["no"]), p, draw_rank=rank.get(r["no"]),
                     prescription=presc.get(r["no"]), s1_card=s1.get(r["no"]))
        final = r.get("draw_read") if validate(r.get("draw_read")) is None else None
        built.append((r, m, p, mach, final))

    def order(item):
        _, _, p, mach, final = item
        tier = (final or {}).get("tier") or mach["tier"]
        return (TIERS.index(tier), -(p[1] if p else 0))

    trs = []
    for r, m, p, mach, final in sorted(built, key=order):
        home, _, away = m["name"].partition("-")
        if final:
            read = f'<b>{e(final["tier"])}</b><div>{e(str(final["reason"]))}</div>'
            if final["tier"] != mach["tier"]:
                read += f'<div class="sub">机器草稿：{e(mach["tier"])}（{e(mach["reason"])}）</div>'
        else:
            read = (f'<b>缺</b><div class="sub">机器草稿：{e(mach["tier"])}（{e(mach["reason"])}），'
                    "待出包定稿</div>")
        draw = f"{p[1]:.1f}%" if p else "缺"
        no_rank = f'<div class="sub">第 {rank[r["no"]]}/{len(rank)}</div>' if r["no"] in rank else ""
        trs.append(f'<tr><td>{e(r["no"])}</td><td><a href="#m{e(r["no"])}">{e(home)} <i>对</i> {e(away)}</a>'
                   f'<div class="sub">{e(str(r.get("tier") or "缺"))} 档 · 默认 {e(str(r.get("default") or "缺"))}</div></td>'
                   f'<td>{read}</td><td class="num">{draw}{no_rank}</td></tr>')
    done = sum(1 for *_, f in built if f)
    top = [r["no"] for r, *_, f in built if f and f["tier"] in TOP2]
    lead = (f"定稿 {done}/{len(rows)} 场" + (f"；前两档（最像平、有明确平局理由）{len(top)} 场：{'、'.join(top)}"
                                            if done else "") + "。")
    return f'''<section id="draw"><h2>平局判读</h2>
<p class="lead">每场一档：{" / ".join(TIERS)}。{e(lead)}市场平局概率只作参考列（旧 §1g 的排序名次附在下面）。</p>
<div class="scroll"><table class="dr"><thead><tr><th>场</th><th>对阵</th><th>判读与理由</th><th>市场平（参考）</th></tr></thead>
<tbody>{"".join(trs)}</tbody></table></div>
<p class="sub">定稿取自旁车每行 draw_read；草稿由 nutmeg/decision/draw_read.py 按字段机械出（推高：研究保平、翻车面低位拖平、q3a ✗、S_draw_mode，各算一个；压低：读高估、系统一对攻；最像平要市场平排前 3 加一个推高，有明确平局理由要两个推高且无压低），阈值只用于草稿，不是规则。只展示，不改默认动作。计数：前两档开平 / 场（draw_read_top2）与旧前 7 位（draw_rank_top7）并排跟踪 10 期。</p>
</section>'''
