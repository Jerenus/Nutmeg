# ruff: noqa: E501  （说明与 HTML 模板一行一句，不折行）
"""翻车面三档（试行，只展示）：警报 / 放心 / 不亮（Jun 2026-12-29「试行，标『试行，只排阅读顺序』」；26191 起）。

为什么：翻车面的标记在大多数场都亮，Jun 要逐场分辨。回测（`.nutmeg-data/reports/s1-upset-backtest-1229/`
的 `tiers-plan.md`、`tiers.py`、`tiers-report.md`）从 11 个候选里挑出 A6 与 B2。**事后挑的**：只用来排先看哪几场，
不是翻车概率，不当改格理由，不进档位、许可、默认动作、票面，也不许写进旁车 `final`。

定义（与 `tiers.py` 的 A6 / B2 / `tier` 逐条相同；全部机械地从局面卡侧车 `situ-*.json` 与研究原件得出，不要人填）：
- **不分档**：局面卡的比例去水价里没有 ≥45% 的热门（平局最大不算热门）。
- **警报**＝洞在热门、对手有具体打法（`hole_gate3`，含「对手进得了球」）且 热门负担重、对手有办法打（`fatigue_two_step`）。
- **放心**＝洞不在热门（研究 `hole_location` 折成 none / dog）且 热门没有缺阵（`fav_absence` 为否）。它不看负担。
- **判不了**：缺数据、补上可能改结论的（三值逻辑：任一样已经不成立，另一样缺也不影响）。不当不亮。
- **不亮**：其余。
- **两边都有洞**（`rel == "both"`）：放心那半算「洞在热门」，不给放心；警报那半沿用 `hole_gate3`，它只认洞只在热门
  一边，所以也凑不成警报。结果就是不亮。这是回测的口径，照抄。
- 洞位读研究原件，不读包里改写过的「洞」一栏，也不读终审改判后的（Jun 2026-12-29「读研究原件」，和回测口径一致）。
  终审 `final.t1` 的 `hole_side` 和研究不同的场，三档区块与那一场的卡头各写一句（`rejudged`，只展示，出页时现比、不落盘）。

「核心警示 ≥3」（`s1_hot.CORE`，前瞻实验 F27 数的就是热门 ≥57% 的这种场）单独标，不并进三档：三档替不了它。
F20、F23、F27 的口径与 `s1_situations`、`s1_hot` 都不动，这里只读它们算好的标记。

落盘：`judgment packet-page` 出正式页时（不带 `--out`、停售前）把这一期的档位写进旁车 `upset_tiers`。停售后不再写也不再
重算，页面读落盘的那份；没有落盘的，现算并标明。`packet-check` 一行只报不拦（`check`）。
"""
from __future__ import annotations

import html
import json
import re
from datetime import datetime
from pathlib import Path

from nutmeg.decision.s1_hot import CORE
from nutmeg.decision.s1_situations import NAMES
from nutmeg.decision.tier_edge import TIER_LINE

e = html.escape

FROM = 26191
FIELD = "upset_tiers"
VERSION = "A6/B2-v1"
FAV_MIN = TIER_LINE["C"]
ALERT, CALM, DARK, GAP, NA = "警报", "放心", "不亮", "判不了", "不分档"
NOTE = "试行，只排阅读顺序；事后挑的分法，不是翻车概率，不当改格理由"
CORE_LABEL = "核心警示 ≥3"
HOLE_CN = {"none": "没有洞", "dog": "洞在对手", "fav": "洞在热门", "both": "两边都有洞"}


def shown(issue: object) -> bool:
    return str(issue).isdigit() and int(str(issue)) >= FROM


def _and(*xs):
    return False if False in xs else (None if None in xs else True)


def _not(x):
    return None if x is None else not x


