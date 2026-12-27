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


def test_f27_counted_neighbours_keep_their_slot_but_hide_the_result(tmp_path, monkeypatch):
    """2026-12-21 Jun「遮住」：F27 计数场（登记后开球、≥57% 热门、核心警示 ≥3）在最像的 k 场里
    仍占位、不换人；开出、决定成败标遮住，分布与市场合计只算其余场，免得从合计反推。"""
    from nutmeg.decision import final_review, packet_situ
    from nutmeg.decision.s1_hot import CORE

    real = sl.situations

    def fake(v):
        s = real(v)
        if v.research.get("_core3"):
            s.update({f: True for f in CORE[:3]})
        return s
    monkeypatch.setattr(sl, "situations", fake)
    c3 = {"_core3": True, "anchor_integrity": "fail"}
    lo = {"3": 0.52, "1": 0.26, "0": 0.22}                 # 不到 57%：不在 F27 计数范围
    rows = [_row("pre", "2026-12-21", fair=B, face="0", research=c3),    # 登记日当天：背景
            _row("in1", "2026-12-23", fair=B, face="1", research=c3),
            _row("in2", "2026-12-24", fair=B, face="0", research=c3),
            _row("cold", "2026-12-24", fair=lo, face="0", research=c3),
            _row("two", "2026-12-25", fair=B, face="3", research={"anchor_integrity": "fail"})]
    lib = sl.build(_write(tmp_path, rows))
    assert {c.key for c in lib if c.f27} == {"in1", "in2"}

    q = sl.Case(key="q", day="2026-12-30", name="", competition="Serie A", kind="league",
                band="B", fav="3", p_fav=0.70, fair_c=B, on=frozenset({"anchor_fail", "band_B"}))
    near = sl.nearest(q, lib, k=4)
    keys = [r["key"] for r in near["rows"]]
    assert set(keys) == {"pre", "in1", "in2", "two"}
    assert sum(near["outcomes"].values()) == 4                       # 留存的数不变

    shown = sl.blind(near)
    assert [r["key"] for r in shown["rows"]] == keys                 # 仍占位、不换人、顺序不变
    hidden = [r for r in shown["rows"] if r.get("blind")]
    assert {r["key"] for r in hidden} == {"in1", "in2"}
    assert all(r["face"] is None and r["outcome"] is None and r["tags"] == [] for r in hidden)
    assert shown["masked"] == 2 and shown["k_shown"] == 2
    assert shown["outcomes"] == {"fav": 1, "draw": 0, "dog": 1}   # 只算 pre（冷）与 two（热门胜）
    kept = [r for r in near["rows"] if not r["f27"]]
    assert shown["expected"]["fav"] == round(sum(r["p_fav"] for r in kept), 2)
    assert sum(shown["tags"].values()) == sum(len(r["tags"]) for r in shown["rows"])
    assert "2 场是 F27 计数场，开出遮住" in sl.describe(shown)
    plain = sl.nearest(q, [c for c in lib if not c.f27], k=4)
    assert sl.blind(plain) is plain                                  # 没有要遮的：原样

    html = packet_situ.render_item({"card": {"_source": "侧车", "situations": {}}, "near": near,
                                    "reads": {}})
    assert html.count(sl.BLIND) == 2
    assert "（2 场 F27 遮住）" in html
    combos = final_review.model_combos({"fav": "3", "fair_c": B, "predictions": {}}, near)
    assert combos is not None
    assert all(c["near"]["k"] == 2 for c in combos["combos"].values())


def test_two_spellings_of_one_match_count_once_from_the_start_day(tmp_path):
    rows = []
    for day in ("2026-12-01", "2026-12-28"):
        for key, home in (("a", "国安"), ("b", "北京国安")):
            rows.append(_row(f"{key}{day}", day, fair=B, face="3", home=home) | {"away": "叻武里"})
    assert [c.day for c in sl.build(_write(tmp_path, rows))] == ["2026-12-01"] * 2 + ["2026-12-28"]
