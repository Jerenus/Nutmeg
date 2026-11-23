import json
from pathlib import Path

from nutmeg.decision.retro_encoder import (
    board_brier,
    encode_jczq_day,
    encode_zucai_issue,
    results_for_board,
)

DAY = "2026-09-28"
KEY = "jczq-20260928"


def _write(path: Path, doc) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False) if not isinstance(doc, str) else doc,
                    encoding="utf-8")


def _fixture(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    _write(data / "jczq" / "jc-results.json", {DAY: {
        "周一004": {"ft_home": 1, "ft_away": 4},
        "周一007": {"ft_home": 3, "ft_away": 1},
    }})
    _write(data / "jczq" / "daily" / DAY / "reads.json", [
        {"note": "[周一004|土耳其-意大利|deep_research] …", "judgment_tier": "deep_research",
         "prior": {"home": 0.357, "draw": 0.270, "away": 0.373},
         "belief": {"home": 0.377, "draw": 0.280, "away": 0.343}},
        {"note": "[周一007|瑞典-波兰|deep_research] …", "judgment_tier": "deep_research",
         "prior": {"home": 0.447, "draw": 0.261, "away": 0.292},
         "belief": {"home": 0.447, "draw": 0.261, "away": 0.292}},
    ])
    _write(data / "jczq" / "daily" / DAY / "overrides.jsonl", json.dumps({
        "research": "research-周一004.json",
        "research_belief": {"home": 0.386, "draw": 0.271, "away": 0.342},
    }) + "\n")
    _write(data / "betslips.jsonl", "\n".join(json.dumps(row) for row in [
        {"slip_id": "J4", "channel": "jczq", "placed_at": DAY, "multiplier": 25,
         "combo_sizes": [2], "purchased": True,
         "legs": [{"key": "周一004", "market": "had", "selections": ["home"], "odds": [2.58]},
                  {"key": "周一007", "market": "had", "selections": ["home"], "odds": [1.82]}]},
        {"slip_id": "J9", "channel": "jczq", "placed_at": DAY, "multiplier": 10,
         "combo_sizes": [2], "purchased": True,
         "legs": [{"key": "周一007", "market": "had", "selections": ["home"], "odds": [1.82]},
                  {"key": "周一009", "market": "had", "selections": ["home"], "odds": [1.5]}]},
        {"slip_id": "T", "channel": "jczq", "placed_at": DAY, "multiplier": 1,
         "combo_sizes": [2], "purchased": False, "legs": []},
    ]) + "\n")
    _write(data / "scoreboard.json", {
        "tickets": {KEY: {"key": "人写的判断，不许被覆盖", "stake": 999}},
        "balance_ledger": {}, "updated_at": "old",
    })
    return data


def test_encode_jczq_day_writes_facts_and_keeps_human_fields(tmp_path: Path):
    data = _fixture(tmp_path)
    summary = encode_jczq_day(data, DAY, now="2026-09-29T09:45:00+08:00")
    assert summary["slips"] == 2 and summary["n_matches"] == 2
    sb = json.loads((data / "scoreboard.json").read_text(encoding="utf-8"))
    ticket = sb["tickets"][KEY]
    assert ticket["key"] == "人写的判断，不许被覆盖"
    assert ticket["draw"] == "0 3" and ticket["stake"] == 50 + 20
    by_id = {row["id"]: row for row in ticket["slips"]}
    assert by_id["J4"]["dead_legs"] == ["周一004"] and by_id["J4"]["payout"] == 0
    assert by_id["J9"]["pending_legs"] == ["周一009"] and by_id["J9"]["payout"] is None
    assert ticket["payout"] == 0 and ticket["net"] == -50          # 未结票不进净值
    ledger = sb["balance_ledger"][KEY]
    assert ledger["n_matches"] == 2 and ledger["n_deep"] == 2 and ledger["n_moved_final"] == 1
    assert ledger["market_brier"] < ledger["final_brier"] < ledger["research_brier"]
    assert "per_match" not in ledger and sb["updated_at"] == "2026-09-29T09:45:00+08:00"
    again = encode_jczq_day(data, DAY, now="later")
    assert again == summary | {}  # 幂等：同输入同事实
    assert json.loads((data / "scoreboard.json").read_text(encoding="utf-8"))["tickets"][
        KEY]["key"] == "人写的判断，不许被覆盖"


def test_encode_returns_none_until_the_board_day_is_sealed_in_jc_results(tmp_path: Path):
    data = _fixture(tmp_path)
    _write(data / "jczq" / "jc-results.json", {"2026-09-27": {}})
    assert results_for_board(data, DAY) is None and encode_jczq_day(data, DAY) is None
    _write(data / "jczq" / "jc-results.json",
           {DAY: {"周一004": {"ft_home": 1, "ft_away": 4},
                  "周一007": {"ft_home": 3, "ft_away": 1},
                  "周一009": {"ft_home": None, "ft_away": None}}})
    assert results_for_board(data, DAY) == {
        "周一004": {"outcome_90": "0", "goals_h": 1, "goals_a": 4},
        "周一007": {"outcome_90": "3", "goals_h": 3, "goals_a": 1},
    }


def test_board_brier_uses_the_research_original_when_an_override_exists(tmp_path: Path):
    data = _fixture(tmp_path)
    out = board_brier(data, DAY, results_for_board(data, DAY))
    m4 = next(m for m in out["per_match"] if m["code"] == "周一004")
    assert m4["research"] != m4["final"] and m4["moved"] is True and m4["outcome"] == "0"
    m7 = next(m for m in out["per_match"] if m["code"] == "周一007")
    assert m7["research"] == m7["final"] == m7["market"] and m7["moved"] is False


def test_encode_zucai_issue_reads_the_official_draw_and_prescription(tmp_path: Path):
    data = tmp_path / "data"
    _write(data / "zucai" / "official-results.json", {"26134": "0 1 0 1 0 3 0 1 0 0 3 3 3 0"})
    _write(data / "zucai" / "26134-judgment-v1.json",
           {"1": {"action": "10"}, "2": {"action": "0"}, "3": {"action": "31"}})
    faces = {"1": "310", "2": "310", "3": "310", "4": "310", "8": "31",
             "9": "0", "11": "3", "12": "3", "13": "3"}
    sel = {"3": ["home"], "1": ["draw"], "0": ["away"], "31": ["home", "draw"],
           "310": ["home", "draw", "away"]}
    _write(data / "betslips.jsonl", json.dumps({
        "slip_id": "26134-R9-324", "channel": "renjiu", "placed_at": "2026-09-28",
        "issue": "26134", "purchased": True, "faces": faces,
        "legs": [{"key": k, "market": "had", "selections": sel[f]} for k, f in faces.items()],
    }) + "\n")
    _write(data / "scoreboard.json", {"tickets": {"26134": {"key": "人写"}}})
    summary = encode_zucai_issue(data, "26134", prize_per_note=217.0, now="t")
    assert summary["prescription"] == "1/3"        # 场2 处方 0 开平 ✗，场3 处方 31 开客 ✗
    sb = json.loads((data / "scoreboard.json").read_text(encoding="utf-8"))
    ticket = sb["tickets"]["26134"]
    assert ticket["key"] == "人写" and ticket["draw"].startswith("0 1 0 1")
    assert ticket["slips"][0]["payout"] == 217.0 and ticket["net"] == 217.0 - 324
    assert encode_zucai_issue(data, "26135") is None


def test_encode_zucai_issue_writes_a_choice_ledger_from_pre_kickoff_previews(tmp_path: Path):
    """选择账：开赛前审过的票面里实买那张事前 P 排第几、几版事后能中；开球后的预审不算。"""
    data = tmp_path / "data"
    _write(data / "zucai" / "official-results.json", {"26136": "1 1 3 1 1 3 3 0 3 3 0 0 3 0"})
    _write(data / "zucai" / "26136-issue.json", {"matches": [
        {"match_no": 1, "kickoff_bj": "2026-10-10 03:00"},
        {"match_no": 2, "kickoff_bj": "2026-10-10 02:30"}]})
    bought = {"1": "3", "2": "31", "3": "30", "4": "31", "6": "310", "9": "31", "10": "3",
              "13": "31", "14": "30"}
    winner = {"1": "31", "2": "31", "4": "31", "5": "310", "7": "30", "9": "3", "10": "3",
              "13": "30", "14": "30"}
    loser = {**winner, "1": "3"}
    sfc = {str(i): "3" for i in range(1, 15)}

    def row(at, channel, faces, p):
        return json.dumps({"at": at, "channel": channel, "issue": "26136", "keys": list(faces),
                           "stake": 384, "vetoed": False, "faces": faces, "p": p})

    _write(data / "daily" / "2026-10-08" / "previews.jsonl", "\n".join([
        row("2026-10-08T12:00:00+08:00", "renjiu", loser, 0.08),
        json.dumps({"at": "2026-10-08T12:01:00+08:00", "channel": "renjiu", "issue": "26136",
                    "keys": ["1"], "stake": 2, "vetoed": True}),          # 旧格式：无票面，跳过
    ]) + "\n")
    _write(data / "daily" / "2026-10-09" / "previews.jsonl", "\n".join([
        row("2026-10-09T11:53:00+08:00", "renjiu", winner, 0.103),
        row("2026-10-09T12:00:00+08:00", "renjiu", bought, 0.114),
        row("2026-10-09T12:05:00+08:00", "renjiu", bought, 0.114),       # 同票面重复预审算一版
        row("2026-10-09T13:00:00+08:00", "shengfucai", sfc, 0.0001),
        row("2026-10-10T05:58:00+08:00", "renjiu", {**winner, "13": "31"}, 0.105),  # 开球后
    ]) + "\n")
    sel = {"3": ["home"], "1": ["draw"], "0": ["away"], "31": ["home", "draw"],
           "30": ["home", "away"], "310": ["home", "draw", "away"]}
    _write(data / "betslips.jsonl", json.dumps({
        "slip_id": "26136-R9-384", "channel": "renjiu", "placed_at": "2026-10-09",
        "issue": "26136", "purchased": True, "faces": bought,
        "legs": [{"key": k, "market": "had", "selections": sel[f]} for k, f in bought.items()],
    }) + "\n")
    summary = encode_zucai_issue(data, "26136", now="t")
    choices = json.loads((data / "scoreboard.json").read_text("utf-8"))["tickets"]["26136"][
        "choices"]
    assert choices["renjiu"] == {
        "considered": 3, "would_hit": 1, "best_p": 0.114,
        "bought": [{"id": "26136-R9-384", "p": 0.114, "p_rank": 1, "hit": False}]}
    assert choices["shengfucai"] == {"considered": 1, "would_hit": 0, "best_p": 0.0001,
                                     "bought": []}
    assert summary["choices"]["renjiu"]["would_hit"] == 1


def test_choice_ledger_is_empty_without_logged_faces(tmp_path: Path):
    data = tmp_path / "data"
    _write(data / "zucai" / "official-results.json", {"26134": "0 1 0 1 0 3 0 1 0 0 3 3 3 0"})
    encode_zucai_issue(data, "26134", now="t")
    ticket = json.loads((data / "scoreboard.json").read_text("utf-8"))["tickets"]["26134"]
    assert ticket["choices"] == {}


def test_encode_zucai_issue_pays_shengfucai_from_the_prize_cache(tmp_path: Path):
    """胜负彩按官方缓存的一、二等单注派；任九的 `prize_per_note` 不派给它；缓存没这一期就留待结。"""
    data = tmp_path / "data"
    _write(data / "zucai" / "official-results.json", {"26165": " ".join(["3"] * 14)})
    faces = {str(i): ("31" if i <= 7 else "3") for i in range(1, 15)}
    sel = {"3": ["home"], "31": ["home", "draw"]}
    _write(data / "betslips.jsonl", json.dumps({
        "slip_id": "26165-T2", "channel": "shengfucai", "placed_at": "2026-11-16",
        "issue": "26165", "purchased": True, "faces": faces,
        "legs": [{"key": k, "market": "had", "selections": sel[f]} for k, f in faces.items()],
    }) + "\n")
    encode_zucai_issue(data, "26165", prize_per_note=117.0, now="t")
    row = json.loads((data / "scoreboard.json").read_text("utf-8"))["tickets"]["26165"]
    assert row["slips"][0]["payout"] is None and row["payout"] is None
    _write(data / "zucai" / "official-prizes.json", {"issues": {"26165": {
        "sfc_first": {"stake_count": 899, "stake_amount": 8190.0},
        "sfc_second": {"stake_count": 14540, "stake_amount": 217.0}}}})
    encode_zucai_issue(data, "26165", prize_per_note=117.0, now="t")
    row = json.loads((data / "scoreboard.json").read_text("utf-8"))["tickets"]["26165"]
    assert row["slips"][0]["payout"] == 8190 + 7 * 217
    assert "二等 7 注" in row["slips"][0]["result"]


def _zucai_slip(slip_id: str, channel: str, issue: str, faces: dict[str, str]) -> str:
    sel = {"3": ["home"], "1": ["draw"], "0": ["away"], "31": ["home", "draw"],
           "30": ["home", "away"], "10": ["draw", "away"]}
    return json.dumps({
        "slip_id": slip_id, "channel": channel, "placed_at": "2026-07-01", "issue": issue,
        "purchased": True, "faces": faces,
        "legs": [{"key": k, "market": "had", "selections": sel[f]} for k, f in faces.items()]})


def _official_item(issue: str, draw: str) -> dict:
    return {"lotteryDrawNum": issue, "lotteryDrawTime": "2026-07-02", "lotteryDrawResult": draw}


def test_void_match_renjiu_settles_end_to_end_from_the_official_string(tmp_path: Path):
    """26072 真实开奖串（场 14 作废），任九单注 ¥5,362：官方条目 → `parse_draw` →
    `official-results.json` → `encode_zucai_issue` → `settle_slip`。

    票 9 场、场 3 与场 14 各双选＝4 注 ¥8。场 3 开 3（双里中 1 面），场 14 作废（两面都算中）
    → 中 1×2＝2 注，派 2×5,362＝10,724，净 10,716。"""
    from nutmeg.decision.zucai_official import parse_draw, record_official_result

    data = tmp_path / "data"
    (data / "zucai").mkdir(parents=True)
    draw = parse_draw(_official_item("26072", "3 1 3 3 0 3 3 0 3 1 1 1 3 *"))
    record_official_result(draw, data / "zucai")
    faces = {"1": "3", "2": "1", "3": "31", "4": "3", "5": "0", "6": "3", "7": "3", "8": "0",
             "14": "31"}
    _write(data / "betslips.jsonl", _zucai_slip("26072-T1", "renjiu", "26072", faces) + "\n")
    _write(data / "zucai" / "26072-issue.json", {"matches": [
        {"match_no": 1, "kickoff_bj": "2026-07-01 20:00"}]})
    _write(data / "daily" / "2026-06-30" / "previews.jsonl", json.dumps({
        "at": "2026-06-30T12:00:00+08:00", "channel": "renjiu", "issue": "26072",
        "keys": list(faces), "stake": 8, "vetoed": False, "faces": faces, "p": 0.01}) + "\n")
    # 处方账：场 14 作废，不算命中也不进分母；场 1 处方 3 开 3 ✓、场 2 处方 3 开 1 ✗
    _write(data / "zucai" / "26072-judgment-v1.json",
           {"1": {"action": "3"}, "2": {"action": "3"}, "14": {"action": "3"}})

    summary = encode_zucai_issue(data, "26072", prize_per_note=5362.0, now="t")

    ticket = json.loads((data / "scoreboard.json").read_text("utf-8"))["tickets"]["26072"]
    row = ticket["slips"][0]
    assert ticket["draw"] == "3 1 3 3 0 3 3 0 3 1 1 1 3 *"
    assert (row["stake"], row["payout"]) == (8, 10724.0) and ticket["net"] == 10716.0
    assert "中 2/4 注" in row["result"] and row["dead_legs"] == [] and row["pending_legs"] == []
    assert summary["prescription"] == "1/2"
    assert ticket["choices"]["renjiu"]["would_hit"] == 1          # 作废场任选都算中
    assert ticket["choices"]["renjiu"]["bought"][0]["hit"] is True


def test_void_match_shengfucai_settles_both_tiers_end_to_end(tmp_path: Path):
    """26092 真实开奖串（场 12 作废），一等 ¥2,105,873、二等 ¥7,458。

    T1：场 1 双选 30（开 0）、场 12 双选 31（作废），其余单选全对＝4 注 ¥8。
        一等＝1×2＝2 注；二等＝场 1 的另一面 1×2＝2 注 → 2×2,105,873＋2×7,458＝4,226,662。
    T2：同 T1 但场 2 选 3（开 0，错）→ 一等 0；二等＝1×（场 1 的 1 × 场 12 的 2）＝2 注
        → 2×7,458＝14,916，净 14,908。"""
    from nutmeg.decision.zucai_official import parse_draw, record_official_result

    data = tmp_path / "data"
    (data / "zucai").mkdir(parents=True)
    text = "0 0 1 0 0 0 3 3 3 3 1 * 3 0"
    record_official_result(parse_draw(_official_item("26092", text)), data / "zucai")
    right = {str(i + 1): c for i, c in enumerate(text.split())}
    t1 = {**right, "1": "30", "12": "31"}
    t2 = {**t1, "2": "3"}
    _write(data / "betslips.jsonl",
           _zucai_slip("26092-T1", "shengfucai", "26092", t1) + "\n"
           + _zucai_slip("26092-T2", "shengfucai", "26092", t2) + "\n")
    _write(data / "zucai" / "official-prizes.json", {"issues": {"26092": {
        "sfc_first": {"stake_count": 3, "stake_amount": 2105873.0},
        "sfc_second": {"stake_count": 363, "stake_amount": 7458.0}}}})

    encode_zucai_issue(data, "26092", now="t")

    rows = {r["id"]: r for r in json.loads(
        (data / "scoreboard.json").read_text("utf-8"))["tickets"]["26092"]["slips"]}
    assert rows["26092-T1"]["stake"] == rows["26092-T2"]["stake"] == 8
    assert rows["26092-T1"]["payout"] == 2 * 2105873 + 2 * 7458 == 4226662
    assert "中 2/4 注" in rows["26092-T1"]["result"] and "二等 2 注" in rows["26092-T1"]["result"]
    assert rows["26092-T2"]["payout"] == 14916.0
    assert rows["26092-T2"]["dead_legs"] == ["2"] and "二等 2 注" in rows["26092-T2"]["result"]


def test_zucai_encode_takes_the_renjiu_prize_from_the_official_cache_when_none_is_given(tmp_path):
    """2026-11-23：`retro encode --issue` 不带 --prize-per-note 时任九票一律留待结（全死的也是），
    要人去官方页抄单注。官方奖金缓存里有这一期就用它；没有才留待结。"""
    import json

    from nutmeg.decision.precheck import build_slip, register_reviewed
    from nutmeg.decision.retro_encoder import encode_zucai_issue, renjiu_prize

    zdir = tmp_path / "zucai"
    zdir.mkdir()
    draw = "3 3 3 1 0 3 1 3 3 3 0 3 1 0"
    (zdir / "official-results.json").write_text(json.dumps({"26168": draw}), encoding="utf-8")
    register_reviewed(build_slip(slip_id="26168-T9", channel="renjiu", placed_at="2026-11-22",
                                 faces="3 3 3 1 0 3 1 3 3 - - - - -", issue="26168"), tmp_path)
    assert renjiu_prize(tmp_path, "26168") is None
    assert encode_zucai_issue(tmp_path, "26168")["net"] is None           # 缓存没有：留待结
    (zdir / "official-prizes.json").write_text(json.dumps({"issues": {"26168": {
        "results": draw, "renjiu": {"stake_count": 3139, "stake_amount": 3660.0}}}}),
        encoding="utf-8")
    assert renjiu_prize(tmp_path, "26168") == 3660.0
    assert encode_zucai_issue(tmp_path, "26168")["net"] == 3660.0 - 2     # 9/9 单注，票价 ¥2
    # 给了以给的为准
    assert encode_zucai_issue(tmp_path, "26168", prize_per_note=100.0)["net"] == 98.0
