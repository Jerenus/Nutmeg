"""英文试跑对照报告（第 ② 块，设计 2026-11-25-research-english-design 4.4 / 5.1）。

把现役的中文研究与试跑通道（`<data-dir>/trials/research-en/`）里的英文研究逐场摆在一起：
收了几份、拒了几份、来源与原句、覆盖缺项、轮数与秒数、几个结论字段两边一不一致。
**只读两边的文件与运行账，不调模型，不往数据目录写任何东西。**

读这份报告先记住一件事：一期 14 场分不出哪种语言判断得更好。它只验流水线能不能用；两边
一致与否只作描述——同一份提示词跑两次本来就会不一样。要回答「哪个更准」得做随机对照。
"""
from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from nutmeg.decision.research_lang import lang_of, script_of
from nutmeg.decision.research_runner import trial_path, trial_root
from nutmeg.decision.research_sources import evidence_sources, source_quotes
from nutmeg.decision.rubric_items import ITEMS

HEADLINE = ("一期 14 场分不出哪种语言判断得更好：本报告只验流水线（校验、来源、覆盖、耗时），"
            "两边一致与否只作描述。")
CORE_FIELDS = ("strength_balance.verdict", "stance.face", "anchor_side",
               "strength_balance.underdog_path.strength")
FIELDS = CORE_FIELDS + tuple(f"rubric.{item_id}" for item_id in ITEMS)
SIDES = ("zh", "en")
SCRIPTS = ("latin", "cjk", "other")
_SOURCE_SUMS = ("urls", "cited", "with_url", "with_quote", "quotes_checked", "quotes_found")
_LEDGER_KEYS = ("num_turns", "seconds", "attempts")


def _load(path: Path) -> dict | None:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def _rejected_of(path: Path) -> Path:
    return path.with_name(path.name.removesuffix(".json") + ".rejected.json")


def _present(path: Path) -> bool:
    return path.exists() or _rejected_of(path).exists()


# —— 要对照哪些场 ——————————————————————————————————————

def _day_slots(data_dir: Path, day: str) -> list[dict]:
    """按日：当天竞彩目录与试跑目录里出现过的场次（收的、拒的都算）。"""
    live_dir = data_dir / "jczq" / "daily" / day
    codes: set[str] = set()
    for base in (live_dir, trial_root(data_dir) / day):
        for path in base.glob("research-*.json"):
            if not path.name.startswith("research-run-"):
                codes.add(path.name.removeprefix("research-").removesuffix(".json")
                          .removesuffix(".rejected"))
    slots = []
    for code in sorted(codes):
        live = live_dir / f"research-{code}.json"
        slots.append({"match": code, "zh": live, "en": trial_path(data_dir, live),
                      "zh_ledger": [(day, code)], "en_ledger": [(day, code)]})
    return slots


