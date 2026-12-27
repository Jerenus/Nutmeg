"""总台 `/`（类 Super-agent 完整改造 W3，2026-11-19；前身是 S3 的线程页 /agent）：
「等你」置顶、一线程一卡带下一步、一个输入框；读接口只读、读不出只进 errors；
说一句只记 human.message，派发只走 `agent/dispatch.py`（先预览，开关开着才能真派）。"""
import hashlib
import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from nutmeg.agent import cards, events
from nutmeg.decision.bj_time import BJ
from nutmeg.interfaces.decision_web import create_decision_app

NOW = datetime(2026, 11, 17, 15, 0, tzinfo=BJ)


def _client(data, **kwargs):
    (data / "jczq").mkdir(parents=True, exist_ok=True)
    web = create_decision_app(output_dir=data / "jczq", data_dir=data, launchctl=lambda: "",
                              **kwargs)
    web.state.now = lambda: NOW
    return TestClient(web) if not kwargs else TestClient(web, client=("192.0.2.2", 50000))


def _tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def _issue(root, issue="26999", deadline="2026-11-17 22:00"):
    z = root / "zucai"
    z.mkdir(parents=True, exist_ok=True)
    matches = [{"match_no": i, "home_team": f"H{i}", "away_team": f"A{i}",
                "kickoff_bj": "2026-11-18 03:45"} for i in range(1, 15)]
    (z / f"{issue}-issue.json").write_text(json.dumps(
        {"issue_id": issue, "sale_deadline": deadline, "matches": matches}), encoding="utf-8")


def _slow(root, *classes):
    (root / "agent").mkdir(parents=True, exist_ok=True)
    (root / "agent" / "slow.json").write_text(
        json.dumps({"mode": "on", "classes": list(classes)}), encoding="utf-8")


# ── 页面与读接口 ─────────────────────────────────────────────────────────────

def test_desk_is_the_home_page_and_the_thread_page_redirects_to_it(tmp_path):
    c = _client(tmp_path)
    page = c.get("/")
    assert page.status_code == 200 and "<h1>总台</h1>" in page.text
    for needle in ('id="say-text"', 'id="waiting"', 'id="cards"', 'id="desk-fresh"',
                   'id="desk-router"', "/static/decision/desk.js?v=",
                   "/static/decision/desk.css?v=", "/static/decision/agent.css?v="):
        assert needle in page.text
    moved = c.get("/agent", follow_redirects=False)
    assert moved.status_code == 307 and moved.headers["location"] == "/"
    assert c.get("/static/decision/desk.js").status_code == 200
    assert c.get("/static/decision/desk.css").status_code == 200


def test_api_agent_cards_and_timeline(tmp_path):
    c = _client(tmp_path)
    body = c.get("/api/agent").json()
    assert body["now"].startswith("2026-11-17T15:00") and body["errors"] == []
    found = body["cards"]
    assert {"inbox", "ops", "wallet:2026-11", "jczq:2026-11-17"} <= {x["thread"] for x in found}
    wallet = next(x for x in found if x["thread"] == "wallet:2026-11")
    assert [s["name"] for s in wallet["steps"]] == ["止损余量", "余额快照", "对账", "泳道"]
    events.append(tmp_path, "zucai.prep", "zucai:26166", {"slot": "morning"}, source="t")
    body = c.get("/api/agent/timeline/zucai:26166").json()
    assert body["thread"] == "zucai:26166" and body["errors"] == []
    assert [e["topic"] for e in body["events"]] == ["zucai.prep"]
    assert body["events"][0]["payload"] == {"slot": "morning"}


