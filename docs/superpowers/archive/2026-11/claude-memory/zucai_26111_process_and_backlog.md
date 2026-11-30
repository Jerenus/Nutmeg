---
name: zucai-26111-process-and-backlog
description: 26111 首个 schema14 实战期的过程要点与工程优化待办（结算后并入 retro）
metadata: 
  node_type: memory
  type: project
  originSessionId: 6f9af872-a8e1-466a-942a-3f782f6de134
  modified: 2026-08-27T15:36:16.446Z
---

2026-08-25 26111 期（欧战资格 10 场+西甲补赛 4 场，分流条触发只任九）：终版组合 = R9 ¥864（单7/14+双3/9/10/12+全包集用户自选）+ SFC ¥192 剧本票（双平夜：3平+13平），总 ¥1,056 帽内；11 条裁决 ADJ-1..11 与 5 条预测 P1-P5 在 `26111-rx.json`。两票均为 500 虚拟单，**ledger 待用户确认实票**（没入账=没打）。

实战暴露并已修复：P5 潜伏缺陷——zucai ingest 以 connector 调 build_market_snapshot 被 governance-v1 拒绝且**把 rejected 计成成功**（26110"14 Snapshot"系虚报），修复=deterministic_system 角色+只计 COMMITTED+探针式首锚保持（commit 见 main）。教训：**shadow 证据必须对账审计流（actions 表），服务返回的计数不是真相层**。

工程优化待办（按优先级）：
1. decision-am/prep 输出加 kernel 对账断言（落库数 vs 报告数）；
2. prep 链抓 500/okooo 胜负彩支持率 → 热度 tie-break 从推断升实测（[[jczq_verdict_table_sop]] 零售信息条正在 probation 攒样本）；
3. 审计门加 `--user-override` 通道：ERROR 转 evidence_rejected 自动入账（user_naked_wheels 记分自动化），替代手工下票；
4. 帽内 P 最大化/换血阶梯/联合命中率优化器固化为 CLI（确定性算术，判断不入脚本）；
5. o 条分型（持平开平 2/2、1球差分胜负 5/5）结算后升级为 scoreboard 结构化字段——今晚 4 悬置持平+1 一球差是批量检验日；
6. 两泳道身份统一（zucai-canonical vs sporttery 同场双 match 行，zucai_issue.py 已注明 follow-on）——今天欧冠场首次双板重叠，j 条传导靠人肉。
7. （2026-08-26 金句立法，见 [[winrate-maxims-layered-legislation]]）legs_audit 加 **C8 伪精确锚定 WARN**（≥5pp 偏移无官宣/确证结构锚→WARN）＋**偏离登记**（票面 vs 处方 diff，无名偏离 WARN；与待办 3 的 override 通道共用登记结构）；
8. **部署门代码化**：B9 前自动算资金使用率＋帽内最优结构中位奖金倍数（gameNo=90 数据已有），低于 2.2×中位（豁免下限 0.95×）输出空仓/丢场式减注建议。
9. **decision-calibrate 自我过期缺口**（2026-08-27 shadow 首跑发现）：CLI 在 analytics 构建后又写 21 条 FactorVerdict → scoreboard 投影水位永远落后自己那一跑，`scoreboard shadow` 必卡"stale against operational actions"。临时绕行=直接调 CalibrateService.build（build-only）；正式修法=给 shadow 流程加 build-only CLI 或把投影构建挪到判决写入之后。
