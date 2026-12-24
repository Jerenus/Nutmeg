# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""遮挡回放的补充读法（`docs/superpowers/specs/2026-12-24-chain-masked-replay-reading-supplement.md`）。

    uv run python experiments/chain_replay_supplement.py freeze --work <目录>                      # 记指纹，不接赛果
    uv run python experiments/chain_replay_supplement.py check  --work <目录>                      # 核指纹、只报各组有多少格，不接赛果
    uv run python experiments/chain_replay_supplement.py score  --work <目录> --data-dir <生产>    # 接赛果，只跑一次，协调者放行后才跑

看过主读数之后写的，读数只当线索。四个实验直接调登记时冻结的函数，不另写口径。
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
from pathlib import Path

import chain_replay_load as load
import chain_replay_score as sc
import chain_replay_tickets as tk

from nutmeg.decision import collapse_team, dissent, dissent_b, hole_catch
from nutmeg.decision.packet_pick import market_p, skeleton
from nutmeg.gym.prizes import load_prizes

ROOT = Path(__file__).resolve().parents[1]
FREEZE = Path(__file__).with_name("chain-replay-supplement-freeze.json")
RECORD = Path(__file__).with_name("chain-replay-read-supplement.json")
MAIN_RECORD = Path(__file__).with_name("chain-replay-read-layer2.json")
CODE = ("docs/superpowers/specs/2026-12-24-chain-masked-replay-reading-supplement.md",
        *(f"experiments/{n}.py" for n in ("chain_replay_supplement", "chain_replay_score", "chain_replay_tickets", "chain_replay_load")),
        *(f"nutmeg/decision/{n}.py" for n in ("hole_catch", "collapse_team", "dissent", "dissent_b", "final_review",
                                              "packet_pick", "packet_merged", "double_basis")))
MIN_CELLS = 60          # 平局、减法候选：一组不到这么多格不读
MIN_SIZE = 30           # 单选 / 双选 / 三选分开列时，不到这么多格只列数
MIN_F25B, MIN_F26 = 110, 90
CUT_PP = 10.0           # 「再好也好不过每 100 格 10 格」
Z = 1.959964
CHANNELS = {"sfc": "胜负彩", "rj": "任九"}
BLANK = ["-"] * 14      # check 用的空赛果：哪一面都不活


# —— 输入 ——————————————————————————————————————————————————————————


def packet_path(work: Path, issue: str) -> Path:
    got = sorted((Path(work) / "layer2" / issue).glob("final-*/raw/work/材料/旁车.json"))
    if not got or len({load.sha256(p) for p in got}) != 1:
        raise SystemExit(f"{issue}：第二层会话用的旁车找不到，或几份不一样")
    return got[0]


def issues_of(work: Path) -> list[str]:
    """读法 v4 的第二层主读数那一批期：全链、去掉 26187 和 26188（记忆探针没过的本来就不在票面文件里）。"""
    doc = load._read(Path(work) / "tickets-layer2.json")["issues"]
    return sorted(i for i, t in doc.items() if i not in sc.FIDELITY and t["level"] == load.FULL)


def fingerprints(work: Path) -> dict:
    work = Path(work)
    files = [work / "tickets-layer2.json", work / "masked" / "index.json"]
    for i in issues_of(work):
        files += [work / "layer2" / i / "final.json", packet_path(work, i)]
    return {"code": {p: load.sha256(ROOT / p) for p in CODE},
            "input": {str(p.relative_to(work)): load.sha256(p) for p in files}}


def check_freeze(work: Path, freeze: Path) -> None:
    want, got = load._read(freeze), fingerprints(work)
    bad = sorted(k for part in ("code", "input") for k in {*want[part], *got[part]} if want[part].get(k) != got[part].get(k))
    if bad:
        raise sc.LockedError(f"和冻结时的指纹对不上，拒绝计分：{'、'.join(bad)}")


