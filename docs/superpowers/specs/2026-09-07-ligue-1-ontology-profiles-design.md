# 2026-27 法甲联赛与球队本体画像设计

**日期：** 2026-09-07
**状态：** 已确认，待实施
**目标：** 使用 Nutmeg 现有 `League` / `Team` 实体、证据式 `profile_notes` 与
既有采集别名层，完整建立 2026-27 法甲联赛及官方 18 支参赛队画像，使
JCZQ 与足彩正式采集链解析到同一 Team ID，并使 `decision-profile` 能按 Team ID 或板面
查询同一套可审计的球队知识。

## 1. 背景与缺口

当前 `fra-ligue1` 实体存在，但 `season` 为空，只保留一条 2026-05-28 的
`goal_residual_drift` 历史笔记；没有任何 Team 通过 `competition_ids` 挂到法甲。
因此，应用虽然能识别“法甲”联赛名，却无法为具体法甲比赛提供球队画像。

现有两套 provider 别名仍反映旧赛季边界：南特、梅斯仍在历史映射中，勒芒、
特鲁瓦等新赛季成员不完整；巴黎FC、洛里昂等名称也曾在真实采集链中解析失败。
本任务修复实体知识和解析边界，不新增平行档案系统，不把球队事实变成自动判断。

## 2. 采用方案

采用“原生本体策展快照”方案：

- `nutmeg/data/decision_entities_seed.json` 是可 review 的策展真身；
- `League` / `Team.profile_notes` 是运行时画像入口；
- `decision-entities-sync` 将 seed 幂等合并到 live decision store；
- `decision-profile` 按联赛、球队和比赛板面读取画像；
- 研究档案解释完整证据链、统计口径和刷新边界；
- provider 别名文件只负责名称转换，不承担赛季成员真相；
- 可复算的赛果、主客场和首发统计可由一次性命令生成，不建设长期自动采集器。

不创建每队 Markdown 副本，不增加数据库 schema、球队总评分、概率偏移或投注规则。
唯一生产代码改动是纠正 `MatchAligner` 的别名来源，使 API-Football 消费者不再读取
soccerdata/Understat 名称。
`decision-sense` 与 `decision-sense-zucai` 负责解析并写入 Team ID，但当前不会自动加载
`profile_notes`；需要画像的主循环必须显式调用 `decision-profile --run-date`。把画像自动
注入应用或判读上下文属于后续消费者设计，不在本数据包中假装已经完成。

## 3. 实体边界

### 3.1 联赛

更新现有 `fra-ligue1`：

- `name_zh`: `法甲`
- `name_en`: `Ligue 1`
- `country`: `France`
- `season`: `2026-27`
- 实体可解析名称固定为 `法甲`、`Ligue 1` 与 `法国甲级联赛`，不预收未经观测的变体。

参赛边界先以 LFP 官方资料确认，再用 ESPN `fra.1` 2026 season 的 teams 与 standings
接口交叉核验。两者发生冲突时以 LFP 为准并记录纠错。

### 3.2 球队

法甲当前成员真相必须恰好包含以下 18 个 Team：

| team_id | name_zh | name_en |
|---|---|---|
| `fra-auxerre` | 欧塞尔 | Auxerre |
| `fra-monaco` | 摩纳哥 | AS Monaco |
| `fra-angers` | 昂热 | Angers |
| `fra-brest` | 布雷斯特 | Brest |
| `fra-le-havre` | 勒阿弗尔 | Le Havre AC |
| `fra-le-mans` | 勒芒 | Le Mans |
| `fra-lens` | 朗斯 | Lens |
| `fra-lille` | 里尔 | Lille |
| `fra-lorient` | 洛里昂 | Lorient |
| `fra-lyon` | 里昂 | Lyon |
| `fra-marseille` | 马赛 | Marseille |
| `fra-nice` | 尼斯 | Nice |
| `fra-paris-fc` | 巴黎FC | Paris FC |
| `fra-paris-saint-germain` | 巴黎圣日耳曼 | Paris Saint-Germain |
| `fra-rennes` | 雷恩 | Rennes |
| `fra-strasbourg` | 斯特拉斯堡 | Strasbourg |
| `fra-toulouse` | 图卢兹 | Toulouse |
| `fra-troyes` | 特鲁瓦 | Troyes |

每队必须具备稳定 ID、中英文规范名、实际板面别名、
`competition_ids: ["fra-ligue1"]` 和完整画像。南特、梅斯保留历史别名并继续只属于
`fra-ligue2`，不得因为别名文件中存在而被视为本季法甲成员。

