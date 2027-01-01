"""期页（2026-10-27 产品形态）：/issue/{期} 外壳、/api/issue 组装、/api/precheck 点格即审。"""
import json
import re
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from nutmeg.decision.day_paths import PREVIEWS, day_dir
from nutmeg.interfaces.decision_web import create_decision_app

_FACES = {"13": "3", "8": "3", "9": "3", "10": "31", "2": "31",
          "4": "10", "5": "10", "7": "31", "12": "10"}


def _client(tmp_path: Path) -> TestClient:
    data = tmp_path / "data"
    z = data / "zucai"
    z.mkdir(parents=True)
    (data / "jczq").mkdir()
    legs = {str(i): {"name": f"甲{i}-乙{i}", "fair": {"home": 0.5, "draw": 0.3, "away": 0.2}}
            for i in range(1, 15)}
    (z / "26151-legs-base.json").write_text(json.dumps({"legs": legs}, ensure_ascii=False))
    (z / "26151-packet.json").write_text(json.dumps({
        "issue": "26151", "rows": [{"no": "13", "tier": "B", "k": 4, "n": 6, "default": "31"}],
        "main_shape": {"label": "W4", "faces": {"13": "3"}}}, ensure_ascii=False))
    app = create_decision_app(output_dir=data / "jczq", data_dir=data, launchctl=lambda: "")
    return TestClient(app)


def _buy_on(monkeypatch, day: str) -> None:
    """把期页的「今天」钉在 day：钱的规则按下单日分两套（`bankroll.pool_rules`）。"""
    from nutmeg.interfaces import decision_web_issue as web

    monkeypatch.setattr(web, "_today_bj", lambda: day)
    monkeypatch.setattr(web, "today_bj", lambda: date.fromisoformat(day))


def test_issue_api_joins_packet_market_and_brake(tmp_path):
    body = _client(tmp_path).get("/api/issue/26151").json()
    assert body["issue"] == "26151"
    assert len(body["matches"]) == 14
    m13 = body["matches"][12]
    assert m13["no"] == "13" and m13["packet"]["k"] == 4 and m13["fair"]["home"] == 0.5
    assert body["main_shape"]["label"] == "W4"
    assert "room" in body["brake"] and "line" in body["brake"]
    assert body["errors"] == [] or all(isinstance(e, str) for e in body["errors"])


def test_issue_api_carries_prize_lines_from_the_draft(tmp_path):
    """P-f3689160 的期页那一半：初稿任九候选的 V6 原句随 /api/issue 带出，不另算。"""
    c = _client(tmp_path)
    assert c.get("/api/issue/26151").json()["prize"] == {"renjiu": [], "pool": None}
    v6 = "中了估派 ¥1,176（±1sd ¥297–5,239，奖金模型），票价 ¥512，中了也不回本的概率 28%"
    cands = [
        {"label": "初稿", "channel": "renjiu", "stake_yuan": 512,
         "review": {"lines": ["ℹ️V1 期望回报率 0.85", f"ℹ️V6 {v6}", "审票结论：可出"]}},
        {"label": "刹车档", "channel": "renjiu", "stake_yuan": 256,
         "review": {"lines": ["⚠️V6 中了估派 ¥90：多半中了也不回本（只提醒，不否决）"]}},
        {"label": "初稿", "channel": "shengfucai", "stake_yuan": 512,
         "review": {"lines": ["ℹ️V1 期望回报率 0.40"]}},
        {"label": "参考", "channel": "renjiu", "stake_yuan": 128, "review": {"lines": []}},
    ]
    z = tmp_path / "data" / "zucai"
    (z / "26151-draft.json").write_text(json.dumps({"candidates": cands}, ensure_ascii=False))
    (z / "official-prizes.json").write_text(json.dumps({"issues": {
        "26150": {"pool_after": 0.0, "sale_amount_sfc": 20_000_000.0}}}))
    prize = c.get("/api/issue/26151").json()["prize"]
    assert prize["renjiu"] == [
        {"label": "初稿", "stake_yuan": 512, "level": "info", "text": v6},
        {"label": "刹车档", "stake_yuan": 256, "level": "warn",
         "text": "中了估派 ¥90：多半中了也不回本（只提醒，不否决）"}]
    assert prize["pool"].startswith("胜负彩奖池 26151：无滚入")


def test_issue_page_shell(tmp_path):
    page = _client(tmp_path).get("/issue/26151")
    assert page.status_code == 200 and "/static/decision/issue.js" in page.text


