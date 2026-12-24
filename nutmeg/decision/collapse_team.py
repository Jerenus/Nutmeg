# ruff: noqa: E501  （登记原文与说明一行一句，不折行）
"""前瞻实验 F26「被说崩塌的那支队，输得比价格少吗」（Jun 2026-12-21）。

Jun 2026-12-21 定了三条：
- 「崩塌队『胜平都防』要不要做成票面标记？」→「不做票面规则，只登记成前瞻观察」；
- 「若登记前瞻观察，门槛取哪一档？」→「300 场（约 67 期）」；
- 「终审要不要加一格结构化的『被说崩塌的队』，让 B 档的也能计进来？」→「加」。

来历：Jun 12-21 读 26187、26188 两期的终审，说「崩塌面的平和崩塌面本面要做防御」；两期被说崩塌的
9 队开出胜 3 平 4 负 2，价格预期 3.0 / 2.3 / 3.7。回测（`docs/superpowers/evidence/2026-12-21-collapse-team-backtest.md`）
三层都没看到「少输」：研究标签「崩塌候选」119 场负 −0.2pp [−8.0, +7.6]；开盘到收盘被卖 ≥4pp 的队 780 场
负 +0.9pp [−2.3, +4.2]；分析包手记的崩塌故事 41 队负 +3.7pp [−10, +17]。前瞻只验证一件事：终审写下的
「被说崩塌」这一人工口径，有没有价格代理与研究标签里没有的信息。

终审契约（`final_review.py` 文首、`.claude/commands/zucai-packet.md` 终审 T4）：`final.t4` 每行加
`collapse_teams`——这场被说崩塌的队，列表，每条 {`team` 队名, `side` 主 / 客, `verdict` 判读}，
判读取 `STORY_VERDICTS`（照 t4 现有判读，去掉「无故事」）；没有写 `[]`；两队都被说崩塌写两条。
A / a / B / b / C / D 各档都写（原 `t3.collapse` 只收 C、D 档）。`FROM` 起 `packet-check` 对缺这一格、
写得不合格式的各报一行（`check_lines`），只报不拦，退出码不变。

计数（`retro tally auto`，开奖后；`FROM` 起，之前的期不回填）：
- 计哪些「队·场」：只读 t4 新字段；判读是「价格逆着故事走」的不计（另记 `collapse.skip`）；作废场不计；
  没写这一格、队认不出（队名空 / 主客不是主或客 / 判读不在取值里）、没价的记缺（`collapse.gap`），不补；
  同一场同一边写了两条只算一条。只认停售前落盘的分析包与终审（`dissent.late`：包、终审与终审修订都早于停售），
  否则整期不计，写明原因。
- 市场价：分析包行 `market`（出包时记下的去水价，百分数，三面归一）优先，没有再用 `legs-base` 的 `fair`
  （`final_review.price`）；热门＝三面最大的面，平局最大的场没有热门（`final_review.fav_of`）。
- 计数项：`collapse.loss`（主组：被说崩塌的队输了 / 队·场，带市场预期 Σp负 与方差 Σp(1−p)）、
  `collapse.loss.fav|dog|home|away`（分层，同口径）、`collapse.draw`（平）、`collapse.wd` / `collapse.top2`
  （「防它胜平」与「价格最大两面」活 / 队·场；`collapse.wd` 的方差是两法之差的方差，配对差用）、
  `collapse.skip`、`collapse.gap`。满门槛前只显示进度（`issue_tallies.BLIND_PREFIXES`）。

**一份数据两处读**：`rsi grade --exp F26` → `rsi_grading.grade_f26_prospective` → 本模块 `reading`
（只读期计数账，不另算逐场）。
"""
from __future__ import annotations

from nutmeg.decision.zucai_official import VOID

FROM = 26189
"""前瞻计数从这一期起记（终审 t4 的结构化「被说崩塌的队」从这期起写）；之前的期不回填。"""

READ_AT = 300
"""第一次读数门槛（主组累计「队·场」）：Jun 2026-12-21「300 场（约 67 期）」。"""

