# ruff: noqa: E501  （规则断言一行一条）
"""翻车两步（2026-12-15 Jun：先疲劳、再看对手能不能抓）：规则写死；缺的输入补上可能改结论时写缺
（12-15 晚 Jun：「缺上一场信息的要记成『缺』，把这个读法改严」）。"""
from nutmeg.decision import fatigue_upset as fu

LEAGUE = {"schedule": {"home_last": "12-06 联赛客场 1-0", "away_last": "12-06 联赛主场 2-2"}}


def _load(home_rest=None, home_14=None, away_rest=None, away_14=None):
    return {"home_load": {"rest_days": home_rest, "matches_14d": home_14},
            "away_load": {"rest_days": away_rest, "matches_14d": away_14}}


def _leg(q5=True, **items):
    """输入齐全的 leg：轮换 none、中轴完整、q5 ✓；用关键字改单项。"""
    rubric = {"F_rotation": "none", "S_spine_intact": "yes", "F_absence_home": "no",
              "F_absence_away": "no"} | items
    rubric = {k: {"answer": v} for k, v in rubric.items() if v is not None}
    return {"rubric": {"items": rubric},
            "license_questions": {"q5_no_rotation_window": q5, "q1_spine": True}}


def _fat(load, leg=None, research=LEAGUE, side="home", anchor="home"):
    return fu.fatigue(side, load_row=load, leg=_leg() if leg is None else leg, research=research, anchor=anchor)


def test_no_signal_is_none_one_is_mid_two_is_high():
    assert _fat(_load(6, 2, 6, 2))["level"] == "无"
    assert _fat(_load(3, 2, 4, 2))["level"] == "中"                       # 短休
    got = _fat(_load(3, 4, 6, 2))                                          # 休息（短休·少休并一条）+ 密集
    assert got["level"] == "高" and got["signals"] == ["短休 3 天·比对手少休 3 天", "14 天 4 场"]
    assert _fat(_load(3, 2, 6, 2))["level"] == "中"                       # 短休与少休只算一条


def test_missing_previous_match_is_unknown_not_none():
    """26184 那几场：其余都答了「没有」，只缺研究上一场 → 缺，不写「无」。"""
    got = _fat(_load(6, 2, 6, 2), research={"schedule": {"motivation": "必须赢"}})
    assert got["level"] == fu.UNKNOWN and (got["lo"], got["hi"]) == ("无", "中")
    assert got["missing"] == ["研究上一场"] and got["text"].startswith("缺（") and "研究上一场" in got["text"]
    # 没有研究原件也是缺上一场（以前只在有研究时才记缺）
    assert _fat(_load(6, 2, 6, 2), research=None)["level"] == fu.UNKNOWN
    # 已有一条（短休）、缺上一场 → 补上可能到高 → 缺，不写「中」
    got = _fat(_load(3, 2, 4, 2), research={"schedule": {}})
    assert got["level"] == fu.UNKNOWN and (got["lo"], got["hi"]) == ("中", "高")
    # 写了「没查到」也是缺
    assert _fat(_load(6, 2, 6, 2), research={"schedule": {"home_last": "未查到"}})["level"] == fu.UNKNOWN
    # 已经两条：缺上一场也是高
    got = _fat(_load(3, 4, 6, 2), research=None)
    assert got["level"] == "高"


def test_previous_match_read_from_any_of_the_research_spellings():
    for sch in ({"home_prev": "联赛 1-0"}, {"home_last": "联赛 1-0"}, {"home_last_match": "联赛 1-0"},
                {"home_previous": "联赛 1-0"}, {"home": {"last": "联赛 1-0"}}):
        assert _fat(_load(6, 2, 6, 2), research={"schedule": sch})["level"] == "无", sch
    # 整段赛程连写在 `home` 里的认不出哪一场是上一场 → 缺
    assert _fat(_load(6, 2, 6, 2), research={"schedule": {"home": "12/02 杯赛；12/06 联赛"}})["level"] == fu.UNKNOWN
    # 只读第一句：后面补的「再往前是杯赛」不算上一场
    research = {"schedule": {"home_last": "联赛客胜 2-1；12 月初国王杯客胜 3-2"}}
    assert _fat(_load(3, 2, 6, 2), research=research)["signals"] == ["短休 3 天·比对手少休 3 天"]


