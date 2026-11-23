---
name: jczq-5-28-v2-4-landed
description: 5/28 用户问北欧联赛校准 → R25 双向化（avg≤-0.30 + n≥5 → +0.05），意外发现日职/法甲也触发
metadata: 
  node_type: memory
  type: project
  originSessionId: b7b8c4de-6603-4673-ad40-0d969b56a40a
---

## 触发事件（2026-05-28）

用户问"瑞超/挪超/芬超是否要做校准"。调研 200 条 Poisson residual 样本后发现反直觉：
- 瑞超 n=4 avg +0.40（符合直觉，待 5 样本触发）
- **挪超 n=8 avg -0.31**（模型**高估**进球）
- **芬超 n=5 avg -0.96**（模型**严重高估**进球）

诊断：Poisson 模型从 had odds 反推 lambda 时把"北欧高进球先验"放进去，导致预测进球数偏高、实际反而偏低。R25 原版单向（只触发 `avg > 0 → -0.10` 衰减），挪超/芬超达到样本门槛但触发不了任何 bias —— **模型高估进球的联赛缺补偿机制**。

## 用户对齐（5/28）

- 选项 1：R25 加反向，avg < -0.30 且 n≥5 → delta = +0.05（更温和，因新方向证据弱）
- 不加 prior（纯数据驱动）
- had/hhad 联赛偏差独立 v2.5 backlog

## 落地清单（spec §28）

### §28.1 R25 双向化
- `compute_league_residual_bias` 函数加 `neg_threshold=-0.30` + `neg_delta=+0.05` 参数
- 触发逻辑：
  - `avg > 0 AND n ≥ 5` → -0.10（保留 R25 原版，衰减低球 alpha）
  - `avg ≤ -0.30 AND n ≥ 5` → +0.05（新增，加强低球 alpha）
  - 中性区间 `(-0.30, 0]` → 不触发（避免噪声）
- 仅作用 ttg/crs 池（同原版），had/hhad/hafu 不动
- 新常量 `POISSON_LEAGUE_BIAS_NEG_THRESHOLD = -0.30` / `POISSON_LEAGUE_BIAS_NEG_DELTA = +0.05`

## 实测触发结果（5/28 strategy-memory.json，200 samples）

**负 delta（衰减低球 alpha · 模型低估进球）**：
- 解放者杯 / 意甲 / 德甲 / 西甲 / 瑞超 — 5 个联赛 -0.10

**正 delta（加强低球 alpha · 模型高估进球）**：
- 芬超 / 挪超 ✓（用户期望命中）
- **日职 +0.05**（惊喜：北欧之外的另一个模型高估联赛）
- **法甲 +0.05**（最大惊喜：5/13 R25 当时是 -0.10，数据更新后翻转）

**法甲反转的意义** = R25 设计为 rolling 而非一次性的优势体现：模型偏差方向会随数据演化，机制自动 follow。

## 测试

- `tests/test_jczq_daily_iteration_rules.py` 新增 2 条 R25 测试：
  - `test_r25_neg_bias_when_residual_below_threshold_systematic`：芬超 5 样本 avg -1.0 触发 +0.05
  - `test_r25_no_bias_when_residual_between_zero_and_neg_threshold`：德甲 5 样本 avg -0.20 在中性区间不触发
- 原有 R25 单向测试（≥4 条）继续绿（向后兼容）
- 全量 pytest 绿

## 代码改动

- `nutmeg/services/jczq_strategy_memory.py`:
  - +`POISSON_LEAGUE_BIAS_NEG_THRESHOLD` / `POISSON_LEAGUE_BIAS_NEG_DELTA` 常量
  - `compute_league_residual_bias` 加双向分支
- `tests/test_jczq_daily_iteration_rules.py`: +2 个测试
- `docs/superpowers/specs/2026-05-25-jczq-tiered-plan-design.md`: +§28 段落

## 不在 v2.4 范围内

- 不动 had/hhad/hafu 联赛级偏差（独立 v2.5 backlog）
- 不加 hardcoded 联赛 prior（纯数据驱动）
- 不引入 league × pool 更细粒度 bias
- 不动 hi-vol 联赛清单（HIGH_VOL_LEAGUE_OVERRIDE）

## 后续观察点（前 14 天）

- 芬超/挪超 ttg 池命中率：+0.05 是否让低球 alpha 真的更准（vs 之前 raw edge）
- 日职 / 法甲 反向 bias 是否稳定：rolling avg residual 会不会再次翻转
- 瑞超 n=4 → 5 临界：下一个 ttg sample 落地后是否进入 -0.10（应该 +0.40 avg 触发负 delta）
- R25 触发联赛数从 v2.3 5 个 → v2.4 9 个：是否过多联赛被 bias 拉走，引擎方差扩大
