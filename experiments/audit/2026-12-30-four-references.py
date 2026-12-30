# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""Jun 审包时依赖的四样参考（影子卡、§1d 同格分布、平局判读、胆表条件数）各自和市场价并排比（2026-12-30，只读）。

用法（仓库根目录；--root 是带 `.nutmeg-data/` 与样本表的主工作区）：
    uv run python experiments/audit/2026-12-30-four-references.py --root <主工作区> [--out <输出.md>] [--packets clean|all] [--only packets]

- 不碰段：样本表先过 `experiments/holdout.py`，段内的行（含开球时刻不明的）删掉后才交给样本库；足彩整期判段内。
- 影子卡、§1d 重算都只用「开球日早于本场」的样本（与现役 `nearest` 同规则）；§1d 另读旁车里当时发布的那一格。
- 对数损失差＝参考 − 市场，负＝比市场准。区间：按比赛日（足彩按期）整簇自助 2000 次的 2.5–97.5 分位。
- F27 计数场不当查询场（它的开出按 Jun 2026-12-21 遮住），只报丢了几场。
- 分析包旁车默认只用能证明停售前就长这样的期（`chain_replay_load.packet_source`，和遮挡回放同一口径）；`--packets all` 用全部期，作对照。
- 历史统计，只当线索：没有做多重比较校正，不改任何规则与阈值。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import chain_replay_load as crl  # noqa: E402
import holdout  # noqa: E402
import structure_align as sa  # noqa: E402

from nutmeg.decision import draw_read, s1_check  # noqa: E402
from nutmeg.decision import s1_library as sl  # noqa: E402
from nutmeg.decision.bj_time import parse_bj  # noqa: E402
from nutmeg.decision.files import read_json  # noqa: E402
from nutmeg.decision.final_review import passed  # noqa: E402
from nutmeg.decision.hole_catch import market  # noqa: E402
from nutmeg.decision.zucai_official import VOID  # noqa: E402

OUT3 = ("fav", "draw", "dog")
BOOT = 2000


def ci(groups: dict, stat, seed: int = 7) -> tuple[float, float]:
    """整簇自助：groups {簇: [行]}，stat(行列表) → 数或 None。"""
    rng, keys, vals = random.Random(seed), sorted(groups), []
    for _ in range(BOOT):
        v = stat([x for k in rng.choices(keys, k=len(keys)) for x in groups[k]])
        if v is not None:
            vals.append(v)
    vals.sort()
    return vals[int(0.025 * (len(vals) - 1))], vals[int(0.975 * (len(vals) - 1))]


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def slope(pairs):
    """y 对 x 的一元回归斜率。"""
    if len(pairs) < 3:
        return None
    mx, my = mean(x for x, _ in pairs), mean(y for _, y in pairs)
    den = sum((x - mx) ** 2 for x, _ in pairs)
    return sum((x - mx) * (y - my) for x, y in pairs) / den if den else None


def by(rows, key):
    g = defaultdict(list)
    for r in rows:
        g[r[key]].append(r)
    return g


def est(rows, f, key="day", scale=1.0, nd=4) -> str:
    """均值与整簇区间。"""
    if not rows:
        return "n=0"
    m = mean(f(r) for r in rows)
    if len({r[key] for r in rows}) < 3:
        return f"n={len(rows)} {m * scale:+.{nd}f}（簇太少，无区间）"
    lo, hi = ci(by(rows, key), lambda rs: mean(f(r) for r in rs))
    return f"n={len(rows)} {m * scale:+.{nd}f} [{lo * scale:+.{nd}f}, {hi * scale:+.{nd}f}]"


def ll(p: dict, o: str) -> float:
    return -math.log(max(p[o], 1e-9))


def smooth(c, k) -> dict:
    return {o: (c[o] + 1) / (k + 3) for o in OUT3}


# —— 一、影子卡 ——————————————————————————————————————————————————————————————


def mkt(c) -> dict:
    return s1_check._market3(c.fair_c, c.fav)


