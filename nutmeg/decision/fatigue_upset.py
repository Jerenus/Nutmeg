"""翻车两步：先疲劳，再看对手能不能抓（2026-12-15 Jun 拍板的读法）。

Jun 的逻辑：**先找疲劳程度高的队，再看对手有没有能力抓住这些弱点；两条都成立，才进入翻车和
反面信号的因子。** 只有疲劳、对手抓不住的不加分，最多在附录写一句。

第一步「疲劳」（每队一个读数，翻车主体是热门，弱方也读）——只用台账与研究里已有的事实，规则写死：

| 信号 | 读法 | 出处 |
|---|---|---|
| 休息 | 休息 ≤3 天，或比对手少休 ≥2 天（两样说的是同一件事，只记一条） | 台账 `rest_days`（与系统一「热门短休」「热门少休」同线）；任一方 >30 天按缺赛程处理 |
| 密集 | 14 天 4–5 场 | 台账 `matches_14d`（`team_load.CONGESTED`）；>5 场按台账重复计数处理，不读 |
| 周中欧战/杯赛·轮换窗口 | 上一场是洲际或杯赛且休息不超过 4 天；或研究说这一方有轮换窗口 | 研究 `schedule.<side>_prev` 赛事名 + 台账；`F_rotation` 答这一方，或锚方 `q5_no_rotation_window=false`（q5 的定义就是欧战/杯赛后 ≤4 天，所以并成一条） |
| 伤停叠加 | 上面任一条成立、且中轴缺人 | 锚方读 `S_spine_intact=no` 或 `q1_spine=false`；非锚方读 `F_absence_<side>=yes`（只当放大器，不单独算疲劳） |

分级：0 条＝**无**，1 条＝**中**，≥2 条＝**高**。台账没有这一方的休息天数（或 >30 天＝赛程缺）时，已经
数到 ≥2 条就是高（再多数据只会更多），否则写 **unknown**——缺数据不写「无」、不当作不疲劳。长途客场
没有稳定来源，不进规则（研究文字里有也不读）。台账的已知毛病：多源归日不一会把同一场记两次
（14 天记到 6–8 场）、赛程缺时休息天数虚长（35–160 天），所以有上面两道读数闸。

第二步「对手能抓」（抓热门疲劳的是弱方）：

| 信号 | 读法 |
|---|---|
| 能进球 | 研究 q3a ✓（`q3a_opponent_scores=true`；没有读旁车 `c1.q3a`） |
| 路线真实 | 研究 `underdog_path` 是这一方、`strength` 为 real/strong；或旁车翻车面标真实/强 |
| 打疲劳的路线 | `underdog_path.routes` 里有压迫/逼抢/反抢/转换/反击/速度/身后/冲击 一类（定位球、低位拖平不算：
  定位球在 462 条路线里出现 197 次，几乎场场有，分不开；拖平不是抓疲劳） |

否定：q3a ✗ 且（B/b ② ✓ 对手 xG 真低，或路线弱/没有）→ **无**。否则 3 条＝**高**、2 条＝**中**、≤1 条＝**无**；
q3a、路线、翻车面三样都缺 → **unknown**。

两步合成（`state`）：**热门疲劳＝高 且 对手能抓 ≥中** → `yes`（两步成立，进翻车读数；Jun 原话「先找
疲劳程度高的队」）；热门疲劳 ≥中、但不到高或对手抓不住 → `partial`（只成立一步，不加分，附录一句）；
热门疲劳＝无 → `no`；热门疲劳 unknown → `unknown`（对手能抓 unknown 而热门疲劳高的也记 `unknown`）。

**只展示、只记账**：不改许可、否决项、阈值、默认动作，不改 F18/F20 等已登记列的定义；接入点是合并读数
新增的独立一行、14 场一览的标签、推荐票核对的提示、以及期计数账的新列 `fatigue2.*`（26185 起）。
切线（≥2 条＝高、门槛「高 × ≥中」）是 2026-12-15 定的默认值，**没有回测过**（样本内回看见
`experiments/fatigue_upset_lookback.py`，只当分布看）；12-14 的外部预筛里「休息 ≤3 天」
「比对手少休 ≥2 天」单独都没过（RULEBOOK「〇」后段），两步合起来是 Jun 的假说，要靠前瞻账读。
"""
# ruff: noqa: E501  （规则表与读数一行一句，不折行）
from __future__ import annotations

import re

from nutmeg.decision.s1_situations import LESS_REST, SHORT_REST, competition_kind
from nutmeg.decision.team_load import CONGESTED, GAP_SUSPECT_DAYS

