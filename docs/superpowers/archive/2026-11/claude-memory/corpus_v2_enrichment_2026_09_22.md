---
name: corpus_v2_enrichment_2026_09_22
description: "2026-09-22 语料 v2 扩到 1,578 行——新增判读文件 lane、内核 forecast lane、titan007 终盘采集器；样本清单文档在 docs/superpowers/evidence/2026-09-22-experiment-sample-inventory.md"
metadata: 
  node_type: memory
  type: project
  originSessionId: 43603145-7375-4176-9798-58c243c4a2d3
  modified: 2026-09-22T04:40:12.624Z
---

**语料 v2（`experiments/corpus-v2.json`，构建器 `experiments/corpus_build.py`）2026-09-22 扩容**（提交 `266101c`）：1,055 → 1,578 行。完整样本清单、执行链清单、可跑批次 R1–R8 在 `docs/superpowers/evidence/2026-09-22-experiment-sample-inventory.md`。

三条新 lane + 一个采集器：
- **⑤ `*-judgment.json` lane**：14 期五种历史形态按已知键名提取 call/conf/note/标签；`board` 是散文的期跳过。文件自报 `made_at` 只存 `judged_at_declared`，**不进 `provably_prospective`**（文件可改，多份开球后被改过）。带 call/note 的足彩行 0→90，带标签行 154→202。
- **⑥ 内核 lane**（`kernel_rows`，只读 sqlite）：`forecast_revisions` committed 每场最新修订 × `match_outcomes`；缺赛果经 external_identifiers 回到 `official-results.json`（zucai-canonical：issue.json 的日期+主+客）或 `jc-results.json`（sporttery id / 名字）；`market_quotes` 时序按 provider 摘 opening/closing。内核账本 `made_at` 可合法证明前瞻：可证前瞻行 40→100，文件行仍 26+14 不变（T12 门未松）。挂到已有行 627、独立 `src=kernel` 95。
- **竞彩 lane 改以 `jc-results.json` 为主键**：前一日目录也找价；`fair_kind` = read_time / closing。少的 500 多场不是去重，是**没有任何价格**。
- **`scripts/titan007_closing_backfill.py`**：按 jc-results 的 titan match_id 抓各家初赔/终赔+书商 `updated_at`，写 `daily/<日>/closing_odds.json`，幂等。首跑 1,228/1,228 成功，中位 163 家书商。titan 历史端点免费无配额，浏览器 UA+Referer 即可。

**Why:** 用户要"丰富语料，必要时带时间属性的客观数据采集"；历史样本只能进回放链（证伪机），扩样本的价值是把"杀不掉"变成"杀得掉"。
**How to apply:** 价格带检验用 `--src jczq` 时注意 415 行是终盘价（更有效率但非读时盘）；`src=kernel` 的 95 行独立行可能与竞彩行是同一场（价格基准不同没对上），做合并统计时按 `--src` 分开看。`scripts/zucai_loop.py` 里我加的 note/call 透传只在工作树里，跟用户未提交的 load_corpus_v2 在同一 hunk，没法单独提交。相关：[[zucai_discovery_loop]] [[weighted_evidence_framework]] [[dream_rsi_discovery_harness_review_2026_09_22]]


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐语料v2扩容1,055→1,578(2026-09-22)](corpus_v2_enrichment_2026_09_22.md) — 判读文件lane/内核forecast lane/titan007终盘采集器(1,228场全有终盘+书商updated_at)；文件行前瞻门未松；样本清单与R1-R8批次见 evidence/2026-09-22-experiment-sample-inventory.md
