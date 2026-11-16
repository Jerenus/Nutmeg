# 类 Super-agent S3：看门狗 + 周决定清单 + 钱包对账 + 线程页 实施计划

> **执行者须知**：依赖 S1（事件账、状态卡）与 S2（规则、作业表）。按任务顺序做；每个任务测试先行；`make verify` 后显式路径提交。**装载 `com.nutmeg.agent.watchdog` 同属阶段门 A，要 Jun 当次明确同意**；代码与 plist 先合入。

**目标**：时限失守、路由断线、作业反复失败、钱包对不上，机器先发现；待签提案从逐条打扰改成每周一张决定清单；手机上一页看全所有线程。

**架构**：`nutmeg/agent/watchdog.py` 只观察：算发现（Finding），每条记一条 `watchdog.alert` 事件（去重键＝发现键），需要你动作的推 Telegram（通知账按发现键去重、失败下次重试）。看门狗不起作业：能重试的（研究、核验没齐）由路由规则 `retry_after_watchdog` 接 `watchdog.alert` 起白名单作业。钱包：`nutmeg/agent/wallet.py` 记你报的 500 app 余额快照（顺手记下此刻账上与待结的实购票），两次快照之间按「上次余额 − 新登记实购注金 + 结掉的派奖」对账；逐票注金与派奖口径收在 `account.slip_book`（与 `pending_ledger` 同源）。周决定清单＝`proposals.digest`，看门狗周一 09:00 后推一次。线程页＝decision-web `/agent`。

**技术栈**：Python 3.12、typer、FastAPI + Jinja、原生 JS（textContent，不用 innerHTML）、pytest。零模型调用。

**验收**：
1. `make verify` 全绿。
2. 生产只读：`uv run nutmeg agent watchdog --dry-run` 列出此刻的发现；`uv run nutmeg wallet status`；`uv run nutmeg inbox digest`；decision-web `/agent` 渲染。
3. 门 A 装载后两周：无「停售前 10 分钟才发现」类事件；看门狗误报 ≤1 次 / 周。

## 文件结构

| 文件 | 动作 | 职责 |
|---|---|---|
| `nutmeg/decision/account.py` | 改 | `slip_book`、`lane_ledger`、`LANES` |
| `nutmeg/agent/wallet.py` | 新建 | 余额快照、对账、泳道一行 |
| `nutmeg/interfaces/cli/wallet.py` | 新建 | `nutmeg wallet snapshot|status` |
| `nutmeg/decision/proposals.py` | 改 | `digest` |
| `nutmeg/interfaces/cli/inbox.py` | 改 | `nutmeg inbox digest [--send]` |
| `nutmeg/agent/events.py` | 改 | TOPICS 加 `wallet.snapshot`、`watchdog.alert` |
| `nutmeg/agent/cards.py` | 改 | 钱包卡接快照、对账、泳道 |
| `nutmeg/agent/watchdog.py` | 新建 | 发现、记账、推送 |
| `nutmeg/agent/rules.py` | 改 | `retry_after_watchdog` |
| `nutmeg/interfaces/cli/agent.py` | 改 | `nutmeg agent watchdog` |
| `nutmeg/interfaces/decision_web_agent.py`、`web/templates/decision/agent.html`、`web/static/decision/agent.js`、`agent.css` | 新建 | 线程页 |
| `nutmeg/interfaces/decision_web.py`、`web/templates/decision/_nav.html` | 改 | 注册路由、静态资源版本、导航 |
| `ops/launchd/com.nutmeg.agent.watchdog.plist`、`nutmeg/decision/day_runs.py` | 新建 / 改 | 每 30 分钟；运维页证据 |
| `docs/ARCHITECTURE.md`、`docs/ops/2026-09-20-scheduled-dataflows.md` | 改 | §2.1、§2.4、数据流 |

---

### Task 1：逐票账与泳道表 `account.slip_book` / `lane_ledger`

**Files:** Modify `nutmeg/decision/account.py`；Test `tests/decision/test_account_slip_book.py`

- [ ] **Step 1：测试**

```python
"""逐票注金与派奖（钱包对账与泳道表的唯一来源，与 pending_ledger 同口径）。"""
import json

from nutmeg.decision.account import lane_ledger, slip_book
from nutmeg.decision.betslip import BetSlip, SlipLeg, register_slip


def _slip(data_dir, sid, channel, placed_at, issue=""):
    legs = [SlipLeg(key=str(i), market="had", selections=("home",),
                    fair={"home": 0.6, "draw": 0.25, "away": 0.15}) for i in range(1, 10)]
    faces = {str(i): "3" for i in range(1, 10)} if channel != "jczq" else {}
    register_slip(data_dir, BetSlip(slip_id=sid, channel=channel, placed_at=placed_at,
                                    legs=legs if channel != "jczq" else legs[:2],
                                    combo_sizes=(2,) if channel == "jczq" else (),
                                    faces=faces, issue=issue))


def test_book_marks_pending_until_the_scoreboard_pays(tmp_path):
    _slip(tmp_path, "R1", "renjiu", "2026-11-17", issue="26166")
    _slip(tmp_path, "J1", "jczq", "2026-11-17T10:00")
    (tmp_path / "scoreboard.json").write_text(json.dumps({"tickets": {
        "26166": {"net": -2, "stake": 2, "slips": [{"id": "R1", "stake": 2, "payout": 0}]}}}),
        encoding="utf-8")
    book = {r["slip_id"]: r for r in slip_book(tmp_path)}
    assert book["R1"]["payout"] == 0 and book["J1"]["payout"] is None
    lanes = lane_ledger(tmp_path, "2026-11")
    assert lanes["足彩"]["n"] == 1 and lanes["足彩"]["pending"] == 0
    assert lanes["竞彩"]["pending"] == 1
```

- [ ] **Step 2：确认失败** → ImportError
- [ ] **Step 3：实现**（加在 `pending_ledger` 之后）

