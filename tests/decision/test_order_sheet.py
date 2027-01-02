import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import order_sheet
from nutmeg.decision.betslip import BetslipError
from nutmeg.interfaces.cli import app

PLAN = [
    {"channel": "renjiu", "faces": "1:3 2:31 3:3 6:310 7:31 9:310 10:31 11:0 12:310"},
    {"channel": "shengfucai", "faces": "3 3 3 10 3 3 10 31 310 3 0 30 10 31"},
    {"channel": "jinqiucai", "faces": "23 01 12 12 3 12 01 12"},
    {"channel": "banquanchang", "faces": "31 3 | 3 3 | 31 31 | 31 31 | 3 3 | 10 0"},
]
N_MATCHES = {"renjiu": 14, "shengfucai": 14, "jinqiucai": 4, "banquanchang": 6}


def _plan(tmp_path: Path, rows: list[dict] = PLAN) -> Path:
    def pairs(channel: str) -> list[list[str]]:
        return [[f"主{i}", f"客{i}"] for i in range(1, N_MATCHES.get(channel, 14) + 1)]

    full = [{"issue": "27002", "matches": pairs(r["channel"]), **r} for r in rows]
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(full, ensure_ascii=False), encoding="utf-8")
    return path


def _dark(section: str) -> list[str]:
    """页里每个表格行涂黑了哪些格（按行，跳过表头）。"""
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", section.split("<tbody>")[1].split("</tbody>")[0])
    return ["".join(re.findall(r'<b class="on">([^<]+)</b>', row)) for row in rows]


def test_notes_and_stake_are_computed_from_the_faces(tmp_path: Path):
    sheets = order_sheet.load_sheets(_plan(tmp_path), tmp_path)
    assert [(s.notes, s.stake) for s in sheets] == [(216, 432), (192, 384), (128, 256), (64, 128)]
    doubled = order_sheet.load_sheets(_plan(tmp_path, [{**PLAN[0], "multiplier": 2}]), tmp_path)
    assert (doubled[0].notes, doubled[0].stake) == (216, 864)


def test_darkened_cells_are_exactly_the_input(tmp_path: Path):
    sheets = order_sheet.load_sheets(_plan(tmp_path), tmp_path)
    page = order_sheet.render_html(sheets, footer="17:45 出最终版")
    renjiu, sfc, jqc, bqc = re.findall(r"<section .*?</section>", page)
    assert _dark(renjiu) == ["3", "31", "3", "", "", "310", "31", "", "310", "31", "0", "310",
                             "", ""]
    assert _dark(sfc) == PLAN[1]["faces"].split()
    assert _dark(jqc) == ["23+", "01", "12", "12", "3+", "12", "01", "12"]
    assert _dark(bqc) == [f for f in PLAN[3]["faces"].split() if f != "|"]
    assert "2 3+,01,12,12,3+,12,01,12" in jqc
    assert "3,31,3,#,#,310,31,#,310,31,0,310,#,#" in renjiu
    assert page.count("暂定版，17:45 出最终版") == 4
    assert "<b>4</b> 单" in bqc and "<b>1200</b> 元" in bqc


def test_summary_gets_its_own_page_after_a_14_row_table(tmp_path: Path):
    sheets = order_sheet.load_sheets(_plan(tmp_path, PLAN[:2]), tmp_path)
    sections = re.findall(r"<section .*?</section>", order_sheet.render_html(sheets, stage="final"))
    assert len(sections) == 3 and "<b>816</b> 元" in sections[-1] and "最终版" in sections[-1]


@pytest.mark.parametrize(("row", "message"), [
    ({**PLAN[0], "faces": "1:3 2:3 3:3 4:3 5:3 6:3 7:3 8:3"}, "恰好 9 场"),
    ({**PLAN[0], "faces": PLAN[0]["faces"] + " 13:3"}, "恰好 9 场"),
    ({**PLAN[0], "faces": PLAN[0]["faces"] + " 12:3"}, "不认"),
    ({**PLAN[0], "faces": PLAN[0]["faces"].replace("12:310", "15:310")}, "不认"),
    ({**PLAN[1], "faces": "3 3 3"}, "14 个"),
    ({**PLAN[2], "faces": "23 01 12 12 3 12"}, "8 格"),
    ({**PLAN[3], "faces": "31 3 3 3 31 31 31 31 3 3"}, "12 格"),
    ({**PLAN[2], "matches": [["主", "客"]]}, "4 场对阵"),
    ({**PLAN[0], "price": 430}, "price 对不上"),
    ({**PLAN[0], "channel": "jczq"}, "出图只管"),
])
def test_bad_rows_are_rejected(tmp_path: Path, row: dict, message: str):
    with pytest.raises(BetslipError, match=message):
        order_sheet.load_sheets(_plan(tmp_path, [row]), tmp_path)


def test_cli_writes_only_under_out_and_reads_names_from_issue_data(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(order_sheet, "find_chrome", lambda: None)
    data, out = tmp_path / "data", tmp_path / "out"
    (data / "zucai").mkdir(parents=True)
    (data / "zucai" / "27002-issue.json").write_text(json.dumps({
        "issue_id": "27002", "sale_deadline": "2027-01-02 22:30",
        "matches": [{"match_no": i, "home_team": f"甲{i}", "away_team": f"乙{i}"}
                    for i in range(1, 15)]}), encoding="utf-8")
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps([{**PLAN[0], "issue": "27002"}]), encoding="utf-8")
    before = sorted(data.rglob("*"))
    got = CliRunner().invoke(app, ["betslip", "order-sheet", "--plan", str(plan), "--out",
                                   str(out), "--data-dir", str(data)])
    # 没有无头浏览器：只出 HTML、明说、退出码 1
    assert got.exit_code == 1, got.output
    assert "只出了 HTML" in got.output and "216 注 × 1 倍 = ¥432" in got.output
    assert sorted(data.rglob("*")) == before
    page = (out / "27002-order-draft.html").read_text("utf-8")
    assert "甲12" in page and "停售时间：1 月 2 日 22:30" in page


def test_a_tagged_rerender_keeps_the_earlier_files(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(order_sheet, "find_chrome", lambda: None)
    sheets = order_sheet.load_sheets(_plan(tmp_path), tmp_path)
    first, _ = order_sheet.write_outputs(sheets, tmp_path / "out")
    second, _ = order_sheet.write_outputs(sheets, tmp_path / "out", tag="v2")
    assert second[0].name == "27002-order-draft-v2.html" and first[0].exists()
    with pytest.raises(BetslipError, match="v2"):
        order_sheet.write_outputs(sheets, tmp_path / "out", tag="p-1")
