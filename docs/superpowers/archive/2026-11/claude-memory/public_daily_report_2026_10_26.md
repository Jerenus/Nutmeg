---
name: public-daily-report-2026-10-26
description: "对外当日报告 `nutmeg day report`（2026-10-26 Jun「先从可迭代的当日比赛分析报告起步，方便分享到各平台；不做 app」）——一份数据出手机长页/长图/500网纯文本，重跑出新版，赛后自动加说中"
metadata:
  node_type: memory
  type: project
  originSessionId: 7794dba6-dd4d-40e8-9927-ba9b8c19317c
  modified: 2026-10-26T07:11:20.761Z
---

2026-10-26 Jun 定方向：用户端先做**对外可分享的当日报告**，不做 app（只服务他自己意义不大）。

已落地（未 commit）：`nutmeg/decision/public_report.py` + 模板 `templates/report/day.html` + `nutmeg day report [--png] [--no-copy] [--set 周一003=31] [--note 周一003=文字]`；brief 作业每次刷新自动出新版，results 作业赛果封存后给板面日出赛后版。产物在 `daily/<日>/report.{html,artifact.html,txt,png,json}`，版本账 `report-history.jsonl`，文字稿缓存 `report-copy.json`（按研究输入哈希）。

要点：文字稿每场一次 sonnet 改写，强制无拉丁字母+禁用词表（来自 [[feedback-500com-posting-style]]），不过就重试一次再退骨架；联赛/队名取体彩板面中文简称，板面快照下午丢早场，所以每版把名字记进 report.json 后续合并；近三十天「说中 vs 按可能性本该说中」并排（首跑 325 场 252 vs 241）；Jinja 里 `m.copy` 会取到 dict.copy，字段名用 `words`。

**Why:** 分享要无内部口径、可持续更新、赛后诚实对账才有信誉。
**How to apply:** 被平台拦词时把词补进 `FORBIDDEN_PUBLIC`；足彩期不重叠竞彩的场次尚未覆盖；29 场的日子长图约 1.6 万像素，社交平台可能需要分页。第一版页面 https://claude.ai/artifact/7wd5UThPnJVFPEX33KAytZ


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐对外当日报告 `nutmeg day report`(2026-10-26 Jun 定·不做 app)·一份数据出长页/长图/500网纯文本·brief 作业自动出新版·赛后自动说中对账·未 commit](public_daily_report_2026_10_26.md) — 被拦词补 FORBIDDEN_PUBLIC；足彩非重叠场未覆盖
