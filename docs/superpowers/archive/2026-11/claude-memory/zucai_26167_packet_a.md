---
name: zucai-26167-packet-a
description: 26167 分析包 V1（11-21 售日当天 11:10）·停售 11-21 周六 22:00·常态冷板 nA0/nB2/nb4/nC5/nD3·许可单 1 条（6 阿森纳 b 档 5/6）→机器默认空仓·参考形 2单7双 ¥256 11.56%（单 9、13 未许可）·14:00 位移复核与 21:30 德甲首发未做
metadata:
  node_type: memory
  type: project
  originSessionId: 04a3eb56-5eb7-4668-bc57-b47c78cb4515
  modified: 2026-11-21T03:11:06.867Z
---

26167（英超 6、德甲 6、意甲 1、西甲 1；国家队窗口后第一轮；停售 2026-11-21 22:00；德甲五场 22:30 开球、首发 21:30 停售前可见）。Jun 11-21 10:37 说「开始 26167 分析 SOP、逐场深研」，11:10 出 V1。

- **状态**：13 份研究用的是竞彩泳道当天 09:35 的研究（并集池对号），场 9 勒沃库森–帕德博恩不在竞彩板，10:52 单独 `research run`；`judgment brief --write`、反证矩阵、结构对准、死亡同格、`fact-check`（可单选档 6 场，反证 1 场＝罗马）、四路人工取证、`preview-set` 都跑了；`packet-check` 核心结构齐全；页面 https://claude.ai/artifact/TeKpzLg1xxixjGaRw8FUCQ（slug d7c3ba39-9153-48f4-a178-0f61d9681641，版本记在 `zucai/26167-page-claude.json`）。期前定额 Jun 选 ¥800 / ¥1,600，已 `account precommit`；中奖后不加码线仍是合计 ¥576。
- **板型（500 去水 11:00）**：B 9 勒沃库森 74.3、13 罗马 73.8；b 11 莱比锡 62.9、5 热刺 61.5、6 阿森纳 60.8、10 多特 59.9；C 1、12、2、3、7；D 14、8、4。九场＝9、13、11、5、6、10、1、12、2；2 伯恩茅斯与 3 切尔西只差 0.2pp。没有边线场。
- **默认空仓**：许可单只有 6 阿森纳 5/6（④ 的读法是 Zubimendi、Saka 不算中轴格；算进去就是 4/6）；9 勒沃库森 2/6；13 罗马 4/6——研究写「Svilar、Mancini、Dybala 确认首发」，Gasperini 11-20 原话只是「都恢复了」，④ 记 ✗、单退成双；10 多特 4/6（Guirassy 未随队只有媒体报道）。按默认原样是 1单8双 ¥512，超降形价帽。字典主形 `9:3 13:0 11:10 5:31 6:10 10:10 1:31 12:30 2:31` 与白防线形同票；12 沙尔克–斯图加特死门 30 对研究 10，硬币。
- **没做的**：14:00 备料后位移复核、21:30 德甲首发、桥；26166 未结账，所以「上一期翻车场同格」、§1d 第 ③ 句、奖池滚入都留空。
- **别名缺口**：早备料 4 场没对上竞彩板，根因是别名表缺「埃沃斯、埃尔沃斯堡、托特纳姆热刺、皇家贝蒂斯、勒沃、帕德博」，已加进 `nutmeg/data/jczq_club_team_aliases.json` 并 `decision-alias-propose --issue 26167 --apply` + `decision-entities-sync`；改动未提交（当时分支 feat/2026-11-20-goals-display）。
- 纠正账：C-52f66ecf（场 13）、C-f70fadd9（场 7）、C-8d5a9d5f（场 2）。构建脚本在会话 scratchpad `…/04a3eb56-…/scratchpad/pk167/`（`build167.py` 排版与断言、`cells167.py` 判读格、`facts167.py`＋`epl167.py` 取证与成段文字、`load167.py` 按对号表取研究、`md2html.py` 横幅写死）。

**Why:** 下一会话要知道 V1 验到哪一步、空仓结论靠什么、今天还欠哪两次复核。
**How to apply:** 先 `judgment packet-check --issue 26167`；全量重建前 diff `26167-packet.md`（见 [[feedback-packet-rebuild-concurrent-edit]]）；售日当天出包时研究在竞彩侧，重研要连竞彩侧文件一起处理。关联 [[zucai-26166-packet-a]]、[[research-run-nested-session-pitfall]]、[[renjiu-shape-dictionary]]。
