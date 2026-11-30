---
name: jczq-decision-chain-critique
description: 2026-06-04 决策链结构性复盘——根因在 agent 编排层 + 拟订单一入口 jczq-today
metadata: 
  node_type: memory
  type: project
  originSessionId: 4e0752bc-c1d9-427b-80bf-9da08dfeff20
---

2026-06-04 用户要求"重新思考整个决策链结构/逻辑/想象力/异常捕捉，以及为什么 GPT 和 Claude 跑同一任务路径不一致"。完整批判写在 `docs/jczq-decision-chain-critique.md`。

**核心诊断（grounded，非快照）：**
- live 引擎 `jczq-tiered`（§25-§31，A/B/D/E）100% 确定性、无 LLM 调用，自己 `render_tiered_plan` 出 md。
- 但 `jczq-daily-brief`（喂 LLM 用）整个建在**退役 v1 generator** 上：§5 渲染 generator 死票、§4 Poisson 带 R25/F2/F3 偏差、§6 用**死规则书 Rule A-J** 指令。R1-R28/F1-F4 住在 `jczq_daily.py`(85)/`jczq_intelligence.py`/`jczq_strategy_memory.py`——退役 generator 栈。
- **真正根因（工作流澄清后）**：用户工作流 = launchd 定时 + 手动让 agent 跑任务。"任务"是一句自然语言，每个 agent 自己即兴编排（读哪些 memory、跑哪个 CLI、信哪份 Poisson）。**没有钉死的确定性入口** → GPT 和 Claude 各猜各的 → 路径分叉。连 memory 自己都在 bold-combos↔tiered 之间含糊。

**已与用户达成的方向（待执行）：**
1. **目标函数按档分配**（不是全局一个）：A=唯一可能有 edge 的桶(只追 §29 gap + §28 R25 两个结构假设)；B/D/E=方差塑形/娱乐零 edge 假装；brief/debate 全套=决策卫生+盘面阅读记录。用户选"混合/还没想清"，倾向这个分档解。
2. **大裁剪**（用户已选）：拆三层——generator 下注输出(死,归档) / 分析底座(热度+Poisson+EV,保留,用户偶尔参考) / brief §6 Rule A-J(重写)。注意死层不能干净切，brief 骑在它上面。
3. **单一确定性入口** `nutmeg jczq-today`（暂名）+ 一份所有 agent 共读的钉死指令（CLAUDE.md/AGENTS.md）+ 结构化裁量面 schema。这是"系统性"的真正杠杆——不是更多规则。

**最深矛盾**：§0 承认无 edge/娱乐，R1-R28 却假装抓 edge → 系统既不敢当纯娱乐又不可能真有 edge。

**2026-06-04 已落地（spec §32）**：用户拍板 tiered 是真身、B/D/E 认零 edge。已建：
- `nutmeg/services/jczq_today.py`：`classify_heat`（硬热≤1.50/软热1.55-2.10/coinflip）+ `derive_judgment_questions`（有界：A空/全空/B退化/软热腿仅出现在票中才问）+ `render_today_packet`（钉死指令头 + §A 嵌 render_tiered_plan + §B 热度表&raw Poisson +EV + §C 裁量 schema）。
- CLI `nutmeg jczq-today`（jczq.py），落 `daily/<date>/today-packet.md`，replay 不覆盖。**这是 agent 跑每日 jczq 任务唯一该跑的命令。**
- `CLAUDE.md`（新）+ `AGENTS.md`（重写 SOP 段、旧 generator SOP/Rules 打 DEPRECATED 横幅）：同一份钉死指令两副本，Claude 读前者 GPT 读后者。
- 20 新测试 tests/test_jczq_today.py 全绿；2026-05-30 真快照 e2e 验证（软热问 002/014/015，未进票的 006/008 不问）。
- 测试受限：CLI 外壳因环境缺 duckdb 无法 import，用服务层 e2e 验证。

**§33 大裁剪（2026-06-04，落点=生产解耦，未物理删除）**：
- 用户决定"停在生产解耦"——**不**物理删 generator（物理删需重建 live 引擎的测试夹具 FakeProvider，blast radius 太大）。
- **已完成**：① 生产代码 100% 与死 generator 解耦——3 承重符号搬到 live 家：`OkoooJczqResultProvider`→新 `jczq_results.py`（tiered/bold_review 改指向）、`check_same_match_pool_legality`+`SameMatchPoolViolation`→新 `jczq_legality.py`（parlay 测试改指向）、`matches_from_context`→`domain/jczq_daily.py`（conflict_bridge 改指向，弃用 `_report_from_dict`）。② 死模块（jczq_daily/jczq_brief）加 DEPRECATED 模块横幅、v1 banner 指向 jczq-today、framework.md 标 legacy。③ 全套 jczq+cli 测试绿（duckdb 本会话 pip 装上了）。
- **死模块现状**：jczq_daily/intelligence/strategy_memory/diagnostics/brief/review/replay/second_leg/baseline 保留为已标 DEPRECATED 的叶子（仅死 CLI 命令 + 测试夹具引用），生产不碰。
- **jczq-today 双写**：落盘同时写 today-packet.md + tiered-plan.md，使其可作唯一每日 launchd 任务而 tiered-review 不变。
- **launchd（用户选"全整合 jczq-today"）**：已建 `~/Library/LaunchAgents/com.nutmeg.jczq.daily-today.plist`（12:00 跑 jczq-today）。待用户在自己会话跑 launchctl：卸载 daily-bold/daily-tiered/daily-review-8am/bold-review-8am，load daily-today，留 tiered-review-8am。
- 若以后想真物理删：需先把 FakeProvider/fake_daily_payload 提到 tests/jczq_fixtures.py 解耦 3 个 live 测试（cli/conflict/service），再删 ~10 模块 + ~9 测试 + 死命令。

