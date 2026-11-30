---
name: zucai-26160-retro
description: 26160 复盘(11-07)·开 33313 31333 01 33·主胜 10/14 P 3.1%·实票 3 张 ¥720 全灭(T3 5/9)·任九 ¥17,707·买前未预审、复盘才补登·机器默认空仓·27 版任九无一 9/9·max-P 8/9·26161 因此进刹车档
metadata:
  type: project
---

26160 复盘写进 `.nutmeg-data/zucai/26160-packet.md` §3–§5，§1 加两列，报告页 https://claude.ai/artifact/4v3463BWfqN1vKeV3G8gHC（slug 1fb319e3-d60e-4b82-ae61-4916fd1e19ef）。赛果来源 API-Football `fixtures?date=`（免费档不支持 `ids=`，逐场 `fixtures/events`、`fixtures/statistics`）。
- **开**：`3 3 3 1 3 3 1 3 3 3 0 1 3 3`。尾部：主胜 10（期望 6.12，P 3.1%），九条排除面开 4（期望 2.05），Brier 0.600。
- **票**：T1 任九 ×20 ¥80 4/9、T2 胜负彩 ¥256 6/14、T3 任九 ¥384 5/9。票面写「试玩」，按截图规则记实购，待 Jun 确认。W1′/D0 V2/W2/W1′·8全 都 5/9，同死 4/10/11/12；**第一份初稿 D0 V1 7/9**（死 10、12，丢了 4、11），重研后的 D0 V2 把这两场拉回来才掉到 5/9；丢光 C 7/9，18:45 重算版 8/9；max-P 8/9。
- **结论**：① 这组票只有一注，T1 + T2 ¥336 只多 0.04pp，三张同排 4开1、10开3（都 <30%，V2 不点名，死法清单有）。② 研究读 overpriced 或锚方 fail 不能翻成押弱方：2/5/13 全开主胜；前瞻残差 overpriced −1.1、fail +0.6，对照 agree +5.6、pass +5.8。③ 售日全量重研改写 8 格，新增错 2 格，零格错变对，覆盖 11/14→9/14，n=1。
- **已落**：RULEBOOK 期计数账全部 +26160，新增「研究读高估开热门」「售日重研改写账」「未走桥实票期」；`/zucai-packet` §3a 第 4 条读「至少中一张」增量、默认动作格「读高估不反打」、§C 补登规则、§5 ⑯；scoreboard.tags.upset_shape；前提纠正 7/7；纠正账 C-c3abb79d；脚本 `experiments/prescreen/2026-11-07-fav-residual-by-read.py`。外部 27,043 场 C 档最小面价 22.5% 实开 21.8%，排除面没有被低估。
- **官方已关账（11-07）**：两源一致，任九 506 注 × ¥17,707，胜负彩一等 3 注 × ¥5,000,000，二等 112 注 × ¥33,524；encode、prizes-cache、account 已跑。

**Why:** 本期主体是尾部，真正可改的是流程：买前没预审，补登又让下一期刹车判断失效。
**How to apply:** 开赛后收到截图，补登后当场重判下一期刹车并改包 §0。研究读高估的场不生逆向单。见 [[zucai-26160-packet-a]] [[zucai-26159-retro]] [[user-screenshots-are-real-purchases]] [[zucai-26161-packet-a]]。
