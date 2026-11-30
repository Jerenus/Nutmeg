# 项目升级工作计划（2026-11-23）

> 起因：Jun 2026-11-23「对 Nutmeg 做一次完整升级。这不是重写，是在五个月的积累上接着长」。
> 起点：`2026-11-18-project-tidy-up.md`。本轮只对 11-19 之后变过的代码补审，并补上那两轮没问的四个问题：归属、指标与策略、迭代回路、样本不变性。
> 分支 `feat/2026-11-23-project-upgrade`（工作区 `.claude/worktrees/upgrade-1123`，从 main 的 cd0d21e3 开）。**没有并回 main，没有推送**；并回等于上线，由 Jun 点头。
> 按仓库惯例本页只留未完成项；做完的与数字在 `evidence/2026-11-23-project-upgrade.md`。要 Jun 定的在 `2026-11-23-decisions-for-jun.md`。

## 衡量标准（本轮一直用的三条，下一轮照用）

1. 财富不丢：动任何文件前说清它承载哪条结论、动完之后从哪里还能找到和复跑。守卫 `tests/test_wealth_pointers.py`。
2. 数不变：账务、结算、审票、判决、计数五条链路，改前改后在同一份沙盒数据上的输出逐字一致。工具 `scripts/chain_snapshot.py`。
3. 样本不变：样本账、样本表、期计数账、登记原件、登记簿、记分牌，沙盒重建后与基线比对。

## 还没做的

### 代码（都不需要 Jun 定）

- [ ] `cli/rsi.py` 的 `schedule` / `sweep` / `balance` / `grade` 四个命令主体下沉：输出与逻辑交织，要先改成返回行再搬；`rsi_wiring` 用 `CliRunner` 反调 CLI（它是一串命令的编排，拆它等于给每条被调的命令都补一个决策层函数）
- [ ] 许可条件数、圈号在 `packet_doc` 与起草员 `packet_defaults` 各写一份（门槛表那一份已在 `ready/K7-drafter-a-tier` 里收成一处）
- [ ] `_two_group_grade` 只有一组时与 `rsi verdict` 连起来的行为没有测试
- [ ] `proposals.jsonl` 是多写手追加写、读时落到期答复，两个读者同时读可能各记一条默认答复
- [ ] 根目录 38 个测试文件归类、两份回测脚本与 8 个一次性实验脚本归档：纯搬家，会与未并回的 `feat/2026-11-20-goals-display` 产生路径冲突，等它并回或弃用后再做
- [ ] 整理计划第二节其余项（作废场端到端、板面快照按场累积、内核里足彩比赛的开球时刻等）

### 文档与记忆

- [ ] `zucai-packet.md` 的变更史流水（76 个日期戳）拆到证据文档，命令文件只留现行写法（现行口径的统一已备在 `ready/K4-K12-packet-wording`）
- [ ] 系统版图第 4 版（发布要 Jun 点头）
- [ ] 第三方技能里引用了未安装的技能名（`superpowers:executing-plans` 等），只做了引用检查

### 等 Jun（见 `2026-11-23-decisions-for-jun.md`）

- [ ] 六个备好的分支：`ready/K3-slip-cap`、`ready/K5-sfc-cap-in-draft`、`ready/K7-drafter-a-tier`、`ready/K4-K12-packet-wording`、`ready/M1-verdict-three-columns`、`ready/M2-compare-ledger`
- [ ] K、M、L、C 四组其余条目与整理计划的 J1–J22（J 组没有逐项备补丁：多数是删除几百到上千行并牵动 launchd、内核库或规则原文，改法写在清单里）
- [ ] 并回 main、推送、生产 `.venv` 同步
