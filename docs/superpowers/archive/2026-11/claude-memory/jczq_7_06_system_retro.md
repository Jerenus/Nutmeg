---
name: jczq-7-06-system-retro
description: 7/06 两周窗口(6/22-7/04)系统级复盘——手工重建记分牌:WC判读71%/淘汰赛80%、唯一conf5失手、had 2/2 vs hhad 3/9、引擎v2 38票1中−82%;三条基础设施断裂(对账pending/反偏置未固化/7-05收尾缺)
metadata: 
  node_type: memory
  type: project
  originSessionId: 51ae7984-9712-4bbe-b53d-2a9908b12dfb
---

2026-07-06 复盘 6/22–7/04 全部判断（数据手工重建，官方 ledger 43/91 pending 不可用）：

**记分牌**：WC 判读层 41 场方向 29/41=71%（小组 65% / 淘汰 80%）；信心校准 conf3 67%、conf4 15/18=83%、conf5 0/1（唯一一次 5 = 087 阿根廷 vs 佛得角 90' 1:1）；判平 3/8（conf4 平 2/3）；意见票 11 张 5 中净 ≈ −¥4 打平，其中 **had 2/2 (+21) vs hhad 3/9 (≈−55)**；引擎 v2 37 天 38 票 1 中（A 1/17、B 0/13、D 0/2、E 0/6）投 525 回 96 = −82%。

**Why（三层发现）**：
1. 基础设施：okooo 结果源 R32 后失效→judge-ledger 43 条永久 pending、意见票 pnl 全 None、tiered review 北京凌晨场永不补结（7/01 082 让胜实中记 None）→主题汰留/hhad 健康门控的 30 腿计数建立在漏计上；对账幂等设计存在但无 D+2 补跑触发。7/04 四条反偏置约束只在 memory，agent 文件(6/21)与 runbook 均未落——"决策不钉死"根因复发。7/05（巴西出局大冷日）SOP §6 收尾整体缺失。
2. 判读逻辑："晋级≠90分钟赢"——R32 有 4/16 场 90' 平，全是铁桶弱旅拖强队；087 自己的 ¥10 让平/让负对冲赢了而 conf5 正路判断错了=认知在、输出规则没跟上。hhad 需要 margin 分布判断而判读层已证明的能力是方向（叠加 [[jczq-hhad-3way-vs-asian-handicap]] +28pp 高估）。"平局收割 0/67"是引擎串票教训，错配到判读层单关（086 判准 1:1 空仓）。7/04 用 EV 语言否决引擎 A 票（A 2/2 中）违反 [[jczq-pure-outcome-odds-as-sentiment]]；7/03 否决 B 是对的→否决权分档限权而非废除。
3. 元层：意见票已长成第二系统（注金 15→40 爬升、玩法漂移）但无 spec/无累计公示；judge spec §2 机制齐备只是没喂数据。

**How to apply**：修结果源+D+2 补结＞改判断逻辑；反偏置四条烤进 agent 文件；淘汰赛 conf5 仅限 90' 方向、强弱悬殊+铁桶场 cap conf4+默认让球双选对冲；意见票默认 had/宽带，hhad 需 DC 单一净胜模态≥35%；判读层平局单关 conf≥4 小额独立记账试运行；A 档否决仅限信息面理由且单独记账。样本警示：conf5 n=1、意见票 n=11，方向性证据，与既有教训同向者优先执行。

**2026-07-06 全部落地（同日实施）**：
1. 对账链修复：reconcile 加 fixture 队名兜底匹配（根因=predictions 从不写 match_id）+ pending 全量补扫 + hhad 票按让球线评分（line 自动查当日 sporttery 快照）+ `nutmeg jczq-judge-reconcile` 维护命令；WC 结果摄取加漏结回扫 + API-Football 改名映射（Czechia→Czech Republic 是捷克两场漏结的根因）；okooo 源本身没坏，纯时序问题。ledger 43 pending→**0**，与手工记分牌逐格一致。
2. 补结改写历史认知：**6/24 引擎 A 票 2/2 中 +¥70 从未被记入**——A 档真实 2/17 回款 201/385（−48%），非 1/17 −70%；意见票全程 16 张 pnl −48。
3. 6/28 字符串 schema 修复（champion_pick/opinion_ticket 结构化，内容未改）+ loader 容错（字符串不再丢整日）。
4. ¥400/期注金框架（用户定）：竞彩日 ¥400 硬顶（引擎不加注，增量给判读层四桶：主方向单关100/双选对冲100/平局试运行40/复选串关60）+ 传统足彩每期 ¥400 复式预算 + zucai-ledger.jsonl 约定；落 CLAUDE.md/AGENTS.md/runbook Phase 5 三处。
5. 判读层硬约束 a-f 落 CLAUDE/AGENTS（conf5 限 90'、had 默认、draw_single 试运行、A-veto 限信息面+a_veto 标记、票面结构化、收尾不可跳过）；反偏置六条烤进 agent 文件本体。
6. 测试 1195 passed（6 failed 全是先前就坏的 test_snapshot_service，与本次无关）；wc/tiered 相关 40/40 绿。

