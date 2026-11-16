# 前沿调研后的改造计划（2026-11-16）

> 来源：`reports/足球预测前沿与 Nutmeg 借鉴.md`。按本仓惯例，本文件只留未完成项。
> 已完成的十一项（T0–T10）的读数与结论在 `docs/superpowers/evidence/2026-11-16-frontier-retrofit.md`；代码改动见 `docs/ARCHITECTURE.md` 版本记录 v1.13。

## 已完成（指针）

| 任务 | 落点 |
|---|---|
| T0 止损数字更正 | `docs/ARCHITECTURE.md`、`nutmeg/gym/run.py` |
| T1 偏差修正去水函数 | `nutmeg/data/prices.py::devig_power`（只供预筛，belief 未动） |
| T2 去水指数标定 | `experiments/prescreen/2026-11-16-devig-exponent.py` |
| T3 族级审计 | `experiments/prescreen/2026-11-16-family-audit.py` |
| T4 登记时打印可检出效应 | `rsi_prereg.mde_line`、`rsi register` |
| T5 奖金缓存留奖池余额 | `nutmeg/gym/prizes.py`（`pool_after`） |
| T6 滚存期望行 | `nutmeg/decision/pool_ev.py`、`nutmeg crowd pool`、分析包 §0 |
| T7 胜负彩平局对照 | `experiments/prescreen/2026-11-16-sfc-draw-control.py` |
| T8 任九分组斜率 | `experiments/prescreen/2026-11-16-renjiu-group-slope.py` |
| T9 检索次数 | `claude_models.parse_claude_json_output`（`web_searches`） |
| T10 原句在页核验、荐彩赔率页 | `research_sources.check_quotes` / `fetch_pages` / `is_tipster` |

与原计划的两处出入：
- T5 验收写的是「130 期都有 `pool_after`」，实际只有 26065–26164 这 100 期有：官方接口一页最多 100 期。更早的 30 期没有补。
- T9 原计划从 `usage.server_tool_use` 取检索次数，实测该字段搜过也是 0，改取 `modelUsage.*.webSearchRequests`（不含 WebFetch）。

## 未完成：可以接着做的

1. **冷门场上票的预筛**（T8 的后续）：用「热场 1.12、冷场 0.74」的两斜率奖金模型，比较「最热九场」与「换入 1–3 个冷门场」两类任九票的期望回报。仍是样本内，只生成假说。
2. **F18 对照臂**：按连续市场概率同尺寸排序的对照。F18 现在 n=6/60，等 n≥30 再加。
3. **独立检索核验试点**：每场 2–3 条承重事实另起一次检索核对，连跑约 10 期（约 420 条）。要花模型费用，等 Jun 点头。原句在页核验（T10）已先上，可先看两周的「不在页」比例再决定。
4. **评分与市场背离护栏、队级名气溢价**：前者等别名缺口再出事时做；后者排在第 1 项之后。

## 待 Jun 定（碰规则或签过的承诺，本轮未动）

1. **belief 是否切换到偏差修正去水。** 依据：外部开发集 β=1.09 [1.06, 1.12]，修正后热门带残差缩到区间含 0；平局应保留比例值（M2），此时 β 取 1.10–1.15。切换会同时移动票面 P、V1、A 档门槛，要同步重拟合奖金模型、重标 V1 阈值；冻结实验留旧口径。
2. **F10 与分析包「热门带」列的读法。** F10 的幸存主要是在量比例去水的形状；是否把列改名为「去水修正量」，切换口径后是否删列。
3. **门槛改成带。** A 档 80% 与 V1 的 0.5 线两侧设「边线」区，带内不翻转默认动作；比例口径下 2–4pp 的误差带是实测。
4. **审票是否按税后口径。** 实测任九税后返奖率 60.1%（税前 63.9%），胜负彩一等奖池 36.5%（税前 44.9%）；V1/V6 现在用税前奖金，也没有 500 万封顶。
5. **CR-cand-1（人群多买平局）的 mechanism。** 胜负彩对照里平局系数最多是任九的一半以下，任九的人群又明显偏选热门场；不宜按「全国人群多买平局」签。
6. **改规则类出口的门槛。** 九个进族实验里只有 F10 过 BH/BY 线；是否要求 t≈3 或第二窗口复现。
7. **售日重研的不对称门槛**：升档难于降档（依据是类比文献，本轮没有本地数据）。
8. **文档措辞**：`docs/ARCHITECTURE.md` §3.3 的「b≈1 意味着市场口径下任何形状的期望回报都≈返奖率」与 T8 的结果不一致（b 是热场 1.12、冷场 0.74 的混合），是否改写。
