---
name: JCZQ daily generator architecture flaws
description: Original audit and what's been fixed; remaining gaps as of 2026-05-05
type: project
originSessionId: 512f43c9-1260-4d66-9ed7-433493b4f482
---
原始问题（基于 5/01-5/03 数据 + audit）→ 修复状态（截至 2026-05-05）：

1. ~~`_search_plan` 用 `matches[:4]` 截断~~ — **已修**：现走 `select_top_legs` 全场扫描
2. **完全没有真实足球数据输入** — 仍未修，但 Poisson 模型 + EV gap 大幅改善了赔率内部信号
3. ~~决策函数是赔率启发式~~ — **已修**：`evaluate_leg` 用 EV gap + log_odds + diversity score
4. ~~同场被多张票共用~~ — **已修**：`_apply_portfolio_decorrelation` 跨 opportunity 票同场最多 1 次
5. ~~`_apply_comfort_risk_protection` 污染 main~~ — **已修**：`draw_cluster` / `upset_cluster` 独立票
6. ~~strategy memory 只累加 hits/misses~~ — **已修**：v2 schema 加 `pattern_buckets`（league × role × pool EV）+ `oracle_learnings` + `decision_policy`，generator 通过 `_active_bias_fn` 真消费
7. **没有 odds drift / steam tracking** — `OddsDriftStore` 已实现但需 launchd 配置
8. **没有 closing-line 跨源 cross-check** — `EuropeanOddsReferenceProvider` 待接 API

## 2026-05-05 又加的 6 条 Rule（A-F）

来自 5/04 复盘：用户的"完全出乎意料"其实是 generator 的票面结构没把 Poisson 信号端出来（007 0:0 +21.6% edge 命中 20x，但被埋在 contrarian 让平里）。

| Rule | 触发 | 行为 | 文件 |
|---|---|---|---|
| A | Poisson edge ≥ +15% | 自动出 `poisson_solo` 1-2 腿票 | jczq_daily.py:_build_poisson_solo_plan |
| B | had ≤ 1.40 | stable_base/main/poisson_solo 全部禁 | jczq_daily.py:HAD_BANKER_FLOOR |
| C | 联赛 ttg 中位数 ≥ 2.7 | ttg ≤ 2 球 score -0.5 | jczq_intelligence.py:HIGH_VOLATILITY_TTG_MEDIAN |
| D | hhad 缺 goal_line | select_top_legs 跳过 | jczq_intelligence.py:require_hhad_handicap |
| E | vig > 12.5% AND implied 极差 < 10pp | 该场 had 全跳 | jczq_intelligence.py:COINFLIP_* |
| F | 上次 reuse_guard.burned_teams | 涉及球队 score -0.5 | jczq_daily.py:BURNED_TEAM_BIAS |

**剩余真缺口**（2026-05-05 还没动）：
- 无 xG / form / 伤停 / 天气 真实足球数据输入（#2 老问题）
- 无 odds drift（#7）
- 无跨源 closing line（#8）
- LLM 复盘叙述（Completer 接口空）
- Poisson 不覆盖 hhad（让球盘需要在 score grid 上加让球数后聚合）
