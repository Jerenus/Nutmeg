# Nutmeg Scheduler Operations

> **现状（2026-11-18）**：本文只写仍现役的 `scripts/openclaw/nutmeg_scheduler_ops.py` 两条子命令 `run-strict` 与 `build-context`。交接文件 `nutmeg-handoff.json`、`decision-close` 收盘链、18:20 每日最终决策与 18:40 补跑已退役（2026-10-01 停用，原文在 git 历史）；现役调度见 `docs/ops/2026-09-20-scheduled-dataflows.md` 与 `docs/ARCHITECTURE.md` §2。

The scheduler keeps deterministic project commands separate from model-driven
judgment. The `com.nutmeg.decision.am` LaunchAgent owns the official morning
stage; settlement belongs to `com.nutmeg.day.settle` and closing odds come from
the rsi loop's titan007 backfill (see `docs/ops/2026-09-20-scheduled-dataflows.md`).
Since 2026-12-04 OpenClaw runs no Nutmeg schedule. Its last two deterministic
tasks moved to LaunchAgents that reuse the same script:
`com.nutmeg.decision.settle` (08:10, `ops-run` → `decision-settle` for yesterday,
then `build-context`) and `com.nutmeg.decision.pm` (17:15, `run-strict --stage am`
under a 900-second `scripts/with_timeout.pl` limit, no retry). The 12:30 D1/D2
settlement rehearsal (`decision-settle --dry-run` + `build-context`) was retired.

## Operations Command

```bash
uv run python scripts/openclaw/nutmeg_scheduler_ops.py --help
```

### `run-strict --stage am [--run-date <日>]`

- Runs `decision-am` with `--format json` and returns nonzero when a structured
  sub-step fails. It does not search human-readable output for success markers.
- On success it writes a compact `daily/<date>/scheduler-context.json` and prints
  `NUTMEG_OK stage=am run_date=<date>`; on failure it prints `NUTMEG_FAILED` and
  exits 1. The 08:00 LaunchAgent retries once after 30 minutes; the 17:15
  `decision.pm` run does not retry (a 900-second timeout exits 124 and leaves a
  timestamped `NUTMEG_FAILED` line in `logs/decision.pm.err.log`).
- **Empty board**: when the only failed step is "Sporttery has nothing on sale"
  (the list is fully empty or nothing is on sale yet; the single check lives in
  `market_data.only_nothing_on_sale`), it prints `NUTMEG_OK … empty_board` and
  exits 0 without building the context. A calculator glitch while matches are on
  sale, or any other failed step, still fails.
- **Failure and recovery events**: a failed run publishes one deduplicated
  `operations.failure` notification (secret-like values are redacted from the
  summary); a later successful rerun of the same stage and date publishes one
  `operations.recovered`. The per-run state is kept in
  `.nutmeg-data/state/scheduler-operation-events.json`. Telegram transport
  failures do not recursively generate Telegram alerts.

### `build-context [--run-date <日>]`

- Regenerates `daily/<date>/scheduler-context.json` without rerunning AM: the
  current day's fixtures from `sporttery_markets.json`, the league / team
  profiles of that board and the alias-coverage audit. Profile or audit errors
  only degrade the context (`NUTMEG_CONTEXT_WARN`), they never fail it.
- The retired `close` / `settle` stages (`retry-settlement`, `validate-preclose`,
  `verify-close`) were removed on 2026-09-23 together with their LaunchAgents.

## Notification Ledger

Since 2026-10-08 the notification ledger is `.nutmeg-data/notifications/ledger.jsonl`
(`nutmeg/notifications/notify.py`: one line per send attempt, dedupe on kind + key +
fingerprint, a failed send is retried by the next call with the same identity). The cutover
imported the 162 delivered rows of the old `.nutmeg-data/state/state.db`; that file and
`.nutmeg-data/notifications/artifacts/` were then deleted.

The `notification-status/show/retry` commands were removed 2026-10-03 (no use in
the prior month); the four-table SQL outbox itself was removed 2026-10-08.
