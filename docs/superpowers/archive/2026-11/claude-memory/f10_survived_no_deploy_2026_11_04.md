---
name: f10-survived-no-deploy-2026-11-04
description: F10 热门带 11-04 结账 survived(n=150 CI[+3.1,+16.5])·判断层永不能 rsi deploy·登记出口 packet_column:热门带 已自动生效·结构层 F10s 预筛不过地板(+9.2pp 地板 [-0.9,+9.8]，效应<10pp)→ 不登记·gym 大热作单 32 期 ROI −1.6%
metadata:
  type: project
---

2026-11-04：F10（并集池 60–80% 模态面实开高于市场）前瞻 n=150 结账 **survived** CI[+3.1,+16.5]pp。Jun 让我 `rsi deploy`，内核拒绝：`rsi_actions.py` 只许 structural 层且 deploy_eligible 的实验上线，协议 v2 第 4 条「judgment 层永不能 deploy」。F10 登记出口 `on_survived: packet_column:热门带` 已自动生效（`rsi columns` → 「热门带 F10 实证」）。
Jun 选「另立结构层 F10s」。两段式第一段回溯预筛（`experiments/prescreen/2026-11-04-F10s-band{60-80,65-79,57-64}.json`）：band60_80 n=209 残差 +9.2pp CI[+3.3,+15.0]，**选择置换地板 [−0.9,+9.8] 不过**（池内随机选同样多行的模态面残差就这么高＝全池热门被低估，不是带特有）；B 单独 +7.0、b 单独 +11.4 也都不过地板；效应 <10pp → 按 RULEBOOK「〇」两段式只能 display_only，与 F10 出口重复，**没登记**。gym `zucai_fav_single`（≥0.70 作单）32 期 ROI −1.6% CI[−6,491,+7,495]，与 max_p 同票。

**Why:** 存活 ≠ 可上线；判断层的出口只有 packet 列或 rubric 版本治理（RULEBOOK 九：证据文档 → CHANGELOG → 版本升号）。
**How to apply:** 再有判断层实验到期，先看登记原件 `exits.on_survived`，别试 deploy；要进 belief 走 rubric r4 治理由 Jun 签。热门带列在包里标「实证」但仍只展示、不进六条件。见 [[zucai-26157-packet-a]] [[rsi-design-audit-2026-10-19]]。
