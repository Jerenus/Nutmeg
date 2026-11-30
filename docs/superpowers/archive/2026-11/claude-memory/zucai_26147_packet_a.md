---
name: zucai-26147-packet-a
description: 26147 分析包 A 三屏已出（2026-10-21 10:45）·欧联第三轮 14 场·停售 10-22 22:00·nA0/nB2/nb5/nC5/nD2 常态冷板·许可胆 1（5 勒沃 5/6）→ 机器默认空仓第七期·主形 W1 2单7双 ¥256 P 12.5%·研究 0 场逆市场 0 场未价·26146-T1 首夜已死(4 波尔图)止损实余 ¥619
metadata:
  node_type: memory
  type: project
  originSessionId: e0ea9740-a945-49d2-8bbc-92318ca9bcd0
  modified: 2026-10-21T02:16:25.131Z
---

26147 ＝ 欧罗巴联赛第三轮 14 场（全部不在竞彩板，足彩独有 R1），停售 2026-10-22 22:00，开球 10-23 00:45（1–6）/ 03:00（7–14），首发全在停售后。A 三屏 2026-10-21 10:45 出齐，报告页 https://claude.ai/artifact/SzE1VjKerJixEcK6xtNKBL（落盘 `.nutmeg-data/zucai/26147-packet.md/.html`，HTML 由 scratchpad `build_packet_html.py` 从 md + research JSON 生成）。

- 深研：`research run --day 2026-10-22 --concurrency 4` 13/14 一次过（每场 5–9 分钟）；场 13 第一次撞 max turns、第二次空研究 q4 形式矛盾拒收 → 移走 `.rejected.json` 后 `--code 足彩26147-13 --concurrency 1` 单场重跑入库。
- 系统＝市场（r3）：14 场 0 处 ≥3pp 偏离、0 场逆市场面、14 份 market_read 全 agree、priced_in 全 true → 真实·价内 13 场 / 未价 0 / 弱 0；研究层对市场零增量。
- 许可证：5 勒沃 5/6（唯一）；14 本菲卡 3/6（p1/(p1+p2) 0.79，「26140 国米型同格」连续第四期）；2 萨格勒布 研究单 3 但 4/6；C 档五条件最高 3/5（①②全板 ✗）；无博胆。规则 a → 机器默认空仓（26141–26147 连续第七期）。
- 票形参考：W1 2单7双 ¥256 P 12.5% V1 0.84（14 单不许可，死门 14 开 31 31%）；W2 1单8双 ¥512 P 15.9% ⛔刹车超帽；机器刹车档 W3 ¥256 11.7%；W4 用 2 萨格勒布作单 11.4%（死门 2 开 10 43% 排第一）；胜负彩刹车档 V1 0.51 不出。
- 账房：10 月净 −6,997，26146-T1 ¥384 首夜死于 4 波尔图单选 3（0-1 PSV）→ 实余 ¥619；刹车 26144/26145/26146 三连全灭。
- Polymarket 0 场 ≥$2 万（最高 4 桑德兰 $13k），富勒姆型 0；CR2 ⚑ 1 条（4 客 56）。

**How to apply:** 待 Jun 草案走 §3 桥（只一次）→ §4 审票登记（`betslip preview-set`）→ 赛后 `zucai-premise-corrections --issue 26147 --apply`（研究已写 12 支队的纠正：AZ Parrott/Echteld、尤文位次/Conceição、桑德兰垫底、水晶宫、米兰、塞尔塔、霍芬海姆、皇社等）+ `retro encode`。
