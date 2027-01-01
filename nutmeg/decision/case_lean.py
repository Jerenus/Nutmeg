# ruff: noqa: E501  （登记口径与说明一行一句，不折行）
"""前瞻实验 F39「相似案例卡：看过几场局面相似的旧比赛，指的那一面比市场价开得多吗」（Jun 2027-01-02 定）。

登记原文只有一份：`experiments/registry/F39.json`。卡由 `experiments/case_card.py lean` 写（粗筛、挑、封存、翻结果、指一面），这里放提示词、
合不合格、计数和读数：`issue_tallies.mechanical` 记 `lean.*`；`rsi grade --exp F39` → `rsi_grading.grade_f39_prospective` → `reading`。

计数口径（登记后、读数前不改），**方向写死：多**：
- **每场必须指一面**：三面里「比市场价给的更容易开出」的那一面，不是最可能的那一面；没有「不动」。把握小 / 中 / 大只并排，不加权。
- **主读数 `lean.win`**：（指的那一面开出的场数 − 市场预期）÷ 场数 × 100。指的正好是热门也照样计。
- **价**：售日 17:15 那一档或更晚的 `legs-base` 去水价，挑案例之前冻进 `pack.json`；不满足整期记缺。
- 一场比赛只算一次，两期都有的取先封存的那张；作废不计。记缺的不补、不重试，`lean.gap` 记缺几场。
- **并排，不判**：指热门 / 平 / 弱方；把握三档；同一批场闭眼押热门；照抄旧场开得最多的面；存价到收盘指的那一面涨几个点；候选库放开前后。
- 满 `READ_AT` 场前只给场数、缺的场数和倾向构成。**不进票、不给终审会话看、不写进分析包**（所以分析包页尾和 `final-retro` 都没有这一条）；
  逐期表只由 `case_card.py score` 出。
"""
from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.collapse_team import _sum
from nutmeg.decision.files import read_json
from nutmeg.decision.s1_situations import FACES
from nutmeg.decision.story_price import _mean, _move_text, closing_p
from nutmeg.decision.system_final import window
from nutmeg.decision.zucai_official import VOID

EXP_ID = "F39"
FROM = 27003
"""计数起点：登记后停售的第一期；登记晚了连同原件往后挪。27001、27002 是旧问法，不计。"""
READ_AT = 480
"""第一次读数门槛（Jun 2027-01-02「480 场」）。"""
VERSION = "cc3"
SHA = "f896b5b71294"
"""挑案例与指一面两段提示的指纹；提示、模型、力度、粗筛办法一改就是换口径，要停掉另登记。"""
MODEL, EFFORT = "claude-opus-5-6", "medium"
FIRST_CUTOFF = "2026-12-23"
"""登记时候选库的截止（只用这天以前开踢的场）；Jun 说冬歇结束以后才往后放，放开前后并排。"""
PASS_REASON = "F39 计数期，Jun 2027-01-02 定"
REGISTRY = Path(__file__).resolve().parents[2] / "experiments" / "registry" / "F39.json"

LEAN = {"主胜": "3", "平": "1", "客胜": "0"}
ZH = {v: k for k, v in LEAN.items()}
SURE = ("小", "中", "大")
LOOK = timedelta(days=3)        # 同两支队、开球差在三天以内算同一场（改期、两期重复）

PREFIX = "lean."
MAIN, CLOSE, GAP, FAV, COPY = "lean.win", "lean.close", "lean.gap", "lean.fav", "lean.copy"
KINDS = {"热门": "k_fav", "平": "k_draw", "弱方": "k_dog"}
SURES = {"小": "s_low", "中": "s_mid", "大": "s_high"}
POOLS = {"放开前": "p_old", "放开后": "p_new"}
STRATA = {**{v: f"指{k}" for k, v in KINDS.items()}, **{v: f"把握{k}" for k, v in SURES.items()}, **{v: f"候选库{k}" for k, v in POOLS.items()}}
COUNTERS = (MAIN, *(f"{MAIN}.{s}" for s in STRATA), FAV, COPY, CLOSE, GAP)
_NOTE = "前瞻实验 F39："
COUNTER_NOTES = {
    MAIN: _NOTE + "案例卡指的那一面开出 / 场（带市场预期；主读数）",
    **{f"{MAIN}.{s}": f"{_NOTE}其中{zh}的场（带市场预期；只并排）" for s, zh in STRATA.items()},
    FAV: _NOTE + "同一批场闭眼押热门，开出 / 场（带市场预期；只并排）",
    COPY: _NOTE + "照抄旧比赛里开得最多的那一面，开出 / 场（带市场预期；并列的不计；只并排）",
    CLOSE: _NOTE + "存价到收盘，指的那一面涨的点数之和（可为负）/ 场（只并排）",
    GAP: _NOTE + "记缺的场 / 这一期的场",
}

