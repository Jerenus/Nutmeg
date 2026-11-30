---
name: jczq-5-14-f1-f4-framework-landed
description: 2026-05-14 落地 F1 (Dixon-Coles 低分校正) + F4 (ttg-over-crs 优先策略) — 完成 F1-F4 比分预测框架迭代全套
type: project
originSessionId: 426456cd-3492-4958-9fec-ae6624a44185
---
2026-05-14 紧接 F2/F3 后实施 F1（Dixon-Coles 数学根本修复）+ F4（ttg 优先策略层）。

## F1：Dixon-Coles tau 低分校正（学术经典）

**思路**：在 independent Poisson 基础上加 tau 修正，专门针对 4 个低分单元
(0,0)/(0,1)/(1,0)/(1,1)。Dixon & Coles 1997 论文是足球分析黄金标准。

**算法**：
```python
def _dixon_coles_tau(h, a, lam_h, lam_a, rho):
    if rho == 0.0: return 1.0
    if h == 0 and a == 0: return max(0.0, 1.0 - lam_h * lam_a * rho)
    if h == 0 and a == 1: return max(0.0, 1.0 + lam_h * rho)
    if h == 1 and a == 0: return max(0.0, 1.0 + lam_a * rho)
    if h == 1 and a == 1: return max(0.0, 1.0 - rho)
    return 1.0  # high scores unchanged
```

**关键设计点**：
- `dc_rho` 默认 0.0 = F1 disabled（向后兼容）
- 通过 `strategy_memory["dixon_coles_rho"]` 启用：
  - `0.05~0.10` deflate 0:0/1:1（JCZQ 案例：实测 0:0 命中率 < implied）
  - `-0.05~-0.10` inflate 0:0/1:1（textbook D-C，欧洲足球用）
- `build_score_grid` 应用 tau 后 renormalize 保证概率和 = 1

**代码改动**：
| 文件 | 改动 |
|---|---|
| `nutmeg/services/jczq_poisson.py` | +`_dixon_coles_tau`；`build_score_grid` 加 `dc_rho` 参数 + renorm；`fit_lambdas_from_market` / `fair_odds_hhad` / `edge_vs_market` 透传 `dc_rho` |
| `nutmeg/services/jczq_intelligence.py` | `compute_poisson_edges` 加 `dc_rho` kwarg 透传 |
| `nutmeg/services/jczq_strategy_memory.py` | +`get_dixon_coles_rho(memory)` 读取配置；常量 `DIXON_COLES_RHO_KEY` / `DIXON_COLES_RHO_DEFAULT` |
| `nutmeg/services/jczq_daily.py` | `_build_plans` 调 `get_dixon_coles_rho(memory)` 透传 |
| `scripts/jczq_daily_brief.py` | 同步透传 |
| `tests/test_jczq_poisson.py` | +7 测试覆盖 tau 函数 / build_score_grid / fit_lambdas |

**5/14 默认状态**：`dc_rho = 0.0`（F1 disabled）。需要操作员根据 backtest 决定何时启用。

## F4：ttg 替代 crs 主表达（策略层）

**思路**：crs 9 选项颗粒度过碎；同场 alpha 候选有 ttg 和 crs 时，优先选 ttg
（更稳健的"大小球类似物"），除非 crs edge >> ttg edge。Rule O 已限 same-match
不能 join 同票，F4 决定 *哪条* alpha 进 ticket。

**算法**：
```python
def select_preferred_alpha_per_match(rows, dominance_threshold=0.10):
    # 按 match_no 分组
    # 每场：若同场 ttg + crs 都在 → 选 ttg，除非 crs.edge - ttg.edge >= 0.10
    # 仅 ttg → 选 ttg；仅 crs → 选 crs
    # 其他 pool → 按 edge 选最高
```

**关键设计点**：
- `F4_DOMINANCE_THRESHOLD = 0.10`（10pp）— crs 比 ttg 多 10pp 才采 crs
- 应用在 `_build_poisson_solo_plan` 的 eligible 排序后
- 5/14 案例：004 同场 crs 0:0 +14.7% 和 ttg 1球 +8.8%（衰减后）
  → 差距 5.9pp < 10pp → 选 ttg（即使 ttg edge 更低）

**代码改动**：
| 文件 | 改动 |
|---|---|
| `nutmeg/services/jczq_daily.py` | +`select_preferred_alpha_per_match` + `F4_DOMINANCE_THRESHOLD` 常量；`_build_poisson_solo_plan` 在 eligible filtering 后调用 |
| `tests/test_jczq_daily_iteration_rules.py` | +4 F4 测试（ttg_when_close / crs_when_dominant / only_pool / cross_match）|

**5/14 实战影响**：因 F2+R25+F3 已经把所有 alpha 衰减到 < +15% poisson_solo
阈值，F4 现在不改变 5/14 行为；但 F4 对未来场景（如 5/15 alpha 回来时）生效。

## F1-F4 全套总结

| 框架 | 类型 | 触发 | 衰减 | 5/14 影响 |
|---|---|---|---|---|
| **F1** Dixon-Coles | 模型层 | `dc_rho != 0` | 改 score grid | disabled 默认 |
| **F2** 经验残差 | 模型层 | (pool, pick) 实测 < baseline | edge × decay | crs 0:0 ×0.625 |
| **F3** 日级集中度 | 元规则 | ≥3 同方向 strong alpha | edge × 0.9 | 全 low_goals × 0.9 |
| **F4** ttg 优先 | 策略层 | 同场 ttg + crs 候选 | 选 ttg 除非 crs >>> | 改变 alpha 选择 |

**衰减叠加顺序**（compute_poisson_edges 内）：
```
final_edge = (raw + R25_league_bias) × F2_empirical_decay × F3_daily_concentration_bias
```
F1 修改 raw（在 fit_lambdas/build_score_grid 阶段）；F4 在 eligible 选择阶段。

**测试数演进**：
| 阶段 | 测试数 | 增量 |
|---|---:|---:|
| F2 前 | 648 | — |
| F2 后 | 655 | +7 |
| F3 后 | 661 | +6 |
| F1 后 | 668 | +7 |
| F4 后 | **672** | +4 |

**5/14 brief 联合效果**：
- F1 disabled (dc_rho=0)
- F2: crs 0:0 ×0.625
- R25: 西甲/沙职/德甲 ttg/crs -0.10
- F3: 3 场低进球触发 → low_goals × 0.9
- F4: 同场 ttg/crs 选 ttg

最终 alpha 列表（衰减后）：
- 004 crs 0:0 +14.7%（< +15% threshold → C 票不出）
- 001 crs 0:0 +10.5%
- 004 ttg 1球 +8.8%
- 003 ttg 1球 +7.8%

**poisson_solo 票自动消失**——这是用户问"为什么经常选 0:0"后系统性修复的最终
落地：模型层（F1 待启用）+ 经验层（F2）+ 元规则层（F3）+ 策略层（F4）四重协同。

## 5/15 启动检查

- [ ] 验证 F2/F3/F4 在 5/15 brief 实战表现
- [ ] 决定是否启用 F1（设 `strategy_memory["dixon_coles_rho"]`）
- [ ] 5/14 实测结果回填后看 F2 baseline 是否需要调整
- [ ] 5/15 复盘看 F1-F4 落库后的实际 alpha 兑现率改善

## R 编号 vs F 编号

R = Rule（过滤层硬规则，如 R23 +25% 阈值）；
F = Framework（模型/策略层迭代，如 F2 经验衰减）。
F 不进 R 编号体系，但效果同样持久化。
