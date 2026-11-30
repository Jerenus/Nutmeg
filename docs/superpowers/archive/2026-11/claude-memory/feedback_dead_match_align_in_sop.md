---
name: feedback-dead-match-align-in-sop
description: "⚠️近期死亡场同构对位进 SOP(2026-10-28 Jun 定)·§1e 常驻 A 三屏、与 §1c 翻车面/§1d 结构对准同屏·`experiments/dead_match_align.py --issue <期>`·死＝票形被开出排除面/单死·只展示·§5⑬ 记事后"
metadata:
  node_type: memory
  type: feedback
  originSessionId: d64e9355-0bf1-4912-91e4-4bd62b043d3e
  modified: 2026-10-28T02:28:13.894Z
---

2026-10-28 Jun 看了 26152 的「参考近期死亡的比赛，找到和今天相同结构比赛」分析后定：**这类同结构死亡分析每期都要做，放进 SOP，和翻车分析放在一起**。已落地为分析包 §1e（`.claude/commands/zucai-packet.md`、RUNBOOK B5e、RULEBOOK 期计数账各一处），机器底稿 `uv run python experiments/dead_match_align.py --issue <期> --out .nutmeg-data/zucai/<期>-dead-align.md`，测试 `tests/experiments/test_dead_match_align.py`。

**Why**：Jun 读包的固定问题之一是「最近死在哪种结构上、今天有没有同一种」；§1d 只给同格历史开出分布，不区分「翻车」与「票死」，也没有锚方完整度这一维。首铺（26152）显示 6 米兰 / 8 尤文落的「C·锚方 fail·洞在热门·价内·真实」近七期 6 场翻 6 死 4；排平双近七期死 38% vs 排除面市场价 24.6。

**How to apply**：①「死」口径＝机器研究票形被开出排除面或单选未开（与 §2 死法清单同口径），翻车但票活标 ✗ 分开；②结构键 档×锚方完整度×洞位×价态×标签，近 7 期无同格退到前三维；③死法形状按票形（单/排非热门胜/排平/排热门）给近期与全前瞻两列，对照排除面市场 P；④只展示，不改默认动作、不进六条件、不出翻车榜，不进 packet.json 旁车；⑤出包前先重建样本表，上一期赛果缺口先 `zucai-official`；⑥§5⑬ 记事后，RULEBOOK 期计数账加一行。关联 [[zucai-26152-packet-a]]、[[jun-zucai-reading-questions]]、[[zucai-upset-label-check-2026-10-11]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⚠️近期死亡场同构对位进 SOP(2026-10-28 Jun)·分析包 §1e 常驻、与 §1c/§1d 同屏·`experiments/dead_match_align.py --issue <期>`·死＝票形被开出排除面/单死·只展示·§5⑬ 记事后](feedback_dead_match_align_in_sop.md) — 首铺 26152：6/8 落「C·锚方 fail·洞在热门」近七期 6 翻 4 死；排平双死 38% vs 市场 24.6
