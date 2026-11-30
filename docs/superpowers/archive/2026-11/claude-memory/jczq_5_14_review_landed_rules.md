---
name: jczq-5-14-review-driven-rules-r22-r25-landed
description: 2026-05-14 复盘 5/13（人工 6 张票净 +19.25 元 A 救场，6/8 alpha 全 miss，C 票连失 3 天）后落地 R22-R25
type: project
originSessionId: 426456cd-3492-4958-9fec-ae6624a44185
---
2026-05-14 用户对 5/13 复盘。5/13 人工 6 张票（A/B/C/D/E/F，100 元预算）实际 1/6 整票命中（仅 A 票），返奖 119.25 元，净 **+19.25 元**——A 救场连续第二天。

**关键发现**：
- A 票 hhad 让球三连 (007负+009让胜+003让负) +119.25
- 6/8 +12% Poisson alpha 全 miss（005 三仓 30 元 0:0/ttg1/1:0 全空，002 ttg1 = 0 球，004 hi-vol crs 0:0 = 2:0）
- 唯一 alpha 命中：002 crs 0:0 = 0:0，但 E 票 005 ttg1 拖累整票 miss
- 法甲 005 模型 λ=1.7 实际 3 球（残差 +1.3）
- C 票 5/11+5/12+5/13 累计 70 元押 Poisson alpha 0 中
- Hybrid 裁决采 Codex 立场把 004 crs 0:0 放进 D → 多输 15 元（vs Claude 单边 "跳过 hi-vol+coinflip" 立场）

## 落地的 4 条规则

| 规则 | 文件 | 行为 | 关键证据 |
|---|---|---|---|
| **R22** hi-vol crs 低进球 hard reject | `jczq_daily.py:_build_poisson_solo_plan` (analytics 参数 + `_r22_hi_vol_crs_blocked`) + `jczq_intelligence.py:select_top_legs` (hi-vol+coinflip) | hi-vol 联赛 crs 0:0/0:1/1:0 不进 poisson_solo；hi-vol+coinflip 双标场 crs 低进球任何 intent 都拒 | 5/13 D 票 004 hi-vol+coinflip crs 0:0 多输 15 元；10 天 crs 低进球三花 1/24 = 4.2% |
| **R23** crs 0:0 全局 +25% 阈值 | `jczq_daily.py:POISSON_SOLO_CRS_ZERO_ZERO_MIN_EDGE=0.25` + `_row_threshold` | crs 0:0 进 poisson_solo 需 edge ≥ +25%（其他 pick 仍 +15%） | 10 天 crs 0:0 单 pick 1/16 = 6.25% vs implied 8-15% |
| **R24** Poisson 单核连失冷却 | `jczq_strategy_memory.py:detect_poisson_solo_cooling_off` + `_update_recent_plan_results` + `jczq_daily.py:_build_poisson_solo_plan(cooling_off=True)` 末段 hard-cap 1 腿 | 最近 3 天 poisson_solo 全 miss → 下一次硬限 1 腿（无论几条 +EV）| 5/11+5/12+5/13 累计 70 元 alpha 0 中 |
| **R25** 法甲 ttg/crs Poisson 残差 bias | `jczq_strategy_memory.py:compute_league_residual_bias` + `jczq_intelligence.py:compute_poisson_edges(league_residual_bias=...)` | ≥ 5 联赛 ttg/crs 样本平均残差 > 0 → 该联赛所有 ttg/crs leg edge -0.10 | 法甲 7 ttg/crs 样本（5/10+5/12+5/13）全 miss |

## 单测（test_jczq_daily_iteration_rules.py 增 12 条）

- R22 三测：hi-vol 联赛 crs 0:0 拒 / non-hi-vol allowed / hi-vol+coinflip select_top_legs 拒
- R23 二测：crs 0:0 +20% 拒 / +26% allowed + 0:1 +18% 不受影响
- R24 三测：cooling_off=True 压 1 腿 / cooling_off=False 保留 2 腿 / `detect_poisson_solo_cooling_off` helper
- R25 四测：4 样本不触发 / 5 法甲 ttg/crs 样本系统性低估返 -0.10 / 4 样本 < 阈值返 {} / `compute_poisson_edges` 只对 ttg/crs 应用 bias

修过 3 条历史回归测试（R23 +25% 阈值导致 5/04 fixture crs 0:0 +22% 失效）：
- `test_rule_a_v2_never_combines_same_match_legs_in_solo_ticket` — fixture +22% → +30%
- `test_rule_a_v2_cross_match_support_extends_to_two_legs` — fixture +22% → +30%
- `test_replay_2026_05_04_inspires_full_4_of_4_inspiration` — 允许 5/04 poisson_solo 为空（5/04 周一007 +21.6% 不过 R23 floor），smoke test 重心改为 inspiration

全套 **648 测试 GREEN**（vs 5/12 复盘后 633 → 多 15 测试，含修过的 3 条回归 + 12 条新增）。

## 5/14 起 generator 行为变化

1. **R22 实战**：hi-vol 联赛（西甲/美职/欧冠/欧罗巴/沙职/巴甲/阿甲/解放者杯/南美杯）crs 0:0/0:1/1:0 不再进 C 票 / E 票
2. **R23 实战**：所有 crs 0:0 alpha edge 必须 ≥ +25%（5/13 005 +40.4% 仍能过；5/12 006 +16.3% 不能过）
3. **R24 实战**：5/14 generator 跑 brief 时若读到 5/11/5/12/5/13 三天 poisson_solo all-miss → C 票自动限 1 腿 + brief 显示 cooling-off 标注
4. **R25 实战**：法甲 ttg/crs leg 在 brief 第 4 节显示的 edge 已经是 bias 后（-0.10），自然降权

## R26 候选（pending）

5/13 复盘提议但本次未落库：
- **Hybrid 流程约束**：hi-vol+coinflip 双标场 Claude "跳过" 权重 ≥ Codex "兑现 alpha"——这是 SOP 层面而非代码层。已记入 SOP memory。
- **R26 005 法甲三仓集中度**：005 同场 3 pick (crs 0:0 / ttg1 / crs 1:0) 互斥但若联赛突变（如 1:2）三仓全空。R25 已部分覆盖（法甲 edge 全降）。pending 等 5/14-5/15 样本

## 触发文件

- `nutmeg/services/jczq_daily.py` — `compute_league_residual_bias` 和 `detect_poisson_solo_cooling_off` 调用 + R23 常量 + R24 cooling_off 末段
- `nutmeg/services/jczq_intelligence.py` — `select_top_legs` R22 拒 + `compute_poisson_edges` R25 偏移
- `nutmeg/services/jczq_strategy_memory.py` — R24 helper + R25 helper + `_update_recent_plan_results` 持久化
- `nutmeg/services/jczq_review.py` — `update_strategy_memory(plan_summaries=...)` 透传
- `tests/test_jczq_daily_iteration_rules.py` — 12 新测 + 3 修过测
