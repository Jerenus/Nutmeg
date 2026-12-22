# ruff: noqa: E501  （说明与提示一行一句，不折行）
"""比赛形状四象限：画像笔记、终审与页面的显示、「象限被当依据」的计数。

**口径：只作参考**（Jun 2026-12-22 晚「四象限就作为参考吧」，取代当天下午「也喂给研究和终审，当判断输入之一」）：研究与终审看得到，
可以用它描述这场比赛怎么踢；不当选面、改面的依据。

**笔记**（时效族 `match_shape`，45 天，进研究提示；命令 `decision-profile-match-shape`）：

- 图上有的队（DataGaffer 四象限图，8 联赛 150 队）：横轴（两队合计丢失球权 / 场）、纵轴（节奏指数百分位）都是 `CHART_DAY` 读图的约数，
  分界线 `X_LINE` / `Y_LINE`，离线不到 `NEAR` 写「贴线」。
- 图上没有、但 football-data 有当季数据的队：横轴写「缺」，纵轴用本季比赛近似——每场两队合计的 xG 与射正，各在「它自己的联赛
  ＋图上 150 队」合并池里取百分位、再平均（对读图纵轴秩相关 0.833，stage0 留档）；象限写「只有纵轴：上 / 下」。
- `refresh=True`：两类都按最新比赛重算纵轴（图上的队池子就是那 150 队）；横轴没有新数，保留读图值并写明「横轴仍是 12-22 读图」。
- 每条都带 `NOT_STRENGTH` 与 `NOT_ALONE` 两句。前提卡不截这一族，免得只剩数字、丢了限定。
- 这两句的措辞改了以后重跑命令：现行那条原地换成新措辞（`reworded`），key、日期、坐标、象限、有效期不变。

**终审**（`FROM`＝26189 起）：逐场卡、`final-scan`、进球彩节并排显示主、客两队的象限与「两队组合」；逐场卡另有坐标图
（`match_shape_chart.py`）。旁车 `final.shape_basis` 记「终审仍把象限写成了依据的格」：按口径应当是 `[]`，真写了才登记一行：

    {"no": "9", "where": "t3",       # 依据写在哪一块（`WHERE`）
     "face": "1",                    # 它被写来支持的面（310 顺序，一面或两面）
     "basis": "象限 左下 × 左下，两队的比赛机会都少",   # 必须写明「象限」二字
     "other": "客队近 6 场场均进 0.7"}                  # 去掉象限后还剩的那条依据

描述比赛怎么踢的话写在底稿或正文里，不写进 `WHERE` 这几块（写进去就按依据算）。
`packet-check` 只报不拦（`check_lines`，登记了的格也报）；`retro tally auto` 记 `quad.basis`（活 / 格）与 `quad.gap`。机械计数，不是 RSI 实验。
"""
from __future__ import annotations

import html
import re
from datetime import date, timedelta
from pathlib import Path

from nutmeg.decision import double_basis as db

FROM = 26189
FAMILY = "match_shape"
CHART_DAY = date(2026, 12, 22)
CHART_VALID_DAYS = 45
X_LINE, Y_LINE, NEAR = 258.2, 50.0, 3.0
CHART_FILE = Path(__file__).parents[2] / "experiments" / "pace-quadrant-2026-12-22.txt"
PACE_FILE = Path(__file__).parents[2] / "experiments" / "pace-index-2026-12-21.txt"
SOURCES = "https://www.datagaffer.com/ratings_info ; https://www.datagaffer.com/football_indexes"
NAMES = {"左上": "少丢球权·机会多（强队虐菜局）", "右上": "多丢球权·机会多（精彩互捅局）",
         "左下": "少丢球权·机会少（催眠无聊局）", "右下": "多丢球权·机会少（菜鸡互啄局）",
         "只有纵轴：上": "机会多", "只有纵轴：下": "机会少"}
