---
name: jczq-5-19-review-landed
description: 5/19 回测沉淀进 bold-combo spec §17（4 条结构性补丁 + 1 段心智校准）
metadata: 
  node_type: memory
  type: project
  originSessionId: 9dfe3218-35a2-4788-bf23-e89beb0c5275
---

2026-05-19 是 bold 引擎 §14/§15/§16 全自动管线（5/18 落地）的首日回测。当日 4 场
体彩里 2 场已结（英超切尔西 + 曼城）、2 场跨日未结（南美杯 003 + 巴西杯 005）。

## 关键事实

- 稳健底仓 0/1 已出 ✗（曼城客胜 had @1.52，实际 1:1 平）
- 大胆票 8 腿已出 / 8/8 全命中（含 crs 1:1 @9.00）
- **但 8/8 是假信号**：5 张大胆票里 4 张共享周二003/005，等效独立票数 ≈ 1.25 张
- 周二001 曼城腿：体彩 had implied 65.8% vs 欧赔 29 家公平 56.7% → **体彩高估 9pp**

## 落地：spec §17（同一文件，未生成新 spec / 未起 commit）

`docs/superpowers/specs/2026-05-18-bold-combo-multimarket-design.md` 追加 §17：

- **§17.1 体彩-欧赔 implied gap 守门**：稳健底仓 had 腿若 `1/tc_odds − fair_prob[pick]
  ≥ 0.08`（体彩比欧赔高估 ≥ 8pp）→ 拒选。阈值拍脑袋、3 个月后看 history 累计再调。
  事实差值、不是 edge；只对稳健底仓生效，大胆票不受约束。
- **§17.2 跨日赛事 ⏳ 标签**：保守白名单 `CROSS_DAY_LEAGUE_PREFIXES = ["南美", "巴西杯",
  "解放者", "世俱杯", "美职联", "墨西哥"]`。brief 顶部 + bold-combos.md 票头 + bold-review
  「本期小结」三处标。纯提示、不阻断生成；history schema 加 `pending_legs_share` 字段。
- **§17.3 主题汰留小样本守门（元规则）**：`MIN_THEME_LEGS_FOR_DECISION = 30`。by_theme
  累计 < 30 腿前不得调主题权重 / 顺序 / 启用。是给人和 agent 的元规则，不是运行时检查
  —— 防止下一次回测两三天就动手。
- **§17.4 等效独立票数**：`unique_match_count / mean_legs_per_ticket`。5/19 ≈ 1.25。
  渲染在 bold-combos.md 集中度提示行下方一行，治"5 张 ≠ 5 个独立赌注"的错觉；
  < 1.5 时混乱值行追加「（高度共享场次）」后缀。
- **§17.5 心智校准（非规则）**：最低赔不是稳；中等概率落地不是 edge；9.00 比分赔率
  与公平价接近、命中是运气；5 张票共享场次的事实；跨日赛事是盲点不是 bug。

## 关键判断

筛掉了「稳健 vs 大胆反相关性」（需 14+ 天数据，目前是 hypothesis） + 「bold-only chaos
重算」（实现路径还要再想）。**先有数据再加规则**，呼应 [[jczq_5_18_review_landed]]
里 R26 用了 15 天才退役 poisson_solo 的纪律。

## 未做（明确范围外）

- 没改 generator 代码 —— §17 只落 spec 文档，后续实现 PR 单独走 TDD
- 没建 memory 调权重 —— bold 引擎本身就 edge-free / 无规则跑步机
- 没动 launchd —— bold-review 8am + daily-bold 12pm 继续跑

关联 [[jczq_5_18_review_landed]]、[[jczq_bold_combo_engine]]、
[[nutmeg_conflict_engine_status]]。