LEAN_PROMPT = """一场还没踢的足球赛（target），和几场事先挑好的相似旧比赛（cases）。旧比赛现在带上了赛果、赛后过程（process：进球时刻和方式、红牌、xG、射门，比分类都是主队在前）和当时的判读。挑选在看到赛果之前就定死了，不能换。

target.price 是市场给三面的概率（百分数）。请回答一个问题：主胜、平、客胜里，哪一面真正开出的机会比市场给的更高？

- lean：必须选一面。问的不是哪一面最可能开，是哪一面被市场低估。热门、平、弱方都可以选，没有默认答案。
- 市场价多半已经很准，差别可能很小。这不是不选的理由：差别小，就把 sure 写「小」。
- sure：「小」＝基本在猜；「中」＝旧比赛里有一个说得清的过程，target 具备其中大部分条件；「大」＝不止一场旧比赛是同一个过程，target 条件都具备，而且看得出价格没反映。
- 过程只看 process 里写了的。missing 列的是没有材料的项，不许凭记忆补，也不许当成没发生；goals 是空列表才是没进球。进球方式写「方式没写」就是不知道。
- 三五场的胜负比例本身说明不了多少，要看为什么赢、为什么翻。
- why 两三句：哪几场、什么过程、target 哪里一样、哪里可能不一样。只是在猜就直说在猜。
- wrong_if 一句：出现什么情况说明这个倾向错了。
只按给定格式回 JSON，中文。"""

_TEXT = {"type": "string"}
LEAN_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["lean", "sure", "why", "wrong_if"], "properties": {
    "lean": {"type": "string", "enum": list(LEAN)}, "sure": {"type": "string", "enum": list(SURE)}, "why": _TEXT, "wrong_if": _TEXT}}

def shows(issue) -> bool:
    return str(issue).isdigit() and int(issue) >= FROM


def priced_in_time(built_at, sealed_at, sale_deadline) -> bool:
    """价是不是售日 17:15 那一档以后的，挑案例是不是在它之后、停售之前。读不出 → False，整期记缺。"""
    span, built, sealed = window(sale_deadline), parse_bj(built_at), parse_bj(sealed_at)
    return bool(span and built and sealed) and span[0] <= built <= sealed < span[2]


def card(target: dict, reply: dict, cases: list[dict], *, kickoff: str, sealed_at: str) -> dict:
    """一场的卡：倾向、把握、三面去水价（归一）、旧场开了哪几面。取值不对 → ValueError，这场记缺。"""
    if reply.get("lean") not in LEAN or reply.get("sure") not in SURE:
        raise ValueError(f"倾向或把握写坏了：{reply.get('lean')}／{reply.get('sure')}")
    if not cases:
        raise ValueError("没有案例的场不写倾向，记缺")
    price = {f: float(target["price"][zh]) for zh, f in LEAN.items()}
    total = sum(price.values())
    return {"no": str(target["no"]), "version": VERSION, "prompt_sha": SHA, "home": target["home"], "away": target["away"], "kickoff": kickoff,
            "sealed_at": sealed_at, "fair": {f: p / total for f, p in price.items()}, "fav_face": target["fav_face"],
            "lean_face": LEAN[reply["lean"]], "sure": reply["sure"], "why": reply["why"], "wrong_if": reply["wrong_if"],
            "case_faces": [LEAN.get(c.get("opened")) for c in cases]}


def kind(c: dict) -> str:
    return "平" if c["lean_face"] == "1" else "热门" if c["lean_face"] == c["fav_face"] else "弱方"


def most_cases(c: dict) -> str | None:
    """旧场里开得最多的那一面；并列、缺赛果 → None。"""
    faces = [f for f in c["case_faces"] if f]
    top = sorted(((faces.count(f), f) for f in FACES), reverse=True)
    return top[0][1] if faces and top[0][0] > top[1][0] else None


# —— 读封存的卡 ————————————————————————————————————————————————————

