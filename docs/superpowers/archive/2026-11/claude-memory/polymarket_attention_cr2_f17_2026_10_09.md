---
name: polymarket-attention-cr2-f17-2026-10-09
description: Polymarket 关注度（只展示）已接入；CR2「高关注大热被人群多买」Jun 签字（回放两块不一致）；F17「名气热门被高估」已登记（预期证伪）
metadata:
  node_type: memory
  type: project
  originSessionId: e28c07e7-e6e5-49cc-ae67-e2f0bb9f21f1
  modified: 2026-10-09T03:12:54.976Z
---

2026-10-09 Jun 要「只拉有量的 Polymarket 比赛找人群去处、辨识名气/热卖、找规避场次」（commit edc315ef）：
`nutmeg/data/polymarket.py`（只读公开接口）+ `crowd_polymarket.py`（中译英别名表 + 种子英文名对号，我方每个关键词须命中（相同或 ≥4 字母前缀），两边都对上且唯一）→ `zucai/<期>-polymarket.json`、`jczq/daily/<日>/polymarket.json`；初判包「关注度」列只对成交 ≥$20k 显示；备料链在 zgzcw 之后、scan 之前自动跑。

**Why:** 结果角度与 Jun 直觉冲突——名气热门不比市场更易翻车（高关注 n=181 +3.5pp）；真问题在奖池（人群多买 → 奖金薄）。CR2（`pm_rank ≤3` × 热门 ≥50%，crowd over）回放 26090–26135 γ −53.3% 显著、26035–26089 −3.8% 为零——**两块不一致，只认前瞻（26137 起）**，advisory ⚑，只作第三序 fade，不是丢场理由。F17 预期证伪。

**How to apply:** 对号坑：附加盘（「- More Markets」）与同名子事件（slug 日期后带后缀）要丢；法乙码是 `fr2`；Lyon↔Lyonnais 靠前缀。回补用终场总成交，所以人群触发用名次 `pm_rank` 不用绝对额。CR1 仍留给平局候选。证据 `docs/superpowers/evidence/2026-10-09-polymarket-attention.md`。关联 [[team-load-ledger-f16-2026-10-09]]、[[union_sample_pool_2026_09_27]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐Polymarket关注度+CR2签字+F17登记(2026-10-09)·只展示·CR2回放两块不一致只认前瞻·F17预期证伪](polymarket_attention_cr2_f17_2026_10_09.md) — `crowd polymarket`；初判包「关注度」列(≥$2万)；人群DSL pm_rank；法乙码fr2