def read_inputs(work: Path) -> dict[str, dict]:
    """→ {期: {t 票面, legs, rows 遮挡包里的行, packet 旁车＋回放终审}}。"""
    tickets, masked = load._read(Path(work) / "tickets-layer2.json")["issues"], load.read_masked(work)
    out = {}
    for i in issues_of(work):
        packet = load._read(packet_path(work, i)) | {"final": load._read(Path(work) / "layer2" / i / "final.json")}
        out[i] = {"t": tickets[i], "legs": masked[i]["legs"], "rows": masked[i]["rows"], "packet": packet}
    return out


# —— 算法 ——————————————————————————————————————————————————————————


def probs(leg: dict) -> dict[str, float]:
    total = sum(leg["fair"].values())
    return {f: leg["fair"][k] / total for f, k in tk.FACE_KEY.items()}


def boot(xs: list, stat) -> dict:
    """按期有放回重抽（次数、种子同读法 v4）；stat 收一批期，回一个数。"""
    rng = random.Random(sc.SEED)
    got = sorted(stat(rng.choices(xs, k=len(xs))) for _ in range(sc.BOOTS))
    return {"value": stat(xs), "lo": got[int(sc.BOOTS * 0.025)], "hi": got[int(sc.BOOTS * 0.975) - 1]}


def excess(cells: list[dict]) -> float:
    """每 100 格多开几个平（开平 − 去水平局概率）；没有格记 0。"""
    return 100 * sum(c["open"] - c["p"] for c in cells) / len(cells) if cells else 0.0


def draw_cells(faces: dict[str, str], legs: dict, results: list[str]) -> list[dict]:
    """票上每格：盖没盖平、同场同样面数只按价格写时盖没盖平、开没开平。作废场留着算写法，不进赛果那一半。"""
    out = []
    for no, face in faces.items():
        got = results[int(no) - 1]
        out.append({"no": no, "size": len(face), "cover": "1" in face, "void": got == "*", "open": got == "1", "p": probs(legs[no])["1"],
                    "same": "1" in skeleton(market_p({}, legs[no]), len(face))})
    return out


def draw_verdict(wrote: str, miss: dict | None) -> str:
    if wrote == "不够读" or miss is None:
        return "不够读"
    if miss["lo"] > 0:
        return "写得少，漏掉的场开平偏多（线索）" if wrote == "少写" else "没有写少，是盖平的场挑得不好（线索）"
    if miss["hi"] < 0:
        return "没盖平的场开平反而偏少，省平没有吃亏"
    return "写得比价格少，看不出代价" if wrote == "少写" else "看不出少写平局"


def draws(per: list[dict]) -> dict:
    """一个玩法的平局读数。per＝每期 {chain: 格, base: 格}。"""
    cells = [c for x in per for c in x["chain"]]
    base = [c for x in per for c in x["base"]]
    live, blive = [c for c in cells if not c["void"]], [c for c in base if not c["void"]]
    cov, unc = [c for c in live if c["cover"]], [c for c in live if not c["cover"]]
    n = len(per)

    def count(x, who, key):
        return sum(c[key] for c in x[who])

    enough = n >= sc.MIN_ISSUES
    vs_same = boot(per, lambda s: statistics.fmean(count(x, "chain", "cover") - count(x, "chain", "same") for x in s)) if enough else None
    vs_base = boot(per, lambda s: statistics.fmean(count(x, "chain", "cover") - count(x, "base", "cover") for x in s)) if enough else None
    miss = boot(per, lambda s: (excess([c for x in s for c in x["chain"] if not c["void"] and not c["cover"]])
                                - excess([c for x in s for c in x["chain"] if not c["void"] and c["cover"]]))) \
        if enough and min(len(cov), len(unc)) >= MIN_CELLS else None
    wrote = "不够读" if vs_same is None else "少写" if vs_same["hi"] < 0 else "多写" if vs_same["lo"] > 0 else "看不出多写少写"

    def part(cs):
        c, u = [x for x in cs if x["cover"]], [x for x in cs if not x["cover"]]
        return {"cells": len(cs), "cover": len(c), "cover_open": sum(x["open"] for x in c), "cover_expect": sum(x["p"] for x in c),
                "uncover_open": sum(x["open"] for x in u), "uncover_expect": sum(x["p"] for x in u)}

    return {"issues": n, "cells": len(cells), "void": len(cells) - len(live),
            "covered": {"final": sum(c["cover"] for c in cells), "same_size_price": sum(c["same"] for c in cells),
                        "price_only": sum(c["cover"] for c in base)},
            "expected_draws": {"all_final_cells": sum(c["p"] for c in cells), "in_final_covered": sum(c["p"] for c in cells if c["cover"]),
                               "in_same_size_covered": sum(c["p"] for c in cells if c["same"]),
                               "all_price_only_cells": sum(c["p"] for c in base),
                               "in_price_only_covered": sum(c["p"] for c in base if c["cover"])},
            "opened_draws": {"on_final_cells": sum(c["open"] for c in live), "final_hit": sum(c["open"] for c in cov),
                             "same_size_hit": sum(c["open"] and c["same"] for c in live),
                             "on_price_only_cells": sum(c["open"] for c in blive),
                             "price_only_hit": sum(c["open"] and c["cover"] for c in blive)},
            "cover_diff_vs_same_size": vs_same, "cover_diff_vs_price_only": vs_base, "wrote": wrote,
            "uncovered_excess_per100": excess(unc), "covered_excess_per100": excess(cov), "miss_contrast_per100": miss,
            "by_size": {name: part([c for c in live if c["size"] == k]) | {"note": "" if sum(c["size"] == k for c in live) >= MIN_SIZE else f"不到 {MIN_SIZE} 格，只列数"}
                        for k, name in ((1, "单选"), (2, "双选"), (3, "三选"))},
            "read": draw_verdict(wrote, miss)}


