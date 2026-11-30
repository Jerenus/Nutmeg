---
name: zucai-official-draw-source
description: 用户指定的足彩开奖官方参考源——国家体彩通知公告页(lottery.gov.cn)，查胜负彩/任九开奖结果、中奖注数、单注奖金、销售额
metadata: 
  node_type: memory
  type: reference
  originSessionId: b1461444-a89d-485b-837a-06514374f238
---

足彩（胜负彩/任选九）开奖结果以后参考官方页面：
**https://www.lottery.gov.cn/xxgk/tzgg/index.html**（国家体育总局体彩中心 信息公开-通知公告）

- 内容：每期开奖公告，含 14 场赛果、一等/二等（任九）中奖注数、单注奖金、销售总额、滚存
- 用途：decision-settle / zucai-ledger 结算对账时的权威数据源（2026-07-15 用户指定）
- 相关：[[zucai_renjiu_flow_and_waf]]（在售期抓取走体彩 webapi + 浏览器头绕 WAF；开奖对账走本页）


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[足彩官方开奖参考源](zucai_official_draw_source.md) — lottery.gov.cn 结算对账权威源