def shadow(lib: list, out) -> None:
    done = [c for c in lib if c.face is not None]
    out(f"样本库 {len(lib)} 场，有赛果 {len(done)} 场，{done[0].day} 到 {done[-1].day}；各档 {dict(Counter(c.band for c in done))}")
    freq = Counter(s for c in done for s in c.signals)

    def idf(q, c):
        u = q.signals | c.signals
        w = {s: math.log(len(done) / max(freq[s], 1)) for s in u}
        return sum(w[s] for s in q.signals & c.signals) / (sum(w.values()) or 1)

    def price(q, c):
        return -sum(abs(mkt(q)[o] - mkt(c)[o]) for o in OUT3)

    def nokind(q, c):
        u = q.signals | c.signals
        return len(q.signals & c.signals) / len(u) if u else 1.0

    def warn(q, c):
        a, b = q.signals & set(sl.WARN), c.signals & set(sl.WARN)
        return len(a & b) / len(a | b) if a | b else 1.0

    alts = {"现行": sl.similarity, "去掉赛事类型加分": nokind, "少见的标签权重大": idf,
            "只比 WARN 信号": warn, "不看标签只按价格最近": price}
    rows, skipped = [], Counter()
    for q in done:
        if q.f27:
            skipped["F27 计数场"] += 1
            continue
        pool = [c for c in done if c.band == q.band and c.day < q.day and c.key != q.key]
        if len(pool) < 50:
            skipped["同档更早的不足 50 场"] += 1
            continue
        r = {"day": q.day, "band": q.band, "o": q.outcome, "m": mkt(q), "near": {}}
        for name, f in alts.items():
            top = sorted(pool, key=lambda c: (-f(q, c), abs(c.p_fav - q.p_fav), sl._neg_day(c.day), c.key))
            r["near"][name] = [c.key for c in top[:10]]
            if name == "现行":
                r["comp"] = mean(c.competition == q.competition for c in top[:10])
                r["kind"] = mean(c.kind == q.kind for c in top[:10])
                r["score"] = mean(sl.similarity(q, c) for c in top[:10])
            for k in ((10, 30) if name == "现行" else (10,)):
                t = top[:k]
                n = Counter(c.outcome for c in t)
                x = {o: sum(mkt(c)[o] for c in t) for o in OUT3}
                r[(name, k)] = ({o: n[o] for o in OUT3}, x)
        check = sl.nearest(q, [c for c in done if c.day < q.day])["outcomes"]
        assert check == r[("现行", 10)][0], "重算与现役 nearest 不一致"
        rnd = random.Random(q.key).sample(pool, 10)
        n = Counter(c.outcome for c in rnd)
        r[("同档随机十场", 10)] = ({o: n[o] for o in OUT3}, {o: sum(mkt(c)[o] for c in rnd) for o in OUT3})
        n = Counter(c.outcome for c in pool)
        r[("同档全部", 0)] = ({o: n[o] for o in OUT3}, {o: sum(mkt(c)[o] for c in pool) for o in OUT3})
        rows.append(r)
    out(f"逐场回放 {len(rows)} 场；没算的 {dict(skipped)}")
    out(f"现行十场里：同一赛事 {mean(r['comp'] for r in rows):.0%}，同一赛事类型 {mean(r['kind'] for r in rows):.0%}；平均相似分 {mean(r['score'] for r in rows):.2f}（满分 1.25）")
    out(f"市场自己的对数损失 {mean(ll(r['m'], r['o']) for r in rows):.4f}")
    out("\n对数损失差（参考 − 市场，正＝比市场差）；half＝一半参考一半市场：")
    for key in [k for k in rows[0] if isinstance(k, tuple)]:
        def full(r, key=key):
            c = r[key][0]
            return ll(smooth(c, sum(c.values())), r["o"]) - ll(r["m"], r["o"])

        def half(r, key=key):
            c = r[key][0]
            k = sum(c.values())
            return ll({o: (c[o] / k + r["m"][o]) / 2 for o in OUT3}, r["o"]) - ll(r["m"], r["o"])
        out(f"- {key[0]} k={key[1] or '全部'}：{est(rows, full)}；half {est(rows, half)}")
    cur = ("现行", 10)
    for b in sl.BANDS:
        sub = [r for r in rows if r["band"] == b]
        out(f"  现行 k=10，{b} 档：{est(sub, lambda r: ll(smooth(r[cur][0], 10), r['o']) - ll(r['m'], r['o']))}")
    out("\n偏离有没有信息：十场开出 − 这十场的市场合计，对本场（开没开 − 市场 P）的斜率（1＝全信，0＝没信息）：")
    for o, cn in (("fav", "热门胜"), ("draw", "平"), ("dog", "冷")):
        g = defaultdict(list)
        for r in rows:
            g[r["day"]].append(((r[cur][0][o] - r[cur][1][o]) / 10, (r["o"] == o) - r["m"][o]))
        s = slope([x for v in g.values() for x in v])
        lo, hi = ci(g, slope)
        sd = math.sqrt(mean((r[cur][0][o] - r[cur][1][o]) ** 2 for r in rows))
        th = math.sqrt(mean(r[cur][1][o] / 10 * (1 - r[cur][1][o] / 10) * 10 for r in rows))
        out(f"- {cn}：斜率 {s:+.3f} [{lo:+.3f}, {hi:+.3f}]；十场偏离的标准差 {sd:.2f} 场，纯抽样该有 {th:.2f} 场")
    out("\n和市场说法不同时谁对（十场里开得最多的结果 ≠ 市场最大面，并列不算）：")
    diff = []
    for r in rows:
        c = r[cur][0]
        top = [o for o in OUT3 if c[o] == max(c.values())]
        if len(top) == 1 and top[0] != max(OUT3, key=lambda o: r["m"][o]):
            diff.append(r | {"s": top[0], "mm": max(OUT3, key=lambda o: r["m"][o])})
    out(f"- {len(diff)} 场：影子卡对 {sum(r['o'] == r['s'] for r in diff)}，市场对 {sum(r['o'] == r['mm'] for r in diff)}，都不对 {sum(r['o'] not in (r['s'], r['mm']) for r in diff)}")
    for lo_, hi_, cn in ((2, 99, "热门比市场合计多开 ≥2 场"), (-99, -2, "热门比市场合计少开 ≥2 场")):
        sub = [r for r in rows if lo_ <= r[cur][0]["fav"] - r[cur][1]["fav"] <= hi_]
        out(f"- {cn}：{len(sub)} 场，热门实开 {mean(r['o'] == 'fav' for r in sub):.1%}，市场 {mean(r['m']['fav'] for r in sub):.1%}；差 {est(sub, lambda r: (r['o'] == 'fav') - r['m']['fav'], scale=100, nd=1)}pp")
    out("\n换一个相似定义，十场名单和分布变多少（对现行）：")
    for name in list(alts)[1:]:
        same = mean(len(set(r["near"]["现行"]) & set(r["near"][name])) for r in rows)
        mv = [abs(r[cur][0]["fav"] - r[(name, 10)][0]["fav"]) for r in rows]
        out(f"- {name}：十场里平均重合 {same:.1f} 场；热门胜场数平均差 {mean(mv):.1f}，差 ≥2 场的占 {mean(x >= 2 for x in mv):.0%}")


