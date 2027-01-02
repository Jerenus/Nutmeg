# Nutmeg 系统架构设计

| 项 | 内容 |
|---|---|
| 文档 | 现役系统结构总图（权威） |
| 版本 | v1.44 · 2026-12-04 |
| 范围 | 定位 · 系统总图 · 每日时序 · 判断层（含足彩人群层） · 出票审票与账务 · RSI 实验层 · 回放 gym · 数据对象 · 全量分析过程 · 工程流程 · 文档地图 · 术语表 |
| 读者 | Jun（下注者与决策人）· Claude 主循环 · Codex / OpenClaw 会话 |
| 权威关系 | 原则与规则以 SOP 三件套为准；数字以 `.nutmeg-data/scoreboard.json` 与内核为准；本文与它们冲突时以它们为准，并回来改本文 |

> [!IMPORTANT]
> **维护规则**：任何改变组件边界、定时任务、对象或流程的提交，同一提交更新本文对应小节与图。新增或退役定时器还要同步 `nutmeg/decision/day_runs.py:JOBS` 与 `docs/ops/2026-09-20-scheduled-dataflows.md`。

**图例**（全文统一配色）

| 颜色 | 层 | 典型对象 |
|---|---|---|
| ⬜ 灰 | 外部数据源 | 体彩计算器、titan007、API-Football、官方开奖 |
| 🟦 蓝 | 采集与入库（确定性脚本） | `decision-am`、`zucai-prep`、赛果回填 |
| 🟪 靛 | 事实层 | 本体内核、运行文件、记分牌 |
| 🟣 紫 | 判断层 | 深研分析员、rubric、Read、改判、读者 B |
| 🟩 青 | 面板 | 当日报告、判决页、初判包、足彩初稿 |
| 🟨 琥珀 | 人与审票 | Jun、`betslip preview` / `register` |
| 🟢 绿 | 结算与账务 | 结算、记分牌、账房 |
| 🟥 玫红 | 实验层 | RSI 闭环、回放 gym |

## 目录

