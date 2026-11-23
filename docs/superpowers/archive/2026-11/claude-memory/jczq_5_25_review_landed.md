---
name: jczq-5-25-review-landed
description: 5/24 复盘后落地 bold-combo spec §24 主题汰留下半段（30 腿门槛达成且 0 ticket_hits → Phase A 跳过保送、Phase B 不变、顶部公示）+ 回填 bold-review-history.json
metadata: 
  node_type: memory
  type: project
  originSessionId: fd95cd7d-f43a-4457-855b-8b2c449b6687
---

# 5/24 复盘 → §24 落库（2026-05-25）

**5/24 战报**：大胆票 0/5 整票、大胆腿 4/16；稳健底仓 2/3 腿；chaos=8 + 大热门日（中位 had 1.67）；§18 退化 + §17.4 等效独立 1.25 张同时触发；周日011 曼城 vs 维拉「比分 3:0」被 4 张同押 → 实际 1:2 维拉客胜。

**累计 5/18-5/24（7 天）**：大胆票 0/18 整票 / 16/92 腿；**平局收割 0/23 张（63 已结算腿，远超 §17.3 30 腿门槛）**；冷门比分梦 0/6、全市场混搭 0/5。

## §24 核心动作

§17.3 当年只写了"门槛达成前不得动主题"，没写"门槛达成后该做什么"。§24 补完：

1. **schema 升级**：`bold-review-history.json` 的 `by_theme[T]` 加 `legs` / `leg_hits`（§17.3 早就承诺要加但没落）
2. **`retired_themes_from_history(by_theme)`**：`legs ≥ MIN_THEME_LEGS_FOR_RETIREMENT (=30)` AND `ticket_hits == 0` → 软汰留
3. **`bold_combos(..., retired_themes=frozenset())`**：Phase A 跳过汰留主题；Phase B 不变（该主题的合法 combo 仍参与下一轮挑选）
4. **顶部公示**：触发时在 §21 主题失谐下方追加一行：`⚠️ 主题汰留：「{theme}」累计 {hits}/{tickets} 张（{legs} 腿 ≥ 30 门槛）今晚 Phase A 跳过保送。`
5. **回填脚本**：从 `.nutmeg-data/jczq/daily/*/bold-review.json` 重算 history.json（旧 history 缺字段 → 默认 0、永不触发）

## 重要诚实坦白（写进 spec §24.4）

§24 的行为效果**取决于 Phase B 是否有替代品**。退化日（5/20、5/23、5/24 都是 4 场池 × 单腿）Phase B 只能从 `C(N,k)` 枚举里挑、没替代品 → §24 **仍然渲染汰留公示**（让用户读到累计 0/N），但票面不会变。这是设计 —— §24 只在非退化日才真正"换"票。

## 测试

145 个 jczq_bold_* 测试全绿（+13 新 §24 测试：8 in combos + 5 in review）；§24 测试用 monkeypatch BOLD_TICKET_COUNT=2 隔离 Phase A 行为。

## 当前汰留集

平局收割（23 票/63 腿/0 整票中）—— 唯一达 §24 汰留门槛的主题。冷门比分梦/全市场混搭仍在累计中（13 / 13 腿，距门槛 17 腿）。
