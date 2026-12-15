"""Nutmeg 当日推荐票：骨架核对、不许可的单最多一条、预警 ≥2 的场不当单（2026-12-14）。"""
from nutmeg.decision.packet_pick import audit, skeleton


def _rows():
    rows = {str(n): {"no": str(n), "tier": "C", "k": 2, "n": 5,
                     "market": {"3": 50.0, "1": 30.0, "0": 20.0}} for n in range(1, 10)}
    rows["1"] |= {"tier": "B", "k": 4}                                  # 许可单
    rows["2"] |= {"tier": "b", "k": 2, "market": {"3": 20.0, "1": 22.0, "0": 58.0}}
    return rows


def _legs():
    fair = {"home": 0.5, "draw": 0.3, "away": 0.2}
    legs = {str(n): {"fair": fair, "license_questions": {"q3a_opponent_scores": True}}
            for n in range(1, 10)}
    legs["9"]["license_questions"]["q3a_opponent_scores"] = False      # 对手打不了
    return legs


def _pick(faces, deviations=()):
    return {"faces": faces, "price": 256, "p": 0.07, "summary": "一句话",
            "why": "难度偏难、洞都在弱方，这一套盖住最多的开法", "deviations": list(deviations)}


BASE = {"1": "3", "2": "10"} | {str(n): "31" for n in range(3, 10)}


def test_skeleton_keeps_the_top_face_for_singles_and_drops_the_smallest_for_doubles():
    assert skeleton([50, 30, 20], 1) == "3" and skeleton([50, 30, 20], 2) == "31"
    assert skeleton([20, 22, 58], 2) == "10" and skeleton([20, 22, 58], 3) == "310"
    assert skeleton(None, 2) is None


def test_a_pick_on_the_skeleton_passes_clean():
    got = audit(_pick(BASE), _rows(), _legs())
    assert got["errors"] == [] and not any(c["deviates"] for c in got["cells"])


def test_a_cell_off_the_skeleton_needs_a_reason_and_a_checkable_prediction():
    faces = BASE | {"3": "30"}
    got = audit(_pick(faces), _rows(), _legs())
    assert got["errors"] == ["场 3 30 偏离骨架 31，要在 deviations 写理由和可核预测"]
    half = audit(_pick(faces, [{"no": "3", "face": "30", "reason": "研究看客队"}]),
                 _rows(), _legs())
    assert half["errors"] == ["pick.deviations 第 1 项缺 prediction"]
    ok = audit(_pick(faces, [{"no": "3", "face": "30", "reason": "研究看客队",
                              "prediction": "客队至少进一球"}]), _rows(), _legs())
    assert ok["errors"] == []


def test_at_most_one_unlicensed_single_and_the_q3a_preference_is_a_note():
    one = audit(_pick(BASE | {"3": "3"}), _rows(), _legs())
    assert one["errors"] == []
    assert any("对手打不了的场 9" in n for n in one["notes"])
    two = audit(_pick(BASE | {"3": "3", "4": "3"}), _rows(), _legs())
    assert "不许可的单最多一条（现有 3、4）" in two["errors"]


def test_a_match_with_two_research_warnings_is_not_a_single():
    legs = _legs()
    legs["1"] |= {"anchor_integrity": "fail",
                  "rubric": {"items": {"S_crash_candidate": {"answer": "yes"}}}}
    got = audit(_pick(BASE), _rows(), legs)
    assert got["errors"] == ["场 1 研究预警 2 条（锚方 fail、崩塌候选），不当单"]


def test_broken_picks_are_named_not_raised():
    assert audit("x", _rows(), _legs())["errors"][0].startswith("pick 要写成对象")
    got = audit({"faces": {"1": "13", "12": "3"}}, _rows(), _legs())
    assert "pick.faces 要写任九 9 场或胜负彩 14 场" in got["errors"]
    assert "pick.price（票价）要写数（照抄 betslip preview）" in got["errors"]
    assert "pick.summary 要写一句总判断" in got["errors"]
    assert "pick 场 1 面 13 应写成 310 顺序的不重复组合" in got["errors"]
    assert "pick 场 12 不在决策表里" in got["errors"]


def test_a_pick_without_why_is_an_error_and_identical_mechanical_shapes_are_named():
    from nutmeg.decision.packet_pick import mechanical_twin

    bare = _pick(BASE)
    bare.pop("why")
    assert "pick.why 要写一句为什么选这一套（综合难度档、洞卡、研究判断后最有机会）" in \
        audit(bare, _rows(), _legs())["errors"]
    view = {"packet": {"main_shape": {"faces": dict(BASE)}},
            "draft": {"candidates": [{"label": "参考·白防线形", "faces": {"1": "31"}}]}}
    assert mechanical_twin(_pick(BASE), view) == "字典主形"
    assert mechanical_twin(_pick(BASE | {"3": "30"}), view) is None


def test_a_single_on_a_two_step_fatigue_match_gets_a_note_not_an_error():
    two = {"1": {"state": "yes", "exploit": {"level": "高"}}}
    got = audit(_pick(BASE), _rows(), _legs(), fatigue=two)
    assert got["errors"] == []
    assert any("场 1 当单，但翻车两步成立" in n for n in got["notes"])
