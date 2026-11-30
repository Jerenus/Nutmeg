---
name: jczq-arena-rule-competition-2026-11-07
description: Jun 定竞彩虚拟规则赛 Arena：10–100 倍分档，AI 投规则、评审、封存、前瞻 90 天赛季；全程虚拟，和 best-of-N 随机地板比
metadata:
  type: project
---

2026-11-07 Jun 要求每天做 10–100 倍分档的虚拟组合追踪，并参照 AI 写论文做竞赛；选定「价格为主，研究一组」「规则赛」。设计在 `docs/superpowers/specs/2026-11-07-jczq-arena-design.md`，Jun 已确认并要求作为独立分析线运营，RUNBOOK 泳道 C。

**Why:** 摸底 145 天无逻辑稳定强过随机串，所以标准只能是相对地板；选手越多越容易撞运气，冠军要过 best-of-N 随机线。

**How to apply:** 虚拟票只写 `.nutmeg-data/jczq/arena/`，不进 betslips 和判断层。历史体彩价约 21:50、国际盘约 17:15，所以每日冻结定 18:40。见 [[jczq-hhad-notwin-gap-2026-11-06]]。

**第 1 季开赛（11-07）**：代码提交 8adf49dd，定时 arena.freeze 18:40、arena.settle 09:50/15:50 已装载。6 名 AI 投 14 条，评审过 C-1、E-1、F-2；封存验证只过 S1-C-1（ROI −20% 对地板 −30%），E-1（−54%）、F-2（−47%）未过，不重试。阵容 23 条，赛季 11-07 起 90 天。评审指出主分含少吃抽水的结构优势，榜单因此加「超预期」列。下季投稿前要先有选手脚本留档，C/D/F 这季没留，变体数无法核对。

**命名与 RSI（11-07）**：Jun 定名「竞足竞赛」，代码标识仍是 arena。RSI 设计 `docs/superpowers/specs/2026-11-07-jingzu-competition-rsi-design.md`：接入现役 RSI，三层迭代（规则、筛选、方法），影子赛道 13 条作筛选对照，实验 JZ1、JZ2，滚动封存，每季投稿说明、评审标准、淘汰名单三件事 Jun 签字，其余自动。书面版待 Jun 审，审后走 writing-plans。
