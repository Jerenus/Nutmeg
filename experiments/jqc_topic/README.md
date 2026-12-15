# 进球彩专题（2026-12-15）

研究脚本，不接生产流程。报告：`.nutmeg-data/reports/2026-12-15-jqc-topic.md`。
产物在 `<data>/analytics/jqc-topic-2026-12-15/`；官方原始页在 `<data>/external/sporttery-history/`；
football-data 2026-27 拉新版在 `<data>/external/football-data-refresh-2026-12-15/`（原 2627 目录未动）。

复跑顺序（`D=/Users/jz71/Projects/Nutmeg/.nutmeg-data`）：

```sh
uv run python -I experiments/jqc_topic/fetch_official.py --data $D [--fetch --refresh-first 1]  # 官方 gameNo=94 / 90 → jsonl
uv run python -I experiments/jqc_topic/calibrate.py --data $D      # 联合口径校准 → calibration.json（约 2 分钟）
uv run python -I experiments/jqc_topic/analyze.py --data $D        # 奖金、大众模型、回放、三玩法、Jun 的票 → analysis.json
uv run python -I experiments/jqc_topic/timing.py --data $D         # 停售 vs 开球 → timing.json
uv run python -I experiments/jqc_topic/marginals.py --data $D      # 每队最可能格 → marginals.json
uv run python -I experiments/jqc_topic/pick.py --data $D --issue 26263 --notes 192 --json $D/analytics/jqc-topic-2026-12-15/example-26263.json
uv run python -I experiments/jqc_topic/report_tables.py --data $D  # 报告附录表
```

在售期纸面选格：`pick.py --data $D --notes 192 --match "主,平,客,大2.5,小2.5"`×4（可加 `--ttg` 八档赔率×4）。