def test_negated_cup_mentions_are_not_a_cup():
    for text in ("上周五 Eliteserien 客场 4-2 胜莫尔德（联赛，不是欧战/杯赛）",
                 "2026-11-21 德甲客场 5-1 柏林联合（无欧战/杯赛，休 3 天）",
                 "联赛 1-0，非杯赛", "league win, no cup game"):
        assert fu.prev_kind(text) == "league", text
    assert fu.prev_kind("国王杯首轮客场") == "cup" and fu.prev_kind("欧冠主场 2:1 胜国米") == "continental"
    assert fu.prev_kind("Nottingham Forest away, FA Cup") == "cup"      # 「no」只认整词
    assert fu.prev_kind("非洲杯小组赛") == "national"


def test_previous_cup_needs_known_rest():
    cup = {"schedule": {"home_last": "国王杯客场2-0"}}
    got = _fat(_load(4, 2, 4, 2), research=cup)
    assert got["signals"] == ["上一场杯赛"] and got["level"] == "中"
    assert _fat(_load(6, 2, 6, 2), research={"schedule": {"home_last": "Champions League away"}})["level"] == "无"
    # 上一场杯赛、休息天数缺：隔了几天不知道 → 缺
    got = _fat(_load(None, 2, 6, 2), research=cup)
    assert got["level"] == fu.UNKNOWN and "台账休息天数" in got["missing"]


def test_each_missing_input_makes_it_unknown_when_it_could_change_the_level():
    base = _load(6, 2, 6, 2)
    assert _fat(base)["level"] == "无"
    assert _fat(_load(None, 2, 6, 2))["missing"] == ["台账休息天数"]
    assert _fat(_load(5, 2, None, 2))["missing"] == ["台账对手休息天数"]       # 自己休 5 天，对手不知道
    assert _fat(_load(3, 2, None, 2))["level"] == "中"                       # 自己短休已成立，对手缺不影响
    assert _fat(_load(6, None, 6, 2))["missing"] == ["台账 14 天场数"]
    got = _fat(_load(6, 8, 6, 2))                                           # 14 天 8 场＝重复计数：真实场数不知道
    assert got["level"] == fu.UNKNOWN and got["missing"][0].startswith("台账 14 天场数（记到 8 场")
    assert _fat(_load(40, 2, 5, 2))["level"] == fu.UNKNOWN                  # >30 天＝赛程缺
    assert _fat(_load(5, 2, 65, 2))["level"] == fu.UNKNOWN                  # 对手 65 天＝对手休息缺
    assert _fat(base, leg=_leg(F_rotation="unknown"))["missing"] == ["研究轮换（F_rotation）"]
    assert _fat(base, leg=_leg(q5=None))["missing"] == ["许可 q5 轮换窗口"]
    # 非锚方不读 q5
    assert _fat(base, leg=_leg(q5=None), side="away", anchor="home")["level"] == "无"


def test_midweek_cup_and_rotation_window_count_once():
    leg = _leg(F_rotation="home")
    research = {"schedule": {"home_prev": "国王杯客场2-0"}}
    got = _fat(_load(4, 2, 4, 2), leg=leg, research=research)
    assert got["signals"] == ["上一场杯赛·轮换窗口"] and got["level"] == "中"
    # 轮换已成立：上一场缺也不影响这一条
    got = _fat(_load(6, 2, 6, 2), leg=leg, research=None)
    assert got["level"] == "中" and got["missing"] == []


def test_absence_only_amplifies_and_only_the_spine_for_the_anchor():
    spine = _leg(S_spine_intact="no")
    assert _fat(_load(6, 2, 6, 2), leg=spine)["level"] == "无"
    got = _fat(_load(3, 2, 4, 2), leg=spine)
    assert got["level"] == "高" and got["signals"][-1] == "叠加中轴缺人"
    other = _leg(F_absence_home="yes")              # 锚方只有一般缺阵，不叠加
    assert _fat(_load(3, 2, 4, 2), leg=other)["level"] == "中"
    # 已有一条、中轴没答 → 叠加可能成立 → 缺
    blank = _leg(S_spine_intact=None) | {"license_questions": {"q5_no_rotation_window": True}}
    got = _fat(_load(3, 2, 4, 2), leg=blank)
    assert got["level"] == fu.UNKNOWN and got["missing"] == ["中轴"]
    # 没有别的信号时中轴缺不影响（放大器只在别的信号成立时才算）
    assert _fat(_load(6, 2, 6, 2), leg=blank)["level"] == "无"


def _dog_leg(q3a=True, strength="real", routes=("快速反击",)):
    return {"license_questions": {"q3a_opponent_scores": q3a},
            "strength_balance": {"underdog_path": {"side": "away", "exists": True,
                                                   "strength": strength, "routes": list(routes)}}}


