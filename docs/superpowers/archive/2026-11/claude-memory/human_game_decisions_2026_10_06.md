---
name: human-game-decisions-2026-10-06
description: 2026-10-06 按人性博弈定案剩余待决项 + 落地四个纪律机制（止损/刹车预审否决、审票随票入账、理由先于开球、足彩初稿镜子）；F13 退役不立 F13b；K1 合并 κ≠逐项可读
metadata:
  node_type: memory
  type: project
  originSessionId: 7fdecc12-9598-5c69-9ea2-b9d30a38f7cd
  modified: 2026-10-06T02:19:44.639Z
---

main `c04e245`/`b637b89`；权威 `docs/superpowers/evidence/2026-10-06-human-game-decisions.md`（D-A…D-K）。

- **已落地（机器）**：①月度止损触发、期级刹车超帽（最近两期有下注都全灭，或记分牌裁决的 `caps.issue`）→ `betslip preview/preview-set` ⛔退出 1，登记照收（`bankroll.issue_brake/brake_check`，宪法 §4 改文）；②审票结论写进 `diagnosis.review`（CLI+网页，含 BRAKE/STOP 码）；③登记簿记 `registered_at`/`deviation_at`/`first_kickoff`，开球后才写的理由单列不计净值；④账房新增「审票否决仍买」「足彩：实际 vs 机器初稿 vs 空仓」（gym 策略 `zucai_draft`）。26135 precommit 已补结构化 `caps`。
- **证据**：6 期配对真票 −4,043 vs 初稿 −423（任九票 6/7 期收窄处方 ≥4 场；P 没更高只是更贵）；刹车推翻 2 次均负 −677；26135 承诺 ≤¥800 实买 ¥1,088。
- **F13**：退役、不立 F13b——深研 `crash_markers` 现为自由文本，F13 适配器「非空即算」，放宽口径 +20.6 的 25 行里 17 行是假阳性；严格词典口径 8 行。noise_floor 因子按词典过滤不受影响。
- **K1**：`experiments/rubric_retest.py` B/B′ 全量 281 份合并 κ 86.1 [84.7,87.5]，但逐项 S_dead_face 0.35、S_crash_candidate 0.36（<0.4），M_market_read 0.43/M_facts_priced 0.45 压线；F_venue 中间读数 0.32 是噪声（全量 0.54）；A/B S_draw_mode 0.06（n=20）。10-06 闭环 K1 正式 n=90/100 κ 90.3——下次闭环大概率「成立」，K1 修正案必须在判决前由 Jun 签；不得把合并成立读成逐项可读。（`948bd3c`）
- **待 Jun 本人签**（命令在决策记录 §4）：F14 amend（加「成立不授权加注」+日历上限 11-15/12-31+默认执行）、F13 retire、F10/F15 amend（跨线零成本延续、结局不改注金，钱只看 G1）、K1 amend。D-E 入库只剥越界拨动、D-G 审计门退出出票门：需 Jun 非自动模式执行。
- 回访（会话 2026-10-06 已收尾，触发器保留）：`trig_011UXfN33G6ymapF27ejbdbg` 10-06 12:50（P2 计数第 1 天 + 未签则提醒 K1 修正案）、`trig_018EPoQyUvMcVYNZhqFEi581` 10-07 16:05（26135 结算+刹车 precommit 结账+grade-rx）。第 6 条已于 10-06 10:45 闭环确认（F5 41、F9 51、语料 1,796）。

**Why:** Jun「剩余的需要决策的问题，以系统最能够考虑人性博弈的角度来决策」。
**How to apply:** 读账房先看三面镜子；改审票/刹车逻辑前读决策记录的原则 §2；判 K1 看逐项 κ。相关 [[feedback-decide-by-human-game]] [[sample-ledger-and-followups-2026-10-05]] [[positioning-2026-10-01]]

10-06 12:08：Jun 不便操作设备授权接管；代签 K1 修正案被分类器拦（只能本人签）。launchd claude 登录 12:07 复测仍过期；接管回访 `trig_01B3sMhry7zzfVKRaWQj3Pf3`（10-06 18:10）、`trig_01NGhNVDboH3ayaJMhZo353M`（10-07 11:25）从本会话补深研与读者 B。

10-06 12:15：Jun「接管不了就停」——登录（OAuth 需浏览器）与签字（分类器拦）都接不了，会话 `session_01BZRyPe6PQB82BsiJYBWBH1` 已停，四个回访触发器全部删除；待办交接写在 plans 第 14 条（login、补深研、10-07 26135 结算、P2 计数）。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐人性博弈定案+四个纪律机制(2026-10-06)](human_game_decisions_2026_10_06.md) — 止损/刹车预审否决、审票随票入账、理由先于开球、足彩初稿镜子已落地；F13 退役不立 F13b；K1 合并κ≠逐项；五条修正案待 Jun 本人签
