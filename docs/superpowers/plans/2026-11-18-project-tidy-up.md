# 整体整理工作计划（2026-11-18）

> 起因：Jun 11-18「最近没什么比赛，完整整理整体项目，结合 Spacesheep 之前整理归纳的内容；审核完整代码实现、项目文档、文件，制定工作计划后开始工作」。
> 输入：系统版图第 3 版（`docs/system-map/2026-11-17/`）的 20 条建议与进展；六路只读审计（decision 包上、下半；内核与周边九个包；接口层与 agent；文档体系；测试、脚本与文件卫生）。每条结论带 grep 或生产数据依据，主会话抽查后才采用。
> 做法：在工作区 `.claude/worktrees/tidy-1118`（分支 `tidy/2026-11-18`）里改，主树是生产不直接动；每波跑 ruff 与全量 pytest，代码波次提交前跑 `/verify`；按主题分提交。**并回 main 等于上线，由 Jun 点头。**
> 按仓库惯例本页只留未完成项；做完的删行，数字写进 `evidence/2026-11-18-project-tidy-up.md`。

## 一、审计结论

- 主干可信：ruff 零报错，全量测试 1,989 个全过，20 份已装作业与仓库定义逐字一致，守卫测试没有失效例外，金额常数、内核表数、闭环步数与文档对得上。
- 账务主链没有发现已经算错钱的地方。四处还没被实票踩中的隐患里三处已修（跨月补登的止损归月、实票结算与回放两套中奖注数算术、登记簿非原子写），剩开奖串里的作废场 `*` 端到端放行。
- 最大的可删块都来自「判断层已等于市场」之后的空转：r3 后的拨动链、12:00 逻辑层解释、每日 DuckDB 投影、内核票务与裁决四块、已退役实验的适配器。合计约 5,000 行代码、1.2 万行测试与黄金文件，多数要 Jun 定。
- 文档的问题是三次变更没有扫到所有副本（10-13 删审计门、10-25 改研究预算、10-26 以后新增作业），以及 specs / plans 没执行「只留未完成」。
- 单机风险：47 个提交只在本机；内核库最近一份快照是 10-19；CI 从没绿过。

## 二、还没做的（已做的见 `evidence/2026-11-18-project-tidy-up.md`）

### 卫生

- [ ] 并回 main 后按新锁文件同步生产 `.venv`（89 个包会被卸掉），挑作业间隙做，做完跑一次全量测试
- [ ] `scripts/jczq_history_backfill.py`、`scripts/renjiu_shape_backtest.py` 与 8 个一次性实验脚本归到 `experiments/archive/`（同步证据文档里的路径）
- [ ] 根目录 38 个测试文件按主题归入 `tests/cli`、`tests/web`、`tests/data`、`tests/ops`（pre-commit 匹配规则同改）
- [ ] 渠道常量的范围外副本改导入 `betslip.ZUCAI_CHANNELS`：`review.py:37`、`structure_space.py:118`、`zucai_draft.py:34,214`、`decision_web.py:499`、`cli/betslip.py:317`、`gym/policies/zucai.py:88`、`gym/policies/real.py:43`、`gym/run.py:163`，再给守卫加规则
- [ ] decision 下半的重复与过期文字：`DEFAULT_CAP` 等手抄常量；`_iso_bj`、`_parse_timestamp`、原子写 JSON 六份；`retro_encoder` 的「处方命中」段（`judgment-v1` 自 26139 后不再产生）；`rubric.py` / `stance.py` 三个零引用常量；`prescreen.LEDGER`；C0 / C14 / C19、`zucai-ledger`、F16 等过期注释
- [ ] 无时区的 `datetime.now()` / `date.today()` 剩余几处：`zucai_prep`、`zucai_gate`、`zucai_insale`、`precheck`、`day_runs.py:646`，以及接口层约 20 处；之后把守卫扩到禁无参 `datetime.now()`
- [ ] 文档新发现的小处：ARCHITECTURE §8 的 F9 读数、§9 全量测试时长；RUNBOOK B5e 表格里的裸竖线；B8 首发窗口「45–75 分」与代码 `(20, 75)`

### 影响面较大的修错（逐条沙盒前后对比）