def test_exploit_levels():
    assert fu.exploit("away", leg=_dog_leg())["level"] == "高"
    assert fu.exploit("away", leg=_dog_leg(routes=("定位球", "低位拖平")))["level"] == "中"
    assert fu.exploit("away", leg=_dog_leg(q3a=False, strength="weak"))["level"] == "无"
    assert fu.exploit("away", leg={})["level"] == fu.UNKNOWN
    # B/b ② ✓（对手 xG 真低）且 q3a ✗ → 无
    row = {"tier": "B", "marks": {"1": "✓", "2": "✓", "3": "✗", "4": "✓", "5": "✓"}}
    assert fu.exploit("away", row=row, leg=_dog_leg(q3a=False))["level"] == "无"


def test_exploit_missing_input_only_unknown_when_it_changes_the_level():
    # q3a 缺：路线真实 + 打疲劳的路线 → 补上 ✓ 是高、✗ 是中 → 缺（中或高）
    got = fu.exploit("away", leg=_dog_leg(q3a=None))
    assert got["level"] == fu.UNKNOWN and got["levels"] == ["中", "高"] and got["label"] == "缺（中或高）"
    # q3a 缺、路线弱且没有打疲劳的路线：补上 ✓ 也只有一条、✗ 是否定 → 都是无，确定写无
    weak_flip = {"flip": "客·弱·价内·拖平 → 1"}
    assert fu.exploit("away", row=weak_flip, leg=_dog_leg(q3a=None, strength="weak", routes=()))["level"] == "无"
    # 旁车翻车面也没写：翻车面可能标真实 → 缺
    got = fu.exploit("away", leg=_dog_leg(q3a=None, strength="weak", routes=()))
    assert got["level"] == fu.UNKNOWN and "翻车面（旁车）" in got["missing"]
    # 路线缺（研究没写翻车路线）、q3a ✗：路线弱 → 否定（无）；路线真实带反击 → 两条（中）→ 缺
    got = fu.exploit("away", leg={"license_questions": {"q3a_opponent_scores": False}})
    assert got["level"] == fu.UNKNOWN and got["levels"] == ["无", "中"]
    # 路线缺、q3a ✓：可能到高 → 缺
    got = fu.exploit("away", leg={"license_questions": {"q3a_opponent_scores": True}})
    assert got["level"] == fu.UNKNOWN and "研究翻车路线" in got["missing"]
    # 翻车面（旁车）是路线真实的另一个来源
    row = {"flip": "客·真实·价内·反击 → 0"}
    assert fu.exploit("away", row=row, leg={"license_questions": {"q3a_opponent_scores": True}})["level"] == fu.UNKNOWN
    # B/b 的 ② 没标、q3a ✗、路线真实带反击：② ✓ 是否定（无），✗ 是两条（中）→ 缺
    row = {"tier": "B", "marks": {"1": "✓"}}
    got = fu.exploit("away", row=row, leg=_dog_leg(q3a=False))
    assert got["levels"] == ["无", "中"] and "B/b ② 对手 xG" in got["missing"]
    # 系统一样本没有旁车行：② 与翻车面不是输入
    assert fu.exploit("away", row=row, leg=_dog_leg(q3a=False), row_inputs=False)["level"] == "中"


def test_two_step_needs_high_fatigue_and_an_opponent_that_can_grab():
    tired = _load(3, 4, 6, 2)                     # 主队热门：高
    leg = _dog_leg() | _leg()
    leg["strength_balance"] = _dog_leg()["strength_balance"]
    leg["license_questions"] |= {"q3a_opponent_scores": True}
    got = fu.two_step({"no": "1"}, leg, load_row=tired, research=LEAGUE, fav="3")
    assert got["state"] == "yes" and got["yes"] is True and got["short"] == "疲劳两步·高×高"
    weak = _leg() | {"strength_balance": _dog_leg(strength="weak")["strength_balance"]}
    weak["license_questions"] |= {"q3a_opponent_scores": False}
    assert fu.two_step({"no": "1"}, weak, load_row=tired, research=LEAGUE, fav="3")["state"] == "partial"
    mid = _load(3, 2, 4, 2)                       # 只有短休：中
    assert fu.two_step({"no": "1"}, leg, load_row=mid, research=LEAGUE, fav="3")["state"] == "partial"
    fresh = _load(6, 2, 6, 2)
    got = fu.two_step({"no": "1"}, leg, load_row=fresh, research=LEAGUE, fav="3")
    assert got["state"] == "no" and got["yes"] is False
    assert fu.two_step({"no": "1"}, leg, load_row=None, research=LEAGUE, fav="3")["state"] == fu.UNKNOWN
    assert fu.two_step({"no": "1"}, leg, load_row=tired, research=LEAGUE, fav=None)["state"] is None
    # 客队热门：读客队的疲劳
    away_tired = _load(6, 2, 3, 4)
    leg_home_dog = _leg() | {"strength_balance": {"underdog_path": {
        "side": "home", "exists": True, "strength": "real", "routes": ["反击"]}}}
    leg_home_dog["license_questions"] |= {"q3a_opponent_scores": True}
    assert fu.two_step({"no": "1"}, leg_home_dog, load_row=away_tired, research=LEAGUE,
                       fav="0")["state"] == "yes"


