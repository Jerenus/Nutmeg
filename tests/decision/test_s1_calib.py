"""岭回归 + 日分组交叉验证：噪声里收缩到 0，真效应样本多了恢复出来。"""
import numpy as np

from nutmeg.decision import s1_calib as sc
from nutmeg.decision import s1_situations as ss


def _synth(n, beta, noise, seed):
    rng = np.random.default_rng(seed)
    X = (rng.random((n, len(beta))) < 0.3).astype(float)
    y = X @ np.array(beta) + rng.normal(0, noise, n)
    days = [f"2026-10-{1 + i % 28:02d}" for i in range(n)]
    return X, y, days


def test_ridge_recovers_signal_with_many_rows():
    X, y, days = _synth(4000, [0.05, 0.0, -0.03], 0.1, 1)
    res = sc.fit_arrays(X, y, days, ["a", "b", "c"], boot=50)
    assert abs(res["beta"]["a"] - 0.05) < 0.01
    assert abs(res["beta"]["c"] + 0.03) < 0.01
    assert res["oof_vs_market"]["delta"] < 0
    lo, hi = res["beta_ci"]["a"]
    assert lo < res["beta"]["a"] < hi


def test_pure_noise_shrinks_to_zero():
    X, y, days = _synth(300, [0.0, 0.0, 0.0], 0.45, 2)
    res = sc.fit_arrays(X, y, days, ["a", "b", "c"], boot=50)
    assert max(abs(b) for b in res["beta"].values()) < 0.03
    assert res["lam"] >= 100


def test_more_rows_less_shrinkage():
    small = sc.fit_arrays(*_synth(200, [0.06, 0, 0], 0.4, 3), ["a", "b", "c"], boot=20)
    big = sc.fit_arrays(*_synth(6000, [0.06, 0, 0], 0.4, 3), ["a", "b", "c"], boot=20)
    assert abs(big["beta"]["a"] - 0.06) < abs(small["beta"]["a"] - 0.06)


def test_infinite_lambda_is_intercept_only():
    X, y, _ = _synth(100, [0.1, 0, 0], 0.1, 4)
    b0, beta = sc.ridge(X, y, sc.GRID[-1])
    assert np.allclose(beta, 0) and abs(b0 - y.mean()) < 1e-12


def _view(**kw):
    row = {"key": "k", "date": "2026-11-01", "kickoff": "2026-11-01T20:00:00+08:00",
           "price_read_time": {"fair": {"3": 0.6, "1": 0.25, "0": 0.15}},
           "price_closing": {"fair": {"3": 0.62, "1": 0.24, "0": 0.14},
                             "src": "closing_odds.sharp"},
           "research": {"prospective": True, "anchor_integrity": "fail"},
           "result": {"face": "1", "ft": [0, 0], "ht": [0, 0]}}
    row.update(kw)
    return ss.view_from_sample(row)


def test_targets_on_a_view():
    v = _view()
    got = {t.id: (t.y(v), t.base(v)) for t in sc.TARGETS}
    assert got["fav_win"][0] == 0.0 and got["draw"][0] == 1.0
    assert got["stalemate"][0] == 1.0 and got["cagey"][0] == 1.0 and got["rout"][0] == 0.0
    assert abs(got["clv_fav"][0] - 0.02) < 1e-9 and got["clv_fav"][1] == 0.0
    assert 0 < got["stalemate"][1] < 1
    assert got["fav_win"][1] == v.fair_c["3"]


def test_clv_needs_read_time_price():
    v = _view(price_read_time=None, price_sporttery={"fair": {"3": 0.6, "1": 0.25, "0": 0.15}})
    assert {t.id: t.y(v) for t in sc.TARGETS}["clv_fav"] is None


FT = {"3": [1, 0], "1": [1, 1], "0": [0, 2]}


def test_fit_and_predict_shapes():
    views = []
    for d in range(40):
        for k in range(5):
            face = ["3", "1", "0"][(d + k) % 3]
            views.append(_view(key=f"{d}-{k}", date=f"2026-10-{1 + d % 28:02d}",
                               kickoff=f"2026-10-{1 + d % 28:02d}T20:00:00+08:00",
                               result={"face": face, "ft": FT[face]}))
    model = sc.fit(views, cutoff="2026-12-01", fingerprint="x", boot=10)
    assert model["targets"]["fav_win"]["n"] == 200
    pred = sc.predict(model, views[0])
    fw = pred["predictions"]["fav_win"]
    assert abs(fw["adj"] - (fw["calib"] + fw["situ"])) < 1e-3
    assert 0.01 <= fw["p"] <= 0.99
    assert "anchor_fail" in pred["on"]
    assert "p" not in pred["predictions"]["clv_fav"]


def test_cutoff_excludes_later_and_non_prospective():
    a = _view(key="a", date="2026-12-05", kickoff="2026-12-05T20:00:00+08:00")
    b = _view(key="b", research={"prospective": False})
    assert sc.training_rows([a, b], sc.TARGETS[0], cutoff="2026-12-01") == []