NOT_STRENGTH = "量的是这支队的比赛（两队合计），不是球队强弱。"
NOT_ALONE = ("截至 2026-12-22，我们自己的比赛数据里看不出它在收盘价之外能多预测平局、大小球或冷门方向"
             "（留档 2026-12-22-team-profile-refresh-stage0），只作参考：可以用来描述这场比赛怎么踢，不当选面、改面的依据。")

FIELD = "shape_basis"
WORD = "象限"
WHERE = ("t1", "t2", "t3", "t4", "fav_combos", "doubles", "conflicts")
COUNTERS = ("quad.basis", "quad.gap")
COUNTER_NOTES = {
    "quad.basis": "终审仍把象限写成依据的格（final.shape_basis；象限只作参考，应当是 0 格）：那一面开出 / 格（带市场预期；同一场同一面只算一格；26189 起；机械计数）",
    "quad.gap": "终审象限依据写得不全（字段不合格式，或某块依据提到「象限」却没登记）：缺 / 应有（26189 起）",
}
REFERENCE = "只作参考，不当选面、改面的依据"
_READ = re.compile(r"象限＝(左上|左下|右上|右下|只有纵轴：上|只有纵轴：下)")
_X, _Y = (re.compile(rf"{axis}约 (\d+(?:\.\d+)?)") for axis in ("横轴", "纵轴"))

e = html.escape


# —— 数据 ————————————————————————————————————————————————————————

def _table(path: Path, width: int) -> list[list[str]]:
    rows = [[p.strip() for p in line.split("|")] for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]
    if any(len(r) != width for r in rows):
        raise ValueError(f"{path.name} 有一行不是 {width} 列")
    return rows


def chart() -> dict[tuple[str, str], dict]:
    """(级别, football-data 队名) → 读图的横轴、纵轴、把握与站点节奏指数。"""
    pace = {(div, name): value for div, name, value in _table(PACE_FILE, 3)}
    return {(div, fd): {"x": float(x), "y": float(y), "sure": sure, "pace": pace.get((div, name), "缺")}
            for div, name, fd, x, y, sure in _table(CHART_FILE, 6)}


def quadrant(x: float | None, y: float) -> str:
    up = "上" if y > Y_LINE else "下"
    return f"只有纵轴：{up}" if x is None else ("右" if x > X_LINE else "左") + up


def near(x: float | None, y: float) -> bool:
    return abs(y - Y_LINE) < NEAR or (x is not None and abs(x - X_LINE) < NEAR)


def _percentile(value: float, pool: list[float]) -> float:
    """在池子里的百分位（并列取中间名次；池子含自己）。"""
    below, same = sum(v < value for v in pool), sum(v == value for v in pool)
    return 100 * (below + (same - 1) / 2) / (len(pool) - 1)


def openness(data_dir: Path, today: date, on_chart: set[tuple[str, str]]) -> dict[tuple[str, str], dict]:
    """(级别, football-data 队名) → {"team_id", "y", "last"}：纵轴近似，池子＝本联赛＋图上的队。"""
    from nutmeg.decision.form_facts import FORM_ALIASES, FORM_DIVS, _num
    from nutmeg.decision.postmatch import load_fd, season_of

    games: dict[tuple[str, str], dict] = {}
    for row in load_fd(data_dir, season_of(today), divs=FORM_DIVS):
        xg, sot = ((_num(row.row, a), _num(row.row, b)) for a, b in (("HxG", "AxG"), ("HST", "AST")))
        if row.day > today or None in xg or None in sot:
            continue
        for column, found in (("HomeTeam", row.home_id), ("AwayTeam", row.away_id)):
            name = str(row.row.get(column) or "")
            got = games.setdefault((row.div, name), {"team_id": found or FORM_ALIASES.get(name),
                                                     "xg": [], "sot": [], "last": row.day})
            got["xg"].append(sum(xg))
            got["sot"].append(sum(sot))
            got["last"] = max(got["last"], row.day)
    means = {k: (sum(g["xg"]) / len(g["xg"]), sum(g["sot"]) / len(g["sot"])) for k, g in games.items()}
    out = {}
    for key, value in means.items():
        pool = [v for k, v in means.items() if k in on_chart or k[0] == key[0]]
        if len(pool) > 1:
            y = sum(_percentile(value[i], [v[i] for v in pool]) for i in (0, 1)) / 2
            out[key] = {"team_id": games[key]["team_id"], "y": round(y, 1), "last": games[key]["last"]}
    return out


