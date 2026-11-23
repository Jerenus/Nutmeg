---
name: jczq-7-07-dual-axis-landed
description: 2026-07-07 用户定调落地：双轴表达约束 h/i（打穿共振三条件+换进球轴）、ttg 轴 shadow Read、day-regime 日级诊断，以及票面中文 selection 永不结算 bug 修复+7/06 补结
metadata: 
  node_type: memory
  type: project
  originSessionId: d5b86ee3-9853-4881-ae66-69048c6f42c1
---

2026-07-07 用户三点定调全部落地（改文件本体，非口传）：

1. **判读硬约束 h（打穿共振三条件）**：让胜(-1)/大胜表达须 ①正路 conf≥4 ②fair 大2.5球 ≥55% ③DC 净胜≥2 ≥40% 三条齐；缺一退回正路或进球轴。方向抛硬币场（fair 最大方向<45%）换进球轴判总进球模态带。已写进 CLAUDE.md/AGENTS.md 约束 h + runbook Phase 3 + `.claude/agents/jczq-match-analyst.md` 双轴表达节。
2. **约束 i（ttg 轴 Read）**：backfill 每场自动补 `market="ttg"` shadow（键 `total_0..total_7`，7=7+ 封顶；prior=体彩 ttg 去水 fair，snapshot 里本就有）；settle 按市场取 Brier 靶（`reconcile.read_actual`）。n<30 只攒不改模型。
3. **day-regime 日级盘面热度诊断**：`decision-am` 内嵌 + `decision-day-regime` CLI，写 `daily/<date>/day-regime.json`（热门均值/重热门/均势/gap警戒/期望进球）。**只攒样本不进决策**，不得引作判读理由；日后有校准证据再走 scoped 因子入词典。

**Why**: 用户问"强判胜×大小球判打穿 / 方向判不动换进球轴 / 日级冷热气氛"；前两者有机制支撑（DC 两轴正交），第三个气氛旋钮是不可证伪叙事——只保留可测量诊断。

**How to apply**: 判读时按 h/i 执行；day-regime 数据攒到 n≥30 后让 calibrate 说话。

**附带修复的既有 bug**：7/06 起 legs 用中文可读 selection（"让胜·美国+1受让"），`settle_ticket_leg` 只认 home/draw/away → 整票被静默跳过永不入账。已加 `reconcile.normalize_pick`（主胜/让胜→home 等前缀规约）+ 补跑 7/06 settle：4 票入账净 -¥120。ingest 的 shadow 顶替守卫同时改为按 (match_id, market) 去重，had 判读不再误删 ttg shadow。测试基线 683→684（新增 15 个）。相关 [[jczq-7-06-system-retro]] [[decision-ontology-design]]
