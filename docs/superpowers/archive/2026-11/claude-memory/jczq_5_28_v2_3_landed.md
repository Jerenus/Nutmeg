---
name: jczq-5-28-v2-3-landed
description: 5/27 三版本全军覆没复盘后落地 v2.3 五条规则（D Poisson edge ≤-0.15 / 强胆 hhad 反方向 / ttg 池空警示 / by_version 分组 / 让 -1 shadow）
metadata: 
  node_type: memory
  type: project
  originSessionId: b7b8c4de-6603-4673-ad40-0d969b56a40a
---

## 触发事件（2026-05-28）

5/27 是 v2.2 首日完整 loop。已结算 3/7 场（001/002 都 1:0、003 0:1），三个版本全军覆没：

- **v2.2 自动票** B 3 串 @71.40 全 hhad+had / D 3 串 @129.03。腿 0/3 graded 命中，B+D 都死
- **Claude finalize** B 3 串 @18.62 / D @62.77。1/2 graded 腿命中（003 让负 ✅）
- **GPT 立场** A 2 串 @3.19 全 hhad 让负预启用 §25.4 → 0/2 全错，E 已死

诊断（4 条结构性 + 1 条数据卫生）：

1. v2.2 D 选了 002 让胜（GPT direct Poisson edge = -22% 硬证据）— D 候选层完全没 edge 检查
2. v2.2 B 在 003 强胆 1.30 主胜场选了 hhad 让平@3.30（boldness 0.35），实际 0:1 让负命中 — boldness 排序选错方向
3. ttg 池空时 B 退化到 had 5.40 单点冷腿（5/27 ttg 候选整体为空）— §26.2 ttg-min 优雅降级到 had
4. review 累计混算 v2/v2.1/v2.2 三版本 — 迭代分析时混淆基线
5. 001/002 都 1:0 → hhad 让平，三个版本都没押让平 — 让 -1 盘面下的"主队最小胜"标准结果，需 14d 追踪

GPT 5/27 A 失手（押 hhad 让负全错）反而验证了 5/25 retro 留下的"§25.4 hhad 让球反面通道 等 10+ 天追踪"纪律是对的；Claude 5/27 没预启用 §25.4 → 决策正确。

## 用户对齐（5/28）

- 五条迭代方向全做（§27.1 / §27.2 / §27.3 / §27.4 / §27.5）
- §27.2 强胆阈值选 had ≤ 1.50（与 v2.1 ANCHOR_HHAD_COVER_THRESHOLD 一致）
- §27.3 选项 c：公示警示 + 不动选腿
- §27.5（原 §27.6）加轻量 shadow JSON 字段
- AGENTS.md / OpenClaw doc 改动仍不动（用户单独处理）

## 落地清单（spec §27 五条）

### §27.1 · D 候选直 Poisson edge 硬过滤
- 新常量 `D_LEG_EDGE_HARD_FLOOR = -0.15`
- 公开函数 `compute_d_poisson_edge_index(matches, dc_rho=0.0)` 返回 `(match_no, market, pick_label) -> edge` dict
- raw edge（不带 R25/F2/F3 偏差），mirror GPT direct check
- `select_tiered_plan` + `pick_contra_tier` 加可选 `poisson_edge_index` 参数（None=v2.2 行为）
- CLI 层 `nutmeg jczq-tiered` 已接通：fetch matches 后调用一次传入
- 测试 2 条：edge ≤ -0.15 腿剔除 / None 时无过滤（back-compat）

### §27.2 · 强胆场 hhad 让球反方向优先
- 新常量 `STRONG_FAV_HAD_THRESHOLD = 1.50`
- 内部 `_strong_fav_reverse_hhad(matches)` 返回 `match_no -> "让负"|"让胜"`
- `pick_main_tier` sort key 在 §26.2 基础上增加"强胆反方向 pick 优先" 优先级
- 不动 D 档（contrarian 思路本就反向）
- 测试 1 条：003 had 1.30 主胜场 → B 选让负（不是让平）

