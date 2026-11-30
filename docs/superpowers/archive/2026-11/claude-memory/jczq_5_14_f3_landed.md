---
name: jczq-5-14-f3-daily-concentration-warning-landed
description: 2026-05-14 落地 F3 (日级 alpha 集中度警告) — 元规则检测今日 alpha 是否系统性偏向某方向
type: project
originSessionId: 426456cd-3492-4958-9fec-ae6624a44185
---
2026-05-14 紧接 F2 落地后实施 F3。F2 是按 (pool, pick) 静态衰减；F3 是动态元规则，检测某日 alpha 是否极度集中在某方向（如全低进球），触发额外衰减 + brief 显式警告。

## F3 设计思路

**问题**：F2 用历史 (pool, pick) 命中率衰减，但当某一天 alpha 异常集中（如 5/14 4 条 ≥+15% alpha 全低进球），这是"今日模型偏差日"信号——单纯静态衰减不够强。

**F3 解决方案**：
- 检测 raw alpha：当 ≥3 场出现 ≥+15% alpha 在 LOW_GOALS_PICKS 方向 → 触发
- 应用 ×0.9 额外衰减（在 F2/R25 之后）
- brief 顶部加 🟦 警告横幅

## 算法

```python
LOW_GOALS_PICKS = frozenset({
    ("crs", "0:0"), ("crs", "0:1"), ("crs", "1:0"),
    ("ttg", "0球"), ("ttg", "1球"),
})

def compute_daily_concentration_bias(rows, alpha_threshold=0.15, trigger=3, decay=0.9):
    matches_with_strong_low = set()
    for row in rows:
        if row.edge >= alpha_threshold and (row.pool, row.pick) in LOW_GOALS_PICKS:
            matches_with_strong_low.add(row.match_no)
    if len(matches_with_strong_low) >= trigger:
        return {pp: decay for pp in LOW_GOALS_PICKS}
    return {}
```

**关键设计点**：
- `compute_daily_concentration_bias` 接收 raw alpha rows（pre-bias）— 不应该被 F2 衰减后的 rows 触发
- 实现：generator/brief 双 pass 调用 `compute_poisson_edges`：
  1. Pass 1: raw（无 bias）→ 算 F3 bias
  2. Pass 2: with R25 + F2 + F3 biases

## 衰减叠加顺序（5/14 验证）

`final_edge = (raw + R25_bias) × F2_decay × F3_decay`

| 腿 | raw | +R25 | ×F2 | ×F3 | 最终 |
|---|---:|---:|---:|---:|---:|
| 004 crs 0:0 | +36.1% | +26.1%（西甲 -0.10）| +16.3%（×0.625）| +14.7%（×0.9）| **+14.7%** |
| 001 crs 0:0 | +28.6% | +18.6% | +11.6% | +10.5% | **+10.5%** |
| 004 ttg 1球 | +19.8% | +9.8%（西甲 -0.10）| +9.8%（F2 不衰减）| +8.8% | **+8.8%** |
| 003 ttg 1球 | +18.7% | +8.7%（沙职 -0.10）| +8.7% | +7.8% | **+7.8%** |

**最终效果**：5/14 没有任何 alpha 过 +15% poisson_solo 阈值；C 票整张不会出。

## brief 警告示例（5/14）

```
> 🟦 **F3 模型偏差日警告**：今日 3 场 ≥+15% alpha 全部低进球叙事，
> alpha edge 已应用额外 ×0.90 衰减。当 Poisson 模型对全场预测系统性偏低，
> 下方表格 edge 已是衰减后值。
```

注意"3 场"是 raw 触发计数（004 / 001 / 004 ttg 同场算 1 → 3 distinct matches: 004, 001, 003）。

## 落库代码（5/14 commit）

| 文件 | 改动 |
|---|---|
| `nutmeg/services/jczq_strategy_memory.py` | +`compute_daily_low_goals_concentration` + `compute_daily_concentration_bias` + 4 常量 + `LOW_GOALS_PICKS` |
| `nutmeg/services/jczq_intelligence.py` | `compute_poisson_edges` 加 `daily_concentration_bias` kwarg；F3 应用在 F2 之后 |
| `nutmeg/services/jczq_daily.py` | `_build_plans` 双 pass：先 raw 算 F3，再 with-bias 算 final |
| `scripts/jczq_daily_brief.py` | 双 pass + `_emit_markdown` 加 `daily_low_goals_count` / `daily_concentration_active` 参数；Section 4 头部 F3 警告 |
| `tests/test_jczq_daily_iteration_rules.py` | +6 F3 测试（count / dedup / below_trigger / triggered / integration / stack_order）|

全套测试 **655 → 661 GREEN**。

## F2 vs F3 的语义区分

| 维度 | F2 | F3 |
|---|---|---|
| 触发条件 | 历史 (pool, pick) 命中率 < baseline | 当日 raw alpha 在某方向 ≥3 场 ≥+15% |
| 衰减性质 | 静态（按历史样本）| 动态（按当日 brief） |
| 衰减目标 | 仅 EMPIRICAL_DECAY_BASELINES 表里的 picks | LOW_GOALS_PICKS 集合 |
| 衰减幅度 | max(0.5, actual/baseline) | 固定 0.9 |
| 触发频率 | 持续（只要历史足够）| 按日触发 |
| 元规则性质 | 经验校准 | 偏差信号检测 |

**两者协同**：F2 修历史已知偏差，F3 检测今日新偏差。

## 与 R 规则关系

- **R22**（hi-vol crs 低进球 reject）：保留作硬过滤
- **R23**（crs 0:0 +25% 阈值）：F2/F3 衰减后大部分 0:0 alpha 自然不过 +25%
- **R24**（cooling-off）：保留作连失保护
- **R25**（联赛 ttg/crs 残差 bias）：与 F2/F3 互补

## 5/15 启动检查

- [ ] 验证 F3 在 5/15 brief 中正确触发（如该日有低进球 alpha 集中）
- [ ] 5/14 实测结果回填后看 F3 警告日的"实际命中率"作对照
- [ ] 启动 F1 Dixon-Coles（task #9）

## R 编号定位

F3 = Framework iteration #3；不进 R 编号体系。
