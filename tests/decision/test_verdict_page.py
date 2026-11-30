import json
from datetime import datetime
from zoneinfo import ZoneInfo

from nutmeg.decision.verdict_page import write_verdict

BJ = ZoneInfo("Asia/Shanghai")
DAY = "2026-09-27"


def _write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def test_verdict_page_puts_overridden_signals_first_and_logs_the_edition(tmp_path):
    from nutmeg.decision.overrides import record_override

    day_dir = tmp_path / "jczq" / "daily" / DAY
    prior = {"home": 0.454, "draw": 0.23, "away": 0.316}
    _write(day_dir / "jczq-legs-base.json", {"legs": {"周日003": {
        "match_id": "m3", "name": "格拉夫-登博思", "kickoff_bj": f"{DAY}T20:30:00+08:00",
        "fair": prior}}})
    _write(day_dir / "reads.json", [{"match_id": "m3", "prior": prior, "belief": prior,
                                     "judgment_tier": "deep_research",
                                     "note": "[周日003|格拉夫-登博思|deep_research] x"}])
    _write(day_dir / "research-周日003.json", {
        "name": "格拉夫-登博思", "confidence": 2, "summary": "主队垫底",
        "stance": {"face": "3", "structure": "double", "cover": "0",
                   "tilt": {"shift": {"3": -5, "1": 0, "0": 5}, "expires_if": "x", "evidence": [
                       {"tier": "state", "kind": "form_state", "pp": 2, "source": "s",
                        "captured_at": f"{DAY}T08:00:00+08:00"}]}},
        "strength_balance": {"verdict": "even", "underdog_path": {"strength": "real"}}})
    record_override(day_dir / "research-周日003.json", tilt=None, note="公开信息已定价",
                    at=f"{DAY}T07:40:00+08:00", judge="claude", prior=prior)

    path = write_verdict(day=DAY, data_dir=tmp_path,
                         now=datetime(2026, 9, 27, 12, 30, tzinfo=BJ))

    html = path.read_text(encoding="utf-8")
    assert "需要你裁决" in html and "公开信息已定价" in html
    assert html.index("需要你裁决") < html.index("竞彩逐场")
    assert "主版" in html and "研究原判" in html
    assert "账房：" in html and "足彩初稿" not in html             # 无在售期 → 不画足彩块
    [log] = (day_dir / "verdict-log.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(log)["overrides"] == 1


def test_edition_follows_the_clock(tmp_path):
    (tmp_path / "jczq" / "daily" / DAY).mkdir(parents=True)
    path = write_verdict(day=DAY, data_dir=tmp_path, now=datetime(2026, 9, 27, 18, 45, tzinfo=BJ))
    assert "晚版" in path.read_text(encoding="utf-8")


def test_verdict_page_shows_the_zucai_draft_for_the_issue_on_sale(tmp_path):
    from tests.decision.test_day_brief import _board

    (tmp_path / "jczq" / "daily" / DAY).mkdir(parents=True)
    _write(tmp_path / "zucai" / "26132-issue.json",
           {"issue_id": "26132", "sale_deadline": f"{DAY}T21:00:00+08:00"})
    _board(tmp_path)
    path = write_verdict(day=DAY, data_dir=tmp_path,
                         now=datetime(2026, 9, 27, 12, 30, tzinfo=BJ))
    html = path.read_text(encoding="utf-8")
    assert "足彩初稿 · 26132" in html and "初稿" in html and "刹车档" in html
    assert "已登记的票与审票" in html and "J1" in html and "⛔否决" in html
    assert "账房：本月净" in html


def test_judgment_ledger_lists_the_current_primary_experiments():
    """判断力账本列现役主指标：F14b（表态 vs 市场）、F10（热门带）、F9（有害监测）。"""
    from nutmeg.decision.rsi_status import primary_of

    status = ["F9     inconclusive  n= 219/60", "F10    survived  n= 193/150",
              "F11    falsified     n= 101/80", "F14b   registered    n=  85/120",
              "F14    falsified     n= 77/77", "R1     registered"]
    lines = primary_of(status)
    assert [line.split()[0] for line in lines] == ["F9", "F10", "F14b"]


def test_ledger_totals_count_zucai_only_overrides_on_days_without_a_jczq_ledger(tmp_path):
    """改判账的日子只从竞彩目录的 overrides.jsonl 数：足彩独有场的改判落在
    zucai/overrides.jsonl，截止日当天竞彩没人改判就整行不进总计
    （2026-11-19 生产：26136 两行、26164 一行）。"""
    from nutmeg.decision.overrides import record_override
    from nutmeg.decision.verdict_page import _ledger_totals

    prior = {"home": 0.36, "draw": 0.28, "away": 0.36}
    zdir = tmp_path / "zucai"
    _write(zdir / "26136-issue.json", {"issue_id": "26136",
                                       "sale_deadline": "2026-10-09 20:30", "matches": []})
    _write(zdir / "26136-store-ids.json", {
        "1": {"match_no": 1, "match_id": "z-1", "name": "甲-乙", "fair": prior}})
    _write(zdir / "26136-reads.json", [
        {"match_id": "z-1", "belief": {"home": 0.34, "draw": 0.30, "away": 0.36}}])
    _write(zdir / "official-results.json", {"26136": "1"})
    _write(zdir / "26136-research-m1.json", {"name": "甲-乙", "confidence": 2,
                                             "stance": {"face": "0", "structure": "double"}})
    record_override(zdir / "26136-research-m1.json", tilt=None, note="已定价",
                    at="2026-10-08T22:24:00+08:00", judge="claude", prior=prior,
                    reason="priced_in")
    assert not (tmp_path / "jczq").exists()

    totals = _ledger_totals(tmp_path)
    assert totals["scored"] == 1 and totals["days"] == 1
    assert totals["by_reason"]["priced_in"]["scored"] == 1


def test_verdict_page_reads_experiments_from_the_data_dir_it_was_given(tmp_path, monkeypatch):
    """2026-11-23：判决页取「判断力账本」时调的是不带 --data-dir 的 `rsi status`，
    于是总在当前目录的 .nutmeg-data 打开并初始化内核——对着沙盒出页也会碰主树的生产库。"""
    cwd = tmp_path / "somewhere-else"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    data = tmp_path / "sandbox"
    _write(data / "jczq" / "daily" / DAY / "jczq-legs-base.json", {"legs": {}})
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    result = CliRunner().invoke(app, ["research", "verdict", "--day", DAY, "--data-dir", str(data)])
    assert result.exit_code == 0, result.output
    assert not (cwd / ".nutmeg-data").exists()


def test_verdict_page_shows_the_goal_distribution_as_display_only(tmp_path):
    """进球分布（2026-11-20）：有板面才画；说明里的抽水从当日八档赔率现算。"""
    day_dir = tmp_path / "jczq" / "daily" / DAY
    fair = {"home": 0.56, "draw": 0.24, "away": 0.20}
    odds = ["22.00", "7.70", "3.85", "3.30", "4.20", "6.90", "13.00", "21.00"]
    row = {"matchStatus": "Selling", "businessDate": DAY, "matchNumStr": "周日003",
           "matchDate": DAY, "matchTime": "20:30:00", "homeTeamAbbName": "格拉夫",
           "awayTeamAbbName": "登博思", "had": {"h": "1.62", "d": "3.76", "a": "3.90"},
           "ttg": {f"s{k}": v for k, v in enumerate(odds)}, "poolList": []}
    other = {**row, "matchNumStr": "周日004", "homeTeamAbbName": "甲", "awayTeamAbbName": "乙"}
    _write(day_dir / "sporttery_markets.json",
           {"matchInfoList": [{"businessDate": DAY, "subMatchList": [row, other]}]})
    _write(day_dir / "jczq-legs-base.json", {"legs": {"周日003": {
        "match_id": "m3", "name": "格拉夫-登博思", "kickoff_bj": f"{DAY}T20:30:00+08:00",
        "fair": fair}}})

    html = write_verdict(day=DAY, data_dir=tmp_path,
                         now=datetime(2026, 9, 27, 12, 30, tzinfo=BJ)).read_text(encoding="utf-8")

    section = html.split("<h2>进球分布</h2>")[1].split("<h2>")[0]
    assert "市场隐含，只展示" in section and "抽水约 25%" in section
    assert "周日003 格拉夫-登博思" in section and "体彩盘口" in section
    assert "无市场 fair" in section                               # 周日004 不在 legs-base：不伪造
    assert html.index("竞彩判断腿组合") < html.index("<h2>进球分布</h2>") < html.index("判断力账本")


def test_verdict_page_without_a_board_has_no_goal_section(tmp_path):
    (tmp_path / "jczq" / "daily" / DAY).mkdir(parents=True)
    path = write_verdict(day=DAY, data_dir=tmp_path, now=datetime(2026, 9, 27, 12, 30, tzinfo=BJ))
    assert "<h2>进球分布</h2>" not in path.read_text(encoding="utf-8")