def _issue_slots(data_dir: Path, issue: str) -> list[dict]:
    """按期：每场先看本期自己的 `<期>-research-m<N>.json`，对到竞彩板的场再看竞彩目录
    （与 `fact_check.issue_research` 同一定位）。两边各自以实际有文件的那个位置为准。"""
    from nutmeg.decision.zucai_identity import load_channel_map

    zdir = data_dir / "zucai"
    doc = _load(zdir / f"{issue}-issue.json") or {}
    nos = [int(m["match_no"]) for m in doc.get("matches") or []
           if isinstance(m, dict) and m.get("match_no")]
    if not nos:        # 没有期次文档：按两边现有的文件
        found = [*zdir.glob(f"{issue}-research-m*.json"),
                 *(trial_root(data_dir) / issue).glob(f"{issue}-research-m*.json")]
        nos = sorted({int(hit.group(1)) for path in found
                      if (hit := re.search(r"-research-m(\d+)\.", path.name))})
    try:
        deadline = date.fromisoformat(str(doc.get("sale_deadline") or "")[:10])
        days = [(deadline + timedelta(days=offset)).isoformat() for offset in (-1, 0, 1, 2)]
    except ValueError:
        days = []
    mapped = {no: match_id for match_id, no in load_channel_map(zdir, issue).items()}
    board: dict[str, list[tuple[str, str]]] = {}
    for day in days:
        legs = (_load(data_dir / "jczq" / "daily" / day / "jczq-legs-base.json") or {}).get("legs")
        for code, leg in (legs or {}).items():
            if isinstance(leg, dict) and leg.get("match_id"):
                board.setdefault(str(leg["match_id"]), []).append((day, code))
    slots = []
    for no in nos:
        own = zdir / f"{issue}-research-m{no}.json"
        candidates = [(own, [(day, f"足彩{issue}-{no:02d}") for day in days])]
        for day, code in board.get(str(mapped.get(no)), []):
            candidates.append((data_dir / "jczq" / "daily" / day / f"research-{code}.json",
                               [(day, code)]))
        zh, zh_ledger = next((c for c in candidates if _present(c[0])), candidates[-1])
        en_live, en_ledger = next(
            (c for c in candidates if _present(trial_path(data_dir, c[0]))), (zh, zh_ledger))
        slots.append({"match": f"{issue}-{no:02d}", "zh": zh,
                      "en": trial_path(data_dir, en_live),
                      "zh_ledger": zh_ledger, "en_ledger": en_ledger})
    return slots


# —— 一份文件的读数 ————————————————————————————————————

def _sources(research: dict) -> dict:
    """来源账（原件带了就用原件的，含回抓与原句在页核验；否则现算）+ 引文原句的语言分布。"""
    stored = research.get("evidence_sources")
    account = stored if isinstance(stored, dict) and "urls" in stored \
        else evidence_sources(research)
    pairs = source_quotes(research)
    scripts = Counter(script_of(quote) for _, quote in pairs)
    quotes = account.get("quotes") if isinstance(account.get("quotes"), dict) else {}
    return {
        "urls": len(account.get("urls") or []),
        "sites": len(account.get("sites") or []),
        "cited": int(account.get("items_active") or 0) + int(account.get("events") or 0),
        "with_url": (int(account.get("items_with_url") or 0)
                     + int(account.get("events_with_url") or 0)),
        "with_quote": len(pairs),
        "quote_scripts": {script: scripts.get(script, 0) for script in SCRIPTS},
        "quotes_checked": quotes.get("checked"),
        "quotes_found": quotes.get("found"),
    }


def _coverage_gaps(research: dict) -> int | None:
    """覆盖门三条里没过的条数；文件没记 `coverage` → None（不当成 0）。"""
    coverage = research.get("coverage")
    if not isinstance(coverage, dict):
        return None
    return sum(1 for key in ("facts_ok", "counter_searched", "sources_ok")
               if not coverage.get(key))


def _ledger_row(root: Path, keys: list[tuple[str, str]], status: str) -> dict:
    """运行账里这一场落盘（或被拒）的那一行；找不到 → 空。"""
    wanted = "done" if status == "accepted" else "rejected"
    for day, code in keys:
        rows = [row for row in (_load(root / day / f"research-run-{day}.json") or {})
                .get("matches") or []
                if isinstance(row, dict) and row.get("code") == code
                and row.get("status") == wanted]
        if rows:
            return rows[-1]
    return {}


def _side(path: Path, ledger_root: Path, ledger_keys: list) -> tuple[dict, dict | None]:
    research = _load(path)
    rejected = _rejected_of(path)
    status = ("accepted" if research is not None
              else "rejected" if rejected.exists() else "missing")
    row = _ledger_row(ledger_root, ledger_keys, status) if status != "missing" else {}
    view = {"status": status, "path": str(rejected if status == "rejected" else path),
            **{key: row.get(key) for key in _LEDGER_KEYS}}
    if status == "rejected":
        view["error"] = str((_load(rejected) or {}).get("error") or "")[:160]
    if research is not None:
        view.update({"lang": lang_of(research), "sources": _sources(research),
                     "coverage_gaps": _coverage_gaps(research)})
    return view, research


