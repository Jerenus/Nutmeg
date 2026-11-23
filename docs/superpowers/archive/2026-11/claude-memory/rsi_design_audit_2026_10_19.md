---
name: rsi_design_audit_2026_10_19
description: RSI 深度审计→判决协议 v2 已落地(2026-10-19 Jun 裁「冻结原文为准/rubric r2 可以/组合重整可以/出口照登记作正样本」)·F14/F11 v2 证伪(C19 永久退休)·F14b/K2 登记·六项退役·rubric r2 只剩 F_suspension 拨动·收件箱/rsi columns·5 个提交 b72beecf..cdf9d787
metadata:
  node_type: memory
  type: project
  originSessionId: 611c332b-9837-4b70-aa37-859aec29e812
  modified: 2026-10-19T15:49:36.753Z
---

2026-10-19 Jun 问「RSI 设计还有什么值得优化」→ 三路审计 → Jun 裁四条 → 同日全部落地（main `b72beecf` `741f2f8e` `2b4797b5` `3025fa87` `cdf9d787`；证据 `docs/superpowers/evidence/2026-10-19-rsi-protocol-v2.md`，计划 `plans/2026-10-19-rsi-protocol-v2.md`）。

**协议 v2（代码）**：`Falsifier.evaluate` 按登记 bound 判（此前不读 bound）；`record_verdict` 在**首次 n≥n_min 的结算 grade 上只判一次**，已结账拒绝（loop 记 concluded）；`date_to` 截止未够数→inconclusive+expired；CR2 按原文 60 期第二次结账（`SECOND_LOOK_N`）。CI 排序后自助（行序无关），新登记按日聚类；依赖判断的适配器只收 `provably_prospective`（`proven_only`，training_pool 读历史时关）。`rsi_loop` 有 GRADED/MONITORS(F9)/UNGRADED(R0 R1 F19)/CLOSED 四份清单 + 落位守卫测试。

**内核（备份 archive/ontology-before-rsi-v2-20261019.db）**：F14 falsified（10-12 n=77 [−3.61,+14.05]）、F11 falsified（10-17 n=80 [−35.1,+0.07] → C19 永久退休）、F9 inconclusive（转有害监测）、K1 survived（合并 κ）；退役 F5/F16（`--keep-duties`，price-band 与损耗台账另有读者）、F8/F13/F15/G1；登记 F14b（表态≠市场 top-k 的场逐场配对，窗 10-20→12-31 n120）、K2（逐项 κ 加权，窗 →11-30 n1500）；F9 剔除 9 个 prior==belief 的价格漂移样本。R0/R1 义务驱动每日深研——**绝不能 retire**。

**rubric r2**：10 项 `cap_until="r2"`（9 项 propose_zero + F_rotation 反号），拨动只剩 F_suspension；问题表不变、r1/r2 一起结账、T13 用 `EFFECT_ITEMS` 照测；`derived_from` 记聚合版本（改判 `rubric:r2+override`）。

**出口与收件箱**：登记可写 `exits`（封闭动作，非冻结字段），没写＝观察型照样登记（Jun 裁 4「作为正样本」——我的解读，未再确认）。展示类出口自动生效进「自动生效/只记账」；rule:/retire_rule:/rubric_cap: 进 `analytics/rsi-loop/inbox.json`（固定 id、积压天数），决策页读它。`nutmeg rsi columns` → 分析包 §0「列实证」行。

**Why:** F14 survived 是可选停止+热门低估（表态−top-k 配对 +1.77 CI 含 0），引用它当判断力证据是错的；判决→动作出口原本全断。
**How to apply:** 看实验先 `rsi status`（带「v2 结账」与「不结账」标注）；别手动重判（会被拒）；新实验写 exits+date_to；验证时 `rsi grade` 会写**仓内** `experiments/rsi-samples.json`（路径不随 data-dir），沙盒里要 `--samples` 指沙盒。语料 `corpus-v2.json` 已不进 git。留待：K2 结账后的 rubric r3 重写清单、rubric_read 步空转。

**10-20 补（`116e3f86`）**：F19 判据对象化接入结账（`f19_class`；判据①无数据字段只用②+未价三条；首读 15/50 −8.3 CI[−27.7,+13.1]）；语料 `dedupe` 既有缺陷——足彩场深研走板面通路时研究在竞彩孪生里，去重丢竞彩行＝研究标签丢失（10-10 起 65 场），已并入（F14/F11 已结账不重判，evidence §8）。gym verify −448 ＝26140 从未 retro encode 进记分牌，已补，差 +0（止损余量更正为 ¥1,003）。关联 [[rsi-experiment-persistence-landed]] [[sample-ledger-and-followups-2026-10-05]] [[human-game-decisions-2026-10-06]] [[kappa_vs_outcome_2026_10_18]] [[rubric_judgment_contract_2026_10_02]]

**10-20 首次新代码生产闭环**：0 失败、F19 结账 15/50、收件箱建成。补回孪生研究标签后 rubric_F_suspension 严格 n 136→191、observed +9.5（p 0.04）→ +0.6（p 0.90）＝propose_zero，收件箱 RSI-f94e4c「上限 4→0」**Jun 10-20 裁「批」→ rubric r3 已落地（`f3c77d20`）：起无拨动项，belief＝市场**；聚合机制测试固定按 r2 上限（monkeypatch partial version="r2"）。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐⭐RSI 判决协议 v2 已落地(2026-10-19 Jun 裁)·按登记 bound 判+单次结账+到期·F14/F11 v2 证伪(C19 永久退休)·F14b/K2 登记·F5 F8 F13 F15 F16 G1 退役·R0/R1 义务驱动深研绝不 retire·rubric r2 只剩 F_suspension 拨动·exits/收件箱/rsi columns·**10-20 F19 接入结账+语料去重丢板面研究标签(65 场)已修+rubric r3(F_suspension 退役·起无拨动项·belief＝市场)**](rsi_design_audit_2026_10_19.md) — 引用 F14 survived 当证据是错的；沙盒里 rsi grade 会写仓内样本账
