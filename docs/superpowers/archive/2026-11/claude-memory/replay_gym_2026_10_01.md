---
name: replay_gym_2026_10_01
description: 历史回放环境 nutmeg gym（2026-10-01 假期迭代 #1/#3）：134 板面日+42 期精确结算；验收门复现记分牌 −4,721；首轮锦标赛——帽内 max-P 竞彩 −27.6%/任九 −58%（CI 不含 0）、唯一正信号是 ≥0.70 大热但 n 小、换终盘 belief 无用、真票比机器差在结构
metadata:
  node_type: memory
  type: project
  originSessionId: 6fc2eb44-ae28-4393-9a17-d6cc69fb5bb7
  modified: 2026-10-01T06:04:44.618Z
---

**是什么**：`nutmeg gym {prizes-cache|verify|run}`（`nutmeg/gym/`）。板面＝体彩 17:00 快照（策略只见本日在售有 had 的场；早场从 D−1 补录、次日场只供真票结算）；足彩＝期次去水赔率 + 官方奖金缓存 `zucai/official-prizes.json`（100 期，含作废场、一二等奖）。结算走 `settle_slip`（已加半全场 hafu、作废登记 `jczq/void-matches.json`）；足彩任九/胜负彩一二等奖按官方当期每注奖金。运行器按日期顺序推进，宪法 −3,000 月度止损强制空仓并留痕。策略在 `nutmeg/gym/policies/` 登记（flat / jczq_max_p / jczq_ev_filter / jczq_fav_pairs / zucai_max_p / zucai_fav_single / zucai_prescription / real）。

**验收**：`gym verify` 41/41 真票可结算，记分牌覆盖期 gym −4,721 = 记分牌 −4,721（26129/26132 的差只是记分牌把竞彩票折进期次键）。八策略全量 6 分钟。

**首轮结论（evidence/2026-10-01-replay-gym.md）**：
- 帽内 max-P 是亏钱机器：竞彩 −774/2,800（−27.6%，CI[−1,128,−372]）；任九 −7,147/12,312（−58%，CI 不含 0），38 期只中 8 期且全在热板。
- 唯一方向一致的正信号是 ≥0.70 大热（ev_filter 有热门日 +27%、fav_pairs +12%），投入百十元、CI 含 0 → 只够登记 F15/G1 前瞻实验。
- 终盘 belief 与市场 belief 的账几乎一样（钱亏在结构不在判断，与 F9 互证）。
- 9 月同期次：真票 −2,736 vs 机器 max_p +157；同日 −282 vs −14；真票差在共享裸单/倍投/热门外的方向腿。
- 处方票 n=12 的 CI ±¥40k，不能用来说事；足彩 regime（任九奖金分位）是事后口径。
- 月度止损在真票上 09-19 触发（26129 后）。

**历史扩容（#5，2026-10-01 下午）**：`scripts/jczq_history_backfill.py` 从 titan007 JcResult 抓任意日期区间的赛果 + **开奖 SP**（只有开出面的赔率）→ `jczq/jc-history.json`（2025-08-01→2026-05-17：290 天 / 4,516 场）；终盘用 `titan007_closing_backfill.py --results-file jc-history.json` 抓进 `daily/<日>/closing_odds.json`。gym `--history`：SP 板＝终盘作 belief、开奖 SP 派奖、单关一律不开、只支持 had 腿；EV 过滤类策略在 SP 板上没法算。**#6 实力模型前瞻检验＝null**（斜率 −1.6pp，p=0.58，训练/测试窗一致），不再投入（evidence/2026-10-01-team-strength-prospective.md）。

**整赛季样本外结果（上赛季 267 SP 板 / 全跨度 403 天，evidence/2026-10-01-history-expansion.md）**：max_p −16.4%/−20.0%（CI 不含 0，热门越多亏越多）；**fav_pairs 上赛季 −18.8%（CI 不含 0）→ 本季 +12% 是噪声**；大热校准差样本外只剩 +4.7pp（下半季 +2.5 含 0），押热门 ROI@SP −10.9%；冷门 −1.8pp。**当前没有任何策略族在全跨度 ROI 为正且 CI 不含 0——"规则最优"的诚实答案是空仓；G1 先验为负，F15 门槛过线。**

**已登记前瞻实验（2026-10-01，Jun「可以，继续」）**：F15＝终盘 ≥0.70 大热命中−终盘 p（CI 下界<+3pp 证伪，n_min 100 场）；G1＝`jczq_fav_pairs` 平注 ROI（CI 上界<−5% 证伪，n_min 100 出票日，gym 结账）；两者在 10:45 loop 每日结账，窗口 10-02 起。Dream v3「规则最优」不再以 max P 为目标。

**Why:** F9 说 belief≈市场，F14 n=0，Dream n=2——决策层此前从未被量化；假期没有盘，134 天历史是最便宜的样本。
**How to apply:** 出票前 `nutmeg gym run --policy … --from <30 天前>` 看同一规则近 30 天的账；新策略先登记再跑测试窗（最近 30 天）；max P 不再是 Dream 评估器的默认目标（10-31 v3）；30 场大板枚举已裁到 8 场，别放开。相关：[[design_series_2026_10_01]] [[jczq_combos_blind_spots]] [[zucai_26133_retro]]


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐历史回放环境 nutmeg gym(2026-10-01)·验收复现记分牌 −4,721·403 天全跨度：帽内 max-P −20%(CI 不含 0)、大热两两上赛季 −18.8%(本季 +12% 是噪声)、换终盘 belief 无用、真票比机器差在结构；没有任何策略族 ROI 为正](replay_gym_2026_10_01.md) — `gym verify/run [--history]`；策略先登记再跑测试窗；大热校准差样本外 +4.7pp 但押热门 ROI@SP −10.9%（evidence/2026-10-01-history-expansion.md）；实力模型前瞻检验 null
