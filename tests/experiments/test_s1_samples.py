"""系统一训练样本：一套格式，赛前进输入、赛后只当标签，外部场的深研块留空。"""
import importlib.util
import json
from pathlib import Path

import pytest

_PATH = Path(__file__).parents[2] / "experiments" / "s1_samples.py"
_SPEC = importlib.util.spec_from_file_location("s1_samples", _PATH)
assert _SPEC and _SPEC.loader
s1 = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(s1)

FD_HEAD = ("Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HTHG,HTAG,HS,AS,HR,AR,"
           "AvgH,AvgD,AvgA,Avg>2.5,Avg<2.5,AvgCH,AvgCD,AvgCA\n")


ARSENAL = ("E0,03/10/2026,Arsenal,Fulham,2,0,H,1,0,15,4,0,1,"
           "1.50,4.20,6.50,1.80,2.00,1.40,4.60,8.00")


def _fd(tmp_path, *lines):
    path = tmp_path / "fd" / "2627" / "E0.csv"
    path.parent.mkdir(parents=True)
    path.write_text(FD_HEAD + "\n".join(lines) + "\n", encoding="utf-8")
    return tmp_path / "fd"


def test_everything_before_the_test_month_is_training():
    assert s1.split_of("2026-11-01") == "test" and s1.split_of("2026-11-30") == "test"
    assert s1.split_of("2026-10-31") == "train" and s1.split_of("2019-08-10") == "train"
    assert s1.split_of("2026-12-01") == "later"
    assert s1.split_of("2026-10-31", test_month="2026-10") == "test"


def test_validation_is_by_rotation_and_a_match_day_never_straddles_folds():
    days = [f"2026-10-{d:02d}" for d in range(1, 31)]
    folds = [s1.fold_of(d) for d in days]
    assert set(folds) == set(range(s1.FOLDS))
    assert s1.fold_of("2026-10-03") == s1.fold_of("2026-10-03")
    assert max(folds.count(k) for k in range(s1.FOLDS)) - min(
        folds.count(k) for k in range(s1.FOLDS)) <= 1


def test_only_recent_external_seasons_are_used(tmp_path):
    for season in ("2223", "2526"):
        path = tmp_path / "fd" / season / "E0.csv"
        path.parent.mkdir(parents=True)
        path.write_text(FD_HEAD + ARSENAL.replace("2026", "2025") + "\n", encoding="utf-8")
    assert [r["id"] for r in s1.fd_samples(tmp_path / "fd")] == ["fd|2526|E0|0"]
    assert len(s1.fd_samples(tmp_path / "fd", from_season="2223")) == 2


def test_weights_make_researched_training_matches_count_as_much_as_external_ones():
    def row(source, split):
        return {"source": source, "split": split}
    rows = [row("fd", "train") for _ in range(8)] + [
        row("own", "train"), row("own", "train"), row("own", "test"), row("fd", "test")]
    s1.add_weights(rows)
    own = [r["weight"] for r in rows if r["source"] == "own" and r["split"] == "train"]
    fd = [r["weight"] for r in rows if r["source"] == "fd" and r["split"] == "train"]
    assert own == [4.0, 4.0] and fd == [1.0] * 8 and sum(own) == sum(fd)
    assert all(r["weight"] == 1.0 for r in rows if r["split"] == "test")


def test_the_test_month_compares_the_same_matches_with_and_without_research(tmp_path):
    table, data = _own(tmp_path)
    rows = s1.own_samples(table, data, test_month="2026-10")
    (pair,) = s1.test_pairs(rows)
    full, blank = pair
    assert full["id"] == blank["id"] and full["post"] == blank["post"]
    assert full["input"]["has_research"] is True and blank["input"]["has_research"] is False
    assert full["input"]["market"] == blank["input"]["market"]
    assert s1.test_pairs(s1.own_samples(table, data)) == []          # 不在测试月的不成对


