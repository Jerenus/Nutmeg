"""预筛批量提名（类 Super-agent S5.3，2026-11-17 计划；族口径以 Jun 签的提案 P-a6e20cec 为准）。

每周从入库目录（`experiments/prescreen/catalog.json`，代码审查 + Jun 冻结）取一批候选因子跑预筛，
只把过**本族** BH 的写进候选清单（展示道）：
- 批量试验自成一族（q=Q_BATCH），不并进手工族（BH 不单调：强 p 会把边缘因子带过门）；
  `rsi register --from-trial` 只认手工账——批量存活者不能登记，登记口径另签；
- 只跑 fd 表（jc 留出段与 arena 封存窗口重叠）；试验行带数据指纹与切分版本，指纹变了拒跑，
  揭示预算不清零；
- 先占位后跑（manifest 先落 status=started，逐个写回），崩溃重跑续同一批；每个候选跑前查预算；
- 诱饵：逐格随机、与面无关的掩码，只算开发段，校准「开发段过门率」（n<200 不下结论）；
- 账在 `<data_dir>/rsi/nominate/`：trials.jsonl、manifest-<周>.json、candidates.json、state.json。

本模块不登记实验、不签提案、不推送：存活者只起草待签提案（`propose_survivors`），签字只能由
Jun 本人在收件箱里答复。不能 `rsi register --from-trial` 批量存活者。
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

import numpy as np

from nutmeg.decision import prescreen as ps
from nutmeg.decision.crowd_trigger import validate
from nutmeg.decision.files import read_json

REPO = Path(__file__).resolve().parents[2]
CATALOG = REPO / "experiments" / "prescreen" / "catalog.json"
TABLE = "fd"
Q_BATCH = 0.05
PER_WEEK = 24
REVEAL_BUDGET = 60
DECOYS = 4
DECOY_RATE = 0.05
DECOY_MIN_N = 200
MAX_LEAVES = 2


class Refused(ValueError):
    pass


def root(data_dir) -> Path:
    return Path(data_dir) / "rsi" / "nominate"


def ledger(data_dir) -> Path:
    return root(data_dir) / "trials.jsonl"


def iso_week(now: datetime) -> str:
    year, week, _ = now.isocalendar()
    return f"{year}-W{week:02d}"


def _write_json(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _leaves(node: dict) -> int:
    """叶子数：all / any / not 逐层数下去（只数顶层 all 会被 any、not 嵌套绕过上限）。"""
    for key in ("all", "any"):
        if key in node:
            return sum(_leaves(kid) for kid in node[key])
    if "not" in node:
        return _leaves(node["not"])
    return 1


def load_catalog(path: Path = CATALOG) -> tuple[list[dict], str]:
    raw = Path(path).read_bytes()
    entries = json.loads(raw)
    seen = set()
    for e in entries:
        if set(e) - {"id", "factor", "direction", "note"} or not e.get("id"):
            raise Refused(f"目录条目字段不对：{e}")
        validate(e["factor"], fields=ps.FIELDS)
        leaves = _leaves(e["factor"])
        if leaves > MAX_LEAVES:
            raise Refused(f"{e['id']} 有 {leaves} 个叶子，上限 {MAX_LEAVES}")
        if e["direction"] not in ("pos", "neg"):
            raise Refused(f"{e['id']} direction 只许 pos/neg")
        if e["id"] in seen:
            raise Refused(f"目录 id 重复：{e['id']}")
        seen.add(e["id"])
    return entries, hashlib.sha256(raw).hexdigest()[:16]


def state(data_dir) -> dict:
    return read_json(root(data_dir) / "state.json", {}) or {}


def _signed_by_jun(data_dir, pid: str) -> bool:
    """提案最近一次答复是 Jun 本人的签/改（不是到期按默认落账）。`--by jun` 只是声明、谁都能打；
    真正的闸是这里——会话代答收件箱已被权限拦下，只有 Jun 本人答得了。"""
    from nutmeg.decision import proposals

    row = next((r for r in proposals.load(data_dir) if r["id"] == pid), None)
    return bool(row) and row.get("verdict") in ("sign", "modify") and row.get("by") == "jun" \
        and not row.get("by_default")


def freeze(data_dir, *, by: str, proposal: str, fingerprint: str, now: datetime,
           catalog_path: Path = CATALOG) -> dict:
    from nutmeg.agent import events

    if by != "jun":
        raise Refused("冻结目录只许 Jun 本人（--by jun）")
    if not _signed_by_jun(data_dir, proposal):
        raise Refused(f"族口径提案 {proposal} 未签（要 Jun 本人答 sign/modify，到期落账不算）")
    entries, sha = load_catalog(catalog_path)
    old = state(data_dir)
    if (old.get("fd_fingerprint") and old["fd_fingerprint"] != fingerprint
            and ps.read_trials(ledger(data_dir))):
        raise Refused("数据指纹与已有批量试验不符：拒绝重新冻结（揭示预算不清零；"
                      "换一个不重叠的留出段要改代码并由 Jun 签）")
    doc = {"catalog_sha": sha, "entries": len(entries), "fd_fingerprint": fingerprint,
           "split_version": ps.SPLIT_VERSION, "frozen_at": now.isoformat(timespec="seconds"),
           "by": by, "proposal": proposal}
    _write_json(root(data_dir) / "state.json", doc)
    events.emit(data_dir, "nominate.freeze", "ops", doc, source="nominate")
    return doc


def decoy_mask(n: int, week: str, i: int) -> np.ndarray:
    """逐格独立、与面无关的随机掩码（同一比率），种子由周与序号定、可复现。"""
    seed = int.from_bytes(hashlib.sha1(f"{week}|{i}".encode()).digest()[:8], "big")
    return np.random.default_rng(seed).random(n) < DECOY_RATE


def revealed_count(rows: list[dict]) -> int:
    return sum(1 for r in rows if r.get("revealed") and not r.get("decoy"))


def batch_family(rows: list[dict]) -> dict:
    latest: dict[str, dict] = {}
    for row in rows:
        if not row.get("decoy"):
            latest[row["hash"]] = row
    shown = [r for r in latest.values() if r.get("revealed") and r.get("holdout")]
    passed = ps.bh([r["holdout"]["p_one"] for r in shown], Q_BATCH)
    survivors = [r for i, r in enumerate(shown) if i in passed
                 and not (r["holdout"]["ci"][0] <= 0 <= r["holdout"]["ci"][1])]
    return {"q": Q_BATCH, "tries": len(latest), "revealed": len(shown),
            "survivors": [{"id": r["id"], "hash": r["hash"], "p_one": r["holdout"]["p_one"],
                           "excess_pp": r["holdout"].get("excess_pp"), "ci": r["holdout"]["ci"]}
                          for r in survivors]}


def decoy_stats(rows: list[dict]) -> dict:
    from nutmeg.agent.workers.packet_stats import wilson

    decoys = [r for r in rows if r.get("decoy")]
    passed = sum(1 for r in decoys if r.get("dev_gate"))
    lo, hi = wilson(passed, len(decoys))
    return {"n": len(decoys), "dev_pass": passed, "ci": [lo, hi],
            "verdict": "n<200 不下结论" if len(decoys) < DECOY_MIN_N else
            ("过门率区间含名义 2.3%" if lo <= 0.023 <= hi else "过门率偏离名义 2.3%，查切分与对照")}


def _append(data_dir, result: dict, *, fingerprint: str, week: str, decoy: bool = False) -> None:
    ps.append_trial(ledger(data_dir), result)
    path = ledger(data_dir)
    lines = path.read_text(encoding="utf-8").splitlines()
    row = json.loads(lines[-1]) | {"fd_fingerprint": fingerprint,
                                   "split_version": ps.SPLIT_VERSION, "batch": week}
    if decoy:
        row |= {"decoy": True, "dev_gate": result.get("dev_gate")}
    lines[-1] = json.dumps(row, ensure_ascii=False)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)                 # 原子替换：写到一半被杀不会截断试验账


def refresh_candidates(data_dir, *, now: datetime) -> dict:
    fam = batch_family(ps.read_trials(ledger(data_dir)))
    doc = fam | {"updated_at": now.isoformat(timespec="seconds"),
                 "note": "展示道候选：批量族 BH 过且留出段区间不含 0；"
                         "不能 rsi register --from-trial"}
    _write_json(root(data_dir) / "candidates.json", doc)
    return doc


def run_batch(data_dir, *, week: str, cells, fingerprint: str, now: datetime,
              dry_run: bool = False, catalog_path: Path = CATALOG,
              manual_ledger: Path = ps.LEDGER) -> dict:
    from nutmeg.agent import events

    entries, sha = load_catalog(catalog_path)
    rows = ps.read_trials(ledger(data_dir))
    tried = {r["hash"] for r in rows} | {r["hash"] for r in ps.read_trials(manual_ledger)}
    picked = [e for e in entries
              if ps.trial_hash(TABLE, e["factor"], e["direction"]) not in tried][:PER_WEEK]
    if dry_run and not (root(data_dir) / f"manifest-{week}.json").exists():
        # 冻结前也能看：只算开发段、不揭留出段、一个字不写（启用第 3 步，Jun 冻结前过目）
        dev = [ps.run(e["factor"], cells, direction=e["direction"], table=TABLE,
                      trial_id=f"dry-{e['id']}", dev_only=True) for e in picked]
        return {"status": "dry_run", "week": week, "frozen": bool(state(data_dir)),
                "catalog_sha": sha,
                "candidates": [{"id": e["id"], "n_dev": d["dev"]["n"], "dev_z": d["dev"]["z"],
                                "dev_gate": d["dev_gate"]}
                               for e, d in zip(picked, dev, strict=True)],
                "skipped_tried": len(entries) - len(picked) if len(picked) < PER_WEEK else 0,
                "reveal_used": revealed_count(rows), "reveal_budget": REVEAL_BUDGET}
    st = state(data_dir)
    if not st:
        raise Refused("目录未冻结：Jun 先跑 nutmeg rsi nominate freeze --by jun --proposal <P-…>")
    if not _signed_by_jun(data_dir, st.get("proposal", "")):
        raise Refused("族口径提案已不在签字状态（Jun 改答成否）：停跑")
    if st["catalog_sha"] != sha:
        raise Refused("目录改过但没重新冻结")
    if st["fd_fingerprint"] != fingerprint:
        raise Refused("数据指纹变了：拒跑（揭示预算不清零）")
    if any(r.get("fd_fingerprint") != fingerprint for r in rows):
        raise Refused("批量账里有别的数据指纹的试验：拒跑")
    mpath = root(data_dir) / f"manifest-{week}.json"
    manifest = read_json(mpath, None)
    if manifest and manifest.get("status") == "done":
        return {"status": "already", "week": week}
    if manifest is not None and dry_run:
        return {"status": "in_progress", "week": week}
    by_id = {e["id"]: e for e in entries}
    if manifest is None:
        manifest = {"week": week, "status": "started",
                    "started_at": now.isoformat(timespec="seconds"),
                    "fingerprint": fingerprint, "catalog_sha": sha,
                    "candidates": [{"id": e["id"], "status": "todo"} for e in picked],
                    "decoys": [{"i": i, "status": "todo"} for i in range(DECOYS)]}
        _write_json(mpath, manifest)
    done_ids = {r["id"] for r in rows}
    for cand in manifest["candidates"]:
        if cand["status"] != "todo":
            continue
        tid = f"nom-{week}-{cand['id']}"
        if tid not in done_ids:
            if revealed_count(ps.read_trials(ledger(data_dir))) >= REVEAL_BUDGET:
                cand["status"] = "skipped_budget"
                _write_json(mpath, manifest)
                continue
            e = by_id[cand["id"]]
            result = ps.run(e["factor"], cells, direction=e["direction"], table=TABLE,
                            trial_id=tid)
            _append(data_dir, result, fingerprint=fingerprint, week=week)
        cand["status"] = "done"
        _write_json(mpath, manifest)
    for decoy in manifest["decoys"]:
        if decoy["status"] != "todo":
            continue
        tid = f"decoy-{week}-{decoy['i']}"
        if tid not in done_ids:
            result = ps.run_mask(decoy_mask(len(cells), week, decoy["i"]), cells, table=TABLE,
                                 trial_id=tid)
            _append(data_dir, result, fingerprint=fingerprint, week=week, decoy=True)
        decoy["status"] = "done"
        _write_json(mpath, manifest)
    manifest |= {"status": "done", "finished_at": now.isoformat(timespec="seconds")}
    _write_json(mpath, manifest)
    cands = refresh_candidates(data_dir, now=now)
    all_rows = ps.read_trials(ledger(data_dir))
    summary = {"week": week, "tried": sum(c["status"] == "done" for c in manifest["candidates"]),
               "skipped_budget": sum(c["status"] == "skipped_budget"
                                     for c in manifest["candidates"]),
               "reveal_used": revealed_count(all_rows), "survivors": len(cands["survivors"])}
    events.emit(data_dir, "nominate.batch.done", "ops", summary, source="nominate",
                dedupe_key=f"nominate:{week}")
    return summary | {"status": "done"}


def status(data_dir) -> dict:
    """只显示登记时实际使用的那一族（批量族）；不显示「去掉批量后的手工 BH」之类的替代族。"""
    rows = ps.read_trials(ledger(data_dir))
    weeks = sorted(p.stem.removeprefix("manifest-") for p in root(data_dir).glob("manifest-*.json"))
    return {"state": state(data_dir), "weeks": weeks, "reveal_used": revealed_count(rows),
            "reveal_budget": REVEAL_BUDGET, "family": batch_family(rows),
            "decoys": decoy_stats(rows)}


def propose_survivors(data_dir, cands: dict, *, now: datetime) -> list[str]:
    """每个存活者至多一条提案（ref＝试验 hash；已有同 ref 的提案——不论状态——就不再建）。"""
    from nutmeg.decision import proposals

    known = {r.get("ref") for r in proposals.load(data_dir)}
    made = []
    for s in cands.get("survivors") or []:
        ref = f"nominate:{s['hash']}"
        if ref in known:
            continue
        entry = s["id"].split("-", 3)[-1]
        made.append(proposals.propose(
            data_dir, title=f"预筛批量存活：{entry}（试验 {s['hash']}）——要不要进展示道列",
            body=(f"批量族 BH（q={Q_BATCH}）过；留出段超额 {s['excess_pp']:+.2f}pp，"
                  f"区间 {s['ci']}，p={s['p_one']}。只能上展示列；"
                  "登记口径未签前不能 --from-trial。"),
            ref=ref, source="nominate", default="stale",
            at=now.isoformat(timespec="seconds")))
    return made
