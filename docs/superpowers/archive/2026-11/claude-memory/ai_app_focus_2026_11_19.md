---
name: ai-app-focus-2026-11-19
description: Jun 2026-11-19 定方向：这边专心推进「最终 AI 应用」；使用说明页在 Spacesheep（私密），本地源 ~/spacesheep/jerenus/nutmeg-how-to-use/
metadata:
  type: project
---

Jun 2026-11-19 原话：「你这边专心做本项目的最终 ai 应用的打造推进。目前应用如何使用，能否梳理一下在 spacesheep 中为我说明」。

- 使用说明页：https://spacesheep.dev/@jerenus/nutmeg-how-to-use（私密，space id 2876e0bb-27c7-406b-b62c-3ae8f7d0c3a8）。本地源 `~/spacesheep/jerenus/nutmeg-how-to-use/index.html`（不在仓库里）。内容：四个入口、一期足彩九步、状态卡、八个页面、每天钟点、常用的话、AI 部分开关状态、离最终形态还差四步。页面不放票面与资金明细；时间固定按北京时间显示。
- 「最终 AI 应用」是我的理解（未经 Jun 确认）：类 Super-agent 走完门 A / 门 B——你只在该动手时被叫到，其余按事件自动推进。页面末节的五步顺序是我的建议，Jun 还没回。

**Why:** 整理工作告一段落，Jun 把重心从清理转到应用本身。
**How to apply:** 之后排优先级时，应用端（decision-web、路由、看门狗、慢路径、起草员、前台）先于代码卫生；改了入口、页面或开关状态就更新这张页（`create_upload` → curl PUT → `create_version` 带 parent）。相关 [[super-agent-design-2026-11-16]] [[decision-web-product-surface]] [[project-tidy-up-2026-11-18]] [[system-map-spacesheep]]。

**2026-11-19 晚，Jun 确认方向**：「我需要按照 super agent 的设计理念完整的进行装修改造」。「最终 AI 应用」＝按设计稿（四个性质、七类线程）把类 Super-agent 做完整，不再是我的猜测。
- 已做并已上线（Jun 2026-11-19 23:40「可以，合并并且继续」→ main 快进到合并点 dec821a8，生产依赖已同步、decision-web 已重启；**仍未装载路由 / 看门狗 / 快照作业，未推送远端**）：七类线程卡补齐、路由加竞彩研究 / 竞彩判决页 / 足彩结账三条规则（演练 55/55）、网页 `/` 改总台（旧工作台退役）、真机器人推送收到 `notifications.notify` 一处判生产根、`nutmeg ontology snapshot` 与每周快照作业定义。
- 剩下的与要 Jun 的：读 `docs/superpowers/plans/2026-11-19-super-agent-completion.md`（W1–W6）与 `evidence/2026-11-19-super-agent-completion.md`。使用说明页 11-19 23:55 已按上线状态更新（版本 bace8d57b433）。
- Jun 的「合并并且继续」只覆盖当时已汇报的两条分支；之后的新工作仍先放分支（`agent/2026-11-20-followup` 起），并回前再问一次（这是我的理解）。
- 第二轮（2026-11-20 凌晨，分支 `agent/2026-11-20-followup` 三个提交，11-20 上午改基到 main 后是 b3643ffd / 310a6352 / a18c0375，**未并回 main**；其上叠着 `feat/2026-11-20-goals-display`）：足彩卡「结账」一步与看门狗「结账迟到」重试（演练 63/63）、竞彩卡截止与判决页过期、`research refresh` 全局锁与原子写、总台自动刷新与路由心跳。门 A 的事件账核对要等 26166 停售（11-20 22:00）之后做。
- Jun 这句话是方向，不是装载许可：装载路由 / 看门狗 / 快照作业、开慢路径、起草员转正仍要他当次明确同意（见 [[nutmeg-launchd-state]]）。`settle_when_prized` 是第一条会写记分牌的路由规则，装载时要请他单独过目。

