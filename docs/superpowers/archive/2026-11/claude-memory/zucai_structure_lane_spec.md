---
name: zucai-structure-lane-spec
description: ⭐传统足彩专项（结构层）spec+10 任务计划已定稿(2026-09-19)，待实施；对象=当日足彩资金方案；face_status 三态；B5c 矩阵定级、不许太多全包；任九帽 ≤¥1,200 常设行权；GPT 交接提示词在 docs/superpowers/plans/2026-09-19-gpt-handoff-prompt.md
metadata:
  type: project
---

**2026-09-19 定稿**：`docs/superpowers/specs/2026-09-19-zucai-structure-lane-design.md`；计划
`docs/superpowers/plans/2026-09-19-zucai-structure-lane.md` + `-part2.md`（Task 1–10）；
交接提示词 `docs/superpowers/plans/2026-09-19-gpt-handoff-prompt.md`（用户打算交给 GPT 5.6 sol 从零实施）。
**尚未实施**——实施时先看 `git log` 有没有 `feat(plan):` 提交。

**用户裁定（Z1–Z7），别再问：**
- 对象 = **当日足彩资金方案**（SFC+任九）；日帽 ¥2,000/竞彩额度作外部约束；竞彩深研独立专项。
- 第二序**机器枚举**，人在 Pareto 前沿上挑；行权走 B6b 裁决单。
- `face_status ∈ {alive,dead,never}`：dead 必三证 3/3；never 只许显式声明、**不从查无先例推**；faces 变派生，不一致 = ERROR。
- **不能太多全包**：收窄由 B5c 矩阵定级 T1(≤2)/T2(≤1)/T3(0)/T4(建议丢)，单面可收窄 ⇔ 三证≥2 ∧ fair≤15%；strict（活→全包或丢）只作 F4 地板。枚举前先出「今日风向」。矩阵阈值是常量，只能经 `rsi deploy` 改。
- **任九帽 ≤¥1,200 常设行权**（要登记成 Adjudication `standing-renjiu-1200`）；两票合计 ¥1,600 暂不动 → 任九用满时 SFC 只剩 ¥400，用户知情。
- `plan grade` 改名 `plan tiers`；竞彩票先登记、足彩后定案（日帽校验读 betslips）。


**后续两份 spec 也已定稿（2026-09-19，同样待实施）：**
- 竞彩全板深研桥 `docs/superpowers/specs/2026-09-19-jczq-board-research-bridge-design.md`（Q1→A：每场 headless `claude -p` 深研、预算常量 40 场/日、研不到如实 `price_only`、R0 覆盖率义务；草稿 Read `judge=ai:jczq-analyst` 等人 approve）。
- RSI 观察台② `docs/superpowers/specs/2026-09-19-rsi-observatory-design.md`（Q2→A：扩展 decision-web，ECharts 5.5.1，三页 `/observe`、`/observe/exp/<id>`、`/observe/day/<date>`，零写操作，缺数据降级）。
- 交接提示词已扩成三阶段 20 任务（专项 → 深研桥 → 观察台）。

**Why：** 26127 用户票落在我「声明空间」的缝里（合法空间 33,745 解）；26129 SFC-B→E 只活在聊天里；26126/26128 宪法第一序照字面算出零解/6.9% 与实践脱节——操作规则其实一直是 B5c 矩阵。

**How to apply：** 26130 起票面只从 `plan tiers → frontier → choose → commit` 来，聊天里不出票面；
`zucai_commit_capital_plan` 只许 judge_operator；override 必带 adjudication_ref。
关联 [[rsi_experiment_persistence_landed]]、[[zucai_26127_retro]]、[[knife_criterion_ontology_first]]。