def test_issue_rejects_bad_issue(tmp_path):
    c = _client(tmp_path)
    assert c.get("/api/issue/../x").status_code in (400, 404)
    assert c.get("/api/issue/2615x").status_code == 400


def test_issue_brake_counts_pending_slips_like_cli(tmp_path):
    """止损块与 CLI 同口径：待结实购票按全损计（实质余量），文字就是 precheck.brake_line。"""
    from nutmeg.decision.precheck import brake_line

    c = _client(tmp_path)
    today = date.today().isoformat()
    row = " ".join(_FACES.get(str(i), "*") for i in range(1, 15))
    assert c.post("/action/register-betslip", json={
        "slip_id": "26151-T1", "channel": "renjiu", "placed_at": today, "issue": "26151",
        "faces": row}).json()["ok"] is True
    brake = c.get("/api/issue/26151").json()["brake"]
    assert brake["pending"]["n"] == 1 and brake["pending"]["stake"] == 128
    assert brake["room"] == brake["stop_loss"] - 128
    assert brake["line"] == brake_line(tmp_path / "data", today)
    assert "待结 1 张" in brake["line"]


def test_precheck_returns_review_shape_row_and_gates(tmp_path):
    c = _client(tmp_path)
    body = c.post("/api/precheck", json={
        "channel": "renjiu", "issue": "26151", "placed_at": "2026-10-27",
        "faces": _FACES}).json()
    assert body["ok"] is True
    assert body["notes"] == 64 and body["stake"] == 128
    assert body["shape"] == "3单6双"
    assert body["faces_row"].split()[12] == "3" and body["faces_row"].split()[0] == "*"
    assert body["mode"] == "任九"
    assert [g["no"] for g in body["gates"]][:1] and all("p" in g for g in body["gates"])
    assert isinstance(body["verdicts"], list) and "brake_line" in body


def test_precheck_without_channel_reviews_by_match_count(tmp_path):
    """期页点格不传渠道：满 14 场按胜负彩审，其余按任九（27001 曾审成任九 75948 注）。"""
    c = _client(tmp_path)
    shape = ["3"] * 7 + ["31"] * 6 + ["310"]

    def ask(n):
        return c.post("/api/precheck", json={
            "issue": "26151", "placed_at": "2026-10-27",
            "faces": {str(i): f for i, f in enumerate(shape[:n], 1)}}).json()

    full = ask(14)
    assert full["ok"] is True and full["mode"] == "胜负彩"
    assert full["notes"] == 192 and full["stake"] == 384
    assert not [v for v in full["verdicts"] if v["code"] == "V4"]
    card = c.post("/api/issue/26151/slip500", json={
        "faces": {str(i): f for i, f in enumerate(shape, 1)}}).json()
    assert (card["notes"], card["stake"]) == (full["notes"], full["stake"])
    assert ask(9)["mode"] == "任九"
    assert ask(13)["mode"] == "13 场 · 任九不可购"
    assert "还差 1 场" in ask(8)["error"]


def test_issue_js_leaves_the_channel_to_the_server():
    js = Path(__file__).resolve().parents[1] / "nutmeg/interfaces/web/static/decision/issue.js"
    (call,) = re.findall(r'postJSON\("/api/precheck", (\{.*?\})', js.read_text(encoding="utf-8"))
    assert "channel" not in call and "faces" in call


def test_precheck_bad_faces_is_an_error_not_500(tmp_path):
    r = _client(tmp_path).post("/api/precheck", json={
        "channel": "renjiu", "issue": "26151", "placed_at": "2026-10-27", "faces": {"1": "33"}})
    assert r.status_code == 200 and r.json()["ok"] is False


def test_precheck_errors_read_as_page_words_not_cli_flags(tmp_path):
    c = _client(tmp_path)
    empty = c.post("/api/precheck", json={"channel": "renjiu", "issue": "26151",
                                          "placed_at": "2026-10-27", "faces": {}}).json()
    assert empty == {"ok": False, "error": "还没选场"}
    legs = c.post("/api/precheck", json={"channel": "jczq", "placed_at": "2026-10-27"}).json()
    assert legs["ok"] is False and "--" not in legs["error"]
    short = c.post("/api/precheck", json={"channel": "renjiu", "issue": "26151",
                                          "placed_at": "2026-10-27",
                                          "faces": {"1": "3", "2": "31"}}).json()
    assert short["ok"] is False and "还差 7 场" in short["error"]


