# ruff: noqa: E501  （口径与说明一行一句，不折行）
"""相似案例卡（2026-12-30 协调会话定；27001 试跑一期全是「不动」，Jun 2026-12-31「补材料后再试」＝cc2）。
**只记分，不进终审、不进票，不给终审会话看。**

五步，前两步不碰赛果：
1. `pack`（零模型）：代码粗筛——同价格档、同赛事类型、热门同主客、热门价差 ≤3pp，按价差取最近的 `POOL` 场；每场一段赛前文字。
2. `pick`（模型）：只读赛前文字挑最像的，最多 5 场，写像在哪、不像在哪，每场存成 `pick-<场>.json`，只写一次。没有够像的就一场不挑，照样封存。
3. `reveal`（模型）：全部挑完、存好之后，才翻那几场的赛果、赛后过程（`case_process.py`，缺的写缺）和当时的判读，写事前结论（加强热门 / 削弱热门 / 不动），存 `call-<场>.json`，只写一次。一场没挑的记「不动」、标 `no_case`，不起会话。
4. `show`：列花费、每场动没动、文件在哪。
5. `score`：开奖后对这一期出读数，只读官方彩果和封存的卡，不写盘、不进复盘账。

**27003 起只走 `lean`（前瞻实验 F39，口径见 `nutmeg/decision/case_lean.py`）**：一条命令做完粗筛、挑、封存、翻结果、指一面。没登记、不到售日 17:15
那一档价、停售后都不开跑；额度闸拦住就按固定理由放行并留档；会话失败的场当场封成记缺，不补、不重试。1、2、3 步的旧命令从 27003 起不接。

- **候选库只用北京时间 2026-12-22 及以前开踢的场**（12-23 起是不碰段）：晚于这天的行在解析之前就按开球日跳过，赛果不读。
- **防漏赛果**：候选里去掉和目标场有同一支球队的场，同一支队在候选里只出现一次（后一场的研究会写前一场的比分）；认队按球队编号（`Teams`），
  编号认不出的写法，一个是另一个的开头就当同一队，宁可多排；
  模型无工具、不联网，自己记得赛果的要写进 `known`。这几条挡不住全部，所以只能往后考，不能拿旧期回看。
- **花费**：每次调用记进 `spend.jsonl`；已花＋单次上限超过总上限就停（挑这一步只许用七成，停了可以用 `--only` 把已挑的几场翻完）。单次上限由会话自己执行，可能略微超一点，读不到花费按单次上限算。
- 提示改了就换 `VERSION`；旧版本挑到一半的期不接着做，封存过的不重跑。
- 文件都在 `<数据目录>/case-cards/<期>/`，不在足彩目录，终审和分析包都不读这里。停售后不再写。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.case_process import Processes  # noqa: E402
from nutmeg.decision import case_lean as cl  # noqa: E402
from nutmeg.decision.bj_time import BJ, parse_bj  # noqa: E402
from nutmeg.decision.draft_d0 import _link_exclusive  # noqa: E402
from nutmeg.decision.files import read_json  # noqa: E402
from nutmeg.decision.identity import norm_team  # noqa: E402
from nutmeg.decision.s1_library import _view, band_of  # noqa: E402
from nutmeg.decision.s1_situations import FACES, competition_kind, view_from_live  # noqa: E402

VERSION = "cc2"
CUTOFF = "2026-12-23"
GAP, POOL, MIN_POOL = 0.03, 24, 5
MODEL, EFFORT = "claude-opus-5-6", "medium"        # Fable 单次底价约 $0.35，一期 28 次会撞总上限
CAP_USD, CALL_USD, TIMEOUT = 10.0, 0.8, 900
GATE_PCT = 85
PICK_SHARE = 0.7        # 挑这一步最多用掉总上限的七成，留钱写结论
CALLS = {"stronger": "加强热门", "weaker": "削弱热门", "none": "不动"}
SIDE = {"3": "主胜", "1": "平", "0": "客胜"}
_KICK = re.compile(r'"kickoff": ?"(\d{4}-\d\d-\d\d)')

PICK_PROMPT = """你在给一场还没踢的足球赛找「局面像」的旧比赛。输入是 JSON：target 是这一场，candidates 是代码按价格粗筛出来的旧比赛，都只有赛前写的文字。