def test_external_match_uses_pre_match_prices_and_leaves_research_empty(tmp_path):
    root = _fd(tmp_path, ARSENAL)
    (row,) = s1.fd_samples(root)
    assert row["source"] == "fd" and row["day"] == "2026-10-03" and row["split"] == "train"
    assert row["input"]["has_research"] is False and row["input"]["research"] is None
    fair = row["input"]["market"]["fair"]
    assert sum(fair.values()) == pytest.approx(1.0)
    assert row["input"]["market"]["kind"] == "pre_match_avg"
    assert fair["3"] == pytest.approx((1 / 1.5) / (1 / 1.5 + 1 / 4.2 + 1 / 6.5))   # 不是收盘价
    assert row["input"]["market"]["over25"] == pytest.approx((1 / 1.8) / (1 / 1.8 + 1 / 2.0))
    assert row["input"]["market"]["over25_src"] == "ou_avg"
    assert row["input"]["market"]["ttg"] is None
    assert row["post"]["ft"] == [2, 0] and row["post"]["ht"] == [1, 0]
    assert row["post"]["labels"]["shutout_win"] is True and row["post"]["labels"]["hot_win"] is True


def test_external_rows_without_price_or_score_are_skipped(tmp_path):
    root = _fd(tmp_path,
               "E0,03/10/2026,A,B,,,,,,,,,,1.5,4.2,6.5,1.8,2.0,1.4,4.6,8.0",
               "E0,04/10/2026,C,D,1,1,D,0,0,9,9,0,0,,,,,,1.4,4.6,8.0")
    assert s1.fd_samples(root) == []


def test_post_match_fields_never_reach_the_input(tmp_path):
    root = _fd(tmp_path, ARSENAL)
    (row,) = s1.fd_samples(root)
    s1.assert_isolated(row)
    leaked = json.loads(json.dumps(row))
    leaked["input"]["market"]["ft"] = [2, 0]
    with pytest.raises(AssertionError):
        s1.assert_isolated(leaked)
    leaked = json.loads(json.dumps(row))
    leaked["input"]["labels"] = {}
    with pytest.raises(AssertionError):
        s1.assert_isolated(leaked)


def _own(tmp_path, *, captured="2026-10-02T09:00:00+08:00", prospective=True, research_extra=None):
    data = tmp_path / "data"
    rdir = data / "jczq" / "daily" / "2026-10-03"
    rdir.mkdir(parents=True)
    research = {"name": "甲 vs 乙", "captured_at": captured, "summary": "甲更强。",
                "stance": {"face": "3"}, "confidence": 3,
                "rubric": {"F_rotation": {"answer": "none"}},
                "anchor_side": "home", "anchor_integrity": "pass",
                "schedule": {"home_context": "争冠", "away_context": "保级"},
                "strength_balance": {"verdict": "home_edge", "style_matchup": "甲控球，乙退守。",
                                     "tactical_scenarios": ["甲早进球后控场，2-0。"],
                                     "underdog_path": {"strength": "weak"}}}
    research.update(research_extra or {})
    (rdir / "research-周六001.json").write_text(json.dumps(research, ensure_ascii=False),
                                               encoding="utf-8")
    row = {"key": "k1", "match_id": "m1", "date": "2026-10-03", "jczq_code": "周六001",
           "kickoff": "2026-10-03T22:00:00+08:00",
           "home": "甲", "away": "乙", "competition": "测试联赛",
           "result": {"ft": [1, 1], "ht": [0, 1], "face": "1"},
           "price_read_time": {"fair": {"3": 0.62, "1": 0.22, "0": 0.16}},
           "price_closing": {"fair": {"3": 0.70, "1": 0.18, "0": 0.12}},
           "research": {"src": "jczq/daily/2026-10-03/research-周六001.json",
                        "prospective": prospective, "captured_at": captured}}
    table = tmp_path / "samples.jsonl"
    table.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    return table, data


def test_researched_match_carries_the_research_block_and_the_price_seen_then(tmp_path):
    table, data = _own(tmp_path)
    (row,) = s1.own_samples(table, data)
    assert row["source"] == "own" and row["split"] == "train"
    assert row["input"]["has_research"] is True
    assert row["input"]["market"] == {"fair": {"3": 0.62, "1": 0.22, "0": 0.16},
                                      "kind": "read_time", "over25": None, "over25_src": None,
                                      "ttg": None}
    block = row["input"]["research"]
    assert block["anchor_side"] == "home" and block["style_matchup"] == "甲控球，乙退守。"
    assert block["tactical_scenarios"] == ["甲早进球后控场，2-0。"]
    assert block["home_context"] == "争冠" and block["answers"] == {"F_rotation": "none"}
    assert row["post"]["labels"]["hot_held"] is True and row["post"]["labels"]["comeback"] is False
    s1.assert_isolated(row)