def pair_cell(no: str, a: str, b: str, leg: dict, results: list[str]) -> dict | None:
    """两种写法的一格（a 对照、b 要看的那种）。字段照 `dissent.cells`，方差直接用它的 `var_of`。作废场不计。"""
    got = results[int(no) - 1]
    if got == "*":
        return None
    p = probs(leg)
    return {"no": no, "a": a, "b": b, "opened": got, "pa": sum(p[f] for f in a), "pb": sum(p[f] for f in b), "ps": sum(p[f] for f in a if f in b)}


def pair_reading(cells: list[dict]) -> dict:
    """b 比 a 每 100 格多活几格，扣掉市场给的差；区间照 F25 登记的正态近似。"""
    n = len(cells)
    if not n:
        return {"n": 0}
    value = 100 * sum((c["opened"] in c["b"]) - (c["opened"] in c["a"]) - (c["pb"] - c["pa"]) for c in cells) / n
    se = 100 * sum(dissent.var_of(c) for c in cells) ** 0.5 / n
    return {"n": n, "b_alive": sum(c["opened"] in c["b"] for c in cells), "a_alive": sum(c["opened"] in c["a"] for c in cells),
            "b_expect": sum(c["pb"] for c in cells), "a_expect": sum(c["pa"] for c in cells),
            "value": value, "lo": value - Z * se, "hi": value + Z * se, "detectable": sc.DETECT * se}


def candidate_verdict(r: dict) -> str:
    if r["n"] < MIN_CELLS:
        return f"看不出（不够读，要 ≥{MIN_CELLS} 格）"
    return "建议留" if r["lo"] > 0 else "建议砍" if r["hi"] < CUT_PP else "看不出"


def mech_cells(x: dict, results: list[str]) -> dict[str, list[dict]]:
    """补面、胆表定的面和价格两面不同的格（第一层口径：不带终审）。"""
    out = {"bu": [], "dan": []}
    for no, leg in x["legs"].items():
        face, who = tk.mech_face(x["rows"].get(no) or {}, leg, tk.Options())
        price = skeleton(market_p({}, leg), 2)
        key = {"补面": "bu", "胆表": "dan"}.get(who)
        if key and face != price and (c := pair_cell(no, price, face, leg, results)):
            out[key].append(c)
    return out


