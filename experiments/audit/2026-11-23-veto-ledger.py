"""审票否决的钱账（2026-11-23 项目升级，交付 2）。只读，不写任何文件。

回答两个问题：
A. 实购票：登记时带审票结论的票，按「被否决 / 没被否决」和按否决码分组，各投了多少、派了多少。
B. 预审过的足彩票面版本（`daily/<日>/previews.jsonl`，停售前、带票面、同期同渠道同票面去重）：
   被否决的版本与没被否决的版本，事后按官方开奖与官方奖金各值多少；其中哪些真买了。

口径：派奖只用官方奖金缓存（`zucai/official-prizes.json`）与同一份中奖注数算术
（`betslip.winning_notes`）；任九只有全对一档，胜负彩算一等、二等两档。带作废场或缺奖金的期跳过并报数。
区间：按期重抽样 2,000 次（seed=7）的 95% 区间。预审版本不是「Jun 本来会买的票」，B 段只说明
否决这个标记本身能不能把事后差的票面分出来，不能读成「否决替 Jun 省了多少钱」。

用法：uv run python experiments/audit/2026-11-23-veto-ledger.py --data-dir <数据根>
"""
from __future__ import annotations

import argparse
import glob
import json
import random
from collections import defaultdict
from pathlib import Path

from nutmeg.decision.betslip import RENJIU_PICK, winning_notes, zucai_note_count
from nutmeg.decision.betslip import ZUCAI_CHANNELS as ZUCAI


def jsonl(path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text("utf-8").splitlines() if line.strip()]


def payout_of(channel: str, faces: dict[str, str], draw: list[str], prize: dict) -> float | None:
    if "*" in draw:
        return None
    keys = sorted((k for k, v in faces.items() if v), key=int)
    chosen = [len(set(faces[k])) for k in keys]
    winners = [int(draw[int(k) - 1] in faces[k]) for k in keys]
    if channel == "renjiu":
        per = (prize.get("renjiu") or {}).get("stake_amount")
        if per is None:
            return None
        first, _ = winning_notes(chosen, winners, pick=RENJIU_PICK)
        return first * float(per)
    one = (prize.get("sfc_first") or {}).get("stake_amount")
    two = (prize.get("sfc_second") or {}).get("stake_amount")
    if len(keys) != 14 or two is None:
        return None
    first, second = winning_notes(chosen, winners)
    if first and one is None:
        return None
    return first * float(one or 0) + second * float(two)


def ratio_ci(by_issue: dict[str, list[tuple[float, float]]], boots: int = 2000, seed: int = 7):
    """Σ派奖 / Σ投入，按期重抽样。→ (点估计, 下界, 上界)。"""
    issues = sorted(by_issue)
    if not issues:
        return None
    def tot(keys):
        s = sum(x[0] for k in keys for x in by_issue[k])
        p = sum(x[1] for k in keys for x in by_issue[k])
        return p / s if s else 0.0
    rng = random.Random(seed)
    draws = sorted(tot([rng.choice(issues) for _ in issues]) for _ in range(boots))
    return tot(issues), draws[int(0.025 * boots)], draws[int(0.975 * boots) - 1]


def diff_ci(a: dict, b: dict, boots: int = 2000, seed: int = 7):
    """两组「Σ派奖/Σ投入」之差（a − b），按期重抽样；期取两组并集，同一次抽样两组用同一批期。"""
    issues = sorted(set(a) | set(b))
    def tot(group, keys):
        s = sum(x[0] for k in keys for x in group.get(k, []))
        p = sum(x[1] for k in keys for x in group.get(k, []))
        return p / s if s else 0.0
    rng = random.Random(seed)
    draws = []
    for _ in range(boots):
        keys = [rng.choice(issues) for _ in issues]
        draws.append(tot(a, keys) - tot(b, keys))
    draws.sort()
    return tot(a, issues) - tot(b, issues), draws[int(0.025 * boots)], draws[int(0.975 * boots) - 1]