FATIGUE_FROM = 26185                 # 期计数账 `fatigue2.*` 从这一期起记（合并日之后第一期）
EURO_REST_MAX = 4                    # 周中欧战/杯赛：上一场到本场不超过 4 天（同许可 ④ 的机械判）
DENSE_MAX = 5                        # 14 天超过 5 场＝台账重复计数（物理上踢不了），不读
LEVELS = ("无", "中", "高")
UNKNOWN = "unknown"
_SIDES = {"3": ("home", "away"), "0": ("away", "home")}
_SIDE_CN = {"home": "主", "away": "客"}
EXPLOIT_ROUTE = re.compile(
    r"压迫|逼抢|反抢|高压|高位|转换|反击|速度|身后|冲击|打穿|快攻|"
    r"press|counter|transition|pace|in behind|runs? behind", re.I)


def _level(n: int) -> str:
    return LEVELS[min(n, 2)]


def _rank(level: str | None) -> int:
    return LEVELS.index(level) if level in LEVELS else -1


def _side_load(load_row: dict | None, side: str) -> dict:
    got = (load_row or {}).get(f"{side}_load")
    return got if isinstance(got, dict) else {}


def _rubric(leg: dict | None, item: str):
    got = (((leg or {}).get("rubric") or {}).get("items") or {}).get(item)
    return got.get("answer") if isinstance(got, dict) else None


def _rest(load: dict) -> int | None:
    got = load.get("rest_days")
    return got if isinstance(got, int) and not isinstance(got, bool) and got <= GAP_SUSPECT_DAYS else None


def _spine_gap(side: str, leg: dict | None, anchor: str | None) -> bool:
    """伤停叠加只认中轴：锚方读 S_spine_intact / q1_spine，另一方读 F_absence_<side>。"""
    if side == anchor:
        q1 = ((leg or {}).get("license_questions") or {}).get("q1_spine")
        return _rubric(leg, "S_spine_intact") == "no" or q1 is False
    return _rubric(leg, f"F_absence_{side}") == "yes"


def _anchor(leg: dict | None, research: dict | None, fav_side: str | None) -> str | None:
    side = (research or {}).get("anchor_side") or _rubric(leg, "S_anchor_side")
    return side if side in ("home", "away") else fav_side


def fatigue(side: str, *, load_row: dict | None, leg: dict | None = None,
            research: dict | None = None, anchor: str | None = None) -> dict:
    """一队的疲劳读数 → {level: 无/中/高/unknown, signals: [...], missing: [...], text}。"""
    opp = "away" if side == "home" else "home"
    mine, theirs = _side_load(load_row, side), _side_load(load_row, opp)
    rest, opp_rest = _rest(mine), _rest(theirs)
    signals: list[str] = []
    missing: list[str] = []
    if isinstance(rest, int):
        # 短休与少休常是同一个事实（自己休 3 天、对手休 6 天），并成一条「休息」
        rest_bits = [f"短休 {rest} 天"] if rest <= SHORT_REST else []
        if isinstance(opp_rest, int) and rest - opp_rest <= LESS_REST:
            rest_bits.append(f"比对手少休 {opp_rest - rest} 天")
        if rest_bits:
            signals.append("·".join(rest_bits))
    else:
        missing.append("台账休息天数")
    n14 = mine.get("matches_14d")
    if isinstance(n14, int) and CONGESTED <= n14 <= DENSE_MAX:
        signals.append(f"14 天 {n14} 场")
    # 周中欧战/杯赛与轮换窗口说的是同一件事（q5 的定义就是「欧战/杯赛后 ≤4 天且停售前无名单」），
    # 只记一条，不重复加分
    prev = str(((research or {}).get("schedule") or {}).get(f"{side}_prev") or "").strip()
    midweek = []
    if prev:
        kind = competition_kind(prev)
        if kind in ("continental", "cup") and not (isinstance(rest, int) and rest > EURO_REST_MAX):
            midweek.append("上一场" + ("欧战/洲际" if kind == "continental" else "杯赛"))
    elif research is not None:
        missing.append("研究上一场")
    rot = _rubric(leg, "F_rotation")
    q5 = ((leg or {}).get("license_questions") or {}).get("q5_no_rotation_window")
    if rot in (side, "both") or (side == anchor and q5 is False):
        midweek.append("轮换窗口")
    if midweek:
        signals.append("·".join(midweek))
    if signals and _spine_gap(side, leg, anchor):
        signals.append("叠加中轴缺人")
    if "台账休息天数" in missing and len(signals) < 2:
        level = UNKNOWN
    else:
        level = _level(len(signals))
    body = "、".join(signals) if signals else "无信号"
    tail = f"；缺{'、'.join(missing)}" if missing else ""
    return {"level": level, "signals": signals, "missing": missing,
            "text": f"{level}（{body}{tail}）"}