- [0. 定位与原则](#0-定位与原则)
- [1. 系统总图](#1-系统总图)
- [2. 每日时序](#2-每日时序)
- [3. 判断层](#3-判断层)
- [4. 出票、审票、登记与账务](#4-出票审票登记与账务)
- [5. RSI 实验层](#5-rsi-实验层)
- [6. 回放 gym（Dream 已退役）](#6-回放-gymdream-已退役)
- [7. 数据对象](#7-数据对象)
- [8. 全量分析过程（证据链）](#8-全量分析过程证据链)
- [9. 工程流程](#9-工程流程)
- [10. 文档地图](#10-文档地图)
- [11. 术语表](#11-术语表)
- [12. 版本记录](#12-版本记录)

---

## 0. 定位与原则

Nutmeg 是中国体彩**竞彩足球（JCZQ）**与**传统足彩（胜负彩 / 任九）**的判断与账务系统。

> [!IMPORTANT]
> **2026-10-01 定位（Jun 同意）**：403 天回放证明机器的判断概率≈市场、帽内最大化全对概率的出票形状长期亏损（2027-01-01 起下单的任九推荐位仍用这种形，为的是命中次数，不是回报）、没有任何策略族在样本外 ROI 为正。**机器不再是最终决策者。** 目标函数从「赚钱」改为「少亏多少 + 证伪了几条」。

| 角色 | 由谁担任 | 做什么 |
|---|---|---|
| 风控官 | 机器 | 审票：只否决有实证的坏结构（V1 期望回报 < 0.5、V2 与已购票共享裸单），其余只警告与给数字 |
| 账房 | 机器 | 诚实账本：月净值 vs 不买、月池 ¥15,000、偏离初稿按理由结账（开球后才写的理由单列）、审票否决仍买、主指标「实际 vs 规则 v3 vs 不买」（gym 回放本月竞彩）与足彩「实际 vs 机器初稿 vs 不买」、判断力指标 |
| 实验员 | 机器 | 预登记实验、逐项结账、证伪；探索预算 ≤¥30/日只给预登记实验 |
| 研究员 | 机器 | 每天对样本池逐场深研，按固定问题表（rubric r1）作答，出初判包；足彩另出**机器初稿** |
| 下注者 | Jun | 出当日方案、改初稿、买票、登记 |

**两条元原则**（宪法 §3）

1. **判断永不入脚本**：脚本只做取数、采集、确定性算术三件事，判读由主循环实时推理。
2. **判据必须入代码**：散文规则挡不住「第五个更好的理由」；没被对象化的知识不参与执行。

---

## 1. 系统总图

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "16px", "lineColor": "#64748B", "clusterBkg": "#FBFCFE", "clusterBorder": "#CBD5E1", "edgeLabelBackground": "#FFFFFF", "primaryTextColor": "#0F172A"}, "flowchart": {"curve": "basis", "padding": 12, "nodeSpacing": 30, "rankSpacing": 42}}}%%
flowchart TB
  subgraph SRC["① 外部数据源"]
    direction LR
    S1["体彩竞彩计算器<br/>500.com 备源"] ~~~ S2["titan007<br/>国际欧赔 · 终盘 · 历史 SP"] ~~~ S3["API-Football<br/>日程 · 赛果 · 首发兜底"] ~~~ S4["足彩期次 · 官方开奖<br/>赛果 · 奖金 gameNo=90"] ~~~ S5["zgzcw<br/>足彩历史欧赔"]
  end
  subgraph ING["② 采集与入库 · 确定性脚本"]
    direction LR
    I1["decision-am<br/>入板 · 赔率快照"] ~~~ I2["zucai-prep<br/>早 / 午 / 复核备料"] ~~~ I3["赛果回填<br/>终盘补采"]
  end
  subgraph CORE["③ 事实层"]
    direction LR
    K[("本体内核<br/>ontology.db")] ~~~ F[("运行文件<br/>jczq · zucai · daily")] ~~~ SB[("记分牌<br/>scoreboard.json")]
  end
  subgraph JUD["④ 判断层"]
    direction LR
    R1["深研分析员 A<br/>研究 JSON + rubric r1"] --> R2["协议级聚合<br/>rubric 派生 tilt"] --> R3["Read<br/>写回内核 revision"]
    OV["改判<br/>落到 rubric 项"] --> R3
    R1 --> RB["读者 B<br/>两读 κ"]
    CW["人群层（足彩）<br/>官方奖金反推 · CR 线索"]
  end
  subgraph OUT["⑤ 面板"]
    direction LR
    P1["当日报告<br/>brief · session · site"] ~~~ P2["判决参考页"] ~~~ P3["初判包"] ~~~ P4["足彩机器初稿"]
  end
  subgraph HUM["⑥ 人与审票"]
    direction LR
    H1["Jun 出方案<br/>或改初稿"] --> T1["betslip preview<br/>V1/V2 否决 · V3 警告"] --> H2["500 app<br/>买票"] --> T2["betslip register<br/>偏离理由 + 预测"]
  end
  subgraph ACC["⑦ 结算与账务"]
    direction LR
    T3["day settle<br/>结算 · 写入记分牌"] --> T4["account month<br/>净值 vs 不买"]
  end
  subgraph EXP["⑧ 实验层"]
    direction LR
    E1["RSI 闭环 10:45<br/>结账 · 判决 · 提案"] ~~~ E3["回放 gym<br/>403 天锦标赛 · 规则 v3"]
  end
  SRC --> ING --> CORE --> JUD --> OUT --> HUM --> ACC --> EXP
  CORE -.->|"内核 · 运行文件 · 语料"| EXP

  classDef src fill:#F1F5F9,stroke:#64748B,color:#0F172A
  classDef ing fill:#E0F2FE,stroke:#0284C7,color:#0C4A6E
  classDef store fill:#EEF2FF,stroke:#4F46E5,color:#1E1B4B
  classDef jud fill:#F3E8FF,stroke:#9333EA,color:#3B0764
  classDef out fill:#CCFBF1,stroke:#0D9488,color:#134E4A
  classDef hum fill:#FEF3C7,stroke:#D97706,color:#78350F
  classDef acc fill:#DCFCE7,stroke:#16A34A,color:#14532D
  classDef exp fill:#FFE4E6,stroke:#E11D48,color:#881337
  class S1,S2,S3,S4,S5 src
  class I1,I2,I3 ing
  class K,F,SB store
  class R1,R2,R3,OV,RB,CW jud
  class P1,P2,P3,P4 out
  class H1,T1,H2,T2 hum
  class T3,T4 acc
  class E1,E3 exp
```

*图 1　系统总图：八层流水线。实线为每日主流向，虚线为实验层对事实层的直接读取。*

| 层 | 主要代码 | 权威产物 |
|---|---|---|
| 采集 | `nutmeg/decision/fetch.py` `market_data.py` `zucai_prep.py`、`scripts/titan007_closing_backfill.py` `scripts/jczq_result_backfill.py` | `jczq/daily/<日>/sporttery_markets.json` `jczq/jc-results.json` `zucai/<期>-issue.json` `zucai/official-*.json` |
| 内核 | `nutmeg/ontology/`（repository / actions / migrations，基线 schema 1，2026-10-13 起） | `.nutmeg-data/ontology/ontology.db` |
| 判断 | `research_runner.py` `research_prompt.py` `rubric_items.py` `rubric.py` `stance.py` `jczq_reads.py` `zucai_auto_judgment.py` `pool.py` `overrides.py` `rubric_reader.py` `judgment_projection.py`；系统一类型表 `match_types.py` 与深研第二段 `research_supplement.py`（类型表 t0 2026-11-23 Jun 定稿，补充考虑试行；`nutmeg research types / supplement`，只展示、开关默认关）；人群层 `crowd_source.py` `crowd_trigger.py` `crowd_model.py` `crowd_clues.py`、滚存期望行 `pool_ev.py`（`nutmeg crowd pool --issue`，2026-11-16，只展示）、边线场 `tier_edge.py`（`nutmeg judgment tier-edges --issue`，只展示）、承重事实独立核验 `fact_check.py`（`nutmeg research fact-check`：截止日备料后自动跑、竞彩手动；`research fact-flags` 把反证按锚方 / 弱方归位，锚方名单伤停有反证 → 条件④记 ✗、只许降档） | `research-<code>.json` / `<期>-research-m<N>.json`、`reads.json`、`legs-base`、内核 forecast revision；`<期>-zgzcw.json` `<期>-clues.jsonl` |
| 面板 | `day_brief.py` `day_session.py` `day_publish.py` `verdict_page.py` `judgment_brief.py` `zucai_draft.py` `signals.py` | `daily/<日>/brief.md` `session.md`、`site/`、`verdict.html`、`<期>-draft.md` |
| Polymarket 关注度（2026-10-09，只展示） | `data/polymarket.py`（只读公开接口）、`crowd_polymarket.py`（`nutmeg crowd polymarket [--flow]` / `polymarket-backfill`；备料链与入板旁支；`--flow` 2026-10-18：分市场量 + data-api 逐笔 → `money_to`/`lopsided`） | `zucai/<期>-polymarket.json`、`jczq/daily/<日>/polymarket.json` → 初判包「关注度」列、人群 DSL `pm_volume_k`/`pm_rank`、语料行 `polymarket` → F17 结账；CR2 用 `pm_rank` |
| 损耗台账（2026-10-09，只展示） | `team_load.py`（`nutmeg load ledger`；`research refresh` 旁支自动写） | `jczq/daily/<日>/team-load.json`、`zucai/<期>-team-load.json` → 初判包「损耗」列（只列事实，机器旗标 2026-11-13 起不显示）、语料行 `team_load`；F16 已退役、逐场义务 2026-11-13 停，`rsi team-load` 随之删除 |
| 审票与账务 | `review.py` `review_runner.py` `betslip.py` `betslip_diagnosis.py` `slip_group.py` `bankroll.py` `free_allowance.py`（自由额度与「一期」的对法，唯一实现） `order_sheet.py`（`betslip order-sheet`：给店里看的方案图，只出图） `bqc_insale.py`（半全场在售期） `bqc_model.py` `bqc_paper.py`（BQ1 纸面跟踪） `account.py` `compare_ledger.py`（对照账 `nutmeg account compare`，2026-12-02：同一批足彩期次并排实际 / 听审票 / 听钱的纪律 / 只听止损 / 两样都听 / 听机器默认 / 不买，只读，「少亏了多少」的读数，可以是负数） `retro_encoder.py` `white_line.py` | `betslips.jsonl` `scoreboard.json` `analytics/account/<月>.md` |
| 实验 | `rsi_loop.py` `rsi_grading.py` `rsi_samples.py` `rsi_status.py`（`rsi status` 的一屏文字，命令行与判决页共用）`rsi_duties.py`（排期与结账的取数、两侧身份对号、台账读数；2026-11-23 从命令行层搬来）`iteration_loop.py`（`retro loop`，回路状态只读）`issue_tallies.py`（期计数账）`crowd_model.py` `experiments/*.py` `nutmeg/gym/` | 内核 rsi_* 表、`experiments/corpus-v2.json` `rsi-samples.json` `factors.json` `registry/`（含 `CR*.json`）`candidates/`、`analytics/rsi-loop/` |
| 运行 | `day_runner.py` `day_decisions.py` `day_broadcast.py` `day_ops.py` `day_runs.py` `ops_status.py`（launchd / plist / 日程只在这里解析一次）、`nutmeg/notifications/notify.py` | `daily/<日>/timeline.json` `decisions.json` `broadcasts.jsonl` `previews.jsonl`、`notifications/ledger.jsonl` |
| 事件层与线程（类 Super-agent，2026-11-17，§2.4） | `nutmeg/agent/`：事件账、十个接缝、内核桥、线程状态卡、路由、看门狗、钱包对账；慢路径分诊与分析包起草员（`workers/`）默认关闭 | `agent/events.db`、`agent/heartbeat.json`、`zucai/drafts/<期>/` |
| 通知 | `nutmeg/notifications/notify.py`：所有 Telegram 推送的唯一出口，按 kind + key + 指纹去重，发送失败留痕、下次同身份重试 | `notifications/ledger.jsonl` |
| 采集器 | `nutmeg/services/`：体彩计算器与赛程（`jczq.py`）、titan007 国际欧赔（竞彩、足彩各一份）、okooo 赛果（内核结算的后备源）；只抓取与解析 | 喂采集层与 `scripts/titan007_closing_backfill.py` |
| 分析投影 | `nutmeg/analytics/`：内核结算（`decision-settle`）时从内核重算预测评分与评分卡等投影，可重算、不是事实源；`nutmeg/storage/duckdb_utils.py` 只放这份 DuckDB 的带锁连接 | `ontology/analytics.duckdb` |
| 内核读侧与写入租约 | `nutmeg/product/`：`repository.py` 给 decision-web 观察台、工作台与 `research` 当日板面的只读查询；`operator_runtime.py` 是内核写入租约（平时共享，`ontology guarded-init` 独占） | 锁文件 `state/ontology-writer.lock` |
| 领域类型 | `nutmeg/domain/`：两个数据类模块（`fixtures.py` 赛程与状态、`zucai.py` 足彩场次），供 `data/api_football.py` 与内核适配器用 | — |
| 共享（各算一份已出过分歧的，只许在这里实现） | `match_results.py`（90' 赛果，唯一来源 `jc-results.json`）`board_rows.py`（每场一行）`faces.py`（面与标签）`bj_time.py`（`BJ`、`today_bj`、`wall_bj`；包内不许无参的 `datetime.now()` / `date.today()`）`files.py`（宽容读 JSON、原子写 `write_text_atomic`、读改写锁 `locked`）`scoreboard.py`（记分牌读改写的唯一入口）`kernel_open.py`（打开内核；读路径不建库、不跑迁移）`tier_edge.py`（档位线与边线读法）、`nutmeg/data/prices.py`（去水；`devig_power` 是偏差修正口径，2026-11-16 起供预筛标定与边线场展示，belief 仍用比例去水）`http.py`（浏览器头与抓取）`sporttery_board.py`（体彩快照的在售 + 业务日遍历与摊平）、`zucai_identity.load_channel_map`（跨渠道对号表唯一读取处） | — |

---

## 2. 每日时序

### 2.1 定时任务

launchd 仓里 **28 份作业定义**（2026-12-30 新增 `jczq.final`，竞彩终审纸面记分，**未装载**，装载要 Jun 当次同意；2026-12-15 新增 `s1.weekly`，系统一每周重训，Jun 当天「每周作业装载」后由协调者装载；2026-12-04 新增 `decision.settle` / `decision.pm`，由 OpenClaw 迁入，见本节末；2026-12-01 新增 `s1.monthly`，Jun 当次要求装载；`jczq.research` / `research-pm` 末尾加局面卡段），其余 **27 个已装载**（2026-12-15 对 `launchctl list` 核过）（`com.nutmeg.agent` 常驻路由与 `com.nutmeg.agent.watchdog` 看门狗 2026-11-30 Jun 当次要求装载，阶段门 A；`com.nutmeg.ontology.snapshot` 内核库每周快照 2026-12-02 Jun「装」后装载，当天试跑一次落盘 124MB）——新作业的装载仍要 Jun 当次同意（plist 单一来源 `ops/launchd/`，装载副本在 `~/Library/LaunchAgents/`）。OpenClaw 不再承担 Nutmeg 定时任务：最后两条确定性任务 2026-12-04 迁入 launchd（`decision.settle` / `decision.pm`，装载与 OpenClaw 停用由 nutmegbot 同一时刻切换），第三条 12:30 D1/D2 补结算退役。

```mermaid
%%{init: {"theme": "base", "themeCSS": ".grid .tick line { stroke: #E2E8F0; } .grid path { stroke: none; } .sectionTitle { font-weight: 600; }", "themeVariables": {"fontSize": "14px", "taskBkgColor": "#F3E8FF", "taskBorderColor": "#9333EA", "doneTaskBkgColor": "#E0F2FE", "doneTaskBorderColor": "#0284C7", "activeTaskBkgColor": "#CCFBF1", "activeTaskBorderColor": "#0D9488", "critBkgColor": "#FFE4E6", "critBorderColor": "#E11D48", "taskTextColor": "#0F172A", "taskTextDarkColor": "#0F172A", "taskTextOutsideColor": "#0F172A", "taskTextLightColor": "#0F172A", "sectionBkgColor": "#F8FAFC", "altSectionBkgColor": "#FFFFFF", "sectionBkgColor2": "#F8FAFC", "gridColor": "#E2E8F0", "titleColor": "#0F172A", "todayLineColor": "transparent"}, "gantt": {"barHeight": 18, "barGap": 6, "topPadding": 40, "leftPadding": 96, "fontSize": 13, "sectionFontSize": 14}}}%%
gantt
  title 每日定时任务（北京时间）
  dateFormat HH:mm
  axisFormat %H:%M
  section 数据
  早盘入板 decision.am（失败 30 分后重试）   :done, a1, 08:00, 20m
  昨日内核结算 decision.settle               :done, a2, 08:10, 10m
  赛果回填                                   :done, a3, 09:30, 10m
  赛果回填 二跑                              :done, a4, 15:30, 10m
  赛程落盘 schedule.fixtures                 :done, a6, 10:05, 5m
  临场刷板 decision.pm（超时 900 秒）         :done, a5, 17:15, 15m
  section 研究与判断
  深研 jczq.research（并集池）               :b1, 10:00, 40m
  午后深研 jczq.research-pm                  :b4, 16:30, 40m
  竞彩终审 jczq.final（未装载）              :b5, 11:15, 15m
  竞彩终审 二跑（未装载）                    :b6, 17:45, 15m
  判决页刷新 主版                            :b2, 12:30, 10m
  判决页刷新 晚版                            :b3, 18:45, 10m
  section 足彩备料
  早备料                                     :done, c1, 11:00, 10m
  午备料                                     :done, c2, 14:00, 10m
  截止前复核                                 :done, c3, 18:30, 10m
  section 面板
  当日报告 v1（带模型解释）                  :active, d1, 12:00, 15m
  当日报告 v2                                :active, d2, 14:20, 10m
  当日报告 v3                                :active, d3, 18:35, 10m
  section 结算与实验
  虚拟规则赛冻结 arena.freeze                :18:40, 5m
  虚拟规则赛结算 arena.settle                :09:50, 5m
  虚拟规则赛结算 二跑                        :15:50, 5m
  结算 day.settle                            :crit, e1, 09:45, 10m
  结算 二跑                                  :crit, e2, 15:45, 10m
  RSI 闭环 9 步                              :crit, e3, 10:45, 30m
```

*图 2　每日定时任务时序（不含每 10 分钟的截止播报、每 15 分钟的足彩首发复核、每小时的义务巡检、每月 1 日的账房月报、每周一的死代码周报与常驻的页面服务）。*

| 定时器 | 时刻 | 命令 | 喂给谁 | 断流后果 |
|---|---|---|---|---|
| `decision.am` | 08:00（失败等 30 分重试） | `nutmeg_scheduler_ops.py run-strict --stage am` → `decision-am` | 内核板面、深研、RSI 义务排程 | 当天没有板面；体彩**一场都没开售**（含完全为空）记为合法空盘 |
| `decision.settle`（2026-12-04 由 OpenClaw 迁入） | 08:10 | `ops-run decision.settle` → `decision-settle --run-date <昨日> --no-dry-run --format json` → `nutmeg_scheduler_ops.py build-context` | 内核 reconcile → calibrate → 复盘报告；分析投影（`analytics.duckdb`）重算；当日 `scheduler-context.json` | 昨日内核账未结（09:45 `day.settle` 只结实票，不替它）；当日板面上下文停在 08:00 那一份 |
| `jczq.results-backfill` | 09:30 / 15:30 | `scripts/jczq_result_backfill.py` | `jc-results.json` → 结算、语料、夜账 | 结算与语料停在旧日期（lag>2 天退出 2） |
| `day.settle` | 09:45 / 15:45 | `day run --job results` + `--job settle` | 实票结算、记分牌复盘编码、处方预测记账、人群线索结算（`crowd settle --pending`）、赛后画像（回看三天的竞彩日与刚开奖的足彩期，2026-12-15 起，见 RUNBOOK B10p）；系统一每期对照记录 `s1/issues/<期>`（开奖了没记的期，只增，影子）；09:45 时 jc-results 常未封存，15:45 赛果到了结算段重跑（2026-10-08 起） | 昨日票未结、账房缺数 |
| `jczq.research` | 10:00 | `decision-am` → `research run` → `research refresh`（末尾一步：系统一盲看第一印象 `fi-*.json`，F30，2026-12-22，影子；`research run` 有新研究落盘时自带的刷新也跑）→ `research situations --day`（系统一局面卡，影子；2026-12-01） | 研究文件、Read、内核 revision、足彩自动 legs-base、`situ-*.json` | 判断层零产出；空盘日两步自动跳过；局面卡缺当天份 |
| `schedule.fixtures` | 10:05 | `load fetch-schedule --back 1 --ahead 1` | `schedule/apifootball/<日>.json`（API-Football 全联赛日程）；同一条命令另取未来 10 天的 ESPN 赛程 → `schedule/espn-ahead/<取数日>.json`（2026-12-28 起），只喂损耗台账的「下一场」→ 损耗台账的休息天数、六条件④机械判 | 台账覆盖变窄，休息天数缺或标「?」 |
| `decision.pm`（2026-12-04 由 OpenClaw 迁入） | 17:15（超时 900 秒，`scripts/with_timeout.pl`） | `nutmeg_scheduler_ops.py run-strict --stage am`（与 08:00 同一条，合并不覆盖） | 午后开售与加场的场上板、赔率快照刷新；18:45 晚版判决页、路由的加场研究 | 17:15 之后上板的场没有板面行，晚版判决页与研究看不到它们 |
| `jczq.research-pm` | 16:30 | `research run` → `research refresh`（末尾补第一印象，F30）→ `research situations --day` | 上午没赶上的场（午后开售、加场）的研究文件与 Read；晚版判决页；局面卡补齐 | 这些场停在 `price_only`，晚版判决页没有它们的研究 |
| `jczq.final`（2026-12-30 入库，**未装载**） | 11:15 / 17:45 | `research jczq-final --day <今日>`：足彩之外、有赛前研究的竞彩场，一次起一个 Fable 5.2 会话写整套终审（最多 14 场；开球不到 75 分钟的不起；起会话前读额度，Fable 那条 ≥85% 或读不出就不起） | `jczq/daily/<日>/jfinal-<场次>.json`（只写一次）、同目录 `jfinal-runs.jsonl` 与 `jfinal-runs/`；只喂 F36，不进判决页、票面和账 | 当次各场记缺、不补，F36 晚到门槛；别的都不受影响 |
| `rsi.loop` | 10:45 | `rsi loop`（9 步，见 5.3；结账/判决含已签字的 CR 人群假说） | 实验结账、因子提案、实力指数、语料 | 判决与提案停在前一天 |
| `zucai.prep-morning` / `prep` / `prep-revision` | 11:00 / 14:00 / 18:30 | `zucai-prep --slot … --dispatch-telegram` | 足彩期次、store-ids、位移复核；`after_prep` 末尾 `crowd fetch` + `crowd scan`（人群层快照与线索）；**截止日**再接 `research fact-check --issue`（承重事实独立核验，2026-11-16，只核可单选档 A/B/b，约 $1.3/期） | 足彩样本池与初稿没有输入 |
| `day.brief` | 12:00 / 14:20 / 18:35 | `day run --job brief`（12:00 带模型解释）+ `day publish` | 当日报告、会话入口、站点、足彩初稿自动重建 | `/today` 会话入口与 `/day` 页读到旧报告 |
| `day.verdict` | 12:30 / 18:45 | `research refresh` + `research verdict` | 判决参考页 | 人工裁决看旧页 |
| `zucai.lineups` | 每 15 分 | `zucai-lineup-watch`（末尾 `s1_check.refresh`：没开球的场局面卡 / 类型卡不是现行就重出，2026-12-15，影子） | Jun（Telegram）：票内场首发与研究相反、停售前 30 / 10 分仍无实票、18:30 票内场位移 ≥3pp；状态 `zucai/<期>-lineup-watch.json` | 首发复核与停售倒计时没人推（26150 复发）；名单来源自 2026-11-23 起按 `data/lineup_sources.py` 的顺序：欧足联（欧战）→ 公开赛事接口 → API-Football |
| `day.broadcast` | 每 10 分 | `day run --job broadcast` | Jun（Telegram） | 截止无人提醒（26130 复发） |
| `rsi.sweep` | 每小时 :00 | `rsi sweep` | F5 / F9 / R0 / R1 的前瞻观察义务；JQ1 进球彩纸面票（2026-12-15：`jqc paper --day`，先结已开奖的、再给当天停售的在售期出 R2/R2E/E2 三张，四场体彩价不齐就延到下一小时；2026-12-16 修订：到了本来要记缺票的那一次，缺体彩价的场用国际盘补价（titan007 胜平负共识 + ESPN 上 DraftKings 一条半球大小线，`jqc_intl`），补不齐才缺票，票上 `pricing` 记全体彩价 / 含补价；落 `jqc/paper/`，不进 `betslips.jsonl`）；BQ1 半全场纸面票（登记后才跑：`bqc paper --day`，同一做法，价不齐记缺、不补价，落 `bqc/paper/`） | 加场日义务过期成缺口，不能回补；JQ1 该期无票（缺口） |
| `arena.freeze` | 18:40 | `arena freeze` | 虚拟规则赛当日虚拟票与随机地板（`jczq/arena/`） | 当天没有虚拟票，不补；不进净值 |
| `arena.settle` | 09:50 / 15:50 | `arena settle` + `arena board` | 虚拟票结算、当月榜单 `jczq/arena/board-<月>.md` | 榜单停在旧日期；不进净值 |
| `account.month` | 每月 1 日 16:10 | `account month --previous --write` | 账房月报 | 月报缺席（可手跑） |
| `s1.monthly` | 每月 1 日 10:20（2026-12-01） | `s1_scores.py` → `decision_samples_build.py` → `research s1-fit --cutoff <本月 1 日> --skip-existing` → `research s1-monthly --month <上月>` | 系统一工作版：样本表、局面校准模型 `models/s1-situ-<日>/`、月报与风格台账 `s1/monthly/<月>/`（10:45 rsi loop 提交样本表） | 局面卡沿用上月模型；月报缺席（可手跑） |
| `s1.weekly` | 每周一 11:30（2026-12-15，Jun 当天要求装载） | `s1_scores.py` → `decision_samples_build.py` → `research s1-weekly`（本周一截止拟合 `s1-situ-<本周一>`、跳过已存在；上一周样本外读数 `s1/weekly/<上周一>/`；学习曲线与新旧口径 `s1/curve/<本周一>/`） | 系统一工作版：每周新模型（局面卡自动取截止日 ≤ 当天的最新一份）、周报、学习曲线 | 局面卡沿用上一份模型；周报与曲线缺席（可手跑） |
| `ops.deadcode` | 每周一 09:20 | `python scripts/deadcode_report.py` → `analytics/deadcode/<日>.md` | 工程（`ops-status` 待办行） | 死代码又会攒到上千行才被看见（可手跑） |
| `decision.web` | 常驻（KeepAlive，2026-10-13 起） | `decision-web --host 0.0.0.0 --port 8787`（2026-10-30 起对校园网开放，非本机访问先过密码页） | `/observe` `/betslips` `/day` `/verdict` `/runs` `/issue/{期}` 页面（期页数据 `/api/issue/{期}`、点格即审 `/api/precheck`） | 页面不可达；此前手工进程 10-08 起跑了 5 天旧代码 |
| `agent`（2026-11-30 装载） | 常驻（KeepAlive；每 30 秒一轮） | `agent run`：内核桥 → 业务日历定时器 → 新事件过规则 → 起白名单作业（`ops-run agent.<规则>`）/ 推需要你动作的 → 收作业结局 → 写心跳 `agent/heartbeat.json` | 研究、刷新与初稿、核验提前到事件发生时 | 回到只有固定钟点；cron 作业照跑（路由与 cron 的动作都幂等） |
| `agent.watchdog`（2026-11-30 装载） | 每 30 分 | `ops-run agent.watchdog` → `agent watchdog` | Jun（Telegram：时限失守、路由心跳断、作业连续失败、钱包对不上、周一待签清单） | 没人提醒时限失守与路由断线；不影响任何数据 |
| `ontology.snapshot`（2026-12-02 装载） | 每周一 04:30 | `ops-run ontology.snapshot` → `ontology snapshot`：内核库在线备份到 `archive/ontology-snapshots/`，查完整性，留最近 6 份 | 本机是内核库唯一的副本 | 只剩迁移前手工留的快照（2026-11-19 时最近一份是 10-19） |

> **作业包装（2026-10-13）**：decision.settle / settle / research / research-pm / verdict / brief / loop / sweep / backfill / prep ×3 / lineups / schedule.fixtures / arena.freeze / arena.settle（agent.watchdog、s1.monthly、jczq.final 同）经 `nutmeg ops-run <label> <段>…` 逐段执行并记 `logs/runs.jsonl`（每段 ts / exit / secs / tail），任一段失败整条作业退出 1 且末行 `NUTMEG_FAILED … step=i/n` 带时间戳；`ops-status` 在该行下列出失败段。此前 plist 用 `;` 串联，只有末段退出码进 launchctl（10-12 `results` 段两次 exit 1 被 `settle` 的 0 盖住）。不走 `ops-run` 的：`decision.am` 与 `decision.pm`（`run-strict` 自己判结构化失败）、`day.broadcast`、`account.month`、`ops.deadcode` 与常驻的 `decision.web`、`agent`。

**OpenClaw 已不承担定时任务**（2026-12-04 Jun 定）：2026-10-01 起只保留的三条确定性任务里，08:10 `decision-settle` 昨日内核结算 + `build-context` 迁为 `com.nutmeg.decision.settle`，17:15 `run-strict --stage am` 临场刷板迁为 `com.nutmeg.decision.pm`（命令照搬，只换宿主；OpenClaw 上的 900 秒超时由 `scripts/with_timeout.pl` 接手）；12:30 D1/D2 补结算（只做预演）+ `build-context` 退役，不迁。`ops-status` 的「OpenClaw 定时任务」一栏仍照读 OpenClaw 库，切换后应为空。

> [!NOTE]
> **已退役**：OpenClaw 12:30 D1/D2 补结算（2026-12-04，只做预演，不迁 launchd）；`zucai.f2-observe`（2026-10-02，随 F2 退役，见 5.2）；OpenClaw 收盘、每日最终决策、早间复盘对齐、最终决策补跑、收盘前闸门（2026-10-01 停用、2026-10-09 删除，定义备份在 `.nutmeg-data/backups/openclaw-cron-disabled-nutmeg-2026-10-09.json`；真票路径改为 preview → 500 app → register）。

### 2.2 高频任务的设计

| 任务 | 出身 | 设计 | 现状 |
|---|---|---|---|
| 截止播报（每 10 分） | 26130 等裁决等到停售，全天工作变成没买 | 扫「待人决定」，截止前 30 / 10 分钟各发一条，同截止合并，已发不重发 | 2026-10-02 换内容：只提醒「足彩停售前仍无登记实票」与「竞彩预审过方案却未登记」，每次播报现算 |
| RSI 义务巡检（每小时） | 每场观察义务必须在开球前完成；17:15 加场的比赛固定时刻作业覆盖不到 | 跑到期义务的观察仪，过期不回补 | 必须保留；空跑成本几秒 |
| 让球线观察（每 15 分） | F2 预注册：每期最早开球前一个窗口内录让球线 | 运行时判断窗口 | 已退役：冻结窗口内主档样本到不了 n_min，26131 起观察单为空 |

### 2.3 人在哪里介入

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "14px", "actorBkg": "#EEF2FF", "actorBorder": "#4F46E5", "actorTextColor": "#1E1B4B", "actorLineColor": "#A5B4FC", "signalColor": "#334155", "signalTextColor": "#0F172A", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#78350F", "sequenceNumberColor": "#FFFFFF", "activationBkgColor": "#E0F2FE"}, "sequence": {"actorMargin": 80, "messageMargin": 30, "noteMargin": 10, "mirrorActors": false}}}%%
sequenceDiagram
  autonumber
  participant M as 机器
  participant J as Jun
  participant A as 500 app
  M->>J: 12:00 当日报告 / 12:30 判决页（初判包 · 足彩初稿 · 账房行）
  J->>M: 出方案或改初稿
  M->>J: betslip preview 审票（V1/V2 否决 · V3 警告 · 对照初稿 · 刹车行）
  Note over M,J: 有否决就改票后再审；坚持原票可以登记（登记是事实）
  M-->>J: 截止前 30 / 10 分仍未登记 → Telegram 提醒
  J->>A: 下单
  J->>M: betslip register（偏离初稿带理由 + 可证伪预测）
  Note over M: 次日 09:45 结算 · 复盘编码 · 记分牌
  M->>J: 每月 1 日 账房月报
```

*图 3　人机分工的一天：机器给判断与审票，人决定买什么。*

### 2.4 事件层与线程（类 Super-agent，2026-11-17 起）

设计 `docs/superpowers/specs/2026-11-16-nutmeg-super-agent-design.md`，总规划与逐阶段计划 `docs/superpowers/plans/2026-11-17-super-agent-*.md`。目标是把「定时作业 + 人起会话」改成「业务事件驱动 + 一处看全所有在跑的事」；定位不变——机器管什么时候做什么、谁在等什么，不管买什么。

| 部件 | 位置 | 做什么 |
|---|---|---|
| 事件账 | `nutmeg/agent/events.py` → `.nutmeg-data/agent/events.db` | 一件发生了的事一行（`topic` 必须登记，`nutmeg agent topics`）；去重键让同一件事只记一次；消费者各记游标。写入是旁路：失败只在 stderr 打一行，不影响主任务 |
| 十个接缝 | `nutmeg/agent/emitters.py`（调用处各一行） | ops-run 每段、足彩备料落盘、研究落盘、承重事实核验、审票预审、实票登记、提案账、官方奖金新出、官方赛果、Telegram 推送 |
| 内核桥 | `nutmeg/agent/bridge.py` | 内核 outbox 只读转入实验结账 / 判决 / 部署、判读写入、赛果写入；不走工作单元、不跑迁移、不回灌历史、不转历史回放 |
| 线程状态卡 | `nutmeg/agent/cards.py` | 从权威文件推出（不从事件账推）：足彩期次（备料→研究→核验→分析包→停售→赛果→官方奖金→结账→复盘，带「谁在等」；「结账」2026-11-20 加：记分牌里有这一期的票行且每张实购票都有派奖数字，没买的期编码后算已结，`cards.zucai_settled` 卡与看门狗共用）、竞彩日（截止＝当日最后一场开球；判决页 ✓＝页面不早于最新一份研究原件）、待签、钱包、运维；2026-11-19 补齐设计里的另外三类——实票 `slip:<id>`、实验 `exp:<id>`、竞赛 `arena:<日>`，`agent brief` 里实票与实验各聚合成一张（`slips`、`exps`）；`cards.brief` 是 CLI、总台页、分诊共用的一处；读卡全程只读 |

线程键：`zucai:<期>`、`jczq:<日>`、`exp:<实验>`、`match:<内核 match_id>`、`wallet:<月>`、`inbox`、`ops`、`notify`、`chat`（Jun 的自由文本，S4）。命令：`nutmeg agent brief`（所有在跑的线程）、`agent card <线程> [--json]`、`agent timeline <线程>`、`agent sync`、`agent topics`。

**路由（S2，2026-11-17，`nutmeg/agent/calendar.py` `rules.py` `jobs.py` `router.py`）**：业务日历从期次截止时刻排定时器（截止前 10 小时核验、前 3 小时临近截止，每个只响一次）；规则是纯函数「事件 × 状态卡 → 动作」，动作只有两种——起白名单作业（只许 `research run/refresh/fact-check/verdict`、`judgment brief`、`zucai-official --issue`、`retro encode`，后三类整条命令精确匹配，进测试）或推一条需要你动作的消息；作业表同键只做一次、经 `ops-run agent.<规则>` 跑、逐段进运行账；常驻 `nutmeg agent run`（单实例锁、心跳、第一次不重放历史、`--dry-run` 什么都不写）。现有 cron 全部保留作兜底；`research fact-check` 按期次加排他锁，两边同时起也不重复付费。规则：备料落盘且离停售 ≤36 小时 → 研究；研究齐 → 刷新判读并出初稿；截止前 10 小时或之后晚到的研究 → 核验；离停售 ≤6 小时锚方有反证 → 推；官方奖金出了、复盘没写 → 推；看门狗说研究 / 核验没齐 → 重试一次。**全泳道（2026-11-19）**加三条：竞彩板面入库且研究没齐 → 研究（每小时最多一次）；路由起的竞彩研究跑完 → 刷新并出判决页；足彩官方奖金入库且已停售 → 官方赛果入库 + 复盘编码（任九单注只读官方奖金缓存；这是第一条会写记分牌的规则）。规则表、不加的候选与并存时的重复执行分析在 `plans/2026-11-19-super-agent-completion.md` 第三节。

**看门狗、钱包、周决定清单、线程页（S3；线程页 2026-11-19 并入总台 `/`）**：`nutmeg agent watchdog` 只观察、记 `watchdog.alert`、推需要你动作的（时限分档：研究前 10 小时记账重试、前 6 小时推；核验前 6 小时记账重试、前 3 小时推；分析包前 6 小时推；路由心跳断、同一作业当天 ≥2 段失败、作业跑 >2 小时、钱包对不上；**结账迟到**（2026-11-20）：官方奖金进缓存 1 小时后记分牌仍没结 → 记账、路由把结账那一对命令重试一次，开奖日次日 09:00 后且重试也有过机会仍没结 → 推；周一 09:00 后推一次待签清单 `proposals.digest`，`nutmeg inbox digest` 随时看）。钱包：`nutmeg wallet snapshot --balance <元>` 记你报的 500 app 余额（同时记下当时账上与待结的实购票），`wallet status` 按「上次余额 − 新登记注金 + 结掉的派奖」对账、只提示不改账，泳道表来自 `account.slip_book / lane_ledger`（与待结账同口径，arena 永远 ¥0）。decision-web `/agent` 一线程一卡、时间线按需读。门 B 的周读数：`nutmeg agent metrics [--weeks N]`（心跳缺口、时限失守、重复副作用、日均推送，只读；误报与「可避免」要人看）。

**慢路径（S4，默认关闭）**：`nutmeg/agent/triage.py` 是一次性分诊员，路由按事件起 `agent triage --seq N`。它只处理 Jun 的自由文本（`agent say`）、离停售还远的锚方反证、看门狗的作业卡住 / 研究迟到；一批最多 8 条，合成一次无工具的 sonnet 调用（`claude_models.run_claude_checked`：不连 MCP、不留会话、不读设置、`--json-schema` 封闭输出、每次 ≤$0.30；环境里有按量 API key 就拒调）；结论只有回答 / 派白名单动作 / 起草提案（每天 ≤1 条，到期不做）/ 不管，越界的输出一律当「不管」。派发 `nutmeg/agent/dispatch.py` 只收「动词 + 线程」（`research-run` / `refresh` / `fact-check` × `zucai:<期>`），argv 与作业键跟路由规则同源（`rules.job_key`），只写 `agent.dispatch.requested`，路由的 `dispatch_requested` 规则复核后才起作业；派发每个北京日最多 4 条（所有来源合计）；重研不在白名单。预算 `nutmeg/agent/budget.py`：日 20 次、时 6 次、$3（调用前计数）；登录失效或额度用尽（分诊自己的调用、当天 ops-run 失败段、通知账的 `ops.claude-auth`）时只走规则、按卡兜底，运维卡显示「慢路径 降级中」。开关 `nutmeg/agent/slow.py`（`agent/slow.json`，缺失＝关闭）：开启只认 `agent slow propose` 专门起草、Jun 本人签过、ref 与这次 mode / 分类 / 影子逐字相同的提案，范围不能比提案宽；关着时 `agent triage` 拒跑（没有绕过开关的旗标）、`agent dispatch` 只能 `--dry-run`。前台路由技能 `.agents/skills/nutmeg-front-desk/SKILL.md`（nutmegbot / Claude Code / Codex 共用）。命令：`agent say / dispatch / triage / replies / budget / slow status|propose|enable|disable|resume`。

**分析包起草员（S5.1，默认关闭）**：`nutmeg/agent/workers/`，开关 `NUTMEG_AGENT_PACKET_DRAFTER=off|shadow|live`（默认 off，开启由 Jun 本人改 `.env`）。为一期足彩起草 A 三屏，**只写** `zucai/drafts/<期>/<run_id>/`（`<期>-packet.json/md`、§1c/§1d/§1e 产物、`manifest.json`、`calls.jsonl`、`check.json`），永不写 live 包 `zucai/<期>-packet.md/json`、不推送、不进提案收件箱。确定性的格全由代码算（`packet_defaults`：边线降档、默认动作、④ 机械判只降不升、板型与规则 a、主形 / 替代 / 丢光C）；模型只写逐场散文与条件逐条标记（14 次）和一次组合散文，走闭合调用 `claude_models.run_claude_closed`（S4 `run_claude_checked` 加 `--tools ""`、`--safe-mode`、`--no-session-persistence`、`--json-schema`、`--max-budget-usd`、清会话变量）。§0/§1c-e 只原样抄沙盒核实过只读的命令（证据 `docs/superpowers/evidence/2026-11-17-s5-section-readonly.md`）。shadow：停售前对谁都不可见（卡片、看门狗不显示；`packet drafts` 只列状态，`--reveal` 作废盲测并记事件），停售后 `packet draft-stats` 算盲测一致率（Wilson）与按赛果的人改对 / 人改错；live：状态卡「分析包」一步与看门狗 `packet_late` 文案带草稿。转正 `nutmeg packet promote` 只给人用、永不进路由白名单：原子创建（live 包已存在即拒，会话的包永不被覆盖）、输入已变即拒、shadow 停售前即拒，写出处 `drafted_by / promoted_at`（`packet_doc.provenance`，选择账按出处分层）。预算走 S4 预算的车道 `packet_draft`（单期最坏 19 次 / $13.2 占位、实测回填；跨车道日总 60 次 / $35、周总 200 次 / $100，分诊也计入）；登录失效或额度用尽沿用 S4 的降级，所有车道停。开关 off 时没有任何真调用入口：路由规则 `draft_packet_when_ready` 与停售前 9 小时定时器 `packet_draft_due` 不注册，`packet draft` 退 2（`--manual` 也一样，只能 `--dry-run`），`run()` 不注入调用时现读开关、默认调用每次调用前再读一次。开着时路由 argv 精确匹配 `ARG_SCHEMA`（不带 `--manual / --mode`），`--manual` 真调用另要 `--confirm-usd ≥ 最坏成本`。`judgment packet-check --draft <草稿目录>` 严格模式（起草产物只在草稿目录找，另查 §1b 缺 flow）。

**竞足竞赛赛季闸门（S5 P0）**：`nutmeg/decision/arena/seasons.py` 登记已开赛季；`arena admit / init` 在已有冻结日的赛季一律拒绝（不许赛季中途插队，含默认 S1），非 S1 等 season.py；`arena freeze` 只给登记过且未被新季接替的赛季出票（越界规则记 `gated`）。S1 现役行为不变。S5.2 混合投注探索员暂缓。

**装载状态**：`com.nutmeg.agent` 与 `com.nutmeg.agent.watchdog` **2026-11-30 装载**（阶段门 A：事件账记全 26174 一期 + Jun 当次「门A要装载」）。门 B 的两周从 11-30 起算，最早 2026-12-14，每周读 `nutmeg agent metrics`；首周读数与两条要人看的在 `docs/superpowers/plans/2026-11-17-super-agent-roadmap.md`「门 B 周读数」。S4 慢路径与 S5 执行者默认关闭，门 B 后由 Jun 打开。

---

## 3. 判断层

### 3.1 判断的宪法（strength-v2 + rubric，现役 r3、问题表沿用 r1）

- **第一序·强弱天平**：判断目标是两队本场的最终强度对比（阵容、本场状态、风格对位、战术剧本、弱势方取胜路径、事件分级）。
- **赔率是噪声识别器**：与价格不一致时必须回答「市场看到了什么我没看到」。
- **第二序·P 定结构**：预算外生，帽内按判断概率定结构；EV 不入决策层（审票的 V1 是风控否决，不是选票目标）。
- **判断契约（rubric r1，2026-10-02）**：程度不再手写 pp。研究层对 **15 项**类型化问题逐项给「成立概率 + 来源 + 采集时间」，pp＝项目上限×概率由代码派生，上限只许从逐项结账往下调或退役。**现役 r3（2026-10-20）11 项上限已全部按逐项结账退役，没有拨动项，belief＝市场**（r2 退 10 项、r3 退 `F_suspension`，§5.4）；问题表仍是 r1 原表。

### 3.2 研究到 Read 的数据流

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "16px", "lineColor": "#64748B", "clusterBkg": "#FBFCFE", "clusterBorder": "#CBD5E1", "edgeLabelBackground": "#FFFFFF", "primaryTextColor": "#0F172A"}, "flowchart": {"curve": "basis", "padding": 12, "nodeSpacing": 30, "rankSpacing": 42}}}%%
flowchart TB
  subgraph R1["① 研究"]
    direction LR
    A["样本池<br/>足彩在售期 ∪ 竞彩全板<br/>预算 10000 场/日"] --> B["深研分析员 A<br/>claude -p"] --> C["研究 JSON<br/>强弱天平 · stance<br/>rubric r1"] --> D{{"校验 _validate<br/>结构性错误 → 拒收重试"}}
  end
  subgraph R2["② 派生"]
    direction LR
    E["validate_rubric<br/>无来源 / 晚于开球<br/>→ 强制弃权"] --> F["rubric_to_tilt<br/>无事实 / 均势 → 归零<br/>已定价减半 · ≤15pp"] --> G["stance.tilt 派生<br/>手写值留作<br/>tilt_declared"] --> H["apply_tilt<br/>锚层证据<br/>开球后作废"]
  end
  subgraph R3["③ 写回"]
    direction LR
    I["Read<br/>belief · stance<br/>rubric 视图"] --> J[("内核 forecast revision<br/>kind · board_key<br/>judgment_json")] --> K["judgment project<br/>投影覆盖 reads.json"]
    N["research override<br/>--items-json + --reason"] --> J
  end
  subgraph R4["④ 两读"]
    direction LR
    L["读者 B<br/>haiku · 只读证据层"] --> M["侧车<br/>rubric-&lt;code&gt;.json"] --> KK["逐项一致性 κ<br/>K1 结账"]
  end
  R1 -->|"rubric 缺失或写错<br/>软化为弃权 · 永不拒收"| R2
  R2 --> R3
  R3 ~~~ R4
  R1 -.->|"同一份研究"| R4

  classDef jud fill:#F3E8FF,stroke:#9333EA,color:#3B0764
  classDef warn fill:#FEE2E2,stroke:#DC2626,color:#7F1D1D
  classDef store fill:#EEF2FF,stroke:#4F46E5,color:#1E1B4B
  classDef out fill:#CCFBF1,stroke:#0D9488,color:#134E4A
  class A,B,C,E,F,G,H,I,N,L,M,KK jud
  class D warn
  class J store
  class K out
```

*图 4　研究到 Read：rubric 答案经协议级聚合派生拨动，Read 写回内核后投影成唯一事实。*

1. **样本池**（并集池，Jun 2026-09-27）：足彩在售期的场次优先，加上竞彩全板；未开球场次的 Read 自动交本体。
2. **研究契约**：`research_prompt.RESEARCH_JSON_CONTRACT` + `rubric_contract()`（问题表由 `rubric_items.question_table()` 生成，契约与代码不会漂移）+ 分析员定义 `.claude/agents/jczq-match-analyst.md`。**研究引用制 + 覆盖门（2026-10-27，`research_sources.py`）**：来源＝URL+原句，`sources_consulted` 列实际打开过的页；`research run` 落盘前回抓（`--no-probe` 关）并写 `evidence_sources`；`coverage` 三条（事实 7 题答齐 / 搜过反例 / ≥3 URL ≥2 站点）算 `converged` 与 `stop_reason`，未收敛只标 ◇。入库桥三个只警告的码；日报「研究成本」行报「带 URL n/m、收敛 k/m、均轮数」。**原句在页核验（2026-11-16，只记录）**：落盘前把 `URL ｜ 原句` 的原句与页面正文比对（在页 / 不在页 / 读不出，写 `evidence_sources.quotes`），另记荐彩赔率页个数 `tipster_urls` 与遥测 `web_searches`（WebSearch 次数，取自 `modelUsage.*.webSearchRequests`）；日报同一行追加「原句在页 f/c、荐彩赔率页 t/u、⚠️未检索 k 场」。**§1c 反证矩阵**（`counter_matrix.py`，`judgment counter-matrix --issue`）：ACH-lite，由研究 JSON 派生、同号证据不显示、不出概率。
3. **rubric r1 问题表**：事实层 7 项（主 / 客缺阵官宣、停赛、轮换、门将、场地、其他）；结构层 6 项（锚方、中轴完整、弱方路径、平局模态、翻车候选、死面）；价格层 2 项（市场读法、事实已定价）。全文与上限见 RULEBOOK「九」或 `nutmeg rubric items`。
4. **永不因 rubric 拒收**：漏写＝全部弃权（`rubric_missing`），不合法选项改弃权（`rubric_notes`）。
5. **改判**：有 rubric 的研究，改判必须落到项并给封闭理由（新官宣信息 / 证据层级不够 / 已被价格吸收 / 研究自相矛盾 / 回市场），tilt 从合并后的 rubric 重新派生；改判账在判决页按理由分层。
6. **判断唯一事实**：Read 自报 `kind / board_key / code`，内核每个序列取最高 revision 投影回 `reads.json`；自动通路不再经过手工 `decision-read`（命令仍注册，只作手工落 Read 的备用口，退役待 10-08 §7 手工足彩通路一并裁）。
7. **两读**：读者 B 只读分析员写下的证据层，逐项作答；κ<0.4 的项要重写或删；B 的整体概率只记账（F9 已证 LLM 整体概率≈市场）。研究一落盘（`research run` 写出新研究、12:30/18:45 `research refresh`）就对还没开球、还没有侧车的研究补读（`rubric read --pending`，2026-10-05），侧车才是前瞻的、简报才有两读 κ；10:45 闭环的补读只兜底。**2026-11-13 起抽样**：约一成、每周约 20 场，去留按「日目录/文件名」哈希定（`rubric_reader.in_sample`），`rubric read --all` 逐份都读。

### 3.3 足彩泳道的 legs-base 与机器初稿

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "16px", "lineColor": "#64748B", "clusterBkg": "#FBFCFE", "clusterBorder": "#CBD5E1", "edgeLabelBackground": "#FFFFFF", "primaryTextColor": "#0F172A"}, "flowchart": {"curve": "basis", "padding": 12, "nodeSpacing": 30, "rankSpacing": 42}}}%%
flowchart TB
  subgraph IN["输入"]
    direction LR
    P["zucai-prep 备料<br/>期次 · store-ids（含 fair）"] ~~~ R["研究 &lt;期&gt;-research-mN<br/>或映射到的竞彩研究"] ~~~ J1["主循环 judgment-v1<br/>可选 · 永远优先"]
  end
  IN --> Q["并集池刷新<br/>pool.refresh_day"]
  Q --> S[("&lt;期&gt;-reads.json<br/>→ 内核")]
  Q --> T[("&lt;期&gt;-legs-base.json<br/>自动版 · 不覆盖手工版")]
  subgraph DR["机器初稿"]
    direction LR
    U["zucai_draft 处方忠实<br/>只丢场不降档<br/>刹车档 · max-P 对照"] --> V["审票<br/>V1 回报 = 市场口径<br/>× 判断溢价<br/>V2 与已购票共享裸单"] --> W["&lt;期&gt;-draft.md<br/>当日报告 · 判决页"]
  end
  T --> DR

  classDef ing fill:#E0F2FE,stroke:#0284C7,color:#0C4A6E
  classDef jud fill:#F3E8FF,stroke:#9333EA,color:#3B0764
  classDef store fill:#EEF2FF,stroke:#4F46E5,color:#1E1B4B
  classDef out fill:#CCFBF1,stroke:#0D9488,color:#134E4A
  classDef hum fill:#FEF3C7,stroke:#D97706,color:#78350F
  class P ing
  class R,J1,Q jud
  class S,T store
  class U,W out
  class V hum
```

*图 5　足彩泳道：备料与研究自动汇成 legs-base，机器初稿自己先过审票。*

- **刷新互斥与原子写（2026-11-20）**：`pool.refresh_day` 整段包在 `<数据根>/state/research-refresh.lock` 的排他 flock 里（后到的等前一轮跑完，最长 300 秒，超时退 1；进程退出自动放锁），刷新路径上写的每个文件都是同目录临时文件写完再换名（`research_ledger._atomic_text_write` 一处，测试用语法树守卫钉住）。读者 B 的补读在锁外。
- **进球分布展示（2026-11-20，只展示）**：`nutmeg/decision/goals_view.py` 把市场已有的价格折成每队进球四格 0/1/2/3+、总进球八档与最可能的「主·客」格组合（从 `dcfit` 联合比分矩阵折，不两队相乘；总进球盘去水 `goals_view.ttg_fair` 一处，`zucai_prep` 与 `jczq_combos` 共用）。命令 `nutmeg goals --issue <期> | --day <日>` 是分析包取数的唯一出处；另落在足彩备料简报、分析包 §1 附表（自 26166 之后的下一期起）、`/jczq` 页抽屉、判决页。没有体彩总进球盘口的场整行「—」。不进档位、条件、审票、否决与任何排序——预筛三路（`experiments/prescreen/2026-11-20-goals-*`）都没过门槛，所以不建出票用的总进球模型。
- **总进球腿的预审提醒（2026-11-20，只提醒）**：`nutmeg/decision/ttg_pricing.py`，票里有 `ttg` 腿时 `precheck` 的 `reminders` 多几行——所选档的历史回报（`jc-history` 现算）、这场八档合计抽水对同场胜平负、多条总进球腿串关的回报乘积。V1 / V2 不变；V1 对总进球腿因缺去水分布记「未检」并放行，这一点未改（要改属规则变更）。
- **终审（26187 起，2026-12-19）**：A 三屏之后、B 桥之前，由单独的终审会话按固定清单（T1 逐场标记、T2 Jun 胆表读法、T3 C/D 档补面、T4 叙事与一致性、T5 人裁清单、独立子 agent 反方复核、T6 胜负彩一张、T7 任九 1–2 张、T8 进球彩只出分析）写旁车 `final` 与留痕 `<期>-final-review.md`；出包会话另写一份独立第二读，不写旁车 `final`；终审写完自己的 T1–T4 才打开第二读，两读不同的格进人裁清单；`final_review.py` 管契约、机械冲突扫描（`judgment final-scan`）、注数金额现算、翻车面新规则（对手抓不住→平，写包阶段落，研究原件不动）、本地决策模型三组合信号（局面模型的热门胜与平；新目标「热门不胜时开平」`s1_calib.upset_draw` 从 12-21 周重训起）与计数（`final.*`、`flip_rule.*`）；`packet_final.py` 把「终审定稿」「人裁清单」排在首页推荐票的位置。预算同日换新口径：胜负彩一张 ≤¥512、任九合计 ≤¥512、一期最多 3 张合计 ≤¥1,024（`renjiu_cap_check`、`tickets_per_issue`、常设定额）。设计稿 `docs/superpowers/specs/2026-12-19-final-review-design.md`。同日第二段：复盘 §5「终审逐步」表 `judgment final-retro`（`final_retro.py`）；「对手能不能抓」逐条判据只展示（回测 11 把尺子统计上分不开，机械口径不换）；终审标记进样本表（`sample_marks`，候选标签 `s1_situations.FINAL_CANDIDATES` 不进重训）；进球彩 26188 起逐队倾向（`jqc_team_errors`）。同日初稿 D0 只写一次：研究齐后第一次落盘的初稿另存 `<期>-draft-d0.json`（`decision/draft_d0.py`，独占创建），`draft.json` 照旧随输入滚动；终审、`final-scan`、`final-retro`、包 ② 读 D0，两版不同时并排显示最新版并多一条机械冲突；S2、`shape.d0`、选择账与 gym 的口径不变。2026-12-22（26189 起）：终审对票面每条双写 `final.doubles`（排掉的面与依据类别、第二面活不活）与 `final.cut_order`（收单顺序，第二面最不活的先收），「没有具体依据」的格进人裁清单（`source: 排面无据`、理由与洞面、不许代裁），帽逼单改在页面「收单顺序」小表标明（`decision/double_basis.py`）。
- **自动 legs-base（2026-10-02）**：并集池刷新时为截止当天的期次自动建 legs-base（判断来源与 Read 相同，研究的结构字段与 rubric 经 `research_intake` 转录）；没有 `auto` 标记的手工版一律不动。
- **初稿规则**：处方面集合装进帽，任九 14 选 9 只丢场不降档；装不下才降档，每步砍票内判断概率最低的面并写出。
- **奖金模型**（`scripts/zucai_prize_model.py`）：log(奖金) = a + b·S（S＝按市场概率的全板意外度）；任九 n=41、b=1.007、相关 0.95（zgzcw 统一口径 101 期复算：b=1.01、相关 0.956）。b≈1 意味着**市场口径下任何形状的期望回报都≈返奖率**，差别只在判断溢价——以及 3.4 的人群偏离。**2026-11-16 补注**：全板 b≈1 是「热七场 1.12、冷七场 0.74」的混合（125 期，扣掉胜负彩对照后差 0.26 [0.11, 0.40]），任九的人群偏选热门场上票，b≈1 不能读成「人群≈市场」；但据此推演「让出最热的场有正期望」被九双票的实现值否定（模型预测 0.95–1.34，实现 0.43→0.15），选场不能当杠杆用。

### 3.4 人群层：官方奖金反推（足彩，2026-10-07）

足彩是奖池均分：edge 不来自「比真相准」，只能来自「和全国人群分开、且人群在那里错」。逐场人群比例拿不到（500「本站用户投注比例」列已隐藏、接口全 404；zgzcw 人气字段历史全空），于是**从官方任九奖金反推**：在奖金模型上加假说特征 X，系数 γ 就是全国人群在这类面上相对市场多买（γ<0）或少买（γ>0）的程度。每条假说是一个 `CR` 前缀的 RSI 实验——机器提名、人写 mechanism 并签字、按 prospective 判决、人 deploy 之后它的线索才成为初稿的约束。

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "16px", "lineColor": "#64748B", "clusterBkg": "#FBFCFE", "clusterBorder": "#CBD5E1", "edgeLabelBackground": "#FFFFFF", "primaryTextColor": "#0F172A"}, "flowchart": {"curve": "basis", "padding": 12, "nodeSpacing": 30, "rankSpacing": 42}}}%%
flowchart TB
  subgraph IN["输入"]
    direction LR
    ZG["zgzcw europeSp<br/>&lt;期&gt;-zgzcw.json<br/>快照追加"] ~~~ OP["官方奖金缓存<br/>official-prizes.json<br/>任九单注 · 赛果"]
  end
  subgraph MODEL["反推（每期一个观测）"]
    direction LR
    OBS["期观测<br/>S＝−Σ ln p(实际)<br/>log 奖金"] --> FIT["γ 拟合<br/>log 奖金 = a + b·S + γ·X<br/>Frisch–Waugh + bootstrap"]
  end
  subgraph BOOK["笔记本"]
    direction LR
    NOM["crowd nominate<br/>48 桶 · 按 z 排<br/>实开 ≥8"] --> CAND["experiments/candidates/<br/>CR-cand-*.json"] --> SIGN["人写 mechanism<br/>crowd sign"] --> REG["experiments/registry/<br/>CR*.json<br/>trigger · crowd_bias"]
  end
  subgraph RSI["RSI 判决"]
    direction LR
    GR["rsi grade<br/>replay：只给读数<br/>prospective：进判决"] --> VD{"verdict<br/>n_min 30 期"} -->|"survived + 人 deploy"| CON["线索升为约束 ●"]
  end
  subgraph LANE["每期"]
    direction LR
    SCAN["crowd scan<br/>备料后自动"] --> CL[("&lt;期&gt;-clues.jsonl")] --> MAP["初稿「人群地图」<br/>⚑ advisory · ● 约束"]
    CL --> ST["crowd settle<br/>outcome · acted"]
  end
  IN --> OBS
  FIT --> NOM
  REG --> FIT
  FIT --> GR
  REG --> SCAN
  ZG --> SCAN
  CON -.-> MAP

  classDef src fill:#F1F5F9,stroke:#64748B,color:#0F172A
  classDef jud fill:#F3E8FF,stroke:#9333EA,color:#3B0764
  classDef store fill:#EEF2FF,stroke:#4F46E5,color:#1E1B4B
  classDef out fill:#CCFBF1,stroke:#0D9488,color:#134E4A
  classDef hum fill:#FEF3C7,stroke:#D97706,color:#78350F
  classDef acc fill:#DCFCE7,stroke:#16A34A,color:#14532D
  classDef exp fill:#FFE4E6,stroke:#E11D48,color:#881337
  class ZG,OP src
  class OBS,FIT,NOM,SCAN jud
  class CAND,REG,CL store
  class SIGN hum
  class GR,VD,CON exp
  class MAP out
  class ST acc
```

*图 6　人群层：官方奖金反推人群偏离；假说由机器提名、人签字，判决只认前瞻，deploy 后线索才进初稿约束。*

| 时点 | 动作 | 代码 |
|---|---|---|
| 备料 11:00 / 14:00 / 18:30 | `after_prep` → `crowd fetch` + `crowd scan` | `rsi_wiring.py` |
| B5 初稿 | `judgment draft` 末尾「人群地图」 | `interfaces/cli/judgment.py` → `crowd.crowd_map_text` |
| 赛后 09:45 / 15:45 | `day run --job settle` → `crowd settle --pending` | `day_runner.py` |
| 10:45 闭环 | `rsi grade --mode prospective` + `rsi verdict` 覆盖全部 `CR*` | `rsi_loop.graded_experiments` |
| 按需（人） | `crowd nominate` → 写 mechanism → `crowd sign` | `interfaces/cli/crowd.py` |

- **为什么用一个源**：zgzcw `europeSp` 能回取 26035 起全部期次；与 500 14:00 快照逐场差最多 8pp，混源会把源差当成人群偏离。联赛名去全角空格后归组（national / top5 / other）。
- **边界**：线索在字典序第三序以内——事实层否决 → 帽内结构 → 人群分开；不能判死 alive 面，不能越过刹车、止损与日帽。⚑ 线索只看不用。
- **首轮读数**：「全国人群多买平局」z=4.42；提名块 26090–26135 γ=−24.1% CI[−34.0,−12.6]（n=46），**未看过的 26035–26089 γ=−21.2% CI[−32.6,−9.5]（n=55）**——每多开一个平局，任九奖金约少两成。候选 `CR-cand-1` 维持未签（2026-11-16 对照读数后这条读法偏强，见 RULEBOOK「十」）。

---

## 4. 出票、审票、登记与账务

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "16px", "lineColor": "#64748B", "clusterBkg": "#FBFCFE", "clusterBorder": "#CBD5E1", "edgeLabelBackground": "#FFFFFF", "primaryTextColor": "#0F172A"}, "flowchart": {"curve": "basis", "padding": 12, "nodeSpacing": 30, "rankSpacing": 42}}}%%
flowchart TB
  A["方案<br/>竞彩腿文件 / 足彩票面"] --> B["betslip preview（买之前）"]
  subgraph PRE["审票输出"]
    direction LR
    B1["诊断<br/>共享裸单 · 联死概率<br/>对照处方 / 初稿"] ~~~ B2["审票<br/>V1 回报 &lt; 0.5 否决<br/>V2 与已购票共享裸单 否决<br/>V3 倍投 / 重注 警告"] ~~~ B3["刹车行<br/>本月净 vs −15,000"] ~~~ B4["预审留痕<br/>previews.jsonl（含票面与 P）<br/>→ 截止播报 · 复盘选择账"]
  end
  B --> PRE
  PRE -->|"有否决"| RE["改票后重新 preview<br/>坚持原票也可登记"]
  PRE -->|"可出（人定）"| C["500 app 下单"]
  subgraph POST["买之后"]
    direction LR
    D["betslip register<br/>偏离理由 + 预测"] --> E[("betslips.jsonl<br/>登记簿")] --> F["day settle<br/>09:45 / 15:45"] --> G[("scoreboard.json<br/>单一事实源")] --> H["account month<br/>净值 vs 不买"]
  end
  C --> POST

  classDef hum fill:#FEF3C7,stroke:#D97706,color:#78350F
  classDef warn fill:#FEE2E2,stroke:#DC2626,color:#7F1D1D
  classDef acc fill:#DCFCE7,stroke:#16A34A,color:#14532D
  classDef store fill:#EEF2FF,stroke:#4F46E5,color:#1E1B4B
  class A,B,B1,B3,B4,C,D hum
  class B2,RE warn
  class F,H acc
  class E,G store
```

*图 7　出票路径：买之前审票，买之后登记、结算、记账。*

| 规则 | 内容 | 出处 |
|---|---|---|
| 审票否决 | 只有 V1、V2 两条；人坚持原票可登记 | RULEBOOK「八」，`review.py` |
| 月池（原月度止损；2027-01-01 起下单的票） | 实质净额 ≤ −¥15,000 → 当月剩下的期每期 ≤¥750、只买任九和胜负彩；以外的票预审否决、退出码 1；登记不受限，登记是事实 | 宪法 §4，`bankroll.py` |
| 先后顺序 | 先任九和胜负彩，有剩余额度才买进球彩和半全场，再有才竞彩；剩余额度＝¥15,000 加本月净额，减本月剩余期数 × ¥1,000；只给读数不拦 | 宪法 §4，`account.pool_quota` |
| 自由额度（2027-01-01 起下单的票） | 和一期上限一样：按期的玩法实票合计 ≤¥1,500（任九加胜负彩 ≤¥1,000，进球彩加半全场 ≤¥500，不互相挪用），月池用完后 ≤¥750；在内的照审照显示、不拦、不记破例；竞彩不算 | 宪法 §4，`free_allowance.py` |
| 探索预算 | ≤¥30/日、只给预登记实验，票面 `--note "EXP:<号>"` | 宪法 §4，`account.py` |
| 偏离登记 | 票面与机器初稿有差异时带理由（自判事实 / 价格直觉 / 资金分配 / 结构偏好 / 其他）+ 一句可证伪预测 | RULEBOOK「九」，`betslip_diagnosis.vs_draft` |
| 行内追问（decision-web，2026-11-02） | 期页 / 竞彩板抽屉、账房逐期行、三页页头的「问」→ 底部面板：线程、快捷问法（要防平吗 / 钱往哪边 / 和哪场死法像 / 要补跑吗 / 只能单选呢）、答案里的纠正草稿就地确认；`POST /action/ask` 记问并唤醒后台作答线程，`GET /api/ask?obj=` 读线程（含纠正草稿此刻状态）；给应答员的「这一行」取自页面自己的 payload | `asks.py`、`decision_web_asks.py`、`ask.js` |
| 手机底栏与「等你处理」（decision-web，2026-11-02） | ≤600px：顶栏链接收起，底栏五项（今天 / 在售期 / 竞彩 / 待签 / 更多），角标与顶栏同源（`shell_state` 的 inbox / drafts）；今天页「等你处理」读 `/api/day` 的 `todo`（待签超期在前前三条、纠正草稿前三条） | `_nav.html`、`decision_web_shell.todo` |
| 截图登记（decision-web，2026-11-02） | 期页「截图登记」：`POST /api/issue/{期}/intake`（data URL）存原图并起线程看图读格（`claude -p` 只给 Read），`GET /api/issue/{期}/intake/{id}` 轮询读数；读数填进表、看不清的格点选；`slip500` 带 `intake` 时服务端对账（截图底部注数/金额 vs 抄录卡），`/action/issue/{期}/register` 带 `intake` 对不上就拒收，可选 `trial` | `intake.py`、`decision_web_intake.py` |
| 待签收件箱（decision-web，2026-10-30） | `/inbox`：`GET /api/inbox` 给待签与已答（问过次数、积压天数、超期标记由服务端算），`POST /action/inbox/{id}/answer` 签 / 改（须写改成什么）/ 否 / 已过时；导航「待签」带待签数角标 | `proposals.py`、`decision_web_inbox.py` |
| 纠正账（decision-web，2026-10-30） | `/corrections`：`GET /api/corrections` 给行、复发堆、草稿数；页面只许把草稿改成「已确认」或「不改·记一笔」，「已回写」由 CLI 在真回写后标；导航「纠正」带草稿角标；期页场行「修 HH:MM / MM-DD」与「自你上次看过改了 N 处」读 `/api/issue/{期}` 的 `corrections` | `corrections.py`、`decision_web_corrections.py` |
| 期页（decision-web，2026-10-27） | `/issue/{期}` 表即票：`GET /api/issue/{期}` 组装旁车 + 市场 + 止损块，`POST /api/precheck` 点格即审。P / 注数 / V 码 / 止损 / 刹车 / 死法清单都由 precheck 在服务端算（与 `betslip preview` 同一份），页面从不自己推导；六条件 k/n 只来自分析包旁车 `<期>-packet.json` | `decision_web_issue.py`、`precheck.py`、`packet_doc.py` |
| 结算口径 | 90 分钟；竞彩 `jc-results.json`（内核结算 `decision-settle` 同源，当日未封存才回落 okooo），足彩官方 gameNo=90 | RUNBOOK A7 / B10，`match_results.py` |

---

## 5. RSI 实验层

### 5.1 实验生命周期

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "16px", "primaryColor": "#FFE4E6", "primaryBorderColor": "#E11D48", "primaryTextColor": "#881337", "lineColor": "#64748B", "edgeLabelBackground": "#FFFFFF", "noteBkgColor": "#FEF3C7", "noteBorderColor": "#D97706", "noteTextColor": "#78350F"}}}%%
stateDiagram-v2
  [*] --> registered: register（人）
  registered --> observing: fulfill（前瞻）
  observing --> graded: grade（n ≥ n_min）
  graded --> falsified: verdict（系统）
  graded --> inconclusive: verdict（系统）
  graded --> survived: verdict（系统）
  survived --> deployed: deploy（人）
  survived --> extended: extend（人）
  observing --> held: hold（人）
  falsified --> retired: retire（人）
  observing --> retired: retire（人）
  note right of retired
    未部署的状态都可由人退役
    退役时义务同时停用
  end note
```

*图 8　RSI 实验状态机：边上是 `rsi` 子命令（deploy / extend / hold / retire 都是 `rsi deploy` 的选项）；判决只许系统，部署只许人。*

- 登记原件 `experiments/registry/<ID>.json`（claim / mechanism / window / falsifier / stop_rule / duties），登记后冻结；改冻结字段只能另立新实验。
- **判决只许系统，部署只许人**。退役（2026-10-02 起）同时把该实验的义务置为 retired，排程、到期、巡检都不再列它。
- 「前瞻」的唯一证明：产物时刻早于开球（研究文件 `captured_at`、观察仪产物 mtime）；依赖判断的结账适配器只收 `provably_prospective is True` 的行。
- **序贯三看与默认到期（2026-11-16，Jun 授权推进修正案 P-f01e77cd）**：看点＝n_min 的 1/3、2/3、全量；第 k 看只认首次 n_cum 达到该看点的那份 grade（任何时候调用结果相同，没有可选停止）。中间看按主张方向的 z（估计−阈值，除以 CI 宽度/3.92）≥ 3.471 / 2.454 → 提前成立，z ≤ −1 → 提前止损（判 falsified），快照记 `sequential`；终看沿用下面 v2 的 CI 规则。登记原件 `falsifier.looks: 1` 退回单次结账。没写 `date_to` 的登记按登记日 + 182 天到期。决策道（出口有 `rule:` / `rubric_cap:` / `retire_rule:`）的新判断类登记另要第二证据：要研究的因子写入 `falsifier.final_z`=2.454（终看 z 不到只判 inconclusive），只用价格的因子外部证据必须来自预筛试验账（`apply_lane_rules`，2026-11-17 起登记的才适用）。实现 `ontology/actions/rsi_actions.py::_interim_look`。
- **判决协议 v2（2026-10-19，Jun 裁「冻结原文为准」）**：`Falsifier` 按登记的 `bound` 判；「累计 n 场结账」＝在**首次 n ≥ n_min 的结算 grade 上只判一次**（之前每天重判＝可选停止，F14 第 5 次才翻 survived）；登记带 `date_to` 的截止仍未够数记 expired；CR2 按原文第二次结账。判决后只有监测实验（`rsi_loop.MONITORS`）继续每日 grade。退役可 `--keep-duties`（观察仪产物另有读者时）。CI 只取决于样本集合（排序后自助）；新登记按日聚类。
- **出口（2026-10-19）**：登记原件可写 `exits`（`on_survived / on_falsified / on_expired` → `rubric_cap:` / `rule:` / `retire_rule:` / `packet_column:` / `display_only` / `none`）；没写出口的照样登记，记「观察型」。
- **落位守卫**：每个登记原件必须在 结账（`GRADED_EXPERIMENTS`）/ 不结账（`UNGRADED`，写原因）/ 已关闭（`CLOSED`）三处之一（`tests/decision/test_rsi_loop.py`）；定了不登记而原件保留的，原件写 `not_registered`，不许进 `GRADED_EXPERIMENTS`（同一测试文件）；`rsi status` 对内核里落空的实验打 ⚠️。
- **出口分道（2026-11-16 Jun：「能回溯的因子全部走大样本回溯；LLM 判断类走展示道先上列，前瞻只做监测」）**：`rsi_prereg.lane` 按出口分——出口只有分析包列 / 只展示 / 无 → 展示道；有 `rule:` / `rubric_cap:` / `retire_rule:` → 决策道。展示道里要研究才能算的因子（`min_tier` 不是 `price_only`）登记不要外部证据；只用价格就能算的因子不论哪道都要（`rsi register --from-trial <试验>` 从预筛试验账取，只认揭过留出段、区间不含 0、过族级 BH 的）。展示道的列从登记当天就在 `rsi columns` 里，标签是当前监测读数（「监测 n 估计[区间]」，反向且 z≤−2 加「监测反向」）；结账只改标签，之后照样每天 grade。决策道照旧（序贯三看等仍待签 P-f01e77cd）。
- **登记前的预筛（2026-11-16，`nutmeg/decision/prescreen.py`，`nutmeg rsi prescreen fetch|run|ledger`）**：因子用与人群层同一套封闭规则语言写（字段 `prescreen.FIELDS`：面、三面价格、热门、联赛组、收盘较开盘的位移、抽水、本面那队的休息天数与休息差、大小球价格、最高价与均价之差）；样本表固定——`fd`＝football-data 22 联赛市场均价收盘（本地 `.nutmeg-data/external/football-data/`，不进 git）、`jc`＝竞彩终盘；切分冻结（fd 开发 1920–2223 / 留出 2324–2627，jc 以 2026-02-01 为界）。效应＝选中格的残差减去同切分、同面、同 5pp 价格档的平均残差，所以去水形状不会被当成新因子（代价：纯价格档的因子在这里恒为 0，只能对着修正去水口径检验）。开发段按声明方向 z≥2 才揭留出段；每跑一次记 `experiments/prescreen/trials.jsonl`，揭过的做族级 BH；揭了就给出可直接贴进登记原件的 `external_prescreen`。
- **预筛批量提名（S5.3，2026-11-30 代码合入、默认关闭；**2026-12-02 Jun「开」：目录已冻结（24 条，`catalog_sha 027ff016…`，引 P-a6e20cec）、`.env` 开关已开、路由已重启，W49 首批当天跑完——试 24、开发段过门 0、揭示 0/60、存活 0。此后每周一 03:00 由路由自动跑，早于总规划写的门 B，是 Jun 当次要求**；`nutmeg/decision/nominate.py`，`nutmeg rsi nominate freeze|run|status`）**：每周一 03:00 从入库目录 `experiments/prescreen/catalog.json`（24 个两叶子以内的组合因子，只用 `prescreen.FIELDS`，冻结前 Jun 逐条看）取一批，在 fd 表上跑预筛。批量试验**自成一族**（`<数据根>/rsi/nominate/trials.jsonl`，BH q=0.05），不并进手工族（BH 不单调）；存活者（批量族 BH 过、留出段区间不含 0）只进展示道候选清单 `candidates.json` 并起草一条待签提案（按试验 hash 去重），**不能 `rsi register --from-trial`**——`rsi register` 去掉了 `--ledger`，只认手工账；手工预筛拒跑批量账已揭过留出段的因子。揭示预算终身 60 次、每个候选跑前查；先占位后跑（manifest），崩了续同一批；每批 4 个与面无关的随机诱饵只算开发段，n≥200 后读开发段过门率是否含名义 2.3%。冻结要 `--by jun` 加 Jun 本人签过的族口径提案号（代码查提案账：最近一次答复 sign/modify、by=jun、非到期落账；每批再查一次，改答成否就停跑）；数据指纹变了拒跑、预算不清零。`run --dry-run` 不看开关、冻结前也能跑（只算开发段、一个字不写）；2026-11-30 实测 fd 全表 24 个候选 4.4 秒，开发段过 z≥2 的 0 个。开关 `NUTMEG_AGENT_NOMINATE`（默认 false）关着时路由不排定时器、白名单没有 `rsi nominate`；开了也只许 `run --week <本周> --data-dir <绝对路径>`，freeze 永不进白名单。

### 5.2 实验清单（2026-11-18 快照）

以 `nutmeg rsi status` 为准，本表是快照。

| 实验 | 层 | 问的是什么 | 状态（n / n_min） |
|---|---|---|---|
| F14b | 判断（主） | 表态偏离市场排序时，比市场同尺寸 top-k 准吗（逐场配对，按日聚类） | 在途 85/120（窗 10-20 → 12-31）；CI[−6.8,+25.0]，同窗不过 N0 地板 |
| F10 | 判断（主） | 0.60–0.80 热门带命中高于价格 | **survived**（v2 结账 2026-11-04，n=150，CI[+3.1,+16.5]）；未 deploy，出口＝分析包「热门带」列，只展示；累计 193 |
| F18 | 判断 | 单关许可证分得开热门 | 在途 6/60 |
| CR2 | 结构（人群） | 高关注大热被全国人群多买 | **falsified**（2026-11-22，n=30，CI[−37.4,+34.0]）；Jun 2026-12-30「按已判的证伪收尾，窗口不改」，原文里 60 期那一步不再等；登记原件与窗口不动，内核里已按同日「跑退役命令」退役 |
| F9 | 判断（监测） | 拨动场 Brier 优于市场 | v2 结账 2026-10-10 inconclusive（n=71）；之后只做有害监测，累计 219 |
| K2 | 判断（监测） | rubric 逐项 κ（按项次加权）≥ 0.40 | 2026-10-26 起只 grade 不判决；3,434/1,500 项次，CI[+47.4,+53.7] |
| F19 | 判断 | 「真实·价内」翻车面已定价 | v2 结账 2026-10-26 inconclusive（n=51/50，CI[−13.8,+10.9]）；只展示 |
| F17 | 判断 | 名气热门被高估 | **falsified**（2026-11-16，序贯第一看提前止损，n=40/120） |
| F20 | 判断（展示道） | ≥57% 热门里「弱方标真实 ∧ 洞在热门」一组没有其余热门的溢价 | 2026-11-23 登记，窗口 11-24 起、目标组 n_min 120；语料回看 77 场差 +12.4、区间含 0，只作提名；出口＝决策表「例外提示」列 |
| S2 | 结构（展示道） | 机器初稿留下的九场，模态面残差高于它丢掉的五场 | 2026-11-23 登记，窗口 11-24 起、留下的场 n_min 270（约 30 期）；34 期回放 +11.0（区间 4.7–17.4），只作提名；出口＝决策表「初稿留丢」列 |
| S2b | 结构（展示道） | 同 S2，初稿的帽按期号取（`zucai_draft.default_cap`，26190 起 ¥512） | 2026-12-27 Jun「S2 停在 26189，照例另登一版从 26190 起重新计」；n_min 270、证伪线、到期 2027-05-24、出口都照抄 S2；旧期与回放不回填；适配器 `grade_s2b_prospective` 与 S2 同一算法，按期号分开收；S2 等 26189 入账后退役（`epoch_closed → S2b`） |
| F21 | 判断（展示道） | 足彩 B/b 档里许可条件 ①–⑤ 全不成立的场，热门没有同档其余场的溢价 | 2026-11-23 登记，窗口 11-24 起、目标组 n_min 30（约每两期一场）；期计数账回看旧口径 1/6 格 2/9、其余四格 51/58，事后挑格，只作提名；出口＝决策表「例外提示」列 |
| JQ1 | 结构（观察型） | 进球彩大众少买 0 球格的偏差在前瞻 30 期里仍在（开出组合「实际 ÷ 冻结模型预测」的大众占比对数均值不显著高于基准 −0.1125，且重拟的非 0 格系数 κ>0）；只检验偏差在不在，不检验能否盈利 | 2026-12-15 Jun「开，并登记成正式的前瞻实验」；窗口 12-16 起、n_min 30 期、单次结账；出口只「继续纸面跟踪 / 停止」（停止由人 retire），真钱另由 Jun 定；纸面票 `nutmeg jqc paper / settle / status`，在售期取数 `nutmeg jqc insale`；2026-12-16 修订（Jun「体彩板缺的场用国际盘补价（改实验规则和代码）」，修订时有效读数 0/30）：体彩缺价的场在最后一次尝试用国际盘补价，补价期计入 30 期、读数分「全体彩价 / 含补价」两组展示，判据与冻结基准不变 |
| BQ1 | 结构（观察型，展示道）·待登记（登记人 Jun） | 6 场半全场开出的组合上，大众实际占比不比冻结模型预测的多（ln(实际 ÷ 预测) 均值对基准 −0.0569）；只检验大众押法变没变，不检验能否盈利 | 2026-12-30 Jun「60 个有效读数」；停售业务日 2027-01-01 起、满 60 个有效读数时单次结账、2027-08-31 到期、出口全 none；falsifier gt＋ci_lower；义务 `bqc-paper` 由 `rsi.sweep` 带跑（`bqc paper --day`），六场体彩半全场价不齐记缺、不补价；读 `bqc/paper/settled`（`bqc_paper.grade_bq1`），满门槛前只报期数，逐期表在 `bqc status` |
| F23 | 判断（观察型，展示道） | 研究写的洞不在热门一方时，热门开出比市场去水预期多（主组「洞不在热门」每 100 场多开几场 > 0） | 2026-12-19 Jun「两条都登记」「按建议：240 场和 260 场」「现在就走正式登记」；26188 起、主组 n_min 240 场、单次结账（looks 1）、2027-06-19 到期；出口全 none；要研究才能算、展示道 → 不要外部样本（`require_external_first` 2026-11-16 条款）；读数只读期计数账 `hole_fav.*`（`hole_catch.reading`），满门槛前 `rsi grade` 只报进度、不写 grade |
| F24 | 判断（观察型，展示道） | 「对手抓不住」组（洞不在热门或翻车面标弱）里热门没赢的场开平比市场条件预期多 | 同 F23；主组 n_min 260 场、2027-12-19 到期；读 `catch_draw.*` |
| F25 | 判断（观察型，展示道） | 人裁清单里反方 / 第二读与终审写了不同面的格：异议方的面比终审的面多活，超过市场期望差（主组每 100 格（异议面活 − 终审面活）−（P 异议面 − P 终审面）> 0） | 2026-12-20 Jun「登记，照例走内核正式登记」；26188 起（Jun 12-20 定；登记须早于 26188 开奖）、主组 n_min 110 格（三档 60 / 110 / 240，Jun 12-20 选中间一档）、单次结账、2027-03-20 到期（写在问 Jun 的说明里，他没改）；出口全 none；判断类展示道 → 不要外部样本；只认停售前落盘的包与终审；读数只读期计数账 `dissent.*`（`dissent.reading`），满门槛前 `rsi grade` 只报进度、不写 grade；读数前不作任何票面的理由 |
| F25b | 判断（观察型，展示道） | 同 F25，只改反方条目的异议面：取反方原件结论行自己主张的面（`adv_face`），同意 / 不表态不计格、另记条数 | 2026-12-21 Jun「改，另登一版，原 F25 停在 26188」；26189 起、主组 n_min 110 格、单次结账、2027-03-20 到期、出口全 none（都照 F25）；读期计数账 `dissentb.*`（`dissent_b.reading` → F25 冻结的 `dissent.reading`）；F25 停在 26188（`dissent.*` 只记到 26188，Jun 跑 `rsi deploy --retire` 停内核） |
| F26 | 判断（观察型，展示道） | 终审 t4 写的被说崩塌的那支队，输得比市场去水预期少（主组每 100 队·场「负 开出 − 预期」< 0） | 2026-12-21 Jun「不做票面规则，只登记成前瞻观察」「300 场（约 67 期）」；26189 起、主组 n_min 300 队·场、单次结账、2027-12-21 到期（登记日＋1 年）、出口全 none；内核 falsifier 是 gt＋ci_lower（下界 > 0 证伪、上界 ≤ 0 成立）；只读终审 t4 新字段 `collapse_teams`（Jun「加」），价格逆着故事走的不计；读期计数账 `collapse.*`（`collapse_team.reading`）；与 F24 重叠，两份账分开读 |
| F27 | 判断（观察型，展示道） | ≥57% 热门（比例去水）里核心警示（翻车两步成立、洞在热门 3 级、锚方 fail、否决项预警 ≥2）亮 ≥3 条的，热门胜「实际 − 修正去水市场价」< 0 | 2026-12-21 Jun「『核心警示 ≥3』要不要事前登记成前瞻实验（门槛 3、12-15 起、约 75 场再读）？」→「登记」；按场计、北京开球日 2026-12-22 起（登记后的场；12-15 至 12-21 已看过的只作背景）、主组 n_min 75 场、序贯三看（25 / 50 / 75，第 k 看只用按开球排序的前 k×25 场）、2027-09-30 到期、出口全 none；falsifier gt＋ci_lower；读样本表视图（`match_prospective.f27_reading`，标签版本钉 v3 / h1），看点前 `rsi grade` 只报进度；展示层盲读（Jun 2026-12-21「藏起来，只显示进度」）：每期对照记录、滚动汇总、周报与回放里计数场不进 h1 表任何一行、只记场数与进度，到看点后也只由 `rsi grade` 出读数（`s1_hot.f27_blind`） |
| F28 | 判断（观察型，展示道）·**没登记** | 2027-03 国家队窗口（北京开球日 03-22 至 03-31）里比例去水 ≥45% 的国家队热门，热门胜「实际 − 修正去水市场价」> 0 | **2026-12-21 外部回测 +1.0 [−0.8, +2.7]，Jun『不登记』，代码不接**（[证据](superpowers/evidence/2026-12-21-natl-fav-external-backtest.md)）。以下是原件内容：2026-12-21 Jun「『国家队热门被低估』要不要在 2027-03 国家队窗口前登记？」→「登记」；只读这一个窗口：04-01 起且赛果齐了读一次（looks 1）、n_min 25 场（不足记看不出）、2027-04-30 到期、出口全 none；falsifier lt＋ci_upper；读样本表视图（`match_prospective.f28_rows`）；样本内背景 2026-09 / 11 窗口 +9.9 个点（n=81）只作背景；主张只用价格就能算，外部回测没做（原件 `external_first` 写明，交 Jun） |
| F29 | 判断（观察型，展示道） | 类型卡带追问五类（翻车、闷局平、互相保守、对攻、一边倒）用外部系数逐类 logistic 再校准 `sigmoid(a + b·logit(现役隐含))` 后，对数损失比现役低（五类合并「再校准 − 现役」< 0） | 2026-12-21 Jun「『外部系数逐类再校准』要不要登记成前瞻实验，用 12 月以后的新外部场和同期深研场再考一次，过了才改类型卡展示？」→「登记，照例走内核正式登记」；系数登记时一次定死（football-data 22 联赛赛季 1920–2627、≤11-30 拟合，证据 §26）；比赛日 2026-12-22 起，外部＝football-data 当季表（`rsi grade` 分支拉 22 个级别进 `football-data-live`）、深研场＝样本表视图研究前瞻且读判时价；外部前 6,100 场（区间上沿 < 0、功效 80%）＋同一截止日前深研场 ≥300 场时读一次（looks 1）、2027-12-31 到期、出口全 none；两条判法合成一条边写进 grade（`ci_high`＝max(外部上沿, 深研点估计)），内核 gt＋ci_lower；外部预筛＝§25.2 留出段 −0.60‰ [−0.80, −0.39]（`card_recal.f29_reading`） |
| F30 | 判断（观察型，展示道） | 系统一盲看第一印象有方向信息：热门 ≥45% 的场里，删价研究交 Haiku 只回「热门赢」概率，冻结再校准的 Haiku 与冻结再校准的市场差 ≥5 点的「意见不同」场上，sign(Haiku − 市场) ×（实际 − 市场）的均值 > 0 | 2026-12-22 Jun「可以，做」（接到每份深研之后、分析包并排显示标「未验证」、登记成前瞻实验）；生产命令 `research first-impression`（`research refresh` / `research run` 的 `_refresh` 末尾自动跑），侧车 `fi-<代码>.json` / `<期>-fi-m<N>.json`，研究写完后、开球前第一次完整成功的为计数版本，重写另记不替换、失败记「缺」可补；冻结模型 `claude-haiku-5-5`、提示词 sha256、删价规则 zh1、两份再校准系数（训练段 641 场中文重跑拟合，证据 §28）；写入 2026-12-23 起、意见不同且有赛果 1,500 场读一次（looks 1）、比赛日整簇自助、2028-06-30 到期、出口全 none、内核 lt＋ci_upper；满门槛前只报进度、盲显示（`first_impression.grade_f30`）；原件写好，生产登记由 Jun 做 |
| F31 | 判断（观察型，展示道）·已登记（2026-12-30，登记人 Jun） | 终审把弱方赢球路径写成「薄」或「无」的场，弱方赢得比市场去水预期少（主组每 100 场「弱方赢 − 预期」< 0） | 2026-12-29 Jun「登记，照例走内核正式登记」「380 场，约 66 期」「照常计」；26191 起、主组 n_min 380 场、单次结账、2027-12-29 到期、出口全 none；falsifier gt＋ci_lower；只读终审 `final.t1` 的 `win_path`；读期计数账 `winpath.*`（`win_path.reading`），满门槛前只报进度 |
| F32 | 判断（观察型，展示道）·已登记（2026-12-30，登记人 Jun） | 热门 ≥45% 的场里，翻车面「放心」档的（实际翻车率 − 市场预期）低于其余有档场（警报与不亮）的同一读数（每 100 场之差 < 0） | 2026-12-29 Jun「1,442 场，到期 2027-12-31」「照常计」「读研究原件」；北京开球日 2027-01-01 起、足彩与竞彩深研场都算、有档可判满 1,442 场时单次结账、2027-12-31 到期、出口全 none；falsifier gt＋ci_lower；读样本表视图（`upset_calm.reading`，同 F27 一份），满门槛前只报进度 |
| F33 | 判断（观察型，展示道）·登记人 Jun（2026-12-30） | 同一预算、同一份价下，分析链·主形和按价对照形写法不同的场，主形净多盖中的格高于市场去水预期（每 100 场「主形盖中 − 按价形盖中 − 预期」> 0） | 2026-12-30 Jun「940 场，约 82 期，到期 2027-12-31」「遮住累计，逐期表照常给」「照常计」；26191 起、写法不同的场 n_min 940、单次结账、2027-12-31 到期、出口全 none；falsifier lt＋ci_upper；只读旁车 `two_paths`（价用它冻住的 `fair`）；读期计数账 `paths.*`（`two_paths_watch.reading`），满门槛前只报场数，逐期表在 `judgment final-retro` |
| F34 | 判断（观察型，展示道）·登记人 Jun（2026-12-30） | 任九初稿 D0（研究齐后第一次落盘的那版）实际全中的期数，高于按它组票那一刻的市场去水价算出的该中次数（每 100 期「实际中 − 该中」> 0） | 2026-12-30 Jun「登记成前瞻观察」「190 期」「遮住累计，逐期表照常给」「看 D0 自己，按价票并排」；27001 起、n_min 190 期、单次结账、2028-03-31 到期、出口全 none；falsifier lt＋ci_upper，精确区间；只读 `<期>-draft-d0.json`（价用它冻住的 `legs.*.belief`）；读期计数账 `d0hit.*`（`d0_hits_watch.reading`），满门槛前只报期数，读出「多」时必须连同两句限定一起写；逐期表在 `judgment final-retro` |
| F35 | 判断（观察型，展示道）·待登记（登记人 Jun） | 足彩之外的竞彩场里，研究首选就是热门、最后热门没赢的场，开出的正是研究 `alt_face` 指的那一面（平或弱方胜），多于市场预期（每 100 场「对的 − 预期」> 0） | 2026-12-30 Jun「丙：竞彩也做整套终审」「中间档：396 场、289 场」「照常计」；北京开球日 2027-01-01 起、热门没赢的场满 396 场时单次结账、2027-12-31 到期、出口全 none；falsifier lt＋ci_upper；读样本表视图并剔足彩同场（`jczq_alt_watch.load`、`match_twins.zucai_rows`），满门槛前只报场数 |
| F36 | 判断（观察型，展示道）·待登记（登记人 Jun） | 足彩之外的竞彩场里，竞彩终审把弱方赢球路径写成「薄」或「无」的场，弱方赢得比市场预期少（每 100 场「弱方赢 − 预期」< 0） | 2026-12-30 Jun「丙：竞彩也做整套终审」「中间档：396 场、289 场」「只开终审一个」「到 85% 才停」「照常计」；北京开球日 2027-01-04 起、满 289 场时单次结账、2027-12-31 到期、出口全 none；falsifier gt＋ci_lower；读 `jfinal-*.json`（尺子 jf1，换尺子＝另登记），剔足彩同场照 F35；满门槛前只报场数；和 F31 分开读、不合并 |
| F37 | 判断（观察型，展示道）·待登记（登记人 Jun） | 终审判「故事未进价」或「价格逆着故事走」的场里，被故事看衰的那支队赢得比市场去水预期多（每 100 场「赢 − 预期」> 0）；方向写死：信价格，不信故事 | 2026-12-30 Jun「登记，294 场」；27001 起、满 294 场时单次结账、2027-12-31 到期、出口全 none；falsifier lt＋ci_upper；读终审 `final.t4` 的 `story_against` 与 `<期>-system-final.json` 冻住的价；读期计数账 `story.*`（`story_price.reading`），满门槛前只报场数，逐期表在 `judgment final-retro`；和 F26 会数到同一场，分开读 |
| F38 | 判断（观察型，展示道）·待登记（登记人 Jun） | 热门 40%–60% 的场，终审写「更可能不胜」的那组，热门没赢得比价多的部分，大于写「比价更可能赢」的那组；方向写死：高 | 2026-12-31 Jun「登记，只记分」「396 格」；27001 起、两档合计满 396 场且各占三分之一时单次结账、2028-06-30 到期、出口全 none；falsifier lt＋ci_upper；读终审 `final.t1` 的 `fav_miss` 与 `<期>-system-final.json` 冻住的价；读期计数账 `favmiss.*`（`fav_miss.reading`），满门槛前只报场数 |
| F39 | 判断（观察型，展示道）·待登记（登记人 Jun） | 相似案例卡每场指一面，那一面开出的场数比市场去水预期多（每 100 场「开 − 预期」> 0）；方向写死：多 | 2027-01-02 Jun「480 场」「卡照跑」；27003 起、满 480 场时单次结账、2028-01-02 到期、出口全 none；falsifier lt＋ci_upper；读 `case-cards/<期>/` 停售前封存的卡与冻住的价；读期计数账 `lean.*`（`case_lean.reading`），满门槛前只报场数、缺的场数与倾向构成 |
| N0 | 噪音地板 | 判断因子效应要超出标签置换噪音地板（首个挂接对象 F14b） | 2026-11-18 判 falsified（序贯第二看提前止损，n=80/120）。判决口径待 Jun 复核，见 `plans/2026-11-18-project-tidy-up.md` J1 |
| F14 · F11 | 判断 | 表态面命中 vs 覆盖 / 保险点名识别翻车 | **v2 证伪**（10-12 n=77 / 10-17 n=80；F11 → C19 永久退休） |
| K1 | 判断 | rubric 合并 κ | v2 结账 10-08 survived（由 K2 接替） |
| R0 · R1 | 覆盖 | 每场有前瞻深研 | 运维覆盖率指标，不判决（义务照跑，累计 686 / 871 场） |
| F5 · F8 · F13 · F15 · F16 · G1 | — | — | **退役 2026-10-19**（F5 价格带义务照跑；F16 损耗台账逐场义务 2026-11-13 停） |
| F1c · F2 · F3 · F4 | — | — | 退役 2026-10-02 / 10-04 |

> [!NOTE]
> 判决协议 v2 的证据 `docs/superpowers/evidence/2026-10-19-rsi-protocol-v2.md`；序贯三看与出口分道见 5.1。

### 5.3 每日闭环（10:45 `rsi loop`）

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "16px", "lineColor": "#64748B", "clusterBkg": "#FBFCFE", "clusterBorder": "#CBD5E1", "edgeLabelBackground": "#FFFFFF", "primaryTextColor": "#0F172A"}, "flowchart": {"curve": "basis", "padding": 12, "nodeSpacing": 30, "rankSpacing": 42}}}%%
flowchart TB
  subgraph IN["取数与语料"]
    direction LR
    L1["1 closing_backfill<br/>titan007 终盘补采"] --> L2["2 rubric_read<br/>读者 B：昨天 + 今天 + 在售期"] --> L3["3 corpus_build<br/>语料 v2 重建"]
  end
  subgraph JUDGE["结账与判决"]
    direction LR
    L4["4 grade_prospective<br/>F9（监测）F10 F14b F17<br/>F18 F19 K2（监测）N0 CR2<br/>F20 F21 S2 S2b（展示道）<br/>JQ1（进球彩纸面） BQ1（半全场纸面，待登记） F37 F38 F39（待登记）<br/>F23 F24 F25（期计数账，满门槛前只报进度）"] --> L5["5 verdict_due<br/>单次结账（系统）"] --> L6["6 factor_propose<br/>T13 提案 · 含 rubric 逐项"]
  end
  subgraph CMP["指数、计数与提交"]
    direction LR
    L7["7 team_strength<br/>实力指数（当日报告读）"] --> L8["8 scoreboard<br/>记分牌解析"] --> L9[("9 commit_outputs<br/>自动提交实验文件")]
  end
  IN --> JUDGE --> CMP

  classDef ing fill:#E0F2FE,stroke:#0284C7,color:#0C4A6E
  classDef exp fill:#FFE4E6,stroke:#E11D48,color:#881337
  classDef store fill:#EEF2FF,stroke:#4F46E5,color:#1E1B4B
  class L1,L2,L3 ing
  class L4,L5,L6,L7,L8 exp
  class L9 store
```

*图 9　RSI 每日闭环 9 步（2026-10-04 删去 hyp、factor_search、dream_compare）。报告在 `.nutmeg-data/analytics/rsi-loop/<日>.json|md` 与 `latest.md`。2026-10-19 起：语料重建失败则结账/判决/提案记 skipped（`DEPENDS_ON`），当天有失败步骤再触发会重跑；判决按登记出口分流——展示类自动生效记「自动生效 / 只记账」，改规则/码表/rubric 上限的进**待决收件箱**（`inbox.json`：固定 id、起始日、积压天数、默认动作），当日报告与决策页读它。*

### 5.4 因子注册表（T13）与 rubric 逐项结账

- `experiments/factors.json`：因子分 fact（只记录）与 probability（可测可提案）；**propose 从不写权重**，改权重只许人经 `rsi deploy`。
- 提案规则：n ≥ 60、只收可证明前瞻的行、高于置换地板、训练窗与测试窗同号才 `propose_change`；够 n 而与地板不可分 → `propose_zero`（证伪路径）。
- **rubric 逐项因子**（11 个 `rubric_<id>`，`experiments/rubric_rows.py`）：行＝{项成立, 效应面开出, 效应面市场价, 前瞻}；只结账在用版本（`SUPPORTED_VERSIONS`）。
- **版本治理**：增删项必须先有证据文档 → `RUBRIC_CHANGELOG` → 升版本号 → 退役项写 `until`、新项写 `since`、只退上限写 `cap_until`。
- **r2（2026-10-19）**：9 项 propose_zero + F_rotation（反号）上限退役，拨动只剩 `F_suspension`；问题表不变，退役上限的项照测（`EFFECT_ITEMS`）。
- **r3（2026-10-20）**：语料补回板面通路孪生的研究标签后 `F_suspension` 严格 n 136→191、+9.5→+0.6pp（p 0.90）propose_zero，经收件箱 Jun 裁「批」退役；**起所有项不拨动，belief＝市场**。问题表仍不变、四版答案一起结账；测出效应的项以新版本恢复上限（同一治理）。

### 5.5 语料

`experiments/corpus-v2.json`（2026-10-02：1,665 行，竞彩 1,052、足彩 518、内核 95；2026-10-19 约 2,030 行）由 `experiments/corpus_build.py` 每天重建（**2026-10-19 起不进 git**：派生物，判决的冻结证据是样本账）：判读文件、内核 forecast、titan007 终盘三条泳道合并，`provably_prospective` 由 `nutmeg/decision/prospective.py` 判定。研究标签带 rubric 答案（读者 A）与读者 B 侧车（`rubric_b`，赛后读的标为非前瞻）。

**样本账**（2026-10-05）：语料每天重建，同一场比赛的行会换泳道、换价格或消失，已结账的前瞻样本因此倒退过（F9 09-27 8→2、F5 10-01 39→37）。现在 `rsi grade` 经 `nutmeg/decision/rsi_samples.py` 结账：一场比赛第一次被某实验选中就整行冻结进 `experiments/rsi-samples.json`，之后只加新样本；换值、换泳道、消失、不再入选只记事件，赛果更正照改并记事件，剔除只能由人 `rsi samples --retract … --reason … --by …`。查看：`nutmeg rsi samples [--exp X]`。

### 5.6 迭代回路：复盘 → 计数 → 提案 → 预筛 → 登记 → 展示 → 判决 → 进 SOP

项目靠这条回路长东西：一期比赛的复盘产出计数，计数攒够了变成提案，提案过了预筛才登记成实验，实验先上展示列、到数才判决，判了才动 SOP。2026-11-23 逐步取证的结果是：八步里只有竞彩复盘与每日判决是定时自动的，其余靠人或会话按清单跑。`uv run nutmeg retro loop`（只读，`nutmeg/decision/iteration_loop.py`）把每一步「该做而没做的」从账上现算出来，回路不再靠人记。

| 步 | 入口 | 读 | 写 | 怎么触发 | 下一步怎么接上 |
|---|---|---|---|---|---|
| 1 复盘 | 竞彩 `day run --job settle`；足彩 `zucai-official --issue` → `retro encode --issue`（任九单注与胜负彩两档自己取官方奖金缓存）；进球彩 `retro encode --jqc-issue`；半全场 `retro encode --bqc-issue`；分析包 §5；`correction add` | 赛果、官方开奖与奖金、登记簿、预审流水 | `scoreboard.json`（只经 `scoreboard.update_scoreboard`，带锁）、`corrections.jsonl`、`<期>-packet.md` §5 | 竞彩：`com.nutmeg.day.settle` 09:45 / 15:45。足彩：路由规则 `settle_when_prized`（2026-11-30 随路由装载；26174、26175 两期由它结的账），会话手跑仍可、同值覆盖。进球彩：人或会话 | 记分牌被下一期刹车、月止损、账房读到；`retro loop` 第 1 段逐期列缺哪一步与下一条命令 |
| 2 计数 | `retro tally auto --issue`（机械项整期重算）、`retro tally add`（其余）、`retro tally show` | 官方开奖、`<期>-draft.json`、`<期>-packet.json`、`<期>-legs-base.json`、登记簿实购票（`tickets.*` 两项） | `experiments/issue-tallies.jsonl`（仓内，原子写） | 人或会话，复盘时跑 | `retro loop` 第 2 段列出到「满 10 期才读」门槛的计数项与 Wilson 区间（原文按场数定门槛的照场数：翻车形状 `upset_shape.*` n≥40）；升不升实验由 Jun 定 |
| 3 提案 | `inbox propose / ask / answer / done / list`，页面 `/inbox` | `proposals.jsonl` | 同（只追加） | 机器起草，Jun 本人答复；14 天到期按默认动作落账（读收件箱时顺手落） | `retro loop` 第 3 段列已签未执行的、七天内到期的、已确认待回写的纠正 |
| 4 预筛 | `rsi prescreen fetch / run / ledger`（外部样本）；`experiments/structure_align.py --indicator-json`（内部地板） | football-data 本地表、竞彩终盘、样本表 | `experiments/prescreen/trials.jsonl`（只追加） | 人或会话 | 试验账由 `rsi register --from-trial` 读；地板结果由 `--prescreen` 传 |
| 5 登记 | `rsi register --by Jun <原件>`（外部样本门、地板门） | `experiments/registry/<ID>.json`、试验账 | 内核 `rsi_experiments`、`rsi_duties`（冻结指纹） | 只许人 | 还要把适配器接进 `rsi_grading.PROSPECTIVE_ADAPTERS` 与 `rsi_loop.GRADED_EXPERIMENTS`；守卫测试与 `rsi status` 的「未接结账」提示看住 |
| 6 展示 | `rsi columns`（分析包 §0「列实证」原样抄）、`rsi status`、`/lab` | 内核最新结账、判决、部署；原件的 `exits` | 不写 | 按需读 | 标签随判决自动变；列本身由会话按 `.claude/commands/zucai-packet.md` 写 |
| 7 判决 | `rsi grade`、`rsi verdict`、`rsi loop` | 语料、样本账、内核 | 内核 `rsi_grades`、`rsi_verdicts`；`experiments/rsi-samples.json`；闭环报告与待办 | `com.nutmeg.rsi.loop` 每天 10:45 | 改规则类出口进待签——闭环每轮另从内核判决与登记出口现算一遍（`rsi_loop.standing_exit_items`），别的写手先判了也不漏；`retro loop` 第 4–8 段从内核与登记出口现算「判了而出口没人处理」「已证伪仍挂着列」「到期前到不了样本量」 |
| 8 进 SOP | `rsi deploy`（只许人）、`rsi epoch`；RULEBOOK 与分析包命令文件由 Jun 签后改 | 内核 | 内核 `rsi_deployments`；文档 | 只许人 | 归属账 `docs/sop/OWNERSHIP.md` 记下这条是谁、哪天、凭什么定的 |

还没接上的断点（都要 Jun 定，见 `docs/superpowers/plans/2026-11-23-decisions-for-jun.md` L 组）：计数不随记账自动跑（足彩记账的触发 2026-11-30 已随路由装载）；样本表没有定时构建；`rsi deploy` 的部署记录除人群地图的记号外没有执行面；登记原件的 `exits` 与 `role` 不在冻结指纹里。

---

## 6. 回放 gym（Dream 已退役）

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "16px", "lineColor": "#64748B", "clusterBkg": "#FBFCFE", "clusterBorder": "#CBD5E1", "edgeLabelBackground": "#FFFFFF", "primaryTextColor": "#0F172A"}, "flowchart": {"curve": "basis", "padding": 12, "nodeSpacing": 30, "rankSpacing": 42}}}%%
flowchart TB
  subgraph IN["输入（全部已落盘）"]
    direction LR
    B1["17:00 体彩快照板<br/>上赛季 SP 历史板"] ~~~ B2["Read 判断概率<br/>只收开球前写下的"] ~~~ B3["官方奖金缓存<br/>赛果 · 终盘"]
  end
  subgraph RUN["回放"]
    direction LR
    G2["nutmeg gym run<br/>策略族按时间顺序<br/>月度刹车 · 精确结算"] --> G3[("analytics/gym/&lt;run&gt;/")]
    G4["nutmeg gym verify<br/>复现记分牌"] --> G3
  end
  IN --> RUN

  classDef exp fill:#FFE4E6,stroke:#E11D48,color:#881337
  classDef store fill:#EEF2FF,stroke:#4F46E5,color:#1E1B4B
  classDef src fill:#F1F5F9,stroke:#64748B,color:#0F172A
  class B1,B2,B3 src
  class G2,G4 exp
  class G3 store
```

*图 10　回放 gym：所有输入都是已落盘的日文件，任何规则都能在历史板面上按时间顺序重放。*

- **Dream 退役（2026-10-04）**：常设批准下 5 个夜晚只录到 1 个影子世界、对照账只有 1 行，30 个世界的就绪门在 10-31 前不可达；影子世界的输入本来就是已落盘的日文件，gym 能直接回放。代码、`day.dream` 定时器与 `discovery` 命令已删；`policy_*` / `discovery_*` 表留作空表。
- **规则 v3**（`gym/policies/jczq.py: jczq_rule_v3`，原 `dream_compare.decision_rule_v3`）：期望回报 < 0.5 否决，过线里取最高，最高 < 1 则规则最优＝不出票。`nutmeg gym run --policy jczq_rule_v3 --belief read` 就是当年 Dream 的「研究判断 × 体彩价」口径；`--belief read` 只收 `reads.json` 里开球前写下的 had 判断。
- **回放 gym**（`nutmeg/gym/`）：17:00 体彩快照板 + 上赛季 SP 历史板 + 官方奖金缓存，精确结算，按时间顺序带月度刹车；`gym verify` 复现记分牌（9 月 −4,721 精确吻合）。

---

## 7. 数据对象

### 7.1 运行文件（`.nutmeg-data/`，不进 git）

| 路径 | 内容 |
|---|---|
| `jczq/daily/<日>/` | `sporttery_markets.json` `jczq-legs-base.json` `reads.json` `research-<code>.json` `rubric-<code>.json` `overrides.jsonl` `closing_odds.json` `signals.md` `verdict.html` `judgment-brief.md`；`bold_odds.json`（国际欧赔，`decision-am` 入板时落，来源另记 `bold_odds_source.json`）`judgment-projection.json`（内核投影与文件的逐场比对，`research refresh` 后落） |
| `jczq/jc-results.json` `jc-history.json` `void-matches.json` | 竞彩赛果、上赛季 SP 历史、作废场 |
| `zucai/` | `<期>-issue.json` `-store-ids.json` `-legs-base.json` `-reads.json` `-judgment-v1.json` `-research-m<N>.json` `-rubric-m<N>.json` `-draft.json/.md` `-legs-draft-<渠道>.json` `-zgzcw.json`（人群层市场底座，快照追加）`-clues.jsonl`（人群线索，只追加）`-packet.md/.json`（分析包与旁车，`/zucai-packet` 会话写，起草员草稿转正 `packet promote` 也写这里）`-polymarket.json`（Polymarket 关注度快照，`crowd polymarket`）`-team-load.json`（损耗台账，`load ledger` 与 `research refresh` 旁支）`-bridge.jsonl`（§3 桥的定稿记录，期页写，一期只走一次）`-lineup-watch.json`（首发复核与停售倒计时的推送状态，`zucai-lineup-watch`）`-channel-map.json`（人工对号表，优先）`-channel-map.auto.json`（备料自动落）；`official-results.json` `official-prizes.json` `prize-model.json` |
| `daily/<日>/` | `brief.json/md` `session.md` `decisions.json` `timeline.json` `broadcasts.jsonl` `previews.jsonl` `retro.md` `results-90.json` |
| `betslips.jsonl` | 登记簿（实票 / 试玩、诊断、偏离理由、预测）；2026-10-08 起不再镜像进内核票据表 |
| `daily/<日>/discussion.jsonl` 的问答行 | **行内追问**（2026-11-02）：问 `ask:true`、答 `reply_to`＋状态 / 出处 / 纠正与提案 id / 用时 / 花费 / 模型；无答行的问＝待答；`nutmeg ask …` 与各页「问」读写 |
| `intake/<期>/<id>.<图>` 与 `<id>.json` | **截图收件**（2026-11-02）：Jun 传的 500 截图原件与看图读数（每场面、看不清的格、截图底部注数/金额/倍数、购买状态原文、模型/用时/花费）；登记的票 note 指回原图 |
| `proposals.jsonl` | **待签收件箱**（2026-10-30）：要 Jun 签 / 裁 / 写的提案，只追加事件（建条、再问、回答＝签/改/否/已过时＋原话、执行）；RSI 闭环 `analytics/rsi-loop/inbox.json` 里开着的项以 `RSI-xxxxxx@起始日` 一并列出、回答记在这里；`nutmeg inbox …` 与 `/inbox` 页读写 |
| `corrections.jsonl` | **纠正账**（2026-10-30）：任何数 / 判断被改记一条（旧→新、类型、谁发现、证据、回写去处、状态），只追加事件；`nutmeg correction add/list/status/backfill` 与 `/corrections` 页读写。只记账与路由，真回写仍走 `research override` / 前提纠正 / 记分牌 |
| `notifications/ledger.jsonl` | Telegram 发送账：一次尝试一行，按 kind + key + fingerprint 去重，失败下次同身份重试；2026-10-08 切换时从旧 `state/state.db` 导入 162 条已投递记录，旧库与 `notifications/artifacts/` 随后删除 |
| `scoreboard.json` | **记分牌单一事实源**（tickets、balance_ledger、adjudications、链） |
| `ontology/ontology.db` | 本体内核 |
| `analytics/` | `rsi-loop/` `rubric/` `account/` `gym/` `team_strength.json`（`dream-compare/` 为 Dream 退役前的历史账） |
| `logs/` | 各定时器的 out / err 日志（状态页按日志时刻判断，不默认它是今天的） |
| `agent/events.db` | **事件账**（2026-11-17，类 Super-agent S1）：events（只追加、去重键）与 cursors（各消费者读到第几条）；`nutmeg agent …` 读写，见 §2.4 |
| `agent/slow.json`、`agent/budget.json`（+ `budget.lock`、`triage.lock`） | 慢路径开关（缺失＝关闭）与当天分诊预算（北京日翻页），见 §2.4 |
| `agent/budget-lanes.json` | 预算车道账（S5，2026-11-17）：按北京日记各车道（`triage`、`packet_draft`）次数与标价、未结占位；跨车道日总 / 周总闸读它，留 21 天 |
| `zucai/drafts/<期>/<run_id>/` | 分析包起草员草稿（S5.1，默认关闭）：`<期>-packet.json/md`、§1c-e 产物、`manifest.json`（输入 sha、档位、成本、就位时刻）、`calls.jsonl`、`check.json`；`stats.json` 是停售后的盲测指标。live 包只由 `packet promote` 写 |

### 7.2 内核（基线 schema 1，55 张表；2026-10-13 重排）

2026-10-13 Jun 裁定「清理删除」（推翻 10-03 §5「迁移链不压基线」）：47 步迁移链压成一条 `baseline_2026_10_13`，130 张从未有过一行数据的表连同 9 份 schema 模块删除（`migrations.py` 4,842→811 行）；老库由 `run_migrations` 原地重排（断言退役表全空 → 删表与引用它们的 `actions` 触发器 → 补齐新建路径种下的 22 条权限 → 账本换成 1 行），数据行不动。旧链 47 条账本与 DDL 冻结为 `tests/ontology/golden/legacy_schema_47.sql`（重排测试的夹具）；新建库 DDL 冻结为 `golden/fresh_schema.sql`。证据：`evidence/2026-10-13-kernel-schema-baseline.md`。

| 表族 | 张数 | 用途 | 备注 |
|---|---|---|---|
| `actions` `action_permissions` `policy_versions` `outbox_events` `historical_replay_runs` | 5 | Action 账本、权限（145 条）、事件出站 | 所有写入经 Action |
| `source_runs` `source_artifacts` `artifact_retrievals` | 3 | 来源与原件 | `source_runs` 空但被 `artifact_retrievals` 外键指向 |
| `competitions` `competition_editions` `teams` `venues` `matches` `match_revisions` `team_appearances` `external_identifiers` `entity_aliases` | 9 | 身份（只认显式映射，RULEBOOK g-scope） | `venues` 空 |
| `market_definitions` `selection_definitions` `market_quotes` `market_snapshots` `market_snapshot_quotes` | 5 | 报价与去水快照 | |
| `forecast_series` `forecast_revisions` `evidence_bundles` `factor_families` `factor_definitions` `factor_applications` `observations` | 7 | 判断唯一事实（revision 带 `kind / board_key / judgment_json`）、因子 | `nutmeg judgment project` 投影；`evidence_bundles` / `factor_*` / `observations` 空 |
| `tickets` `ticket_proposals` `bet_legs` `match_outcomes` `cash_accounts` `cash_transactions` `bet_leg_settlements` `ticket_settlements` `zucai_fixed_prize_policy_revisions` `zucai_capital_plans` | 10 | 票据（07-22 的 6 行历史）、赛果、资金 | 2026-10-08 起 `betslip register` 不写内核票；钱的事实源 = `betslips.jsonl` + `scoreboard.json`；结算两表空 |
| `rsi_*` | 8 | 实验、义务、观察、结账、判决、部署、修正 | `nutmeg rsi status` |
| `scoreboard_observations` `scoreboard_shadow_reviews` `scoreboard_authority` | 3 | 记分牌镜像 | |
| `adjudications` `predictions` `flag_instances` `operator_projection_cursors` | 4 | 裁决、预测账、旗、出站游标 | `flag_instances` 空 |
| `schema_migrations` | 1 | 账本 | 1 行 |

删除的 130 张：`operator_*` 77（09-04〜09-10 的双泳道操作台）、`policy_*` / `discovery_*` / `exploration_*` 20（Dream 影子库）、`official_*` 4、`claims` / `persons` / `decision_sessions` / `scenarios` / `reliability_*` / `release_approvals` / `budget_policies` / `entity_merges` / `agent_proposals` / `precedent_links` / 票据工作台（`ticket_batch_revisions` 等 5）/ `zucai_prize_table_*` 等 29。留下的 11 张空表：7 张有现役写入路径（结算两表、`factor_definitions`、`flag_instances`、`observations`、`source_runs`、`historical_replay_runs`），4 张被有数据表的外键指向（`venues`、`evidence_bundles`、`zucai_fixed_prize_policy_revisions`、`factor_families`）。

运维规则见 `docs/ontology-kernel-operations.md`。

---

## 8. 全量分析过程（证据链）

每一步都是「复盘或回放 → 证据文档 → 规则或结构变更」，证据在 `docs/superpowers/evidence/`。

| 日期 | 发现 | 结论与变更 | 证据 |
|---|---|---|---|
| 07-07 | 旧 tiered/bold/Poisson 引擎无法自证 | M2 切换为决策本体五动词（sense → read → express → reconcile → calibrate） | `specs/2026-07-06-decision-ontology-design.md` |
| 08-23 | 规则散在记忆和聊天里 | 记分牌单一事实源 + SOP 三件套 | 计划已执行删除（git 历史）；现行条文见 SOP 三件套 |
| 09-18 至 09-22 | 判据从没被逐条结账 | RSI 实验进内核、每日闭环、T13 因子注册表、语料 v2 | `specs/2026-09-18-rsi-experiment-persistence-design.md` `evidence/2026-09-22-rsi-closed-loop-first-run.md` `evidence/2026-09-22-experiment-sample-inventory.md` |
| 09-23 | Read 全抄市场，F9 恒 0 | 研究表态契约 stance | `specs/2026-09-23-research-stance-contract-design.md` |
| 09-26 | 规则太严，帽内连续零解 | strength-v2：强弱天平、赔率作噪声识别器 | 计划已执行删除（git 历史）；现行条文见宪法 §2 |
| 09-27 | 19 条判断类码无一正向实证 | 规则瘦身：只有正向实证的规则能拦截 | `evidence/2026-09-27-rule-diet.md` |
| 09-30 | 两天表态面 16/16 全对而拨动净负 | 拨动必须有官宣 / 确证结构证据做锚；F13/F14 登记；登记即诊断、复盘编码器 | `evidence/2026-09-30-project-review-follow-ups.md` |
| 10-01 | GPT 平行链与主循环互不为输入；判断住在多份文件 | 设计系列 8 项：GPT 链停用、真票入内核、评估换轴、判断唯一事实、内核瘦身勘察、身份链、月度止损、Dream v3 | `evidence/2026-10-01-design-series.md` |
| 10-01 | **403 天回放**：帽内 max-P −20%（CI 不含 0）、任九 −58%；大热两两上赛季 −18.8%；大热校准样本外 +4.7pp 但体彩价 ROI −10.9%；实力模型前瞻 null | **定位转向**：机器＝风控官 + 账房 + 实验员，人＝下注者 | `evidence/2026-10-01-replay-gym.md` `evidence/2026-10-01-history-expansion.md` `evidence/2026-10-01-price-edge-validation.md` `evidence/2026-10-01-team-strength-prospective.md` |
| 10-01 | 足彩初稿不能省；任九 P 与中奖奖金反相关 | 机器初稿（处方忠实）+ 奖金模型（b≈1） | `evidence/2026-10-01-design-series.md` §11 |
| 10-02 | 判断的「程度」是手写数字，无法逐项检验 | rubric r1 类型化问题表 + 协议级聚合 + 读者 B 两读 + K1 + 逐项因子 | `specs/2026-10-02-rubric-judgment-contract-design.md` |
| 10-02 | **历史重打分**（260 份研究、190 行有赛果）：公开缺阵 / 门将 / 中轴受损成立时所押方向比市场少中 6–11pp；只有弱方路径 +2.3（n=100）与轮换 +2.4（n=27）为正 | 事实项上限大概率偏高，待前瞻 n≥60 再调；非前瞻，不定权重 | `evidence/2026-10-02-rubric-judgment-contract.md` §6 |
| 10-02 | 改判与人的判断都没有按理由结账 | 改判落到 rubric 项 + 封闭理由；人的偏离登记 + 账房按理由结账；rubric 版本治理 | 同上 §5 |
| 10-03 | **过度设计审计**：185 张表 142 张空、operator 78 张表共 2 行；Dream 5 夜录 1 个世界；RSI 判决 0；审计门已无 ERROR 路径；143 条命令 | 瘦身五波：删旧版服务层、机器构票工具、operator 代码、Dream（规则 v3 迁入 gym）；闭环 12→9 步；`nutmeg/` 116,572→59,784 行，命令 143→77；审计门一组与研究入库拒收逻辑未动 | `evidence/2026-10-03-overdesign-audit.md` |
| 10-05 | **语料重建让前瞻样本倒退**：足彩期结算后竞彩行被足彩孪生行替换（F9 丢 6、F5 丢 3）；模糊去重把 83 场不同比赛当成孪生丢掉；同一场比赛跨日重复让 F5 多数 1 场 | 去重修正 + 样本账（首次入选即冻结，只增不减，剔除留痕）；用内核里记录的 `inputs_hash` 逐位复原 7 个历史快照作创世 | `evidence/2026-10-05-sample-ledger.md` |
| 10-08 | **第二轮瘦身审计**：同一推导多处各算且已出分歧（内核比 jc-results 少 27 场赛果、channel-map 10 份、Read 两套构建器）；`ledger_writeback` 10 月 0 注入账；规则层自相矛盾（RULEBOOK §0 vs §1–7、分析员 tilt 前后矛盾） | 死链删除（产品读侧 2,405→300 行、内核证据 / 会话 / 可靠性 / 票据写入链、decision-web v1 路由）；赛果 / Read / 每场行 / 去水等收成单一来源；通知改 `notify()` + JSONL；`ledger_writeback` 退役；RULEBOOK §1–7 归档；`nutmeg/` 61,871→50,629 行 | `evidence/2026-10-08-slim-round-2.md` |
| 10-12/13 | **运维体检**：rsi 闭环 21/21 天零失败但「跑了看不出坏」——F9 天平义务对竞彩/足彩重叠场（内核双 match_id）永不履行、sweep 每小时报红无人看；10-10 腰斩场未进 void-matches 卡住封存；plist `;` 串联吞前段退出码；decision-web 手工进程跑旧代码 | `rsi balance` 认两侧身份；void 补录；`ops-run` 包装 + `runs.jsonl` + ops-status 列失败段；`decision.web` 进 launchd；loop 沿用判决合并一行；grade-rx 改取最近已截止期；closing_odds 停写 per_book；文档五处漂移修正 | `evidence/2026-10-12-ops-audit.md` |
| 10-13 | **审计门一组删除**（10-03 §6.2 / 10-08 §7.2 两轮被自动模式拦下、Jun 授权）：ERROR 通道自 09-27 起为空、`*-rx.json` 自 26133 无新文件、记分牌权威/影子期无人调用 | 删 `decision-audit-legs` / `decision-explain-faces` / `decision-adjudicate` / `zucai-deployment-gate` / `zucai-ledger` / `workflow *` / `scoreboard *`（9 条）与 `legs_audit`（1,490→104 行只剩词典）、`adjudication_sheet` / `audit_override` / `zucai_deployment` / `zucai_ticket` / `rx_ingest` / `nutmeg/scoreboard/`、`zucai_official.settle_ledger`、settle 的 grade-rx 步、内核 `record_shadow_review` / `approve_cutover` / `count_adjudications`；`nutmeg/` 51,728→47,484 行；CLAUDE/AGENTS「出票硬门」改为 `betslip preview` V1/V2 | `evidence/2026-10-13-audit-gate-removal.md` |
| 10-13 | **内核基线重排**（Jun 裁「清理删除」，推翻 10-03 §5）：185 张表里 141 张空、97 张是已删操作台 / Dream 的残骸，迁移链锁着删不掉 | 47 步链压成 `baseline_2026_10_13`；删 130 表 / 9 schema 模块 / 11 份按步号写的测试；老库原地重排（退役表断言为空、补 22 条权限、账本 47→1 行，数据行不动）；旧链冻结为 `golden/legacy_schema_47.sql` 做重排测试夹具；`nutmeg/` 47,523→37,904 行 | `evidence/2026-10-13-kernel-schema-baseline.md` |
| 10-02 | 运行层体检：空盘日 Dream / 深研崩溃、因子提案会 KeyError、R1 显示为 0、播报内容过时、F2 不可能结账 | 空盘跳过、提案解析 rubric 因子、R1 按观测数、播报换内容、F2/F1c 退役、足彩 legs-base 自动化、早盘空盘不再报失败 | 同上 §7，`evidence/2026-10-02-ops-review.md` |

> [!NOTE]
> **当前判断力的诚实读数**（2026-11-23 快照，以 `nutmeg rsi status` 为准）：F9（程度判断）残差 −0.6pp、区间 [−1.1, +0.1]，即 belief≈市场，r3 之后已无拨动场；结构判断 F14 已按冻结原文证伪（2026-10-19），接替的 F14b 在途（98/120，+8.2 [−9.4, +23.0]，不过 N0 地板），按现速 12 月初到数；热门带 F10 2026-11-04 前瞻结账 survived（n=150，[+3.1, +16.5]），未 deploy、只进分析包「热门带」列；F17、CR2 已判证伪；许可证 F18 持证组 7/60，按现速到期前到不了。系统的产出是**少亏多少 + 证伪了几条**；这两个数现在各自从哪里读、读出来是多少，见 `docs/superpowers/evidence/2026-11-23-metrics-and-decision-points.md`。

---

## 9. 工程流程

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontSize": "16px", "lineColor": "#64748B", "clusterBkg": "#FBFCFE", "clusterBorder": "#CBD5E1", "edgeLabelBackground": "#FFFFFF", "primaryTextColor": "#0F172A"}, "flowchart": {"curve": "basis", "padding": 12, "nodeSpacing": 30, "rankSpacing": 42}}}%%
flowchart TB
  subgraph DESIGN["设计与实现"]
    direction LR
    Q["问题<br/>复盘 · 回放 · Jun 提问"] --> SP["设计 spec<br/>superpowers/specs"] --> PL["实施计划<br/>superpowers/plans<br/>只放未完成<br/>已完成归档 archive/"] --> TDD["测试先行实现<br/>uv run pytest"]
  end
  subgraph LAND["落地与同步"]
    direction LR
    EV["证据<br/>superpowers/evidence"] --> SOPS["SOP 三件套<br/>宪法 · 执行清单 · 规则表"] --> DOC["架构文档 · README<br/>定时数据流文档"] --> MEM["记忆<br/>memory/"]
  end
  DESIGN --> LAND

  classDef jud fill:#F3E8FF,stroke:#9333EA,color:#3B0764
  classDef acc fill:#DCFCE7,stroke:#16A34A,color:#14532D
  class Q,SP,PL,TDD jud
  class EV,SOPS,DOC,MEM acc
```

*图 11　工程流程：从问题到证据，再同步到规则、文档与记忆。*

- **写代码的四条纪律**（2026-10-08，取自 Karpathy 编码准则，按本项目改写）：
  1. **先想清楚**：动手前写下假设和验收标准；有歧义时按人性博弈自行定案并写明理由（Jun 10-06），只有真正属于 Jun 的决定才停下来问。
  2. **最少代码**：只做被要求的；只用一次的东西不抽象；不加没人用的开关和参数；不为不可能的情况写防御，但旁路失败必须可见（`⚠️` 行或日志），不许静默吞掉。**同一推导只许一处实现**（§1 模块表的「共享」行），`tests/test_single_source.py` 守卫：第二份副本在提交时就失败。
  3. **精准修改**：每一行改动都能追溯到任务；自己改动造成的孤儿当场删；顺手看到的无关死代码不顺手删，留给死代码周报和瘦身任务。
  4. **以验证收尾**：任务先改写成可检验的标准（测试先行）；行为改变在沙盒副本上做前后对比，数字写进提交信息；跑 `/verify` 再提交。
- **死代码周报**：每周一 09:20 `scripts/deadcode_report.py` 从现役入口走 import 图，列出走不到的模块、无引用和只有测试在用的定义，只报告不拦截；有候选时 `ops-status` 待办里出现一行。
- **版图快照**：`nutmeg ops-snapshot [--out <文件>] [--days 7]` 只读，一份 JSON 出齐结构数字（代码规模、内核表与空表、作业定义/安装/装载、近几天各作业成败、实验状态、待签积压）；每块独立取数，读不出的块只留 `_error`。不带票面、资金与账号。两次快照相比就是结构变化。
- **验证**：`make verify`（ruff + compileall + pytest）；全量约 2.5 分钟；改了账务、结算、审票、判决、计数任何一条链路，另在生产数据的沙盒副本上做改前改后的输出比对（做法见 `docs/superpowers/evidence/2026-11-23-project-upgrade.md` 第 5 节）；提交前看真实退出码，不用 `| tail` 吞掉它。
- **提交**：只用显式路径 `git add <path>`，绝不 `-A/-u`；实验输出文件由 10:45 闭环自动提交（`--no-verify`，只提交 `experiments/` 三个文件）。
- **定时器**：plist 单一来源 `ops/launchd/`（2026-12-22 起是模板，路径用占位符；安装走 `scripts/install_launchd.sh`，默认只显示差异，`--install` 才写入装载，仍要 Jun 当次同意）；新增或退役必须同一提交更新 `day_runs.JOBS`（运行记录页的证据来源）、本文 2.1 与 `docs/ops/2026-09-20-scheduled-dataflows.md`。
- **数据**：`.nutmeg-data/` 不进 git；研究原件只读，改判走 `research override`。
- **模型分档**：深研继承默认（opus），逻辑层解释用 sonnet，读者 B 用 haiku（`NUTMEG_MODEL_*`）。
- **图的校验**：`npx -y @mermaid-js/mermaid-cli@11.4.2 -i x.mmd -o x.png -w 1800`，逐张渲染后看图再提交。

---

## 10. 文档地图

| 想知道 | 读 | 状态 |
|---|---|---|
| 现役结构与流程 | 本文 | 权威 |
| 本文的 Word 版 | `docs/ARCHITECTURE.docx`，按需由 `python3 scripts/build_architecture_docx.py` 生成（需 pandoc、npx、LibreOffice、带 python-docx 与 PyMuPDF 的 python3，如 conda base）；2026-10-05 起不进 git | 快照；本文改动后重新生成，冲突以本文为准 |
| 原则、规则、执行 | `docs/sop/CONSTITUTION.md` `RULEBOOK.md` `RUNBOOK.md` | 权威 |
| 每条规则、阈值、做法是谁定的、凭什么、要改走哪条路 | `docs/sop/OWNERSHIP.md`（归属账，只存这一处；`tests/test_wealth_pointers.py` 守它点名的证据与常量） | 权威 |
| 迭代回路现在卡在哪 | `uv run nutmeg retro loop`；每步的入口与产物见本文 §5.6 | 命令是事实源 |
| 等 Jun 定的事 | `docs/superpowers/plans/2026-11-23-decisions-for-jun.md`（续 `2026-11-18-project-tidy-up.md` 第三节） | 清单 |
| 2026-11-23 以前的逐期分析包、复盘与旧引擎记录 | `docs/superpowers/archive/2026-11/claude-memory/INDEX.md` | 只供查找；不是现行规则 |
| 旧判决表 k–s 条文与 audit 代码映射（C0–C19） | `docs/sop/RULEBOOK-archive.md` | 只供查找（2026-09-27 规则瘦身后全部降级） |
| RUNBOOK 各步的出生事故全文 | `docs/sop/INCIDENTS.md` | 事故档案（按步骤编号索引） |
| 深度分析与审票的现役流程 | `docs/jczq-mixed-bet-judge-process.md` | 权威 |
| 定时任务与断流后果 | `docs/ops/2026-09-20-scheduled-dataflows.md` | 权威 |
| 内核运维 | `docs/ontology-kernel-operations.md` | 权威 |
| 实体知识 | `docs/research/INDEX.md`；画像在 store 的 `profile_notes` | 权威 |
| 某个组件为什么这样设计 | `docs/superpowers/specs/<日>-<主题>-design.md` | 设计原件；被后续 spec 或本文取代的部分以后者为准 |
| 某个变更是否落地、数字是多少 | `docs/superpowers/evidence/` | 证据 |
| 人群层为什么从奖金反推、CR 假说怎么结账 | `docs/superpowers/specs/2026-10-07-zucai-crowd-notebook-design.md`（r2）、`docs/superpowers/plans/2026-10-07-zucai-crowd-notebook.md`、RULEBOOK「十」 | 设计原件 / 计划 / 规则 |
| 类 Super-agent（事件层、路由、看门狗、慢路径、起草员） | `docs/superpowers/specs/2026-11-16-nutmeg-super-agent-design.md`、`docs/superpowers/plans/2026-11-17-super-agent-roadmap.md` | 设计原件 / 总规划 |
| 竞彩虚拟规则赛（arena） | `docs/superpowers/specs/2026-11-07-jczq-arena-design.md` | 设计原件 |
| RSI 序贯三看与出口分道 | `docs/superpowers/specs/2026-11-16-rsi-fast-lane-design.md` | 设计原件 |
| decision-web 应用端 | `docs/superpowers/plans/2026-10-27-product-surface-decision-web.md` | 计划（已上线，暂无独立设计文档） |
| 足彩分析包怎么出、当天会话从哪开始 | `.claude/commands/zucai-packet.md`、`.claude/commands/today.md` | 现役命令 |
| 完整足彩 SOP、线程状态与派活、端到端验证的技能 | `.agents/skills/zucai-sop/SKILL.md`、`.agents/skills/nutmeg-front-desk/SKILL.md`、`.agents/skills/verify/SKILL.md` | 现役技能 |
| 系统版图页的本地源 | `docs/system-map/<日>/`（数字取自 `nutmeg ops-snapshot`） | 快照 |
| 工程背景（M1–M6 产品化） | `docs/superpowers/specs/2026-08-24-nutmeg-intelligence-os-design.md` | 历史设计；工作区与治理思路仍有效 |
| `run-strict` 与 `build-context`（08:00 入板、08:10 结算、17:15 刷板共用的脚本） | `docs/nutmeg-scheduler-operations.md` | 现役（已退役段落 2026-11-18 删去） |
| 2026-07-07 之前的引擎 | tag `v0.4.0` | 已废止，勿据此决策 |

---

## 11. 术语表

| 术语 | 含义 |
|---|---|
| 竞彩（JCZQ） | 体彩竞彩足球，固定赔率，单关或串关 |
| 胜负彩 / 任九 | 传统足彩，一期 14 场；胜负彩须 14 场全对，任九任选 9 场全对；奖池分奖 |
| 板面 / 期 | 竞彩当日在售场次 / 足彩的一期 14 场 |
| fair / prior | 去水后的市场概率 |
| belief | 判断概率，即 Read 里的分布 |
| tilt / shift | 判断相对市场的拨动，单位 pp |
| Read | 一场比赛的判断记录（prior、belief、表态、rubric 视图），落为内核 forecast revision |
| 表态 stance | 研究押的面、结构（单选 / 双选 / 全包）与一句作废条件 |
| rubric r1 | 15 项类型化问题表；每项给成立概率、来源、采集时间，可弃权 |
| 协议级聚合 | 分阶段合取、一票作废的聚合规则：事实层无成立项则不拨动 |
| 强制弃权 | 答「是」却没有来源或来源晚于开球，校验器把该项改为弃权并留痕 |
| 读者 A / 读者 B | 深研分析员 / 只读证据层的系统一读者；两者逐项一致性记为 κ（Cohen's kappa） |
| 处方 / 初稿 | 研究给出的面集合 / 机器把处方面装进注金帽的首版票面 |
| 裸单 / 双选 / 全包 | 一场只押一面 / 两面 / 三面 |
| 帽 | 单期或单日注金上限；刹车期单票 ¥400（机器初稿的刹车档同数，Jun 2026-12-28） |
| 审票 V1 / V2 / V3 | 期望回报 < 0.5 否决 / 与已购票共享裸单否决 / 倍投或重注警告 |
| 判断溢价 | 判断概率相对市场概率给票面带来的期望回报倍数；全包面恒为 1 |
| 记分牌 | `scoreboard.json`，实票与复盘的单一事实源 |
| 前瞻 | 产物时刻早于开球，赛后补的不算 |
| n_min / falsifier | 实验结账所需样本量 / 冻结的证伪判据 |
| 并集样本池 | 足彩在售期场次优先，加竞彩全板，每天深研预算 10000 场（2026-10-25 Jun，原 40；瓶颈只剩开球前研完） |
| legs-base | 一天或一期的腿基表：面、判断、标签、face_status |
| store-ids | 足彩场次到内核 match_id 与 fair 的映射 |
| 空盘 | 体彩一场都没开售（假期、停赛、尚未开售），记为合法、不报失败 |
| 月池 | 实质净额 ≤ −¥15,000 后每期预算砍半 |
| EXP 探索票 | 只给预登记实验、每日 ≤¥30 的小额票 |
| 人群层 | 从官方任九奖金反推全国人群相对市场多买/少买哪类面（3.4） |
| CR 假说 / γ | 人群偏离假说（RSI 实验，`CR` 前缀）/ 每多开一个触发面任九奖金的变化（负＝人群多买） |
| 线索 Clue | 已签字的 CR 假说在本期板面的触发面；⚑ advisory（未 deploy，只看不用）/ ● 约束（已 deploy） |
| cover / fade | 人群少买的面值得盖 / 人群多买的面中了也分得少，别把全包名额花在它上面 |

---

## 12. 版本记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v1.0 | 2026-10-02 | 首版：现役结构总图，取代 2026-08 Intelligence OS 设计成为结构权威 |
| v1.1 | 2026-10-02 | 统一配色与图例、元信息、目录、提示框、图题、术语表、版本记录；10 张图重排版（研究流、足彩初稿、审票、状态机、闭环、Dream 改为分行布局）；rubric 项数更正为 15；随附 Word 版与生成脚本 |
| v1.2 | 2026-10-05 | 过度设计审计瘦身（第 0–4 波）：内核路径写死（删 `ontology_v2` 开关与 v1 JSONL 动词路径）；删旧版服务层、机器构票工具（`zucai-candidates`/`zucai-optimize`/`zucai-ticket`/`plan *`）、operator 与受保护票代码（表留空）；Dream/Discovery 退役，规则 v3 迁入 gym（`--belief read`）；RSI 闭环 12→9 步；launchd 14→13；命令 143→77，`nutmeg/` 116,572→59,784 行。审计门、裁决单、zucai 账本、记分牌权威命令与研究入库拒收逻辑未动 |
| v1.3 | 2026-10-07 | 新增 3.4 人群层（官方奖金反推人群偏离、CR 假说、线索与人群地图，图 6；原图 6–10 顺延为 7–11）；总图加 zgzcw 源与人群层节点；定时任务表、实验清单、运行文件、文档地图、术语表同步 |
| v1.4 | 2026-10-08 | 第二轮瘦身：共享模块行（赛果 / 每场行 / 面 / 去水 / 抓取只许一处实现）；`jczq.research` 末步改 `research refresh`；内核结算赛果改 `jc-results`；图 7 登记簿不再写内核；通知账本；内核表族注明已删代码的空表；证据链 10-08 行；文档地图加 RULEBOOK 归档与深研流程；`nutmeg/` 61,871→50,629 行、256 模块 |
| v1.5 | 2026-10-08 | §9 加写代码四条纪律（Karpathy 编码准则按本项目改写）与单一来源守卫测试；新增定时器 `ops.deadcode`（每周一死代码周报，launchd 13→14） |
| v1.6 | 2026-10-19 | §5 RSI：判决协议 v2（按登记 bound 判、单次结账、到期、CI 只取决于样本集合、前瞻门）、出口字段与观察型、落位守卫；实验清单重排（F14/F11 v2 证伪、F14b/K2 登记、六项退役、R0/R1 转运维指标）；图 9 第 4/5 步；rubric r2 上限退役 |
| v1.7 | 2026-10-20 | §5：F19 价内/未价判据对象化接入结账；语料去重并入板面通路孪生的研究标签（10-10 起 65 场曾丢失）；rubric r3（`F_suspension` 上限退役，起无拨动项） |
| v1.8 | 2026-11-07 | 新增独立分析线「竞彩虚拟规则赛」`nutmeg/decision/arena/` 与定时器 `arena.freeze`、`arena.settle`（全程虚拟，账本 `jczq/arena/`，不进净值和判断层，设计见 specs/2026-11-07-jczq-arena-design.md）；launchd 计数按实际更新为 21 |
| v1.9 | 2026-11-13 | 运维：`ops-run` 发现某段死在 claude 无人值守登录上时推一次通知（`ops.claude-auth`，一天一次）；`ops-status` 新增「仓里有定义、未安装」一节（`uninstalled_definitions`）；`day_runs.JOBS` 补 `decision.lanip`；`/api/day` 的待签积压按页面时钟算。删除无入口的 `public_report.py` 与模板（备份在仓库外）、无引用的 `update_duty_definition`。页眉版本号补齐（v1.8 当时漏改） |
| v1.10 | 2026-11-13 | 账房：月账（实质余量之后一行）与账房页新增「买前预审」——实购票里开球前留过同一张预审痕的张数（`preview_coverage.py`，只读；竞彩按同日同场次、足彩按同期同票面，购买时刻不入账所以以开球为界）。运维：`nutmeg ops-snapshot` 只读出一份结构快照 JSON（代码规模、内核表与空表、作业定义/安装/装载、近几天各作业成败、实验状态、待签积压），系统版图页的数字从它来（`system_snapshot.py`）。删除无引用的 `ActionService.unit_of_work`、`CapitalRepository.all_latest` |
| v1.11 | 2026-11-13 | Jun 签 P-574c4d0b / P-f3689160 后的一组收缩与治理：①待签提案带默认动作与到期时刻，到期没答按默认动作落账（`proposals.expire`，`inbox terms`；宪法 §6）；②读者 B 改抽样（约一成）；③损耗台账停逐场义务与机器旗标，删 `rsi team-load`；④分析包 §1 自 26165 起拆主表六列 + 折叠附表；⑤判断类新实验登记前必须带外部样本证据（`rsi_prereg.require_external_first`）。审票新增 V6 提醒：任九票「中了估派多少、不回本的概率」（`review.win_prize`，只提醒）。删除从未生效的 `decision.lanip` 作业定义（内网域名未配置）。此前悬空的白防线、SOP 恢复、别名与预筛脚本同日分主题入库 |
| v1.12 | 2026-11-13 | 受 Jun 委托清理旧待签：判死面不再在 belief 里清零（`stance.research_belief` 去掉 `alive`，与宪法 §2 对齐，P-70233890）；首发巡检在没有实票时看试玩票 B1 里名单停售前可见的许可胆（`lineup_watch.trial_faces`，P-7909d59a）；分析包六条件 ②④⑤ 的计数口径写明（P-4c457607）。无人值守登录凭据同日重建 |
| v1.13 | 2026-11-16 | 前沿调研后的改造（证据 `evidence/2026-11-16-frontier-retrofit.md`）：`prices.devig_power`（偏差修正去水，只供预筛）；奖金缓存留 `pool_after`，新增 `pool_ev.py` 与 `nutmeg crowd pool`（胜负彩滚存期望行，分析包 §0 只展示）；`rsi register` 打印可检出效应；研究记录加原句在页核验、荐彩赔率页个数、WebSearch 次数；止损数字四处由 −¥3,000 更正为 −¥8,000。belief、票面 P、V1、门槛均未动 |
| v1.14 | 2026-11-16 | 同日第二轮：边线场 `tier_edge.py` 与 `judgment tier-edges`（系统 P 离档位线 ≤2pp 或修正口径会换档，只展示）；审票 V6 在单注过 1 万元时加税后数；承重事实独立核验 `fact_check.py` 与 `research fact-check`（试点，手动）；分析包命令加「热门带」读法、边线场一行、售日复核升档难于降档；§3.3 补注 b≈1 是热场 1.12 / 冷场 0.74 的混合且选场不能当杠杆。定案：belief 不切换去水口径。待签三条 P-2b35951f / P-6736c958 / P-04cd21af |
| v1.15 | 2026-11-16 | 同日第三轮：任九 V1 行加「只能当上界读」（`review.RENJIU_V1_NOTE`；1,264 次预审 V1 全在 0.82–0.86、从未否决，重新锚定待签 P-d5074390）；`fact_check` 核验员回页面发布日期、汇总分出「反证晚于研究」；独立核验试点三期 125 条（证据 8.8）；RULEBOOK 十加人群平局对照读数 |
| v1.16 | 2026-11-16 | 逐场判断：承重事实核验接进截止日备料（`rsi_wiring.after_prep`，11:00 档核全部、之后只核换过的研究，4 路并行）；`research fact-flags` 逐场归位反证（锚方 / 弱方），分析包「锚方中轴」列、条件④与售日复核第四件据此只降不升；RUNBOOK B0 与定时数据流文档同步 |
| v1.17 | 2026-11-16 | 承重事实核验默认只核可单选档（A/B/b，`fact_check.single_candidates`；`--all` 全核）：r3 下研究事实只经六条件决定能不能单，C/D 档与双选排除面不受研究事实影响；费用约 $3.9 → $1.3/期 |
| v1.18 | 2026-11-16 | 实验层：标准化预筛跑器 `prescreen.py` 与 `rsi prescreen fetch|run|ledger`（固定样本表、冻结切分、同概率档对照、开发段过了才揭留出段、试验账与族级 BH、产出 `external_prescreen`）；人群层规则语言 `crowd_trigger.validate` 加 `fields` 参数供其复用 |
| v1.19 | 2026-11-16 | 出口分道落地（Jun 对话同意修正案第①条的两道）：`rsi_prereg.lane` / `registry_lane`；展示道的研究类因子免外部证据、列标签给当前监测读数（`lab.evidence_label(lane=)`）、结账后继续 grade；能回溯的因子用 `rsi register --from-trial` 从预筛试验账取外部证据；预筛字段补休息天数 / 休息差 / 大小球 / 价差 |
| v1.20 | 2026-11-16 | RSI 序贯三看（O'Brien–Fleming 3.471 / 2.454，z≤−1 提前止损，`falsifier.looks`）、无 `date_to` 登记 182 天到期、决策道新判断类登记的第二证据（`final_z` / 试验账证据）；列标签加「提前成立 / 提前止损」。沙盒：F17 第一看提前止损。CLAUDE.md / AGENTS.md 指针同步 |
| v1.21 | 2026-11-16 | 收尾定案：任九审票 V1 按税后（`review._with_tax`，胜负彩因 V1 只建模一等奖不扣税）；RULEBOOK 规则 a 补条「边线场按低一档」与「售日只重研有新事实的场」；证据 8.12 |
| v1.22 | 2026-11-17 | 类 Super-agent S1：事件账 `agent/events.db`、十个接缝、内核 outbox 只读桥、线程状态卡与 `nutmeg agent brief|card|timeline|sync|topics`（§2.4、§7.1）；不改任何调度、零模型调用。CLAUDE.md / AGENTS.md 触发短语同步 |
| v1.23 | 2026-11-17 | 类 Super-agent S2 / S3：业务日历 + 规则路由（`agent run|jobs`、作业表、白名单）、看门狗（`agent watchdog`）、钱包对账（`wallet snapshot|status`）、周决定清单（`inbox digest`）、`/agent` 线程页；两个常驻 / 定时作业已合入未装载（§2.1、§2.4）；S1 复审修正（状态卡按 check_delivery 同一定位数研究、内核桥北京时间与分批）|
| v1.24 | 2026-11-17 | 类 Super-agent S4 慢路径合入、**默认关闭**：分诊员（`agent triage`）、白名单派发（`agent dispatch`，路由侧复核）、预算与降级（日 20 / 时 6 / $3，登录失效只走规则）、开关（`agent slow …`，只认专门起草且 Jun 本人签过的对应提案）、`agent say / replies / budget`、运维卡「慢路径」一行、前台路由技能 `nutmeg-front-desk`（§2.4、§7.1）。沙盒演练与启用待 Jun 同意（证据 `docs/superpowers/evidence/<日>-s4-sandbox-and-auth-drill.md` 尚未产出）。CLAUDE.md / AGENTS.md 触发短语同步；AGENTS.md 与 OpenClaw 说明里已退役路由的描述改为指向前台技能 |
| v1.25 | 2026-11-17 | 类 Super-agent S5 执行者（P0–P2）合入、**默认关闭**：模型层失败带 stderr 尾部、额度用尽按环境停摆（研究 `outage`、核验失败退 1）、闭合调用 `run_claude_closed`；截图路径绝对化；竞足竞赛赛季闸门（`arena/seasons.py`）；预筛纯函数（`dev_only`、`run_mask`、`bh`、`fd_fingerprint`，登记口径不变）；分析包起草员 `nutmeg packet draft|drafts|promote|draft-stats`、`packet-check --draft`、预算车道、`ARG_SCHEMA` 精确白名单、停售前 9 小时定时器（§2.4、§7.1）。§0 命令只读核实证据 `evidence/2026-11-17-s5-section-readonly.md`；真调用校准与启用待 Jun 同意。S5.2 探索员暂缓、S5.3 批量提名待族口径签字 |
| v1.26 | 2026-11-17 | `nutmeg agent metrics`：阶段门 B 周度量（`nutmeg/agent/metrics.py`，只读事件账与作业表）；待签提案一页清与后续工作计划 `plans/2026-11-17-open-decisions-and-worklist.md` |
| v1.27 | 2026-11-17 | 门 A 前的三处收口：①体彩未开售的上午 `decision-am` 退出 0（判定只有一处 `market_data.only_nothing_on_sale`，`run-strict` 共用），10:00 深研链不再记成失败段；②路由沙盒演练 `scripts/agent_router_rehearsal.py`（生产事件重放 + 26165 全期时间线，路由与看门狗，假作业假推送，42/42），门 B「重复副作用」改按作业键去掉事件序号数，`retry_after_watchdog` 重试前先看卡（已就位不重试），同一线程同时卡住的作业合成一条 `job_stuck`；③期页头部加「中了大约拿多少」（初稿各任九形的审票 V6 原句 + 胜负彩滚存行，只展示；P-f3689160 的期页那一半） |
| v1.28 | 2026-11-18 | 文档事实更正（不改规则）：§1 模块表补 `agent` / `notifications` / `services` / `analytics` / `storage` / `product` / `domain`；§2.1 作业数改为 22 份定义、20 个已装载，定时任务表与图 2 补 `jczq.research-pm` / `schedule.fixtures` / `zucai.lineups` / `arena.freeze` / `arena.settle`，`ops-run` 包装清单与 `decision.web` 参数按 plist；深研预算统一为 10000 场/日；§5.2 实验清单重拍为 2026-11-18 快照，图 9 第 4 步补 F19、N0；§7.1 补现役运行文件；§10 文档地图补入口；页眉版本号补齐、本表两处行序理顺。同日整体整理（六路只读审计，证据 `evidence/2026-11-18-project-tidy-up.md`，未完成项与待 Jun 定的 22 件事在 `plans/2026-11-18-project-tidy-up.md`）：足彩中奖注数只留 `betslip.winning_notes` 一处（实票结算与回放共用，作废场与任九超 9 场两种情形此前已分叉）；登记簿原子写；`precheck.month_brake` 认带时刻的 `placed_at`；闭环收件箱的判决出口项留到有人答复才关；`rsi verdict` 先只读预检（`rsi_actions.decide_verdict`），不再给内核写 FAILED 审计行；decision-web 四个写入端点与 `/verdict` 校验日期；产品读侧五处时刻比较改按时刻；看门狗 dry-run 不落账、记账失败不中断；`agent slow resume` 清掉恢复前的坏信号；arena 无价场不出腿并带 `unpriced`；七处按日切片改用北京时间。依赖 138 → 49 个包（显式加 numpy）；删记分牌影子复核与导出链等不可达代码；`docs/superpowers/` 48 项进 `archive/2026-11/`；`.env.example` 与 `settings.py` 对齐 |
| v1.29 | 2026-11-19 | 整体整理第二轮（为比赛日做准备；证据 `evidence/2026-11-18-project-tidy-up.md` 第 8 节）：足彩开奖串放行作废场 `*`——开奖串层只有 `zucai_official.VOID` 一种写法，进结算只走 `settle_results`；期次核验的研究定位只留 `fact_check.issue_research` 一处，状态卡与 `research fact-check / fact-flags --issue` 共用（联赛期落在竞彩目录的并集池研究此前核不到）；研究轮收尾重读入板文件、只补本轮的 `judgment_tier`；夜账票面段改读登记簿；回放板从入板文件补两份快照都没有的早场（`gym verify` 差 +200 → +0）；改判账总计补足彩独有场；路由与看门狗只对生产数据根推送（`agent/outbound.py`）；路由重启后按 `runs.jsonl` 找回作业结局；派发复核拒绝记 `agent.dispatch.rejected`、请求写账失败照实报错；导航角标与 `ops-snapshot` 不再替人让到期提案落账；测试不再读生产数据目录（夹具在 `tests/fixtures/`），CI 六个失败用例修好 |
| v1.30 | 2026-11-19 | 类 Super-agent 补齐（Jun 2026-11-19「按 super agent 的设计理念完整改造」；方案与规则表 `plans/2026-11-19-super-agent-completion.md`，证据 `evidence/2026-11-19-super-agent-completion.md`）：七类线程的卡补齐（实票、实验、竞赛，`cards.brief` 一处）；路由规则从足彩一条泳道扩到竞彩研究、竞彩判决页、足彩结账三条（白名单加 `research verdict`、`zucai-official --issue`、`retro encode`，整条命令精确匹配），演练 55/55；decision-web 的 `/` 改为**总台**（一个输入框记 `human.message`、「等你」置顶、线程卡带下一步与白名单派发预览），旧工作台（`/thread`、`/events`、`/api/workbench`、`app.js`）退役，`/agent` 跳 `/`；真机器人推送收到 `notifications.notify` 一处判生产根，沙盒副本上任何入口都不再真发；`nutmeg ontology snapshot` 与每周快照作业定义（未装载）。路由、看门狗、快照作业仍未装载，慢路径与起草员仍关 |
| v1.31 | 2026-11-23 | 26168 复盘后的迭代（Jun 当日同意）：①新登记两条展示道监测 F20（真实路径 ∧ 洞在热门）与 S2（初稿选场留−丢），适配器 `rsi_grading.grade_f20_prospective` / `grade_s2_prospective`（两组残差之差、按日或按期整簇重抽），初稿留丢的唯一读取处 `decision/draft_selection.py`，语料足彩行新增 `draft_kept`；②`retro encode --issue` 在已开奖而奖金缓存没有这一期时先刷新缓存（26168 胜负彩票第一次记账留在待结）；③`judgment recheck` 按包的边线读法比档位（`packet_recheck.read_tier_of`），不再把边线场报成「有变」；④分析包 26169 起试读版式（一张主表＋逐场卡，采集不变，见 `.claude/commands/zucai-packet.md`）；⑤决策样本表构建按场号对齐不完整的腿表（26165 缺 2/3/4 时研究与报价曾错位）。belief、票面 P、默认动作、字典均未动 |
| v1.32 | 2026-11-23 | Jun 当日签的三条提案落地：①期计数账改结构化文件（P-090f8ff0）——`decision/issue_tallies.py` 与 `nutmeg retro tally auto / add / show / keys`，账在 `experiments/issue-tallies.jsonl`，RULEBOOK 那一格改成指针、原文逐字归档到 RULEBOOK-archive，26162–26168 七期增量补记；②胜负彩一期合计 ≤¥100（P-b3047174）——`bankroll.sfc_cap_check`，预审 ⛔、登记记码 `SFCCAP` 不拦；③先预审再下单（P-3448eeb5）是对人的承诺，机器侧不加门。belief、票面 P、默认动作未动 |
| v1.33 | 2026-11-23 | 进球彩登记通道（P-08b2406b，Jun 签）：`betslip` 新渠道 `jinqiucai`（8 格票面 `parse_goal_faces_row`、注数、`settle_jqc_slip`），期号在登记簿与记分牌里写成 `jqc-<期>`，与胜负彩期号分开；`retro encode --jqc-issue` 抓官方 gameNo=94（`zucai_official.fetch_jqc_official`）后经 `retro_encoder.encode_jqc_issue` 写记分牌条目（带停售日 `day`，`bankroll.ticket_day` 据此归月）；月净值、止损余量、日总帽都算它，预审只打印不否决，期级刹车计数与 gym 回放不含它；账房标题行与泳道表单列「进球彩」，状态卡里自成 `jqc:<期>` 线程 |
| v1.34 | 2026-11-23 | 首发来源与许可条件的迭代（Jun 当日同意）：①首发名单换源——`nutmeg/data/lineup_sources.py`（公开赛事接口为主、欧足联管欧战、API-Football 兜底），`lineup_watch.run_lineup_check` 按来源顺序逐家问、事件与状态文件记 `source`，`find_fixture` 认来源给的别名；②许可条件 ⑥ 移出计数——B/b 档 26169 起记 k/5（≥4/5 单，线不变），唯一判定处 `packet_doc.licensed_single`，桥第 2 条与起草员默认动作随之；③条件逐条进机读字段 `rows[].marks`（26169 起 `packet-check` 必查），期计数账加 `cond.*`、`licence5.*`、`licence.bottom` 与 `licence.rest`，`retro tally auto` 改为整期替换；④登记 F21（①–⑤ 全不成立的底部格，展示道），适配器 `rsi_grading.grade_f21_prospective`，语料足彩行加 `licence_passed`；⑤外部预筛加三个字段 `form_pts` / `form_diff` / `elo_edge_pp`（同一张联赛表里的滚动近期积分与 Elo），对 ≥57% 热门跑了休息、状态、强度六个因子，开发段无一过 z≥2，不进条件 |
| v1.35 | 2026-11-23 | 系统一与深研三段（类型表 t0 Jun 当日定稿，补充考虑试行；证据 `evidence/2026-11-23-match-types-t0.md`）：比赛类型表 `decision/match_types.py`——三条互斥轴（结果×市场、比分形态、半场→全场）加可叠加标记，同一条规则赛后按比分打标（`label_post`）、赛前套在市场价反推的比分矩阵上出隐含概率（`implied`，系统一的零号版本）；`research types` 给每份研究落类型卡 `s1-<场次>.json`（零模型）；`research supplement` 对被点到的场答封闭追问并记表态改不改，落 `supplement-<场次>.json`（不联网、研究原件只读，开关 `NUTMEG_RESEARCH_SUPPLEMENT` 默认关）。主体深研不动且看不到类型卡；不进 belief、不拦票；未接定时链、未登记监测 |
| v1.36 | 2026-11-24 | 系统一本地模型（影子；证据 `evidence/2026-11-23-match-types-t0.md` 第 7–12 节，后续实验按 `/s1-experiment`）：训练样本 `experiments/s1_samples.py`（一套格式，输入只有赛前、标签只来自赛后比分，外部场深研块留空，测试月 2026-11、之前全部训练、按比赛日 5 折轮换）与补比分 `s1_scores.py`（体彩官方开奖的全场 / 半场比分，只进标签）；三轮读数 `s1_round1.py`（价格小模型）、`s1_round2.py`（深研结构化指标）、`s1_round3.py`（本地底座 GLiNER2.5-multi-Decide 少量参数微调读深研文字）；冻结并只读一次测试月 `s1_test.py`。训练与每日打分共用 `decision/s1_model.py`（文字构造、合成公式、清单、懒加载打分器）；`nutmeg research types --model <模型目录>`（要 `uv run --with "gliner2[train]==2.2.0"`）在类型卡里并排记 `model` 一栏，不改「点到」、不进 belief、不拦票。**读数（2026-11 测试月，深研场 289 场，只读一次）**：带文字 − 只用市场隐含概率再校准 = +0.0009 [−0.0014, +0.0038]（1,248 个「场 × 类型」，对数损失，区间跨 0），训练段轮换验证同样看不出增量、翻车一类更差；模型只读深研前 400 字（中位 1,339 字）、只看文字时不比常数好——系统一仍以零模型的市场隐含概率为准，模型留影子位。底座复核（英文版是否更好）与读取探针 `experiments/s1_probe.py` 见证据 11.2 |
| v1.37 | 2026-11-24 | 系统一本地模型第四轮（影子；证据 `evidence/2026-11-23-match-types-t0.md` 第 13–15 节，设计 `specs/2026-11-24-s1-english-design.md`）：Jun 定系统一全程英文——底座换英文原版 `fastino/GLiNER2.5-Decide`，送入送出都是英文，只有展现层译成中文。历史深研 892 场译成英文入账 `experiments/s1-research-en.jsonl`（`s1_translate.py`，带中文原文指纹，只译不增不减）；样本加 `research_en`、`market_line`、`meta`、`order`。`experiments/s1_round4.py`：学类型表全部 28 类（10 道题，`s1_model.schema28`），输入＝一行英文市场摘要 + 英文深研，每段 180 词、最多 4 段分段读全文；先用外部场 4,000 场打底、再用深研场 603 场接着练；每步后自动查模型有没有塌。`decision/s1_market.py` 给每日打分取与训练同一条的总进球价；`match_types.NAMES_EN` 是 28 类的英文名。`research types --model .nutmeg-data/models/s1-t0-r4-en`：研究是英文时类型卡记 28 类的模型栏，研究还是中文时记 `skipped: research_not_english`，两种情况都不改「点到」。**读数**：训练段 603 场轮换验证，五类合并 合成 − 市场再校准 = −0.0001 [−0.0013, +0.0013]；2026-11 测试月（第二次读，Jun 同意；289 场、1,248 个「场 × 类型」）+0.0016 [−0.0001, +0.0032]——与第三轮一样看不出文字有增量。系统一仍以零模型的市场隐含概率为准，模型留影子位。深研改用英文写（第 ② 块）与展现层回译（第 ③ 块）未做 |
| v1.38 | 2026-11-25 | 系统一本地模型第四轮补做（影子不变；证据 `evidence/2026-11-23-match-types-t0.md` 第 16 节）：外部场用全（`s1_round4.py pretrain --stage K`，学习率四分之一、分 5 批各起一个进程，不再塌）、模型体检与过拟合检验、深研场加重的两个对照（`cv --scratch`、`cv --tune-epochs 2`）、读者 B 本地版探针（`experiments/s1_reader_probe.py`）。只用训练段 603 场，没有读测试月。结论：模型没有塌、轻度过拟合、能读出价格、读不出价格之外的信号；四种做法都没有赢过市场隐含概率再校准；本地底座在事实题上够不着 haiku，读者 B 不换。`s1-t0-r4-en` 留在影子栏，没有新成品；现役深研是中文，影子栏对新研究记 `skipped: research_not_english` |
| v1.39 | 2026-11-30 | Jun「丰富许可单的读法」「P3 开始完成」：①许可单读法（只展示）——`packet_doc.licence_reading`：B/b 档 k/5 读作 强·5/5 / 可单·现行 / 新读法可单·试行（k=2–3）/ 不许可 / 底部格，分析包报告页一览与逐场卡头加标签、一览注明「另有 N 场按新读法可单」；`licensed_single` 与默认动作不变。登记 F22（B/b 档 k=2–3 的模态残差 > 0，展示道，n_min 120，证伪按 CI 上界 < 0，适配器 `grade_f22_prospective`）。②预筛批量提名 S5.3 代码（Task 26–30，默认关闭，见 §5.1）；族口径提案 P-a6e20cec 等 Jun 本人答复 |
| v1.40 | 2026-11-30 | 并回 11-23 项目升级两轮（分支 `feat/2026-11-23-project-upgrade`，分支上记作 v1.35 / v1.36，与主线同号所以改记在这里）：**第一轮**——新增 §5.6 迭代回路（八步的入口、读写、触发与断点；只读命令 `retro loop`）；归属账 `docs/sop/OWNERSHIP.md` 与守卫 `tests/test_wealth_pointers.py`；共享行补 `files.py` 的原子写与锁、`scoreboard.py`、`kernel_open.py`、`tier_edge.py`；`rsi status` 的逻辑从命令行层搬到 `rsi_status.py`；守卫 `test_single_source` 加原子写、档位线、足彩渠道三条规则；图 1 的外部数据源改对（国际欧赔只有 titan007，API-Football 现在给日程、赛果与首发兜底）；**第二轮**——排期与结账的 18 个助手函数从 `cli/rsi.py` 搬到 `rsi_duties.py`；判决出口待办每轮从内核现算；包内切日、归月一律北京时间并由守卫看住；初稿重建接回人群地图段；售日复核推送的通知账跟随数据根；登记簿读改写加锁 |
| v1.41 | 2026-11-30 | 并回 11-20 两条分支（`agent/2026-11-20-followup` 与叠在其上的 `feat/2026-11-20-goals-display`，分支上记作 v1.31 / v1.32，与主线同号所以改记在这里）：**类 Super-agent 第二轮**——类 Super-agent 补齐第二轮（Jun 2026-11-19「可以，合并并且继续」：v1.29、v1.30 两条分支当晚并回 main 上线，合并点 `dec821a8`）：足彩卡加「结账」一步、看门狗加「结账迟到」并由路由重试一次（演练 63/63）；竞彩卡有了截止（当日最后一场开球），判决页过期会重出；`research refresh` 加全局锁、刷新路径全部原子写；总台每 45 秒自动刷新、照实显示路由心跳（在跑 / 没在跑 / 读不到，阈值同看门狗）；`workbench.append_user_message` 与 `read_events(since=)` 随旧工作台删除。证据 `evidence/2026-11-19-super-agent-completion.md` 第 5 节；**总进球线**——总进球线（Jun 2026-11-20 提议；目标：足彩进球彩、竞彩总进球复选串）：预筛三路都没过事前门槛——队伍特点与比赛重要性对市场隐含进球分布无增量信息（外部 55,696 场）、竞彩总进球八档合计抽水约 23% 且无一档或覆盖回报过 1（5,859 场 + 1,920 场完整盘口）、进球彩公众的集中度约等于校准后的市场（3,820 期）。Jun：「只做 1、2」——加进球分布展示（`goals_view`、`nutmeg goals`，落在备料简报、分析包 §1 附表、`/jczq` 页、判决页）与总进球腿的预审提醒（`ttg_pricing`）；不建出票用的模型，不登记实验 |
| v1.42 | 2026-12-02 | 止血与对账（Jun 12-02「按你的合理节奏进行」）：①积压在工作区的四件已批改动入库——作废场停售前巡检 `void_watch.py`（P-7e9e1984）、刹车覆盖 `adjudications.*.override`（26174）、胜负彩一期合计 ≤¥512（P-85fd1e02）、对号不再把「女王公园巡游者」当女足；②`s1.monthly` 补进 `day_runs.JOBS`（运行记录页此前看不到它），看门狗预演测试不再读本机 launchctl；③§2.1、§2.4、§5.6 与定时数据流文档按 11-30 装载后的事实更正（23 个已装载，只剩 `ontology.snapshot` 未装载）；④账房并入「对照账」`account compare` 与判决计数三栏（`ready/M2`、`ready/M1`，只读、只改展示）；⑤门 B 首周读数写进总规划 |
| v1.43 | 2026-12-02 | Jun 当天逐条答复后的事实更正（不改规则原文）：①`ontology.snapshot` 装载，24 个作业全部在跑；②预筛批量提名开启（目录冻结、开关开、W49 首批 0 存活）；③P-6736c958（V1 税后）、P-f01e77cd（序贯三看与出口分道）、P-2b35951f（边线按低一档）三条 Jun 补签，提案账记已执行，归属账出处改为他的签字；④分析包人群一格自 26177 期起瘦身（有信号才写全），表态面不撤；⑤main 已推送 |
| v1.44 | 2026-12-04 | OpenClaw 不再承担 Nutmeg 定时任务（Jun 定）：08:10 昨日内核结算（`decision-settle --no-dry-run` + `build-context`）迁为 `com.nutmeg.decision.settle`（经 `ops-run` 两段记账；label 沿用 2026-09 退役、从未装载的同名旧定义），17:15 临场刷板（`run-strict --stage am`）迁为 `com.nutmeg.decision.pm`（不走 `ops-run`、不重试，900 秒超时由新增的 `scripts/with_timeout.pl` 守）；12:30 D1/D2 补结算（预演）退役不迁。§2.1 定义数 24 → 26、图 2 与定时器表、作业包装清单同步；两条进 `day_runs.JOBS`（首次留下证据前算「未上线」）。装载与 OpenClaw 停用由 nutmegbot 同一时刻切换，本提交只入定义 |
| v1.45 | 2026-12-08 | Jun 对 26177 复盘四问的答复落地：①半全场腿待结已由 `e923da8d` 修好（20261204-J1 派 ¥175.50），只核实；②T3、T4 是另外买的，登记簿只改备注（纠正账 C-35637258）；③签「同场共排」承诺（P-5ca6bdc7）——`betslip preview / preview-set` 纪律行加 ⛔、登记记码 `COEXCL`、不拦登记，与 V2 共享排除面同一算术；④期计数账加实票两项 `tickets.shared_excluded_open`、`tickets.d_in_nine`，进 `retro tally auto` 机械重算，26122 起回补 |
| v1.46 | 2026-12-14 | Jun 拍板许可改否决项、C 档 ①② 重写（证据 `.nutmeg-data/reports/2026-12-14-licence-conditions-review.md`）：①`packet_doc.licence`——26185 起 B/b 档没有否决项就可单（否决项：①–⑤ 全不成立、锚方 fail、预警 ≥2），①–⑤ 全成立标「强」，①②③ 只展示；`load_packet` 按期号挂 `row["licence"]`（26184 及以前与 A 档仍按条数，`licensed_single_k`），页面、桥、洞卡、边界场、一览、起草员共读这一份；没有否决的候选按市场 P 从高到低取主形要的条数（`packet_defaults.decide_shapes`）。②C 档 ①②（`packet_doc.c_marks_12`，起草员强制）：研究保面≠市场第二面；PM 热门面高体彩 ≥2pp 且成交 ≥$20k。③期计数账加 `veto.none|any`、`gates2.yes|no`、`draw.c`（`retro tally auto`）。④`judgment licence --issue <期>` 并排打印新旧口径与 C 档 ①② 机械判。|
| v1.59 | 2026-12-19 | 终审（Jun 2026-12-19「把人工审包流程做进 SOP 最后阶段」）：`decision/final_review.py`（旁车 `final` 契约、`packet-check` 26187 起查、机械冲突扫描与 `judgment final-scan`、翻车面新规则、本地决策模型三组合、计数 `final.*` / `flip_rule.*` / `shape.final_*`）、`decision/packet_final.py`（首页终审定稿 → 人裁清单接替推荐票，逐场卡终审一行）；局面模型加目标 `upset_draw`（热门不胜时开平，只在热门没赢的样本上学，12-21 周重训起）；预算新口径（26187 起胜负彩一张 ≤¥512、任九 1–2 张合计 ≤¥512、最多 3 张合计 ≤¥1,024：`bankroll.renjiu_cap_check`、`slip_group.tickets_per_issue`）；进球彩只出分析不出票。 |
| v1.60 | 2026-12-19 | 终审第二段：历史回测 `experiments/final_review_backtest.py`（报告 `.nutmeg-data/reports/2026-12-19-final-review-backtest.md`）；复盘「终审逐步」`decision/final_retro.py` 与 `judgment final-retro`；对手能不能抓逐条判据（只展示，`final_review.catch_criteria`）；终审标记进样本表（`final_review.sample_marks`、`s1_situations.FINAL_CANDIDATES`，不进重训）；进球彩逐队倾向（26188 起，`jqc_team_errors` / `jqc_vs_market`）；平局判读写法纪律（单队赛季平局数不单独当依据）。 |
| v1.61 | 2026-12-19 | 初稿 D0 只写一次（Jun「初稿 D0 要一直保留，重跑不得覆盖原初稿文件」）：`decision/draft_d0.py`——研究齐后第一次落盘的初稿另存 `<期>-draft-d0.json` / `.md`（独占创建，重建 hash 变了打印提示），`draft.json` 照旧滚动；D0 读者（`final-scan`、终审机械冲突、`final-retro` T6/T7、包 ② 与 `packet_pick`）改读 D0、没有退回 draft.json；两版任九初稿不同时 ② 附「初稿最新版」行、`final-scan` 并列最新版留丢并多一条 `m:draft_versions:-`。S2 `draft_kept`、`shape.d0`、选择账、gym 不动。 |
| v1.62 | 2026-12-19 | 两条前瞻实验（Jun 2026-12-19「两条都登记」；只记数、只展示）：口径冻结在 `decision/hole_catch.py`（洞位、翻车面标签、「对手抓不住」分组、热门与两种市场预期；`experiments/final_review_backtest.py` 改为从这里 import，26152–26185 重跑与报告逐字相同）；期计数账 `hole_fav.out|in|gap`、`catch_draw.no|yes|gap` 由 `retro tally auto` 机械算，26188 起；门槛 240 / 260 场（`experiments/hole_catch_threshold.py` 算，含口径核对），门槛前只显示进度（`issue_tallies.BLIND_PREFIXES` / `GATE_UNIT`）；分析包底稿末尾加「前瞻实验」一节（`hole_catch.page_html`），不进首页与决策层 |
| v1.63 | 2026-12-19 | 两条前瞻实验走 RSI 内核正式登记（Jun「按建议：240 场和 260 场」「现在就走正式登记」）：原件 `experiments/registry/F23.json`（洞不在热门）、`F24.json`（对手抓不住），登记文字与 `hole_catch.REGISTRATION` 同源（测试逐段核对）；判断类展示道、min_tier deep_research → 不要外部样本；结账 `rsi grade --exp F23|F24` 走专门分支：核原件冻结指纹 → 读期计数账 → `rsi_grading.grade_f23/f24_prospective` → `hole_catch.reading`（按期号累计、算到首次满门槛那一期为止；正态区间，方差由 `tallies` 记进账的 Σp(1−p)），满门槛前且未到期只打印进度、不写 grade（判决因此报「没有 prospective 档」＝未到期）；期计数只认停售前落盘的包（`hole_catch.late_packet`，赛后重建的期整期记文字行）；`rsi_loop.GRADED_EXPERIMENTS` 加 F23、F24 |
| v1.64 | 2026-12-20 | 前瞻实验 F25（Jun「终审和第二读、反方写了不同面的格，各活几格」「登记，照例走内核正式登记」）：口径冻结在 `decision/dissent.py`（反方与「两读不同」的第二读条目、a 终审 b 异议方、停售前裁决 / 倾向定被采、同来源同场一格、主组跨来源同对面去重、停售前落盘的包与终审）；期计数账 `dissent.all|adv|r2…`、`dissent.gap` 由 `retro tally auto` 机械算，26188 起；门槛三档由 `experiments/dissent_threshold.py` 算（26187 逐格与复盘对上），满门槛前只显示进度；分析包「前瞻实验」一节加第三栏；原件 `experiments/registry/F25.json`，结账 `rsi grade --exp F25` 走 F23/F24 同一分支 → `rsi_grading.grade_f25_prospective` → `dissent.reading`；`rsi_loop.GRADED_EXPERIMENTS` 加 F25 |
| v1.65 | 2026-12-21 | 前瞻实验 F25b（Jun 2026-12-21「改，另登一版，原 F25 停在 26188」）：`decision/dissent_b.py`——反方条目的异议面取反方原件结论行自己主张的面（人裁清单字段 `adv_face`：一组面 / 同意 / 不表态），同意与不表态不计格、另记 `dissentb.adv.agree|silent`，其余直接调 F25 冻结的函数；期计数账 `dissentb.*` 26189 起，`dissent.*` 只记到 26188（`issue_tallies.mechanical`）；`packet-check` 对缺 `adv_face` 的反方条目只报不拦；页尾第三栏 26189 起换成 F25b；原件 `experiments/registry/F25b.json`，结账 `rsi grade --exp F25b` → `rsi_grading.grade_f25b_prospective`；`rsi_loop.GRADED_EXPERIMENTS` 加 F25b（F25 退役后挪进 CLOSED）；F25 原件与 `dissent.py` 一字未改（冻结指纹 b2a51005…） |
| v1.66 | 2026-12-21 | 前瞻实验 F26「被说崩塌的那支队，输得比价格少吗」（Jun 2026-12-21「不做票面规则，只登记成前瞻观察」「300 场（约 67 期）」；回测 `docs/superpowers/evidence/2026-12-21-collapse-team-backtest.md`）：终审 t4 每行加结构化字段 `collapse_teams`（队名、主 / 客、判读；A–D 各档都写，Jun「加」），`packet-check` 26189 起缺了或格式不对只报不拦；口径冻结在 `decision/collapse_team.py`（价格逆着故事走的不计、作废场不计、认不出记缺、市场价取包行 `market` 再退 legs-base `fair`、只认停售前落盘的包与终审）；期计数账 `collapse.*` 26189 起，门槛 300 队·场前只显示进度；页尾「前瞻实验」加第四栏；原件 `experiments/registry/F26.json`，结账 `rsi grade --exp F26` → `rsi_grading.grade_f26_prospective`；`rsi_loop.GRADED_EXPERIMENTS` 加 F26 |
| v1.67 | 2026-12-21 | 胆分析表（Jun 2026-12-21「凡是有明显实力差的场都要出胆分析」，范围热门 ≥45%；26189 起；只展示）：`decision/packet_banker.py` 每场一行——热门与价（legs-base 比例去水，与档位同一份）·档、研究强弱对价（`strength_balance.verdict`：站热门一边「明显强」对应价 ≥65%、「略强」对应 45%–65%，均势或站另一边＝价强实弱）、k/n·许可（否决项）·预警数、终审 t3 正平 / 正反 / 平反强度＋`flip_form` 两法、系统一翻车（或小热门不胜）与弱方取胜＋t3 崩塌 / t4 叙事判读、停售前拿不到与首发时刻；没有现成字段的格写「缺」并在表下点名字段。页面 §2 现有胆表下现算（`packet_page._banker`，锚点 `banker`）；`judgment banker --issue <期> [--json] [--write]` 出同一份 md，`--write` 写旁车 `banker` 与 packet.md 标记块（`<!-- banker-table:begin/end -->`，重跑原位替换，页面渲染时用 HTML 表顶替）。判断、档位、许可、默认动作、票面、推荐票、初稿 D0、系统一表、票形对照都不动 |
| v1.68 | 2026-12-21 | 胆分析表按 Jun 同日两条答复改（只展示）：①研究强弱对价改以热门线 57%（`tier_edge.TIER_LINE["b"]`）为界——价 ≥57% 要研究站热门一边「明显强」、45%–57% 要站热门一边才记一致，研究弱于价记价强实弱，研究明显强而价 <57% 记价弱实强（26188 场 14 阿贾克斯 61.6%、研究「客队略强」→ 价强实弱）；②终审契约加 `final.fav_combos`：26189 起热门 ≥45% 的场各档都写正平 / 正反 / 平反三格强弱（C/D 档写在 `t3.combos` 也算），胆分析表先读它；`packet-check` 缺了或格式不对各报一行 ⚠，只报不拦（`packet_banker.combos_check_lines`）；③「停售前拿不到」一格同一个首发时刻只写一次（`unknowable` 里讲首发几点、停售前后的分句由 `lineup_at` 那一条顶替，已写同一钟点就不再加）。判断、档位、许可、票面不动 |
| v1.69 | 2026-12-21 | 胆分析表「崩塌故事」一格先读终审 t4 `collapse_teams`（F26 字段，各档都写，26189 起；`collapse_team.parse` 同一读法）：写被说崩塌的队、主客、判读，写了 `[]` 记「无被说崩塌的队」；没写再退回 t3.collapse ＋ t4.verdict。只改展示，F26 计数与字段不动 |
| v1.70 | 2026-12-21 | Jun 同日三条答复：①**F28 不登记**（外部回测 +1.0 [−0.8, +2.7]，原件与代码保留、不接）。②**标签 v4**（「修（交 worker）」）：`s1_situations.competition_kind` 改 46 个赛事名的认法（欧预赛 / 世预赛 / 金杯赛等→国家队，球会友谊→联赛，竞彩全称的欧冠 / 欧协联 / 亚冠与世俱杯、欧超杯→洲际，英足总、社区盾等→杯赛），`VIEW_VERSION=v4`；v3 规则保留，翻车两步的「上一场是不是欧战 / 杯赛」钉 v3（F27 核心警示不变），F27 / F28 认法显式用 v3；现役深研 1,120 场三条赛事标签 0 场变（`evidence/2026-12-21-competition-kind-v4.md`）。③**最像的 k 场遮住 F27 计数场**（「遮住」）：样本库每场记 `f27`（≥57% 热门且 `s1_hot.f27_blind`），局面卡清单里这些场仍占位、开出与决定成败标写「开出遮住（F27 计数场）」，分布 / 市场合计 / 标计数只算其余场（`s1_library.blind`，分析包局面卡、终审「最像 x/k」、每期对照记录的展示列都过它）；留存的 `near` 与对照读数不变，影子模型系数不变 |
| v1.71 | 2026-12-22 | 系统一盲看第一印象接入（Jun 2026-12-22「可以，做」；只展示）：`decision/first_impression.py`——研究卡六段直接按中文删价（规则 zh1，§27 英文规则一并跑），交 `claude-haiku-5-5` 只取问题 A（热门赢）的概率，B 与五形只描述；侧车竞彩 `jczq/daily/<日>/fi-<代码>.json`、足彩 `zucai/<期>-fi-m<N>.json`（模型全名、提示词指纹、删价版本、写入与开球时刻；计数版本 / 重写 later / 失败 missing，开球后不写）；命令 `nutmeg research first-impression --day|--issue`，并挂在 `research.py` 的 `_refresh` 末尾（开关 `NUTMEG_FIRST_IMPRESSION`，出错只告警），竞彩 `jczq.research` / `jczq.research-pm` 与路由足彩研究后刷新都经这里，没有新作业；分析包系统一一节后加「系统一：第一印象（盲看，未验证）」（`#fi`），每场「热门胜 X%，市场 Y% → 看衰 / 看好 / 一致」（差 ≥5 点），只报进度；前瞻实验原件 `experiments/registry/F30.json`、`rsi grade` 专门分支（先核冻结项）；训练段重跑与冻结系数在证据 §28、`experiments/prescreen/2026-12-22-f30-first-impression/`。不改判断、票面、档位、门与已登记实验的计算 |
| v1.72 | 2026-12-22 | 终审契约两处补强（Jun 2026-12-22「给出我理由和洞面后人裁」「按终审判断收（第二面最不活的先收）」；26189 起，26188 及以前旁车不回填）：`decision/double_basis.py`——旁车 `final.doubles`（票面每条双：排掉的面、依据类别 具体 / 无具体、第二面活不活、是否被预算收成单）与 `final.cut_order`（收单顺序）；「无具体」进人裁清单（`nb:<票>:<场>`、`source: 排面无据`、理由与洞面、不许代裁）；机器对照序（收单后全对概率掉得最少的先收，只展示）；页面人裁清单多「理由」「洞面」两行、§2 加「收单顺序」小表；`packet-check` 只报不拦；`judgment final-retro` 加一段；计数 `dropbasis.*` / `cutorder.*`（机械计数，不是 RSI 实验）。帽逼单不再逐条排进人裁清单最前面 |
| v1.73 | 2026-12-22 | 已证伪的分析包列（Jun 2026-12-22「撤『关注度』『表态面』，留『初稿留丢』并标明已证伪」；26189 起，旧包与旁车不回改）：`lab.WITHDRAWN_COLUMNS`（关注度 F17、表态面 F14b）——`rsi columns` 不再列、`retro loop`「4–8」不再挂；足彩初判包撤「关注度」列（竞彩不动）。`lab.KEPT_FALSIFIED_COLUMNS`（初稿留丢 S2）——列头与页面标签带「已证伪，仅供选场参考」，`retro loop` 改成一行「Jun 定了留、不再催」。实验登记、判决与历史一字不动 |
| v1.74 | 2026-12-22 | 公开仓库去本机信息（Jun 2026-12-22「清：写安装脚本，仓库里换成占位符，已装的作业不动」「换成占位写法」）：`ops/launchd/` 27 份 plist 改成模板（`__REPO_ROOT__`、`__HOME__`），新增 `scripts/install_launchd.sh`——默认只生成并显示与已装的差异，`--install` 才写入装载；生成结果与当时已装的 27 份逐字节相同。决策页域名、校园网地址、学校主机名换成保留写法；`decision-web-ip-check` 提醒里的主域名改由配置的域名推出 |
| v1.75 | 2026-12-22 | 画像更新第二步：新命令 `decision-profile-form-facts`（`decision/form_facts.py`）——football-data 当季 CSV 按队写一条本季近况数字（时效族 `form_facts`，7 天），取代季前写的上季战绩、上季主客场与没有球员名的进攻产出；默认预演，落库走 `add_profile_note`，不接定时任务与出包流程。`form_facts` 过期不退役（退役取代者会让季前那条重新进提示），也不算进系统一的 `fav_profile_stale`。`decision-profile-roster-refresh` 加六支英超队的 ESPN id 对照表。实写由协调者另做（`evidence/2026-12-22-team-profile-refresh-stage1.md`） |
| v1.76 | 2026-12-22 | 比赛形状象限喂给研究和终审（Jun 2026-12-22「也喂给研究和终审，当判断输入之一」）：`decision/match_shape.py`——命令 `decision-profile-match-shape` 按队写时效笔记（族 `match_shape`，45 天；图上 150 队读图，图上没有的只写纵轴近似），进研究提示，前提卡不截这一族；研究提示在有这条笔记的场多一段用法。26189 起 `final-scan`、逐场卡、进球彩节并排显示两队象限；旁车 `final.shape_basis` 登记象限被当依据的格，`packet-check` 只报不拦，计数 `quad.basis` / `quad.gap`（机械计数，不是 RSI 实验）。票面、许可、默认动作不动；不接定时任务 |
| v1.77 | 2026-12-22 | 单队联网研究（Jun 2026-12-22「现在就用 Opus 跑足彩常见联赛 176 队」）：新命令 `decision-profile-team-research`（`decision/team_profile_research.py`）——每队一次无人值守会话，三步分开：开会话（`--research`，成品落 `team-research/<批次>/`，已有成品跳过）、机器校验（缺出处、网址没在会话记录里出现过、日期不对、写预测的逐条拒）、落库（`--apply`，走 `write_notes` 与取代留痕）；实际模型从会话记录核，不是 `claude-opus-5-6` 就停。`profile_notes` 的点名类时效标注与「写于主帅记录之前」加上新的体系、打法、强弱项几族。`run_claude_json` 加 `scrub_session` 与逐模型花费 `model_costs`。不接定时任务与出包流程 |
| v1.78 | 2026-12-22 | 单队联网研究第二段前的改动：提示第 3 版（已有 `form_facts` 的队主客场栏只写打法差别、`cohesion` 取代条件写宽、伤愈复出的不写、欧战去留必写、2027-01-01 前不查冬窗）；可用内存低于 10% 不开新队；`fav_profile_stale` 按「这条命令没写过」来算（去掉它的笔记和它盖的取代标记）。 |
| v1.79 | 2026-12-22 | 研究逐场落盘（Jun 2026-12-22；17:15 那次三场做完两场时机器崩溃，三场都没有原件）：`research run` 每场会话一结束就原子写原件或拒收件，竞彩、足彩独有场次、试跑通道同一段代码；进行中的账 `research-runs/*.partial`，断掉后下一轮补完收尾、以 `interrupted` 记账、只做没落盘的场。事件、RSI 义务、标 tier、刷新仍在全部场次结束后。证据 `evidence/2026-12-22-research-lands-per-match.md` |
| v1.80 | 2026-12-22 | 局面标记写明哪一队、依据哪一句（Jun 2026-12-19 问 26187 场 9「更衣室动荡是哪一边」；只展示，不改哪条亮、不进打分与训练）：`decision/situ_basis.py`——32 条标记里 10 条是整场的，22 条分队；局面卡侧车加 `tag_basis`（{标记: {side, basis, src}}），逐场卡、一览小标签的提示、初判包旗列、`research situations` 回执与每期对照记录显示。研究契约（中英）加 `flag_sides`：只给两面没有方向的旗（更衣室动荡、两头不稳）记队与依据，不改挂旗标准。旧侧车、旧研究不回填，现读，取不到写「缺」。标签版本不变（v4） |
| v1.81 | 2026-12-22 | 比赛形状象限改成只作参考，逐场卡加两队坐标图（Jun 2026-12-22 晚「四象限就作为参考吧」，取代 v1.76「当判断输入之一」）：研究提示（中英）、画像笔记限定句、终审 SOP、逐场卡、`final-scan`、进球彩节统一写「可以描述比赛怎么踢，不当选面、改面的依据」；`final.shape_basis` 与 `quad.basis` / `quad.gap` 保留，含义改成「终审仍把象限写成依据的格」，应当是 0，登记了也由 `packet-check` 报一行、不拦。新模块 `decision/match_shape_chart.py`：26189 起逐场卡内嵌静态 SVG（数据同为画像库当天有效的 `match_shape` 笔记）。`decision-profile-match-shape` 在限定句措辞改过时把现行笔记原地换成新措辞，坐标、象限、有效期不变。票面、阈值、打分不动 |
| v1.82 | 2026-12-22 | 竞彩每日也显示两队坐标图（Jun 2026-12-22「竞彩每日的初判包和判决页也加上坐标图」；只展示）：判决页 `verdict.html`「竞彩逐场」每张卡末尾同一张图（`match_shape.for_day` → `match_shape_chart.day_figures`，样式 `packet_page_style.SHAPE_CSS` 与分析包共用）；初判包 `judgment-brief.md` 与当日报告 `brief.md` 是 Markdown，加「比赛形状」文字版（`day_lines`）。没有起用期限制，读的是板面日当天有效的笔记，两队都没有读数写「缺」。不进 `brief.json`、Read、判断腿与任何门 |
| v1.83 | 2026-12-24 | 两队坐标图补到网页期页与日报站（只展示）：期页 `/issue/{期}` 每场展开抽屉的末尾（26189 起；`match_shape_chart.issue_figures` 服务端画好放在页面外壳的 `<template>`，`issue.js` 只克隆），`day publish` 的当日页每张竞彩场卡末尾（`day_figures`，与判决页同一份）。画法、样式、说明文字与分析包共用；没有读数写「缺」，读数出错不拦页面。不进 `/api/issue`、审票、桥、排序与 `brief.json`。竞彩当日板 `/jczq/<日>` 没加 |
| v1.84 | 2026-12-24 | 局面标记改名、收紧（Jun 2026-12-24 看过名单「照做」；盘点与名单 `docs/superpowers/evidence/2026-12-24-situation-tag-names.md`）：只改显示。标签的编号、条目、顺序、亮灯条件与版本（v4）不动，训练、样本库、F27 等登记实验照旧读旧条件，`tests/decision/test_situ_show.py` 用 60 场旧研究的冻结夹具锁住。旧名 → 编号在 `s1_situations.FORMER`。新模块 `decision/situ_show.py` 定局面卡显示哪几条：洞在热门、有别的变数、有一队歇了 12 天以上、热门少休、强队中轴缺人五条按收紧后的条件，侧车多记一格 `show`；旧侧车现读，核不了的按旧条件显示并注明。「热门马上还有比赛」没有数据，写「缺数据」。更衣室动荡、弱方路线真实、两头不稳先用过渡名并注明「旧记录没分」，等研究加新字段。分析包许可、洞、翻车面各栏与「合并读数」的「翻车两步」用词不动 |
| v1.85 | 2026-12-24 | 修每日 RSI 闭环连败三天（12-22 至 12-24；Jun 2026-12-24 同意）：F28 已定「不登记」（v1.70）却仍列在 `rsi_loop.GRADED_EXPERIMENTS`，`rsi grade --exp F28` 答「未登记」，`grade_prospective` 整步失败、`verdict_due` 跟着跳过。清单拿掉 F28，原件与代码保留；测试看住：原件写了 `not_registered` 的不许进清单，真漏登记的照旧报失败。各实验的口径、门槛、读数不变 |
| v1.86 | 2026-12-24 | 三路复查的 8 处修补（Jun 2026-12-24 同意）：①研究运行器认全账号级报错（额度词补 hit your … limit、out of extra usage，登录词补 disabled Claude subscription access），同样的退出码报错只退避、不记永久，一轮只计一次，三次上限不变；②26189 起终审多几类提醒，只报不拦：新模块 `decision/final_reconcile.py` 按本期实际的帽核定稿（`final-scan` 与页面同样显示）、按票面重算全对概率、对 T3 与裁决的面，`double_basis` 报判断是双票面是单却没写行，`dissent_b` 逐条报会被记缺的条目，`collapse_team` 核队名与主客；③依据字段写成一句字符串只算 1 条，终审修订时刻认空格、只有日期按读不出。选面规则、许可、阈值、D0、票形与各实验的登记原件、计数口径不变；26188 及以前的 packet-check、页面与已记的计数不变 |
| v1.87 | 2026-12-25 | 足彩国际欧赔对号补查别名表（Jun 2026-12-25「如果过程中有环节存在问题，请自行修复后继续」）：`services/zucai_titan007_odds.py` 对队名时，字面对不上再查现有的 `jczq_club_team_aliases.json`，两个写法整名在表、指向同一英文名才算同队，表不加条目。起因是 26189 场 11「斯托克 / 雷克斯」对不上 titan007「斯托克城 / 雷克瑟姆」，又与同刻「贝辛斯托克」一名多中，整场没有国际价。多解照旧丢场、不猜，改成 WARNING 报出是哪几行。进球彩国际价（`decision/jqc_intl.py`）用同一个对号函数，同样生效 |
| v1.88 | 2026-12-25 | 分析包首页补两块版式（Jun 2026-12-25「把换法表和洞卡那一列的版式补上」）：新模块 `decision/packet_swaps.py` 只排版。①旁车 `final.swaps` → 终审三张票之后的「首发变动时怎么换」，标了先问 Jun 的行醒目，并列进「要你定的事」；②旁车 `final.hole_compare` → 洞卡加「和终审是否一致」一列，洞照抄终审的对照，面拿洞卡默认面比终审判断面。两个字段都可选，写了结构不对 `packet-check` 报错；没写的期（26188 及以前）页面不变。票面、判断、许可与各实验口径不变 |
| v1.89 | 2026-12-24 | 研究加三样新提问（Jun 2026-12-24「等 26189 停售后再上」）：契约（中英）末尾接一段 `situation_notes`（`decision/situ_fields.py`）——每队主帅状态与有无公开冲突、每队进攻端与防守端各缺谁、弱方那条路通向赢球还是只够拖平。旧契约原文搬进 `CONTRACT_BASE` / `CONTRACT_BASE_EN`，一字不动，指纹测试锁住。没填、填错的记「缺」，不标、不挡入库；不进研究正文（F30 读的六节）、研究块、样本表与训练。`situ_show` 对答了的场把三条过渡名换成「帅位不稳 / 刚换帅或临时带队 / 队内闹矛盾」「弱方有具体打法 + 弱方有赢球的路」「同一队攻防都缺人」，都只在显示层，不是标签编号。只读检查 `research flag-rate --since <上线日>`：旧旗挂旗率前后各 14 天并排，不看赛果 |
| v1.90 | 2026-12-24 | 赛后记录加 ESPN 第二来源（Jun 2026-12-24「现在开始，26189 停售后落地并推送」）：新模块 `data/espn_match.py`（单日日板 + 赛事详情，裁剪后存 `external/espn-match/`，同一场只下载一次；单次 8 秒、最多两次、连续三次失败或满 180 秒本轮停用）；`postmatch.espn_match` 认场（两队、开球时刻、90 分钟比分都对才用），`FACT_FIELDS` 加 `booked`、`xi`，`goal_methods`、`rotation` 有了来源。football-data 优先，差异记 `source_diff`，后到时换回。**ESPN 补的字段对观察项不可见**，`watch.*` 计数与系统一的「热门有开着的赛后观察项」口径不变。`decision-profile-postmatch --fill-only` 供旧期回填。**板面外的场**（同日 Jun「每场比赛后都要补纪录更新最新状态」）：`decision/postmatch_rest.py` 每次结算最后跑，回看 5 天，有完整画像的俱乐部踢完的正式比赛各写一条 `postmatch_<日>`（`facts.offboard`，对观察项、计数账、系统一往后攒的信号不可见）；`decision/profile_alerts.py` 读取时标两种待核——赛程笔记的「下一场」已踢完、伤停笔记与之后的首发矛盾。别名：俱乐部表加 9 个中文简称，种子加 3 个 ESPN 英文写法 |
| v1.91 | 2026-12-26 | 足彩备料按日期取最新一档：`zucai_identity.latest_prep_path` 先比备料的 `run_date`，同一天再按 revision → afternoon → morning；store-ids（legs-base、Read 的价由它来）与 `goals_view` 共用。此前只按档名取，26189 截止日前一天手动跑的 afternoon 压住了截止日 11:00 的 morning，14:00 之前 `judgment recheck`、`tier-edges`、`packet-check` 读的是前一天的价。同一天内的取档不变；已落盘的 87 期选中的档都不变 |
| v1.92 | 2026-12-27 | 三路复查第二批·旁车与页面（Jun 2026-12-24 同意，26189 停售后改）：①新模块 `decision/packet_seal.py`——26190 起停售后第一次巡检（`zucai-lineup-watch`）给旁车逐格留指纹 `<期>-packet-seal.json`（只写一次，`results` 不进指纹），`retro tally auto` 计数前比对，对不上写明哪几格、不改数，旧期只标「无指纹」；②新模块 `decision/packet_crosscheck.py`——26190 起 `packet-check` 多核队名（研究文件、旁车行 `match`、卡标题）与两份价（热门不同或同一面差 ≥5pp），只报不拦；③终审票面场号核在 1–14 之内；④进球彩的 JQ1 分布按队名对，对不上写「缺」；⑤终审写了而页面没显示的依据补上（洞、三格依据、§1d 差、胆表说明、叙事、裁决时刻、缺的清单）；⑥胆分析表 26189 起才显示与写入；⑦`issue_tallies.MECHANICAL_PREFIXES` 补 `dropbasis.` `cutorder.` `quad.` |
| v1.93 | 2026-12-27 | 球队两种译名（同上）：`entities.pair_key`——2026-12-28 起开球的场按球队 id 去重（系统一样本视图与样本库），更早的场仍按写的队名，旧读数不动；研究提示里的画像按球队 id 查；F30 结账用全表赛果索引（`match_prospective.load_index`），同一场的任一 match_id 都取得到赛果 |
| v1.94 | 2026-12-27 | 日报、网页与文档不再用「空仓」（Jun 2026-12-15 的规则）：没登记写「未登记＝不买」，规则 a 写「不出票」，止损写「停买到月底」。旁车 `default.action` 的取值、已落盘的理由、正文标记「机器默认空仓」、宪法与已签规则原文不动。SOP 旧数字更新到 12-19 定额，复盘一节写明「停售后旁车只补 `results`」 |
| v1.95 | 2026-12-27 | 机器初稿的帽按期号取：`zucai_draft.default_cap`——26190 起 ¥512（Jun 2026-12-19 定额），26189 及以前 ¥800；刹车档仍是帽的一半，随之为 ¥256。页面「刹车生效」改为单票上限低于本期初稿帽才算，¥512 的常设定额不再误报。旧期初稿文件不重写、页面重出不变 |
| v1.96 | 2026-12-27 | 前瞻实验 S2b（Jun 2026-12-27「落；S2 停在 26189，照例另登一版从 26190 起重新计」，做法照 F25 → F25b）：登记原件 `experiments/registry/S2b.json` 只换窗口与初稿规则（帽按期号取），主张、判据、出口照抄 S2；`rsi_grading` 里 S2 只收到 26189（`S2_LAST_ISSUE`）、S2b 收 26190 起，同一份算法。分析包「初稿留丢」26190 起的标签与 `rsi columns` 列头把两版分开说（`lab.kept_column_note`、`KEPT_COLUMN_SUCCESSOR`），26189 及以前的页面不变。S2 原件与冻结指纹不动 |
| v1.97 | 2026-12-28 | 终审 T8 进球彩留格（Jun 2026-12-28 在事项上答「现在就定成固定做法」）：26190 起每队留的两格照价上最大的两格，研究不换格，只决定哪队多留一格。只改做法文本——`.claude/commands/zucai-packet.md` T8 加「留哪两格」一段（先存 `jqc insale` 快照再抄四格概率与格序、首选只在这两格里标、价动了按定稿时刻重抄、价缺不留格；写法说明由协调会话拟），RUNBOOK B5f、Codex 技能文件与归属账第五节对齐。旁车字段、`packet-check`、页面和 JQ1 的规则、纸面票、结算都没动，机器不核这一条。|
| v1.98 | 2026-12-28 | 终审 T8 进球彩另三件（Jun 2026-12-28 对协调会话的三条建议答「三件都按你建议的来」），26190 起：首发出来后按最新的价重抄一遍，另列的条件要双向、有数据才列；分析里放一张按联合概率分宽度的参照票面，只展示、不是出票（还没有按当时的价算的命令，接上之前照实写缺）；每场答领先后怎么踢、上半场进失球占比、定位球进失球三问，只写在这一步，满 10 期再问 Jun。只改做法文本（命令文件 T8 三段、RUNBOOK B5f、Codex 技能文件、归属账第五节）；旁车字段、`packet-check`、研究提示词和 JQ1 都没动。|
| v1.99 | 2026-12-28 | 终审 T8 进球彩参照票面接上（协调会话 2026-12-28 核过前两次提交后要求；依据仍是 Jun 当天「三件都按你建议的来」里的第二条）：命令文件 T8 末尾那段内联命令多打印一行参照票面——从同一份 `jqc insale` 快照调 `jqc_model.best_rectangle`，注数上限同纸面跟踪 R2（192 注 ¥384），只展示、不是出票，价缺的场打印缺。v1.98 里「还没有按当时的价算的命令」一句到此作废。只读，不写文件；只改做法文本，代码、旁车字段、`packet-check` 和 JQ1 的冻结表、规则、出票、结算都没动。|
| v2.00 | 2026-12-29 | 前瞻实验 F31「弱方赢球路径写薄或无的场，弱方赢得比价格少吗」写好、待登记（Jun 2026-12-29「登记，照例走内核正式登记」「380 场，约 66 期」「照常计」）：终审 t1 的 `win_path` 定死三个值，`packet-check` 26191 起只报不拦；口径在 `decision/win_path.py`，期计数账 `winpath.*`，满 380 场前只显示进度；页尾「前瞻实验」加一栏；原件 `experiments/registry/F31.json`，结账 `rsi grade --exp F31` → `rsi_grading.grade_f31_prospective` |
| v2.01 | 2026-12-29 | 分析包页面翻车面三档试行（Jun 2026-12-29「试行，标『试行，只排阅读顺序』」），26191 起，只展示：`decision/upset_tier.py` 从局面卡标记与研究原件机械分出 警报 / 放心 / 不亮 / 判不了（没有 ≥45% 热门的不分档）；一览每场只出「警报」或「放心」一个标签，逐场卡卡头写档位和触发它的几条，几乎每场都亮的三样标记收进折叠块，「翻车 X%」改写成市场价反推，「核心警示 ≥3」单独标。`judgment packet-page` 出正式页时把档位写进旁车 `upset_tiers`（停售后不写不重算），`packet-check` 一行只报不拦，`final` 里提到三档另报。分法是在旧场里事后挑的（回测 `.nutmeg-data/reports/s1-upset-backtest-1229/tiers-report.md`），不是翻车概率、不当改格理由。`s1_situations`、`s1_hot`、F20、F23、F27、票面规则与许可都没动；26190 及以前的页面不变 |
| v2.02 | 2026-12-29 | 前瞻实验 F32「翻车面『放心』档，热门真的比别的场少翻车吗」写好、待登记（Jun 2026-12-29「1,442 场，到期 2027-12-31」「照常计」）：口径在 `decision/upset_calm.py`，原件 `experiments/registry/F32.json`，`rsi grade --exp F32` 读样本表视图，满门槛前只报场数；页尾「前瞻实验」加一栏（26191 起）。同日 Jun「读研究原件」：三档的洞位不跟终审改，终审 T1 `hole_side` 和研究不同的场，三档区块与那一场的卡头各写一句（`upset_tier.rejudged`，出页时现比，不落盘） |
| v2.03 | 2026-12-30 | 两条路并排（Jun 2026-12-30「以后这两种路径都需要在 SOP 的过程中就做掉，这样可以比较好的让我去对比」）：新模块 `decision/two_paths.py` 与命令 `judgment price-shape`——和主形同一预算、同一份 legs-base 价，胜负彩与任九一张穷举，任九两张以上固定种子搜索；连同交叉格写进旁车 `two_paths`（停售后拒写）。首页「终审定稿」标成「分析链·主形」，紧跟「按价最优·只对照，不是推荐」。26191 起 `packet-check` 缺了、预算不一致、没按新价重算各报一行，只报不拦；不进计数、不改票面、许可与收单顺序。旧期没有这个字段，页面不变 |
| v2.04 | 2026-12-30 | 分析包七步版式（Jun 2026-12-30「默认收起，顶上留『全部展开』并记住你的选择」「分析链主形在先，亲定票紧跟其下」「先不重算，自动标出换了读法的场」「26191 直接用」）：新模块 `decision/packet_steps.py`（样式与脚本 `packet_steps_style.py`），`packet_page.render` 按期号分流，26190 及以前重出逐字节不变；顺序是 主形 → 1 结构 → 2 洞 → 3 拆结构 → 4 防平 → 5 胆 → 6 逐场卡 → 7 冲突与定稿 → 复盘素材，老版式各块原样进折叠条，旧锚点都在。旁车新字段 `jun_intent`（Jun 亲定的票，`decision/jun_intent.py`），有才出，`packet-check` 核格式、只报不拦。旁车 `market` 与 legs-base 两份价现算哪几场换了读法，只标不重算。同日另两处：影子卡「最像 N 场」一行不露在卡面（`SHOW_NEAR_LINE`），四样参考旁边各一行回看小字（`LOOKBACK`）。只改展示，不动许可、默认动作、票面与计数 |
| v2.05 | 2026-12-30 | 前瞻实验 F33「两条路写得不同的场，主形盖中得比按价形多吗」定稿、接线（Jun 2026-12-30「登记，先出登记稿给我看门槛」「940 场，约 82 期，到期 2027-12-31」「遮住累计，逐期表照常给」「照常计」）：口径在 `decision/two_paths_watch.py`，一场一场算、减掉市场预期，盖得多的一边不占便宜；期计数账 `paths.*`（26191 起），满 940 场前累计只显示场数，逐期表进 `judgment final-retro`；页尾「前瞻实验」加一栏；原件 `experiments/registry/F33.json`，结账 `rsi grade --exp F33` → `rsi_grading.grade_f33_prospective`。旁车 `two_paths` 多存一格 `fair`（那一刻 14 场三面的价） |
| v2.06 | 2026-12-30 | 样本表给足彩独有的深研场补写两格价（Jun 2026-12-30「补，只从补上那天往后记」）：建表脚本的足彩段原来不写 `price_read_time` / `price_sporttery`，这类场进不了样本表视图，F27、F29、F32 数不到，F30 查不到赛果。现在读判时价取 `<期>-odds-intl.json`（titan007 15 家均价比例去水，与竞彩场的 `bold_odds.json` 同一种价），没对上就记缺，不拿 500.com 均价顶；体彩价照实记缺（不在竞彩板，没有固定奖金）。补价前先核这场是不是已有另一条记录（先认比赛编号，再认球队别名加开球日，`SeenMatches`），有就只记 `same_match_as`、不补价，免得同一场数两次。起点 `decision_samples_build.ZUCAI_PRICE_FROM`＝北京开球日 2026-12-31，以前的场不回填。登记口径、门槛与已有计数不动；系统一每周重训与样本库从起点起也会读到这类场 |
| v2.07 | 2026-12-30 | 样本表给足彩独有的深研场再补「赛程损耗」一格（Jun 2026-12-30「补，同样只从补上那天往后记」）：建表脚本的足彩段原来不抄 `load`，翻车两步等标签读成缺，F32 多判不了、F27 多记「缺」。现在抄 `<期>-team-load.json`（足彩局面卡打分读的同一份，字段与竞彩场相同），须早于开球；拿不到记缺并写原因（`missing`），读的一侧照旧当缺。起点与两格价同一天（`ZUCAI_PRICE_FROM`），已有竞彩记录的同一场不补。标签、登记口径、门槛与已有计数不动 |
| v2.08 | 2026-12-30 | 修 F30 重复计数（Jun 2026-12-30 看过登记原文后「算照原文修，修」）：原件写「同一场在竞彩与足彩各有研究的，按 match_id 去重、取写得最早的计数版本」，而同一场在两边各有一个 match_id，此前没有对成一个，计数场 51 里 15 场是两份。新增 `decision/match_twins.py`（依次认对号表、样本表已并的行、队名别名加开球相差不到 24 小时），`first_impression.match_ids` 先对编号，`counted_rows` 再照原文去重；开球时刻统一成北京时间 ISO，先后不再受两边写法影响。只有足彩一份的场随之查得到赛果。门槛、冻结项、原件文字与盲显示不变 |
| v2.09 | 2026-12-30 | 前瞻实验 F34「初稿 D0 中的次数，比按价该中的多吗」定稿、接线（Jun 2026-12-30「登记成前瞻观察」「190 期」「遮住累计，逐期表照常给」「看 D0 自己，按价票并排」）：口径在 `decision/d0_hits_watch.py`，一期算一次，同注数按价票并排，区间用精确算法；期计数账 `d0hit.*`（27001 起），满 190 期前累计只显示期数，逐期表进 `judgment final-retro`，页尾「前瞻实验」加一栏；原件 `experiments/registry/F34.json`，结账 `rsi grade --exp F34` → `rsi_grading.grade_f34_prospective`。`shape.d0`（机器初稿 9/9）27001 起的累计跟着遮到同一个门槛（`issue_tallies.SEALED`，`retro tally show` 与 `retro loop` 都不出），账照记，旧期照常显示 |
| v2.10 | 2026-12-30 | 自由额度（Jun 2026-12-30「每期800吧」「进」「能用」「无论几种玩法，总共1024 一期吧」「不算，竞彩照现在的规则走」「不能，自由票也只买任九」「照稿落」；27001 起）：新模块 `decision/free_allowance.py` 管「一期」的对法、资格、哪几张放得下、本期合计；登记加 `--free` / `--free-said-at`，另有 `betslip free` 改标；预审里自由票只报额度与两条承诺，常规票的本期合计把进球彩、半全场备注和自由票都算上，张数与两种玩法各自的合计只数常规票；账房「审票否决仍买」不数自由票、另出「自由额度」一行；分析包 27001 起「钱的状态」由数据出。竞彩、JQ1 纸面跟踪、已登记实验的口径不动 |
| v2.11 | 2026-12-30 | 前瞻实验 F35「竞彩场热门没赢时，研究指平还是指负，比价准吗」写好、待登记（Jun 2026-12-30「中间档：396 场、289 场」「照常计」）：竞彩纸面终审方案（`specs/2026-12-30-jczq-final-review-design.md`）的第 1 步，不花钱，只用研究已写的 `alt_face`。口径在 `decision/jczq_alt_watch.py`，足彩同场三道都查（对号表、样本表、队名核对期次文件）；原件 `experiments/registry/F35.json`，`rsi grade --exp F35` 读样本表视图，满 396 场前只报场数 |
| v2.12 | 2026-12-30 | 竞彩纸面终审第 2 步与前瞻实验 F36 写好、待登记（Jun 2026-12-30「只开终审一个」「到 85% 才停」「中间档：396 场、289 场」「照常计」）：①契约 `decision/jczq_final.py`——一场一份 `jfinal-<场次>.json`，开球前 5 分钟冻结、只写一次，每格标明主读数 / 并排 / 只记；②固定尺子 jf1 与指令 v1 在 `decision/prompts/`，指纹钉在代码里，改一字＝换口径、另登记；③`jczq_final_pack.py` 挑场与白名单打包（出现局面卡、第一印象、赛果就拒绝）、`jczq_final_form.py` 机器算近况数、`jczq_final_runner.py` 额度闸与会话；命令 `research jczq-final`；④定时模板 `com.nutmeg.jczq.final` 入库未装载；⑤计数 `jczq_path_watch.py`、原件 `experiments/registry/F36.json`。不出票、不记账、不上页面 |
| v2.13 | 2026-12-30 | 6 场半全场登记渠道（Jun 2026-12-30「做，先核开奖数据从哪取」；取数核对 `evidence/2026-12-30-bqc-channel.md`）：渠道 `banquanchang`、期次键 `bqc-<期>`，12 格每场先半场后全场，和进球彩一样只入账不审票；`retro encode --bqc-issue` 只认官方开奖（gameNo=98），输赢进月净值，全对而官方单注没出的留待结；新命令 `bqc insale [--save]` 取停售与开球时刻供归期；`retro loop` 列半全场未结。自由额度与本期合计改数登记的票，旧的 `BQC:` / `BQC自由:` 备注继续认、金额对得上就只算一次。`betslip settle` 不再碰进球彩与半全场。没有新增否决。纸面跟踪只有登记稿 `evidence/2026-12-30-bqc-paper-prereg-draft.md`，未登记、未接线 |
| v2.14 | 2026-12-30 | 前瞻实验 BQ1「半全场的大众押法，和冻结模型说的一样吗」定稿、接线、待登记（Jun 2026-12-30「60 个有效读数」；遮累计与价不齐记缺是照以往选法的默认）：`decision/bqc_model.py`（冻结参数与两张纸面票）、`decision/bqc_paper.py`（出票、结账、读数）、`bqc paper / settle / status`；做法照 JQ1，义务由 `rsi.sweep` 带跑，不加定时作业；原件 `experiments/registry/BQ1.json`，`rsi status` 与 `rsi grade` 满门槛前只报期数。JQ1 的规则与读数不动。同日宪法 §4 那句「半全场还没有登记渠道」改成已有渠道、旧备注继续认（Jun「签，照这句改」） |
| v2.15 | 2026-12-30 | 每日 RSI 闭环的判决步认「待登记」：内核里还没登记、登记原件写的 `registered_at` 晚于今天（北京日期）的实验记 `pending_registration`，和「未到期」一样不算失败，摘要写明哪个实验、原件写的哪天；到了日子没登记、没有原件、没写日期照旧记失败。此前 F36 这类先接线、过几天才登记的实验会让闭环每天报一次失败。`rsi verdict` 的行为与判决逻辑不变 |
| v2.16 | 2026-12-30 | 月预算与水下（Jun 2026-12-30「预算可以先定一万二」「水下8000 以后每期控制到500以内」；玩法与竞彩算不算是同日在事项上点的）：常量在 `bankroll.py`；`account.month_budget` 出已花、还剩、大约还剩几期、平均每期，账房与分析包「钱的状态」同一句，不拦、不记破例；水下由 `free_allowance.stamp_water` 在首次登记时写在票上（`underwater`），¥500 之内的任九、胜负彩自动算自由票，其余记 ⛔、足彩票记 `STOP`，进球彩、半全场由账房列出；`preview-set` 按计划顺序放额度。初稿规则与帽（S2b）、JQ1、竞彩规则不动 |
| v2.17 | 2026-12-30 | 「系统对 Jun」同格配对账（只记分，不是登记实验；27001 起）：新模块 `decision/system_final.py` 与命令 `judgment system-final`——售日 17:15 那档价以后把裁决前的系统定稿存成 `<期>-system-final.json`（只写一次，连同那一刻的价与按价形；没人存由 `zucai-lineup-watch` 18:00 起代存），Jun 亲裁改掉的格还原成系统开口前的倾向；`judgment final-retro` 加系统定稿、按价形、Jun 实票各行与「三方不同的格」一表；期计数账加 `vsjun.*`（净多盖中 / 场，带市场预期，胜负彩、任九分开），带按价的两项跟 F33 一起遮，`retro loop` 不把它当命中率读；`packet-check` 27001 起报人裁清单缺 `system_lean_before` 或两面的条目，只报不拦 |
| v2.18 | 2026-12-30 | 前瞻实验 F37「故事响、价不跟：被看衰的队，赢得比价多吗」定稿、接线、待登记（Jun 2026-12-30「登记，294 场」；「跟没跟」不写死几个点是协调会话定的）：新模块 `decision/story_price.py`；终审 `t4` 每行加 `story_against`（主 / 客 / 缺），`packet-check` 27001 起缺了只报不拦，终审怎么判断不变；`<期>-system-final.json` 加 `open_move`（国际盘开盘到存价的位移）；期计数账加 `story.*`，满 294 场前累计只显示场数；`judgment final-retro` 的 T4 一段 27001 起统一成「被看衰的队从存价到收盘胜率涨了几个点」，不打 ✓✗，26190 及以前照旧口径；原件 `experiments/registry/F37.json`，结账 `rsi grade --exp F37`。没有新增否决、规则或定时作业，别的实验口径不动 |
| v2.19 | 2026-12-31 | 月池与两种按价票的规则（Jun 2026-12-31「签，照稿落，2027-01-01 起算，竞彩停到月底」；稿与签字记录 `specs/2026-12-31-month-pool-wording-draft.md`）：两套线按下单日分（`bankroll.pool_rules`），12-31 及以前下单的票、12 月账房照旧。2027-01-01 起下单：月池 ¥15,000（净额，待结按全损，竞彩算在内），用完后每期 ≤¥750、只任九和胜负彩、竞彩停到月底；一期 ≤¥1,500（任九加胜负彩 ≤¥1,000，进球彩加半全场 ≤¥500），放得下的自动算自由票，审票照算、结果记 `display_only` 与 `shown`，不拦、不记码；放不下的整张算常规票。账房与分析包加「剩余额度」（`account.pool_quota`），只报数。分析链主形、机器初稿、两条路、系统定稿的帽不动，仍读记分牌常设定额；历史回放 `gym/run.py` 钉在 8,000 |
| v2.20 | 2026-12-31 | 推荐位接进流程（宪法 §2 第 3 条；27001 起）：新模块 `decision/recommended.py`——`judgment jackpot-ticket --write` 把任九高命中形、胜负彩大奖形写进旁车 `recommended`（停售后不写，月池用完时大奖形合计 ≤¥512），分析包首页最前两行，`packet-check` 两项只报不拦；2027-01-01 起下单的胜负彩票，预审报估计税后一等奖最低多少，登记时存 `diagnosis.prize_estimate`；`final-retro` 加推荐位各行，期计数账加 `recommend.sfc`、`recommend.rj`（后者的累计跟 F34 一起遮）。机器初稿、分析链主形、两条路、系统定稿的算法和帽不动 |
| v2.21 | 2026-12-31 | 前瞻实验 F38「热门不胜三档」定稿、接线、待登记（Jun 2026-12-31「登记，只记分」「396 格」「都加」）：新模块 `decision/fav_miss.py`；终审 `t1` 加 `fav_miss` / `fav_miss_basis`，`final.fav_miss_at` 记写完的时刻，`packet-check` 27001 起缺了只报不拦；期计数账加 `favmiss.*`，门槛除合计 396 场外还要两档各占三分之一（`issue_tallies.GATE_COUNT`）。大奖形的并排项：新模块 `decision/jackpot_watch.py`，`judgment jackpot-ticket` 加 `--swaps`、`--must`、`--must-not`、`--judged`、`--save` 与单选否决一行；`zucai-lineup-watch` 在 system-final 之后代存 `<期>-jackpot-watch.json`；`judgment final-retro` 加两段。推荐位、机器初稿、两条路、系统定稿的算法和帽都没动，没有新增否决、规则或定时作业 |
| v2.22 | 2027-01-02 | 前瞻实验 F39「相似案例卡每场指一面」定稿、接线、待登记（Jun 2027-01-02 在事项上定四条）：新模块 `decision/case_lean.py`；`experiments/case_card.py` 加 `lean` 一步（一条命令做完；没登记、价早于售日 17:15 那一档、已停售都不开跑；额度闸拦住按固定理由放行并留档；会话失败当场封成记缺），旧的 `pick` / `reveal` 27003 起不接；期计数账加 `lean.*`，满 480 场前累计只显示场数；逐期表只由 `case_card.py score` 出，分析包与 `final-retro` 都不显示；原件 `experiments/registry/F39.json`，结账 `rsi grade --exp F39`；跑法在 RUNBOOK B5g。没有新增否决、规则或定时作业，别的实验口径不动 |
| v1.100 | 2026-12-28 | 刹车期单票帽只剩一个数（Jun 2026-12-28「¥400（预审现在用的数）」）：机器初稿的刹车档改取 `bankroll.BRAKE_SLIP_YUAN`（¥400），不再是初稿帽的一半（12-27 起曾是 ¥256，没有一期按它出过）；手动 `--cap` 低于 ¥400 时取那个帽。「初稿」那一张、`default_cap`、S2b 的登记原件与冻结指纹、常设定额都没动；26189 及以前重出的刹车档本来就是 ¥400，不变 |
| v1.101 | 2026-12-28 | 「热门马上还有比赛」补上数据来源（Jun 2026-12-28「补：每天多取未来 10 天赛程，只从上线日往后记，出包检查加一行全缺提醒」）：新模块 `decision/team_next.py`——每天 10:05 的 `load fetch-schedule` 顺带用 ESPN 日板取未来 10 天还没开踢的场（作业定义不改；取不到不挡原来的日程），只填损耗台账的 `next_days`。**不算出场**：休息天数、14 天场数、F16 的触发与 F27 的「翻车两步」不变；开球日早于取数日的场不给，不回填；认队只认 ESPN 编号，男女足同名分不清的记缺。标签的判法、阈值与 `VIEW_VERSION`（v4）不动，没有已登记实验读这条标签；影子模型（situ-v1、外部场版）从此会读到有值的这一格。`research s1-check` 与 `judgment packet-check` 多一行「整条信号全缺」，只提醒 |
| v1.58 | 2026-12-18 | 按翻车形式盖的口径放宽与读数门槛（Jun 2026-12-18 同日再定）：`flip_form` 从实际双选格放宽到所有有热门的场，每场按价格法与翻车形式法各记一次——`flip_form.cover|price`（两法不同格）加 `flip_form.same`（两法相同格）；逐场卡单、丢的场也写两法各盖哪面；第一次读数攒满 100 个两法不同格（`issue_tallies.READ_AT_N` / `READ_GATE_BY` / `BLIND_PREFIXES`），之前 `retro tally show` 只写进度、`retro loop` 第 2 节加进度行（`iteration_loop.counters_progress`），不出胜负 |
| v1.57 | 2026-12-18 | 按翻车形式盖双（Jun 2026-12-18「先验证，两步都做」；只展示、只计数，双选仍排价格最小面）：①回测 `experiments/flip_form_backtest.py`（报告 `.nutmeg-data/reports/2026-12-18-flip-form-backtest.md`）——26152–26185 实际双选两法不同 34 格，B−A＝−3 [−9.5, +3.5]；②`decision/flip_form.py`：逐场卡卡头默认动作下并排写「按翻车形式盖」的双与全对影响（`packet_page._flip_form`）；期计数账 `flip_form.cover|price` 由 `retro tally auto` 机械算，26187 起记。票形对照与初稿 D0 不动 |
| v1.56 | 2026-12-15 | 建库里没有的队（Jun 2026-12-15「先修同步再建那些队」）：`experiments/entity_backfill.py` 列出近两个月足彩期次 / 体彩板面里台账认得出、画像库没有的俱乐部，按中文来源赛事名（只见过洲际赛的退到日程联赛名）定所属联赛，逐队给一场同场作证；种子追加 152 队、20 个联赛，只写身份字段（id、中英文名、别名、competition_ids），画像留空。同名队（哈茨、葡国民、萨巴赫）、找不到同场作证的 7 队不建；埃夫斯堡种子里已有（swe-elfsborg），补「埃夫斯堡」「IF Elfsborg」两个别名。沙盒：同步预演只有新增（172 实体 + 已有实体 37 个别名，会改 0、冲突 0），真跑后再预演 0；赛后画像预演「库里没有这支队」25 → 1（葡国民），157 场回看与 schedule-check、台账读数不变（只是队键从 `name:` 换成种子 id）。生产库等 26185 出完再跑。 |
| v1.55 | 2026-12-15 | Jun「许可单开平从 26185 起单独计数，未许可单那条落到代码里」：①期计数账加 `licence.single`（许可单单面开出，接手记 `licensed_dan_open`）、`licence.single_draw`（开平）、`licence.single_draw_flip1`（其中研究翻车面写平的开平），都带市场预期，26185 起由 `retro tally auto` 机械记、不回补；`retro loop` 的读数行带市场预期；②P-6b6f1c73 落码（`decision/single_pact.py`）：`betslip preview / preview-set / register` 报一行「本期承诺：守 / 破」——本期足彩票 ≥2 张时，带着同一场的票（足彩＋同场竞彩胜平负腿）≥2 张同单一面、这场按当期许可口径不许可＝破；不是否决、不记码、不改退出码。都不动分析包、页面与 `packet-check` |
| v1.54 | 2026-12-15 | 实体同步改安全（Jun 2026-12-15「先修同步再建那些队」）：`decision-entities-sync` 两个方向都先出计划（`entities.plan_sync` / `plan_export`，`--dry-run` 逐类打印新增 / 会改 / 冲突）。种子 → 库只新增：新实体、新别名（并集）、新笔记、补空字段；库里已有的笔记连同 kind/family/有效期/退役一字不改，种子那条 at 更新的、标量两边不同的列冲突不覆盖。库 → 种子：笔记以库为准，别名并集，种子独有的实体保留。旧版两处会冲：同 key 笔记 at 相同时种子副本赢（12-14 库里打的 1,571 条 kind/family 会被冲掉），回灌种子整行用库替换（种子别名丢）。生产差异分类：共 298 实体，笔记 2,634 条同 key 只差标记或退役（库领先）、库独有 648 条，实体字段仅 36 队别名种子多，无人工改动冲突 |
| v1.53 | 2026-12-15 | 球队别名补表（Jun 2026-12-15「球队别名表补上」）：认队的三张表——种子 `teams[].aliases`、俱乐部表 `jczq_club_team_aliases.json`、国家队表——按 `experiments/team_alias_backfill.py` 补别名 126 条（种子 35 条 34 队、俱乐部表 85、国家队表 6；中文 122、英文 4；叻武里只一场作证，Jun 当日确认后补；每条都有比赛作证：同场对手接名、写法变体、对手作锚 ≥2 场、联立 ≥2 场；中文同名不同队如「红星」不写；只一场作证的列「拿不准」）；不建实体、不跑 `decision-entities-sync`（认队直接读种子文件）。台账 `default_resolver` 加读俱乐部表，中文简称与英文日程落同一个键；同名队（日程同名两支）没学到 id 时按撞车赛事 keep/drop/unsure，unsure 的日子不算出场、台账记 `namesake_unsure`，翻车两步读成缺；`load schedule-check` 加「台账认不出的队」一行；赛后画像跳过的队分「认不出 / 认得出但库里没有（不建实体）/ 种子没同步」。157 场回看（reports/2026-12-15-team-load-recount-aliases-v2/）缺 56→51 |
| v1.52 | 2026-12-15 | 轮换窗口收窄（Jun 2026-12-15「只算欧战和杯赛」）：研究契约（中英）`<side>_rotation.window` 只问本场前后约 3–4 天内有没有欧战（洲际）或杯赛，与许可 q5 同一口径，联赛强强对话不算（v1.51 的「或强强对话」是派活时加的，不是 Jun 原话）；中文金值随之改；读数端本来就不按赛事类型认窗口，不用改 |
| v1.51 | 2026-12-15 | 研究必答上一场与轮换窗口、修台账计数（Jun 2026-12-15「做，让研究每场必答轮换和上一场，并修台账计数」）：①研究契约（中英两份）`schedule` 写出四个固定键 `home_prev`/`away_prev`（{date, competition, kind: league/cup/continental/national/not_found, rest_days, source}）与 `home_rotation`/`away_rotation`（{window: yes/no/not_found, basis, source}），查不到写 not_found；中文金值 `SYSTEM_PROMPT_SHA`/`CONTRACT_SHA` 随之改，rubric、问题表、brief 未动。②收货检查只标不拦：`research_intake` 新 WARN 码 `schedule_prev_unanswered`/`schedule_rotation_unanswered`，腿上记 `schedule_answers`；只读命令 `nutmeg load schedule-check --day/--issue`。③台账：`LoadIndex.appearances` 把同一队 ±1 天的出场归一场（API-Football 当地日 vs 体彩北京日把晚场记两次，14 天记到 6–8 场的根因）；`bridge_names` 用同一场的对手互接两边各缺的别名（英文名 → 队键、`name:` 简称 → 种子键）；日程行起存球队/联赛 id，按「两队都对得上」学 id、分开同名队；`is_national` 国家队长歇不算缺。历史台账不回改，重算写 `reports/2026-12-15-team-load-recount/`（`experiments/team_load_recount.py`）。④`fatigue_upset` 读新字段（窗口答了 yes/no 这条就定，F_rotation/q5 不再算缺；台账缺休息时用研究 rest_days），旧写法照读。157 场 ≥57% 热门：只修台账，缺 67→56（14 天 >5 的队 41→1、休息缺或 >30 的俱乐部队 25→12）；余下 56 场里 45 场补研究两项就能定 |
| v1.50 | 2026-12-15 | 系统一每期正确工作（Jun 2026-12-15「我需要他每一期都能正确地工作」；全部影子、只展示、不拦票）：`decision/s1_check.py`——①**自检** `research s1-check --issue/--day`：逐场类型卡、局面卡开球前写、写卡时的最新模型、写卡时现行的标签版本与门、往后攒的信号、分析包那一格、最像的 k 场，首行「系统一本期 N/14 场正常」；`judgment packet-check` 末尾只警告不改退出码，分析包页首写「系统一本期工作状态 N/14」与缺的场。②**开球前补齐**：`zucai-lineup-watch` 末尾 `refresh`（不新增作业）。③**开球后不写**：`score_research` 开球后返回 `after_kickoff`，覆盖前旧卡追加 `situ-log.jsonl`，给了样本库就留存 `near`。④**每期对照**：结算赛后画像之后写 `s1/issues/<期>.{json,md}` 与滚动汇总，读数口径 r1 写死。新命令 `research s1-record`（手动补跑口）。设计 `specs/2026-12-01-s1-working-version-design.md` §16 |
| v1.49 | 2026-12-15 | 系统一启用修正的门收紧（Jun 2026-12-15「收紧门槛，每周作业装载」，选「区间整体好于市场才显示修正，否则照市场」）：`s1_calib.GATE="ci95"`——折外对市场的差 95% 日簇自助区间上界 < 0 才启用「局面修正」或「只校准常数」（旧门「均值 < −一倍标准误」记 `GATE_BEFORE="se1"`）；拟合与局面卡、分析包同一条。已落盘模型不覆盖，读时 `regate` 重判（与用新门重拟合一致）：`s1-situ-2026-12-01` 热门胜常数、`s1-situ-2026-12-14` 热门胜局面修正都改为照市场，外部场版平局、一边倒改为照市场；侧车记 `gate` / `gate_fit`。新门下的学习曲线另存 `s1/curve/2026-12-14-ci95/`（`research s1-weekly --curve-name`）。`com.nutmeg.s1.weekly` 由 Jun 装载 |
| v1.49 | 2026-12-15 | 翻车两步改严（Jun 2026-12-15 晚「缺上一场信息的要记成『缺』，把这个读法改严」）：`fatigue_upset` 每条信号三态（有 / 没有 / 缺），缺的输入补上可能改级别就记 unknown（页面写「缺」与缺哪一项），已 ≥2 条的照旧是高；「对手能抓」把缺的输入各种可能试一遍，级别不唯一记 unknown；两步交叉后状态不唯一记 unknown，`yes` 字段给「两步成立」三态。研究「上一场」改认 `_prev/_last/_last_match/_previous/<方>.last`（只读第一句、剥掉「不是欧战/杯赛」类否定）——以前只认 `_prev`，157 场 ≥57% 热门里 119 场读成「缺研究上一场」。期计数账 `fatigue2.*` 不收缺的场；一览对仍可能两步成立的缺场加不标红的「疲劳两步 缺」、洞卡一行小字。系统一标签升 `VIEW_VERSION=v3`（两条疲劳标签缺记 None）。样本内回看 ≥57% 热门 157 场：两步成立 54→53、只一步 43→20、不疲劳 41→17、缺 19→67；两步组热门开 62% vs 市场 70%，−7.4pp [−19.6, +4.8] |
| v1.48 | 2026-12-15 | 系统一迭代（Jun 2026-12-15「四块都做」；全部影子、只展示、不拦票）：①**每周重训**——`research s1-weekly`（`decision/s1_weekly.py`）每周一用本周一之前的样本拟合 `models/s1-situ-<本周一>/`（同一个 `fit_and_save`，目录已存在就拒绝），出上一周样本外读数 `s1/weekly/<周一>/`（口径同月报，多一栏「拟合值对市场」），并步进式回放学习曲线 `s1/curve/<周一>/`；作业定义 `com.nutmeg.s1.weekly`（周一 11:30，未装载），月度作业不变。②**新赛前信号**——局面标签表升 `VIEW_VERSION=v2`，v1 的 24 条不动，追加 8 条：洞在热门·未价、洞在热门 ≥2 级 / 3 级、否决项预警 ≥2、热门疲劳高、翻车两步成立（套 `fatigue_upset.two_step`）、热门有开着的赛后观察项、热门画像没有当前时效笔记（后两条只能往后攒：打分时读画像、写进侧车 `forward`，训练只取开球前写下的侧车）；研究块口径只加 `q5_no_rotation_window` 与 `underdog_path_exists` 两个键。③**决定成败的样本库**——`decision/s1_library.py`：前瞻研究场 × 局面向量 × 赛果，标「信号亮·热门没打出 / 打出」「实票致死」（`betslips.jsonl` 已付款腿没盖住赛果）「研究票形死」（§1e 同规则）；同档 + 信号集 Jaccard + 赛事类型 0.25 取最像的 k=10 场（k 与权重没回测过）。④**局面卡进分析包**——逐场卡第 13 格「局面卡与最像的历史场（影子）」默认折叠（`packet_situ.py`）：亮了哪些局面、各目标修正（模式、n、折外区间）、预期盘口走向、最像的 k 场；14 场一览加一个小标签。P-8b642a9f 只签了展示一半（RSI 登记未签）。读数见 `evidence/2026-12-15-s1-weekly-curve.md` |
| v1.47 | 2026-12-15 | Jun 两项要求：①盘面难度加 7 档细档（logP9 七分位）与每档版型建议（`board_difficulty.fine_band` / `advice_lines`、`packet_front.render_fine`；数据由 `experiments/shape_difficulty_backtest.py --fine-bands 7 --summary-json` 写进小 JSON `bands`，`reports/2026-12-15-shape-difficulty-backtest.md`）——首跑七档都是 2单7双、不倍投、不冲 14 场；推荐票 `pick.why` 必填，缺 `pick` 页面醒目写「缺」，与机械形同面标出（`packet_pick`）。②翻车两步 `fatigue_upset.py`：热门疲劳 × 对手能抓，两步都成立才进合并读数整行、一览标签、洞卡，只一步写小字；期计数账新列 `fatigue2.*`（26185 起）；否决项、许可、F18、F20 不动。顺手修：`packet_page` 读损耗台账时 `rows` 是字典，原来读成空表（§1f 损耗兜底一直没生效）。|