EXP_ID = "F26"
PREFIX = "collapse."
MAIN = "collapse.loss"
FIELD = "collapse_teams"
SIDES = {"主": "3", "客": "0"}
STORY_VERDICTS = ("故事已进价", "故事未进价", "价格逆着故事走")
SKIP_VERDICT = "价格逆着故事走"
FACES = "310"
_OPP = {"3": "0", "0": "3"}

STRATA = ("fav", "dog", "home", "away")
COUNTERS = ("collapse.loss", *(f"collapse.loss.{s}" for s in STRATA), "collapse.draw",
            "collapse.wd", "collapse.top2", "collapse.skip", "collapse.gap")
_STRATA_ZH = {"fav": "它是热门", "dog": "它不是热门", "home": "它在主场", "away": "它在客场"}
COUNTER_NOTES = {
    "collapse.loss": "前瞻实验 F26：终审 t4 写的被说崩塌的队：输了 / 队·场（带市场预期；主组）",
    **{f"collapse.loss.{s}": f"前瞻实验 F26 分层（{_STRATA_ZH[s]}）：被说崩塌的队输了 / 队·场（带市场预期）" for s in STRATA},
    "collapse.draw": "前瞻实验 F26：被说崩塌的队打平 / 队·场（带市场预期）",
    "collapse.wd": "前瞻实验 F26：「防它胜平」活 / 队·场（带市场预期；方差是与价格最大两面之差的方差）",
    "collapse.top2": "前瞻实验 F26：「价格最大两面」活 / 队·场（带市场预期）",
    "collapse.skip": "前瞻实验 F26：判读是「价格逆着故事走」、不计的条目：条 / 条目",
    "collapse.gap": "前瞻实验 F26：t4 没写被说崩塌的队、队认不出或没价的：缺 / 条目（含没写这一格的行）",
}


# —— 口径（读数前不改） ————————————————————————————————————————————————————

def parse(t4_row: dict) -> tuple[list[dict] | None, list[str]]:
    """t4 一行 → (合格条目 [{team, side, verdict}]，问题)。没写这一格 → (None, [原因])。"""
    raw = t4_row.get(FIELD) if isinstance(t4_row, dict) else None
    if raw is None:
        return None, [f"没写 {FIELD}（这场被说崩塌的队；没有写 []）"]
    if not isinstance(raw, list):
        return None, [f"{FIELD} 要写列表（没有写 []）"]
    ok, bad = [], []
    for i, e in enumerate(raw, 1):
        if not isinstance(e, dict):
            bad.append(f"{FIELD} 第 {i} 条不是对象")
            continue
        team, side, verdict = str(e.get("team") or "").strip(), e.get("side"), e.get("verdict")
        why = []
        if not team:
            why.append("没写队名 team")
        if side not in SIDES:
            why.append(f"side「{side}」不是主或客")
        if verdict not in STORY_VERDICTS:
            why.append(f"verdict「{verdict}」不是 {'/'.join(STORY_VERDICTS)}")
        if why:
            bad.append(f"{FIELD} 第 {i} 条：{'；'.join(why)}")
        else:
            ok.append({"team": team, "side": side, "verdict": verdict})
    return ok, bad


def _t4(packet: dict) -> dict[str, dict]:
    final = packet.get("final") if isinstance(packet.get("final"), dict) else {}
    return {str(int(r["no"])): r for r in final.get("t4") or []
            if isinstance(r, dict) and str(r.get("no", "")).isdigit()}


def fixtures(issue_doc: dict | None) -> dict[str, tuple[str, str]]:
    """`<期>-issue.json` → {场: (主队, 客队)}。"""
    return {str(m["match_no"]): (str(m["home_team"]).strip(), str(m["away_team"]).strip())
            for m in (issue_doc or {}).get("matches") or []
            if isinstance(m, dict) and m.get("match_no") is not None and m.get("home_team") and m.get("away_team")}


def team_side(team: str, home: str, away: str) -> str | None:
    """队名是这场的主还是客：同名，或一个是另一个的简称（官方名常截成三字）；两边都像或都不像 → None。"""
    hits = [side for side, name in (("主", home), ("客", away)) if team == name]
    hits = hits or [side for side, name in (("主", home), ("客", away))
                    if min(len(team), len(name)) >= 2 and (team in name or name in team)]
    return hits[0] if len(hits) == 1 else None


