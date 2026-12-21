"""局面标签：只看赛前信息；缺字段是 None；训练与打分两个视图给同一组标签。"""
from nutmeg.decision import s1_situations as ss

FAIR = {"3": 0.25, "1": 0.25, "0": 0.50}


def _row(**kw):
    row = {"key": "k1", "date": "2026-11-30", "kickoff": "2026-12-01T01:30:00+08:00",
           "competition": "Serie A", "price_read_time": {"fair": dict(FAIR)},
           "load": {"home": {"rest_days": 6, "next_days": None, "long_break": False},
                    "away": {"rest_days": 3, "next_days": 3, "long_break": False}},
           "research": {"prospective": True, "anchor_integrity": "fail",
                        "hole": {"rel": "fav"}, "market_read": "agree",
                        "license_questions": {"q1_spine": True, "q4_no_context_flag": False},
                        "rubric": {"F_absence_home": {"answer": "yes"},
                                   "F_absence_away": {"answer": "no"},
                                   "S_spine_intact": {"answer": "unknown"}},
                        "nondirectional_flags": [], "upset_label": "weak"},
           "result": {"face": "1", "ft": [1, 1], "ht": [0, 0]}}
    row.update(kw)
    return row


def test_competition_kind():
    assert ss.competition_kind("亚冠杯") == "continental"
    assert ss.competition_kind("UEFA Nations League") == "national"
    assert ss.competition_kind("欧国联") == "national"
    assert ss.competition_kind("德国杯") == "cup"
    assert ss.competition_kind("英锦标赛") == "cup"
    assert ss.competition_kind("Copa Libertadores") == "continental"
    assert ss.competition_kind("Premier League") == "league"
    assert ss.competition_kind(None) is None


def test_away_favourite_maps_sides():
    v = ss.view_from_sample(_row())
    assert v.fav == "0" and v.fav_side == "away" and v.dog_side == "home"
    s = ss.situations(v)
    assert s["fav_away"] is True
    assert s["fav_short_rest"] is True          # 客队热门休 3 天
    assert s["fav_less_rest"] is True           # 3 − 6 = −3
    assert s["fav_next_soon"] is True
    assert s["fav_absence"] is False            # 热门是客队，客队 F_absence＝no
    assert s["dog_absence"] is True
    assert s["anchor_fail"] is True and s["hole_fav"] is True
    assert s["context_flag"] is True
    assert s["spine_gap"] is False              # rubric unknown → 看 q1_spine=True
    assert s["turmoil"] is False
    assert s["dog_route_real"] is False
    assert set(s) == {x.id for x in ss.SITUATIONS}


def test_missing_fields_are_none():
    v = ss.view_from_sample(_row(research=None, load=None, competition=None))
    s = ss.situations(v)
    assert s["anchor_fail"] is None and s["fav_short_rest"] is None and s["cup"] is None
    assert s["fav_away"] is True                # 价格类不缺


def test_no_price_no_view():
    assert ss.view_from_sample(_row(price_read_time=None)) is None


def test_sporttery_fallback_and_scores_fill():
    row = _row(price_read_time=None, price_sporttery={"fair": dict(FAIR)},
               result={"face": "3"}, match_id="m-1")
    v = ss.view_from_sample(row, {"m-1": {"ft": [2, 0], "ht": [1, 0]}})
    assert v.price_src == "sporttery" and v.ft == (2, 0) and v.ht == (1, 0)


def test_closing_only_from_closing_odds():
    intl = {"fair": dict(FAIR), "src": "zucai/26175-odds-intl"}
    v = ss.view_from_sample(_row(price_closing=intl))
    assert v.closing is None
    v = ss.view_from_sample(_row(price_closing={"fair": dict(FAIR), "src": "closing_odds.sharp"}))
    assert v.closing == FAIR