# —— 笔记 ————————————————————————————————————————————————————————

def _approx(last: date, pool: str) -> str:
    return f"本季比赛近似：两队合计每场 xG 与射正，各在{pool}里的百分位取平均，数据到 {last}"


def note_of(read: dict | None, live: dict | None, *, today: date, refresh: bool) -> dict | None:
    """一支队的笔记（不写库）。`read`＝读图行（图上没有 → None），`live`＝纵轴近似。两样都没有 → None。"""
    note = {"key": f"{FAMILY}_{today:%Y_%m_%d}", "at": str(today)}
    if read and not (refresh and live):
        q, line = quadrant(read["x"], read["y"]), near(read["x"], read["y"])
        head = f"比赛形状（读图，{CHART_DAY}，DataGaffer）：横轴约 {read['x']}、纵轴约 {read['y']}"
        note["valid_until"] = str(CHART_DAY + timedelta(days=CHART_VALID_DAYS))
        note["evidence"] = f"{SOURCES} ｜ 读图（把握{read['sure']}），{CHART_DAY}"
    elif read:
        q, line = quadrant(read["x"], live["y"]), near(read["x"], live["y"])
        head = (f"比赛形状（DataGaffer 图，纵轴已更新）：横轴约 {read['x']}（横轴仍是 {CHART_DAY:%m-%d} 读图）、"
                f"纵轴约 {live['y']}（{_approx(live['last'], '图上 150 队')}）")
        note["evidence"] = f"{SOURCES} ｜ 横轴读图（把握{read['sure']}），{CHART_DAY}；纵轴 football-data 当季 CSV，{today} 取"
    elif live:
        q, line = quadrant(None, live["y"]), near(None, live["y"])
        head = (f"比赛形状（DataGaffer 图上没有这队）：横轴缺、纵轴约 {live['y']}"
                f"（{_approx(live['last'], '「本联赛＋图上 150 队」')}）")
        note["evidence"] = f"https://football-data.co.uk/ ｜ football-data 当季 CSV，{today} 取；口径见 nutmeg/decision/match_shape.py"
    else:
        return None
    pace = f"站点 12-21 的节奏指数{'缺' if read['pace'] == '缺' else '是 ' + read['pace']}。" if read else ""
    note["note"] = (f"{head}、象限＝{q} {NAMES[q]}、{'贴线' if line else '不贴线'}。{pace}{NOT_STRENGTH}{NOT_ALONE}")
    return note


def reworded(note: dict) -> dict | None:
    """限定句还是旧措辞的笔记 → 换成现行措辞的 `add_profile_note` 参数（其余一字不动）；已是现行措辞 → None。"""
    text = str(note.get("note") or "")
    head, found, _ = text.partition(NOT_STRENGTH)
    new = head + NOT_STRENGTH + NOT_ALONE
    if not found or new == text:
        return None
    return {**{k: note[k] for k in ("key", "at", "evidence", "valid_until") if note.get(k)}, "note": new}


