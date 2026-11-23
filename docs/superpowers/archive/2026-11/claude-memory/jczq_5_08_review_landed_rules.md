---
name: JCZQ 5/08 review-driven rules R1-R8 landed
description: 2026-05-08 复盘从 5/07 失败 (P/L -36元) 抽出的 8 条新规则全部落地，含 R1-R8 + R4 + R7
type: project
originSessionId: 70a5e0e7-3c87-4b9f-a4e0-783522da40c0
---
2026-05-08 用户要求把 5/07 复盘出的经验做成落地代码。共落地 **8 条**新规则（R1-R8 编号），全套 608 测试 GREEN。

**Why:** 5/07 100元投入仅回收64元（A 票 2.56× 中），P/L -36元。两大根因：(1) Poisson 0:0 alpha 双场跨场（005+002）联合命中率 ~0.6% 但被卖成"alpha"；(2) Rule C hi-vol 联赛识别不到 (欧罗巴/解放者杯/沙职 都打高进球但 oracle 样本不足)。

**How to apply:** 这些规则在 generator 自动跑，不需要 Claude 手动加。Brief 出来时这些约束已经应用。

## 落地的规则

| 规则 | 文件 | 行为 |
|---|---|---|
| **R1** Poisson λ 校准反馈环 | `jczq_strategy_memory.py:_update_poisson_residuals` + `compute_poisson_lambda_signals` + `jczq_daily.py:_build_poisson_solo_plan` | 复盘存 goal_residual；avg ≥ +0.5 + samples ≥ 3 时该联赛 crs min_edge 从 +15% 升到 +25% |
| **R2** hi-vol 联赛 override | `jczq_intelligence.py:HIGH_VOL_LEAGUE_OVERRIDE` | 欧冠/欧罗巴/欧联/解放者杯/南美杯/美职/沙职/巴甲/阿甲 自动 hi-vol 触发，不等样本累积 |
| **R3** Rule L 集中度硬执行 | `jczq_diagnostics.py:apply_rule_l_concentration_cap` | 单场 >3 张票时从最低优先级 plan 砍腿；保护 plan 类别（min_legs floor），feasibility gate（matches ≥ 5）|
| **R5** Rule A v3 跨场 crs 上限 | `jczq_daily.py:POISSON_SOLO_MAX_CRS_LEGS=1` | poisson_solo 单票最多 1 条 crs 腿；2 条 crs 跨场联合命中率 ~0.6% |
| **R6** main 池多样性 | `jczq_diagnostics.py:enforce_main_plan_pool_diversity` + `jczq_daily.py:_apply_rule_r6_main_diversity` | main 单池 >60% 且非 had 主导时强制 swap；had 主导是设计本意，免触发 |
| **R8** review.json schema 富化 | `jczq_review.py:enrich_graded_legs` | 每条 graded_leg 加 narrative_tag / expected_edge / expected_goals / realized_goals / goal_residual |
| **R4** late_kickoff 风险位 | `jczq_intelligence.py:_is_late_kickoff` + `MatchAnalytics.is_late_kickoff` + `jczq_diagnostics.py:apply_rule_n_late_kickoff_cap` | match_time hour ∈ [6, 12) Beijing 标 late_kickoff；main/inspiration 单票 ≤1 条 |
| **R7** Poisson hhad 让球盘定价 | `jczq_poisson.py:fair_odds_hhad` + `_compute_hhad_probs` + `compute_poisson_edges` 扩展 | 用 score grid + handicap 算 让胜/让平/让负 公允概率；compute_poisson_edges 现产出 hhad 行（+EV 时 brief 第 4 节自动显示）；select_top_legs 暂保持 hhad 不过滤（非破坏性扩展） |

## 全部已落地

## R1 数据流

1. R8 在 review 阶段把 expected_goals / realized_goals / goal_residual 写到 graded_legs
2. R1 `_update_poisson_residuals` 把这些数据按 (date, match_no, pool) 累积到 `memory["poisson_residuals"]`（cap 200）
3. 第二天 generator `_build_plans` 调 `compute_poisson_lambda_signals(memory, pool="crs")` 拿到 per-league 推荐 min_edge
4. 传入 `_build_poisson_solo_plan(league_min_edge=...)` 影响 eligible 行筛选

## 第一次跑流程

需要先有 ≥3 天复盘累积 residuals，R1 才有信号。可以执行：

```bash
# 重跑最近 3 天复盘以填充 R8 enrichment + R1 residuals
uv run python -m nutmeg.interfaces.cli jczq-daily-review --date 2026-05-05 --output-dir .nutmeg-data/jczq
uv run python -m nutmeg.interfaces.cli jczq-daily-review --date 2026-05-06 --output-dir .nutmeg-data/jczq
uv run python -m nutmeg.interfaces.cli jczq-daily-review --date 2026-05-07 --output-dir .nutmeg-data/jczq
```

但 update_strategy_memory 里有 `reviewed_dates` 重复保护，所以已经跑过的会幂等更新但不会重新累积 patterns（poisson_residuals 写入逻辑有 `seen` 去重，所以重跑安全）。
