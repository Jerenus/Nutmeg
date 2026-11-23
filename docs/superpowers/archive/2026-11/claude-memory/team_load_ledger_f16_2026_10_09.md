---
name: team-load-ledger-f16-2026-10-09
description: 球队损耗台账（只展示）+ F16 赛程负荷实验已登记（Jun 2026-10-09）；回放零效应、预期证伪；低级别联赛覆盖缺口标「?」
metadata:
  node_type: memory
  type: project
  originSessionId: e28c07e7-e6e5-49cc-ae67-e2f0bb9f21f1
  modified: 2026-10-09T02:18:47.773Z
---

2026-10-09 Jun 要「前两周 + 后一周的疲劳值参数，含伤病」→ 做成**测量仪不是判断参数**（commit 734cc5a7）：
`nutmeg/decision/team_load.py` 出场索引（jc-history + 体彩板面 + 足彩期次，队名经种子别名表）→ 每队 休息天数 / [D−14,D−2] 场数 / 下一场 / 长歇 + rubric 伤停；
台账 `jczq/daily/<日>/team-load.json`、`zucai/<期>-team-load.json`（已开球行冻结）；初判包「损耗」列只看不拨动；`research refresh` 旁支自动写。

**F16 已登记**（`experiments/registry/F16.json`，窗口 2026-10-10 起，n_min 150，CI 上界 >0 即证伪）：14 天场数差 ≥2 时更密一方被高估。
义务 instrument `nutmeg rsi team-load --day {day}`（写台账 + 逐场履约，同 F5 price-band 模式）；语料行顶层 `team_load`；`grade_f16_prospective` 进 PROSPECTIVE_ADAPTERS 与 GRADED_EXPERIMENTS。

**Why:** 事前粗测休息天数差已被定价（n≈550/档残差≈0）；登记前回放主判据 n=598 −0.8pp CI[−4.6,+2.9]＝零效应。单边密集子格 −6.0pp n=136 是看过才挑的，**没换判据**（看结果再选题）。预期约两个月后证伪——证伪本身是目标函数的一部分。

**How to apply:** 别把「损耗」列当拨动依据；赛季中休 >30 天标「?」＝没上板的德乙/法乙/北欧/杯赛场次缺失（26136 实测 34–56 天）。要补覆盖需按队拉完整赛程的数据源（另议）。证据 `docs/superpowers/evidence/2026-10-09-team-load-replay.md`。关联 [[rsi_experiment_persistence_landed]]、[[rule_diet_2026_09_27]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐损耗台账+F16赛程负荷已登记(2026-10-09)·只展示不拨动·回放零效应预期证伪](team_load_ledger_f16_2026_10_09.md) — `nutmeg load ledger`/`rsi team-load`；初判包「损耗」列；休>30天标「?」＝低级别联赛覆盖缺口
