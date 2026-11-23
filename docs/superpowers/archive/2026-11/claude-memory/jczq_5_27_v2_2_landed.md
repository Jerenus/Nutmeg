---
name: jczq-5-27-v2-2-landed
description: 5/26 复盘后落地 v2.2 五条规则（had 源头过滤 + B 强制 ttg + B/D ≤2 hhad + D 首推安全网 + markdown 还原 + v1 deprecated）
metadata: 
  node_type: memory
  type: project
  originSessionId: b7b8c4de-6603-4673-ad40-0d969b56a40a
---

## 触发事件（2026-05-27）

5/26 是 v2.1 首日生产。派发：A 2 串 @3.31 ¥35 + B 3 串 @59.42 ¥35（**全 hhad**）
+ D/E 不出。截至 5/27 复盘已知：001 ✅、002 让负 ❌（B 已死）、004 ✅；
007/005/006 待 okooo 刷新。B ¥35 输坐实，A ¥35 待定。

诊断（参考 [[jczq-5-25-retro-debate]]）：

1. **B 又出全 hhad** — 5/25 retro 分歧 4 已经诊断「B 应允许 ttg 中线腿混搭」
   但 §25 没动 B，5/26 重复犯（5/25 B 87.55× 全 hhad → 5/26 B 59.42× 全 hhad）
2. **005 弗拉门戈 had None 仍进 B 候选池** — A has_real_favourite 过滤了它，
   但 v2_candidate_pool 没有源头过滤；和 v1 generator 退役同源
3. **D 在 calm 日若退化成 over-leveraged contrarian 仍会被首推** — 5/26 没触发
   但仍是潜在风险

## 用户对齐（5/27）

- 收尾未提交改动（之前 session 写到一半的"5/26 review gate"）
- B 强制 ≥1 ttg 腿（如果 ttg 候选存在）
- v2_candidate_pool 全局加 had None 过滤
- v1 generator 今天一起退役（加 banner）

## 落地清单（spec §26）

### §26.1 · v2_candidate_pool had 可用性过滤
- `_match_has_usable_had(match) → bool`，在 v2_candidate_pool 入口先过滤
- 只影响 B/D/E（A 走 matches 直链）
- 渲染时不公示（透明降级，和 §17 gap-guard 风格一致）

### §26.2 · pick_main_tier ttg 必含 + hhad 集中度
- §26.2.a: sort key 升级 ttg < hhad < had < 其它
- §26.2.b: B 强制 ≥1 ttg 腿（ttg 池非空时）；ttg 不存在 → 约束 disabled 优雅降级
- §26.2.c: `MAIN_MAX_HHAD_LEGS=2` + `CONTRA_MAX_HHAD_LEGS=2`（已有未提交）
- §26.2.d: `MAIN_HHAD_HIGH_ODDS_CUTOFF=5.0` 仅作用 B（已有未提交）

### §26.3 · 首推 D 安全网（calm 日 over-leveraged 不首推）
- `recommended_single_for_tiers(a, b, d, chaos)`（已有未提交）
- chaos<20 且 D fold>3 / odds>180 / 全 hhad → `首推 = None`

### §26.4 · review 从派发 markdown 还原
- `_load_saved_markdown_plan(run_date, output_dir)`（已有未提交）
- `replay_tiered_plan` 优先读 markdown；fallback snapshot replay
- **额外发现的 bug**：`jczq-tiered --replay` 之前会**无条件覆盖** tiered-plan.md，
  导致 review 时拿到"用新规则重跑的票"而非"实际派发的票"。修复：CLI line 595
  加 `if not replay:` 守卫；md5 验证不再覆盖

### §26.5 · v1 generator 退役标记
- `jczq-daily-advisor` + `jczq-daily-review` 顶部打 DEPRECATED banner
- 不删代码、不动测试、不改 launchd（launchd 早已切到 tiered）

## 端到端验证

- 5/26 review markdown 还原：复盘正确显示原 B 3 串 @59.42（002 让负 ❌、
  004 让平 ✅、005 待定），不是新规则重跑的 D 104.02
- `nutmeg jczq-tiered --replay 2026-05-26` 跑完 md5 不变 ✓
- v1 banner：`nutmeg jczq-daily-advisor --dry-run` 顶部打出 4 行 DEPRECATED ✓
- 5/26 数据用新规则重跑（stdout only）：A=001+007（同）+ B=不出（ttg-min
  触发）+ D=104.02 出来了（A∪B 之外有空间）+ E=不出
- 全量 pytest 绿

## 测试

- `tests/test_jczq_tiered.py` 57 → 60（+3：had 过滤 + ttg-min 必含 + ttg
  缺失时优雅降级）
- 已有未提交的 5/26 review gate 测试（hhad ≤2 / B 池排 ≥5 / D 首推安全网 /
  markdown 还原）保留

## 代码改动

- `nutmeg/services/jczq_tiered.py`:
  - 新增 `_match_has_usable_had`、v2_candidate_pool 入口过滤
  - pick_main_tier sort key 升级（ttg/hhad/had/其它）
  - pick_main_tier 加 ttg-min check
  - 收尾已有未提交（hhad ≤2 + ≥5 cutoff + 首推安全网）
- `nutmeg/services/jczq_tiered_review.py`:
  - `_load_saved_markdown_plan` 已有未提交（保留）
- `nutmeg/interfaces/cli/jczq.py`:
  - `_V1_DEPRECATION_BANNER` 常量 + advisor/review 顶部打
  - `jczq-tiered --replay` 不再覆盖 tiered-plan.md（line 595 加 `if not replay:`）

## 不在 v2.2 范围内

- 不动 §25.4 候选「hhad 让球反面通道」（仍按 5/25 retro 说的"等 10+ 天追踪"）
- 不删 v1 generator 代码（仅打 banner）
- 不动信号层 / boldness / chaos
- 不改 launchd 频率（仍 12:00 出 + 次日 08:00 复盘）

## 后续观察点（前 14 天）

- B ttg-min 约束触发频率：如果天天没 ttg 候选 → B 长期不出，可能要放松约束
- D 首推 calm 安全网：等 D 实际再次跑 over-leveraged 时观察是否抑制
- 005 类 had None 场频率：v2_candidate_pool 过滤掉的场次 / 总场次
- §25.4 hhad 让球反面通道：累计 14d 数据后看是否启用（5/25 retro 留的 backlog）