def test_waiting_rows_come_first_by_deadline_and_every_card_gets_a_next_step(tmp_path,
                                                                             monkeypatch):
    """「等你」：所有卡的 ⏳ 行，还没到的截止在前（升序、带剩余时间），已过的其次，没有截止的最后。
    卡的种类不写死：W1 新增的 slips / exps / arena:<日> 照通用结构渲染，不认识的只是没有跳转。"""
    monkeypatch.setattr(cards, "brief", lambda data_dir, now: [
        cards.Card("inbox", "待签提案", "待签", [("待签", False, "2 条")], ["P-1 某提案（3 天）"]),
        cards.Card("zucai:26167", "足彩 26167", "停售", [], ["Jun：出票或登记不买"],
                   "2026-11-19 22:00"),
        cards.Card("zucai:26166", "足彩 26166", "停售", [],
                   ["复核锚方反证：m6", "Jun：出票或登记不买"],
                   "2026-11-17 22:00"),
        cards.Card("zucai:26165", "足彩 26165", "复盘", [], ["写复盘 §5"], "2026-11-16 22:00"),
        cards.Card("jczq:2026-11-17", "竞彩 2026-11-17", "判决页", [], []),
        cards.Card("wallet:2026-11", "钱包 2026-11", "余额快照", [], []),
        cards.Card("ops", "运维", "正常", [], []),
        cards.Card("slips", "实票", "待结", [], []),
        cards.Card("exps", "实验", "在跑", [], []),
        cards.Card("arena:2026-11-17", "竞赛 2026-11-17", "冻结", [], []),
        cards.Card("新种类:x", "没见过的线程", "某步", [], ["要你看一眼"]),
    ])
    body = _client(tmp_path).get("/api/agent").json()
    assert body["errors"] == []
    waiting = body["waiting"]
    assert [(w["thread"], w["text"]) for w in waiting] == [
        ("zucai:26166", "复核锚方反证：m6"), ("zucai:26166", "Jun：出票或登记不买"),
        ("zucai:26167", "Jun：出票或登记不买"), ("zucai:26165", "写复盘 §5"),
        ("inbox", "P-1 某提案（3 天）"), ("新种类:x", "要你看一眼")]
    assert waiting[0]["left"] == "剩 7 小时" and waiting[2]["left"] == "剩 2 天 7 小时"
    assert waiting[3]["left"] is None and waiting[4]["left"] is None     # 已过截止 / 没有截止
    assert waiting[0]["href"] == "/issue/26166" and waiting[4]["href"] == "/inbox"
    by = {x["thread"]: x for x in body["cards"]}
    assert (by["zucai:26166"]["href"], by["jczq:2026-11-17"]["href"]) == (
        "/issue/26166", "/jczq/2026-11-17")
    assert (by["inbox"]["href"], by["wallet:2026-11"]["href"], by["ops"]["href"]) == (
        "/inbox", "/ledger/2026-11", "/runs")
    assert (by["slips"]["href"], by["exps"]["href"]) == ("/ledger", "/lab")
    assert by["arena:2026-11-17"]["href"] is None and by["新种类:x"]["href"] is None
    # 白名单派发只挂在还没停售的足彩期卡上
    assert [a["verb"] for a in by["zucai:26166"]["actions"]] == [
        "research-run", "refresh", "fact-check"]
    assert by["zucai:26165"]["actions"] == [] and by["inbox"]["actions"] == []
    assert body["dispatch_on"] is False


def test_read_apis_only_read(tmp_path):
    _issue(tmp_path)
    c = _client(tmp_path)
    before = _tree(tmp_path)
    assert c.get("/").status_code == 200
    assert c.get("/api/agent").status_code == 200
    assert c.get("/api/agent/timeline/ops").json()["events"] == []
    assert c.get("/api/agent/say").json()["messages"] == []
    assert c.get("/api/agent/dispatch?verb=research-run&thread=zucai:26999").json()["ok"] is True
    assert _tree(tmp_path) == before and not events.db_path(tmp_path).exists()


