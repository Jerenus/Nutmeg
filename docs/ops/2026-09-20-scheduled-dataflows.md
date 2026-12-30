# Nutmeg 定时数据流与断流后果（2026-09-20 立）

> 运行权威是 `~/Library/LaunchAgents/com.nutmeg.*.plist` 与 `launchctl list`；plist 单一来源 `ops/launchd/`。
> 2026-12-30：新增模板 `com.nutmeg.jczq.final`（竞彩终审，纸面记分），仓里 **28 份**作业定义，其余 27 份已装载，这一份**未装载**。
> 2026-12-22 起仓里是**模板**（`__REPO_ROOT__`、`__HOME__`），不能直接 `cp` 安装：`scripts/install_launchd.sh` 填成本机路径并显示与已装的差异，加 `--install <作业>` 才写入并装载（装载仍要 Jun 当次同意）。
> 2026-12-04：OpenClaw 不再承担 Nutmeg 定时任务——08:10 昨日内核结算与 17:15 临场刷板迁为 `com.nutmeg.decision.settle` / `com.nutmeg.decision.pm`（仓里 **26 份**作业定义；两份新定义的装载与 OpenClaw 停用由 nutmegbot 同一时刻切换，切换前 **24 个**已装载），12:30 D1/D2 补结算退役。
> 2026-12-02 更正：`com.nutmeg.agent` 与 `com.nutmeg.agent.watchdog` 已于 2026-11-30 装载（门 A）；`com.nutmeg.ontology.snapshot` 2026-12-02 Jun「装」后装载并试跑成功，现在 **24 个**全部已装载。2026-12-01：新增 `com.nutmeg.s1.monthly`，深研两档末尾加局面卡段（仓里 **24 份**作业定义）。2026-11-19：仓里 **23 份**作业定义，**20 个**已装载，3 个（`com.nutmeg.agent`、`com.nutmeg.agent.watchdog`、`com.nutmeg.ontology.snapshot`）合入未装载；OpenClaw 仍在用 **3 个**确定性任务。沿革：2026-10-02 新增 `account.month`、退役 `zucai.f2-observe`；10-04 退役 `day.dream`（Dream 规则 v3 改由 `gym run --policy jczq_rule_v3 --belief read` 回放）；10-08 新增 `ops.deadcode`；10-13 `decision.web` 进 launchd；10-26 新增 `jczq.research-pm`、`schedule.fixtures`、`zucai.lineups`；11-07 新增 `arena.freeze`、`arena.settle`；11-13 删除从未装载的 `decision.lanip` 定义；11-17 合入 `agent`、`agent.watchdog`；11-19 合入 `ontology.snapshot`（内核库每周快照）。
> 结构总图与每日时序图见 `docs/ARCHITECTURE.md` §2。新增或退役定时器必须同一提交更新本页、`docs/ARCHITECTURE.md` §2 与运行记录页登记表 `nutmeg/decision/day_runs.py:JOBS`。

## launchd