def test_two_step_with_a_missing_step():
    leg = _leg() | {"strength_balance": _dog_leg()["strength_balance"]}
    leg["license_questions"] |= {"q3a_opponent_scores": True}
    no_prev = {"schedule": {}}
    # 热门疲劳缺（无–中），对手能抓高：可能「只成立一步」也可能「不疲劳」→ 缺；两步成立已不可能
    got = fu.two_step({"no": "1"}, leg, load_row=_load(6, 2, 6, 2), research=no_prev, fav="3")
    assert got["state"] == fu.UNKNOWN and got["yes"] is False
    assert "研究上一场" in got["text"]
    # 热门疲劳缺（中–高），对手能抓高：可能两步成立 → 缺、yes 也缺；不算成立，也不算只成立一步
    got = fu.two_step({"no": "1"}, leg, load_row=_load(3, 2, 4, 2), research=no_prev, fav="3")
    assert got["state"] == fu.UNKNOWN and got["yes"] is None and got["short"] is None
    assert got["text"].startswith("缺（判不了）")
    # 热门疲劳缺（中–高），对手确定抓不住：两步不成立，但至少成立一步 → 只成立一步
    weak = _leg() | {"strength_balance": _dog_leg(strength="weak")["strength_balance"]}
    weak["license_questions"] |= {"q3a_opponent_scores": False}
    got = fu.two_step({"no": "1"}, weak, load_row=_load(3, 2, 4, 2), research=no_prev, fav="3")
    assert got["state"] == "partial" and got["yes"] is False
    # 热门疲劳高，对手能抓缺（中或高）→ 两步成立（补上哪一样都成立）；chip 写 ≥中
    q3a_gap = _leg() | {"strength_balance": _dog_leg()["strength_balance"]}
    got = fu.two_step({"no": "1"}, q3a_gap, load_row=_load(3, 4, 6, 2), research=LEAGUE, fav="3")
    assert got["state"] == "yes" and got["exploit"]["level"] == fu.UNKNOWN and got["short"] == "疲劳两步·高×≥中"
    # 热门疲劳高，对手能抓缺（无或高）→ 缺
    path_gap = _leg()
    path_gap["license_questions"] |= {"q3a_opponent_scores": True}
    got = fu.two_step({"no": "1"}, path_gap, load_row=_load(3, 4, 6, 2), research=LEAGUE, fav="3")
    assert got["state"] == fu.UNKNOWN and got["yes"] is None


def _new(home_prev=None, away_prev=None, home_win=None, away_win=None):
    """2026-12-15 起契约的固定写法。"""
    sch = {}
    for side, prev, win in (("home", home_prev, home_win), ("away", away_prev, away_win)):
        if prev is not None:
            sch[f"{side}_prev"] = prev
        if win is not None:
            sch[f"{side}_rotation"] = {"window": win, "basis": "前后各一场联赛"}
    return {"schedule": sch}


LEAGUE_PREV = {"date": "2026-12-06", "competition": "西甲", "kind": "league", "rest_days": 6,
               "source": "https://x ｜ 原句"}


def test_structured_previous_match_and_rotation_window_are_read():
    research = _new(LEAGUE_PREV, LEAGUE_PREV, "no", "no")
    assert _fat(_load(6, 2, 6, 2), research=research)["level"] == "无"
    # 结构化的 kind 优先：杯赛 + 休 3 天 → 有
    cup = dict(LEAGUE_PREV, competition="Copa del Rey", kind="cup", rest_days=3)
    got = _fat(_load(3, 2, 6, 2), research=_new(cup, LEAGUE_PREV, "no", "no"))
    assert "上一场杯赛" in got["signals"][-1]
    # 轮换窗口 yes 本身就是这条信号
    got = _fat(_load(6, 2, 6, 2), research=_new(LEAGUE_PREV, LEAGUE_PREV, "yes", "no"))
    assert got["level"] == "中" and got["signals"] == ["轮换窗口"]
    # 中文写法也认
    assert fu.rotation_window(_new(home_win="是"), "home") is True
    assert fu.rotation_window(_new(home_win="否"), "home") is False


