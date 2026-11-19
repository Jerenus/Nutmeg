# 整体整理（2026-11-18）

> 起因：Jun 11-18「最近没什么比赛，完整整理整体项目，结合 Spacesheep 之前整理归纳的内容；审核完整代码实现、项目文档、文件，制定工作计划后开始工作」。
> 未完成项与要 Jun 定的事在 `plans/2026-11-18-project-tidy-up.md`；本页只记已做的与数字。
> 分支 `tidy/2026-11-18`（工作区 `.claude/worktrees/tidy-1118`）。并回 main 等于上线，由 Jun 点头。

## 1. 方法

- 输入：系统版图第 3 版（`docs/system-map/2026-11-17/`）的 20 条建议与进展、`nutmeg ops-snapshot`、11-17 的待签一页清。
- 六路只读审计分区：decision 包上半（a–o 与 arena）、下半（p–z）、内核与周边九个包、接口层与 agent、文档体系、测试 / 脚本 / 实验目录 / 运维定义 / 文件卫生。「死」的判定从现役入口出发（launchd plist、`rsi_loop` 步骤表、SOP、技能），每条结论带 grep 或生产数据依据，主会话抽查后才采用。
- 四路并行实施按文件归属划分（内核与周边、decision 上半、权威文档、`docs/superpowers/`），主会话做 decision 下半、接口层、agent 与跨包的修错；全部在工作区里改，主树没有动。
- 行为改变一律先写失败的测试。

## 2. 结果

| 指标 | 之前（181fc740） | 之后 |
|---|---|---|
| `nutmeg/` | 53,854 行 / 316 文件 | 53,498 行 / 315 文件 |
| 测试函数 | 1,989 | 2,009 |
| `uv.lock` 里的包 | 138 | 49 |
| `docs/superpowers/` specs / plans / evidence | 60 / 16 / 66 | 33 / 11 / 51（48 项进 `archive/2026-11/`） |
| `.env.example` 的键 | 23（16 个代码已不读） | 10（与 `settings.py` 一致） |
| 根目录 | 另有 `reports/`、`research_notes/`（带空格与中文名） | 并入 `docs/superpowers/notes/2026-11-16-frontier-survey/` |

代码行数基本没降：这一轮删的约 1,000 行被新增的校验、测试先行的修错抵掉。大块可删的（约 5,000 行代码、1.2 万行测试与黄金文件）都要 Jun 定，列在计划 J2–J6。

## 3. 修掉的错（每条都有测试）