挑和 target 局面最像的，最多 5 场；没有够像的就一场都不挑。看的是处境：谁有压力、谁刚经历了什么、缺的人动不动得了打法、赛程和轮换、大家怎么说而价格怎么走。
- 价格相近不算像，候选本来就都相近。球队名气、联赛相同也不算。
- 每场写 alike（像在哪）和 unlike（不像在哪），各一两句，要点出两边文字里的具体事实。说不出具体事实就不要挑。
- 不许猜、也不许写任何一场旧比赛的结果。你如果本来就记得某场候选的结果，把它的 id 写进 known，并且不要挑它。
- 宁缺毋滥：勉强的不要挑，只挑一两场也行。一场都不挑时 picks 留空，在 note 里写清楚差在哪。
只按给定格式回 JSON，中文。"""

CALL_PROMPT = """一场还没踢的足球赛（target），和几场事先挑好的相似旧比赛（cases）。旧比赛现在带上了赛果、赛后过程（process：进球时刻和方式、红牌、xG、射门，比分类都是主队在前）和当时的判读。挑选在看到赛果之前就定死了，不能换。

写一个事前结论 call：
- stronger：这几场让你觉得 target 的热门比市场价更可靠。
- weaker：这几场让你觉得 target 的热门比市场价更不可靠。
- none：没有理由动。

