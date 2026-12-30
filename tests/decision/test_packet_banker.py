# ruff: noqa: E501
"""胆分析表（2026-12-21）：热门价 ≥45% 的场每场一行，格都从现有字段取，缺的写「缺」并点名字段。"""
import json

from typer.testing import CliRunner

from nutmeg.decision import packet_banker as pb
from nutmeg.decision import packet_page as pp
from nutmeg.interfaces.cli import app

from .test_packet_page import ISSUE, _issue

ISSUE_DOC = {"matches": [
    {"match_no": 1, "home_team": "甲", "away_team": "乙"},
    {"match_no": 2, "home_team": "丙", "away_team": "丁"},
    {"match_no": 3, "home_team": "戊", "away_team": "己"}]}


def _leg(home, draw, away, verdict=None, **extra):
    leg = {"fair": {"home": home, "draw": draw, "away": away},
           "anchor_integrity": "pass", "license_questions": {"q5_no_rotation_window": True}}
    if verdict:
        leg["strength_balance"] = {"verdict": verdict}
    return leg | extra


def _packet(final=None):
    rows = [
        {"no": "1", "tier": "B", "k": 2, "n": 5, "default": "3", "flip": "乙·弱 → 1(20)",
         "unknowable": "甲门将", "lineup_at": "12-20 23:30", "lineup_before_close": False,
         "licence": {"licensed": True, "label": "可单"}},
        {"no": "2", "tier": "D", "k": None, "n": None, "default": "丢", "flip": "丁 → 0(30)",
         "licence": {"licensed": False, "label": "不许可（条件缺）", "note": "D 档不许可单"}},
        {"no": "3", "tier": "C", "k": 1, "n": 5, "default": "10", "flip": "戊·真实 → 1(25)",
         "unknowable": "己前锋", "lineup_at": "21:00", "lineup_before_close": True,
         "licence": {"licensed": False, "label": "不许可（1/5）", "note": "C 档不许可单"}},
    ]
    return {"rows": rows, "final": final}


def test_strength_against_price_reads_one_fixed_rule():
    assert pb.strength_read("home_clear", "3", 70) == "一致"
    assert pb.strength_read("home_edge", "3", 52) == "一致"
    assert pb.strength_read("home_edge", "3", 70) == "价强实弱"
    assert pb.strength_read("home_clear", "3", 52) == "价弱实强"
    assert pb.strength_read("even", "0", 61.6) == "价强实弱"
    assert pb.strength_read("home_edge", "0", 50) == "价强实弱"
    assert pb.strength_read(None, "3", 70) is None
    # 热门线 57%（Jun 2026-12-21）：26188 场 14 阿贾克斯 61.6%、研究「客队略强」→ 价强实弱
    assert pb.strength_read("away_edge", "0", 61.6) == "价强实弱"
    assert pb.strength_read("home_clear", "3", 60) == "一致"
    assert pb.strength_read("home_clear", "3", 56.9) == "价弱实强"
    assert pb.strength_read("home_edge", "3", 57.0) == "价强实弱"
    assert pb.strength_read("even", "3", 50) == "价强实弱"


def test_only_favourites_at_45_or_more_get_a_row_and_gaps_are_named():
    legs = {"1": _leg(0.70, 0.18, 0.12, "home_clear"), "2": _leg(0.40, 0.30, 0.30),
            "3": _leg(0.20, 0.25, 0.55)}
    final = {"t3": [{"no": "3", "collapse": False, "combos": {
        "正平": {"strength": "强"}, "正反": {"strength": "弱"}, "平反": {"strength": "中"}}}],
        "t4": [{"no": "1", "verdict": "故事已进价"}, {"no": "3", "verdict": "价格逆着故事走"}]}
    s1 = {"1": {"probs": {"upset": 0.30, "dog_win": 0.12}, "flagged": ["upset"]}}
    rows = pb.rows_of(_packet(final), legs, ISSUE_DOC, s1)
    assert [r["no"] for r in rows] == ["1", "3"]
    one, three = rows
    assert one["cells"]["热门与价·档"] == "主胜 甲 70.0% · B"
    assert one["cells"]["研究强弱 vs 价"] == "一致（研究：主队明显强）"
    assert one["cells"]["能不能单"] == "2/5 · 可单 · 预警 0"
    assert "翻车 30%（过门槛）" in one["cells"]["系统一·崩塌故事"]
    assert "弱方取胜 12%" in one["cells"]["系统一·崩塌故事"]
    assert "t4 故事已进价" in one["cells"]["系统一·崩塌故事"]
    assert one["cells"]["停售前拿不到"] == "甲门将；首发 12-20 23:30 停售后才出"
    assert pb.T3_MISSING in one["missing"] and "正平 / 正反 / 平反 缺" in one["cells"]["翻平还是翻负"]
    assert three["cells"]["研究强弱 vs 价"] == "缺"
    assert "legs-base strength_balance.verdict" in three["missing"]
    assert three["cells"]["能不能单"].startswith("1/5 · C 档不许可单")
    assert three["cells"]["翻平还是翻负"].startswith("正平 强 · 正反 弱 · 平反 中；")
    assert "翻车形式 双 01" not in three["cells"]["翻平还是翻负"]
    assert "系统一类型卡" in three["missing"]