def load(data_dir: Path, issue, sale_deadline) -> tuple[list[dict], dict[str, str], str | None]:
    """→ (能计的卡, {场: 缺的原因}, 整期不计的原因)。只读。"""
    out = Path(data_dir) / "case-cards" / str(issue)
    doc = read_json(out / "pack.json", None)
    every = [str(i) for i in range(1, 15)]

    def whole(why: str):
        return [], dict.fromkeys(every, why), why

    if not isinstance(doc, dict):
        return whole("这一期没跑")
    if (doc.get("version"), doc.get("prompt_sha"), doc.get("model"), doc.get("effort")) != (VERSION, SHA, MODEL, EFFORT):
        return whole(f"不是登记的问法（{doc.get('version')}，提示 {doc.get('prompt_sha')}）")
    signed, packed = parse_bj(doc.get("registered_at")), parse_bj(doc.get("at"))
    if not signed or not packed or packed < signed:
        return whole("挑案例早于登记")
    if not priced_in_time(doc.get("price_at"), doc.get("at"), sale_deadline):
        return whole(f"价不是售日 17:15 那一档以后的，或停售后才挑（价 {doc.get('price_at') or '缺'}，挑 {doc.get('at')}）")
    closes, cards, gap = window(sale_deadline)[2], [], {}
    for no in every:
        if no not in (doc.get("matches") or {}):
            gap[no] = (doc.get("missing") or {}).get(no) or "没进包"
            continue
        c = read_json(out / f"call-{no}.json", None) or {}
        if c.get("lean_face") in FACES:
            if parse_bj(c["sealed_at"]) < closes:
                cards.append({**c, "pool": "放开前" if doc.get("cutoff") == FIRST_CUTOFF else "放开后"})
            else:
                gap[no] = "停售后才封存"
        else:
            gap[no] = c.get("missing") or (read_json(out / f"pick-{no}.json", None) or {}).get("missing") or "没跑完"
    return cards, gap, None


def _same(a: dict, b: dict, key) -> bool:
    if abs(parse_bj(a["kickoff"]) - parse_bj(b["kickoff"])) > LOOK:
        return False
    return all(a[s] == b[s] or (key(a[s]) is not None and key(a[s]) == key(b[s])) for s in ("home", "away"))


def repeats(data_dir: Path, issue, cards: list[dict]) -> dict[str, str]:
    """两期都有的比赛只算先封存的那张 → {本期场号: 先算在哪一期}。只看对方那一期也能计的卡。"""
    from nutmeg.decision.team_load import default_resolver

    root, out, key = Path(data_dir) / "case-cards", {}, None
    for path in sorted(root.glob("*/pack.json")):
        other = path.parent.name
        if other == str(issue) or not shows(other):
            continue
        closes = (read_json(Path(data_dir) / "zucai" / f"{other}-issue.json", {}) or {}).get("sale_deadline")
        for o in load(data_dir, other, closes)[0]:
            key = key or default_resolver()
            for c in cards:
                if parse_bj(o["sealed_at"]) < parse_bj(c["sealed_at"]) and _same(o, c, key):
                    out.setdefault(c["no"], other)
    return out


# —— 期计数账 ——————————————————————————————————————————————————————

def _issue(data_dir: Path, issue, closing, results: list[str], sale_deadline) -> dict:
    """→ {cards: 计入的卡（带 opened、p、close）, gap, why, twice}。作废和重复的不计、也不算缺。"""
    cards, gap, why = load(data_dir, issue, sale_deadline)
    twice = repeats(data_dir, issue, cards) if cards else {}
    out = []
    for c in cards:
        opened = results[int(c["no"]) - 1]
        if c["no"] in twice or opened == VOID:
            continue
        p, last = c["fair"][c["lean_face"]], closing_p(closing, c["no"], c["lean_face"])
        out.append({**c, "opened": opened, "p": p, "last": last, "close": None if last is None else 100 * (last - p)})
    return {"cards": out, "gap": gap, "why": why, "twice": twice}