| # | 位置 | 现象 | 改法 |
|---|---|---|---|
| 1 | `precheck.month_brake` | 补登票 `placed_at` 带时刻时 `date.fromisoformat` 抛错被吞，止损静默判在今天所在的月份。登记簿 141 张里 12 张是这种格式 | 取前 10 位再解析 |
| 2 | `betslip.settle_slip`、`gym/payout` | 实票结算与回放各算一份足彩中奖注数。作废场上的双选、任九选超 9 场两种情形结果不同（实票侧少算） | 收成 `betslip.winning_notes` 一处，两边共用；守卫加规则 |
| 3 | `betslip` 登记簿写入 | 整文件 `write_text` 重写，不原子 | 同目录临时文件 + `os.replace` |
| 4 | `rsi_loop.update_inbox` | 判决的「要人动的出口」只在判决当天产生一次，次日即被记 `closed_at`、从待签里消失。尚未触发；CR2（29/30）成立时出口是 `rule:CR2` | `exit:` 项每天照列，提案账上有人答复才关 |
| 5 | `rsi verdict` | 每日闭环对每个实验都调一次，「未到期」「已结账」被内核记成 FAILED 动作。生产库已有 567 条 | 判定部分抽成只读的 `decide_verdict`，CLI 先在只读事务里问一遍 |
| 6 | `decision_web` | `GET /verdict/<任意串>` 会建目录写文件；`/action/day-note`、`/action/note`、`/thread`、`/action/candidate` 的 `date` 不校验，`../../x` 可写到数据根之外 | 四处加日期校验；`/verdict` 当天没有板面目录就 404 |
| 7 | `product/repository.py` | 五处拿 `+08:00` 与 UTC 的时间字符串直接比大小，会把截止时刻之后 8 小时内才入库的修订与判断提前放出来 | SQL 用 `julianday`，其余解析成时刻再比 |
| 8 | `agent/watchdog` | 周一 `--dry-run` 仍让到期提案按默认动作落账；一条 `events.append` 抛错中断整轮 | `proposals.inbox(settle_due=False)`；记账包 try，错误进输出并让命令退 1 |
| 9 | `agent/budget` | `agent slow resume` 打印「已解除」但闸门仍读当天恢复之前的失败段 | 记 `resumed_at`，`health()` 忽略此前的坏信号 |
| 10 | `agent/router` | `pending-pushes.json` 一行缺键或时刻坏了，整个补推每轮抛错 | 坏行丢弃并记错 |
| 11 | `packet_doc` | 旁车场号写成整数时页面查不到、写成非数字时抛 ValueError；替代票或主形不是对象时 `check_delivery` 抛 AttributeError（状态卡在调它） | 场号统一成字符串并校验，其余进 `errors` |
| 12 | `arena/legs` | 体彩价为 0 或缺时 `devig(sp)["home"]` 抛 KeyError，整日冻结失败 | 这样的场不出腿，冻结返回与 `days.jsonl` 里带 `unpriced` |
| 13 | 北京时间 | `day_runs`、`day_ops`、`ops_run`、`bankroll`、`crowd_source`、`judgment_projection`、`account` 用系统本地时区切日、归月 | 改用 `bj_time.BJ`；测试把 `TZ` 换成纽约后先红后绿 |
| 14 | `pool_ev.carried_in` | 用期号减一找上期，每年第一期读不到滚入 | 尾号 001 取缓存里上一年最大的期号 |
| 15 | `verdict_page` | 「判断力账本」写死筛 F9 / F10 / F11 / R1（F11 已证伪，主指标 F14b 不在） | 改成 F14b、F10、F9 |
| 16 | 零碎 | 静态资源版本号手列 24 个文件，漏 `app.css`、`day.css`；追问路由用竞彩路由顺手设的 `app.state.now`；`_safe_next` 不挡反斜杠；`team_load` 守卫顺序反了；okooo 的 httpx 连接不关 | 逐处改 |

沙盒前后对比（生产数据副本，见第 6 节）没有读数变化：这些错要么还没被实票踩中，要么只影响错误路径。

## 4. 删掉与收拢的

- **依赖**：显式加 `numpy`（`prescreen.py` 与 18 个实验脚本直接导入，此前只靠 pandas 传递带入）；删全仓零导入的 langsmith、soccerdata、reportlab、matplotlib、pandas、`ai` extra（langgraph）、dev 组的 playwright。
- **内核**：记分牌的影子复核、权威批准与导出链（生产不可达，−301 行含测试）；`uow.capital`；`MarketRepository.quote`；`ActionBatchItem` 与三个 `prepare*` 合回；`settings` 里与 `OntologyPaths` 重复的三个属性；别名加载两份收成一份；`gym/board` 的面映射改导入；`fcom500.py` 尾部 15 个孤儿常量；两份无加载代码的旧别名 json。
- **decision**：`zucai_official` 的任九历史奖金一簇；`day_decisions` 的 `DEFAULT_EMPTY`、`OBSOLETE_KINDS`、`auto_default`；`market_data` / `fetch` 的死常量；`legs_audit.V2`；`day_results.py` 并入 `match_results.py`；面与码映射六份改导入 `faces.py`；足彩渠道常量收到 `betslip.py`；zgzcw 快照取数四处归一到 `crowd_source`（132 期真实快照前后 0 差异）；HH:MM 收到 `bj_time.hm`（4,576 个落盘值 0 差异）。
- **接口层**：`cli/zucai.py` 8 个 `_CAND_*` 遗留选项、`_REGISTER_WINNER`、`--job` 帮助里的 `dream`。
- **配置与杂项**：`config/` 下 4 份无读者 yaml；`.env.example` 重写；`.gitignore` 两条指向不存在目录的条目；`.pre-commit-config.yaml` 首行「repo 无 remote」。
- **守卫**：`tests/test_single_source.py` 加 `winning_notes`、`league_group` 两条规则。