```python
LANES = {"jczq": "竞彩", "renjiu": "足彩", "shengfucai": "足彩"}
"""泳道（钱包与月度分配表）。arena 全程虚拟，永远不在这里。"""


def slip_book(data_dir: Path) -> list[dict]:
    """实购票逐张：{slip_id, channel, issue, placed_at, stake, payout}；payout=None＝待结。
    注金与待结口径同 `pending_ledger`（`_slip_stake` / `_is_pending`）；钱包对账与泳道表只读这里。"""
    from nutmeg.decision.betslip import load_slips

    settled = _settled_rows(Path(data_dir))
    out = []
    for slip in load_slips(data_dir):
        if not slip.purchased:
            continue
        row = settled.get(slip.slip_id)
        out.append({"slip_id": slip.slip_id, "channel": slip.channel,
                    "issue": getattr(slip, "issue", "") or "", "placed_at": str(slip.placed_at),
                    "stake": _slip_stake(slip, row),
                    "payout": None if _is_pending(row) else float(row["payout"])})
    return out


def lane_ledger(data_dir: Path, month: str) -> dict:
    """本月实购按泳道：{泳道: {n, stake, payout, pending}}；payout 只算已结。"""
    out: dict[str, dict] = {}
    for row in slip_book(data_dir):
        if row["placed_at"][:7] != month:
            continue
        bucket = out.setdefault(LANES.get(row["channel"], row["channel"]),
                                {"n": 0, "stake": 0.0, "payout": 0.0, "pending": 0})
        bucket["n"] += 1
        bucket["stake"] = round(bucket["stake"] + row["stake"], 2)
        if row["payout"] is None:
            bucket["pending"] += 1
        else:
            bucket["payout"] = round(bucket["payout"] + row["payout"], 2)
    return out
```

- [ ] **Step 4：通过**：`uv run pytest tests/decision/test_account_slip_book.py tests/decision -q -k "account"`
- [ ] **Step 5：提交**（与 Task 2 一起，见 Task 2 Step 6）

---

### Task 2：钱包 `nutmeg/agent/wallet.py` + `nutmeg wallet`

**Files:** Create `nutmeg/agent/wallet.py`、`nutmeg/interfaces/cli/wallet.py`、`tests/agent/test_wallet.py`；Modify `nutmeg/agent/events.py`（TOPICS 加 `"wallet.snapshot": "你报的 500 app 余额快照"`）、`nutmeg/interfaces/cli/__init__.py`、`nutmeg/agent/cards.py`

- [ ] **Step 1：测试** `tests/agent/test_wallet.py`

```python
import json

from typer.testing import CliRunner

from nutmeg.agent import events, wallet
from nutmeg.interfaces.cli import app
from tests.decision.test_account_slip_book import _slip


def _pay(root, sid, payout, stake=2):
    path = root / "scoreboard.json"
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"tickets": {}}
    doc["tickets"][sid] = {"net": payout - stake, "stake": stake,
                           "slips": [{"id": sid, "stake": stake, "payout": payout}]}
    path.write_text(json.dumps(doc), encoding="utf-8")


def test_two_snapshots_reconcile_new_stakes_and_settled_payouts(tmp_path):
    _slip(tmp_path, "R1", "renjiu", "2026-11-16", issue="26165")      # 第一次快照时待结
    wallet.snapshot(tmp_path, 1000, at="2026-11-16T20:00:00+08:00")
    _slip(tmp_path, "R2", "renjiu", "2026-11-17", issue="26166")      # 之后新买 ¥2
    _pay(tmp_path, "R1", 50)                                          # R1 派奖 ¥50
    wallet.snapshot(tmp_path, 1048, at="2026-11-17T20:00:00+08:00")
    check = wallet.status(tmp_path)["check"]
    assert (check["stakes"], check["payouts"], check["expected"]) == (2.0, 50.0, 1048.0)
    assert check["ok"] and check["new"] == ["R2"] and check["settled"] == ["R1"]
    assert [e.topic for e in events.after(tmp_path, 0)].count("wallet.snapshot") == 2


def test_mismatch_is_reported_not_corrected(tmp_path):
    wallet.snapshot(tmp_path, 1000, at="2026-11-16T20:00:00+08:00")
    wallet.snapshot(tmp_path, 990, at="2026-11-17T20:00:00+08:00")
    check = wallet.status(tmp_path)["check"]
    assert check["diff"] == -10.0 and not check["ok"]


def test_cli_snapshot_and_status(tmp_path):
    r = CliRunner().invoke(app, ["wallet", "status", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "还没报过余额" in r.output
    r = CliRunner().invoke(app, ["wallet", "snapshot", "--balance", "1000",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "¥1,000.00" in r.output
    r = CliRunner().invoke(app, ["wallet", "status", "--data-dir", str(tmp_path)])
    assert "此刻应有 ¥1,000.00" in r.output and "arena ¥0" in r.output
```

- [ ] **Step 2：确认失败** → ImportError
- [ ] **Step 3：实现** `nutmeg/agent/wallet.py`

```python
"""钱包对账（类 Super-agent S3，2026-11-17）。

你报 500 app 余额（`nutmeg wallet snapshot --balance <元>`），机器记一行快照，顺手记下此刻账上
有哪些实购票（known）、哪些还待结（pending）。两次快照之间：

    应有余额 ＝ 上次余额 − 期间新登记实购票的注金 + 期间结掉的票的派奖
    （结掉＝上次待结或期间新登记、这次不再待结）

差额绝对值 >1 元 → 钱包卡挂一条、看门狗推一次。补登（先买、跨过快照才登记）与派奖在途（官方已派、
记分牌还没记）都会造成差额，所以只提示、列出参与计算的票，不改任何账。
存储 `<data_dir>/wallet/snapshots.jsonl`，只追加。arena 全程虚拟，不进钱包。
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from nutmeg.decision.bj_time import BJ

LEDGER = Path("wallet") / "snapshots.jsonl"
TOLERANCE_YUAN = 1.0


def _path(data_dir) -> Path:
    return Path(data_dir) / LEDGER


def snapshots(data_dir) -> list[dict]:
    path = _path(data_dir)
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def snapshot(data_dir, balance: float, *, at: str | None = None, note: str = "") -> dict:
    from nutmeg.agent.events import emit
    from nutmeg.decision.account import slip_book

    book = slip_book(data_dir)
    stamp = at or datetime.now(BJ).isoformat(timespec="seconds")
    row = {"at": stamp, "balance": round(float(balance), 2),
           "known": sorted(r["slip_id"] for r in book),
           "pending": sorted(r["slip_id"] for r in book if r["payout"] is None), "note": note}
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    emit(data_dir, "wallet.snapshot", f"wallet:{stamp[:7]}",
         {"balance": row["balance"], "note": note}, source="wallet")
    return row


def movement(prev: dict, book: list[dict], *, known=None, pending=None) -> dict:
    """从快照 `prev` 到 (known, pending) 那一刻的应有变动；缺省＝账上此刻。"""
    by_id = {r["slip_id"]: r for r in book}
    known_now = set(by_id) if known is None else set(known)
    pending_now = ({i for i, r in by_id.items() if r["payout"] is None} if pending is None
                   else set(pending))
    new = sorted(known_now - set(prev.get("known") or []))
    settled = sorted((set(prev.get("pending") or []) | set(new)) - pending_now)
    stakes = round(sum(by_id[i]["stake"] for i in new if i in by_id), 2)
    payouts = round(sum(by_id[i]["payout"] or 0.0 for i in settled if i in by_id), 2)
    return {"new": new, "settled": settled, "stakes": stakes, "payouts": payouts,
            "expected": round(float(prev["balance"]) - stakes + payouts, 2)}


def status(data_dir) -> dict:
    """{latest, check, now}：最近一次快照；最近两次快照的对账（不足两次 → None）；
    从最近一次快照到此刻的应有余额（没快照 → None）。"""
    from nutmeg.decision.account import slip_book

    rows = snapshots(data_dir)
    if not rows:
        return {"latest": None, "check": None, "now": None}
    book = slip_book(data_dir)
    latest = rows[-1]
    check = None
    if len(rows) >= 2:
        prev = rows[-2]
        moved = movement(prev, book, known=latest.get("known"), pending=latest.get("pending"))
        diff = round(float(latest["balance"]) - moved["expected"], 2)
        check = {**moved, "from": prev["at"], "to": latest["at"], "balance": latest["balance"],
                 "diff": diff, "ok": abs(diff) <= TOLERANCE_YUAN}
    return {"latest": latest, "check": check, "now": movement(latest, book)}


def lane_line(lanes: dict) -> str:
    parts = [f"{name} {b['n']} 张 ¥{b['stake']:,.0f}（派 ¥{b['payout']:,.0f}，待结 {b['pending']}）"
             for name, b in sorted(lanes.items())]
    return " · ".join(parts + ["arena ¥0（全程虚拟）"])
```

