---
name: kernel_schema_baseline_2026_10_13
description: 2026-10-13 Jun 裁「清理删除」空表后，内核 47 步迁移链压成一条基线、删 130 张空表与 9 份 schema 模块；老库重排机制、备份位置、留下的 11 张空表
metadata:
  type: project
---

2026-10-13 Jun 问「78 张空表的 schema 有用吗」，实查 ontology.db 185 张表里 141 张 0 行（operator_* 77 + Dream 影子 policy_*/discovery_* 20 + 零散 44），现役代码零引用 134 张；Jun 裁「清理删除」，推翻 10-03 §5「迁移链不压基线」。

做法：`migrations.py` 4,842→811 行，`MIGRATIONS = (baseline_2026_10_13,)`；新建库 = create_all + 种子 + 11 条守卫触发器。老库 `_rebase_legacy_chain`：账本必须恰为 1..47 且末行校验和 `69084dca…`（否则 drift）→ 退役表逐张断言 0 行 → 删 `actions` 上引用 operator 表的 7 条触发器 → 删 130 表 → 补 22 条权限（生产库 123 vs 新建库 145，旧链只在新建路径种 replay_adjudicator）→ 账本换 1 行。数据行不动。生产库经 `nutmeg ontology guarded-init` 重排，备份 `.nutmeg-data/archive/ontology-before-baseline-20261013{,-guarded}.db`（各 49 MB）。重排后与新建库 pragma 级结构零差。

留下 11 张空表：ticket_settlements/bet_leg_settlements（finance.py 有写入路径）、factor_definitions/flag_instances/observations（有读）、source_runs/historical_replay_runs（外键+读）、venues/evidence_bundles/zucai_fixed_prize_policy_revisions/factor_families（被有数据表外键指向，删要重建表）。再删另案。

**Why:** 空表本身零成本，但 4.5k 行 schema 源码与 4.8k 行迁移链是读代码的噪声，且「删不掉」只是迁移链锁住；Jun 要项目越来越合理。
**How to apply:** 以后改 schema = 改 Table 定义 + 新增 Migration(version=2…)，不再有旧步号；旧 golden 在 `tests/ontology/golden/legacy_schema_47.sql`（重排测试夹具，别删）；新 golden `fresh_schema.sql` 用 `NUTMEG_UPDATE_GOLDEN=1` 重生成；要删那 11 张先删写入代码或重建外键表。证据 `docs/superpowers/evidence/2026-10-13-kernel-schema-baseline.md`。相关 [[ops_audit_2026_10_12]] [[overdesign_audit_2026_10_03]] [[design_series_2026_10_01]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐内核 schema 基线重排(2026-10-13 Jun 裁「清理删除」)·47 步迁移链→1 条 baseline·185→55 表·删 130 空表/9 schema 模块·老库原地重排(退役表断言空/补 22 权限/账本 47→1)·备份 archive/ontology-before-baseline-20261013*.db](kernel_schema_baseline_2026_10_13.md) — 留 11 张空表(7 有写入路径+4 被外键指向)另案；旧链冻结 tests/ontology/golden/legacy_schema_47.sql；迁移 = `ontology guarded-init`
