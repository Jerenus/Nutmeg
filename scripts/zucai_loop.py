"""足彩判断闭环 · 评估内核 (Discovery Loop kernel)

单一指标 = Brier Skill Score vs 去水市场价:  BSS = 1 - Brier(policy) / Brier(market)
语料 = .nutmeg-data/zucai/*-reads.json (prior/belief) × 官方赛果
用法:
  uv run python scripts/zucai_loop.py corpus                 # 语料体检
  uv run python scripts/zucai_loop.py eval --policy P.json   # 单策略样本外评估
  uv run python scripts/zucai_loop.py tourney P1.json P2.json ...   # 两两锦标赛(BTL)
"""
from __future__ import annotations

import argparse
import collections
import datetime
import glob
import hashlib
import json
import math
import os
import random
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZC = os.path.join(ROOT, ".nutmeg-data", "zucai")
IDX = {"3": "home", "1": "draw", "0": "away"}
FACES = ("home", "draw", "away")


RESULT_CACHE = os.path.join(ROOT, ".nutmeg-data", "zucai", "official-results.json")


def official_results(cache=None):
    """官方赛果串。优先读缓存,缺失时拉体彩 gameNo=90。"""
    cache = cache or RESULT_CACHE
    if os.path.exists(cache):
        return json.load(open(cache))
    import urllib.request
    url = ("https://webapi.sporttery.cn/gateway/lottery/getHistoryPageListV1.qry"
           "?gameNo=90&provinceId=0&pageSize=100&isVerify=1&pageNo=1")
    req = urllib.request.Request(url, headers={
        "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                       "AppleWebKit/537.36 Chrome/128.0.0.0"),
        "Referer": "https://www.sporttery.cn/"})
    data = json.load(urllib.request.urlopen(req, timeout=30))
    out = {it["lotteryDrawNum"]: it["lotteryDrawResult"]
           for it in data["value"]["list"] if it.get("lotteryDrawResult")}
    json.dump(out, open(cache, "w"), ensure_ascii=False, indent=1)
    return out


def load_corpus():
    """→ [{iss, no, prior, belief, actual, conf, note}] 按期号升序"""
    res = official_results()
    rows = []
    for p in sorted(glob.glob(os.path.join(ZC, "*-reads.json"))):
        iss = os.path.basename(p)[:5]
        if iss not in res:
            continue
        act = dict(zip([f"{i:02d}" for i in range(1, 15)], res[iss].split(), strict=False))
        for r in json.load(open(p)):
            m = re.search(r"-(\d{2})-had$", r.get("read_id", "") or "")
            if not m or m.group(1) not in act or not r.get("prior"):
                continue
            rows.append({"iss": iss, "no": m.group(1),
                         "prior": dict(r["prior"]),
                         "belief": dict(r.get("belief") or r["prior"]),
                         "actual": IDX[act[m.group(1)]],
                         "conf": r.get("confidence"), "note": r.get("note", "")})
    rows.sort(key=lambda d: (d["iss"], d["no"]))
    return rows


def brier(dist, actual):
    return sum((dist[k] - (1.0 if k == actual else 0.0)) ** 2 for k in FACES)


def bands(prior):
    t1 = max(prior, key=prior.get)
    v, dr = prior[t1], prior["draw"]
    bt = "T70+" if v >= .70 else "T60-70" if v >= .60 else "T45-60" if v >= .45 else "T<45"
    bd = "D30+" if dr >= .30 else "D25-30" if dr >= .25 else "D<25"
    return t1, bt, bd


