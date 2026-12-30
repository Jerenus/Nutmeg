---
name: verify
description: Nutmeg 项目端到端验证配方——改动 nutmeg/ 代码后，除单测外还要在生产数据的沙盒副本上驱动现役链路（研究刷新/判决页、当日报告、审票、内核结算、实验闭环、回放复现）观察行为
---

# Nutmeg 项目验证（/verify 的项目配方）

现役链路以 `docs/ARCHITECTURE.md` 为准（2026-10-01 起机器不出票：研究 → Read → 面板 → 人出票
→ `betslip preview` 审票 → 登记 → 结算 → 账房 / 实验）。全部命令在 repo 根目录执行。

## 1. 通用（任何 nutmeg/ 代码改动）

```bash
uv run ruff check .            # 必须 All checks passed
uv run pytest -q               # 期望 0 failed；全量约 3.5 分钟
```

三步合一可用 `make verify`（`scripts/verify.sh`：ruff + compileall + pytest）。
快验决策层用 pre-commit 同款子集：`uv run pytest tests/decision/ -q`。

测试不读生产数据目录（2026-11-19 起，原先读它的 4 个用例改用 `tests/fixtures/` 里的夹具）：在
git worktree 里直接跑全量即可，不用挂沙盒。要在工作区里跑本地命令时才建第 2 节的沙盒，绝不链到
生产目录。

## 2. 沙盒：生产数据的隔离副本

> ⚠️ **`--data-dir` / `--output-dir` 只重定向文件产物，不隔离本体库。** 内核路径来自
> `NUTMEG_DATA_DIR`；漏了它就会写生产 `.nutmeg-data/ontology/ontology.db`（并自动跑待执行
> 迁移）。2026-09-10 实测：漏了它的一次 settle 回放把 2 条 `record_outcome` 写进了生产库。
> **两个都要给。**

```bash
SB=$(mktemp -d)/.nutmeg-data
rsync -a --exclude archive --exclude 'ontology/ontology.db*' \
  --exclude 'ontology/analytics.duckdb*' .nutmeg-data/ "$SB/"
mkdir -p "$SB/ontology"
sqlite3 .nutmeg-data/ontology/ontology.db ".backup '$SB/ontology/ontology.db'"   # 一致快照
export NUTMEG_DATA_DIR="$SB"          # 少了这行就是在写生产库
uv run nutmeg ontology status         # 必须报沙盒库；报错或指向生产就停下
```

沙盒约 450MB，后面所有命令都带 `--data-dir "$SB"`（或 `--output-dir "$SB/jczq"`）。
`D` 取最近一个有板面的日子（`ls "$SB/jczq/daily/$D/jczq-legs-base.json"` 存在）。

## 3. 判断层：研究刷新 → Read → 判决页

```bash
uv run nutmeg research refresh --day $D --data-dir "$SB"
uv run nutmeg research verdict --day $D --data-dir "$SB"     # → $SB/jczq/daily/$D/verdict.html
```

**看点**：refresh 回执「竞彩 Read N 条」与投影比对行；verdict.html 渲染、置顶「需要你裁决」。

## 4. 面板：当日报告

```bash
uv run nutmeg day run --job brief --date $D --data-dir "$SB"   # 不加 --with-logic（那会调 claude -p）
```

**看点**：`brief N 场 · 待人 K · 缺席输入 0 (exit=0)`；`$SB/daily/$D/brief.md` 与 `session.md`。

## 5. 审票：betslip preview

```bash
# 从登记簿取一张历史票的腿当样本
python3 -c "import json;r=[json.loads(l) for l in open('$SB/betslips.jsonl')][-1];json.dump(r['legs'],open('/tmp/legs.json','w'),ensure_ascii=False)"
uv run nutmeg betslip preview --channel jczq --placed-at $D --legs-file /tmp/legs.json \
  --combo 1 --data-dir "$SB"
```

**看点**：V1 期望回报、V2 共享裸单否决、刹车行（本月净 vs −15,000；2026-12-31 及以前下单的 vs −8,000）。preview 只读，不登记。

## 6. 结算：内核 reconcile → calibrate → report

```bash
uv run nutmeg decision-settle --run-date $D --output-dir "$SB/jczq"     # 默认 dry-run，不推送
```

**看点**：`结算 N 场结果`、calibrate succeeded、`decision-report-v2-$D.md` 落盘。

## 7. 实验层与回放

