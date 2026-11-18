# Ontology Kernel 运维契约

> 现役内核的运维说明（2026-11-18 重写）。表族与数据对象见 `docs/ARCHITECTURE.md` §7.2；
> 设计原件 `docs/superpowers/specs/2026-07-20-ontology-kernel-v2-design.md`。
> 原来按 Package 1–5 施工顺序写的版本在 git 历史里；其中多数部件（会话、证据包、票据写入、
> 可靠性与发布审批等）已在 2026-10-08 第二轮瘦身与 2026-10-13 基线重排时删除。

## 1. 库在哪

内核只拥有 `NUTMEG_DATA_DIR`（默认 `.nutmeg-data`）下的一棵目录：

```text
.nutmeg-data/ontology/ontology.db                          # 运行库，SQLite（WAL）
.nutmeg-data/ontology/artifacts/sha256/<前两位>/<摘要>      # 原件，按内容寻址，只写一次
.nutmeg-data/ontology/analytics.duckdb                     # 分析投影，可重算，不是事实源
.nutmeg-data/state/ontology-writer.lock                    # 写入租约（平时共享，迁移时独占）
```

- 路径由 `nutmeg/ontology/paths.py` 推出。`--data-dir` / `--output-dir` 只改文件产物的去处，
  **不改内核路径**；要指到沙盒库必须设 `NUTMEG_DATA_DIR`（做法见 `.agents/skills/verify/SKILL.md` 第 2 节）。
- `.nutmeg-data/ontology.db`（根目录下的 0 字节文件）不是内核库，别认错。
- 钱的事实源不在内核：登记簿 `betslips.jsonl` 与记分牌 `scoreboard.json`（2026-10-08 起
  `betslip register` 不写内核票）。

## 2. 看状态

```bash
uv run nutmeg ontology status --format json
```

契约：**status never initializes or migrates the database.** 库文件不存在时报
`initialized=false`、`schema_version=0`，不建文件。退出码：未初始化或完整性不是 `ok` 为 1，
其余为 0；`--format` 写错为 2。不带 `--format` 打印一行
`ontology initialized=… schema_version=… integrity=…`。`make doctor` 跑的就是这条命令。
它不写任何行，但在文件层面不是完全只读：读投影计数时会拿 `analytics.duckdb.lock` 的独占锁，
并以读写方式打开 `analytics.duckdb`（文件存在时）。

JSON 的键（2026-11-18 生产库实测）：

| 键 | 含义 |
|---|---|
| `initialized` `schema_version` `pending_migrations` | 是否已建库、迁移账本最高版本（现为 1）、还没应用的迁移（应为空） |
| `integrity_check` | `PRAGMA integrity_check` 的结果，健康为 `ok` |
| `action_counts` | Action 账本按状态计数（`committed` / `rejected` / `failed`） |
| `outbox_event_count` `outbox_latest_sequence` | 出站事件数与最新序号（类 Super-agent 的内核桥按序号只读转入） |
| `artifact_count` `retrieval_count` | 原件数、抓取记录数 |
| `team_count` `match_count` `quote_count` `snapshot_count` | 球队、比赛、报价、去水快照 |
| `forecast_count` | 已提交的 forecast revision（判断唯一事实） |
| `ticket_count` `settlement_count` | 内核票（2026-07-22 的 6 行历史）与票结算（0） |
| `scoreboard_observation_count` `scoreboard_shadow_review_count` `scoreboard_authority_state` | 记分牌镜像三张表的读数（`scoreboard.json` 才是事实源） |
| `projection_run_count` `scorecard_count` `factor_estimate_count` `regime_vector_count` `lifecycle_proposal_count` | `analytics.duckdb` 里各投影的行数；文件或表不存在记 0、不建文件 |

实验状态不在这里看，用 `uv run nutmeg rsi status`。

## 3. 迁移：`guarded-init`

```bash
uv run nutmeg ontology guarded-init \
  --data-dir <仓根绝对路径>/.nutmeg-data \
  --backup-file <仓根绝对路径>/.nutmeg-data/archive/ontology-before-<事由>-<日期>.db
```