**2026-07-06 第二批（工程审查 + 交付保障）**：
1. 修好 6 个先前就坏的测试：根因=`sample_fixtures` 默认 season 按墙钟推，2026-07-01 翻转到 2026 让硬编码 2025 的断言全过期 → 加 `season=` keyword-only 参数，测试显式传 2025（snapshot ×10 + materialization ×1）。全套 **1204 passed 0 failed**。
2. ruff 清零（1014→0）：修 3 处真错误（含我第一批写的 judge_ledger E501）+ scripts/ 研究脚本存档进 extend-exclude；`.pre-commit-config.yaml` 装本地 ruff+子集测试门（repo 无 remote，pre-commit 才是真守门人，CI 备而不用）。
3. 引入 Claude Code 工具：superpowers 的 `writing-skills`（vendored 到 .agents/skills/）+ 自建项目 `verify` skill（Nutmeg 端到端验证配方：replay/reconcile/tiered-review 各链路）；软链进 .claude/skills。已有 7 个 superpowers 技能（brainstorming/TDD/systematic-debugging 等）走 .agents/skills 软链，不重复引入。
4. **/code-review medium 抓到 2 个真 bug 已修**：① `_API_NAME_FIXES` 方向写反（USA/Türkiye/South Korea 三条是死条目，恰好救不了本要修的漏结）→ 反转为【API别名→种子】+ 加回归测试；② `_coerce_ticket_pick` 未识别标签返回原样 → `_grade_ticket_outcome` 会误判为输 → 加 pick∉{home,draw,away} 则 pending 守卫。附带修 market 大小写容错、去重 `_normalize_team`(复用 apifootball `_normalize`)、简化 replace dance、absent 日补扫。复盘后 ledger 结果不变(29/41、pnl−48、pending 0)。
5. **review 未修的已知取舍**（研究仓可接受）：GROUP_STAGE_END 日期常量下届失效(加注释)；`_hhad_lines_for_day` 与 tiered `_try_load_match_hhad_lines` 三处 sporttery 解析未合并(实测各自正确,合并有风险);string coercion 洗数据 vs 收紧 writer(选前者避免丢日)。

**2026-07-06 第三批（架构重构，docs/jczq-refactor-roadmap.md）**：
- 诊断：仓是"决策考古地层"只加不减；AST 闭包实测活路径只碰 60 模块里 26 个。
- **R1 内核抽取**（已完成）：从 bold_combos(2284) 抽出 jczq_market_kernel(943,数据类+盘口解析+去水+评分+快照I/O)，机械提取行为不变；3 活入口脱离 v1 generator。
- **Tier D2 bold 引擎删除**（已完成）：用户"全停并删除"→ 卸载 3 退役 launchd(daily-bold/bold-review/daily-review，plist 备份) + 删 bold_combos/bold_review/second_leg + 测试 + CLI 命令。净 −1734 行。1051 测试绿 + replay 逐字一致。
- ⚠️ **Tier D3 前提被证伪（关键教训）**：所谓"退役簇"(jczq_daily 2974/conflict/intelligence/debate/review/final_plan_pdf)**深植在 LIVE 客户端工具**——jczq_daily 被 telegram-bot advisor 钉、conflict/intelligence 被 match-brief/analyze 钉、debate 被 jczq_web 钉、final_plan_pdf 被 worldcup PDF 钉、popularity 被 client/popular-matches 钉。删它们=删活功能(产品决策)非清死代码(重构)。**在用户决定退役这些功能前 D3 不执行**。
- 教训：静态 import 闭包有假阳性/假阴性——CLI 懒加载面(R1 漏的快照 I/O)+ `from X import` 方向(importer 检查 bug)都要显式覆盖；删除前必须逐 CLI 命令 + 逐入口实测接线。

关联：[[jczq-7-04-judgment-bias-retro]] [[jczq-mixed-bet-judge-process]] [[jczq-decision-chain-critique]]