def test_the_research_block_leaves_out_the_analysts_conclusions(tmp_path):
    table, data = _own(tmp_path)
    (row,) = s1.own_samples(table, data)
    text = json.dumps(row["input"], ensure_ascii=False)
    for word in ("stance", "confidence", "rubric", "belief"):
        assert word not in text


def test_research_written_after_kickoff_or_not_provably_before_is_left_out(tmp_path):
    table, data = _own(tmp_path, captured="2026-10-03T23:30:00+08:00")
    assert s1.own_samples(table, data) == []


def test_unproven_research_is_left_out(tmp_path):
    table, data = _own(tmp_path, prospective=None)
    assert s1.own_samples(table, data) == []


def test_masking_blanks_the_research_block_but_keeps_everything_else(tmp_path):
    table, data = _own(tmp_path)
    (row,) = s1.own_samples(table, data)
    blank = s1.mask_research(row)
    assert blank["input"]["research"] is None and blank["input"]["has_research"] is False
    assert blank["input"]["market"] == row["input"]["market"] and blank["post"] == row["post"]
    assert row["input"]["research"] is not None                      # 原样本不动


def test_summary_counts_by_source_and_split_without_showing_test_labels(tmp_path):
    table, data = _own(tmp_path)
    rows = s1.own_samples(table, data)
    out = s1.summary(rows)
    assert out == {"own": {"train": 1}}


def test_timestamps_without_a_zone_are_read_as_beijing_time(tmp_path):
    table, data = _own(tmp_path, captured="2026-10-02T09:00:00")
    assert len(s1.own_samples(table, data)) == 1
    assert s1._before("2026-10-03 23:00:00", "2026-10-03T22:00:00+08:00") is False
    assert s1._before(None, "2026-10-03T22:00:00+08:00") is False


TTG = {f"s{i}": odds for i, odds in enumerate(
    ("16.00", "6.20", "3.75", "3.30", "4.45", "8.20", "15.00", "21.00"))}


def _board(data, *, update_time="15:48:16", ttg=None, code="周六001"):
    doc = {"matchInfoList": [{"subMatchList": [{
        "matchNumStr": code,
        "ttg": {**(TTG if ttg is None else ttg), "updateDate": "2026-10-03",
                "updateTime": update_time}}]}]}
    path = data / "jczq" / "daily" / "2026-10-03" / "sporttery_markets.json"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def test_researched_match_gets_the_lottery_total_goals_price_of_that_day(tmp_path):
    table, data = _own(tmp_path)
    _board(data)
    (row,) = s1.own_samples(table, data)
    market = row["input"]["market"]
    inv = [1 / float(TTG[f"s{i}"]) for i in range(8)]
    assert sum(market["ttg"].values()) == pytest.approx(1.0)
    assert market["ttg"]["total_2"] == pytest.approx(inv[2] / sum(inv))
    assert market["over25"] == pytest.approx(sum(inv[3:]) / sum(inv))
    assert market["over25_src"] == "sporttery_ttg"
    s1.assert_isolated(row)


def test_total_goals_price_is_dropped_when_incomplete_late_or_for_another_match(tmp_path):
    table, data = _own(tmp_path)
    for kwargs in ({"update_time": "22:30:00"}, {"ttg": {"s0": "16.00"}}, {"code": "周六009"}):
        _board(data, **kwargs)
        (row,) = s1.own_samples(table, data)
        assert row["input"]["market"]["ttg"] is None and row["input"]["market"]["over25"] is None


def _sidecar(data, items):
    path = data / "jczq" / "daily" / "2026-10-03" / "rubric-周六001.json"
    path.write_text(json.dumps({"a": None, "b": {"version": "r1", "items": items}},
                               ensure_ascii=False), encoding="utf-8")


