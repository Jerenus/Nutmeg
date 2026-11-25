"""系统一本地模型：训练与每日打分共用的文本构造、合成公式、清单与懒加载打分器。"""
from __future__ import annotations

import json
import math

import pytest

from nutmeg.decision import s1_model as s1m

RAW = {"name": "甲 vs 乙", "captured_at": "2026-11-24T09:00:00+08:00",
       "summary": "甲（主）更强；乙：缺人。", "stance": {"face": "3"},
       "schedule": {"home_context": "争冠", "away_context": "保级", "congestion": ""},
       "strength_balance": {"style_matchup": "甲控球，乙退守。",
                            "tactical_scenarios": ["甲先进球，2-0。", "乙反击，1-1。"],
                            "home_state": "齐整", "away_state": "缺中卫"}}


def test_text_block_takes_only_the_text_fields_of_a_research_file():
    block = s1m.text_block(RAW)
    assert block == {"summary": "甲（主）更强；乙：缺人。", "home_context": "争冠",
                     "away_context": "保级", "style_matchup": "甲控球，乙退守。",
                     "tactical_scenarios": ["甲先进球，2-0。", "乙反击，1-1。"],
                     "home_state": "齐整", "away_state": "缺中卫"}


def test_text_of_orders_fields_normalises_fullwidth_punctuation_and_caps_length():
    text = s1m.text_of(s1m.text_block(RAW))
    assert text.startswith("处境:争冠 保级")
    assert "，" not in text and "（" not in text and "；" not in text
    assert text.index("风格") < text.index("剧本") < text.index("主队") < text.index("摘要")
    assert len(s1m.text_of({"summary": "字" * 2000})) == s1m.TEXT_CAP
    assert s1m.text_of({}) == ""


def test_stack_combines_base_and_text_on_the_logit_scale():
    coef = {"a": 0.1, "b": 0.9, "c": 0.5}
    want = 1 / (1 + math.exp(-(0.1 + 0.9 * math.log(0.3 / 0.7) + 0.5 * math.log(0.6 / 0.4))))
    assert s1m.stack(0.3, 0.6, coef) == pytest.approx(want)
    assert s1m.stack(None, 0.6, coef) is None
    assert s1m.stack(0.3, None, coef) is None


def _manifest(tmp_path, **over):
    doc = {"version": "s1-t0-r3", "status": "shadow", "types_version": "t0",
           "base_model": "fastino/GLiNER2.5-multi-Decide", "revision": "abc",
           "text_cap": s1m.TEXT_CAP, "tasks": {"upset": "favourite_fails_to_win"},
           "stack": {"upset": {"a": 0.0, "b": 1.0, "c": 0.0}}}
    doc.update(over)
    (tmp_path / s1m.MANIFEST).write_text(json.dumps(doc), encoding="utf-8")
    return tmp_path


def test_load_reads_the_manifest_and_refuses_a_different_type_table(tmp_path):
    model = s1m.load(_manifest(tmp_path))
    assert model.version == "s1-t0-r3" and model.status == "shadow" and model.types == ["upset"]
    with pytest.raises(ValueError):
        s1m.load(_manifest(tmp_path, types_version="t9"))


def test_load_refuses_a_model_whose_stacking_was_never_fitted(tmp_path):
    with pytest.raises(ValueError, match="evaluate"):
        s1m.load(_manifest(tmp_path, stack=None))


def test_model_block_records_text_and_combined_probabilities_without_flagging(tmp_path):
    model = s1m.load(_manifest(tmp_path, stack={"upset": {"a": 0.0, "b": 1.0, "c": 1.0}}))
    seen = []

    def scorer(texts):
        seen.extend(texts)
        return [{"upset": 0.5}]

    block = s1m.model_block(model, RAW, {"upset": 0.4}, scorer=scorer)
    assert seen == [s1m.text_of(s1m.text_block(RAW))]
    assert block["version"] == "s1-t0-r3" and block["status"] == "shadow"
    assert block["text_probs"] == {"upset": 0.5}
    assert block["probs"]["upset"] == pytest.approx(0.4)
    assert "flagged" not in block


