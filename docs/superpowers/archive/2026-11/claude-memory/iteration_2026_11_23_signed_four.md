---
name: iteration-2026-11-23-signed-four
description: 2026-11-23 Jun 当天签四条提案并全部落地：期计数账改结构化文件（retro tally）、胜负彩一期 ≤¥100 预审否决 SFCCAP、进球彩登记通道 jinqiucai（只入账）、先预审再下单；另登记 F20/S2 两条监测、分析包 26169 试读版式
metadata:
  type: project
---

2026-11-23（26168 复盘当天）Jun 本人用 `inbox answer` 签了 P-3448eeb5、P-b3047174、P-090f8ff0、P-08b2406b，会话当天全部落地并 `inbox done`。三个提交都在 main、未推送：bca49ec2、c341d4d2、cf925023（分支 iter/2026-11-23-retro-26168 留着）。

- **期计数账**（P-090f8ff0）：账在 `experiments/issue-tallies.jsonl`，`nutmeg retro tally auto --issue <期>`（并排形 9/9 与 B/b 档六条件分档机械重算）、`retro tally add`（手工项）、`retro tally show [--counter 键]`、`retro tally keys`。RULEBOOK 那一格只剩指针，原文在 RULEBOOK-archive。到 26161 是迁移基线（键 `≤26161`），26162–26168 已补记，各期 §5 计数原文整段在键 `other`。新增计数项先改 `decision/issue_tallies.py` 的词表。
- **胜负彩上限**（P-b3047174）：一期胜负彩合计 >¥100 → 预审 ⛔「胜负彩上限」，登记记码 SFCCAP、不拦。
- **进球彩通道**（P-08b2406b）：`betslip register --channel jinqiucai --issue <进球彩期号> --faces "<8 格>"`（每场主队、客队各一格，0/1/2/3+ 的组合，如 `13 13 13 23 02 13 3 12`）；开奖后 `retro encode --jqc-issue <期>` 自己抓官方 gameNo=94。期号在登记簿与记分牌里是 `jqc-<期>`。进月净值、止损余量、日总帽；不审票、不进期级刹车计数、不进 gym。26242-JQC1 ¥256 已入账（未中），11 月净 +3,227、离止损线 ¥11,227。
- **先预审再下单**（P-3448eeb5）：对人的承诺，机器侧不加门；见 [[feedback-preview-before-purchase]]。
- 同日另做：F20/S2 监测登记与分析包 26169 试读版式，见 [[renjiu-selection-d0-2026-11-23]]；`retro encode` 在缓存缺本期奖金时自动刷新；`judgment recheck` 边线读法。

**Why:** 下一会话要知道这些命令已经存在、别再手抄 RULEBOOK 计数或把进球彩记在账外。
**How to apply:** 复盘 ⑩ 记账后跑 `retro tally auto` 再逐项 `retro tally add`，§5 累计数照抄 `retro tally show`；Jun 发来进球彩截图就走 jinqiucai 登记；拆分提交时注意未跟踪的登记原件会让 pre-commit 的守卫测试失败（一次提交全部）；沙盒用完删除要写明确路径（变量路径的 rm 会被安全检查拦）。还没做：首发名单换更早的来源（等 Jun 定用哪家）。关联 [[zucai-26168-retro]]。