def exploit(dog: str, *, row: dict | None = None, leg: dict | None = None) -> dict:
    """弱方能不能抓热门的疲劳 → {level, signals, text}。"""
    from nutmeg.decision.packet_merged import _mark, flip_label, q3a_of

    row = row or {}
    q3a = q3a_of(row, leg)
    path = ((leg or {}).get("strength_balance") or {}).get("underdog_path")
    path = path if isinstance(path, dict) and path.get("side") in (dog, None) else None
    flip = flip_label(row.get("flip"))
    strength = (path or {}).get("strength")
    real = (bool((path or {}).get("exists")) and strength in ("real", "strong")) or flip in ("real", "strong")
    routes = [str(x) for x in (path or {}).get("routes") or []]
    hits = [x for x in routes if EXPLOIT_ROUTE.search(x)]
    signals = []
    if q3a is True:
        signals.append("q3a ✓ 能进球")
    if real:
        signals.append("路线真实")
    if hits:
        signals.append("打疲劳的路线：" + "、".join(hits[:2]))
    xg_low = row.get("tier") in ("B", "b") and _mark(row, 2) == "✓"
    weak_path = path is None or not path.get("exists") or strength == "weak"
    if q3a is None and path is None and flip is None:
        level = UNKNOWN
    elif q3a is False and (xg_low or weak_path):
        level = "无"
    else:
        level = "高" if len(signals) >= 3 else "中" if len(signals) == 2 else "无"
    neg = [x for x, on in (("q3a ✗", q3a is False), ("② 对手 xG 真低", xg_low),
                           ("路线弱或没有", path is not None and weak_path)) if on]
    body = "、".join(signals + neg) or "无信号"
    return {"level": level, "signals": signals, "text": f"{level}（{body}）"}


def two_step(row: dict, leg: dict | None, *, load_row: dict | None, research: dict | None,
             fav: str | None) -> dict:
    """一场的翻车两步 → {state, fav, dog, exploit, text, short}。`fav` 是热门面（3/0）；没有热门
    （平最大或没价）→ state None。"""
    if fav not in _SIDES:
        return {"state": None, "fav": None, "dog": None, "exploit": None,
                "text": "缺（没有热门面）", "short": None}
    fav_side, dog_side = _SIDES[fav]
    anchor = _anchor(leg, research, fav_side)
    f_fav = fatigue(fav_side, load_row=load_row, leg=leg, research=research, anchor=anchor)
    f_dog = fatigue(dog_side, load_row=load_row, leg=leg, research=research, anchor=anchor)
    ex = exploit(dog_side, row=row, leg=leg)
    high = f_fav["level"] == "高"
    grab = _rank(ex["level"]) >= 1
    if high and grab:
        state = "yes"
    elif f_fav["level"] == UNKNOWN or (high and ex["level"] == UNKNOWN):
        state = UNKNOWN
    elif _rank(f_fav["level"]) >= 1:
        state = "partial"
    else:
        state = "no"
    head = {"yes": "两步成立", "partial": "只成立一步（不加分）",
            "no": "热门不疲劳", UNKNOWN: "判不了（缺数据）"}[state]
    text = (f"{head}：热门（{_SIDE_CN[fav_side]}）疲劳 {f_fav['text']} × 对手能抓 {ex['text']}"
            f"；弱方疲劳 {f_dog['text']}")
    short = {"yes": f"疲劳两步·高×{ex['level']}", "partial": None, "no": None, UNKNOWN: None}[state]
    return {"state": state, "fav": f_fav, "dog": f_dog, "exploit": ex, "text": text, "short": short}


def research_of(view: dict, no: str) -> dict | None:
    """页面 view 里这一场的研究原件（`packet_page._per_match`）。"""
    study = (view.get("research") or {}).get(str(no)) or {}
    doc = study.get("doc")
    return doc if isinstance(doc, dict) else None


def of_view(view: dict, row: dict, fav: str | None) -> dict:
    """页面 view 里一场的两步读数（台账、研究原件、legs-base 都取 `packet_page.load` 已读的）。"""
    no = str(row["no"])
    return two_step(row, (view.get("legs") or {}).get(no),
                    load_row=(view.get("load_rows") or {}).get(no),
                    research=research_of(view, no), fav=fav)


def load_inputs(data_dir, issue: str, nos: list[str]) -> tuple[dict, dict]:
    """不走页面时（期计数账）取两步要的输入：台账行 {场号: 行}、研究原件 {场号: doc}。"""
    from pathlib import Path

    from nutmeg.decision.files import read_json
    from nutmeg.decision.packet_page import _per_match

    zdir = Path(data_dir) / "zucai"
    raw = (read_json(zdir / f"{issue}-team-load.json", {}) or {}).get("rows") or {}
    rows = raw.values() if isinstance(raw, dict) else raw
    load_rows = {str(r.get("key", "")).rpartition("-")[2]: r for r in rows if isinstance(r, dict)}
    issue_doc = read_json(zdir / f"{issue}-issue.json", {}) or {}
    _, studies = _per_match(Path(data_dir), str(issue), nos, issue_doc)
    return load_rows, {no: s["doc"] for no, s in studies.items() if isinstance(s.get("doc"), dict)}