def plan(teams: list, data_dir: Path, *, today: date, refresh: bool = False) -> list[dict]:
    """逐队计划（不写库）：[{"team_id", "kind": 图上 / 只有纵轴, "note", "skipped", "reword": 只改措辞}]。"""
    from nutmeg.decision.profile_notes import assess_notes

    read = chart()
    live = openness(data_dir, today, set(read))
    by_id = {g["team_id"]: (read.get(k), g) for k, g in live.items() if g["team_id"]}
    out = []
    for team in teams:
        chart_row, approx = by_id.get(team.id, (None, None))
        item = {"team_id": team.id, "kind": "图上" if chart_row else "只有纵轴", "note": None, "skipped": "", "reword": False}
        current = [r for r in assess_notes(team.profile_notes, today) if r.current and r.family == FAMILY]
        note = note_of(chart_row, approx, today=today, refresh=refresh)
        old = reworded(current[0].note) if current else None
        if old and not (refresh and note):
            item.update(note=old, reword=True, kind="只有纵轴" if "横轴缺" in old["note"] else "图上")
        elif note is None:
            item["skipped"] = "图上没有，football-data 也没有这支队的本季联赛"
        elif current and (not refresh or current[0].note.get("note") == note["note"]):
            item["skipped"] = "现行那条没过期" + ("，纵轴没有变" if refresh else "")
        elif note.get("valid_until", str(today)) < str(today):
            item["skipped"] = f"读图已过 {CHART_VALID_DAYS} 天，要加 --refresh 更新纵轴"
        else:
            item["note"] = note
        out.append(item)
    return out


def apply_plan(store, item: dict) -> str:
    from nutmeg.decision.entities import add_profile_note

    return add_profile_note(store, team_id=item["team_id"], **item["note"])


# —— 显示（逐场卡、机械底稿、进球彩节） ——————————————————————————————————————

def required(issue) -> bool:
    s = str(issue or "").strip()
    return s.isdigit() and int(s) >= FROM


def read_note(notes: list[dict] | None, day: date) -> dict | None:
    """那一天有效的最新一条 → {"q", "near", "x", "y", "live"}（横轴缺 → x None；live＝纵轴是本季比赛近似，不是读图）；旧期重渲染时不读后来写的。人退役的不读，清理退役的照读。"""
    from nutmeg.decision.profile_notes import is_retired, note_date, note_family, ttl_days

    best = None
    for n in notes or []:
        if not isinstance(n, dict) or note_family(n)[0] != FAMILY:
            continue
        at = note_date(n)
        if at is None or at > day or (is_retired(n) and (n.get("retired") or {}).get("by") != "cleanup"):
            continue
        until = str(n.get("valid_until") or at + timedelta(days=ttl_days()[FAMILY]))
        found = _READ.search(str(n.get("note") or ""))
        if found and until >= str(day) and (best is None or at > best[0]):
            x, y = (m and float(m.group(1)) for m in (_X.search(n["note"]), _Y.search(n["note"])))
            best = (at, {"q": found.group(1), "near": "、贴线。" in n["note"], "x": x, "y": y,
                         "live": "本季比赛近似" in n["note"]})
    return best[1] if best else None


def lookup(data_dir: Path | str, day: date):
    """→（队名 → `read_note` 的结果加队 id，或 None；{队 id: (横轴, 纵轴)}＝那天有坐标的全部球队，给坐标图画灰点）。"""
    from nutmeg.decision.entities import load_team_alias_table, resolve_team
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.store import DecisionStore

    teams = {t.id: t.profile_notes for t in DecisionStore(Path(data_dir) / "jczq" / "decision").load(Team)}
    table = load_team_alias_table()
    have = {k: {**got, "id": k} for k, notes in teams.items() if (got := read_note(notes, day))}
    return (lambda name: have.get(resolve_team(str(name or ""), table) or ""),
            {k: (g["x"], g["y"]) for k, g in have.items() if g["x"] is not None and g["y"] is not None})


