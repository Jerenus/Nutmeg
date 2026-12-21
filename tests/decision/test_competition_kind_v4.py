# ruff: noqa: E501  （对照表一行一条）
"""标签 v4：赛事类型认法修正（2026-12-21 Jun「修（交 worker）」）。

三件事：① 改了哪些名字（体彩与 titan007 两套名单里核出的 46 个，逐个钉住）；② v3 认法原样保留、
翻车两步的「上一场是不是欧战 / 杯赛」仍按 v3；③ F27（已登记，钉 v3/h1）与 F28 的计数和读数在
新旧认法下逐场相同——用真实的 `situations`（不打桩），新旧各算一遍比。
"""
from __future__ import annotations

from functools import partial

import pytest

from nutmeg.decision import fatigue_upset as fu
from nutmeg.decision import match_prospective as mp
from nutmeg.decision import s1_situations as ss
from nutmeg.decision.s1_hot import CORE, buckets

# (赛事名, v3 认法, v4 认法)
CHANGED = (
    ("世预赛", "league", "national"),
    ("欧预赛", "league", "national"),
    ("球会友谊", "national", "league"),
    ("英锦赛", "league", "cup"),
    ("欧洲冠军联赛", "league", "continental"),
    ("世俱杯", "cup", "continental"),
    ("世青杯", "cup", "national"),
    ("奥运男足", "league", "national"),
    ("欧洲国家联赛", "league", "national"),
    ("美金杯", "cup", "national"),
    ("奥运女足", "league", "national"),
    ("欧青U21", "league", "national"),
    ("美公开赛", "league", "cup"),
    ("金杯赛", "cup", "national"),
    ("美冠杯", "cup", "continental"),
    ("欧青U21外", "league", "national"),
    ("欧锦预", "league", "national"),
    ("澳足总", "league", "cup"),
    ("欧锦赛", "league", "national"),
    ("世杯女", "cup", "national"),
    ("欧超杯", "cup", "continental"),
    ("亚洲冠军精英联赛", "league", "continental"),
    ("女欧国杯", "cup", "national"),
    ("东南锦", "league", "national"),
    ("东亚杯", "cup", "national"),
    ("女亚杯", "cup", "national"),
    ("欧洲协会联赛", "league", "continental"),
    ("阿夏赛", "league", "national"),
    ("东亚女足", "league", "national"),
    ("洲际杯", "cup", "national"),
    ("英足总", "league", "cup"),
    ("联合会杯", "cup", "national"),
    ("麒麟杯", "cup", "national"),
    ("中国杯", "cup", "national"),
    ("英社盾", "league", "cup"),
    ("英社区盾", "league", "cup"),
    ("加拿冠", "league", "cup"),
    ("南美超杯", "cup", "continental"),
    ("FIFA系列赛", "league", "national"),
    ("世俱洲际杯", "cup", "continental"),
    ("欧　冠", "league", "continental"),
    ("解放杯", "cup", "continental"),
    ("亚洲冠军乙级联赛", "league", "continental"),
    ("欧洲超级杯", "cup", "continental"),
    ("中北美国联", "league", "national"),
    ("社区盾", "league", "cup"),
)
KIND_LABELS = ("cup", "continental", "national")


@pytest.mark.parametrize(("name", "old", "new"), CHANGED)
def test_changed_names(name, old, new):
    assert ss.competition_kind(name, rules="v3") == old
    assert ss.competition_kind(name) == new


@pytest.mark.parametrize(("name", "kind"), [
    ("英超", "league"), ("西甲", "league"), ("欧冠", "continental"), ("欧罗巴", "continental"),
    ("亚冠", "continental"), ("亚冠杯", "continental"), ("解放者杯", "continental"),
    ("南美杯", "continental"), ("欧国联", "national"), ("国际赛", "national"),
    ("世界杯预选赛", "national"), ("世界杯", "national"), ("亚洲杯", "national"),
    ("友谊赛", "national"), ("英足总杯", "cup"), ("德国杯", "cup"), ("英联赛杯", "cup"),
    ("UEFA Nations League", "national"), ("Copa Libertadores", "continental"),
    ("Premier League", "league"), ("Champions League", "continental"),
])
def test_names_that_were_right_stay_right(name, kind):
    assert ss.competition_kind(name, rules="v3") == ss.competition_kind(name) == kind


def test_v3_rules_kept_and_previous_match_kind_stays_v3():
    assert ss.VIEW_VERSION == "v4"
    assert ss.KIND_RULES["v1"] is ss.KIND_RULES["v2"] is ss.KIND_RULES["v3"]
    # 翻车两步读「上一场」时钉 v3：金杯赛仍认杯赛（→ 轮换窗口信号），球会友谊仍认国家队
    assert fu.PREV_KIND_RULES == "v3"
    assert fu.prev_kind("金杯赛") == "cup" and ss.competition_kind("金杯赛") == "national"
    assert fu.prev_kind("世俱杯 客场 1-0") == "cup"
    assert fu.prev_kind("球会友谊") == "national"