def test_early_research_without_answers_takes_them_from_the_readers_sidecar(tmp_path):
    table, data = _own(tmp_path, research_extra={"rubric": None})
    _sidecar(data, {"F_rotation": {"answer": "home", "abstain": False},
                    "F_venue": {"answer": None, "p": None, "abstain": True},
                    "S_crash_candidate": {"p": 0.7, "abstain": False}})
    (row,) = s1.own_samples(table, data)
    block = row["input"]["research"]
    assert block["answers"] == {"F_rotation": "home"}                # 弃权题与判断题都不收
    assert block["answers_src"] == "reader"


def test_the_analysts_own_answers_win_over_the_sidecar(tmp_path):
    table, data = _own(tmp_path)
    _sidecar(data, {"F_rotation": {"answer": "home", "abstain": False}})
    (row,) = s1.own_samples(table, data)
    assert row["input"]["research"]["answers"] == {"F_rotation": "none"}
    assert row["input"]["research"]["answers_src"] == "analyst"


def test_no_answers_anywhere_leaves_the_field_out(tmp_path):
    table, data = _own(tmp_path, research_extra={"rubric": None})
    (row,) = s1.own_samples(table, data)
    assert "answers" not in row["input"]["research"]
    assert "answers_src" not in row["input"]["research"]


def _earlier_board(data, day, business_date):
    doc = {"matchInfoList": [{"subMatchList": [{
        "matchNumStr": "周六001", "businessDate": business_date,
        "ttg": {**TTG, "updateDate": day, "updateTime": "20:00:00"}}]}]}
    path = data / "jczq" / "daily" / day / "sporttery_markets.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def test_total_goals_price_falls_back_to_an_earlier_days_board_for_the_same_match(tmp_path):
    table, data = _own(tmp_path)
    _earlier_board(data, "2026-10-02", "2026-10-03")           # 前一天的快照里挂着这一场
    (row,) = s1.own_samples(table, data)
    assert row["input"]["market"]["over25_src"] == "sporttery_ttg"


def test_an_earlier_board_with_the_same_code_for_another_day_is_not_this_match(tmp_path):
    table, data = _own(tmp_path)
    _earlier_board(data, "2026-10-02", "2026-09-26")           # 上周六的 001，不是这一场
    (row,) = s1.own_samples(table, data)
    assert row["input"]["market"]["ttg"] is None


def _scoreless(tmp_path):
    table, data = _own(tmp_path)
    row = json.loads(table.read_text(encoding="utf-8"))
    row["result"] = {"ft": None, "ht": None, "face": "1", "src": "zucai-official"}
    table.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    return table, data


def test_a_backfilled_score_makes_a_scoreless_researched_match_usable(tmp_path):
    table, data = _scoreless(tmp_path)
    assert s1.own_samples(table, data, scores={}) == []
    (row,) = s1.own_samples(table, data, scores={"k1": {"ft": [2, 2], "ht": [1, 0]}})
    assert row["post"]["ft"] == [2, 2] and row["post"]["ht"] == [1, 0]
    assert row["post"]["labels"]["open_draw"] is True
    s1.assert_isolated(row)


def test_a_backfilled_score_must_agree_with_the_official_result(tmp_path):
    table, data = _scoreless(tmp_path)
    assert s1.own_samples(table, data, scores={"k1": {"ft": [2, 1], "ht": [1, 0]}}) == []


def test_old_research_files_that_call_the_timestamp_researched_at_are_accepted(tmp_path):
    table, data = _own(tmp_path, research_extra={"captured_at": None,
                                                 "researched_at": "2026-10-02T09:00:00+08:00"})
    assert len(s1.own_samples(table, data)) == 1
    table, data = _own(tmp_path / "late", research_extra={
        "captured_at": None, "researched_at": "2026-10-03T23:00:00+08:00"})
    assert s1.own_samples(table, data) == []


def test_training_rows_and_daily_scoring_read_exactly_the_same_text(tmp_path):
    from nutmeg.decision import s1_model

    table, data = _own(tmp_path)
    (row,) = s1.own_samples(table, data)
    raw = json.loads((data / "jczq" / "daily" / "2026-10-03" / "research-周六001.json")
                     .read_text(encoding="utf-8"))
    assert s1_model.text_of(row["input"]["research"]) == s1_model.text_of(
        s1_model.text_block(raw))
    assert "甲控球" in s1_model.text_of(row["input"]["research"])