核实后没做的两条：`broadcast_decisions` 改成只返回现算截止（今天页也在用它，会丢 23 条读回的行）；日志尾行两份合并（两份截法不同，合并会改落盘内容）。

## 5. 文档

- **事实更正**（17 个文件）：RUNBOOK 里已删的 `decision-audit-legs`、不存在的 `betslip preview --with`、`decision.lanip` 作业；研究预算六处「≤40 场/日」按代码现值改 10000；ARCHITECTURE §1 模块表补六个包、§2.1 定时表补 5 个作业、§5.2 实验清单重拍成 11-18 快照、§7.1 补现役运行文件、§10 文档地图补 8 个入口、页眉与版本记录行序；数据流文档补 4 个作业；README 整体刷新；`docs/ontology-kernel-operations.md` 由 Package 1 叙事重写成现役运维契约；`docs/nutmeg-scheduler-operations.md` 只留仍现役的两段；`docs/research/INDEX.md` 三条 8 月窗口转 `historical`；CLAUDE.md 与 AGENTS.md 的 `agent timeline`「只读」说法、RUNBOOK 指针行、rubric 版本；Codex 侧分析员定义补一条。涉及规则原文的句子没动。
- **归档**：`docs/superpowers/archive/2026-11/` 与 `archive/INDEX.md`。specs 27 份（废止 22、已取代 5）、plans 6 份、evidence 15 项。被登记原件 `source_doc` 钉住的 11 个路径与两份种子 json 留在原地。
- **计划只留未完成**：`2026-11-17-open-decisions-and-worklist.md`（并改对 `inbox answer` 的参数）、`2026-11-16-frontier-survey-retrofit.md`；s4、s5 加头注说明哪些 Task 已合入。

## 6. 验证

- **基线**（主树 181fc740）：全量 pytest 全过，约 2 分 12 秒。
- **工作区**：按新锁文件 `uv sync --extra dev` 另装环境（49 个包，没有 pandas、matplotlib 等），`ruff check .` 通过，`compileall` 通过；全量 pytest 只有 4 个失败，全是已知的直接读 `.nutmeg-data/` 的用例；按 verify 配方把生产数据的沙盒副本挂上后这 4 个通过。
- **沙盒端到端**（441MB 副本，`NUTMEG_DATA_DIR` 与 `--data-dir` 都指沙盒，日子取 2026-11-18）：
  - `research refresh`：竞彩 Read 4 条，投影 4 条、文件 4 条、分歧 0。
  - `research verdict`：判决页生成；「判断力账本」列出 F9、F10、F14b 三行。
  - `day run --job brief`：`brief 4 场 · 待人 1 · 缺席输入 0 (exit=0)`。
  - `betslip preview`：出审票结论与刹车行（本月净 +5,379 / 止损线 −8,000）。
  - `decision-settle`：reconcile、calibrate succeeded、报告落盘。
  - `rsi loop --dry-run`：九步命令照列。
  - `rsi verdict --exp F19`、`--exp F14b`：照旧回「已结账」「未到期」，沙盒库里 `rsi_record_verdict` 的 failed 行数前后都是 567（此前每调一次加一行）。
- **改前改后对比**（主树代码与分支代码跑同一份沙盒）：`gym verify`、`rsi status`、`account month` 三份输出逐字相同。
- **顺带看到的既有读数**：`gym verify` 报「记分牌覆盖期合计 gym +30,130 vs 记分牌 +29,930，差 +200」，主树代码同样如此，verify 配方写的期望是差 +0。原因没查，记进计划。

## 7. 审计里值得留档的读数