def check_lines(packet: dict, issue: str, *, teams: dict[str, tuple[str, str]] | None = None) -> list[str]:
    """`packet-check` 的提示（只报不拦）：`FROM` 起，t4 每行缺 `collapse_teams` 或写得不合格式的，各一行。
    给了 `teams`（当期对阵，`fixtures`）时另核队名与 `side`：对不上报一行，队名认不出报一行、不猜。"""
    if not str(issue).isdigit() or int(issue) < FROM or not isinstance(packet.get("final"), dict):
        return []
    out = []
    for no, row in sorted(_t4(packet).items(), key=lambda kv: int(kv[0])):
        ok, problems = parse(row)
        for e in ok or []:
            if not teams:
                break
            home, away = teams.get(no) or ("", "")
            side = team_side(e["team"], home, away) if home else None
            if side is None:
                problems.append(f"{FIELD} 队名「{e['team']}」认不出（本场对阵 {home or '缺'}–{away or '缺'}），主客没核")
            elif side != e["side"]:
                problems.append(f"{FIELD} 写「{e['team']}」是{e['side']}队，本场对阵 {home}–{away}，它是{side}队")
        out += [f"final.t4 场 {no} {p}（F26 计数用）" for p in problems]
    return out


def probs(row: dict | None, leg: dict | None) -> dict[str, float] | None:
    """{面: 概率}，三面归一：分析包行 `market` 优先、再退 legs-base `fair`（`final_review.price`）；没价 → None。"""
    from nutmeg.decision.final_review import price

    p = price(row or {}, leg) if row is not None or leg is not None else None
    if not p or sum(p.values()) <= 0:
        return None
    total = sum(p.values())
    return {f: p[f] / total for f in FACES}


def top2(p: dict[str, float]) -> str:
    """价格最大两面（排掉最小面；同价按 3、1、0 次序，`packet_pick.skeleton` 同一读法）。"""
    from nutmeg.decision.packet_pick import skeleton

    return skeleton([p[f] for f in FACES], 2) or ""


def pair_var(p: dict[str, float], a: str, b: str) -> float:
    """两组面活与否之差的方差（按市场价）：q1＋q2−(q1−q2)²，q1＝P(a 有 b 没有)，q2＝P(b 有 a 没有)。"""
    q1 = sum(p[f] for f in a if f not in b)
    q2 = sum(p[f] for f in b if f not in a)
    return q1 + q2 - (q1 - q2) ** 2


def cells(packet: dict, legs: dict, results: list[str]) -> dict:
    """→ {"teams": [队·场], "skip": [说明], "gap": [说明], "entries": 条目数（含没写这一格的行）}。
    队·场＝{no, team, side, own, verdict, opened, outcome（胜/平/负）, p（三面）, fav（是不是热门）, wd, top2}。"""
    from nutmeg.decision.final_review import fav_of

    rows = {str(int(r["no"])): r for r in packet.get("rows") or []
            if isinstance(r, dict) and str(r.get("no", "")).isdigit()}
    legs = legs if isinstance(legs, dict) else {}
    teams, skip, gap, seen = [], [], [], set()
    entries = 0
    for no, t4 in sorted(_t4(packet).items(), key=lambda kv: int(kv[0])):
        ok, problems = parse(t4)
        raw = t4.get(FIELD)
        entries += len(raw) if isinstance(raw, list) else 1
        gap += [f"场 {no}（{p}）" for p in problems]
        if not ok or int(no) > len(results) or results[int(no) - 1] == VOID:
            continue
        for e in ok:
            tag = f"场 {no} {e['team']}（{e['side']}）"
            if e["verdict"] == SKIP_VERDICT:
                skip.append(tag)
                continue
            own = SIDES[e["side"]]
            if (no, own) in seen:
                gap.append(f"{tag} 同一场同一边已有一条，不重复计")
                continue
            p = probs(rows.get(no), legs.get(no))
            if p is None:
                gap.append(f"{tag} 没价")
                continue
            seen.add((no, own))
            opened = results[int(no) - 1]
            outcome = "胜" if opened == own else "平" if opened == "1" else "负"
            teams.append({"no": no, "team": e["team"], "side": e["side"], "own": own,
                          "verdict": e["verdict"], "opened": opened, "outcome": outcome, "p": p,
                          "fav": fav_of(rows.get(no) or {}, legs.get(no)) == own,
                          "wd": "".join(f for f in FACES if f in (own, "1")), "top2": top2(p)})
    return {"teams": teams, "skip": skip, "gap": gap, "entries": entries}


