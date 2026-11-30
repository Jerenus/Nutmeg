---
name: jczq-5-26-v2-1-landed
description: 5/25 v2 首日 0/4 全输 后落地 v2.1 三条硬约束（A 真稳健化 / BDE 跨档去重 / hhad 健康度门控）
metadata: 
  node_type: memory
  type: project
  originSessionId: 3221303b-b634-4499-ada4-f31c76e4b137
---

## 触发事件（2026-05-26）
5/25 是 tiered v2（spec 2026-05-25）首日生产。结果：4 张全输、14 腿仅 2 中、−¥100。
首推 A 三腿全错（008/009/002 had，全是 1.76+ 的"普通热门"打包出来当压舱）。

诊断（参考 [[jczq_5_25_tiered_v2_landed]]）：
1. A 档"压舱"是假象：008/009/002 had ≥ 1.76，无 ≤ 1.50 触发 hhad cover；3 串 6.86× ≈ 大胆票
2. BDE 高度耦合：`pick_lottery_tier` 显式 `_ = excluded`，E 与 BD 同场同向
3. D "反大众" 全 hhad contrarian，今天大众站对 6/9 → contrarian 反咬

## 用户对齐（5/26）
- 三条方向全做
- Q1: A 不出时首推降级 → **D**（不是 B、不是空）
- Q2: E 跨档去重后腿不足 → **不出**（¥10 转 ¥0）

## 落地清单（spec §25）

### §25.1 · A 真稳健化
**Why:** 5/25 A 档全是 1.76+ 普通热门串成 6.86×，标牌"⭐⭐⭐⭐稳健底仓"实际是大胆票；
首推 A 等于把娱乐票卖成稳健票，认知错觉最伤。
**How to apply:** A 出票前两道硬关：
- 候选池 had ≤ **1.65** 至少 1 条（无则 A 直接不出）
- 3 串总赔率 ≤ **5.5**、2 串总赔率 ≤ **4.0**；超上限自动降 2 串或返回 None
- 首推降级链：**A → D → B → None**

### §25.2 · BDE 跨档去重升级
**Why:** 5/25 E 与 BD 在 005/006/007/004/002 同场同向押注 5 次，4 张票成同一笔下注的
不同 fold 包装。
**How to apply:**
- §25.2.a: E 的 `_ = excluded` 删除，excluded = A∪B∪D match_nos；剩余腿 < 4 → E=None
- §25.2.b: D 选 hhad 腿时，若该场已在 B 选 hhad，pick 必须等于 B 的 pick（同场反向禁止）

### §25.3 · hhad 健康度门控（D/E only）
**Why:** Contrarian 思路对"大众通常错"假设敏感；5/25 大众站对 6/9 → contrarian 反咬。
**How to apply:** `recent_hhad_market_health(records, days=14, min_legs=30)`：
- 样本 < 30 腿 → disabled，contrarian 正常开
- 让胜实际命中率 ≥ 55% → D/E 候选池剔除 pick ∈ {让平, 让负} 的 hhad 腿
- 让负 ≥ 55% → 剔除 {让胜, 让平}；让平 ≥ 55% → 剔除 {让胜, 让负}
- B（主方案）不受门控约束（B 不是 contrarian）
- 累计数据通过 `_day_record.by_hhad_actual` 每天落 history；跨日通过
  `load_cross_version_history_dict(before_date=run_date)` 过滤同日自指

## 端到端验证（5/25 数据回放，命令 `nutmeg jczq-tiered --replay 2026-05-25`）
- A 档不出 ✅（had min 1.76 > 1.65）
- 首推一张 = D ✅（"A 档不出，本档为今晚最高优先级娱乐票"）
- E 档不出 ✅（BDE 互斥后无 4 腿空间）
- 总建议金额 ¥100 → ¥55（B 35 + D 20）
- hhad 健康度公示「样本不足 7<30 腿，contrarian 正常开」

## 测试
- `tests/test_jczq_tiered.py` 31 → 51（新增 20）
- `tests/test_jczq_tiered_review.py` 9（既有 + 1 个 before_date 同日自指过滤测试由 linter 补）
- 全量套件 0 失败

## 代码改动
- `nutmeg/services/jczq_tiered.py`: +新常量 `ANCHOR_REQUIRE_HOT_THRESHOLD/A_3FOLD_*/A_2FOLD_*`、
  +`recent_hhad_market_health()`、`PlanContext.hhad_health`、`TieredPlan.hhad_health`；
  `pick_anchor_tier` 加 has_real_favourite + per-fold cap；`pick_lottery_tier` 不再忽略 excluded；
  `pick_contra_tier` 接 `b_hhad_picks`；首推链 A→D→B；render 加 health 行 + A/E 不出警告
- `nutmeg/services/jczq_tiered_review.py`: `_day_record` 新增 `by_hhad_actual`；
  `load_cross_version_history_dict` 加 `records`；`replay_tiered_plan` 加 `before_date` 防同日自指

## 不在 v2.1 范围内
- 不动信号层（boldness/chaos/pool_signals/5 信号）
- 不动 §17/§18-§24（汰留、平局收割、翻面提示全部并存）
- 不引入 Poisson / 模型层
- 不改 launchd 频率（仍 12:00 出 + 次日 08:00 复盘）

## 后续观察点（前 14 天）
- D 在小样本期接近裸跑，等 14 天 hhad 数据攒齐再看是否触发 dominance
- B 完全不受 v2.1 影响 → B 单档命中率仍是 5/25 战败 0/3 的延续，观察 5/26-5/30
- A 出不出的频次：如果连续多天 A=None，可能需要把 1.65 阈值放松到 1.70