# —— 二、§1d ——————————————————————————————————————————————————————————————————


def cell_eval(rows: list[dict], key: str, out) -> None:
    """rows：{簇, o, m（三分）, c（格计数）, n, layer}。"""
    out(f"- 三分对数损失差（格的分布 − 市场）：{est(rows, lambda r: ll(smooth(r['c'], r['n']), r['o']) - ll(r['m'], r['o']), key)}")
    out(f"- 一半格一半市场：{est(rows, lambda r: ll({o: (r['c'][o] / r['n'] + r['m'][o]) / 2 for o in OUT3}, r['o']) - ll(r['m'], r['o']), key)}")
    g = defaultdict(list)
    for r in rows:
        g[r[key]].append((r["c"]["fav"] / r["n"] - r["m"]["fav"], (r["o"] == "fav") - r["m"]["fav"]))
    lo, hi = ci(g, slope)
    out(f"- 表上那个「差」对本场残差的斜率：{slope([x for v in g.values() for x in v]):+.3f} [{lo:+.3f}, {hi:+.3f}]（1＝全信，0＝没信息）")
    for sign, cn in ((1, "差 ≥ +10pp"), (-1, "差 ≤ −10pp")):
        sub = [r for r in rows if sign * (r["c"]["fav"] / r["n"] - r["m"]["fav"]) >= 0.10]
        if sub:
            out(f"- {cn}：{len(sub)} 场，热门实开 {mean(r['o'] == 'fav' for r in sub):.1%}、市场 {mean(r['m']['fav'] for r in sub):.1%}、格里说 {mean(r['c']['fav'] / r['n'] for r in sub):.1%}；实开 − 市场 {est(sub, lambda r: (r['o'] == 'fav') - r['m']['fav'], key, 100, 1)}pp")


