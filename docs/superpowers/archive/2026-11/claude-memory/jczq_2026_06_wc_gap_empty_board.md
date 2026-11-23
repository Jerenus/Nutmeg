---
name: jczq_2026_06_wc_gap_empty_board
description: 2026 年 6 月初竞彩盘子极薄（世界杯前空窗），且早场快照会漏掉当天晚些才挂出的场次
metadata: 
  node_type: memory
  type: project
  originSessionId: 5bc9becb-3d97-498b-9904-02cd0b53ee18
---

# 2026-06 世界杯前竞彩空窗 + 早场快照漏盘教训

**两个独立事实，别混淆：**

## 1. 真背景：WC 前盘子极薄
2026 世界杯（美/加/墨，约 6/11 开赛）前空窗——欧洲各大联赛 5 月底收官、欧冠决赛 5/31 踢完、国家队进集训。5/30 起竞彩盘子骤减（5/30 无 context、5/31 与 6/01 连方案都没生成）。此期每天只有零星**国际友谊赛**（热身），常 3 场左右。WC 开赛后恢复且会很满。

## 2. ⚠️ 关键教训：早场 09:32 快照会漏盘，别据此判"空盘"
2026-06-02 早 09:32 launchd 抓的 `sporttery_markets.json` 只有 182 字节、**无 `matchInfoList`**，我据此（+一次也返回空的 API 调用）下结论"今天 0 场、无方案"。**错了**——用户说"看到友谊赛"，复查发现当天晚些盘子挂出 **3 场国际友谊赛**（周二201 克罗地亚vs比利时 / 202 格鲁吉亚vs罗马尼亚 / 203 威尔士vs加纳，6/03 凌晨开赛）。删旧快照重跑 `jczq-tiered` → 抓到 34KB 含 3 场；实时打 `getMatchCalculatorV1.qry` 也返回这 3 场。**竞彩盘整天滚动更新，早场快照只是某个时点。**

## How to apply

- 出"0 场/¥0"时**别立刻判空盘**。先**删 `daily/<date>/sporttery_markets.json` 旧快照 + 重跑**，或实时打 `getMatchCalculatorV1.qry` 复核。盘子可能晚些才挂。
- 第二数据源 `nutmeg/data/fcom500.py` 的 `Fcom500Client + parse_jczq_list` 抓 `trade.500.com/jczq/?playid=312&g=2&date=YYYY-MM-DD`，独立交叉验证（解析 match_no/对阵/联赛/开赛）。
- WC 前这种 3 场全是**国际友谊赛**：tiered 引擎吃得到但**撑不起 4 档结构**（无 ≤1.65 真热门 / E 要 4-5 腿场次不够），诚实出 ¥0。设计、非 bug。友谊赛=§31 软热高发区（轮换/低强度/favorite 跑不出），别当正路胆。关联 [[jczq_5_30_calibration_landed]] [[jczq_advice_style]]。

## 3. ⚠️ 新故障模式（6/11 WC 揭幕日）：降级响应会**覆盖**完好快照

2026-06-11（WC 揭幕日，盘上 20 场 周四001~周三021）：12:00 launchd 跑 `jczq-today` 时体彩 API 正常（bold_odds.json 落了 20 场欧赔）；15:04 手动重跑时 `webapi.sporttery.cn` 已被 WAF 降级（先返回只含 vtoolsConfig 的空壳、后直接 403），而 `persist_sporttery_snapshot`（jczq.py:570 → jczq_bold_combos.py）**无条件覆盖**——完好的 12:00 体彩快照被降级响应冲掉，磁盘上只剩 Telegram 里那份 12:00 决策包可作权威票面。`load_bold_odds_snapshot`（jczq.py:564）有复用逻辑所以欧赔幸存。

- **判别**：`sporttery_markets.json` 只有 `vtoolsConfig` 无 `matchInfoList` = 降级响应，包里的"空盘/¥0"是数据假象不是引擎判断。
- **WAF 403 时别反复 curl**——越打越封；隔几小时再跑。
- **已修（2026-06-11 当天落地）**：spec `2026-06-11-fcom500-sporttery-fallback-design.md`——persist 防覆盖守卫 + `fetch_sporttery_value_with_fallback`（sporttery 403/空壳 → trade.500.com 备源，合成同形 value，仅 had/hhad 池，快照带 `nutmegSource: fcom500-fallback`）。实机验证：403 当天回退跑通、决策包恢复真实盘面。

## 实证：2026-06-04 复盘（确证"友谊赛 favorite 不可靠"）
薄盘只出 A 一张（2串1 @3.04 ¥35）：周四204 法国(had **1.18** 超热门)让胜 + 周四205 墨西哥让胜。结果 **法国 1-2 科特迪瓦**（法国排 WC 前大轮换阵、84' 被绝杀），让胜直接崩 → A 输 −¥35。205 未及结算但票已死。累计 8 天（5/25~6/04）整票 **0/11**、净约 −¥260。§30 纪律：**不加新规则**（单日+薄盘零显著性，0/11 属 −13% 抽水正常方差）。教训=决策链 critique §5"情境异常(轮换/动机)不在数据管线"的活案例——引擎只看 1.18 赔率、看不到法国试验场。**这段空窗期对超热门让球 cover 更保守、甚至空仓更优。**