def p_loss(m: dict) -> float:
    return m["p"][_OPP[m["own"]]]


def tallies(issue: str, packet: dict, legs: dict, results: list[str], *, source: str,
            start: int | None = FROM, sale_deadline: str | None = None) -> list[dict]:
    """期计数账十项（`issue_tallies.record` 的参数字典）。`start` 以前的期 / 开奖串不是 14 场 / 没有终审 → []；
    包或终审不是停售前落盘 → 全部只记文字（整期不计）。`start=None` 只给重算用（不看期号与落盘时刻）。"""
    from nutmeg.decision import dissent

    if start is not None and (not str(issue).isdigit() or int(issue) < start):
        return []
    if len(results) != 14 or not isinstance(packet.get("final"), dict):
        return []
    if start is not None and (why := dissent.late(packet, sale_deadline)):
        return [{"counter": c, "hits": None, "total": None, "note": why, "source": source} for c in COUNTERS]
    got = cells(packet, legs, results)
    teams = got["teams"]

    def desc(ms: list[dict]) -> str:
        return "、".join(f"{m['no']} {m['team']}（{m['side']}）开{m['opened']}{m['outcome']}" for m in ms)

    def face_rec(counter: str, ms: list[dict], hit, prob, empty: str, var=None) -> dict:
        if not ms:
            return {"counter": counter, "hits": 0, "total": 0, "note": empty, "source": source}
        e = sum(prob(m) for m in ms)
        v = sum(var(m) for m in ms) if var else sum(prob(m) * (1 - prob(m)) for m in ms)
        return {"counter": counter, "hits": sum(1 for m in ms if hit(m)), "total": len(ms), "expected": e,
                "variance": v, "note": f"{desc(ms)}；市场预期 {e:.2f}", "source": source}

    lost = lambda m: m["outcome"] == "负"  # noqa: E731
    pick = {"fav": lambda m: m["fav"], "dog": lambda m: not m["fav"],
            "home": lambda m: m["side"] == "主", "away": lambda m: m["side"] == "客"}
    out = [face_rec(MAIN, teams, lost, p_loss, "本期 t4 没有计入的被说崩塌的队")]
    for s in STRATA:
        out.append(face_rec(f"collapse.loss.{s}", [m for m in teams if pick[s](m)], lost, p_loss,
                            f"本期没有{_STRATA_ZH[s]}的被说崩塌的队"))
    out.append(face_rec("collapse.draw", teams, lambda m: m["outcome"] == "平", lambda m: m["p"]["1"],
                        "本期 t4 没有计入的被说崩塌的队"))
    out.append(face_rec("collapse.wd", teams, lambda m: m["opened"] in m["wd"],
                        lambda m: sum(m["p"][f] for f in m["wd"]), "本期 t4 没有计入的被说崩塌的队",
                        var=lambda m: pair_var(m["p"], m["wd"], m["top2"])))
    out.append(face_rec("collapse.top2", teams, lambda m: m["opened"] in m["top2"],
                        lambda m: sum(m["p"][f] for f in m["top2"]), "本期 t4 没有计入的被说崩塌的队"))
    n_ok = len(teams) + len(got["skip"])
    out.append({"counter": "collapse.skip", "hits": len(got["skip"]), "total": n_ok,
                "note": "价格逆着故事走、不计：" + "、".join(got["skip"]) if got["skip"] else "本期没有价格逆着故事走的条目",
                "source": source})
    out.append({"counter": "collapse.gap", "hits": len(got["gap"]), "total": got["entries"],
                "note": "缺：" + "；".join(got["gap"]) if got["gap"] else "本期没有缺", "source": source})
    return out


