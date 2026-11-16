"""线程页 /agent（类 Super-agent S3）：一线程一卡、时间线按需读；只读（不桥内核、不落账），
读不出只进 errors、接口不 500；导航顶栏与手机「更多」都有入口。"""
import hashlib
from datetime import datetime

from fastapi.testclient import TestClient

from nutmeg.agent import events
from nutmeg.decision.bj_time import BJ
from nutmeg.interfaces.decision_web import create_decision_app

NOW = datetime(2026, 11, 17, 15, 0, tzinfo=BJ)


def _client(data):
    (data / "jczq").mkdir(parents=True, exist_ok=True)
    web = create_decision_app(output_dir=data / "jczq", data_dir=data, launchctl=lambda: "")
    web.state.now = lambda: NOW
    return TestClient(web)


def _tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_agent_page_cards_and_timeline(tmp_path):
    c = _client(tmp_path)
    page = c.get("/agent")
    assert page.status_code == 200 and "agent.js" in page.text
    assert "/static/decision/agent.css?v=" in page.text and 'id="cards"' in page.text
    body = c.get("/api/agent").json()
    assert body["now"].startswith("2026-11-17T15:00") and body["errors"] == []
    cards = body["cards"]
    assert {"inbox", "ops", "wallet:2026-11", "jczq:2026-11-17"} <= {x["thread"] for x in cards}
    wallet = next(x for x in cards if x["thread"] == "wallet:2026-11")
    assert [s["name"] for s in wallet["steps"]] == ["止损余量", "余额快照", "对账", "泳道"]
    events.append(tmp_path, "zucai.prep", "zucai:26166", {"slot": "morning"}, source="t")
    body = c.get("/api/agent/timeline/zucai:26166").json()
    assert body["thread"] == "zucai:26166" and body["errors"] == []
    assert [e["topic"] for e in body["events"]] == ["zucai.prep"]
    assert body["events"][0]["payload"] == {"slot": "morning"}


def test_timeline_keeps_the_latest_events_oldest_first(tmp_path):
    c = _client(tmp_path)
    for i in range(3):
        events.append(tmp_path, "zucai.prep", "zucai:26166", {"slot": str(i)}, source="t")
    body = c.get("/api/agent/timeline/zucai:26166?limit=2").json()
    assert [e["payload"]["slot"] for e in body["events"]] == ["1", "2"]
    assert len(c.get("/api/agent/timeline/zucai:26166?limit=0").json()["events"]) == 1
    assert c.get("/api/agent/timeline/zucai:00000").json()["events"] == []


def test_agent_api_reads_only(tmp_path):
    c = _client(tmp_path)
    before = _tree(tmp_path)
    assert c.get("/api/agent").status_code == 200
    assert c.get("/api/agent/timeline/ops").json()["events"] == []
    assert _tree(tmp_path) == before and not events.db_path(tmp_path).exists()


def test_a_broken_brief_is_reported_not_500(tmp_path, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("坏了")

    monkeypatch.setattr("nutmeg.agent.cards.brief", boom)
    monkeypatch.setattr("nutmeg.agent.events.thread_events", boom)
    c = _client(tmp_path)
    body = c.get("/api/agent").json()
    assert body["cards"] == [] and "坏了" in body["errors"][0]
    body = c.get("/api/agent/timeline/ops").json()
    assert body["events"] == [] and "坏了" in body["errors"][0]


def test_nav_links_to_the_thread_page(tmp_path):
    c = _client(tmp_path)
    page = c.get("/agent").text
    assert '<a href="/agent" aria-current="page">线程</a>' in page
    more = page[page.index('class="nm-more"'):]
    assert '<summary aria-current="page">' in more and '<a href="/agent" aria-current' in more
    other = c.get("/inbox").text
    top = other[:other.index('class="nm-tabbar"')]
    assert top.index('href="/lab"') < top.index('<a href="/agent">线程</a>')
    menu = other[other.index('class="nm-more-menu"'):]
    assert menu.index('href="/lab"') < menu.index('<a href="/agent">线程</a>')
    assert '<summary aria-current' not in other
    assert c.get("/static/decision/agent.js").status_code == 200
    assert c.get("/static/decision/agent.css").status_code == 200
