"""系统一·决定成败的样本库与「最像的 k 场」（2026-12-15，Jun「四块都做」③）。

Jun 2026-12-15：「相比统计结果，我更希望得到的是预测阶段的判断信号和一些曾经决定过成败的样本给决策
模型的那个感觉。」本模块在已有的两张对照（分析包 §1d 同格历史、§1e 死亡同构对位，都读样本表）之上扩：
同一份样本表、同一套局面标签（`s1_situations`，v2 含洞级、否决项预警、翻车两步），加上实票的致死格，
按写死的规则给出「最像的 k 场」和它们当时的结局。**这是描述，不是概率修正**：不进 belief、不改档位、
许可、默认动作；k 与相似度权重是 2026-12-15 定的默认值，**没有回测过**。

**样本**＝样本表里研究为前瞻（`research.prospective=True`）、有赛果的场（按 主、客、开球日 去重）；
价先取读判时价、再体彩价、再判读时的市场先验（`belief.market`，足彩独有场只有这一份）。

**一场的赛前信号向量**＝档位（修正去水热门概率按 `tier_edge.TIER_LINES`）＋ 局面标签里亮着的那些
（价格结构、赛事类型、赛程、研究判断、洞级、否决项预警、翻车两步、往后攒的观察项）＋ 赛事类型 ＋ 热门概率。

**决定过成败**（一场可以有几个标）：
- `signal_upset` 信号亮了、热门没打出（平或冷）；`signal_held` 信号亮了、热门照样打出——「信号」＝
  `WARN` 里任一条（对热门不利、出现率不到三成的研究判断与结构）；
- `slip_death` 实票致死格：已付款的实票（`betslips.jsonl`，`purchased=true`）在这一场的选项没盖住赛果
  （竞彩只认胜平负 `had` 腿；足彩按期号 + 场次）；
- `research_death` 研究票形死：研究表态的票形（单 / 双 / 包）被开出排除面或单选未开（与 §1e
  `experiments/dead_match_align.py` 的「死」同一条规则）。

**相似度**（确定性规则）：只在**同档位**、开球日早于目标场的样本里找；分数＝两场「信号集」（亮着的标签，
去掉档位与赛事类型几条）的 Jaccard 重合度 ＋ 0.25 ×（赛事类型相同）。同分按热门概率差小、开球日近、
key 排。取前 `K` 场，给开出分布（热门胜 / 平 / 冷，对照这 k 场市场概率的合计）与决定成败标的计数，
并报同档候选场数（样本数）。

**F27 计数场遮住开出**（2026-12-21 Jun「局面卡『最像的 k 场』里，F27 计数的场要不要也遮住赛果？」→
「遮住」）：样本库给每场记 `f27`（≥57% 热门、`s1_hot.f27_blind`：登记后开球、核心警示 ≥3），`nearest` 的
清单行带上它；**展示前过一遍 `blind`**：这些行仍占邻居位、不换人，开出、决定成败标写「开出遮住（F27 计数场）」，
开出分布、市场合计与标的计数只算没遮的行（另报遮了几场），免得从合计反推。`nearest` 本身的数（开球前留存、
`s1_check` 的读数）不变。
"""
# ruff: noqa: E501  （说明与输出文字一行一句）
from __future__ import annotations

import dataclasses
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from nutmeg.decision import tier_edge
from nutmeg.decision.betslip import ZUCAI_CHANNELS
from nutmeg.decision.entities import load_team_alias_table, pair_key
from nutmeg.decision.files import read_json
from nutmeg.decision.s1_hot import f27_blind, is_hot
from nutmeg.decision.s1_situations import (
    FACES,
    NAMES,
    MatchView,
    competition_kind,
    situations,
    view_from_sample,
)

K = 10                      # 最像的几场（没回测过的默认值）
KIND_WEIGHT = 0.25          # 赛事类型相同的加分（没回测过的默认值）
BANDS = ("A", "B", "b", "C", "D")
WARN = ("anchor_fail", "warn2", "fatigue_two_step", "hole_fav_unpriced", "crash_candidate",
        "fav_overpriced", "turmoil", "two_way", "fav_obs_open")
