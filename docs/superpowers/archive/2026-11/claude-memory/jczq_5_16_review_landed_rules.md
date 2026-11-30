---
name: jczq-5-16-r28
description: 5/15 复盘（人审 -9.86 元，A 让球底仓连续 3 天救场）+ poisson_solo 11 天回测后退役整张 C 单核票
metadata: 
  node_type: memory
  type: project
  originSessionId: ba6d944f-5778-4019-88d6-49745c9eb97a
---

5/15 实下 68 元 / 留仓 32 元，返奖 58.14 元，**实下口径净 -9.86 元**。A 稳健底仓
（001 hhad 让负@1.53 × 005 hhad 让胜@1.52 = 2.33x）整票命中兜底；B/C/E/F 全灭。
A 的 hhad 让球底仓**连续第 3 天救场**（5/13/5/14/5/15）。被标 ⭐"最看好"的
C 单核（001 ttg 1球 @5.75，号称史上最高 alpha +43.1%）实际 3 球完全失手。

## 回测：poisson_solo 结构性 -EV（5/01-5/15，303 graded legs）

- **整票命中 1/11 天**（仅 5/05），**腿命中 2/16 = 12.5%**
- 实下 realized：11 天各押 1 份 → 押 11 回 5.75 = **-47.7%**
- 16 条腿构成：全部是 `ttg 1球`(8) 或 `crs 0:0`(8)
- `ttg 1球` 总体 4/24 (16.7%)；带模型 alpha 时 2/13 (15.4%) ≈ 市场抽水后隐含概率
- `crs` 总体 4/47 (8.5%)（R26 已据此踢出 poisson_solo）

**根因**：poisson_solo = "取模型 edge 最高的单腿成票"。但"最高 edge"在 Poisson
比分网格上**必然是概率质量最集中的最窄低进球桶**（ttg 1球 / crs 0:0）——对自家
模型校准最差输出的逆向选择。R17/R18/R22/R23/R24/R26 六轮补丁治标无效。

## 落库规则

**R28 — poisson_solo 整票退役**
- 触发：generator 装配阶段，`plan.kind == "poisson_solo"`
- 行为：`_build_poisson_solo_plan` 仍调用（保持 cooling-off + Poisson edge index
  预热、保留单元测试覆盖），但结果从 `plans` 输出列表排除；generator 不再产出 C 票
- 代码：`RULE_R28_RETIRE_POISSON_SOLO = True`（`nutmeg/services/jczq_daily.py`，
  装配处 list comprehension 过滤）
- Why：5/01-5/15 整票 1/11 天、腿命中 12.5%、realized -47.7%；"最高 edge 单腿"
  逆向选择模型最窄低进球桶；六轮补丁无效。等同 R27（hafu 退役）/ R26（crs 退出 solo）
- How to apply：每日票面 5-6 张 → **4-5 张（A/B/D/E）**；注金 100 元预算
  **35/35/20/10**；模型 alpha 仍通过 inspiration/main 的腿表达，不再单独成票。
  SOP（[[jczq_daily_decision_sop]]）+ AGENTS.md + brief 指令模板已同步。
- 复活条件：≥30 天累积复盘后重审，ttg 低进球/crs 命中率结构性回升可翻 flag。

## 测试

- 新增 2 个 R28 测试（tests/test_jczq_daily_iteration_rules.py）：
  `test_r28_poisson_solo_retired_never_appears_in_report`（strong-edge fixture
  仍不产出 poisson_solo）+ `test_r28_retirement_flag_is_enabled`
- 删除 `test_rule_a_poisson_solo_fires_when_strong_edge_present`（断言已退役行为，
  被 R28 测试取代）
- jczq 全套 198 PASS

## 未落库的候选（数据不足，留观察）

- **F3 强化**（F3 触发时直接抑制低进球 alpha，而非仅 ×0.9）：仅 5/14+5/15 两天
  样本；R28 移除 C 票后 F3 日最大暴露口已收，先观察。
- **强胆 had ≤1.50 进 B 主方案**：5/15 B 押 003 had 胜@1.48 强胆打平——但 Rule B
  对 generator 已禁，这是人工 debate 越权，属 SOP 纪律问题非 generator 缺口。
- **false_signal 的 ttg 腿** 历史 0/11：疑似结构性差，但样本未直接命中本日失败，
  留待单独回测。

详见 `.nutmeg-data/jczq/daily/2026-05-15/debate/final-plan-review.md`。
关联 [[jczq_5_15_review_landed_rules]]（R26/R27）、[[jczq_generator_flaws]]。
