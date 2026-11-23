---
name: JCZQ daily decision SOP
description: Standard operating procedure for reproducing the 2026-05-04 ticket-recommendation flow in fresh sessions
type: reference
originSessionId: 512f43c9-1260-4d66-9ed7-433493b4f482
---
未来在没有上下文的会话里，用户要"今天的方案"时，按这套流程走，能复刻 2026-05-04 那次决策过程。

> **⚠️ 2026-05-18 已退役**：这套 Poisson generator SOP **不再是每日出方案路径**。188 场回测证明预测模型打不赢市场（详见 [[nutmeg_conflict_engine_status]]），用户知情后改用[[jczq_bold_combo_engine]]（娱乐性质大胆串关引擎，`jczq-bold-combos`）。用户说「今天的方案 / 高赔率组合 / 3-4-5 串」→ 走 `uv run nutmeg jczq-bold-combos`，**不要走下面这套**。下文 Rules A-R28 / Poisson SOP 代码保留但默认不调用，仅作历史参考。

> **Canonical 副本**：`/Users/jz71/Projects/Nutmeg/AGENTS.md` 同时也维护这套 SOP（给 Codex CLI、Cursor、Aider 等遵循 AGENTS.md 约定的工具读）。两份内容应保持一致；如果未来更新流程，两边都要改。

## 触发词识别

用户说以下任意一句，立即按本 SOP 执行（**不要让用户自己跑命令或贴 brief**）：
- "今天的 jczq 方案"
- "今天的方案"
- "今天竞彩怎么打"
- "出 5 张票"
- "做今天的投资建议"

执行顺序：你自己跑 Step 1 → 你自己读 brief.md → 按 Step 3 格式输出 5 张票。

## Step 1: 跑每日 brief（一行命令）

```bash
uv run nutmeg jczq-daily-brief --write .nutmeg-data/jczq/daily/$(date +%Y-%m-%d)/brief.md
```

可选参数：
- `--date 2026-05-04` 跑指定日期 live（默认今天）
- `--replay 2026-05-04` 从已存的 `context.json` 回放（不再请求 Sporttery）
- 不带 `--write` 直接打到 stdout

输出 1 份 ~100 行的结构化 Markdown，包含：
1. 全天可售场次 + 角色 / 桶标记（强胆 / 舒服盘 / draw_friendly）
2. 每场 vig-normalized implied probabilities + 联赛先验 EV gap
3. 桶分布计数（决定 cluster 票是否触发）
4. **Poisson 模型筛出的 edge ≥ +5% 腿**（按 edge 排序）
5. 系统 generator 自动生成的全部票 + 标注 Poisson 强烈反对（≤ -20%）的腿
6. 给 Claude 的提示模板

## Step 2: 把 brief 贴给 Claude，附上指令

打开 brief.md，整段贴进对话，然后说：

> 用 Nutmeg 改造版的 jczq 系统对今天进行投资建议：
> 1. 跟 Poisson +EV 腿走，不要采纳 generator 自动票里被 Poisson 强烈反对的腿；
> 2. 出 4 张票：稳健底仓 / 主方案 / 反大众 / 极限娱乐（C Poisson 单核已被 R28 退役，不要重建）；
> 3. 主方案优先用让球腿托底 + draw_friendly 平局腿放杠杆；
> 4. 半全场 hafu 全面下架（R27，含 extreme）；
> 5. 给注金分配（小注娱乐预算 100 元假设）+ 标注最看好那张。

## Step 3: Claude 应该输出的格式（R28 后，4/5 张票）

- A 稳健底仓（~2-4 倍）：had/hhad **strictly > 1.40**（Rule B 禁 1.24/1.34 强胆）；优先 hhad 让球 cover（5/13-5/15 连续 3 天救场）
- B 主方案（~30-150 倍）：mid had + 让球 + 中段 ttg；标 ⚠coinflip 的场不要 had（Rule E）
- D 反大众盘口（~80-200 倍）：ttg + 让平 跨 draw_friendly 场
- E 极限娱乐（~1000-100000 倍）：比分组合，小注（R27 后无 hafu）

**C Poisson 单核已被 R28 退役**（5/01-5/15 整票 1/11 天、leg-hit 12.5%、realized -47.7%）——不要重建。brief 第 4 节 edge ≥ +15% 的腿只作分析证据，分配进 B/D 的腿。详见 [[jczq_5_16_review_landed_rules]]。

注金按 100 元预算：**35 / 35 / 20 / 10**（A/B/D/E）。

## Rules A-O（已落库到 generator + brief + diagnostics，不需要 Claude 自己加）