- 这是生产库迁移的唯一入口，也是唯一自带备份的入口。两个路径都要绝对路径；`--data-dir` 必须
  等于配置的生产目录，`--backup-file` 必须在生产目录的 `archive/` 下且尚不存在。
- 步骤（任一步不过就停，退出码 1）：拿独占写入租约 → 审计源库（完整性、各表行数、Action
  水位）→ SQLite 在线备份 → 备份与源库逐项相同 → 应用迁移 → 复核：Action 水位不变、各表行数
  不变（`schema_migrations` / `action_permissions` / `selection_definitions` 除外；表消失只在它
  原本 0 行时放行）、schema 到达当前版本 → 报告带备份文件的 sha256。
- 独占租约拿不到（有写入方在跑）会报 `ontology maintenance overlaps an active writer`：挑定时器
  空档再跑。
- **别让定时作业替你迁移**：凡是用内核的命令都会先调 `kernel.initialize()`，待应用的迁移会被
  它顺手跑掉且不带备份。所以合入新迁移后、下一个定时作业之前，先跑 `guarded-init`。
- `ontology init` 命令 2026-10-03 已删。

## 4. 基线 schema 与空表

- 2026-10-13 起迁移链只有一条 `baseline_2026_10_13`，`schema_version=1`，共 **55 张表**；
  新建库的 DDL 冻结在 `tests/ontology/golden/fresh_schema.sql`。此前的 47 步迁移链冻结为
  `tests/ontology/golden/legacy_schema_47.sql`（重排测试的夹具）；还带着旧账本的库第一次接触时
  原地重排（先断言退役表全空，再删表、换账本，数据行不动）。证据
  `docs/superpowers/evidence/2026-10-13-kernel-schema-baseline.md`。
- 权限是默认拒绝：一个角色只有在现役策略版本下有显式权限行才能执行某类 Action（现有 145 条）。
- 生产库有 11 张空表，都是有意留的：7 张有现役写入路径（`bet_leg_settlements`、
  `ticket_settlements`、`factor_definitions`、`flag_instances`、`observations`、`source_runs`、
  `historical_replay_runs`），4 张被有数据的表用外键指向（`venues`、`evidence_bundles`、
  `zucai_fixed_prize_policy_revisions`、`factor_families`）。看到它们是空的不是故障。
- `analytics.duckdb` 由内核结算（`decision-settle`）时从内核重算，是投影不是事实源。

## 5. 备份现状

- 没有定时备份。现有备份都是迁移或修数前手工 / `guarded-init` 留下的，在
  `.nutmeg-data/archive/ontology-*.db`；最近一份是 `ontology-before-rsi-v2-20261019.db`
  （2026-10-19），基线重排前的两份是 `ontology-before-baseline-20261013*.db`。
- 手工备份：先停写入方（定时作业空档），再
  `sqlite3 .nutmeg-data/ontology/ontology.db ".backup '<目标文件>'"`（一致快照，不要直接拷
  `-wal` 还在的库文件），最后 `shasum -a 256` 记下摘要。`artifacts/` 只增不改，按需整目录拷。

## 6. 禁止与常见故障

- 不许用临时 SQL 改 `ontology.db`，不许手改或删除 `artifacts/` 下的文件。所有写入都经类型化
  Action，业务行与 Action 审计行同一事务提交。
- `status` 退出 1：先看 `initialized`（多半是 `NUTMEG_DATA_DIR` 指到了空目录）再看
  `integrity_check`；完整性不是 `ok` 就停掉写入方，从 `archive/` 最近的备份恢复，不要带病继续写。
- `pending_migrations` 非空：代码比库新。先 `guarded-init`，不要等定时作业自己迁。
- 命令写到了生产库：沙盒里漏设 `NUTMEG_DATA_DIR`（2026-09-10 一次 settle 回放把 2 条
  `record_outcome` 写进生产库）。
- `SQLITE_BUSY` / 卡住：内核是单写入方，连接带 5 秒 busy timeout；长时间卡住先查有没有
  别的进程拿着库（常驻的 `decision-web`、跑着的定时作业）。
- 判读投影为空（`research refresh` 打印「⚠️投影为空，保留文件」）：内核拒收或不可达，先查
  本命令再改判，见 RUNBOOK A3。
