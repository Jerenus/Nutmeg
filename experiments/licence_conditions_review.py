# ruff: noqa: E501
"""许可条件实际表现回看（2026-12-14，只读，不改任何规则或数据）。

两份数据：
  Z  足彩分析包旁车行 26152–26184：档、k/n、逐条 marks（旧包解析 cond 文字）、旗标、翻车标签；
     市场取 `<期>-legs-base.json` 的 fair（与 `retro tally auto` 同口径），研究字段取同一 legs，
     休息天数取 `<期>-team-load.json`，赛果取 `official-results.json`。
  S  决策样本表 `experiments/decision-samples-v1.jsonl`：研究 prospective 且有赛果的行（竞彩＋足彩），
     许可条件只有研究侧的代理（license_questions），没有分析包的 ①–⑤ 标记。
     12-01 之前的行已被 11-29 / 12-01 两轮单胆预筛用过，只有 12-01 起的行是新样本。

指标：热门实开 − 市场 P（pp，残差）；平局实开 − 市场平 P；区间是 95%（率用 Wilson，残差用
Σ(y−p)² 的正态近似，组间差两组方差相加）。候选条件的多重比较用 BH（q=0.10）并报「全是噪声时
期望有几条 p<0.05」。

用法：uv run python experiments/licence_conditions_review.py [--data /path/.nutmeg-data] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

from nutmeg.decision.packet_doc import passed_of_five, row_marks

ROOT = Path(__file__).resolve().parents[1]

ISSUES = range(26152, 26185)
FACE = {"home": "3", "draw": "1", "away": "0"}
SIDE = {"3": "home", "0": "away"}
NEW_SPLIT = "2026-12-01"   # 决策样本表：此日起为两轮预筛之后的新样本


# ---------------- 统计小件 ----------------

def wilson(h: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    z = 1.96
    p = h / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    w = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - w, c + w)


def resid(ys: list[int], ps: list[float]) -> dict:
    n = len(ys)
    if n == 0:
        return {"n": 0}
    r = [y - p for y, p in zip(ys, ps, strict=True)]
    m = sum(r) / n
    se = math.sqrt(sum(x * x for x in r)) / n if n else float("nan")
    # 原假设（市场校准）下的 z：Σ(y−p)/sqrt(Σp(1−p))
    v0 = sum(p * (1 - p) for p in ps)
    z0 = sum(r) / math.sqrt(v0) if v0 else 0.0
    return {"n": n, "hit": sum(ys), "rate": sum(ys) / n, "exp": sum(ps) / n,
            "res": m, "se": se, "lo": m - 1.96 * se, "hi": m + 1.96 * se, "z0": z0}


def pnorm2(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2))


def lift(a: dict, b: dict) -> dict:
    if not a.get("n") or not b.get("n"):
        return {"d": float("nan"), "lo": float("nan"), "hi": float("nan"), "p": float("nan")}
    d = a["res"] - b["res"]
    se = math.sqrt(a["se"] ** 2 + b["se"] ** 2)
    return {"d": d, "lo": d - 1.96 * se, "hi": d + 1.96 * se, "p": pnorm2(d / se) if se else float("nan")}


def bh(ps: list[float], q: float = 0.10) -> list[bool]:
    idx = sorted(range(len(ps)), key=lambda i: ps[i])
    m = len(ps)
    cut = -1
    for rank, i in enumerate(idx, 1):
        if ps[i] <= q * rank / m:
            cut = rank
    passed = [False] * m
    for rank, i in enumerate(idx, 1):
        if rank <= cut:
            passed[i] = True
    return passed


def pp(x: float, sign: bool = True) -> str:
    if x != x:
        return "—"
    return f"{100 * x:+.1f}" if sign else f"{100 * x:.1f}"


def pct(x: float) -> str:
    return "—" if x != x else f"{100 * x:.0f}%"


# ---------------- Z：分析包行 ----------------

def _flagset(row: dict) -> set[str]:
    out = set()
    for f in row.get("flags") or []:
        f = str(f)
        if "F10" in f or f.startswith("热门带"):
            out.add("f10")
        if "洞在热门" in f:
            out.add("hole_fav_flag")
        if "锚方" in f and "fail" in f:
            out.add("anchor_fail_flag")
        if "崩塌" in f:
            out.add("crash_flag")
        if "全不成立" in f:
            out.add("f21")
    return out


def _rest(load_row: dict | None, fav_side: str) -> tuple[float | None, float | None]:
    if not load_row:
        return None, None
    dog_side = "away" if fav_side == "home" else "home"
    rf = (load_row.get(f"{fav_side}_load") or {}).get("rest_days")
    rd = (load_row.get(f"{dog_side}_load") or {}).get("rest_days")
    return rf, rd


def load_packets(data: Path) -> list[dict]:
    zdir = data / "zucai"
    results = json.loads((zdir / "official-results.json").read_text())
    out = []
    for issue in ISSUES:
        s = str(issue)
        draw = str(results.get(s) or "").split()
        if len(draw) != 14:
            continue
        pk = json.loads((zdir / f"{s}-packet.json").read_text())
        legs = (json.loads((zdir / f"{s}-legs-base.json").read_text()) or {}).get("legs") or {}
        tl_path = zdir / f"{s}-team-load.json"
        tload = (json.loads(tl_path.read_text()).get("rows") or {}) if tl_path.exists() else {}
        iss_path = zdir / f"{s}-issue.json"
        deadline = (json.loads(iss_path.read_text()) or {}).get("sale_deadline") if iss_path.exists() else None
        for row in pk.get("rows") or []:
            no = str(row.get("no"))
            opened = draw[int(no) - 1]
            if opened not in ("3", "1", "0"):
                continue   # 作废场
            leg = legs.get(no) or {}
            fair = leg.get("fair") or leg.get("prior")
            if not fair:
                continue
            p = {FACE[k]: float(v) for k, v in fair.items() if k in FACE}
            tot = sum(p.values())
            p = {k: v / tot for k, v in p.items()}
            fav = max(p, key=p.get)
            if fav == "1":
                continue
            fav_side = SIDE[fav]
            dog = "0" if fav == "3" else "3"
            lq = leg.get("license_questions") or {}
            hole = leg.get("_hole") or {}
            rub = leg.get("rubric") or {}

            def ans(item, rub=rub):
                return (rub.get(item) or {}).get("answer")

            rs = leg.get("research_stance") or {}
            conf = rs.get("confidence") if rs.get("confidence") is not None else leg.get("confidence")
            flags = _flagset(row)
            flip = str(row.get("flip") or "")
            rf, rd = _rest(tload.get(no), fav_side)
            crash = bool(leg.get("crash_markers")) or ans("S_crash_candidate") == "yes" or "crash_flag" in flags
            rotation = lq.get("q5_no_rotation_window") is False or ans("F_rotation") == "yes"
            anchor_fail = leg.get("anchor_integrity") == "fail" or "anchor_fail_flag" in flags
            hole_fav = hole.get("side") == fav_side
            marks = row_marks(row)
            out.append({
                "src": "zucai-packet", "issue": s, "no": no, "date": (pk.get("built_at") or "")[:10],
                "pre_close": bool(deadline and pk.get("built_at") and pk["built_at"] < deadline.replace(" ", "T")),
                "tier": row.get("tier"), "k": row.get("k"), "n": row.get("n"),
                "k5": passed_of_five(row),
                # 决策时用的条数：k 字段，旧 k/6 包减去恒为 ✓ 的 ⑥（与 `retro tally` 的 licence/licence5 同口径）
                "k5f": (row["k"] - (1 if row.get("n") == 6 and row.get("tier") in ("A", "B", "b") else 0))
                if isinstance(row.get("k"), int) else None,
                "marks": {i: marks.get(str(i)) for i in range(1, 6)},
                "fav": fav, "p_fav": p[fav], "p_draw": p["1"], "p_dog": p[dog],
                "y_fav": int(opened == fav), "y_draw": int(opened == "1"), "y_dog": int(opened == dog),
                "x": {
                    "hole_fav": hole_fav,
                    "hole_fav_unpriced": hole_fav and hole.get("priced_in") is False,
                    "opp_scores": lq.get("q3a_opponent_scores") is True,
                    "two_gates": hole_fav and lq.get("q3a_opponent_scores") is True,
                    "anchor_fail": anchor_fail,
                    "crash": crash,
                    "rotation": rotation,
                    "warn_ge1": (anchor_fail + crash + rotation) >= 1,
                    "warn_ge2": (anchor_fail + crash + rotation) >= 2,
                    "fav_less_rest2": rf is not None and rd is not None and rf - rd <= -2,
                    "fav_more_rest2": rf is not None and rd is not None and rf - rd >= 2,
                    "conf_ge4": conf is not None and conf >= 4,
                    "conf_le2": conf is not None and conf <= 2,
                    "analyst_single_fav": rs.get("structure") == "single" and str(rs.get("face")) == fav,
                    "analyst_not_fav": rs.get("face") not in (None, fav) and str(rs.get("face")) != fav,
                    "band_60_80": 0.60 <= p[fav] < 0.80,
                    "upset_real": "真实" in flip,
                    "upset_weak": "·弱" in flip or flip.startswith("弱") or "标弱" in flip,
                    "draw_mode": ans("S_draw_mode") == "yes",
                    "not_converged": (leg.get("coverage") or {}).get("converged") is False,
                },
            })
    return out


# ---------------- S：决策样本表 ----------------

def load_samples(repo: Path) -> list[dict]:
    rows = [json.loads(line) for line in open(repo / "experiments" / "decision-samples-v1.jsonl")]
    out = []
    for r in rows:
        R, d = r.get("research") or {}, r.get("derived") or {}
        face = (r.get("result") or {}).get("face")
        mk = (r.get("belief") or {}).get("market")
        if not R.get("prospective") or face not in ("3", "1", "0") or not mk:
            continue
        fav = d.get("fav")
        if fav not in ("3", "0"):
            continue
        fav_side = SIDE[fav]
        dog = "0" if fav == "3" else "3"
        lq = R.get("license_questions") or {}
        rub = R.get("rubric") or {}

        def ans(item, rub=rub):
            return (rub.get(item) or {}).get("answer")

        k5 = (bool(lq.get("q1_spine")) + bool(lq.get("q2_route")) + (lq.get("q3a_opponent_scores") is False)
              + (lq.get("q3b_opponent_takes_points") is False) + bool(lq.get("q4_no_context_flag")))
        load = r.get("load") or {}
        rest_fav = None
        if load.get("rest_diff") is not None:
            rest_fav = load["rest_diff"] if fav_side == "home" else -load["rest_diff"]
        crash = bool(R.get("crash_markers")) or ans("S_crash_candidate") == "yes"
        rotation = lq.get("q5_no_rotation_window") is False or ans("F_rotation") == "yes"
        anchor_fail = R.get("anchor_integrity") == "fail"
        hole_fav = d.get("hole_rel") == "fav"
        conf = R.get("confidence")
        tot = sum(float(mk[f]) for f in ("3", "1", "0"))
        out.append({
            "src": "zucai" if "zucai" in (r.get("src") or []) else "jczq",
            "date": r["date"], "new": r["date"] >= NEW_SPLIT, "key": r["key"],
            "fav": fav, "p_fav": float(mk[fav]) / tot, "p_draw": float(mk["1"]) / tot, "p_dog": float(mk[dog]) / tot,
            "y_fav": int(face == fav), "y_draw": int(face == "1"), "y_dog": int(face == dog),
            "k5": k5,
            "x": {
                "hole_fav": hole_fav,
                "hole_fav_unpriced": hole_fav and d.get("hole_priced") is False,
                "opp_scores": lq.get("q3a_opponent_scores") is True,
                "two_gates": hole_fav and lq.get("q3a_opponent_scores") is True,
                "anchor_fail": anchor_fail,
                "crash": crash,
                "rotation": rotation,
                "warn_ge1": (anchor_fail + crash + rotation) >= 1,
                "warn_ge2": (anchor_fail + crash + rotation) >= 2,
                "fav_less_rest2": rest_fav is not None and rest_fav <= -2,
                "fav_more_rest2": rest_fav is not None and rest_fav >= 2,
                "conf_ge4": conf is not None and conf >= 4,
                "conf_le2": conf is not None and conf <= 2,
                "analyst_single_fav": R.get("stance_structure") == "single" and R.get("stance_face") == fav,
                "analyst_not_fav": R.get("stance_face") not in (None, fav),
                "band_60_80": 0.60 <= float(mk[fav]) / tot < 0.80,
                "upset_real": R.get("upset_label") in ("real", "strong"),
                "upset_weak": R.get("upset_label") == "weak",
                "draw_mode": ans("S_draw_mode") == "yes",
                "not_converged": False,
            },
        })
    return out


def band(p: float) -> str:
    if p >= 0.80:
        return "A≥80"
    if p >= 0.65:
        return "B65–79"
    if p >= 0.57:
        return "b57–64"
    if p >= 0.45:
        return "C45–56"
    return "D<45"


# ---------------- 报告 ----------------

def cell_line(label: str, rs: list[dict]) -> str:
    f = resid([r["y_fav"] for r in rs], [r["p_fav"] for r in rs])
    if not f["n"]:
        return f"| {label} | 0 | | | | | | |"
    dr = resid([r["y_draw"] for r in rs], [r["p_draw"] for r in rs])
    dg = resid([r["y_dog"] for r in rs], [r["p_dog"] for r in rs])
    lo, hi = wilson(f["hit"], f["n"])
    return (f"| {label} | {f['n']} | {f['hit']}/{f['n']} {pct(f['rate'])} [{pct(lo)},{pct(hi)}] | {pct(f['exp'])} "
            f"| {pp(f['res'])} [{pp(f['lo'])},{pp(f['hi'])}] "
            f"| {dr['hit']} {pct(dr['rate'])} / {pct(dr['exp'])} ({pp(dr['res'])}) "
            f"| {dg['hit']} {pct(dg['rate'])} / {pct(dg['exp'])} ({pp(dg['res'])}) |")


HEAD = ("| 格 | n | 热门开 [95%] | 市场 P | 残差 pp [95%] | 平 实开/预期 (差) | 冷 实开/预期 (差) |\n"
        "|---|---|---|---|---|---|---|")


def table_by(rows: list[dict], keyf, order=None) -> list[str]:
    g = defaultdict(list)
    for r in rows:
        k = keyf(r)
        if k is not None:
            g[k].append(r)
    keys = order or sorted(g)
    out = [HEAD]
    for k in keys:
        if k in g:
            out.append(cell_line(str(k), g[k]))
    out.append(cell_line("合计", [r for k in keys for r in g.get(k, [])]))
    return out


CANDS = [
    ("hole_fav", "洞在热门"), ("hole_fav_unpriced", "洞在热门且未价"), ("opp_scores", "弱方能进球（q3a=✓）"),
    ("two_gates", "两道门：洞在热门 × 弱方能进球"), ("anchor_fail", "锚方 fail"), ("crash", "崩塌候选"),
    ("rotation", "轮换窗口"), ("warn_ge1", "预警 ≥1（fail/崩塌/轮换）"), ("warn_ge2", "预警 ≥2"),
    ("fav_less_rest2", "热门少休 ≥2 天"), ("fav_more_rest2", "热门多休 ≥2 天"), ("conf_ge4", "研究信心 ≥4"),
    ("conf_le2", "研究信心 ≤2"), ("analyst_single_fav", "研究自己单热门"), ("analyst_not_fav", "研究表态不是热门"),
    ("band_60_80", "F10 热门带 60–80%"), ("upset_real", "翻车路径标真实"), ("upset_weak", "翻车路径标弱"),
    ("draw_mode", "研究答平局模式"), ("not_converged", "研究未收敛 ◇"),
]


def cand_table(rows: list[dict], title: str, min_n: int = 8) -> tuple[list[str], list[dict]]:
    out = [f"\n#### {title}\n",
           "| 条件 | 成立 n | 成立：热门开/市场 | 成立残差 | 不成立 n | 不成立残差 | lift（成立−不成立）pp [95%] | p | BH |",
           "|---|---|---|---|---|---|---|---|---|"]
    recs = []
    for key, name in CANDS:
        yes = [r for r in rows if r["x"].get(key)]
        no = [r for r in rows if not r["x"].get(key)]
        a = resid([r["y_fav"] for r in yes], [r["p_fav"] for r in yes])
        b = resid([r["y_fav"] for r in no], [r["p_fav"] for r in no])
        if a["n"] < min_n or b["n"] < min_n:
            continue
        lf = lift(a, b)
        recs.append({"key": key, "name": name, "yes": a, "no": b, "lift": lf})
    passed = bh([r["lift"]["p"] for r in recs]) if recs else []
    for rec, ok in zip(recs, passed, strict=True):
        a, b, lf = rec["yes"], rec["no"], rec["lift"]
        rec["bh"] = ok
        out.append(f"| {rec['name']} | {a['n']} | {pct(a['rate'])}/{pct(a['exp'])} | {pp(a['res'])} | {b['n']} | {pp(b['res'])} "
                   f"| {pp(lf['d'])} [{pp(lf['lo'])},{pp(lf['hi'])}] | {lf['p']:.3f} | {'过' if ok else ''} |")
    n_p05 = sum(r["lift"]["p"] < 0.05 for r in recs)
    out.append(f"\n{len(recs)} 条可检；p<0.05 的 {n_p05} 条，全是噪声时期望约 {0.05 * len(recs):.1f} 条；BH q=0.10 过 {sum(passed)} 条。")
    return out, recs


def cond_table(rows: list[dict], letter: str) -> list[str]:
    out = ["| 条件 | ✓ n | ✓ 热门开/市场 | ✓ 残差 | ✗/? n | ✗ 残差 | lift pp [95%] | p | ✓ 平 实/预 | ✗ 平 实/预 |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for i in range(1, 6):
        yes = [r for r in rows if r["marks"].get(i) == "✓"]
        no = [r for r in rows if r["marks"].get(i) not in (None, "✓")]
        a = resid([r["y_fav"] for r in yes], [r["p_fav"] for r in yes])
        b = resid([r["y_fav"] for r in no], [r["p_fav"] for r in no])
        da = resid([r["y_draw"] for r in yes], [r["p_draw"] for r in yes])
        db = resid([r["y_draw"] for r in no], [r["p_draw"] for r in no])
        lf = lift(a, b)
        if not a.get("n") or not b.get("n"):
            out.append(f"| {letter}{i} | {a.get('n', 0)} | | | {b.get('n', 0)} | | | | | |")
            continue
        out.append(f"| {letter}{i} | {a['n']} | {a['hit']}/{a['n']} {pct(a['rate'])}/{pct(a['exp'])} | {pp(a['res'])} | {b['n']} "
                   f"| {pp(b['res'])} | {pp(lf['d'])} [{pp(lf['lo'])},{pp(lf['hi'])}] | {lf['p']:.2f} "
                   f"| {pct(da['rate'])}/{pct(da['exp'])} | {pct(db['rate'])}/{pct(db['exp'])} |")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=ROOT / ".nutmeg-data")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--json")
    a = ap.parse_args()
    Z = load_packets(Path(a.data))
    S = load_samples(Path(a.repo))
    L = []
    p = L.append

    single = [r for r in Z if r["tier"] in ("B", "b")]
    single5 = [r for r in single if r["k5"] is not None]
    cz = [r for r in Z if r["tier"] == "C" and r["k5"] is not None]
    az = [r for r in Z if r["tier"] == "A" and r["k5"] is not None]
    p(f"# 许可条件回看 · 原始读数\n\nZ 分析包行 {len(Z)}（期 {min(r['issue'] for r in Z)}–{max(r['issue'] for r in Z)}，作废场除外）；"
      f"B/b {len(single)}（有逐条标记 {len(single5)}）、C {len(cz)}、A {len(az)}。"
      f"停售前落盘的包占 {sum(r['pre_close'] for r in Z)}/{len(Z)} 行。")
    p(f"S 决策样本行 {len(S)}（研究 prospective 且有赛果；12-01 起新样本 {sum(r['new'] for r in S)}）。\n")

    singlef = [r for r in single if r["k5f"] is not None]
    ks = [f"{k}/5" for k in range(6)]
    p("## 1. 分析包 · 档 × k/5\n")
    p("### 1a B/b 档 · 决策口径（k 字段；旧 k/6 减 ⑥，与计数账同口径）\n")
    L.extend(table_by(singlef, lambda r: f"{r['k5f']}/5", ks))
    p("\n### 1a-2 B/b 档 · 逐条标记口径（①–⑤ 的 ✓ 数，旧包解析 cond 文字；缺标记的行不在内）\n")
    L.extend(table_by(single5, lambda r: f"{r['k5']}/5", ks))
    p("\n### 1a-3 B/b 档 · 26169 起 k/5 原生口径\n")
    L.extend(table_by([r for r in singlef if r["n"] == 5], lambda r: f"{r['k5f']}/5", ks))
    p("\n### 1a-4 B/b 档 · 26168 及以前（k/6 减 ⑥）\n")
    L.extend(table_by([r for r in singlef if r["n"] == 6], lambda r: f"{r['k5f']}/5", ks))
    p("\n### 1a-5 B/b 档 · 26176 起（12 月，两轮预筛之后的新样本）\n")
    L.extend(table_by([r for r in singlef if r["issue"] >= "26176"], lambda r: f"{r['k5f']}/5", ks))
    p("\n### 1b B/b 档 · 合并格（决策口径）\n")
    grp = {0: "0", 1: "1", 2: "2–3", 3: "2–3", 4: "4–5", 5: "4–5"}
    L.extend(table_by(singlef, lambda r: grp[r["k5f"]], ["0", "1", "2–3", "4–5"]))
    gz = {g: [r for r in singlef if grp[r["k5f"]] == g] for g in ("0", "1", "2–3", "4–5")}
    rz = {g: resid([r["y_fav"] for r in v], [r["p_fav"] for r in v]) for g, v in gz.items()}
    p("")
    for a_, b_ in (("2–3", "4–5"), ("2–3", "1"), ("0", "1")):
        lf = lift(rz[a_], rz[b_])
        p(f"- 残差差 {a_} 减 {b_}：{pp(lf['d'])} [{pp(lf['lo'])},{pp(lf['hi'])}]，p={lf['p']:.2f}")
    rest = [r for r in singlef if r["k5f"] >= 1]
    lf = lift(rz["0"], resid([r["y_fav"] for r in rest], [r["p_fav"] for r in rest]))
    p(f"- 残差差 0 减 ≥1：{pp(lf['d'])} [{pp(lf['lo'])},{pp(lf['hi'])}]，p={lf['p']:.2f}")
    p("\n### 1c C 档（C 五条件）\n")
    L.extend(table_by(cz, lambda r: f"{r['k5']}/5", [f"{k}/5" for k in range(6)]))
    p("\n### 1c' C 档 · 前后两半（看 3/5 平局偏多是否稳定）\n")
    for half, sel in (("26152–26168", lambda r: r["issue"] <= "26168"), ("26169–26184", lambda r: r["issue"] >= "26169")):
        p(f"\n{half}\n")
        L.extend(table_by([r for r in cz if sel(r)], lambda r: f"{r['k5']}/5", [f"{k}/5" for k in range(6)]))
    p("\n### 1d A 档\n")
    L.extend(table_by(az, lambda r: f"{r['k5']}/5", [f"{k}/5" for k in range(6)]))
    p("\n### 1e 全部档 × 市场价位\n")
    L.extend(table_by(Z, lambda r: r["tier"], ["A", "B", "b", "C", "D"]))

    p("\n## 2. 分析包 · 逐条 ✓ / ✗\n\n### B/b 档 ①–⑤\n")
    L.extend(cond_table(single5, "b"))
    p("\n### C 档 ①–⑤\n")
    L.extend(cond_table(cz, "c"))

    p("\n## 3. 决策样本（研究侧代理）· 价位档 × 研究许可问 k（q1+q2+¬q3a+¬q3b+q4）\n")
    for lab, sel in (("全段", lambda r: True), ("≤11-30（已挖过）", lambda r: not r["new"]), ("12-01 起（新样本）", lambda r: r["new"])):
        sub = [r for r in S if sel(r) and r["p_fav"] >= 0.57]
        p(f"\n#### ≥57% 池 · {lab}\n")
        L.extend(table_by(sub, lambda r: f"{r['k5']}/5", [f"{k}/5" for k in range(6)]))
    for lab, lo, hi in (("C 45–56", 0.45, 0.57),):
        sub = [r for r in S if lo <= r["p_fav"] < hi]
        p(f"\n#### {lab} 池 · 全段\n")
        L.extend(table_by(sub, lambda r: f"{r['k5']}/5", [f"{k}/5" for k in range(6)]))
    p("\n#### 全部 · 价位档\n")
    L.extend(table_by(S, lambda r: band(r["p_fav"]), ["A≥80", "B65–79", "b57–64", "C45–56", "D<45"]))

    p("\n## 4. 候选新条件 · lift（成立组残差 − 不成立组残差）\n")
    allrecs = {}
    for title, rows in (
        ("Z 分析包 · B/b 档", single),
        ("Z 分析包 · C 档", [r for r in Z if r["tier"] == "C"]),
        ("S 样本 · ≥57% 池 · 全段", [r for r in S if r["p_fav"] >= 0.57]),
        ("S 样本 · ≥57% 池 · 12-01 起新样本", [r for r in S if r["p_fav"] >= 0.57 and r["new"]]),
        ("S 样本 · C 45–56 · 全段", [r for r in S if 0.45 <= r["p_fav"] < 0.57]),
    ):
        lines, recs = cand_table(rows, title)
        L.extend(lines)
        allrecs[title] = recs

    p("\n## 5. 平局：C 档 3/5 与研究「平局模式」\n")
    for lab, rows in (("Z C 档 3/5", [r for r in cz if r["k5"] == 3]), ("Z C 档 其余", [r for r in cz if r["k5"] != 3]),
                      ("Z B/b 1/5", [r for r in single5 if r["k5"] == 1]), ("Z B/b 其余", [r for r in single5 if r["k5"] != 1])):
        d = resid([r["y_draw"] for r in rows], [r["p_draw"] for r in rows])
        if d["n"]:
            lo, hi = wilson(d["hit"], d["n"])
            p(f"- {lab}：平 {d['hit']}/{d['n']} {pct(d['rate'])} [{pct(lo)},{pct(hi)}]，市场 {pct(d['exp'])}，差 {pp(d['res'])} [{pp(d['lo'])},{pp(d['hi'])}]")
    c3 = [r for r in cz if r["k5"] == 3]
    from collections import Counter
    combo = Counter("".join(str(i) for i in range(1, 6) if r["marks"].get(i) == "✓") for r in c3)
    p(f"- C 档 3/5 的成立组合：{dict(combo)}")
    for i in range(1, 6):
        yes = [r for r in cz if r["marks"].get(i) == "✓"]
        d = resid([r["y_draw"] for r in yes], [r["p_draw"] for r in yes])
        if d["n"]:
            p(f"  - C 档 ✓{i}：平 {d['hit']}/{d['n']} {pct(d['rate'])}，市场 {pct(d['exp'])}，差 {pp(d['res'])} [{pp(d['lo'])},{pp(d['hi'])}]")

    p("\n## 6. 新样本窗口：分析包 26176 起（12 月）\n")
    fresh = [r for r in Z if r["issue"] >= "26176"]
    for title, rows in (("B/b 档", [r for r in fresh if r["tier"] in ("B", "b")]),
                        ("C 档", [r for r in fresh if r["tier"] == "C"]),
                        ("B/b＋C", [r for r in fresh if r["tier"] in ("B", "b", "C")])):
        lines, _ = cand_table(rows, f"26176 起 · {title}", min_n=5)
        L.extend(lines)

    p("\n## 7. 交叉：锚方 fail、两道门与条数（分析包 B/b，决策口径）\n")
    p("| 格 | 锚方 fail：n · 热门开/市场 | 无 fail | 两道门 | 非两道门 |")
    p("|---|---|---|---|---|")
    for g in ("0", "1", "2–3", "4–5"):
        cells = []
        for key, want in (("anchor_fail", True), ("anchor_fail", False), ("two_gates", True), ("two_gates", False)):
            sub = [r for r in gz[g] if bool(r["x"][key]) == want]
            f = resid([r["y_fav"] for r in sub], [r["p_fav"] for r in sub])
            cells.append(f"{f['n']} · {f['hit']}/{f['n']} {pct(f['rate'])}/{pct(f['exp'])}" if f["n"] else "0")
        p(f"| {g}/5 | " + " | ".join(cells) + " |")

    p("\n## 8. 细化读法草案的回看（同一批数据上画出来的线，只是描述，不是验证）\n")

    def veto(r):
        return r["k5f"] == 0 or r["x"]["anchor_fail"] or r["x"]["warn_ge2"]

    def veto_s(r):
        return r["x"]["anchor_fail"] or r["x"]["warn_ge2"] or r["k5"] <= 1

    jc = [r for r in S if r["p_fav"] >= 0.57 and r["src"] == "jczq"]
    blocks = (
        ("Z B/b · 现行 ≥4/5 许可", [r for r in singlef if r["k5f"] >= 4]),
        ("Z B/b · 现行不许可（≤3/5）", [r for r in singlef if r["k5f"] <= 3]),
        ("Z B/b · 草案无否决（k≥1、无锚方 fail、预警 <2）", [r for r in singlef if not veto(r)]),
        ("Z B/b · 草案有否决", [r for r in singlef if veto(r)]),
        ("Z B/b · 无否决且非两道门", [r for r in singlef if not veto(r) and not r["x"]["two_gates"]]),
        ("Z B/b · 无否决但两道门", [r for r in singlef if not veto(r) and r["x"]["two_gates"]]),
        ("Z B/b 26176 起 · 无否决", [r for r in singlef if not veto(r) and r["issue"] >= "26176"]),
        ("Z B/b 26176 起 · 有否决", [r for r in singlef if veto(r) and r["issue"] >= "26176"]),
        ("S ≥57% 竞彩 · 研究代理无否决（k≥2、无 fail、预警 <2）", [r for r in jc if not veto_s(r)]),
        ("S ≥57% 竞彩 · 研究代理有否决", [r for r in jc if veto_s(r)]),
        ("S ≥57% 竞彩 · 无否决且非两道门", [r for r in jc if not veto_s(r) and not r["x"]["two_gates"]]),
        ("S ≥57% 竞彩 · 无否决但两道门", [r for r in jc if not veto_s(r) and r["x"]["two_gates"]]),
    )
    L.append(HEAD)
    for lab, rows in blocks:
        L.append(cell_line(lab, rows))

    p("\n## 9. C 档平局在别处是否重现\n")
    for lab, rows in (("S C 45–56 · 足彩行", [r for r in S if 0.45 <= r["p_fav"] < 0.57 and r["src"] == "zucai"]),
                      ("S C 45–56 · 竞彩行", [r for r in S if 0.45 <= r["p_fav"] < 0.57 and r["src"] == "jczq"]),
                      ("Z C 档 · 26152–26175", [r for r in Z if r["tier"] == "C" and r["issue"] < "26176"]),
                      ("Z C 档 · 26176 起", [r for r in Z if r["tier"] == "C" and r["issue"] >= "26176"]),
                      ("Z D 档", [r for r in Z if r["tier"] == "D"])):
        d = resid([r["y_draw"] for r in rows], [r["p_draw"] for r in rows])
        if d["n"]:
            p(f"- {lab}：平 {d['hit']}/{d['n']} {pct(d['rate'])}，市场 {pct(d['exp'])}，差 {pp(d['res'])} [{pp(d['lo'])},{pp(d['hi'])}]")

    print("\n".join(L))
    if a.json:
        Path(a.json).write_text(json.dumps({"Z": Z, "S_n": len(S), "cands": {
            t: [{"key": r["key"], "yes": r["yes"], "no": r["no"], "lift": r["lift"], "bh": r.get("bh")} for r in recs]
            for t, recs in allrecs.items()}}, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
