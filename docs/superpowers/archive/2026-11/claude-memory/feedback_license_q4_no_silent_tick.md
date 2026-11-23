---
name: feedback-license-q4-no-silent-tick
description: 2026-10-24 Jun 批三条（26148 复盘讨论）：①六条件④「无欧战轮换」不许靠「未官宣」记 ✓——锚方 rest≤4 且上场欧战/杯赛且停售前无名单 → ④ 记「?」＝不成立，宁可多期空仓；②损耗台账先修覆盖（API-Football 全联赛日程按日落盘，愿付费回放）再谈判据；③「每条胆靠什么成立、哪条信息停售前拿不到」由机器在 A 三屏 §2 胆表完成，不留到桥上问
metadata:
  type: feedback
---

2026-10-24 26148 复盘讨论，Jun 对三问全部答「可以」：

1. **停售早于首发的板，④ 记 ? 等于不成立，接受更多期空仓**。机械判：读 `<期>-team-load.json`，锚方 `rest_days ≤4` 且上一场欧战/杯赛、本场名单停售前看不到 → ④ ✗；研究契约新增 `license_questions.q5_no_rotation_window`（false 同义）。只改胆的资格、不改 P（F16 回放 n=598 −0.8pp 负荷已定价）。已写进 `.claude/commands/zucai-packet.md` §1 条件列、RULEBOOK「仍为满级」规则 a 补条、RUNBOOK B5e。
2. **台账覆盖**：`nutmeg load fetch-schedule` → `schedule/apifootball/<日>.json`，`build_index` 读它；launchd `com.nutmeg.schedule.fixtures` 每日 10:05 拉 today±1（免费档窗口；回放要付费档，Jun 说愿付费——付费升级需 Jun 本人操作）。
3. **胆表加列「停售前拿不到的信息」**，机器在 A 三屏填（靠什么成立 / 名单几点出 / 上场欧战距今几天 / 台账旗）；桥上第一句复述它再谈票形。

**Why:** 26148 唯一许可胆斯图加特欧冠后 3 天六换 2-3 负，表里「未官宣记 ✓」；台账当晚已标「单边密集:home」却没接进许可证；当天十轮对话九轮是构票。26149 当日即按新规则把 1 阿森纳 5/6 改 4/6（欧冠后 2 天、首发与停售同刻）→ 许可胆只剩 11 拉齐奥 → 1单8双 W1d ¥512 P 12.50% 或空仓。
**How to apply:** 每期 §2 胆表必带「停售前拿不到的信息」列；凡要等停售后才知道的信息（名单/轮换/门将）不得记 ✓；台账的「长歇 >30 天」在低级别联赛累计满 14 天前仍当覆盖缺口读。相关：[[zucai-26148-retro]]、[[team-load-ledger-f16-2026-10-09]]、[[zucai-26149-packet-a]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⚠️⚠️六条件④不许靠「未官宣」记 ✓·胆表加「停售前拿不到的信息」列·台账覆盖走 API-Football 日程(2026-10-24 Jun 批三条)](feedback_license_q4_no_silent_tick.md) — rest≤4+欧战/杯赛+停售前无名单→④ ?＝✗，宁可空仓；研究 q5_no_rotation_window；launchd schedule.fixtures 10:05