def test_live_and_sample_views_agree():
    raw = {"anchor_integrity": "fail", "hole_location": {"side": "away", "unit": "defense"},
           "stance": {"face": "0", "market_read": "agree"},
           "license_questions": {"q1_spine": True, "q4_no_context_flag": False},
           "rubric": {"items": {"F_absence_home": {"answer": "yes"},
                                "F_absence_away": {"answer": "no"}}},
           "nondirectional_flags": [], "captured_at": "2026-11-30T13:02:00+08:00",
           "strength_balance": {"underdog_path": {"strength": "weak"}}}
    live = ss.view_from_live(key="k1", kickoff="2026-12-01 01:30", fair=FAIR, price_src="given",
                             competition="Serie A", research_raw=raw,
                             load_row={"home_load": {"rest_days": 6},
                                       "away_load": {"rest_days": 3, "next_days": 3}})
    assert live.kickoff == "2026-12-01T01:30:00+08:00" and live.day == "2026-12-01"
    s_live, s_row = ss.situations(live), ss.situations(ss.view_from_sample(_row()))
    for k in ("fav_away", "anchor_fail", "hole_fav", "fav_absence", "dog_absence",
              "context_flag", "fav_short_rest", "fav_less_rest", "fav_next_soon", "dog_route_real"):
        assert s_live[k] == s_row[k], k


def test_corrected_raises_favourite():
    c = ss.corrected({"3": 0.70, "1": 0.18, "0": 0.12})
    assert c["3"] > 0.70 and abs(sum(c.values()) - 1) < 1e-9 and abs(c["1"] - 0.18) < 1e-9


# ---- v2（2026-12-15）：洞级、否决项预警、翻车两步、往后攒的信号 ----

def _v2_row(**research):
    base = {"prospective": True, "anchor_integrity": "pass",
            "hole": {"rel": "fav", "priced_in": False},
            "license_questions": {"q1_spine": True, "q3a_opponent_scores": True,
                                  "q4_no_context_flag": True, "q5_no_rotation_window": True},
            "rubric": {"S_crash_candidate": {"answer": "no"}},
            "upset_label": "real", "upset_label_src": "underdog_path.strength",
            "underdog_path_side": "home", "underdog_path_exists": True,
            "underdog_routes": ["反击打身后", "定位球"]}
    base.update(research)
    return _row(research=base)


def test_v1_labels_unchanged_and_version_bumped():
    assert ss.VIEW_VERSION == "v4"   # 12-21 赛事类型认法修正（v3：12-15 晚翻车两步改严）
    assert ss.FEATURES_V1 == (
        "band_A", "band_B", "band_b", "band_C", "fav_away", "close_match", "cup", "continental",
        "national", "fav_short_rest", "fav_less_rest", "fav_next_soon", "long_break",
        "anchor_fail", "hole_fav", "fav_absence", "dog_absence", "spine_gap", "fav_overpriced",
        "turmoil", "two_way", "dog_route_real", "crash_candidate", "context_flag")
    assert ss.NEW_V2 == ("hole_fav_unpriced", "hole_gate2", "hole_gate3", "warn2",
                         "fav_fatigue_high", "fatigue_two_step", "fav_obs_open",
                         "fav_profile_stale")


def test_hole_levels_and_price_state():
    s = ss.situations(ss.view_from_sample(_v2_row()))
    assert s["hole_fav_unpriced"] is True and s["hole_gate2"] is True and s["hole_gate3"] is True
    s = ss.situations(ss.view_from_sample(_v2_row(upset_label="weak")))
    assert s["hole_gate2"] is True and s["hole_gate3"] is False
    s = ss.situations(ss.view_from_sample(_v2_row(
        license_questions={"q3a_opponent_scores": False})))
    assert s["hole_gate2"] is False and s["hole_gate3"] is False
    s = ss.situations(ss.view_from_sample(_v2_row(hole={"rel": "dog", "priced_in": False})))
    assert s["hole_fav_unpriced"] is False and s["hole_gate2"] is False
    s = ss.situations(ss.view_from_sample(_v2_row(hole={"rel": "fav", "priced_in": None})))
    assert s["hole_fav_unpriced"] is None                 # 价态没写：缺，不算未价
    s = ss.situations(ss.view_from_sample(_v2_row(license_questions={})))
    assert s["hole_gate2"] is None                        # q3a 缺：两道门判不了


def test_warn2_counts_the_three_research_warnings():
    s = ss.situations(ss.view_from_sample(_v2_row()))
    assert s["warn2"] is False
    s = ss.situations(ss.view_from_sample(_v2_row(
        anchor_integrity="fail", rubric={"S_crash_candidate": {"answer": "yes"}})))
    assert s["warn2"] is True
    s = ss.situations(ss.view_from_sample(_v2_row(
        anchor_integrity="fail",
        license_questions={"q3a_opponent_scores": True, "q5_no_rotation_window": False})))
    assert s["warn2"] is True
    assert ss.situations(ss.view_from_sample(_row(research=None)))["warn2"] is None