```bash
uv run nutmeg rsi status --data-dir "$SB"          # n 与判决同源（grade 的 n_cum）
uv run nutmeg rsi loop --dry-run --data-dir "$SB"  # 只打印每步命令
uv run nutmeg gym verify --data-dir "$SB"          # 必须复现记分牌：差 +0
# 预筛批量提名（S5.3，改 nominate / prescreen 时）：dry-run 只算开发段、一个字不写
uv run nutmeg rsi prescreen ledger > /tmp/ledger-before.txt
uv run nutmeg rsi nominate run --dry-run --data-dir "$SB"
test ! -e "$SB/rsi/nominate" && uv run nutmeg rsi prescreen ledger | diff - /tmp/ledger-before.txt
```

## 8. S5 分析包起草员（改 `nutmeg/agent/workers/` 时）

```bash
I=<一个还有 legs-base 与研究的期号>
uv run nutmeg packet draft --issue $I --dry-run --manual --data-dir "$SB"   # 零调用、零写盘
SB="$SB" I="$I" uv run python - <<'PY'
import os
from datetime import datetime, timedelta
from pathlib import Path
from nutmeg.agent.workers import packet_drafter as pd
from nutmeg.decision.bj_time import BJ
from tests.agent.test_packet_drafter import Caller, _capture, _snapshot
sb = Path(os.environ["SB"]); issue = os.environ["I"]; before = _snapshot(sb)
deadline = pd.gather(sb, issue, now=datetime.now(BJ)).deadline
now = deadline - timedelta(hours=9)          # 停售前 9 小时（与日历兜底定时器同一时刻）
print(pd.run(sb, issue, now=now, mode="shadow", call=Caller(), capture=_capture))
assert _snapshot(sb) == before, "drafts/ 与 agent/ 之外有变化"
PY
```

**看点**：预演给出 `calls_max=19`、`usd_cap`；假调用跑完 `status=ready`，`zucai/<期>-packet.*` 一字不动、
只多 `zucai/drafts/<期>/<run>/`。开关 off 时 `packet draft`（含 `--manual`）退 2。
**红线**：真模型调用只在 Jun 当次同意后、只在沙盒跑一次 `--manual --confirm-usd`（开关临时开 shadow）。

## 9. 改了账务、结算、审票、判决、计数：改前改后逐字比对

这五条链路的重构只许改形状、不许改数。用 `scripts/chain_snapshot.py`：同一份沙盒母本，基线提交
与改动后的代码各跑一遍，两个输出目录 `diff -r`（做法在脚本文首；**只在 git 工作区里跑**）。

```bash
OUT=$(mktemp -d)
.venv/bin/python scripts/chain_snapshot.py --sandbox "$SB" --out "$OUT" new          # 改动后的工作区
# 基线：git worktree add --detach <目录> <基线提交> → uv sync --extra dev → 同一条命令，名字写 base
diff -r "$OUT/base" "$OUT/new"
```

**看点**：差异只该是时间戳（`encoded_at` / `updated_at` / `captured_at`、初稿 json 的哈希、样本表
覆盖报告的构建时刻）与你有意改的行为。`rsi-samples.cmp` 里「冻结行被改写」「成员被移除」必须是空表、
`old_events_prefix_intact` 为真；`issue-tallies.cmp` 两行哈希相同；`decision-samples.diff.json` 只该有
最近一两天的行（数据在动）。先看各输出的 `exit=` 行再看差异：命令全在报错时「没有差异」不算证据
（`docs/sop/INCIDENTS.md`「改前改后比对」）。

## 红线

- 验证一律在沙盒里做；任何 `--dispatch-telegram --no-dry-run` 推送都是对外动作，必须用户明确
  要求才加。
- 路由与看门狗对非生产数据根不推送（`nutmeg/agent/outbound.py`，2026-11-19）；其他推送入口
  （备料、首发巡检、`ask work`、`inbox digest`）经 `notify()` 时同样只对生产数据根发（`notify._real_send_allowed`，2026-11-19）；在沙盒里仍不要加会推送的参数。
- 不在沙盒里跑 `research run`（每场一次 opus `claude -p`）与 `day run --with-logic`，除非改的
  就是它们。
- `.nutmeg-data` 是生产数据：验证时只读，不手改（修数据要留 note 字段）。
- `rsi grade` / 非 dry-run 的 `rsi loop` 会写仓库里的 `experiments/rsi-samples.json`（前瞻样本账
  不随 `--data-dir` 隔离，首次入选即冻结）：沙盒里跑过就 `git diff --stat -- experiments/` 核对，
  只还原这次跑出来的行（`git checkout -- experiments/rsi-samples.json`，先确认改动全是这次的）。
- 提交时 pre-commit 会把全部未暂存改动（含别人的）暂存进 `~/.cache/pre-commit/patch*`；提交被打断
  就不会还回来：`git apply --check <最新补丁> && git apply <最新补丁>`。提交命令不接管道，写
  `git commit -q -m …; echo "EXIT=$?"` 再 `git log --oneline -1` 复验。