# —— 读数（冻结；内核结账与复盘只调这一份） ————————————————————————————————————

Z975 = 1.959964


def _sum(got: list[dict]) -> dict:
    n = sum(int(r["total"]) for r in got)
    hits = sum(int(r["hits"]) for r in got)
    exp = sum(float(r.get("expected") or 0.0) for r in got)
    bad = sorted({r["issue"] for r in got if int(r["total"]) and not isinstance(r.get("variance"), (int, float))}, key=int)
    if bad:
        raise ValueError(f"计数账这几期缺 variance：{'、'.join(bad)}——先重跑 `nutmeg retro tally auto --issue <期>`")
    var = sum(float(r.get("variance") or 0.0) for r in got)
    if not n:
        return {"n": 0, "hits": hits, "expected": exp, "variance": var, "metric_pp": 0.0, "ci_low_pp": 0.0, "ci_high_pp": 0.0}
    metric = (hits - exp) / n * 100
    half = Z975 * var ** 0.5 / n * 100
    return {"n": n, "hits": hits, "expected": exp, "variance": var, "metric_pp": metric,
            "ci_low_pp": metric - half, "ci_high_pp": metric + half}


def reading(rows: list[dict], *, n_min: int | None = None, issue_from: int = FROM, keep=None) -> dict:
    """登记的主要读数：只读计数账里本模块写的行，不重算逐场。

    - 期：`issue_from` 起、有数的行（整期不计的只有文字的行跳过），`keep(期号)` 为假的跳过（到期之后的期）；
      按期号顺序累计主组队·场，**算到让主组首次满 `n_min` 的那一期为止**，之后的期不进这次读数（只判一次）。
    - 主组：被说崩塌的队输的场数 − 市场预期（Σp负），折成每 100 队·场（pp）；95% 区间＝± 1.96·√Σp(1−p) / n。
      负数＝比价格少输。
    - 并排只作参照（同一批期）：`draw`（平：开出 − 预期）；`pair`（「防它胜平」活 − 「价格最大两面」活：`raw_pp` 原始差，
      `metric_pp` 扣掉市场期望差，区间用 `collapse.wd` 记的两法之差的方差）；`strata`（热门 / 非热门 / 主 / 客，负的读数）。
    → {exp, issues, n, hits, expected, variance, metric_pp, ci_low_pp, ci_high_pp, crossed, draw, pair, strata}"""
    usable = [r for r in rows if str(r.get("issue", "")).isdigit() and int(r["issue"]) >= issue_from
              and str(r.get("counter", "")).startswith(PREFIX)
              and r.get("total") is not None and r.get("hits") is not None
              and (keep is None or keep(str(r["issue"])))]
    main = sorted((r for r in usable if r["counter"] == MAIN), key=lambda r: int(r["issue"]))
    picked, n = [], 0
    for r in main:
        if n_min is not None and n >= n_min:
            break
        picked.append(r)
        n += int(r["total"])
    issues = [r["issue"] for r in picked]
    chosen = set(issues)

    def of(counter: str) -> list[dict]:
        return [r for r in usable if r["counter"] == counter and r["issue"] in chosen]

    wd, t2 = _sum(of("collapse.wd")), _sum([{**r, "variance": r.get("variance", 0.0)} for r in of("collapse.top2")])
    m = wd["n"]
    diff = wd["hits"] - t2["hits"]
    adj = (diff - (wd["expected"] - t2["expected"])) / m * 100 if m else 0.0
    half = Z975 * wd["variance"] ** 0.5 / m * 100 if m else 0.0
    pair = {"n": m, "wd_hits": wd["hits"], "top2_hits": t2["hits"], "wd_expected": wd["expected"],
            "top2_expected": t2["expected"], "raw_pp": diff / m * 100 if m else 0.0,
            "metric_pp": adj, "ci_low_pp": adj - half, "ci_high_pp": adj + half}
    return {"exp": EXP_ID, "issues": issues, **_sum(picked), "crossed": n_min is not None and n >= n_min,
            "draw": _sum(of("collapse.draw")), "pair": pair,
            "strata": {s: _sum(of(f"collapse.loss.{s}")) for s in STRATA}}