def apply_policy(row, policy):
    """policy = {'weights': {'top:T45-60': pp, 'draw:D25-30': pp, ...}, 'scale': float}
    权重单位 pp
    从被加面之外的面等额扣除
    末端重归一。"""
    p = dict(row["prior"])
    t1, bt, bd = bands(p)
    w, sc = policy.get("weights", {}), policy.get("scale", 1.0)
    dt = w.get(f"top:{bt}", 0.0) / 100 * sc
    dd = w.get(f"draw:{bd}", 0.0) / 100 * sc
    q = dict(p)
    q[t1] = p[t1] + dt
    if t1 != "draw":
        q["draw"] = p["draw"] + dd
        donors = [k for k in FACES if k not in (t1, "draw")]
        moved = dt + dd
    else:
        donors = [k for k in FACES if k != t1]
        moved = dt
    for k in donors:
        q[k] = p[k] - moved / len(donors)
    for k in q:
        q[k] = min(max(q[k], .01), .97)
    s = sum(q.values())
    return {k: v / s for k, v in q.items()}


def fit_bands(rows, shrink=10):
    """在给定窗上拟合价格带权重(价格校正残差 × 收缩)。"""
    acc, cnt = {}, {}
    for d in rows:
        t1, bt, bd = bands(d["prior"])
        for key, exp, hit in ((f"top:{bt}", d["prior"][t1], d["actual"] == t1),
                              (f"draw:{bd}", d["prior"]["draw"], d["actual"] == "draw")):
            a = acc.setdefault(key, [0.0, 0])
            a[0] += exp
            a[1] += int(hit)
            cnt[key] = cnt.get(key, 0) + 1
    return {k: ((h - e) / cnt[k]) * cnt[k] / (cnt[k] + shrink) * 100 for k, (e, h) in acc.items()}, cnt  # noqa: E501


def evaluate(rows, policy, boots=4000, seed=7):
    b0 = sum(brier(d["prior"], d["actual"]) for d in rows) / len(rows)
    b1 = sum(brier(apply_policy(d, policy), d["actual"]) for d in rows) / len(rows)
    random.seed(seed)
    bs = []
    for _ in range(boots):
        s = [rows[random.randrange(len(rows))] for _ in range(len(rows))]
        a = sum(brier(d["prior"], d["actual"]) for d in s) / len(s)
        b = sum(brier(apply_policy(d, policy), d["actual"]) for d in s) / len(s)
        bs.append(1 - b / a)
    bs.sort()
    return {"n": len(rows), "brier_market": b0, "brier_policy": b1,
            "bss": 1 - b1 / b0, "ci95": [bs[int(boots * .025)], bs[int(boots * .975)]]}


def pairwise(rows, pa, pb):
    """逐场两两对比 → (A胜, B胜, 平)。BTL 的输入。"""
    wa = wb = tie = 0
    for d in rows:
        x = brier(apply_policy(d, pa), d["actual"])
        y = brier(apply_policy(d, pb), d["actual"])
        if abs(x - y) < 1e-9:
            tie += 1
        elif x < y:
            wa += 1
        else:
            wb += 1
    return wa, wb, tie


