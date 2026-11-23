---
name: union-sample-pool-2026-09-27
description: 2026-09-27 起每天的分析样本池 = 当天截止足彩期次（优先）∪ 竞彩板面；研究/Read/F9/本体全自动，R1 量覆盖率，预算仍 40 次/天
metadata:
  type: project
---

Jun 2026-09-27：「需要用当天所有传统足彩（优先）和竞彩足球比赛的并集作为分析样本池子进行样本积累，养料培育」。裁定：预算保持 40 次/天；Read 自动交本体、只交未开球场次。

已落地（14d5cd7 / 707e20c / 9b1a542，方案 docs/superpowers/plans/2026-09-27-union-sample-pool.md）：
- 去重：备料自动落 `{issue}-channel-map.auto.json`，人工表优先（26132/26133 曾因无人工表在 F9 里重复 7 场）。
- 研究：`research run` 队列 = 竞彩板 + 当天截止足彩里不在竞彩板的场次；排序 未试过→足彩独有→开球；足彩独有写 `zucai/{issue}-research-m{n}.json`。
- 足彩 Read：`zucai_auto_judgment` 把研究表态转录成 judgment-v1 → `{issue}-reads.json`（judge=ai-pool）；主循环 judgment-v1 永远优先；开球后不改。
- 本体：`research refresh --day` 重建两渠道 Read 并自动 decision-read（开球后不交、内容没变不交，状态 `kernel-submitted.json`）；对到竞彩的足彩场不另建序列。
- 接线：足彩备料 → 自动 `decision-am --issue`（产 store-ids）→ after_am → refresh；研究有新产出/17:15 刷新也 refresh。R1（population=both）已 `rsi register --by Jun`，R0 冻结不动。

**Why:** 足彩独有场次（26133 七场周日国家队）从不被自动研究；没人跑 B 泳道的期次整期不进 F9；本体只有手工场次。
**How to apply:** 足彩只在截止日备料，所以足彩样本在截止日上午 11:00 后才开始研究；若某期没进池先查 `{issue}-store-ids.json` 是否生成。F9/R1 覆盖看 `rsi status`。关联 [[strength-v2-overhaul]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐并集样本池(2026-09-27 Jun 定)·足彩优先∪竞彩全自动研究/Read/F9/本体](union_sample_pool_2026_09_27.md) — R1 量覆盖；预算 40/天；Read 自动交本体只交未开球；主循环 judgment 永远优先
