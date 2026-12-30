"""迭代回路状态（只读）：复盘 → 计数 → 提案 → 预筛 → 登记 → 展示 → 判决 → 进 SOP 现在各卡在哪。

2026-11-23 项目升级。八步里只有竞彩复盘与每日判决是定时自动跑的，足彩记账、计数、提案落实、
出口处理都靠人记得（`docs/ARCHITECTURE.md` §5.6）。这里不替人做任何一步，只把「该做而没做的」
从账上现算出来：哪一期还没记账或没计数、哪些计数项到了读数门槛、哪些提案签了没执行、
哪些实验判了而出口没人处理、哪些实验按现在的进样速度到期前到不了。全部只读，不写任何文件。
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from math import sqrt
from pathlib import Path

from nutmeg.decision import issue_tallies
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.files import read_json

REPO = Path(__file__).resolve().parents[2]
READ_AT = 10            # RULEBOOK「期计数账」：每格满 10 期才读
RECENT_DAYS = 21        # 回看多少天内停售的足彩期
DUE_SOON_DAYS = 7
INTAKE_DAYS = 28
RETRO_MIN_LINES = 3     # 分析包 §5 下 ≥3 行非空才算写了复盘（模板只留一行占位）
HUMAN_EXITS = ("rule:", "retire_rule:", "rubric_cap:")
_COLUMN = "packet_column:"
_EXIT_OF = {"survived": "on_survived", "falsified": "on_falsified"}


def retro_written(packet_md: Path) -> bool:
    """分析包 §5 复盘写了没有。状态卡（`agent/cards.py`）与本模块共用这一处判定。"""
    try:
        text = Path(packet_md).read_text(encoding="utf-8")
    except OSError:
        return False
    body, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            if inside:
                break
            inside = line.startswith("## §5")
            continue
        if inside and line.strip():
            body.append(line)
    return len(body) >= RETRO_MIN_LINES


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 0.0
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, mid - half), min(1.0, mid + half)


def _jsonl(path: Path) -> list[dict]:
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        if line.strip():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


# ── 1 复盘与 2 计数 ────────────────────────────────────────────────────
def recent_issues(data_dir: Path, now: datetime) -> list[tuple[str, str]]:
    """近 `RECENT_DAYS` 天内已停售的足彩期 [(期号, 停售时刻)]，期号升序。"""
    out = []
    floor = (now - timedelta(days=RECENT_DAYS)).isoformat()
    for path in sorted((Path(data_dir) / "zucai").glob("*-issue.json")):
        issue = path.name.split("-")[0]
        deadline = str((read_json(path, {}) or {}).get("sale_deadline") or "")
        if issue.isdigit() and floor <= deadline <= now.isoformat():
            out.append((issue, deadline))
    return out


def retro_steps(data_dir: Path, tally_rows: list[dict], now: datetime) -> list[dict]:
    """每期一行：官方开奖、官方奖金、实购票数、记账、待结票、复盘 §5、机械计数。"""
    data_dir = Path(data_dir)
    zdir = data_dir / "zucai"
    draws = read_json(zdir / "official-results.json", {}) or {}
    prizes = (read_json(zdir / "official-prizes.json", {}) or {}).get("issues") or {}
    tickets = (read_json(data_dir / "scoreboard.json", {}) or {}).get("tickets") or {}
    slips = [s for s in _jsonl(data_dir / "betslips.jsonl") if s.get("purchased")]
    counted = {r["issue"] for r in tally_rows
               if r["counter"].startswith(issue_tallies.MECHANICAL_PREFIXES)}
    rows = []
    for issue, deadline in recent_issues(data_dir, now):
        mine = [s for s in slips if str(s.get("issue")) == issue]
        entry = tickets.get(issue) if isinstance(tickets.get(issue), dict) else {}
        settled = {r.get("id"): r for r in entry.get("slips") or [] if isinstance(r, dict)}
        pending = [s["slip_id"] for s in mine
                   if (settled.get(s["slip_id"]) or {}).get("payout") is None]
        todo = []
        has_draw = bool(draws.get(issue))
        if not has_draw:
            todo.append(f"uv run nutmeg zucai-official --issue {issue}")
        elif entry.get("draw") != draws.get(issue) or pending:
            todo.append(f"uv run nutmeg retro encode --issue {issue}")
        if has_draw and issue not in counted:
            todo.append(f"uv run nutmeg retro tally auto --issue {issue}")
        rows.append({
            "issue": issue, "deadline": deadline, "draw": has_draw,
            "prizes": bool((prizes.get(issue) or {}).get("renjiu")),
            "slips": len(mine), "encoded": bool(entry.get("draw")), "pending": pending,
            "retro": retro_written(zdir / f"{issue}-packet.md"),
            "tallied": issue in counted, "todo": todo,
        })
    return rows


def jqc_unsettled(data_dir: Path) -> list[str]:
    """进球彩实购票里记分牌还没有这一行的（结账命令没有定时调用方）。"""
    return _pool_unsettled(data_dir, "jinqiucai")


def bqc_unsettled(data_dir: Path) -> list[str]:
    """半全场实购票里还没结的：记分牌没有这一行，或中了而官方单注还没到（派奖为空）。"""
    return _pool_unsettled(data_dir, "banquanchang", unpaid=True)


def _pool_unsettled(data_dir: Path, channel: str, *, unpaid: bool = False) -> list[str]:
    data_dir = Path(data_dir)
    tickets = (read_json(data_dir / "scoreboard.json", {}) or {}).get("tickets") or {}
    out = []
    for s in _jsonl(data_dir / "betslips.jsonl"):
        if s.get("channel") != channel or not s.get("purchased"):
            continue
        entry = tickets.get(str(s.get("issue"))) or {}
        row = next((r for r in entry.get("slips") or []
                    if isinstance(r, dict) and r.get("id") == s["slip_id"]), None)
        if row is None or (unpaid and row.get("payout") is None):
            out.append(s["slip_id"])
    return out


def counters_ready(tally_rows: list[dict]) -> list[dict]:
    """到读数门槛的计数项：逐期行满 10 期；并排形每期一格，累计满 10 期即算；原文按场数定门槛的
    （`issue_tallies.READ_AT_N`，如翻车形状 n≥40）只看累计场数；门槛按另一项格数算的
    （`READ_GATE_BY`，如 flip_form 三项都看两法不同格满 100）照那一项。跟着前瞻实验一起遮的期
    （`issue_tallies.SEALED`）不进。"""
    out = []
    shown = [r for r in tally_rows if not issue_tallies.sealed(r, tally_rows)]
    for key, s in issue_tallies.summary(shown).items():
        if not s["total"] or key.startswith(issue_tallies.NET_PREFIXES):
            continue                 # 两边之差不是命中率，累计看 `retro tally show --counter`
        per_issue_cell = key.startswith("shape.")
        gate = issue_tallies.gate_progress(key, tally_rows)
        gate_n = gate[1] if gate else None
        if gate is not None:
            if gate[0] < gate_n:
                continue
        elif not (s["issues"] >= READ_AT or (per_issue_cell and s["total"] >= READ_AT)):
            continue
        lo, hi = wilson(s["hits"], s["total"])
        # 带市场预期的计数项（view.*、fatigue2.*、licence.single* 等）一并给出，读数时能和市场比；
        # 有一期缺预期就不给（与 `retro tally show` 同一条件）
        expected = s["expected"] if not s.get("expected_gaps") else None
        out.append({"counter": key, "what": issue_tallies.COUNTERS.get(key, "?"),
                    "hits": s["hits"], "total": s["total"], "issues": s["issues"],
                    "rate": s["hits"] / s["total"], "ci": (lo, hi), "expected": expected,
                    "gate_n": gate_n})
    return out


def counters_progress(tally_rows: list[dict]) -> list[dict]:
    """到门槛前只给进度、不出胜负的计数族（`issue_tallies.BLIND_PREFIXES`，如 flip_form 满 100
    个两法不同格才第一次读）：每族一行 {family, got, gate_n, issues}；没有记录的族也列。"""
    out = []
    for prefix in issue_tallies.BLIND_PREFIXES:
        key = issue_tallies.READ_GATE_BY.get(prefix)
        if key is None:
            continue
        got, gate_n = issue_tallies.gate_progress(key, tally_rows)
        if got >= gate_n:
            continue
        issues = len({r["issue"] for r in tally_rows
                      if r["counter"] == key and r["total"] is not None})
        out.append({"family": prefix, "counter": key, "got": got, "gate_n": gate_n,
                    "issues": issues, "unit": issue_tallies.GATE_UNIT.get(prefix, "")})
    return out


# ── 3 提案 ──────────────────────────────────────────────────────────────
def proposals_state(data_dir: Path, today: str) -> dict:
    """只读折叠提案账（不落到期默认答复）：签了没执行的、七天内到期的、待签总数。"""
    from nutmeg.decision import proposals

    rows = proposals.load(data_dir, today=today)
    horizon = (date.fromisoformat(today) + timedelta(days=DUE_SOON_DAYS)).isoformat()
    signed = [r for r in rows if r["status"] in ("sign", "modify")]
    pending = [r for r in rows if r["status"] == "pending"]
    due = [r for r in pending if r.get("deadline") and str(r["deadline"])[:10] <= horizon]
    return {"signed_not_done": signed, "pending": len(pending),
            "due_soon": sorted(due, key=lambda r: str(r["deadline"]))}


def corrections_open(data_dir: Path) -> list[dict]:
    """纠正账里「已确认·待回写」的（确认了却没写回去＝白纠正）。"""
    from nutmeg.decision import corrections

    return [r for r in corrections.load(data_dir) if r.get("status") == "confirmed"]


# ── 4–8 预筛、登记、展示、判决、进 SOP ─────────────────────────────────
def _expiry(doc: dict, registered_at: str) -> str | None:
    from nutmeg.ontology.actions.rsi_actions import EXPIRY_DAYS

    window = doc.get("window") or {}
    if window.get("date_to"):
        return str(window["date_to"])
    try:
        return (date.fromisoformat(str(registered_at)[:10])
                + timedelta(days=EXPIRY_DAYS)).isoformat()
    except ValueError:
        return None


def _intake(members: dict, today: date) -> float:
    """样本账里近 28 天每周入池的成员数。"""
    floor = today - timedelta(days=INTAKE_DAYS)
    recent = 0
    for member in members.values():
        try:
            day = date.fromisoformat(str(member.get("admitted_at"))[:10])
        except ValueError:
            continue
        recent += floor < day <= today
    return recent / (INTAKE_DAYS / 7)


def experiments_state(data_dir: Path, registry_dir: Path, samples_path: Path,
                      today: str) -> dict:
    """{"exits": 判了而出口要人动的, "falsified_columns": 已证伪仍挂着分析包列的（已撤的列不算，
    Jun 定了留的列另进 "kept_columns"，不再催）,
    "unreachable": 按现速到期前到不了 n_min 的, "errors": [..]}。内核读不出 → 三表皆空。"""
    from nutmeg.decision.kernel_open import open_kernel
    from nutmeg.decision.lab import KEPT_FALSIFIED_COLUMNS, registry_docs, shown_columns
    from nutmeg.decision.rsi_loop import GRADED_EXPERIMENTS, MONITORS
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork
    from nutmeg.ontology.rsi.models import VERDICT_PROTOCOL, Falsifier

    out: dict = {"exits": [], "falsified_columns": [], "kept_columns": [], "unreachable": [],
                 "errors": []}
    docs = registry_docs(registry_dir, out["errors"])
    samples = (read_json(samples_path, {}) or {}).get("experiments") or {}
    day = date.fromisoformat(today)
    try:
        kernel = open_kernel(data_dir, readonly=True)
        with OntologyUnitOfWork(kernel.engine) as uow:
            for e in uow.rsi.experiments():
                doc = docs.get(e.exp_id) or {}
                exits = doc.get("exits") or {}
                f = Falsifier.from_dict(e.falsifier)
                v = uow.rsi.latest_verdict(e.exp_id)
                d = uow.rsi.latest_deployment(e.exp_id)
                g = uow.rsi.latest_grade(e.exp_id, mode="prospective", stratum=f.stratum)
                settled = (v is not None
                           and v.criterion_snapshot.get("protocol") == VERDICT_PROTOCOL)
                retired = d is not None and d.decision == "retire"
                if settled and not retired:
                    action = str(exits.get(_EXIT_OF.get(v.verdict, ""), "none"))
                    if action.startswith(HUMAN_EXITS) and d is None:
                        out["exits"].append({"exp": e.exp_id, "verdict": v.verdict,
                                             "action": action})
                    columns = shown_columns(sorted({a.split(":", 1)[1] for a in exits.values()
                                                    if str(a).startswith(_COLUMN)}))
                    kept = [c for c in columns if c in KEPT_FALSIFIED_COLUMNS]
                    columns = [c for c in columns if c not in KEPT_FALSIFIED_COLUMNS]
                    if v.verdict == "falsified" and kept:
                        out["kept_columns"].append({"exp": e.exp_id, "columns": kept})
                    if v.verdict == "falsified" and columns:
                        out["falsified_columns"].append({"exp": e.exp_id, "columns": columns})
                    continue
                if retired or e.exp_id not in GRADED_EXPERIMENTS or e.exp_id in MONITORS \
                        or doc.get("role") == "monitor":
                    continue
                expiry = _expiry(doc, e.registered_at)
                members = (samples.get(e.exp_id) or {}).get("members") or {}
                n = g.n_cum if g else 0
                need = f.n_min - n
                start = str((doc.get("window") or {}).get("date_from") or "")
                if need <= 0 or not expiry or (start and start > today) or not members:
                    continue
                # 判决用的 n 可能只数目标组（F18 只数持证的一组）：按它占入池成员的比例折算
                per_week = _intake(members, day) * (n / len(members))
                weeks_left = max((date.fromisoformat(expiry) - day).days, 0) / 7
                if per_week * weeks_left < need:
                    out["unreachable"].append({
                        "exp": e.exp_id, "n": n, "n_min": f.n_min, "expiry": expiry,
                        "per_week": round(per_week, 2),
                        "weeks_needed": round(need / per_week, 1) if per_week else None})
    except Exception as exc:  # noqa: BLE001 - 状态页不因实验层读不到而整页失败
        out["errors"].append(f"内核读不出：{exc!r}"[:200])
    return out


def trials_unrevealed(repo: Path = REPO) -> int:
    """预筛试验账里开发段过了门、留出段还没揭的条数（没有 → 0）。"""
    rows = _jsonl(Path(repo) / "experiments" / "prescreen" / "trials.jsonl")
    return sum(1 for r in rows if (r.get("dev") or {}).get("passed") and not r.get("revealed"))


def loop_status(data_dir: Path | str, *, repo: Path = REPO, now: datetime | None = None,
                ledger: Path | None = None) -> dict:
    now = now or datetime.now(BJ)
    data_dir = Path(data_dir)
    today = now.date().isoformat()
    tally_rows = issue_tallies.load(ledger or Path(repo) / issue_tallies.LEDGER)
    return {
        "at": now.isoformat(timespec="seconds"),
        "retro": retro_steps(data_dir, tally_rows, now),
        "jqc_unsettled": jqc_unsettled(data_dir),
        "bqc_unsettled": bqc_unsettled(data_dir),
        "counters_ready": counters_ready(tally_rows),
        "counters_progress": counters_progress(tally_rows),
        "proposals": proposals_state(data_dir, today),
        "corrections_open": corrections_open(data_dir),
        "experiments": experiments_state(data_dir, Path(repo) / "experiments" / "registry",
                                         Path(repo) / "experiments" / "rsi-samples.json", today),
        "trials_unrevealed": trials_unrevealed(repo),
    }


def _mark(ok: bool) -> str:
    return "✓" if ok else "·"


def render(status: dict) -> str:
    stamp = status["at"][:16].replace("T", " ")
    lines = [f"# 迭代回路 · {stamp}（只读；每条写的是该做而没做的）", ""]
    lines.append("## 1 复盘与 2 计数（近三周停售的足彩期）")
    if not status["retro"]:
        lines.append("  没有近三周停售的期")
    for r in status["retro"]:
        slips = f"实购 {r['slips']} 张"
        if r["pending"]:
            slips += f"、待结 {len(r['pending'])} 张"
        lines.append(f"  {r['issue']}  {_mark(r['draw'])}开奖 {_mark(r['prizes'])}奖金 "
                     f"{_mark(r['encoded'])}记账 {_mark(r['tallied'])}计数 "
                     f"{_mark(r['retro'])}复盘 §5｜{slips}")
        lines += [f"      → {cmd}" for cmd in r["todo"]]
    if status["jqc_unsettled"]:
        lines.append(f"  进球彩未结：{'、'.join(status['jqc_unsettled'])}"
                     " → uv run nutmeg retro encode --jqc-issue <期>")
    if status.get("bqc_unsettled"):
        lines.append(f"  半全场未结：{'、'.join(status['bqc_unsettled'])}"
                     " → uv run nutmeg retro encode --bqc-issue <期>")
    ready = status["counters_ready"]
    lines += ["", f"## 2 计数项到读数门槛（满 {READ_AT} 期才读，原文按场数定的照场数；"
              "区间是 Wilson 95%）"]
    if not ready:
        lines.append("  没有")
    for c in status.get("counters_progress") or []:
        lines.append(f"  进度（满门槛前不出胜负）：{c['family']}* "
                     f"{c['got']}/{c['gate_n']} {c.get('unit', '')}"
                     f"（{c['issues']} 期，按 {c['counter']} 的格数）")
    for c in ready:
        lo, hi = c["ci"]
        market = (f"，市场预期 {c['expected']:.1f}（{c['expected'] / c['total']:.0%}）"
                  if c.get("expected") is not None else "")
        gate = f"（门槛按场数 n≥{c['gate_n']}）" if c.get("gate_n") else ""
        lines.append(f"  {c['counter']}  {c['hits']}/{c['total']}＝{c['rate']:.0%} "
                     f"[{lo:.0%}, {hi:.0%}]{market}  {c['what']}{gate}")
    p = status["proposals"]
    lines += ["", f"## 3 提案（待签 {p['pending']} 条）"]
    for r in p["signed_not_done"]:
        answered = str(r.get("answered_at"))[:10]
        lines.append(f"  已签未执行：{r['id']} {r.get('title', '')}（{answered} 答）"
                     f" → 做完记 uv run nutmeg inbox done {r['id']} --result …")
    for r in p["due_soon"]:
        default = "做" if r.get("default") == "sign" else "不做"
        lines.append(f"  {str(r['deadline'])[:10]} 到期·默认{default}："
                     f"{r['id']} {r.get('title', '')}")
    if not (p["signed_not_done"] or p["due_soon"]):
        lines.append(f"  没有已签未执行的；{DUE_SOON_DAYS} 天内没有到期的")
    if status["corrections_open"]:
        oldest = min(str(r.get("at") or "") for r in status["corrections_open"])[:10]
        lines.append(f"  纠正账：{len(status['corrections_open'])} 条已确认·待回写"
                     f"（最早 {oldest}） → uv run nutmeg correction list")
    e = status["experiments"]
    lines += ["", "## 4–8 预筛、登记、展示、判决、进 SOP"]
    if status["trials_unrevealed"]:
        lines.append(f"  预筛试验账：{status['trials_unrevealed']} 条开发段过门、留出段未揭")
    for x in e["exits"]:
        lines.append(f"  判了而出口没人处理：{x['exp']} 判 {x['verdict']} → "
                     f"登记出口 `{x['action']}`（改规则走 RULEBOOK 治理，Jun 签）")
    for x in e["falsified_columns"]:
        lines.append(f"  已证伪仍挂着分析包列：{x['exp']} →「{'」「'.join(x['columns'])}」"
                     "（留不留由 Jun 定）")
    for x in e.get("kept_columns") or []:
        lines.append(f"  已证伪、Jun 定了留的分析包列：{x['exp']} →「{'」「'.join(x['columns'])}」"
                     "（Jun 2026-12-22 定了留，标「已证伪，仅供选场参考」；不再催）")
    for x in e["unreachable"]:
        need = f"按现速还要 {x['weeks_needed']} 周" if x["weeks_needed"] else "近四周没有入样"
        lines.append(f"  到期前到不了样本量：{x['exp']} n={x['n']}/{x['n_min']}，"
                     f"每周约 {x['per_week']} 个，{need}，到期 {x['expiry']}")
    for err in e["errors"]:
        lines.append(f"  ⚠️{err}")
    if not (e["exits"] or e["falsified_columns"] or e["unreachable"] or e["errors"]
            or status["trials_unrevealed"]):
        lines.append("  没有卡住的")
    return "\n".join(lines)
