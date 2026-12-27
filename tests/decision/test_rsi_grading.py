

from nutmeg.decision.rsi_grading import bootstrap_residual_pp


def test_bootstrap_residual_is_deterministic_and_brackets_the_point_estimate():
    rows = ([{"fair": {"home": 0.5}, "actual": "home"}] * 30
            + [{"fair": {"home": 0.5}, "actual": "draw"}] * 10)
    r = bootstrap_residual_pp(rows, face="home", seed=7)
    assert r.n == 40 and abs(r.value_pp - 25.0) < 1e-9          # 实开 75% − 期望 50%
    assert r.ci_low_pp <= r.value_pp <= r.ci_high_pp
    assert bootstrap_residual_pp(rows, face="home", seed=7) == r   # 同 seed 同结果


def _row(date, fair, actual, structure=None):
    labels = {"stance_structure": structure} if structure else {}
    return {"src": "jczq", "date": date, "fair": fair, "actual": actual, "labels": labels,
            "provably_prospective": True}


def test_f10_grades_the_modal_face_of_60_to_80_favourites_inside_the_window():
    from nutmeg.decision.rsi_grading import grade_f10_prospective

    fav = {"home": 0.70, "draw": 0.20, "away": 0.10}
    rows = [_row("2026-09-27", fav, "3"), _row("2026-09-27", fav, "1"),
            _row("2026-09-26", fav, "3"),                                  # 窗外
            _row("2026-09-27", {"home": 0.5, "draw": 0.3, "away": 0.2}, "3")]  # 档外
    g = grade_f10_prospective(rows, window={"date_from": "2026-09-27"})
    assert g.n_cum == 2 and round(g.metric_value_pp, 6) == round((0.5 - 0.70) * 100, 6)


def test_f11_compares_favourite_crash_residual_by_research_insurance_call():
    from nutmeg.decision.rsi_grading import grade_f11_prospective

    fav = {"home": 0.60, "draw": 0.25, "away": 0.15}
    rows = [_row("2026-09-27", fav, "1", "double"), _row("2026-09-27", fav, "0", "double"),
            _row("2026-09-27", fav, "3", "single"), _row("2026-09-27", fav, "3", "single")]
    g = grade_f11_prospective(rows, window={"date_from": "2026-09-27"})
    # 翻车残差：保险组 (1−0.40) 均值 0.60，单选组 (0−0.40) 均值 −0.40 → 差 100pp
    assert g.n_cum == 4 and round(g.metric_value_pp, 6) == 100.0


def test_f13_selects_failed_anchors_with_a_collapse_narrative_tilted_against():
    from nutmeg.decision.rsi_grading import grade_f13_prospective

    fair = {"home": 0.60, "draw": 0.25, "away": 0.15}

    def row(actual, *, integrity="fail", flags=("dressing_room_turmoil",), belief_home=0.56,
            date="2026-10-02"):
        return {"src": "jczq", "date": date, "fair": fair, "actual": actual,
                "belief": {"home": belief_home, "draw": 0.25 + (0.60 - belief_home),
                           "away": 0.15},
                "labels": {"anchor_side": "home", "anchor_integrity": integrity,
                           "nondirectional_flags": list(flags), "crash_markers": []},
                "provably_prospective": True}

    rows = [row("3"), row("0"),
            row("3", integrity="pass"),        # 完整度 PASS：没有崩塌叙事
            row("3", flags=()),                # 无旗无标记
            row("3", belief_home=0.60),        # 没拨离锚方
            row("3", date="2026-09-30")]       # 窗外
    g = grade_f13_prospective(rows, window={"date_from": "2026-10-01"})
    assert g.n_cum == 2 and round(g.metric_value_pp, 6) == round((0.5 - 0.60) * 100, 6)


def test_f14_scores_stance_face_sets_against_their_market_coverage():
    from nutmeg.decision.rsi_grading import grade_f14_prospective

    fair = {"home": 0.50, "draw": 0.30, "away": 0.20}

    def row(actual, structure, face="3", cover="1", date="2026-10-02", proven=True):
        return {"src": "jczq", "date": date, "fair": fair, "actual": actual,
                "labels": {"stance_structure": structure, "stance_face": face,
                           "stance_cover": cover}, "provably_prospective": proven}

    rows = [row("3", "double"),                 # 31 命中，覆盖 0.80 → +0.20
            row("0", "double"),                 # 31 未中 → −0.80
            row("3", "single"),                 # 3 命中，覆盖 0.50 → +0.50
            row("3", "full"),                   # 全包不算选择
            row("3", "double", date="2026-09-30"),  # 窗外
            row("3", "single", proven=None),    # 证明不了早于开球（2026-10-19 起不收）
            row("3", "single", proven=False)]
    g = grade_f14_prospective(rows, window={"date_from": "2026-10-01"})
    assert g.n_cum == 3 and round(g.metric_value_pp, 6) == round((0.20 - 0.80 + 0.50) / 3 * 100, 6)


