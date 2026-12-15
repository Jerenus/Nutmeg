"""决定成败的样本库：标签与实票致死格、最像的 k 场只在同档且更早的样本里找、规则确定。"""
import json

from nutmeg.decision import s1_library as sl


def _row(key, day, *, fair, face, research=None, zucai=None, code=None, home=None):
    return {"key": key, "match_id": key, "date": day, "kickoff": f"{day}T20:00:00+08:00",
            "home": home or f"H{key}", "away": f"A{key}", "competition": "Serie A",
            "jczq_code": code, "zucai": zucai,
            "price_read_time": {"fair": fair},
            "research": {"prospective": True, **(research or {})},
            "result": {"face": face} if face else {}}


B = {"3": 0.70, "1": 0.18, "0": 0.12}        # B 档主队热门
D = {"3": 0.38, "1": 0.30, "0": 0.32}


def _write(tmp_path, rows, slips=()):
    p = tmp_path / "s.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    (tmp_path / "betslips.jsonl").write_text(
        "\n".join(json.dumps(s) for s in slips), encoding="utf-8")
    return p


def test_tags_signal_slip_and_research_death(tmp_path):
    rows = [
        _row("a", "2026-11-01", fair=B, face="1", research={"anchor_integrity": "fail",
             "stance_face": "3", "stance_structure": "single"}, zucai={"issue": "26160", "no": 3}),
        _row("b", "2026-11-02", fair=B, face="3", research={"anchor_integrity": "fail"},
             code="周一001"),
        _row("c", "2026-11-03", fair=B, face="3"),
    ]
    slips = [{"slip_id": "26160-T1", "channel": "renjiu", "issue": "26160", "purchased": True,
              "legs": [{"key": "3", "market": "had", "selections": ["home"]}]},
             {"slip_id": "26160-X", "channel": "renjiu", "issue": "26160", "purchased": False,
              "legs": [{"key": "3", "market": "had", "selections": ["away"]}]},
             {"slip_id": "J1", "channel": "jczq", "placed_at": "2026-11-02", "purchased": True,
              "legs": [{"key": "周一001", "market": "had", "selections": ["draw"]},
                       {"key": "周一001", "market": "hhad", "selections": ["away"]}]}]
    lib = sl.build(_write(tmp_path, rows, slips), data_dir=tmp_path)
    by = {c.key: c for c in lib}
    assert by["a"].tags == ["signal_upset", "slip_death", "research_death"]
    assert by["a"].slips == ["26160-T1"]                 # 没付款的单不算
    assert by["b"].tags == ["signal_held", "slip_death"]  # 让球腿不认，胜平负腿选平没盖住
    assert by["c"].tags == []
    assert sl.summary(lib)["tags"]["slip_death"] == 2


def test_nearest_same_band_earlier_only_and_deterministic(tmp_path):
    fail = {"anchor_integrity": "fail"}
    rows = [_row(f"b{i}", f"2026-11-0{i + 1}", fair=B, face="310"[i % 3], research=fail)
            for i in range(5)]
    rows += [_row("d1", "2026-11-02", fair=D, face="3", research=fail),
             _row("late", "2026-11-20", fair=B, face="0", research=fail),
             _row("plain", "2026-11-03", fair=B, face="3")]
    lib = sl.build(_write(tmp_path, rows))
    q = sl.Case(key="q", day="2026-11-10", name="", competition="Serie A", kind="league",
                band="B", fav="3", p_fav=0.70, fair_c=B, on=frozenset({"anchor_fail", "band_B"}))
    near = sl.nearest(q, lib, k=3)
    keys = [r["key"] for r in near["rows"]]
    assert "d1" not in keys and "late" not in keys       # 别的档、更晚的场不进
    assert near["pool"] == 6 and near["k"] == 3
    assert "plain" not in keys                            # 重合度低的排后
    assert keys == ["b4", "b3", "b2"]                     # 同分按日期近排
    assert near == sl.nearest(q, lib, k=3)
    assert sum(near["outcomes"].values()) == 3
    assert "同档 B 候选 6 场" in sl.describe(near)


def test_similarity_is_jaccard_plus_kind():
    a = sl.Case(key="a", day="d", name="", competition="x", kind="league", band="B", fav="3",
                p_fav=0.7, fair_c=B, on=frozenset({"anchor_fail", "hole_fav", "band_B"}))
    b = sl.Case(key="b", day="d", name="", competition="y", kind="league", band="B", fav="3",
                p_fav=0.7, fair_c=B, on=frozenset({"anchor_fail", "band_B", "cup"}))
    assert sl.similarity(a, b) == round(1 / 2 + sl.KIND_WEIGHT, 4)
