"""慢路径预算与降级（类 Super-agent S4）。`<data_dir>/agent/budget.json`，北京日翻页。

只管分诊员自己的调用：日 20 次、时 6 次、标价估值 $3（估值占的是 Jun 交互会话共用的订阅额度）。
调用**前**预留（失败、超时也算一次），调用后结算成本与失败类别。研究、核验、读者 B、应答员、
截图仍各管各的——运维卡同时显示今日研究成本，别把「7/20」读成全部额度都在管控之下。

降级（任一成立就只走规则，零模型）：开关不是 on；登录失效 / 额度用尽（分诊自己的调用、今天
ops-run 失败段的末尾、今天通知账里的 ops.claude-auth）；三道上限任一到顶。
恢复：北京日翻页；登录失效后今天又有研究 / 核验段 exit 0（不用 auth_check 探针——探针本身吃
opus 额度）；或 `nutmeg agent slow resume`。降级不新增推送：登录失效只走 ops-run 已有的
每日一条 ops.claude-auth。
"""
from __future__ import annotations

import fcntl
import json
import os
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.decision.bj_time import parse_bj

PATH = Path("agent") / "budget.json"
LOCK = Path("agent") / "budget.lock"
DAILY_CAP = 20
HOURLY_CAP = 6
COST_CAP_USD = 3.0
AUTH_KIND = "ops.claude-auth"
OK_COMMANDS = ("research run", "research fact-check")       # 这些段 exit 0＝模型那头是好的
REASONS = {"off": "关闭", "rules": "只走规则", "auth": "登录失效", "limit": "额度用尽",
           "cap": "当日次数上限", "hourly": "小时次数上限", "cost": "当日金额上限",
           "timeout": "调用超时", "error": "调用出错"}


@dataclass(frozen=True)
class Gate:
    ok: bool
    reason: str = ""

    @property
    def label(self) -> str:
        return REASONS.get(self.reason, self.reason)


def _fresh(day: str) -> dict:
    return {"date": day, "cap": DAILY_CAP, "hourly_cap": HOURLY_CAP,
            "cost_cap_usd": COST_CAP_USD, "used": 0, "cost_usd": 0.0, "calls": [],
            "degraded": None}