**§34 反面引擎（2026-06-07，解决 critique §4「想象力不足」/缺大胆度）**：
- 缘由：用户质疑不稳定场给不出犀利反面。06-06 实证——鹿岛vs神户 pick'em，旧系统/我选"平"，实际**神户客 5-0**；犀利反面（神户客胜@2.92）被结构性错过。根因=A 档 had≤1.65 焊死对混战撤退、D 档被 churn 阉割只能当零 edge 小注。
- 落地：`nutmeg/services/jczq_contrarian.py`（`compute_contrarian_reads`，11 测试）+ 并进 `render_today_packet`（§D，后被 §35 雷达取代为多视角）+ 独立 CLI `nutmeg jczq-radar`（§35 升级后显示完整 5 透镜雷达，原 jczq-contrarian 改名）。
- 三信号（确定性不嘴算）：触发器=**euro_inflated**（体彩 de-vig implied 热门 − 欧赔 fair ≥0.05=灌水，§29 反向）/ **pickem**（主客 implied 差<0.12）；**soft_fav**(1.55-2.10)仅信心加成不触发（否则糊成 monochrome——demo 教训）。信心 强/中/弱反。
- 06-06 回放 §D 唯一喊「201 站客胜」=神户 5-0 命中。定位=**读盘视角、非 edge/非概率**。

**§35 机会雷达底座（2026-06-07，"持续增强多样性/创造力"的可扩展结构）**：
- 用户要"持续增强多元化/创造力、挖不被注意的机会、作未来决策底座"。洞察：系统**已算却没用上**的信号还有 drift/dispersion/大小球价值。
- 落地：`nutmeg/services/jczq_opportunity.py`——统一 `Opportunity` + 透镜注册表 `LENSES`（**加透镜=追加一行 (名,函数)**=扩展点）+ `scan_opportunities`/`render_opportunity_radar`。10 测试。
- 透镜：**反面**(§34 适配) + **异动**(新：欧赔 opening→live de-vig 移动≥0.04=steam/sharp money + 体彩 lag≥0.04=价值窗口)。**跨透镜共振**：同场≥2 透镜指同边→🔆头条。
- §D 从单一"反面视角"升级为「**机会雷达（多视角）**」，`render_today_packet` 接 radar。后续可挂：dispersion/大小球/平局价值/R25 联赛偏差（不动调用点）。
- 这是**底座**不是规则：未来加创造性视角只需注册一个透镜函数。
- **第 3 透镜（2026-06-07）：大小球价值**——体彩 ttg 聚合到欧赔大小球线比 P(over)，|欧赔−体彩|≥0.06→价值在大球/小球（全新进球维度、与胜平负正交）。
- **第 4 透镜（2026-06-07）：平局价值**——欧赔 P(平) − 体彩 P(平) ≥0.05→体彩低估平局（散户不爱押平的系统性偏差）；专扫平局即使热门不虚也发现平价值。
- **第 5 透镜 + 收敛（2026-06-07）：分歧盘**——~29 家书商分歧。⚠️绝对阈值实测标 11/15=噪声，改**相对 top-2**（≥max(0.13,中位×1.3)、最软≤2 场）→ 0-2 场。pick=谨慎(警示非方向)。**主动收敛在 5 透镜封顶、停止再加**（反 R1-R28 churn）。实证价值排序：大小球/反面/异动=好轨道，平局=边际，分歧=警示层。**流程教训：新透镜先跑真盘看 fire-rate 再 commit**（分歧若早跑真盘就不会先 ship 噪声）。21 测试。雷达 5 透镜=反面/异动/大小球/平局/分歧。
- **launchd 全迁移（2026-06-07，用户要"不再沿用老的"）**：已 launchctl unload daily-bold/daily-tiered/daily-review-8am/bold-review-8am，load daily-today；现自动化只剩 `daily-today`(12:00 jczq-today)+`tiered-review-8am`。老命令仅手动可跑。老 plist 文件仍在 ~/Library/LaunchAgents 但已 unload（可手动 rm）。

- **06-07 复盘驱动迭代（2026-06-08，§35.8）**：4 友谊赛复盘。**修**分歧透镜=绝对离散→热门路 CV（哥伦比亚 1.15 假 71%→真 17%，确定性 bug、赛前已预判、赛后证实误报）。**不动**：大小球 0/2=单日噪声不杀；A 让球-1 cover 又败（克罗地亚赢 1 球=让平，06-04/06-06/06-07 重复模式但改 A=churn，只 track 不改）。自评：我 §C"希腊胜"错（意大利赢）、但预判"克罗地亚-1 软肋"中。**示范：复盘只修确定性 bug、不在单日结果上 churn 引擎选腿。**

关联 [[jczq_5_25_tiered_v2_landed]] [[jczq_5_30_calibration_landed]] [[jczq_advice_style]] [[jczq_bold_combo_engine]]
