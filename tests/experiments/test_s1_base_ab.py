"""底座对照：同一批场、同一套折上，两个底座的文字概率谁更有用。"""
import importlib.util
import random
from pathlib import Path

_PATH = Path(__file__).parents[2] / "experiments" / "s1_base_ab.py"
_SPEC = importlib.util.spec_from_file_location("s1_base_ab", _PATH)
assert _SPEC and _SPEC.loader
ab = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ab)


def _rows(n=300, seed=3):
    rnd = random.Random(seed)
    rows, base, sharp, blunt = [], {}, {}, {}
    for i in range(n):
        y = rnd.random() < 0.3
        rid = f"m{i}"
        rows.append({"id": rid, "day": f"2026-09-{1 + i % 25:02d}", "fold": i % 5,
                     "input": {"market": {"fair": {"3": 0.4, "1": 0.3, "0": 0.3}}},
                     "post": {"labels": {"rout": y}}})
        base[rid] = {"rout": 0.3}
        sharp[rid] = {"rout": min(max((0.75 if y else 0.15) + rnd.uniform(-0.1, 0.1), 0.01), 0.99)}
        blunt[rid] = {"rout": rnd.uniform(0.2, 0.4)}
    return rows, base, sharp, blunt


def test_text_only_beats_the_constant_only_when_the_text_carries_the_label():
    rows, _, sharp, blunt = _rows()
    good = ab.text_only(rows, sharp, "rout")
    poor = ab.text_only(rows, blunt, "rout")
    assert good["n"] == 300 and good["diff"][2] < 0 and good["text"] < good["const"]
    assert poor["diff"][1] < 0 < poor["diff"][2] or poor["diff"][1] > 0


def test_paired_comparison_reads_a_minus_b_on_the_matches_both_scored():
    rows, base, sharp, blunt = _rows()
    del blunt["m0"]
    out = ab.paired(rows, base, sharp, blunt, "rout")
    assert out["n"] == 299
    assert out["full"][2] < 0 and out["text"][2] < 0     # a（sharp）损失更低
    same = ab.paired(rows, base, sharp, sharp, "rout")
    assert same["full"] == (0.0, 0.0, 0.0)
