---
name: jczq_6_11_wc_opening_human_ticket
description: 2026-06-11 世界杯揭幕日人审票（¥50 2串1）与引擎空仓分开记账；终局结算要等 6/12 中午
metadata: 
  node_type: memory
  type: project
  originSessionId: 091f3a50-572d-43f7-a62e-7a30c91b83e3
---

# 2026-06-11 人审票 vs 引擎空仓（复盘两本账）

**6/12 复盘时必读**：当日两本账分开结——

1. **引擎**：空仓 ¥0（真实盘面下 A/B/D/E 全不开，2 场薄盘撑不起档位结构）。±0。
2. **人审票**：¥50 2串1 = 周四001 墨西哥主胜 @1.26 × 周四002 韩捷**平** @2.86，
   串赔 3.6036，全中返 ¥180.18。完整票面/决策链在
   `.nutmeg-data/jczq/daily/2026-06-11/human-ticket.md`。

⚠️ **时点坑**：腿2（韩国vs捷克）北京时间 6/12 上午 10:00 才开球——**08:00 自动复盘
时该票未终局**，只能记腿1（揭幕战墨西哥vs南非，凌晨 03:00 开球）结果；人审票
要等 6/12 中午 ~12:00 后补结。

背景：当天 sporttery WAF 403 事故 + fcom500 备源当天落地（见
[[jczq_2026_06_wc_gap_empty_board]]）；人审票决策链=API-Football 国际欧赔分析
→ 剧本演绎 → 预设降注规则触发 ¥100→¥50（体彩价 1.26/2.86 低于 1.40/3.00 阈值）。
关联 [[jczq_advice_style]] [[jczq_apifootball_odds_primary]]。