| 规则 | 触发 | 行为 |
|---|---|---|
| **A**（poisson_solo 票 R28 退役 5/16） | brief 第 4 节有 leg edge ≥ +15% | 不再单独成票；alpha 腿只作分析证据，分配进 B/D |
| **B** had ≤ 1.50 禁（5/07 上调） | 任何 had 腿 ≤ 1.50 | 不进 stable_base / main / poisson_solo |
| **C** 高波动联赛 | 联赛近期 ttg 中位数 ≥ 2.7（≥ 4 样本） | ttg ≤ 2 球 score -0.5；brief 标 ⚠hi-vol |
| **D** HHAD 让球线 | hhad 腿无 goal_line | 全部跳过；brief 第 1 节加让球线列 |
| **E** 三方匀盘 | vig > 12.5% AND implied 极差 < 10pp | 该场 had 全跳；brief 标 ⚠coinflip |
| **F** 烧场球队 | 上次复盘 reuse_guard.burned_teams | 涉及球队 score -0.5 |
| **H** hafu 永久下架 | 4 天回测 hafu 0/9 命中 | hafu 仅 extreme 票保留，其他票全部替换为 ttg/hhad |
| **I-1** 高赔 had 需 EV | had 赔率 ≥ 5.0 | Poisson edge < +5% 时拒选（inspiration 不选傻冷） |
| **I-2** 反大众反对腿 | contrarian 票任一腿 | Poisson edge ≤ -15% 时拒选 |
| **J** crs 必须模型支持 | extreme 票的 crs 腿 | Poisson edge ≥ -10%，否则不出该腿 |
| **L** 同场叙事去重（软） | 同一场被 ≥3 张票押同方向 | brief 警示，人工/Claude 裁决时降到 ≤ 2 张 |
| **M** 舒服盘 had 负禁（软） | 舒服盘场 + had 负腿 | 不允许 had 负；只允许 had 平 / hhad / ttg / draw_friendly |
| **O** 同场玩法合法性（5/07 落库） | 单票内同一 match 出现 ≥ 2 个不同 pool | **国家体彩规则禁混合过关**；`check_same_match_pool_legality` 阻断 |
| **R17** poisson_solo 低进球叙事崩塌（5/12 落库） | 2 腿全 low_goals (ttg 0/1/2球 OR crs 0:0/0:1/1:0) AND 任一 expected_goals ≥ 2.3 | 收缩到 1 腿，keep highest Poisson edge |
| **R18** extreme low_goals crs 多样性（5/12 落库） | extreme 内 ≥ 2 个 crs 腿 ∈ {0:0,0:1,1:0} | 只保留 edge 最强；其余砍掉 |
| **R19** hhad 让平 Poisson 一致性（5/12 落库） | contrarian/main 选 hhad 让平 + Poisson edge < -5% | 拒选；draw_friendly 桶 ≠ Poisson verdict |
| **R20** stable_base had 质量门（5/12 落库） | stable_base had 1.50-1.70 favorite + Poisson edge ≤ -10% | 拒选；与 Rule J / R12 同档 |
| **R21** main had 质量门（5/13 落库） | main had 腿 Poisson edge ≤ -10% | 拒选；R20 扩展到 main slot |
| **R22** hi-vol crs 低进球（5/14 落库） | hi-vol 联赛（HIGH_VOL_LEAGUE_OVERRIDE 或 ttg 中位数 ≥ 2.7）crs 0:0/0:1/1:0 | 不进 poisson_solo；hi-vol+coinflip 双标场任何 intent 都拒 |
| **R23** crs 0:0 全局 +25% 阈值（5/14 落库） | crs 0:0 alpha 进 poisson_solo | 需 edge ≥ +25%（其他 pick 仍 +15%） |
| **R24** Poisson 单核连失冷却（5/14 落库） | 最近 3 天 poisson_solo 全 miss | 下一次 poisson_solo 硬限 1 腿，brief 显示 cooling-off |
| **R25** 法甲 ttg/crs 残差 bias（5/14 落库） | 联赛 ≥ 5 ttg/crs 样本平均残差 > 0 | 该联赛所有 ttg/crs leg edge -0.10 |
| **R26** crs 退出 poisson_solo（5/15 落库） | crs 池 PoissonEdgeEntry | crs 不进 poisson_solo，仅 inspiration/extreme 可用 |
| **R27** hafu 全面下架（5/15 落库） | 任何 hafu 腿 | 全票位移除，含 extreme（升级 Rule H）|
| **R28** poisson_solo 整票退役（5/16 落库） | generator 装配阶段 poisson_solo plan | 从输出列表剔除；C 单核票不再产出；`RULE_R28_RETIRE_POISSON_SOLO` |

## Hybrid 裁决流程约束（5/14 SOP 更新）

**hi-vol + coinflip 双标场，Claude "跳过" 立场权重 ≥ Codex "兑现 alpha" 立场。**

Why: 5/12 法甲 006 hi-vol crs 0:0 +16.3% Codex 主张兑现 → 实际 5 球 miss；5/13 西甲 004 hi-vol+coinflip crs 0:0 +28.6% Codex 主张兑现 → 实际 2:0 miss → Hybrid 多输 15 元。

How to apply: debate 阶段若 Claude 立场是"跳过 hi-vol 双标场低进球"且 Codex 立场是"小仓兑现 alpha"，**默认采 Claude 立场**，不需要 codex 二次建议加权。R22 已在代码层 hard-reject hi-vol+coinflip crs 低进球，但单 hi-vol（无 coinflip）仍依赖人工裁决——这条 SOP 约束兜底。

