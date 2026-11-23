---
name: project_cleanup_and_daily_surface_2026_09_22
description: 2026-09-22 tag v0.4.0 封存 RSI 阶段；大清理删 227 跟踪文件（一次性脚本/死码/切换前文档/截图/Spec Kit 部分），plist 单一来源改 ops/launchd；每日使用方式 spec 已写待 Jun 裁 Q1–Q6
metadata: 
  node_type: memory
  type: project
  originSessionId: 43603145-7375-4176-9798-58c243c4a2d3
  modified: 2026-09-22T13:31:20.813Z
---

- **tag `v0.5.0`**（2026-09-23 收尾，v0.4.0 后 59 commits）= 每日工作台 + 表态契约 + 清理 + 方案 A 落地；**tag `v0.4.0`**（`e371a40`）= 清理前完整树；清理提交 `d1f5e18`（录制器时钟）/ `87a896b`（清理 244 文件）/ `c1390ca`（每日方案 spec）；任何被删文件 `git show v0.4.0:<path>` 取回。
- 清理记录：`docs/superpowers/evidence/2026-09-22-project-cleanup.md`（§2 是分类器拒绝、留给 Jun 的两行 `git rm`：
  7 篇旧引擎叙述文档 + `.specify` + 17 个 speckit-* 技能；§3 是要 Jun 裁的：根 `memory/` 半跟踪、16 个未跟踪文件、
  `corpus-v2.json` 是否继续跟踪、`.nutmeg-data/archive` 210MB、`operations.py` v0 命令通道 ≈1.4 万行、CLAUDE/AGENTS 同步声明失实、RUNBOOK 第 3 行过时）。
- 已删：scripts/ 67 一次性脚本；experiments/ 6 exp-f*/b1 + 7 policy-*.json；nutmeg/ agents/prompts、models/{vaep,xg}、data/{statsbomb_open,european_odds}、core/{identity,quota}、templates/jczq；docs/ 04–06 死主题 20 spec + 20 plan、architecture/adr/process、drafts/sop-trilogy、wc-research、44 张 m2–m6 截图；ops/launchd/archive 与 zucai.{afternoon,revision}；根 DESIGN.md / Nutmeg-DESIGN-v0.3.md / feature-list.json。README 重写为当前入口。
- **plist 单一来源 = `ops/launchd/`**（10 个；8 个与已装载副本字节一致；close/settle 未装载）。`docs/ops/` 只剩 scheduled-dataflows.md。
- **每日使用方式 spec**：`docs/superpowers/specs/2026-09-22-daily-operator-surface-design.md`——`daily/<日>/` 对象 + `nutmeg day` 运行器（settle/brief/broadcast/session）+ 时间线（07:30 结算复盘、10:00 深研定时、12:00 日报、14:20/18:30 更新、截止前 30/10 分播报）+ `/day` 当日页 + `/today` 会话入口 + 对外 `day publish`。日报三层：事实（零 LLM）/ 判断（引用已有 Read）/ 逻辑（`claude -p` 只解释不判断，cites 校验）。Jun 2026-09-22 已确认整体方案（Q1–Q6 按我的建议）；**P1–P5 实施计划已写**（`docs/superpowers/plans/2026-09-22-daily-surface-p{1..5}-*.md`，writing-plans 格式，TDD 步骤含完整代码），**P1–P5 已全部实施并提交**（2026-09-22 夜，子代理逐任务：简单任务 sonnet、接线/判断任务 opus，子代理不提交、主会话复核后显式路径提交）。落地：`nutmeg day run --job settle|brief|session|results|broadcast`、`nutmeg day status/note/publish`、`/day` 页、`/observe/{rules,factors,trace}`、`.claude/commands/today.md`、四个待装载 plist（day.settle 07:30 / jczq.research 10:00 / day.brief 12:00·14:20·18:35 / day.broadcast 每 10 分）。证据 `evidence/2026-09-22-daily-surface-p{1..5}.md`。待 Jun：装载 plist；逻辑层提示词收紧（超长、字段名密集）；同截止播报合并。第二轮清理（e8ce873）后 `plans/` 只放未完成计划；根 `memory/` 已 gitignore；Spec Kit 全退。

**Why:** Jun 要「在沟通之前就完成」+ 单一当日界面 + 未来给成员看；碎片是 ops-status/latest.md/8787/8788 四处。
**How to apply:** 先等 Jun 裁 Q1–Q6 再 writing-plans（P1→P5）；清理第二阶段先做 operations.py 依赖图再拆。相关：[[rsi_closed_loop_automation_2026_09_22]] [[nutmeg_launchd_state]] [[deadline_broadcast_discipline]] [[zucai_structure_lane_spec]]