def test_confidence_intervals_depend_on_the_sample_not_the_row_order():
    """2026-10-19：样本账重载改行序，F14 10-14/10-15 同 n=120 两个 CI——判决可以只由行序翻转。"""
    import random

    from nutmeg.decision.rsi_grading import grade_f11_prospective, grade_f14_prospective

    fair = {"home": 0.58, "draw": 0.25, "away": 0.17}
    rows = [{"key": f"k{i}", "src": "jczq", "date": "2026-10-02", "fair": fair,
             "actual": "310"[i % 3], "provably_prospective": True,
             "labels": {"stance_structure": ("single", "double")[i % 2], "stance_face": "3",
                        "stance_cover": "1"}} for i in range(40)]
    shuffled = rows[:]
    random.Random(3).shuffle(shuffled)
    for grade in (grade_f14_prospective, grade_f11_prospective):
        a = grade(rows, window={"date_from": "2026-10-01"})
        b = grade(shuffled, window={"date_from": "2026-10-01"})
        assert (a.ci_low_pp, a.ci_high_pp, a.inputs_hash) == (b.ci_low_pp, b.ci_high_pp,
                                                               b.inputs_hash)


def _load_row(key, diff, actual, *, captured="2026-10-10T12:30:00+08:00",
              kickoff="2026-10-10T20:00:00+08:00", day="2026-10-10"):
    return {"key": key, "date": day, "actual": actual,
            "fair": {"home": 0.50, "draw": 0.25, "away": 0.25},
            "team_load": {"captured_at": captured, "kickoff": kickoff, "load_diff_14": diff}}


def test_f16_grades_the_more_loaded_side_when_the_14_day_gap_is_at_least_two():
    """F16（2026-10-09 登记稿）：负荷差 ≥2 → 更密一方取胜的残差；只认开球前冻结的台账。"""
    from nutmeg.decision.rsi_grading import PROSPECTIVE_ADAPTERS, grade_f16_prospective

    rows = [
        _load_row("a", 3, "1"),      # 主更密、没赢 → 1{胜}=0 − 0.50
        _load_row("b", -2, "0"),     # 客更密、客胜 → 1 − 0.25
        _load_row("c", 1, "3"),      # 差 1：不触发
        _load_row("d", 4, "3", captured="2026-10-10T21:00:00+08:00"),   # 开球后才冻结：不算
        _load_row("e", 2, "3", day="2026-10-01"),                       # 窗口外
        {"key": "f", "date": "2026-10-10", "actual": "3",
         "fair": {"home": 0.5, "draw": 0.25, "away": 0.25}},            # 没挂台账
    ]
    g = grade_f16_prospective(rows, window={"date_from": "2026-10-09"})
    assert g.n_cum == 2 and g.selected_keys == ("a", "b")
    assert abs(g.metric_value_pp - ((0 - 0.50) + (1 - 0.25)) / 2 * 100) < 1e-9
    assert PROSPECTIVE_ADAPTERS["F16"] is grade_f16_prospective      # 2026-10-09 登记


def _pm_row(key, volume, actual, fav=0.70, *, fetched="2026-10-10T12:00:00+08:00",
            day="2026-10-10"):
    rest = (1 - fav) / 2
    return {"key": key, "date": day, "actual": actual,
            "fair": {"home": fav, "draw": rest, "away": rest},
            "polymarket": {"volume": volume, "fetched_at": fetched,
                           "kickoff": "2026-10-10T20:00:00+08:00"}}


