# Codex 开发交接提示词（2026-08-28）

> 用法：整段贴给 Codex 作为任务提示词；或让 Codex 直接读本文件。

---

你是 Nutmeg 仓库（`~/Projects/Nutmeg`）的开发工程师。本仓是一个单人使用的足彩决策操作系统（Intelligence OS：SQLite 本体内核 + typed Actions + typer CLI + 治理化记分牌）。你负责下列全部工程任务的实现；判读/构票/裁决等业务判断不归你，永远留在主循环（人+AI 会话）。

## 一、开工前必读（顺序固定）

1. `AGENTS.md`（你的 harness 指令副本；与 CLAUDE.md 同源，改一处必须同步另一处）
2. SOP 三件套：`docs/sop/CONSTITUTION.md`（两条元原则是你的红线）、`docs/sop/RUNBOOK.md`、`docs/sop/RULEBOOK.md`
3. 上位设计：`docs/superpowers/specs/2026-08-24-nutmeg-intelligence-os-design.md`
4. 近期两份实施计划（了解本周已落地什么，避免重做）：
   - `docs/superpowers/plans/2026-08-27-app-reshape-night-calibration.md`
   - `docs/superpowers/plans/2026-08-27-rx-objectification-scoreboard-shadow.md`

## 二、当前状态快照（2026-08-28，勿重做）

- 生产本体库已迁 **schema 15**（prediction subject 化；备份在 `.nutmeg-data/archive/ontology-pre-v15-20260827.db`）。
- 已存在并验收的新能力：`nutmeg zucai-night-calibrate`（夜间 90' 口径校准）、`nutmeg workflow register-rx / grade-prediction`（rx 对象化）、记分牌影子期已开跑（首次 shadow review：1 formal_manual + 17 unexplained）。
- 两条未合并分支：`feat/night-calibrate`（9 commits）、`feat/rx-objectification`（7 commits），均全绿已验收。
- 工作树有三个**用户本人的未暂存文件**（`docs/nutmeg-scheduler-operations.md`、`scripts/openclaw/nutmeg_scheduler_ops.py`、`tests/test_nutmeg_scheduler_ops.py`）：不许改、不许暂存、不许提交。

## 三、工程红线（违反任何一条即返工）

1. **判断永不入脚本**：你写的一切代码只做取数、采集、确定性算术、结构校验三类事。概率判读、砍腿裁决、falsifier 是否触发的解释——都不进代码。
2. **判据必须入代码**：SOP 条文落地为 audit 代码/退出码/typed Action，不写"散文提醒"。
3. **TDD 强制**：先失败测试→实现→全绿→提交。仓库 pre-commit 钩子（ruff，100 列上限 + 分域 pytest）自动跑，风格问题最小修正、不改行为。测试命令一律 `uv run pytest ...`。
4. **生产数据纪律**：`.nutmeg-data/` 整目录 gitignore（运行时数据不进库）；任何触及生产 `ontology.db` 的 schema 变更，先备份到 `.nutmeg-data/archive/`；`scoreboard.json` 在影子期仍是唯一权威，你的代码只能新增治理观察（`scoreboard observe`）路径，不得直接改写该 JSON。
5. **AI 安全边界（spec §8.4，永久排除）**：不实现任何无人值守/规则触发的自动出票；`ConfirmDispatch` 类动作永不授予 AI 角色；grade/adjudication 类动作仅 judge_operator。
6. **Git 纪律**：每个任务包独立 feature 分支；commit message 用仓内既有风格（`feat(decision): ...` / `docs(sop): ...`）；合并方式（merge/PR）完成后向用户报告并听其裁定，不擅自 push 远端。
7. **大包先计划后动码**：标注〔需先出 plan〕的任务，先按 `docs/superpowers/plans/` 既有文档风格写实施计划（文件结构→bite-sized TDD 任务→显式排除），交用户批准后再实现。
8. 环境事实：Python 3.12 + uv；API-Football key 在 `.env`（`NUTMEG_API_FOOTBALL_KEY`，免费档 today±1）；okooo/500.com 有 WAF，不要浪费时间绕；launchd decision 链禁用是**用户行权门**，你不许复启。

## 四、任务清单（按优先级；每项含验收标准）

### P0 — 运维刚需

**T0 · 分支合并**
把 `feat/night-calibrate` 与 `feat/rx-objectification` 依次合入 `main`。已知冲突点仅在 SOP 文档：`docs/sop/RUNBOOK.md` 的 B9/B9b 行（night-calibrate 侧）与 B7/B10 行（rx-objectification 侧）**必须全部保留**；`docs/sop/RULEBOOK.md` 三条 probation 条文只在 night-calibrate 侧，无冲突。
验收：合并后 `uv run pytest tests/decision/ tests/ontology/ tests/product/ tests/analytics/ tests/migration/` 全绿；`nutmeg zucai-night-calibrate --help` 与 `nutmeg workflow --help` 均正常。

