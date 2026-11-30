---
name: memory-ontology-sop-redesign
description: "2026-08-23 记忆×本体×SOP三位一体重构:四层记忆架构+四个新对象(Flag/Precedent/Adjudication/Prediction)+记分牌数据化+CLAUDE.md一拆三;P0已执行,P1-P3待批"
metadata: 
  node_type: memory
  type: project
  originSessionId: 197f11b9-c559-40f7-9a3c-77daea0a1e13
  modified: 2026-08-23T02:18:09.923Z
---

2026-08-23 用户委托系统性改造记忆功能（按主流 agent 记忆设计）+ 持续 Palantir ontology 本体拆解 + 更清晰 SOP。设计全文：`docs/superpowers/plans/2026-08-23-memory-ontology-sop-redesign.md`。

**Why:** 26109 场10 暴露"散文记忆不参与执行"（r3 先例在笔记里、audit 摸不到→与 26105 西布罗同死法两次）；记分牌（[[zucai-26109-retro]] 七连/shield 0/8/牌照净线）靠散文人肉携带易漂移。

**How to apply:**
- **记分牌单一事实源 = `.nutmeg-data/scoreboard.json`**（渲染 `scoreboard.md`）。复盘只改这里，散文引用这里，禁止在散文里另行累计。
- 四层记忆：程序性（CONSTITUTION+RUNBOOK+RULEBOOK 三件套，P1 待批）/ 语义性（本体 store + 新对象）/ 情节性（期档案 rx 模式）/ 工作记忆；settle 后巩固回路 consolidate（P3）。
- 新对象四个进 Kernel v2（对齐 Package 5，不进旧 JSONL）：Flag（旗实例+outcome）、Precedent（先例→audit WARN，P2 待批）、Adjudication（锁定/否决记账，"举证后再锁"协议）、Prediction（rx 条目对象化）。
- 人性工程：干预不消灭、只仪表化；分歧默认处方优先（近五期 13-14/14），用户否决合法但入账。
- 验收标准：每项改造只问"会不会改变某次 Read 或 Ticket"。
- MEMORY.md 已分层重组，死系统条目移 [[ARCHIVE]]（memory/ARCHIVE.md，32条）。
