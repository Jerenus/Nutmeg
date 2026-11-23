---
name: sample-ledger-and-followups-2026-10-05
description: 2026-10-05 夜 follow-ups 4/5/6/9/10/2 落地：前瞻样本账（只增不减）、语料去重三处修、样本养料盘点（n_min 多数会跨线）、读者 B 研究落盘即读、账房规则 v3 三行、preview-set、P2 门三处管道 bug、退役义务、R1 双身份
metadata:
  node_type: memory
  type: project
  originSessionId: 0437ed04-3171-4f4a-84e1-5dc7d2bbf017
  modified: 2026-10-05T15:17:36.637Z
---

2026-10-05 夜按 `plans/2026-10-05-research-followups.md` 逐条做完的（main `7332e85`）：

- **样本账** `nutmeg/decision/rsi_samples.py` + `experiments/rsi-samples.json`（loop 自动提交）：一场比赛首次被适配器选中即整行冻结；换泳道/换值/消失只记事件，同键赛果更正照改；剔除只能人 `rsi samples --retract --reason --by`。创世只收用内核 `inputs_hash` **逐位复原**的 7 个快照（`experiments/rsi_samples_genesis.py`）。F5 37→41、F9 39→45（仍≈市场）。证据 `evidence/2026-10-05-sample-ledger.md`。
- **丢样本三机制**：足彩期结算后竞彩行被足彩孪生行替换（主因）；模糊去重不看赛果（误杀 83 场竞彩、48 条内核行）；跨日重复（F5 多数 1 场）。语料 1,665→1,789。
- **样本养料** `experiments/training_pool.py` / `evidence/2026-10-05-training-pool.md`：历史只做训练（效应量/方差/排期），不进判决。**按登记 n_min，多数实验最可能「跨线」**（F14 46%、F10 65%、F15 81%，证伪≈0）；F13 口径一月选 1 行永远到不了 n_min（放宽版 25 行 +20.6pp，待 Jun 决定另立 F13b）。注意 `Falsifier.evaluate` 三结局（上界<门槛证伪/下界≥门槛成立/否则跨线），`bound` 字段不参与。
- **读者 B**：研究落盘（research `_refresh`）即对未开球无侧车的研究补读（`rubric read --pending`）；kickoff 从研究→legs→issue.json 取（旧实现侧车 prospective 恒 False）。K1 本身没被饿死（登记不要求开球前、适配器不看标记），0 只因窗口内无结算场。
- **P2 门 26135 八条分歧全是管道**：channel-map 键是竞彩侧 id（投影跳过集对不上足彩侧）、四位小数价和 0.9999 被内核 1e-6 拒、decision-read 部分拒收退出 0 被记成已交；P2 落盘还曾把映射场写成两条。零分歧计数从 10-06 重启。
- 其它：账房月报加「实际/规则 v3/空仓」三行（9 月 −1,508 / −18 / 0）；`betslip preview-set --plan` 整组预审；退役义务不排不跑（F4 `nutmeg plan` 每小时退出 1 是我瘦身造成的回退）；R1 同场双身份（channel-map 18:30 才落地）；`grade-rx` 认 n/a(…)，26124 补结 21 条，余 39 条待判（清单 `.nutmeg-data/analytics/predictions/backlog-2026-10-05.md`）。

**2026-10-06 凌晨续做（main `3fee43d`）**：第 13 条结完——39 条主循环按官方赛果判定后 `grade-rx` 入内核，预测账 203/203（命中 116/未中 79/作废 8），rx 写了 outcome、scoreboard `rx_ledger` 补 26115/26119/26124/26126/26131。口径：主张整体成立才 hit，落在主张与证伪线之间记 miss 并写明（26124 P16）。预测账里 98 条单场面集承诺转录进 `experiments/prediction_stances.py`→`prediction-stances.json`（97 条内核时间戳早于开球=proven），`training_pool.py` 给 F14 加两档：**预测账 −1.4pp [−9.3,+6.4] ≈ 市场，与研究表态 +10.1 冲突**；若真效应≈−1.4，F14 到 n=112 仍 93% 跨线 → 第 8 条草案最可能走证伪分支（已写进清单）。同场 21 场研究 +3.6 vs 主循环 −5.4。证据 §5/§6（§6＝完整流程每一环的样本表）。4/5/6 生产已核：读者 B 10-05 侧车 7+14 全前瞻、账房三行在、重建语料 F5 41/F9 45（仓里语料要等 10:45 闭环重建）。已约 send_later：10-06 12:50（#3/#6/K1/#2）、10-07 16:05（26135 结算+刹车结账+#2）。

**Why:** Jun 要求「历史样本能否作训练样本、整理样本养料」并逐条完成 follow-ups。
**How to apply:** 看前瞻实验读数先看 `nutmeg rsi samples`（成员与漂移事件）；判 F10/F15/F14 时记得「跨线」是最可能结局；item 8 的 F14 动作规则草案等 Jun `rsi amend --by Jun`。相关 [[overdesign-audit-2026-10-03]] [[rubric-judgment-contract-2026-10-02]]


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐样本账+样本养料+P2 门管道修(2026-10-05/06)](sample_ledger_and_followups_2026_10_05.md) — 前瞻样本首次入选即冻结(`rsi samples`)；语料去重三处修；按 n_min 多数实验最可能「跨线」；读者 B 研究落盘即读；预测账 203/203 已结、97 条 proven 单场承诺作 F14 训练行 −1.4pp≈市场(与研究表态 +10.1 冲突)