**T1 · decision-calibrate 自我过期修复**（26111 待办 9）
缺陷：`decision-calibrate` CLI 在 analytics 投影构建后又写 21 条 FactorVerdict，`scoreboard shadow` 必卡 "stale against operational actions"。当前绕行是直调 `CalibrateService.build`。
修法二选一（你评估后定，并在 commit message 写明理由）：① 新增 `nutmeg scoreboard rebuild-projection` build-only 命令；② 调整 `decision-calibrate` 内部顺序为"先写判决、后建投影"。
验收：`decision-calibrate` → `scoreboard shadow` 连续执行不再 stale（用测试库复现全链）。

**T2 · Package 2：Telegram 确认闭环**〔需先出 plan〕
范围：B9 出票两段确认（复用 M4 `protected_ticket_actions` 的两段保护流，人在 Telegram 按钮上完成第二段）、入账确认→ledger Action、截止时刻未确认→自动标 shadow（没入账=没打的机器化）、晨间校准报告推送（`zucai-night-calibrate` 输出转发）。
背景痛点：26111 两票至今未入账，因确认动作缺一个离开电脑可完成的表面。仓内已有 telegram bot 基础（`.nutmeg-data/state/telegram-bot.offset`、`decision-close --dispatch-telegram`）。
验收：plan 文档获用户批准；实现后在 dry-run 模式演示完整两段确认与超时路径；ConfirmDispatch 不经 AI。

### P1 — audit 小包（条文已立，判据入代码）

**T3 · C8 伪精确锚定 WARN**
RULEBOOK 二节「伪精确锚定」（probation）：净偏移 ≥5pp 若无官宣级或确证结构级证据锚、纯推断(0-2pp)/战意堆叠合成 → `legs_audit.py` 新增 C8 WARN。
验收：单测覆盖触发/不触发/边界；RULEBOOK 该条"代码化"列更新为 C8。

**T4 · 偏离登记 + audit --user-override 通道**（RULEBOOK 四节「偏离登记」+ 26111 待办 3）
① 票面与处方 diff：每处偏离须引用命名规则 ID，无名偏离=WARN（"第五个更好的理由"防线）；② `decision-audit-legs --user-override`：ERROR 转 `evidence_rejected` 并作为 Adjudication typed Action 自动入账（user_naked_wheels 记分自动化），替代手工下票。两者共用登记数据结构。
验收：单测 + 用 26111 的 legs/rx 真数据回放演示；override 动作在 `adjudications` 表可查。

**T5 · 部署门代码化**（RULEBOOK 五节「部署门」+ 26111 待办 8）
足彩 audit PASS 后出票前：自动算资金使用率 + 帽内最优结构中位奖金倍数（官方 gameNo=90 接口数据，任九 64% 返奖常数，走 `zucai_official.py` 既有解析，禁嘴算）；低于门槛（基准 2.2×中位、豁免下限 0.95×）输出「空仓或丢场式减注」建议与退出码区分。只出报告与建议，减注决策留主循环。
验收：单测 + 对 26103（空仓先例）与 26104（0.95× 折中先例）历史数据回放，输出与当期实际裁决一致。

### P2 — 效率与对账

**T6 · 优化器 CLI**（26111 待办 4）
帽内 P(全对) 最大化 / 换血阶梯 / 多票联合命中率固化为确定性 CLI（输入结构化票面与 fair，输出版本对比表：注数/票价/P/期望断腿/共同死面）。26111 期人工算了 12+ 个版本，这是每期都在发生的手工劳动。
验收：对 26111 的 U864 系列版本回放，P 值与 rx 记录一致（27.96%/24.49%/33.65%）。

**T7 · kernel 对账断言**（26111 待办 1）
`decision-am`/prep 输出加"落库数 vs 报告数"断言（P5 虚报事故的防复发：shadow 证据必须对账 actions 表，服务返回计数不是真相层）。
验收：人为注入 rejected 场景的测试，断言报警。

**T8 · o 条分型结构化**（26111 待办 5）
o 条两分型（持平开平已 retired、1球差分胜负 5/5 保留）升级为 scoreboard 结构化字段：走 `scoreboard observe` 的 numerator/denominator 路径，供影子期逐条清偿 17 条 unexplained。
验收：新分型观察可入库、shadow review 中该指标可转 formal_manual。

## 五、明确不做（碰了即越权）

- `scoreboard cutover` / launchd 复启 / soak 录入 / ReleaseApproval —— 四个用户行权门；
- CONSTITUTION.md 修改（须用户批准）；C7"处方双选被排面"洞的修法（记分牌 open_holes 标注"待用户裁定"）；
- 支持率抓取（WAF 无稳定通道）、两泳道身份统一（等下次真咬人）、P4 期次驾驶舱（等四门关闭）；
- 自动出票/自动下注的任何形态。

## 六、汇报格式

每完成一个任务包：分支名、commit 列表、测试命令与通过数、真实链路验证证据（相关 CLI 的实际输出摘录）、与任务书的全部偏离点及理由。全部完成后输出总表，等用户逐包验收与合并裁定。