- 内核 11 张空表：7 张没有任何仓储读写（`evidence_bundles`、`factor_families`、`historical_replay_runs`、`observations`、`source_runs`、`venues`、`zucai_fixed_prize_policy_revisions`），只能等基线重排；`flag_instances`、`factor_definitions` 只被每日投影读；两张结算表的写方法随内核票务一起定。另有 12 张「有历史行、已无写入路径」的表。权限种子 145 条里现役 18 种动作。
- 内核写路径只剩五条在活：板面入库、判读、赛果、RSI、制品。票务（6 张 07-22 的票）、裁决（最后写入 09-19）、预测（09-26）、记分牌观测（10-12）四块只剩壳。
- `rsi` 17 个子命令：能直接删的只有 `epoch`（生产从未用过）与把 `due` 并入 `status`；`cli/rsi.py` 1,633 行里约 1,000 行是业务逻辑，真正的空间是搬到 decision 层。
- r3 之后：竞彩 Read 最后一次偏离市场是 10-20，足彩是 26146；`factors` 字段 616 条里 0 条非空；11 月 207 张日报卡阶梯全是「跟市场」，仍生成 59 段逻辑层解释。
- 研究拒收：10 月以来 47 份里 33 份是环境故障（10-06 登录过期 12 份、11-07/08 额度用尽 21 份）被记成永久拒绝。
- CI：GitHub 上历史只有 2 次运行，都失败（4 个用例直接读 `.nutmeg-data/`）。本地领先 origin 47 个提交。内核库最近一份快照是 10-19。
- 审计对「作废场 `*`」的更正：`zucai_official.parse_draw` 遇到 `*` 会抛错，所以带作废场的期现在是结不了账（响亮失败），不是被结错。端到端放行 `*` 留在计划 W3。

## 8. 第二轮（2026-11-19）：为比赛日做准备

Jun 11-19：「继续推进你觉得值得做的优化工作，为后面的比赛日做准备。」仍在分支 `tidy/2026-11-18` 上做，三路实施并行（文件互不重叠），主会话逐份审过差异后合并。

### 8.1 修掉的错（每条都有测试）

| # | 问题 | 依据 | 改法 |
|---|---|---|---|
| 1 | 带作废场 `*` 的足彩期整期结不了账 | `parse_draw` 遇 `*` 抛错；官方历史 142 期里 5 期有 | `parse_draw` 放行；开奖串层只有 `zucai_official.VOID` 一种写法，进结算只走 `settle_results`（换成 `{"void": True}`，守卫加规则）；处方账、白防线月账、判决页 Brier 里作废场不进分母，「票中不中」里任选算中 |
| 2 | 联赛期「核验」永远不 ✓ | 26150–26162 十三期里十期的可单选场研究落在 `jczq/daily/<日>/`，`research fact-check --issue` 只扫本期文件；26162 四场全核不到 | 定位只留 `fact_check.issue_research` / `issue_candidates` 一处，状态卡与 `fact-check` / `fact-flags --issue` 共用；并集池研究按期核验时事件同时记到期次线程 |
| 3 | 研究轮收尾把开跑时读进来的整板写回，盖掉其间的刷板与入板 | `run_day` 一轮几十分钟，刷板与入板不拿研究锁 | 收尾重读现文件，只给本轮落盘且 `match_id` 没变的编号补 `judgment_tier`，原子写 |
| 4 | 夜账票面段 26134 之后每期都是空的 | `<期>-final-tickets.json` 最新一份是 26133（09-26），仓内无写入方 | 改读登记簿（`betslip.load_slips`），试玩票标注 |
| 5 | 回放结不了两张实票，`gym verify` 差 +200，月账「实际出票」竞彩少算 ¥200 | 2026-11-05 周四001 18:00 开球：11-04 的快照还没挂出，11-05 最后一次刷新（21:57）时已停售，两份快照都没有这场 | 回放板从入板文件补一条只供结算的记录（无价，策略看不到） |
| 6 | 改判账总计漏足彩独有场 | 截止日当天竞彩目录没有改判账本时日子没被数到（26136 两行、26164 一行） | 日子集合并上足彩改判账里出现过的期的截止日；生产数据复算：已结 34 → 37 行，累计得失 −18.84 → −16.70 |
| 7 | 足彩独有场在判决页永远算「未开球」 | `signals` 里 `kickoff` 恒为空 | 取期次文件的 `kickoff_bj` |
| 8 | 对沙盒副本跑路由、看门狗会发真 Telegram | 推送只把通知账指到 `--data-dir`，口令照旧从设置取 | `agent/outbound.py`：数据根不是生产根就不发、不碰通知账 |
| 9 | 路由重启后在跑的作业只能记 `lost` | 孤儿作业的退出码无处取 | 按 `runs.jsonl` 里这条作业各段的行找回 `ok` / `failed`（事件带 `recovered`），段不全才记 `lost` |
| 10 | 派发请求被路由复核拒绝时静默；请求写账失败也回成功 | `rules.dispatch_requested` 吞掉原因；`dispatch.request` 走旁路写账 | 拒绝原因进心跳并记 `agent.dispatch.rejected`；写不进账抛错，CLI 退 1 |
| 11 | 标着只读的导航角标、`ops-snapshot` 每次都让到期提案落账 | `proposals.inbox()` 读时落账 | 两处改真只读（`proposals.lapsed` 为唯一判据，状态卡改导入）；今天页、`/inbox`、`inbox list` 保留落账 |
| 12 | CI 六个失败 | 四个用例读生产数据目录；`day_runs` 用机器时区比到期时刻；一处断言被上色转义切开 | 四个用例改自带夹具（`tests/fixtures/rsi_population/`、`tests/fixtures/zucai/`，生产文件的裁剪副本）；`day_runs` 改按北京时间；断言先去转义。工作区里跑全量不再需要挂沙盒 |