def _translate():
    spec = importlib.util.spec_from_file_location(
        "s1_translate", Path(__file__).parents[2] / "experiments" / "s1_translate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_sample_carries_an_english_market_line_as_model_input(tmp_path):
    table, data = _own(tmp_path)
    (own,) = s1.own_samples(table, data)
    (fd,) = s1.fd_samples(_fd(tmp_path, ARSENAL))
    assert own["input"]["market_line"] == ("Market: home strong favourite "
                                           "(home 62%, draw 22%, away 16%).")
    assert fd["input"]["market_line"].startswith("Market: home strong favourite (home ")
    assert "; over 2.5 goals " in fd["input"]["market_line"]
    assert fd["input"]["research_en"] is None and fd["input"]["research_en_src"] is None
    s1.assert_isolated(own)
    s1.assert_isolated(fd)


def test_meta_records_pre_match_times_and_what_the_research_contains(tmp_path):
    table, data = _own(tmp_path, research_extra={"model": "opus-x"})
    (own,) = s1.own_samples(table, data)
    assert own["meta"] == {"kickoff": "2026-10-03T22:00:00+08:00",
                           "research_at": "2026-10-02T09:00:00+08:00", "lead_hours": 37.0,
                           "research_model": "opus-x",
                           "sections": ["away_context", "home_context", "style_matchup",
                                        "summary", "tactical_scenarios"]}
    (fd,) = s1.fd_samples(_fd(tmp_path, ARSENAL))
    assert fd["meta"] == {"kickoff": None, "research_at": None, "lead_hours": None,
                          "research_model": None, "sections": []}


def test_order_ranks_rows_by_kickoff_so_training_on_the_past_can_be_checked(tmp_path):
    table, data = _own(tmp_path)
    rows = s1.own_samples(table, data) + s1.fd_samples(_fd(tmp_path, ARSENAL))
    s1.add_order(rows)
    by_source = {r["source"]: r["order"] for r in rows}
    assert by_source == {"fd": 0, "own": 1}        # 同一天：只有日期的排在有开球时刻的前面


def test_english_research_is_merged_from_the_ledger_in_the_same_shape(tmp_path):
    tr = _translate()
    table, data = _own(tmp_path)
    (own,) = s1.own_samples(table, data)
    (fd,) = s1.fd_samples(_fd(tmp_path, ARSENAL))
    n = len(tr.request(own)["fields"])
    answer = {"id": own["id"], "fields": {str(i): f"en{i}" for i in range(n)}}
    ledger = {own["id"]: tr.entry(own, answer, translator="t", prompt="tr1", at="d")}
    counts = s1.add_english([own, fd], ledger)
    assert counts == {"translated": 1, "missing": 0}
    assert own["input"]["research_en_src"] == "translated"
    assert set(own["input"]["research_en"]) == set(own["input"]["research"])
    assert own["input"]["research_en"]["anchor_side"] == "home"
    assert own["input"]["research_en"]["summary"].startswith("en")
    assert own["names_en"] == {"home": "en0", "away": "en1", "league": "en2"}
    assert own["input"]["research"]["summary"] == "甲更强。"
    assert fd["input"]["research_en"] is None and "names_en" not in fd
    s1.assert_isolated(own)


def test_a_research_row_without_a_valid_translation_is_counted_and_left_blank(tmp_path):
    table, data = _own(tmp_path)
    (own,) = s1.own_samples(table, data)
    assert s1.add_english([own], {}) == {"translated": 0, "missing": 1}
    assert own["input"]["research_en"] is None
    stale = {own["id"]: {"id": own["id"], "src_sha": "old", "en": []}}
    assert s1.add_english([own], stale) == {"translated": 0, "missing": 1}


def test_masking_also_blanks_the_english_block(tmp_path):
    tr = _translate()
    table, data = _own(tmp_path)
    (own,) = s1.own_samples(table, data)
    n = len(tr.request(own)["fields"])
    answer = {"id": own["id"], "fields": {str(i): f"en{i}" for i in range(n)}}
    s1.add_english([own], {own["id"]: tr.entry(own, answer, translator="t", prompt="p", at="d")})
    masked = s1.mask_research(own)
    assert masked["input"]["research_en"] is None and masked["input"]["research_en_src"] is None
    assert masked["input"]["market_line"] == own["input"]["market_line"]
