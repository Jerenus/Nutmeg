# docs/superpowers 归档索引

> **什么进归档**：对象已删的设计（废止）、被后续设计或现役代码替掉的设计（已取代）、做完的计划（已完成），连同只为它们作证的证据。文件原样移到 `archive/<年-月>/{specs,plans,evidence}/`，文件名不变，正文的结论与数字不改，只把互相之间的链接改成新路径。
> **13 个不动的路径**：`experiments/registry/*.json` 的 `source_doc` 指着 11 份文档（`specs/` 的 2026-09-19-jczq-board-research-bridge、2026-09-19-zucai-structure-lane、2026-09-20-experiment-measurement-layer、2026-10-02-rubric-judgment-contract、2026-10-09-polymarket-attention、2026-10-09-team-load-ledger 六份设计；`evidence/` 的 2026-09-27-rule-diet、2026-10-01-price-edge-validation、2026-10-01-replay-gym、2026-10-19-rsi-protocol-v2；`plans/2026-09-27-union-sample-pool.md`），`tests/decision/test_rsi_prereg.py` 断言它们在原位；`evidence/2026-10-30-corrections-seed.json` 与 `2026-10-30-proposals-seed.json` 是代码的默认路径。这 13 个即使内容已废止（例如 zucai-structure-lane）也留在原地。
> **怎么查**：按原文件名在下表里找，新位置＝`docs/superpowers/archive/2026-11/` 加原路径里 `docs/superpowers/` 之后的部分；全文搜用 `grep -rn "<关键词>" docs/superpowers/archive/`。归档文档正文里没带目录的文件名，先在归档的同名子目录找，找不到再回 `specs/`、`plans/`、`evidence/` 原目录。

表里的「原路径」都相对 `docs/superpowers/`。

## specs（27 份）

