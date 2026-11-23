---
name: jczq_m2_cutover_decision_ontology_live
description: "2026-07-07 M2 切换完成——决策本体成为唯一 live JCZQ 系统,旧 tiered/bold/generator/worldcup 全删"
metadata: 
  node_type: memory
  type: project
  originSessionId: 51ae7984-9712-4bbe-b53d-2a9908b12dfb
---

2026-07-07 完成 M2 切换（"全删全切"），决策本体（[[decision_ontology_design]]）从影子运行
转为**唯一 live JCZQ 决策系统**，旧机器彻底清零。

**删了什么**：40 模块 + 43 测试 + 16 旧 CLI 命令 = 3 万行。含 jczq_tiered/today/daily/brief/
debate/web/conflict/poisson/contrarian/review/final_plan_pdf/judgment_answers + 整个
worldcup 子包（report_pdf/sim/tournament/judge_ledger…）。旧 spec §25-§32 / Rules A-J / R1-R28 /
F1-F4 描述的引擎全部作废。**过去所有 tiered/bold/generator 相关 memory 现为历史参考,勿据此做每日决策。**

**新系统运营自立**（M2 阶段一）：decision 包新增 fetch（自取盘口/欧赔/传统足彩,复用 11 承重模块）+
express（Read→Ticket ¥400 确定性算术,判断不入脚本）+ report（自包含 reportlab NutmegCJK PDF +
复用 TelegramBotClient 推送）+ am/close/settle 三段编排。

**launchd**（阶段二）：6 旧任务 → 3 新（decision-am 08:00 fetch→sense→backfill / decision-close
19:00 收盘→出票→推日报 / decision-settle 次晨 08:10 结算→校准→复盘）。6 旧 plist 归档
`ops/launchd/archive/` 可回滚。真机 Telegram 推送已验证（用户确认收到）。

**SOP**：CLAUDE.md + AGENTS.md 已重写到五动词流程（decision-am→read→close→settle），保留判读智慧
（反偏置六条/状态≠战意/失败教训 0/38/¥400 框架/禁嘴算）。承重保留 11 模块 + zucai 全链 +
telegram/config/domain 基建。全套测试 681 绿。

**关键立场**：市场锚定（欧赔去水 fair=先验）+ 命名因子偏移（唯一 edge 来源,CLV 事前/Brier 事后检验）+
因子生死自动执行（词典上限 12,probation→active→retired）+ 空仓永远合法。判读=主循环 Claude 实时推理,
永不烤进脚本。
