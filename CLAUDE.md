# CLAUDE.md — Nutmeg 项目指令（Claude Code 读这份；GPT/Codex 读 AGENTS.md）

> 本文件与 `AGENTS.md` 共享同一段 SOP 指针（行动前置 / 触发短语 / 知识层的三条指针 / 历史警戒），改动这段必须两处同步。两边不同的只有三处：today 入口（本文件是触发短语里的一行，`AGENTS.md` 是独立的 `## /today` 小节）、研究索引块的位置、`AGENTS.md` 另含的 OpenClaw 会话契约。
> 本文件只做指针层；正文在 SOP 三件套。

## ⛔ 行动前置（不可跳过）

**任何判读、构票、出票、结算动作之前，先读 SOP 三件套**（规则只在这三份文件里；聊天记忆和旧文档里的规则多数已经废止）：

1. `docs/sop/CONSTITUTION.md` — 宪法：定位（机器＝风控官+账房+实验员，人下注）、判断字典序（强弱天平→任九按命中概率、胜负彩按大奖形定结构→奖池破平；赔率=噪声识别器；EV 禁入决策层，大奖形的 ¥10 万门槛除外）、两条元原则、注金帽与刹车、数据纪律（禁嘴算/三源制）、裁决协议。
2. `docs/sop/RUNBOOK.md` — 执行清单：竞彩泳道 A1-A7 / 足彩泳道 B1-B10 / 泳道 C 竞彩虚拟规则赛 C1-C5（全程虚拟），含命令与关键步骤（B0 早刷新 / B4 落 Read / B5 初判+初稿+审票 / B9c 实票登记）。
3. `docs/sop/RULEBOOK.md` — 规则注册表：规则实证表、仍为满级的规则、审票否决 V1/V2、判断 rubric（现役 r3，问题表沿用 r1）、人群假说；旧判决表 k–s 条文与 audit 代码映射（C0–C19 + INFO 参考表）归档在 `docs/sop/RULEBOOK-archive.md`。

**归属账** = `docs/sop/OWNERSHIP.md`：每条规则、阈值、做法是谁定的、凭什么、要改走哪条路。金额线、规则原文、判决协议只有 Jun 能改；有证据的结论（成立的和证伪的）要推翻，得拿出比原证据更强的新证据。动任何文件前先看它承载哪条结论。
**记分牌单一事实源** = `.nutmeg-data/scoreboard.json`（复盘只改那里，散文引用不复制）。
**出票前的机器否决**只在 `betslip preview`：V1（期望回报率 <0.5）、V2（共享裸单＝假分散），加钱的几条纪律（止损、日帽、刹车、期前定额、两张上限、同场共排、中奖后不加码、胜负彩上限、本期合计），见 RUNBOOK B9c；2027-01-01 起下单的，一期上限之内的足彩、进球彩、半全场照审照显示，但不拦（上限多少见宪法 §4）；否决不拦登记，登记是事实。**判断类规则没有一条拦截出票**——只有正向实证的规则能拦截（RULEBOOK「〇」）。判断力由事前登记的实验量化，读数以 `uv run nutmeg rsi status` 为准；判决按登记原文、序贯三看、只判一次（协议在 RULEBOOK「〇」与 `docs/ARCHITECTURE.md` §5.1，审计门一组 2026-10-13 删除的来由在归属账第八节）。分析要客观独立、不迎合（含对 Jun 自己的规则）。

## 触发短语

- "完整足彩 SOP / 逐场深研 / 分析包做成页面" → Codex 业务入口 `.agents/skills/zucai-sop/SKILL.md`；完整验收后才交终稿，不以中间包交差；`judgment packet-check --issue <期>` 与人工内容/页面验收均须通过。缺必要输入只报阻塞与恢复条件，能独立推进的步骤继续做完；各阶段不提前冒记完成。

- "今天的 jczq 方案 / 今天竞彩怎么打 / 出今天的票 / today's bets" → RUNBOOK 泳道 A
- "胜负彩 / 任九 / 26xxx 期方案" → RUNBOOK 泳道 B
- "深度分析 / 混合投注 / X 串 Y / 审核我的方案" → 深研与审票（`docs/jczq-mixed-bet-judge-process.md`：逐场研究 → Jun 出方案 → `betslip preview` 审票 → 登记）
- "/zucai-packet <期> / 按我的问题梳理 / 分析包" → RUNBOOK B5e 阅读层（`.claude/commands/zucai-packet.md`：深研到齐后 A 三屏一次出齐 → B 桥只走一次 → C 审票登记 → D 次日 `retro`；发布为报告页。版式、列与许可条件的现行写法只在那份文件里）
- "现在到哪了 / 线程状态 / 什么在等我" → `uv run nutmeg agent brief`（单条线程 `nutmeg agent card <线程>`、事件 `nutmeg agent timeline <线程>`；brief、card 只读，timeline 会先把内核事件桥进事件账）
- "现在什么在等我 / 26xxx 到哪了 / 帮我把 26xxx 刷新（核验、补研究）一下" → 前台路由技能 `.agents/skills/nutmeg-front-desk/SKILL.md`（先 `nutmeg agent brief`，只按卡回答，派活只走 `nutmeg agent dispatch`，不签字；慢路径分诊默认关闭）
- "复盘记账到哪了 / 哪些该做没做 / 回路卡在哪" → `uv run nutmeg retro loop`（只读：没记账或没计数的期、到读数门槛的计数项、已签未执行的提案、判了没处理的实验出口；回路八步见 `docs/ARCHITECTURE.md` §5.6）
- "这条规则谁定的 / 能不能改 / 凭什么" → `docs/sop/OWNERSHIP.md`
- "虚拟规则赛 / arena / 竞彩虚拟单榜单" → RUNBOOK 泳道 C（全程虚拟，不进净值和判断层）
- "/today / 今天的结论 / 从今天开始" → 读 daily/<日>/session.md（`.claude/commands/today.md`）

## 知识层

- 实体画像：store 的 League/Team `profile_notes`（`nutmeg decision-profile`），不靠 chat 记忆。

<!-- RESEARCH INDEX START -->
For league, team, fixture, transfer, availability, cohesion, or correction work,
read `docs/research/INDEX.md` before answering or mutating entity knowledge. Follow
its authority order and supersession rules; do not rely on chat memory as the
knowledge source.
<!-- RESEARCH INDEX END -->

- 结构总图与工程流程：读 `docs/ARCHITECTURE.md`（现役系统：定位、每日时序、判断层与 rubric、出票审票、RSI 与迭代回路、回放 gym、数据对象、全量分析过程、文档地图）。
- 工程背景（历史设计）：`docs/superpowers/specs/2026-08-24-nutmeg-intelligence-os-design.md`；各里程碑证据在 `docs/superpowers/evidence/`。2026-11-23 以前的逐期分析包、复盘与旧引擎记录在 `docs/superpowers/archive/2026-11/claude-memory/`（当时的事实，不是现行规则）。
- 决策本体设计：`docs/superpowers/specs/2026-07-06-decision-ontology-design.md`。

## 历史警戒

2026-07-07 M2 切换删除了旧 tiered/bold/Poisson/worldcup 引擎（40 模块/3 万行）。旧 spec §25-§32、Rules A-J、R1-R28 全部失效——在任何旧文档或记忆里遇到它们，一律忽略，勿据此决策。