def rel(face: str, fav: str) -> str:
    return "fav" if face == fav else "draw" if face == "1" else "dog"


def cells_replay(samples: list[dict], out) -> None:
    use = [r for r in samples if (r.get("research") or {}).get("prospective") is True
           and sa.rel_outcome(r) is not None and (r.get("belief") or {}).get("market") and sa.row_cell(r)]
    use.sort(key=lambda r: str(r["kickoff"]))
    days = defaultdict(list)
    for r in use:
        days[str(r["kickoff"])[:10]].append(r)
    past, rows, corr, none = [], [], defaultdict(list), 0
    for day in sorted(days):
        grid = sa.build_grid(past)
        for r in days[day]:
            hit = sa.locate(grid, sa.row_cell(r), 20)
            if hit is None:
                none += 1
                continue
            fav, m = r["derived"]["fav"], r["belief"]["market"]
            if fav == "1":
                continue
            m3 = {"fav": m[fav], "draw": m["1"], "dog": m[{"3": "0", "0": "3"}[fav]]}
            c = hit[3]
            row = {"day": day, "o": sa.rel_outcome(r), "m": m3, "c": {o: c[o] for o in OUT3}, "n": c["n"], "layer": hit[0]}
            rows.append(row)
            corr[day].append((c["fav"] / c["n"] - c["p_fav_sum"] / c["n"], (row["o"] == "fav") - m3["fav"]))
        past += days[day]
    out(f"可用前瞻行 {len(use)}（{str(use[0]['kickoff'])[:10]} 到 {str(use[-1]['kickoff'])[:10]}）；能落格的 {len(rows)}，无一层够 20 场的 {none}")
    out(f"落在哪层 {dict(Counter(r['layer'] for r in rows))}；格里场数中位 {sorted(r['n'] for r in rows)[len(rows) // 2]}")
    cell_eval(rows, "day", out)
    lo, hi = ci(corr, slope)
    out(f"- 把「市场 p1」换成格内自己的平均市场价以后的差，斜率：{slope([x for v in corr.values() for x in v]):+.3f} [{lo:+.3f}, {hi:+.3f}]")


# —— 三、四：分析包旁车 ————————————————————————————————————————————————————————————


