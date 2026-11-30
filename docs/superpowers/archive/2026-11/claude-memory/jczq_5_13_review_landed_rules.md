---
name: jczq-5-13-review-driven-rule-r21-landed
description: 2026-05-13 复盘 5/12（人工融裁决 6 张票净 +2.25 微盈，A 救场，5/5 alpha 全 miss）后落地 R21
metadata: 
  node_type: memory
  type: project
  originSessionId: e2024376-cb64-4897-9521-4c6a0137d2dc
---

2026-05-13 用户对 5/12 复盘。5/12 人工融裁决版（A/B/C/D/E/F 6 张票，100 元预算）实际 1/6 整票命中（仅 A 票），返奖 102.25 元，净 **+2.25 元微盈**。

**关键发现**：
- A 票 hhad 让负三连救场（006/004/008，全部市场已定价的让球客胜）+102.25
- 5/5 +12% Poisson low_goals alpha 全 miss（007/004/006/001 crs 0:0 + 007 ttg 1球）
- C 票 R17 override（28 元押双 alpha）+ E + F 全归零
- 法甲 006 模型 λ=2.2 实际 2:3 = 5 球，残差 +2.8（最严重模型失误）

## 落地的 1 条规则

| 规则 | 文件 | 行为 |
|---|---|---|
| **R21** main 票 had 腿 Poisson edge floor | `jczq_daily.py:MAIN_HAD_MIN_POISSON_EDGE=-0.10` + `_select_leg` 加 `poisson_idx` / `min_poisson_edge` 可选参数；main 三个 had slot 都启用 | main had 腿 Poisson edge < -10% → 拒选；与 R20 (stable_base) 同阈值 |

## R20 / R21 关系

- R20（5/11 落库）：仅 stable_base
- R21（5/12 复盘后落库）：扩展到 main
- 实现方式：把 R20 的 `_r20_passes` 候选筛逻辑提到 `_select_leg` 通用层（加 `poisson_idx` + `min_poisson_edge` 参数），main had slot 显式 opt-in

## 5/04-5/11 回测结果

8 天历史样本（5/04 至 5/11）：
- main had 腿总数：12
- R21 会过滤：11/12（91.7%）
- 过滤腿实际命中：3 HIT / 8 MISS = **27.3%**（低于三选一基线 33%）
- main 整票 0/8 天命中
- **无误杀**：R21 不会让任何成功 main 转败为胜，因为 main 8 天从未整票命中

## R22-R25 候选 dropped / pending

5/12 复盘提议但**本次未落库**：
- **R22** hi-vol 联赛 crs 0:0 hard reject（5/12 004 沙职 hi-vol crs 0:0 +17.1% miss）— **pending**，需 5/13-5/15 再积 2-3 天样本
- **R23** 同场跨票注金集中度 50% 上限（5/12 006 集中 78%）— pending，brief 已有 40% 软警示
- **R24** main 跨场同 pick 集中度（5/12 D 票 008/002 双 ttg 2球 都 miss）— **dropped**，单事件方差不足
- **R25** C 票连失冷却（5/11+5/12 累计 50 元 alpha 重押 0 中）— 软规则，brief 警示

## 单测（test_jczq_daily_iteration_rules.py 增 3 条）

- `test_r21_select_leg_filters_had_when_poisson_edge_below_floor` — 5/12 006 had 平 -10.64% 必拒
- `test_r21_select_leg_allows_had_when_poisson_edge_above_floor` — -8% sanity 必过
- `test_r21_main_construction_passes_poisson_edge_filter_to_select_leg` — wiring 测试（spy `_select_leg` 调用，验证 3 个 had slot 都传 R21 参数）

全套 622 测试 GREEN。

## 5/13 首日实战观察

R21 启用后，5/13 generator main 票从 4 腿缩到 3 腿（`008平 × 002ttg1 × 011平` @60.04x）— slot 4（had 高赔 3.0+）被砍掉。
