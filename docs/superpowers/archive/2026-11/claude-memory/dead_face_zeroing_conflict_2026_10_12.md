---
name: dead-face-zeroing-conflict-2026-10-12
description: 26139 场 10 首次触发「研究三证 3/3 判死面 → belief 清零」（2026-10-08 B2 口径，竞彩/足彩两侧）；与宪法 §2（死亡三证非出票前提、拨动 ≤15pp）冲突；当期用主循环 judgment-v1 绕过，代码口径待 Jun 裁
metadata:
  node_type: memory
  type: project
  originSessionId: 212c0d4f-69b5-43a3-992a-7b1684756970
  modified: 2026-10-11T17:43:15.471Z
---

**事实（2026-10-12 01:30–02:10）**：26139 场 10 马尔默-卡尔马，研究 `death_three_proofs.away` 3/3 dead（卡尔马 6 轮 0 球、卖光射手）。`zucai_auto_judgment._from_research` 把死面传给 `research_belief(alive=…)`，belief 由 52.8/24.8/22.4 变成 66/34/0——22pp 无上限位移，任九 10·31 成了 100% 腿，初稿 P 虚高。竞彩侧 `jczq_reads.py:170` 同一口径（周一003 终判 66.2/33.8/0.0）。这是 10-08 B2「与竞彩同一口径」补的，当时注明生产里从未有研究判过死面；今天是第一次。

**冲突**：宪法 §2「死亡三证 3/3 不再是出票前提；活面集只作事实层记录」+ 单面封顶 10pp/官宣 15pp；RULEBOOK 退休「死亡三证作排面前提」。研究自身 `S_dead_face` 只 p=0.75、表态 3 双+保 1。`research override --market` 救不了：`effective_research` 不碰 death_three_proofs。

**当期处置**：写 `26139-judgment-v1.json` 只含场 10（auto_judgment 永远优先 manual），belief 取 rubric 派生 tilt 53/27/20，处方 31 不变，note 写明；`research refresh` 后 legs-base/初稿重建。竞彩侧 周一003 未改。

**How to apply**：下次研究判死面时先看 belief 有没有被清零；代码口径（两侧都不清零、死面只留 face_status；还是保留清零）等 Jun 裁，裁了改 `research_belief` 的 `alive` 两处调用 + `tests/decision/test_zucai_auto_judgment.py::test_research_dead_face_is_zeroed_in_the_zucai_belief_like_jczq` + `tests/decision/test_stance.py` alive 三例。关联 [[strength_v2_overhaul]]、[[aoci_evaluation_2026_10_08]]、[[zucai_26139_packet_2026_10_12]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⚠️判死面清零口径冲突(2026-10-12 26139 场10 首次触发)·三证3/3→belief 归零 22pp 违宪法封顶·当期 judgment-v1 绕过·代码两侧口径待 Jun 裁](dead_face_zeroing_conflict_2026_10_12.md) — `research override --market` 救不了；改口径要动 research_belief 的 alive 两处调用 + 两个测试

**2026-11-13 已裁并已改（commit 283efeeb）**：选「两侧都不清零，死面只留 face_status」。`research_belief` 已无 `alive` 参数，判死面不再进 belief 算术；上文「待 Jun 裁」不再成立。Jun 当晚委托我处理决策，账上记为受托签（P-70233890）。
