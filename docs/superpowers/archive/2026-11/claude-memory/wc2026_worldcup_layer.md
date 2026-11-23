---
name: wc2026-worldcup-layer
description: 2026-06-11 世界杯专题层全套落地——jczq-today 内嵌 §E 赛事预测 + jczq-report PDF 日报 + SOP 第 6 条收尾动作
metadata: 
  node_type: memory
  type: project
  originSessionId: afa95956-1712-4394-8440-e002500d424a
---

2026-06-11(开幕日)把 Nutmeg 改造成世界杯预测专题工具,方案 B(单一入口内扩展),
spec `docs/superpowers/specs/2026-06-11-jczq-worldcup-2026-design.md`,
plan `docs/superpowers/plans/2026-06-11-jczq-worldcup-2026.md`,Subagent-Driven 执行 19 任务全部落地。

**架构**:`nutmeg/services/worldcup/` 子包(tournament/results/ratings/calibration/sim/
packet_section/report_data/charts/report_pdf);tiered 引擎选腿规则零改动;
`is_wc_active` 日期门控(2026-06-11~07-19),窗口外管线与改造前逐字节一致,7/19 后自动退役。

**关键事实**:
- 蒙特卡洛 seed=sha256(run_date),N=20000 实测约 3s;市场锚定(euro_fair_prob)优先于攻防两维 Elo
- Elo 种子来自 eloratings.net 的 World.tsv 数据端点(JS 主页抓不动,TSV 是真数据源)
- 竞彩淘汰赛盘口=90 分钟,AET/PEN 的 90 分钟必为平局;PEN 晋级方靠 Fixture 新增 penalty_home/away 字段
- 校准闭环 `wc2026/calibration-log.jsonl`,n≥15 且(|λ残差|>0.3 或 Brier 落后市场>0.05)才渲染 🟨 警示([[jczq-5-30-calibration]] §30 元规则分册)
- PDF 渲染坑:NutmegCJK 缺 −/•/emoji 字形,「−13%」会变「13%」语义反转——自产文案一律 ASCII 减号

**每日流程(SOP 第 6 条,CLAUDE.md/AGENTS.md 双写)**:答完 §C → 写
`judgment-answers.json` → `uv run nutmeg jczq-report --date today --dispatch-telegram --no-dry-run`。
launchd 5 任务:12:00 daily-today 出包 / 18:00 wc-refresh(--refresh-check 场次集合变化才重出)/
20:00 wc-report 兜底(--if-missing)/ 08:00 tiered-review 文字 + 08:10 wc-review-8am 迷你 PDF。

**6/12 增补——评判员观点层**(用户反馈"报告没观点"后落地,spec
`2026-06-11-wc-judge-opinion-layer-design.md`,详见 [[wc-report-bold-opinion-feedback]]):
SOP 第 6 条 b 步=以评判员身份写 `predictions.json`(每场判定+比分+看球理由+信心,
**敢偏离市场**;信心 ≥4 在售场次出 ¥15 评判员票;冠军 pick 明确一队)。jczq-report
自动对账最近 3 天 → `wc2026/judge-ledger.jsonl` 记分牌(判定/比分/爆冷命中率 vs
跟热门基线,LEDGER_START_DATE=2026-06-12 之前不算缺席)。日报头版=「今日判定」。
首日判定:韩国 2-1 捷克、加拿大 2-0 波黑、冠军 pick 西班牙。

**6/12 补完**:伤病信号已真实接线(`0ab760e`,默认装配 injuries_fetcher,每天 +1~7 次
API 调用,缺席≥3 人 atk/dfn ×0.95 本场有效);市场 Brier 对比已完整(`8c62ccf`,
anchor_probs 随 sim 落盘、次日校准回读,旧 sim 文件兼容)。

**仍待办**:淘汰赛 UTC 日期是媒体开球时间换算的,API-Football 挂出淘汰赛 fixture 后要对账
(results.py 按 UTC 日 join);评判员票的 odds 需在判定时从在售盘面抄入,缺则盈亏记
null 人工补结。