**Rule O 来源**：国家体育总局《竞彩"自由过关"上线了！》https://www.sport.gov.cn/n20001280/n20745751/n20767297/c21177108/content.html

**Rule O 修复历史**：5/07 早期 Claude 设计 Rule A v2 "crs+同场支撑配对" 直接违反 Rule O。修订后 Rule A v2 v3 强制跨场。手工配票/debate 阶段必须用 `check_same_match_pool_legality` 验证 final-plan。

只有当 brief 没显示对应警示标记，但你眼见的数据明显该触发时才"手动"加；否则照 brief 的输出走就够。

## Step 4: 复盘（次日早 8 点 launchd 自动跑或手动）

```bash
uv run python -m nutmeg.interfaces.cli jczq-daily-review --date yesterday --output-dir .nutmeg-data/jczq
```

复盘自动更新 `.nutmeg-data/jczq/memory/strategy-memory.json` 的：
- `pattern_buckets`（league × role × pool EV-weighted）
- `oracle_learnings`（每场实际开奖结果）
- `decision_policy`（执行规则自动调权）

第二天 generator 会自动读取这些信号做 bias_fn 加权。

## 数据核实纪律（2026-05-06 嘴算 bug 后强制）

任何关于 EV / edge / 命中率 / 相关性的判断**必须**来自代码或 brief，**不可嘴算**。

5/06 教训：嘴算 007 ttg 4球 edge ≈ -40%；实际 -16.4%（差 24pp）。

强制工具（按场景使用）：
- 想要 2 串 1 候选 → `uv run nutmeg jczq-second-leg --date today --auto`
- 想核对 edge → `compute_poisson_edges + poisson_edge_index`
- 想看叙事/集中度 → brief Section 7（自动出）
- 想看 Kelly 建议 → brief Section 7c（自动出）

## 关键模型局限（让 Claude 注意）

1. **Poisson 模型只覆盖 had / ttg / crs / hafu**，hhad 让球盘是单独定价，不在 Poisson 输出里
2. **Poisson edge ≤ -15% 的腿不一定是"反对"**，因为 12-13% 是正常 vig；只有 edge ≤ -20% 才是模型主动反对
3. **桶门槛：强胆 ≥ 3 → upset_cluster 触发；舒服盘 ≥ 3 → draw_cluster 触发**。今天少于 3 个时这两张票不出现
4. **`pattern_buckets` 至少需要 7-14 天复盘样本**才能给出可信偏向；初期生成的 brief 主要靠 Poisson + EV gap，memory bias 信号弱

## 当前 generator 还没接入的能力（Brief 也不会显示）

- 多次 Sporttery 拉取的 odds drift 信号（`OddsDriftStore` 已实现但需 launchd 配置）
- 多源欧赔 cross-check（`EuropeanOddsReferenceProvider` 需 API 凭据）
- LLM-augmented 复盘叙述（`Completer` 接口已留，需接 Portkey）
- soccerdata Elo / form baseline（接口已开但需手动填充 `LeaguePriorBaseline.overrides`）

## 2026-05-06 落库改动（SOP 优化 7 项）

7 项 SOP 优化全部落库：
1. 强制数据核对纪律（AGENTS.md Step 2.4）
2. brief Section 7a 叙事多样性矩阵
3. brief Section 7b 跨票场次集中度（>40% 警告）
4. `nutmeg jczq-second-leg` (CLI 命令；模块 `nutmeg/services/jczq_second_leg.py`) — 串关候选自动过滤反向腿
5. `nutmeg/services/jczq_debate.py` 重写为语义对齐（按 match/pool/pick 三元组）
6. brief Section 7c Poisson 单核 Kelly 建议
7. brief Section 5b 规则误伤的 +EV 候选 surface

新增模块：`nutmeg/services/jczq_diagnostics.py`（4 个纯函数 + 4 个 dataclass）
新增 CLI 命令：`nutmeg jczq-second-leg`（2026-05-15 从 scripts/ 迁到 `nutmeg/services/jczq_second_leg.py`）
新增测试：`tests/test_jczq_diagnostics.py`（15 个）+ 2 个 debate semantic 测试
全套 548 测试全 GREEN。

## 2026-05-05 落库改动（Rules A-F）

- 新文件：`tests/test_jczq_daily_iteration_rules.py`（11 个回归测试）
- 改动文件：`nutmeg/services/jczq_daily.py` (+poisson_solo, +Rule B 阈值, +burned_teams bias)
- 改动文件：`nutmeg/services/jczq_intelligence.py` (+is_three_way_coinflip, +is_high_volatility_league, +compute_poisson_edges, +select_top_legs 新参数)
- 改动文件：`nutmeg/services/jczq_strategy_memory.py` (+compute_league_ttg_volatility, +recently_burned_teams, +burned_teams 入库)
- 改动文件：`nutmeg/services/jczq_brief.py`（盘面表加 3 列：让球线/coinflip/hi-vol；指令模板更新；2026-05-15 从 scripts/ 迁入 CLI）
- 验证：5/04 数据 replay → 新 inspiration 4/4 全中（92x），Poisson 单核 1/2（007 0:0 命中 20x）
