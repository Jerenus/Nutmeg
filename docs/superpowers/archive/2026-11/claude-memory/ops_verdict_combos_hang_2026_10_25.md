---
name: ops-verdict-combos-hang-2026-10-25
description: day.verdict 第二步 research verdict 在周末大板被 SIGKILL(exit 137)/跑 19 小时的根因＝enumerate_combos 全枚举(23 腿×9 选项→5,900 万候选全留内存)；10-25 修：堆维护 top + max_pool=12 裁腿(verdict/CLI 用，gym 不裁)，23 场板 2.2 s；未 commit
metadata:
  node_type: memory
  type: project
  originSessionId: 7d6cbf85-6417-4b13-bab5-ccf43907f7d5
  modified: 2026-10-25T01:13:59.821Z
---

**现象**（runs.jsonl）：`com.nutmeg.day.verdict`（12:30/18:45）第二步 `research verdict --day` 周中 2–27 s；周末板 10-17 跑 68,296 s（19 小时才完）、10-18 33,299 s 后 exit 137、10-24 13:20（3,010 s）与 20:09（5,093 s）两次 exit 137。手工跑同一天只要 6.8 s / 100 MB——因为赛后 `judgment_legs` 只留未开球场，枚举量归零。

**根因**：`verdict_page.build_verdict` → `jczq_combos.enumerate_combos(legs, top=5)`：候选数 ≈ C(n,4)×9⁴（每腿 6 个胜平负单双 + 3 个让球），10-24 12:30 23 条未开球腿＝5,900 万、10-17 18 腿 2,070 万、周中 11 腿 230 万；旧实现把全部候选建成 dict 存进 list 再 sort，内存吃光被系统 SIGKILL（内核 jetsam 日志已滚掉，无法直接取证，但 137 + 时长 + 候选数三者一致）。另一会话 10-24 11:23 也因同一函数把 `jczq-combos --day` 命令 pkill 掉。

**修法（10-25，最少代码）**：`enumerate_combos` 加 `max_pool`（只在每腿最优选项 p 最高的 N 条腿里枚举，`None`＝不裁）+ 用 heapq 只留 top；`verdict_page` 传 `max_pool=12`、CLI `jczq-combos --max-pool 12` 默认；gym 四处调用不传（回放语义不变）。验证：10-24 12:30 板 2.2 s / 33 MB，10-17 1.9 s；`tests/decision/test_jczq_combos.py` 新增两例，verdict/gym/jczq 子集 61 项通过；`gym verify` 见会话记录。**未 commit**（工作区还有另一会话的 SOP/代码改动）。

**Why:** 判决页每天两跑，周末必挂——是运维账里最稳定的红。
**How to apply:** 周末 12:30/18:45 看 `runs.jsonl` 的 day.verdict 第二步秒数应 <30 s；若再出现 137 先查 `judgment_legs` 腿数。改 `enumerate_combos` 语义前先跑 `gym verify`。关联 [[nutmeg-launchd-state]]、[[jczq-combos-blind-spots]]、[[ops-audit-2026-10-12]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⚠️day.verdict 周末被 SIGKILL/跑 19 小时根因＝enumerate_combos 全枚举 5,900 万候选留内存(2026-10-25 已修：堆 top + max_pool=12 裁腿，23 场板 2.2 s；未 commit)](ops_verdict_combos_hang_2026_10_25.md) — 周末看 runs.jsonl 第二步秒数；gym 不裁腿
