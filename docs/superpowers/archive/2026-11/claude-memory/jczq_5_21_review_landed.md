---
name: jczq-5-21-review-landed
description: 5/20 战报回测后落地 spec §19-§22 + 代码 + 测试（4 条诚实公示，不动选腿）
metadata: 
  node_type: memory
  type: project
  originSessionId: 0b53999e-552d-4ca9-892b-9a79d8cf1f47
---

2026-05-20 战报：稳健底仓 2/3 命中（009 弗拉门戈跨日 pending）/ 大胆票 0/5 整票 /
**大胆腿 0/16** 全数挂掉。8 场已出 0 场平局、平均 4 球/场 —— 高进球热门日，引擎在
5 张大胆票里全部押反向冷门（平局/让平/0:2）。

## 关键事实（5/20 重放）

- **盘面共识**：12 场池最低 had 中位赔 = 1.44 → 大热门日
- **003 引擎自相矛盾**：anchor 押胜 @1.34 ✓ 实际 3:0；4 张大胆票同场押比分 1:1 ✗
- **平局收割主题失谐**：被押的 draw-lean 腿所属场（003/005/006）draw 隐含
  最高仅 24%，池内实际有 3 场（001=30.8%, 011=30.3%, 012=34.1%）draw 隐含 ≥ 30%
- **3 天主题累计（5/18-5/20）**：平局收割 9 票 0 中、冷门比分梦 3 票 0 中、
  全市场混搭 3 票 0 中 —— 距 §17.3 30 腿元规则门槛仍远，不能据此调权重

## 落地：spec §19-§22 + 代码 + 测试（commit 上同）

`docs/superpowers/specs/2026-05-18-bold-combo-multimarket-design.md` 追加 §19-§23：

- **§19 同场反向公示**：anchor 与某张 bold 票在同一 match_no 上方向相反（home/draw/away
  归一化；ttg 正交不算） → ⚠️ 行点名该场。`same_match_contradictions(plan)` 函数，
  插在 §18 退化标签下方
- **§20 盘面共识一行**：每场 min(had_odds) 中位数 → 大热门日 ≤1.80 / 平衡日 ≤2.50 /
  上盘日。`pool_consensus(pool_signals)` 函数，插在 chaos caveat 下方。
  `HEAVY_FAVORITE_DAY_MAX=1.80`、`BALANCED_DAY_MAX=2.50` 命名常量
- **§21 主题失谐提示**：每个主题有 resonance 阈值；平局收割 max(draw_implied) ≥0.30、
  进球狂欢 max(P(ttg≥3)) ≥0.45；冷门比分梦/黑马让球/全市场混搭 永远共鸣。
  `theme_dissonance_notices(tickets, pool_signals)` 函数。`THEME_DRAW_RESONANCE=0.30`、
  `THEME_HIGH_GOALS_RESONANCE=0.45` 命名常量
- **§22 翻面读法启发提示**：三件套触发（bold 有票 + chaos ≤ `FLIP_READING_CHAOS_MAX=20` +
  大热门日 + ≥1 主题失谐）→ 底部追加 🎨 行描述池子顺势方向（热门兑现/高进球）。
  `flip_reading_hint(plan)` 函数，插在注金提示行下方
- **§23 5/20 复盘小结**：累计 0/6 票 + 大胆腿 22.2% 是赔率结构本身的结果（×3-4 腿连串
  期望命中 ~1%），不是结构性问题，与 §17.3 30 腿元规则一致 —— bold 是娱乐工具

## 代码改动

`nutmeg/services/jczq_bold_combos.py`：
- 新增 `MatchSignals` + `PoolSignals` dataclass（frozen，per-match implied probs）
- `BoldComboPlan` 加 `pool_signals` 字段（default_factory=PoolSignals，向前兼容）
- `BoldComboEngine.generate()` 计算并传 `pool_signals`
- 4 个纯函数：`same_match_contradictions` / `pool_consensus` / `theme_dissonance_notices` /
  `flip_reading_hint`
- `_bold_pick_direction` 辅助（had/hhad 直接读 pick；crs 解析 sHHsAA → H/D/A；ttg 返回 ''）
- `compute_pool_signals(matches)` + `_ttg_bucket_goals(key)` 辅助
- `render_bold_plan` 在 §17.4/§18 块后插 §19/§21，在 caveat 下方插 §20，底部插 §22

## 验证

- bold-combos 单文件测试 95 → 122（新增 27 个测试覆盖 §19-§22 + integration）
- 全量 pytest 绿（750+ 测试）
- ruff 清
- 5/20 重放真实跑通：4 条 ⚠️/🟦/🎨 全部炸响、文案守 banned 词（胜率/edge/+EV/正期望/
  推荐下注/重仓 均无）

## 关键判断

- **不改选腿** —— 沿用 §17.3 元规则纪律（< 30 腿不动主题），所有新规则都是渲染层
  诚实公示
- **创造力补充 ≠ 推荐对立面** —— §22 翻面读法描述池子顺势方向，措辞「纯观察、不替你
  切换」焊死，不出「替代票面」
- **三件套触发**而非任一条单独触发 §22 —— 避免在干净盘面上污染输出

关联 [[jczq_5_19_review_landed]]（§17 系列）、[[jczq_bold_combo_engine]]、
[[jczq_advice_style]]（在困难中找落足点 = §22 翻面读法）。
