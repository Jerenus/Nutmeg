"""慢路径预算与降级（类 Super-agent S4）。`<data_dir>/agent/budget.json`，北京日翻页。

只管分诊员自己的调用：日 20 次、时 6 次、标价估值 $3（估值占的是 Jun 交互会话共用的订阅额度）。
调用**前**预留（失败、超时也算一次），调用后结算成本与失败类别。研究、核验、读者 B、应答员、
截图仍各管各的——运维卡同时显示今日研究成本，别把「7/20」读成全部额度都在管控之下。

降级（任一成立就只走规则，零模型）：开关不是 on；登录失效 / 额度用尽（分诊自己的调用、今天
ops-run 失败段的末尾、今天通知账里的 ops.claude-auth）；三道上限任一到顶。
恢复：北京日翻页；登录失效后今天又有研究 / 核验段 exit 0（不用 auth_check 探针——探针本身吃
opus 额度）；或 `nutmeg agent slow resume`。降级不新增推送：登录失效只走 ops-run 已有的
每日一条 ops.claude-auth。

车道（S5，2026-11-17）：`<data_dir>/agent/budget-lanes.json` 按北京日记各车道的次数与标价。
分诊（S4）每次预留 / 结算同步记进 `triage` 车道；别的车道（分析包起草员 `packet_draft`）走
`reserve_lane / settle_lane`：车道上限、跨车道日总闸、周总闸三道都过才放行；按最坏值占位、
实测回填（实测超了照记，之后的预留会被挡——`--max-budget-usd` 在 OAuth 下是否生效未证）。
降级沿用上面同一份记录（`mark_degraded` / `degraded`）：降级期间所有车道都拒。
初值在 shadow 期按实测校准，改值由 Jun 签。
"""
from __future__ import annotations

import fcntl
import json
import os
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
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
           "total": "跨车道总闸", "timeout": "调用超时", "error": "调用出错"}

# —— S5 车道（2026-11-17）——————————————————————————————————————————————
LANES_PATH = Path("agent") / "budget-lanes.json"
TRIAGE_LANE = "triage"            # S4 分诊：上限仍是上面三道，这里只记账、进总闸
LANES = {"packet_draft": {"calls": 40, "usd": 30.0}}
DAY_TOTAL = {"calls": 60, "usd": 35.0}
WEEK_TOTAL = {"calls": 200, "usd": 100.0}
KEEP_DAYS = 21


@dataclass(frozen=True)
class Reservation:
    rid: str
    lane: str
    day: str
    calls: int
    usd: float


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
    """零模型：'auth' / 'limit' / None。坏信号之后又有好信号、或 Jun 手动恢复过＝已恢复。"""
    bad, bad_at, ok_at = _signals(data_dir, now)
    if bad is None or (ok_at is not None and ok_at > bad_at):
        return None
    resumed_at = parse_bj(load(data_dir, now=now).get("resumed_at"))
    if resumed_at is not None and resumed_at >= bad_at:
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
    if not _totals_allow(_lanes_load(data_dir), now.date().isoformat(), calls=1, usd=0.0):
        return Gate(False, "total")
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
        _lanes_bump(data_dir, TRIAGE_LANE, now.date().isoformat(), calls=1, usd=0.0)
        return call_id


def settle(data_dir, call_id: str, result, *, now: datetime) -> None:
    """写回成本、模型、失败类别；auth / limit → 降级并记 slow.degraded（同日同因只记一次）。"""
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
        _lanes_bump(data_dir, TRIAGE_LANE, now.date().isoformat(), calls=0, usd=cost)
    if result.failure in ("auth", "limit"):
        _degraded_event(data_dir, result.failure, result.detail or "", now)


def _degraded_event(data_dir, reason: str, detail: str, now: datetime) -> None:
    from nutmeg.agent import events

    events.emit(data_dir, "slow.degraded", "ops", {"reason": reason, "detail": detail[:120]},
                source="budget", dedupe_key=f"slow.degraded:{now.date().isoformat()}:{reason}")


def resume(data_dir, *, now: datetime) -> dict | None:
    """手动解除降级（`nutmeg agent slow resume`）→ 解除前的降级记录。"""
    with _locked(data_dir):
        doc = load(data_dir, now=now)
        previous = doc.get("degraded")
        doc["degraded"] = None
        doc["resumed_at"] = now.isoformat(timespec="seconds")   # 此前的坏信号不再拦（health）
        _save(data_dir, doc)
    return previous


