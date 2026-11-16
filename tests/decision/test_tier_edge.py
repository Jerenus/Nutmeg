"""边线场：系统 P 落在档位线 ±2pp 内，或换成偏差修正去水后会换档。只展示。"""
from nutmeg.decision.tier_edge import corrected, edge_lines, tier_of


def _leg(home, draw, away, name="甲-乙"):
    return {"name": name, "fair": {"home": home, "draw": draw, "away": away}}


def test_tier_of_uses_the_packet_lines():
    tiers = [tier_of(p) for p in (0.80, 0.799, 0.65, 0.57, 0.45, 0.449)]
    assert tiers == ["A", "B", "B", "b", "C", "D"]


def test_corrected_keeps_draw_and_lifts_the_favourite():
    fair = {"home": 0.789, "draw": 0.141, "away": 0.070}
    out = corrected(fair)
    assert out["draw"] == fair["draw"]
    assert out["home"] > fair["home"] and abs(sum(out.values()) - 1) < 1e-9


def test_edge_lines_flag_near_line_and_tier_flips_only():
    legs = {
        "4": _leg(0.789, 0.141, 0.070, "西班牙-格鲁吉亚"),     # A 线下方 1.1pp
        "5": _leg(0.720, 0.180, 0.100),                        # 离线远、修正后不换档
        "9": _leg(0.300, 0.250, 0.450, "丙-丁"),               # 客胜恰在 C 线上
    }
    lines = edge_lines(legs)
    assert len(lines) == 2
    assert lines[0].startswith("场 4 西班牙-格鲁吉亚：主胜 78.9%（B 档，离 A 线 80% 差 1.1pp）")
    assert "修正口径" in lines[0] and "→ A 档" in lines[0]
    assert lines[1].startswith("场 9 丙-丁：客胜 45.0%")
    assert edge_lines({"5": legs["5"]}) == []


def test_cli_tier_edges_reads_legs_base(tmp_path):
    import json

    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    zdir = tmp_path / "zucai"
    zdir.mkdir()
    legs = {"4": _leg(0.789, 0.141, 0.070, "西班牙-格鲁吉亚·3"), "5": _leg(0.72, 0.18, 0.10)}
    (zdir / "26999-legs-base.json").write_text(json.dumps({"legs": legs}, ensure_ascii=False),
                                               encoding="utf-8")
    r = CliRunner().invoke(app, ["judgment", "tier-edges", "--issue", "26999",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "边线场 26999：1 场" in r.output, r.output
    assert "场 4 西班牙-格鲁吉亚：主胜 78.9%" in r.output
    r = CliRunner().invoke(app, ["judgment", "tier-edges", "--issue", "26000",
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 1 and "没有 legs-base" in r.output