def provenance():
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                             capture_output=True, text=True).stdout.strip()
    except Exception:
        sha = "unknown"
    return {"git": sha, "at": datetime.datetime.now().isoformat(timespec="seconds")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["corpus", "eval", "tourney", "fit", "excl", "regime",
        "archive", "rank", "turn"])
    ap.add_argument("files", nargs="*")
    ap.add_argument("--policy")
    ap.add_argument("--cut", default="26113")
    a = ap.parse_args()
    rows = load_corpus()
    tr = [d for d in rows if d["iss"] < a.cut]
    te = [d for d in rows if d["iss"] >= a.cut]

    if a.cmd == "corpus":
        moved = sum(1 for d in rows if any(abs(d['prior'][k] - d['belief'][k]) > 1e-9 for k in FACES))  # noqa: E501
        print(f"语料 {len(rows)} 场 / {len(set(d['iss'] for d in rows))} 期  "
              f"[{rows[0]['iss']}..{rows[-1]['iss']}]")
        print(f"判读移动分布: {moved} 场 ({moved/len(rows)*100:.1f}%)")
        print(f"训练窗(<{a.cut}) {len(tr)} 场 / 测试窗 {len(te)} 场")
        print("现状判读 BSS:", f"{evaluate(rows,
            {'weights': {}})['bss']*100:+.2f}% (belief=prior 时恒为0)")
    elif a.cmd == "fit":
        w, c = fit_bands(tr)
        print(json.dumps({"weights": w, "counts": c, "scale": 1.0,
                          "fitted_on": f"<{a.cut}", **provenance()}, ensure_ascii=False, indent=1))
    elif a.cmd == "eval":
        pol = json.load(open(a.policy))
        for name, S in (("样本内(训练窗)", tr), ("★样本外(测试窗)", te)):
            r = evaluate(S, pol)
            print(f"{name:<16} n={r['n']:<4} BSS={r['bss']*100:+6.2f}%  "
                  f"CI[{r['ci95'][0]*100:+.2f}%,{r['ci95'][1]*100:+.2f}%]")
    elif a.cmd == "excl":
        rows = load_tickets()
        print(f"排面决策 {len(rows)} 条 / {len(set(r['iss'] for r in rows))} 期  "
              f"[{min(r['iss'] for r in rows)}..{max(r['iss'] for r in rows)}]\n")
        print(f"{'档':<12}{'n':>5}{'fair均值':>10}{'实际开出':>10}{'R_excl':>10}   95%CI")
        for r in excl_report(rows):
            star = "  ⭐显著" if (r["ci"][0] > 0 or r["ci"][1] < 0) else ""
            print(f"{r['band']:<12}{r['n']:>5}{r['exp']*100:9.1f}%{r['act']*100:9.1f}%"
                  f"{r['R']*100:+9.1f}pp   [{r['ci'][0]*100:+.1f}, {r['ci'][1]*100:+.1f}]{star}")
    elif a.cmd == "turn":
        # 一转：propose(变异) → replay → validate → archive → rank
        base = json.load(open(a.policy)) if a.policy else {"style": "weighted", "scale": 1.0,
                                                           "weights": fit_bands(tr)[0]}
        pol = json.loads(json.dumps(base))
        if a.files:                      # turn <key> <delta_pp>  手动变异
            k = a.files[0]
            dv = float(a.files[1])
            pol.setdefault("weights", {})[k] = pol.get("weights", {}).get(k, 0.0) + dv
            pol["mutation"] = f"{k}{dv:+.2f}pp"
        m_in, m_out = evaluate(tr, pol), evaluate(te, pol)
        reg = "neutral"
        path = archive_put(pol, reg, m_out)
        recs = archive_load()
        names = [r["policy_id"] for r in recs]
        pols = {r["policy_id"]: r["policy"] for r in recs}
        pairs = {}
        for i, x in enumerate(names):
            for y in names[i+1:]:
                wa, wb, _ = pairwise(te, pols[x], pols[y])
                pairs[(x, y)] = (wa, wb)
        sc = btl(names, pairs) if len(names) > 1 else {names[0]: 0.0}
        rank = sorted(names, key=lambda n: -sc[n]).index(policy_id(pol)) + 1
        ok, g = gate_check(m_out, rank)
        print(f"变异      {pol.get('mutation', '(基线)')}")
        print(f"样本内    BSS {m_in['bss']*100:+.2f}%")
        print(f"★样本外   BSS {m_out['bss']*100:+.2f}%  CI[{m_out['ci95'][0]*100:+.2f},{m_out['ci95'][1]*100:+.2f}]")  # noqa: E501
        print(f"BTL 排名  {rank}/{len(names)}")
        print("Gate:", "  ".join(f"{'✅' if v else '❌'}{k.split()[0]}" for k, v in g.items()))
        print(f"{'✅ 允许进入下期预注册' if ok else '❌ 不得进实盘'}  → {os.path.relpath(path, ROOT)}")  # noqa: E501
        with open(os.path.join(ROOT, "experiments", "attempts.log"), "a") as fh:
            fh.write(f"{datetime.datetime.now().isoformat(timespec='minutes')} | turn | "
                     f"{pol.get('mutation','base')} | {m_out['bss']*100:+.2f}% "
                     f"CI[{m_out['ci95'][0]*100:+.2f},{m_out['ci95'][1]*100:+.2f}] | "
                     f"{'过闸' if ok else '未过闸'}\n")
    elif a.cmd == "regime":
        reg = issue_regimes(rows)
        cnt = collections.Counter(reg.values())
        for i in sorted(reg):
            print(f"  {i}  {reg[i]}")
        print("\n分布:", dict(cnt))
    elif a.cmd == "archive":
        pol = json.load(open(a.policy))
        pol.setdefault("style", "weighted")
        m = evaluate(te, pol)
        reg = a.files[0] if a.files else "neutral"
        path = archive_put(pol, reg, m)
        print(f"入档 {path}\n  BSS={m['bss']*100:+.2f}% CI[{m['ci95'][0]*100:+.2f},{m['ci95'][1]*100:+.2f}]")  # noqa: E501
    elif a.cmd == "rank":
        recs = archive_load()
        if not recs:
            print("档案为空")
            return
        pols = {r["policy_id"]: r["policy"] for r in recs}
        names = list(pols)
        pairs = {}
        for i, x in enumerate(names):
            for y in names[i+1:]:
                wa, wb, _ = pairwise(te, pols[x], pols[y])
                pairs[(x, y)] = (wa, wb)
        sc = btl(names, pairs) if len(names) > 1 else {names[0]: 0.0}
        order = sorted(names, key=lambda n: -sc[n])
        print(f"{'排名':<4}{'policy':<12}{'style':<12}{'regime':<9}{'BTL':>8}{'BSS':>9}  Gate")
        for k, n in enumerate(order, 1):
            r = next(x for x in recs if x["policy_id"] == n)
            ok, g = gate_check(r["metrics"], k)
            fails = [kk for kk, vv in g.items() if not vv]
            print(f"{k:<4}{n:<12}{r['style']:<12}{r['regime']:<9}{sc[n]:+8.3f}"
                  f"{r['metrics']['bss']*100:+8.2f}%  {'✅全过' if ok else '❌'+'/'.join(x.split()[0] for x in fails)}")  # noqa: E501
    elif a.cmd == "tourney":
        pols = {os.path.basename(f): json.load(open(f)) for f in a.files}
        names = list(pols)
        print("两两锦标赛(测试窗,逐场胜负):")
        for i, x in enumerate(names):
            for y in names[i+1:]:
                wa, wb, t = pairwise(te, pols[x], pols[y])
                print(f"  {x} {wa} : {wb} {y}   (平{t})")




