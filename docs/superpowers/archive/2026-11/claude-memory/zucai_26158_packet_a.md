---
name: zucai-26158-packet-a
description: 26158 分析包 V1(11-02 22:52)→V1.1(23:25 校准·空仓)→**V2(11-04 11:39 售日重研 14/14)**·亚冠2+欧冠8+英冠3+巴甲1·停售 11-04 17:30·板型 nA1/nB2/nb2/nC7/nD2 半热板·**机器默认 W1 1单8双 ¥512 P 15.07%（单 14 弗拉门戈 A 档 80.3 线上 0.3pp、六条件 5/6；V1.1 口径 4/6→空仓，两读并列）**·初稿 D0 V2 ¥256 9.56%·PM 五场 ≥$20k（6 波尔图 $85k 钱→主）·Polymarket v2 接口修复
metadata:
  node_type: memory
  type: project
  originSessionId: 9ad013a8-cf19-4b1f-99e5-70bc61e864ff
  modified: 2026-11-04T03:40:10.299Z
---

26158（停售 2026-11-04 17:30；首场 1 浦项-钢巴 18:00，场 2 20:15）报告页 https://claude.ai/artifact/4T38KU3pveiBC12KoUgQxu（slug 1bee1076-4036-4607-a71b-b7c73986d36e）；落盘 `.nutmeg-data/zucai/26158-packet.md/.json/.html`，**V1.1 保留为 `26158-packet.V1.1.md/.json`**，11-02 的 14 份研究原件在会话 scratchpad `research_v1/`。
- **V2 流程（售日）**：11:00 定时备料 → 对号表自动只对 7 场，4 多特/7 PSV/9 斯拉维 的竞彩侧内核 id ≠ 足彩侧，手工写 `26158-channel-map.json` 补到 10 场（这三场今早 09:05 竞彩侧已重研，V2 直接消费）→ 把 14 份 11-02 研究 + 7 份竞彩侧 reused 副本移走 → `research run --day 2026-11-04 --budget 40` 重研 11 场（opus，11:17–11:22，收敛 14/14）→ 自动 legs-base → `judgment brief --write`（初稿 D0 V2）→ counter-matrix / structure_align / dead_match_align / `crowd polymarket --flow` → `preview-set`（并排 11 版 + 逐版死法清单）→ 写包/旁车/HTML/发布。**`research run` 对已存在的输出一律 skipped_done，重研＝先移走旧文件**。
- **Polymarket Data API v1 于 11-02 退役**（`/trades?market=` 410）：`nutmeg/data/polymarket.py::trade_flow` 改 `/v2/trades?condition_id=`、响应包在 `data` 里；测试已改（未 commit）。
- **V1.1 → V2 翻转**：14 弗拉门戈 79.8→80.3 进 A 档 + V2 研究 q1=✓（帕奎塔非中轴，Arrascaeta 在）+ 格雷米奥门将/中锋停赛 q3a=✗ → 5/6 → 许可单 1 → 半热板 3单6双/2单7双 单数不够 → **W1 ¥512**（票面与 V1.1 的 W1 完全相同：`14·3｜9·10 10·31 3·10 8·10 4·31 7·30 12·10 11·30`）。按 V1.1 口径（B 档 4/6）仍空仓——包里两读并列交 Jun。纠正账两条（14 ④ 中轴口径、9 ② 两份研究打架）。
- 新事实：3 利物浦 Gravenberch 脚跟骨裂（锚方 fail，1/6）；11 西汉姆赛前一天解雇 Nuno；9 Saliba 回归随队、媒体预计大轮换（④ ?）；6 那不勒斯「13 人」De Bruyne 未价；7 PSV 锚方 fail（Schouten/Pepi 替补），§1e 落「C·fail」格近七期 3 死 2、排除面开 40%。
- 人群：6 波尔图 $85k 整板最高钱→主 $30.6k（单笔 $20k @0.50）、5 科莫 $18.8k 同一钱包；8 曼城 单向价不动；富勒姆型都「形状像但不是」；博胆格 0。
- 账房：26157 Jun 实购三张 ¥800（T2 ¥384 9/9 派 ¥784，净 −16）已 encode；11 月 −113；刹车不触发。26157 复盘待做。
- 并排：W1 15.07% / W1·8研究面 14.78% / W1·6换11 14.64% / W2 12.58% / 3单6双 9.87% / D0 V2 9.56% / 丢光C 16.19% / max-P 27.95% / 9双 17.45% 超帽。

**Why:** 第一次售日整包重研并与前一天的 V1.1 并排；机器默认从空仓翻到出票，翻转只靠一条 0.3pp 的档线和一个中轴读法——这种边线翻转必须两读并列，不能只给一个答案。
**How to apply:** 桥上先复述两读与死法首行（11开1 24% 非 D 档；D0 第二行 5开1·D档）；有草案登记 `26158-B1 --trial`；17:00 看场 1 首发（已丢，只影响胜负彩）。复盘时记：A 档线上 0.3pp 的单、「两份研究打架」格（9 ②）、§1d 三格（6 +18、8 +13、9 +19）、§1e 7 PSV「C·fail」格。见 [[zucai-26157-packet-a]] [[zucai-26156-retro]] [[feedback-license-q4-no-silent-tick]]。
