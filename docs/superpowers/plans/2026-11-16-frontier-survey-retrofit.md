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
| 任九 V1 实现值校准；V1 行加「只能当上界读」 | `experiments/prescreen/2026-11-16-v1-calibration.py`、`review.RENJIU_V1_NOTE` |
| RULEBOOK 十：人群平局对照读数（不改规则） | `docs/sop/RULEBOOK.md` |
| 分析包命令：奖池行、边线场、热门带读法、升档难于降档 | `.claude/commands/zucai-packet.md` |

由我定案（依据 2026-10-06 的授权）：belief 不切换去水口径；售日重研升档难于降档；「热门带」列的读法。理由在证据 8.5。

## 未完成（2026-11-16 收尾时）

1. ~~奖金模型重拟合~~ **2026-11-17 已做**（`evidence/2026-11-17-prize-model-refit.md`）：三个事先候选都没过时间留出，`prize-model.json` 不换；胜负彩补二等奖会更松，不做；「同形历史实现回报」并列展示待 Jun 定。
2. **独立核验试点**：起 26166 截止日自动跑、只核可单选档（约 $1.3/期，订阅额度内）；每期分析包 §5 记「事实反证账」，约十期后定长期去留。
3. **人群反推方法在有真值的奖池上验证**：瑞典 Stryktipset 公布逐场份额，数据可得性未查。
4. **F18 对照臂等样本**；**gym verify 26132 的 +386 旧差额**原因未查。
5. **提案签字**：P-f01e77cd、P-6736c958、P-2b35951f、P-14732093 已按授权实现，P-d5074390、P-224a5da2 定案不做；提案状态要 Jun 本人用 `uv run nutmeg inbox answer` 记。

不做：重建 Elo/Poisson、市场残差模型、首发模型、图网络、更多智能体、选场杠杆（已被实现值否定）、队级名气溢价（CR2 在测）、评分护栏（等别名缺口出事）。
