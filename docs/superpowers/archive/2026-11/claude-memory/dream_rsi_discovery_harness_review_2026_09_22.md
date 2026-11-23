---
name: dream_rsi_discovery_harness_review_2026_09_22
description: "2026-09-22 Fable 全量复核 Dream-RSI Discovery Harness D0-D7 并落地 5 项后续；试点改称\"成本裁剪\"；第一个真实世界卡在 operator_v2 行权门"
metadata: 
  node_type: memory
  type: project
  originSessionId: 43603145-7375-4176-9798-58c243c4a2d3
  modified: 2026-09-28T23:49:41.015Z
---

**Dream-RSI Meta-Exploration v1 / Discovery Harness**（spec `docs/superpowers/specs/2026-09-21-dream-rsi-meta-exploration-v1-design.md`）在 2026-09-21 一夜由 D0 做到 D7。2026-09-22 Fable 复核结论与后续动作记录在 `docs/superpowers/evidence/2026-09-22-meta-exploration-d4-d7-review.md`，Jun 在聊天里接受复核并指示 1-5 项直接做（提交 `d7424a1`）。

复核要点：
- 工程完成度高：FR-001..022 全有真断言测试；只有 SC-001/004/场景 A 停在 fixture（要真实前瞻世界）。
- **试点结构退化**：树深度恒 1，incumbent 穷举所有 shard，前缀回放下挑战者 quality 只能≤incumbent，只能在 cost/parallel_efficiency 赢；D5 四旋钮两个死；`max_concurrency=4` 让 >4 模板的世界连 incumbent 都回放不了（板面最多 8 个 pass-N-1 模板）。已如实改写为"跑通流程 + 成本裁剪"：`docs/superpowers/specs/2026-09-22-dream-rsi-pilot-cost-pruning-restatement.md`。
- 生产 `.nutmeg-data/ontology/ontology.db` 被每小时 `com.nutmeg.rsi.sweep` 自动迁到 v44，23 张 discovery 表 0 行；operator_v2 表（envelope/judgment/prescription/candidate_set/templates/generation_requests）在生产也全 0 行。

已落地（d7424a1）：`nutmeg discovery register-baseline --data-dir <shadow> --by <人>`（人类 Action 注册 D0 incumbent）；`reject_production_store` 禁止 shadow 目标落在仓内 `.nutmeg-data`；readiness 两套实现合一（world_pool 委托 readiness，reason 名统一为 sealed_worlds/replay_integrity 等）；隔离模式超时/崩溃（count=None）也能重试一次；D7 迭代契约 `structural-iteration-v1` 由 Jun 批准，approval 记在 artifact 内并绑定 proposed hash `bda3be2d…8f23b`，数字未改，改数字必须重批。

**第一个真实世界的硬阻塞（Jun 决定）**：生产候选流水只在 `NUTMEG_OPERATOR_SURFACE_MODE=active` 下存在，要过四行权门 + 干净工作树 + commit 锁定 + 签名密钥，并会同时启动票务确认/结算 worker 与 Telegram；官方售卖 slate manifest 仓里没有生产者（只有导入器）；之后还要 Jun 亲手做 freeze/envelope/judgment×N/prescription/request 六个 judge_operator 动作。替代路径：`NUTMEG_OPERATOR_RUNTIME_SCOPE=isolated_candidate` + 非生产 data-dir，真实输入但不在生产库。

**2026-09-28 更新**：首个真实世界已录（`discovery-world-3b91e3ce6edf4eb1b9fb53e9`，影子库 `~/nutmeg-shadow`，基线登记人 op:jun），四分片全 120s 超时→封存为 failed。根因＝`candidates.enumerate_candidates` 物化先 `combinations(全部原子票, ≤20)` 再按模板组数过滤（207 张原子票永远跑不完），计数门按限制算所以没拦。Jun 批准夜间录制设计 `docs/superpowers/specs/2026-09-28-dream-nightly-recording-design.md`（ea0c4c9）：P0 修物化→P1 开球过滤+票面引用→P2 常设批准至 10-31→P3 20:30 `day run --job dream`→P4 次日对照（实际/决策规则最优/世界各档/空仓）。2026-09-29 实施完（分支 feat/dream-nightly，12 任务）：修物化后四分片又全被评估器 v1「每档>20 整片 over_cap」判死 → Jun 批**评估器 v2**（只记 band_candidate_counts，三质量字段数值不变，契约重冻结）；真实 09-28 板重放四分片 0.01–0.25s 全 complete。常设批准文件 `experiments/discovery/approvals/standing-dream-nightly-2026-10.json`（窗口 20:00–23:59、每日 1 世界）；报告在 `~/nutmeg-shadow/reports/<日>.json`，次日 `discovery compare` 记 `analytics/dream-compare/`。⚠️worktree 里 tests/decision 有 3 个用例读生产 `.nutmeg-data`（rsi_population×2、balance_ledger 26129）必挂——与改动无关，在 main 补跑。

**Why:** evidence 文档自述诚实但矩阵易被高估；真正的缺口在试点任务选择与生产数据底座，不在 harness 代码。
**How to apply:** 下一步先让 Jun 二选一（开 active 过行权门 / 接受 isolated_candidate 作首个真实源），再决定 max_concurrency 契约修订（4→8 或分轮批次）；不要再往 D8 堆代码。相关：[[intelligence_os_m1_m6_merged]] [[rsi_experiment_persistence_landed]] [[operator_workbench_rebuild_merged]]