def test_no_clear_gain_falls_back_to_market():
    rng = np.random.default_rng(9)
    X = (rng.random((300, 2)) < 0.3).astype(float)
    y = 0.004 + rng.normal(0, 0.4, 300)          # 常数偏差小到分不出来
    res = sc.fit_arrays(X, y, [f"d{i % 30}" for i in range(300)], ["a", "b"], boot=10)
    assert res["mode"] == "market" and res["b0"] == 0.0
    assert res["b0_fit"] != 0.0                  # 拟合值照记


def test_clear_constant_bias_is_kept():
    rng = np.random.default_rng(10)
    X = (rng.random((3000, 2)) < 0.3).astype(float)
    y = 0.08 + rng.normal(0, 0.4, 3000)
    res = sc.fit_arrays(X, y, [f"d{i % 60}" for i in range(3000)], ["a", "b"], boot=10)
    assert res["mode"] == "intercept" and abs(res["b0"] - 0.08) < 0.03


# ---- 选模式的门（Jun 2026-12-15「收紧门槛」）----

def _oof(lo, hi):
    return {"delta": (lo + hi) / 2, "ci": [lo, hi], "rel_pct": 0.0, "rel_ci": [lo, hi]}


def test_gate_needs_the_whole_interval_below_market():
    assert sc.GATE == "ci95"
    assert sc.gate_passes(_oof(-0.002, -0.0001))
    assert not sc.gate_passes(_oof(-0.002, 0.0))          # 上界碰到 0 不算
    assert not sc.gate_passes(_oof(-0.002, 0.0005))       # 均值好、区间含 0：旧门可能放行，新门不放
    assert not sc.gate_passes(None) and not sc.gate_passes({})
    assert sc.select_mode(3000.0, _oof(-0.002, -0.0001)) == "situations"
    assert sc.select_mode(1e9, _oof(-0.002, -0.0001)) == "intercept"
    assert sc.select_mode(3000.0, _oof(-0.002, 0.0005)) == "market"


def test_fit_arrays_uses_the_gate_and_records_it():
    rng = np.random.default_rng(10)
    X = (rng.random((3000, 2)) < 0.3).astype(float)
    y = 0.08 + rng.normal(0, 0.4, 3000)
    res = sc.fit_arrays(X, y, [f"d{i % 60}" for i in range(3000)], ["a", "b"], boot=10)
    assert res["gate"] == sc.GATE
    assert res["mode"] == sc.select_mode(res["lam"], res["oof_vs_market"])
    assert res["oof_vs_market"]["ci"][1] < 0


def _old_target(mode, lo, hi, lam=3000.0):
    return {"mode": mode, "lam": lam, "b0": 0.03 if mode != "market" else 0.0,
            "beta": {"a": -0.01 if mode == "situations" else 0.0, "b": 0.0},
            "b0_fit": 0.03, "beta_fit": {"a": -0.01, "b": 0.002},
            "oof_vs_market": _oof(lo, hi)}


def test_regate_turns_off_an_old_gate_correction_without_the_interval():
    m = sc.regate(_old_target("situations", -0.002, 0.0005))
    assert m["mode"] == "market" and m["mode_fit"] == "situations" and m["gate"] == sc.GATE
    assert m["b0"] == 0.0 and set(m["beta"].values()) == {0.0}
    assert m["b0_fit"] == 0.03                              # 拟合值照记


def test_regate_keeps_a_correction_that_passes_and_matches_a_refit():
    kept = sc.regate(_old_target("situations", -0.002, -0.0001))
    assert kept["mode"] == "situations" and "mode_fit" not in kept
    assert kept["beta"] == {"a": -0.01, "b": 0.002}
    opened = sc.regate(_old_target("market", -0.002, -0.0001, lam=1e9))
    assert opened["mode"] == "intercept" and opened["b0"] == 0.03 and opened["mode_fit"] == "market"
    assert sc.regate({"skipped": "n=3"}) == {"skipped": "n=3"}


def _views(n):
    views = []
    for i in range(n):
        d = i // 5
        face = ["3", "1", "0"][i % 3]
        views.append(_view(key=f"{d}-{i}", date=f"2026-10-{1 + d % 28:02d}",
                           kickoff=f"2026-10-{1 + d % 28:02d}T20:00:00+08:00",
                           result={"face": face, "ft": FT[face]}))
    return views


def test_predict_applies_the_current_gate_to_a_stored_model():
    views = _views(200)
    model = sc.fit(views, cutoff="2026-12-01", fingerprint="x", boot=10)
    t = model["targets"]["fav_win"]
    t.update(mode="situations", b0=0.05, beta={f: 0.0 for f in t["beta"]},
             oof_vs_market=_oof(-0.001, 0.002))
    t.pop("gate", None)
    pred = sc.predict(model, views[0])["predictions"]["fav_win"]
    assert pred["mode"] == "market" and pred["adj"] == 0.0 and pred["mode_fit"] == "situations"
