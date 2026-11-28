"""深研第二段「补充考虑」：系统一过门槛的类 → 封闭追问 → 侧车，研究原件只读。"""
from __future__ import annotations

import json

import pytest

from nutmeg.decision import match_types as mt
from nutmeg.decision import research_supplement as rs

Q1 = mt.Followup(id="spine", text="锚方中轴是否有人缺阵或带伤", options=("yes", "no", "unknown"))
Q2 = mt.Followup(id="sit_back", text="哪一方只求不败", options=("home", "away", "none", "unknown"))
TYPES = (
    mt.MatchType(id="upset", name="翻车", definition="热门没赢", rule=lambda o: not o.fav_won,
                 flag_at=0.3, followups=(Q1,)),
    mt.MatchType(id="dull", name="闷平", definition="低比分平局", rule=lambda o: o.margin == 0,
                 flag_at=0.3, followups=(Q2,)),
)
RESEARCH = {"name": "甲 vs 乙", "captured_at": "2026-11-24T09:00:00+08:00", "summary": "甲更强。",
            "stance": {"face": "3", "structure": "single"},
            "strength_balance": {"verdict": "home_edge", "style_matchup": "甲控球，乙退守。"}}
HOT = {"fair_home": 0.66, "fair_draw": 0.2, "fair_away": 0.14}
CARD = {"version": "t0", "source": "market_implied", "probs": {"upset": 0.41, "dull": 0.22},
        "flagged": ["upset"], "captured_at": "2026-11-24T08:00:00+08:00"}


def _answer(**over):
    doc = {"answers": [{"id": "spine", "answer": "yes", "note": "主力中卫停赛"}],
           "stance_changed": False, "changed_to": None, "reason": ""}
    doc.update(over)
    return json.dumps(doc, ensure_ascii=False)


def _claude(text, seen=None):
    def call(prompt, stdin):
        if seen is not None:
            seen.append((prompt, stdin))
        return 0, text
    return call


def test_sidecar_sits_next_to_the_research_file(tmp_path):
    assert rs.sidecar_path(tmp_path / "research-周一001.json").name == "supplement-周一001.json"
    assert rs.sidecar_path(tmp_path / "26169-research-m3.json").name == "26169-supplement-m3.json"
    assert rs.card_path(tmp_path / "research-周一001.json").name == "s1-周一001.json"
    assert rs.card_path(tmp_path / "26169-research-m3.json").name == "26169-s1-m3.json"


def test_nothing_flagged_means_no_model_call():
    calls = []
    card = {**CARD, "flagged": []}
    assert rs.supplement(RESEARCH, card, claude=_claude(_answer(), calls), types=TYPES) is None
    assert calls == []


def test_only_the_flagged_types_questions_are_asked():
    calls = []
    rs.supplement(RESEARCH, CARD, claude=_claude(_answer(), calls), types=TYPES)
    stdin = json.loads(calls[0][1])
    assert [q["id"] for q in stdin["questions"]] == ["spine"]
    assert stdin["system_one"] == [{"type": "翻车", "p": 0.41}]
    assert stdin["stance"] == {"face": "3", "structure": "single"}


def test_answers_are_recorded_with_the_types_that_raised_them():
    doc = rs.supplement(RESEARCH, CARD, claude=_claude(_answer()), types=TYPES)
    assert doc["flagged"] == ["upset"] and doc["types_version"] == "t0"
    assert doc["answers"] == [{"id": "spine", "answer": "yes", "note": "主力中卫停赛"}]
    assert doc["stance_changed"] is False and doc["changed_to"] is None


def test_an_answer_outside_the_options_becomes_unknown_and_is_marked():
    text = _answer(answers=[{"id": "spine", "answer": "maybe", "note": ""}])
    doc = rs.supplement(RESEARCH, CARD, claude=_claude(text), types=TYPES)
    assert doc["answers"] == [{"id": "spine", "answer": "unknown", "note": "", "coerced": True}]


def test_a_missing_answer_is_unknown_not_a_failure():
    doc = rs.supplement(RESEARCH, CARD, claude=_claude(_answer(answers=[])), types=TYPES)
    assert doc["answers"] == [{"id": "spine", "answer": "unknown", "note": "", "coerced": True}]


def test_a_stance_change_needs_a_legal_face_and_a_reason():
    text = _answer(stance_changed=True, changed_to="1", reason="中轴缺人")
    ok = rs.supplement(RESEARCH, CARD, types=TYPES, claude=_claude(text))
    assert ok["stance_changed"] is True and ok["changed_to"] == "1" and ok["reason"] == "中轴缺人"
    bad = rs.supplement(RESEARCH, CARD, types=TYPES,
                        claude=_claude(_answer(stance_changed=True, changed_to="9", reason="")))
    assert bad["stance_changed"] is False and bad["changed_to"] is None
    assert bad["notes"] == ["stance_change_dropped"]