# —— 事前登记（读数前不改） ——————————————————————————————————————————————————

REGISTRATION = {
    "name": "被说崩塌的那支队，输得比价格少吗",
    "hypothesis": "终审写下的被说崩塌的那支队（舆论一边倒说它要崩、价格跟着走），实际输球的比例低于市场去水概率给的预期。",
    "groups": "只读终审 t4 每行的结构化字段 collapse_teams（这场被说崩塌的队：队名、主或客、判读；A/a/B/b/C/D 各档都写；同一场两队都被说崩塌的写两条），一条算一个「队·场」。判读是「价格逆着故事走」的不计（另记条数）；作废场不计；没写这一格、队认不出（队名空、主客不是主或客、判读不在「故事已进价 / 故事未进价 / 价格逆着故事走」里）、没价的记缺，不补，也不从 t3 文字或 collapse_buy 去猜；同一场同一边写了两条只算一条。只认停售前落盘的分析包与终审：包、终审与终审修订的时刻都要早于停售，否则整期不计，写明原因。市场价：分析包行 market（出包时记下的去水价，三面归一）优先，没有再用 legs-base 的 fair；热门＝三面最大的面，平局最大的场没有热门（算「不是热门」）。",
    "primary": "被说崩塌的队：输的场数 − 市场预期（各队·场它输的去水概率之和），折成每 100 队·场多输几场（负数＝少输），带 95% 区间（正态近似，方差＝各队·场 p(1−p) 之和）。",
    "baseline": "市场预期（多输 0 场）。并排只作参照：它的平（开出 − 预期）；「防它胜平」（盖它的胜与平）对「价格最大两面」（排掉最小面）的配对差——原始活场差与扣掉市场期望差后的差，带区间；两个分层：它是不是热门、它在主还是客（负的读数）。",
    "from": FROM,
    "read_at": "主组累计满 {n} 个队·场（不按期数；Jun 2026-12-21「300 场（约 67 期）」）",
    "read_at_how": "门槛按「想分辨的最小差别」算：n＝(1.96＋0.84)²·v̄/δ²，双侧 95% 区间、功效 80%，每队·场方差 v̄ 取 0.24（负的概率约 0.4）；三档 每 100 队·场少输 15 / 10 / 8 场 → 90 / 190 / 300 场，按两期速度每期约 4.5 队约 20 / 42 / 67 期；真实效应只有一半时功效约三成。Jun 选 300 场。",
    "unit": "个队·场",
    "verdict": "只判一次，在第一次满门槛的那期复盘后判（按期号顺序累计，算到让主组首次满门槛的那一期为止，之后的期不进这次读数）：区间上界 ≤ 0 → 少输成立；区间下界 > 0 → 方向反了（输得比价格还多）；其余 → 看不出。并排各项同样给区间，只作参照。到期仍不满门槛记作到期、不判方向。",
    "forbidden": "读数前不改「被说崩塌」的认法（读哪一格、哪些不计、哪些记缺）、市场价取哪个字段与怎么退、热门定义、读数算法与门槛；不做票面规则：读数前这条实验不许被引用成任何票面（定稿、人裁清单的倾向与裁决、推荐票、许可、默认动作）的理由；不提前看开出数（账照记，页面、复盘命令与实验结账在满门槛前都只显示进度）。",
    "overlap": "和 F24（对手抓不住时热门没赢多半是平）有重叠：被说崩塌的队是热门、而它没赢时，F24 计的是同一批场里的「平 vs 冷」，本实验计的是这支队「输没输」。两份账分开读，不合并，也不互作证据。",
    "background": "26187、26188 两期被说崩塌的 9 队开出胜 3 平 4 负 2，价格预期 3.0 / 2.3 / 3.7（按价格，9 场里负 ≤2 的机会约 21%）。回测三层都没看到少输：研究标签「崩塌候选」119 场负 −0.2pp [−8.0, +7.6]；开盘到收盘被卖 ≥4pp 的队 780 场负 +0.9pp [−2.3, +4.2]；分析包手记的崩塌故事 41 队负 +3.7pp [−10, +17]。「防它胜平」只在它不是热门时和「价格最大两面」不同，那时价格代理组活率差 −36pp [−43, −29]。只作背景，不计入前瞻计数。",
    "authorization": ("Jun 2026-12-21：「崩塌队『胜平都防』要不要做成票面标记？」→「不做票面规则，只登记成前瞻观察」；"
                      "「若登记前瞻观察，门槛取哪一档？」→「300 场（约 67 期）」；"
                      "「终审要不要加一格结构化的『被说崩塌的队』，让 B 档的也能计进来？」→「加（交 worker 改终审契约）」"),
}
"""事前登记原文。`read_at` 里的 {n} 取 `READ_AT`。"""


