---
name: ontology-kernel-v2-rebuild-progress
description: Ontology Kernel v2 rebuild — Packages 1-5 全并入 main 且 Intelligence OS M1-M6 已在其上合并；唯余 launchd 复启等用户门
metadata: 
  node_type: memory
  type: project
  originSessionId: 0967239c-8ed8-4c1f-8625-db45223f47ea
  modified: 2026-08-25T03:31:13.308Z
---

**⭐2026-08-25：Intelligence OS M1-M6 已在 kernel 之上并入 main（见 [[intelligence-os-m1-m6-merged]]），schema 升至 14（生产库仍 v9，首次 v2 命令自动迁移，已副本演练）。本条其余内容为 cutover 历史。**

**⭐2026-08-24 cutover 执行：P5A 迁移+对账（618场/2299快照/1107读/473果，0失配）→ 生产内核 `.nutmeg-data/ontology/` 已种史 → `NUTMEG_ONTOLOGY_V2=1` 已入 .env → 双泳道影子通过（jczq am + zucai 26110 via 新 ZucaiIssueIngestService，commit a19d60f）。唯余 launchd 三任务复启待用户按 L3 分级裁定。已知边界：kernel 评分 had-only（hhad/ttg 为后续包）；migration↔live 供应商身份接缝可能产生边界重复（已文档化）。**

Multi-package rebuild replacing the flawed JSONL/string-identity decision store with a
transactional SQLite ontology kernel + typed Actions + DuckDB analytical projections.
Umbrella spec: `docs/superpowers/specs/2026-07-20-ontology-kernel-v2-design.md`.

**Status as of 2026-07-21 (all merged to `main`, 889 tests passing):**
- Package 1 — governance/evidence kernel (Actions, permissions, migrations, artifact store). ✅
- Package 2A/2B — football identity + market + evidence fact layer (sense). ✅
- Package 3A/3B — belief layer (read) + finance/outcome loop (express/reconcile); ¥400 budget,
  atomic ticket approval, had 3-way settlement, no-pending-on-missing-outcome. ✅
- Package 4A/4B — calibrate: DuckDB substrate (6 provenance cols, high-watermark builds,
  keep-last-good), pure scoring, five scorecards, Shapley factor attribution (+confounded guard),
  shrinkage estimates, lifecycle *proposals* (applied only by judge_operator Action), RegimeVector
  (thermometer, pre/post-match split). ✅

- Package 5A + 5B(reconcile) — historical importer + reconciliation (`nutmeg migrate-decision-store`).
  ✅ merged. Idempotent, read-only on source. **Reconciliation is CLEAN (reconcile-v2, superseded
  bucketing):** real-data dry run = 136 matches/350 snapshots/245 reads/91 outcomes; **90 matched /
  0 mismatched** had Brier (exact ≤1e-6), 10 superseded (revised series keep only latest belief), 89
  no-baseline (hhad/ttg — 4A scores had only). The old "9 mismatches" were a (match,market)-join
  artifact, now resolved. Old snapshot `fair` is nested by market (`{"had":{...}}`) — import had book.

**Go-live seam in progress (fresh-start cutover, 2026-07-22):** `NUTMEG_ONTOLOGY_V2` flag
(`AppSettings.ontology_v2`, default OFF) routes `decision-*` to `nutmeg/decision/ontology_adapter.py`.
- `decision-am` ✅ cut over (`run_decision_am_v2` = fetch → market_day_ingest; validated on real
  2026-07-19 data: 7 matches/8 snapshots into temp kernel). No money/push.
- `decision-read` ✅ cut over (`run_decision_read_v2` commits Read payloads as kernel forecasts;
  old-style factors dropped+counted). Read payloads carry kernel match ids. No money/push.
- `decision-close` ✅ cut over (`run_decision_close_v2` = express legs → kernel Tickets; ¥400 cap
  enforced by REUSED `compose_tickets` — kernel only stores allocation; idempotency-keyed tickets;
  unresolvable legs skipped+counted). Self-review fixed a real bug: hhad legs with a line were
  silently skipped (selection_id_for filtered by line; handicap belongs on the leg not the selection).
- `decision-settle` ✅ cut over (`run_decision_settle_v2` = reconcile outcomes from
  `daily/<date>/results.json` + settle tickets → calibrate). No-result match → no pending settlement.
- **All four verbs validated as a full loop on real 2026-07-19 data (temp kernel, read-only):**
  am(7 matches)→read(7/7)→express(1 main ¥100)→settle(1)→calibrate(3 scorecards). 910 tests pass.