### 8.2 对上一轮审计的更正

- 「研究环境故障记成永久拒绝」已在 11-17 修过（`claude_models.is_outage` 把登录过期与额度用尽都按停摆处理）。审计数到的 33 份拒收文件全部在 11-08 之前；10-06 的 12 份已被读路径自愈成非永久。剩下的只是认不出原文的新故障。
- 「改判账 10 行有 6 行不进」实测是 7 行不进：3 行是日子没被数到（已修），4 行是配对场只用竞彩侧账本（口径问题，留在计划）。
- 路由重启丢结局的实际影响比审计说的小：`agent.job.ok` 的消费者只有起草员一条规则（默认关），它另有两个触发。

### 8.3 验证

- `uv run ruff check .` 通过；全量 pytest 2,102 个通过、1 个跳过（工作区里不挂任何生产数据）；`TZ=UTC GITHUB_ACTIONS=true` 下同样全过。
- 沙盒（生产数据 11-19 的隔离副本）：`research refresh`（竞彩 Read 4 条）、判决页、当日 brief（4 场、缺席输入 0）、`decision-settle`（结算 2 场）、`rsi loop --dry-run` 正常。
- `gym verify`：`jczq-20261105` gym −290 vs 记分牌 −290；记分牌覆盖期合计 +29,930 vs +29,930，**差 +0**，两条 `unknown_leg` 告警消失。
- 主树代码与分支代码跑同一份沙盒：`rsi status`、`agent brief`、`agent card zucai:26162` 逐字相同；`account month --month 2026-11` 只差「实际出票」竞彩一行（投入 938 → 1,138，净 −806 → −1,006，与登记簿的 10 张 ¥1,138 对上）；`research fact-flags --issue 26162` 从「已核 0 份」变成「已核 0 份；未核 14 份」（定位到了并集池研究）。
- `outbound.is_production(<沙盒>)` 为假。路由与看门狗没有在沙盒上真跑（不冒发推送的险），只有单测。
- 带作废场的端到端只有测试（5 期真实开奖串、任九 26072 与胜负彩 26092 手算核对），生产上这 5 期没有实票。

