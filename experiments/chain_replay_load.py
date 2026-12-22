# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""遮挡装载：整条判断链回放里**唯一**能碰生产数据的出票前步骤（只读）。

设计与写死的读法：`docs/superpowers/specs/2026-12-22-chain-masked-replay-design.md`。

- 先判证明档，再开文件：只有 `proven`（截止之前就在、之后没人再写过）的材料才打开；
- 只抄白名单字段。旁车以后多出什么赛后字段，默认进不来；抄完再查一遍赛后键（`assert_masked`）；
- 产物是每期一份 `masked/<期>.json` 加指纹清单 `masked/index.json`。出票那步只认它们，指纹对不上就拒绝。

证明档沿用 `training_pool.py` 的三档；依据另写：`账本`（工作台只追加事件的时刻）强于 `文件时刻`（mtime）。
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import holdout

from nutmeg.decision.bj_time import BJ, parse_bj
from nutmeg.decision.draft_d0 import initial, workbench_versions
from nutmeg.decision.files import write_text_atomic
from nutmeg.decision.final_review import passed

PROVEN, UNPROVEN, LEAKED, MISSING = "proven", "unproven", "leaked", "missing"
FULL, REDUCED = "全链", "缩减链"
ISSUES = [str(i) for i in range(26152, 26189)]
FACE_KEYS = ("home", "draw", "away")
NOS = [str(i) for i in range(1, 15)]

# 旁车赛后改过、但留着停售前副本的期（相对数据目录）。别处的副本用 --snapshot 给。
SNAPSHOTS = {
    "26182": "replay/snapshots/26182-packet.json",
    "26183": "replay/snapshots/26183-packet.json",
    "26185": "replay/snapshots/26185-packet.json",
    "26187": "zucai/26187-tools/final-fable/rulings6/before/26187-packet.json",
}

LEG_KEYS = ("fair", "license_questions", "anchor_integrity")
PATH_KEYS = ("exists", "side", "strength", "routes")
ROW_KEYS = ("no", "tier", "k", "n", "cond", "marks", "flip", "flags")
CONFLICT_KEYS = ("key", "no", "source", "a_face", "b_face", "lean")
RULING_KEYS = ("pick", "by", "superseded_by")
DOUBLE_KEYS = ("ticket", "no", "face", "drop", "second", "second_live", "cut")

# 出现任何一个就拒收。`post`＝系统一样本的赛后半边；`results`＝旁车赛后回写的键。
POST_KEYS = {
    "result", "results", "score", "scores", "ft", "ht", "outcome", "outcomes", "opened", "open",
    "prize", "prizes", "renjiu_prize", "sfc_first", "sfc_second", "stake_amount", "stake_count",
    "payout", "pnl", "draw_date", "void", "void_matches", "closing", "closing_odds", "retro",
    "postmortem", "post", "labels", "hit", "hits", "settled", "settlement",
}


