# Nutmeg · 过人

中国体彩竞彩足球（JCZQ）与传统足彩（胜负彩/任九）的判断与账务系统：决策本体内核 +
研究判断层（rubric 类型化问题表，现役 r3、问题表沿用 r1）+ RSI 实验层（判据自证伪）+ 回放 gym（任何规则在历史板面上按时间顺序重放）。

**定位（2026-10-01）**：机器＝风控官（审票否决已知坏结构）+ 账房 + 实验员 + 研究员，人＝下注者。
竞彩机器出初判不出票；足彩机器出初稿；Jun 出方案 → `betslip preview` 审票 → 下单 → `betslip register`。
**判断永不入脚本，判据必须入代码。** 结构总图：`docs/ARCHITECTURE.md`。

## 入口

| 读者 | 先读 |
| --- | --- |
| 结构总图（现役） | `docs/ARCHITECTURE.md`：总图、每日时序、判断层、出票审票、RSI、回放 gym、数据对象、全量分析过程、工程流程、文档地图 |
| Claude Code | `CLAUDE.md` → `docs/sop/{CONSTITUTION,RUNBOOK,RULEBOOK}.md` |
| Codex / OpenClaw | `AGENTS.md`（同一套 SOP 指针 + OpenClaw 会话契约） |
| 实体知识 | `docs/research/INDEX.md`；画像在 store 的 `profile_notes` |
| 工程背景（历史设计） | `docs/superpowers/specs/2026-08-24-nutmeg-intelligence-os-design.md`（M1–M6；现役结构以 `docs/ARCHITECTURE.md` 为准） |
| 内核运维 | `docs/ontology-kernel-operations.md` |
| 定时数据流 | `docs/ops/2026-09-20-scheduled-dataflows.md`（launchd 23 份作业定义、20 个已装载 + OpenClaw 3 个）；plist 模板单一来源 `ops/launchd/`，安装走 `scripts/install_launchd.sh` |

## 每日界面

```bash
uv run nutmeg ops-status                              # launchd / OpenClaw / 待办，一屏
uv run nutmeg agent brief                             # 线程状态卡：现在到哪了、谁在等什么
uv run nutmeg decision-web                            # 页面服务 http://127.0.0.1:8787（/ 总台、/day、/issue/<期>、/inbox、/runs/<日>、/verdict/<日>）；launchd 常驻，一般不用手起
uv run nutmeg judgment brief --day <日>               # 竞彩初判包（不出票）
uv run nutmeg judgment brief --issue <期> --write     # 足彩初判包 + 机器初稿（单跑初稿：judgment draft --issue）
uv run nutmeg betslip preview --channel … [--issue …] # 审票：V1/V2 否决、V3 警告、对照初稿、刹车行
uv run nutmeg betslip register … --deviation … --prediction …   # 登记实票（偏离初稿带理由与预测）
uv run nutmeg research override --code … --items-json … --reason …  # 改判落到 rubric 项
uv run nutmeg rsi status                              # RSI 实验唯一事实源
uv run nutmeg rubric report --day <日>                # 两读逐项一致率与 κ
uv run nutmeg account month [--month YYYY-MM]         # 账房：净值 vs 空仓、止损、偏离按理由
```

每日时序（launchd 23 份作业定义、20 个已装载 + 3 个 OpenClaw 任务）见 `docs/ARCHITECTURE.md` §2。
类 Super-agent（2026-11-17）：事件账与线程状态卡已上线，常驻路由与看门狗已合入、未装载（§2.4）。
竞彩虚拟规则赛（`nutmeg arena …`，全程虚拟，不进净值和判断层）见 RUNBOOK 泳道 C。
decision-web 是每日应用端：由 launchd 常驻在 :8787，页上走桥、截图登记、待签与行内追问都在这里。

## 目录

| 路径 | 内容 |
| --- | --- |
| `nutmeg/` | 包：`decision/`（研究与 rubric、Read、审票、账房、日运行器、RSI 闭环）、`decision/arena/`（虚拟规则赛）、`ontology/`（SQLite 内核，基线 schema 1、55 张表 + typed Actions）、`agent/`（事件账、线程状态卡、路由、看门狗）、`gym/`（回放环境）、`product/`（内核只读查询 + 写入租约）、`analytics/`（DuckDB 投影）、`notifications/`（推送出口与发送账本）、`interfaces/`（CLI / decision-web / Telegram 传输）、`data/` `services/`（采集） |
| `experiments/` | 因子注册表 `factors.json`（含 rubric 逐项因子）、实验登记 `registry/`、人群候选 `candidates/`、预筛 `prescreen/`、样本账 `rsi-samples.json`、`attempts.log`（10:45 闭环自动提交）；语料 `corpus-v2.json` 每天重建、不进 git |
| `scripts/` | 定时器与采集器（`openclaw/` 入板脚本、赛果回填、终盘补采、历史板回填）、奖金模型、任九票形回测、死代码周报、路由沙盒演练、架构文档 Word 版生成、`verify.sh`；F2 观察仪 2026-10-02 退役，脚本留档 |
| `ops/launchd/` | 全部 plist 模板（路径是占位符，不能直接 `cp`；`scripts/install_launchd.sh` 预览差异，`--install` 才写入装载）（23 份；20 个已装载，`agent`、`agent.watchdog`、`ontology.snapshot` 合入未装载）；装载是 Jun 的行权门 |
| `tests/` | `uv run pytest`（pre-commit：暂存的 Python 文件过 ruff；改到 `nutmeg/decision/`、内核、`product/` 与 web、研究索引时各跑对应的测试子集） |
| `docs/sop/` | 宪法 / 执行清单 / 规则注册表 |
| `docs/superpowers/` | `specs/`（设计，描述现役系统）、`plans/`（**只放未完成**的实施清单；完成后移出，已完成的归档到 `docs/superpowers/archive/`，由 evidence 承接）、`evidence/`（验收证据） |
| `.nutmeg-data/` | 运行数据（gitignored）：`scoreboard.json` 记分牌单一事实源、`betslips.jsonl` 登记簿、`jczq/daily/<日>/`、`zucai/`、`daily/<日>/`、`ontology/`、`analytics/`（详见 `docs/ARCHITECTURE.md` §7） |

## 开发

```bash
make init        # uv sync + doctor
make verify      # ruff + compileall + pytest
```

提交只用显式路径 `git add <path>`，绝不 `-A/-u`。

## 历史

2026-07-07 M2 切换删除了旧 tiered/bold/Poisson/worldcup 引擎；切换前的设计文档、
一次性脚本与 Spec Kit 已于 2026-09-22 清理出工作树（见
`docs/superpowers/evidence/2026-09-22-project-cleanup.md`），完整内容在 tag `v0.4.0`。