`nutmeg/interfaces/cli/wallet.py`：

```python
"""`nutmeg wallet snapshot|status`：500 app 余额快照与对账（只记录、只提示，不动任何账）。"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import typer

import nutmeg.interfaces.cli as _cli

wallet_app = typer.Typer(help="钱包：余额快照与对账（只记录、只提示）")
_cli.app.add_typer(wallet_app, name="wallet")
_DATA_DIR = typer.Option(Path(".nutmeg-data"), "--data-dir")


@wallet_app.command("snapshot")
def snapshot_cmd(balance: float = typer.Option(..., "--balance", help="500 app 此刻余额（元）"),
                 note: str = typer.Option("", "--note"),
                 at: str | None = typer.Option(None, "--at", help="缺省＝此刻（北京时间）"),
                 data_dir: Path = _DATA_DIR) -> None:
    """记一次余额快照（同时记下此刻账上的实购票与待结票）。"""
    from nutmeg.agent.wallet import snapshot

    row = snapshot(data_dir, balance, at=at, note=note)
    typer.echo(f"已记 {row['at'][:16]} 余额 ¥{row['balance']:,.2f}"
               f"（账上实购 {len(row['known'])} 张，待结 {len(row['pending'])} 张）")


@wallet_app.command("status")
def status_cmd(data_dir: Path = _DATA_DIR) -> None:
    """最近快照、两次快照的对账、此刻应有余额、本月泳道表。"""
    from nutmeg.agent.wallet import lane_line, status
    from nutmeg.decision.account import lane_ledger
    from nutmeg.decision.bj_time import BJ

    state = status(data_dir)
    if state["latest"] is None:
        typer.echo("还没报过余额：nutmeg wallet snapshot --balance <元>")
    else:
        latest, now = state["latest"], state["now"]
        typer.echo(f"最近快照 {latest['at'][:16]} 余额 ¥{latest['balance']:,.2f}")
        check = state["check"]
        if check:
            mark = "✓" if check["ok"] else "⚠️对不上"
            typer.echo(f"对账 {check['from'][5:16]} → {check['to'][5:16]}：应有 "
                       f"¥{check['expected']:,.2f}（新买 ¥{check['stakes']:,.2f}、派奖 "
                       f"¥{check['payouts']:,.2f}）实报 ¥{check['balance']:,.2f} 差 "
                       f"{check['diff']:+,.2f} {mark}")
            if not check["ok"]:
                typer.echo(f"  新登记：{' '.join(check['new']) or '无'}；结掉：{' '.join(check['settled']) or '无'}"
                           "（补登或派奖在途也会造成差额）")
        typer.echo(f"此刻应有 ¥{now['expected']:,.2f}（之后新买 ¥{now['stakes']:,.2f}、"
                   f"派奖 ¥{now['payouts']:,.2f}）")
    month = datetime.now(BJ).strftime("%Y-%m")
    typer.echo(f"本月泳道：{lane_line(lane_ledger(data_dir, month))}")
```

`nutmeg/interfaces/cli/__init__.py`：在 `zucai` 那行之前加 `from nutmeg.interfaces.cli import wallet as wallet  # noqa: E402`。

- [ ] **Step 4：钱包卡**。`nutmeg/agent/cards.py::wallet_card` 换成：

```python
def wallet_card(data_dir, *, now: datetime) -> Card:
    from nutmeg.agent.wallet import lane_line
    from nutmeg.agent.wallet import status as wallet_status
    from nutmeg.decision.account import lane_ledger
    from nutmeg.decision.bankroll import status_line
    from nutmeg.decision.precheck import month_brake

    state = month_brake(Path(data_dir), now.date().isoformat())
    month = now.strftime("%Y-%m")
    w = wallet_status(data_dir)
    latest, check = w["latest"], w["check"]
    steps = [
        ("止损余量", not state["tripped"], status_line(state)),
        ("余额快照", latest is not None,
         f"{latest['at'][5:16]} ¥{latest['balance']:,.2f}；此刻应有 ¥{w['now']['expected']:,.2f}"
         if latest else "未报（nutmeg wallet snapshot --balance <元>）"),
        ("对账", check is None or check["ok"],
         "不足两次快照" if check is None else f"差 {check['diff']:+,.2f}"),
        ("泳道", True, lane_line(lane_ledger(Path(data_dir), month))),
    ]
    waiting = ["已触发月度止损：空仓到月底"] if state["tripped"] else []
    if check and not check["ok"]:
        waiting.append(f"钱包对不上 {check['diff']:+,.2f} 元：核对 500 app 流水（nutmeg wallet status）")
    return Card(f"wallet:{month}", f"钱包 {month}", _stage(steps), steps, waiting)
```

`tests/agent/test_cards.py` 的钱包参数化用例照旧通过（空目录：快照「未报」、对账「不足两次」）。