### §27.3 · ttg 池空 + B 出票时渲染层警示
- `TieredPlan` 加 `ttg_pool_empty: bool`（default False）
- `render_tiered_plan` 顶部公示：`⚠️ ttg 池空，B 已退化为 hhad+had 混搭（无中线腿稀释让球反向）`
- 仅渲染、不动选腿
- 测试 2 条：ttg 空+B 出 → 警示在 / ttg 空+B 不出 → 警示不在

### §27.4 · review 累计 by_version 分组
- `TieredPlan.version: str = "v2.3"`（markdown-restore 标 "v2.x"）
- `_day_record` 写 `plan.version` 到 day record
- `_cumulative` 新 `by_version` 字段：`{version: {tier_code: {tickets, leg_hits, ...}}}`
- `render_tiered_review` history ≥2 个版本时加"按引擎版本分组"块
- 老 history 缺 version → 归 "v2.x"（degrade gracefully）
- 测试 1 条：day record 含 version 字段

### §27.5 · 让 -1 盘面 hhad 让平 shadow JSON 字段
- `_day_record` 加 `by_hhad_actual_let_neg_one: dict[str, int]`（仅累计、不用于决策）
- 数据来源：`_try_load_match_hhad_lines` 从 sporttery snapshot 复用 `bold_matches_from_sporttery` 拿 hhad_line
- snapshot 缺失 → 字段不写（degrade gracefully）
- 14 天后人工分析：让 -1 盘面下 hhad 让平实际命中率 → 是否启用"让 -1 让平通道" backlog
- 测试 1 条：shadow 字段在 snapshot 存在时填充

## 端到端验证

- v2.2 §26.4 markdown-restore 仍生效：5/26 review 显示原 B 59.42（不被 v2.3 规则改写）
- 全量 1006 pytest 绿（v2.2 时 1002，v2.3 新增 4 条测试 → 1006）
- live `nutmeg jczq-tiered` 跑过 verify Poisson edge index 传入 + ttg 池非空时不打 §27.3 警示

## 代码改动

- `nutmeg/services/jczq_tiered.py`:
  - +`D_LEG_EDGE_HARD_FLOOR` / `STRONG_FAV_HAD_THRESHOLD` 常量
  - +`compute_d_poisson_edge_index(matches)` 公开函数
  - +`_strong_fav_reverse_hhad(matches)` 内部函数
  - `pick_main_tier` sort key 升级（§27.2）
  - `pick_contra_tier` 加 `poisson_edge_index` 参数 + 过滤（§27.1）
  - `select_tiered_plan` 加 `poisson_edge_index` 参数 + 透传 + 计算 `ttg_pool_empty`
  - `TieredPlan` 加 `ttg_pool_empty` / `version` 字段
  - `render_tiered_plan` 加 §27.3 ttg 池空 + B 出 警示
- `nutmeg/services/jczq_tiered_review.py`:
  - +`_try_load_match_hhad_lines(run_date, output_dir)` 助手
  - `_day_record` 加 `version` / `by_hhad_actual_let_neg_one` 字段
  - `_cumulative` 加 `by_version` 聚合
  - `render_tiered_review` 加 by_version 分组渲染（当 ≥2 版本时）
  - `_load_saved_markdown_plan` 还原的 plan 标 version="v2.x"
- `nutmeg/interfaces/cli/jczq.py`:
  - `jczq-tiered` 接入 `compute_d_poisson_edge_index` + 传入 `poisson_edge_index`

## 不在 v2.3 范围内

- 不动 §25.4 候选「hhad 让球反面通道」（GPT 5/27 A 失手验证了"等 10+ 天追踪"纪律）
- 不动信号层 / boldness / chaos
- 不引入 Poisson 主信号回归（§27.1 只是过滤层）
- 不改 launchd 频率
- 不删 v1 generator（v2.2 §26.5 已加 banner）

## 后续观察点（前 14 天）

- §27.1 D edge 过滤触发频率：D 不出概率是否大幅上升？过严就放松 -0.15 → -0.20
- §27.2 强胆 had ≤ 1.50 触发频率：让负/让胜 选腿数 vs 让平的比例变化
- §27.3 警示日数：ttg 池空日数 / 总日数
- §27.4 by_version 累计：v2.3 ≥7 天后看 v2/v2.1/v2.2/v2.3 的腿命中率 trend
- §27.5 让 -1 hhad 让平 实际占比：≥30 腿后看是否启用新通道
