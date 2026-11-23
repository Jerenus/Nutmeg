---
name: decision-ontology-design
description: "2026-07-06 第一性原理重设计定稿+2026-07-07 实体层增补——决策本体系统(九对象+五动词+Brier/CLV双轴+因子生死+Factor.scope/Team/League 实体层),spec 完全自包含"
metadata: 
  node_type: memory
  type: project
  originSessionId: 51ae7984-9712-4bbe-b53d-2a9908b12dfb
---

**决策本体系统设计已定稿**：`docs/superpowers/specs/2026-07-06-decision-ontology-design.md`
（commit `de5ab72`），**完全自包含**——含五根决策、外部对标依据（Palantir Ontology/
Halawi NeurIPS 2024/Starlizard CLV/Metaculus）、七对象本体 schema、五动词、三方接口
延续矩阵（sporttery/500.com/API-Football/okooo/传统足彩 webapi/Telegram 全部保留）、
Brier+CLV 双轴计分、因子词典生死机制（上限 12+强制退休）、反积累宪法、M0-M2 迁移路径、
**附录 A 符号处置权威清单**（29 迁入/3 过渡净化/48 处死，AST 实测勿重推导）、
**附录 B 新 session 交接上下文**（仓库现状/必读文件/实施顺序）。

**Why**：替代全部旧功能层方法（tiered/bold/rules/themes/conflict）。目标函数=预测手艺
最大化（非盈利幻想）；信念=市场 fair 锚定+命名因子偏移；账本判因子生死。

**How to apply**：实施 session 直接读 spec 附录 B 起步——先 writing-plans 出实现计划，
M1 并行期（→7/19）现 SOP 照跑新系统只增不改，M2 才动 SOP/launchd。okooo 完场 SP=
免费收盘快照（CLV 零新增抓取）。设计过程若需回溯见 [[jczq-7-06-system-retro]]。

**实体层 Tier1+2 已落地（2026-07-07，subagent-driven 10 任务 TDD，M2 后首个增强）**：
本体从七对象升九对象——源于 Palantir link-object 追问（"研究比赛还是研究双方？"→
**双方=持久节点沉淀学习，比赛=承载动作与联合属性的链接对象**）。落地：`Factor.scope`
（match|pairing|appearance|team|league 因子海拔）+ Read 引用带 `scope_key`（team/league
scope 校验强制）+ Team/League 对象带 `profile_notes`（瑞超/法甲/挪超/芬超/日职画像从
memory 迁入本体，evidence 式）+ sense 策展式 resolve（别名表命中填 `*_id`，未命中
null+log **不自动造对象**）+ 修 sense 两处丢 `competition` 的 bug + calibrate 按
scope_key 出**诊断性子判决**（`factor_id@scope_key`，**生死判决仍留 factor 级**——
per-scope 判生死会让 league_bias@瑞超 一季攒不满 30 永悬 probation，实为倒退）。
Tier 3（Appearance 出场态）判"过早、不建"。提案
`docs/superpowers/specs/2026-07-07-ontology-entity-layer-proposal.md`、计划
`docs/superpowers/plans/2026-07-07-ontology-entity-layer.md`；704 passed；live store
已纠偏（5 因子 scope）；SOP 硬约束新增 g 条（CLAUDE/AGENTS 已同步）。

**7/07 大扫除（四路审计→P0-P3 全清）**：①kernel 下葬兑现（spec 附录 A 的 M2 欠账：
A.1 十二基元物理迁入 decision/market_data.py → 删 jczq_market_kernel 1084 行 + 48 处死符号
+ jczq_bold_markets + value_calibration + wc2026 两 JSON；**jczq.py 保留**——审计"0 importer"
误报，SportteryJczqCalculatorProvider 是体彩主源承重）；②wiring 补全：Ticket 结算接通
（settle_tickets，fushi 留 M1.5）、参与精度挂面板、direction_hit_rate 真计算、__all__ 九对象齐；
③migrate.py 删（用户决断：judge-ledger 不迁本体，留只读档案）；④verify skill/pre-commit/
七阶段 SOP/runbook/README 全部迁五动词命令面（⚠️verify 配方 2 教训：联网时 decision-am
回放历史日期会重抓今日盘覆盖快照，历史回放须走 decision-sense+backfill 两段）；
⑤.nutmeg-data 死产物移 archive/2026-07-07-m2-legacy/、9 份死引擎文档加 M2 横幅、
zucai 两 plist 迁 ops/launchd（活命令模板，勿当死物删）。699 passed。

**M1 已完成（2026-07-06，subagent-driven 10 任务 TDD）**：预测度量核心接入活数据——
market_data.euro_snapshot_from_bold_odds（欧赔 fair 锚）+ anchor.resolve_prior（欧赔优先先验）
+ sense.sense_day（体彩+欧赔读时快照）+ read_ingest（Claude 产 Read→校验落库 + backfill_shadows
自动 shadow）+ closing.capture_closing（近开赛欧赔收盘快照）+ reconcile.settle_day（Brier+CLV 双轴
Settlement）+ calibrate.run_calibrate/render_panel（因子判决面板）+ migrate（历史 judge-ledger 迁移）
+ 6 个 decision-* 命令接线。计划 docs/superpowers/plans/2026-07-06-decision-ontology-m1.md。
**全套 1130 passed（1106 M0 基线零回归 + 24 M1）**；现系统+cli/__init__ 零改动；CLV 环端到端验证
（belief 朝平偏+收盘朝平→CLV 正）。**spec §12 精化落地**：收盘源改欧赔 fair（okooo 只给获胜方单腿 SP）。
**下一步=M1.5/M2**：express 组合票+Telegram 推送（M1.5）；SOP/launchd 切换五动词（M2，7/19 后）。
子代理审查抓到我计划 3 处缺陷（snapshot_id 撞车/test seed 不现实），均最小修+报备——review-between 有效。

**M0 已完成（2026-07-06，subagent-driven 16 任务 TDD）**：`nutmeg/decision/` 包全部落地——
ontology(七对象)/store(JSONL 幂等 upsert+血缘)/market_data(净化 snapshots_from_sporttery,
AST 复核零信号污染)/factors(6 因子种子)/read_validate/scoring(Brier+CLV 双轴)/reconcile
(继承 hhad 让球线全部修复)/calibrate(因子生死+词典上限 12)/express(¥400+复式枚举)/sense
(replay 编排)/verbs(五动词 CLI)。计划 docs/superpowers/plans/2026-07-06-decision-ontology-m0.md。
**全套 1106 passed(1051 基线零回归+55 decision)**；现系统源码零改动(仅 cli/__init__ 增 1 行注册)；
实跑 decision-sense 2026-07-04 真实快照入库 11 场验证通过。**下一步=M1**：Read 由 Claude 运行时
产出(read_validate 校验)、live 抓取接入 sense、okooo 收盘快照喂 reconcile、Telegram 推送。

关联：[[jczq-7-06-system-retro]] [[jczq-mixed-bet-judge-process]]
