---
name: rsi_closed_loop_automation_2026_09_22
description: "2026-09-22 RSI 每日闭环运行器 `nutmeg rsi loop` 已实现并真跑（8 步 21 秒）；F3/F5/F9 前瞻结账适配器接入；plist 已写未装载（Jun 行权门）"
metadata: 
  node_type: memory
  type: project
  originSessionId: 43603145-7375-4176-9798-58c243c4a2d3
  modified: 2026-09-22T08:40:57.612Z
---

**`nutmeg rsi loop`**（`nutmeg/decision/rsi_loop.py`，设计 `docs/superpowers/specs/2026-09-22-rsi-closed-loop-automation-design.md`，首跑证据 `docs/superpowers/evidence/2026-09-22-rsi-closed-loop-first-run.md`）：每天一圈 closing_backfill → corpus_build → grade_prospective(F2/F3/F4/F5/F9) → verdict_due → factor_propose → hyp → team_strength → scoreboard → 报告 `.nutmeg-data/analytics/rsi-loop/<日>.md` + `latest.md`。全部子进程；只编排只追加；不写权重不改规则不登记不部署；同日幂等（`--force` 重跑）；`--dry-run` 打印命令；退出码非零仅步骤失败，「未到期」记 `not_due`。

- 新接前瞻适配器 `nutmeg/decision/rsi_grading.py`：F3（issue 窗 + top1≥60）、F5a（date 窗 + gap12∈[10,20)）、F9（date 窗 + belief 移动的 Brier 差）；只读语料 v2、按 registry window 过滤、不回补窗前。F8/R0/F1c 未接（各缺对象）。
- 修掉真 bug：`rsi grade` 幂等键只含 inputs_hash，同输入次日重结账撞 IdempotencyConflictError；现改为"输入未变，沿用已有 grade"退出 0。
- 首跑：8 步 0 失败 21 秒；判决 5 个全 not_due（F2 距 129、F3/F5 距 97、F4 距 12、F9 距 60）；提案 propose_zero×3（death_proof_count/C11/C12）无 propose_change。
- `ops/launchd/com.nutmeg.rsi.loop.plist`（10:45）已写，**未装载**：launchd 是四行权门之一，装载命令在证据文档末尾。
- 不自动的三件事：`turn` 候选变异、Telegram 通知、launchd 装载。

**Why:** 复核发现回放半圈只能手动转、前瞻链在结账处断；闭环的"人之前"全部可自动，人只剩登记/裁分层/部署。
**How to apply:** 看 `latest.md` 的「待人决定」即可；别手跑那八步；新实验要进闭环先写适配器进 `PROSPECTIVE_ADAPTERS` 并加入 `GRADED_EXPERIMENTS`。相关：[[t13_factor_registry_and_prep_2026_09_22]] [[rsi_experiment_persistence_landed]] [[nutmeg_launchd_state]]


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐RSI每日闭环运行器 nutmeg rsi loop 已真跑(2026-09-22)](rsi_closed_loop_automation_2026_09_22.md) — 8步21秒只编排只追加；F3/F5/F9前瞻适配器接入；判决全not_due；plist已写未装载(行权门)；看 analytics/rsi-loop/latest.md 的待人决定
