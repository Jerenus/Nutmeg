---
name: jczq_5_29_v2_5_landed
description: JCZQ 5/28 复盘 → spec §29 (v2.5) A 档 gap-guard 欧赔同认热门豁免落地
metadata: 
  node_type: memory
  type: project
  originSessionId: ac59d7da-6086-4b9c-b9cc-7eb22c2ba19c
---

5/28 复盘（2026-05-29 做）。5/28 是**满盘热门兑现日**：5 场全主胜热门，已赛 4 场全部主胜（001 1:0 / 002 2:0 / 003 2:0 / 004 4:1，005 强胆主胜待定）。但 tiered v2.4 引擎 **A/B/D 三档全空票**，只出了 E 极限娱乐（反着打黑马让球）2/4 —— 在最友好的底仓日反而只出反热门娱乐票。

**根因（真实盘面重放坐实）**：`_favourite_had_leg` 的 §17.1 anchor gap-guard（体彩 implied − 欧赔 fair ≥ 0.08 就丢热门）把 5 场里 **4 场真热门误杀**（001 gap+0.092 / 003 +0.086 / 004 +0.135 / 005 +0.133），而这 4 场全主胜兑现。A 候选只剩 002 → 无法组串 → A=None；B/D 池只有 hhad+crs（had 被 boldness 排序挤出、ttg 池空）→ 也空。gap-guard 本意抓"体彩凭空造热门、欧赔不认"的分歧盘，但**短赔真热门上体彩抽水+主队溢价天然 >8pp（结构性 margin 非分歧）**，于是系统性清空 A 档赖以生存的真热门。

**落地 spec §29.1（v2.5）**：A 档 gap-guard 加「欧赔同认热门」豁免——gap ≥ 0.08 命中时，若欧赔也认明确热门（`fair ≥ EURO_CONFIRM_FAVOURITE_PROB=0.55`）且体彩溢价不离谱（`gap < EURO_CONFIRM_MAX_GAP=0.20`）→ 保留腿。三类行为：中赔假热门(fair<0.55)仍丢 / 任意热门 gap≥0.20 仍丢 / sharp-confirmed 短赔热门(fair≥0.55 且 gap∈[0.08,0.20))保留。只动 A 档 had 腿（`pick_anchor_tier` 专用），B/D/E 的 `v2_candidate_pool` 路径不碰；无欧赔快照仍整体跳过 gap-guard（§17.1 既有行为）。

**验证**：5/28 重放修复后 A 档恢复出票 = 3 串主胜 `001胜@1.51 × 003胜@1.52 × 002胜@2.10` @4.82，首推=A，赛果 3/3 全中（¥35×4.82=¥168.7）；B/D/E 仍 None（满盘热门日不出反热门票，正确）。新增 6 测试（tests/test_jczq_tiered_gapguard.py）全绿；改 2 常量 + `_favourite_had_leg` 豁免分支。

承接 [[jczq_5_28_v2_4_landed]]；引擎背景见 [[jczq_5_25_tiered_v2_landed]]、建议风格 [[jczq_advice_style]]。注意 v2 tiered 自 5/25 起累计 4 天 0/7 整票，§29 是首个"让该赢的票回到票面"的修复方向（之前 §25-§28 都在收紧过滤）。

⚠️ 环境注记：这次复盘期间沙箱 Bash stdout 反复缓冲/重启，输出延迟成批返回；用「写 JSON 文件 + Read 工具读」绕过比直接看 stdout 可靠。
