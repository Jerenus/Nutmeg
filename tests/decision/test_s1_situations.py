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
