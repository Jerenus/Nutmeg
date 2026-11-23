---
name: sporttery-sale-open-not-waf
description: "decision-am \"no matchInfoList\" can mean board not yet on sale or post-open cache flake; plus the 2026-09-28 fix batch (reuse research, --code, C18 CLI, version collision, void legs, rsi day)"
metadata:
  node_type: memory
  type: project
  originSessionId: d3f2b03d-4dc4-4151-ae8f-9685a4c215d0
  modified: 2026-09-28T13:31:11.155Z
---

2026-09-28 (Mon after intl window): decision-am 08:00 failed "no matchInfoList (degraded/WAF)". NOT WAF: board was `Define` until 11:01; for ~5 min after open the 5-pool calculator flaked empty. Fixed same day (uncommitted at time of writing — check git): fetch now retries empty 3×20s and diagnoses via getMatchListV1 ("N Selling / M not yet on sale"); only says WAF when the match list is also unreachable.

Same-day fix batch (all tested, see `git log` for the commit if made):
- research_runner: board matches reuse existing zucai research via channel map (status `reused_zucai`, R0 only); `pool.reusable_zucai_research` builds `.auto` map on the fly from the live board (`zucai_prep.ensure_auto_channel_map`); `--code` now matches zucai-only keys like `足彩26134-14`.
- decision-audit-legs: dict jczq tickets (legs with match_id) run C18 via `--zucai-legs-file --channel-map`; same-`version` tickets get `#2` suffix instead of silently merging (C15/C15b).
- betslip settle: multi-selection legs pay the odds of the face that came in (was always odds[0]); `{"void": true}` result = odds 1 (postponed >36h).
- rsi fulfill: day-scoped duty resolves to the business day by issue when observers pass first-kickoff day (26134 first match after midnight).

**Why:** each bug hid a wrong number or a lost sample on 2026-09-28.
**How to apply:** on "no matchInfoList" read the diagnosis text before blaming WAF. External outage still open: vip.titan007.com returns empty reply (F2/F1c observers get 0 rows). Related: [[jczq-2026-06-wc-gap-empty-board]].


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⚠️体彩「无 matchInfoList」≠WAF + 2026-09-28 修复批](sporttery_sale_open_not_waf.md) — 未开售/开售抖动已自动诊断重试；研究复用足彩/--code/C18 通路/同名票/双选派奖/延期作废/rsi 业务日均已修；vip.titan007 空响应未解
