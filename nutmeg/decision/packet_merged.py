"""分析包的「合并展示」：同向同事件的决策项并成一行（2026-12-14 Jun 定「按建议合并展示」）。

依据 `.nutmeg-data/reports/2026-12-14-tier-decision-stats.md`「同向同事件合并建议」：

1. **弱方能进球**：B/b ②（对手 xG 真低，取反）、③（翻车路径标弱且无固定招，取反）、研究 q3a、
   翻车面标签（弱 / 真实）说的是同一件事——合成一个结论加来源；来源之间不一致写「来源不一」。
   2026-12-14 Jun「弱方能进球降成小字」：页上不再独立一行，放在「洞在热门」行下一行小字，不带同档历史。
2. **洞在热门**分级：0 无 → 1 洞在锚方 → 2 且弱方能进球（两道门，q3a ✓）→ 3 且翻车标真实（F20）。
   原来分开的「洞位锚方 / 两道门 / F20」三个标记在展示上合成一行，价内 / 未价写在后面。
3. **否决项**（热门阵容 / 研究可信度组）：底部格 / 锚方 fail / 预警 ≥2，写法与判定都照 `packet_doc.licence`
   （否决项口径），这里只并成一行。26184 及以前的包许可仍按条数口径，这一行只展示。
4. **研究与市场分歧**：⑤（一致性同向）与「打架」是包含关系（⑤ 把打架与中性都记 ✗），合成一行。

本模块只读行与 legs-base 已有的字段，不改许可、阈值、默认动作或逐条记账；`experiments/tier_decision_stats.py`
用同一组函数给历史场分组（`--merged-json`），页面上「同档历史」一行就读那份 JSON。
"""
# ruff: noqa: E501  （HTML 模板与读数一行一句，不折行）
from __future__ import annotations

import re

FACE_SIDE = {"3": "home", "0": "away"}
HOLE_WORDS = {0: "无", 1: "洞在锚方", 2: "洞在锚方 + 弱方能进球（两道门）", 3: "两道门 + 翻车标真实（F20）"}
MERGED_KEYS = ("scores", "hole", "veto", "fight")
MERGED_CN = {"scores": "弱方能进球", "hole": "洞在热门", "veto": "否决项", "fight": "研究与市场打架"}
# 历史分组用的「成立」：弱方能进球＝结论是；洞在热门＝≥1 级（洞在锚方）；否决项＝有任一项；打架＝打架
EVENT_CN = {"scores": "弱方能进球＝是", "hole": "洞在热门 ≥1 级", "veto": "有否决项", "fight": "打架"}


def _mark(row: dict, i: int) -> str | None:
    from nutmeg.decision.packet_doc import row_marks

    v = row_marks(row).get(str(i))
    return v if v in ("✓", "✗", "?") else None


def flip_label(text) -> str | None:
    """翻车面「弱方·标签·价态·机制 → 面」的标签：real / weak / strong；认不出 None。"""
    s = str(text or "")
    if re.search(r"·真实", s) or "强/真实" in s:
        return "real"
    if re.search(r"·弱(·|$)", s):
        return "weak"
    if re.search(r"·强·", s):
        return "strong"
    return None


def q3a_of(row: dict, leg: dict | None) -> bool | None:
    """研究 q3a（弱方能进球）：legs-base `q3a_opponent_scores` 优先；没有就读旁车 c1.q3a 的 ✓/✗。"""
    lq = (leg or {}).get("license_questions") or {}
    if isinstance(lq.get("q3a_opponent_scores"), bool):
        return lq["q3a_opponent_scores"]
    c1 = row.get("c1") if isinstance(row.get("c1"), dict) else {}
    text = str(c1.get("q3a") or "").lstrip()
    return True if text.startswith("✓") else False if text.startswith("✗") else None


