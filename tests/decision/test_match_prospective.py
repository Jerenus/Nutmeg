"""F27 / F28 按场计的前瞻实验（2026-12-21 Jun「登记」）：认法、看点、进度与窗口。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from nutmeg.decision import match_prospective as mp
from nutmeg.decision import s1_situations
from nutmeg.decision.rsi_prereg import load_registry_doc, require_external_first
from nutmeg.decision.s1_situations import MatchView, corrected

_REG = Path(__file__).resolve().parents[2] / "experiments" / "registry"


def _view(key, day, *, fav_p=0.70, face="3", prospective=True, comp="英超", lit=0, na=False):
    rest = (1 - fav_p) / 2
    fair = {"3": fav_p, "1": rest, "0": rest}
    research = {"prospective": prospective, "_lit": lit, "_na": na}
    return MatchView(key=key, day=day, kickoff=f"{day}T20:00:00+08:00", fair=fair,
                     fair_c=corrected(fair), price_src="read_time", competition=comp,
                     load_fav=None, load_dog=None, research=research, face=face)


@pytest.fixture(autouse=True)
def fake_situations(monkeypatch):
    """核心警示由测试直接给：亮 `_lit` 条，`_na` 时其余记缺。"""
    real = s1_situations.situations

    def fake(v):
        s = real(v)
        lit, na = v.research.get("_lit", 0), v.research.get("_na", False)
        for i, f in enumerate(("fatigue_two_step", "hole_gate3", "anchor_fail", "warn2")):
            s[f] = True if i < lit else (None if na else False)
        return s
    monkeypatch.setattr(s1_situations, "situations", fake)


def test_f27_rows_scope_start_and_groups():
    views = [
        _view("a", "2026-12-21", lit=3),                    # 登记日当天：不计
        _view("b", "2026-12-22", lit=3),
        _view("c", "2026-12-22", lit=3, fav_p=0.55),        # 不到 57%：不计
        _view("d", "2026-12-23", lit=2, na=True),           # 缺且没到 3 条 → 缺，不进主组
        _view("e", "2026-12-23", lit=3, prospective=False),  # 研究晚于开球：不计
        _view("f", "2026-12-24", lit=3, face=None),         # 没赛果：不计
        _view("g", "2026-12-24", lit=1),
    ]
    rows = mp.f27_rows(views)
    assert [(r["key"], r["group"]) for r in rows] == [("b", "core3"), ("d", "core_na"),
                                                      ("g", "core1")]
    assert rows[0]["market"] == pytest.approx(corrected({"3": .7, "1": .15, "0": .15})["3"])


def test_f27_progress_before_first_look_and_cut_at_look():
    win = {"date_from": "2026-12-22", "n_min": 75, "date_to": "2027-09-30"}
    fal = {"n_min": 75, "looks": 3}
    few = [_view(f"m{i:03d}", "2026-12-22", lit=3) for i in range(24)]
    g, note = mp.grade_f27(few, window=win, falsifier=fal, today="2027-01-10")
    assert g is None and "24/25" in note and "不显示开出数" in note
    many = [_view(f"m{i:03d}", f"2027-01-{1 + i // 10:02d}", lit=3, face="3" if i % 2 else "1")
            for i in range(31)] + [_view("z0", "2027-01-01", lit=0)]
    g, note = mp.grade_f27(many, window=win, falsifier=fal, today="2027-02-01")
    assert g.n_cum == 25 and len(g.selected_keys) == 25 and "第 1 看" in note
    assert g.selected_keys == tuple(f"m{i:03d}" for i in range(25))
    # 同一批数据再算一次：同一个输入指纹（内核据此沿用已有 grade）
    again, _ = mp.grade_f27(many, window=win, falsifier=fal, today="2027-02-02")
    assert again.inputs_hash == g.inputs_hash


def test_f27_expired_without_first_look_writes_grade():
    win = {"date_from": "2026-12-22", "n_min": 75, "date_to": "2027-09-30"}
    views = [_view(f"m{i}", "2027-01-05", lit=3) for i in range(5)]
    g, _ = mp.grade_f27(views, window=win, falsifier={"n_min": 75, "looks": 3},
                        today="2027-10-01")
    assert g is not None and g.n_cum == 5


def test_excess_reading_is_actual_minus_market_per100():
    rows = [{"won": 1, "market": 0.6}, {"won": 0, "market": 0.6}]
    r = mp.excess(rows)
    assert r["metric_pp"] == pytest.approx(-10.0)
    half = 1.959964 * (2 * 0.24) ** 0.5 / 2 * 100
    assert (r["ci_low_pp"], r["ci_high_pp"]) == pytest.approx((-10 - half, -10 + half))


def test_f28_window_national_and_read_once_after_results():
    win = load_registry_doc(_REG / "F28.json")["window"]
    fal = {"n_min": 25}
    views = [_view("n1", "2027-03-25", comp="国际赛", fav_p=0.50),
             _view("n2", "2027-03-31", comp="世界杯预选赛"),
             _view("x1", "2027-03-25", comp="英超"),               # 不是国家队
             _view("x2", "2027-04-02", comp="国际赛"),             # 窗口外
             _view("x3", "2027-03-25", comp="国际赛", fav_p=0.40)]  # 不到 45%
    assert [r["key"] for r in mp.f28_rows(views)] == ["n1", "n2"]
    g, note = mp.grade_f28(views, window=win, falsifier=fal, today="2027-03-31")
    assert g is None and "窗口结束前" in note
    pending = views + [_view("n3", "2027-03-28", comp="国际赛", face=None)]
    g, note = mp.grade_f28(pending, window=win, falsifier=fal, today="2027-04-02")
    assert g is None and "赛果没齐" in note
    g, _ = mp.grade_f28(pending, window=win, falsifier=fal, today="2027-05-01")
    assert g.n_cum == 2 and set(g.selected_keys) == {"n1", "n2"}


def test_label_version_pinned(monkeypatch):
    monkeypatch.setattr(s1_situations, "VIEW_VERSION", "v4")
    with pytest.raises(ValueError, match="rsi amend"):
        mp.f27_rows([])


def test_registry_docs_match_module_constants():
    for exp, const in (("F27", mp.F27), ("F28", mp.F28)):
        doc = load_registry_doc(_REG / f"{exp}.json")
        require_external_first(doc)          # 展示道、要研究才能算：不要外部样本
        w, f = doc["window"], doc["falsifier"]
        assert w["date_from"] == const["date_from"] and w["date_to"] == const["date_to"]
        assert w["n_min"] == f["n_min"] == const["n_min"]
        assert set(doc["exits"].values()) == {"none"}
        assert "登记" in doc["authorization"]["choice"]
    f27 = json.loads((_REG / "F27.json").read_text("utf-8"))
    assert f27["falsifier"]["looks"] == mp.F27["looks"] == 3
    assert mp.look_points(75, 3) == [25, 50, 75]
