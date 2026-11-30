---
name: jczq-bold-combo-engine
description: 娱乐性质大胆串关引擎 — 2026-05-18 落地，已取代冲突引擎成为每日出方案路径
metadata: 
  node_type: memory
  type: project
  originSessionId: ba6d944f-5778-4019-88d6-49745c9eb97a
---

2026-05-18 落地的**大胆组合引擎**（`nutmeg/services/jczq_bold_combos.py`，CLI `jczq-bold-combos`）。预测模型路线已证伪后（见 [[nutmeg_conflict_engine_status]] 的 188 场回测：模型 46.8% 打不赢市场 56.4%），用户**知情后选择 B** —— 一个不预测胜负、无 edge、长期负期望的**娱乐工具**。

**它做什么（5/18 多市场扩展后）**：四市场 —— 胜平负/让球/总进球/比分。吃完整体彩盘（Sporttery `getMatchCalculatorV1`，无配额，存日级快照 `daily/<date>/sporttery_markets.json` 供 replay）+ 国际欧赔（胜平负）+ 国际大小球（总进球外部参照，`collect_bold_odds`）。每场每市场算大胆分 → 跨市场候选腿池 → 3/4/5 串（每场≤1 腿守 Rule O）+ 1 张胜平负稳健底仓。胜平负用 5 信号（冲突/反直觉/热度/漂移/离散）；让球/比分用**盘口内部一致性冲突**（体彩比分盘聚合 vs 自己的胜平负/总进球盘，`jczq_bold_markets.py`）+ 长尾 + 热度；总进球另加大小球外部冲突。各市场活跃信号数不同，大胆分**按市场归一化**。**不 import 任何预测模型。**

**三条焊死硬约束（测试断言）**：① 每个输出顶部 `HARD_LABEL = "🎲 娱乐性质 · 非 edge · 长期约 −13% 抽水期望 · 仅用娱乐预算下注"`；② 输出禁含 `胜率/edge/+EV/正期望/推荐下注/重仓`；③ 引擎不 import `dixon_coles`/`ValueBoardService`/`nutmeg.models`。

**跑法**：`uv run nutmeg jczq-bold-combos --date today`（live：抓 Sporttery 完整盘 + 500.com 国际赔率 + 存快照）或 `--replay YYYY-MM-DD`（读快照；无快照退回 v1 context.json 胜平负-only）。加 `--dispatch-telegram --no-dry-run` 推送到 Telegram。

**每日自动流（5/19 起，全自动管线）**：launchd `com.nutmeg.jczq.daily-bold` 每天 12:00 跑 `jczq-bold-combos --date today --dispatch-telegram --no-dry-run` 出方案+推 Telegram；`com.nutmeg.jczq.bold-review-8am` 次日 08:00 跑 `jczq-bold-review`（§16）复盘昨日 bold 票+推 Telegram。老 `daily-review-8am` 已 unload。bold 引擎正式成为每日自动出方案+复盘路径（之前只是意图，自动化层 5/07–5/18 一直空着）。

**§16 bold 自动复盘**：`jczq-bold-review`（模块 `nutmeg/services/jczq_bold_review.py`）用 §14 快照复现票面、对 okooo 赛果按 `pick_label` 定级，append-only `bold-review-history.json` 出累计趋势 + 主题对照；待定腿不进命中率分母；🎲 诚实框架、不回写引擎权重（复盘不调参）。详见 [[jczq_5_18_review_landed]]。

**5/18 四轮修订（spec §10–§13，全已落地、测试绿）**：§10 返奖封顶感知（竞彩单票封顶 500 万、`JCZQ_PAYOUT_CAP_YUAN`；超封顶票诚实标注）+ 单票同市场 ≤2 腿；§11 无胜平负的场不再整场丢弃（让球/总进球/比分任一盘有报价即加载）+ 跨票集中度（多样性惩罚贪心选票 + 🟦 集中度提示 + 留空提示）；§12 候选池市场均衡 `_balanced_pool`（任一市场最多占池 `pool_n//2`，根治比分腿结构性垄断 → 大胆票稳定跨市场混搭）；§13 **切合实际的目标赔率**：大胆票瞄准 80-400×（3串1，`TARGET_ODDS_3FOLD_LOW/HIGH`，按 fold 缩放），单腿赔率限 `[3,9]×`（`LEG_ODDS_MIN/MAX`，腿是冷门不是 freak），组合按 `_band_fit × 大胆分` 排序而非最大赔率 —— 不再产 9万×–千万× 的彩票式 moonshot。GPT 当日 `debate/gpt-analysis.md` 对比触发了 §11/§12，§13 因用户指出赔率不切实际；GPT 方案本身跑在已退役 Poisson 栈上不采纳。

**5/19 续修订（spec §14–§15，5/18 回测触发，已落地测试绿）**：§14 **欧赔快照可复现** —— `run_bold_combos_multimarket` 的 replay 分支从不抓欧赔也不快照，回放恒 chaos=0 跛脚（5 信号只剩 heat+contrarian）；新增 `persist/load_bold_odds_snapshot`（`daily/<date>/bold_odds.json`）让 `--replay` 完整复现，缺快照（5/18 及更早）优雅降级体彩-only。§15 **主题剧本票** —— `bold_combos` 改一票一主题：组合按腿构成归类成 5 个剧本原型（平局收割/冷门比分梦/黑马让球/进球狂欢/全市场混搭），Phase A 每主题取最高分一张 + Phase B 多样性补足；票头带主题名、票下 `> 剧本：…` 叙事行；移除 `_fold_weights`（chaos→fold 硬配额退役，chaos 仍驱动候选池大小）。详见 [[jczq_5_18_review_landed]]。

**Why**：用户的竞彩娱乐要的是想象力 + 对自己诚实，不是伪 edge。

**How to apply**：用户说「今天的 jczq 方案 / 高赔率组合 / 3-4-5 串」→ 走 `jczq-bold-combos`，不再走 Poisson generator SOP（[[jczq_daily_decision_sop]] 那套整体退役、代码保留不调用）。复用 `jczq_final_plan_pdf.py` 出 PDF + Telegram 推送时，胜率/EV 列显示「—」，不得编造。