def test_model_failure_raises_and_writes_nothing(tmp_path):
    path = tmp_path / "research-周一001.json"
    path.write_text(json.dumps(RESEARCH, ensure_ascii=False), encoding="utf-8")
    rs.card_path(path).write_text(json.dumps(CARD), encoding="utf-8")
    with pytest.raises(ValueError):
        rs.run_file(path, claude=lambda p, s: (1, "boom"), types=TYPES, now="x")
    assert not rs.sidecar_path(path).exists()


def test_run_file_writes_the_sidecar_and_leaves_the_research_untouched(tmp_path):
    path = tmp_path / "research-周一001.json"
    path.write_text(json.dumps(RESEARCH, ensure_ascii=False), encoding="utf-8")
    rs.card_path(path).write_text(json.dumps(CARD), encoding="utf-8")
    before = path.read_bytes()
    doc = rs.run_file(path, claude=_claude(_answer()), types=TYPES, now="2026-11-24T10:00:00+08:00")
    assert path.read_bytes() == before
    saved = json.loads(rs.sidecar_path(path).read_text(encoding="utf-8"))
    assert saved == doc and saved["answered_at"] == "2026-11-24T10:00:00+08:00"
    assert saved["research_captured_at"] == RESEARCH["captured_at"]


def test_run_file_without_a_card_does_nothing(tmp_path):
    path = tmp_path / "research-周一001.json"
    path.write_text(json.dumps(RESEARCH, ensure_ascii=False), encoding="utf-8")
    assert rs.run_file(path, claude=_claude(_answer()), types=TYPES, now="x") is None


def test_same_research_is_not_asked_twice(tmp_path):
    path = tmp_path / "research-周一001.json"
    path.write_text(json.dumps(RESEARCH, ensure_ascii=False), encoding="utf-8")
    rs.card_path(path).write_text(json.dumps(CARD), encoding="utf-8")
    assert rs.needs_supplement(path) is True
    rs.run_file(path, claude=_claude(_answer()), types=TYPES, now="x")
    assert rs.needs_supplement(path) is False
    path.write_text(json.dumps({**RESEARCH, "captured_at": "2026-11-24T15:00:00+08:00"},
                               ensure_ascii=False), encoding="utf-8")
    assert rs.needs_supplement(path) is True


def test_the_card_uses_the_price_the_research_saw():
    research = {**RESEARCH, "market_snapshot": HOT}
    assert rs.fair_of(research) == {"3": 0.66, "1": 0.2, "0": 0.14}
    assert rs.fair_of(RESEARCH) is None
    assert rs.fair_of({"market_snapshot": {**HOT, "fair_draw": None}}) is None


def test_write_card_puts_the_system_one_card_next_to_the_research(tmp_path):
    path = tmp_path / "research-周一001.json"
    research = {**RESEARCH, "market_snapshot": HOT}
    path.write_text(json.dumps(research, ensure_ascii=False), encoding="utf-8")
    card = rs.write_card(path, now="2026-11-24T10:00:00+08:00", types=TYPES)
    assert json.loads(rs.card_path(path).read_text(encoding="utf-8")) == card
    assert card["flagged"] == ["upset"] and card["research_captured_at"] == RESEARCH["captured_at"]
    assert card["captured_at"] == "2026-11-24T10:00:00+08:00"


def test_write_card_without_a_price_still_writes_an_empty_card(tmp_path):
    path = tmp_path / "26169-research-m3.json"
    path.write_text(json.dumps(RESEARCH, ensure_ascii=False), encoding="utf-8")
    card = rs.write_card(path, now="x", types=TYPES)
    assert card["flagged"] == [] and card["probs"] == {"upset": None, "dull": None}
    assert card["fair_src"] is None


def _zucai_with_read(tmp_path, snapshot):
    """足彩独有场：研究没按约定回抄价格（或回抄了），系统给这一场的 Read 里有赛前价。"""
    zdir = tmp_path / "zucai"
    zdir.mkdir()
    path = zdir / "26171-research-m5.json"
    path.write_text(json.dumps({**RESEARCH, "market_snapshot": snapshot}, ensure_ascii=False),
                    encoding="utf-8")
    (zdir / "26171-issue.json").write_text(json.dumps({"matches": [
        {"match_no": 5, "kickoff_bj": "2026-11-27 01:45"}]}), encoding="utf-8")
    (zdir / "26171-reads.json").write_text(json.dumps([
        {"code": "5", "made_at": "2026-11-26T18:45:06+08:00",
         "prior": {"home": 0.66, "draw": 0.2, "away": 0.14}}]), encoding="utf-8")
    return path