- [ ] **Step 5：通过**：`uv run pytest tests/agent tests/decision/test_account_slip_book.py -q`
- [ ] **Step 6：提交**：`git add nutmeg/decision/account.py nutmeg/agent/wallet.py nutmeg/agent/events.py nutmeg/agent/cards.py nutmeg/interfaces/cli/wallet.py nutmeg/interfaces/cli/__init__.py tests/decision/test_account_slip_book.py tests/agent/test_wallet.py && git commit -m "feat(agent): 钱包快照与对账、泳道表——只记录只提示"`

---

### Task 3：周决定清单 `proposals.digest` + `nutmeg inbox digest`

**Files:** Modify `nutmeg/decision/proposals.py`、`nutmeg/interfaces/cli/inbox.py`；Test `tests/decision/test_proposals_digest.py`

- [ ] **Step 1：测试**

```python
from typer.testing import CliRunner

from nutmeg.decision.proposals import digest, inbox, propose
from nutmeg.interfaces.cli import app


def test_digest_lists_oldest_first_with_defaults(tmp_path):
    propose(tmp_path, title="旧提案", at="2026-10-01T10:00:00+08:00")
    propose(tmp_path, title="新提案", at="2026-11-16T10:00:00+08:00", default="stale",
            deadline="2026-11-30T00:00:00+08:00")
    text = digest(inbox(tmp_path, today="2026-11-17"), today="2026-11-17")
    lines = text.splitlines()
    assert lines[0] == "本周待签 2 条（最老 47 天）："
    assert "旧提案" in lines[1] and "新提案" in lines[2] and "11-30 不答按「不做」" in lines[2]
    assert digest([], today="2026-11-17") is None


def test_cli_digest_prints_without_sending(tmp_path):
    propose(tmp_path, title="一条", at="2026-11-16T10:00:00+08:00")
    r = CliRunner().invoke(app, ["inbox", "digest", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "本周待签 1 条" in r.output
```

- [ ] **Step 2：确认失败** → ImportError
- [ ] **Step 3：实现**。`proposals.py` 在 `summary` 之后加：

```python
DIGEST_MAX = 10


def digest(rows: list[dict], *, today: str) -> str | None:
    """周决定清单（类 Super-agent S3，2026-11-17）：待签一条一行、最老的在前；没有待签 → None。
    看门狗周一 09:00 后推一次（同一周只推一次），`nutmeg inbox digest` 随时看。"""
    pending = sorted((r for r in rows if r.get("status") == "pending"),
                     key=lambda r: -int(r.get("age_days") or 0))
    if not pending:
        return None
    lines = [f"本周待签 {len(pending)} 条（最老 {int(pending[0].get('age_days') or 0)} 天）："]
    for r in pending[:DIGEST_MAX]:
        due = ""
        if r.get("default") in DEFAULTS and r.get("deadline"):
            due = f"（{str(r['deadline'])[5:10]} 不答按「{DEFAULTS[r['default']]}」）"
        lines.append(f"· {r['id']} {str(r.get('title') or '')[:40]}{due}")
    if len(pending) > DIGEST_MAX:
        lines.append(f"……其余 {len(pending) - DIGEST_MAX} 条见 /inbox")
    lines.append("答复：/inbox 页，或 nutmeg inbox answer <id> --verdict sign|reject|modify")
    return "\n".join(lines)
```

`inbox.py` 加命令：

```python
@inbox_app.command("digest")
def inbox_digest(
    send: bool = _cli.typer.Option(False, "--send", help="推 Telegram（同一周只推一次）"),
    data_dir: Path = _DATA_DIR,
) -> None:
    """周决定清单：待签一条一行、最老的在前。"""
    from datetime import datetime

    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.proposals import digest, inbox

    now = datetime.now(BJ)
    text = digest(inbox(data_dir, today=now.date().isoformat()), today=now.date().isoformat())
    if text is None:
        _cli.typer.echo("没有待签")
        return
    _cli.typer.echo(text)
    if send:
        from nutmeg.notifications.notify import notify

        year, week, _ = now.isocalendar()
        key = f"{year}-W{week:02d}"
        result = notify("inbox.digest", key, key, text,
                        ledger=Path(data_dir) / "notifications" / "ledger.jsonl")
        _cli.typer.echo(f"推送：{result.status}")
```

- [ ] **Step 4：通过**：`uv run pytest tests/decision/test_proposals_digest.py tests/decision/test_proposals.py -q`
- [ ] **Step 5：提交**：`git add nutmeg/decision/proposals.py nutmeg/interfaces/cli/inbox.py tests/decision/test_proposals_digest.py && git commit -m "feat(inbox): 周决定清单 digest——待签一条一行，最老的在前"`

---

### Task 4：看门狗 `nutmeg/agent/watchdog.py` + `nutmeg agent watchdog`

**Files:** Create `nutmeg/agent/watchdog.py`、`tests/agent/test_watchdog.py`；Modify `nutmeg/agent/events.py`（TOPICS 加 `"watchdog.alert": "看门狗发现（payload.kind / key / push / retry）"`）、`nutmeg/interfaces/cli/agent.py`

- [ ] **Step 1：测试**