def test_precheck_does_not_log_preview_unless_asked(tmp_path):
    """点格即审：每次点格都留痕会把截止播报的「审过未登记」刷屏；只有 log: true 才写。"""
    c = _client(tmp_path)
    payload = {"channel": "renjiu", "issue": "26151", "placed_at": "2026-10-27",
               "faces": _FACES}
    log = day_dir(tmp_path / "data", "2026-10-27") / PREVIEWS
    assert c.post("/api/precheck", json=payload).json()["ok"] is True
    assert not log.exists()
    assert c.post("/api/precheck", json={**payload, "log": True}).json()["ok"] is True
    assert len(log.read_text(encoding="utf-8").splitlines()) == 1


def test_precheck_jczq_has_no_gates_and_shape_from_legs(tmp_path):
    legs = [{"key": "周二001", "name": "甲-乙", "selections": ["home"], "odds": [1.8],
             "fair": {"home": 0.55, "draw": 0.25, "away": 0.2}},
            {"key": "周二002", "name": "丙-丁", "selections": ["away"], "odds": [2.4],
             "fair": {"home": 0.3, "draw": 0.28, "away": 0.42}}]
    body = _client(tmp_path).post("/api/precheck", json={
        "channel": "jczq", "placed_at": "2026-10-27", "legs": legs}).json()
    assert body["ok"] is True
    assert body["gates"] == [] and body["shape"] == "2串1" and body["mode"] == "2串1"
    assert body["notes"] == 1 and body["faces_row"] is None


def test_issue_static_assets_served(tmp_path):
    c = _client(tmp_path)
    for name in ("issue.js", "issue.css"):
        assert c.get(f"/static/decision/{name}").status_code == 200


def test_issue_api_carries_matrix_rows(tmp_path):
    """取证抽屉的数据 = counter_matrix.issue_matrices 的结果原样透传（页面与 API 都不另算）。"""
    from nutmeg.decision.counter_matrix import issue_matrices

    client = _client(tmp_path)
    data = tmp_path / "data"
    (data / "zucai" / "26151-research-m13.json").write_text(json.dumps({
        "anchor_side": "home",
        "hole_location": {"unit": "goalkeeper", "side": "home", "priced_in": True,
                          "detail": "门将伤缺"},
        "strength_balance": {"events": [
            {"event": "中场核心停赛", "side": "home", "direction": "down", "grade": "moderate",
             "priced_in": False, "source": "https://example.com/a 原句"}]},
        "stance": {"falsifier": "主队不胜"}}, ensure_ascii=False))
    body = client.get("/api/issue/26151").json()
    expected = {m["no"]: m for m in issue_matrices(data, "26151")}["13"]
    assert body["matches"][12]["matrix"] == expected
    assert expected["rows"], "造的研究件要至少产出一行有区分力的证据"
    assert any(r["source_url"] and r["priced_in"] is False for r in expected["rows"])
    assert body["matches"][0]["matrix"] == {"no": "1", "name": "甲1-乙1", "missing": True}


# —— §3 桥（2026-10-28 第 3 阶段 Task 3.2）——

_MAIN = {**_FACES, "10": "3"}   # 主形与 _FACES 只差场 10（3 → 31）


def _bridge_client(tmp_path: Path) -> TestClient:
    client = _client(tmp_path)
    (tmp_path / "data" / "zucai" / "26151-packet.json").write_text(json.dumps({
        "issue": "26151",
        "rows": [{"no": no, "tier": "B", "k": 4, "n": 6, "default": f} for no, f in _MAIN.items()],
        "main_shape": {"label": "W4 4单5双", "faces": _MAIN}}, ensure_ascii=False))
    return client


def _files(root: Path) -> dict[str, float]:
    return {str(p): p.stat().st_mtime for p in root.rglob("*") if p.is_file()}


_BRIDGE = {"issue": "26151", "draft0": _MAIN, "faces": _FACES, "cites": {"10": "out"},
           "outs": {"10": "停售前看到客队主力回归"}, "whys": {"2": "13 这条单我认"},
           "deviation": "fact_self_judged", "prediction": "场 10 开平"}