def progress(rows: list[dict], issue: str | None = None) -> dict:
    """{n, gate, left, issues, last, skip, gap}：只数队·场与条数，不碰开出数。"""
    keep = [r for r in rows if str(r.get("issue", "")).isdigit() and int(r["issue"]) >= FROM
            and (issue is None or int(r["issue"]) <= int(issue)) and r.get("total") is not None
            and str(r.get("counter", "")).startswith(PREFIX)]
    main = [r for r in keep if r["counter"] == MAIN]
    n = sum(int(r["total"]) for r in main)

    def hits(counter: str) -> int:
        return sum(int(r["hits"]) for r in keep if r["counter"] == counter)

    return {"n": n, "gate": READ_AT, "left": max(0, READ_AT - n), "issues": len({r["issue"] for r in main}),
            "last": max((r["issue"] for r in main), default=None, key=int),
            "skip": hits("collapse.skip"), "gap": hits("collapse.gap")}


def shows(issue: str) -> bool:
    """页尾前瞻实验一节：`FROM` 起加这一栏。"""
    return str(issue).isdigit() and int(issue) >= FROM


def page_column(issue: str, rows: list[dict] | None) -> str:
    """分析包页尾「前瞻实验」一节里这一条的一栏。`FROM` 以前的期 → ""。只写队·场数与条数，不写开出数。"""
    from html import escape as e

    if not shows(issue):
        return ""
    reg = REGISTRATION
    if rows is None:
        body = '<p class="sub">计数账读不到，进度这一期写缺。</p>'
    else:
        g = progress(rows, issue)
        state = "已满门槛，等复盘读数" if g["left"] == 0 else f"还差 {g['left']} 个队·场"
        since = f"已记 {g['issues']} 期，记到第 {g['last']} 期" if g["last"] else "还没有开奖记数的期"
        body = (f'<p class="lab-n"><b>{g["n"]}</b> / {g["gate"]} {e(reg["unit"])}｜{e(state)}</p>'
                f'<p class="sub">{e(since)}；价格逆着故事走、不计 {g["skip"]} 条；缺 {g["gap"]} 条（不补）。'
                f"不做票面规则，读数前不作任何票面的理由。</p>")
    return (f'<div class="lab-col"><h3>{e(reg["name"])}</h3>{body}'
            f'<details class="sec"><summary>登记原文</summary><dl>'
            f'<dt>假设</dt><dd>{e(reg["hypothesis"])}</dd>'
            f'<dt>计哪些队·场</dt><dd>{e(reg["groups"])}</dd>'
            f'<dt>主要读数</dt><dd>{e(reg["primary"])}</dd>'
            f'<dt>对照与参照</dt><dd>{e(reg["baseline"])}</dd>'
            f'<dt>门槛</dt><dd>{e(reg["read_at"].format(n=READ_AT))}。{e(reg["read_at_how"])}</dd>'
            f'<dt>怎么判</dt><dd>{e(reg["verdict"])}</dd>'
            f'<dt>读数前不做</dt><dd>{e(reg["forbidden"])}</dd>'
            f'<dt>和 F24 的重叠</dt><dd>{e(reg["overlap"])}</dd>'
            f'<dt>背景</dt><dd>{e(reg["background"])}</dd>'
            f"</dl></details></div>")