```python
import json
from datetime import datetime

from nutmeg.agent import events, jobs, watchdog
from nutmeg.decision.bj_time import BJ
from tests.agent.test_cards import _issue
from tests.agent.test_jobs import FakeProc


def _kinds(found):
    return sorted((f.kind, f.key) for f in found)


def test_issue_sla_tiers(tmp_path):
    z = _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    (z / "26999-research-m14.json").unlink()                      # 研究 13/14
    at = datetime(2026, 11, 17, 15, 0, tzinfo=BJ)                 # 离停售 7 小时
    found = watchdog.issue_findings(tmp_path, now=at)
    research = [f for f in found if f.kind == "research_late"]
    assert [(f.key, f.push, f.retry) for f in research] == [("research_late:26999:10h", False, True)]
    later = datetime(2026, 11, 17, 17, 0, tzinfo=BJ)              # 离停售 5 小时
    research = [f for f in watchdog.issue_findings(tmp_path, now=later) if f.kind == "research_late"]
    assert [(f.key, f.push, f.retry) for f in research] == [
        ("research_late:26999:10h", False, True), ("research_late:26999:6h", True, False)]
    assert any(f.kind == "packet_late" for f in watchdog.issue_findings(tmp_path, now=later))


def test_router_heartbeat_only_when_loaded(tmp_path):
    now = datetime(2026, 11, 17, 15, 0, tzinfo=BJ)
    loaded = "123\t0\tcom.nutmeg.agent\n"
    assert watchdog.router_findings(tmp_path, now=now, launchctl_text="") == []
    (f,) = watchdog.router_findings(tmp_path, now=now, launchctl_text=loaded)
    assert f.kind == "router_down" and f.push
    beat = tmp_path / "agent" / "heartbeat.json"
    beat.parent.mkdir(parents=True, exist_ok=True)
    beat.write_text(json.dumps({"at": "2026-11-17T14:55:00+08:00"}), encoding="utf-8")
    assert watchdog.router_findings(tmp_path, now=now, launchctl_text=loaded) == []


def test_repeated_failures_and_stuck_jobs(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    rows = [{"ts": f"2026-11-17T1{i}:00:00+08:00", "label": "zucai.prep", "step": 1, "n": 1,
             "exit": 1, "cmd": "x", "tail": "boom"} for i in range(2)]
    (logs / "runs.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    jobs.start(tmp_path, rule="r", thread="ops", key="k", commands=[["research", "run"]],
               now="2026-11-17T10:00:00+08:00", spawner=lambda a, d: FakeProc())
    now = datetime(2026, 11, 17, 15, 0, tzinfo=BJ)
    assert _kinds(watchdog.job_findings(tmp_path, now=now)) == [
        ("job_failing", "job_failing:zucai.prep:2026-11-17"), ("job_stuck", "job_stuck:1")]


def test_run_records_once_and_pushes_through_the_notifier(tmp_path):
    _issue(tmp_path, issue="26999", deadline="2026-11-17 22:00")
    now = datetime(2026, 11, 17, 17, 0, tzinfo=BJ)
    pushed = []
    first = watchdog.run(tmp_path, now=now, launchctl_text="",
                         notifier=lambda f, d: pushed.append(f.key) or "sent")
    again = watchdog.run(tmp_path, now=now, launchctl_text="",
                         notifier=lambda f, d: pushed.append(f.key) or "deduplicated")
    assert all(r["new"] for r in first) and not any(r["new"] for r in again)
    assert pushed and pushed[: len(pushed) // 2] == pushed[len(pushed) // 2:]   # 推送交给通知账去重
    alerts = [e for e in events.after(tmp_path, 0) if e.topic == "watchdog.alert"]
    assert len(alerts) == len(first)


def test_weekly_digest_only_on_monday_morning(tmp_path):
    from nutmeg.decision.proposals import propose

    propose(tmp_path, title="一条", at="2026-11-10T10:00:00+08:00")
    monday = datetime(2026, 11, 16, 9, 30, tzinfo=BJ)
    (f,) = watchdog.digest_findings(tmp_path, now=monday)
    assert f.key == "digest:2026-W47" and f.text.startswith("本周待签 1 条")
    assert watchdog.digest_findings(tmp_path, now=monday.replace(hour=8)) == []
    assert watchdog.digest_findings(tmp_path, now=datetime(2026, 11, 17, 9, 30, tzinfo=BJ)) == []
```

- [ ] **Step 2：确认失败** → ImportError
- [ ] **Step 3：实现** `nutmeg/agent/watchdog.py`

```python
"""看门狗（类 Super-agent S3，2026-11-17）：独立于路由的定时检查（launchd 每 30 分钟）。

只观察、记账、推送，不起作业（能重试的由路由规则 `retry_after_watchdog` 接手）：
- 在跑期次的时限：截止前 10 小时研究未齐（记账、可重试）、前 6 小时仍未齐（推）；
  前 6 小时核验未完（记账、可重试）、前 3 小时仍未完（推）；前 6 小时分析包未过 packet-check（推）；
- 路由心跳：com.nutmeg.agent 装载着、心跳超过 10 分钟没写（推）；
- 作业：同一作业当天 ≥2 段失败（推）；路由起的作业跑了 >2 小时（推）；
- 钱包：最近两次快照对不上（推）；
- 周一 09:00 后：本周待签决定清单（推，一周一次）。
每条发现记一条 `watchdog.alert`（去重键＝发现键，同一件事只记一次）。推送每轮都交给通知账：
发出过的按键去重，失败的下一轮重试；条件不再成立就不再推。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.agent import events
from nutmeg.agent.cards import active_issues, zucai_card
from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.files import read_json

SLA = (("研究", "research_late", ((10, False), (6, True))),
       ("核验", "factcheck_late", ((6, False), (3, True))),
       ("分析包", "packet_late", ((6, True),)))
RETRYABLE = frozenset({"research_late", "factcheck_late"})
HEARTBEAT_STALE = timedelta(minutes=10)
JOB_STUCK = timedelta(hours=2)
FAIL_REPEAT = 2
DIGEST_WEEKDAY, DIGEST_HOUR = 0, 9
ROUTER_LABEL = "com.nutmeg.agent"


@dataclass(frozen=True)
class Finding:
    kind: str
    thread: str
    key: str
    text: str
    push: bool
    retry: bool = False


def issue_findings(data_dir, *, now: datetime) -> list[Finding]:
    out = []
    for issue in active_issues(data_dir, now=now):
        card = zucai_card(data_dir, issue, now=now)
        deadline = parse_bj(card.deadline) if card and card.deadline else None
        if card is None or deadline is None or deadline <= now:
            continue
        left = (deadline - now).total_seconds() / 3600
        state = {name: (ok, note) for name, ok, note in card.steps}
        for step, kind, tiers in SLA:
            ok, note = state.get(step, (True, ""))
            if ok:
                continue
            for i, (hours, push) in enumerate(tiers):
                if left <= hours:
                    out.append(Finding(
                        kind, card.thread, f"{kind}:{issue}:{hours}h",
                        f"{card.title} 离停售 {left:.1f} 小时，{step}还没就位：{note}",
                        push=push, retry=kind in RETRYABLE and i == 0))
    return out


def router_findings(data_dir, *, now: datetime, launchctl_text: str) -> list[Finding]:
    from nutmeg.decision.ops_status import parse_launchctl

    if ROUTER_LABEL not in parse_launchctl(launchctl_text):
        return []
    beat = read_json(Path(data_dir) / "agent" / "heartbeat.json", None) or {}
    at = parse_bj(beat.get("at"))
    if at is not None and now - at <= HEARTBEAT_STALE:
        return []
    since = str(beat.get("at") or "从未")
    return [Finding("router_down", "ops", f"router_down:{since}",
                    f"智能体路由心跳断了（最后一次 {since[5:16] if at else since}）：装载着但超过 "
                    "10 分钟没写心跳，cron 兜底照跑；看 logs/agent.err.log", push=True)]


def job_findings(data_dir, *, now: datetime) -> list[Finding]:
    from nutmeg.agent import jobs
    from nutmeg.decision.ops_run import failed_segments

    day = now.date().isoformat()
    out = [Finding("job_failing", "ops", f"job_failing:{label}:{day}",
                   f"作业 {label} 今天已失败 {len(rows)} 段，最近一段：{rows[-1][:120]}", push=True)
           for label, rows in sorted(failed_segments(Path(data_dir), day=day).items())
           if len(rows) >= FAIL_REPEAT]
    for job in jobs.running(data_dir):
        started = parse_bj(job.started_at)
        if started is not None and now - started > JOB_STUCK:
            hours = (now - started).total_seconds() / 3600
            out.append(Finding("job_stuck", job.thread, f"job_stuck:{job.job_id}",
                               f"路由作业 #{job.job_id} {job.rule} 跑了 {hours:.1f} 小时还没完",
                               push=True))
    return out


def wallet_findings(data_dir, *, now: datetime) -> list[Finding]:
    from nutmeg.agent.wallet import status

    check = status(data_dir)["check"]
    if not check or check["ok"]:
        return []
    return [Finding("wallet_mismatch", f"wallet:{check['to'][:7]}", f"wallet_mismatch:{check['to']}",
                    f"钱包对不上：{check['to'][5:16]} 实报 ¥{check['balance']:,.2f}，应有 "
                    f"¥{check['expected']:,.2f}（差 {check['diff']:+,.2f}）。补登或派奖在途也会这样；"
                    "明细 nutmeg wallet status", push=True)]


def digest_findings(data_dir, *, now: datetime) -> list[Finding]:
    if now.weekday() != DIGEST_WEEKDAY or now.hour < DIGEST_HOUR:
        return []
    from nutmeg.decision.proposals import digest, inbox

    today = now.date().isoformat()
    text = digest(inbox(data_dir, today=today), today=today)
    if not text:
        return []
    year, week, _ = now.isocalendar()
    return [Finding("digest", "inbox", f"digest:{year}-W{week:02d}", text, push=True)]


def check(data_dir, *, now: datetime, launchctl_text: str) -> list[Finding]:
    return (issue_findings(data_dir, now=now)
            + router_findings(data_dir, now=now, launchctl_text=launchctl_text)
            + job_findings(data_dir, now=now) + wallet_findings(data_dir, now=now)
            + digest_findings(data_dir, now=now))


def push(finding: Finding, data_dir) -> str:
    from nutmeg.notifications.notify import notify

    return notify(f"watchdog.{finding.kind}", finding.key, finding.key, finding.text,
                  ledger=Path(data_dir) / "notifications" / "ledger.jsonl").status


def run(data_dir, *, now: datetime, launchctl_text: str, notifier=push,
        dry_run: bool = False) -> list[dict]:
    out = []
    for finding in check(data_dir, now=now, launchctl_text=launchctl_text):
        new = pushed = None
        if not dry_run:
            new = events.append(data_dir, "watchdog.alert", finding.thread,
                                {"kind": finding.kind, "key": finding.key, "text": finding.text,
                                 "push": finding.push, "retry": finding.retry},
                                source="watchdog", dedupe_key=f"watchdog:{finding.key}")
            if finding.push:
                pushed = notifier(finding, data_dir)
        out.append({"kind": finding.kind, "key": finding.key, "new": new is not None,
                    "pushed": pushed, "text": finding.text})
    return out
```

