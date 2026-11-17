# 2026 年 10 月窗口 · 国家队 League + Team 本体备料档案

更新时间：2026-10-06（Asia/Shanghai）

## 1. 为什么建

2026-10-05/06 两天的深研全部以「前提纠正：画像为空」开头。体彩板面的「欧国联」「国际赛」两个赛事从未解析成实体，store 里也没有任何国家队（`decision-profile --run-date 2026-10-06` 显示 `unresolved_leagues: [国际赛, 欧国联]`、`teams: []`）。结果是每场都从零取证主帅、级别和伤停，前提卡（B3a）也给不出任何东西。

## 2. 完成状态

| 对象 | 本体 ID | 成员 | 画像 |
|---|---|---:|---|
| 欧国联 | `uefa-nations-league` | 42 队 | 1 条 `entity_scope` |
| 国际赛 / 友谊赛 | `intl-friendlies` | 15 队（与欧国联有重叠） | 1 条 `entity_scope` |
| 国家队 Team | `team_id` ＝ `slugify(API-Football 英文名)`，与 `jczq_national_team_aliases.json` 的解析结果一致 | 57 | 322 条（6 个固定 key） |

覆盖实测：2026-09-20 至 10-06 竞彩板面上的国家队比赛共 88 场，赛事解析 88/88；两边球队都解析到带画像的实体，176/176。别名同时收了足彩的三字简称（如「塞浦路」「罗马尼」「斯洛文」）。

已执行的闭环：①从 `sporttery_markets.json`（`leagueAbbName`、球队简称）和 26131–26135 期 `issue.json` 列出队名；②每队取最近 4 份深研里自己那一侧的原文；③提炼成带证据、带日期的笔记，只用研究原文，不用模型记忆；④校验 key 词典、证据路径、日期和用语，0 问题后写入 `nutmeg/data/decision_entities_seed.json`；⑤`decision-entities-sync`：新增 59、更新 0、未变 219。

## 3. 笔记维度（固定 key）

| key | 内容 | 时效 |
|---|---|---|
| `coach_2026_10` | 主帅（中文名与原文拼写）、上任背景 | 到换帅为止；匈牙利、奥地利、爱尔兰、马尔代夫研究未写，暂缺 |
| `competition_2026_27` | 欧国联级别、组别、同组对手，以及截至某日的战绩与积分；友谊赛队写本窗口赛事背景 | 每轮之后过期 |
| `form_2026_10_window` | 本窗口（9 月下旬至 10 月上旬）各场比分与关键事实 | **time-bounded** |
| `squad_core_2026_10` | 研究点名的核心球员与骨架 | 到下一个窗口名单为止 |
| `availability_2026_10_window` | 本窗口点名的伤停、停赛、退出，并注明官方确认还是单一来源 | **time-bounded**，过窗失效 |
| `style_2026_10` | 研究员描述的阵型与打法（前缀「研究员描述：」） | 换帅即失效 |

每条 `evidence` 都写明研究文件路径和原文引用的外部来源；多份研究说法冲突时取最新一份，并在笔记里写明冲突。

## 4. 边界

- 这是赛前知识底座，不是判断。笔记只陈述事实，不含投注用语；判断仍走 rubric 与 Read，没有命名事件就跟市场。
- 具体比赛的伤停、首发和市场 Snapshot 仍须在当场窗口重新采集。`*_window` 笔记过了 2026-10 窗口只能当历史证据用。
- 塔吉克、马尔代夫原本不在 `jczq_national_team_aliases.json`。2026-10-06 已用 API-Football `/teams?search=` 核对官方拼写（`Tajikistan`、`Maldives`，均 national=true），补进别名表，国际赔率对齐从此也能对上这两队。

## 5. 刷新触发器

下一个国际比赛日窗口（2026-11）开窗前：重抓主帅、名单与伤停，更新各队 `*_2026_11` 笔记，并把本档案标为 `superseded`。欧国联每轮之后，`competition_2026_27` 的积分随新研究一起更新：走 `decision-profile --add-note`，再 `decision-entities-sync --write-seed`。

## 6. 2026-11 窗口补记（2026-11-17）

11 月窗口没有做整窗重抓。这个窗口的更新来自三期足彩逐场研究对前提卡的纠正（26163 36 条、26164 32 条、26165 33 条，每条带来源与原句），经 `zucai-premise-corrections --apply` 写进 store，再 `decision-entities-sync --write-seed` 回灌种子：

- 新键带日期：`standing_2026_11_*`、`nations_league_2026_11_14`、`coach_2026_11`、`availability_2026_11_window`、`absences_2026_11_*` 等，共覆盖约 50 支国家队。
- `competition_2026_27` 里「截至 10 月第 4 轮前」的积分，凡被研究纠正过的已改成第 5 轮后的数；没出现在这三期板面上的队仍是 10 月的数。
- 欧国联小组赛 11 月已踢完末轮。`*_2026_11_window` 笔记过窗只能当历史证据用；下一次国家队出现在板面（2027-03 窗口）前要整窗重抓，届时本档案标 `superseded`。
