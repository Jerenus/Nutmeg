---
name: jczq-5-12-review-driven-rules-r17-r20-landed
description: 2026-05-12 复盘 5/11 (人审版 -100 元全输) 后从 generator 视角落地 4 条规则 R17-R20
metadata: 
  node_type: memory
  type: project
  originSessionId: 5d8de0d7-bb20-40f2-b581-6bc4f44cdea2
---

2026-05-12 用户对 5/11 复盘。5/11 人审版（final-value-plan，A/B/C/D/E 5 张票）实际 0/5 整票，**-100 元全输**。

**关键失败**：C 票主推（007 crs 0:0 @11.50 +72% Poisson edge × 001 ttg 1球 +21% edge，22 元，67.85x）2 腿均 LOST。joint hit ≈ 3% 即使 EV+ 也长输；这是单日"低进球叙事 over-concentration"陷阱。

**Why（每条规则）**：见各文件注释；都关联到 5/11 具体失败/胜利场景。

**R16 dropped**：原提议"crs 0:0/0:1/1:0 在 expected_goals ≥ 2.0 拒选"会同时误杀 5/04 周一007 (λ=2.8 → 实际 0:0 WIN +20x) 和 5/11 周一009 (λ=2.3 → 实际 0:0 WIN)，单事件方差太大无法清洁阈值化。R17 (narrative concentration) 覆盖了真正的失败模式。

## 落地的 4 条规则

| 规则 | 文件 | 行为 |
|---|---|---|
| **R17** poisson_solo 低进球叙事崩塌 | `jczq_daily.py:POISSON_SOLO_LOW_GOALS_LAMBDA_TRIGGER=2.3` + `_build_poisson_solo_plan` 末尾 narrative trim | 2 腿都是 low_goals (ttg 0/1/2球 OR crs 0:0/0:1/1:0) AND 任一 expected_goals ≥ 2.3 → 收缩到 1 腿；保留 highest Poisson edge 那条 |
| **R18** extreme low_goals crs 多样性 | `jczq_daily.py:EXTREME_CRS_LOW_PICKS=("0:0","0:1","1:0")` + `_search_plan` extreme 分支 R9 之后 | extreme 中 ≥ 2 个 crs 腿在 EXTREME_CRS_LOW_PICKS → 只保留 edge 最强的；其余砍掉 |
| **R19** contrarian/main hhad 让平 Poisson 一致性 | `jczq_intelligence.py:HHAD_DRAW_MIN_EDGE=-0.05` + `select_top_legs` 新参数 `hhad_draw_min_edge` | hhad 让平 picks 在 main/contrarian intent 下 Poisson edge < -5% → 拒选（draw_friendly 桶 ≠ Poisson verdict） |
| **R20** stable_base had Poisson 质量门 | `jczq_daily.py:STABLE_BASE_HAD_MIN_POISSON_EDGE=-0.10` + `_build_stable_base_plan` 新 `_r20_passes` 内部函数 | stable_base had favorite legs 需 Poisson expected_edge ≥ -10% (与 Rule J / R12 / R7.1 同档) |

## R17 keep-highest-edge 关键

R17 收缩到 1 腿时**保留 highest edge** 而不是 lowest λ。原因：
- 5/11 C 票 007 +72% edge (λ=1.9) vs 001 +21% edge (λ=2.5)：keep 007 → 单腿 11.5x 票
- 5/04 假设场景 007 +21.6% edge (λ=2.8) vs 005 +X% edge：keep 007 → 实际 5/04 007 是 0:0 命中
- "keep lowest λ" 会在 5/04 丢失 winner；"keep highest edge" 与历史 winner 对齐

## 5/11 验证（replay 对比）

| 票 | Old (无 R17-R20) | New (含 R17-R20) | 关键变化 |
|---|---:|---:|---|
| stable_base | `005胜 × 006胜 × 003负` 4.15x | `009 让胜 × 001 让负` 2.70x | **R20**: 005 had 胜 edge -10.5% / 006 had 胜 -10.0% 都被拒；改用 hhad 让胜 / 让负 |
| poisson_solo | 2 腿 (e.g. 007 0:0 × 001 ttg1) ~67.85x | **`007 0:0`** 单腿 11.50x | **R17**: 双 low_goals + 001 λ=2.5 ≥ 2.3 → 收缩；keep 007 (+72% > +21%) |
| contrarian | (含 007 hhad 让平) | `007 ttg1 × 004 让平 × 010 had平 × 008 ttg4` 254.39x | **R19**: 007 hhad 让平 Poisson -6.6% < -5% → 拒；改用 007 ttg 1球 |
| extreme | (generator 5/11 给 `006 hafu 负/胜`，无多 crs) | `006 hafu 平/负` 9.50x | **R18 未触发**（不是 crs low_goals 多腿场景）|

## 全套测试

633 passed (新增 6 条单测：R17 collapse + R17 sanity + R18 cap + R19 reject + R20 reject + R20 sanity)。

## 与 R1-R15 / Rules A-O 的关系

- **R17 vs R13**: R13 是 ttg ≤2球 + expected_goals ≥ 2.7 单腿过滤；R17 是双腿同质性 + λ ≥ 2.3 收缩（更宽松的 λ + 联合判断）
- **R18 vs R9**: R9 看 edge 强度；R18 看叙事多样性。两者都作用于 extreme 但维度独立
- **R19 vs R7.1**: R7.1 是 hhad 全池 -10% floor；R19 是 hhad 让平 -5% tighter floor (intent-aware)
- **R20 vs Rule B**: Rule B 是 had 赔率硬下限 1.50；R20 是 had 赔率 ≥ 1.50 之后再加一层 Poisson edge ≥ -10% 质量门

## Key insight: R16 dropped 的教训

当一个规则的"误杀率"和"命中率"都高时，单一阈值无法在历史样本里清洁地分离 winner / loser。这种情况下，**联合判断（R17 narrative concentration）**比**单点过滤（R16 expected_goals）**更适合落库 — 联合判断更接近"概率上避免 over-concentration"，而单点过滤会卡在样本噪声上。