`nutmeg/interfaces/cli/agent.py` 加：

```python
@agent_app.command("watchdog")
def watchdog_cmd(dry_run: bool = typer.Option(False, "--dry-run", help="只列发现，不记账、不推"),
                 data_dir: Path = _DATA_DIR) -> None:
    """看门狗一轮（launchd com.nutmeg.agent.watchdog 每 30 分钟）。"""
    from nutmeg.agent.watchdog import run
    from nutmeg.decision.ops_status import launchctl_list

    rows = run(data_dir, now=_now(), launchctl_text=launchctl_list(), dry_run=dry_run)
    if not rows:
        typer.echo("看门狗：没有发现")
    for r in rows:
        mark = "新" if r["new"] else ("·" if not dry_run else "dry")
        typer.echo(f"[{mark}] {r['kind']} {r['key']}" + (f" 推送={r['pushed']}" if r["pushed"] else "")
                   + f"\n    {r['text'][:160]}")
```

- [ ] **Step 4：通过**：`uv run pytest tests/agent -q`
- [ ] **Step 5：提交**：`git add nutmeg/agent/watchdog.py nutmeg/agent/events.py nutmeg/interfaces/cli/agent.py tests/agent/test_watchdog.py && git commit -m "feat(agent): 看门狗——时限分档、路由心跳、连续失败、作业卡住、钱包、周一决定清单"`

---

### Task 5：路由接看门狗的重试 `rules.retry_after_watchdog`

**Files:** Modify `nutmeg/agent/rules.py`、`tests/agent/test_rules.py`

- [ ] **Step 1：测试**（加到 `tests/agent/test_rules.py`）

```python
def test_watchdog_retries_research_and_factcheck_once_and_only_when_idle():
    e = _event("watchdog.alert", kind="research_late", key="research_late:26999:10h", retry=True)
    (a,) = rules.evaluate(e, _card(), CTX)
    assert a.key == "retry:research_late:26999:10h" and a.commands[0][:2] == ("research", "run")
    busy = rules.Context("/data", NOW, frozenset({"research_when_priced"}))
    assert rules.evaluate(e, _card(), busy) == []
    pushed_only = _event("watchdog.alert", kind="packet_late", key="packet_late:26999:6h",
                         retry=False)
    assert rules.evaluate(pushed_only, _card(), CTX) == []
    fc = _event("watchdog.alert", kind="factcheck_late", key="factcheck_late:26999:6h", retry=True)
    (b,) = rules.evaluate(fc, _card(), CTX)
    assert b.commands[0][:2] == ("research", "fact-check")
```

- [ ] **Step 2：确认失败**
- [ ] **Step 3：实现**（`RULES` 元组末尾加上它）

