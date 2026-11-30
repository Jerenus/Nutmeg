---
name: Nutmeg JCZQ daily betting domain
description: Project context for Nutmeg's daily Chinese Sports Lottery (竞彩足球) advisor + review pipeline
type: project
originSessionId: 512f43c9-1260-4d66-9ed7-433493b4f482
---
Nutmeg 项目里有一个每日 JCZQ（中国体彩竞彩足球）顾问 + 赛后复盘子系统。

**Why:** 用户每天用它产出小注娱乐用的多张组合票（main / inspiration / contrarian / false_signal / extreme / stable_base），并在赛后复盘命中情况、迭代策略。最近用户明确反馈：连续几天大冷+反人性机会赔率高但被系统全错过，希望能"打造成有能力把握反人性机会"的工具。

**How to apply:**
- 每日产物在 `.nutmeg-data/jczq/daily/<YYYY-MM-DD>/` (`context.json`、`report.md`、`review.json`、`review.md`)；策略记忆在 `.nutmeg-data/jczq/memory/strategy-memory.json`；多日整理报表在 `.nutmeg-data/reports/`。
- 数据源**只**有 Sporttery 官方计算器 (`getMatchCalculatorV1.qry`)，提供 had/hhad/ttg/hafu/crs 五种玩法的赔率 + 联赛/球队/时间。没有真实足球数据(form/xG/伤停/天气)接入，尽管 `nutmeg/services/popularity.py`、`nutmeg/domain/{tactics,information,event_data}.py` 等模块存在但未被 daily advisor 调用。
- 关键代码：`nutmeg/services/jczq_daily.py`（生成）、`jczq_review.py`（复盘）、`jczq_strategy_memory.py`（策略记忆）。
- 复盘只爬开奖结果（okooo），不抓比赛过程数据；策略记忆只是 hits/misses 计数 + 文本 prompt 拼接，不会反向修改 generator 参数。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[Nutmeg JCZQ daily betting domain](nutmeg_jczq_domain.md) — 用户在 Nutmeg 仓里跑的是中国体彩竞彩足球（JCZQ）+传统足彩每日推荐+复盘系统