def for_issue(data_dir: Path | str, issue, issue_doc: dict, final: dict | None) -> dict:
    """{"rows": {场: {"home", "away"}}, "jqc": [{"home", "away"}], "field": 灰点}。`FROM` 以前 → {}（页面不变）。"""
    if not required(issue):
        return {}
    try:
        day = date.fromisoformat(str(issue_doc.get("sale_deadline") or "")[:10])
    except ValueError:
        from nutmeg.decision.bj_time import today_bj

        day = date.fromisoformat(str(today_bj())[:10])
    find, field = lookup(data_dir, day)
    jqc = (final or {}).get("jqc") if isinstance(final, dict) else None
    games = (jqc.get("matches") if isinstance(jqc, dict) else None) or []
    return {"rows": {str(m.get("match_no") or i): {"home": find(m.get("home_team")), "away": find(m.get("away_team"))}
                     for i, m in enumerate(issue_doc.get("matches") or [], 1)},
            "jqc": [{side: find(m.get(side)) for side in ("home", "away")} if isinstance(m, dict) else {}
                    for m in games], "field": field}


def for_day(data_dir: Path | str, day: str) -> dict:
    """竞彩一个板面日：与 `for_issue` 同形的 {"rows": {编号: {"home", "away"}}, "field": 灰点}，另有 {"names": {编号: (主, 客)}}。

    同一处来源（画像库里那天有效的笔记）；没有起用期限制。只给页面显示，不进研究、Read 与任何判断输入。"""
    from nutmeg.decision.board_rows import jczq_rows

    find, field = lookup(data_dir, date.fromisoformat(day))
    rows, names = {}, {}
    for r in jczq_rows(data_dir, day):
        leg = r["leg"]
        home, _, away = str(leg.get("name") or "").partition("-")
        names[r["code"]] = home, away = leg.get("home_team") or home, leg.get("away_team") or away
        rows[r["code"]] = {"home": find(home), "away": find(away)}
    return {"rows": rows, "names": names, "field": field}


def _side(got: dict | None) -> str:
    return "缺" if not got else f"{got['q']} {NAMES[got['q']]}{'·贴线' if got['near'] else ''}"


def line(pair: dict | None) -> str:
    """「主 … ｜ 客 … ｜ 两队组合 左下 × 右上」。"""
    pair = pair or {}
    home, away = pair.get("home"), pair.get("away")
    combo = " × ".join(g["q"] if g else "缺" for g in (home, away))
    return f"主 {_side(home)} ｜ 客 {_side(away)} ｜ 两队组合 {combo}"


def card_html(view: dict, no) -> str:
    shapes = view.get("shapes")
    if not shapes:
        return ""
    return ("<b>象限</b> " + e(line((shapes.get("rows") or {}).get(str(no))))
            + f"（两队合计的比赛形状，不是强弱；{REFERENCE}）")


# —— 终审：象限被当依据 ————————————————————————————————————————————————————

def _rows(final: dict) -> list[dict]:
    got = final.get(FIELD)
    return [r for r in got if isinstance(r, dict)] if isinstance(got, list) else []


def row_errors(r: dict) -> list[str]:
    out = []
    face = db._canon(r.get("face"))
    if face is None or len(face) > 2:
        out.append("face 要写象限被写来支持的一面或两面（310 顺序）")
    if r.get("where") not in WHERE:
        out.append(f"where 只能是 {'/'.join(WHERE)}")
    if WORD not in str(r.get("basis") or ""):
        out.append(f"basis 要写明「{WORD}」字样")
    other = str(r.get("other") or "").strip()
    if not other or WORD in other or other == "缺":
        out.append(f"other 要写去掉{WORD}后还剩的依据（{WORD}只作参考，不当依据）")
    return out


