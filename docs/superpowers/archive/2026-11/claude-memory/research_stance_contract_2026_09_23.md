---
name: research_stance_contract_2026_09_23
description: 2026-09-23 研究表态块 stance 已落地：分析员每场必押面/档/作废条件，A/B 类证据才能拨 belief（l 条算术入代码），max turns 重试一次；起因是 09-22 四场 Read 全抄市场「等于放掉」
metadata: 
  node_type: memory
  type: project
  originSessionId: 43603145-7375-4176-9798-58c243c4a2d3
  modified: 2026-09-23T00:58:08.253Z
---

**起因**（Jun 2026-09-22 夜）：「今天最终的判断还不够严格，等于比赛又放掉了」。根因两处：`build_jczq_reads` 的 belief＝活面归一，没有面判死就原样抄市场（判决表「偏移/翻面」在代码里到不了，F9 恒 0/14）；深研第一次 `Reached max turns (12)` 即永久跳过，三场只剩旧标签 conf 2–3。

**落地**（spec `docs/superpowers/specs/2026-09-23-research-stance-contract-design.md`，证据 `evidence/2026-09-23-research-stance-contract.md`）：
- `nutmeg/decision/stance.py`：`validate_stance` / `apply_tilt`。字段：`face structure cover confidence falsifier why_not_market(none|tilt_evidence|structure) tilt{face, evidence[{tier,kind,pp,source,captured_at}], expires_if} alt_face market_read`。tier 区间 official 4–8 / confirmed_structural 3–6 / inferred 0–2 / will 0–2 只许朝平；净 <5pp 归零；封顶 10（无官宣）/15；开球后证据作废（T12）；kind 封闭词典 `TILT_KIND_LEXICON`。
- 契约与分析员 md 必答；`research_runner._validate` 拒收非法表态；`intake_board` 写回 `stance` 与派生 `faces`（含死面即拒）；`build_jczq_reads` 用 tilt 定 belief（三证优先），Read 带 `falsifier/confidence/commitment_tier/stance/adjustment_evidence_tiers`；日报与 `/day` 显示「押3·31」。
- max turns：第一次带 `RETRY_MARKER` 重试（`--max-turns 24`，最多 4 次检索后必须出 JSON），第二次仍 max turns 才 permanent。

**Why:** 跟市场必须是写下来的选择；拨动必须可记账（F9）、可证伪（falsifier）、可拦（C8 用 `adjustment_evidence_tiers`）。
**How to apply:** 看 `reads.json` 的 `stance.tilt_reason` 知道为什么没拨；F9 下一期 `n_moved` 应 >0；足彩泳道 `judgment-v1.json` 尚未与 stance 合流（下一步）。相关：[[project_cleanup_and_daily_surface_2026_09_22]] [[rsi_experiment_persistence_landed]] [[weighted_evidence_framework]]
