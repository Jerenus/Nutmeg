---
name: JCZQ 5/15 R26-R27 落库
description: 5/14 复盘（人审 -72 元全输，0:0 单核 + hafu 平/平 + hhad 强让胜三连失）后落地 R26 crs 全面退出 poisson_solo + R27 hafu 全面下架（含 extreme）
type: project
originSessionId: 9a101edc-48c7-43cf-8aaf-ee313679ebd5
---
5/14 实下票面 72 元、返奖 0、全输 -72 元。3 大失分模式：

1. **C 票 周四004 crs 0:0 @15.0**（adjusted edge +36.1%，λ=2.4） 实际 1:1 — 即使 R23 (+25% 0:0 floor) 和 F1/F2/F3/R25 全部 stack 后 alpha 仍突破阈值。
2. **A 票 周四002 hhad 让胜 @1.78** — 沙职 hi-vol 强客队 1:3 打穿主胜让球。
3. **E 票 周四003 hafu 平/平 @13.0** — 实际 2:0；hafu 在 extreme 内 0/8 命中。

## 历史回测（5/01-5/14, 291 个 graded legs）

- **crs 池 1/30 leg-hit (3.3%)** — 0:0 1/17, 1:0 0/6, 0:1 0/2, 0:2 0/4。所有 27 张含-crs 的票 0/27 整票命中。
- **hafu 池 0/18 leg-hit** — extreme 内 0/8, 非 extreme 0/10。所有 18 张含-hafu 的票 0/18 整票命中。
- **clean tickets (无 crs/hafu) 5/53 整票命中 (9.4%)**。
- hhad 让胜 32.1% leg-hit（不算坏，单次 5/14 002 失手不构成立法证据）。

## 落库规则

**R26 — crs 全面退出 poisson_solo**
- 触发：所有 `pool == "crs"` 的 PoissonEdgeEntry
- 行为：`_build_poisson_solo_plan` 在 eligibility 阶段过滤掉；crs alpha 仅可由 inspiration/extreme 通过 `select_top_legs` 选用（R22/R23 仍生效）
- 代码：`RULE_R26_DROP_CRS_FROM_POISSON_SOLO = True` (nutmeg/services/jczq_daily.py)
- Why: crs 30 leg 1 命中（3.3%）vs 市场 implied 7-17%，Poisson 在 score-grid 单点上系统性 over-fit；继续 alpha 立法是 base-rate fallacy
- How to apply: 单核灵感票只看 ttg/had/hhad alpha；如果当日只有 crs alpha，poisson_solo 静默不出（设计上允许）

**R27 — hafu 全面下架（升级 Rule H）**
- 触发：所有 `pool == "hafu"` 腿
- 行为：`_apply_rule_h_hafu_block` 移除 `extreme` 短路；extreme drop 不替换（其他票仍用 ttg/hhad 替换）；`_search_plan` 把 `allow_hafu = False` 硬编码
- 代码：`RULE_R27_HAFU_FULLY_BLOCKED = True` (nutmeg/services/jczq_daily.py)
- Why: hafu 0/18 leg-hit，0/18 含-hafu 票整票命中；Rule H 的"extreme 内仍可娱乐"carve-out 是 dead weight
- How to apply: 任何票位都不会再看到 hafu 腿；extreme 改用 ttg/crs 高赔表达

## 回测验证

| 日期 | R26+R27 整票命中 | 备注 |
|---|---|---|
| 5/07 | 1 | false_signal 6.83x |
| 5/09 | 1 | extreme 12.00x |
| 5/10 | 1 | stable_base 4.84x |
| 5/12 | 1 | stable_base 3.98x |
| 5/13 | 2 | stable_base 4.77x + false_signal 4.73x |
| 5/14 | 1 | **extreme 52.56x**（003 crs 2:0 × 005 crs 2:0 双中，原 hafu 平/平 砍掉换 high-score crs） |

10 天 7/63 整票命中 = **11.1%**（vs 老版 5/53 = 9.4% 改善 +1.7pp）。

## 测试覆盖

新增 4 个 R26/R27 回归测试（tests/test_jczq_daily_iteration_rules.py）：
- `test_r26_crs_blocked_from_poisson_solo_even_with_strong_edge` — +36% adjusted edge 仍被拒
- `test_r26_ttg_alpha_replaces_crs_in_same_match` — same-match crs+ttg → ttg 胜出
- `test_r27_hafu_stripped_from_extreme_without_replacement` — extreme drop hafu 不替换
- `test_r27_hafu_not_introduced_into_extreme_at_search_stage` — `_search_plan` 不再选 hafu

更新 3 个已有测试（test_rule_a_v2_never_combines_same_match_legs_in_solo_ticket / test_rule_a_v2_cross_match_support_extends_to_two_legs / test_r22_low_vol_league_crs_low_allowed_in_poisson_solo / test_r23_allows_crs_zero_zero_above_25pct_edge_and_other_picks_at_15pct）以反映 R26 下 crs 不再进 poisson_solo。

测试总数 193 → **197 PASS**。

## 未落库的候选

5/14 final-plan-review.md 提了 6 个候选，其中只有 0:0 阀和 hafu tiny-only 数据足够。其他几条留待后续观察：

- 语义核对门禁（home/away 与 pick 一致）— 需先在 brief 渲染层加 sanity-check，再考虑规则化
- 强让步 -2 让胜 quality gate — hhad 让胜整体 32% 命中率不算结构性坏，5/14 单次失手不立法
- hhad +1 underdog gate（hi-vol 强客队）— 样本不足
- Adjusted-edge authority — F1/F2/F3/R25 已经 stack；规则上已经实现，缺的是 SOP 层提醒

下一轮（≥30 天累积复盘后）重审，如果 crs/hafu 命中率回升（>15%）可考虑放宽 R26/R27。
