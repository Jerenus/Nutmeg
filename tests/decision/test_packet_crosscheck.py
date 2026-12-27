"""分析包的两样对号（Jun 2026-12-24 同意，26190 起）：队名（研究文件、旁车、正文卡标题对当期对阵）与
两份价（旁车 market 对 legs-base fair）。只提醒；旧期一行不多。"""
import json

import pytest

from nutmeg.decision import packet_crosscheck as pc

NEW, OLD = "26190", "26189"
ALIAS = {"西班牙人": "T-esp", "西班人": "T-esp", "狼队": "T-wol", "伍尔弗": "T-wol",
         "切尔西": "T-che", "阿森纳": "T-ars"}


@pytest.mark.parametrize("text, home, away, want", [
    ("足彩26190-05 奥格斯堡 vs 帕德博恩（德甲第14轮）", "奥格斯", "帕德博", "ok"),
    ("巴萨-社会（西甲）", "巴萨", "社会", "ok"),
    ("5 马斯特(MVV Maastricht) vs 奥斯", "马斯特", "奥斯", "ok"),
    ("狼队-西班牙人", "伍尔弗", "西班人", "ok"),
    ("社会-巴萨", "巴萨", "社会", "swapped"),
    ("切尔西 vs 阿森纳", "伍尔弗", "西班人", "wrong"),
    ("某队 vs 另队", "伍尔弗", "西班人", "unknown"),
    ("没有对阵", "伍尔弗", "西班人", "unknown")])
def test_match_state(text, home, away, want):
    assert pc.match_state(text, home, away, ALIAS.get) == want


def _data(tmp_path, issue=NEW):
    zdir = tmp_path / "zucai"
    zdir.mkdir(exist_ok=True)
    pairs = {1: ("巴萨", "社会"), 2: ("伍尔弗", "西班人")}
    (zdir / f"{issue}-issue.json").write_text(json.dumps({
        "sale_deadline": "2026-12-29T22:00:00+08:00", "matches": [
            {"match_no": n, "home_team": h, "away_team": a}
            for n, (h, a) in pairs.items()]}), "utf-8")
    for no, name in ((1, "社会-巴萨"), (2, "狼队 vs 西班牙人")):
        (zdir / f"{issue}-research-m{no}.json").write_text(
            json.dumps({"name": name}), "utf-8")
    (zdir / f"{issue}-packet.md").write_text(
        "<details id=\"m1\"><summary><b>1 巴萨-社会</b>｜西甲</summary>\n"
        "<details id=\"m2\"><summary><b>2 切尔西-阿森纳</b>｜英超</summary>\n", "utf-8")
    return tmp_path


def test_team_names_of_research_rows_and_cards_are_checked(tmp_path):
    root = _data(tmp_path)
    packet = {"rows": [{"no": "1", "match": "巴萨-社会"}, {"no": "2"}]}
    lines = pc.team_lines(root, NEW, packet, resolve=ALIAS.get)
    assert len(lines) == 3
    assert "场 1" in lines[0] and "26190-research-m1.json" in lines[0] and "主客反了" in lines[0]
    assert "场 2" in lines[1] and "正文逐场卡标题" in lines[1] and "对不上" in lines[1]
    assert "场 2 没写 match" in lines[2]
    _data(tmp_path, OLD)
    assert pc.team_lines(root, OLD, packet, resolve=ALIAS.get) == []


def _legs(home, draw, away):
    return {"1": {"fair": {"home": home, "draw": draw, "away": away}}}


def test_two_prices_warn_on_a_different_favourite_or_a_five_point_gap():
    packet = {"rows": [{"no": "1", "market": {"3": 38.0, "1": 25.0, "0": 37.0}}]}
    assert pc.price_lines(packet, NEW, _legs(0.39, 0.25, 0.36)) == []
    (line,) = pc.price_lines(packet, NEW, _legs(0.36, 0.25, 0.39))
    assert "热门不同（主胜 / 客胜）" in line and "百分点——" not in line
    (line,) = pc.price_lines(packet, NEW, _legs(0.43, 0.25, 0.32))
    assert "差 5.0 个百分点" in line and "热门不同" not in line
    assert pc.price_lines(packet, NEW, _legs(0.429, 0.25, 0.321)) == []
    assert pc.price_lines(packet, OLD, _legs(0.10, 0.25, 0.65)) == []
    assert pc.price_lines({"rows": [{"no": "1", "market": None}]}, NEW, _legs(0.4, 0.3, 0.3)) == []


def test_packet_check_prints_the_reminders_without_changing_its_exit_code(tmp_path):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    root = _data(tmp_path)
    (root / "zucai" / f"{NEW}-packet.json").write_text(json.dumps({"rows": [
        {"no": "1", "match": "巴萨-社会", "market": {"3": 38.0, "1": 25.0, "0": 37.0}}]}), "utf-8")
    args = ["judgment", "packet-check", "--issue", NEW, "--data-dir", str(root)]
    (root / "zucai" / f"{NEW}-legs-base.json").write_text(
        json.dumps({"legs": _legs(0.38, 0.25, 0.37)}), "utf-8")
    calm = CliRunner().invoke(app, args)
    assert "两份价" not in calm.output and "主客反了" in calm.output
    (root / "zucai" / f"{NEW}-legs-base.json").write_text(
        json.dumps({"legs": _legs(0.30, 0.25, 0.45)}), "utf-8")
    run = CliRunner().invoke(app, args)
    assert "两份价 场 1" in run.output and run.exit_code == calm.exit_code