| 原路径 | 状态 | 原因或被谁取代 | 归档日 |
|---|---|---|---|
| `specs/2026-04-26-openclaw-telegram-nutmeg-design.md` | 废止 | 旧 OpenClaw 命令路由器 2026-09-23 退役（`c8a56ff1`），OpenClaw 定时 2026-10-09 删除 | 2026-11-18 |
| `specs/2026-04-26-zucai-odds-source-design.md` | 已取代 | v0 足彩服务 2026-10-04 删除（`133960f5`），赔率备料由 `zucai-prep` 承接 | 2026-11-18 |
| `specs/2026-04-26-zucai-scheduled-delivery-design.md` | 已取代 | `zucai-auto-run` 定时投递由 `zucai-prep` 三档备料承接 | 2026-11-18 |
| `specs/2026-04-26-zucai-source-parser-design.md` | 已取代 | 期次解析由 `zucai-prep` 承接，`ZucaiSourceParser` 已不在仓内 | 2026-11-18 |
| `specs/2026-05-17-dixon-coles-model-calibration-design.md` | 废止 | 冲突引擎 `ValueBoardService` 2026-10-04 随 v0 服务层删除（`133960f5`） | 2026-11-18 |
| `specs/2026-05-17-fcom500-data-collector-design.md` | 废止 | 为冲突引擎写的采集器初版，引擎已删；现役采集设计是 `specs/2026-06-11-fcom500-sporttery-fallback-design.md` | 2026-11-18 |
| `specs/2026-07-17-notification-delivery-kernel-design.md` | 已取代 | 四表出站队列 2026-10-08 换成 `notify()` + `notifications/ledger.jsonl` | 2026-11-18 |
| `specs/2026-08-24-nutmeg-intelligence-os-m4-design.md` | 废止 | 票据裁决工作台与受保护确认代码 2026-10-05 删除（`47aa3c67`），表 2026-10-13 基线重排时删 | 2026-11-18 |
| `specs/2026-08-24-nutmeg-intelligence-os-m5-design.md` | 废止 | 对象已删：产品工作区随 8788 应用 2026-09-23 起退役，记分牌权威（`nutmeg/scoreboard/`）2026-10-13 删除 | 2026-11-18 |
| `specs/2026-08-24-nutmeg-intelligence-os-m6-design.md` | 废止 | 可靠性与发布治理（`nutmeg/reliability/`）2026-10-08 删除（`321a3a42`） | 2026-11-18 |
| `specs/2026-08-28-c8-pseudo-precision-design.md` | 废止 | 审计门 2026-10-13 删除，C 码检查不再运行 | 2026-11-18 |
| `specs/2026-08-28-deviation-override-design.md` | 废止 | 审计门 2026-10-13 删除（`audit_override.py` 一并删） | 2026-11-18 |
| `specs/2026-08-28-o-rule-scoreboard-observations-design.md` | 废止 | 记分牌权威命令 2026-10-13 删除，o 条随旧判决表归档 | 2026-11-18 |
| `specs/2026-08-28-phase-aware-operator-workbench-design.md` | 已取代 | 被 2026-09-03 双泳道工作台设计取代；8788 工作台 2026-09-23 退役 | 2026-11-18 |
| `specs/2026-08-28-scoreboard-projection-rebuild-design.md` | 废止 | `scoreboard rebuild-projection` / `shadow` 2026-10-13 随审计门删除 | 2026-11-18 |
| `specs/2026-08-28-telegram-confirmation-loop-design.md` | 废止 | 受保护票确认代码 2026-10-05 删除；真票路径改为 preview → 500 app → register | 2026-11-18 |
| `specs/2026-08-28-zucai-deployment-gate-design.md` | 废止 | 审计门 2026-10-13 删除（`zucai-deployment-gate` 在内） | 2026-11-18 |
| `specs/2026-08-28-zucai-optimizer-design.md` | 废止 | 机器构票工具 2026-10-04 删除（`c0689d63`，`zucai-optimize` 在内） | 2026-11-18 |
| `specs/2026-08-31-26113-rule-hardening-design.md` | 废止 | C9–C12 检查与部署门奖金锚 2026-10-13 随审计门删除 | 2026-11-18 |
| `specs/2026-09-03-dual-lane-operator-workbench-rebuild-design.md` | 废止 | 8788 工作台 2026-09-23 退役（`1189f48d`） | 2026-11-18 |
| `specs/2026-09-19-jczq-ontology-v2-cutover-design.md` | 废止 | operator_v2 竞彩切换链 2026-09-23 删除（`5dac531d`） | 2026-11-18 |
| `specs/2026-09-20-jczq-historical-replay-adjudication-design.md` | 废止 | 同上，`product/jczq_replay*` 2026-09-23 删除（`5dac531d`） | 2026-11-18 |
| `specs/2026-09-21-dream-rsi-meta-exploration-v1-design.md` | 废止 | Dream / Discovery 2026-10-04 退役 | 2026-11-18 |
| `specs/2026-09-22-dream-rsi-pilot-cost-pruning-restatement.md` | 废止 | Dream 2026-10-04 退役 | 2026-11-18 |
| `specs/2026-09-23-discovery-day-source-design.md` | 废止 | Dream 2026-10-04 退役，`discovery` 命令已删 | 2026-11-18 |
| `specs/2026-09-28-dream-nightly-recording-design.md` | 废止 | Dream 2026-10-04 退役，`day.dream` 定时器已删 | 2026-11-18 |
| `specs/checklists/2026-09-21-dream-rsi-meta-exploration-v1-requirements.md` | 废止 | Dream 2026-10-04 退役（上面总设计的需求核对单） | 2026-11-18 |

## plans（6 份）