def cut_row(x: dict, results: list[str]) -> dict | None:
    """收单顺序：判断序的票 − 机器序的票，活格数差与市场给的差（两张票相加，和主读数同一口径）。"""
    m = x["t"]["stages"]["cut"]
    if m is None:
        return None
    out = {}
    for key in CHANNELS:
        on, off = x["t"]["function"][key], m[f"off_{key}"]
        on, off = on or {}, off or {}
        moved = tk.cells(on, off)
        out[key] = {"moved": len(moved), "actual": len(sc.alive(on, results)) - len(sc.alive(off, results)),
                    "expected": sum(probs(x["legs"][n])[f] * ((f in on.get(n, "")) - (f in off.get(n, ""))) for n in moved for f in "310"
                                    if results[int(n) - 1] != "*")}
    return out


def cut_reading(rows: list[dict]) -> dict:
    parts = {k: {f: sum(r[k][f] for r in rows) for f in ("moved", "actual", "expected")} for k in CHANNELS}
    if len(rows) < sc.MIN_ISSUES:
        return {"n": len(rows), "by_channel": parts, "read": f"看不出（不够读，要 ≥{sc.MIN_ISSUES} 期）"}
    ci = boot(rows, lambda s: statistics.fmean(sum(r[k]["actual"] - r[k]["expected"] for k in CHANNELS) for r in s))
    return {"n": len(rows), "by_channel": parts, **ci,
            "read": "建议砍（改回机器序）" if ci["hi"] < 0 else "建议留" if ci["lo"] > 0 else "看不出"}


# —— 四个往后记的实验 ————————————————————————————————————————————————


def _experiment(r: dict, n_min: int, *, more_is_same: bool) -> dict:
    out = {k: r[k] for k in ("n", "hits", "expected", "hits_b", "hits_a", "expected_b", "expected_a", "metric_pp", "ci_low_pp", "ci_high_pp") if k in r}
    out |= {"sub": {k: r[k] for k in ("control", "groups", "strata", "draw", "pair") if k in r}}
    if r["n"] < n_min:
        return out | {"read": f"不够读（要 ≥{n_min}）"}
    half = (r["ci_high_pp"] - r["ci_low_pp"]) / 2
    out["detectable"] = sc.DETECT * half / Z
    up, down = r["ci_low_pp"] >= 0, r["ci_high_pp"] < 0
    if not more_is_same:
        up, down = r["ci_high_pp"] <= 0, r["ci_low_pp"] > 0
    return out | {"read": "预筛方向和登记的说法一致" if up else "预筛方向和登记的说法相反" if down else "看不出"}


def experiments(data: dict[str, dict], results: dict[str, list[str]]) -> dict:
    """调登记时冻结的 `tallies`（start=None＝重算，不看期号与落盘时刻）与 `reading`；逐场说明不进结果。"""
    def rows(mod):
        return [{"issue": i, **r} for i, x in data.items()
                for r in mod.tallies(i, x["packet"], x["legs"], results[i], source="回放", start=None)]

    hole = rows(hole_catch)
    same = {"read": "同一批期重算，不算预筛"}
    return {"F23": _experiment(hole_catch.reading(hole, "hole_fav", issue_from=0), 0, more_is_same=True) | same,
            "F24": _experiment(hole_catch.reading(hole, "catch_draw", issue_from=0), 0, more_is_same=True) | same,
            "F25b": _experiment(dissent_b.reading(rows(dissent_b), issue_from=0), MIN_F25B, more_is_same=True),
            "F26": _experiment(collapse_team.reading(rows(collapse_team), issue_from=0), MIN_F26, more_is_same=False)}


# —— 合起来 ————————————————————————————————————————————————————————


def supplement(data: dict[str, dict], results: dict[str, list[str]]) -> dict:
    mech = {i: mech_cells(x, results[i]) for i, x in data.items()}
    second = [c for i, x in data.items() for c in dissent_b.cells(x["packet"], x["legs"], results[i])["by_source"]["r2"]]
    cand = {"second": pair_reading(second), "bu": pair_reading([c for m in mech.values() for c in m["bu"]]),
            "dan": pair_reading([c for m in mech.values() for c in m["dan"]])}
    cuts = [r for i, x in data.items() if (r := cut_row(x, results[i]))]
    return {"reading": "supplement-1", "after_main": True, "in_sample": True, "issues": list(data),
            "draws": {k: draws([{"chain": draw_cells(x["t"]["chain"][k], x["legs"], results[i]),
                                 "base": draw_cells(x["t"]["base"][k], x["legs"], results[i])} for i, x in data.items()]) for k in CHANNELS},
            "experiments": experiments(data, results),
            "candidates": {k: r | {"read": candidate_verdict(r)} for k, r in cand.items()}
            | {"cut": cut_reading(cuts), "gates": {"read": "算不了", "why": "回放没有跑四道门，契约也不改票面"}}}