def test_answered_rotation_window_settles_the_signal_without_f_rotation_or_q5():
    """研究答了轮换窗口「否」：F_rotation（问的是官方确认轮换）unknown、q5 没答都不再算缺。"""
    leg = _leg(q5=None, F_rotation="unknown")
    got = _fat(_load(6, 2, 6, 2), leg=leg, research=_new(LEAGUE_PREV, LEAGUE_PREV, "no", "no"))
    assert got["level"] == "无" and got["missing"] == []
    # 没答窗口：照旧读，F_rotation unknown / q5 没答 → 缺
    got = _fat(_load(6, 2, 6, 2), leg=leg, research=_new(LEAGUE_PREV, LEAGUE_PREV))
    assert got["level"] == fu.UNKNOWN
    assert "研究轮换（F_rotation）" in got["missing"] and "许可 q5 轮换窗口" in got["missing"]
    # 窗口「查不到」＝没定，照旧读
    got = _fat(_load(6, 2, 6, 2), leg=leg, research=_new(LEAGUE_PREV, LEAGUE_PREV, "not_found", "no"))
    assert got["level"] == fu.UNKNOWN


def test_not_found_previous_match_is_still_missing():
    nf = {"date": "not_found", "competition": "not_found", "kind": "not_found",
          "rest_days": "not_found", "source": ""}
    got = _fat(_load(6, 2, 6, 2), research=_new(nf, LEAGUE_PREV))
    assert got["level"] == fu.UNKNOWN and "研究上一场" in got["missing"]


def test_research_rest_days_fill_in_when_the_ledger_has_none():
    research = _new(dict(LEAGUE_PREV, rest_days=3), LEAGUE_PREV, "no", "no")
    got = _fat(_load(None, 2, 6, 2), research=research)
    assert got["level"] == "中" and got["signals"][0].startswith("短休 3 天")
    assert "休息天数取研究" in got["text"]
    # 台账有的不被研究覆盖
    assert _fat(_load(6, 2, 6, 2), research=research)["level"] == "无"


def test_a_long_break_is_real_for_national_teams_but_a_gap_for_clubs():
    load = {"home_key": "spain", "away_key": "georgia",
            "home_load": {"rest_days": 37, "matches_14d": 0},
            "away_load": {"rest_days": 37, "matches_14d": 0}}
    research = _new(dict(LEAGUE_PREV, kind="national"), dict(LEAGUE_PREV, kind="national"), "no", "no")
    assert _fat(load, research=research)["level"] == "无"
    club = dict(load, home_key="esp-levante", away_key="esp-elche")
    no_rest = dict(LEAGUE_PREV, rest_days="not_found")
    got = _fat(club, research=_new(no_rest, no_rest, "no", "no"))
    assert got["level"] == fu.UNKNOWN and "台账休息天数" in got["missing"]


def test_schedule_answers_tell_answered_not_found_old_style_and_missing_apart():
    research = _new(LEAGUE_PREV, {"date": "not_found", "competition": "not_found",
                                  "kind": "not_found", "rest_days": "not_found"}, "yes", "not_found")
    assert fu.schedule_answers(research) == {"home_prev": "答了", "away_prev": "查不到",
                                             "home_rotation": "答了", "away_rotation": "查不到"}
    assert fu.schedule_answers(LEAGUE) == {"home_prev": "旧写法", "away_prev": "旧写法",
                                           "home_rotation": "没答", "away_rotation": "没答"}
    assert set(fu.schedule_answers(None).values()) == {"没答"}


def test_namesake_unsure_ledger_rows_read_as_missing():
    """台账记了同名队分不开（2026-12-15）：休息天数与 14 天场数都按缺，不拿可能混了别队的数。"""
    load = _load(2, 4, 6, 2)
    load["home_load"]["namesake_unsure"] = 1
    research = _new(dict(LEAGUE_PREV, rest_days="not_found"), LEAGUE_PREV, "no", "no")
    got = _fat(load, research=research)
    assert got["level"] == fu.UNKNOWN
    assert "台账休息天数" in got["missing"] and "台账 14 天场数" in got["missing"]