def test_bridge_preview_returns_checks_diffs_readout_and_writes_nothing(tmp_path):
    client = _bridge_client(tmp_path)
    before = _files(tmp_path / "data")
    body = client.post("/api/bridge/26151/preview", json={
        "faces": _FACES, "cites": {"10": "out"}, "outs": {"10": "客队主力回归"}}).json()
    assert body["ok"] is True
    assert [c["id"] for c in body["checks"]] == [1, 2, 3, 4, 5]
    assert [d["no"] for d in body["diffs"]] == ["10"]
    assert body["diffs"][0]["mine"] == "31" and body["diffs"][0]["main"] == "3"
    assert body["diffs"][0]["reason"] == {"kind": "out", "text": "客队主力回归"}
    assert body["readout"] == {"diffs": 1, "matrix": 0, "outside": 1, "blank": 0}
    assert body["opening"][-1]["label"] == "死法清单第一门"
    assert body["shape"] == "3单6双" and body["stake"] == 128 and 0 < body["p"] < 1
    assert body["gates"] and all("p" in g for g in body["gates"])
    assert _files(tmp_path / "data") == before


def test_bridge_preview_errors_read_as_page_words(tmp_path):
    client = _bridge_client(tmp_path)
    body = client.post("/api/bridge/26151/preview", json={"faces": {"1": "3"}}).json()
    assert body["ok"] is False and "还差 8 场" in body["error"]
    assert client.post("/api/bridge/2615x/preview", json={"faces": _FACES}).status_code == 400


def test_bridge_action_registers_b1_trial_and_writes_record(tmp_path):
    from nutmeg.decision.betslip import load_slips
    from nutmeg.decision.bridge import bridge_ledger, bridge_record

    client = _bridge_client(tmp_path)
    data = tmp_path / "data"
    assert client.get("/api/issue/26151").json()["bridge"] is None
    body = client.post("/action/bridge", json=_BRIDGE).json()
    assert body["ok"] is True and body["at"]
    assert "26151-B1" in body["summary"] and "试玩" in body["summary"]
    assert body["readout"] == {"diffs": 1, "matrix": 0, "outside": 1, "blank": 0}
    assert isinstance(body["lines"], list)
    slip = {s.slip_id: s for s in load_slips(data, issue="26151")}["26151-B1"]
    assert slip.purchased is False and slip.channel == "renjiu"
    assert slip.deviation == "fact_self_judged" and slip.prediction == "场 10 开平"
    rec = bridge_record(data, "26151")
    assert rec["slip_id"] == "26151-B1" and rec["channel"] == "renjiu"
    assert rec["faces"]["10"] == "31" and rec["draft0"] == _MAIN
    assert rec["main_label"] == "W4 4单5双"
    assert rec["diffs"][0]["reason"]["text"] == "停售前看到客队主力回归"
    assert {c["id"]: c.get("why") for c in rec["checks"]}[2] == "13 这条单我认"
    assert rec["deviation"] == "fact_self_judged" and rec["prediction"] == "场 10 开平"
    assert bridge_ledger(data, "26151")["readout"] == body["readout"]
    assert client.get("/api/issue/26151").json()["bridge"]["slip_id"] == "26151-B1"


def test_bridge_action_twice_refused(tmp_path):
    client = _bridge_client(tmp_path)
    assert client.post("/action/bridge", json=_BRIDGE).json()["ok"] is True
    again = client.post("/action/bridge", json={**_BRIDGE, "faces": _MAIN}).json()
    assert again["ok"] is False
    assert again["error"].startswith("本期桥已走过（")
    assert again["error"].endswith("），再想改就照抄 §2 主形")
    lines = (tmp_path / "data" / "zucai" / "26151-bridge.jsonl").read_text("utf-8").splitlines()
    assert len(lines) == 1


def test_bridge_action_failed_registration_writes_no_record(tmp_path):
    client = _bridge_client(tmp_path)
    data = tmp_path / "data"
    short = client.post("/action/bridge", json={**_BRIDGE, "faces": {"1": "3", "2": "31"}})
    assert short.json()["ok"] is False and "还差 7 场" in short.json()["error"]
    bad = client.post("/action/bridge", json={**_BRIDGE, "deviation": "gut"}).json()
    assert bad["ok"] is False and "gut" in bad["error"]
    assert not (data / "zucai" / "26151-bridge.jsonl").exists()
    assert not (data / "betslips.jsonl").exists()


