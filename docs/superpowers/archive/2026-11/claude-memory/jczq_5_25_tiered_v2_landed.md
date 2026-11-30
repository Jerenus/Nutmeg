---
name: jczq-5-25-tiered-v2-landed
description: 5/25 落地 bold-combo v2 → jczq-tiered (4 档 A/B/D/E 风险分层 + 池子加宽根治 §18 + 选腿理由结构化 + 跨档排斥 + 首推一张)
metadata: 
  node_type: memory
  type: project
  originSessionId: fd95cd7d-f43a-4457-855b-8b2c449b6687
---

# 5/25 落地 v2 = jczq-tiered

5/25 用户反馈 bold-combos "4 场比赛排列组合、没创造力、没选择逻辑支撑"，参考
`daily/<date>/debate/gpt-analysis.md` 里 codex 的 A/B/D/E 4 档方案重写 bold
engine。spec: `docs/superpowers/specs/2026-05-25-jczq-tiered-plan-design.md`，
plan: `docs/superpowers/plans/2026-05-25-jczq-tiered-plan.md`。

## v2 = jczq-tiered

- **CLI**：`nutmeg jczq-tiered`（+ `--stake-multiplier 0.25` 缩到 ¥26/日）
- **4 档**：A 稳健底仓 (2-3 串 / 2.5-8× / ¥35) / B 主方案 (3-5 串 / 30-150× / ¥35) /
  D 反大众 (3-4 串 / 80-300× / ¥20) / E 极限娱乐 (4-5 串 / 800-5000× / ¥10)
- **总金额**：¥100/日（multiplier=1.0），可 0.25× 缩到 ¥26
- **池子加宽**：每场 ≤2 腿（不同市场，按 boldness 倒序），chaos 不再控池大小 →
  退化日也有 8-10 腿
- **跨档排斥**：A 用过的场不进 B；A∪B 用过的场不进 D；E 不排斥（娱乐尾）
- **选腿理由**：`LegReason(why_match / why_market / why_pick / why_not_alt)` 每段 ≤60 字
- **首推一张**：A 存在→"A"、A 缺 B 存在→"B"、全缺→None（绝不标 D/E）
- **A 档 hhad cover**：had ≤1.50 时优先 hhad 让球方向匹配的 cover
- **§24 跨版本累计**：retired_themes 合并读 bold-review-history + tiered-plan-history

## 关键诚实点

- **"重仓"是 §7 banned 词**：v2 用"首推一张"替代（重仓首选→首推一张）
- **退化日 §24 仍渲染但票面变了**：5/24 / 5/25 仍触发"平局收割汰留"通知，但 v2 池子
  加宽后 4 档腿集完全不同（A=3 强热门 had / B=3 让球结构 / D=4 反盘面让球 / E=5 长尾混合），
  不再 5 同主题换皮
- **B/D 档跨档排斥真实生效**：5/25 实测 A=008/009/002，B=003/005/007（无重叠），
  D=001/004/006（无重叠 A∪B）

## CLI 命名 & 退役流程

- **不动 bold-combos 源码**：保留作为 archive 对照
- **launchd 切换已完成**（2026-05-25）：
  - `com.nutmeg.jczq.daily-tiered.plist` 12:00 跑 `jczq-tiered`
  - `com.nutmeg.jczq.tiered-review-8am.plist` 08:00 跑 `jczq-tiered-review`
  - 旧 `daily-bold` / `bold-review-8am` 已 `launchctl unload`（plist 文件保留 1 周作 rollback；2026-06-01 后清退）

## How to apply

用户说"今天的方案"→ 跑 `nutmeg jczq-tiered`（v1 bold-combos 仅作对照、不再走自动管线）。
所有 bold-combos 的 review / dispatch 接口仍工作，但不再被 launchd 调用。
