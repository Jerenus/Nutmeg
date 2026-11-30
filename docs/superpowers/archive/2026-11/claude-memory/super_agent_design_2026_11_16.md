---
name: super-agent-design-2026-11-16
description: Nutmeg 类 Super-agent 改造（11-17 S1–S5 代码全部合入）：S1 已上线；路由/看门狗未装载（门 A 要 Jun 同意）；S4 慢路径与 S5 起草员默认关闭；P3 待签 P-a6e20cec
metadata:
  type: project
---

Jun 2026-11-16 要把 Nutmeg 做成类 Super-agent（事件与业务驱动，不靠固定钟点）。设计 `docs/superpowers/specs/2026-11-16-nutmeg-super-agent-design.md`，总规划与逐阶段计划 `docs/superpowers/plans/2026-11-17-super-agent-*.md`（总规划 roadmap 里有阶段门 A/B 与度量）。11-17 Jun：「完成计划后开始改造开发工作，逐个环节完成，直到全部完成为止」，并开了 Ultracode。

**状态（2026-11-17 收尾）**：S1–S5(P0–P2) 代码全部合入（提交 723aa2d5…fd3d815b，状态表在总规划末节「实施状态」）。只能 Jun 做的六件事也列在那里。

**S1 已上线**：事件账 `.nutmeg-data/agent/events.db`（十个调用点旁路记账、内核 outbox 只读桥）、线程状态卡、`nutmeg agent brief|card|timeline|sync|topics`；定时作业从工作区跑，所以这些代码一落盘就在生产生效。

**How to apply:**
- 问「现在到哪了 / 什么在等我」先跑 `uv run nutmeg agent brief`；卡从权威文件推出，事件账只补时间线。
- 门 A：装载 `com.nutmeg.agent`（常驻路由）与 `com.nutmeg.agent.watchdog` 要 Jun 当次明确同意，且 S1 在生产跑满 3 天；plist 可以先合入、不装载。
- 门 B：S2+S3 稳定两周后才开 S4（慢路径 LLM）与 S5（起草员 / 探索员 / 预筛批量）；这些代码默认关闭，开关只由 Jun 动。
- 路由白名单只许研究、刷新、核验、初稿；下单、登记、签字、部署、装载永远不在白名单。
- 在 git 工作区里并行开发、补丁回主树前全量测试——主树是生产。

相关：[[decision-web-product-surface]] [[nutmeg-launchd-state]] [[positioning-2026-10-01]] [[nutmeg-precommit-concurrency-trap]]

**2026-11-17 下午补记（门 A 之前）**
- 门 A 有两个条件：S1 跑满 3 天（最早 11-20），且有一期足彩从备料到停售都记在生产事件账里。26165 的备料早于上线，11-17 体彩下一期还没开售，要等下一期走完。
- 路由与看门狗已在沙盒演练过：`scripts/agent_router_rehearsal.py`（每次要新建沙盒，脚本拒绝在生产目录上跑），42/42，证据 `docs/superpowers/evidence/2026-11-17-router-rehearsal.md`。
- 演练查出并已修三处：门 B「重复副作用」按作业键去掉事件序号数；`retry_after_watchdog` 重试前先看卡；同一线程同时卡住的作业合成一条 `job_stuck`。
- 近四周失败段回放：`job_failing`（同一作业当天 ≥2 段失败）只会推 2 次，都是真故障。体彩未开售的上午只有 1 段失败，不触发推送；`decision-am` 现在对这种上午退出 0（`market_data.only_nothing_on_sale`）。