def test_a_research_without_text_gets_no_model_probability(tmp_path):
    model = s1m.load(_manifest(tmp_path))
    block = s1m.model_block(model, {"name": "x"}, {"upset": 0.4},
                            scorer=lambda texts: pytest.fail("没有文本不该打分"))
    assert block["probs"] == {"upset": None} and block["text_probs"] == {"upset": None}


def test_hot_only_types_get_no_model_probability_without_a_hot_favourite(tmp_path):
    """翻车只在有热门的场上定义、也只在这些场上训练；没有热门时不写一个 0% 充数。"""
    model = s1m.load(_manifest(tmp_path))
    block = s1m.model_block(model, RAW, {"upset": 0.0}, scorer=lambda texts: [{"upset": 0.5}])
    assert block["probs"] == {"upset": None} and block["text_probs"] == {"upset": None}


def test_model_line_shows_a_dash_when_there_is_nothing_to_show():
    names = {"upset": "翻车", "rout": "一边倒"}
    assert s1m.model_line({"upset": None, "rout": 0.204}, names) == "；模型 一边倒 20%"
    assert s1m.model_line({"upset": None, "rout": None}, names) == "；模型 —"


def test_missing_model_library_gives_the_command_to_run(monkeypatch, tmp_path):
    def boom(name, *a, **k):
        raise ImportError(name)
    monkeypatch.setattr(s1m, "_import", boom)
    with pytest.raises(s1m.S1ModelUnavailable) as err:
        s1m.load_scorer(_manifest(tmp_path))
    assert "uv run --with" in str(err.value)


def _issue_with_model(tmp_path, monkeypatch):
    zdir = tmp_path / "zucai"
    zdir.mkdir()
    snap = {"fair_home": 0.66, "fair_draw": 0.2, "fair_away": 0.14}
    (zdir / "26999-research-m1.json").write_text(
        json.dumps({**RAW, "market_snapshot": snap}, ensure_ascii=False), encoding="utf-8")
    model_dir = _manifest(tmp_path, tasks=dict(s1m.TASKS),
                          stack={t: {"a": 0.0, "b": 1.0, "c": 0.0} for t in s1m.TASKS})
    return zdir, model_dir