def scores(row: dict, leg: dict | None) -> dict:
    """弱方能进球 → {value: True/False/None, conflict, sources: [(标签, 推出的值)], text}。
    value 只在可判的来源全都一致时给；有矛盾 value=None、conflict=True。"""
    src: list[tuple[str, bool | None]] = []
    q = q3a_of(row, leg)
    src.append(("q3a " + {True: "✓", False: "✗", None: "缺"}[q], q))
    if row.get("tier") in ("B", "b"):
        for i, what in ((2, "②"), (3, "③")):
            m = _mark(row, i)
            implied = None if m in (None, "?") else (m == "✗")      # ②/③ 成立＝弱方进不了球
            src.append((f"{what}{m or '缺'}", implied))
    flip = flip_label(row.get("flip"))
    word = {"real": "真实", "weak": "弱", "strong": "强"}.get(flip or "", "缺")
    src.append((f"翻车{word}", None if flip is None else flip != "weak"))
    known = {v for _, v in src if v is not None}
    conflict = len(known) > 1
    value = None if conflict or not known else known.pop()
    head = "来源不一" if conflict else {True: "是", False: "否", None: "缺"}[value]
    return {"value": value, "conflict": conflict, "sources": src,
            "text": f"{head}（{' · '.join(label for label, _ in src)}）"}


def hole_side(text) -> str | None:
    """`hole` 文字的洞位：anchor / dog / both / none；写的是队名或认不出 None。"""
    s = str(text or "").strip()
    if not s:
        return None
    for cn, key in (("锚方", "anchor"), ("弱方", "dog"), ("两边", "both")):
        if s.startswith(cn):
            return key
    return "none" if s.startswith("无") else None


def hole_priced(row: dict, leg: dict | None) -> str | None:
    text = str(row.get("hole") or "")
    flags = [str(f) for f in row.get("flags") or []]
    if "未价" in text or "洞未价" in flags:
        return "未价"
    if "价内" in text:
        return "价内"
    got = ((leg or {}).get("_hole") or {}).get("priced_in")
    return {True: "价内", False: "未价"}.get(got)


def hole_level(row: dict, leg: dict | None, fav: str) -> dict:
    """洞在热门的级别（0–3）→ {level, text, parts}。level None＝洞位核不了（写的是队名且研究里没有洞位）。
    1＝洞在锚方（旁车 `hole` 以「锚方」开头；没写洞位时看研究 `_hole.side` 是不是热门一方）；
    2＝且研究 q3a ✓（两道门，与 `issue_tallies.two_gates` 同读法）；3＝且翻车面标真实（F20）。"""
    hs = hole_side(row.get("hole"))
    hole_leg = (leg or {}).get("_hole") or {}
    if hs is not None:
        on_fav = hs == "anchor"
    elif hole_leg.get("side"):
        on_fav = hole_leg.get("side") == FACE_SIDE.get(fav)
    else:
        on_fav = None
    flags = [str(f) for f in row.get("flags") or []]
    f20 = any("洞在热门" in f for f in flags)
    q = q3a_of(row, leg)
    real = flip_label(row.get("flip")) == "real"
    if on_fav is None:
        level = None
    elif not on_fav:
        level = 0
    elif q is not True:
        level = 1
    else:
        level = 3 if real else 2
    priced = hole_priced(row, leg)
    if level is None:
        text = "缺（洞位写的不是锚方/弱方，研究里也没有洞位）"
    else:
        word = HOLE_WORDS[level]
        if level == 3 and row.get("tier") not in ("A", "B", "b"):
            word = word.replace("（F20）", "")          # F20 监测格只算 ≥57% 的热门
        text = f"{level} 级 · {word}" + (f" · {priced}" if priced and level else "")
    notes = []
    if f20 and level == 3:
        notes.append("旗标已写 F20")
    if f20 and level is not None and level < 3:
        notes.append("旗标写了 F20，但机械读到的级别不到 3")
    if level == 1 and q is None:
        notes.append("q3a 缺，两道门判不了")
    return {"level": level, "priced": priced, "f20_flag": f20,
            "text": text + (f"（{'；'.join(notes)}）" if notes else "")}


