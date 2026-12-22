# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""第二层的票面文件（读法 v4）：终审自己写的票为准，接回第一层函数收出来的票并排。不接赛果。

    uv run python experiments/chain_replay_l2_tickets.py --work <目录>        # 全部期跑完才肯写；写好的指纹就是冻结
    uv run python experiments/chain_replay.py score --layer 2 --formal --freeze <指纹> …   # 协调者放行后才跑，只读一次
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import chain_replay_l2 as l2
import chain_replay_l2_pack as pk
import chain_replay_load as load
import chain_replay_tickets as tk

NAME = "tickets-layer2.json"
KINDS = {"second": "r", "adverse": "adv"}


def faces(raw: dict) -> dict[str, str]:
    return {str(int(n)): tk.canon(f) for n, f in raw.items()}


def two_renjiu(final: dict) -> tuple[dict, dict | None]:
    """→ (第一张, 第二张或 None)。标签里写「主票」的那张是第一张；没有（或两张都写了）就按写的顺序。"""
    got = final["renjiu"]["tickets"]
    marked = [t for t in got if "主票" in str(t.get("label") or "")]
    first = marked[0] if len(marked) == 1 else got[0]
    rest = [t for t in got if t is not first]
    return faces(first["faces"]), faces(rest[0]["faces"]) if rest else None


def moves(masked: dict, final: dict, opt: tk.Options) -> dict:
    """每个环节动几格，按第一层函数算。第二读、反方有条目但倾向都是维持的期记 0 格，不当没材料。"""
    out = tk.stage_moves(pk.bundle_with(masked, final), opt)
    full = tk.issue_tickets(pk.bundle_with(masked, final), opt)
    have = {str(c.get("key")).split(":")[0] for c in final.get("conflicts") or []}
    for stage, kind in KINDS.items():
        if out[stage] is None and kind in have:
            out[stage] = {"sfc": [], "rj": [], "judged": [], "off_sfc": full["sfc"], "off_rj": full["rj"]}
    return out


def row(masked: dict, final: dict) -> dict:
    opt, legs = tk.Options(), masked["legs"]
    rj, rj2 = two_renjiu(final)
    fn = pk.judged_and_ticket(masked, final, opt.cap_sfc, opt.cap_rj)
    chain = {"sfc": faces(final["sfc"]["faces"]), "rj": rj, "rj2": rj2}
    base = {"sfc": tk.baseline(legs, opt.cap_sfc, "shengfucai"), "rj": tk.baseline(legs, opt.cap_rj, "renjiu")}
    mean, var = tk.expected_diff(chain["sfc"], base["sfc"], legs)
    return {"level": masked["level"], "chain": chain, "function": {"sfc": fn["sfc"], "rj": fn["rj"]}, "base": base,
            "stages": moves(masked, final, opt), "expected": {"mean": mean, "var": var},
            "fair": {n: leg["fair"] for n, leg in legs.items()}}


def collect(work: Path, issues: list[str], freeze: str) -> tuple[dict[str, dict], dict[str, str]]:
    """→ (成的终审, 不合格的期与原因)。还没跑、断在半路、或不是这版冻结跑的，一律拒绝。"""
    good, failed = {}, {}
    for issue in issues:
        base = Path(work) / "layer2" / issue
        states = sorted(base.glob("final-*/state.json"), key=lambda p: int(p.parent.name.rsplit("-", 1)[1]))
        state = json.loads(states[-1].read_text(encoding="utf-8")) if states else {}
        if state.get("state") not in ("成", "不合格", "作废") or state.get("freeze") != freeze:
            raise SystemExit(f"{issue} 还没在这版冻结下跑完，不出票面文件")
        if state["state"] == "成":
            good[issue] = json.loads((base / "final.json").read_text(encoding="utf-8"))
        else:
            failed[issue] = f"{state['state']}：{state.get('why')}"
    return good, failed


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args(argv)
    out = a.work / NAME
    if out.exists():
        raise SystemExit("票面文件已在，不重写")
    seen = json.loads((a.work / "layer2" / "memory.json").read_text(encoding="utf-8"))["issues"]
    good, failed = collect(a.work, [i for i, v in seen.items() if v["pass"]], load.sha256(l2.FREEZE))
    masked = load.read_masked(a.work)
    load.write_json(out, {"layer": 2, "left_out": {**failed, **{i: "记忆探针没过" for i, v in seen.items() if not v["pass"]}},
                          "issues": {i: row(masked[i], f) for i, f in good.items()}})
    print(f"{len(good)} 期，另有 {failed or '无'} 不进；票面指纹 {load.sha256(out)}")


if __name__ == "__main__":
    main()