```python
def retry_after_watchdog(e: Event, card: Card | None, ctx: Context) -> list[Action]:
    """看门狗说研究 / 核验没齐且可重试 → 起一次白名单作业；同类作业在跑就不再起。"""
    if (e.topic != "watchdog.alert" or not e.payload.get("retry") or card is None
            or not e.thread.startswith("zucai:")):
        return []
    kind = e.payload.get("kind")
    if kind == "research_late":
        if ctx.busy & {"research_when_priced", "retry_after_watchdog"}:
            return []
        argv = ("research", "run", "--day", card.deadline[:10], "--data-dir", ctx.data_dir)
    elif kind == "factcheck_late":
        if ctx.busy & {"factcheck_when_due", "retry_after_watchdog"}:
            return []
        argv = ("research", "fact-check", "--issue", _issue(e.thread), "--data-dir", ctx.data_dir)
    else:
        return []
    return [Action("retry_after_watchdog", e.thread, f"retry:{e.payload.get('key')}", (argv,))]
```

- [ ] **Step 4：通过** → **Step 5：提交**：`git add nutmeg/agent/rules.py tests/agent/test_rules.py && git commit -m "feat(agent): 路由接看门狗——研究 / 核验没齐时重试一次"`

---

### Task 6：线程页 `/agent`

**Files:** Create `nutmeg/interfaces/decision_web_agent.py`、`nutmeg/interfaces/web/templates/decision/agent.html`、`nutmeg/interfaces/web/static/decision/agent.js`、`agent.css`、`tests/test_decision_web_agent.py`；Modify `nutmeg/interfaces/decision_web.py`、`nutmeg/interfaces/web/templates/decision/_nav.html`

- [ ] **Step 1：测试**

```python
from datetime import datetime

from fastapi.testclient import TestClient

from nutmeg.agent import events
from nutmeg.decision.bj_time import BJ
from nutmeg.interfaces.decision_web import create_decision_app

NOW = datetime(2026, 11, 17, 15, 0, tzinfo=BJ)


def _client(data):
    (data / "jczq").mkdir(parents=True, exist_ok=True)
    web = create_decision_app(output_dir=data / "jczq", data_dir=data, launchctl=lambda: "")
    web.state.now = lambda: NOW
    return TestClient(web)


def test_agent_page_cards_and_timeline(tmp_path):
    c = _client(tmp_path)
    page = c.get("/agent")
    assert page.status_code == 200 and "agent.js" in page.text
    cards = c.get("/api/agent").json()["cards"]
    assert {"inbox", "ops", "wallet:2026-11", "jczq:2026-11-17"} <= {x["thread"] for x in cards}
    events.append(tmp_path, "zucai.prep", "zucai:26166", {"slot": "morning"}, source="t")
    body = c.get("/api/agent/timeline/zucai:26166").json()
    assert [e["topic"] for e in body["events"]] == ["zucai.prep"]
```

- [ ] **Step 2：确认失败** → 404
- [ ] **Step 3：实现** `nutmeg/interfaces/decision_web_agent.py`

```python
"""线程页（类 Super-agent S3，2026-11-17）：`/agent` 一线程一卡。只读：不桥内核、不起作业。

`/api/agent` → {now, cards}（`nutmeg.agent.cards.brief`，与 `nutmeg agent brief` 同一实现）；
`/api/agent/timeline/{thread}` → 一条线程最近的事件。"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request

from nutmeg.interfaces.decision_web_shell import app_now


def register_agent_routes(app: FastAPI, templates) -> None:
    @app.get("/agent")
    def agent_page(request: Request):
        return templates.TemplateResponse(request, "decision/agent.html", {"title": "线程"})

    @app.get("/api/agent")
    def agent_api() -> dict:
        from nutmeg.agent.cards import brief

        now = app_now(app)
        cards = brief(Path(app.state.data_dir), now=now)
        return {"now": now.isoformat(timespec="minutes"), "cards": [c.to_dict() for c in cards]}

    @app.get("/api/agent/timeline/{thread}")
    def agent_timeline(thread: str, limit: int = 50) -> dict:
        from nutmeg.agent.events import thread_events

        rows = thread_events(Path(app.state.data_dir), thread, limit=max(1, min(limit, 200)))
        return {"thread": thread, "events": [
            {"at": e.occurred_at, "topic": e.topic, "payload": e.payload} for e in rows]}
```

`decision/agent.html`：

```html
{% extends "decision/layout.html" %}
{% block body %}
<link rel="stylesheet" href="/static/decision/agent.css?v={{ asset_v }}">
<link rel="stylesheet" href="/static/decision/shell.css?v={{ asset_v }}">
{% set nav_active = "agent" %}{% include "decision/_nav.html" %}
<main id="agent" class="agent">
  <header class="agent-head"><h1>线程</h1><p class="agent-sub">到哪了、缺什么、谁在等</p></header>
  <p id="errors" class="errors" hidden></p>
  <section id="cards" class="agent-cards" aria-live="polite"></section>
</main>
<script src="/static/decision/agent.js?v={{ asset_v }}"></script>
{% endblock %}
```

`static/decision/agent.js`：

```javascript
// static/decision/agent.js —— 线程页（类 Super-agent S3，2026-11-17）。数据全来自 /api/agent；
// 页面不判、不算，只排版。文本一律 textContent / createElement，不用 innerHTML。
(function () {
  "use strict";
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function showError(msg) {
    var box = document.getElementById("errors");
    box.textContent = msg;
    box.hidden = false;
  }
  function timeline(card, holder, button) {
    button.disabled = true;
    fetch("/api/agent/timeline/" + encodeURIComponent(card.thread))
      .then(function (r) { return r.json(); })
      .then(function (body) {
        holder.textContent = "";
        if (!body.events.length) { holder.appendChild(el("p", "agent-muted", "事件账里还没有这条线程的事件")); return; }
        var list = el("ol", "agent-events");
        body.events.slice().reverse().forEach(function (e) {
          var li = el("li");
          li.appendChild(el("time", null, String(e.at).slice(5, 16)));
          li.appendChild(el("span", "agent-topic", e.topic));
          li.appendChild(el("span", "agent-muted", JSON.stringify(e.payload).slice(0, 120)));
          list.appendChild(li);
        });
        holder.appendChild(list);
      })
      .catch(function () { holder.textContent = "时间线读不出"; })
      .then(function () { button.disabled = false; });
  }
  function render(card) {
    var box = el("article", "agent-card");
    var head = el("header", "agent-card-head");
    head.appendChild(el("h2", null, card.title));
    head.appendChild(el("span", "agent-stage", "卡在：" + card.stage));
    if (card.deadline) head.appendChild(el("span", "agent-muted", "截止 " + card.deadline));
    box.appendChild(head);
    var steps = el("ul", "agent-steps");
    card.steps.forEach(function (s) {
      var li = el("li", s.done ? "done" : "todo");
      li.appendChild(el("span", "agent-mark", s.done ? "✓" : "·"));
      li.appendChild(el("b", null, s.name));
      li.appendChild(el("span", null, s.note));
      steps.appendChild(li);
    });
    box.appendChild(steps);
    if (card.waiting.length) {
      var wait = el("ul", "agent-waiting");
      card.waiting.forEach(function (w) { wait.appendChild(el("li", null, "⏳ " + w)); });
      box.appendChild(wait);
    }
    var holder = el("div", "agent-timeline");
    var button = el("button", "agent-more", "时间线");
    button.type = "button";
    button.addEventListener("click", function () { timeline(card, holder, button); });
    box.appendChild(button);
    box.appendChild(holder);
    return box;
  }
  fetch("/api/agent")
    .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .then(function (body) {
      var root = document.getElementById("cards");
      body.cards.forEach(function (card) { root.appendChild(render(card)); });
    })
    .catch(function (err) { showError("线程卡读不出：" + err.message); });
})();
```