- **第三轮（2026-09-23，Jun 裁定「不在规划中的都退役、不需要的备份删掉、最终版本进 git」）**：另一会话的未提交工作已进 git；7 个未跟踪一次性文件删；`.nutmeg-data` 501→328MB（只留 09-19/09-20 两个内核快照 + 回放 v5）；退役 v0 EPL 命令通道（`operations.py`/`core.py`、只服务它们的 services/domain、Spec Kit doctor 桥、OpenClaw 旧命令路由器，≈9,900 行）；退役 decision.close/settle 定时链（调度脚本只剩 am）；文档清扫完成；赛果回填当日未踢完不再退出 2。
- **Jun 2026-09-23 裁定方案 A**：8788 应用及 product 级联已退役（1189f48，169 文件 ≈5.97 万行；保留 repository/jczq_*/operator_{contracts,lanes,candidates,workers,artifacts,runtime,legacy_import} 供 harness 与 workflow CLI 过渡）。Discovery 输入改接决策泳道：spec `specs/2026-09-23-discovery-day-source-design.md`，`nutmeg/discovery/day_inputs.py`（三份文件 → StructuralInputSnapshot；面码 3/1/0；`md-had`；处方 = 表态面集合+单面+丢场，规则名 `stance`）、录制器 `source_kind="day"` 已落地；CLI `shadow-run --source-day` 与首个真实世界（需当天 ≥2 场 had 报价）待完成；之后再退役 operator_v2 内核残余并把生成器/审计器搬进 discovery/。
- **原冲突记录（已裁）**：8788 `nutmeg app` + `nutmeg/product/operator_*`（≈27.5k 行 + 30k 行测试）是 Discovery 试点 operator_v2 输入的唯一写入链（生成请求/候选集只由网页端与其 worker 写；生产表 0 行；在售清单 manifest 无生产者）。「退役 8788」与「Discovery 用 active 输入」二者只能取一：A 退役并把 Discovery 输入改接决策泳道对象；B 保留内核并补 CLI 生产者。另待裁：`nutmeg odds` + Telegram bot 的 v0 分析栈是否保留。
- **v0.5.0 之后第四轮（2026-09-23 下午，Jun：「1,2,3,4 现在都能开始了」）全部完成**：rsi fulfil/schedule 同日幂等修复（3fedd5e，迁移 45 `superseded_by`）；operator_v2 残余三批退役（5dac531 / 6e11560 / fa7d24a）——`nutmeg/product/` 只剩 `repository.py` + `operator_runtime.py`；生成器/审计器已在 `nutmeg/discovery/{candidates,audit}.py`；Discovery 唯一输入 = `--source-day`；试点契约 generator 重冻结 hash `842c96bc…→d468ca51…`（shadow 库 0 世界，零代价）；`nutmeg odds` + bot v0 分析栈退役（82a39b7）。全量 2981。
- **未了**：①首个真实 Discovery 世界要等 ≥2 场 had 的板（09-23 只有 1 场）：写批准 JSON（approved_by op:jun, scope.source_db=日目录绝对路径, generation_request_id=`day:<日>`）→ `nutmeg discovery shadow-run --source-day <日> --jczq-dir .nutmeg-data/jczq --shadow-db ~/nutmeg-shadow/ontology/ontology.db --cutoff-at <ISO> --approval-file <json>`；②CLV 收盘入库自 08-23 已死（函数找 `bold_odds_closing.json`，实际文件是 `closing_odds.json`），两个选项在 ledger §5.3；③子代理点出：`operator_candidate_auditor` 钩子无生产绑定、四个本体 Action 零生产调用方（`generate_ticket_candidate_set/settle_task/freeze_market_prior_baseline/link_operator_task_evidence_freeze`）——留 Jun 裁。
- **教训**：launchd 从工作树跑，大迁移中途 `day.broadcast` 撞半迁移 import 退出 1（10 分钟后自愈）；以后大迁移先 unload 相关 job 或在 worktree 做。
- **模型分档（2026-09-23 Jun 裁定「可以」）**：定时链只有两处调模型——逻辑层 `NUTMEG_MODEL_LOGIC` 默认 sonnet（实测 31s/场说人话；haiku 64–70s 且漏字段名，Jun 原想 haiku，我按实测改 sonnet 并说明）；深研 `NUTMEG_MODEL_RESEARCH` 默认空＝继承 Claude Code 默认 opus，判断层不降级。模型名写进 `logic.model` / `research-*.json.model`（RSI 分层变量）。同时修掉 14:20 刷新抹掉 12:00 逻辑层的 bug（`carry_logic`，输入未变才沿用）。设计 spec §13。
