---
name: rubric-tilt-vs-narrative-reversal-2026-10-12
description: 26139 场 12 瓦萨-赫火花首例：研究叙事/锚/表态全在客（face 0），rubric 事实项却只成立「客队长期伤缺（研究自注已在价内）」→ 派生拨动反向（主+2 平+3 客−5），belief 最大面被处方排掉；是契约按设计运行，不是 bug；读包时要查「拨动方向 vs 表态方向」
metadata:
  node_type: memory
  type: project
  originSessionId: 212c0d4f-69b5-43a3-992a-7b1684756970
  modified: 2026-10-11T21:34:19.770Z
---

**事实（2026-10-12 05:23）**：26139 场 12 研究 `stance.face=0, cover=1, anchor_side=away, market_read=overpriced_fav(主)`，叙事全押 Gnistan（榜 4 vs 6、8 轮不败、VPS 三连败零进球）。rubric 事实项只有 `F_absence_away=yes p0.9`（Marcelo/Bashkirov/Bjurstrøm 长期缺，note 写「已在价内」）和 `O_other_event=home p0.6` 成立，`M_facts_priced` 却答 no 0.4、`priced_halved=false` → tilt 主+2 平+3 客−5，belief 41/30/28，处方 10 排掉了 belief 最大面主 41。

**为什么**：rubric r1 契约＝tilt 只由事实项派生、叙事不拨动（见 [[rubric_judgment_contract_2026_10_02]]）。研究员自注「已价内」却没在 M_facts_priced 答 yes，价内打折没触发。同一份研究给出两个相反方向＝该场无锚。

**How to apply**：读分析包时对每场比一眼「研究表态面」与「拨动方向」；反向的场按硬币处理（任九丢、胆不成立），在 §0 单列并写明是契约行为。若反复出现，候选修法是 intake 门加一条「tilt 把表态面压到最低且 M_facts_priced 与 note 矛盾 → WARN」，但先攒 n，别为一例改代码（[[feedback_coding_disciplines_karpathy]]）。关联 [[dead_face_zeroing_conflict_2026_10_12]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⚠️研究拨动与表态反向首例(2026-10-12 26139 场12)·rubric 事实项只成立「已价内」缺员→tilt 砍掉表态面·契约行为非 bug·读包比「表态面 vs 拨动方向」](rubric_tilt_vs_narrative_reversal_2026_10_12.md) — 反向场按硬币：任九丢、不成胆；攒 n 再考虑 intake WARN
