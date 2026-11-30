# 系统一工作版：局面标签 + 收缩校准 + 盘口走向账 + 风格台账（设计稿）

日期：2026-12-01。来由：Jun 11-30「需要它面对不同比赛特性更为敏感，样本量提升时准确率逐步提高」，
12-01「需要写成设计稿，然后实现」。并入 11-30 提过、尚未落稿的「系统一工作版」四块（校准块、风格台账、
局面标签、月度命令）。

## 1. 目标与非目标

**目标**

1. 每场比赛赛前由代码贴一组**局面标签**（赛事性质、赛程负荷、人员结构、研究判断），可复现、可统计。
2. 对每个局面，给出它在历史上让「热门胜 / 平局 / 五类比赛类型 / 盘口走向」偏离市场多少，
   用**收缩**估计：样本少时修正量接近 0（照市场），样本多了才逐步放大，并标出 n 与区间。
3. 每场赛前给出一张**局面卡**（影子）：触发了哪些局面、合起来对市场的修正建议、预期盘口走向。
4. 把预期盘口走向**前瞻记账**，开球后按终盘价结账；每月出一份样本外读数，看「样本多了是否更准」。
5. 赛后**风格台账**：按联赛 × 月追踪五类比赛类型的实际出现率对市场隐含（Jun 11-30 Request B「追踪风格分布」）。

**非目标（本次不做）**

- 不改 belief、档位、许可条件、默认动作、初稿、票形字典；局面卡只写侧车文件。
- 不进分析包页面（等 Jun 签 P-8b642a9f 后另开一步，见第 9 节）。
- 不在 RSI 登记实验、不改 `.env`、不装 launchd、不改已有 `.nutmeg-data` 文件。
- 不动类型表 t0、不动本地 GLiNER 模型与它的测试月（2026-12 仍归 r4en）。
- 战意枚举（P-6bd45dd3 未签）只留接口，不实现。

## 2. 现状（为什么这样设计）

- 概率层等于市场：11 月 438 场里 1 场系统概率与市场不同。本地模型生产里没被调用过，折外区分度不高于市场。
- 以赛果为目标的预筛三轮都没找到稳定因子（样本 ~1,000 场，1pp 级效应验不出）。
- 11-30 盘口走向门：研究结构字段领先市场 0.6–1.5pp，82 个检验 13 个过族、分层不变
  （`docs/superpowers/evidence/2026-11-30-clv-gate.md`）。盘口走向噪声约为赛果的 1/13。
- 比例去水系统性低估热门 2–3pp（外部 5.5 万场），`tier_edge.corrected` 修正后大部分消失。

所以：已知偏差先修（基线）；局面效应用带收缩的联合估计（岭回归，日分组交叉验证选强度），
让「样本多了自然放大」写进机制；信息量小的效应先用盘口走向这把细尺子验。

## 3. 结构

```
研究 JSON + 读判时价 + 赛事名 + 损耗台账
        │  s1_situations.view_*()     （训练与打分共用一个视图，两边不各写一套）
        ▼
   MatchView ──► situations()  局面标签（规则，确定性）
        │
        ├─ 训练：decision-samples-v1（+ s1-scores 补比分）→ s1_calib.fit()
        │        每个目标：残差 = 实际 − 基线；岭回归；按比赛日 5 折选 λ；
        │        产物 .nutmeg-data/models/s1-situ-<截止日>/model.json（新目录）
        │
        └─ 打分：research situations --issue/--day → situ-<场次>.json（侧车，影子）
                 含：局面、各目标修正、预期盘口走向、模型版本
月度：research s1-monthly --month M
        ├─ 用 < M 的数据拟合，给 M 打分 → 样本外读数（对基线、对只拟合常数）
        ├─ 结账 M 的侧车：预期盘口走向 vs 实际（终盘 − 读判时）
        └─ 风格台账：联赛 × 月，五类类型 实际 vs 隐含
```

## 4. 局面标签（块 A，`nutmeg/decision/s1_situations.py`）

每个标签是一条只看赛前信息的规则；字段缺失时返回 None（不算命中也不算未命中，拟合时该列按 0 计并另记缺失）。