def vetoes(row: dict, leg: dict | None) -> dict:
    """否决项一行：照 `packet_doc.licence(rule='veto')` 的三条（底部格 / 锚方 fail / 预警 ≥2）。
    B/b 档以外不判许可，只列锚方 fail 与预警；研究缺 → value None。"""
    from nutmeg.decision.packet_doc import VETO_TIERS, VETO_WARN_MIN, licence, licence_warnings

    warns = licence_warnings(leg)
    if row.get("tier") in VETO_TIERS:
        got = licence(row, leg, rule="veto")
        items = [v for v in got["vetoes"] if v not in ("条件缺", "研究缺（锚方/预警核不了）")]
        missing = [v for v in got["vetoes"] if v not in items]
    else:
        items = []
        if warns is not None:
            if "锚方 fail" in warns:
                items.append("锚方 fail")
            if len(warns) >= VETO_WARN_MIN:
                items.append(f"预警 {len(warns)} 项（{'、'.join(warns)}）")
        missing = [] if warns is not None else ["研究缺（锚方/预警核不了）"]
    value = True if items else (None if missing else False)
    single = [w for w in warns or [] if w != "锚方 fail" and len(warns or []) < VETO_WARN_MIN]
    text = "；".join(items) if items else ("缺：" + "；".join(missing) if missing else "无")
    if single:
        text += f"（另有预警 1 项：{single[0]}，不到 2 项不算）"
    if row.get("tier") not in VETO_TIERS:
        text += "（非 B/b 档不判许可，只展示）"
    return {"value": value, "items": items, "text": text}


def fight(row: dict) -> dict:
    """研究与市场分歧：「打架」与 ⑤ 一行写完（⑤ ✗ 包含打架与中性）。"""
    cons = str(row.get("consistency") or "").strip()
    flags = [str(f) for f in row.get("flags") or []]
    word = next((w for w in ("打架", "同向", "中性") if cons.startswith(w)), None)
    if word is None and "打架" in flags:
        word = "打架"
    five = _mark(row, 5) if row.get("tier") in ("B", "b") else None
    value = None if word is None else word == "打架"
    text = (word or "缺") + (f"（⑤{five}）" if five else "")
    return {"value": value, "text": text}


def fav_face(p: list[float] | None) -> str | None:
    """市场 3/1/0 → 热门面（平局最大不算热门，返回 None）。"""
    if not p or len(p) != 3:
        return None
    face = "310"[max(range(3), key=lambda i: p[i])]
    return None if face == "1" else face


def merged(row: dict, leg: dict | None, fav: str | None) -> dict:
    """一场的四个合并行。`fav` 是热门面（3/0）；平局最大或没价时洞级判不了。"""
    hole = hole_level(row, leg, fav) if fav else {"level": None, "priced": None, "f20_flag": False,
                                                  "text": "缺（没有热门面）"}
    return {"scores": scores(row, leg), "hole": hole, "veto": vetoes(row, leg), "fight": fight(row)}


def event(m: dict, key: str) -> bool | None:
    """历史分组用：某个合并行算不算「成立」（见 EVENT_CN）。判不了 None。"""
    if key == "hole":
        lv = m["hole"]["level"]
        return None if lv is None else lv >= 1
    return m[key]["value"]


# ───────────────────────── 页面：同档历史与排版 ─────────────────────────

SMALL_N = 10
# 已并进合并行的旗标：一览里不再单列成标签（只是不重复显示，旗标本身照旧写在旁车里）
MERGED_FLAG_WORDS = ("F20", "洞在热门", "洞未价", "锚方fail", "锚方 fail", "崩塌候选", "轮换", "预警",
                     "打架", "底部格", "全不成立", "F21")


def is_merged_flag(flag) -> bool:
    return any(w in str(flag) for w in MERGED_FLAG_WORDS)


def price_of(leg: dict | None, p: list[float] | None) -> list[float] | None:
    """历史分档用的价：legs-base fair 比例去水（与 tier_decision_stats 同口径），没有再用页面的 3/1/0。"""
    fair = (leg or {}).get("fair") or (leg or {}).get("prior") or {}
    if all(isinstance(fair.get(k), (int, float)) for k in ("home", "draw", "away")):
        tot = sum(float(fair[k]) for k in ("home", "draw", "away"))
        if tot > 0:
            return [100 * float(fair[k]) / tot for k in ("home", "draw", "away")]
    return p


