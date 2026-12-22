# ruff: noqa: E501
"""算票：注数、金额、全对概率（按 材料/价格.json 的 fair 连乘；任九选场多于 9 场时是「至少中 9 场」）。

    python3 算票.py '{"1":"3","2":"31", ...}'
"""
import json
import sys
from itertools import combinations
from math import prod
from pathlib import Path

KEY = {"3": "home", "1": "draw", "0": "away"}


def tally(faces, price):
    ps = [sum(price[str(int(n))]["fair"][KEY[c]] for c in f) for n, f in faces.items()]
    sizes = [len(f) for f in faces.values()]
    if len(faces) == 14 or len(faces) <= 9:
        notes, p = prod(sizes), prod(ps)
    else:
        notes = sum(prod(c) for c in combinations(sizes, 9))
        dist = [1.0]
        for q in ps:
            dist = [(dist[k] if k < len(dist) else 0) * (1 - q) + (dist[k - 1] * q if k else 0)
                    for k in range(len(dist) + 1)]
        p = sum(dist[9:])
    return {"场数": len(faces), "注数": notes, "金额": notes * 2, "p": round(p, 6)}


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    print(json.dumps(tally(json.loads(sys.argv[1]), json.loads((here / "材料/价格.json").read_text())), ensure_ascii=False))