## 4. 双层画像模型

所有固定 key 在同一实体内唯一。稳定基线和日期化动态状态分层存放。季节性稳定 key
可在事实纠错时使用相同 key 与更晚的 ISO `at` 覆盖；包含日期的动态 key 是不可变快照，
未来刷新必须创建新日期 key，保留旧快照，不能让新数据继续伪装成 2026-09-07 状态。

### 4.1 League 固定维度

| Key | 内容 |
|---|---|
| `season_format_2026_27` | 18 队赛制、欧战席位、降级及附加赛规则 |
| `result_baseline_2025_26` | 上季完成比赛的主胜、平、客胜分布 |
| `goal_regime_2025_26` | 场均进球及可复算的高低比分结构 |
| `home_away_regime_2025_26` | 联赛级主客差异及适用边界 |
| `schedule_congestion_2026_27` | 国内杯、欧战和密集窗口，只作复核提醒 |
| `promoted_context_2026_27` | 升班球队的升级路径与跨级样本边界 |

旧 `goal_residual_drift` 来自已经退役的 Poisson/R25 体系。实施时先在本次研究档案逐字
保存旧 note、evidence 与 at，再以同 key、更新日期和明确 `superseded` 说明替换运行时
笔记。实体 merge 本身不保存同 key 修订历史，审计痕迹由 git 历史和研究档案承担。

### 4.2 Team 稳定基线

| Key | 内容 |
|---|---|
| `strength_baseline_2026_27` | 上季名次、积分、净胜球或升级路径支持的客观底座 |
| `coach_system_2026_27` | 主帅、任期、主要阵型和有证据的稳定打法 |
| `squad_spine_2026_27` | 门将、中卫、防守中场、组织核和终结点 |
| `attack_profile_2026_27` | 推进、创造、终结与定位球攻击机制 |
| `defence_profile_2026_27` | 压迫、防线高度、转换和定位球防守机制 |
| `home_away_profile_2025_26` | 上季主客场完整样本；升班马明确标注法乙层级 |

### 4.3 Team 动态状态

| Key | 内容 |
|---|---|
| `summer_window_2026` | 已确认的关键引援、离队与仍未落定的结构风险 |
| `availability_2026_09_07` | 截止日的长期伤停、停赛、复出和资格状态 |
| `cohesion_2026_09_07` | 中轴换血、体系变化和磨合阶段 |
| `starting_xi_continuity_2026_09_07` | 前三轮实名首发重叠计数与阵型路径 |
| `watchlist_2026_09_07` | 会推翻当前画像的复出、换帅、首发或赛程触发器 |

首发连续性只记录确定性重叠和阵型，不从这些数字自动生成实力、方向或概率判断。

## 5. 统计与证据合同

### 5.1 来源优先级

1. LFP、俱乐部、法国足协、欧足联等官方公告；
2. 官方赛果、积分榜、比赛报告及可复算的完整样本；
3. ESPN 等稳定结构化比赛接口；
4. Reuters、BBC、可信专业媒体等补充来源，不覆盖官方事实。

### 5.2 落库规则

- 每条 `profile_note` 必须有非空 `key`、`note`、`evidence` 和 ISO 日期 `at`；
- `evidence` 必须包含可定位 URL、数据集、赛季或比赛样本，不能写“综合判断”；
- 事实与分析性描述明确分开，传闻不得写成已发生；
- 主帅、转会、伤停和参赛资格优先使用官方链接；非官方动态至少交叉验证；
- 没有完整伤停清单时记录“资料未完整取得，比赛窗口须重采”，不得写“全员健康”；
- 单场临时首发、临场轮换和市场信息留给当前 Match/Read，不写成永久 Team 事实；
- 普通 form、连胜连败与榜位可以描述，不能单独授权 belief 背离市场 prior。

### 5.3 2025-26 样本边界

接口可能返回 306 个 event，但图卢兹对南特为 `STATUS_ABANDONED`。统计只纳入
`completed` 比赛；实施时必须从原始结果重新计算并断言样本量。当前预审结果为
305 场、141 主胜、74 平、90 客胜、863 球，最终入库值以实施阶段的新鲜复算证据为准。
图卢兹和南特的队级样本必须注明只有 33 场。勒芒和特鲁瓦的上季基线来自法乙，
不得与其余球队的法甲样本作无说明的直接比较。

## 6. 别名与赛季成员合同

### 6.1 实体别名

本次 Team 实体至少覆盖下表完整集合；实现前从真实板面发现的新变体只有具备来源时才可
追加，不收录未经观测的昵称：