def raw_tier(price: list[float] | None) -> str | None:
    from nutmeg.decision.tier_edge import tier_of

    fav = fav_face(price)
    return tier_of(max(price) / 100) if fav and price else None


def load_history(path) -> dict | None:
    from nutmeg.decision.files import read_json

    doc = read_json(path, None) if path else None
    return doc if isinstance(doc, dict) and doc.get("kind") == "tier-decision-merged-history" else None


def window_text(history: dict | None, issue) -> str:
    if not history:
        return ""
    first, last = history.get("first"), history.get("last")
    s = str(issue or "")
    has_this = s.isdigit() and isinstance(last, int) and int(s) <= last
    return (f"样本 {first}–{last}（{history.get('issues', '?')} 期 {history.get('rows', '?')} 场，"
            f"{'含本期' if has_this else '不含本期'}，样本内）")


def _pct(x) -> str:
    return "—" if x is None else f"{100 * x:.0f}%"


def _grp(g: dict, label: str) -> str:
    n = g.get("n") or 0
    if not n:
        return f"{label} 0 场"
    small = "（样本少）" if n < SMALL_N else ""
    return f"{label} {n} 场{small}，热门开 {_pct(g.get('open_fav'))}（市场 {_pct(g.get('mkt_fav'))}）"


def history_line(history: dict | None, tier: str | None, key: str, value) -> str:
    """一行「同档历史：成立 n 场，热门开 x%（市场 y%）；不成立 m 场，……」。本场所在的那组加粗。"""
    if not history:
        return "同档历史：缺"
    cell = ((history.get("tiers") or {}).get(tier or "") or {}).get("items", {}).get(key)
    if not cell:
        return f"同档历史：缺（原始档 {tier or '缺'} 没有读数）"
    yes, no = _grp(cell["yes"], "成立"), _grp(cell["no"], "不成立")
    if value is True:
        yes = f"<b>{yes}</b>"
    elif value is False:
        no = f"<b>{no}</b>"
    tail = []
    if key == "scores" and cell.get("conflict"):
        tail.append(f"来源不一 {cell['conflict']} 场不计")
    elif cell.get("unknown"):
        tail.append(f"判不了 {cell['unknown']} 场不计")
    return f"同档历史（{EVENT_CN[key]}）：{yes}；{no}" + (f"；{'，'.join(tail)}" if tail else "")


def level_line(history: dict | None, tier: str | None, level) -> str:
    levels = ((history or {}).get("tiers") or {}).get(tier or "", {}).get("hole_levels") or {}
    if not levels:
        return ""
    parts = []
    for lv in range(4):
        g = levels.get(str(lv)) or {}
        n = g.get("n") or 0
        txt = f"{lv} 级 {n} 场" + (f" 热门开 {_pct(g.get('open_fav'))}（市场 {_pct(g.get('mkt_fav'))}）" if n else "")
        parts.append(f"<b>{txt}</b>" if lv == level else txt)
    return "逐级：" + " · ".join(parts)


