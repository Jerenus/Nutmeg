---
name: rsi-experiment-persistence-landed
description: "⭐RSI 实验对象已进内核(2026-09-19)：`nutmeg rsi status` 是 F1c/F2/F3/F4/F5 状态的唯一事实源；verdict 仅系统、deploy 仅人、原件全冻结；F1c 26125–26128 四期 gap 是永久事实；备料链/观察仪已自动接线"
metadata: 
  node_type: memory
  type: project
  originSessionId: 3e21955d-6336-4918-96f5-16c6b71b6420
  modified: 2026-09-18T17:46:18.887Z
---

**2026-09-18 设计、09-19 凌晨落地**（spec `docs/superpowers/specs/2026-09-18-rsi-experiment-persistence-design.md`，
计划三部 `docs/superpowers/plans/2026-09-18-rsi-experiment-persistence*.md`，12 任务 14 提交 `c0f4578..d905ac4`）。

**从此该查哪里：** `uv run nutmeg rsi status` — 每条实验的状态 / n_cum / CI / 距 falsifier / gaps / 下一期义务。
不要再翻 prereg 散文或记忆推断 F 系列进展。登记原件在 `experiments/registry/<exp_id>.json`（人手写，摄入一次后内核是权威）。

**Why:** F1c 两次断采（08-14 批处理停在 26124；09-18 19:20 才发现采集仪看不见 26129）——「该谁在何时做」只活在
prereg 散文里。五份 prereg 五种字段；RULEBOOK 的 probation 34 条无战绩挂载；08-23「RULEBOOK 从 rules.jsonl 渲染」
一直没有数据源。现在 Experiment/Duty/Observation/Grade/Verdict/Deployment 是内核 typed Action，状态是投影。

**How to apply（宪法落在权限表，不靠自律）：**
- `rsi verdict` 只许 `deterministic_system`；人调→REJECTED。只读 `mode=prospective` 的 grade、只读 CI 边界、n<n_min 拒绝并报差额。**重放/dream 结果永远进不了判决。**
- `rsi deploy` 只许 `judge_operator`，且要 layer=structural + tier=deploy_eligible + verdict=survived + rule_id。judgment 层实验永不 deploy。
- 改判据（claim/mechanism/falsifier/window/分档…全冻结）＝另立新 exp_id；`rsi amend` 只追加，碰冻结字段即拒。
- **gap 是事实不是罚分**：F1c 的 26125–26128（开球日 09-14..09-17）永久缺，前瞻窗过了不可回补；赛后补的产物会记录但**不算履行**。
- **结算钩子已接（09-19 `5109973`）**：非 dry-run 的 `decision-settle` 之后自动对 observing 实验 `rsi grade`，到期自动 `rsi verdict`（「尚未接入」「未到期」都是预期状态）。
- **候选树已成（`5c1e936`）**：`candidate` 事件带 `parent_version`，回放/导出显示 `SFC-C ← SFC-B`——专项层结构实验的地基。
- 备料链 `zucai-prep` 成功后自动 `rsi schedule` + `rsi due`；`zucai_f2_observe.py record` 与 `zucai_book_dispersion.py --issue` 落盘后自动 `rsi fulfill`。接线失败只打警告，永不让主任务失败。
- `rsi grade` 目前只接 F2 适配器（`nutmeg/decision/rsi_grading.py`，泄漏＝拒收并点名期号）；F3/F4/F5 的 harness 待各自观察产物成形再接。

**已知边界：** kickoff_bj 真格式是 `"2026-09-19 00:30"`（空格无秒），CLI 已归一化为 ISO；别的地方拿它做字符串比较前先归一。
两板（zucai/jczq）分层是硬规则：`population=both` 两层符号相反且 CI 不重叠→合并层 inconclusive。竞彩样本要进来，前提是「A 泳道全板深研桥」（独立 spec，未做）。

关联 [[zucai_discovery_loop]]、[[memory_ontology_sop_redesign]]、[[nutmeg_precommit_concurrency_trap]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐RSI 实验对象已进内核(2026-09-19)·`nutmeg rsi status` 是 F1c–F5 唯一事实源](rsi_experiment_persistence_landed.md) — verdict 仅系统/deploy 仅人/原件全冻结；F1c 26125–28 四期 gap 永久；备料链与观察仪已自动接线；grade 只接 F2
