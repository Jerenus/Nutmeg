# ruff: noqa: E501  （规则断言一行一条）
"""翻车两步（2026-12-15 Jun：先疲劳、再看对手能不能抓）：规则写死、缺数据写 unknown。"""
from nutmeg.decision import fatigue_upset as fu


def _load(home_rest=None, home_14=None, away_rest=None, away_14=None):
    return {"home_load": {"rest_days": home_rest, "matches_14d": home_14},
            "away_load": {"rest_days": away_rest, "matches_14d": away_14}}


def _leg(**items):
    rubric = {k: {"answer": v} for k, v in items.items()}
    return {"rubric": {"items": rubric}, "license_questions": {}}


def test_no_signal_is_none_one_is_mid_two_is_high():
    leg = _leg()
    assert fu.fatigue("home", load_row=_load(6, 2, 6, 2), leg=leg)["level"] == "无"
    assert fu.fatigue("home", load_row=_load(3, 2, 4, 2), leg=leg)["level"] == "中"   # 短休
    got = fu.fatigue("home", load_row=_load(3, 4, 6, 2), leg=leg)          # 休息（短休·少休并一条）+ 密集
    assert got["level"] == "高" and got["signals"] == ["短休 3 天·比对手少休 3 天", "14 天 4 场"]
    # 短休与少休是同一件事：只算一条，不到高
    assert fu.fatigue("home", load_row=_load(3, 2, 6, 2), leg=leg)["level"] == "中"


def test_missing_rest_days_is_unknown_not_none_unless_already_high():
    leg = _leg()
    assert fu.fatigue("home", load_row=None, leg=leg)["level"] == fu.UNKNOWN
    assert fu.fatigue("home", load_row=_load(None, 2, 5, 2), leg=leg)["level"] == fu.UNKNOWN
    research = {"schedule": {"home_prev": "欧冠客场1-2负多特蒙德"}}
    got = fu.fatigue("home", load_row=_load(None, 5, 5, 2), leg=leg, research=research)
    assert got["level"] == "高"                       # 密集 + 上一场欧战，已经两条
    assert "台账休息天数" in got["missing"]


def test_ledger_noise_is_not_read_as_fatigue():
    leg = _leg()
    assert fu.fatigue("home", load_row=_load(6, 8, 6, 2), leg=leg)["level"] == "无"   # 14 天 8 场＝重复计数
    # 对手 65 天＝赛程缺：少休不算；自己 >30 天也当缺
    assert fu.fatigue("home", load_row=_load(5, 2, 65, 2), leg=leg)["level"] == "无"
    assert fu.fatigue("home", load_row=_load(40, 2, 5, 2), leg=leg)["level"] == fu.UNKNOWN


def test_midweek_cup_and_rotation_window_count_once():
    leg = _leg(F_rotation="home")
    research = {"schedule": {"home_prev": "国王杯客场2-0"}}
    got = fu.fatigue("home", load_row=_load(4, 2, 4, 2), leg=leg, research=research, anchor="home")
    assert got["signals"] == ["上一场杯赛·轮换窗口"] and got["level"] == "中"
    # 上一场是欧战但已经休了 6 天：不算周中
    far = fu.fatigue("home", load_row=_load(6, 2, 6, 2), leg=_leg(),
                     research={"schedule": {"home_prev": "Champions League away"}})
    assert far["level"] == "无"


def test_absence_only_amplifies_and_only_the_spine_for_the_anchor():
    spine = _leg(S_spine_intact="no")
    assert fu.fatigue("home", load_row=_load(6, 2, 6, 2), leg=spine, anchor="home")["level"] == "无"
    got = fu.fatigue("home", load_row=_load(3, 2, 4, 2), leg=spine, anchor="home")
    assert got["level"] == "高" and got["signals"][-1] == "叠加中轴缺人"
    other = _leg(F_absence_home="yes")              # 锚方只有一般缺阵，不叠加
    assert fu.fatigue("home", load_row=_load(3, 2, 4, 2), leg=other, anchor="home")["level"] == "中"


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


def test_two_step_needs_high_fatigue_and_an_opponent_that_can_grab():
    tired = _load(3, 4, 6, 2)                     # 主队热门：高
    leg = _dog_leg() | {"rubric": {"items": {}}}
    got = fu.two_step({"no": "1"}, leg, load_row=tired, research=None, fav="3")
    assert got["state"] == "yes" and got["short"] == "疲劳两步·高×高"
    weak = _dog_leg(q3a=False, strength="weak") | {"rubric": {"items": {}}}
    assert fu.two_step({"no": "1"}, weak, load_row=tired, research=None, fav="3")["state"] == "partial"
    mid = _load(3, 2, 4, 2)                       # 只有短休：中
    assert fu.two_step({"no": "1"}, leg, load_row=mid, research=None, fav="3")["state"] == "partial"
    fresh = _load(6, 2, 6, 2)
    assert fu.two_step({"no": "1"}, leg, load_row=fresh, research=None, fav="3")["state"] == "no"
    assert fu.two_step({"no": "1"}, leg, load_row=None, research=None, fav="3")["state"] == fu.UNKNOWN
    assert fu.two_step({"no": "1"}, leg, load_row=tired, research=None, fav=None)["state"] is None
    # 客队热门：读客队的疲劳
    away_tired = _load(6, 2, 3, 4)
    leg_home_dog = {"license_questions": {"q3a_opponent_scores": True}, "rubric": {"items": {}},
                    "strength_balance": {"underdog_path": {"side": "home", "exists": True,
                                                           "strength": "real", "routes": ["反击"]}}}
    assert fu.two_step({"no": "1"}, leg_home_dog, load_row=away_tired, research=None,
                       fav="0")["state"] == "yes"