| id | 名称 | 判定 | 来源 |
|---|---|---|---|
| `band_A` / `band_B` / `band_b` / `band_C` | 热门价格档 | 读判时修正去水后热门概率按 `tier_edge.TIER_LINES` 分档（D 为参照） | 价格 |
| `fav_away` | 客队热门 | 热门是客队 | 价格 |
| `close_match` | 两边接近 | \|p主 − p客\| ≤ 0.15 | 价格 |
| `cup` | 国内杯赛 | 赛事名含 杯/Cup/Pokal/Coppa/Copa del/Taça/锦标赛（不含洲际与国家队） | 赛事名 |
| `continental` | 洲际俱乐部赛 | 欧冠/欧罗巴/欧协联/亚冠/解放者杯/南美杯 等 | 赛事名 |
| `national` | 国家队 | 世界杯/欧国联/国际赛/友谊赛/预选赛/亚运 等 | 赛事名 |
| `fav_short_rest` | 热门短休 | 热门休息 ≤3 天 | 损耗台账 |
| `fav_less_rest` | 热门少休 | 热门比弱方少休 ≥2 天 | 损耗台账 |
| `fav_next_soon` | 热门马上还有比赛 | 热门下一场在 3 天内 | 损耗台账 |
| `long_break` | 长歇后 | 任一方长歇（台账 `long_break`） | 损耗台账 |
| `anchor_fail` | 锚方 fail | 研究 `anchor_integrity == fail` | 研究 |
| `hole_fav` | 洞在热门 | 研究洞位相对热门＝fav | 研究 |
| `fav_absence` | 热门有缺阵 | rubric 热门一侧 F_absence＝yes | 研究 |
| `dog_absence` | 弱方有缺阵 | rubric 弱方一侧 F_absence＝yes | 研究 |
| `spine_gap` | 中轴不完整 | rubric S_spine_intact＝no，或许可问 q1＝false | 研究 |
| `fav_overpriced` | 研究说热门高估 | 研究 market_read＝overpriced，或 rubric M_market_read＝overpriced_fav | 研究 |
| `turmoil` | 更衣室动荡 | 无方向旗含 dressing_room_turmoil | 研究 |
| `two_way` | 两头不稳 | 无方向旗含 two_way_instability | 研究 |
| `dog_route_real` | 弱方路线真实 | 翻车标签 real 或 strong | 研究 |
| `crash_candidate` | 崩塌候选 | rubric S_crash_candidate＝yes | 研究 |
| `context_flag` | 有情境旗 | 许可问 q4＝false | 研究 |

- 赛事名分类：`competition_kind(name)` → league / cup / continental / national（中英文关键词表一处维护）。
- 热门、热门一侧都按**读判时价**定；视图里同时记「修正去水」的三面概率，基线用它。
- 战意（P-6bd45dd3 签后）与赛前局面表里的「换帅初期、风格预期」等，后续以新标签加入；加标签要升视图版本号。

视图 `MatchView`（dataclass）：`key, day, kickoff, fair（读判时比例去水）, fair_c（修正去水）, fav, fav_side,
competition, load{fav,dog}, research{…}, result{face, ft, ht}|None, closing_fair|None`。两个构造器：
`view_from_sample(row, scores)`（训练）与 `view_from_live(research_path, research, fair, load_row, competition)`（打分）；
研究字段的抽取复用样本表同一函数（把 `experiments/decision_samples_build.py` 的 `research_block` 与
`hole_from_research` 挪到 `nutmeg/decision/research_view.py`，建表脚本改成 import——只挪不改，
保证训练与打分读同一份口径）。

## 5. 基线：已知偏差先修（块 B）

| 目标 | 基线 |
|---|---|
| 热门胜、平局 | 修正去水（`tier_edge.corrected`）后的热门面、平面概率 |
| 五类类型（翻车、闷局平、互相保守、对攻、一边倒） | `match_types.implied(fair_c)`：同一类型规则套在修正去水的比分矩阵上 |
| 盘口走向（热门、平局） | 0 |

基线一律只用赛前价；残差＝实际 − 基线。模型只学剩下的部分。

## 6. 收缩校准（块 C，`nutmeg/decision/s1_calib.py`）

- 每个目标一个线性岭回归：`残差 ≈ b0 + Σ β_s·x_s`，x 为 0/1 局面列；b0 不罚、β 罚 λ‖β‖²。
- λ 从网格（含「只拟合常数」与「什么都不学＝市场」两个端点）里按**比赛日分组 5 折**选，
  用「一倍标准误」规则：比最优多出的折外均方误差不超过这份多出量自己的标准误（按比赛日聚合、配对）
  就算打平，打平的 λ 里取最大的；同时报折外 Brier（概率目标）对基线的差与日簇自助区间。
- 收缩就是机制：样本少 → 交叉验证选大 λ → β 接近 0；样本多 → λ 变小 → β 放大。
  每个 β 附 n（该局面命中场数）与日簇自助 95% 区间（固定 λ 重抽 300 次）。
- 预测：概率目标 = clip(基线 + 预测残差, 0.01, 0.99)；盘口走向直接报 pp。
- 产物 `model.json`：视图版本、截止日、样本指纹、每个目标的 {λ, b0, β, n, CI, 折外读数}、特征列表。
- 防泄漏：只用截止日之前开球、研究为前瞻（`prospective=True`）的行；同一场去重（主客 + 开球日）。
- 无 sklearn：岭回归用 numpy 闭式解；结果用 `scoring` 等现有唯一实现，不另写 devig / brier。

