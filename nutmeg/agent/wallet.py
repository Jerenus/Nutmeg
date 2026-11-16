"""钱包对账（类 Super-agent S3，2026-11-17）。

你报 500 app 余额（`nutmeg wallet snapshot --balance <元>`），机器记一行快照，顺手记下此刻账上
有哪些实购票（known）、哪些还待结（pending，口径同 `account.pending_ledger`）。两次快照之间：

    应有余额 ＝ 上次余额 − 期间新登记实购票的注金 + 期间结掉的票的派奖
    （结掉＝上次待结或期间新登记、这次不再待结）

差额绝对值 >1 元算对不上，钱包卡挂一条。补登（先买、跨过快照才登记）、派奖在途（官方已派、记分牌
还没记）、记分牌派奖与到账口径不同（如单注超 1 万扣税）、充值 / 提现都会造成差额，所以只提示、
列出参与计算的票，不改任何账。注金与派奖只读 `account.slip_book`。
快照只追加 `<data_dir>/wallet/snapshots.jsonl`（另在事件账旁路记一条 `wallet.snapshot`）；
对账（`status`）只读。arena 全程虚拟，不进钱包。
"""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path

from nutmeg.decision.bj_time import BJ, bj_iso, parse_bj

LEDGER = Path("wallet") / "snapshots.jsonl"
TOLERANCE_YUAN = 1.0


def _path(data_dir) -> Path:
    return Path(data_dir) / LEDGER


def stamp_label(at) -> str:
    """快照时刻 → `MM-DD HH:MM`。"""
    return str(at)[5:16].replace("T", " ")


def _at_key(at) -> datetime:
    """排序键：快照 / 票的时刻；解析不了的排最前（不猜）。"""
    return parse_bj(at) or datetime.min.replace(tzinfo=BJ)


def snapshots(data_dir) -> list[dict]:
    """全部快照，按 `at` 时间先后（同一时刻按记录顺序）；没有账 → []（不建目录）。坏行跳过。
    补记（`--at`）的旧时刻因此排回它该在的位置，不会顶替最近一次。"""
    path = _path(data_dir)
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("at") and isinstance(row.get("balance"),
                                                                 (int, float)):
            rows.append(row)
    return sorted(rows, key=lambda row: _at_key(row["at"]))


def snapshot(data_dir, balance: float, *, at: str | None = None, note: str = "") -> dict:
    """记一次余额快照 → 该行。余额须是有限的非负数；`at` 缺省＝此刻（北京时间），给了就规整成
    北京时间 ISO（补记用）。补记时 known 只取 `placed_at` 不晚于 `at` 的票（`placed_at` 解析
    不了的照算），pending 取其中此刻仍待结的——`at` 之后才结掉的票当时其实还待结，这一点
    补记还原不了，下一次对账可能因此差出它的派奖。不合法 → ValueError，什么都不写。"""
    from nutmeg.agent.events import emit
    from nutmeg.decision.account import slip_book

    amount = float(balance)
    if not math.isfinite(amount) or amount < 0:
        raise ValueError(f"余额须是非负的元数（收到 {balance!r}）")
    try:
        stamp = bj_iso(at) if at else datetime.now(BJ).isoformat(timespec="seconds")
    except ValueError:
        raise ValueError(f"at 须为 ISO 时刻，如 2026-11-17T20:00（收到 {at!r}）") from None
    book = slip_book(data_dir)
    if at:
        cutoff = _at_key(stamp)
        book = [r for r in book
                if (placed := parse_bj(r["placed_at"])) is None or placed <= cutoff]
    row = {"at": stamp, "balance": round(amount, 2),
           "known": sorted(r["slip_id"] for r in book),
           "pending": sorted(r["slip_id"] for r in book if r["pending"]),
           "note": str(note or "").strip()}
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    emit(data_dir, "wallet.snapshot", f"wallet:{stamp[:7]}",
         {"balance": row["balance"], "known": len(row["known"]), "pending": len(row["pending"]),
          "note": row["note"]}, source="wallet", occurred_at=stamp)
    return row


def movement(prev: dict, book: list[dict], *, known=None, pending=None) -> dict:
    """从快照 `prev` 到 (known, pending) 那一刻的应有变动；缺省＝账上此刻。
    注金与派奖取 `book`（`account.slip_book`）里的数。"""
    by_id = {r["slip_id"]: r for r in book}
    known_now = set(by_id) if known is None else set(known)
    pending_now = ({i for i, r in by_id.items() if r["pending"]} if pending is None
                   else set(pending))
    new = sorted(known_now - set(prev.get("known") or []))
    settled = sorted((set(prev.get("pending") or []) | set(new)) - pending_now)
    stakes = round(sum(by_id[i]["stake"] for i in new if i in by_id), 2)
    payouts = round(sum(by_id[i]["payout"] or 0.0 for i in settled if i in by_id), 2)
    return {"new": new, "settled": settled, "stakes": stakes, "payouts": payouts,
            "expected": round(float(prev["balance"]) - stakes + payouts, 2)}


def status(data_dir) -> dict:
    """{latest, check, now}，只读：最近一次快照（按 `at`）；最近两次快照的对账（不足两次 → None）；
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
        moved = movement(prev, book, known=latest.get("known") or [],
                         pending=latest.get("pending") or [])
        diff = round(float(latest["balance"]) - moved["expected"], 2)
        check = {**moved, "from": prev["at"], "to": latest["at"], "balance": latest["balance"],
                 "note": latest.get("note") or "", "diff": diff,
                 "ok": abs(diff) <= TOLERANCE_YUAN}
    return {"latest": latest, "check": check, "now": movement(latest, book)}


def lane_line(lanes: dict) -> str:
    """`account.lane_ledger` → 一行：各泳道张数、注金、已派、待结，末尾 arena 恒为零真钱。"""
    parts = [f"{name} {b['n']} 张 ¥{b['stake']:,.0f}（派 ¥{b['payout']:,.0f}，待结 {b['pending']}）"
             for name, b in sorted(lanes.items())]
    return " · ".join(parts + ["arena ¥0（全程虚拟）"])