# —— 两边一不一致 ——————————————————————————————————————

def _value(research: dict, field: str) -> str | None:
    if field.startswith("rubric."):
        item = ((research.get("rubric") or {}).get("items") or {}).get(field[7:])
        value = item.get("answer") if isinstance(item, dict) else None
    else:
        value = research
        for key in field.split("."):
            value = value.get(key) if isinstance(value, dict) else None
    return None if value is None or value == "" else str(value)


def _agreement(zh: dict, en: dict) -> dict[str, str]:
    out = {}
    for field in FIELDS:
        a, b = _value(zh, field), _value(en, field)
        out[field] = "missing" if a is None or b is None else "same" if a == b else "different"
    return out


def _sum(values: list) -> int | float | None:
    known = [v for v in values if isinstance(v, int | float)]
    return sum(known) if known else None


def _median(values: list) -> float | None:
    known = [v for v in values if isinstance(v, int | float)]
    return float(statistics.median(known)) if known else None


def build_report(data_dir: Path | str, *, day: str | None = None,
                 issue: str | None = None) -> dict:
    """对照报告（给 `--out` 的 JSON 就是它）。`day` 与 `issue` 给且只给一个。"""
    if bool(day) == bool(issue):
        raise ValueError("day 与 issue 给且只给一个")
    data_dir = Path(data_dir)
    slots = _issue_slots(data_dir, issue) if issue else _day_slots(data_dir, str(day))
    matches = []
    for slot in slots:
        zh, zh_doc = _side(slot["zh"], data_dir / "jczq" / "daily", slot["zh_ledger"])
        en, en_doc = _side(slot["en"], trial_root(data_dir), slot["en_ledger"])
        both = zh_doc is not None and en_doc is not None
        matches.append({"match": slot["match"], "zh": zh, "en": en,
                        "agreement": _agreement(zh_doc, en_doc) if both else None})
    paired = [m for m in matches if m["agreement"] is not None]
    totals: dict = {
        side: dict.fromkeys(("accepted", "rejected", "missing"), 0) for side in SIDES}
    for match in matches:
        for side in SIDES:
            totals[side][match[side]["status"]] += 1
    totals["both"] = len(paired)
    # 以下合计与中位只数两边都有的场——同场才可比
    totals["sources"] = {
        side: {**{key: _sum([m[side]["sources"][key] for m in paired]) for key in _SOURCE_SUMS},
               "quote_scripts": {script: sum(m[side]["sources"]["quote_scripts"][script]
                                             for m in paired) for script in SCRIPTS}}
        for side in SIDES}
    totals["coverage_gaps"] = {
        side: _sum([m[side]["coverage_gaps"] for m in paired]) for side in SIDES}
    totals["medians"] = {
        key: {side: _median([m[side][key] for m in paired]) for side in SIDES}
        for key in ("seconds", "num_turns")}
    totals["medians"]["urls"] = {
        side: _median([m[side]["sources"]["urls"] for m in paired]) for side in SIDES}
    tally = {field: Counter(m["agreement"][field] for m in paired) for field in FIELDS}
    totals["agreement"] = {
        field: {state: tally[field].get(state, 0) for state in ("same", "different", "missing")}
        for field in FIELDS}
    return {"note": HEADLINE, "scope": {"issue": issue} if issue else {"day": day},
            "totals": totals, "matches": matches}


# —— 人读的表 ——————————————————————————————————————————

_STATUS = {"accepted": "收", "rejected": "拒", "missing": "缺"}
_MARK = {"same": "同", "different": "异", "missing": "缺"}


def _show(value) -> str:
    if value is None:
        return "—"
    return f"{value:g}" if isinstance(value, float) else str(value)


