"""风格台账：联赛 × 月，五类比赛类型实际 vs 隐含（t0 原口径）。"""
from nutmeg.decision import s1_situations as ss
from nutmeg.decision import s1_style as st


def _v(ft, comp="Serie A", day="2026-11-02", fair=None):
    fair = fair or {"3": 0.5, "1": 0.27, "0": 0.23}
    face = "3" if ft[0] > ft[1] else "1" if ft[0] == ft[1] else "0"
    row = {"key": f"{comp}{day}{ft}", "date": day, "kickoff": f"{day}T20:00:00+08:00",
           "competition": comp, "price_read_time": {"fair": fair},
           "result": {"face": face, "ft": ft}}
    return ss.view_from_sample(row)


def test_ledger_counts_and_rates():
    views = [_v([0, 0]), _v([1, 1]), _v([4, 2]), _v([3, 0]), _v([2, 1], comp="La Liga")]
    rows = {(r["competition"], r["month"]): r for r in st.ledger(views)}
    a = rows[("Serie A", "2026-11")]
    assert a["n"] == 4
    assert a["actual"]["stalemate"] == 0.5      # 0:0、1:1
    assert a["actual"]["shootout"] == 0.25      # 4:2
    assert a["actual"]["rout"] == 0.25          # 3:0
    assert a["draw_rate"] == 0.5 and a["goals"] == 2.75
    assert 0 < a["implied"]["stalemate"] < 1
    assert rows[("La Liga", "2026-11")]["n"] == 1


def test_upset_only_counts_hot_favourites():
    hot = {"3": 0.7, "1": 0.18, "0": 0.12}
    rows = st.ledger([_v([0, 1], fair=hot), _v([0, 1])])
    r = rows[0]
    assert r["hot_n"] == 1 and r["actual"]["upset"] == 1.0


def test_render_marks_small_cells():
    md = st.render(st.ledger([_v([0, 0])]), min_n=10)
    assert "只列" in md and "Serie A" in md