- capture-closing v2 ✅ (`_capture_closing_v2` ingests INTL-only closing snapshots from
  `bold_odds_closing.json` via `market_day_ingest(snapshot_kind='closing', sporttery_snapshots=False)`
  — self-review fixed: sporttery closing snapshot was beating intl on as_of, giving a false CLV ref).
- v2 report ✅ (`_report_v2` renders kernel-fed markdown to `daily/<date>/decision-report-v2-<date>.md`;
  pushes ONLY with `--dispatch-telegram`, gated by `--dry-run` default dry = NEVER a live send). PDF
  not ported (markdown carries same content — nicety, not a blocker).

**STATE (914 tests pass, all gates green): the flag is SHADOW-READY** — all 4 verbs + capture-closing
+ report on the kernel. Full loop validated on real 2026-07-19 data (temp kernel, dry): am(7)→read(7/7)
→close(8 closing snaps, 1 ticket ¥100)→settle(1, 3 scorecards); report ¥100 stake/¥200 payout/¥100 net,
closing coverage 100%. CLI seam validated with flag on + `NUTMEG_DATA_DIR` isolation (no prod kernel
created). Safety invariants hold: flag default False, schedules 0 loaded (paused), freeze archive intact.

**P0 包完成并真实验证 (2026-07-22, merged fc3de90):** ①odds-faithful 结算——`bet_legs.entry_odds`
(migration 9 guarded ALTER), LegInput 强制 odds>1.0, payout=stake×Π(WIN腿odds), VOID=push(×1.0)全VOID退款,
旧NULL腿走占位路径且 `settlement_method_version` 可审计('odds-faithful-v1' vs 'had-3way-v1');
②okooo 赛果源——settle 自动抓 okooo(竞彩号→matchId→kernel match via external_identifiers),
manual results.json 仍可 override(收真比分"2:1"或 home/draw/away),未终局跳过、次日同 key 幂等补结。
**⚠️2026-07-22 毒赛果事故(已修复,merged 44ea39c→main):** 我误判本机时区(⭐**本机=Asia/Shanghai
北京时间**,勿再按美东推),在比赛开球前跑了 settle;okooo 开奖页对未开奖日期**回退显示最近开奖日的行**,
行号与当日竞彩号相撞 → 3场未踢比赛被写入别日比分并结算了1票(全是假数据,当时汇报的"首尔1-1/富川0-0/
光州1-2 真实赛果验证"全部作废)。修复=**kickoff guard**(结构性防御,与源无关): `_results_v2` 自动路径
只接受 `scheduled_at+110min < now` 的比赛赛果;无/naive kickoff 永不自动结算;manual results.json 保持
人工 override(改期/腰斩出口)。已在真实毒源仍活跃时实证 guard: settle 0场0票。
**Prod store 已第3次重建(干净,schema 9, odds-faithful):** 4场/4判读(含光州lineup_news_gap偏移)/
2票¥100带odds(1.65/1.80)/0结算0赛果,ledger -100。今晚(07-22 18:30北京起)比赛踢完后跑 settle 才是真结算。
其他教训: kernel match id 随 store 铸造(重建后 reads/legs 旧 id 失效,按队名重映射);失败 Action 曾永久消耗幂等键——**2026-08-25 起已改**(676d3e8)：FAILED 终态重试时键
释放为 `#failed-<action_id>` 后缀(审计行保留)并重新执行；COMMITTED/REJECTED 重放语义不变。**盘口广度(hhad/ttg/crs)仍是下一个最有价值的包**(富川/光州的判断密度在 ttg 轴)。

**Remaining = the shadow day + go-live (user-run):** `NUTMEG_ONTOLOGY_V2=1`
→ run one live day dry (no `--dispatch --no-dry-run`) → review markdown report + `nutmeg ontology status`
→ **on explicit user approval** `launchctl bootstrap` the 3 plists (the one irreversible step). Runbook:
`docs/ontology-kernel-v2-cutover-runbook.md`. **Never restore schedules or enable live pushes without explicit user go.**

**Hard constraints still in force:** decision launchd schedules (com.nutmeg.decision.am/close/settle)
were booted out (paused) — do NOT re-enable until Package 5 cutover gates pass; the freeze archive
`.nutmeg-data/archive/20260721-112449-ontology-v2-freeze` must NOT be deleted; `.nutmeg-data` is
production — verify read-only/replay into temp dirs, no `--dispatch-telegram --no-dry-run` without
explicit request; user-owned dirty files (SOUL.md, 3 decision plists, media/memory/scripts) never
modified. Per-package pattern: worktree → TDD → self-review → `--no-ff` merge → remove worktree.
See [[decision_ontology_design]].