"""「信号亮了」认这些标签：对热门不利、且在前瞻样本里出现率不到三成的研究判断与结构（锚方 fail、否决项
预警 ≥2、翻车两步成立、洞在热门且未价、崩塌候选、研究说热门高估、更衣室动荡、两头不稳、热门有开着的
观察项）。出现率过三成的（洞在热门 1–3 级、弱方路线真实、两边缺阵、中轴不完整、有情境旗）几乎场场亮，
不当「亮」，但仍进相似度。价格档位、赛事类型、赛程负荷不算信号。
（这里用的是 2026-12-24 以前的名字，新名对照见 `s1_situations.FORMER`；「翻车两步」现在的出现率已近四成。）"""
_NOT_SIGNAL = {"band_A", "band_B", "band_b", "band_C", "cup", "continental", "national"}
TAGS = {"signal_upset": "信号亮·热门没打出", "signal_held": "信号亮·热门打出",
        "slip_death": "实票致死", "research_death": "研究票形死"}
_SEL = {"home": "3", "draw": "1", "away": "0"}


@dataclass
class Case:
    """样本库里的一场。"""

    key: str
    day: str
    name: str
    competition: str | None
    kind: str | None
    band: str
    fav: str
    p_fav: float
    fair_c: dict
    on: frozenset
    face: str | None = None
    tags: list[str] = field(default_factory=list)
    slips: list[str] = field(default_factory=list)
    zucai: str | None = None
    f27: bool = False           # F27 计数范围的场：展示时遮住开出（`blind`）

    @property
    def signals(self) -> frozenset:
        return frozenset(x for x in self.on if x not in _NOT_SIGNAL)

    @property
    def outcome(self) -> str | None:
        """热门胜 fav / 平 draw / 冷 dog（热门是平局最大时，开平记 fav）。"""
        if self.face is None:
            return None
        if self.face == self.fav:
            return "fav"
        return "draw" if self.face == "1" else "dog"


def band_of(v: MatchView) -> str:
    return tier_edge.tier_of(v.fair_c[v.fav])


def _view(row: dict, scores: dict) -> MatchView | None:
    v = view_from_sample(row, scores)
    if v is not None:
        return v
    market = (row.get("belief") or {}).get("market")
    if not market:
        return None
    v = view_from_sample({**row, "price_read_time": {"fair": market}}, scores)
    return dataclasses.replace(v, price_src="market") if v else None


def _ticket(rs: dict) -> set | None:
    """研究票形 → 面集合；未知 / 不完整表态 None（`dead_match_align.ticket` 同规则）。"""
    structure = rs.get("stance_structure")
    if structure == "full":
        return set(FACES)
    face = rs.get("stance_face")
    if face not in FACES:
        return None
    if structure == "single":
        return {face}
    cover = rs.get("stance_cover")
    if structure == "double" and cover in FACES and cover != face:
        return {face, cover}
    return None


def slip_deaths(data_dir: Path | None) -> tuple[dict, dict]:
    """实票致死格：({(期, 场号): [单号]}, {(日, 竞彩场次): [单号]})。只认已付款、选项没盖住赛果的腿；
    赛果在这里不判（样本库对上赛果后再判），只记每一腿选了哪些面。"""
    zc: dict[tuple, list] = {}
    jc: dict[tuple, list] = {}
    if data_dir is None:
        return zc, jc
    path = Path(data_dir) / "betslips.jsonl"
    if not path.exists():
        return zc, jc
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            slip = json.loads(line)
            if not slip.get("purchased"):
                continue
            ch = slip.get("channel")
            for leg in slip.get("legs") or []:
                faces = {_SEL[s] for s in leg.get("selections") or [] if s in _SEL}
                if not faces or leg.get("market") not in ("had", None):
                    continue
                item = (slip.get("slip_id"), "".join(sorted(faces, key=FACES.index)))
                if ch in ZUCAI_CHANNELS and slip.get("issue"):
                    zc.setdefault((str(slip["issue"]), str(leg.get("key"))), []).append(item)
                elif ch == "jczq":
                    jc.setdefault((str(slip.get("placed_at") or "")[:10], str(leg.get("key"))),
                                  []).append(item)
    return zc, jc


