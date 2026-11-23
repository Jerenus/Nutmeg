---
name: frontier-survey-retrofit-2026-11-16
description: 11-16 前沿调研后的全部改造（23 个提交）——去水标定、核验接进逐场判断、预筛跑器、RSI 出口分道与序贯三看、税后 V1、边线场规则；剩余事项与关键读数
metadata:
  node_type: memory
  type: project
  originSessionId: a2c22e56-ab8c-4fb9-b2d5-b460128269b2
  modified: 2026-11-16T15:42:44.182Z
---

2026-11-16 Jun 要求做足球预测前沿调研并据此改造，后来授权「对项目进行任何推进」。报告 `reports/足球预测前沿与 Nutmeg 借鉴.md`（末节「落地回看」），证据 `docs/superpowers/evidence/2026-11-16-frontier-retrofit.md`（一至八·12 节），计划（只留未完成）`docs/superpowers/plans/2026-11-16-frontier-survey-retrofit.md`。提交 9f3ae392 … 共 23 个。

**关键读数（都是一次性预筛，未登记）**
- 比例去水低估热门：外部 3 万场定指数 1.09 [1.06,1.12]；平局要留比例值。F10 量到的主要是这个形状。belief 没切换（放宽一方举证）。
- 任九人群偏选热门场：奖金对热七场斜率 1.12、冷七场 0.74；但「让出热门场」的期望被实现值否定（选场不是杠杆）。
- 「人群多买平局」在胜负彩对照里只剩一半以下；CR-cand-1 不签。
- 族级审计九个实验只有 F10 过线。
- **任九 V1 从不否决**（1,264 次预审 0.82–0.86），实现值只有它的三到四成；胜负彩 V1 只建模一等奖、漏了二等奖（约销量 19%），可能偏严。
- 独立核验三期 125 条：相反 14、实质性约 7；无一落在许可单上，多在锚方中轴事实上。

**落地的机制**
- 核验：截止日备料后自动 `research fact-check`，只核可单选档 A/B/b（约 $1.3/期估值）；`research fact-flags` 锚方名单伤停有反证 → 条件④ ✗、只降不升；分析员铁律「名单类事实追到最新」。
- 预筛跑器 `nutmeg rsi prescreen run|ledger|fetch`：外部数据 `.nutmeg-data/external/football-data/`（AvgC，不用 PSC）；同概率档对照（纯价格档因子恒为 0）；开发段 z≥2 才揭留出段；试验账 `experiments/prescreen/trials.jsonl`。新因子先走它，别再手写预筛脚本。
- RSI：出口分道（展示道研究类因子免外部证据、列标签给监测读数、结账后继续 grade；能回溯的因子 `rsi register --from-trial`）；序贯三看（3.471/2.454，z≤−1 提前止损，`falsifier.looks`）；无 date_to 的 182 天到期；11-17 起决策道判断类登记要第二证据（`final_z` 或试验账）。F17 会在下一次 10:45 loop 第一看提前止损。
- 审票：任九 V1 税后 ×0.96 + 「只能当上界读」；胜负彩不扣税。
- 规则：RULEBOOK 规则 a 补条「边线场（线上方 <2pp）按低一档」「售日只重研有新事实的场」。
- 其它：`crowd pool`（滚存期望行）、`judgment tier-edges`（边线场）、研究记录的检索次数 / 原句在页 / 荐彩页读数。

**How to apply:**
- 提案签字只能 Jun 本人记（`inbox answer`）；会话代记被权限拦下，别再试。已按授权实现的：P-f01e77cd、P-6736c958、P-2b35951f、P-14732093；定案不做：P-d5074390、P-224a5da2。
- 奖金模型重拟合 11-17 已做（c8c55dc7，evidence/2026-11-17-prize-model-refit.md）：三候选未过时间留出，prize-model.json 不换；胜负彩含二等奖实现只有 V1 的 1/6–1/3＝偏松不偏严，不补二等奖；奖金由「最热几场是否开热门面」决定（事后方向，未登记）；同形实现回报并列待签 P-c17c262e。
- 调用费用：走订阅 OAuth token，`cost_usd` 是按 API 标价的估值，消耗订阅额度。
- 读分析包时：比例口径有 2–4pp 误差带；核验员也会错（拿上次交手的赛果当反证），先看原句。

相关：[[defense-width-2026-11-07]] [[zucai-crowd-notebook-2026-10-07]] [[f10-survived-no-deploy-2026-11-04]] [[rsi-design-audit-2026-10-19]] [[feedback-rsi-continuity-fast-promotion]]