| team_id | 必需 aliases |
|---|---|
| `fra-auxerre` | `欧塞尔`, `Auxerre`, `AJ Auxerre` |
| `fra-monaco` | `摩纳哥`, `Monaco`, `AS Monaco` |
| `fra-angers` | `昂热`, `Angers`, `Angers SCO` |
| `fra-brest` | `布雷斯特`, `布雷斯特29`, `Brest`, `Stade Brestois 29` |
| `fra-le-havre` | `勒阿弗尔`, `阿弗尔`, `Le Havre`, `Le Havre AC` |
| `fra-le-mans` | `勒芒`, `Le Mans`, `Le Mans FC` |
| `fra-lens` | `朗斯`, `Lens`, `RC Lens` |
| `fra-lille` | `里尔`, `Lille`, `LOSC Lille` |
| `fra-lorient` | `洛里昂`, `Lorient`, `FC Lorient` |
| `fra-lyon` | `里昂`, `Lyon`, `Olympique Lyonnais` |
| `fra-marseille` | `马赛`, `Marseille`, `Olympique de Marseille` |
| `fra-nice` | `尼斯`, `Nice`, `OGC Nice` |
| `fra-paris-fc` | `巴黎FC`, `巴黎 FC`, `Paris FC` |
| `fra-paris-saint-germain` | `巴黎圣日耳曼`, `巴黎圣曼`, `日尔曼`, `巴黎`, `PSG`, `Paris Saint-Germain`, `Paris Saint Germain` |
| `fra-rennes` | `雷恩`, `Rennes`, `Stade Rennais` |
| `fra-strasbourg` | `斯特拉斯堡`, `斯特拉斯`, `斯特堡`, `Strasbourg`, `RC Strasbourg Alsace` |
| `fra-toulouse` | `图卢兹`, `Toulouse`, `Toulouse FC` |
| `fra-troyes` | `特鲁瓦`, `Troyes`, `ESTAC Troyes` |

### 6.2 Provider 别名

- `jczq_club_team_aliases.json` 服务 API-Football，英文值必须与该 provider 的
  `fixture.team.name` 精确一致；API-Football 当前把特鲁瓦命名为 `Estac Troyes`；
- `MatchAligner` 默认改读上述 flat API-Football 表，并使用真实命名的存档 fixture 测试双边
  对齐，不能用 seed alias 或模型侧名称替代；
- `jczq_team_aliases.json["法甲"]` 只保留 soccerdata/Understat 模型侧名称，由 `fcom500`
  model identity 消费；当前模型侧特鲁瓦命名为 `Troyes`；
- 两表都必须锁定巴黎FC、洛里昂、勒芒、特鲁瓦的真实 provider 值及来源；
- `jczq_team_aliases.json["法甲"]` 允许保留历史别名；
- 参赛成员只由 Team `competition_ids` 判定，禁止以别名值数量推断联赛规模；
- 归一化后不得发生跨 Team 冲突；`巴黎`只指向巴黎圣日耳曼，`巴黎FC`独立；

现有把法甲别名表硬断言为 18 个英文值的测试必须改为验证“当前官方 18 队为显式
集合或子集”。别名表是历史兼容层，不是 roster 数据库。

## 7. 数据流与运行时落地

1. 用 LFP 确认 18 队边界，并由 ESPN teams/standings 交叉核验；
2. 重新计算联赛与队级赛果、主客场和前三轮首发连续性；
3. 按统一 key 收集官方身份、主帅、阵容、转会、伤停和体系证据；
4. 新建 `active` 法甲研究档案，记录来源、比较矩阵、缺口和刷新触发器；
5. 在 `docs/research/INDEX.md` 登记新档案；
6. 将结构化摘要写入 seed，补齐实体及 provider 别名；
7. 在临时 store 验证同步、重复同步和 CLI 可读性；
8. 在临时输出目录固定重放以下真实样本并断言 Team ID：JCZQ `2026-09-06` 的特鲁瓦、
   巴黎FC，JCZQ `2026-08-22` 的洛里昂，以及足彩 `26114` 的勒芒；
9. 复制生产 `decision/leagues.jsonl` 与 `teams.jsonl` 到临时沙箱，在沙箱运行新 seed 同步，
   以结构化 diff 证明变更 ID 集严格等于 `fra-ligue1` 与新增 18 队；
10. 生产文件校验值与沙箱起点一致后，将原文件备份到
    `.nutmeg-data/archive/decision-entities-pre-ligue1-20260907/`；