def card_block(m: dict, row: dict, tier: str | None, history: dict | None, issue, esc, *,
               priced: bool = True) -> str:
    """逐场卡顶上的「合并读数」：三行结论 + 每行同档历史，「洞在热门」下一行小字弱方能进球。`esc` 是 html.escape。
    `priced=False`（26191 起）：洞行不写几乎每场都有的「价内」（收进折叠块），「未价」照写。"""
    from nutmeg.decision.packet_doc import licence_rule

    veto_note = ("（26185 起口径；本期许可仍按条数，只展示）"
                 if row.get("tier") in ("B", "b") and licence_rule(issue) != "veto" else "")
    lines = (
        ("hole", "洞在热门", m["hole"]["text"] if priced else m["hole"]["text"].replace(" · 价内", "", 1), event(m, "hole"), level_line(history, tier, m["hole"]["level"])),
        ("veto", "否决项", m["veto"]["text"] + veto_note, m["veto"]["value"], ""),
        ("fight", "研究与市场", m["fight"]["text"], m["fight"]["value"], ""),
    )
    win = window_text(history, issue)
    head = (f"同档＝原始档 {esc(tier or '缺')}（按 legs-base 去水价重算）· {esc(win)}" if history else
            "同档历史：缺（没有 tier-history 数据；出页前跑 "
            "<code>experiments/tier_decision_stats.py --last &lt;期-1&gt; --no-report --merged-json …</code>）")
    if history and tier and row.get("tier") and tier != row.get("tier"):
        head += f"　包里写 {esc(str(row['tier']))} 档，历史按原始档 {esc(tier)} 取"
    out = []
    for key, label, text, value, extra in lines:
        cls = "conf" if key == "scores" and m["scores"]["conflict"] else ("y" if value else "n" if value is False else "q")
        hist = history_line(history, tier, key, value) if history else ""
        out.append(f'<div class="mg-row"><span class="mg-k">{esc(label)}</span>'
                   f'<span class="mg-v {cls}">{esc(text)}</span>'
                   + (f'<span class="mg-h">{hist}{"<br>" + extra if extra else ""}</span>' if hist else "")
                   + "</div>")
        if key == "hole":
            out.append(scores_sub(m, esc))
    out.append(fatigue_line(m.get("fatigue"), esc))
    return (f'<div class="merged" aria-label="合并读数"><div class="mg-head"><b>合并读数</b>'
            f'<span>同向同事件并成一行，逐条记账照旧（2026-12-14 Jun 定）</span></div>'
            f'{"".join(out)}<div class="sub mg-win">{head}</div></div>')


def fatigue_line(f: dict | None, esc) -> str:
    """翻车两步（2026-12-15 Jun：先疲劳、再看对手能不能抓；`fatigue_upset`）。两步成立才占一整行、
    标红；只成立一步、热门不疲劳、缺（判不了）都只写一行小字（Jun：只有疲劳、对手抓不住的不加分，最多写一句）。
    缺的写明缺哪一项（12-15 晚 Jun：缺上一场信息的要记成「缺」）。
    独立于洞在热门 / 否决项 / F20，不改它们的级别与许可。"""
    if not f:
        return ""
    if f.get("state") == "yes":
        return (f'<div class="mg-row"><span class="mg-k">翻车两步</span>'
                f'<span class="mg-v y">{esc(f["text"])}</span>'
                f'<span class="mg-h">只展示、独立记账（期计数账 fatigue2.*，26185 起）；不改洞级、否决项与许可</span></div>')
    return f'<div class="mg-sub">翻车两步：{esc(f.get("text") or "缺")}</div>'


def scores_sub(m: dict, esc) -> str:
    """洞在热门行下面一行小字「弱方能进球：结论（来源…）」——2026-12-14 Jun「弱方能进球降成小字」：
    不再独立一行、不带同档历史；来源与「来源不一」照写，旁车与 `--merged-json` 的分组照旧。"""
    cls = " conf" if m["scores"]["conflict"] else ""
    return f'<div class="mg-sub{cls}">弱方能进球：{esc(m["scores"]["text"])}</div>'


def scores_word(m: dict) -> str:
    sc = m["scores"]
    return "来源不一" if sc["conflict"] else {True: "是", False: "否", None: "缺"}[sc["value"]]


def board_chips(m: dict, esc, *, lit: bool = True) -> str:
    """14 场一览里的合并标签：洞在热门级别、否决项、打架；弱方能进球降成末尾小字（2026-12-14）。
    `lit=False`（26191 起，由 `upset_tier` 的三档标签接替）：洞在热门级别与疲劳两步不在一览出现，只在逐场卡。"""
    sc = m["scores"]
    chips = []
    lv = m["hole"]["level"] if lit else 0
    if lv:
        chips.append((f"洞在热门 {lv} 级" + (f"·{m['hole']['priced']}" if m["hole"]["priced"] else ""),
                      "hot" if lv >= 2 else ""))
    elif lv is None:
        chips.append(("洞在热门 缺", ""))
    if m["veto"]["items"]:
        chips.append(("否决项：" + "；".join(m["veto"]["items"]), "hot"))
    if m["fight"]["value"]:
        chips.append(("打架", ""))
    fat = (m.get("fatigue") or {}) if lit else {}
    if fat.get("short"):
        chips.append((fat["short"], "hot"))
    elif fat.get("state") and fat.get("yes") is None:      # 可能两步成立、缺数据：写「缺」，不标红
        chips.append(("疲劳两步 缺", ""))
    sub = f'<small class="msub{" conf" if sc["conflict"] else ""}">弱方能进球 {esc(scores_word(m))}</small>'
    return "".join(f'<span class="mchip {cls}">{esc(t)}</span>' for t, cls in chips) + sub