def test_bridge_action_fourteen_matches_is_shengfucai(tmp_path):
    from nutmeg.decision.bridge import bridge_record

    client = _bridge_client(tmp_path)
    faces = {str(i): _FACES.get(str(i), "3") for i in range(1, 15)}
    body = client.post("/action/bridge", json={**_BRIDGE, "faces": faces}).json()
    assert body["ok"] is True and "胜负彩" in body["summary"]
    assert bridge_record(tmp_path / "data", "26151")["channel"] == "shengfucai"


def test_bridge_action_rejects_bad_issue(tmp_path):
    r = _bridge_client(tmp_path).post("/action/bridge", json={**_BRIDGE, "issue": "../x"})
    assert r.status_code == 400


# —— 桥上签博胆（§2 胆表：博胆＝C/D 档人群另一边买奖金，每票 ≤1）——

def _two(body: dict) -> dict:
    return next(c for c in body["checks"] if c["id"] == 2)


def test_bridge_preview_signed_bold_turns_check2_green_for_that_single(tmp_path):
    client = _bridge_client(tmp_path)
    plain = client.post("/api/bridge/26151/preview", json={"faces": _FACES}).json()
    assert _two(plain)["ok"] is False and "13·3" in _two(plain)["detail"]
    assert [x["no"] for x in _two(plain)["signable"]] == ["8", "9", "13"]
    assert plain["signed_bold"] == []
    one = client.post("/api/bridge/26151/preview",
                      json={"faces": _FACES, "signed_bold": ["13"]}).json()
    assert "13·3 签过的博胆" not in _two(one)["detail"]          # ✗ 只列不许可的单
    assert "13·3" not in _two(one)["detail"] and "8·3" in _two(one)["detail"]
    assert [x["no"] for x in _two(one)["signable"]] == ["8", "9", "13"]   # 签了也留着开关
    every = client.post("/api/bridge/26151/preview",
                        json={"faces": _FACES, "signed_bold": ["8", "9", "13"]}).json()
    assert _two(every)["ok"] is True and "13·3 签过的博胆" in _two(every)["detail"]


def test_bridge_action_stores_signed_bold_with_ticket_face(tmp_path):
    from nutmeg.decision.bridge import bridge_record

    client = _bridge_client(tmp_path)
    body = client.post("/action/bridge", json={**_BRIDGE, "signed_bold": ["13", 9]}).json()
    assert body["ok"] is True
    rec = bridge_record(tmp_path / "data", "26151")
    assert rec["signed_bold"] == [{"no": "13", "face": "3"}, {"no": "9", "face": "3"}]
    two = {c["id"]: c for c in rec["checks"]}[2]
    assert two["ok"] is False and "8·3" in two["detail"] and "13·3" not in two["detail"]


def test_bridge_signed_bold_ignores_non_singles(tmp_path):
    from nutmeg.decision.bridge import bridge_record

    client = _bridge_client(tmp_path)
    # 10 是双、2 是双、1 不在票内：都不算签
    payload = {"faces": _FACES, "signed_bold": ["10", "2", "1", "13", "13"]}
    view = client.post("/api/bridge/26151/preview", json=payload).json()
    assert view["signed_bold"] == [{"no": "13", "face": "3"}]
    assert client.post("/action/bridge", json={**_BRIDGE, **payload}).json()["ok"] is True
    assert bridge_record(tmp_path / "data", "26151")["signed_bold"] == [{"no": "13", "face": "3"}]


def test_bridge_action_without_signatures_stores_empty_list(tmp_path):
    from nutmeg.decision.bridge import bridge_record

    client = _bridge_client(tmp_path)
    assert client.post("/action/bridge", json=_BRIDGE).json()["ok"] is True
    assert bridge_record(tmp_path / "data", "26151")["signed_bold"] == []


# —— 第 4 阶段：500 抄录卡（只算不写）+ 登记实票 <期>-T<n> ——

