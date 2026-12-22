# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""票面 + 官方赛果 → 计分。整条回放里唯一接赛果的一步。

- 26187、26188 之外的期默认拒绝：正式读数要显式 `formal_read`，而且只读一次（记录文件在就拒绝）。
- 主读数、区间、最少期数按读法 v4 写死（`…-reading-v4.md`＝v3 加一条「任九两张时取第一张」；v3＝v2 加一条「第二层以终审自己写的票为准」；v2＝设计 §6 加一列描述）；这里的常量改了就不是同一次读数。
"""

from __future__ import annotations

import json
import random
import statistics
from pathlib import Path

from chain_replay_load import FULL, check_holdout, sha256, write_json

from nutmeg.decision.betslip import BetSlip
from nutmeg.gym.board import ZucaiIssue
from nutmeg.gym.payout import settle_zucai
from nutmeg.gym.prizes import load_prizes

FIDELITY = ("26187", "26188")
READING = "v4"
MIN_ISSUES = 20
BOOTS, SEED = 10_000, 20261222
FLAT_CELLS = 0.5            # 平均每期动不到半格＝基本不动票面
DETECT = 2.8                # 80% 把握、双侧 5% 的可测最小差＝2.8 × 标准误


class LockedError(RuntimeError):
    """这一期还不许计分。"""


def check_allowed(issues, *, formal: bool = False) -> None:
    extra = sorted(set(issues) - set(FIDELITY))
    if extra and not formal:
        raise LockedError(f"保真检查只许 {'、'.join(FIDELITY)}；{'、'.join(extra)} 要走正式读数（只读一次）")


def alive(faces: dict[str, str], results: list[str]) -> list[str]:
    """活的场。作废场哪一面都算活。"""
    return [n for n, f in faces.items() if results[int(n) - 1] in f or results[int(n) - 1] == "*"]


def score(faces: dict[str, str], channel: str, issue: str, prize: dict) -> dict:
    res = prize["results"].split()
    live = alive(faces, res)
    paid = settle_zucai(
        BetSlip(slip_id="replay", channel=channel, placed_at="", legs=[], issue=issue, faces=faces),
        ZucaiIssue(issue=issue, sale_deadline=None, matches={}, results=prize["results"], prizes=prize))
    net = None if paid["payout"] is None else round(paid["payout"] - paid["stake"], 2)
    return {"alive": len(live), "of": len(faces), "dead": [n for n in faces if n not in live],
            "stake": paid["stake"], "payout": paid["payout"], "net": net}


def boot_ci(xs: list[float]) -> tuple[float, float, float]:
    """按期有放回重抽 → (均值, 下限, 上限)。一期一个数，重抽单位就是期。"""
    rng = random.Random(SEED)
    means = sorted(statistics.fmean(rng.choices(xs, k=len(xs))) for _ in range(BOOTS))
    return statistics.fmean(xs), means[int(BOOTS * 0.025)], means[int(BOOTS * 0.975) - 1]


def verdict(xs: list[float]) -> dict:
    """主读数的写死读法。"""
    if len(xs) < MIN_ISSUES:
        return {"n": len(xs), "read": f"不够读（要 ≥{MIN_ISSUES} 期）"}
    mean, lo, hi = boot_ci(xs)
    se = statistics.stdev(xs) / len(xs) ** 0.5
    read = ("样本内看着比只按价格多活" if lo > 0 else "样本内看着更差" if hi < 0 else "看不出差别")
    return {"n": len(xs), "mean": mean, "lo": lo, "hi": hi, "detectable": DETECT * se, "read": read}


def price_adjusted(actual: list[float], expected: list[float]) -> dict:
    """读法 v2 多的一列：每期的差减去市场价给的预期差。只描述，不给结论词。"""
    xs = [a - e for a, e in zip(actual, expected, strict=True)]
    if len(xs) < MIN_ISSUES:
        return {"n": len(xs), "note": f"不够读（要 ≥{MIN_ISSUES} 期）"}
    mean, lo, hi = boot_ci(xs)
    return {"n": len(xs), "mean": mean, "lo": lo, "hi": hi, "expected_mean": statistics.fmean(expected),
            "note": "只作描述，不参与判定"}


def stage_verdict(moved: list[int], good_minus_bad: list[int]) -> str:
    if len(moved) < MIN_ISSUES:
        return "不够读"
    if statistics.fmean(moved) < FLAT_CELLS:
        return "基本不动票面（减法候选）"
    _, lo, hi = boot_ci([float(x) for x in good_minus_bad])
    return "动了，样本内偏坏（减法候选）" if hi < 0 else "动了，样本内偏好" if lo > 0 else "动了，看不出好坏"


def _right_wrong(on: dict, off: dict, moved: list[str], results: list[str]) -> tuple[int, int]:
    """动的格里：开着活、关掉死几格；反过来几格。没选的场不算活。"""
    a, b = set(alive(on or {}, results)), set(alive(off or {}, results))
    return sum(n in a and n not in b for n in moved), sum(n in b and n not in a for n in moved)


def double_faces(faces: dict[str, str], fair: dict[str, dict], results: list[str]) -> dict:
    """双选里第一面、第二面、排掉的面各开几次，旁边是市场价给的期望次数。作废场不计。"""
    key = {"3": "home", "1": "draw", "0": "away"}
    out = {k: {"open": 0, "expect": 0.0} for k in ("first", "second", "dropped")}
    for no, face in faces.items():
        got = results[int(no) - 1]
        if len(face) != 2 or got == "*":
            continue
        p = {f: fair[no][key[f]] for f in "310"}
        first, second = sorted(face, key=lambda f: -p[f])
        drop = next(f for f in "310" if f not in face)
        for name, f in (("first", first), ("second", second), ("dropped", drop)):
            out[name]["open"] += f == got
            out[name]["expect"] += p[f] / sum(p.values())
    return out


def formal_read(tickets_path: Path, freeze_sha: str, data_dir: Path, record: Path) -> dict:
    """一层的正式读数，只读一次（两层同一个入口，各有各的票面文件与记录文件）。26187、26188 不进合计；缩减链单列、不进主读数。"""
    if Path(record).exists():
        raise LockedError(f"已经读过一次（{Path(record).name}）；再读要另立版本")
    if sha256(tickets_path) != freeze_sha:
        raise LockedError("票面文件和冻结时的指纹对不上，拒绝计分")
    top = json.loads(Path(tickets_path).read_text(encoding="utf-8"))
    doc = top["issues"]
    for issue in doc:
        check_holdout(data_dir, issue)                    # 接赛果之前先查不碰段
    prizes = load_prizes(Path(data_dir) / "zucai")
    rows, stages = {}, {}
    for issue, t in doc.items():
        if issue in FIDELITY or issue not in prizes:
            continue
        p, res = prizes[issue], prizes[issue]["results"].split()
        row = {"level": t["level"], "expected": t["expected"]["mean"]}
        for ch, key in (("shengfucai", "sfc"), ("renjiu", "rj")):
            if t["chain"][key]:
                row[key] = {"chain": score(t["chain"][key], ch, issue, p),
                            "base": score(t["base"][key], ch, issue, p)}
        if t["chain"].get("rj2"):                 # 读法 v4：第二张任九只并排列出
            row["rj2"] = score(t["chain"]["rj2"], "renjiu", issue, p)
        if t.get("function"):                     # 读法 v3：接回第一层函数收出来的票只作对照
            row["function"] = {k: score(f, ch, issue, p) for ch, k in (("shengfucai", "sfc"), ("renjiu", "rj"))
                               if (f := t["function"][k])}
        row["doubles"] = double_faces(t["chain"]["sfc"], t["fair"], res)
        rows[issue] = row
        if t["level"] == FULL:
            on = t.get("function") or t["chain"]  # 环节开关是第一层函数算的，开着的那一版也要取函数的票
            for name, m in t["stages"].items():
                if m is None:                     # 这期没有该环节的材料，不当 0 格
                    continue
                ok, bad = _right_wrong(on["sfc"], m["off_sfc"], m["sfc"], res)
                ok2, bad2 = _right_wrong(on["rj"], m["off_rj"], m["rj"], res)
                stages.setdefault(name, []).append(
                    {"moved": len(m["sfc"]) + len(m["rj"]), "good": ok + ok2, "bad": bad + bad2})
    full = [r for r in rows.values() if r["level"] == FULL]

    def diffs(rs, key):
        return [float(r[key]["chain"]["alive"] - r[key]["base"]["alive"]) for r in rs if key in r]

    out = {
        "reading": READING, "tickets_sha256": freeze_sha, "in_sample": True,
        "main": verdict(diffs(full, "sfc")),
        "price_adjusted": price_adjusted(diffs(full, "sfc"), [r["expected"] for r in full]),
        "secondary": {"rj_diff": diffs(full, "rj"),
                      "full_hits": {f"{key}.{who}": sum(not r[key][who]["dead"] for r in full if key in r)
                                    for key in ("sfc", "rj") for who in ("chain", "base")},
                      "sfc_13_of_14": {who: sum(len(r["sfc"][who]["dead"]) == 1 for r in full)
                                       for who in ("chain", "base")},
                      "net": {f"{key}.{who}": sum(r[key][who]["net"] or 0 for r in full if key in r)
                              for key in ("sfc", "rj") for who in ("chain", "base")},
                      "doubles": {k: {x: sum(r["doubles"][k][x] for r in full) for x in ("open", "expect")}
                                  for k in ("first", "second", "dropped")},
                      "reduced_sfc_diff": diffs([r for r in rows.values() if r["level"] != FULL], "sfc")},
        "stages": {n: {"n": len(xs), "moved_per_issue": statistics.fmean(x["moved"] for x in xs),
                       "good": sum(x["good"] for x in xs), "bad": sum(x["bad"] for x in xs),
                       "read": stage_verdict([x["moved"] for x in xs], [x["good"] - x["bad"] for x in xs])}
                   for n, xs in stages.items()},
        "issues": rows,
    }
    if top.get("layer") == 2:
        out |= {"layer": 2, "left_out": top["left_out"], "describe": layer2_columns(full)}
    write_json(record, out)
    return out


def layer2_columns(full: list[dict]) -> dict:
    """第二层并排的几列，只作描述：函数收出来的票对基线的差；第二张任九；两张里至少一张九场全活的期数。"""
    fn = [r for r in full if r.get("function")]
    two = [r for r in full if r.get("rj2")]
    return {"function_sfc_diff": [r["function"]["sfc"]["alive"] - r["sfc"]["base"]["alive"] for r in fn],
            "function_rj_diff": [r["function"]["rj"]["alive"] - r["rj"]["base"]["alive"] for r in fn if "rj" in r["function"]],
            "two_renjiu_issues": len(two), "second_rj_alive": [r["rj2"]["alive"] for r in two],
            "either_renjiu_full": sum(not r["rj"]["chain"]["dead"] or not (r.get("rj2") or {"dead": ["-"]})["dead"] for r in full)}