| 原路径 | 状态 | 原因或被谁取代 | 归档日 |
|---|---|---|---|
| `plans/2026-10-05-research-followups.md` | 已取代 | 待跟进项改由待签收件箱（`nutmeg inbox list`）与 `plans/2026-11-17-open-decisions-and-worklist.md` 跟踪 | 2026-11-18 |
| `plans/2026-11-07-jczq-arena.md` | 已完成 | 竞彩虚拟规则赛 2026-11-07 上线（ARCHITECTURE v1.8）；设计原件 `specs/2026-11-07-jczq-arena-design.md` 留在原地 | 2026-11-18 |
| `plans/2026-11-13-zucai-sop-recovery.md` | 已完成 | 修复已入库，证据 `evidence/2026-11-13-zucai-sop-recovery.md`；唯一未勾的 26164 生产回归随该期结束而过期 | 2026-11-18 |
| `plans/2026-11-17-super-agent-s1-events-cards.md` | 已完成 | S1 事件账与状态卡已上线；状态见 `plans/2026-11-17-super-agent-roadmap.md` 末节 | 2026-11-18 |
| `plans/2026-11-17-super-agent-s2-router.md` | 已完成 | S2 代码已合入（`bd75a32a`）；剩下的门 A 装载由路线图末节跟踪 | 2026-11-18 |
| `plans/2026-11-17-super-agent-s3-watchdog-wallet.md` | 已完成 | S3 代码已合入（`bd75a32a`、`7026820d`）；剩下的门 A 装载由路线图末节跟踪 | 2026-11-18 |

## evidence（15 项）

| 原路径 | 状态 | 原因或被谁取代 | 归档日 |
|---|---|---|---|
| `evidence/2026-08-28-phase-aware-operator-workbench.md` | 废止 | 8788 工作台 2026-09-23 退役 | 2026-11-18 |
| `evidence/2026-08-31-26113-rule-hardening.md` | 废止 | C9–C12 检查与部署门 2026-10-13 随审计门删除 | 2026-11-18 |
| `evidence/2026-09-20-jczq-historical-replay/`（目录） | 废止 | operator_v2 竞彩回放链 2026-09-23 删除 | 2026-11-18 |
| `evidence/2026-09-21-meta-exploration-d0-as-built.md` | 废止 | Dream 2026-10-04 退役 | 2026-11-18 |
| `evidence/2026-09-21-meta-exploration-d1-foundation.md` | 废止 | Dream 2026-10-04 退役 | 2026-11-18 |
| `evidence/2026-09-21-meta-exploration-d2-online-recorder.md` | 废止 | Dream 2026-10-04 退役 | 2026-11-18 |
| `evidence/2026-09-21-meta-exploration-d3-prefix-replay.md` | 废止 | Dream 2026-10-04 退役 | 2026-11-18 |
| `evidence/2026-09-21-meta-exploration-d4-tournament.md` | 废止 | Dream 2026-10-04 退役 | 2026-11-18 |
| `evidence/2026-09-21-meta-exploration-d5-constrained-generation.md` | 废止 | Dream 2026-10-04 退役 | 2026-11-18 |
| `evidence/2026-09-21-meta-exploration-d6-prospective-promotion.md` | 废止 | Dream 2026-10-04 退役 | 2026-11-18 |
| `evidence/2026-09-21-meta-exploration-d7-recursive-operation.md` | 废止 | Dream 2026-10-04 退役 | 2026-11-18 |
| `evidence/2026-09-22-meta-exploration-d4-d7-review.md` | 废止 | Dream 2026-10-04 退役 | 2026-11-18 |
| `evidence/2026-09-23-discovery-day-source.md` | 废止 | Dream 2026-10-04 退役 | 2026-11-18 |
| `evidence/2026-09-28-dream-nightly-recording.md` | 废止 | Dream 2026-10-04 退役 | 2026-11-18 |
| `evidence/m6/`（目录） | 废止 | 可靠性与发布治理 2026-10-08 删除 | 2026-11-18 |

## 记忆目录归档（2026-11-23）

Claude 项目记忆目录里 2026-11-23 之前的逐期分析包与复盘、按日复盘、旧引擎与工程阶段记录，共 241 个文件，原样（遮蔽局域网地址）放在 `archive/2026-11/claude-memory/`，索引见那里的 [`INDEX.md`](2026-11/claude-memory/INDEX.md)。它们是写下那天的事实，不是现行规则。