| Label | 时刻（BJT） | 命令 / 产物 | 喂给谁 | 断流后果 |
|---|---:|---|---|---|
| `com.nutmeg.decision.am` | 08:00（失败 30 分后重试一次） | `scripts/openclaw/nutmeg_scheduler_ops.py run-strict --stage am` → `decision-am`：板面、赔率快照入内核；成功后自动 `research board` + `rsi schedule` + 并集池刷新 | 判断层、RSI 义务排程 | 当日没有板面；体彩**一场都没开售**（含完全为空）记为合法空盘（`NUTMEG_OK … empty_board`，2026-10-02 / 10-05） |
| `com.nutmeg.decision.settle`（2026-12-04 由 OpenClaw 迁入） | 08:10 | `ops-run decision.settle` → `decision-settle --run-date <昨天> --output-dir .nutmeg-data/jczq --no-dry-run --format json`（内核 reconcile → calibrate → 复盘报告，分析投影重算）→ `nutmeg_scheduler_ops.py build-context`（重写当日 `scheduler-context.json`）；两段逐段进 `logs/runs.jsonl`，结算段失败上下文段照跑、整条退出 1 | 内核 Read 的 Brier / CLV 结算、`analytics.duckdb` 投影 | 昨日内核账未结（09:45 `day.settle` 只结实票，不替它） |
| `com.nutmeg.jczq.results-backfill` | 09:30 / 15:30 | `scripts/jczq_result_backfill.py` → `jczq/jc-results.json` | 结算、语料、夜账 | 结算与语料停在旧日期；stdout 首行 `⚠️RESULTS_STALE` 时退出 2，不得把旧结果当完整结算源 |
| `com.nutmeg.day.settle` | 09:45 / 15:45 | `day run --job results` + `--job settle`：昨日 90' 赛果桥 → 实票结算 → 记分牌复盘编码 → 处方预测记账（赛果 15:45 才到时结算段在 15:45 重跑）→ 赛后画像 `decision-profile-postmatch`（2026-12-15 起，结算段最后一步、跳过时也跑；回看三天竞彩日与刚开奖足彩期，幂等；失败记 exit 1 不挡前面；2026-12-24 起另取 ESPN 公开接口补空栏，并给有完整画像的俱乐部补板面外的场，断网只计数） | 记分牌、账房、gym 回放的实际票面；画像 store 赛后笔记 / 观察项 / 联赛读数、`experiments/issue-tallies.jsonl` 的 `watch.*` | 昨日票未结；账房缺数 |
| `com.nutmeg.jczq.research` | 10:00 | `decision-am` → `research run`（并集池，预算 10000 场/日，带 rubric 问题表）→ `research refresh`（入库 + 建 Read + 交本体 + 投影，一次；2026-10-08 前是 intake / build-reads 两步、入库一轮跑 3 次）→ `research situations --day`（系统一局面卡，影子，连当天截止的足彩期，2026-12-01）；并集池刷新同时自动建足彩 legs-base | 研究文件、Read、内核 revision、机器初稿输入、R0/R1 | 判断层零产出；空盘日入库与建 Read 自动跳过 |
| `com.nutmeg.schedule.fixtures` | 10:05 | `load fetch-schedule --back 1 --ahead 1` → `schedule/apifootball/<日>.json`（API-Football 全联赛日程，昨天到明天）；同一条命令另取未来 10 天的 ESPN 赛程 → `schedule/espn-ahead/<取数日>.json`（2026-12-28 起），只喂损耗台账的「下一场」 | 损耗台账的休息天数、六条件④机械判 | 台账覆盖变窄，休息天数缺或标「?」 |
| `com.nutmeg.jczq.research-pm` | 16:30 | `research run` → `research refresh`：补研上午没赶上的场（午后开售、加场），再刷新判读 → `research situations --day`（系统一局面卡，影子，2026-12-01） | 研究文件、Read、晚版判决页、`situ-*.json` | 这些场停在 `price_only`，晚版判决页没有它们的研究 |
| `com.nutmeg.jczq.final`（2026-12-30 入库，**未装载**） | 11:15 / 17:45 | `ops-run jczq.final` → `research jczq-final --day <今日>`：足彩之外、有赛前研究的场，每次最多一个会话、14 场；安装与停用见下节 | `jczq/daily/<日>/jfinal-*.json` → 前瞻实验 F36；不进票、账、判决页 | 当次各场记缺、不补；F36 晚到门槛 |
| `com.nutmeg.decision.pm`（2026-12-04 由 OpenClaw 迁入） | 17:15 | `perl scripts/with_timeout.pl 900` 包 `nutmeg_scheduler_ops.py run-strict --stage am`（与 08:00 同一条；当天重跑是合并不是覆盖；不走 `ops-run`、不重试，超时退出 124 并在 err 日志打带时间戳的 `NUTMEG_FAILED`） | 17:15 加场与午后开售的场上板、赔率快照；晚版判决页、路由的加场研究 | 17:15 后上板的场没有板面行；空盘日 2026-10-02 起不报失败与告警 |
| `com.nutmeg.arena.settle` | 09:50 / 15:50 | `arena settle` + `arena board`：结算虚拟票，重算当月榜单 | `jczq/arena/settled.jsonl`、`board-<月>.md` | 不进净值 |
| `com.nutmeg.arena.freeze` | 18:40 | `arena freeze`：抓实时体彩价和国际盘，冻结当日虚拟票和随机地板；失败不补票 | `jczq/arena/{tickets,days}.jsonl`、`floor/`、`legs/` | 不进净值 |
| `com.nutmeg.rsi.loop` | 10:45 | `rsi loop` 9 步：终盘补采 → 两读 → 语料 → 前瞻结账 → 到期判决 → 因子提案 → 实力指数 → 记分牌解析 → 自动提交实验文件 → `analytics/rsi-loop/latest.md` | 实验层、当日报告的「待人决定」 | 判决与提案停在前一天；`--force` 可当天重跑 |
| `com.nutmeg.zucai.prep-morning` | 11:00 | `zucai-prep --slot morning --dispatch-telegram`；备料后带期号入本体（产 store-ids）；**截止日当天**三档备料后都接 `research fact-check --issue`（2026-11-16，只核可单选档 A/B/b 的研究；11:00 档核齐，之后只核换过的；约 $1.3/期）。三档推送同一规则（2026-10-05）：只在位移超门槛（列出场次与 pp）或分歧闸状态变化时发，探测/抓取失败照发 | 足彩样本池、legs-base | 当期赛程与早盘快照缺 |
| `com.nutmeg.zucai.prep` | 14:00 | `zucai-prep --slot afternoon --dispatch-telegram`：重抓、与早间比位移 | 同上 | 午后位移不可见 |
| `com.nutmeg.zucai.prep-revision` | 18:30 | `zucai-prep --slot revision --dispatch-telegram`：截止前最后一次位移复核 | 同上 | 晚盘变化未进入最终判断 |
| `com.nutmeg.day.brief` | 12:00 / 14:20 / 18:35 | `day run --job brief`（12:00 带模型解释）+ `day publish --out site`：当日报告、会话入口、待人决定、足彩初稿自动重建 | `/today`、站点、Jun | 读到旧报告 |
| `com.nutmeg.day.verdict` | 12:30 / 18:45 | `research refresh` + `research verdict`：刷新判断后生成判决参考页 | Jun 的人工裁决 | 看旧页 |
| `com.nutmeg.day.broadcast` | 每 10 分 | `day run --job broadcast`：截止前 30 / 10 分钟 Telegram。**2026-10-02 起只提醒两类**：足彩在售期停售前仍无登记实票；竞彩预审过方案却未登记（截止＝预审腿最早开球）。每次现算 | Jun | 截止无人提醒（26130 复发） |
| `com.nutmeg.zucai.lineups` | 每 15 分 | `zucai-lineup-watch`：票内场开球前拉首发，与研究记的相反才推；有分析包无实票时停售前 30 / 10 分各推一次；18:30 票内场位移 ≥3pp 推一条汇总；状态 `zucai/<期>-lineup-watch.json` | Jun（Telegram，只推要动作的） | 首发复核与停售倒计时没人推（26150 复发） |
| `com.nutmeg.rsi.sweep` | 每小时 :00 | `rsi sweep`：兑现到期的观察义务（只认 active 义务） | F5 / F9 / R0 / R1 | 加场日义务过期成缺口，不能回补 |
| `com.nutmeg.account.month` | 每月 1 日 16:10 | `account month --previous --write` → `analytics/account/<上月>.md` | Jun（月报） | 月报缺席（可手跑） |
| `com.nutmeg.s1.monthly` | 每月 1 日 10:20 | `s1_scores.py`（官方比分）→ `decision_samples_build.py`（样本表）→ `research s1-fit --cutoff <本月 1 日> --skip-existing` → `research s1-monthly --month <上月>`（2026-12-01，Jun 当次要求装载） | 系统一工作版：局面校准模型、月报与风格台账；样本表由 10:45 rsi loop 提交 | 局面卡沿用上月模型；样本表太旧时 `s1-fit` 拒绝并记失败段 |
| `com.nutmeg.ops.deadcode` | 每周一 09:20 | `python scripts/deadcode_report.py` → `analytics/deadcode/<日>.md` + `latest.json` | 工程（`ops-status` 待办行；不推送） | 死代码重新堆积到上千行才被发现（可手跑） |
| `com.nutmeg.decision.web` | 常驻（KeepAlive，2026-10-13 起） | `decision-web --host 0.0.0.0 --port 8787`：`/day` `/issue/<期>` `/jczq/<日>` `/ledger/<月>` `/inbox` `/corrections` `/agent` `/runs/<日>` `/verdict/<日>` `/betslips` `/observe` 等页面；非本机访问先过密码页 | Jun（本机与手机） | 页面不可达：页上走桥、截图登记、待签、行内追问都停 |
| `com.nutmeg.agent`（2026-11-30 装载） | 常驻（KeepAlive，每 30 秒一轮） | `nutmeg agent run`：内核桥、业务日历定时器、规则路由、作业表（`ops-run agent.<规则>`）、心跳 `agent/heartbeat.json` | 研究 / 刷新与初稿 / 核验提前到事件发生时；Jun（只推要动作的） | 退回固定钟点；cron 照跑（动作幂等） |
| `com.nutmeg.agent`（同上，S5.1 起草员开关不为 off 时） | 事件驱动：核验完 / 停售前 9 小时定时器 | 规则 `draft_packet_when_ready` → `ops-run agent.draft_packet_when_ready` → `nutmeg packet draft --issue <期> --data-dir <根>`：只写 `zucai/drafts/<期>/` | Jun（live 档在状态卡看草稿；shadow 停售前不可见） | 没有草稿，会话照常手出包；开关默认 off，规则与定时器不注册 |
| `com.nutmeg.agent.watchdog`（2026-11-30 装载） | 每 30 分 | `ops-run agent.watchdog` → `nutmeg agent watchdog`：时限分档、路由心跳、连续失败、作业卡住、钱包对账、周一待签清单；只记 `agent/events.db` 的 `watchdog.alert` 与推送 | Jun（Telegram）、路由的重试规则 | 时限失守与路由断线没人提醒；不影响任何数据 |
| `com.nutmeg.ontology.snapshot`（2026-12-02 装载） | 每周一 04:30 | `ops-run ontology.snapshot` → `nutmeg ontology snapshot`：在线备份到 `archive/ontology-snapshots/`，留最近 6 份 | 灾备 | 内核库只有本机一份 |

