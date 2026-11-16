from typer.testing import CliRunner

from nutmeg.agent import events
from nutmeg.interfaces.cli import app


def test_topics_card_brief_timeline_sync(tmp_path):
    r = CliRunner().invoke(app, ["agent", "topics"])
    assert r.exit_code == 0 and "factcheck.done" in r.output
    r = CliRunner().invoke(app, ["agent", "card", "inbox", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and r.output.startswith("inbox｜待签提案")
    r = CliRunner().invoke(app, ["agent", "card", "zucai:00000", "--data-dir", str(tmp_path)])
    assert r.exit_code == 1 and "没有这条线程" in r.output
    r = CliRunner().invoke(app, ["agent", "brief", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "wallet:" in r.output
    r = CliRunner().invoke(app, ["agent", "timeline", "zucai:26166", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "还没有这条线程的事件" in r.output
    events.append(tmp_path, "zucai.prep", "zucai:26166", {"slot": "morning"}, source="t")
    r = CliRunner().invoke(app, ["agent", "timeline", "zucai:26166", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "zucai.prep" in r.output
    r = CliRunner().invoke(app, ["agent", "sync", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "新转入 0 条" in r.output
