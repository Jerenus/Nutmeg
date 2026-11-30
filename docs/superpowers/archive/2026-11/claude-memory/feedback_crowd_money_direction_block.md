---
name: feedback_crowd_money_direction_block
description: 人群层必须标明「资金去的队伍」并查「富勒姆型」异常盘(2026-10-18 Jun)·已进 SOP：crowd polymarket --flow / 分析包 §1b / RUNBOOK B5d / CLAUDE+AGENTS 触发行
metadata:
  node_type: memory
  type: feedback
  originSessionId: 3e70c218-2c76-4b0e-9c35-71dd323ebff8
  modified: 2026-10-18T02:24:39.387Z
---

Jun 2026-10-18（26145）：「人群层补齐 需要标明资金去的队伍，有没有昨天类似富勒姆的情况」→「这个要作为分析板块纳入结合到现在的决策分析包中，迭代到 sop 中」。

落地（同日）：
- 代码：`nutmeg/data/polymarket.py` `normalize_event` 留每个二元市场的 `volume/volume24hr/condition_id/last_trade`，新增 `trade_flow(fetch, condition_id)`（data-api `/trades` 最近 1,000 笔按 买Yes/买No/卖Yes/卖No 合计 + 最大单笔）；`crowd_polymarket.py` `money_direction`（每面净额＝买Yes−卖Yes−买No+卖No，≥$1k 写 face、≤−$1k 写 against）、`is_lopsided`（单一市场 ≥80% ∧ 三面一周走势 ±1pp）、`board_rows(flow=…)`、`brief_cell` 加「钱→主 $k / ⚑单向价不动」；CLI `crowd polymarket --flow`（只在出包时跑，每场 3 次请求，定时链不带）。测试 tests/data/test_polymarket.py、tests/decision/test_crowd_polymarket.py。
- SOP：`.claude/commands/zucai-packet.md` 新增 **§1b 人群地图**（列＋表后三句：只展示不拨动 / PM−市场 ±2pp 外才有博胆格 / 富勒姆型三判据：整板最高且落在中游对阵、单向 `lopsided`、价不动）；RUNBOOK B5d 加 `--flow` 与读法；CLAUDE.md/AGENTS.md 触发行同步加 §1b；ARCHITECTURE.md 文档地图加 `--flow`。

**Why:** 钱堆在弱方市场不等于钱押弱方（26145 场 1：$27k 在桑德兰市场，逐笔是买 No $5.6k + 卖 Yes $3.2k＝反桑德兰）；没有方向的成交量会被读反。26144 场 2 富勒姆 $213k 赛前整板最高、价不动、软盘向 Pinnacle 收敛，是要认出来的异常盘形状。
**How to apply:** 每期分析包 §1b 固定出这张表与三句；资金去向与关注度一样**只展示不拨动**（F17/CR2 登记中）；改判据先写证据文档再动 `LOPSIDED_SHARE/FLAT_PP/MONEY_MIN_USD`。关联 [[polymarket_attention_cr2_f17_2026_10_09]] [[zucai_26145_packet_a]] [[zucai_26144_packet_a]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⚠️人群层必须标明「资金去的队伍」+ 查富勒姆型异常盘(2026-10-18 Jun)·已进 SOP：`crowd polymarket --flow`→`money_to`/`lopsided`、分析包 §1b、RUNBOOK B5d](feedback_crowd_money_direction_block.md) — 钱堆在弱方市场≠押弱方（买 No）；只展示不拨动