def load(data_dir, *, now: datetime) -> dict:
    """只读：今天的预算；文件缺失 / 坏 / 是前一天的 → 新的一天（不写盘）。"""
    day = now.date().isoformat()
    try:
        doc = json.loads((Path(data_dir) / PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = None
    if not isinstance(doc, dict) or doc.get("date") != day:
        return _fresh(day)
    return doc


def _save(data_dir, doc: dict) -> None:
    path = Path(data_dir) / PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


@contextmanager
def _locked(data_dir):
    path = Path(data_dir) / LOCK
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _notifications(data_dir, day: str) -> list[dict]:
    path = Path(data_dir) / "notifications" / "ledger.jsonl"
    rows = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and str(row.get("ts", ""))[:10] == day:
                rows.append(row)
    except OSError:
        return []
    return rows


def _signals(data_dir, now: datetime):
    """今天最后一个坏信号（auth / limit）及其时刻、最后一个好信号的时刻。"""
    from nutmeg.decision.claude_models import is_limit_failure
    from nutmeg.decision.ops_run import is_auth_failure, read_ledger

    day = now.date().isoformat()
    bad = bad_at = ok_at = None
    for row in read_ledger(Path(data_dir), day=day):
        at = parse_bj(row.get("ts"))
        if at is None:
            continue
        if int(row.get("exit") or 0) == 0:
            if any(c in str(row.get("cmd") or "") for c in OK_COMMANDS) and (
                    ok_at is None or at > ok_at):
                ok_at = at
            continue
        tail = str(row.get("tail") or "")
        reason = "auth" if is_auth_failure(tail) else "limit" if is_limit_failure(tail) else None
        if reason and (bad_at is None or at >= bad_at):
            bad, bad_at = reason, at
    for row in _notifications(data_dir, day):
        at = parse_bj(row.get("ts"))
        if row.get("kind") == AUTH_KIND and at is not None and (bad_at is None or at >= bad_at):
            bad, bad_at = "auth", at
    return bad, bad_at, ok_at


def health(data_dir, *, now: datetime) -> str | None:
    """零模型：'auth' / 'limit' / None。坏信号之后又有好信号＝已恢复。"""
    bad, bad_at, ok_at = _signals(data_dir, now)
    if bad is None or (ok_at is not None and ok_at > bad_at):
        return None
    return bad


def _recovered(data_dir, degraded: dict, now: datetime) -> bool:
    if degraded.get("reason") != "auth":
        return False
    since = parse_bj(degraded.get("since"))
    _, _, ok_at = _signals(data_dir, now)
    return since is not None and ok_at is not None and ok_at > since


def model_down(data_dir, *, now: datetime) -> str | None:
    """会调模型的派发要不要拒：分诊记下的降级（未恢复）或今天的坏信号。"""
    degraded = load(data_dir, now=now).get("degraded")
    if degraded and degraded.get("reason") in ("auth", "limit") and not _recovered(
            data_dir, degraded, now):
        return degraded["reason"]
    return health(data_dir, now=now)


def _gate_doc(data_dir, doc: dict, now: datetime) -> Gate:
    degraded = doc.get("degraded")
    if degraded and not _recovered(data_dir, degraded, now):
        return Gate(False, degraded.get("reason") or "error")
    reason = health(data_dir, now=now)
    if reason:
        return Gate(False, reason)
    if int(doc["used"]) >= int(doc["cap"]):
        return Gate(False, "cap")
    hour_ago = now - timedelta(hours=1)
    recent = [c for c in doc["calls"]
              if (at := parse_bj(c.get("at"))) is not None and at > hour_ago]
    if len(recent) >= int(doc["hourly_cap"]):
        return Gate(False, "hourly")
    if float(doc["cost_usd"]) >= float(doc["cost_cap_usd"]):
        return Gate(False, "cost")
    return Gate(True)


def gate(data_dir, *, now: datetime, check_mode: bool = True) -> Gate:
    """只读。check_mode=False 只给沙盒演练（Task 14）用，CLI 不暴露。"""
    if check_mode:
        from nutmeg.agent import slow

        mode = slow.mode(data_dir)
        if mode != "on":
            return Gate(False, mode)
    return _gate_doc(data_dir, load(data_dir, now=now), now)


def reserve(data_dir, *, seqs: list[int], now: datetime) -> str | None:
    """加锁复核闸门后 +1（调用前计数）→ 调用 id；闸门不过 → None。"""
    with _locked(data_dir):
        doc = load(data_dir, now=now)
        if not _gate_doc(data_dir, doc, now).ok:
            return None
        doc["degraded"] = None                       # 走到这里说明已恢复
        doc["used"] = int(doc["used"]) + 1
        call_id = f"{now.isoformat(timespec='seconds')}#{doc['used']}"
        doc["calls"].append({"id": call_id, "at": now.isoformat(timespec="seconds"),
                             "seqs": list(seqs), "model": None, "cost_usd": None,
                             "failure": "pending"})
        _save(data_dir, doc)
        return call_id


def settle(data_dir, call_id: str, result, *, now: datetime) -> None:
    """写回成本、模型、失败类别；auth / limit → 降级并记 slow.degraded（同日同因只记一次）。"""
    from nutmeg.agent import events

    cost = float(result.meta.get("cost_usd") or 0)
    with _locked(data_dir):
        doc = load(data_dir, now=now)
        for call in doc["calls"]:
            if call.get("id") == call_id:
                call.update(model=result.meta.get("model"), cost_usd=cost,
                            failure=result.failure)
        doc["cost_usd"] = round(float(doc["cost_usd"]) + cost, 4)
        if result.failure in ("auth", "limit"):
            doc["degraded"] = {"reason": result.failure,
                               "since": now.isoformat(timespec="seconds")}
        elif result.failure is None:
            doc["degraded"] = None
        _save(data_dir, doc)
    if result.failure in ("auth", "limit"):
        events.emit(data_dir, "slow.degraded", "ops",
                    {"reason": result.failure, "detail": (result.detail or "")[:120]},
                    source="budget",
                    dedupe_key=f"slow.degraded:{now.date().isoformat()}:{result.failure}")


def resume(data_dir, *, now: datetime) -> dict | None:
    """手动解除降级（`nutmeg agent slow resume`）→ 解除前的降级记录。"""
    with _locked(data_dir):
        doc = load(data_dir, now=now)
        previous = doc.get("degraded")
        doc["degraded"] = None
        _save(data_dir, doc)
    return previous