# —— S5 车道（2026-11-17）：读写都在 S4 同一把锁里 ————————————————————————————
def _lanes_load(data_dir) -> dict:
    try:
        doc = json.loads((Path(data_dir) / LANES_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = None
    if not isinstance(doc, dict):
        doc = {}
    doc.setdefault("days", {})
    doc.setdefault("open", {})
    return doc


def _lanes_save(data_dir, doc: dict, today: str) -> None:
    oldest = (date.fromisoformat(today) - timedelta(days=KEEP_DAYS)).isoformat()
    doc["days"] = {day: rows for day, rows in doc["days"].items() if day >= oldest}
    path = Path(data_dir) / LANES_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _lanes_bump(data_dir, lane: str, day: str, *, calls: int, usd: float) -> None:
    """调用方已持锁（S4 reserve / settle）。"""
    doc = _lanes_load(data_dir)
    row = doc["days"].setdefault(day, {}).setdefault(lane, {"calls": 0, "usd": 0.0})
    row["calls"] = int(row["calls"]) + calls
    row["usd"] = round(float(row["usd"]) + usd, 4)
    _lanes_save(data_dir, doc, day)


def _spent(doc: dict, days: list[str], lane: str | None = None) -> tuple[float, float]:
    calls = usd = 0.0
    for day in days:
        for name, row in (doc["days"].get(day) or {}).items():
            if lane is None or name == lane:
                calls += float(row["calls"])
                usd += float(row["usd"])
    return calls, usd


def _week(day: str) -> list[str]:
    d = date.fromisoformat(day)
    start = d - timedelta(days=d.weekday())
    return [(start + timedelta(days=i)).isoformat() for i in range(7)]


def _totals_allow(doc: dict, day: str, *, calls: int, usd: float) -> bool:
    for (c, u), cap in ((_spent(doc, [day]), DAY_TOTAL), (_spent(doc, _week(day)), WEEK_TOTAL)):
        if c + calls > cap["calls"] or u + usd > cap["usd"] + 1e-9:
            return False
    return True


def degraded(data_dir, *, now: datetime) -> str | None:
    """车道看的降级：S4 的 `model_down`（分诊记下的降级未恢复，或今天 ops-run 的坏信号）。"""
    return model_down(data_dir, now=now)


def mark_degraded(data_dir, reason: str, *, now: datetime, detail: str = "") -> None:
    """车道调用撞上登录失效 / 额度用尽：记进 S4 同一份降级（所有车道与分诊都停），
    发 slow.degraded。"""
    with _locked(data_dir):
        doc = load(data_dir, now=now)
        doc["degraded"] = {"reason": reason, "since": now.isoformat(timespec="seconds")}
        _save(data_dir, doc)
    _degraded_event(data_dir, reason, detail, now)


def reserve_lane(data_dir, lane: str, *, calls: int, usd_cap: float,
                 now: datetime) -> Reservation | None:
    """按最坏值占位：降级中、车道上限 / 跨车道日总 / 周总任一不过 → None（不写盘）。"""
    if lane not in LANES:
        raise ValueError(f"未登记的预算车道 {lane!r}（分诊走 reserve）")
    day = now.date().isoformat()
    if degraded(data_dir, now=now):
        return None
    with _locked(data_dir):
        doc = _lanes_load(data_dir)
        c, u = _spent(doc, [day], lane)
        cap = LANES[lane]
        if c + calls > cap["calls"] or u + usd_cap > cap["usd"] + 1e-9:
            return None
        if not _totals_allow(doc, day, calls=calls, usd=usd_cap):
            return None
        row = doc["days"].setdefault(day, {}).setdefault(lane, {"calls": 0, "usd": 0.0})
        row["calls"] = int(row["calls"]) + calls
        row["usd"] = round(float(row["usd"]) + usd_cap, 4)
        rid = uuid.uuid4().hex[:12]
        doc["open"][rid] = {"lane": lane, "day": day, "calls": calls, "usd": usd_cap}
        _lanes_save(data_dir, doc, day)
        return Reservation(rid, lane, day, calls, usd_cap)


def settle_lane(data_dir, reservation: Reservation, *, calls_used: int, usd_used: float) -> None:
    """实测回填：占位换成实测（超了照记）。同一占位只结一次。"""
    with _locked(data_dir):
        doc = _lanes_load(data_dir)
        if doc["open"].pop(reservation.rid, None) is None:
            return
        row = doc["days"].setdefault(reservation.day, {}).setdefault(
            reservation.lane, {"calls": 0, "usd": 0.0})
        row["calls"] = int(row["calls"]) + calls_used - reservation.calls
        row["usd"] = round(float(row["usd"]) + usd_used - reservation.usd, 4)
        _lanes_save(data_dir, doc, reservation.day)


def usage(data_dir, *, now: datetime) -> dict:
    """只读：今天各车道 + 本周合计。"""
    doc = _lanes_load(data_dir)
    day = now.date().isoformat()
    calls, usd = _spent(doc, _week(day))
    return {"day": doc["days"].get(day) or {}, "week": {"calls": calls, "usd": round(usd, 4)}}