def tallies(data_dir: Path, issue, closing, results: list[str], *, source: str, sale_deadline=None) -> list[dict]:
    """期计数账各项（`issue_tallies.record` 的参数字典）。`FROM` 以前、开奖串不是 14 场 → []。"""
    if not shows(issue) or len(results) != 14:
        return []
    got = _issue(data_dir, issue, closing, results, sale_deadline)
    gap = {"counter": GAP, "hits": len(got["gap"]), "total": 14, "source": source,
           "note": got["why"] or "；".join(f"场 {no} {why}" for no, why in got["gap"].items()) or "没有缺"}
    if got["why"]:
        return [*({"counter": c, "note": got["why"], "source": source} for c in COUNTERS if c != GAP), gap]
    cards = got["cards"]

    def wins(counter: str, rows: list[dict], face=lambda c: c["lean_face"]) -> dict:
        ps = [c["fair"][face(c)] for c in rows]
        return {"counter": counter, "hits": sum(c["opened"] == face(c) for c in rows), "total": len(rows), "expected": sum(ps),
                "variance": sum(p * (1 - p) for p in ps), "source": source,
                "note": "、".join(f"{c['no']}{ZH[face(c)]}{'开' if c['opened'] == face(c) else '没开'}" for c in rows) or "没有"}

    def label(c: dict) -> tuple[str, str, str]:
        return KINDS[kind(c)], SURES[c["sure"]], POOLS[c["pool"]]

    moved = [c for c in cards if c["close"] is not None]
    lack = [c["no"] for c in cards if c["close"] is None]
    return [wins(MAIN, cards), *(wins(f"{MAIN}.{s}", [c for c in cards if s in label(c)]) for s in STRATA),
            wins(FAV, cards, lambda c: c["fav_face"]), wins(COPY, [c for c in cards if most_cases(c)], most_cases),
            {"counter": CLOSE, "hits": round(sum(c["close"] for c in moved), 4), "total": len(moved), "variance": sum(c["close"] ** 2 for c in moved),
             "source": source, "note": ("、".join(f"{c['no']}{c['close']:+.1f}" for c in moved) or "没有") + (f"；没数：场 {'、'.join(lack)}" if lack else "")},
            gap]


def retro_lines(data_dir: Path, issue, closing, results: list[str], *, sale_deadline=None) -> list[str]:
    """逐期表：只写这一期，`case_card.py score` 出。"""
    got = _issue(data_dir, issue, closing, results, sale_deadline)
    out = [f"{issue} 案例卡逐期表（{EXP_ID}；只记这一期，累计满 {READ_AT} 场前不出；不进票、不写进分析包）", ""]
    if got["why"]:
        return [*out, f"整期记缺：{got['why']}"]
    if cards := got["cards"]:
        out += ["| 场 | 对阵 | 指 | 哪一类 | 把握 | 存价 | 收盘 | 涨跌 | 开 |", "|---|---|---|---|---|---|---|---|---|"]
        out += [f"| {c['no']} | {c['home']}-{c['away']} | {ZH[c['lean_face']]} | {kind(c)} | {c['sure']} | {100 * c['p']:.1f} "
                f"| {'缺' if c['last'] is None else format(100 * c['last'], '.1f')} | {'缺' if c['close'] is None else format(c['close'], '+.1f')} "
                f"| {ZH[c['opened']]}{' ✓' if c['opened'] == c['lean_face'] else ''} |" for c in cards]
        out += ["", f"计 {len(cards)} 场：指的那一面开 {sum(c['opened'] == c['lean_face'] for c in cards)} 场，市场预期 {sum(c['p'] for c in cards):.2f} 场。一期的数说明不了什么。"]
    else:
        out.append("这一期没有能计的场。")
    if got["twice"]:
        out.append("别的期已经算过：" + "、".join(f"场 {no}（{other}）" for no, other in got["twice"].items()))
    out.append("记缺：" + ("；".join(f"场 {no} {why}" for no, why in got["gap"].items()) or "没有"))
    return out


# —— 读数 ——————————————————————————————————————————————————————————

