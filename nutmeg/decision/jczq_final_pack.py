# ruff: noqa: E501  （口径与说明一行一句，不折行）
"""竞彩终审：挑场和打包。包按白名单拼，拼完再查一遍，出现赛果、局面模型输出或第一印象就拒绝起会话。

哪些场（方案第 3、4 节，写死，不按联赛、热门价、好不好判来挑）：
- 当日竞彩板上、开球前有研究、不是足彩同场的场（对号表、样本表、队名核对三道，同 F35）；计数时按最终结果再剔一次。
- 离开球不到 `LEAD`（75 分钟）的不起：会话按 75 分钟留。
- 一次最多 `CAP`（14）场，按开球先后、同一时刻按场次编号；多出来的记「超上限」，留给当天下一次。
- 已写过的不再写。上一次因额度闸没做、或写了但不合契约的，不补；会话本身失败（没有任何输出）、超上限的，下一次再做。
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.decision import jczq_final as jf
from nutmeg.decision.bj_time import BJ, parse_bj
from nutmeg.decision.files import read_json

CAP = 14
LEAD = timedelta(minutes=75)
LOG = "jfinal-runs.jsonl"
FINAL_REASONS = ("额度闸", "字段缺", "写晚了")
"""记过这几种缺因的场，当天后面的会话不再补。"""

RESEARCH_KEYS = ("summary", "confidence", "anchor_side", "anchor_integrity", "hole_location", "license_questions", "death_three_proofs",
                 "directional_flags", "nondirectional_flags", "crash_markers", "precedents", "schedule", "market_snapshot", "stance",
                 "strength_balance", "premise_corrections", "rubric", "captured_at", "model")
LOAD_KEYS = ("captured_at", "home_load", "away_load", "rest_diff", "load_diff_14", "flags", "absences")
MATCH_KEYS = ("code", "home", "away", "competition", "kickoff", "price", "research", "load", "form", "profile", "draw_draft")
PRICE_KEYS = ("fair", "opening", "fav", "dog", "captured_at", "books")
BANNED_KEYS = re.compile(r"^(situ.*|situations?|s1.*|fi|first_impression|predictions?|forward|neighbou?rs|results?|outcomes?|ft|ht|"
                         r"full_time|half_time|final_score|score_90|closing.*|settled.*|pnl|hit|tall(y|ies))$", re.IGNORECASE)
BANNED_TEXT = re.compile(r"\b(?:situ|s1|fi|jfinal|closing_odds)-[^\s\"]*\.json", re.IGNORECASE)


class PackError(ValueError):
    """包里有不该给的东西，或形状不对：整次会话不起。"""


def day_dir(data_dir: Path, day: str) -> Path:
    return Path(data_dir) / "jczq" / "daily" / day


def log_rows(folder: Path) -> list[dict]:
    try:
        lines = (Path(folder) / LOG).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [json.loads(x) for x in lines if x.strip()]


def missed(folder: Path) -> dict[str, str]:
    """{场次: 最近一次记的缺因}（后面写成了的不在里面）。"""
    out: dict[str, str] = {}
    for row in log_rows(folder):
        for code, got in (row.get("matches") or {}).items():
            out[code] = got["reason"] if got["status"] == "缺" else ""
    return {k: v for k, v in out.items() if v}


def _zucai_twins(legs: dict, data_dir: Path, samples: Path) -> set[str]:
    from nutmeg.decision.match_twins import sample_links, zucai_rows

    rows = [{"key": code, "match_id": leg.get("match_id"), "home": leg.get("home_team"), "away": leg.get("away_team"),
             "kickoff": leg.get("kickoff_bj"), "src": ["jczq"]} for code, leg in legs.items()]
    linked = set(sample_links(samples).values())
    return zucai_rows(rows, data_dir=data_dir) | {r["key"] for r in rows if r["match_id"] in linked}


def _written_elsewhere(data_dir: Path, day: str) -> set[str]:
    """前后三天别的目录里已经写过的 match_id（同一场提前上板会挂两天）。"""
    base = datetime.fromisoformat(day)
    out = set()
    for i in (-3, -2, -1, 1, 2, 3):
        for path in day_dir(data_dir, (base + timedelta(days=i)).date().isoformat()).glob("jfinal-[!r]*.json"):
            out.add((read_json(path, {}) or {}).get("match_id"))
    return out


def _price(odds: dict | None) -> dict | None:
    """国际欧赔的比例去水价；没有国际价 → None（不拿体彩价补，同 F35）。"""
    got = (odds or {}).get("match_winner") or {}
    fair = got.get("fair_probability") or {}
    if got.get("independent") is not True or any(not isinstance(fair.get(k), float) for k in jf.SIDE_FACE):
        return None
    raw = got.get("opening_odds") or {}
    opening = None
    if all(isinstance(raw.get(k), int | float) and raw[k] > 1 for k in jf.SIDE_FACE):
        inv = {k: 1 / raw[k] for k in jf.SIDE_FACE}
        opening = {k: round(v / sum(inv.values()), 6) for k, v in inv.items()}
    return {"fair": {k: fair[k] for k in jf.SIDE_FACE}, "opening": opening, "books": got.get("bookmaker_count")}


def select(day: str, *, data_dir: Path, now: datetime, samples: Path, only: tuple[str, ...] = ()) -> dict:
    """当天这一次：{take: [场次…]（开球先后）, missing: {场次: 缺因}, skipped: {场次: 不在范围的原因}}。"""
    folder = day_dir(data_dir, day)
    legs = (read_json(folder / "jczq-legs-base.json", {}) or {}).get("legs") or {}
    odds = read_json(folder / "bold_odds.json", {}) or {}
    before, elsewhere = missed(folder), _written_elsewhere(data_dir, day)
    twins = _zucai_twins(legs, data_dir, samples) if legs else set()
    take, missing, skipped = [], {}, {}
    for code in sorted(legs, key=lambda c: (parse_bj(legs[c]["kickoff_bj"]), c)):
        leg = legs[code]
        kickoff = parse_bj(leg["kickoff_bj"])
        research = read_json(folder / f"research-{code}.json", None)
        at = parse_bj((research or {}).get("captured_at"))
        if only and code not in only:
            continue
        if code in twins:
            skipped[code] = "足彩同场"
        elif jf.final_path(folder, code).exists() or leg.get("match_id") in elsewhere:
            skipped[code] = "已写过"
        elif before.get(code) in FINAL_REASONS:
            skipped[code] = f"上次记缺（{before[code]}），不补"
        elif now >= kickoff:
            skipped[code] = "已开球"
        elif at is None or at > now:
            missing[code] = "没研究"
        elif _price(odds.get(code)) is None:
            missing[code] = "没价"
        elif kickoff - now < LEAD:
            missing[code] = "写晚了"
        elif len(take) >= CAP:
            missing[code] = "超上限"
        else:
            take.append(code)
    return {"take": take, "missing": missing, "skipped": skipped}


def _sha(path: Path) -> str | None:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]
    except OSError:
        return None


def _draft(leg: dict, research: dict, fair: dict) -> dict:
    """平局机器草稿：和足彩同一个函数，不给名次（竞彩逐场判）。"""
    from nutmeg.decision.draw_read import draft

    stance = research.get("stance") or {}
    got = draft({}, {**leg, "research_stance": stance, "rubric": research.get("rubric"),
                     "license_questions": research.get("license_questions")},
                [fair["home"] * 100, fair["draw"] * 100, fair["away"] * 100])
    return {"tier": got["tier"], "reason": got["reason"]}


def build(day: str, codes: list[str], *, data_dir: Path, now: datetime, form: Callable[[dict, str], dict],
          profile: Callable[[str], dict] | None = None) -> tuple[dict, dict[str, dict]]:
    """(给会话的包, {场次: 冻结用的那一份})。`form(leg, fav)` 取近况数；`profile(match_id)` 给画像文字，None＝不给。"""
    folder = day_dir(data_dir, day)
    legs = read_json(folder / "jczq-legs-base.json")["legs"]
    odds, loads = read_json(folder / "bold_odds.json"), (read_json(folder / "team-load.json", {}) or {}).get("rows") or {}
    priced_at = datetime.fromtimestamp((folder / "bold_odds.json").stat().st_mtime, tz=BJ).isoformat(timespec="seconds")
    packed_at = now.astimezone(BJ).isoformat(timespec="seconds")
    matches, frozen = [], {}
    for code in codes:
        leg, research = legs[code], read_json(folder / f"research-{code}.json")
        price = _price(odds[code])
        view = jf.price_view(price["fair"])
        load = loads.get(code) or {}
        load_at = parse_bj(load.get("captured_at"))
        near = form(leg, view["fav"])
        notes = profile(str(leg.get("match_id"))) if profile else {}
        draft = _draft(leg, research, price["fair"])
        matches.append({
            "code": code, "home": leg["home_team"], "away": leg["away_team"], "competition": leg.get("competition"),
            "kickoff": leg["kickoff_bj"],
            "price": {"fair": price["fair"], "opening": price["opening"], "books": price["books"], "captured_at": priced_at,
                      "fav": "主" if view["fav"] == "3" else "客", "dog": "主" if view["dog"] == "3" else "客"},
            "research": {k: research[k] for k in RESEARCH_KEYS if k in research},
            "load": {k: load[k] for k in LOAD_KEYS if k in load} if load_at and load_at <= now else {},
            "form": near, "profile": {k: str(notes.get(k) or "") for k in ("home", "away")}, "draw_draft": draft})
        frozen[code] = {
            "day": day, "code": code, "match_id": leg.get("match_id"), "home": leg["home_team"], "away": leg["away_team"],
            "competition": leg.get("competition"), "kickoff": leg["kickoff_bj"], "packed_at": packed_at,
            "price": {"fair": price["fair"], "opening": price["opening"], "captured_at": priced_at, "src": "国际欧赔比例去水"},
            "draw_draft": draft, "form_missing": near.get("missing") or [],
            "inputs": {"research": _sha(folder / f"research-{code}.json"), "price": _sha(folder / "bold_odds.json"),
                       "load": _sha(folder / "team-load.json"), "board": _sha(folder / "jczq-legs-base.json"),
                       "match": hashlib.sha256(json.dumps(matches[-1], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]}}
    pack = {"day": day, "packed_at": packed_at, "matches": matches}
    check(pack)
    return pack, frozen


def _walk(value, where: str = ""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield f"{where}.{k}", str(k), v
            yield from _walk(v, f"{where}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _walk(v, f"{where}[{i}]")


def check(pack: dict) -> None:
    """拼好的包再查一遍；有问题抛 `PackError`，整次不起会话。"""
    packed = parse_bj(pack.get("packed_at"))
    if set(pack) != {"day", "packed_at", "matches"} or packed is None or not pack["matches"]:
        raise PackError("包的形状不对")
    for m in pack["matches"]:
        code = m.get("code")
        if set(m) != set(MATCH_KEYS) or set(m["price"]) - set(PRICE_KEYS) or set(m["research"]) - set(RESEARCH_KEYS) \
                or set(m["load"]) - set(LOAD_KEYS):
            raise PackError(f"{code} 有白名单以外的格")
        kickoff = parse_bj(m["kickoff"])
        if packed >= kickoff:
            raise PackError(f"{code} 已开球")
        for what, at in (("研究", m["research"].get("captured_at")), ("赛程损耗", m["load"].get("captured_at") or m["research"].get("captured_at"))):
            when = parse_bj(at)
            if when is None or when > packed:
                raise PackError(f"{code} {what}的采集时刻不早于打包")
        for side in ("home", "away"):
            last = ((m["form"].get(side) or {}).get("last"))
            if last and last > packed.astimezone(BJ).date().isoformat():
                raise PackError(f"{code} 近况数含打包以后的比赛")
        for where, key, _ in _walk(m):
            if BANNED_KEYS.match(key):
                raise PackError(f"{code} 出现不许给的格 {where}")
    text = json.dumps(pack, ensure_ascii=False)
    if hit := BANNED_TEXT.search(text):
        raise PackError(f"出现不许给的文件 {hit.group(0)}")