def _row(key, day, comp, prev, *, fav_p=0.70, rest=3, face="3"):
    """主队热门，上一场是 `prev`（旧写法一句 + 新写法结构化两路都给）。14 天只 2 场：短休时疲劳到不到
    「高」只看上一场是不是欧战 / 杯赛——这正是钉 v3 要守住的那一步。"""
    o = (1 - fav_p) / 2
    research = {
        "prospective": True, "anchor_integrity": "fail", "hole": {"rel": "fav"},
        "market_read": "agree", "nondirectional_flags": [], "upset_label": "real",
        "license_questions": {"q1_spine": True, "q4_no_context_flag": False,
                              "q5_no_rotation_window": True},
        "rubric": {"F_rotation": {"answer": "none"}, "S_spine_intact": {"answer": "yes"},
                   "F_absence_home": {"answer": "no"}, "F_absence_away": {"answer": "yes"},
                   "S_crash_candidate": {"answer": "yes"}},
        "underdog_path_side": "away", "underdog_path_exists": True,
        "underdog_routes": ["反击打身后"], "upset_label_src": "underdog_path.strength",
        "schedule": {"home_last": f"{prev} 客场 1-0", "away_last": "联赛主场 2-2",
                     "home_prev": {"date": "x", "competition": prev, "rest_days": rest,
                                   "source": "https://x ｜ 原句"}},
    }
    return {"key": key, "date": day, "kickoff": f"{day}T20:00:00+08:00", "competition": comp,
            "price_read_time": {"fair": {"3": fav_p, "1": o, "0": o}},
            "load": {"home": {"rest_days": rest, "matches_14d": 2, "next_days": 3,
                              "long_break": False},
                     "away": {"rest_days": 7, "matches_14d": 2, "next_days": 7,
                              "long_break": False}},
            "research": research, "result": {"face": face, "ft": [1, 0], "ht": [0, 0]}}


def _views():
    names = [c[0] for c in CHANGED] + ["英超", "国际赛", "欧冠"]
    out = []
    for i, comp in enumerate(names):
        prev = names[(i * 7 + 3) % len(names)]
        for j, (fav_p, rest, day) in enumerate(((0.70, 3, "2026-12-23"), (0.60, 6, "2027-03-25"),
                                                 (0.50, 2, "2027-03-28"))):
            out.append(ss.view_from_sample(_row(f"m{i:02d}{j}", day, comp, prev, fav_p=fav_p,
                                                rest=rest, face="301"[(i + j) % 3])))
    return out


def _everything(views):
    sits = {v.key: ss.situations(v) for v in views}
    f27 = mp.f27_rows(views)
    f28 = mp.f28_rows(views)
    return sits, f27, f28, mp.f27_reading(f27, n_min=10, looks=1), mp.excess(f28)


def test_f27_and_f28_identical_per_match_under_old_and_new_kinds(monkeypatch):
    views = _views()
    sits_new, f27_new, f28_new, read27_new, read28_new = _everything(views)
    monkeypatch.setattr(ss, "competition_kind", partial(ss.competition_kind, rules="v3"))
    sits_old, f27_old, f28_old, read27_old, read28_old = _everything(views)

    # 新认法确实生效了：三条赛事标签有场变了
    moved = [k for k in sits_new if any(sits_new[k][f] != sits_old[k][f] for f in KIND_LABELS)]
    assert len(moved) > 30
    # 除了这三条，所有标签逐场相同；核心警示四条与分组逐场相同
    for k in sits_new:
        assert {f: x for f, x in sits_new[k].items() if f not in KIND_LABELS} == \
               {f: x for f, x in sits_old[k].items() if f not in KIND_LABELS}, k
        assert all(sits_new[k][f] == sits_old[k][f] for f in CORE)
        assert buckets(sits_new[k]) == buckets(sits_old[k])
    # 夹具真的走到了核心警示（不是全缺）
    assert {buckets(s)[0] for s in sits_new.values()} - {"core_na"}
    # F27 / F28：同一批场、同一分组、同一读数
    assert f27_new == f27_old and len(f27_new) > 0
    assert f28_new == f28_old and len(f28_new) > 0
    assert read27_new == read27_old and read28_new == read28_old


def test_fixture_would_catch_an_unpinned_previous_match_kind(monkeypatch):
    """反证夹具有牙：翻车两步的「上一场」若跟着换成 v4，F27 的分组就会变——上面的逐场相同
    不是因为夹具碰不到这一步。"""
    views = _views()
    pinned = mp.f27_rows(views)
    monkeypatch.setattr(fu, "PREV_KIND_RULES", "v4")
    assert mp.f27_rows(views) != pinned