def test_f17_grades_hyped_favourites_by_pre_kickoff_polymarket_volume():
    """F17（2026-10-09 登记）：赛前成交 ≥$50k × 模态面 ≥60% → 模态面残差。"""
    from nutmeg.decision.rsi_grading import PROSPECTIVE_ADAPTERS, grade_f17_prospective

    rows = [
        _pm_row("a", 80_000, "3"),                 # 热门开出 → 1 − 0.70
        _pm_row("b", 60_000, "1"),                 # 热门没开 → 0 − 0.70
        _pm_row("c", 30_000, "3"),                 # 成交不够
        _pm_row("d", 90_000, "3", fav=0.55),       # 不够热
        _pm_row("e", 90_000, "3", fetched="2026-10-10T21:00:00+08:00"),   # 开球后快照
        {"key": "f", "date": "2026-10-10", "actual": "3",
         "fair": {"home": 0.7, "draw": 0.15, "away": 0.15}},              # 没挂快照
    ]
    g = grade_f17_prospective(rows, window={"date_from": "2026-10-10"})
    assert g.n_cum == 2 and g.selected_keys == ("a", "b")
    assert abs(g.metric_value_pp - ((1 - 0.70) + (0 - 0.70)) / 2 * 100) < 1e-9
    assert PROSPECTIVE_ADAPTERS["F17"] is grade_f17_prospective      # 2026-10-09 登记


def _lic_row(key, actual, *, spine=True, side="away", unit="defense", anchor="home",
             fav=0.65, day="2026-10-15", labels=True):
    rest = (1 - fav) / 2
    row = {"key": key, "date": day, "actual": actual,
           "fair": {"home": fav, "draw": rest, "away": rest}, "provably_prospective": True}
    if labels:
        row["labels"] = {"license_questions": {"q1_spine": spine},
                         "hole_location_side": side, "hole_location_unit": unit,
                         "anchor_side": anchor}
    return row


def test_f18_splits_favourites_by_the_single_licence_and_reports_the_difference():
    """F18（2026-10-14 登记）：≥57% 热门按「中轴齐 ∧ 洞在弱方 ∧ 单位明确」分两组，
    指标＝两组残差之差。"""
    from nutmeg.decision.rsi_grading import (
        PROSPECTIVE_ADAPTERS,
        grade_f18_prospective,
        licence_of,
    )

    rows = [
        _lic_row("a", "3"),                                  # 有证，开出 → +0.35
        _lic_row("b", "1"),                                  # 有证，没开 → −0.65
        _lic_row("c", "3", side="home"),                     # 洞在锚方 → 无证
        _lic_row("d", "1", spine=False),                     # 中轴不齐 → 无证
        _lic_row("e", "3", unit="both"),                     # 单位不明 → 无证
        _lic_row("f", "3", fav=0.55),                        # 不够热，不计
        _lic_row("g", "3", labels=False),                    # 没标签，不计
        _lic_row("h", "3", anchor="away"),                   # 研究锚方不是市场热门，不计
        _lic_row("i", "3", day="2026-10-14"),                # 窗外
    ]
    g = grade_f18_prospective(rows, window={"date_from": "2026-10-15"}, boots=200)
    assert g.n_cum == 2 and set(g.selected_keys) == {"a", "b", "c", "d", "e"}
    licensed = ((1 - 0.65) + (0 - 0.65)) / 2
    unlicensed = ((1 - 0.65) + (0 - 0.65) + (1 - 0.65)) / 3
    assert abs(g.metric_value_pp - (licensed - unlicensed) * 100) < 1e-9
    assert abs(g.cost_axis_pp - unlicensed * 100) < 1e-9
    assert g.ci_low_pp <= g.metric_value_pp <= g.ci_high_pp
    assert licence_of({}, "home") is None                    # 字段缺 → 不计入两组
    assert PROSPECTIVE_ADAPTERS["F18"] is grade_f18_prospective      # 2026-10-14 登记
    # 只有一组时不算差值，只记 n
    only = grade_f18_prospective(rows[:2], window={"date_from": "2026-10-15"}, boots=50)
    assert only.n_cum == 2 and only.metric_value_pp == 0.0