def test_two_step_fatigue_from_ledger_and_research():
    # 客队热门休 3 天、比主队少休 3 天（一条「休息」）、14 天 4 场（一条「密集」）→ 疲劳高；
    # 弱方 q3a ✓ + 路线真实 + 打疲劳的路线 → 能抓高 → 两步成立
    row = _v2_row()
    row["load"]["away"] = {"rest_days": 3, "matches_14d": 4, "next_days": 3, "long_break": False}
    s = ss.situations(ss.view_from_sample(row))
    assert s["fav_fatigue_high"] is True and s["fatigue_two_step"] is True
    row["load"]["away"] = {"rest_days": 7, "matches_14d": 2}
    row["load"]["home"] = {"rest_days": 7, "matches_14d": 2}
    s = ss.situations(ss.view_from_sample(row))
    assert s["fav_fatigue_high"] is False and s["fatigue_two_step"] is False
    s = ss.situations(ss.view_from_sample(_v2_row() | {"load": None}))
    assert s["fav_fatigue_high"] is None and s["fatigue_two_step"] is None   # 台账缺：unknown


def test_two_step_fatigue_missing_previous_match_is_missing_not_false():
    """v3（12-15 晚）：热门已有一条信号（短休），研究没写上一场、轮换没答 → 补上可能到高
    → 缺（None），不是 0；上一场与轮换都答了「没有」→ False。只差一条、补上也到不了高 → False。"""
    row = _v2_row()
    row["load"]["away"] = {"rest_days": 3, "matches_14d": 2}
    row["load"]["home"] = {"rest_days": 4, "matches_14d": 2}
    s = ss.situations(ss.view_from_sample(row))
    assert s["fav_fatigue_high"] is None and s["fatigue_two_step"] is None
    done = _v2_row(schedule={"away_last": "12-06 联赛客场 1-0"},
                   rubric={"S_crash_candidate": {"answer": "no"}, "F_rotation": {"answer": "none"},
                           "S_spine_intact": {"answer": "yes"}})
    done["load"] = row["load"]
    s = ss.situations(ss.view_from_sample(done))
    assert s["fav_fatigue_high"] is False and s["fatigue_two_step"] is False
    row["load"]["away"] = {"rest_days": 7, "matches_14d": 2}
    row["load"]["home"] = {"rest_days": 7, "matches_14d": 2}
    s = ss.situations(ss.view_from_sample(row))
    assert s["fav_fatigue_high"] is False and s["fatigue_two_step"] is False   # 最多到中


def test_forward_signals_only_from_extra():
    v = ss.view_from_sample(_v2_row())
    assert ss.situations(v)["fav_obs_open"] is None
    import dataclasses
    v = dataclasses.replace(v, extra={"fav_obs_open": True, "fav_profile_stale": False})
    s = ss.situations(v)
    assert s["fav_obs_open"] is True and s["fav_profile_stale"] is False


def test_live_and_sample_views_agree_on_v2_labels():
    raw = {"anchor_integrity": "fail", "captured_at": "2026-11-30T13:02:00+08:00",
           "hole_location": {"side": "away", "unit": "defense", "priced_in": False},
           "stance": {"face": "0"},
           "license_questions": {"q1_spine": True, "q3a_opponent_scores": True,
                                 "q4_no_context_flag": True, "q5_no_rotation_window": False},
           "rubric": {"items": {"S_crash_candidate": {"answer": "no"}}},
           "strength_balance": {"underdog_path": {"side": "home", "exists": True,
                                                  "strength": "real",
                                                  "routes": ["高位逼抢", "定位球"]}}}
    load = {"home_load": {"rest_days": 6, "matches_14d": 2},
            "away_load": {"rest_days": 3, "matches_14d": 4}}
    live = ss.view_from_live(key="k", kickoff="2026-12-01 01:30", fair=FAIR, price_src="given",
                             competition="Serie A", research_raw=raw, load_row=load)
    from nutmeg.decision.research_view import research_block
    row = _row(research={**research_block(raw, "0", "2026-12-01T01:30:00+08:00")},
               load={"home": load["home_load"], "away": load["away_load"]})
    s_live, s_row = ss.situations(live), ss.situations(ss.view_from_sample(row))
    for k in ss.NEW_V2:
        assert s_live[k] == s_row[k], k
    assert s_live["warn2"] is True and s_live["fatigue_two_step"] is True