def packets(zdir: Path, doc: dict, clean: bool) -> tuple[list[dict], dict]:
    official = read_json(zdir / "official-results.json", {}) or {}
    rows, info = [], defaultdict(list)
    for path in sorted(zdir.glob("26*-packet.json")):
        issue = path.name.split("-")[0]
        meta = read_json(zdir / f"{issue}-issue.json", {}) or {}
        if holdout.issue_inside([m.get("kickoff_bj") for m in meta.get("matches") or []], doc):
            info["不碰段"].append(issue)
            continue
        faces = str(official.get(issue) or "").split()
        if clean:
            path, _ = crl.packet_source(zdir, issue, parse_bj(meta.get("sale_deadline")))
            if path is None:
                info["旁车停售后改过，不用"].append(issue)
                continue
        packet = read_json(path, {}) or {}
        if len(faces) != 14:
            info["没有官方赛果"].append(issue)
            continue
        built, close = parse_bj(packet.get("built_at")), parse_bj(meta.get("sale_deadline"))
        late = not (built and close and built < close)
        if late:
            info["停售后才落盘"].append(issue)
        legs_doc = read_json(zdir / f"{issue}-legs-base.json", {}) or {}
        legs, presc = legs_doc.get("legs") or {}, legs_doc.get("prescription")
        presc = presc if isinstance(presc, dict) else {}
        info["读了"].append(issue)
        price = {}
        for r in packet.get("rows") or []:
            got = market(r, legs.get(str(r["no"])))
            if got:
                price[str(r["no"])] = got
        rank = draw_read.market_rank([{"no": n} for n in price], lambda r, price=price: [100 * price[r["no"]][1][f] for f in "310"])
        for r in packet.get("rows") or []:
            no = str(r["no"])
            face = faces[int(no) - 1]
            if no not in price or face in VOID or face not in "310":
                info["作废或无热门的场"].append(f"{issue}-{no}")
                continue
            fav, p = price[no]
            pl = [100 * p[f] for f in "310"]
            leg = legs.get(no)
            mach = draw_read.draft(r, leg, pl, draw_rank=rank.get(no), prescription=presc.get(no))
            rows.append({"issue": issue, "no": no, "late": late, "tier": r.get("tier"), "k": passed(r),
                         "o": rel(face, fav), "m": {"fav": p[fav], "draw": p["1"], "dog": 1 - p[fav] - p["1"]},
                         "rank": rank.get(no), "read": (r.get("draw_read") or {}).get("tier"), "mach": mach["tier"],
                         "d1": r.get("d1") if isinstance(r.get("d1"), dict) else None})
    return rows, info


def group_line(name: str, g: list[dict], out) -> None:
    if not g:
        return
    n, c = len(g), Counter(r["o"] for r in g)
    x = {o: sum(r["m"][o] for r in g) for o in OUT3}
    out(f"| {name} | {n} | {c['fav']} / {x['fav']:.1f} | {c['draw']} / {x['draw']:.1f} | {c['dog']} / {x['dog']:.1f} "
        f"| {est(g, lambda r: (r['o'] == 'fav') - r['m']['fav'], 'issue', 100, 1)} | {est(g, lambda r: (r['o'] == 'draw') - r['m']['draw'], 'issue', 100, 1)} |")


HEAD = "| 组 | 场 | 热门 实/价 | 平 实/价 | 冷 实/价 | 热门 实−价 pp | 平 实−价 pp |\n|---|---|---|---|---|---|---|"


def shift_ll(rows: list[dict], label, o: str, out, name: str) -> None:
    """留一期：用别的期算「这一组比价多开几个点」（按 20 场收缩），加到本期价上，对二分对数损失（负＝比价准）。"""
    keep = [r | {"g": label(r)} for r in rows if label(r) is not None]
    tot, cnt, iss, ic = Counter(), Counter(), Counter(), Counter()
    for r in keep:
        d = (r["o"] == o) - r["m"][o]
        tot[r["g"]] += d
        cnt[r["g"]] += 1
        iss[(r["issue"], r["g"])] += d
        ic[(r["issue"], r["g"])] += 1

    def b(p, y):
        p = min(max(p, 0.01), 0.99)
        return -math.log(p if y else 1 - p)

    def f(r):
        k = (r["issue"], r["g"])
        sh = (tot[r["g"]] - iss[k]) / (cnt[r["g"]] - ic[k] + 20)
        return b(r["m"][o] + sh, r["o"] == o) - b(r["m"][o], r["o"] == o)
    out(f"- {name}：{est(keep, f, 'issue')}")


def published_cells(rows: list[dict], out) -> None:
    got = []
    for r in rows:
        d = r["d1"] or {}
        try:
            f, dr, dg = (int(x) for x in str(d.get("open")).split("/"))
        except ValueError:
            continue
        if f + dr + dg and not r["late"]:
            got.append(r | {"c": {"fav": f, "draw": dr, "dog": dg}, "n": f + dr + dg})
    out(f"旁车里当时发布的 §1d（停售前落盘的期）：{len(got)} 场，{len({r['issue'] for r in got})} 期；格里场数中位 {sorted(r['n'] for r in got)[len(got) // 2]}")
    cell_eval(got, "issue", out)