def test_cli_types_adds_a_shadow_model_column_and_leaves_the_flags_alone(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    zdir, model_dir = _issue_with_model(tmp_path, monkeypatch)
    args = ["research", "types", "--issue", "26999", "--data-dir", str(tmp_path)]
    assert CliRunner().invoke(app, args).exit_code == 0
    plain = json.loads((zdir / "26999-s1-m1.json").read_text(encoding="utf-8"))
    monkeypatch.setattr(s1m, "load_scorer",
                        lambda path: lambda texts: [{t: 0.9 for t in s1m.TASKS}] * len(texts))
    r = CliRunner().invoke(app, [*args, "--model", str(model_dir)])
    assert r.exit_code == 0, r.output
    card = json.loads((zdir / "26999-s1-m1.json").read_text(encoding="utf-8"))
    assert card["flagged"] == plain["flagged"] and card["probs"] == plain["probs"]
    assert card["model"]["version"] == "s1-t0-r3" and card["model"]["status"] == "shadow"
    assert card["model"]["text_probs"]["upset"] == 0.9
    assert card["model"]["probs"]["upset"] == pytest.approx(plain["probs"]["upset"], abs=1e-3)
    assert "模型" in r.output


def test_cli_types_with_a_model_but_no_library_stops_before_writing(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    zdir, model_dir = _issue_with_model(tmp_path, monkeypatch)

    def missing(path):
        raise s1m.S1ModelUnavailable("缺 gliner2：uv run --with …")

    monkeypatch.setattr(s1m, "load_scorer", missing)
    r = CliRunner().invoke(app, ["research", "types", "--issue", "26999", "--data-dir",
                                 str(tmp_path), "--model", str(model_dir)])
    assert r.exit_code == 2 and "uv run --with" in r.output
    assert not (zdir / "26999-s1-m1.json").exists()


def test_market_line_names_the_favourite_in_words_and_gives_the_prices():
    assert s1m.market_line({"3": 0.61, "1": 0.22, "0": 0.17}, 0.44) == (
        "Market: home strong favourite (home 61%, draw 22%, away 17%); over 2.5 goals 44%.")
    assert s1m.market_line({"3": 0.25, "1": 0.27, "0": 0.48}) == (
        "Market: away moderate favourite (home 25%, draw 27%, away 48%).")
    assert s1m.market_line({"3": 0.36, "1": 0.30, "0": 0.34}).startswith(
        "Market: no clear favourite (")


EN = {"style_matchup": "Home press high. Away sit deep.", "home_state": "Full squad.",
      "tactical_scenarios": ["Home score early.", "Away counter."],
      "summary": "Home are stronger but away defend well.", "anchor_side": "home"}
LINE = "Market: home strong favourite (home 61%, draw 22%, away 17%)."


def test_english_text_starts_with_the_market_line_and_labels_sections_in_english():
    (text,) = s1m.texts_en(LINE, EN, reading="head")
    assert text == (LINE + "\nStyle: Home press high. Away sit deep.\n"
                    "Scenarios: Home score early. Away counter.\nHome: Full squad.\n"
                    "Summary: Home are stronger but away defend well.")


def test_summary_first_moves_the_summary_ahead_and_the_cap_counts_words():
    (text,) = s1m.texts_en(LINE, EN, reading="summary_first", words=9)
    assert text == LINE + "\nSummary: Home are stronger but away defend well.\nStyle:"


def test_chunks_cover_the_whole_text_each_led_by_the_market_line():
    parts = s1m.texts_en(LINE, EN, reading="chunks", words=8, max_chunks=3)
    assert len(parts) == 3 and all(p.startswith(LINE + "\n") for p in parts)
    body = " ".join(p[len(LINE) + 1:] for p in parts).split()
    assert body[:3] == ["Style:", "Home", "press"] and len(body) == 24   # 24 个词，3 段各 8 个
    assert len(s1m.texts_en(LINE, EN, reading="chunks", words=8, max_chunks=2)) == 2


def test_no_research_or_chinese_research_leaves_only_the_market_line():
    assert s1m.texts_en(LINE, None, reading="head") == [LINE]
    assert s1m.texts_en(LINE, {"summary": "主队更强，客队防守好。"}, reading="chunks") == [LINE]
    with pytest.raises(ValueError):
        s1m.texts_en(LINE, EN, reading="nope")


def test_chunk_probabilities_are_combined_on_the_logit_scale():
    assert s1m.combine([0.2]) == pytest.approx(0.2)
    assert s1m.combine([0.2, 0.8]) == pytest.approx(0.5)
    assert 0.2 < s1m.combine([0.2, 0.2, 0.9]) < 0.9
    assert s1m.combine([]) is None


def _en_manifest(tmp_path, **over):
    base = {"lang": "en", "reading": "chunks", "words": s1m.EN_WORDS,
            "max_chunks": s1m.EN_MAX_CHUNKS, "base_model": "fastino/GLiNER2.5-Decide",
            "version": "s1-t0-r4-en", "tasks": {"rout": "won_by_three_or_more"},
            "stack": {"rout": {"a": 0.0, "b": 0.0, "c": 1.0}}}
    base.update(over)
    return _manifest(tmp_path, **base)


def test_an_english_model_loads_with_its_reading_and_refuses_a_different_word_budget(tmp_path):
    model = s1m.load(_en_manifest(tmp_path))
    assert model.lang == "en" and model.reading == "chunks" and model.version == "s1-t0-r4-en"
    with pytest.raises(ValueError, match="词"):
        s1m.load(_en_manifest(tmp_path, words=99))
    with pytest.raises(ValueError, match="读法"):
        s1m.load(_en_manifest(tmp_path, reading="nope"))
    assert s1m.load(_manifest(tmp_path)).lang == "zh"          # 老清单没有 lang 一栏


def test_an_english_model_reads_the_market_line_and_english_research(tmp_path):
    model = s1m.load(_en_manifest(tmp_path, reading="head"))
    research = {"summary": "Home are stronger but away defend well.",
                "strength_balance": {"style_matchup": "Home press high."}}
    seen = []

    def scorer(texts):
        seen.extend(texts)
        return [{"rout": 0.3} for _ in texts]

    fair = {"3": 0.61, "1": 0.22, "0": 0.17}
    block = s1m.model_block(model, research, {"rout": 0.2}, scorer=scorer, fair=fair)
    assert seen == [LINE + "\nStyle: Home press high.\n"
                    "Summary: Home are stronger but away defend well."]
    assert block["probs"] == {"rout": pytest.approx(0.3)} and block["lang"] == "en"
    assert block["text_probs"] == {"rout": 0.3}


def test_an_english_model_gives_nothing_for_research_still_written_in_chinese(tmp_path):
    model = s1m.load(_en_manifest(tmp_path))
    fair = {"3": 0.61, "1": 0.22, "0": 0.17}
    block = s1m.model_block(model, RAW, {"rout": 0.2}, fair=fair,
                            scorer=lambda texts: pytest.fail("中文研究不该送进英文模型"))
    assert block["probs"] == {"rout": None} and block["skipped"] == "research_not_english"


def test_the_full_schema_covers_all_28_types_with_three_axis_questions_and_seven_flags():
    schema = s1m.schema28()
    assert set(schema["type_of"]) == {t.id for t in s1m.mt.TYPES} and len(schema["type_of"]) == 28
    axes = [task for task, labels in schema["task_labels"].items() if len(labels) == 7]
    flags = [task for task, labels in schema["task_labels"].items() if labels == ["yes", "no"]]
    assert len(axes) == 3 and len(flags) == 7 and len(schema["task_labels"]) == 10
    assert schema["type_of"]["rout"] == ("score_shape", "rout")
    assert schema["type_of"]["hot_win"] == ("result", "fav_wins")
    assert schema["type_of"]["upset"] == ("upset", "yes")
    labels = [label for task in axes for label in schema["task_labels"][task]]
    assert len(set(labels)) == 21 and all(label.isascii() and " " not in label for label in labels)


def test_training_answers_come_from_the_post_match_labels_one_per_axis():
    schema = s1m.schema28()
    labels = {t.id: False for t in s1m.mt.TYPES}
    labels.update(hot_win=True, shutout_win=True, lead_hold=True, upset=False, cagey=True)
    answers = s1m.answers28(labels, hot=True, schema=schema)
    assert answers["result"] == "fav_wins" and answers["score_shape"] == "win_to_nil"
    assert answers["half_to_full"] == "lead_held"
    assert answers["upset"] == "no" and answers["one_goal_or_fewer"] == "yes"
    no_half = dict(labels, lead_hold=None, second_half_surge=None, fav_trailing_ht=None)
    for t in ("lead_extend", "deadlock_break", "level_break", "comeback", "pegged_back",
              "level_through"):
        no_half[t] = None
    got = s1m.answers28(no_half, hot=False, schema=schema)
    assert "half_to_full" not in got and "second_half_goals_3plus" not in got
    assert "upset" not in got and "favourite_behind_at_half" not in got   # 没有热门不问


def test_type_probabilities_are_read_back_from_the_ten_answers():
    schema = s1m.schema28()
    scored = {task: {label: 0.0 for label in labels}
              for task, labels in schema["task_labels"].items()}
    scored["score_shape"]["rout"] = 0.4
    scored["upset"]["yes"] = 0.3
    probs = s1m.type_probs(scored, schema)
    assert probs["rout"] == 0.4 and probs["upset"] == 0.3 and len(probs) == 28


def test_stack_falls_back_to_the_model_alone_when_the_market_has_no_implied_probability():
    coef = {"a": 0.0, "b": None, "c": 1.0}
    assert s1m.stack(None, 0.3, coef) == pytest.approx(0.3)
    assert s1m.stack(0.2, 0.3, {"a": 0.0, "b": 1.0, "c": 0.0}) == pytest.approx(0.2)
    assert s1m.stack(None, 0.3, {"a": 0.0, "b": 1.0, "c": 0.0}) is None


def test_a_model_trained_on_the_full_table_reports_all_28_types(tmp_path):
    schema = s1m.schema28()
    stack = {t: {"a": 0.0, "b": None, "c": 1.0} for t in schema["type_of"]}
    model = s1m.load(_en_manifest(tmp_path, schema="t0-28", tasks=None, stack=stack))
    assert len(model.types) == 28 and model.schema == schema
    research = {"summary": "Home are stronger but away defend well."}
    scored = {t: 0.1 for t in schema["type_of"]}
    block = s1m.model_block(model, research, {"rout": 0.2}, fair={"3": 0.61, "1": 0.22, "0": 0.17},
                            scorer=lambda texts: [dict(scored, rout=0.3) for _ in texts])
    assert block["probs"]["rout"] == pytest.approx(0.3) and len(block["probs"]) == 28
    assert block["probs"]["lead_hold"] == pytest.approx(0.1)        # 市场没有隐含概率的类也有数
    with pytest.raises(ValueError, match="题"):
        s1m.load(_en_manifest(tmp_path, schema="t9", tasks=None, stack=stack))


def test_web_addresses_are_dropped_from_the_english_model_text():
    block = {"summary": "Home lost 0-3 (https://example.com/a/b-c?x=1) and rotate. "
                        "Source: https://x.org/y ; coach confirmed."}
    (text,) = s1m.texts_en(LINE, block, reading="head")
    assert "http" not in text and "example.com" not in text
    assert text == LINE + "\nSummary: Home lost 0-3 and rotate. Source: ; coach confirmed."


def test_the_english_model_reads_the_same_market_line_as_training_including_total_goals(tmp_path):
    model = s1m.load(_en_manifest(tmp_path, reading="head"))
    seen = []
    s1m.model_block(model, {"summary": "Home are stronger."}, {"rout": 0.2},
                    fair={"3": 0.61, "1": 0.22, "0": 0.17}, over25=0.44,
                    scorer=lambda texts: seen.extend(texts) or [{"rout": 0.3} for _ in texts])
    assert seen[0].split("\n")[0] == (
        "Market: home strong favourite (home 61%, draw 22%, away 17%); over 2.5 goals 44%.")


def test_the_model_line_lists_only_the_five_flagged_types_when_the_model_knows_all_28():
    names = {t.id: t.name for t in s1m.mt.TYPES}
    probs = {t.id: 0.1 for t in s1m.mt.TYPES}
    probs.update(upset=None, rout=0.31)
    line = s1m.model_line(probs, names)
    assert line == "；模型 一边倒 31%、闷局平 10%、互相保守 10%、对攻 10%"


def test_hot_only_types_without_a_market_probability_also_wait_for_a_hot_favourite(tmp_path):
    """「热门半场落后」市场没有隐含概率，不能靠「隐含概率为 0」来判断有没有热门：按价判断。"""
    schema = s1m.schema28()
    stack = {t: {"a": 0.0, "b": None, "c": 1.0} for t in schema["type_of"]}
    model = s1m.load(_en_manifest(tmp_path, schema="t0-28", tasks=None, stack=stack))
    research = {"summary": "Two evenly matched sides."}
    scored = {t: 0.1 for t in schema["type_of"]}

    def block(fair):
        return s1m.model_block(model, research, {}, fair=fair,
                               scorer=lambda texts: [dict(scored) for _ in texts])

    even = block({"3": 0.36, "1": 0.30, "0": 0.34})
    assert even["probs"]["fav_trailing_ht"] is None and even["text_probs"]["upset"] is None
    assert even["probs"]["lead_hold"] == pytest.approx(0.1)
    hot = block({"3": 0.61, "1": 0.22, "0": 0.17})
    assert hot["probs"]["fav_trailing_ht"] == pytest.approx(0.1)