`static/decision/agent.css`：

```css
.agent { max-width: 920px; margin: 0 auto; padding: 16px; }
.agent-sub, .agent-muted { color: #5b6470; }
.agent-cards { display: grid; gap: 14px; }
.agent-card { border: 1px solid #d9dee5; border-radius: 10px; padding: 14px 16px; background: #fff; }
.agent-card-head { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: baseline; }
.agent-card-head h2 { font-size: 18px; margin: 0; }
.agent-stage { font-weight: 600; color: #1d4ed8; }
.agent-steps, .agent-waiting, .agent-events { list-style: none; margin: 10px 0 0; padding: 0; }
.agent-steps li { display: grid; grid-template-columns: 18px 72px 1fr; gap: 6px; padding: 3px 0; font-size: 15px; }
.agent-steps li.todo b { color: #b45309; }
.agent-waiting li { margin-top: 6px; font-weight: 600; }
.agent-more { margin-top: 10px; min-height: 44px; padding: 0 14px; border-radius: 8px; border: 1px solid #c4ccd6; background: #f7f9fb; }
.agent-events li { display: grid; grid-template-columns: 92px 150px 1fr; gap: 6px; font-size: 14px; padding: 2px 0; overflow-wrap: anywhere; }
@media (max-width: 600px) {
  .agent-steps li { grid-template-columns: 18px 64px 1fr; }
  .agent-events li { grid-template-columns: 1fr; }
}
```

`nutmeg/interfaces/decision_web.py`：`_assets` 元组加 `"agent.js", "agent.css"`；路由注册处加 `from nutmeg.interfaces.decision_web_agent import register_agent_routes` 与 `register_agent_routes(app, templates)`。

`_nav.html`：顶部链接在「实验室」之后加 `<a href="/agent"{% if active == "agent" %} aria-current="page"{% endif %}>线程</a>`；手机「更多」菜单在「实验室」之后加 `<a href="/agent"{% if active == "agent" %} aria-current="page"{% endif %}>线程</a>`，`<summary>` 的高亮条件加上 `"agent"`。

- [ ] **Step 4：通过**：`uv run pytest tests/test_decision_web_agent.py tests/test_decision_web.py -q`
- [ ] **Step 5：提交**：显式列出上面七个文件，`git commit -m "feat(web): 线程页 /agent——一线程一卡，时间线按需读"`

---

### Task 7：看门狗作业定义与文档（装载单独问）

**Files:** Create `ops/launchd/com.nutmeg.agent.watchdog.plist`；Modify `nutmeg/decision/day_runs.py`、`docs/ARCHITECTURE.md`、`docs/ops/2026-09-20-scheduled-dataflows.md`

- [ ] **Step 1**：plist（每 30 分钟，经 ops-run 进运行账）

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>com.nutmeg.agent.watchdog</string>
	<key>ProgramArguments</key>
	<array>
		<string>/bin/zsh</string>
		<string>-lc</string>
		<string>cd /Users/jz71/Projects/Nutmeg &amp;&amp; /opt/homebrew/bin/uv run nutmeg ops-run agent.watchdog '/opt/homebrew/bin/uv run nutmeg agent watchdog'</string>
	</array>
	<key>StartInterval</key>
	<integer>1800</integer>
	<key>StandardOutPath</key>
	<string>/Users/jz71/Projects/Nutmeg/.nutmeg-data/logs/agent.watchdog.out.log</string>
	<key>StandardErrorPath</key>
	<string>/Users/jz71/Projects/Nutmeg/.nutmeg-data/logs/agent.watchdog.err.log</string>
	<key>WorkingDirectory</key>
	<string>/Users/jz71/Projects/Nutmeg</string>
</dict>
</plist>
```

- [ ] **Step 2**：`day_runs.JOBS` 加：

```python
    "com.nutmeg.agent.watchdog": JobSpec(
        "看门狗", "system", "每 30 分：时限、路由心跳、连续失败、钱包对账；周一推待签清单",
        _ops_runs("agent.watchdog"), since=lambda _data_dir: "2026-11-17"),
```

- [ ] **Step 3**：`docs/ARCHITECTURE.md` §2.1 作业表加一行、§2.4 加「看门狗 / 周决定清单 / 钱包对账 / 线程页」段、版本记录一行；`docs/ops/2026-09-20-scheduled-dataflows.md` 加一行（断流后果：时限失守与路由断线没人提醒；不影响任何数据）。
- [ ] **Step 4**：`make verify`；生产只读：`uv run nutmeg agent watchdog --dry-run`、`uv run nutmeg wallet status`、`uv run nutmeg inbox digest`。
- [ ] **Step 5：提交**：显式列出 plist、day_runs.py 与两份文档。
- [ ] **Step 6（门 A，要 Jun 当次同意）**：装载 `com.nutmeg.agent.watchdog`；两周后把时限失守、误报、推送条数写进证据 `docs/superpowers/evidence/<日>-super-agent-s3.md`。

## 自查

- 设计稿 3.5 的看门狗（时限、重试、只推要人的、路由心跳）、周决定清单、3.6 钱包对账与泳道表都有任务；「前 30 分钟审过未登记」已由现有截止播报（`day.broadcast`）覆盖，不重复推。
- 钱包差额只进卡与推送、不建提案：收件箱只放要签的决定（设计稿写「进收件箱」，按这一点收窄）。
- 名字一致：`watchdog.Finding / issue_findings / router_findings / job_findings / wallet_findings / digest_findings / check / run / push`、`wallet.snapshot / snapshots / movement / status / lane_line`、`account.slip_book / lane_ledger / LANES`、`proposals.digest`、`rules.retry_after_watchdog`。
