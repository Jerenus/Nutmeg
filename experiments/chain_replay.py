# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""整条判断链的遮挡回放（设计：`docs/superpowers/specs/2026-12-22-chain-masked-replay-design.md`；读法 v4：同目录 `…-reading-v4.md`）。

    uv run python experiments/chain_replay.py prepare  --data-dir <生产> --work <目录> [--snapshot 26182=<副本>]
    uv run python experiments/chain_replay.py tickets  --work <目录> [--off dan,bu] [--nine dict] [--cut machine]
    uv run python experiments/chain_replay.py stages   --work <目录>
    uv run python experiments/chain_replay.py fidelity --work <目录> --data-dir <生产>
    uv run python experiments/chain_replay.py score    --work <目录> --data-dir <生产> --freeze <票面指纹> --formal

prepare 只读生产数据、写遮挡包；tickets 只读遮挡包；fidelity 与 score 才接赛果。
fidelity 只算 26187、26188；其余期要 `score --formal`，只读一次。
"""

from __future__ import annotations

import argparse
import json
import statistics
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import chain_replay_load as load
import chain_replay_tickets as tk
import holdout

MANIFEST = Path(__file__).with_name("chain-replay-manifest.json")
RECORDS = {1: Path(__file__).with_name("chain-replay-read-layer1.json"), 2: Path(__file__).with_name("chain-replay-read-layer2.json")}


def _bundle(job):
    data_dir, issue, snaps = job
    try:
        bundle, sources = load.build_bundle(data_dir, issue, snaps)
    except holdout.HoldoutError:
        return issue, None, None, None
    return issue, bundle, sources, load.inventory(data_dir, issue, bundle, sources)


def cmd_prepare(a) -> None:
    snaps = {k: Path(v) for k, v in (s.split("=", 1) for s in a.snapshot)}
    with ProcessPoolExecutor(a.jobs) as pool:
        got = list(pool.map(_bundle, [(a.data_dir, i, snaps) for i in load.ISSUES]))
    dropped = [i for i, b, _, _ in got if b is None]
    got = [x for x in got if x[1] is not None]
    load.write_masked(a.work, {i: (b, s) for i, b, s, _ in got})
    load.write_json(a.manifest, {i: inv for i, _, _, inv in got})
    for i, b, _, inv in got:
        d0 = b["d0"] or {}
        print(i, b["level"], "旁车原位", inv["packet_in_place"], "| D0", d0.get("hash"), str(d0.get("at"))[5:16],
              "近似" if d0.get("approx") else "", "| 存疑场", ",".join(b["doubt"]) or "无",
              "| 终审", inv["final"], "| 胆表行", inv["t2_rows"], "缺条数", inv["t2_no_k"])
    n = sum(b["level"] == load.FULL for _, b, _, _ in got)
    print(f"全链 {n} 期，缩减链 {len(got) - n} 期，不碰段剔除 {len(dropped)} 期 {','.join(dropped)}".rstrip())


def _tickets(job):
    issue, bundle, opt = job
    legs = bundle["legs"]
    chain = tk.issue_tickets(bundle, opt)
    base = {"sfc": tk.baseline(legs, opt.cap_sfc, "shengfucai"), "rj": tk.baseline(legs, opt.cap_rj, "renjiu")}
    mean, var = tk.expected_diff(chain["sfc"], base["sfc"], legs)
    return issue, {
        "level": bundle["level"], "chain": chain, "base": base,
        # 敏感性一列：帽＝链实际花的钱
        "base_same_spend": {"sfc": tk.baseline(legs, tk.stake(chain["sfc"]), "shengfucai")},
        "stages": tk.stage_moves(bundle, opt), "expected": {"mean": mean, "var": var},
        "fair": {n: leg["fair"] for n, leg in legs.items()},
    }


def _options(a) -> tk.Options:
    return tk.Options(off=frozenset(x for x in a.off.split(",") if x), nine=a.nine, cut=a.cut,
                      cap_sfc=a.cap_sfc, cap_rj=a.cap_rj)


def _path(a) -> Path:
    return Path(a.work) / "tickets.json"


def line(faces) -> str:
    return " ".join(f"{n}:{f}" for n, f in sorted((faces or {}).items(), key=lambda kv: int(kv[0])))


def cmd_tickets(a) -> None:
    opt = _options(a)
    bundles = load.read_masked(a.work)
    with ProcessPoolExecutor(a.jobs) as pool:
        got = dict(pool.map(_tickets, [(i, b, opt) for i, b in bundles.items()]))
    load.write_json(_path(a), {"options": {"off": sorted(opt.off), "nine": opt.nine, "cut": opt.cut,
                                           "cap_sfc": opt.cap_sfc, "cap_rj": opt.cap_rj}, "issues": got})
    for i, t in got.items():
        print(i, t["level"], "胜负彩", line(t["chain"]["sfc"]), f"¥{tk.stake(t['chain']['sfc'])}",
              "| 任九", line(t["chain"]["rj"]))
    print(f"票面指纹 {load.sha256(_path(a))}")


def cmd_stages(a) -> None:
    """每个环节动几格（不碰赛果），和按市场价估的可测最小差。"""
    doc = json.loads(_path(a).read_text(encoding="utf-8"))["issues"]
    names = {**tk.STAGES, "cut": "收单顺序（判断序 → 机器序）", "nine": "选场骨架（D0 → 字典九场）"}
    for level in (load.FULL, load.REDUCED):
        rows = [t for t in doc.values() if t["level"] == level]
        if not rows:
            continue
        print(f"\n{level} {len(rows)} 期\n  环节 | 有材料的期 | 判断面动 | 胜负彩动 | 任九动 | 每期平均（两张票）")
        for name, cn in names.items():
            got = [m for t in rows if (m := t["stages"][name])]
            if not got:
                print(f"  {cn} | 0 | 没有材料，量不了")
                continue
            j, s, r = (sum(len(m[k]) for m in got) for k in ("judged", "sfc", "rj"))
            print(f"  {cn} | {len(got)} | {j} | {s} | {r} | {(s + r) / len(got):.2f}")
        diff = [len(tk.cells(t["chain"]["sfc"], t["base"]["sfc"])) for t in rows]
        mean = statistics.fmean(t["expected"]["mean"] for t in rows)
        se = sum(t["expected"]["var"] for t in rows) ** 0.5 / len(rows)
        print(f"  链与只按价格的胜负彩票每期平均 {statistics.fmean(diff):.1f} 格不同；"
              f"按市场价预期每期差 {mean:+.2f} 格，标准误 {se:.2f}，可测最小差 {2.8 * se:.2f} 格")


def cmd_fidelity(a) -> None:
    import chain_replay_fidelity as fid

    fid.run(a.work, a.data_dir)


def cmd_score(a) -> None:
    import chain_replay_score as sc

    path = _path(a) if a.layer == 1 else Path(a.work) / "tickets-layer2.json"
    doc = json.loads(path.read_text(encoding="utf-8"))["issues"]
    sc.check_allowed(doc, formal=a.formal)
    if not a.freeze:
        raise SystemExit("正式读数要给 --freeze <票面指纹>")
    out = sc.formal_read(path, a.freeze, a.data_dir, a.record or RECORDS[a.layer])
    print(json.dumps({k: out[k] for k in ("main", "price_adjusted", "secondary", "stages", "describe") if k in out}, ensure_ascii=False, indent=1))
    print("还没记账：读数出结论后用 experiments/attempts.py 的 log_attempt 记一笔。")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("prepare", cmd_prepare), ("tickets", cmd_tickets), ("stages", cmd_stages),
                     ("fidelity", cmd_fidelity), ("score", cmd_score)):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        p.add_argument("--work", type=Path, required=True)
        p.add_argument("--jobs", type=int, default=6)
        if name in ("prepare", "fidelity", "score"):
            p.add_argument("--data-dir", type=Path, required=True)
        if name == "prepare":
            p.add_argument("--snapshot", action="append", default=[], help="期=停售前副本的路径")
            p.add_argument("--manifest", type=Path, default=MANIFEST)
        if name == "tickets":
            p.add_argument("--off", default="", help="关掉的环节，逗号分隔：" + ",".join(tk.STAGES))
            p.add_argument("--nine", choices=tk.NINES, default="d0")
            p.add_argument("--cut", choices=("judge", "machine"), default="judge")
            p.add_argument("--cap-sfc", type=int, default=tk.SFC_CAP_YUAN)
            p.add_argument("--cap-rj", type=int, default=tk.RENJIU_CAP_YUAN)
        if name == "score":
            p.add_argument("--formal", action="store_true", help="正式读数：26187、26188 以外的期，只读一次")
            p.add_argument("--freeze", default="")
            p.add_argument("--record", type=Path)
            p.add_argument("--layer", type=int, choices=(1, 2), default=1)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