def tier(situations: dict, rel: str | None) -> str:
    """局面标记 + 洞在哪一方 → 警报 / 放心 / 不亮 / 判不了。`rel`：none / dog / fav / both，缺是 None。"""
    s = situations
    alert = _and(s.get("hole_gate3"), s.get("fatigue_two_step"))
    if alert:
        return ALERT
    off_fav = None if rel is None else rel in ("none", "dog")
    calm = _and(off_fav, _not(s.get("fav_absence")))
    if alert is None or calm is None:
        return GAP
    return CALM if calm else DARK


def core3(situations: dict) -> bool | None:
    """核心警示 ≥3：已亮 ≥3 条是；补上缺的也到不了 3 条不是；其余 None（核不了）。"""
    vals = [situations.get(k) for k in CORE]
    on, na = sum(x is True for x in vals), sum(x is None for x in vals)
    return True if on >= 3 else (False if on + na < 3 else None)


def _why(t: str, s: dict, rel: str | None) -> tuple[list[str], list[str]]:
    """（触发它的几条，缺的几样）。"""
    if t == ALERT:
        return ["洞在热门", "对手有具体打法", "热门负担重", "对手有办法打"], []
    if t == CALM:
        return [HOLE_CN[rel], "热门没有缺阵"], []
    if t == GAP:
        need = ((s.get("hole_gate3"), "洞在热门时对手有没有具体打法"), (s.get("fatigue_two_step"), "热门负担与对手有没有办法打"),
                (rel, "洞在哪一方"), (s.get("fav_absence"), "热门有没有缺阵"))
        return [], [name for x, name in need if x is None]
    on = [HOLE_CN[rel]] if rel in HOLE_CN else []
    on += [name for k, name in (("hole_gate3", "对手有具体打法"), ("fav_fatigue_high", "热门负担重"),
                                ("fatigue_two_step", "对手有办法打"), ("fav_absence", "热门有缺阵")) if s.get(k) is True]
    return on, []


def row(no: str, card: dict | None, research: dict | None) -> dict:
    """一场 → {no, tier, fav, p, hole, core3, core, on, gap}。`card` 是局面卡，`research` 是研究原件。"""
    from nutmeg.decision.research_view import hole_from_research

    out = {"no": str(no), "tier": GAP, "fav": None, "p": None, "hole": None, "core3": None, "core": [], "on": [], "gap": []}
    fair = (card or {}).get("fair")
    if not isinstance(fair, dict) or not isinstance(card.get("situations"), dict):
        return {**out, "gap": ["局面卡（没有研究或没有价）"]}
    fav = max("310", key=lambda f: fair[f])
    out.update(fav=fav, p=round(float(fair[fav]), 4))
    if fav == "1" or fair[fav] < FAV_MIN:
        return {**out, "tier": NA}
    s = card["situations"]
    rel = (hole_from_research(research or {}, fav) or {}).get("rel")
    rel = rel if rel in HOLE_CN else None
    t = tier(s, rel)
    on, gap = _why(t, s, rel)
    return {**out, "tier": t, "hole": rel, "core3": core3(s), "core": [k for k in CORE if s.get(k) is True], "on": on, "gap": gap}


def rows_of(nos: list[str], situ: dict, research: dict) -> list[dict]:
    """页面视图里的局面卡（`packet_situ.load`）与研究原件 → 逐场档位。"""
    return [row(no, (situ.get(no) or {}).get("card"), (research.get(no) or {}).get("doc")) for no in nos]


def for_page(issue, sidecar: dict, nos: list[str], situ: dict, research: dict, sale_deadline, *,
             now: datetime | None = None) -> dict | None:
    """页面用的一份 → {at, version, rows, frozen, late}；旧期 None。停售后只认落盘的那份，没有才现算（`late`）。"""
    from nutmeg.decision.bj_time import BJ, parse_bj

    if not shown(issue):
        return None
    now = now or datetime.now(BJ)
    closes = parse_bj(sale_deadline)
    late = closes is not None and now >= closes
    kept = sidecar.get(FIELD) if isinstance(sidecar, dict) else None
    if late and isinstance(kept, dict) and isinstance(kept.get("rows"), list):
        return {**kept, "frozen": True, "late": False}
    return {"at": now.isoformat(timespec="seconds"), "version": VERSION, "note": NOTE,
            "rows": rows_of(nos, situ, research), "frozen": False, "late": late}


