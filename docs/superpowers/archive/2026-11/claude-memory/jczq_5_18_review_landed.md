---
name: jczq-5-18-review-landed
description: 5/18 回测（过渡日）+ 落地 bold-combo spec §14 欧赔快照 + §15 主题剧本票
metadata: 
  node_type: memory
  type: project
  originSessionId: 401123d1-d455-4106-af77-7f43b56e0ad7
---

2026-05-18 是过渡日：bold 引擎当天才落地，debate 模板（claude-analysis/human-notes）
空着没填，**无人工最终票、无真实注金记录**。当天自动派发的 `report.md` 仍是
**已退役的老 Poisson generator**（A/main/inspiration/contrarian/false_signal/extreme）。

## 回测结果

**老 generator（实际派发，launchd 复盘的就是它）**：A 稳健底仓
（001 hhad让负 × 002 hhad让负 @2.46）✅ 2/2 整票命中；main/inspiration/
contrarian/false_signal/extreme **全灭**。A 的 hhad让负 让球底仓**连续第 4 天救场**
（5/13/14/15/18）。003 厄格里特vs哥德堡（瑞超）okooo **漏抓无赛果**。

**bold 引擎回放（`--replay 2026-05-18`，go-forward 路径）**：稳健底仓 + 5 张大胆票
**0/6 全灭**。比分腿 002 1:2 / 001 2:1 是实际 2:3 / 1:1 的镜像近失。

## 五条发现 → 已处理

1. anchor 锚选 had 直选最低赔 favorite，5/18 两场 ~2.1 伪热门全输 —— 观察项，未改
2. 5 张大胆票同几条腿排列 → **§15 修**
3. 让球腿系统性全「让平」 → §15 主题归类至少把它们标成「平局收割」
4. **replay chaos=0 引擎跛脚**：`run_bold_combos_multimarket` 的 replay 分支从不抓
   欧赔、也从不快照 → conflict/drift/dispersion 恒 0 → **§14 修**
5. 003 无赛果（okooo 漏抓）—— 知识面缺口，未在本轮处理

## 落地：bold-combo spec §14 + §15（commit 7a78122 docs / 94fa344 / a668ef9）

**§14 欧赔快照可复现** —— `persist_bold_odds_snapshot`/`load_bold_odds_snapshot`
把 `collect_bold_odds` 结果落 `daily/<date>/bold_odds.json`（`MarketOdds` 经
`dataclasses.asdict` 序列化）。live 跑存、`--replay` 读回重建。快照缺失（5/18 及
更早）→ `{}` 优雅降级体彩-only。5/19 起的 live 跑回放才完整复现；5/18 之前的回放
仍跛脚（无快照）。

**§15 主题剧本票** —— `bold_combos` 改为**一票一主题**：全部合法组合按腿构成归类成
5 个剧本原型（平局收割/冷门比分梦/黑马让球/进球狂欢/全市场混搭），Phase A 每主题取
最高分一张，Phase B 用多样性惩罚补足到 `BOLD_TICKET_COUNT`。归类是描述性的、不改选腿、
不与 §10.2 冲突。渲染：票头带主题名 + 票下 `> 剧本：…` 叙事行。**移除了 `_fold_weights`**
（chaos→fold 硬配额退役，chaos 仍驱动 `chaos_pool_size` 候选池大小）。

测试：bold 套件 80 个、全量 `pytest` 绿；ruff 干净。

## 运营：每日 launchd 已切到 bold 引擎（5/19 落地，commit 71cbd3d）

原每日出方案 launchd（`com.nutmeg.jczq.daily-noon` 跑 `jczq-daily-advisor`）
**2026-05-07 已被移除**，此后无任何自动每日方案。5/19 重建为 bold 引擎：
- `jczq-bold-combos` 新增 `--dispatch-telegram` + `--dry-run/--no-dry-run`
  （复用 advisor/review 的 `TelegramBotClient` + `_telegram_chunks`）。
- 新增 `_resolve_jczq_date`：修了潜伏 bug —— `--date today` 原样把字符串
  "today" 喂进引擎，Sporttery `businessDate` 过滤匹配不到、快照落到 `daily/today/`
  目录。现在 today/yesterday 按 Asia/Shanghai 解析。
- 新 plist `scripts/launchd/com.nutmeg.jczq.daily-bold.plist`，**每天 12:00**
  跑 `jczq-bold-combos --date today --dispatch-telegram --no-dry-run`，已
  `launchctl load` 装好。

## §16 bold 大胆票自动复盘（5/19 落地，commit 31455d5 docs / d57b727 feat）

老 `com.nutmeg.jczq.daily-review-8am` 定级老 advisor 录进 betting DB 的 plan，
advisor 停跑后没数据。落地 bold 引擎自己的复盘 `jczq-bold-review`（新模块
`nutmeg/services/jczq_bold_review.py`）：
- `replay_bold_plan` 用 §14 快照复现当天 `BoldComboPlan`（§14 保证可复现）；
  `grade_leg/grade_ticket` 按 `pick_label`（胜/让平/2球/2:1，与 okooo 中奖项同形）
  对 `OkoooJczqResultProvider` 赛果定级。无赛果的腿 = 待定，不进命中率分母。
- append-only `.nutmeg-data/jczq/bold-review-history.json` 累计每日记录（重跑同日
  幂等替换）→ 报告含「累计趋势」+ 主题对照，让「冷门比分梦 14 天 0/N」自己浮现。
- 诚实框架焊死：🎲 标签、只报命中/未中事实词、无 banned 词、**不回写 decision
  policy / 不调引擎权重**（是复盘不是调参）。
- CLI `jczq-bold-review --date yesterday [--dispatch-telegram] [--no-dry-run]`；
  新 plist `com.nutmeg.jczq.bold-review-8am` 每天 08:00，**已 `launchctl load`**；
  老 `com.nutmeg.jczq.daily-review-8am` **已 `launchctl unload`**（plist 留档可恢复）。
- 实跑验证：`jczq-bold-review --date 2026-05-18` 复现 5/18 bold 票 0/6、003 待定，
  与本会话手动回测一致。

**bold 全自动管线**：`daily-bold` 12:00 出方案+推送 → `bold-review-8am` 次日 08:00
复盘+推送。测试：jczq 全套绿、bold-review 8 个新测试、全量 `pytest` 绿。

关联 [[jczq_bold_combo_engine]]、[[nutmeg_conflict_engine_status]]。