## 竞彩终审 `jczq.final` 怎么装（未装载，要 Jun 当次同意）

在主工作区、代码已落主分支之后：

1. 先登记 F36（见 `docs/superpowers/evidence/2026-12-30-jczq-final-review-prereg-draft.md`）。
2. 预览，不写任何东西：`scripts/install_launchd.sh jczq.final`。
3. 看一眼今天会做哪几场，不起会话：`uv run nutmeg research jczq-final --day $(date +%F) --data-dir .nutmeg-data --dry-run`。
4. Jun 点头后装载：`scripts/install_launchd.sh --install jczq.final`。**不要用 `--install --all`**，那会把别的没批准的改动一起装上。

要赶上 2027-01-04 开球的场，最晚当天 11:15 前装好。装早了也不影响计数：1 月 4 日以前开球的场会写文件、花额度，但不进 F36。

- **每次做什么**：没有要做的场就不起会话；有就起一个，写当次全部场（最多 14 场）。
- **预计用量**（11-02 至 12-20 的板面推算）：平均每天约 1 个会话、3.6 场，中位 2 场，单次最多 12 场。3 场试跑实付 $1.16（按接口价折，实际走订阅额度），折每周约 $10–15、Fable 那条约 1–2 点；实盘材料更多，头一周按实数重估。
- **额度闸**：起会话前读一次，Fable 那条到 85% 或读不出，当次各场记「额度闸」，不补。
- **出了问题看哪里**：`logs/jczq.final.{out,err}.log`、当日目录 `jczq/daily/<日>/` 下的运行账 `jfinal-runs.jsonl`、每次的材料和回复 `jfinal-runs/<run_id>/`。
- **停用**：`launchctl bootout gui/$(id -u)/com.nutmeg.jczq.final`，再删掉 `~/Library/LaunchAgents/` 里那一份。

