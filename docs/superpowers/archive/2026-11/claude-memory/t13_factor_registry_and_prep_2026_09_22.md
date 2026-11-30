---
name: t13_factor_registry_and_prep_2026_09_22
description: 2026-09-22 T13 因子注册表落地（20 审计码归 fact/probability/expression，propose 从不写权重）+ 假设批次1 + 记分牌解析器 + attempts.log 统一口；首跑全部 hold/propose_zero
metadata: 
  node_type: memory
  type: project
  originSessionId: 43603145-7375-4176-9798-58c243c4a2d3
  modified: 2026-09-22T06:37:59.867Z
---

**T13「从测量回到权重」通路已建**（Jun 2026-09-22 批准五项，提交见当天 `feat(experiments): T13 factor registry…`）：
- `experiments/factors.json`：20 条审计码逐条归属。fact（只记录不驱动）= C7、C3；probability（可测可提案）= anchor_integrity(C5/C13)、death_proof_count(C14 三证)、directional_flag_nonmodal(C1/C2)、nondirectional_flag_third_face(C6)、crash_marker_modal(C9)、conf_level(C4)、false_direction_band(C11)、draw_underpriced_band(C12)、belief_offset_anchor(C8)；expression（不进表，带理由）= C0/C10/C14/C15/C15b/C17/C18/C18b/C16。**三处拿不准留给 Jun**：C1/C2 是否仍声称预测、C5/C13 已改表达约束但立论概率性、C14 归 expression。
- 变更规则先冻结：n_min=60（按 builder 行计，面级因子会高估）、严格档=只收 `provably_prospective is True`、above_floor、分窗同号；`propose` 三态 propose_change / propose_zero / hold；`current_weight_pp` 全为 0（生产从没有数值权重）。
- `experiments/factor_registry.py validate|propose [--all] [--log]`；`nutmeg rsi weights` CLI 别名未做。
- `noise_floor` 3→10 因子；`row_flags` 合并 legs-base / judgment / research 标签；n 不够报 `insufficient`。
- 首跑（严格档）：全部 hold 或 propose_zero（death_proof_count / C11 / C12 n≥60 但 indistinguishable → 确认零）；C11/C12 立法样本在 1,578 行上没重现。
- 假设批次1（`zucai_loop hyp --corpus v2 --cut 26131 --log`，11 条含 3 条基于实际出手 call）：全部证伪/欠功效；唯一「锚方PASS→正路 −11.6pp CI[−23.5,−0.2]」CI 贴 0 且与置换地板不一致，不据此改规则。
- `experiments/scoreboard_parse.py` → `scoreboard-tallies.json`：40 链 26 条可机读；五位数期号对不当分数。
- 续做（提交 `0581c15`）：`nutmeg rsi weights propose` 已接；`exp-label-residuals.py --corpus` 改吃语料（完整度 n 151、conf n 488；conf=4 R=+10.2pp CI 不含 0 但严格档仍 indistinguishable）；R7 复盘行 20/20 跑完（26129/26130 缺 calls.json 所以复盘为空）；R6 严格空间十期：零解 6/10，有解 4 期最高 P 解全断。
- `experiments/attempts.py:log_attempt` 是 attempts.log 唯一追加口，noise_floor / propose / hyp 都接了 `--log`。

- 情境/战意层（2026-09-22 晚，Jun 问「战意能否作因子」）：战意本身不进表，以三个赛前代理进入——弱点标签 `weakness_tag_side`（n=176 **+11.6pp** 带弱点方反而超价）、`anchor_side_integrity`（n=69 **−18.5pp** PASS 锚方低于价格）、`hole_unpriced_side`（n=0，历史研究无受控 hole_location）。清单 `docs/superpowers/evidence/2026-09-22-match-factor-catalog.md`。结论：市场不仅定价弱点还常过度定价，因子只能定面的活死与表达阶梯，不能加总移概率。建议契约加 `incentive` 枚举。

**Why:** 19 条码指挥出票却从未被自己战绩检验；先分层再测量，把 fact 拿去做概率检验是 C7 曾犯的错。
**How to apply:** 改权重只许人 `rsi deploy`；每次复盘先跑 `factor_registry.py propose --all --log` 看 n 与提案；新判据先进 factors.json 定层再进码。相关：[[corpus_v2_enrichment_2026_09_22]] [[weighted_evidence_framework]] [[zucai_discovery_loop]]


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐T13因子注册表+假设批次1+记分牌解析器(2026-09-22)](t13_factor_registry_and_prep_2026_09_22.md) — 20审计码分fact/probability/expression；propose从不写权重，首跑全hold/确认零；三处分层待Jun裁；attempts.log统一口