def test_register_twice_gives_t1_then_t2_both_purchased(tmp_path):
    from nutmeg.decision.betslip import load_slips

    client = _client(tmp_path)
    one = client.post("/action/issue/26151/register", json={"faces": _FACES}).json()
    two = client.post("/action/issue/26151/register",
                      json={"faces": _FACES, "multiplier": 2, "scheme_no": "S-2"}).json()
    assert one["ok"] is True and one["slip_id"] == "26151-T1"
    assert two["ok"] is True and two["slip_id"] == "26151-T2"
    assert "26151-T1" in one["summary"] and "试玩" not in one["summary"]
    assert one["notes"] == 64 and one["stake"] == 128 and one["multiplier"] == 1
    assert two["stake"] == 256 and two["multiplier"] == 2
    assert one["faces_row"].split()[12] == "3"
    assert isinstance(one["codes"], list) and isinstance(one["vetoed"], bool)
    assert one["b1_changed"] is None and one["brake_line"] and isinstance(one["lines"], list)
    slips = {s.slip_id: s for s in load_slips(tmp_path / "data", issue="26151")}
    assert set(slips) == {"26151-T1", "26151-T2"}
    assert all(s.purchased for s in slips.values())
    assert all(s.channel == "renjiu" for s in slips.values())
    assert slips["26151-T2"].scheme_no == "S-2" and slips["26151-T2"].multiplier == 2
    # 回执里的码来自落盘那张票的审票记录，不另算
    assert one["codes"] == slips["26151-T1"].diagnosis["review"]["codes"]


def test_register_free_ticket_follows_the_payload(tmp_path, monkeypatch):
    """登记口收 `free`（宪法 §4「自由额度」）；起始期之前标了就挡回、什么都不写。"""
    from nutmeg.decision import free_allowance
    from nutmeg.decision.betslip import load_slips

    client = _client(tmp_path)
    payload = {"faces": _FACES, "free": True}
    refused = client.post("/action/issue/26151/register", json=payload).json()
    assert refused["ok"] is False and "27001" in refused["error"]
    assert load_slips(tmp_path / "data") == []
    monkeypatch.setattr(free_allowance, "FROM_ISSUE", 26151)
    monkeypatch.setattr(free_allowance, "_check_time", lambda *a: None)
    done = client.post("/action/issue/26151/register", json=payload).json()
    assert done["ok"] is True and done["free"] is True and done["codes"] == []
    assert load_slips(tmp_path / "data")[0].free is True


def test_slip500_tells_the_page_how_the_ticket_stands_underwater(tmp_path, monkeypatch):
    """旧线（2026-12-31 及以前下单）：水下的自由票由服务端认——抄录卡带 `water`，页面据它出按钮；
    登记不用带标记。"""
    from nutmeg.decision import free_allowance, precheck

    _buy_on(monkeypatch, "2026-12-31")
    client = _client(tmp_path)
    ask = lambda n: client.post("/api/issue/26151/slip500",  # noqa: E731
                                json={"faces": _FACES, "multiplier": n}).json()["water"]
    monkeypatch.setattr(free_allowance, "FROM_ISSUE", 26151)
    assert ask(1) is None
    real = precheck.month_brake
    monkeypatch.setattr(precheck, "month_brake",
                        lambda *a: {**real(*a), "effective_net": -8000.0})
    assert ask(3)["fits"] is True and "还能买" in ask(3)["text"]          # ¥384
    assert ask(4)["fits"] is False and "整张记破例" in ask(4)["text"]     # ¥512
    done = client.post("/action/issue/26151/register",
                       json={"faces": _FACES, "multiplier": 3}).json()
    assert done["ok"] is True and done["free"] is True and done["codes"] == []


def test_slip500_from_2027_always_tells_whether_the_ticket_fits(tmp_path, monkeypatch):
    """新线（2027-01-01 起下单）：每张都带 `water`；平时看 ¥1,000，月池用完后看 ¥750。"""
    from nutmeg.decision import free_allowance, precheck

    _buy_on(monkeypatch, "2027-01-01")
    client = _client(tmp_path)
    ask = lambda n: client.post("/api/issue/26151/slip500",  # noqa: E731
                                json={"faces": _FACES, "multiplier": n}).json()["water"]
    monkeypatch.setattr(free_allowance, "FROM_ISSUE", 26151)
    assert ask(7)["fits"] is True and "只显示、不拦" in ask(7)["text"]    # ¥896
    assert ask(8)["fits"] is False and "整张记破例" in ask(8)["text"]     # ¥1,024
    real = precheck.month_brake
    monkeypatch.setattr(precheck, "month_brake",
                        lambda *a: {**real(*a), "effective_net": -15000.0})
    assert ask(5)["fits"] is True                                         # ¥640
    assert ask(6)["fits"] is False and "月池已用完" in ask(6)["text"]     # ¥768
    done = client.post("/action/issue/26151/register",
                       json={"faces": _FACES, "multiplier": 5}).json()
    assert done["ok"] is True and done["free"] is True and done["codes"] == []


