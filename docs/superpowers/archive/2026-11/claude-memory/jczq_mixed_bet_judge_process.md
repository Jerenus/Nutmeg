---
name: jczq-mixed-bet-judge-process
description: JCZQ 评判员深研决策流程已固化为可复制 runbook + jczq-match-analyst agent + CLAUDE/AGENTS 默认入口（2026-06-21）
metadata: 
  node_type: memory
  type: project
  originSessionId: 28fc1ce6-b89e-4c72-8679-5dcb5f8e4516
---

2026-06-21（西/沙·比/伊·乌/佛·新/埃 四场 MD2）全程边做边纠错，把"深度研究+混合投注组合"的评判员/创作层固化成可复制流程，**世界杯窗口或用户要深度分析/混合组合/高赔/X串/审核方案时默认进入**（叠加在引擎 SOP §6(b) 之上，引擎 §A 仍勿改腿）。

**落地三件**：
- `docs/jczq-mixed-bet-judge-process.md` — 七阶段 runbook（盘口底座→逐场深研→五玩法判断→失败教训+人性→组合→对抗验证→PDF）。
- `.claude/agents/jczq-match-analyst.md` — 可并行的逐场深研 agent（实力/战术/状态/战意/玩法判断五件套，web）。
- `CLAUDE.md` + `AGENTS.md` SOP 新增第 7 条（默认入口，两副本已同步）。

**核心原则（今天沉淀）**：
0. **思考驱动（最重要）**：整条链路由**主循环最新 Claude 实时推理**（反复挑战→挖最弱腿取证→诚实纠错→重判），**不是跑一遍固定脚本**；脚本/工具/agent 只做"取现有数据+采外部信息+确定性算术(禁嘴算)"三件支撑，判断永不烤进脚本；`jczq-match-analyst` 用 `model: opus`（judgment-heavy 不降智）。用户每次追问都触发一轮新的实时校正。
1. **状态(condition) ≠ 战意(will)**，常方向相反、分开判（政治伤伊朗状态却点燃战意；旅行累新西兰鲜活埃及）。铁桶有效性靠集体意志=战意比状态更决定能否守住。
2. **换玩法逆转**：同场不同玩法表达不同剧本，选最贴模态的（强队小胜→胜平负/让平；晚破铁桶→半全场半平/全胜；低进球→总进球小；胜负掷硬币→改赌总进球）。
3. **失败教训（硬数据，截至 2026-06-30 更新）**：大胆/高赔串整票 **0/124 全输**（原 0/38）；腿级 had 15% > hhad 12%(让平为主) > crs 5%(命中是1-1闷平) > **ttg 0/11**、胜平负冷门 0/23 死亡陷阱。"3 条冷腿堆 100x+"必死。
4. **人性/盘口=大众心理镜子**：value 在大众偏好反面（大众高估大胜/打穿/大球/漂亮比分/弱队爆冷）。
5. 命中优先、腿越少越好、留对冲票；**每腿押"模态"不押"隔壁"**（组合审核必查）；空仓永远合法、高赔=高方差小额。
6. 诚实纠错：挖弱腿、改判说清"什么变了"、别浅层 flip-flop。
7. **评判员单关出票纪律（06-30/07-01 实证）**：只在**基本面错配的真 value 点**出单关，热门"让胜(-1)"仅当**对手防线塌了**才押。06-30 078 法国-1让胜@1.60（瑞典 Hien 报销/13场无零封）✅**命中(判读层首胜)**；07-01 英/美-1让胜都是**净胜边缘掷硬币(49%/44%、市场隐含更高=负价值)**→**判读层空仓(opinion_ticket=null)**，别为凑票押掷硬币。区分"赢球概率高"≠"净胜2+高"（常差~25pp）。

**复用资产**：体彩子盘 `SportteryJczqCalculatorProvider().fetch()`(WAF-aware)；去水 fair `bold_odds.json`；失败教训腿级 `bold-review.json` 的 `bold_tickets[].legs[]`；手机 PDF reportlab+NutmegCJK 112mm 窄竖版；推送 `TelegramBotClient.send_document`(env NUTMEG_TELEGRAM_BOT_TOKEN/ALLOWED_CHAT_IDS)。

关联 [[wc2026_worldcup_layer]] [[jczq_decision_chain_critique]]，迭代自 `docs/jczq-decision-skeleton.md`（仅引擎层）。
