"""决策树样本表构建器（2026-10-19，Jun 要求「历史数据修复」）。

只做三件事：取数、对齐、确定性派生。**不做新的取证**——每一格都来自当时落盘的文件，
并带 provenance（来源文件 / 采集时刻 / 是否早于开球）。看过赛果再补写的研究不进本表。

输出：
  experiments/decision-samples-v1.jsonl   一行一场（按内核 match_id 去重，竞彩∪足彩）
  experiments/decision-samples-v1.coverage.md  每列的非空数与起止日期

用法：uv run python experiments/decision_samples_build.py [--from 2026-05-18] [--to <默认今天>]
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime

from nutmeg.data.prices import devig  # 去水只许一处（tests/test_single_source.py，2026-10-19 接入）
from nutmeg.data.team_aliases import load_club_team_aliases
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.entities import load_team_alias_table, resolve_team
from nutmeg.decision.final_review import sample_marks
from nutmeg.decision.research_view import (  # noqa: F401  2026-12-01 挪出，训练与打分共用
    hole_from_research,
    prospective,
    research_block,
)
from nutmeg.decision.zucai_identity import load_channel_map

D = ".nutmeg-data"
FACES = ("3", "1", "0")
KEY = {"3": "home", "1": "draw", "0": "away"}
ZUCAI_PRICE_FROM = "2026-12-31"
"""足彩独有的深研场从哪个北京开球日起写「读判时价」「体彩价」「赛程损耗」三格
（Jun 2026-12-30「补，只从补上那天往后记」）。代码 12-30 下午写成，当天的场有的已经踢完，
所以从次日零点开球的场起；以前的场照旧不写，不回填。
损耗一格同日同起点（Jun 2026-12-30「补，同样只从补上那天往后记」）。"""


def load(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def tri(d):
    """{home,draw,away} 或 {3,1,0} → {3,1,0} 浮点；百分制自动归一。"""
    if not isinstance(d, dict):
        return None
    out = {}
    for f in FACES:
        v = d.get(f, d.get(KEY[f], d.get(f"fair_{KEY[f]}")))
        if v is None:
            return None
        out[f] = float(v)
    s = sum(out.values())
    if s > 1.5:  # 百分制
        out = {k: v / 100 for k, v in out.items()}
    return out


def fair_from_odds(odds):
    """{home,draw,away} 或 {3,1,0} 赔率 → {3,1,0} 去水 fair；缺面或非正赔率 → None。"""
    o = tri({k: odds.get(k) for k in ("home", "draw", "away")}) if isinstance(odds, dict) else None
    if not o or min(o.values()) <= 0:
        return None
    return devig(o)


class SeenMatches:
    """已经有记录的场：补价前查这场是不是已在别的记录里（对号表与建表都没连上的，如竞彩按板面日、
    足彩按开球日记的凌晨场，或「国安」对「北京国安」）。补了价同一场就会在视图里、F30 的赛果索引里
    各有一份，被数两次。

    先认比赛编号（内核 match_id；titan007 编号对上的，建表时已并成一行），
    再认球队（两张别名表换成同一个 id）加北京开球日。
    一支球队一天只踢一场，所以主客有一队对上就算同一场，另一队别名缺了也认得出。
    """

    def __init__(self):
        self.table, self.club, self.keys = load_team_alias_table(), load_club_team_aliases(), {}

    def _team(self, name):
        en = self.club.get(name)
        return resolve_team(name, self.table) or resolve_team(en, self.table) or en or name

    def _marks(self, row):
        day = (row.get("kickoff") or "")[:10]
        return (
            ([("id", row["match_id"])] if row.get("match_id") else [])
            + [("team", self._team(row[f]), day) for f in ("home", "away") if row.get(f) and day]
        )

    def add(self, row):
        for m in self._marks(row):
            self.keys.setdefault(m, row["key"])

    def other(self, row):
        """同一场的另一条记录的 key；没有 → None。"""
        hits = (self.keys.get(m) for m in self._marks(row))
        return next((k for k in hits if k and k != row["key"]), None)


def zucai_load_cell(load_row, *, issue, kickoff):
    """足彩损耗台账的一行（`<期>-team-load.json`，与局面卡打分读的同一份）→ 样本表 `load` 格，
    字段同竞彩场。采集须早于开球；拿不到的照实记缺、写原因，读的一侧当缺，不当「没有」。"""
    r = load_row or {}
    at, home, away = r.get("captured_at"), r.get("home_load"), r.get("away_load")
    cell = {"home": home, "away": away, "captured_at": at, "src": f"zucai/{issue}-team-load"}
    if not home and not away:
        return cell | {"home": None, "away": None, "missing": "损耗台账没有这一场"}
    if prospective(at, kickoff) is not True:
        return cell | {"home": None, "away": None, "missing": "损耗台账采集时刻不能证明早于开球"}
    cell |= {k: r.get(k) for k in ("rest_diff", "load_diff_14", "flags")}
    if not home or not away:
        cell["missing"] = "损耗台账没有" + ("客队" if home else "主队")
    return cell


def zucai_only_cells(row, intl_match, load_row, *, issue, captured_at, seen):
    """足彩独有的深研场的三格 → {price_read_time, price_sporttery, load}；不归这里管的场 → {}。

    只管：没上竞彩板、研究早于开球、北京开球日 ≥ `ZUCAI_PRICE_FROM`。
    已有另一条记录的场（`seen`）三格都不补，只记 `same_match_as`。
    读判时价与竞彩场同一种价：titan007 国际欧赔 15 家均价的比例去水（竞彩读 `bold_odds.json`，
    足彩读备料落的 `<期>-odds-intl.json`），停售前最后一次采集，须早于开球。
    没对上就记缺，不拿 500.com 的均价顶（那是另一种价）。
    体彩价：不在竞彩板上就没有体彩固定奖金，照实记缺。"""
    kickoff = row.get("kickoff") or ""
    if (
        "jczq" in row["src"]
        or kickoff[:10] < ZUCAI_PRICE_FROM
        or (row.get("research") or {}).get("prospective") is not True
        or (row.get("price_read_time") or {}).get("fair")
    ):
        return {}
    if twin := seen.other(row):
        return {"same_match_as": twin}
    m = intl_match or {}
    src = f"zucai/{issue}-odds-intl"
    fair = tri(m.get("fair"))
    missing = None
    if not fair:
        missing = "国际盘没有对上这一场"
    elif prospective(captured_at, kickoff) is not True:
        fair, missing = None, "国际盘采集时刻不能证明早于开球"
    read = {"fair": fair, "src": src, "fetched_at": captured_at}
    if missing:
        read["missing"] = missing
    else:
        read |= {"opening": fair_from_odds(m.get("opening_odds")), "books": m.get("books")}
    return {
        "price_read_time": read,
        "price_sporttery": {"fair": None, "src": None, "missing": "不在竞彩板，没有体彩固定奖金"},
        "load": zucai_load_cell(load_row, issue=issue, kickoff=kickoff),
    }


def band_of(p):
    """市场热门概率 → 五档（分析包 §1 的 A/B/b/C/D 口径；structure_align 复用）。"""
    if p >= 0.8:
        return "A≥80"
    if p >= 0.65:
        return "B65–79"
    if p >= 0.57:
        return "b57–64"
    return "C45–56" if p >= 0.45 else "D<45"


def fav_of(m):
    return max(m, key=m.get) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="d0", default="2026-05-18")
    # 默认到今天（北京时间）：此前写死 2026-10-18，不带 --to 重跑会把样本表截回十月
    ap.add_argument("--to", dest="d1", default=datetime.now(BJ).date().isoformat())
    a = ap.parse_args()

    R = load(f"{D}/jczq/jc-results.json") or {}
    OFF = load(f"{D}/zucai/official-results.json") or {}
    rows = {}  # key → row
    by_date_names = {}  # (date, home2, away2) → key for zucai dedup
    titan_index = {}  # titan007 match_id → key（竞彩∪足彩去重的第二把钥匙）

    # ---------------- 竞彩板 ----------------
    for day in sorted(os.listdir(f"{D}/jczq/daily")):
        if not (a.d0 <= day <= a.d1):
            continue
        d = f"{D}/jczq/daily/{day}"
        res = R.get(day) or {}
        co = load(f"{d}/closing_odds.json") or {}
        bo = load(f"{d}/bold_odds.json") or {}
        # 体彩板面：队名 / 联赛 / 开球 / 体彩 HAD 赔率
        # （05-18 起每天都有，是 09-19 前唯一的队名来源）
        sp = {}
        sm = load(f"{d}/sporttery_markets.json") or {}
        for blk in sm.get("matchInfoList") or []:
            for y in blk.get("subMatchList") or []:
                c = y.get("matchNumStr")
                if not c:
                    continue
                had = y.get("had") or {}
                try:
                    hadp = (
                        fair_from_odds(
                            {
                                "home": float(had.get("h")),
                                "draw": float(had.get("d")),
                                "away": float(had.get("a")),
                            }
                        )
                        if had.get("h")
                        else None
                    )
                except Exception:
                    hadp = None
                sp[c] = {
                    "home": y.get("homeTeamAbbName"),
                    "away": y.get("awayTeamAbbName"),
                    "league": y.get("leagueAbbName"),
                    "kickoff": f"{y.get('matchDate')}T{y.get('matchTime')}+08:00"
                    if y.get("matchDate") and y.get("matchTime")
                    else None,
                    "had": hadp,
                    "had_updated": f"{had.get('updateDate')} {had.get('updateTime')}"
                    if had.get("updateDate")
                    else None,
                    "titan": None,
                }
        lb = load(f"{d}/jczq-legs-base.json")
        legs = (lb.get("legs") or lb) if isinstance(lb, dict) else {}
        if isinstance(legs, list):
            legs = {(lg.get("code") or lg.get("key")): lg for lg in legs}
        rd = load(f"{d}/reads.json")
        reads = rd if isinstance(rd, list) else (list(rd.values()) if isinstance(rd, dict) else [])
        mid2code = {
            v.get("match_id"): k
            for k, v in legs.items()
            if isinstance(v, dict) and v.get("match_id")
        }
        reads_by_code = {}
        for x in reads:
            if not isinstance(x, dict):
                continue
            c = x.get("code") or mid2code.get(x.get("match_id"))
            if c:
                reads_by_code[c] = x
        tl = load(f"{d}/team-load.json")
        load_by = {}
        trows = (tl or {}).get("rows") or []
        for r in trows.values() if isinstance(trows, dict) else trows:
            if isinstance(r, dict):
                load_by[r.get("key", "").split("-")[-1]] = r
                if r.get("match_id"):
                    load_by[r["match_id"]] = r
        ov = Counter()
        if os.path.exists(f"{d}/overrides.jsonl"):
            for line in open(f"{d}/overrides.jsonl", encoding="utf-8"):
                try:
                    o = json.loads(line)
                    ov[str(o.get("match") or o.get("code") or "").split()[0]] += 1
                except Exception:
                    pass
        pm_by = {}
        pm = load(f"{d}/polymarket.json")
        if pm and pm.get("snapshots"):
            snap = pm["snapshots"][-1]
            prow = snap.get("rows") or {}
            items = (
                prow.items()
                if isinstance(prow, dict)
                else [((r or {}).get("code") or (r or {}).get("key"), r) for r in prow]
            )
            for c, r in items:
                if not isinstance(r, dict) or not c:
                    continue
                pm_by[str(c).split("-")[-1]] = {
                    "volume": r.get("volume"),
                    "volume24h": r.get("volume24hr"),
                    "rank": r.get("rank"),
                    "pm": tri(r.get("probs")) if r.get("probs") else None,
                    "vs_market_pp": r.get("vs_market_pp"),
                    "fetched_at": snap.get("fetched_at"),
                }
        codes = set(res) | set(co) | set(legs) | set(reads_by_code) | set(bo)
        for code in sorted(c for c in codes if c and re.match(r"周[一二三四五六日]\d{3}$", c)):
            leg = legs.get(code) or {}
            s_ = sp.get(code) or {}
            kickoff = leg.get("kickoff_bj") or s_.get("kickoff")
            mid = leg.get("match_id") or (reads_by_code.get(code) or {}).get("match_id")
            key = mid or f"{day}|{code}"
            row = rows.setdefault(
                key,
                {
                    "key": key,
                    "match_id": mid,
                    "date": day,
                    "jczq_code": code,
                    "zucai": None,
                    "home": leg.get("home_team") or s_.get("home"),
                    "away": leg.get("away_team") or s_.get("away"),
                    "competition": leg.get("competition") or s_.get("league"),
                    "kickoff": kickoff,
                    "src": ["jczq"],
                },
            )
            if s_.get("had"):
                row["price_sporttery"] = {
                    "fair": s_["had"],
                    "updated": s_.get("had_updated"),
                    "src": "sporttery_markets.had",
                }
            titan = (co.get(code) or {}).get("match_id")
            if titan:
                row["titan_id"] = str(titan)
                titan_index[str(titan)] = key
            # 赛果
            rr = res.get(code)
            if isinstance(rr, dict) and rr.get("ft_home") is not None:
                row["result"] = {
                    "ft": [rr["ft_home"], rr["ft_away"]],
                    "ht": [rr.get("ht_home"), rr.get("ht_away")],
                    "face": "3"
                    if rr["ft_home"] > rr["ft_away"]
                    else ("1" if rr["ft_home"] == rr["ft_away"] else "0"),
                    "src": "jc-results",
                }
            # 价格：终盘/开盘（titan007 sharp）、读判时（15 家）
            c = (co.get(code) or {}).get("sharp") or {}
            if c:
                row["price_closing"] = {
                    "fair": fair_from_odds(c.get("odds")),
                    "opening": fair_from_odds(c.get("opening_odds")),
                    "books": c.get("bookmaker_count"),
                    "fetched_at": (co.get(code) or {}).get("fetched_at"),
                    "src": "closing_odds.sharp",
                }
            b = (bo.get(code) or {}).get("match_winner") or {}
            if b:
                row["price_read_time"] = {
                    "fair": tri(b.get("fair_probability")),
                    "opening": fair_from_odds(b.get("opening_odds")),
                    "books": b.get("bookmaker_count"),
                    "src": "bold_odds",
                }
            # 判读 belief / 市场 prior
            x = reads_by_code.get(code)
            if x and x.get("belief"):
                row["belief"] = {
                    "system": tri(x["belief"]),
                    "market": tri(x.get("prior")),
                    "judge": x.get("judge"),
                    "tier": x.get("judgment_tier"),
                    "made_at": x.get("made_at"),
                    "prospective": prospective(x.get("made_at"), kickoff),
                    "src": "reads.json",
                }
            # 研究原件
            rs = load(f"{d}/research-{code}.json")
            m = (
                row.get("belief", {}).get("market")
                or (row.get("price_read_time") or {}).get("fair")
                or (row.get("price_closing") or {}).get("fair")
            )
            fav = fav_of(m)
            if rs:
                row["research"] = research_block(rs, fav, kickoff)
                row["research"]["src"] = f"jczq/daily/{day}/research-{code}.json"
            elif leg.get("_hole") or leg.get("anchor_integrity"):
                row["research"] = research_block(
                    {
                        **leg,
                        "hole_location": leg.get("_hole"),
                        "stance": leg.get("research_stance") or leg.get("stance") or {},
                        "death_three_proofs": leg.get("_d3") or {},
                    },
                    fav,
                    kickoff,
                )
                row["research"]["src"] = f"jczq/daily/{day}/jczq-legs-base.json"
            rb = load(f"{d}/rubric-{code}.json")
            if rb and rb.get("kappa") is not None:
                row["reader_b"] = {
                    "kappa": rb.get("kappa"),
                    "at": rb.get("at"),
                    "prospective": rb.get("prospective"),
                }
            if code in load_by or (mid and mid in load_by):
                r = load_by.get(code) or load_by.get(mid)
                row["load"] = {
                    "home": r.get("home_load"),
                    "away": r.get("away_load"),
                    "rest_diff": r.get("rest_diff"),
                    "load_diff_14": r.get("load_diff_14"),
                    "flags": r.get("flags"),
                    "captured_at": r.get("captured_at"),
                }
            if code in pm_by:
                row["polymarket"] = pm_by[code]
            if ov.get(code):
                row["overrides_n"] = ov[code]
            if row.get("home") and row.get("away"):
                by_date_names[(day, row["home"][:2], row["away"][:2])] = key

    seen = SeenMatches()
    for row in rows.values():
        seen.add(row)

    # ---------------- 足彩期次 ----------------
    for p in sorted(glob.glob(f"{D}/zucai/*-legs-base.json")):
        issue = os.path.basename(p)[:5]
        lb = load(p)
        legs = lb.get("legs") or lb
        # 腿表不完整（缺报价的场不建腿）时键才是场号，按位置数会把研究与报价错配（26165 缺 2/3/4）
        if isinstance(legs, dict) and all(str(no).isdigit() for no in legs):
            legs = [(int(no), leg) for no, leg in legs.items()]
        else:
            legs = list(enumerate(legs.values() if isinstance(legs, dict) else legs, 1))
        iss = load(f"{D}/zucai/{issue}-issue.json") or {}
        imatch = {m.get("match_no"): m for m in iss.get("matches") or []}
        deadline = (iss.get("sale_deadline") or "")[:10]
        if not legs or not (a.d0 <= (deadline or "2026-01-01") <= a.d1):
            continue
        draw = (OFF.get(issue) or "").split()
        # 对号表只许一处读（人工表优先、场号统一为 int；2026-10-19 接入单一来源）
        no2mid = {no: mid for mid, no in load_channel_map(f"{D}/zucai", issue).items()}
        sid = load(f"{D}/zucai/{issue}-store-ids.json") or {}
        for no, v in sid.items() if isinstance(sid, dict) else []:
            if isinstance(v, dict) and str(v.get("match_id", "")).startswith("match-"):
                no2mid.setdefault(int(no) if str(no).isdigit() else no, v["match_id"])
            elif isinstance(v, str) and v.startswith("match-"):
                no2mid.setdefault(int(no) if str(no).isdigit() else no, v)
        co = load(f"{D}/zucai/{issue}-closing-odds.json") or {}
        oi = load(f"{D}/zucai/{issue}-odds-intl.json") or {}
        load_rows = (load(f"{D}/zucai/{issue}-team-load.json") or {}).get("rows") or {}
        # 终审标记（2026-12-19 Jun：只记录、不启用；候选标签见 s1_situations.FINAL_CANDIDATES）
        packet = load(f"{D}/zucai/{issue}-packet.json") or {}
        legs_by_no = {str(n): lg for n, lg in legs}
        intl = {m.get("match_no"): m for m in (oi.get("matches") or []) if isinstance(m, dict)}
        for k, leg in legs:
            im = imatch.get(k, {})
            date = im.get("match_date") or deadline
            kickoff = im.get("kickoff_bj")
            if kickoff and "T" not in kickoff:
                kickoff = kickoff.replace(" ", "T") + "+08:00"
            mid = leg.get("match_id") or no2mid.get(k)
            titan = str(
                (co.get(str(k)) or co.get(k) or {}).get("match_id")
                or (intl.get(k) or {}).get("titan007_match_id")
                or ""
            )
            jcode = (intl.get(k) or {}).get("jczq_match_no")
            nm_key = by_date_names.get(
                (
                    date,
                    (im.get("home_team") or leg.get("name", ""))[:2],
                    (im.get("away_team") or "")[:2],
                )
            )
            key = (
                (mid if mid in rows else None)
                or titan_index.get(titan)
                or (rows.get(f"{date}|{jcode}") or {}).get("key")
                or nm_key
                or mid
                or f"z{issue}-{k:02d}"
            )
            row = rows.get(key)
            if row is None:
                row = rows[key] = {
                    "key": key,
                    "match_id": mid,
                    "date": date,
                    "jczq_code": None,
                    "home": im.get("home_team"),
                    "away": im.get("away_team"),
                    "competition": im.get("competition"),
                    "kickoff": kickoff,
                    "src": [],
                }
            row["src"] = sorted(set(row["src"]) | {"zucai"})
            row["zucai"] = {"issue": issue, "no": k, "deadline": iss.get("sale_deadline")}
            fr_block = sample_marks(packet, k, legs=legs_by_no, deadline=iss.get("sale_deadline"))
            if fr_block:
                row["final_review"] = {**fr_block, "src": f"zucai/{issue}-packet.json final"}
            if k <= len(draw) and draw[k - 1] in FACES and "result" not in row:
                row["result"] = {
                    "ft": None,
                    "ht": None,
                    "face": draw[k - 1],
                    "src": "zucai-official",
                }
            sysb, mkt = tri(leg.get("fair")), tri(leg.get("prior"))
            if mkt and "belief" not in row:
                row["belief"] = {
                    "system": sysb,
                    "market": mkt,
                    "judge": "zucai-legs-base",
                    "tier": leg.get("judgment_tier"),
                    "made_at": leg.get("judged_at"),
                    "prospective": None,
                    "src": f"zucai/{issue}-legs-base.json",
                }
            c = (co.get(str(k)) or co.get(k) or {}).get("sharp") or {}
            if c and "price_closing" not in row:
                row["price_closing"] = {
                    "fair": fair_from_odds(c.get("odds")),
                    "opening": fair_from_odds(c.get("opening_odds")),
                    "books": c.get("bookmaker_count"),
                    "fetched_at": (co.get(str(k)) or {}).get("fetched_at"),
                    "src": f"zucai/{issue}-closing-odds.sharp",
                }
            o = intl.get(k) or {}
            if o.get("micro"):
                row["intl_drift"] = {
                    kk: vv
                    for kk, vv in o["micro"].items()
                    if kk.startswith("drift") or kk == "dispersion_pp"
                }
                row["intl_drift"]["captured_at"] = oi.get("captured_at")
                if "price_closing" not in row and o.get("odds"):
                    row["price_closing"] = {
                        "fair": fair_from_odds(o["odds"]),
                        "opening": fair_from_odds(o.get("opening_odds")),
                        "books": o.get("books"),
                        "fetched_at": oi.get("captured_at"),
                        "src": f"zucai/{issue}-odds-intl",
                    }
            fav = fav_of(mkt or (row.get("price_closing") or {}).get("fair"))
            rs = None
            for rp in glob.glob(f"{D}/zucai/{issue}-research-m{k}.json"):
                rs = load(rp)
            if rs and "research" not in row:
                row["research"] = research_block(rs, fav, kickoff)
                row["research"]["src"] = f"zucai/{issue}-research-m{k}.json"
            elif rs and "research" in row:
                # 重叠场：竞彩日目录里的副本已入表（runner `reused_zucai` 同一份研究），
                # 记下 m 文件孪生，免得覆盖报告把它数成「未对齐」（2026-10-26）
                row["research"]["zucai_twin"] = f"zucai/{issue}-research-m{k}.json"
            elif "research" not in row and (leg.get("_hole") or leg.get("anchor_integrity")):
                row["research"] = research_block(
                    {
                        **leg,
                        "hole_location": leg.get("_hole"),
                        "stance": leg.get("research_stance") or {},
                        "death_three_proofs": {},
                    },
                    fav,
                    kickoff,
                )
                row["research"]["src"] = f"zucai/{issue}-legs-base.json"
            row.update(
                zucai_only_cells(
                    row,
                    o,
                    load_rows.get(str(k)),
                    issue=issue,
                    captured_at=oi.get("captured_at"),
                    seen=seen,
                )
            )
            seen.add(row)
            rb = load(f"{D}/zucai/{issue}-rubric-m{k}.json")
            if rb and rb.get("kappa") is not None and "reader_b" not in row:
                row["reader_b"] = {
                    "kappa": rb.get("kappa"),
                    "at": rb.get("at"),
                    "prospective": rb.get("prospective"),
                }

    # ---- corpus-v2 兜底（内核 forecast lane 的 belief / 赛果，05-18 起）----
    # 对不上任何已有行的 corpus 行（26091–26120 早期足彩、内核 lane）补成新行，
    # 结构标签取 corpus 的 labels（同一批 legs-base / 研究原件转录，非新取证）
    cv = load("experiments/corpus-v2.json") or {}
    zindex = {
        f"{r['zucai']['issue']}-{r['zucai']['no']}": k for k, r in rows.items() if r.get("zucai")
    }

    def _mkt(r):
        return (
            (r.get("belief") or {}).get("market")
            or (r.get("price_read_time") or {}).get("fair")
            or (r.get("price_closing") or {}).get("fair")
            or (r.get("price_sporttery") or {}).get("fair")
        )

    by_day = defaultdict(list)  # corpus 的去重规则：同日 + 去水三元组 ≤1.5pp（再加同赛果）
    for k, r in rows.items():
        if _mkt(r):
            by_day[r["date"]].append(k)

    def _twin(cr):
        m = tri(cr.get("fair"))
        if not m:
            return None
        for k in by_day.get(cr.get("date"), []):
            mo = _mkt(rows[k])
            rf = (rows[k].get("result") or {}).get("face")
            if max(abs(m[f] - mo[f]) for f in FACES) <= 0.015 and rf in (None, cr.get("actual")):
                return k
        return None
    for cr in cv.get("rows") or []:
        keys = [
            f"{cr.get('date')}|{tk.split('-', 3)[-1]}" for tk in (cr.get("twin_keys") or []) if tk
        ]
        if cr.get("src") == "jczq" and cr.get("key"):
            keys.append(f"{cr['date']}|{cr['key'].split('-', 3)[-1]}")
        mid = (cr.get("kernel") or {}).get("match_id")
        if mid:
            keys.append(mid)
        if cr.get("src") == "zucai" and cr.get("key") in zindex:
            keys.append(zindex[cr["key"]])
        if not any(k in rows for k in keys) and (tw := _twin(cr)):
            keys.append(tw)
        if not any(k in rows for k in keys):
            nk = mid or f"cv|{cr.get('key')}"
            zc = None
            if cr.get("src") == "zucai" and cr.get("issue"):
                zc = {"issue": cr["issue"], "no": cr.get("match_no"), "deadline": None}
            rows[nk] = {
                "key": nk, "match_id": mid, "date": cr.get("date"), "jczq_code": None,
                "zucai": zc, "home": None, "away": None, "competition": None,
                "kickoff": None, "src": ["corpus-v2:" + str(cr.get("src"))],
                "name": cr.get("name"),
            }
            lb_ = {k: v for k, v in (cr.get("labels") or {}).items() if k != "judgment"}
            if lb_:
                m_ = tri(cr.get("fair"))
                rows[nk]["research"] = research_block({
                    "anchor_side": lb_.get("anchor_side"),
                    "anchor_integrity": lb_.get("anchor_integrity"),
                    "hole_location": {
                        "unit": lb_.get("hole_location_unit"),
                        "side": lb_.get("hole_location_side"),
                        "priced_in": lb_.get("hole_location_priced_in"),
                    } if lb_.get("hole_location_side") else None,
                    "license_questions": lb_.get("license_questions"),
                    "directional_flags": lb_.get("directional_flags"),
                    "nondirectional_flags": lb_.get("nondirectional_flags"),
                    "crash_markers": lb_.get("crash_markers"),
                    "stance": {k[7:]: lb_[k] for k in ("stance_face", "stance_structure",
                                                        "stance_cover") if k in lb_},
                    "team_tags": lb_.get("team_tags"),
                }, fav_of(m_), None)
                rows[nk]["research"]["prospective"] = cr.get("provably_prospective")
                rows[nk]["research"]["src"] = "experiments/corpus-v2.json:labels"
            keys = [nk]
        for k in keys:
            row = rows.get(k)
            if not row:
                continue
            if "belief" not in row and cr.get("fair") and cr.get("belief"):
                row["belief"] = {
                    "system": tri(cr["belief"]),
                    "market": tri(cr["fair"]),
                    "judge": "corpus-v2:" + str(cr.get("fair_source")),
                    "tier": None,
                    "made_at": cr.get("judged_at_declared"),
                    "prospective": cr.get("provably_prospective"),
                    "src": "experiments/corpus-v2.json",
                }
            if "result" not in row and cr.get("actual") in FACES:
                row["result"] = {
                    "ft": None,
                    "ht": None,
                    "face": cr["actual"],
                    "src": "corpus-v2.actual",
                }
            if not row.get("match_id") and mid:
                row["match_id"] = mid
            break

    # ---------------- 派生列 ----------------
    out = []
    for row in rows.values():
        m = (
            (row.get("belief") or {}).get("market")
            or (row.get("price_read_time") or {}).get("fair")
            or (row.get("price_closing") or {}).get("fair")
        )
        s = (row.get("belief") or {}).get("system")
        fav = fav_of(m)
        der = {"fav": fav, "p_fav": m[fav] if m else None}
        if m:
            der["band"] = band_of(m[fav])
        if m and s:
            der["sys_delta_fav_pp"] = round((s[fav] - m[fav]) * 100, 2)
            der["sys_moved"] = abs(s[fav] - m[fav]) > 0.005
        pc = row.get("price_closing") or {}
        if pc.get("fair") and pc.get("opening") and fav:
            der["drift_fav_pp"] = round((pc["fair"][fav] - pc["opening"][fav]) * 100, 2)
        rs = row.get("research") or {}
        if rs.get("underdog_path_side") in ("home", "away") and fav:
            der["underdog_is_market_dog"] = (rs["underdog_path_side"] == "home") != (fav == "3")
        if rs.get("hole"):
            der["hole_rel"], der["hole_unit"], der["hole_priced"] = (
                rs["hole"]["rel"],
                rs["hole"]["unit"],
                rs["hole"]["priced_in"],
            )
        if row.get("result"):
            der["fav_hit"] = row["result"]["face"] == fav if fav else None
            der["stance_hit"] = (
                (row["result"]["face"] == rs.get("stance_face"))
                if rs.get("stance_face") in FACES
                else None
            )
        row["derived"] = der
        out.append(row)
    out.sort(
        key=lambda r: (r["date"], r.get("jczq_code") or "", (r.get("zucai") or {}).get("no") or 0)
    )
    os.makedirs("experiments", exist_ok=True)
    with open("experiments/decision-samples-v1.jsonl", "w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # ---------------- 覆盖报告 ----------------
    m_direct = sum(
        1 for r in out if str((r.get("research") or {}).get("src", "")).startswith("zucai/")
        and "research-m" in str((r.get("research") or {}).get("src", ""))
    )
    m_twin = sum(1 for r in out if (r.get("research") or {}).get("zucai_twin"))

    def cov(name, pred):
        xs = [r["date"] for r in out if pred(r)]
        return f"| {name} | {len(xs)} | {min(xs) if xs else '—'} | {max(xs) if xs else '—'} |"

    lines = [
        f"# decision-samples-v1 覆盖报告（构建 {datetime.now().isoformat(timespec='minutes')}"
        f"；窗口 {a.d0}→{a.d1}）",
        "",
        f"总行数 {len(out)}（竞彩 {sum('jczq' in r['src'] for r in out)}"
        f" / 足彩 {sum('zucai' in r['src'] for r in out)}"
        f" / 两者 {sum(len(r['src']) == 2 for r in out)}）",
        "",
        "| 列 | 非空 n | 首日 | 末日 |",
        "|---|---|---|---|",
        cov("赛果 result", lambda r: r.get("result")),
        cov("终盘/开盘价 price_closing", lambda r: (r.get("price_closing") or {}).get("fair")),
        cov(
            "读判时 15 家价 price_read_time", lambda r: (r.get("price_read_time") or {}).get("fair")
        ),
        cov("体彩 HAD 价 price_sporttery", lambda r: (r.get("price_sporttery") or {}).get("fair")),
        cov("队名 home/away", lambda r: r.get("home") and r.get("away")),
        cov("belief.market", lambda r: (r.get("belief") or {}).get("market")),
        cov("belief.system ≠ market", lambda r: (r.get("derived") or {}).get("sys_moved")),
        cov("research（任一 schema）", lambda r: r.get("research")),
        cov("research.anchor_side", lambda r: (r.get("research") or {}).get("anchor_side")),
        cov(
            "research.anchor_integrity", lambda r: (r.get("research") or {}).get("anchor_integrity")
        ),
        cov(
            "research.hole（v1 旧 schema）",
            lambda r: ((r.get("research") or {}).get("hole") or {}).get("schema") == "v1",
        ),
        cov(
            "research.hole（v2 side/unit/priced）",
            lambda r: ((r.get("research") or {}).get("hole") or {}).get("schema") == "v2",
        ),
        cov("research.verdict（强弱天平）", lambda r: (r.get("research") or {}).get("verdict")),
        cov("research.stance_face", lambda r: (r.get("research") or {}).get("stance_face")),
        cov(
            "research.license_questions",
            lambda r: (r.get("research") or {}).get("license_questions"),
        ),
        cov("research.death_proofs", lambda r: (r.get("research") or {}).get("death_proofs")),
        cov(
            "research.upset_label（原字段）",
            lambda r: (r.get("research") or {}).get("upset_label_src") == "underdog_path.strength",
        ),
        cov(
            "research.upset_label（q2_route 代理）",
            lambda r: str((r.get("research") or {}).get("upset_label_src", "")).startswith(
                "derived"
            ),
        ),
        cov("research.rubric r1", lambda r: (r.get("research") or {}).get("rubric")),
        cov(
            "research.prospective=True",
            lambda r: (r.get("research") or {}).get("prospective") is True,
        ),
        cov("reader_b.kappa", lambda r: r.get("reader_b")),
        cov("intl_drift（足彩国际盘位移）", lambda r: r.get("intl_drift")),
        cov("polymarket", lambda r: r.get("polymarket")),
        cov(
            "load（损耗台账）",
            lambda r: (r.get("load") or {}).get("home") or (r.get("load") or {}).get("away"),
        ),
        cov("overrides_n", lambda r: r.get("overrides_n")),
        cov("final_review（终审标记，26187 起，只记录）", lambda r: r.get("final_review")),
        cov(
            "final_review.prospective=True",
            lambda r: (r.get("final_review") or {}).get("prospective") is True,
        ),
        "",
        "## 行数按月",
        "",
    ]
    bym = Counter(r["date"][:7] for r in out)
    lines += [f"- {k}: {v}" for k, v in sorted(bym.items())]
    sch = Counter((r.get("research") or {}).get("schema") for r in out if r.get("research"))
    lines += [
        "",
        f"research schema 分布：{dict(sch)}",
        f"足彩 m 文件对齐：直接入表 {m_direct} ／ 经竞彩副本入表（zucai_twin）{m_twin}",
        "",
        "## 纪律",
        "",
        "- 每格来自当时落盘的文件；`research.prospective` 为 True 才是前瞻样本，"
        "None＝缺采集时刻或开球时刻。",
        "- `upset_label_src` 以 `derived:` 开头的是 09-26 前旧研究的机械代理（牌照 q2_route）；"
        "`underdog_path.strength` 才是分析包「弱/真实」标签的原字段。",
        "- 本表没有任何事后补写的研究；2026-09-19 之前的行只有价格、belief 与赛果。",
        "- `final_review` 是终审标记（T1 洞在谁 / 对手能不能抓 / 会放弃、T3 选的组合、T4 判读），"
        "只记录不进训练；候选标签见 `s1_situations.FINAL_CANDIDATES`。",
    ]
    with open("experiments/decision-samples-v1.coverage.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