def check_same_results(data: dict[str, dict], results: dict[str, list[str]], main_record: Path) -> None:
    """用的赛果要和主读数那次是同一份：逐期核两种票的活格数。对不上只报期号，不报数。"""
    rec = load._read(main_record)["issues"]
    bad = [i for i, x in data.items() for k in CHANNELS for who in ("chain", "base")
           if len(sc.alive(x["t"][who][k], results[i])) != rec[i][k][who]["alive"]]
    if bad:
        raise sc.LockedError(f"赛果和主读数那次对不上：{'、'.join(sorted(set(bad)))}")


def run_score(work: Path, data_dir: Path, *, freeze: Path = FREEZE, record: Path = RECORD, main_record: Path = MAIN_RECORD) -> dict:
    if Path(record).exists():
        raise sc.LockedError(f"已经读过一次（{Path(record).name}）；再读要另立版本")
    check_freeze(work, freeze)
    data = read_inputs(work)
    for i in data:
        load.check_holdout(data_dir, i)                 # 接赛果之前先查不碰段
    prizes = load_prizes(Path(data_dir) / "zucai")
    if missing := [i for i in data if i not in prizes]:
        raise sc.LockedError(f"缺官方赛果：{'、'.join(missing)}")
    results = {i: prizes[i]["results"].split() for i in data}
    check_same_results(data, results, main_record)
    out = supplement(data, results) | {"freeze_sha256": load.sha256(freeze)}
    load.write_json(record, out)
    return out


def sizes(data: dict[str, dict]) -> dict:
    """各组有多少格。赛果一律用空串，只能数出组的大小。F24 的分母要看热门赢没赢，这里数不出。"""
    mech = [mech_cells(x, BLANK) for x in data.values()]
    ds = [dissent_b.cells(x["packet"], x["legs"], BLANK) for x in data.values()]
    cs = [collapse_team.cells(x["packet"], x["legs"], BLANK) for x in data.values()]
    hs = [c for x in data.values() for c in hole_catch.cells(x["packet"], x["legs"], BLANK)]
    return {"期": len(data), "补面": sum(len(m["bu"]) for m in mech), "胆表": sum(len(m["dan"]) for m in mech),
            "第二读": sum(len(d["by_source"]["r2"]) for d in ds),
            "F25b 主组": sum(len(d["pooled"]) for d in ds), "F25b 缺": sum(len(d["gap"]) for d in ds),
            "F26 主组": sum(len(c["teams"]) for c in cs), "F26 缺": sum(len(c["gap"]) for c in cs),
            "F23 主组": sum(bool(c["fav"]) and c["hole"] == "不在热门" for c in hs),
            "收单顺序有材料的期": sum(x["t"]["stages"]["cut"] is not None for x in data.values())}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("freeze", "check", "score"))
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--data-dir", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "freeze":
        if RECORD.exists():
            raise SystemExit("已经读过一次，不能再改冻结")
        load.write_json(FREEZE, fingerprints(a.work))
        print(f"冻结指纹 {load.sha256(FREEZE)}")
    elif a.cmd == "check":
        check_freeze(a.work, FREEZE)
        print(json.dumps(sizes(read_inputs(a.work)), ensure_ascii=False))
    else:
        if a.data_dir is None:
            raise SystemExit("计分要给 --data-dir")
        print(json.dumps(run_score(a.work, a.data_dir), ensure_ascii=False, indent=1))
        print("还没记账：用 experiments/attempts.py 的 log_attempt 记一笔。")


if __name__ == "__main__":
    main()