def _jczq_slips(jc: dict, code: str | None, day: str | None) -> list:
    """竞彩腿：场次号 + 下单日，下单日离板面日不超过 2 天的取最近的一天。"""
    if not code or not day:
        return []
    d0 = date.fromisoformat(day)
    best = None
    for (d, c), items in jc.items():
        if c != code or not d:
            continue
        gap = abs((date.fromisoformat(d) - d0).days)
        if gap <= 2 and (best is None or gap < best[0]):
            best = (gap, items)
    return best[1] if best else []


def build(samples: Path, scores: Path | None = None, *, data_dir: Path | None = None,
          forward: dict | None = None) -> list[Case]:
    """样本表 → 样本库（前瞻研究的场；有没有赛果都收，查询时只用有赛果且早于目标场的）。"""
    sc = read_json(scores, {}) if scores else {}
    zc, jc = slip_deaths(data_dir)
    table = load_team_alias_table()
    groups: dict[tuple, list[tuple[dict, MatchView]]] = {}
    with open(samples, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            if (row.get("research") or {}).get("prospective") is not True:
                continue
            v = _view(row, sc or {})
            if v is None or not v.day:
                continue
            if forward and row.get("match_id") in forward:
                v = dataclasses.replace(v, extra=forward[row["match_id"]])
            key = (pair_key(row["home"], row.get("away") or "", v.day, table) if row.get("home")
                   else (row["key"],))
            groups.setdefault(key, []).append((row, v))
    out = []
    for members in groups.values():
        row, v = max(members, key=lambda m: (m[1].face is not None, m[1].price_src != "market"))
        s = situations(v)
        on = frozenset(k for k, x in s.items() if x)
        case = Case(key=row["key"], day=v.day, name=f"{row.get('home') or '?'}-{row.get('away') or '?'}",
                    competition=v.competition, kind=competition_kind(v.competition),
                    band=band_of(v), fav=v.fav, p_fav=round(v.fair_c[v.fav], 4),
                    fair_c={f: round(x, 4) for f, x in v.fair_c.items()}, on=on, face=v.face)
        case.f27 = v.fav != "1" and is_hot(v.fair, v.fav) and f27_blind(s, v.day)
        z = row.get("zucai") or {}
        if z.get("issue"):
            case.zucai = f"{z['issue']}-{z.get('no')}"
        if case.face is not None:
            lit = bool(case.signals & set(WARN))
            if lit:
                case.tags.append("signal_held" if case.outcome == "fav" else "signal_upset")
            legs = list(zc.get((str(z.get("issue")), str(z.get("no"))), [])) if z.get("issue") else []
            legs += _jczq_slips(jc, row.get("jczq_code"), row.get("date"))
            dead = sorted({sid for sid, faces in legs if case.face not in faces})
            if dead:
                case.tags.append("slip_death")
                case.slips = dead
            t = _ticket(row.get("research") or {})
            if t is not None and case.face not in t:
                case.tags.append("research_death")
        out.append(case)
    out.sort(key=lambda c: (c.day, c.key))
    return out


def case_from_view(v: MatchView, *, key: str, name: str) -> Case:
    """一场还没开的比赛（打分时的视图）→ 查询用的 Case。"""
    s = situations(v)
    return Case(key=key, day=v.day or "", name=name, competition=v.competition,
                kind=competition_kind(v.competition), band=band_of(v), fav=v.fav,
                p_fav=round(v.fair_c[v.fav], 4), fair_c={f: round(x, 4) for f, x in v.fair_c.items()},
                on=frozenset(k for k, x in s.items() if x))


def similarity(q: Case, c: Case) -> float:
    a, b = q.signals - {"band_D"}, c.signals - {"band_D"}
    union = a | b
    jac = 1.0 if not union else len(a & b) / len(union)
    return round(jac + (KIND_WEIGHT if q.kind is not None and q.kind == c.kind else 0.0), 4)


def nearest(q: Case, library: list[Case], k: int = K) -> dict:
    """最像的 k 场：同档、早于目标场开球日、有赛果。返回清单、开出分布与样本数。"""
    pool = [c for c in library if c.band == q.band and c.face is not None and c.day < q.day
            and c.key != q.key]
    ranked = sorted(pool, key=lambda c: (-similarity(q, c), abs(c.p_fav - q.p_fav),
                                         _neg_day(c.day), c.key))
    top = ranked[:k]
    dist = Counter(c.outcome for c in top)
    expect = {"fav": sum(c.p_fav for c in top),
              "draw": sum(c.fair_c["1"] if c.fav != "1" else 0.0 for c in top)}
    expect["dog"] = len(top) - expect["fav"] - expect["draw"]
    tags = Counter(t for c in top for t in c.tags)
    return {"band": q.band, "pool": len(pool), "k": len(top),
            "close": sum(1 for c in pool if similarity(q, c) >= 0.5),
            "query_signals": sorted(q.signals),
            "outcomes": {o: dist.get(o, 0) for o in ("fav", "draw", "dog")},
            "expected": {o: round(x, 2) for o, x in expect.items()},
            "tags": {t: tags.get(t, 0) for t in TAGS},
            "rows": [{"key": c.key, "day": c.day, "name": c.name, "competition": c.competition,
                      "zucai": c.zucai, "p_fav": c.p_fav, "face": c.face, "outcome": c.outcome,
                      "p_draw": c.fair_c["1"] if c.fav != "1" else 0.0, "f27": c.f27,
                      "score": similarity(q, c), "shared": sorted(q.signals & c.signals),
                      "tags": list(c.tags), "slips": list(c.slips)} for c in top]}


BLIND = "开出遮住（F27 计数场）"


def blind(near: dict | None) -> dict | None:
    """展示用的副本：F27 计数场（行上 `f27`）仍占邻居位，开出、决定成败标遮住；开出分布、市场合计、标的
    计数只算没遮的行，`masked` 记遮了几场。没有要遮的行就原样返回。"""
    if not near or not any(r.get("f27") for r in near.get("rows") or []):
        return near
    rows = [dict(r, face=None, outcome=None, tags=[], slips=[], blind=True) if r.get("f27") else r
            for r in near["rows"]]
    shown = [r for r in rows if not r.get("blind")]
    dist = Counter(r["outcome"] for r in shown)
    fav = sum(r["p_fav"] for r in shown)
    draw = sum(r.get("p_draw") or 0.0 for r in shown)
    tags = Counter(t for r in shown for t in r["tags"])
    return {**near, "rows": rows, "k_shown": len(shown), "masked": len(rows) - len(shown),
            "outcomes": {o: dist.get(o, 0) for o in ("fav", "draw", "dog")},
            "expected": {"fav": round(fav, 2), "draw": round(draw, 2),
                         "dog": round(len(shown) - fav - draw, 2)},
            "tags": {t: tags.get(t, 0) for t in TAGS}}


def _neg_day(day: str) -> int:
    return -date.fromisoformat(day).toordinal()


def summary(library: list[Case]) -> dict:
    done = [c for c in library if c.face is not None]
    tags = Counter(t for c in done for t in c.tags)
    return {"cases": len(library), "with_result": len(done),
            "first": done[0].day if done else None, "last": done[-1].day if done else None,
            "bands": dict(Counter(c.band for c in done)),
            "tags": {t: tags.get(t, 0) for t in TAGS},
            "decisive": sum(1 for c in done if c.tags)}


OUT_CN = {"fav": "热门胜", "draw": "平", "dog": "冷"}


def describe(near: dict) -> str:
    """一行读法：k 场开出分布对照市场合计、决定成败标的计数、样本数。"""
    o, x = near["outcomes"], near["expected"]
    tags = "、".join(f"{TAGS[t]} {n}" for t, n in near["tags"].items() if n) or "无"
    m = near.get("masked") or 0
    shown = (f"；其中 {m} 场是 F27 计数场，开出遮住，下面的分布只算其余 {near['k_shown']} 场" if m else "")
    n = near["k_shown"] if m else near["k"]
    return (f"同档 {near['band']} 候选 {near['pool']} 场（重合度 ≥0.5 的 {near['close']} 场），取最像的 {near['k']} 场{shown}："
            f"热门胜 {o['fav']} / 平 {o['draw']} / 冷 {o['dog']}（这 {n} 场市场合计 "
            f"{x['fav']:.1f} / {x['draw']:.1f} / {x['dog']:.1f}）；决定成败标：{tags}")


def names(ids) -> str:
    return "、".join(NAMES.get(i, i) for i in ids) or "—"
