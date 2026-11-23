---
name: nutmeg-concurrent-discovery-loop
description: Nutmeg 仓里有足彩 discovery loop 在并发写入，动 git 前必须确认其状态
metadata:
  type: project
---

Nutmeg 仓里有一个**足彩判断闭环（discovery loop）**在与我并发运行，会话期间持续写入：
`scripts/zucai_loop.py`、`experiments/attempts.log`、`experiments/archive/**`、
`experiments/policy-*.json`、`docs/superpowers/plans/2026-09-14-zucai-discovery-loop.md`，
以及中途新出现的 `nutmeg/{domain,services}/zucai_odds_source.py`。

2026-09-14 我并不知道它是另一个 Claude 会话、cron、还是 Jun 手动在跑。

**Why:** 不知情地在这个仓做 `git add -A` / 切分支 / 重写历史，会吞掉或破坏它的产出
（当天就因此污染了一条分支，见 [[git-staging-explicit-paths]]）。

**How to apply:** 做任何 git 写操作（commit / checkout / stash / rebase / merge）前
先 `git status --short`；发现 `experiments/` 或 `zucai_loop` 相关文件在动，就先问 Jun
那个 loop 是否在跑、能否暂停，不要自行决定。