def test_a_research_that_echoed_the_price_in_its_own_words_still_gets_a_card(tmp_path):
    # 26171 场 5 的原样：分析员把简报的价写成 brief_fair，卡曾经因此是空的
    path = _zucai_with_read(tmp_path, {"brief_fair": {"3": 0.701, "1": 0.175, "0": 0.124},
                                       "movement": "未查到"})
    card = rs.write_card(path, now="2026-11-26T21:21:21+08:00", types=TYPES)
    assert card["fair_src"] == "read_prior"
    assert card["probs"]["upset"] is not None and card["flagged"] == ["upset"]


def test_the_price_the_research_wrote_down_still_comes_first(tmp_path):
    path = _zucai_with_read(tmp_path, {"fair_home": 0.80, "fair_draw": 0.13, "fair_away": 0.07})
    card = rs.write_card(path, now="x", types=TYPES)
    assert card["fair_src"] == "research" and card["flagged"] == []
    assert rs.card_fair(json.loads(path.read_text(encoding="utf-8")), path) == (
        {"3": 0.80, "1": 0.13, "0": 0.07}, "research")


def test_the_price_the_system_stamped_on_the_research_comes_before_everything(tmp_path):
    # 落盘时系统盖的 price_given 是它交给分析员的那份价：不靠分析员回抄，也不用再去翻 Read
    path = _zucai_with_read(tmp_path, {"fair_home": 0.80, "fair_draw": 0.13, "fair_away": 0.07})
    research = {**json.loads(path.read_text(encoding="utf-8")),
                "price_given": {"home": 0.5, "draw": 0.3, "away": 0.2}}
    path.write_text(json.dumps(research, ensure_ascii=False), encoding="utf-8")
    assert rs.card_fair(research, path) == ({"3": 0.5, "1": 0.3, "0": 0.2}, "given")
    assert rs.write_card(path, now="x", types=TYPES)["fair_src"] == "given"


def test_an_incomplete_stamp_is_ignored(tmp_path):
    path = _zucai_with_read(tmp_path, {"fair_home": 0.80, "fair_draw": 0.13, "fair_away": 0.07})
    for bad in ({"home": 0.5, "draw": 0.3}, {"home": 0.5, "draw": 0, "away": 0.5}, "0.5/0.3/0.2"):
        research = {**json.loads(path.read_text(encoding="utf-8")), "price_given": bad}
        assert rs.card_fair(research, path)[1] == "research"


def _issue(tmp_path, monkeypatch):
    zdir = tmp_path / "zucai"
    zdir.mkdir()
    hot = {"fair_home": 0.66, "fair_draw": 0.2, "fair_away": 0.14}      # 翻车隐含 34% → 过门槛
    lock = {"fair_home": 0.80, "fair_draw": 0.13, "fair_away": 0.07}    # 都不过门槛
    for n, snap in ((1, hot), (2, lock)):
        (zdir / f"26999-research-m{n}.json").write_text(
            json.dumps({**RESEARCH, "market_snapshot": snap}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(mt, "TYPES", TYPES)
    return zdir


def test_cli_types_writes_cards_without_calling_a_model(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    zdir = _issue(tmp_path, monkeypatch)
    monkeypatch.setattr(rs, "_claude_cli", lambda p, s: pytest.fail("不该调模型"))
    r = CliRunner().invoke(app, ["research", "types", "--issue", "26999",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert "26999-research-m1.json 翻车" in r.output and "系统一 2 份，点到 1 份" in r.output
    assert json.loads((zdir / "26999-s1-m2.json").read_text(encoding="utf-8"))["flagged"] == []


def test_cli_supplement_is_off_by_default(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    _issue(tmp_path, monkeypatch)
    monkeypatch.delenv("NUTMEG_RESEARCH_SUPPLEMENT", raising=False)
    monkeypatch.setattr(rs, "_claude_cli", lambda p, s: pytest.fail("开关关着不该调模型"))
    args = ["research", "supplement", "--issue", "26999", "--data-dir", str(tmp_path)]
    r = CliRunner().invoke(app, args)
    assert r.exit_code == 2 and "开关" in r.output, r.output
    r = CliRunner().invoke(app, [*args, "--dry-run"])
    assert r.exit_code == 0 and "要补问 1 份" in r.output, r.output


def test_cli_supplement_asks_only_the_flagged_matches_once(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    zdir = _issue(tmp_path, monkeypatch)
    monkeypatch.setenv("NUTMEG_RESEARCH_SUPPLEMENT", "1")
    calls = []
    monkeypatch.setattr(rs, "_claude_cli", lambda p, s: calls.append(s) or (0, _answer()))
    args = ["research", "supplement", "--issue", "26999", "--data-dir", str(tmp_path)]
    r = CliRunner().invoke(app, args)
    assert r.exit_code == 0 and len(calls) == 1, r.output
    assert "补充考虑 1 份" in r.output and "改表态 0 份" in r.output
    assert (zdir / "26999-supplement-m1.json").exists()
    assert not (zdir / "26999-supplement-m2.json").exists()
    CliRunner().invoke(app, args)
    assert len(calls) == 1                                              # 同一份研究不问第二次
