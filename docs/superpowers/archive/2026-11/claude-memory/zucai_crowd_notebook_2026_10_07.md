---
name: zucai-crowd-notebook-2026-10-07
description: 2026-10-07 足彩人群层落地——逐场人群比例拿不到，改由官方任九奖金反推；CR 前缀 RSI 假说；首条「全国人群多买平局」在未看过的块上复现，待 Jun 签字
metadata:
  node_type: memory
  type: project
  originSessionId: a0b1151b-2fe4-4154-b761-423ed94414e2
  modified: 2026-10-07T14:58:38.758Z
---

Jun 2026-10-07 定方向：足彩不再靠逐场判断（≈市场）找 edge，改为「像老彩民的笔记本」捕捉**投注人群**的偏离；机器提名、人签字；挂在 RSI 层（路线 A）。

- **数据源事实**：500「本站用户投注比例」列被 CSS 隐藏、`/static/public/jczq/json/popularity/{sfc,rj}/<期>.json` 全 404；zgzcw `renqiInfo` 历史全空；okooo 405。→ 人群从官方任九奖金反推：`log 奖金 = a + b·S + γ·X`。市场 p 统一用 zgzcw `europeSp`（与 500 14:00 快照逐场差最多 8pp，不混源）；zgzcw 联赛名带全角空格。
- **首轮结果**：平局 z=4.42；26090–26135 γ=−24.1% CI[−34,−12.6]；**未看过的 26035–26089 γ=−21.2% CI[−32.6,−9.5]**——每多开一个平局任九奖金约少两成（全国人群多买平局，与「人群厌恶平局」直觉相反）。按 |γ| 排的提名全是稀有桶噪声，已改按 z 排 + 实开 ≥8。
- **状态**：`experiments/candidates/CR-cand-1.json`（平局，mechanism 是我起草的）**未签**；签字 = Jun 跑 `crowd sign … --as CR1 --by Jun --from-issue 26136 --replay-from 26035 --replay-to 26089`。生产库与 registry 里没有任何 CR。判决只认 prospective，n_min 30 期（约 3 个月）。
- 文档：spec `docs/superpowers/specs/2026-10-07-zucai-crowd-notebook-design.md`（r2）、RULEBOOK「十」、ARCHITECTURE v1.3 §3.4。

**Why:** 记分牌证据是处方常 14/14 而票死于结构；奖池游戏的 edge 只可能在人群分布层。
**How to apply:** 足彩方案讨论时先看初稿「人群地图」；⚑ 线索只看不用，deploy 后才进约束。不要再去找 500/zgzcw 的逐场投注比例（已死）。关联 [[positioning-2026-10-01]] [[zucai-prize-data-and-payout-constant]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐足彩人群层(2026-10-07)·官方任九奖金反推人群偏离·CR 前缀 RSI 假说·「全国人群多买平局」未看过块复现 γ=−21%·CR-cand-1 待 Jun 签](zucai_crowd_notebook_2026_10_07.md) — 500/zgzcw 逐场投注比例已死，别再找；市场底座统一 zgzcw europeSp