- [ ] **作废场 `*` 端到端**：现在 `zucai_official.parse_draw` 遇到 `*` 抛错，带作废场的期结不了账（142 期里 5 期有）。放行 `*` 要同时改 `record_official_result`、`retro_encoder`（映射成 `{"void": True}`，`hit()` 同改）、读开奖串的五处（`signals`、`agent/cards`、`packet_stats`、`cli/decision`、`cli/rsi`）。注数算术已统一，这一步只差入口
- [ ] **研究环境故障记成永久拒绝**：10 月以来 47 份拒收里 33 份是登录过期或额度用尽（`research_runner.py:263,286-292`）。同一轮 ≥3 场以相同退出码失败按停摆处理
- [ ] `verdict_page.py:25`：改判账总计漏足彩独有场（10 行有 6 行不进）；`signals.py:150` 足彩独有场 kickoff 恒空
- [ ] `research_runner.py`：研究轮结束时整份写回 `jczq-legs-base.json`，会盖掉其间的入板刷新。`judgment_tier` 挪进 `intake_board`
- [ ] `ontology/ingest/zucai_issue.py:151`：足彩场 `scheduled_at` 只有日期，内核里足彩身份的比赛永远没有赛果（756 场）
- [ ] 读路径不该 `kernel.initialize()`（`account.py:263`、`lab.py:100`、`judgment_projection.py:106`）
- [ ] `decision-settle --dry-run` 照样写内核（名实不符），改名 `--push/--no-push` 并同步 OpenClaw 载荷与 verify 技能
- [ ] 日报 `decision-report-v2` 里的「累计账户净额 ¥-340」来自 7 月冻结的内核票，删财务几行
- [ ] 4 个直接读 `.nutmeg-data/` 的测试改自带夹具，另修 2 个 CI 失败，让 CI 变绿
- [ ] `gym verify` 现报记分牌覆盖期差 +200（gym +30,130 vs 记分牌 +29,930），verify 配方期望差 +0；另有 `20261105-J2/J3` 两张票 `unknown_leg:周四001`。主树同样如此，原因待查
- [ ] `zucai_night.py:115`：夜账票面段读的 `final-tickets.json` 已无写入方，改读登记簿
- [ ] `proposals.inbox()` 每次读都先让到期提案落账：`pending_count`、`ops-snapshot`、导航角标都标着只读，改用 `settle_due=False`
- [ ] `<期>-draft.md` 两个写手（CLI 追加人群地图、定时重建不加）；竞彩组腿校验只在网页层，CLI 登记不过这些校验
- [ ] `cli/rsi.py` 约 1,000 行业务逻辑搬进 decision 层（先解掉 `rsi_wiring` 用 `CliRunner` 反调 CLI、判决页解析 `rsi status` 文本两处）
- [ ] 旧工作台 `/`、`/thread`、`/events`、`/api/workbench` 与 378 行 `app.js`、无站内链接的 `/betslips` 页、`/api/observe/rules|factors|trace`，约 −700 行；四条一次性回填命令；`decision-web-ip-check`

### 门 A 之前

- [ ] 核验定位与状态卡不一致：卡按并集池数可单选场，`research fact-check --issue` 只扫 `zucai/<期>-research-m*.json`。联赛期「核验」永远不 ✓、看门狗每期推 `factcheck_late`（`cli/research.py:423`、`agent/cards.py:75-166`）
- [ ] 对沙盒副本跑 `agent run` / `agent watchdog` 会发真 Telegram（`router.py:52-57`）
- [ ] 路由重启后在跑的作业只能结成 `lost`，依赖 `agent.job.ok` 的规则断链（`jobs.py:181-197`）
- [ ] 路由侧复核拒绝时静默、`request` 写账失败也回成功（`rules.py:220`、`dispatch.py:123`）
- [ ] 截止前每条 `research.done` 各起一个核验作业；运行中改起草员开关规则不现读；分诊进程中途崩了这条话永不重试；「在跑的期」三个定义

### 文档

- [ ] 归档第二批（要同改权威层链接，清单在 11-18 归档回报里）：内核 package 2–5、workshop-ui、daily-operator-surface、rsi-closed-loop-automation、replay-gym、crowd-notebook 与 product-surface 两份计划；`plans/2026-10-26-iteration-design.md` 实为设计原件，改放 `specs/`
- [ ] `.claude/commands/zucai-packet.md` 引用的 §1e / §1f / §1g 在命令文件里没有定义，只活在代码与 RULEBOOK 计数账里
- [ ] 系统版图第 4 版：数字取 `ops-snapshot`，「优化建议」一节换成本计划的进展

## 三、要 Jun 定的事