def write_json(path: Path, obj) -> None:
    write_text_atomic(path, json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


class LeakError(RuntimeError):
    """赛后材料进了遮挡包，或遮挡包被动过。"""


def _keys(obj) -> set[str]:
    if isinstance(obj, dict):
        return {str(k) for k in obj} | {k for v in obj.values() for k in _keys(v)}
    if isinstance(obj, list):
        return {k for v in obj for k in _keys(v)}
    return set()


def assert_masked(bundle: dict) -> None:
    leaked = _keys(bundle) & POST_KEYS
    if leaked:
        raise LeakError(f"{bundle.get('issue')}：赛后字段进了遮挡包：{sorted(leaked)}")


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def mtime(path: Path) -> datetime:
    return datetime.fromtimestamp(Path(path).stat().st_mtime, BJ)


def _iso(t: datetime | None) -> str | None:
    return t.isoformat(timespec="seconds") if t else None


def _read(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def check_holdout(data_dir: Path, issue: str) -> None:
    """不碰段的期整期不许进回放。只读赛程里的开球时刻。"""
    meta = _read(Path(data_dir) / "zucai" / f"{issue}-issue.json")
    if holdout.issue_inside(m.get("kickoff_bj") for m in meta.get("matches") or []):
        raise holdout.HoldoutError(f"{issue}：有场次在不碰段里（或开球时刻读不出来），回放不许用")


# —— 截止与证明 ————————————————————————————————————————————————————


def schedule(zdir: Path, issue: str) -> dict:
    """停售、开球 → {deadline, cutoff, doubt}。开球早于停售的场按存疑处理，不参与取最早开球。"""
    meta = _read(zdir / f"{issue}-issue.json")
    deadline = parse_bj(meta.get("sale_deadline"))
    if deadline is None:
        raise ValueError(f"{issue}：没有停售时刻")
    kicks = {str(m["match_no"]): parse_bj(m.get("kickoff_bj")) for m in meta.get("matches") or []}
    doubt = sorted((n for n, k in kicks.items() if k is None or k < deadline), key=int)
    good = [k for n, k in kicks.items() if n not in doubt]
    return {"deadline": deadline, "cutoff": min([deadline, *good]), "doubt": doubt,
            "first_kickoff": min(good) if good else None}


def proof_of(path: Path, cutoff: datetime) -> str:
    """只看文件时刻，不打开文件。"""
    if not path.exists():
        return MISSING
    return PROVEN if mtime(path) < cutoff else UNPROVEN


def peek_late(path: Path, cutoff: datetime) -> str:
    """家底清单专用：截止之后改过的旁车是「证明不了」还是「已知晚于截止 / 带赛后键」。只回档名，不回内容。"""
    doc = _read(path)
    built = parse_bj(doc.get("built_at"))
    late = built is not None and built >= cutoff
    return LEAKED if late or "results" in doc else UNPROVEN


def packet_source(zdir: Path, issue: str, cutoff: datetime,
                  snapshots: dict[str, Path] | None = None) -> tuple[Path | None, str]:
    """能证明早于截止的旁车 → (路径, 「原位」/「副本」)；没有 → (None, "")。"""
    here = zdir / f"{issue}-packet.json"
    if proof_of(here, cutoff) == PROVEN:
        return here, "原位"
    given = (snapshots or {}).get(issue)
    for cand in ([Path(given)] if given else []) + (
            [zdir.parent / SNAPSHOTS[issue]] if issue in SNAPSHOTS else []):
        if proof_of(cand, cutoff) == PROVEN:
            return cand, "副本"
    return None, ""


# —— 初稿 D0：研究齐后的第一版 ——————————————————————————————————————————

_RESEARCH = re.compile(r"([^\"\s/#]*research-[^\"\s/#]+\.json)")


def research_done(data_dir: Path, issue: str, cutoff: datetime) -> tuple[datetime | None, int]:
    """本期研究文件最后落盘时刻（截止之前的）与找到几份。这里只用**文件名和时刻**，不读研究内容。

    文件名从 legs-base 里抄（那份文件即使停售后重写过，文件名也不带赛果信息）。"""
    zdir = data_dir / "zucai"
    names = set(_RESEARCH.findall((zdir / f"{issue}-legs-base.json").read_text(encoding="utf-8")))
    names |= {p.name for p in zdir.glob(f"{issue}-research-m*.json")}
    days = [(cutoff - timedelta(days=d)).strftime("%Y-%m-%d") for d in range(5)]
    times = []
    for name in names:
        places = [zdir / name] + [data_dir / "jczq" / "daily" / d / name for d in days]
        got = [t for p in places if p.exists() and (t := mtime(p)) < cutoff]
        if got:
            times.append(max(got))
    return (max(times) if times else None), len(times)


def d0_version(versions: list[dict], done: datetime | None, cutoff: datetime) -> dict | None:
    """→ {hash, at, approx, sfc, rj}。研究齐后第一版；停售前没有后续版 → 停售前最后一版并标 approx。"""
    ok = [(t, v) for v in versions if (t := parse_bj(v.get("at"))) and t < cutoff
          and initial(v, "renjiu")]
    if not ok:
        return None
    after = [x for x in ok if done is not None and x[0] >= done]
    t, v = after[0] if after else ok[-1]
    sfc = initial(v, "shengfucai")
    return {"hash": v["hash"], "at": _iso(t), "approx": not after,
            "rj": initial(v, "renjiu")["faces"], "sfc": sfc["faces"] if sfc else None}


# —— 抽字段 ————————————————————————————————————————————————————————


def _pick(d: dict | None, keys) -> dict:
    return {k: d[k] for k in keys if isinstance(d, dict) and k in d}


def mask_legs(doc: dict) -> dict[str, dict]:
    out = {}
    for no, leg in (doc.get("legs") or {}).items():
        fair = leg.get("fair") or leg.get("market") or {}
        row = {**_pick(leg, LEG_KEYS), "fair": {k: float(fair[k]) for k in FACE_KEYS}}
        path = (leg.get("strength_balance") or {}).get("underdog_path")
        if isinstance(path, dict):
            row["strength_balance"] = {"underdog_path": _pick(path, PATH_KEYS)}
        out[str(int(no))] = row
    return out


def mask_rows(packet: dict) -> dict[str, dict]:
    out = {}
    for r in packet.get("rows") or []:
        if str(r.get("no", "")).isdigit():
            row = _pick(r, ROW_KEYS)
            c1 = r.get("c1")
            if isinstance(c1, dict) and "q3a" in c1:
                row["c1"] = {"q3a": c1["q3a"]}
            out[str(int(r["no"]))] = row
    return out


def mask_final(final: dict | None) -> dict | None:
    """终审块：只抄面、能不能抓、分歧两面与裁决。长文字一律不进。"""
    if not isinstance(final, dict):
        return None
    rj = final.get("renjiu") or {}
    return {
        "t1": [_pick(r, ("no", "catch")) for r in final.get("t1") or []],
        "t2": [_pick(r, ("no", "jun_read", "face")) for r in final.get("t2") or []],
        "t3": [_pick(r, ("no", "choice")) for r in final.get("t3") or []],
        "conflicts": [_pick(c, CONFLICT_KEYS) for c in final.get("conflicts") or []],
        "rulings": {k: _pick(r, RULING_KEYS) for k, r in (final.get("rulings") or {}).items()},
        "doubles": [_pick(r, DOUBLE_KEYS) for r in final.get("doubles") or []],
        "cut_order": final.get("cut_order") or {},
        "dict_nine": rj.get("dict_nine") or [],
        # 当时的票面只给保真比对和「照当时收单」那一档用，出票的默认路径不读它
        "recorded": {"sfc": (final.get("sfc") or {}).get("faces"),
                     "rj": [t.get("faces") for t in rj.get("tickets") or []]},
    }


def build_bundle(data_dir: Path, issue: str, snapshots: dict[str, Path] | None = None,
                 versions: list[dict] | None = None) -> tuple[dict, dict]:
    """→ (遮挡包, 材料来历)。证明不了的材料连打开都不打开；不碰段的期直接拒绝。"""
    check_holdout(data_dir, issue)
    zdir = Path(data_dir) / "zucai"
    sch = schedule(zdir, issue)
    cutoff = sch["cutoff"]
    legs_path = zdir / f"{issue}-legs-base.json"
    if proof_of(legs_path, cutoff) != PROVEN:
        legs_path = zdir / f"{issue}-draft.json"      # 停售后重写过的期：退停售前的初稿底稿
        if proof_of(legs_path, cutoff) != PROVEN:
            raise LeakError(f"{issue}：没有能证明早于截止的价格")
    legs = mask_legs(_read(legs_path))
    if sorted(legs, key=int) != NOS:
        raise ValueError(f"{issue}：价格不是 14 场")
    done, n_research = research_done(Path(data_dir), issue, cutoff)
    if versions is None:
        versions = workbench_versions(Path(data_dir), issue)
    d0 = d0_version(versions, done, cutoff)
    pk_path, where = packet_source(zdir, issue, cutoff, snapshots)
    packet = _read(pk_path) if pk_path else {}
    bundle = {
        "issue": issue, "cutoff": _iso(cutoff), "doubt": sch["doubt"],
        "level": FULL if pk_path else REDUCED, "legs": legs,
        "rows": mask_rows(packet), "dict_nine": sorted((packet.get("main_shape") or {}).get("faces") or {}, key=int),
        "d0": d0, "final": mask_final(packet.get("final")),
    }
    assert_masked(bundle)

    def src(path: Path, note: str = "") -> dict:
        inside = Path(data_dir).resolve() in path.resolve().parents
        return {"file": str(path.resolve().relative_to(Path(data_dir).resolve())) if inside
                else f"（数据目录外的副本）{path.name}", "sha256": sha256(path), "mtime": _iso(mtime(path)),
                "proof": PROVEN, "basis": "文件时刻", "note": note}

    sources = {"legs": src(legs_path, "" if "legs-base" in legs_path.name else "legs-base 停售后重写过，退停售前底稿"),
               "packet": src(pk_path, where) if pk_path else None,
               "d0": {"file": "工作台账", "hash": d0["hash"], "at": d0["at"], "proof": PROVEN,
                      "basis": "账本", "approx": d0["approx"]} if d0 else None,
               "research": {"last": _iso(done), "n": n_research}}
    return bundle, sources


# —— 落盘与出票侧读取 ——————————————————————————————————————————————————


def write_masked(work: Path, bundles: dict[str, tuple[dict, dict]]) -> Path:
    masked = Path(work) / "masked"
    masked.mkdir(parents=True, exist_ok=True)
    index = {}
    for issue, (bundle, sources) in sorted(bundles.items()):
        path = masked / f"{issue}.json"
        write_json(path, bundle)
        index[issue] = {"sha256": sha256(path), "level": bundle["level"], "sources": sources}
    write_json(masked / "index.json", index)
    return masked


def read_masked(work: Path) -> dict[str, dict]:
    """出票侧唯一的入口：核指纹、再查一遍赛后键。"""
    masked = Path(work) / "masked"
    index = _read(masked / "index.json")
    out = {}
    for issue, meta in index.items():
        path = masked / f"{issue}.json"
        if sha256(path) != meta["sha256"]:
            raise LeakError(f"{issue}：遮挡包和清单的指纹对不上，拒绝出票")
        out[issue] = _read(path)
        assert_masked(out[issue])
    return out


# —— 家底清单 ——————————————————————————————————————————————————————


def inventory(data_dir: Path, issue: str, bundle: dict, sources: dict) -> dict:
    """一期一行：每样材料在不在、哪一档。赛果、收盘价、奖金只报在不在，值不读。"""
    zdir = Path(data_dir) / "zucai"
    sch = schedule(zdir, issue)
    cutoff = sch["cutoff"]
    pk = zdir / f"{issue}-packet.json"
    pk_state = proof_of(pk, cutoff)
    if pk_state == UNPROVEN:
        pk_state = peek_late(pk, cutoff)
    closing = zdir / f"{issue}-closing-odds.json"
    t2 = [r for r in bundle["rows"].values() if r.get("tier") in ("A", "a", "B", "b")]
    return {
        "issue": issue, "deadline": _iso(sch["deadline"]), "first_kickoff": _iso(sch["first_kickoff"]),
        "doubt": sch["doubt"], "level": bundle["level"],
        "legs": sources["legs"], "packet_in_place": pk_state, "packet_used": sources["packet"],
        "d0": sources["d0"], "research": sources["research"],
        "final": PROVEN if bundle["final"] else MISSING,
        "cut_order": bool((bundle["final"] or {}).get("cut_order")),
        "t2_rows": len(t2), "t2_no_k": sum(passed(r) is None for r in t2),
        "closing": "只进计分" if closing.exists() else MISSING,
        "results_prizes": "只进计分",
    }