def test_a_broken_brief_is_reported_not_500(tmp_path, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("坏了")

    monkeypatch.setattr("nutmeg.agent.cards.brief", boom)
    monkeypatch.setattr("nutmeg.agent.events.thread_events", boom)
    monkeypatch.setattr("nutmeg.agent.events.recent", boom)
    c = _client(tmp_path)
    body = c.get("/api/agent").json()
    assert body["cards"] == [] and body["waiting"] == [] and "坏了" in body["errors"][0]
    body = c.get("/api/agent/timeline/ops").json()
    assert body["events"] == [] and "坏了" in body["errors"][0]
    body = c.get("/api/agent/say").json()
    assert body["messages"] == [] and "坏了" in body["errors"][0]


def _beat(root, at=None, *, raw=None):
    (root / "agent").mkdir(parents=True, exist_ok=True)
    (root / "agent" / "heartbeat.json").write_text(
        json.dumps({"at": at, "pid": 1}) if raw is None else raw, encoding="utf-8")


def test_router_state_is_read_from_the_heartbeat_with_the_watchdog_threshold(tmp_path):
    """「路由没在跑时不会开工」不再是一句固定提示：读心跳，三种状态照实说。
    新鲜的阈值就是看门狗判停跳的那个常量，不另起一个数。"""
    from nutmeg.agent.watchdog import HEARTBEAT_STALE

    c = _client(tmp_path)
    before = _tree(tmp_path)
    none = c.get("/api/agent").json()["router"]
    assert (none["state"], none["at"]) == ("down", None)
    assert "没有心跳" in none["text"] and "派发了也不会开工" in none["text"]
    assert _tree(tmp_path) == before                           # 读状态不写任何东西

    edge = NOW - HEARTBEAT_STALE
    _beat(tmp_path, edge.isoformat(timespec="seconds"))
    live = c.get("/api/agent").json()["router"]
    assert (live["state"], live["at"]) == ("running", edge.isoformat(timespec="seconds"))
    assert "路由在跑" in live["text"] and edge.strftime("%m-%d %H:%M") in live["text"]
    assert "不会开工" not in live["text"]

    late = edge - timedelta(seconds=1)
    _beat(tmp_path, late.isoformat(timespec="seconds"))
    stale = c.get("/api/agent").json()["router"]
    assert (stale["state"], stale["at"]) == ("down", late.isoformat(timespec="seconds"))
    assert late.strftime("%m-%d %H:%M") in stale["text"] and "派发了也不会开工" in stale["text"]

    for broken in ("坏的", '{"at": "不是时刻"}', '{"pid": 1}', "[]"):
        _beat(tmp_path, raw=broken)
        body = c.get("/api/agent").json()
        assert body["router"]["state"] == "unknown" and "读不到" in body["router"]["text"]
        assert body["errors"] == []                           # 卡照出，状态自己说读不到


def test_dispatch_tells_the_router_state_instead_of_a_fixed_hint(tmp_path):
    _issue(tmp_path)
    _slow(tmp_path, "dispatch")
    c = _client(tmp_path)
    preview = c.get("/api/agent/dispatch?verb=research-run&thread=zucai:26999").json()
    assert preview["router"]["state"] == "down" and "不会开工" not in preview["note"]
    sent = c.post("/action/dispatch", json={"verb": "research-run", "thread": "zucai:26999"}).json()
    assert sent["ok"] is True and sent["router"]["state"] == "down"
    assert "请求已记" in sent["note"] and "派发了也不会开工" in sent["note"]
    _beat(tmp_path, NOW.isoformat(timespec="seconds"))
    again = c.post("/action/dispatch",
                   json={"verb": "research-run", "thread": "zucai:26999"}).json()
    assert again["router"]["state"] == "running"
    assert "路由在跑" in again["note"] and "不会开工" not in again["note"]


# ── 说一句 ───────────────────────────────────────────────────────────────────

def test_say_records_the_same_human_message_as_the_cli(tmp_path):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app as cli

    c = _client(tmp_path / "web")
    got = c.post("/action/say", json={"text": "  26166 要不要补研究？  "})
    assert got.status_code == 200
    body = got.json()
    assert body["ok"] is True and body["auto"] is False
    assert body["note"] == "已记下。自动分诊还没开，不会自动回复。"
    (web,) = events.recent(tmp_path / "web", "human.message")
    assert body["seq"] == web.sequence and web.payload["text"] == "26166 要不要补研究？"
    done = CliRunner().invoke(cli, ["agent", "say", "--text", "26166 要不要补研究？",
                                    "--channel", "web", "--data-dir", str(tmp_path / "cli")])
    assert done.exit_code == 0, done.output
    (cli_row,) = events.recent(tmp_path / "cli", "human.message")
    # 与 `nutmeg agent say --channel web` 记下的是同一种事件：线程、来源、payload 逐键相同
    assert (web.thread, web.source, web.payload) == (cli_row.thread, cli_row.source,
                                                     cli_row.payload)


def test_say_tells_the_truth_about_triage_and_lists_outcomes(tmp_path):
    _slow(tmp_path, "human")
    c = _client(tmp_path)
    body = c.post("/action/say", json={"text": "帮我把 26166 刷新一下"}).json()
    assert body["auto"] is True and body["note"] == "已转分诊，约 1 分钟后回到这里看。"
    events.append(tmp_path, "human.message", "chat",
                  {"text": "<b>电报里说的</b>", "channel": "telegram", "who": "jun@telegram",
                   "obj": ""}, source="say:telegram")
    events.append(tmp_path, "triage.done", "chat",
                  {"seq": body["seq"], "kind": "reply", "reply": "已转路由，稍后看总台"},
                  source="triage")
    log = c.get("/api/agent/say").json()
    assert (log["auto"], log["used"], log["cap"]) == (True, 1, 40)     # 只数网页说的
    assert [m["channel"] for m in log["messages"]] == ["telegram", "web"]      # 新的在前
    first = log["messages"][0]
    assert first["text"] == "<b>电报里说的</b>" and first["outcome"] is None
    assert log["messages"][1]["outcome"]["reply"] == "已转路由，稍后看总台"
    assert log["messages"][1]["at"].startswith("20")


def test_say_refuses_empty_text_and_stops_at_the_daily_cap(tmp_path, monkeypatch):
    monkeypatch.setattr("nutmeg.decision.asks.DAILY_CAP", 2)
    c = _client(tmp_path)
    for bad in ({}, {"text": "   "}, {"text": 5}):
        got = c.post("/action/say", json=bad)
        assert got.status_code == 400 and got.json()["ok"] is False
    assert events.recent(tmp_path, "human.message") == []
    assert c.post("/action/say", json={"text": "一"}).status_code == 200
    assert c.post("/action/say", json={"text": "x" * 5000}).status_code == 200
    assert len(events.recent(tmp_path, "human.message")[0].payload["text"]) == 2000
    full = c.post("/action/say", json={"text": "三"})
    assert full.status_code == 400 and "每日上限 2" in full.json()["error"]
    assert len(events.recent(tmp_path, "human.message")) == 2


# ── 白名单派发 ───────────────────────────────────────────────────────────────

def test_dispatch_preview_shows_what_would_run_and_the_command_when_the_switch_is_off(tmp_path):
    _issue(tmp_path)
    c = _client(tmp_path)
    body = c.get("/api/agent/dispatch?verb=research-run&thread=zucai:26999").json()
    assert body["ok"] is True and body["can_confirm"] is False
    assert body["key"] == "research:zucai:26999:dispatch:2026-11-17"
    assert body["commands"][0].startswith("nutmeg research run --day 2026-11-17 --data-dir ")
    # 开关没开时 `agent dispatch` 只肯 --dry-run：页面给的是 Jun 能直接跑的那条命令
    assert body["cli"] == "uv run " + body["commands"][0] and "--jczq-dir" in body["cli"]
    refused = c.get("/api/agent/dispatch?verb=refresh&thread=zucai:26999")
    assert refused.status_code == 400 and "还没齐" in refused.json()["error"]
    for verb, thread in (("register", "zucai:26999"), ("refresh", "zucai:26999 --all"),
                         ("refresh", "jczq:2026-11-17"), ("refresh", "../zucai")):
        bad = c.get("/api/agent/dispatch", params={"verb": verb, "thread": thread})
        assert bad.status_code == 400 and bad.json()["ok"] is False


def test_dispatch_needs_the_switch_and_then_writes_exactly_one_request(tmp_path):
    _issue(tmp_path)
    c = _client(tmp_path)
    off = c.post("/action/dispatch", json={"verb": "research-run", "thread": "zucai:26999"})
    assert off.status_code == 400 and "派发没开" in off.json()["error"]
    assert events.recent(tmp_path, "agent.dispatch.requested") == []
    _slow(tmp_path, "dispatch")
    assert c.get("/api/agent").json()["dispatch_on"] is True
    assert c.get("/api/agent/dispatch?verb=research-run&thread=zucai:26999").json()[
        "can_confirm"] is True
    ok = c.post("/action/dispatch", json={"verb": "research-run", "thread": "zucai:26999"})
    assert ok.status_code == 200 and ok.json()["ok"] is True
    assert ok.json()["key"] == "research:zucai:26999:dispatch:2026-11-17"
    again = c.post("/action/dispatch", json={"verb": "research-run", "thread": "zucai:26999"})
    assert again.status_code == 200                       # 同键再派：不重记
    (row,) = events.recent(tmp_path, "agent.dispatch.requested")
    assert (row.thread, row.payload["verb"], row.payload["origin"]) == (
        "zucai:26999", "research-run", "web")
    for payload in ({}, {"verb": "register", "thread": "zucai:26999"},
                    {"verb": "refresh", "thread": ["zucai:26999"]}):
        assert c.post("/action/dispatch", json=payload).status_code == 400


# ── 安全 ─────────────────────────────────────────────────────────────────────

def test_writes_and_reads_need_login_from_other_machines_and_same_origin(tmp_path):
    _issue(tmp_path)
    gated = _client(tmp_path, web_password="s3cret")
    assert gated.post("/action/say", json={"text": "x"}).status_code == 401
    assert gated.post("/action/dispatch",
                      json={"verb": "refresh", "thread": "zucai:26999"}).status_code == 401
    assert gated.get("/api/agent/say").status_code == 401
    assert gated.get("/api/agent/dispatch?verb=refresh&thread=zucai:26999").status_code == 401
    home = gated.get("/", follow_redirects=False)
    assert home.status_code == 303 and home.headers["location"] == "/login?next=/"
    c = _client(tmp_path)
    evil = {"Origin": "https://evil.example"}
    assert c.post("/action/say", json={"text": "x"}, headers=evil).status_code == 403
    assert c.post("/action/dispatch", json={"verb": "refresh", "thread": "zucai:26999"},
                  headers=evil).status_code == 403
    assert events.recent(tmp_path, "human.message") == []


# ── 导航与退役 ───────────────────────────────────────────────────────────────

def test_nav_puts_the_desk_first_and_drops_the_thread_link(tmp_path):
    c = _client(tmp_path)
    page = c.get("/").text
    top = page[:page.index('class="nm-tabbar"')]
    assert '<a class="nm-brand" href="/">NUTMEG</a>' in top
    assert '<a href="/" aria-current="page">总台</a>' in top
    assert top.index(">总台</a>") < top.index('<a href="/day">今天</a>')
    bar = page[page.index('class="nm-tabbar"'):]
    first = bar[:bar.index("</a>")]
    assert 'href="/"' in first and "总台" in first and 'aria-current="page"' in first
    menu = bar[bar.index('class="nm-more-menu"'):]
    assert '<a href="/day">今天</a>' in menu                # 今天页还在，手机上进「更多」
    assert 'href="/agent"' not in page and "线程</a>" not in page
    other = c.get("/inbox").text
    assert '<a href="/">总台</a>' in other and '<summary aria-current' not in other
    today = c.get("/day/2026-11-17").text
    assert '<summary aria-current="page">' in today[today.index('class="nm-more"'):]


@pytest.mark.parametrize("method,path", [
    ("get", "/api/workbench?date=2026-11-17"), ("get", "/events?date=2026-11-17"),
    ("post", "/thread"), ("get", "/static/decision/app.js"),
    ("get", "/static/decision/agent.js")])
def test_the_old_workbench_is_retired(tmp_path, method, path):
    c = _client(tmp_path)
    kwargs = {"json": {"date": "2026-11-17", "obj_id": "day", "text": "x"}} if method == "post" \
        else {}
    assert getattr(c, method)(path, **kwargs).status_code == 404
    assert "app.js" not in c.get("/inbox").text


def test_card_refs_are_shown_relative_to_the_data_root(tmp_path):
    """手机上一条绝对路径要占三行：卡上的文件指针写成相对数据根的路径，根外的原样留。"""
    from datetime import datetime

    from nutmeg.agent.cards import Card
    from nutmeg.decision.bj_time import BJ
    from nutmeg.interfaces.decision_web_agent import desk_view

    inside = tmp_path / "zucai" / "26166-packet.md"
    card = Card(thread="zucai:26166", title="足彩 26166", stage="停售", steps=[], waiting=[],
                deadline=None, refs=[str(inside), "/elsewhere/x.md"])

    (row,), _ = desk_view([card], now=datetime(2026, 11, 19, 12, 0, tzinfo=BJ), root=tmp_path)

    assert row["refs"] == ["zucai/26166-packet.md", "/elsewhere/x.md"]
