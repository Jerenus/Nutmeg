"""读画像时算的两种「待核」标注（Jun 2026-12-24）：只标，不改笔记正文，也不让笔记退出提示。

1. **赛程笔记过期**：正文写着「下一场是某场」，而那一场（按写明的日期；没写日期就按笔记写下之后
   踢过的任何一场）已有赛后记录。
2. **伤停与首发矛盾**：现行伤停笔记写着某人缺阵，而写下之后某场赛后记录的首发名单里有这个人。
   只认笔记里用拉丁字母写的姓名（首发名单来自 ESPN，是拉丁字母）；写着存疑、复出、已回归的不算。
依据都是 `postmatch` 笔记的机读字段 `facts`（日期、对手、首发）。
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date

SCHEDULE_FAMILIES = frozenset({"schedule", "schedule_load"})
ABSENCE_FAMILIES = frozenset({"availability", "long_absence"})

_NEXT = re.compile(r"下一场")
_DAY = re.compile(r"(?:(20\d{2})\s*[-年]\s*)?(\d{1,2})\s*[-月]\s*(\d{1,2})(?!\d)")
_OUT = re.compile(r"缺阵|伤缺|停赛|报销|缺席|无法出场|不能出场|伤停|长伤|赛季结束")
_MAYBE = re.compile(r"存疑|复出|回归|归队|恢复|可用|解禁|出战成疑|待评估|再评估|有望|可能|未缺|已回"
                    r"|回到|重返"
                    r"|(缺席|缺阵).{0,16}(一战|一役|之战)")
_SENTENCE = re.compile(r"[；;。\n]")
_CLAUSE = re.compile(r"[，,]")          # 「A 报销，右后卫由 B 顶替」：B 不算缺阵


def _day(text) -> date | None:
    try:
        return date.fromisoformat(str(text or "")[:10])
    except ValueError:
        return None


def _written(note: dict, as_of: date) -> date:
    """笔记写下的日子：事实日期、键名日期、更新时间里最晚的。"""
    key = re.search(r"(20\d{2})_(\d{2})_(\d{2})", str(note.get("key") or ""))
    days = [as_of, _day(note.get("updated_at")), _day("-".join(key.groups())) if key else None]
    return max(d for d in days if d)


def _played(notes: list[dict] | None) -> list[dict]:
    out = [n["facts"] for n in notes or [] if isinstance(n, dict) and not n.get("retired")
           and n.get("family") == "postmatch" and isinstance(n.get("facts"), dict)
           and _day(n["facts"].get("date"))]
    return sorted(out, key=lambda f: f["date"])


def _next_day(text: str, as_of: date) -> date | None:
    """「下一场」后面写明的日期（年份取离 `as_of` 最近的）；没写 → None。"""
    hit = _NEXT.search(text)
    found = _DAY.search(text[hit.end():hit.end() + 40]) if hit else None
    if not found:
        return None
    year, month, day = found.groups()
    options = []
    for y in ([int(year)] if year else [as_of.year, as_of.year + 1]):
        try:
            options.append(date(y, int(month), int(day)))
        except ValueError:
            continue
    return min(options, key=lambda d: abs((d - as_of).days)) if options else None


def _schedule_alert(note: dict, as_of: date, played: list[dict]) -> tuple | None:
    text = str(note.get("note") or "")
    if not _NEXT.search(text):
        return None
    planned = _next_day(text, as_of)
    if planned is not None:
        # 笔记写当地日期，赛后记录按北京日：当地晚场晚一天
        gone = [f for f in played if _day(f["date"]) >= planned and _day(f["date"]) > as_of]
    else:
        gone = [f for f in played if _day(f["date"]) > _written(note, as_of)]
    return ("schedule", gone[0]["date"], str(gone[0].get("opponent") or "")) if gone else None


def _fold(text: str) -> str:
    raw = unicodedata.normalize("NFKD", text.translate(str.maketrans("øØłŁıđ", "oOlLid")))
    return "".join(c for c in raw if not unicodedata.combining(c)).casefold()


def _named(player: str, clause: str, xi: list[str]) -> bool:
    """这句里有没有点到这个人：全名，或在本队首发里不重名的姓（≥4 个字母、整词）。"""
    full = _fold(player)
    if re.search(rf"(?<![a-z]){re.escape(full)}(?![a-z])", clause):
        return True
    last = full.split()[-1]
    if len(last) < 4 or sum(_fold(p).split()[-1] == last for p in xi) != 1:
        return False
    hit = re.search(rf"([a-z.'-]+\s+)?(?<![a-z]){re.escape(last)}(?![a-z])", clause)
    # 姓前面写着另一个名字（同姓的别人）就不算
    first = (hit.group(1) or "").strip(" .") if hit else ""
    return bool(hit) and (not first or full.startswith(first[0]))


def _lineup_alerts(note: dict, as_of: date, played: list[dict]) -> list[tuple]:
    written = _written(note, as_of)
    out: dict[str, tuple] = {}
    text = str(note.get("note") or "").replace("伤停与停赛：", "")     # 栏目名不是缺阵
    clauses = [_fold(c) for sentence in _SENTENCE.split(text) if not _MAYBE.search(sentence)
               for c in _CLAUSE.split(sentence) if _OUT.search(c)]
    for facts in played if clauses else []:
        xi = facts.get("xi")
        if not isinstance(xi, list) or _day(facts["date"]) <= written:
            continue
        for player in xi:
            if any(_named(player, clause, xi) for clause in clauses):
                out[player] = ("lineup", facts["date"], player)
    return list(out.values())


def alerts(note: dict, family: str, as_of: date | None, notes: list[dict]) -> tuple:
    """一条现行笔记的标注：(("schedule", 日, 对手) | ("lineup", 日, 球员), …)。"""
    if as_of is None or family not in SCHEDULE_FAMILIES | ABSENCE_FAMILIES:
        return ()
    played = _played(notes)
    if family in SCHEDULE_FAMILIES:
        found = _schedule_alert(note, as_of, played)
        return (found,) if found else ()
    return tuple(_lineup_alerts(note, as_of, played))


def alert_text(items: tuple, *, lang: str = "zh") -> str:
    out = []
    for kind, day, name in items:
        if kind == "schedule":
            out.append(f"the 'next match' here is outdated: played {name} on {day}" if lang == "en"
                       else f"「下一场」已过期：{day[5:]} 已踢完对{name}")
        else:
            out.append(f"conflicts with the {day} starting XI ({name} started); re-check"
                       if lang == "en" else f"与 {day[5:]} 首发矛盾（{name} 首发），待核")
    return ("; " if lang == "en" else "；").join(out)


def lineup_conflicts(notes: list[dict] | None, today: date) -> list[str]:
    """一支队现行伤停笔记与之后首发的矛盾，给报告用。"""
    from nutmeg.decision.profile_notes import select_notes

    return [f"{row.note.get('key')}：{name} 写着缺阵，{day[5:]} 首发"
            for row in select_notes(notes, today)
            for kind, day, name in row.alerts if kind == "lineup"]