def _texts(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _texts(v)
    elif isinstance(value, list):
        for v in value:
            yield from _texts(v)


def _undeclared(final: dict) -> list[tuple[str, str]]:
    """(块, 场)：依据里写了「象限」、`shape_basis` 没登记这一块这一场的。"""
    have = {(r.get("where"), db._no(r.get("no"))) for r in _rows(final)}
    out = []
    for where in WHERE:
        block = final.get(where)
        for r in block if isinstance(block, list) else []:
            if isinstance(r, dict) and r.get("no") is not None and any(WORD in t for t in _texts(r)):
                key = (where, db._no(r["no"]))
                if key not in have and key not in out:
                    out.append(key)
    return out


def check_lines(packet: dict, issue) -> list[str]:
    """packet-check（`FROM` 起；只报不拦）。"""
    final = packet.get("final") if isinstance(packet, dict) else None
    if not required(issue) or not isinstance(final, dict):
        return []
    if not isinstance(final.get(FIELD), list):
        return [f"缺 final.{FIELD}（终审仍把象限写成依据的格；象限只作参考，应当写 []）"]
    rows = _rows(final)
    out = [f"final.{FIELD} 场 {r.get('no')} 把{WORD}写成了依据：{WORD}只作参考，不当选面、改面的依据，应当是 0 格" for r in rows]
    out += [f"final.{FIELD} 场 {r.get('no')} {x}" for r in rows for x in row_errors(r)]
    return out + [f"final.{where} 场 {no} 的依据提到「{WORD}」，final.{FIELD} 没登记这一格（{WORD}只作参考：描述比赛怎么踢写在正文，不写进依据）"
                  for where, no in _undeclared(final)]


def readings(packet: dict, legs: dict | None, results: list[str]) -> dict:
    """{"cells": [(场, 面, 开, 预期)], "gap": (缺, 应有)}；同一场同一面只算一格，作废场不计。"""
    final = packet.get("final") if isinstance(packet.get("final"), dict) else {}
    fair, cells = db.fair_of(legs), {}
    rows = _rows(final)
    good = [r for r in rows if not row_errors(r)]
    for r in good:
        no, face = db._no(r.get("no")), str(r["face"])
        opened = db._opened(results, no)
        if opened is not None:
            cells[(no, face)] = (no, face, opened, db._expect(fair, no, face))
    missing = len(_undeclared(final))
    return {"cells": sorted(cells.values(), key=lambda x: (db._int(x[0]), x[1])),
            "gap": (len(rows) - len(good) + missing, len(rows) + missing)}


def _cells_text(cells: list[tuple]) -> str:
    return "、".join(f"{no} {db._cn(face)} 开{db._cn(o)}{'✓' if o in face else '✗'}" for no, face, o, _ in cells)


def tallies(issue, packet: dict, legs: dict | None, results: list[str], *, source: str) -> list[dict]:
    """→ `issue_tallies.record` 的参数。`FROM` 以前、开奖不是 14 场、没写 `shape_basis` 的字段 → 只在应记时记。"""
    final = packet.get("final")
    if not required(issue) or len(results) != 14 or not isinstance(final, dict):
        return []
    if not isinstance(final.get(FIELD), list):
        return []
    got = readings(packet, legs, results)
    cells = got["cells"]
    known = [x[3] for x in cells if x[3] is not None]
    return [{"counter": "quad.basis", "hits": sum(o in face for _, face, o, _ in cells), "total": len(cells),
             "expected": sum(known) if cells and len(known) == len(cells) else None,
             "note": _cells_text(cells) or "本期没有把象限写成依据的格（应当如此）", "source": source},
            {"counter": "quad.gap", "hits": got["gap"][0], "total": got["gap"][1], "expected": None,
             "note": f"应有 {got['gap'][1]} 格，缺或不合格式 {got['gap'][0]} 格", "source": source}]


def retro_lines(packet: dict, legs: dict | None, results: list[str], issue) -> list[str]:
    """`judgment final-retro` 的一段。"""
    final = packet.get("final")
    if not required(issue) or not isinstance(final, dict):
        return []
    head = "**象限仍被写成依据的格**（只作参考，应当是 0 格；26189 起；口径见 `nutmeg/decision/match_shape.py`）："
    if not isinstance(final.get(FIELD), list):
        return [head + f"本期旁车没有 `final.{FIELD}`，缺。", ""]
    got = readings(packet, legs, results)
    cells = got["cells"]
    return [head + f"{len(cells)} 格，活 {sum(o in face for _, face, o, _ in cells)}"
            + (f"（{_cells_text(cells)}）" if cells else "") + f"；写得不全 {got['gap'][0]}/{got['gap'][1]}。", ""]