| # | 事 | 依据 | 我的建议 |
|---|---|---|---|
| J1 | **N0 今天（11-18）被判「提前止损证伪」是协议与登记口径不匹配的误判** | 序贯三看用 `读数 ÷（区间宽 / 3.92）` 算 z，默认读数在区间中间；N0 的读数按登记就是区间下界，于是 z=−1.27 触发止损，用中点算是 +0.69。按登记原文（上界 <0 才证伪）今天不该判 | 记一条修正案撤回这次判决；`_claim_z` 对读数不在区间中点的实验用中点，或登记原件写 `looks=1` |
| J2 | r3 之后拨动链整条空转，是否永久退役 | 竞彩 Read 最后一次偏离市场是 10-20；`factors` 616 条 0 条非空；拨动算术约 230 行只在测试里按 r1/r2 运行 | 退役，删 250–600 行；恢复上限时再从 git 取回 |
| J3 | 12:00 日报的逐场「逻辑层」解释是否停 | 11 月 207 张卡全是「跟市场」，仍生成 59 段解释；提示词还在讲已删的审计码 | 停，plist 去掉 `--with-logic`，删约 230 行 |
| J4 | 每日 DuckDB 投影（`nutmeg/analytics/` 1,760 行）是否退役 | 唯一读者是日报一行「scorecards 9 / factor_estimates 0 / proposals 0」 | 退役，连带去掉 duckdb 依赖 |
| J5 | 内核里 7-22 的 6 张票怎么处理；票务、裁决、预测、记分牌观测四块的写路径是否删 | 10-08 起内核不再记票，四块只剩壳，约 1,100 行代码 | 6 张票留档不结；写路径删 |
| J6 | 已退役实验的 8 个适配器是否留作判决复现 | F5/F11/F13/F14/F15/F16/G1/K1 生产上走不到，约 245 行 | 移到 `experiments/archive/` |
| J7 | 账房「实际 vs 机器初稿」按帽 ¥400 回放，Jun 看到的初稿按帽 ¥800 出，两本账不是同一张票 | 26162、26165 落盘初稿 ¥512 超过回放帽 | 统一到落盘的那张 |
| J8 | 竞彩 V1 口径：P(全中)×模态赔率连乘，注金按每选项一注算 | 两腿各双选 V1=0.41 被否，真实派奖比 0.79 | 改名「模态派奖比」并注明；不改否决线 |
| J9 | 两套停售倒计时推送重复（播报 + 首发巡检） | 26164 实发 4 条；巡检的「30 分」档在剩 18 分才发 | 只留播报 |
| J10 | 三条 OpenClaw 定时（08:10 结算、12:30 补结算、17:15 刷板）不进 `runs.jsonl`，失败时看门狗看不到 | 内核赛果入账只靠这两条结算作业 | 迁到 launchd 加 `ops-run`（装载要 Jun 当次同意） |
| J11 | `day publish` 每天 3 次写静态页到 `site/`，无读者 | decision-web 已是现役面板 | 你不手动打开就退役 |
| J12 | 预筛族级校正「同一因子取最近一次」，留出段含进行中的赛季 | 同一因子每周重跑直到过门只算一次检验 | 以首次揭示为准 |
| J13 | 未跟踪文件 `sw2.pkl`、`sw3.pkl`（11-07 arena 扫参落盘）、`.codex/*.bak-*` | 无代码读写 | 删 |
| J14 | 根目录 `media/`、`memory/`（OpenClaw 9 月前的暂存与日记，已忽略）；`.nutmeg-data/archive/` 320MB 与四个无写入方的目录、零字节的顶层 `ontology.db` | 无引用 | 移出仓库 / 归档；重复的 10-13 快照留一份 |
| J15 | 内核库没有定时备份，最近一份快照 10-19；47 个提交只在本机 | 单机风险 | 推送；加每周 `sqlite3 .backup` 作业 |
| J16 | 6 个已并入的本地分支、4 个 9 月前未并入的分支、4 条 stash | — | 已并入的删；其余你看一眼 |
| J17 | 文档里涉及规则原文的 8 条（宪法 §32/34 的 Adjudication、RUNBOOK:60 的 `--user-override`、页面追问拒答附录、期计数账补 26162–26165 等） | 只能你改 | 我各备一版改法 |
| J18 | 11 张空表与 12 张「有历史行、已无写入路径」的表、恒空列、110 条里只有 18 条现役的权限种子 | 改生产库 schema | 下次基线重排一并做，清单在证据文档 |
| J20 | 开慢路径只查 `verdict==sign and by==jun`，而 CLI `--by` 默认就是 `jun`、网页写死 `by=jun` 且本机请求不过密码门——「只能 Jun 本人签」目前只是约定，代码不强制 | `slow.py:97-103`、`cli/inbox.py:71` | 答复事件记来源，开关只认带登录的网页来源；`--by` 去默认值。慢路径启用前做 |
| J21 | 看门狗推送口径：Jun 登记空仓后仍推「分析包未就位」；研究未齐时研究、核验同因各推一次 | `watchdog.py:47-67` | 已空仓的期不推；同因合并 |
| J22 | `rsi epoch`（生产从未用过）、F5 已退役但 `price-band` 义务照跑、F9 自 r3 起无拨动场但义务照跑 | — | epoch 留作治理工具；两条义务停掉 |
| J19 | `decision-samples-v1.jsonl`（6.4MB 派生物）是否改为不入库；`ruff format` 是否采用（现 283/316 个文件会被重排） | — | 样本表不入库；格式化找作业间隙一次性做或明确不用 |

## 四、与版图第 3 版的对应

- 「砍 7：清掉 11 张空表」→ J18，逐张清单已出。
- 「收缩 3：收窄实验命令面」→ 17 个子命令逐个核过：能直接删的只有 `epoch`（J22）与把 `due` 并入 `status`，约 100 行；真正的空间是把约 1,000 行业务逻辑从 CLI 搬到 decision 层（W3 末条）。
- 「拓展 3：计数账对象化」仍等 `P-090f8ff0`；期计数账已缺 26162–26165 四期。
- 「拓展 6：版图快照自动生成」→ 第 4 版待发（见上「文档」末条），发布要 Jun 点头。