def test_f14b_pairs_stance_sets_against_the_same_size_market_top_k_and_clusters_by_day():
    """F14b（2026-10-19 登记）：F14 的 survived 量到的是热门低估——151/209 个表态集合就是市场
    top-k。只看表态偏离市场排序的场：（表态命中−覆盖）−（top-k 命中−覆盖），按日聚类。"""
    from nutmeg.decision.rsi_grading import PROSPECTIVE_ADAPTERS, grade_f14b_prospective

    fair = {"home": 0.50, "draw": 0.30, "away": 0.20}

    def row(key, actual, structure, face, cover="", date="2026-10-20", proven=True):
        return {"key": key, "src": "jczq", "date": date, "fair": fair, "actual": actual,
                "provably_prospective": proven,
                "labels": {"stance_structure": structure, "stance_face": face,
                           "stance_cover": cover}}

    rows = [row("a", "1", "single", "1"),            # 表态 {1} vs top-1 {3}：(1−.3)−(0−.5)=1.2
            row("b", "3", "single", "1"),            # (0−.3)−(1−.5)=−0.8
            row("c", "0", "double", "3", "0", date="2026-10-21"),   # {3,0} vs {3,1}：(1−.7)−(0−.8)
            row("d", "3", "single", "3"),            # 与市场同序：配对差恒 0，不计
            row("e", "1", "single", "1", proven=None),               # 证明不了早于开球
            row("f", "1", "single", "1", date="2026-10-19")]         # 窗外
    g = grade_f14b_prospective(rows, window={"date_from": "2026-10-20"}, boots=300)
    assert g.n_cum == 3 and set(g.selected_keys) == {"a", "b", "c"}
    assert abs(g.metric_value_pp - (1.2 - 0.8 + 1.1) / 3 * 100) < 1e-9
    assert g.ci_low_pp <= g.metric_value_pp <= g.ci_high_pp
    assert PROSPECTIVE_ADAPTERS["F14b"] is grade_f14b_prospective


def test_k2_reports_the_pair_weighted_mean_of_per_item_kappas():
    """K2（2026-10-19 登记）：K1 的合并 κ 被词表异质抬高——逐项算 κ 再按项次加权。"""
    from nutmeg.decision.rsi_grading import PROSPECTIVE_ADAPTERS, grade_k2_prospective

    def row(key, a_items, b_items, *, b_prospective=True):
        return {"key": key, "date": "2026-10-20", "actual": "3", "provably_prospective": True,
                "fair": {"home": .5, "draw": .3, "away": .2},
                "labels": {"rubric_version": "r2", "rubric": a_items,
                           "rubric_b": {"items": b_items, "prospective": b_prospective}}}

    agree = {"S_anchor_side": {"answer": "home"}, "F_suspension": {"answer": "none"}}
    rows = [row(f"r{i}", agree, agree) for i in range(20)]
    flip = {"S_anchor_side": {"answer": "away"}, "F_suspension": {"answer": "none"}}
    rows += [row(f"x{i}", agree, flip) for i in range(4)]
    rows += [row(f"y{i}", {"S_anchor_side": {"answer": "away"}, "F_suspension":
                           {"answer": "home"}}, {"S_anchor_side": {"answer": "away"},
                                                 "F_suspension": {"answer": "home"}})
             for i in range(4)]
    rows.append(row("late", agree, flip, b_prospective=False))      # 赛后读的侧车不收
    g = grade_k2_prospective(rows, window={"date_from": "2026-10-20"}, boots=200)
    assert g.n_cum == 56 and "late" not in g.selected_keys
    assert 0 < g.metric_value_pp < 100
    assert PROSPECTIVE_ADAPTERS["K2"] is grade_k2_prospective


def _hole_row(key, actual, *, strength="real", side="home", fav=0.65, day="2026-11-24",
              anchor="home", proven=True):
    rest = (1 - fav) / 2
    return {"key": key, "date": day, "actual": actual, "provably_prospective": proven,
            "fair": {"home": fav, "draw": rest, "away": rest},
            "labels": {"underdog_strength": strength, "hole_location_side": side,
                       "anchor_side": anchor}}


