---
name: JCZQ 5/10 review-driven rules R9-R15 landed
description: 2026-05-10 复盘 5/09（人审版 +1396 元大胜，C 票 074.80x 命中）后从 generator 视角落地 6 条规则
type: project
originSessionId: 43ee27b8-2960-4b71-9b99-d6df877fa162
---
2026-05-10 用户对 5/09 复盘。**5/09 人审版（GPT vs Claude debate + 人工裁决）实际 +1396 元大胜**，C 票 `007 crs 0:0 × 019 ttg 1球` 74.80x 命中。Generator 直出版本会输出 `007 × 016 ttg 1球` (110x) 挂在 016 (expected_goals=3.2 实际 4 球)。

**根因**：Generator 在多个环节的过滤是软降权而不是硬过滤，让 hi-vol/低 expected_goals 不一致/低 edge 等陷阱腿溜进高优先级票。本次 6 条规则把人审里 Claude 已经识别出来的陷阱代码化。

**Why（每条规则）：** 见各文件注释；都关联到 5/09 具体失败/胜利场景。

**How to apply**：规则在 generator 自动跑，brief 输出后这些约束已应用。

## 落地的 6 条规则

| 规则 | 文件 | 行为 |
|---|---|---|
| **R9** extreme crs 跨场质量门 | `jczq_daily.py:EXTREME_CRS_MULTI_LEG_PEAK_EDGE/MIN_EDGE` + `_search_plan` extreme 分支 | extreme 内 ≥2 个 crs 腿时：strongest ≥ +25% AND extras ≥ +15%；否则砍弱腿（fallback 单 crs） |
| **R10** hi-vol main/contrarian ttg 硬过滤 | `jczq_intelligence.py:select_top_legs` 内 intent ∈ {main, contrarian} + ttg ≤ 2球 + is_high_volatility_league → continue | 替代 Rule C 软降权 (-0.5 score)；5/09 周六026 美职 ttg 2球→实际 6 球 |
| **R11** draw_cluster edge floor | `jczq_daily.py:DRAW_CLUSTER_EDGE_FLOOR=-0.08` + `_build_draw_cluster_plan` | draw_cluster had 平 腿 expected_edge ≥ -8%；不够则降到 3/2 腿；5/09 4 腿全 -10%~-13% → 0/4 |
| **R12** false_signal ttg/crs/hafu edge floor | `jczq_daily.py:FALSE_SIGNAL_PRICED_EDGE_FLOOR=-0.10` + `_build_false_signal_plan` 内 `_r12_passes` | 模型可定价池腿 edge ≥ -10%；5/09 周六024 ttg 4球 edge -19% 进了 false_signal |
| **R13** poisson_solo expected_goals 一致性 | `jczq_intelligence.py:PoissonEdgeEntry.expected_goals` + `jczq_daily.py:POISSON_SOLO_TTG_LOW_GOAL_THRESHOLD=2.7` | poisson_solo ttg ≤ 2 球 仅在 expected_goals < 2.7 时允许；5/09 周六016 expected=3.2 出 ttg 1球 是核心 bug |
| **R15** contrarian 不深押强胆 | `jczq_intelligence.py:select_top_legs` (contrarian + is_strong_banker + hhad 让胜 ≤ 3.0 → continue) + `_rule_i2_contrarian_replacement(is_strong_banker=...)` | contrarian 不允许"hhad 让胜 odds ≤ 3.0"在强胆场（had ≤ 1.50/is_strong_banker）；5/09 周六029 莱切让尤文 1 球差胜 deep-leverage |

## R13 数据流

1. `compute_poisson_edges` 把 `fit.home_lambda + fit.away_lambda` 写到 `PoissonEdgeEntry.expected_goals`
2. `_build_poisson_solo_plan` 内 `_r13_consistent(row)`：
   - 非 ttg / 非 0/1/2球 → 通过
   - expected_goals=0（synthetic 旧 fixture 默认值）→ 通过（向后兼容）
   - expected_goals < 2.7 → 通过
   - 否则 → 拒选

## 5/09 验证（replay 对比）

| 票 | Old 总赔率 | New 总赔率 | 关键变化 |
|---|---:|---:|---|
| main | 109.59x | 162.78x | R10 砍 026 ttg 2球 → 改为 4 腿 had 平 |
| poisson_solo | 110.00x | 56.10x | R13 把 016 ttg 1球（expected_goals=3.2）赶走，改用 008 ttg 1球（expected_goals=1.8） |
| extreme | 143.00x | 16.00x | R9 砍 010 0:0（edge +7%），保留 1 腿 fallback 到 hafu |
| contrarian | 142.55x | 272.87x | R15 把 029 hhad 让胜（@2.8）→ 让平（@3.3）；让平实际命中 ✓ |
| draw_cluster | 143.88x | (空) | R11 4 腿全 edge < -8% → 整张票降到 0 腿 |

## 全套测试

627 passed (新增 6 条单测：R9/R10/R11/R12/R13/R15 + R13 sanity)。
6 天 replay (5/04-5/09) 全部跑通，老规则未破坏（5/05 poisson_solo 1/1、5/07 stable_base + false_signal 整票命中维持）。

## 与 R1-R8 / Rules A-O 的关系

- **R9 vs Rule J**: Rule J 是 CRS_POISSON_EDGE_FLOOR=-0.10 (单腿下限)；R9 是 ≥ 2 crs 时的"alpha 强度"门
- **R10 vs Rule C**: Rule C 是 -0.5 score 软降权；R10 是硬过滤 (intent in {main, contrarian})
- **R12 vs Rule I-2**: Rule I-2 contrarian 拒 < -15%；R12 false_signal 拒 < -10% (false_signal 比 contrarian 更靠近正 EV)
- **R13 vs Rule A v2**: Rule A v2 是 edge ≥ +15% 入选；R13 加 expected_goals 一致性二次门（避免 +EV 但抽样难命中的低 ttg pick）
- **R15 vs Rule D (SOP)**: 把 SOP 里"反大众不机械反强胆"从文档/brief 文本传递阶段落到 generator 代码硬过滤
