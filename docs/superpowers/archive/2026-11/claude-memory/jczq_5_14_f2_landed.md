---
name: jczq-5-14-f2-empirical-decay-landed
description: 2026-05-14 落地 F2 (经验残差自校准) — 用 130 条 poisson_residuals 自动衰减系统性偏差的 alpha edge
type: project
originSessionId: 426456cd-3492-4958-9fec-ae6624a44185
---
2026-05-14 用户问 "为什么经常选 0:0" 触发框架级反思。10 天聚合证据：crs 0:0 alpha 1/16 = 6.25% vs implied 10%（3-6x 偏差）。R22/R23/R24 只在过滤层修，没改 Poisson 模型本身。F2 落地为模型层第一步修复。

## F2 设计思路

按 (pool, pick) 类别用现有 poisson_residuals 实测命中率 vs baseline implied 概率算 sharp ratio，对 alpha edge 应用乘性衰减因子（empirical Bayes 思路）。

**不是新数据源，是用现有数据自动校准。**

## 算法

```python
def compute_empirical_alpha_decay(memory, *, pool, pick, min_samples=5):
    table = EMPIRICAL_DECAY_BASELINES  # {(pool, pick): baseline_implied}
    if (pool, pick) not in table: return 1.0
    samples = filter(memory["poisson_residuals"], pool=pool, pick=pick)
    if len(samples) < 5: return 1.0
    actual_rate = sum(s.hit) / len(samples)
    if actual_rate >= baseline * 0.95: return 1.0
    return max(EMPIRICAL_DECAY_FLOOR, actual_rate / baseline)
```

衰减后 `new_edge = original_edge × decay`。

## Baseline 表（基于典型 Sporttery 市场价）

| pool | pick | baseline_implied | 来源 |
|---|---|---:|---|
| crs | 0:0 | 10% | ~10 倍赔率反推 |
| crs | 0:1 | 8% | ~12 倍赔率反推 |
| crs | 1:0 | 10% | ~10 倍赔率反推 |
| ttg | 0球 | 10% | ~10 倍赔率反推 |
| ttg | 1球 | 22% | ~4.5 倍赔率反推 |

## 5/14 实战首日效果

启用 F2 + R25 联合衰减后，5/14 brief Section 4 alpha 列表对比：

| 腿 | 原 edge | F2+R25 后 edge | decay 来源 |
|---|---:|---:|---|
| 004 crs 0:0 | +36.1% | **+16.3%** | F2 (×0.625) + R25 西甲 (-0.10) |
| 001 crs 0:0 | +28.6% | **+11.6%** | F2 (×0.625) + R25 西甲 (-0.10) |
| 004 ttg 1球 | +19.8% | **+9.8%** | R25 西甲 (-0.10)，F2 不衰减（实测 23% > baseline 22%）|
| 003 ttg 1球 | +18.7% | **+8.7%** | R25 沙职 (-0.10) |
| 其他 | < +10% | < +5%（退出 alpha 列表）| |

**最重要后果**：衰减后 **没有任何腿过 +15% poisson_solo 阈值** → 5/14 generator C 票（poisson_solo）整张消失！F2 系统性识别"今日 0:0 alpha 是模型偏差"，自动收缩位仓。

5/14 V4 人工方案（C 10 元押 004 0:0）依然按用户裁决执行；F2 从 5/15 起改变 generator 默认行为。

## 落库代码（5/14 commit）

| 文件 | 改动 |
|---|---|
| `nutmeg/services/jczq_strategy_memory.py` | +`compute_empirical_alpha_decay` + `compute_empirical_decay_map` + 4 常量 (`EMPIRICAL_DECAY_BASELINES` / `EMPIRICAL_DECAY_MIN_SAMPLES` / `EMPIRICAL_DECAY_FLOOR` / `EMPIRICAL_DECAY_TOLERANCE`) |
| `nutmeg/services/jczq_intelligence.py` | `compute_poisson_edges` 加 `empirical_decay_map` kwarg；R25 bias 后应用 `edge × decay_factor` |
| `nutmeg/services/jczq_daily.py` | `_build_plans` 调 `compute_empirical_decay_map(memory)` 并传给 `compute_poisson_edges` |
| `scripts/jczq_daily_brief.py` | brief Section 4 alpha 列表也调 `compute_empirical_decay_map` 保证 brief 与 generator 一致 |
| `tests/test_jczq_daily_iteration_rules.py` | +7 F2 测试（min_samples / actual_below / floor clip / above_baseline / unknown / decay_map / compute_poisson_edges integration）|

全套测试 **648 → 655 GREEN**。

## 与现有 R 规则关系

- **R22**（hi-vol crs 低进球 reject）：保留作硬过滤；F2 是软衰减，二者协同
- **R23**（crs 0:0 +25% 阈值）：保留；F2 衰减后 alpha 自然不易过 +25% 阈值
- **R24**（cooling-off）：保留作连失保护
- **R25**（联赛 ttg/crs 残差 bias）：与 F2 互补；R25 是联赛级 -0.10 偏移，F2 是 (pool, pick) 级 ×decay 乘数

## 5/15 启动检查

- [ ] 5/14 实测结果回填后 baseline 数据多 6-7 条样本
- [ ] 验证 F2 在 5/15 brief 中持续生效（生成 brief 后看 alpha 列表）
- [ ] 启动 F3（日级 alpha 集中度警告）

## R 编号定位

F2 = Framework iteration #2；不进 R 编号体系（R 是规则层；F 是模型层）。
未来 F1 / F3 / F4 land 后保持 F 命名。