def test_the_md_block_goes_under_the_first_s2_table_and_rerun_replaces_it():
    md = "# t\n\n## §2 胆与票\n\n| 场 | 许可 |\n|---|---|\n| 1 | 可单 |\n\n**规则 a**：x\n\n## §3 桥\n"
    rows = pb.rows_of(_packet(), {"1": _leg(0.70, 0.18, 0.12, "home_clear")}, ISSUE_DOC, {})
    once = pb.md_with_block(md, rows)
    assert once.index("| 1 | 可单 |") < once.index(pb.MD_BEGIN) < once.index("**规则 a**")
    assert pb.md_with_block(once, rows) == once
    assert once.count(pb.MD_BEGIN) == 1 and "## §3 桥" in once
    lead, rest = pb.split_after_table(once.split("## §2 胆与票")[1].split("## §3")[0])
    assert "| 1 | 可单 |" in lead and "**规则 a**" in rest and pb.MD_BEGIN not in lead + rest


def test_the_page_renders_the_table_once_after_the_existing_banker_table(tmp_path):
    root = _issue(tmp_path)
    (root / "zucai" / f"{ISSUE}-legs-base.json").write_text(json.dumps(
        {"legs": {"1": _leg(0.70, 0.18, 0.12, "home_clear"), "2": _leg(0.36, 0.28, 0.36)}}),
        encoding="utf-8")
    page = pp.render(pp.load(root, ISSUE))
    assert page.count('id="banker"') == 1
    s2 = page[page.index('<section id="s2">'):]
    assert s2.index("<table") < s2.index('id="banker"')
    assert "主胜 甲 70.0% · B" in page and 'href="#banker"' in page


def test_cli_prints_md_and_write_fills_sidecar_and_packet_md(tmp_path):
    root = _issue(tmp_path)
    z = root / "zucai"
    (z / f"{ISSUE}-legs-base.json").write_text(json.dumps(
        {"legs": {"1": _leg(0.70, 0.18, 0.12, "home_clear")}}), encoding="utf-8")
    run = CliRunner().invoke(app, ["judgment", "banker", "--issue", ISSUE, "--data-dir", str(root),
                                   "--write"])
    assert run.exit_code == 0, run.output
    assert "| 1 甲-乙 |" in run.output
    side = json.loads((z / f"{ISSUE}-packet.json").read_text(encoding="utf-8"))
    assert [r["no"] for r in side["banker"]["rows"]] == ["1"]
    assert side["rows"][0]["no"] == "1" and "licence" not in side["rows"][0]
    md = (z / f"{ISSUE}-packet.md").read_text(encoding="utf-8")
    assert md.count(pb.MD_BEGIN) == 1
    page = pp.render(pp.load(root, ISSUE))
    assert page.count('id="banker"') == 1 and "banker-table" not in page


def test_fav_combos_cover_every_tier_and_win_over_t3():
    legs = {"1": _leg(0.70, 0.18, 0.12, "home_clear"), "3": _leg(0.20, 0.25, 0.55)}
    final = {"fav_combos": [{"no": "1", "正平": {"strength": "强", "sources": ["x"]},
                             "正反": {"strength": "弱", "sources": ["y"]}, "平反": {"strength": "缺"}}],
             "t3": [{"no": "3", "collapse": False, "combos": {
                 "正平": {"strength": "中", "sources": ["z"]}, "正反": {"strength": "弱", "sources": ["z"]},
                 "平反": {"strength": "弱", "sources": ["z"]}}}]}
    one, three = pb.rows_of(_packet(final), legs, ISSUE_DOC, {})
    assert one["cells"]["翻平还是翻负"].startswith("正平 强 · 正反 弱 · 平反 缺；")
    assert "final.fav_combos" not in one["missing"]
    assert three["cells"]["翻平还是翻负"].startswith("正平 中 · 正反 弱 · 平反 弱；")
    assert pb.combos_check_lines({**_packet(final)}, legs, "26189") == []
    assert pb.combos_check_lines({**_packet(final)}, legs, "26188") == []
    lines = pb.combos_check_lines(_packet({"t3": []}), legs, "26189")
    assert lines == ["final.fav_combos 缺场 1（热门 ≥45%，正平 / 正反 / 平反三格强弱）",
                     "final.fav_combos 缺场 3（热门 ≥45%，正平 / 正反 / 平反三格强弱）"]
    bad = {"fav_combos": [{"no": "1", "正平": {"strength": "很强"}, "正反": {"strength": "中"},
                           "平反": {"strength": "缺"}}]}
    got = pb.combos_check_lines(_packet(bad), {"1": legs["1"]}, "26189")
    assert got == ["final.fav_combos 场 1 正平.strength 只能是 强/中/弱/缺",
                   "final.fav_combos 场 1 正反 要写依据来源 sources"]