# ─────────────────────────── H2 · 表达层指标 ───────────────────────────
FACE_KEY = {"3": "home", "1": "draw", "0": "away"}


def load_tickets():
    """扫全部票面文件 → 去重的排面决策 [{iss,no,face,fair,came_in,band,is_modal}]

    去重口径: (期, 场, 被排面) 唯一 —— 同一期多个票版排掉同一个面只算一次决策。
    """
    res = official_results()
    seen, rows = set(), []
    for p in sorted(glob.glob(os.path.join(ZC, "*-legs*.json"))):
        iss = os.path.basename(p)[:5]
        if iss not in res or not iss.isdigit():
            continue
        try:
            d = json.load(open(p))
        except Exception:
            continue
        legs = d.get("legs") if isinstance(d, dict) else None
        if not isinstance(legs, dict):
            continue
        act = dict(zip([str(i) for i in range(1, 15)], res[iss].split(), strict=False))
        for no, leg in legs.items():
            if not no.isdigit() or not isinstance(leg, dict):
                continue
            faces, fair = leg.get("faces"), leg.get("fair")
            if not faces or not isinstance(fair, dict) or no not in act:
                continue
            modal = max(("3", "1", "0"), key=lambda c: fair[FACE_KEY[c]])
            for c in ("3", "1", "0"):
                if c in faces:
                    continue
                key = (iss, no, c)
                if key in seen:
                    continue
                seen.add(key)
                v = fair[FACE_KEY[c]]
                band = ("翻面(模态)" if c == modal else
                        "省钱≤15" if v <= .15 else
                        "灰带15-20" if v <= .20 else "买方差>20")
                rows.append({"iss": iss, "no": no, "face": c, "fair": v,
                             "came_in": int(act[no] == c), "band": band,
                             "is_modal": c == modal})
    return rows


