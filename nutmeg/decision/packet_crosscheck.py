"""分析包的两样对号（Jun 2026-12-24 同意；`FROM`＝26190 起）：只提醒，不拦、不改旁车。

1. **队名**（`team_lines`）：研究文件只按场号认，主客对调或场次重排以后会接到别的场。拿研究文件的
   `name`、旁车每行的 `match`、正文逐场卡的标题，与当期对阵（`<期>-issue.json`）逐场核。
   同名、互为简称、别名表里是同一支队都算对上；两队认得出但不是这一场、或主客反了，报「对不上」；
   别名表里没有的写「认不出，没核」，不猜。
2. **两份价**（`price_lines`）：档位、许可、骨架读旁车 `market`（出包时抄的），预期与终审读
   legs-base `fair`（会刷新）。两份的热门不同，或同一面相差 ≥5 个百分点，报一行。
"""
from __future__ import annotations

import re
from pathlib import Path

from nutmeg.decision.collapse_team import fixtures
from nutmeg.decision.files import read_json

FROM = 26190
PRICE_GAP_PP = 5.0
_PREFIX = re.compile(
    r"^\s*(?:足彩\s*\d+\s*-\s*\d+|周[一二三四五六日]\s*\d+|场\s*\d+|\d{1,2}(?=\s))[\s:：·]*")
_ASIDE = re.compile(r"[（(][^（）()]*[）)]")
_NOTE = re.compile(r"[（(｜|，,：:·].*$", re.S)
_SEP = re.compile(r"\s+vs?\.?\s+|\s*[-–—－]\s*", re.I)
_CARD = re.compile(r"<summary><b>\s*(\d+)\s+([^<]+)</b>")
_KEYS = (("3", "home", "主胜"), ("1", "draw", "平"), ("0", "away", "客胜"))


def required(issue: object) -> bool:
    return str(issue).isdigit() and int(str(issue)) >= FROM


def team_resolver():
    from nutmeg.decision.entities import load_team_alias_table, resolve_team

    table = load_team_alias_table()
    return lambda name: resolve_team(name, table)


def _pairs(text: str) -> list[tuple[str, str]]:
    """「足彩26187-05 奥格斯堡 vs 帕德博恩（德甲…）」→ 每一种拆法的 (主, 客)。
    队名自己带连字符时多一种。"""
    body = _NOTE.sub("", _ASIDE.sub("", _PREFIX.sub("", str(text)))).strip()
    return [(body[:m.start()].strip(), body[m.end():].strip()) for m in _SEP.finditer(body)
            if body[:m.start()].strip() and body[m.end():].strip()]


def same_team(a: str, b: str, resolve) -> bool | None:
    """同一支队 True / 不是 False / 认不出 None。"""
    x, y = "".join(a.split()).casefold(), "".join(b.split()).casefold()
    if x == y or (min(len(x), len(y)) >= 2 and (x in y or y in x)):
        return True
    ids = resolve(a), resolve(b)
    return None if None in ids else ids[0] == ids[1]


def match_state(text: str, home: str, away: str, resolve) -> str:
    """文字里的对阵对这一场：ok / swapped（主客反了）/ wrong（是别的场）/ unknown（认不出）。"""
    unknown = False
    pairs = _pairs(text)
    for h, a in pairs:
        if same_team(h, home, resolve) and same_team(a, away, resolve):
            return "ok"
    for h, a in pairs:
        if same_team(h, away, resolve) and same_team(a, home, resolve):
            return "swapped"
        differs = same_team(h, home, resolve) is False or same_team(a, away, resolve) is False
        unknown = unknown or not differs
    return "unknown" if unknown or not pairs else "wrong"


_WORD = {"swapped": "主客反了", "wrong": "对不上，可能接错了场", "unknown": "认不出，没核"}


