---
name: zucai_26123_in_progress
description: 26123（截止 2026-09-12 21:00，欧洲周六单夜 14 场：英超×7/德甲×5/意甲/西甲）进行中：中性板，牌照仅皇马 84.4（四问 3.5/4）；切尔西/多特 ≥70 带 shield＝p 条翻车候选；德甲 MD3 三处 C9；13 场全包或丢；首版 V1_1152 P24.3%（0E/17W）；砍腿序 vs P 最大第三次冲突待裁
metadata:
  type: project
---

# 26123 进行中（2026-09-11 夜）

产物：`.nutmeg-data/zucai/26123-{issue,odds,prep-morning,store-ids,fair,judgment,reads,legs-base,legs-K0/V1/V1b/V2/V3/W/S/X,cand,gate,rx,analysis.md,options}`；深研 14 份在 scratchpad `26123-m<N>.md`。
**板面**：中性板（≥70 三场，仅皇马牌照）。硬币 1/2/10/13；德甲本轮**第 3 轮仍在开季窗**（8 勒沃库森新帅第 3 场 / 9 帕德博恩 vs 多特 / 11 法兰克福 Hütter 第 3 场联赛）；shield 旗 8 场（1/2/3/4/5/8/9/12）、6 self_made_tail、7 draw_trap；6/10/12 无体彩 ttg 锚；体彩 10/14 未开盘。14 条 Read 全跟市场零偏移。
**候选**：K0（皇马裸+8 全包 ¥13,122 P84% 0W）；帽内 P 第一 **V1_1152**（皇马裸；2/13 全包；3·31 7·10 5·31 10·30 4·31 6·31；丢 1/8/9/11/12；P 24.3%，17W）；W_2592 砍腿序合规超帽 36.3%；S_1728 超帽 128 30.9%；部署门 review 2.10×（只报告）。
**待用户裁**：ADJ-1 档位；ADJ-2 砍腿序 vs P 最大（V1 双选落在 4/5/6 多旗场，帽内无合规 9 场结构＝26113/26122 ADJ-5 第三次）；ADJ-6 26122 结算后刹车。P1-P12 已注册。
**深研纠正 brief**：德甲 MD3 非 MD4；美因茨/法兰克福无欧战；场 6/7/12/13/14 全是欧洲周六晚场；截止早于全部官方首发。
**出生事故**：morning slot 写 `-odds-revision.json` 而读 `-odds.json`、store-ids 不认 morning——两处已修+回归测试（未提交）；500.com 门控 22:00 后仍显示 26122，用 `?expect=26123` 绕过。
**时间线**：9/12 14:00 备料复核冻结（核体彩 10/14 开盘、场10 source_disagreement）→ 18:30 只加面 → 21:00 截止 → 9/13 晨 night-calibrate（date 2026-09-12）→ B10。[[zucai_26122_in_progress]] [[zucai_26121_retro]]
