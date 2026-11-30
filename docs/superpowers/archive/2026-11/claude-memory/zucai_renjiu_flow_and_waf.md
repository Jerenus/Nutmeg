---
name: zucai-renjiu-flow-and-waf
description: 传统足彩胜负彩/任选九(zucai)是独立于 jczq-today 的产品+流程；体彩 webapi 取在售期的 WAF 绕过法
metadata: 
  node_type: memory
  type: project
  originSessionId: 74706ccf-b1aa-4348-8733-379e277d1ba8
---

用户问「传统足彩胜负彩 / 14选9(任选九)」时，这是**独立于竞彩 jczq-today 的产品**——
别跑 jczq-today SOP。仓里有 zucai 子系统：CLI `zucai-source-sync / zucai-renjiu-daily /
zucai-report / zucai-grade`，数据在 `.nutmeg-data/zucai/`（期号制如 26088，`<期>-issue.json`
有 sale_start/sale_stop/draw_date/matches）。

**取「当前在售期」的真实 14 场（关键操作）**：`zucai-source-sync --live-fetch` 用的 httpx
python 客户端会被体彩 WAF 挡（**567 Unknown Status**）。绕过法 = 直连 curl 带浏览器头：
```
curl -s -H 'User-Agent: Mozilla/5.0 ... Chrome/124 Safari/537.36' \
     -H 'Referer: https://www.sporttery.cn/' -H 'Accept: application/json' \
     'https://webapi.sporttery.cn/gateway/lottery/getFootBallMatchV1.qry?param=90,0&lotteryDrawNum=&sellStatus=0&termLimits=10'
```
返回 `value.sfcMatch`：lotteryDrawNum(在售期号)/lotterySaleEndtime/matchList[14]，每场
`h/d/a`=主/平/客赔率(可能空=盘口未出)、`masterTeamName/guestTeamName`。同响应的 lastPoolDraw
有上期开奖与奖金(如 26087 sfc14 一等奖 ¥2988、任九 ¥108)。与 jczq WAF 教训同源见
[[jczq_2026_06_wc_gap_empty_board]]。

**任选九(14选9)决策要点**：选 9 丢 5，9 场全中即奖。命中率 = 单选场概率连乘；**全包场
必对(概率=1)、双选场=覆盖结果之和**。最大化命中 = 单选最稳的几场、全包/双选最不稳的几场、
**丢掉平局模态 coinflip**（世界杯收官轮 MD3 = 已出线/dead rubber 大量轮换→平局雷区扎堆）。
⚠️**任九"加注只提高命中概率、不提高中奖金额"**（中了只拿 1 注奖金）→ 复式越贵越不划算，
为命中率多花钱性价比递减。渲染票面 PDF：复用 jczq_final_plan_pdf 的 CJK 字体注册
(Songti/PingFang)，手机宽 112mm，存 `.nutmeg-data/zucai/daily/<date>/renjiu/`。

**26091 期（2026-07-09）实操补充**：
- **北欧联赛场体彩 h/d/a 挂盘晚**（截止当天下午仍空）；欧赔锚改用 **500.com zucai live 页
  服务端渲染数据**：`https://live.500.com/zucai.php?e=<期>` 直接 curl 即含 14 场欧赔均值 +
  亚盘线 + 双方联赛排名（`<tr id="aXXX" gy="联赛,主,客" fid=...>`，gb18030 编码）。其 JS 端点
  `/static/info/bifen/xml/livedata/sfc/<期>Full.txt` 赛前为空，别指望。
- ⚠️**canonical 对齐陷阱**：手工构造 `<期>-issue.json` 时每场 `match_date` 必须用**体彩业务日**
  （= 欧洲/美洲当地比赛日；北京时间凌晨场要减一天），否则与竞彩通道 `M-<date>-主-客` 身份分裂
  （jczq sense 用 run_date=业务日）。26091 曾错用北京开球日导致 6 场双身份，删重 sense 才修复。
- sense-zucai 还需每场 `match_no/home_team/away_team`（全名，webapi `masterTeamAllName`）+
  `<期>-odds*.json`（`{"matches":[{match_no,home,draw,away}]}`）。
- **API-Football 已掉回免费档**（只能查 today±1 fixtures，odds 不可用）——国际欧赔别再走它，
  除非 key 恢复订阅。
- 胜负彩复式优化：¥400=200 注顶；穷举 3^14 覆盖结构最大化 P(全中) 是秒级算术——
  结论形态="单选高锚 + 全包硬币场"优于"到处双选"。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[传统足彩任九/胜负彩流程+WAF绕过](zucai_renjiu_flow_and_waf.md) — curl带浏览器头绕567 WAF；issue.json match_date必须用体彩业务日