11. 从 feature worktree 使用绝对 `--output-dir` 指向主项目 `.nutmeg-data/jczq`，核对解析后的
    真实路径，再运行 `decision-entities-sync`；
12. 对生产文件重复结构化 diff；若出现非法甲实体变化则验收失败并停止后续写入；
13. 再同步一次并确认 `added=0, updated=0`，然后抽查 League、Team 与板面画像。

feature worktree 的相对 `.nutmeg-data` 不是生产数据目录，禁止依赖当前目录默认值执行
生产同步。既有 Match 的空 `home_team_id` / `away_team_id` 不直接编辑运行时文件，只能通过
受支持的采集或重放入口更新。本任务没有 schema 变更，不触发数据库迁移。

## 8. 失败处理与刷新策略

- 官方来源与次级来源冲突时停止该字段写入，按研究索引权威顺序裁定并记录差异；
- 某个动态字段资料不足时保留明确缺口和复核触发器，不用推测填满；
- JSON 无效、必需 key 缺失、证据为空、别名冲突或 roster 不一致均使测试失败；
- 沙箱或生产同步触及允许集合之外的实体时视为范围失败，不继续写入；
- live 同步第二次仍产生变化时视为非幂等失败，不继续验收；
- 转会或换帅官宣创建新的日期化动态快照；稳定季节事实纠错才更新同 key；
- 正式首发、实名伤停和市场状态仍须在每个具体比赛窗口重新采集；
- 第 5 轮后复核首发连续性和体系，第 10 轮后再评估是否更新攻防结构基线。

## 9. TDD 与验收标准

实施必须先添加失败测试，再按小批次补数据并保持全绿。最终至少满足：

- `fra-ligue1.season == "2026-27"`；
- 当前 `competition_ids` 挂载集合恰好等于官方 18 队；
- League 6 个必需 key 均存在且唯一；
- 18 队各自 11 个必需 key 均存在且唯一；
- 法甲 League 与 18 队全部笔记的 `evidence` / `at` 非空且日期有效，同时保留已有全局
  非空证据回归测试；
- `goal_residual_drift` tombstone 明确标注退役、日期与研究档案证据；
- Team ID、规范名与归一化别名无冲突；
- 南特、梅斯不属于法甲，历史别名仍可正常转换；
- seed JSON、研究索引链接和实体加载测试通过；
- 临时 store 首次同步完整，第二次完全 unchanged；
- `decision-profile --league fra-ligue1` 和代表性 `--team` 查询返回完整画像；
- flat API-Football alias fixture 与 `MatchAligner` 测试、nested `fcom500` model identity
  测试分别通过，并证明 `Estac Troyes` / `Troyes` 不再互相污染；
- 固定真实快照可解析 `2026-09-06` 巴黎FC/特鲁瓦、`2026-08-22` 洛里昂及足彩
  `26114` 勒芒；
- live store 同步后可读取相同实体边界和画像；
- 首次生产同步的变更 ID 集只包含 `fra-ligue1` 与新增 18 队，备份可定位；
- `git diff --check` 与相关 pytest 全部通过。

测试断言必需 key 是唯一子集，不要求 profile note 总数严格等于模板数量，以允许保留
有审计价值的历史笔记。

## 10. 工作区与提交边界

实现使用独立 `feat/ligue1-ontology-profiles` worktree，避免污染当前
`feat/operator-results-settlement` 的大量未提交工作。不得修改、暂存或提交：

- `docs/nutmeg-scheduler-operations.md`
- `scripts/openclaw/nutmeg_scheduler_ops.py`
- `tests/test_nutmeg_scheduler_ops.py`
- 现有 Operator Workbench 未提交文件

设计、计划、测试、研究档案和本体数据按可审查的 TDD 小步提交。未经用户指示不 push、
不合并到其他分支。

## 11. 非目标

- 不预测具体法甲比赛，不生成或修改投注票；
- 不实现球队总评分、自动概率偏移、自动方向或自动投注建议；
- 不把赔率、EV 或价格倒推出球队事实；
- 不建设新的常驻抓取服务、定时任务或无人值守资料生成器；
- 不借别名职责修复重构整个采集层，只校正 `MatchAligner` 的错误数据源；
- 不在本数据包内把 `profile_notes` 自动注入采集链、应用或判读上下文；
- 不扩展到法乙全面重建，也不删除历史实体或别名；
- 不直接改写历史 Match、运行时 JSONL、`scoreboard.json` 或任何资金数据；
- 不修改 CONSTITUTION、裁决规则、出票权限或 launchd 状态。