## 7. 盘口走向账（块 D）

- `research situations` 给每场写侧车 `situ-<场次>.json`（新文件；命名规则同 `s1-`、`supplement-`），
  内含：局面列表、各目标基线与修正后概率、预期盘口走向（热门、平局，pp）、模型目录与指纹、写入时刻。
- 结账：`research s1-monthly --month M` 读该月侧车，与样本表里的读判时价 / 终盘价配对，
  报「预期走向 vs 实际走向」的相关、按预期方向分组的平均实际走向、对「预测为 0」的均方误差差与区间。
- 这是影子账，不是 RSI 登记；登记要 Jun 签（P-8b642a9f）。

## 8. 风格台账（块 E，`nutmeg/decision/s1_style.py`）

- 赛后按 `match_types.label_post` 打五类标签，按 联赛（`competition` 原名）× 开球月 汇总：
  n、各类实际出现率、修正去水下的隐含率、差（pp）、平局率、场均进球。
- 月度命令写 `.nutmeg-data/s1/monthly/<M>/style.md` 与 `.json`；n<10 的格只列不读。

## 9. 命令与文件

| 命令 | 做什么 | 写什么（全部新文件） |
|---|---|---|
| `nutmeg research s1-fit --cutoff YYYY-MM-DD` | 用截止日之前的样本拟合 | `.nutmeg-data/models/s1-situ-<cutoff>/model.json` |
| `nutmeg research situations --issue <期> \| --day <日> [--model-dir]` | 局面卡（影子） | `situ-<场次>.json`；终端逐场一行 |
| `nutmeg research s1-monthly --month YYYY-MM` | 样本外读数 + 走向结账 + 风格台账 | `.nutmeg-data/s1/monthly/<M>/{report.md, report.json, style.md, style.json}` |

`--model-dir` 缺省取截止日 ≤ 当天的最新 `s1-situ-*`。没有模型时只写局面、不写修正。

**启用步骤（都要 Jun 当次同意，本次不做）**：① 签 P-8b642a9f 后，分析包逐场卡加「局面与预期走向」一行
（只在边线与硬币格处提示）；② RSI 登记盘口走向前瞻实验；③ 把 `research situations` 接进定时链；
④ 战意枚举签后作为新标签加入。

## 10. 测试与验证

单测（`tests/decision/test_s1_situations.py`、`test_s1_calib.py`、`test_s1_style.py`、CLI 冒烟）：
- 每个标签：命中、未命中、字段缺失返回 None；赛事名分类的中英文样例；热门在客队时 fav/dog 侧映射正确。
- 两个视图构造器对同一场给出同一组标签（训练 / 打分口径一致）。
- 岭回归：合成数据上恢复已知 β；纯噪声时交叉验证选到大 λ（β≈0）；n 加大时 β 向真值靠近。
- 基线：修正去水与 `implied` 只走唯一实现；`test_single_source` 不报新副本。
- 风格台账：小样本手算核对；n<10 标「只列」。
- 侧车与结账：临时数据目录上端到端；不改任何已有文件（测试里比对写前写后的已有文件指纹）。

真实数据验证（结果写进证据文档新一节）：
- `s1-fit --cutoff 2026-12-01`：每个目标的 λ、折外读数、β 与区间。
- `s1-monthly --month 2026-11`：用 < 11-01 拟合、给 11 月打分的样本外读数。**注意**：11-30 的盘口走向预筛
  用过 11 月数据，局面列表的选择参考了它，所以 11 月是「半样本外」；真正的样本外从 12 月侧车开始。
- `research situations --issue 26175` 与当日竞彩：侧车落盘、`s1-` 类型卡与研究原件字节不变。

## 11. 第二阶段（不在本次）

- 本地 GLiNER 模型改学盘口走向（目标噪声小一个量级），按 `/s1-experiment` 规矩只在训练段验证；季度节奏不变。
- 价格类标签（档、客队热门、接近度、赛事性质）用外部 5.5 万场先打底，给自家估计当先验。
- 足彩独有场缺终盘价：补源后盘口走向账才覆盖足彩。

## 12. 风险

- 研究字段的写法随契约版本变（v1/v2）；视图只认 v2 字段，旧行按缺失处理。
- 局面之间相关（锚方 fail 与洞在热门常同时出现）：岭回归联合估计，展示单个 β 时注明「控制了其他局面」。
- 样本 ~1,000 场，多数 β 会被收缩到接近 0——这是预期行为，不是故障；读数如实报。
- 价格来源两边不全同：训练的「读判时价」取样本表 `price_read_time`（缺则 `price_sporttery`），打分取类型卡同一份
  `card_fair`（系统交给分析员的价）。盘口走向的训练目标是 `price_read_time → price_closing`（`closing_odds.*`），
  打分时预期走向相对的是 `card_fair`。侧车里记下价格出处，月度结账按出处分开报。
