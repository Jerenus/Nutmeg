# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""第二层保真：26187、26188 重写的终审和当时真实的终审逐格比（面、排掉的面、收单顺序）。不接赛果。

    uv run python experiments/chain_replay_l2_compare.py --work <目录>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import chain_replay_l2_pack as pk
import chain_replay_load as load
import chain_replay_tickets as tk

FIDELITY = ("26187", "26188")


VERSIONS = {"v5": "", "v3": "v3"}          # v3 已被 v5 取代，不进读数，只留作并排


def run(work: Path) -> None:
    masked, report = load.read_masked(work), {}
    for issue in FIDELITY:
        b = masked[issue]
        real = tk.issue_tickets(b, tk.Options(cut="recorded"))
        lean = tk.issue_tickets(b, tk.Options(cut="recorded", off=frozenset({"delegated", "jun"})))
        for ver, sub in VERSIONS.items():
            path = Path(work) / "layer2" / sub / issue / "final.json"
            if not path.exists():
                continue
            new = json.loads(path.read_text(encoding="utf-8"))
            r = compare(pk.judged_and_ticket(b, new, 512, 512), real["judged"], lean["judged"], b["final"]["recorded"], new, b)
            report.setdefault(issue, {})[ver] = r
            print(f"\n== {issue} {ver}")
            for k, v in r.items():
                print(f"  {k}：", f"{v['同']}/{v['共']}　{v['差']}" if isinstance(v, dict) and "同" in v else v)
    load.write_json(Path(work) / "layer2" / "compare.json", report)


def dropped(faces: dict) -> dict:
    return {n: "".join(x for x in "310" if x not in f) or "无" for n, f in faces.items()}


def compare(mine: dict, judged: dict, lean: dict, rec: dict, new: dict, bundle: dict) -> dict:
    def cells(x, y):
        bad = tk.cells(x, y)
        n = len(y)
        return {"同": n - len([k for k in bad if k in y]), "共": n,
                "差": "；".join(f"场{k} 重写 {x.get(k, '不选')} 当时 {y.get(k, '不选')}" for k in bad) or "逐格相同"}

    own = {str(int(k)): v for k, v in new["sfc"]["faces"].items()}
    nine = {str(int(k)) for t in new["renjiu"]["tickets"] for k in t["faces"]}
    then = {str(int(k)) for t in rec["rj"] for k in t}
    old = {str(r["no"]): r.get("catch") for r in bundle["final"]["t1"]}
    now = {str(r["no"]): r.get("catch") for r in new["t1"]}
    order = [str(x) for x in (new.get("cut_order") or {}).get("sfc") or []]
    return {
        "判断面·对当时终审倾向": cells(mine["judged"], lean), "判断面·对裁决后": cells(mine["judged"], judged),
        "排掉的面·对当时终审倾向": cells(dropped(mine["judged"]), dropped(lean)),
        "胜负彩票面": cells(own, rec["sfc"]),
        "任九选场": {"同": len(nine & then), "共": len(nine), "差": f"重写 {sorted(nine, key=int)} 当时 {sorted(then, key=int)}"},
        "接回第一层的胜负彩与终审自己写的": cells(mine["sfc"], own),
        "收单": {"重写": [n for n, f in own.items() if len(f) == 1 and len(mine["judged"][n]) > 1],
               "当时": [n for n, f in rec["sfc"].items() if len(f) == 1 and len(judged[n]) > 1], "顺序": order},
        "能不能抓": cells(now, old),
        "金额": {"重写": tk.stake(own), "当时": tk.stake(rec["sfc"])},
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, required=True)
    run(ap.parse_args().work)