def reading(rows: list[dict], *, n_min: int = READ_AT, issue_from: int = FROM, keep=None) -> dict:
    """登记的读数，只读计数账 `lean.*`：按期号累计到主读数首次满 `n_min` 场的那一期为止，只判一次。没满 `verdict` 写 None。"""
    usable = [r for r in rows if str(r.get("counter", "")).startswith(PREFIX) and r.get("total") is not None
              and str(r.get("issue", "")).isdigit() and int(r["issue"]) >= issue_from and (keep is None or keep(str(r["issue"])))]
    used, n = [], 0
    for r in sorted((r for r in usable if r["counter"] == MAIN), key=lambda r: int(r["issue"])):
        if n >= n_min:
            break
        used.append(r)
        n += int(r["total"])
    chosen = {r["issue"] for r in used}

    def of(counter: str) -> list[dict]:
        return [r for r in usable if r["counter"] == counter and r["issue"] in chosen]

    got, crossed = _sum(used), n >= n_min
    verdict = None if not crossed else "成立" if got["ci_low_pp"] >= 0 else "不成立" if got["ci_high_pp"] < 0 else "看不出"
    return {"exp": EXP_ID, "issues": [r["issue"] for r in used], **got, "crossed": crossed, "verdict": verdict,
            "strata": {s: _sum(of(f"{MAIN}.{s}")) for s in STRATA}, "fav": _sum(of(FAV)), "copy": _sum(of(COPY)), "close": _mean(of(CLOSE))}


def verdict_lines(r: dict) -> list[str]:
    """满门槛时的读数文字；没满 → []。「成立」而闭眼押热门不比卡低时，限定那句一起出。"""
    if r["verdict"] is None:
        return []
    head = {"成立": "成立，赢了市场价", "不成立": "不成立，指的那一面反而开得少", "看不出": "看不出，不等于证明没用"}[r["verdict"]]
    if r["verdict"] == "成立" and r["fav"]["metric_pp"] >= r["metric_pp"]:
        head = "成立，赢了市场价，但看不出是旧比赛的功劳（同一批场闭眼押热门不比它低）"

    def line(g: dict) -> str:
        return (f"{g['n']} 场，开 {g['hits']}、预期 {g['expected']:.1f}，每 100 场 {g['metric_pp']:+.1f}"
                f"（{g['ci_low_pp']:+.1f} 到 {g['ci_high_pp']:+.1f}）") if g["n"] else "没有场"

    return [f"{EXP_ID} 读数：{line(r)} → {head}。", "并排，不判：", f"- 同一批场闭眼押热门：{line(r['fav'])}", f"- 照抄旧比赛开得最多的面：{line(r['copy'])}",
            *(f"- {zh}：{line(r['strata'][s])}" for s, zh in STRATA.items()), f"- 存价到收盘，指的那一面：{_move_text(r['close'])}"]


def progress(rows: list[dict]) -> dict:
    """满门槛前只许看这个：{n, gate, left, issues, last, gap, kinds, sures}，不碰开出的场数。"""
    keep = [r for r in rows if r.get("total") is not None and shows(r.get("issue"))]

    def n(counter: str) -> int:
        return sum(int(r["total"]) for r in keep if r.get("counter") == counter)

    return {"n": n(MAIN), "gate": READ_AT, "left": max(0, READ_AT - n(MAIN)), "issues": sum(r["counter"] == MAIN for r in keep),
            "last": max((str(r["issue"]) for r in keep), default=None, key=int),
            "gap": sum(int(r["hits"]) for r in keep if r["counter"] == GAP),
            "kinds": {k: n(f"{MAIN}.{s}") for k, s in KINDS.items()}, "sures": {k: n(f"{MAIN}.{s}") for k, s in SURES.items()}}


def progress_text(g: dict) -> str:
    return (f"{g['n']}/{g['gate']} 场（{g['issues']} 期；记缺 {g['gap']} 场）；指"
            + "、".join(f"{k} {v}" for k, v in g["kinds"].items()) + "；把握" + "、".join(f"{k} {v}" for k, v in g["sures"].items()))


def registered(data_dir: Path) -> str:
    """内核里这条的登记时刻（只读打开，不建库）。没登记、原件和内核指纹不符、提示指纹不在原件里 → ValueError。"""
    import sqlite3

    from nutmeg.ontology.rsi.models import frozen_hash

    db = Path(data_dir).resolve() / "ontology" / "ontology.db"
    row = None
    if db.is_file():
        with sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True) as con:
            row = con.execute("select created_at, frozen_hash from rsi_experiments where exp_id = ?", (EXP_ID,)).fetchone()
    if row is None:
        raise ValueError(f"{EXP_ID} 还没登记，不开跑")
    doc = json.loads(REGISTRY.read_text(encoding="utf-8"))
    if frozen_hash(doc) != row[1]:
        raise ValueError(f"{EXP_ID} 原件和内核登记的指纹不符，不开跑")
    if SHA not in doc["stop_rule"]:
        raise ValueError("提示词和登记原件写的指纹不符：换提示要停掉另登记")
    return row[0]