def test_the_lineup_time_is_written_once():
    legs = {"1": _leg(0.70, 0.18, 0.12, "home_clear"), "3": _leg(0.20, 0.25, 0.55)}
    packet = _packet()
    packet["rows"][0]["unknowable"] = "曼联中卫组合；首发 23:30 在停售后"
    packet["rows"][2]["unknowable"] = "无（首发约 21:00，停售前可见）"
    one, three = pb.rows_of(packet, legs, ISSUE_DOC, {})
    assert one["cells"]["停售前拿不到"] == "曼联中卫组合；首发 12-20 23:30 停售后才出"
    assert three["cells"]["停售前拿不到"] == "无（首发约 21:00，停售前可见）"


def test_packet_check_warns_on_missing_three_cells_without_changing_the_exit_code(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import judgment

    calls = []
    monkeypatch.setattr(pb, "combos_check_lines", lambda packet, legs, issue: calls.append(issue) or ["final.fav_combos 缺场 1（x）"])
    out = []
    monkeypatch.setattr(judgment._cli.typer, "echo", lambda text="": out.append(text))
    judgment._fav_combos_warning(tmp_path, "26189", None)
    assert calls == ["26189"] and out == ["⚠ final.fav_combos 缺场 1（x）（只报不拦）"]


def test_the_collapse_cell_reads_collapse_teams_first_and_falls_back_to_t3():
    legs = {"1": _leg(0.70, 0.18, 0.12, "home_clear"), "3": _leg(0.20, 0.25, 0.55)}
    final = {"t3": [{"no": "3", "collapse": False}],
             "t4": [{"no": "1", "verdict": "故事已进价",
                     "collapse_teams": [{"team": "乙", "side": "客", "verdict": "故事已进价"}]},
                    {"no": "3", "verdict": "无故事", "collapse_teams": []}]}
    one, three = pb.rows_of(_packet(final), legs, ISSUE_DOC, {})
    assert one["cells"]["系统一·崩塌故事"].endswith("被说崩塌：乙（客）·故事已进价")
    assert pb.T3_MISSING not in one["missing"]
    assert three["cells"]["系统一·崩塌故事"].endswith("无被说崩塌的队（t4）")
    old = {"t3": [{"no": "3", "collapse": True, "collapse_buy": "1"}],
           "t4": [{"no": "1", "verdict": "故事已进价"}, {"no": "3", "verdict": "故事未进价"}]}
    one, three = pb.rows_of(_packet(old), legs, ISSUE_DOC, {})
    assert one["cells"]["系统一·崩塌故事"].endswith("t3 缺；t4 故事已进价")
    assert three["cells"]["系统一·崩塌故事"].endswith("t3 有崩塌故事（买入候选 1）；t4 故事未进价")


def test_issues_before_26189_have_no_table_no_link_and_no_write(tmp_path):
    root = _issue(tmp_path)
    z = root / "zucai"
    (z / f"{ISSUE}-legs-base.json").write_text(json.dumps(
        {"legs": {"1": _leg(0.70, 0.18, 0.12, "home_clear")}}), encoding="utf-8")
    view = pp.load(root, ISSUE)
    old = pp.render({**view, "issue": "26188"})
    assert 'id="banker"' not in old and "胆分析" not in old
    assert 'id="banker"' in pp.render({**view, "issue": "26189"})
    for path in z.glob(f"{ISSUE}-*"):
        path.rename(z / path.name.replace(ISSUE, "26188"))
    before = (z / "26188-packet.json").read_bytes()
    args = ["judgment", "banker", "--issue", "26188", "--data-dir", str(root)]
    run = CliRunner().invoke(app, [*args, "--write"])
    assert run.exit_code == 1 and "旧期不写" in run.output
    assert (z / "26188-packet.json").read_bytes() == before
    assert CliRunner().invoke(app, args).exit_code == 0


def test_a_card_priced_below_45_reads_missing_not_zero_percent():
    """26190 场 7、10：出卡时热门不到 45%，换价后过线；卡里的 0 是「当时不算这一类」。"""
    def text(**probs):
        miss = []
        return pb._s1_text({"probs": {"dog_win": 0.28, **probs}}, miss), miss

    got, miss = text(upset=0.0, mild_miss=0.0)
    assert got == f"翻车 缺（{pb.CARD_BELOW}）；弱方取胜 28%" and miss == [f"类型卡 probs.upset / mild_miss（{pb.CARD_BELOW}）"]
    assert text(upset=0.0)[0] == "翻车 缺；弱方取胜 28%"           # 旧卡没有 mild_miss：原因不明，不写原因
    assert text(upset=0.0, mild_miss=0.53) == ("小热门不胜 53%；弱方取胜 28%", [])
    assert text(upset=0.38, mild_miss=0.0) == ("翻车 38%；弱方取胜 28%", [])