def excl_report(rows, boots=4000, seed=11):
    out = []
    groups = collections.OrderedDict()
    for r in rows:
        groups.setdefault(r["band"], []).append(r)
    groups["★全体"] = rows
    for band, S in groups.items():
        n = len(S)
        exp = sum(r["fair"] for r in S) / n
        act = sum(r["came_in"] for r in S) / n
        random.seed(seed)
        bs = []
        for _ in range(boots):
            s = [S[random.randrange(n)] for _ in range(n)]
            bs.append(sum(r["came_in"] for r in s) / n - sum(r["fair"] for r in s) / n)
        bs.sort()
        out.append({"band": band, "n": n, "exp": exp, "act": act,
                    "R": act - exp,
                    "ci": [bs[int(boots * .025)], bs[int(boots * .975)]]})
    return out



# ─────────────────────── regime / 档案 / BTL / Gate ───────────────────────
ARCHIVE = os.path.join(ROOT, "experiments", "archive")
STYLES = ("market", "weighted", "ontology", "contrarian")


REGIME_CUTS = (6.97, 7.73)   # 语料三分位, 2026-09-14 标定于 22 期 (cold/neutral/hot 各约 1/3)


def regime_of(rows_of_issue):
    """赛前可判：Σtop1 = 期望模态命中数。不使用赛果。切点=语料三分位。"""
    exp = sum(max(d["prior"].values()) for d in rows_of_issue)
    lo, hi = REGIME_CUTS
    return "cold" if exp <= lo else ("hot" if exp >= hi else "neutral")


def issue_regimes(rows):
    by = collections.OrderedDict()
    for d in rows:
        by.setdefault(d["iss"], []).append(d)
    return {i: regime_of(v) for i, v in by.items()}


def policy_id(pol):
    blob = json.dumps({k: pol.get(k) for k in ("weights", "scale", "style")},
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(blob.encode()).hexdigest()[:10]


def archive_put(pol, regime, metrics):
    style = pol.get("style", "weighted")
    pid = policy_id(pol)
    d = os.path.join(ARCHIVE, regime, style)
    os.makedirs(d, exist_ok=True)
    rec = {"policy_id": pid, "regime": regime, "style": style,
           "policy": pol, "metrics": metrics, **provenance()}
    json.dump(rec, open(os.path.join(d, f"{pid}.json"), "w"), ensure_ascii=False, indent=1)
    return os.path.join(d, f"{pid}.json")


def archive_load():
    out = []
    for f in glob.glob(os.path.join(ARCHIVE, "*", "*", "*.json")):
        try:
            out.append(json.load(open(f)))
        except Exception:
            pass
    return out


def btl(names, pairs, iters=300):
    """Bradley-Terry: pairs[(a,b)] = (wins_a, wins_b) → 实力分(log 尺度, 几何均值归一)"""
    r = {n: 1.0 for n in names}
    for _ in range(iters):
        for n in names:
            num = 0.0
            den = 0.0
            for (a, b), (wa, wb) in pairs.items():
                if a == n:
                    num += wa
                    den += (wa + wb) / (r[a] + r[b])
                elif b == n:
                    num += wb
                    den += (wa + wb) / (r[a] + r[b])
            if den > 0:
                r[n] = max(num / den, 1e-9)
        g = sum(r.values()) / len(r)
        r = {k: v / g for k, v in r.items()}
    return {k: math.log(v) for k, v in r.items()}


def gate_check(metrics, rank, human_ok=None):
    """四道闸。返回 (通过?, 逐条结果)"""
    g = {
        "统计闸 CI下界>0": metrics["ci95"][0] > 0,
        "锦标赛闸 BTL进top3": rank is not None and rank <= 3,
        "泄漏闸 BSS<=+5%": metrics["bss"] <= 0.05,
        "人类闸 Adjudication未否决": human_ok is not False,
    }
    return all(g.values()), g


if __name__ == "__main__":
    main()
