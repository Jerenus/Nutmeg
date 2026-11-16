# 前沿调研后的改造计划（2026-11-16）

> 来源：`reports/足球预测前沿与 Nutmeg 借鉴.md`。按本仓惯例，本文件只留未完成项。
> 已完成项的读数与结论在 `docs/superpowers/evidence/2026-11-16-frontier-retrofit.md`；代码改动见 `docs/ARCHITECTURE.md` 版本记录 v1.13、v1.14。

## 已完成（指针）

| 任务 | 落点 |
|---|---|
| 止损数字更正 | `docs/ARCHITECTURE.md`、`nutmeg/gym/run.py` |
| 偏差修正去水函数 | `nutmeg/data/prices.py::devig_power` |
| 去水指数标定 | `experiments/prescreen/2026-11-16-devig-exponent.py` |
| 族级审计 | `experiments/prescreen/2026-11-16-family-audit.py` |
| 登记时打印可检出效应 | `rsi_prereg.mde_line`、`rsi register` |
| 奖金缓存留奖池余额 | `nutmeg/gym/prizes.py`（`pool_after`，26065 起） |
| 滚存期望行 | `nutmeg/decision/pool_ev.py`、`nutmeg crowd pool` |
| 胜负彩平局对照 | `experiments/prescreen/2026-11-16-sfc-draw-control.py` |
| 任九分组斜率 | `experiments/prescreen/2026-11-16-renjiu-group-slope.py` |
| 选场杠杆的模型推演与实现值对照（结论：不成立） | `experiments/prescreen/2026-11-16-renjiu-cold-nine.py` |
| 研究记录：检索次数、原句在页、荐彩赔率页 | `claude_models`、`research_sources`、日报「研究成本」行 |
| 边线场 | `nutmeg/decision/tier_edge.py`、`nutmeg judgment tier-edges` |
| 审票 V6 税后提示 | `nutmeg/decision/review.py` |
| F18 对照臂读数（可重跑） | `experiments/prescreen/2026-11-16-f18-control-arm.py` |
| 承重事实独立核验工具 | `nutmeg/decision/fact_check.py`、`nutmeg research fact-check` |
| 分析包命令：奖池行、边线场、热门带读法、升档难于降档 | `.claude/commands/zucai-packet.md` |

由我定案（依据 2026-10-06 的授权）：belief 不切换去水口径；售日重研升档难于降档；「热门带」列的读法。理由在证据 8.5。

## 未完成

1. **独立核验试点本身还没跑**：工具已就绪并在沙盒试过一场。试点要连跑约 10 期、每期约 $3.5，看「相反」的比例和「纠正会不会改变许可」。没有接定时，要在每期研究到齐后手动 `uv run nutmeg research fact-check --issue <期>`。
2. **F18 对照臂要等样本**：现在有证组只有 4–6 场，读数没有意义；n≥30 后重跑脚本。
3. **评分与市场背离护栏**：等别名缺口再出事时做。
4. **队级名气溢价**：已有 CR2（热门且关注度前三）在测同一件事，n=27/30，不另开。

## 待 Jun 签（已起草为提案，`uv run nutmeg inbox list`）

| 提案 | 内容 | 默认 |
|---|---|---|
| P-2b35951f | 档位线两侧 2pp 设边线区，带内不翻转默认动作 | 到期不做 |
| P-6736c958 | 审票 V1 改按税后口径 | 到期不做 |
| P-04cd21af | F18 补到期日；改规则类出口要求 t≥3 或第二窗口复现 | 到期不做 |
| P-224a5da2（旧） | CR-cand-1 签字：已挂上胜负彩对照的证据，建议不签 | 到期不做 |