def draws(rows: list[dict], samples: list[dict], out) -> None:
    live = [r for r in rows if r["read"] in draw_read.TIERS]
    ok = [r for r in live if not r["late"]]
    out(f"定稿 `draw_read`：{len(live)} 场 {sorted({r['issue'] for r in live})}；停售前落盘的只有 {len(ok)} 场 {sorted({r['issue'] for r in ok})}，下表只用这些")
    out(HEAD)
    for t in draw_read.TIERS:
        group_line(t, [r for r in ok if r["read"] == t], out)
    group_line("前两档合计", [r for r in ok if r["read"] in draw_read.TOP2], out)
    out("\n机器草稿按现行代码重算（没有系统一「对攻」那一条压低项；阈值 2026-12-14 看过这批期以后定的，样本内）：")
    out(HEAD)
    for t in draw_read.TIERS:
        group_line(t, [r for r in rows if r["mach"] == t], out)
    group_line("前两档合计", [r for r in rows if r["mach"] in draw_read.TOP2], out)
    a = b = n = 0
    for issue in sorted({r["issue"] for r in rows}):
        g = [r for r in rows if r["issue"] == issue]
        pick = [r for r in g if r["mach"] in draw_read.TOP2]
        byp = sorted(g, key=lambda r: -r["m"]["draw"])[:len(pick)]
        a, b, n = a + sum(r["o"] == "draw" for r in pick), b + sum(r["o"] == "draw" for r in byp), n + len(pick)
    out(f"\n每期挑同样多的场：草稿前两档开平 {a}/{n}，只按平价从高到低挑开平 {b}/{n}")
    shift_ll(rows, lambda r: r["mach"], "draw", out, "按草稿的档修正平价，对只用平价（留一期）")
    out("\n更大的样本（样本表全部前瞻行，含竞彩），草稿的两个主要推高因素单看：")
    use = [r for r in samples if (r.get("research") or {}).get("prospective") is True
           and (r.get("result") or {}).get("face") in sa.FACES and (r.get("belief") or {}).get("market")]

    def res(r):
        return (r["result"]["face"] == "1") - r["belief"]["market"]["1"]

    def ans(r, k):
        return ((r["research"].get("rubric") or {}).get(k) or {}).get("answer")
    tests = {"研究表态站平或保平": lambda r: "1" in (r["research"].get("stance_face"), r["research"].get("stance_cover")),
             "S_draw_mode=yes": lambda r: ans(r, "S_draw_mode") == "yes",
             "弱方答进不了球（q3a ✗）": lambda r: (r["research"].get("license_questions") or {}).get("q3a_opponent_scores") is False,
             "三条里至少两条": lambda r: sum(f(r) for f in list(tests.values())[:3]) >= 2}
    for name, f in tests.items():
        g = [r | {"day": str(r["kickoff"])[:10]} for r in use if f(r)]
        out(f"- {name}：开平 {mean(r['result']['face'] == '1' for r in g):.1%}，平价 {mean(r['belief']['market']['1'] for r in g):.1%}；差 {est(g, res, scale=100, nd=1)}pp")