def fmt(r) -> str:
    return "—" if r is None else f"{r[0]:.2f} [{r[1]:.2f}, {r[2]:.2f}]"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    root = Path(ap.parse_args().data_dir)
    slips = jsonl(root / "betslips.jsonl")
    sb = json.loads((root / "scoreboard.json").read_text("utf-8"))
    prizes = json.loads((root / "zucai" / "official-prizes.json").read_text("utf-8"))["issues"]
    settled = {s["id"]: s for t in sb["tickets"].values() if isinstance(t, dict)
               for s in t.get("slips") or [] if isinstance(s, dict)}

    # ── A 实购票 ────────────────────────────────────────────────────
    print("## A. 实购票（登记时存了审票结论、且已结算）\n")
    groups: dict[str, dict[str, list[tuple[float, float]]]] = defaultdict(lambda: defaultdict(list))
    codes: dict[str, dict[str, list[tuple[float, float]]]] = defaultdict(lambda: defaultdict(list))
    skipped = 0
    for s in slips:
        review = (s.get("diagnosis") or {}).get("review")
        row = settled.get(s["slip_id"])
        if not s.get("purchased") or not isinstance(review, dict) or not row \
                or row.get("payout") is None:
            skipped += 1
            continue
        unit = s.get("issue") or s["placed_at"][:10]
        lane = "足彩" if s["channel"] in ZUCAI else s["channel"]
        pair = (float(row["stake"]), float(row["payout"]))
        groups[f"{lane}·{'否决仍买' if review.get('vetoed') else '未否决'}"][unit].append(pair)
        for c in sorted(set(review.get("codes") or [])):
            codes[f"{lane}·{c}"][unit].append(pair)
    print("| 组 | 张 | 期或日 | 投入 | 派奖 | 净 | 派奖÷投入（按期重抽样 95%） |")
    print("|---|---|---|---|---|---|---|")
    for table in (groups, codes):
        for name in sorted(table):
            flat = [x for v in table[name].values() for x in v]
            st, po = sum(x[0] for x in flat), sum(x[1] for x in flat)
            print(f"| {name} | {len(flat)} | {len(table[name])} | {st:,.0f} | {po:,.0f} "
                  f"| {po - st:+,.0f} | {fmt(ratio_ci(table[name]))} |")
    for lane in ("足彩", "jczq"):
        d = diff_ci(groups[f"{lane}·否决仍买"], groups[f"{lane}·未否决"])
        print(f"\n{lane}：否决仍买 − 未否决（派奖÷投入之差）{d[0]:+.2f} [{d[1]:+.2f}, {d[2]:+.2f}]")
    print(f"\n没有审票结论、未结算或试玩的登记行：{skipped} 条（不在表内）。"
          "一张票可以同时带几个码，按码分组的行互相重叠。\n")

    # ── B 预审过的票面版本 ──────────────────────────────────────────
    print("## B. 预审过的足彩票面版本（停售前，同期同渠道同票面去重）\n")
    bought = {(s.get("issue"), s["channel"], json.dumps(s.get("faces"), sort_keys=True))
              for s in slips if s.get("purchased") and s["channel"] in ZUCAI}
    seen: dict[tuple, dict] = {}
    late = no_prize = 0
    for f in sorted(glob.glob(str(root / "daily" / "*" / "previews.jsonl"))):
        for r in jsonl(f):
            if r.get("channel") not in ZUCAI or not r.get("faces") or not r.get("issue"):
                continue
            pz = prizes.get(str(r["issue"]))
            if not pz or not pz.get("results"):
                no_prize += 1
                continue
            if r["at"][:19].replace("T", " ") > str(pz.get("sale_end") or "9999"):
                late += 1
                continue
            key = (str(r["issue"]), r["channel"], json.dumps(r["faces"], sort_keys=True))
            prev = seen.get(key)
            # 同一票面审过多次：只要有一次被否决就算否决（否决是这张票面的属性，不是时刻的）
            if prev is None:
                seen[key] = dict(r)
            else:
                prev["vetoed"] = bool(prev.get("vetoed")) or bool(r.get("vetoed"))
    table: dict[str, dict[str, list[tuple[float, float]]]] = defaultdict(lambda: defaultdict(list))
    unpriced = 0
    for (issue, channel, faces_key), r in seen.items():
        pz = prizes[issue]
        pay = payout_of(channel, r["faces"], pz["results"].split(), pz)
        if pay is None:
            unpriced += 1
            continue
        notes_stake = float(r.get("stake") or 0)
        if notes_stake <= 0:
            continue
        # 预审记的 stake 含倍数；派奖按单倍票面算后乘同一倍数
        base = zucai_note_count(r["faces"], channel=channel) * 2
        pay *= notes_stake / base if base else 0
        zh = "任九" if channel == "renjiu" else "胜负彩"
        v = "被否决" if r.get("vetoed") else "未否决"
        b = "买了" if (issue, channel, faces_key) in bought else "没买"
        table[f"{zh}·{v}"][issue].append((notes_stake, pay))
        table[f"{zh}·{v}·{b}"][issue].append((notes_stake, pay))
    print("| 组 | 版本数 | 期 | 中的版本 | 投入合计 | 事后派奖 | 派奖÷投入（按期重抽样 95%） |")
    print("|---|---|---|---|---|---|---|")
    for name in sorted(table):
        flat = [x for v in table[name].values() for x in v]
        st, po = sum(x[0] for x in flat), sum(x[1] for x in flat)
        hits = sum(1 for x in flat if x[1] > 0)
        print(f"| {name} | {len(flat)} | {len(table[name])} | {hits} | {st:,.0f} | {po:,.0f} "
              f"| {fmt(ratio_ci(table[name]))} |")
    for zh in ("任九", "胜负彩"):
        d = diff_ci(table[f"{zh}·被否决"], table[f"{zh}·未否决"])
        print(f"\n{zh}：被否决 − 未否决（事后派奖÷投入之差）{d[0]:+.2f} [{d[1]:+.2f}, {d[2]:+.2f}]")
    print(f"\n跳过：停售后才审的 {late} 行、期次无官方开奖的 {no_prize} 行、"
          f"带作废场或缺奖金的 {unpriced} 个版本。")


if __name__ == "__main__":
    main()