def test_register_fourteen_is_shengfucai(tmp_path):
    faces = {str(i): _FACES.get(str(i), "3") for i in range(1, 15)}
    body = _client(tmp_path).post("/action/issue/26151/register", json={"faces": faces}).json()
    assert body["ok"] is True and body["slip_id"] == "26151-T1" and "胜负彩" in body["summary"]


def test_register_wrong_pick_count_is_error_and_writes_nothing(tmp_path):
    client = _client(tmp_path)
    eight = dict(list(_FACES.items())[:8])
    ten = {**_FACES, "1": "3"}
    for faces, n in ((eight, 8), (ten, 10)):
        body = client.post("/action/issue/26151/register", json={"faces": faces}).json()
        assert body == {"ok": False, "error": f"任九要 9 场、胜负彩要 14 场（已选 {n} 场）"}
    assert not (tmp_path / "data" / "betslips.jsonl").exists()


def test_register_multiplier_out_of_range_is_error(tmp_path):
    client = _client(tmp_path)
    for bad in (0, 100, "x"):
        body = client.post("/action/issue/26151/register",
                           json={"faces": _FACES, "multiplier": bad}).json()
        assert body["ok"] is False and "倍" in body["error"]
    assert not (tmp_path / "data" / "betslips.jsonl").exists()


def test_register_rejects_bad_issue(tmp_path):
    r = _client(tmp_path).post("/action/issue/2615x/register", json={"faces": _FACES})
    assert r.status_code == 400


def test_register_inherits_bridge_reasons_and_reports_b1_changed(tmp_path):
    from nutmeg.decision.betslip import load_slips
    from nutmeg.decision.bridge import bridge_ledger

    client = _bridge_client(tmp_path)
    data = tmp_path / "data"
    assert client.post("/action/bridge", json=_BRIDGE).json()["ok"] is True
    body = client.post("/action/issue/26151/register", json={"faces": _MAIN}).json()
    assert body["ok"] is True and body["slip_id"] == "26151-T1"   # B1 不占 T 号
    slip = {s.slip_id: s for s in load_slips(data, issue="26151")}["26151-T1"]
    assert slip.deviation == "fact_self_judged" and slip.prediction == "场 10 开平"
    real = {r["slip_id"]: r["changed"] for r in bridge_ledger(data, "26151")["real"]}
    assert body["b1_changed"] == real["26151-T1"] == ["10"]


def test_register_own_reasons_override_bridge(tmp_path):
    from nutmeg.decision.betslip import load_slips

    client = _bridge_client(tmp_path)
    assert client.post("/action/bridge", json=_BRIDGE).json()["ok"] is True
    body = client.post("/action/issue/26151/register",
                       json={"faces": _FACES, "prediction": "我自己的一句"}).json()
    assert body["ok"] is True and body["b1_changed"] == []
    slip = {s.slip_id: s for s in load_slips(tmp_path / "data")}["26151-T1"]
    assert slip.prediction == "我自己的一句" and slip.deviation == ""


def test_register_over_stop_loss_carries_stop_code(tmp_path, monkeypatch):
    """旧线（2026-12-31 及以前下单，¥8,000）：止损已触发（待结实购票按全损计）：
    照登记，审票码记 STOP——否决不拦登记。"""
    _buy_on(monkeypatch, "2026-12-31")
    client = _client(tmp_path)
    big = client.post("/action/issue/26151/register",
                      json={"faces": _FACES, "multiplier": 99}).json()
    assert big["ok"] is True and big["stake"] == 128 * 99    # ¥12,672 待结 > 止损线
    body = client.post("/action/issue/26151/register", json={"faces": _FACES}).json()
    assert body["ok"] is True and body["slip_id"] == "26151-T2"
    assert "STOP" in body["codes"] and body["vetoed"] is True
    assert body["brake_line"].startswith("⛔")


def test_register_over_the_month_pool_carries_stop_code(tmp_path, monkeypatch):
    """新线（2027-01-01 起下单，月池 ¥15,000）：池子用完后放不进 ¥750 的照登记、记 STOP。"""
    from nutmeg.decision import free_allowance

    _buy_on(monkeypatch, "2027-01-01")
    monkeypatch.setattr(free_allowance, "FROM_ISSUE", 26151)
    client = _client(tmp_path)

    def register(n):
        return client.post("/action/issue/26151/register",
                           json={"faces": _FACES, "multiplier": n}).json()

    first = register(99)                                     # ¥12,672：过了旧线，没到新线
    assert first["ok"] is True and "STOP" not in first["codes"]
    assert not first["brake_line"].startswith("⛔")
    assert register(20)["brake_line"].startswith("⛔")        # 再 ¥2,560，待结 ¥15,232 > 月池
    over = register(6)                                       # ¥768 > ¥750
    assert over["ok"] is True and over["free"] is False
    assert "STOP" in over["codes"] and over["vetoed"] is True