## OpenClaw（2026-12-04 起不承担 Nutmeg 定时任务）

2026-10-01 起只保留的三条确定性任务：08:10「Nutmeg-昨日结算」→ `com.nutmeg.decision.settle`，17:15「Nutmeg-临场数据刷新」→ `com.nutmeg.decision.pm`（命令照搬，只换宿主；OpenClaw 上的 900 秒超时由 `scripts/with_timeout.pl` 接手）；12:30「Nutmeg-D1D2补结算」（D1、D2 `decision-settle --dry-run` 预演 + `build-context`）退役，不迁。`ops-status` 的「OpenClaw 定时任务」一栏仍照读 OpenClaw 库，切换后应为空。

更早删除（2026-10-01 停用，2026-10-09 删除；定义备份 `.nutmeg-data/backups/openclaw-cron-disabled-nutmeg-2026-10-09.json`）：收盘 19:00、每日最终决策 18:20、早间复盘对齐 08:20、最终决策受限补跑 18:40、收盘前闸门 18:50（真票路径改为 `betslip preview` → 500 app → `betslip register`）。

## 已退役

| Label | 退役日 | 原因 |
|---|---|---|
| OpenClaw「Nutmeg-D1D2补结算」12:30 | 2026-12-04 | 只做 D1、D2 `decision-settle --dry-run` 预演，不写内核；Jun 停掉，不随另两条迁入 launchd |
| `com.nutmeg.zucai.f2-observe` | 2026-10-02 | 只服务 F2；F2 冻结窗口内到不了 n_min，26131 起观察单为空；F2 与依赖它的 F1c 一并 `rsi deploy --retire`（证据 `docs/superpowers/evidence/2026-10-02-ops-review.md` §4） |
| `com.nutmeg.decision.close` / `decision.settle`（launchd，旧 `run-strict --stage settle`） | 2026-09 | 由 `day.settle` 与 `betslip register` 取代，从未装载；`decision.settle` 这个 label 2026-12-04 由 OpenClaw 迁入的 08:10 内核结算重新启用 |

## 排障

1. `uv run nutmeg ops-status`：launchd / OpenClaw（2026-12-04 起应为空）/ 待办一屏，每条结局带日志时刻（不默认它是今天的）；月度任务按 32 天判久未更新。
2. `.nutmeg-data/logs/<label 去前缀>.out.log` / `.err.log`。
3. `uv run nutmeg decision-web` → `/runs/<日>`：每个定时器当天的计划时刻、实际运行与证据文件。