def save(side: Path, got: dict | None) -> bool:
    """停售前现算的档位写进旁车 `upset_tiers`（只加这一格；逐场没变就不重写）。写了返回 True。"""
    from nutmeg.decision.files import read_json, write_text_atomic

    if not got or got["frozen"] or got["late"]:
        return False
    doc = read_json(side, None)
    if not isinstance(doc, dict):
        return False
    keep = {k: got[k] for k in ("at", "version", "note", "rows")}
    old = doc.get(FIELD)
    if isinstance(old, dict) and all(old.get(k) == keep[k] for k in ("version", "note", "rows")):
        return False
    doc[FIELD] = keep
    write_text_atomic(side, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    return True


# ---------- 页面 ----------

def by_no(got: dict | None) -> dict[str, dict]:
    return {str(r["no"]): r for r in (got or {}).get("rows") or []}


def rejudged(r: dict, final) -> str | None:
    """终审 T1 的 `hole_side`（主 / 客 / 两边 / 无）和三档用的研究洞位不同 → 终审那一种的说法；相同、缺、不分档 → None。"""
    t1 = by_no({"rows": [x for x in (final.get("t1") or []) if isinstance(x, dict) and "no" in x]}) if isinstance(final, dict) else {}
    side = (t1.get(str(r["no"])) or {}).get("hole_side")
    own = {"3": "主", "0": "客"}.get(r.get("fav"))
    if r["tier"] == NA or r.get("hole") not in HOLE_CN or own is None or side not in ("主", "客", "两边", "无"):
        return None
    rel = {"无": "none", "两边": "both", own: "fav"}.get(side, "dog")
    return None if rel == r["hole"] else HOLE_CN[rel]


def _note() -> str:
    return f'<small class="ut-note">{e(NOTE)}</small>'


def _core_chip(r: dict) -> str:
    names = "、".join(NAMES[k] for k in r.get("core") or [] if k in NAMES)
    return f'<span class="ut-core" title="{e(names)}">{CORE_LABEL}</span>' if r.get("core3") else ""


def board_html(r: dict | None) -> str:
    """14 场一览每场一个标签：警报 / 放心 / 判不了；不亮、不分档不出字。核心警示 ≥3 另一个标签。"""
    if not r:
        return ""
    cls = {ALERT: "alert", CALM: "calm", GAP: "gap"}.get(r["tier"])
    tag = f'<span class="ut {cls}">{r["tier"]}</span>{_note()}' if cls else ""
    body = _core_chip(r) + tag
    return f'<div class="c-ut">{body}</div>' if body else ""


def card_html(r: dict | None, final=None) -> str:
    """逐场卡卡头第一行：档位、触发它的几条、固定那句；核心警示 ≥3 另标，写出是哪几条。"""
    if not r:
        return ""
    cls = {ALERT: "alert", CALM: "calm", GAP: "gap"}.get(r["tier"], "dark")
    if r["tier"] == NA:
        why = "没有 ≥45% 的热门"
    elif r["tier"] == GAP:
        why = f"缺：{'、'.join(r['gap'])}"
    elif r["tier"] == DARK:
        why = f"凑不成警报，也不够放心（成立的：{'、'.join(r['on']) or '没有'}）"
    else:
        why = "、".join(r["on"])
    core = ""
    if r.get("core3"):
        core = f'<div>{_core_chip(r)} {e("、".join(NAMES[k] for k in r["core"] if k in NAMES))}<small class="ut-note">单独的标记，不并进三档</small></div>'
    said = rejudged(r, final)
    judged = f'<div class="ut-rejudged">终审改判为{e(said)}，三档按研究原件读（{e(HOLE_CN[r["hole"]])}）</div>' if said else ""
    return f'<div class="c-ut"><div><span class="ut {cls}">{r["tier"]}</span> {e(why)} {_note()}</div>{core}{judged}</div>'


def block_html(got: dict | None, final=None) -> str:
    """14 场一览顶上的三档区块。`data-upset-tiers` 给 `check` 核对页面与旁车。"""
    if not got:
        return ""
    rows = got["rows"]

    def nos(pick) -> str:
        got = "、".join(f'<a href="#m{e(r["no"])}">{e(r["no"])}</a>' for r in rows if pick(r))
        return f"场 {got}" if got else "没有"

    def of(t: str):
        return lambda r: r["tier"] == t

    keys = " ".join(f"{r['no']}:{r['tier']}" for r in rows)
    gaps = "；".join(f"场 {r['no']} 缺{'、'.join(r['gap'])}" for r in rows if r["tier"] == GAP)
    unsure = [r["no"] for r in rows if r["tier"] != NA and r["core3"] is None and r["fav"]]
    said = "；".join(f'<a href="#m{e(r["no"])}">场 {e(r["no"])}</a>（{r["tier"]}）{e(x)}' for r in rows if (x := rejudged(r, final)))
    judged = f'<p class="sub ut-rejudged">终审改判了洞位的场，三档按研究原件读。终审改判为：{said}。</p>' if said else ""
    at = str(got.get("at") or "")[:16].replace("T", " ")
    src = (f"停售前落盘（{at}）" if got.get("frozen") else "停售后现算，没有停售前落盘的档位，不能拿来往后读数" if got.get("late")
           else f"出页时现算（{at}）")
    return f'''<div class="ut-box" id="tiers" data-upset-tiers="{e(keys)}"><h3>翻车面三档<span class="count">试行</span></h3>
<p class="ut-rule">{e(NOTE)}。</p>
<ul><li><span class="ut alert">警报</span> {nos(of(ALERT))}</li>
<li><span class="ut calm">放心</span> {nos(of(CALM))}</li>
<li><span class="ut-core">{CORE_LABEL}</span> {nos(lambda r: r["core3"])}<small class="ut-note">单独的标记，不并进三档</small></li>
<li><span class="ut gap">判不了</span> {nos(of(GAP))}{f'<small class="ut-note">{e(gaps)}</small>' if gaps else ""}</li></ul>
<p class="sub">不亮：{nos(of(DARK))}。不分档（没有 ≥45% 的热门）：{nos(of(NA))}。{e(f"核心警示缺数、核不了：场 {'、'.join(unsure)}。") if unsure else ""}{e(src)}。</p>{judged}
<details class="sec"><summary>怎么分</summary><p class="sub">警报：洞在热门、对手有具体打法、热门负担重、对手有办法打，四样同时成立。放心：洞不在热门，而且热门没有缺阵（不看负担）。其余不亮；缺数据的写「判不了」。两边都有洞的场，不给放心，也凑不成警报。洞在哪一方读研究原件，和包里改写过的「洞」一栏可能不一样。</p></details></div>'''


def fold_html(items: list[tuple[str, str]]) -> str:
    """逐场卡里常亮标记的折叠块：[(名字, 已转义的 HTML)]；没有 → 空串。"""
    if not items:
        return ""
    body = "".join(f"<li><b>{e(name)}</b>：{text}</li>" for name, text in items)
    return (f'<details class="sec ut-fold"><summary>几乎每场都亮的标记：{e("、".join(name for name, _ in items))}（点开看）</summary>'
            f"<ul>{body}</ul></details>")


_REAL_IN = re.compile(r"·真实(?=·)|·价内(?=·)")


def plain_flip(text) -> str:
    """一览里的翻车面文字去掉常亮的「真实」「价内」两格；弱、强、未价照留（全文在逐场卡第 3 格）。"""
    return _REAL_IN.sub("", str(text or ""))


CSS = """
.ut,.ut-core{display:inline-block;font-size:13px;font-weight:700;line-height:1.5;padding:0 8px;white-space:nowrap}
.ut.alert{background:var(--hit);color:var(--bg)}
.ut.calm{box-shadow:inset 0 0 0 2px var(--ok);color:var(--ok)}
.ut.gap,.ut.dark{box-shadow:inset 0 0 0 1px var(--line);color:var(--muted)}
.ut-core{box-shadow:inset 0 0 0 2px var(--hit);color:var(--hit)}
.ut-note{margin-left:6px}
.ut-box{margin:14px 0 20px;padding:12px 14px;background:var(--panel)}
.ut-box h3{margin-top:0}
.ut-box ul{list-style:none;margin:8px 0;padding:0;display:grid;gap:6px}
.ut-rule{margin:6px 0;font-weight:600}
.row .c-ut{grid-column:2 / -1;display:flex;flex-wrap:wrap;gap:4px 8px;align-items:center}
.row .c-ut .ut-note{margin-left:0}
details.card>summary>.c-ut{grid-column:1 / -1;display:grid;gap:4px;font-size:14px}
.ut-fold ul{margin:4px 0 8px;padding-left:18px;font-size:13.5px}
@media (max-width:820px){
  .row .c-ut{grid-column:1 / -1}
  details.card>summary>.c-ut{grid-row:1}
  details.card>summary>.c-name,details.card>summary>.c-act{grid-row:2}
  details.card>summary>.c-faces{grid-row:3}
}
"""


# ---------- packet-check ----------

_LEAN = re.compile(r"翻车面三档|警报档|放心档|三档[^，。；]{0,6}(?:警报|放心)|" + FIELD)


def check(sidecar: dict, issue, page: str | None) -> list[str]:
    """`packet-check` 的提示（只报不拦）：档位缺没缺、和页面一不一致、`final` 里有没有拿三档当依据。旧期 → []。"""
    if not shown(issue) or not isinstance(sidecar, dict):
        return []
    got = sidecar.get(FIELD)
    want = {str(r.get("no")): r.get("tier") for r in got.get("rows") or []} if isinstance(got, dict) else {}
    nos = [str(r["no"]) for r in sidecar.get("rows") or [] if isinstance(r, dict) and r.get("no")]
    if not want:
        out = ["⚠ 翻车面三档：旁车没有 upset_tiers，停售前跑一次 judgment packet-page（不带 --out）会写上（只报不拦）"]
    else:
        parts, bad = [], False
        for t in (ALERT, CALM, GAP):
            hit = [n for n, x in want.items() if x == t]
            parts.append(f"{t} {'场 ' + '、'.join(hit) if hit else '没有'}")
        if miss := [n for n in nos if n not in want]:
            bad = True
            parts.append(f"缺场 {'、'.join(miss)}")
        hit = re.search(r'data-upset-tiers="([^"]*)"', page or "")
        if page is None:
            parts.append("页面还没出")
        elif hit is None:
            bad = True
            parts.append("页面上没有三档区块，重出页面")
        else:
            on_page = dict(x.split(":", 1) for x in hit.group(1).split())
            diff = [n for n in sorted({*want, *on_page}, key=int) if want.get(n) != on_page.get(n)]
            bad = bad or bool(diff)
            parts.append(f"和页面不一致：场 {'、'.join(diff)}，重出页面" if diff else "和页面一致")
        out = [("⚠ " if bad else "") + "翻车面三档（试行）：" + "；".join(parts) + "（只报不拦）"]
    if words := sorted(set(_LEAN.findall(json.dumps(sidecar.get("final") or {}, ensure_ascii=False)))):
        out.append(f"⚠ final 里提到了三档（{'、'.join(words)}）：三档只排阅读顺序，不能当票面依据（只报不拦）")
    return out