def test_slip500_writes_nothing_and_matches_precheck_arithmetic(tmp_path):
    from nutmeg.decision.betslip import format_faces_row

    client = _client(tmp_path)
    before = _files(tmp_path / "data")
    body = client.post("/api/issue/26151/slip500", json={"faces": _FACES, "multiplier": 3}).json()
    assert body["ok"] is True
    assert body["faces_row"] == format_faces_row(_FACES)
    assert body["notes"] == 64 and body["stake"] == 128 * 3
    assert body["named"] == "2·31 4·10 5·10 7·31 8·3 9·3 10·31 12·10 13·3"
    assert len(body["cells"]) == 14
    assert body["cells"][0] == {"no": "1", "name": "甲1-乙1", "token": "*"}
    assert body["cells"][12] == {"no": "13", "name": "甲13-乙13", "token": "3"}
    assert _files(tmp_path / "data") == before
    pre = client.post("/api/precheck", json={"channel": "renjiu", "issue": "26151",
                                             "faces": _FACES, "multiplier": 3}).json()
    assert (pre["notes"], pre["stake"]) == (body["notes"], body["stake"])


def test_slip500_wrong_pick_count_is_error(tmp_path):
    body = _client(tmp_path).post("/api/issue/26151/slip500", json={"faces": {"1": "3"}}).json()
    assert body == {"ok": False, "error": "任九要 9 场、胜负彩要 14 场（已选 1 场）"}


# —— Task 10.5：截图收件 → 读格 → 对账 → 登记 ——

def _intake_client(tmp_path: Path, read: dict) -> TestClient:
    client = _client(tmp_path)
    app = client.app
    app.state.intake_background = False
    app.state.intake_runner = lambda system, stdin, *, folder: (0, json.dumps(read), {})
    return client


_SHOT = "data:image/png;base64,iVBORw0KGgo="


def test_intake_reads_reconciles_and_registers_with_note(tmp_path):
    from nutmeg.decision.betslip import load_slips

    cells = [{"no": no, "faces": f} for no, f in _FACES.items()]
    cells[0] = {"no": "13", "faces": "3", "doubt": True, "options": ["31"], "why": "浅色格"}
    client = _intake_client(tmp_path, {"channel": "renjiu", "cells": cells, "notes": 64,
                                       "stake": 128, "multiplier": 1})
    iid = client.post("/api/issue/26151/intake", json={"image": _SHOT}).json()["id"]
    got = client.get(f"/api/issue/26151/intake/{iid}").json()
    assert got["state"] == "done" and got["read"]["cells"][-1]["doubt"] is True
    assert client.get(got["image_url"]).status_code == 200

    card = client.post("/api/issue/26151/slip500", json={"faces": _FACES, "intake": iid}).json()
    assert card["intake_check"]["ok"] is True
    wrong = {**_FACES, "13": "31"}                       # 点成双 → 128 注 ¥256，与截图对不上
    bad = client.post("/action/issue/26151/register", json={"faces": wrong, "intake": iid}).json()
    assert bad["ok"] is False and "注数 截图 64 ≠ 票 128" in bad["error"]
    assert load_slips(tmp_path / "data", issue="26151") == []

    ok = client.post("/action/issue/26151/register",
                     json={"faces": _FACES, "intake": iid, "trial": True}).json()
    assert ok["ok"] is True and ok["purchased"] is False
    (slip,) = load_slips(tmp_path / "data", issue="26151")
    assert slip.note.startswith(f"截图收件 intake/26151/{iid}.") and slip.purchased is False


def test_intake_bad_image_and_unknown_id(tmp_path):
    client = _intake_client(tmp_path, {})
    assert client.post("/api/issue/26151/intake", json={"image": "x"}).status_code == 400
    assert client.get("/api/issue/26151/intake/nope").status_code == 404
    iid = client.post("/api/issue/26151/intake", json={"image": _SHOT}).json()["id"]
    assert client.get(f"/api/issue/26151/intake/{iid}").json()["state"] == "failed"
    page = client.get("/issue/26151").text
    assert 'id="intake"' in page