def names_of(data_dir: Path, issue: str, packet: dict) -> list[tuple[str, str, str]]:
    """[(来源, 场号, 对阵文字)]：研究文件、旁车各行 `match`、正文逐场卡标题。"""
    from nutmeg.decision.zucai_auto_judgment import _jczq_research_by_match_id, _research_path
    from nutmeg.decision.zucai_identity import load_channel_map

    zdir = Path(data_dir) / "zucai"
    issue_doc = read_json(zdir / f"{issue}-issue.json", {}) or {}
    day = str(issue_doc.get("sale_deadline") or "")[:10]
    mapped = {no: mid for mid, no in load_channel_map(zdir, issue).items()}
    jczq = _jczq_research_by_match_id(Path(data_dir), day) if day else {}
    out = []
    for no in fixtures(issue_doc):
        path = _research_path(zdir, issue, no, mapped, jczq)
        name = (read_json(path, {}) or {}).get("name") if path else None
        if name:
            out.append((f"研究文件 {path.name}", no, str(name)))
    out += [("旁车 match", str(r["no"]), str(r["match"])) for r in packet.get("rows") or []
            if r.get("match")]
    md = zdir / f"{issue}-packet.md"
    if md.exists():
        out += [("正文逐场卡标题", no, name)
                for no, name in _CARD.findall(md.read_text(encoding="utf-8"))]
    return out


def team_lines(data_dir: Path, issue: str, packet: dict, *, resolve=None) -> list[str]:
    if not required(issue) or not packet.get("rows"):
        return []
    teams = fixtures(read_json(Path(data_dir) / "zucai" / f"{issue}-issue.json", {}))
    if not teams:
        return ["队名没核：没有当期对阵"]
    resolve = resolve or team_resolver()
    out = []
    for source, no, text in names_of(data_dir, issue, packet):
        home, away = teams.get(no) or ("", "")
        state = match_state(text, home, away, resolve) if home else "wrong"
        if state != "ok":
            out.append(f"队名 场 {no}：{source} 写「{text[:40]}」，本场对阵 "
                       f"{home or '缺'}–{away or '缺'}：{_WORD[state]}")
    bare = [str(r["no"]) for r in packet["rows"] if not r.get("match")]
    if bare:
        out.append(f"队名：旁车场 {'、'.join(bare)} 没写 match（主-客），这几行没法核对")
    return out


def price_lines(packet: dict, issue: str, legs: dict | None) -> list[str]:
    if not required(issue):
        return []
    out = []
    for row in packet.get("rows") or []:
        quoted = row.get("market") or {}
        fair = ((legs or {}).get(str(row.get("no"))) or {}).get("fair") or {}
        try:
            a = {f: float(quoted[f]) for f, _, _ in _KEYS}
            b = {f: float(fair[k]) * 100 for f, k, _ in _KEYS}
        except (KeyError, TypeError, ValueError):
            continue
        words = {f: cn for f, _, cn in _KEYS}
        top_a, top_b = max(a, key=a.get), max(b, key=b.get)
        flipped = a[top_a] > a[top_b] and b[top_b] > b[top_a]
        why = [f"热门不同（{words[top_a]} / {words[top_b]}）"] if flipped else []
        gap = max(a, key=lambda f: abs(a[f] - b[f]))
        if abs(a[gap] - b[gap]) >= PRICE_GAP_PP - 1e-9:
            why.append(f"{words[gap]}差 {abs(a[gap] - b[gap]):.1f} 个百分点")
        if why:
            out.append(f"两份价 场 {row['no']}：旁车 " + "/".join(f"{a[f]:.1f}" for f in "310")
                       + "、legs-base " + "/".join(f"{b[f]:.1f}" for f in "310")
                       + f"，{'；'.join(why)}——先对齐再定档位与票面")
    return out


def check_lines(data_dir: Path, packet: dict, issue: str, legs: dict | None) -> list[str]:
    return team_lines(data_dir, issue, packet) + price_lines(packet, issue, legs)