规矩：
- 三五场的胜负比例本身不是理由。只有当旧比赛里出现了一个说得清的过程（为什么赢、为什么翻），而且 target 具备同样的条件，才写 stronger 或 weaker。
- 过程只看 process 里写了的。missing 列的是没有材料的项，不许凭记忆补，也不许当成没发生；goals 是空列表才是没进球。进球方式写「方式没写」就是不知道。
- 市场价多半已经把公开消息算进去了。说不出市场漏了什么，就写 none。
- why 两三句：哪几场、什么过程、target 哪里一样、哪里可能不一样。
- wrong_if 一句：出现什么情况说明这个结论错了。
只按给定格式回 JSON，中文。"""

_TEXT = {"type": "string"}
PICK_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["picks", "known", "note"], "properties": {
    "picks": {"type": "array", "maxItems": 5, "items": {
        "type": "object", "additionalProperties": False, "required": ["id", "alike", "unlike"],
        "properties": {"id": _TEXT, "alike": _TEXT, "unlike": _TEXT}}},
    "known": {"type": "array", "items": _TEXT}, "note": _TEXT}}
CALL_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["call", "why", "wrong_if"], "properties": {
    "call": {"type": "string", "enum": list(CALLS)}, "why": _TEXT, "wrong_if": _TEXT}}
SHA = hashlib.sha256(f"{PICK_PROMPT}\n{CALL_PROMPT}".encode()).hexdigest()[:12]
LEAN_SHA = hashlib.sha256(f"{PICK_PROMPT}\n{cl.LEAN_PROMPT}".encode()).hexdigest()[:12]


class CaseCardError(RuntimeError):
    pass


class Teams:
    """认队：球队编号（种子别名表、俱乐部与国家队别名表）；编号认不出的写法按「一个是另一个的开头」兜底，宁可多排。"""

    def __init__(self):
        from nutmeg.decision.team_load import default_resolver

        self.key = default_resolver()

    def same(self, a: str, b: str) -> bool:
        ka, kb = self.key(a), self.key(b)
        if ka and kb:
            return ka == kb
        a, b = norm_team(a), norm_team(b)
        return bool(a and b) and (a.startswith(b) or b.startswith(a))


# —— 第 1 步：粗筛（不碰赛果） ——————————————————————————————————————————

def rows_before(samples: Path, cutoff: str = CUTOFF) -> list[dict]:
    """有赛前研究、开球早于 `cutoff` 的行。开球日先在原文里认，晚的整行不解析。"""
    out = []
    with Path(samples).open(encoding="utf-8") as fh:
        for line in fh:
            m = _KICK.search(line)
            if not m or m.group(1) >= cutoff:
                continue
            row = json.loads(line)
            if (row.get("kickoff") or "9")[:10] < cutoff and (row.get("research") or {}).get("prospective") is True:
                out.append(row)
    return out


def _clip(x, n: int) -> str | None:
    if isinstance(x, dict):
        x = " ".join(str(x[k]) for k in ("date", "competition", "note", "detail") if x.get(k))
    s = re.sub(r"https?://\S+", "", str(x or "")).strip()
    return s[:n] + ("…" if len(s) > n else "") if s else None


def text_of(raw: dict) -> dict:
    """一份研究原件 → 给模型看的赛前文字。只取赛前写的几栏，缺的不写。"""
    sch = raw.get("schedule") if isinstance(raw.get("schedule"), dict) else {}
    hole = raw.get("hole_location") if isinstance(raw.get("hole_location"), dict) else {}
    out = {"summary": _clip(raw.get("summary"), 360), "hole": _clip(hole.get("detail"), 140)}
    for side, zh in (("home", "主队"), ("away", "客队")):
        s = sch.get(side) if isinstance(sch.get(side), dict) else {}
        prev = s.get("last") or sch.get(f"{side}_last") or sch.get(f"{side}_prev") or s.get("prev")
        want = s.get("motivation") or sch.get(f"{side}_motivation")
        out |= {f"{zh}上一场": _clip(prev, 90), f"{zh}战意": _clip(want, 90)}
    return {k: v for k, v in out.items() if v}


def _raw(row: dict, data_dir: Path) -> dict | None:
    src = row["research"].get("src")
    for s in [src] if isinstance(src, str) else src or []:
        for base in (Path(data_dir), Path(data_dir).parent):
            for name in (str(s), str(s).split(":")[0]):
                if (base / name).is_file():
                    return read_json(base / name, None)
    return None


def _price(fair: dict) -> dict:
    return {SIDE[f]: round(100 * fair[f], 1) for f in FACES}


def candidates(target, teams: set[str], library: list[tuple[dict, object]], data_dir: Path, who: Teams) -> list[dict]:
    """粗筛 → [{id, key, home, away, …, text}]，按热门价差从小到大。`library`：(样本行, 视图)。"""
    kind, band = competition_kind(target.competition), band_of(target)
    p = target.fair_c[target.fav]
    near = sorted(((abs(v.fair_c[v.fav] - p), str(row["key"]), row, v) for row, v in library
                   if v.fav == target.fav and band_of(v) == band and competition_kind(v.competition) == kind
                   and abs(v.fair_c[v.fav] - p) <= GAP), key=lambda x: x[:2])
    out, used = [], set(teams)
    for _, key, row, v in near:
        two = {row.get("home") or "", row.get("away") or ""}
        if len(out) >= POOL or any(who.same(a, b) for a in two for b in used):
            continue
        raw = _raw(row, data_dir)
        text = text_of(raw) if raw else {}
        if not text.get("summary"):
            continue
        used |= two
        out.append({"id": f"C{len(out) + 1}", "key": key, "day": v.day, "home": row.get("home"), "away": row.get("away"),
                    "competition": v.competition, "price": _price(v.fair), "text": text})
    return out


def pack(data_dir: Path, issue: str, samples: Path) -> dict:
    """→ {issue, matches: {场: {target, candidates}}, missing: {场: 原因}}。候选只有赛前文字，没有赛果。"""
    from nutmeg.decision.fact_check import issue_research_by_no

    zdir = Path(data_dir) / "zucai"
    doc = read_json(zdir / f"{issue}-issue.json", {}) or {}
    legs = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
    if not doc.get("matches"):
        raise CaseCardError(f"没有 {issue}-issue.json")
    studies = issue_research_by_no(Path(data_dir), issue, doc)
    library = [(row, v) for row in rows_before(samples) if (v := _view(row, {})) is not None]
    out, missing, who, names = {}, {}, Teams(), []
    for m in doc["matches"]:
        no = str(m.get("match_no"))
        names += [n for n in (m.get("home_team"), m.get("away_team")) if n and not who.key(n)]
        path = studies.get(int(no))
        raw = read_json(path, None) if path else None
        if not raw:
            missing[no] = "还没有赛前研究"
            continue
        v = view_from_live(key=f"{issue}-{no}", kickoff=m.get("kickoff_bj"), fair=(legs.get(no) or {}).get("fair"),
                           price_src="legs-base", competition=m.get("competition"), research_raw=None, load_row=None)
        if v is None:
            missing[no] = "没价"
            continue
        if v.fav == "1":
            missing[no] = "平局最大，没有热门"
            continue
        got = candidates(v, {m.get("home_team"), m.get("away_team")}, library, data_dir, who)
        if len(got) < MIN_POOL:
            missing[no] = f"粗筛只剩 {len(got)} 场，不够挑"
            continue
        out[no] = {"target": {"no": no, "home": m.get("home_team"), "away": m.get("away_team"), "competition": m.get("competition"),
                              "favourite": m.get("home_team") if v.fav == "3" else m.get("away_team"), "fav_face": v.fav,
                              "price": _price(v.fair), "text": text_of(raw)}, "candidates": got}
    return {"issue": issue, "version": VERSION, "prompt_sha": SHA, "library": len(library), "unresolved": names, "matches": out, "missing": missing}


# —— 调用与花费 ————————————————————————————————————————————————————

def folder(data_dir: Path, issue: str) -> Path:
    return Path(data_dir) / "case-cards" / issue


def spent(out: Path) -> float:
    path = out / "spend.jsonl"
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if path.exists() else []
    return sum(CALL_USD if r.get("cost_usd") is None else float(r["cost_usd"]) for r in rows)


def ask(out: Path, step: str, no: str, prompt: str, body: dict, schema: dict, call: Callable, cap: float) -> tuple[dict, dict]:
    """起一次会话 → (回复, 账)。到花费上限、会话失败 → `CaseCardError`；已封存的不动，再跑从断的那场接着做。"""
    if (was := spent(out)) + CALL_USD > cap + 1e-9:
        raise CaseCardError(f"花费到线：已花 ${was:.2f}，再起一次可能超过 ${cap:.2f}，停")
    got = call(prompt, json.dumps(body, ensure_ascii=False), model=MODEL, schema=schema, budget_usd=CALL_USD,
               timeout=TIMEOUT, effort=EFFORT)
    bill = {"at": datetime.now(BJ).isoformat(timespec="seconds"), "step": step, "no": no, "failure": got.failure,
            **{k: got.meta.get(k) for k in ("model", "cost_usd", "duration_s", "input_tokens", "cache_read_input_tokens",
                                            "cache_creation_input_tokens", "output_tokens")}}
    with (out / "spend.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(bill, ensure_ascii=False) + "\n")
    if got.failure is not None:
        raise CaseCardError(f"场 {no} 会话失败：{got.failure} {got.detail[-160:]}")
    return json.loads(got.text), bill


def gate(usage: dict[str, int]) -> tuple[bool, str]:
    """(能不能起, 说明)：任一条每周额度到 `GATE_PCT` 就不起，读不到也不起。"""
    week = [pct for label, pct in usage.items() if "week" in label.lower()]
    if not week:
        return False, "读不到每周额度，不起"
    return max(week) < GATE_PCT, f"每周额度最高 {max(week)}%（到 {GATE_PCT}% 不起）"


def pass_gate(data_dir: Path, issue: str, *, now: datetime, step: str, only: str, reason: str, usage: dict[str, int], why: str) -> str:
    """单次放行额度闸：只对这一条命令生效，理由和当时的额度追加进 `gate-pass.jsonl`。闸本身不变。"""
    if not reason.strip():
        raise CaseCardError("放行要写理由")
    _open(data_dir, issue, now)
    out = folder(data_dir, issue)
    out.mkdir(parents=True, exist_ok=True)
    row = {"at": now.isoformat(timespec="seconds"), "step": step, "only": only, "reason": reason.strip(), "gate": why, "usage": usage}
    with (out / "gate-pass.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return f"额度闸单次放行：{reason.strip()}"


def _seal(path: Path, doc: dict) -> None:
    if not _link_exclusive(path, json.dumps(doc, ensure_ascii=False, indent=1)):
        raise CaseCardError(f"{path.name} 已经存过，不覆盖")


def _old(issue: str) -> None:
    if cl.shows(issue):
        raise CaseCardError(f"{cl.FROM} 起是 {cl.EXP_ID} 的计数期，只走 lean")


def _open(data_dir: Path, issue: str, now: datetime) -> None:
    closes = parse_bj((read_json(Path(data_dir) / "zucai" / f"{issue}-issue.json", {}) or {}).get("sale_deadline"))
    if closes is None or now >= closes:
        raise CaseCardError("停售时刻读不出，或已经停售：不再写")


def _pack_of(out: Path) -> dict:
    doc = read_json(out / "pack.json", None)
    if not doc:
        raise CaseCardError("还没挑，先跑 pick")
    if doc.get("prompt_sha") != SHA:
        raise CaseCardError(f"这一期是 {doc.get('version')}（提示 {doc.get('prompt_sha')}）封存的，现在是 {VERSION}（{SHA}）：不接着做、不覆盖")
    return doc


def _strip(c: dict) -> dict:
    return {k: v for k, v in c.items() if k != "key"}


# —— 第 2 步：挑（封存） ——————————————————————————————————————————————————

def _bad(reply: dict, known: set[str]) -> str | None:
    """挑的场不合格式（场数、重复、不在候选里、挑了自己记得结果的）→ 那几个 id；合格 → None。"""
    ids = [p["id"] for p in reply["picks"]]
    return "、".join(ids) if len(ids) > 5 or len(set(ids)) != len(ids) or set(ids) - known or set(ids) & set(reply["known"]) else None


def pick(data_dir: Path, issue: str, samples: Path, *, call: Callable, now: datetime, cap: float = CAP_USD, only=()) -> list[str]:
    _old(issue)
    _open(data_dir, issue, now)
    out = folder(data_dir, issue)
    out.mkdir(parents=True, exist_ok=True)
    if not (out / "pack.json").exists():
        _seal(out / "pack.json", {**pack(data_dir, issue, samples), "at": now.isoformat(timespec="seconds")})
    doc, lines = _pack_of(out), []
    for no, m in doc["matches"].items():
        path = out / f"pick-{no}.json"
        if path.exists() or only and no not in only:
            continue
        body = {"target": m["target"], "candidates": [_strip(c) for c in m["candidates"]]}
        reply, bill = ask(out, "pick", no, PICK_PROMPT, body, PICK_SCHEMA, call, cap * PICK_SHARE)
        by = {c["id"]: c for c in m["candidates"]}
        ids = [p["id"] for p in reply["picks"]]
        if (bad := _bad(reply, set(by))) is not None:
            lines.append(f"场 {no}：挑的场不合格式（{bad}），这场记缺，不重试")
            _seal(path, {"no": no, "at": bill["at"], "bad": True, "reply": reply})
            continue
        _seal(path, {"no": no, "at": bill["at"], "model": bill["model"], "prompt_sha": SHA, "known": reply["known"], "note": reply["note"],
                     "picks": [{**p, "key": by[p["id"]]["key"]} for p in reply["picks"]]})
        lines.append(f"场 {no}：挑了 {len(ids)} 场，已封存" if ids else f"场 {no}：没找到够像的，已封存")
    return lines


# —— 第 3 步：翻结果、写结论（封存） ————————————————————————————————————————

def _then(row: dict, after: Processes) -> dict:
    """一场旧比赛的赛果、赛后过程和当时的判读。"""
    rs, res = row["research"], row.get("result") or {}
    faces = "".join(f for f in FACES if f in {rs.get("stance_face"), rs.get("stance_cover")})
    return {"opened": SIDE.get(res.get("face"), "缺"), "process": after.of(row),
            "then": {"verdict": rs.get("verdict"), "stance": "三面都留" if rs.get("stance_structure") == "full" else "、".join(SIDE[f] for f in faces) or "缺",
                     "confidence": rs.get("confidence")}}


def reveal(data_dir: Path, issue: str, samples: Path, *, call: Callable, now: datetime, cap: float = CAP_USD, only=()) -> list[str]:
    _old(issue)
    _open(data_dir, issue, now)
    out = folder(data_dir, issue)
    doc = _pack_of(out)
    todo = [no for no in doc["matches"] if not only or no in only]
    if lost := [no for no in todo if not (out / f"pick-{no}.json").exists()]:
        raise CaseCardError(f"场 {'、'.join(lost)} 还没挑完，全部封存以后才翻结果")
    rows, lines, after = {str(r["key"]): r for r in rows_before(samples)}, [], None
    for no in todo:
        path, sealed = out / f"call-{no}.json", read_json(out / f"pick-{no}.json", {})
        if path.exists() or sealed.get("bad"):
            continue
        m = doc["matches"][no]
        fav = m["target"]["fav_face"]
        base = {"no": no, "version": VERSION, "prompt_sha": SHA, "fav_face": fav, "p_fav": m["target"]["price"][SIDE[fav]] / 100,
                "pick_sha": hashlib.sha256((out / f"pick-{no}.json").read_bytes()).hexdigest()[:16]}
        if not sealed["picks"]:
            _seal(path, {**base, "at": datetime.now(BJ).isoformat(timespec="seconds"), "model": None, "call": "none", "no_case": True,
                         "why": f"没找到够像的：{sealed['note']}", "wrong_if": "", "cases": []})
            lines.append(f"场 {no}：不动（没找到够像的），已封存")
            continue
        after = after or Processes(data_dir, CUTOFF)
        by = {c["key"]: c for c in m["candidates"]}
        cases = [{**_strip(by[p["key"]]), "alike": p["alike"], "unlike": p["unlike"], **_then(rows[p["key"]], after)} for p in sealed["picks"]]
        reply, bill = ask(out, "call", no, CALL_PROMPT, {"target": m["target"], "cases": cases}, CALL_SCHEMA, call, cap)
        _seal(path, {**base, "at": bill["at"], "model": bill["model"], "no_case": False, **reply, "cases": cases})
        lines.append(f"场 {no}：{CALLS[reply['call']]}，已封存")
    return lines


# —— F39：一条命令做完，每场指一面 ————————————————————————————————————————

def lean_ready(data_dir: Path, issue: str, now: datetime, *, ledger: Path | None = None) -> dict:
    """开跑前的硬检查，不过就 `CaseCardError`、一个字不写 → {registered_at, price_at}。"""
    from nutmeg.decision import issue_tallies as it

    if not cl.shows(issue):
        raise CaseCardError(f"{cl.EXP_ID} 从 {cl.FROM} 起算，{issue} 不跑")
    if cl.SHA != LEAN_SHA or (cl.MODEL, cl.EFFORT) != (MODEL, EFFORT):
        raise CaseCardError("提示词、模型或力度和登记的不一样：换口径要停掉另登记")
    try:
        signed = cl.registered(data_dir)
    except (ValueError, OSError) as exc:
        raise CaseCardError(str(exc)) from exc
    at = parse_bj(signed)
    _open(data_dir, issue, now)                  # 现在还没停售；登记又早于现在，所以一定是登记后才停售的期
    if at is None or now <= at:
        raise CaseCardError(f"登记时刻 {signed} 不早于现在，不开跑")
    zdir = Path(data_dir) / "zucai"
    built = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("built_at")
    if not cl.priced_in_time(built, now.isoformat(), (read_json(zdir / f"{issue}-issue.json", {}) or {}).get("sale_deadline")):
        raise CaseCardError(f"价是 {built or '缺'} 的，不是售日 17:15 那一档以后的：等备料落盘再跑")
    if cl.progress(it.load(ledger or it.LEDGER))["left"] == 0:
        raise CaseCardError(f"已经满 {cl.READ_AT} 场，只等判一次，不再跑")
    return {"registered_at": signed, "price_at": built}


def _sealed_model(body: Callable[[], dict], no: str) -> dict:
    """一次会话的结果；起不来、失败、回答写坏 → 记缺的那份。不重试。"""
    try:
        return body()
    except (CaseCardError, ValueError, KeyError, TypeError) as exc:
        return {"no": no, "at": datetime.now(BJ).isoformat(timespec="seconds"), "missing": str(exc) if isinstance(exc, CaseCardError) else f"回答写坏了（{type(exc).__name__}：{exc}）"}


def lean(data_dir: Path, issue: str, samples: Path, *, call: Callable, clock: Callable[[], datetime] = lambda: datetime.now(BJ),
         cap: float = CAP_USD, ledger: Path | None = None) -> list[str]:
    """粗筛（冻住价）→ 全部挑完封存 → 翻结果、每场指一面。中途被打断，再跑一次只接没封存的场；封成记缺的不重来。"""
    now = clock()
    ready = lean_ready(data_dir, issue, now, ledger=ledger)
    out = folder(data_dir, issue)
    out.mkdir(parents=True, exist_ok=True)
    kicks = {str(m.get("match_no")): m.get("kickoff_bj") for m in read_json(Path(data_dir) / "zucai" / f"{issue}-issue.json", {})["matches"]}
    if not (out / "pack.json").exists():
        doc = pack(data_dir, issue, samples)
        if lean_ready(data_dir, issue, now, ledger=ledger) != ready:
            raise CaseCardError("粗筛的时候价换了一份，再跑一次")
        _seal(out / "pack.json", {**doc, "version": cl.VERSION, "prompt_sha": LEAN_SHA, "model": MODEL, "effort": EFFORT, "cutoff": CUTOFF, **ready,
                                  "at": now.isoformat(timespec="seconds")})
    doc, lines = read_json(out / "pack.json", {}), []
    if doc.get("prompt_sha") != LEAN_SHA:
        raise CaseCardError(f"这一期是 {doc.get('version')} 封存的，不接着做、不覆盖")

    def asked(step: str, no: str, prompt: str, body: dict, schema: dict, limit: float) -> tuple[dict, dict]:
        _open(data_dir, issue, clock())
        reply, bill = ask(out, step, no, prompt, body, schema, call, limit)
        _open(data_dir, issue, clock())          # 会话跑过了停售：不算
        return reply, bill

    for no, m in doc["matches"].items():
        path, by = out / f"pick-{no}.json", {c["id"]: c for c in m["candidates"]}
        if path.exists():
            continue

        def picked(no=no, m=m, by=by) -> dict:
            reply, bill = asked("pick", no, PICK_PROMPT, {"target": m["target"], "candidates": [_strip(c) for c in m["candidates"]]}, PICK_SCHEMA,
                                cap * PICK_SHARE)
            got = {"no": no, "at": bill["at"], "model": bill["model"], "prompt_sha": LEAN_SHA, "known": reply["known"], "note": reply["note"]}
            if (bad := _bad(reply, set(by))) is not None:
                return {**got, "missing": f"挑的场不合格式（{bad}）", "reply": reply}
            if not reply["picks"]:
                return {**got, "missing": f"没找到够像的：{reply['note']}"}
            return {**got, "picks": [{**p, "key": by[p["id"]]["key"]} for p in reply["picks"]]}

        _seal(path, _sealed_model(picked, no))
    rows, after = {str(r["key"]): r for r in rows_before(samples)}, None
    for no, m in doc["matches"].items():
        path, sealed = out / f"call-{no}.json", read_json(out / f"pick-{no}.json", {})
        if path.exists():
            continue
        if sealed.get("missing"):
            lines.append(f"场 {no}：缺，{sealed['missing']}")
            continue
        after = after or Processes(data_dir, CUTOFF)
        by = {c["key"]: c for c in m["candidates"]}
        cases = [{**_strip(by[p["key"]]), "alike": p["alike"], "unlike": p["unlike"], **_then(rows[p["key"]], after)} for p in sealed["picks"]]

        def leaned(no=no, m=m, cases=cases) -> dict:
            reply, bill = asked("lean", no, cl.LEAN_PROMPT, {"target": m["target"], "cases": cases}, cl.LEAN_SCHEMA, cap)
            return {**cl.card(m["target"], reply, cases, kickoff=kicks[no], sealed_at=bill["at"]), "model": bill["model"], "cases": cases,
                    "pick_sha": hashlib.sha256((out / f"pick-{no}.json").read_bytes()).hexdigest()[:16]}

        got = _sealed_model(leaned, no)
        _seal(path, got)
        lines.append(f"场 {no}：缺，{got['missing']}" if got.get("missing") else f"场 {no}：指{cl.ZH[got['lean_face']]}，把握{got['sure']}，已封存")
    return lines


def score(calls: list[dict], opened: dict[str, str]) -> dict:
    """记分口径（试跑这一期不读数）：只数动了的场，加强＝热门开出 − 市场价，削弱反号。"""
    sign = {"stronger": 1, "weaker": -1}
    got = [(sign[c["call"]] * ((opened[c["no"]] == c["fav_face"]) - c["p_fav"]), c["p_fav"]) for c in calls
           if c["call"] in sign and opened.get(c["no"]) in FACES]
    return {"n": len(got), "net": sum(x for x, _ in got), "variance": sum(p * (1 - p) for _, p in got)}


def score_lines(data_dir: Path, issue: str) -> list[str]:
    """开奖后的一期读数，只读。旧版本的卡也能读，版本写在第一行。"""
    out, zdir = folder(data_dir, issue), Path(data_dir) / "zucai"
    doc = read_json(out / "pack.json", None)
    if not doc:
        raise CaseCardError(f"{issue}：没有封存的卡")
    draw = str((read_json(zdir / "official-results.json", {}) or {}).get(issue) or "").split()
    if len(draw) != 14:
        raise CaseCardError(f"{issue}：还没有官方彩果，不出读数")
    if doc.get("version") == cl.VERSION:
        return cl.retro_lines(data_dir, issue, read_json(zdir / f"{issue}-closing-odds.json", {}) or {}, draw,
                              sale_deadline=(read_json(zdir / f"{issue}-issue.json", {}) or {}).get("sale_deadline"))
    opened = {str(i): f for i, f in enumerate(draw, 1)}
    calls = [c for no in doc["matches"] if (c := read_json(out / f"call-{no}.json", None))]
    lines = [f"{issue} 相似案例卡读数（{doc['version']}，提示 {doc['prompt_sha']}；只记分，不进票）",
             f"封存 {len(calls)} 场，没有卡 {14 - len(calls)} 场；其中没找到够像的 {sum(bool(c.get('no_case')) for c in calls)} 场"]
    for c in calls:
        if c["call"] == "none":
            continue
        face = opened[c["no"]]
        res = "作废，不计" if face not in FACES else f"开{SIDE[face]}，{100 * score([c], opened)['net']:+.1f}"
        lines.append(f"  场 {c['no']} {CALLS[c['call']]}（热门{SIDE[c['fav_face']]} {100 * c['p_fav']:.1f}%）：{res}")
    got = score(calls, opened)
    if not got["n"]:
        return [*lines, "动了 0 场（能计的），这一期没有读数。"]
    mean, half = 100 * got["net"] / got["n"], 196 * got["variance"] ** 0.5 / got["n"]
    return [*lines, f"动了 {got['n']} 场（能计的），平均每场 {mean:+.1f} 个点，95% 区间 [{mean - half:+.1f}, {mean + half:+.1f}]。"
                    "正数＝往卡说的方向动比照价好；一期场数太少，不能说明有没有用。"]


def show(data_dir: Path, issue: str) -> list[str]:
    out = folder(data_dir, issue)
    doc = read_json(out / "pack.json", None)
    if not doc:
        return [f"{issue}：还没跑"]
    lines, moved = [f"{issue}：{len(doc['matches'])} 场进包，缺 {len(doc['missing'])} 场；已花 ${spent(out):.2f}；文件在 case-cards/{issue}/"], 0
    if doc.get("version") == cl.VERSION:
        for no, m in doc["matches"].items():
            p, c = read_json(out / f"pick-{no}.json", {}) or {}, read_json(out / f"call-{no}.json", {}) or {}
            lack = c.get("missing") or p.get("missing")
            state = f"缺，{lack}" if lack else f"指{cl.ZH[c['lean_face']]}，把握{c['sure']}｜{c['why']}" if c else "没跑完"
            lines.append(f"  场 {no} {m['target']['home']}-{m['target']['away']}：{state}")
        return [*lines, *(f"  场 {no} 缺：{why}" for no, why in doc["missing"].items())]
    for no, m in doc["matches"].items():
        p, c = read_json(out / f"pick-{no}.json", {}) or {}, read_json(out / f"call-{no}.json", {}) or {}
        moved += c.get("call") in ("stronger", "weaker")
        state = CALLS[c["call"]] + "｜" + c["why"] if c else "挑的场不合格式" if p.get("bad") else "已挑，没翻结果" if p else "没挑"
        lines.append(f"  场 {no} {m['target']['home']}-{m['target']['away']}：候选 {len(m['candidates'])}，挑 {len(p.get('picks') or [])}｜{state}")
    return [*lines, *(f"  场 {no} 缺：{why}" for no, why in doc["missing"].items()), f"动了 {moved} 场。"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="相似案例卡（只记分，不进终审、不进票）")
    ap.add_argument("step", choices=("lean", "pack", "pick", "reveal", "show", "score"))
    ap.add_argument("--issue", required=True)
    ap.add_argument("--data-dir", type=Path, default=Path(".nutmeg-data"))
    ap.add_argument("--samples", type=Path, default=Path("experiments/decision-samples-v1.jsonl"))
    ap.add_argument("--cap-usd", type=float, default=CAP_USD)
    ap.add_argument("--only", default="", help="只做这几场，逗号隔开")
    ap.add_argument("--confirm-usd", action="store_true", help="lean / pick / reveal 会花钱，不加这个不起会话")
    ap.add_argument("--gate-pass", metavar="理由", help="额度闸不让起时，只放行这一次；理由写进这一期的 gate-pass.jsonl")
    a = ap.parse_args(argv)
    try:
        if a.step == "show":
            print("\n".join(show(a.data_dir, a.issue)))
            return 0
        if a.step == "score":
            print("\n".join(score_lines(a.data_dir, a.issue)))
            return 0
        if a.step == "pack":            # 只看，不写盘
            doc = pack(a.data_dir, a.issue, a.samples)
            for no, m in doc["matches"].items():
                size = len(json.dumps({"target": m["target"], "candidates": [_strip(c) for c in m["candidates"]]}, ensure_ascii=False))
                print(f"场 {no} {m['target']['home']}-{m['target']['away']}：候选 {len(m['candidates'])} 场，材料 {size:,} 字")
            print("\n".join(f"场 {no} 缺：{why}" for no, why in doc["missing"].items()) or "没有缺的场")
            print(f"认不出编号、按写法兜底的队：{'、'.join(doc['unresolved']) or '没有'}")
            print(f"底库 {doc['library']} 场（{CUTOFF} 以前开踢）；最多起 {2 * len(doc['matches'])} 次会话，总上限 ${a.cap_usd:.2f}")
            return 0
        if not a.confirm_usd:
            print("这一步会调用模型花钱，加 --confirm-usd 才跑")
            return 2
        if a.cap_usd > CAP_USD:
            print(f"总上限最多 ${CAP_USD:.2f}")
            return 2
        from nutmeg.decision.claude_models import run_claude_closed
        from nutmeg.decision.jczq_final_runner import _usage
        from nutmeg.decision.team_profile_research import read_usage

        if a.step == "lean":
            if a.only or a.gate_pass is not None:
                print("lean 一律跑整期，放行理由是写死的：不收 --only、--gate-pass")
                return 2
            lean_ready(a.data_dir, a.issue, datetime.now(BJ))       # 不过就停，连额度都不用查
        usage = _usage(read_usage)[0]
        ok, why = gate(usage)
        print(why)
        if a.step == "lean":
            if not ok:
                print(pass_gate(a.data_dir, a.issue, now=datetime.now(BJ), step="lean", only="", reason=cl.PASS_REASON, usage=usage, why=why))
            print("\n".join(lean(a.data_dir, a.issue, a.samples, call=run_claude_closed, cap=a.cap_usd)) or "没有要做的场")
            print(f"已花 ${spent(folder(a.data_dir, a.issue)):.2f}")
            return 0
        if not ok:
            if a.gate_pass is None:
                return 1
            print(pass_gate(a.data_dir, a.issue, now=datetime.now(BJ), step=a.step, only=a.only, reason=a.gate_pass, usage=usage, why=why))
        step = pick if a.step == "pick" else reveal
        only = tuple(x.strip() for x in a.only.split(",") if x.strip())
        print("\n".join(step(a.data_dir, a.issue, a.samples, call=run_claude_closed, now=datetime.now(BJ), cap=a.cap_usd, only=only)) or "没有要做的场")
        print(f"已花 ${spent(folder(a.data_dir, a.issue)):.2f}")
        return 0
    except CaseCardError as exc:
        print(f"停：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
