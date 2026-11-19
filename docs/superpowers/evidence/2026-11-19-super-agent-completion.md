# 类 Super-agent 补齐：证据（2026-11-19）

> 起因：Jun 2026-11-19「我需要按照 super agent 的设计理念完整的进行装修改造」。
> 方案、规则表与未完成项：`docs/superpowers/plans/2026-11-19-super-agent-completion.md`。
> 分支 `agent/2026-11-19-completion`（叠在 `tidy/2026-11-18` 之上）。**没有并回 main，没有装载任何作业，慢路径与起草员仍关。**

## 1. 做法

对照设计稿（`specs/2026-11-16-nutmeg-super-agent-design.md`）的四个性质与七类线程列差距，分六个工作包。本轮做了 W1、W2、W3 与 W5 里不需要 Jun 的部分；三路实施并行（文件互不重叠），主会话逐份审过差异后合并。

## 2. 做了什么

| 性质 | 改造前 | 现在 |
|---|---|---|
| 连续 | 四个入口；网页首页是 10 月的旧工作台 | 网页 `/` 是总台：一个输入框、「等你」置顶、八张线程卡带下一步 |
| 高效 | 路由规则只覆盖足彩一条泳道（9 条） | 加竞彩研究、竞彩判决页、足彩结账，共 12 条 |
| 主动 | 五类线程有卡 | 七类线程全有卡（加实票、实验、竞赛） |
| 持久 | 内核库只有手工快照；沙盒副本上备料、巡检、应答员、待签清单会真发推送 | 快照命令与每周作业定义；真机器人只对生产根发，收在推送的唯一出口 |

### W1 线程补齐
- `cards.slip_card`（预审 → 登记 → 结算 → 奖金）、`cards.exp_card`（登记 → 样本 → 看点 → 判决 → 出口）、`cards.arena_card`（冻结 → 结算，全程虚拟）。全从登记簿、记分牌、内核、竞赛账推出，没有新增事件名。
- `agent brief` 里实票聚合一张（`slips`：待结、超期未结、近三天结掉）、实验聚合一张（`exps`：只点名看点到达、出口待签、14 天内到期的）、竞赛只列当天。`cards.brief` 是 CLI、总台页、分诊共用的一处。
- 实验卡读内核用 sqlite 只读直连：不建库、不跑迁移、不拿写入租约（测试钉住）。
- 生产数据副本核对：CR2 29/30、F14b 85/120、F18 6/60、N0、F17、F9、K2 的样本数与判决和 `rsi status` 逐个一致。

### W2 全泳道事件驱动
- 逐条按「比固定钟点更早或更准、且重复执行无害」筛：十三个候选只加三条——`jczq_research_when_board`、`jczq_verdict_when_ready`、`settle_when_prized`。不加的十条与原因在计划第三节。
- 竞彩研究的收益：板面入库到起研究，从最长 60 分钟（等每小时巡检）到一轮路由（30 秒）。这是提速，近十天没有因此丢研究的实例。
- `settle_when_prized` 是第一条会写记分牌的规则。任九单注只读官方奖金缓存，不读事件载荷。沙盒副本上按规则给的参数真跑 `retro encode --issue 26165 --prize-per-note 117.0`：记分牌该期只有 `encoded_at` 变了。
- 白名单从 4 类到 7 类；新进的 `research verdict`、`zucai-official --issue`、`retro encode` 整条命令精确匹配（`retro encode` 只许按期且必须带单注）。
- 没有新增事件名、没有新增业务日历定时器、`agent dispatch` 没有扩到竞彩线程。

### W3 网页总台
- 新增 `GET /`（总台）、`GET /api/agent/say`、`POST /action/say`、`GET /api/agent/dispatch`（预览，只读）、`POST /action/dispatch`。`/agent` 跳 `/`；登录后的默认落点与 PWA 主屏入口改为 `/`。
- 「说一句」记 `human.message`（渠道 web），与 `nutmeg agent say` 共用 `events.say` 一处；慢路径没开时照实显示「已记下。自动分诊还没开，不会自动回复」。每天上限同应答员（40）。
- 派发按钮先预览；派发开关没开时不给确认，只给可复制的命令。真派发走 `dispatch.request`，不绕过任何校验。
- 两个写端点过全局密码门与同源校验：非本机未登录 401，跨站 403。页面文本全部当文本渲染。
- 退役：旧工作台页、`/api/workbench`、`POST /thread`、`GET /events`、`workbench.html`、`app.js`、`agent.html`、`agent.js`。`app.js` 原先每页都加载，在回放页上每 2 秒轮询一次 `/events?date=null`，现在没了。

### W5 持久
- `nutmeg ontology snapshot`：sqlite 在线备份到 `archive/ontology-snapshots/`，查完整性，不过就删掉这份、旧的不动；只清本目录里 `ontology-<时刻>.db` 形状的旧文件，留最近 6 份。快照改回单文件日志（生产库是 WAL，否则每次打开都在旁边留 `-wal` / `-shm`）。
- 作业定义 `ops/launchd/com.nutmeg.ontology.snapshot.plist`（每周一 04:30，经 `ops-run`），已登记到运行页；**未装载**。
- 真机器人推送的生产根判据从路由与看门狗两处，收到 `notifications.notify` 一处：不传 `client`（要用真机器人）且数据根不是生产根 → 不发、不碰通知账、回 `sandbox`、stderr 留一行。备料、首发巡检、应答员、待签清单、运维告警都经这一处。
- 生产视角核对（主树设置，只读）：`.env` 的 `NUTMEG_DATA_DIR=.nutmeg-data` 解析后等于默认生产根，数据目录不是软链 → 判为生产，推送不受影响。

## 3. 验证

- `uv run ruff check .` 通过；全量 pytest 通过（工作区不挂生产数据）。
- 沙盒（生产数据 11-19 22:30 的隔离副本）：
  - `agent brief` 出八张卡：足彩 26166、竞彩 11-19、待签、钱包、运维、实票、实验、竞赛。
  - `ontology snapshot`：105 MB，完整性 ok，动作 36,835 条；目录里只有 `.db` 一个文件。
  - `gym verify`：记分牌覆盖期差 +0。
  - decision-web 起在 8799（生产 8787 没动）：`/` 200、`/agent` 307、`/thread` 与 `/api/workbench` 404；`/api/agent` 八张卡、等你 3 条、文件指针为相对路径；「说一句」只进副本事件账；派发预览 `refresh zucai:26166` 给出命令，`fact-check` 因已完成被拒，非白名单动词 400，真派发因开关没开被拒；跨站请求 403。
  - 路由演练 `scripts/agent_router_rehearsal.py`（新建沙盒）：**55/55**（原 42 项加竞彩泳道与结账 13 项），起 17 个假作业、路由推 2 条、看门狗推 5 条，全是假的；生产通知账演练前后字节数相同（59,022）。
- 总台页手机宽度（500）与桌面宽度各截图看过：无横向溢出。390 宽没有实测（无头浏览器窗口最窄 500）。
- 没有做的验证：路由与看门狗没有在生产上跑过（未装载）；`settle_when_prized` 没有在真实的新一期上跑过；慢路径开着时总台的「已转分诊」分支只有单测。

## 4. 对上一版使用说明页的影响

Spacesheep 的使用说明页（`@jerenus/nutmeg-how-to-use`）写的是生产主干 11-19 上午的状态。并回 main 之后要改三处：入口从「今天」页变成总台、「八个页面」的清单（线程页并入总台）、AI 部分里路由规则的覆盖面。
