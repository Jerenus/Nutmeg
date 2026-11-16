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

## 未完成（按优先级；理由见报告末节「落地回看」）

1. **任九 V1 重新锚定**：V1 对任九从不否决（1,264 次预审 0.82–0.86），实现值只有它的三到四成。等 P-d5074390；签了就做「截距锚到 0.64」。
2. **奖金模型重拟合与按时间留出的实现值校准**：现行系数是 10-01 用 41 期拟合的；试两斜率与「全体平均＝0.64」约束，按时间留出段验证。零模型费用，我可做；切换口径交 Jun。
3. **独立核验试点续跑到约 10 期**：已跑三期 125 条（证据 8.8）；起 26166 截止日备料后自动跑、只核可单选档 A/B/b，约 $1.3/期（证据 8.9），每期分析包 §5 记「事实反证账」。约十期后看：反证改了几场④或档位、那几场开了什么、反证事后对不对，再定长期去留。竞彩泳道仍手动（`research fact-check --day`）。
4. **人群反推方法在有真值的奖池上验证**：瑞典 Stryktipset 公布逐场份额，数据可得性未查。
5. ~~预筛也记一笔试验账~~：已由 `nutmeg rsi prescreen run|ledger` 做到（试验账 `experiments/prescreen/trials.jsonl`，揭过留出段的做族级 BH）。旧的 23 份手写脚本不回补。
7. **RSI 快道修正案**（P-f01e77cd，草案 `specs/2026-11-16-rsi-fast-lane-design.md`）：第①条的两道已按 Jun 对话同意实现（证据 8.10）；第②条序贯三看、第③条到期日待签，签了约半天实现。Jun 要本人在提案上记答复（`uv run nutmeg inbox answer P-f01e77cd --verdict modify --words "…"`）。
6. **F18 对照臂等样本**；**gym verify 26132 的 +386 旧差额**原因未查。

不做：重建 Elo/Poisson、市场残差模型、首发模型、图网络、更多智能体、选场杠杆（已被实现值否定）、队级名气溢价（CR2 在测）、评分护栏（等别名缺口出事）。

## 待 Jun 签（已起草为提案，`uv run nutmeg inbox list`）

| 提案 | 内容 | 默认 |
|---|---|---|
| P-2b35951f | 档位线两侧 2pp 设边线区，带内不翻转默认动作 | 到期不做 |
| P-6736c958 | 审票 V1 改按税后口径 | 到期不做 |
| P-f01e77cd | RSI 快道：按出口分道 + 序贯三看 + 必带到期日（取代 P-04cd21af 的 t≥3） | 到期不做 |
| P-04cd21af | F18 补到期日；改规则类出口要求 t≥3 或第二窗口复现 | 到期不做 |
| P-d5074390 | 任九 V1 重新锚定（现在从不否决） | 到期不做 |
| P-224a5da2（旧） | CR-cand-1 签字：已挂上胜负彩对照的证据，建议不签 | 到期不做 |