def test_f20_compares_real_path_with_the_hole_on_the_favourite_against_other_favourites():
    """F20（2026-11-23 登记）：≥57% 热门里「弱方标真实 ∧ 洞在热门」一组没有热门溢价——
    指标＝其余热门的模态残差 − 这一组的模态残差。"""
    from nutmeg.decision.rsi_grading import PROSPECTIVE_ADAPTERS, grade_f20_prospective

    rows = [
        _hole_row("a", "3"),                                   # 目标组，开出 → +0.35
        _hole_row("b", "1"),                                   # 目标组，没开 → −0.65
        _hole_row("c", "3", strength="weak"),                  # 标弱 → 其余
        _hole_row("d", "3", side="away"),                      # 洞在弱方 → 其余
        _hole_row("e", "1", side="none"),                      # 无洞 → 其余
        _hole_row("f", "3", fav=0.55),                         # 不够热，不计
        _hole_row("g", "3", strength=None),                    # 没有弱/真实标签，不计
        _hole_row("h", "3", side=None),                        # 没写洞在谁，不计
        _hole_row("i", "3", anchor="away"),                    # 研究锚方不是市场热门，不计
        _hole_row("j", "3", day="2026-11-23"),                 # 窗外
        _hole_row("k", "3", proven=False),                     # 研究不早于开球，不计
    ]
    g = grade_f20_prospective(rows, window={"date_from": "2026-11-24"}, boots=200)
    assert g.n_cum == 2 and set(g.selected_keys) == {"a", "b", "c", "d", "e"}
    target = ((1 - 0.65) + (0 - 0.65)) / 2
    others = ((1 - 0.65) + (1 - 0.65) + (0 - 0.65)) / 3
    assert abs(g.metric_value_pp - (others - target) * 100) < 1e-9
    assert abs(g.cost_axis_pp - target * 100) < 1e-9
    assert g.ci_low_pp <= g.metric_value_pp <= g.ci_high_pp
    assert PROSPECTIVE_ADAPTERS["F20"] is grade_f20_prospective
    only = grade_f20_prospective(rows[:2], window={"date_from": "2026-11-24"}, boots=50)
    assert only.n_cum == 2 and only.metric_value_pp == 0.0     # 只有一组时不算差值


def _draft_row(issue, no, actual, kept, *, fav=0.60, day="2026-11-24"):
    rest = (1 - fav) / 2
    return {"src": "zucai", "key": f"{issue}-{no}", "issue": issue, "match_no": no, "date": day,
            "actual": actual, "fair": {"home": fav, "draw": rest, "away": rest},
            "draft_kept": kept}


def test_s2_compares_matches_the_draft_kept_against_the_ones_it_dropped():
    """S2（2026-11-23 登记）：机器初稿留下的九场 vs 丢掉的五场，市场模态面『开出 − 市场 P』之差。"""
    from nutmeg.decision.rsi_grading import PROSPECTIVE_ADAPTERS, grade_s2_prospective

    rows = [
        _draft_row("26169", 1, "3", True), _draft_row("26169", 2, "3", True),
        _draft_row("26169", 3, "1", True),
        _draft_row("26169", 4, "0", False), _draft_row("26169", 5, "3", False),
        _draft_row("26170", 1, "3", True, day="2026-11-25"),
        _draft_row("26170", 2, "1", False, day="2026-11-25"),
        _draft_row("26170", 3, "3", None, day="2026-11-25"),   # 这期初稿没有事前落盘，不计
        _draft_row("26168", 1, "3", True, day="2026-11-23"),   # 窗外
        {"src": "jczq", "key": "x", "date": "2026-11-24", "actual": "3",
         "fair": {"home": .6, "draw": .2, "away": .2}},        # 竞彩行没有初稿
    ]
    g = grade_s2_prospective(rows, window={"date_from": "2026-11-24"}, boots=200)
    assert g.n_cum == 4 and len(g.selected_keys) == 7
    kept = (0.4 + 0.4 - 0.6 + 0.4) / 4
    dropped = (-0.6 + 0.4 - 0.6) / 3
    assert abs(g.metric_value_pp - (kept - dropped) * 100) < 1e-9
    assert abs(g.cost_axis_pp - dropped * 100) < 1e-9
    assert g.ci_low_pp <= g.metric_value_pp <= g.ci_high_pp
    assert g.stratum == "zucai" and PROSPECTIVE_ADAPTERS["S2"] is grade_s2_prospective
    empty = grade_s2_prospective(rows[:3], window={"date_from": "2026-11-24"}, boots=50)
    assert empty.n_cum == 3 and empty.metric_value_pp == 0.0   # 只有留下的一组时不算差值