def tier_table(entries: list[dict], history: dict | None, issue, esc) -> str:
    """「本期各档决策项分布」：本期每个原始档几场、各合并项成立几场，旁边是同档历史的开出比例。
    `entries` 每项 {no, tier（原始档）, m}。"""
    from nutmeg.decision.tier_edge import TIER_ORDER

    rows = []
    for t in TIER_ORDER:
        mine = [x for x in entries if x["tier"] == t]
        if not mine:
            continue
        sc_yes = sum(1 for x in mine if x["m"]["scores"]["value"] is True)
        sc_no = sum(1 for x in mine if x["m"]["scores"]["value"] is False)
        sc_mix = sum(1 for x in mine if x["m"]["scores"]["conflict"])
        h1 = sum(1 for x in mine if (x["m"]["hole"]["level"] or 0) >= 1)
        h2 = sum(1 for x in mine if (x["m"]["hole"]["level"] or 0) >= 2)
        h3 = sum(1 for x in mine if (x["m"]["hole"]["level"] or 0) >= 3)
        veto = sum(1 for x in mine if x["m"]["veto"]["value"] is True)
        fight_n = sum(1 for x in mine if x["m"]["fight"]["value"] is True)
        nos = "、".join(x["no"] for x in mine)
        hist = "缺"
        if history:
            cell = ((history.get("tiers") or {}).get(t) or {})
            g = cell.get("all") or {}
            if g.get("n"):
                hist = (f"{g['n']} 场 · 开 {_pct(g['open_fav'])}/{_pct(g['open_draw'])}/{_pct(g['open_dog'])}"
                        f" · 市场 {_pct(g['mkt_fav'])}/{_pct(g['mkt_draw'])}/{_pct(g['mkt_dog'])}")
                its = cell.get("items") or {}
                rates = []
                for k in ("hole", "veto"):
                    y = (its.get(k) or {}).get("yes") or {}
                    if y.get("n"):
                        rates.append(f"{EVENT_CN[k]} {y['n']} 场开 {_pct(y['open_fav'])}（市场 {_pct(y['mkt_fav'])}）")
                hist += "<br><small>" + "；".join(rates) + "</small>" if rates else ""
        rows.append(f"<tr><th scope='row'>{esc(t)}</th><td>{len(mine)}<br><small>{esc(nos)}</small></td>"
                    f"<td>{sc_yes} / {sc_no} / {sc_mix}</td><td>{h1} · {h2} · {h3}</td><td>{veto}</td>"
                    f"<td>{fight_n}</td><td>{hist}</td></tr>")
    if not rows:
        return ""
    win = window_text(history, issue) if history else "同档历史缺"
    return (f'<div class="tiertab"><h3>本期各档决策项分布<span class="count">原始档</span></h3>'
            f'<div class="scroll"><table><thead><tr><th>档</th><th>本期场数</th><th>弱方能进球<br><small>是 / 否 / 来源不一</small></th>'
            f'<th>洞在热门<br><small>≥1 · ≥2 · 3 级</small></th><th>有否决项</th><th>打架</th>'
            f'<th>同档历史 热/平/冷<br><small>{esc(win)}</small></th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            '<p class="sub">档按 legs-base 去水价重算（原始档，与同档历史同口径），可能与包里写的档不同。'
            '否决项在 B/b 档是许可口径的三条（底部格 / 锚方 fail / 预警 ≥2），别的档只数锚方 fail 与预警 ≥2。'
            '历史读数是样本内的：否决项规则是从同一窗口读出来定的，只能当分布看。只展示，不改默认动作。</p></div>')