def banker(rows: list[dict], out) -> None:
    for tiers, cn, need in ((("A",), "A", 7), (("B", "b"), "B/b", 5), (("C",), "C", 5)):
        g = [r for r in rows if r["tier"] in tiers]
        out(f"\n{cn} 档（{len(g)} 场，条件数读不到的 {sum(r['k'] is None for r in g)} 场）")
        out(HEAD)
        for k in range(need + 1):
            group_line(f"{k}/5", [r for r in g if r["k"] == k], out)
        group_line("≥2/5 合计", [r for r in g if (r["k"] or 0) >= 2], out)
        group_line("26185 起 ≤1/5", [r for r in g if r["issue"] >= "26185" and r["k"] is not None and r["k"] <= 1], out)
        group_line("26185 起 ≥2/5", [r for r in g if r["issue"] >= "26185" and (r["k"] or 0) >= 2], out)
    bb = [r for r in rows if r["tier"] in ("B", "b") and r["k"] is not None]

    def gap(rs, hi, lo, o):
        a, b = [r for r in rs if hi(r["k"])], [r for r in rs if lo(r["k"])]
        if not a or not b:
            return None
        return mean((r["o"] == o) - r["m"][o] for r in a) - mean((r["o"] == o) - r["m"][o] for r in b)
    out("")
    for name, hi, lo, o in (("热门：≥2/5 减 1/5", lambda k: k >= 2, lambda k: k == 1, "fav"),
                            ("平：1/5 减 ≥2/5", lambda k: k == 1, lambda k: k >= 2, "draw"),
                            ("热门：≥1/5 减 0/5", lambda k: k >= 1, lambda k: k == 0, "fav")):
        a, b = ci(by(bb, "issue"), lambda rs, hi=hi, lo=lo, o=o: gap(rs, hi, lo, o))
        out(f"- B/b 组间差（已扣各自的价）{name}：{100 * gap(bb, hi, lo, o):+.1f}pp [{100 * a:+.1f}, {100 * b:+.1f}]")
    shift_ll(bb, lambda r: r["k"], "fav", out, "B/b：按条件数逐格修正热门价，对只用价（留一期）")
    shift_ll(bb, lambda r: "所有", "fav", out, "B/b：不看条件数、整档统一修正，对只用价（留一期）")
    shift_ll([r for r in rows if r["tier"] == "C"], lambda r: r["k"], "fav", out, "C：按条件数逐格修正热门价，对只用价（留一期）")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--root", required=True)
    ap.add_argument("--out")
    ap.add_argument("--packets", choices=("clean", "all"), default="clean")
    ap.add_argument("--only", choices=("packets",), help="只跑旁车那几节，不重建样本库")
    a = ap.parse_args()
    root, doc, lines = Path(a.root), holdout.load(), []

    def out(s=""):
        lines.append(s)
        print(s)
    data, path = root / ".nutmeg-data", root / "experiments" / "decision-samples-v1.jsonl"
    raw = path.read_bytes()
    allrows = [json.loads(x) for x in raw.decode("utf-8").splitlines() if x.strip()]
    rows, dropped = holdout.split(allrows, lambda r: r.get("kickoff"), doc)
    del allrows
    out(f"样本表 {hashlib.sha256(raw).hexdigest()[:12]}；不碰段（{doc['start'][:10]} 起，含开球不明）剔掉 {dropped} 行，留 {len(rows)} 行")
    if a.only:
        prow, info = packets(data / "zucai", doc, a.packets == "clean")
        out("期：" + "；".join(f"{k} {v if len(v) < 12 else len(v)}" for k, v in info.items()))
        published_cells(prow, out)
        draws(prow, rows, out)
        banker(prow, out)
        if a.out:
            Path(a.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
        return
    with tempfile.TemporaryDirectory() as tmp:
        kept = Path(tmp) / "samples.jsonl"
        kept.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        scores = Path(tmp) / "scores.json"
        ids = {r.get("match_id") for r in rows}
        sc = read_json(root / "experiments" / "s1-scores.json", {}) or {}
        scores.write_text(json.dumps({k: v for k, v in sc.items() if k in ids}), encoding="utf-8")
        lib = s1_check.load_library(data, kept, scores)
    out("\n## 一、影子卡（最像的十场）")
    shadow(lib, out)
    out("\n## 二、§1d 同格分布")
    out("### 2a 逐日回放（只用本场开球日之前的样本）")
    cells_replay(rows, out)
    prow, info = packets(data / "zucai", doc, a.packets == "clean")
    out("\n### 2b 旁车当时发布的")
    out(f"期：读了 {len(info['读了'])} 期（{info['读了'][0]}–{info['读了'][-1]}）；" + "；".join(f"{k} {v if len(v) < 12 else len(v)}" for k, v in info.items() if k != "读了"))
    published_cells(prow, out)
    out("\n## 三、平局判读")
    draws(prow, rows, out)
    out("\n## 四、胆表条件数")
    banker(prow, out)
    if a.out:
        Path(a.out).write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
