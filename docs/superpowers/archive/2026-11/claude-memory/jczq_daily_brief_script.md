---
name: JCZQ daily brief command
description: `nutmeg jczq-daily-brief` — one-shot daily-brief generator (CLI port of the old scripts/jczq_daily_brief.py)
type: reference
originSessionId: 512f43c9-1260-4d66-9ed7-433493b4f482
---
`nutmeg jczq-daily-brief` 是把 2026-05-04 那次决策中我手动跑的所有分析步骤打包成的一个命令。
**2026-05-15** 从 `scripts/jczq_daily_brief.py` 迁移到了 Typer CLI；逻辑落到
`nutmeg/services/jczq_brief.py`，老脚本已删除。

## 调用

```bash
# 今天的 live 数据 + 写到磁盘
uv run nutmeg jczq-daily-brief --write .nutmeg-data/jczq/daily/$(date +%Y-%m-%d)/brief.md

# 指定日期 live
uv run nutmeg jczq-daily-brief --date 2026-05-04

# 用已存 context.json 回放（不再请求 Sporttery）
uv run nutmeg jczq-daily-brief --replay 2026-05-04
```

## 输出节段

1. **盘面热度扫描表**：每场角色 + 强胆 / 舒服盘 / draw_friendly 桶标记
2. **HAD 池 implied prob 与联赛先验 gap**：vig-normalized 概率 + 三方 EV gap 表
3. **桶分布计数**：决定 cluster 票是否触发的关键计数
4. **Poisson +EV 腿表**（核心）：edge ≥ +5% 的 had/ttg/hafu/crs 腿，按 edge 排序
5. **系统 generator 自动票**：6+ 张票 + 标注 Poisson 强烈反对（≤ -20%）的腿
6. **指令模板**：贴给 Claude 的 prompt，触发 5-票推荐流程

## 已知模型局限

- **Poisson hafu 修复**：2026-05-04 修了一个 bug —— 旧版本把所有 final-draw 都归到 hafu 平/平，导致 hafu 平/平 假性 +30~70% edge。现在用 joint halftime × fulltime distribution 算的，正确。Why: 旧 `_likely_ht` 把 final 平 → halftime 平 当真，但实际上 1:1 final 的 halftime 可以是 0:0 / 0:1 / 1:0 / 1:1。
- **Brief 不显示 hhad 让球盘的 Poisson edge**：让球盘需要在 score grid 上加让球数后聚合，目前没实现。`select_top_legs` 仍会用 vig-normalized implied 给 hhad 腿评分，但 brief 第 4 节里看不到 hhad 的 edge。
- **Edge ≤ -10% 不等于"反对"**：12-13% 是 Sporttery 标准 vig，所以热门腿天然显示 -11% 左右 edge；这是抽水成本不是模型反对。Brief 里只有 ≤ -20% 才标⚠️强烈反对。

## How to apply

每天用户问"今天的方案"时直接跑这个命令拿 brief，然后让 Claude 按 SOP 出 5 张票。
命令本身是确定性的：相同输入 → 相同输出，只有 Claude 的最终拼装是模型判断。
