---
name: zucai-26104-decision
description: "26104(2026-08-14 截止)构票决策:M1296折中版¥1296 P21.3%,用户显式豁免回撤刹车;门槛¥6,097=中位0.95×(两个月首次落中位下);3条偏移Read(场7/8/9)+场12翻车场第二连测;5条待验预测在 26104-rx.json"
metadata: 
  node_type: memory
  type: project
  originSessionId: b9433785-bc72-4f63-ae43-cd2a8f7ead4d
  modified: 2026-08-14T02:25:38.021Z
---

2026-08-14 传统足彩 26104（英冠1+德乙2+法乙7+荷甲/葡超/瑞超/挪超各1，全欧洲周五夜场，截止 22:00）。
板面 Σtop1(belief)=**6.67/14 全板最软**（26103 为 7.13）。14 条 Read 入 store（11 跟市场 + 3 偏移：
场7 客→平6pp / 场8 主→平7pp / 场9 主→平5pp，全部官宣级 lineup_news_gap 系）。

**票**：任九 M1296 折中版，648 注 ¥1296，选 1/2/3/4/5/8/10/12/13 = `3 310 310 310 310 31 3 31 31`，
P(belief)=21.3%，门槛 ¥6,097=中位 0.95×，期望断腿 1.29。胜负彩空仓（全处方 ¥24.9 万不可行）。
**用户显式豁免回撤刹车**（26101/26102/26103 三期连灭 −¥3,532）。audit 0 ERROR；场7/9 的 two_way WARN
以**整场丢弃**处理（26103"被无视的 WARN=断腿"教训），场12 turmoil WARN 裁决接受（与已盖 shield 旗同源+第3面仅8.7%）。

关键判读：**场12 里斯本竞技 76.2% = p 条翻车场第二连测**（26101 同队 76.6%→2:2 的 anchor_shield_out
洞至今零引援修补，双后腰正赛仅合练 1 场且那场 2:0 被追平；72h 内又卖 Diomande）；两张"最弱可授予档"单选
（场1 狼队 61.8 / 场10 圣埃蒂安 60.4，均零旗+conf4+三条件形式全过）。主循环裁定 league_draw_regime
因子不成立（法乙两季 23.5%/30.4% 方向不稳，0pp）。

待验预测 5 条见 `.nutmeg-data/zucai/26104-rx.json`（翻车场连测/偏移计分/最弱档胆/M vs Q 口径反事实/
软板之夜奖金）。深研教训：英文 tipster 污染再实证（voetbalwedden.eu 把 Excelsior 进球者当斯巴达首发）。

关联 [[zucai-26103-full-retro]]、[[jczq_verdict_table_sop]]、[[jczq_ticket_two_stage_resonance]]、
[[jczq_8_08_anchor_integrity_and_crash_scan]]。