def test_s2_stops_at_26189_and_s2b_starts_at_26190():
    """Jun 2026-12-27「S2 停在 26189，照例另登一版从 26190 起重新计」：同一份语料，一期只进一版。"""
    from nutmeg.decision.rsi_grading import (
        PROSPECTIVE_ADAPTERS,
        grade_s2_prospective,
        grade_s2b_prospective,
    )

    rows = [_draft_row("26189", 1, "3", True, day="2026-12-27"),
            _draft_row("26189", 2, "1", False, day="2026-12-27"),
            _draft_row("26190", 1, "1", True, day="2026-12-29"),
            _draft_row("26190", 2, "3", True, day="2026-12-29"),
            _draft_row("26190", 3, "3", False, day="2026-12-29")]
    old = grade_s2_prospective(rows, window={"date_from": "2026-11-24"}, boots=50)
    new = grade_s2b_prospective(rows, window={"date_from": "2026-12-27", "issue_from": "26190"},
                                boots=50)
    assert set(old.selected_keys) == {"26189-1", "26189-2"} and old.n_cum == 1
    assert set(new.selected_keys) == {"26190-1", "26190-2", "26190-3"} and new.n_cum == 2
    assert abs(new.metric_value_pp - ((-0.6 + 0.4) / 2 - 0.4) * 100) < 1e-9
    assert new.computed_by.endswith("grade_s2b_prospective")
    assert PROSPECTIVE_ADAPTERS["S2b"] is grade_s2b_prospective


def test_f21_compares_the_all_conditions_failed_cell_against_the_rest_of_the_tier():
    """F21（2026-11-23 登记）：B/b 档许可条件 ①–⑤ 全不成立的场 vs 同档其余场，模态残差之差。"""
    from nutmeg.decision.rsi_grading import PROSPECTIVE_ADAPTERS, grade_f21_prospective

    def row(issue, no, actual, passed, day="2026-11-24"):
        return {**_draft_row(issue, no, actual, None, fav=0.70, day=day), "licence_passed": passed}

    rows = [
        row("26169", 1, "1", 0), row("26169", 2, "3", 0),            # 底部格：一翻一开
        row("26169", 3, "3", 1), row("26169", 4, "3", 4),            # 其余：都开
        row("26170", 1, "0", 0, day="2026-11-26"),
        row("26170", 2, "3", 2, day="2026-11-26"),
        row("26170", 3, "3", None, day="2026-11-26"),                # 不是 B/b 档或没有逐条标记
        row("26168", 1, "1", 0, day="2026-11-23"),                   # 窗外
    ]
    g = grade_f21_prospective(rows, window={"date_from": "2026-11-24"}, boots=200)
    assert g.n_cum == 3 and len(g.selected_keys) == 6
    bottom = (-0.7 + 0.3 - 0.7) / 3
    rest = 0.3
    assert abs(g.metric_value_pp - (rest - bottom) * 100) < 1e-9
    assert abs(g.cost_axis_pp - bottom * 100) < 1e-9
    assert g.stratum == "zucai" and PROSPECTIVE_ADAPTERS["F21"] is grade_f21_prospective


def test_f22_reads_the_two_or_three_conditions_cell_on_its_own():
    """F22（2026-11-30 登记）：B/b 档 ①–⑤ 成立 2–3 条（现行不许可、新读法许可）的模态残差。"""
    from nutmeg.decision.rsi_grading import PROSPECTIVE_ADAPTERS, grade_f22_prospective

    def row(issue, no, actual, passed, day="2026-12-01"):
        return {**_draft_row(issue, no, actual, None, fav=0.70, day=day), "licence_passed": passed}

    rows = [
        row("26175", 1, "3", 2), row("26175", 2, "1", 3),            # 目标格：一开一翻
        row("26175", 3, "3", 4), row("26175", 4, "3", 5),            # 现行许可：都开
        row("26176", 1, "3", 3, day="2026-12-03"),
        row("26176", 2, "0", 0, day="2026-12-03"),                   # 底部格不算
        row("26176", 3, "3", None, day="2026-12-03"),                # 没有逐条标记
        row("26174", 1, "1", 2, day="2026-11-29"),                   # 窗外
    ]
    g = grade_f22_prospective(rows, window={"date_from": "2026-12-01"}, boots=200)
    target = (0.3 - 0.7 + 0.3) / 3
    assert g.n_cum == 3 and len(g.selected_keys) == 3
    assert abs(g.metric_value_pp - target * 100) < 1e-9
    assert abs(g.cost_axis_pp - (target - 0.3) * 100) < 1e-9
    assert g.stratum == "zucai" and PROSPECTIVE_ADAPTERS["F22"] is grade_f22_prospective
    assert grade_f22_prospective(rows[3:4], window={"date_from": "2026-12-01"}).n_cum == 0