def _pair(zh, en) -> str:
    return f"{_show(zh)}/{_show(en)}"


def _row(match: dict) -> str:
    zh, en = match["zh"], match["en"]
    cells = [f"{match['match']:<12}", _pair(_STATUS[zh["status"]], _STATUS[en["status"]])]
    if match["agreement"] is None:
        return "  ".join(cells + [f"轮 {_pair(zh['num_turns'], en['num_turns'])}",
                                  f"秒 {_pair(zh['seconds'], en['seconds'])}"])
    zs, es = zh["sources"], en["sources"]
    scripts = "｜".join("/".join(str(s["quote_scripts"][k]) for k in SCRIPTS) for s in (zs, es))
    rubric = Counter(state for field, state in match["agreement"].items()
                     if field.startswith("rubric."))
    cells += [
        f"URL {_pair(zs['urls'], es['urls'])}",
        f"带原句 {_pair(zs['with_quote'], es['with_quote'])}",
        f"原句拉/中/他 {scripts}",
        f"在页 {_pair(zs['quotes_found'], es['quotes_found'])}",
        f"缺项 {_pair(zh['coverage_gaps'], en['coverage_gaps'])}",
        f"轮 {_pair(zh['num_turns'], en['num_turns'])}",
        f"秒 {_pair(zh['seconds'], en['seconds'])}",
        "天平/面/锚/路径 " + "".join(_MARK[match["agreement"][f]] for f in CORE_FIELDS),
        f"rubric 同{rubric['same']} 异{rubric['different']} 缺{rubric['missing']}",
    ]
    return "  ".join(cells)


def render_report(report: dict) -> str:
    """紧凑的对照表：第一行是那句提醒；每格「中文/英文」。"""
    totals, scope = report["totals"], report["scope"]
    label = f"期 {scope['issue']}" if scope.get("issue") else f"日 {scope['day']}"
    count = {side: " ".join(f"{_STATUS[k]} {totals[side][k]}"
                            for k in ("accepted", "rejected", "missing")) for side in SIDES}
    lines = [
        HEADLINE,
        f"英文试跑对照 {label}：中文（现役）{count['zh']}｜英文（试跑）{count['en']}｜"
        f"两边都有 {totals['both']} 场（每格 中文/英文）",
    ]
    for match in report["matches"]:
        lines.append(_row(match))
        for side, name in (("zh", "中文"), ("en", "英文")):
            if match[side]["status"] == "rejected":
                reason = match[side].get("error") or "（拒收件里没有原因）"
                lines.append(f"    ↳ {name}被拒：{reason}")
    sources, medians = totals["sources"], totals["medians"]

    def both(table: dict, key: str | None = None) -> str:
        return _pair(*(table[side] if key is None else table[side][key] for side in SIDES))

    scripts = "｜".join("/".join(str(sources[side]["quote_scripts"][k]) for k in SCRIPTS)
                        for side in SIDES)
    lines.append(
        f"合计（两边都有的 {totals['both']} 场）：URL {both(sources, 'urls')}"
        f"｜带原句 {both(sources, 'with_quote')}｜原句拉/中/他 {scripts}"
        f"｜原句在页 {both(sources, 'quotes_found')}（核过 {both(sources, 'quotes_checked')}）"
        f"｜覆盖缺项 {both(totals['coverage_gaps'])}")
    lines.append(
        f"中位：URL {both(medians['urls'])}｜轮数 {both(medians['num_turns'])}"
        f"｜秒 {both(medians['seconds'])}")
    lines.append("两边一致的场数（同一份提示词跑两次本来就会不一样，不一致不等于哪边更差）：")
    for field in FIELDS:
        tally = totals["agreement"][field]
        lines.append(f"  {field} 同 {tally['same']} 异 {tally['different']} 缺 {tally['missing']}")
    return "\n".join(lines)
