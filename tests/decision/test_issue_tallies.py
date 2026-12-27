"""期计数账的结构化存放（P-090f8ff0，Jun 2026-11-23 签 b）：每期每个计数项一条记录，
累计由命令算。"""
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import issue_tallies as it
from nutmeg.interfaces.cli import app

runner = CliRunner()


def test_upsert_keeps_one_record_per_issue_and_counter_and_summary_adds_up(tmp_path):
    ledger = tmp_path / "issue-tallies.jsonl"
    it.upsert(ledger, it.record("≤26161", "d1_flag_direction", hits=25, total=42, note="迁移"))
    it.upsert(ledger, it.record("26167", "d1_flag_direction", hits=2, total=5, note="草稿"))
    it.upsert(ledger, it.record("26167", "d1_flag_direction", hits=3, total=5, note="正差五格"))
    it.upsert(ledger, it.record("26166", "d1_flag_direction", note="三格，方向没记"))

    rows = it.load(ledger)
    assert [(r["issue"], r["hits"]) for r in rows] == [
        ("≤26161", 25), ("26166", None), ("26167", 3)]
    s = it.summary(rows)["d1_flag_direction"]
    # 计入累计的期数不含迁移基线，也不含只有文字的那一期
    assert (s["hits"], s["total"], s["issues"], s["text_only"]) == (28, 47, 1, 1)


def test_a_counter_outside_the_closed_vocabulary_is_rejected():
    with pytest.raises(ValueError, match="没有这个计数项"):
        it.record("26168", "brand_new_count", hits=1, total=1)
    with pytest.raises(ValueError, match="成对"):
        it.record("26168", "d1_flag_direction", hits=1)


def _issue(zdir: Path, issue: str, results: str) -> None:
    zdir.mkdir(parents=True, exist_ok=True)
    (zdir / "official-results.json").write_text(json.dumps({issue: results}), encoding="utf-8")
    fair = {"home": 0.60, "draw": 0.25, "away": 0.15}
    (zdir / f"{issue}-legs-base.json").write_text(json.dumps(
        {"legs": {str(n): {"fair": fair} for n in range(1, 15)}}), encoding="utf-8")
    nine = {str(n): "3" for n in range(1, 10)}
    (zdir / f"{issue}-draft.json").write_text(json.dumps({"candidates": [
        {"label": "初稿", "channel": "renjiu", "faces": nine},
        {"label": "参考·丢光C档形", "channel": "renjiu", "faces": {**nine, "9": "0"}},
        {"label": "初稿", "channel": "shengfucai", "faces": {str(n): "3" for n in range(1, 15)}},
    ]}), encoding="utf-8")
    rows = [{"no": str(n), "tier": "D", "k": None} for n in range(1, 15)]
    rows[0] = {"no": "1", "tier": "B", "k": 1}          # 开主胜＝热门开
    rows[1] = {"no": "2", "tier": "b", "k": 1}          # 开平＝热门没开
    rows[2] = {"no": "3", "tier": "b", "k": 4}          # 作废，不计
    rows[3] = {"no": "4", "tier": "A", "k": 5}          # A 档不在这本账里
    (zdir / f"{issue}-packet.json").write_text(json.dumps(
        {"main_shape": {"label": "W2", "faces": {**nine, "2": "30"}}, "rows": rows}),
        encoding="utf-8")


def test_mechanical_counters_come_from_the_packet_the_draft_and_the_official_draw(tmp_path):
    _issue(tmp_path, "26999", "3 1 * 3 3 3 3 3 3 0 0 0 0 0")

    got = {r["counter"]: r for r in it.mechanical(tmp_path, "26999")}

    assert (got["shape.d0"]["hits"], got["shape.d0"]["total"]) == (0, 1)      # 死 2·3 开平
    assert "8/9" in got["shape.d0"]["note"] and "2·3" in got["shape.d0"]["note"]
    assert got["shape.main"]["hits"] == 0
    assert "shape.drop_c" not in got            # 2026-12-14 Jun 淘汰丢光 C：draft.json 里有也不再记
    assert "shape.white_line" not in got                                       # 这期没有白防线形
    assert (got["licence.k1"]["hits"], got["licence.k1"]["total"]) == (1, 2)
    assert "licence.k4" not in got and "licence.k5" not in got


def test_mechanical_counters_are_empty_until_the_official_draw_exists(tmp_path):
    _issue(tmp_path, "26999", "3 1 * 3 3 3 3 3 3 0 0 0 0 0")
    (tmp_path / "official-results.json").write_text("{}", encoding="utf-8")
    assert it.mechanical(tmp_path, "26999") == []


def test_cli_adds_a_count_and_shows_the_running_total(tmp_path):
    ledger = tmp_path / "t.jsonl"
    it.upsert(ledger, it.record("≤26161", "c_excluded_open", hits=21, total=51, note="迁移"))
    r = runner.invoke(app, ["retro", "tally", "add", "--issue", "26167", "--counter",
                            "c_excluded_open", "--hits", "2", "--total", "5", "--note",
                            "3 排客开客、12 排平开平", "--ledger", str(ledger)])
    assert r.exit_code == 0, r.output
    r = runner.invoke(app, ["retro", "tally", "show", "--counter", "c_excluded_open",
                            "--ledger", str(ledger)])
    assert r.exit_code == 0, r.output
    assert "23/56" in r.output and "26167" in r.output


# ---------------------------------------------------------------------------
# 2026-11-23：条件逐条的账（Jun 批「逐条结构化采集」）与 k/5 分档
# ---------------------------------------------------------------------------

def test_parse_marks_reads_the_condition_cell_and_refuses_partial_ones():
    cell = "B 六条件 3/6：① ✗ 近 2 场失 7 ② ✓ 对手 xG 0.6 ③ ✓ ④ ? 名单停售后 ⑤ ✗ 打架 ⑥ ✓"
    assert it.parse_marks(cell, 6) == {"1": "✗", "2": "✓", "3": "✓", "4": "?", "5": "✗", "6": "✓"}
    assert it.parse_marks("C 五条件 2/5（③⑤）：① ✗ ② ✗ ③ ✓ ④ ✗ ⑤ ✓ 客 21.9", 5) == {
        "1": "✗", "2": "✗", "3": "✓", "4": "✗", "5": "✓"}
    assert it.parse_marks("4/6（缺 ①④）", 6) == {}
    assert it.parse_marks("① ✓ ② ✓ ③ ✓", 6) == {}


def test_mechanical_counts_each_condition_and_the_five_condition_tiers(tmp_path):
    _issue(tmp_path, "26999", "3 1 * 3 3 3 3 3 3 0 0 0 0 0")
    path = tmp_path / "26999-packet.json"
    doc = json.loads(path.read_text("utf-8"))
    doc["rows"][0] = {"no": "1", "tier": "B", "k": 4, "n": 5,              # 开主胜＝热门开
                      "marks": {"1": "✓", "2": "✓", "3": "✓", "4": "✗", "5": "✓"}}
    doc["rows"][1] = {"no": "2", "tier": "b", "k": 1, "n": 5,              # 开平＝热门没开
                      "marks": {"1": "✗", "2": "✗", "3": "✗", "4": "?", "5": "✓"}}
    doc["rows"][3] = {"no": "4", "tier": "b", "k": 3, "n": 6,              # 旧口径：只有文字
                      "cond": "① ✓ ② ✗ ③ ✗ ④ ✗ ⑤ ✓ ⑥ ✓"}
    doc["rows"][4] = {"no": "5", "tier": "C", "k": 2, "n": 5,
                      "marks": {"1": "✗", "2": "✗", "3": "✓", "4": "✗", "5": "✓"}}
    path.write_text(json.dumps(doc, ensure_ascii=False), "utf-8")

    got = {r["counter"]: r for r in it.mechanical(tmp_path, "26999")}

    assert (got["licence5.k4"]["hits"], got["licence5.k4"]["total"]) == (1, 1)
    assert (got["licence5.k1"]["hits"], got["licence5.k1"]["total"]) == (0, 1)
    assert (got["licence.k3"]["hits"], got["licence.k3"]["total"]) == (1, 1)      # 旧口径照旧记
    # ①：成立的两场（1、4）热门都开；不成立的一场（2）没开
    assert (got["cond.b1.pass"]["hits"], got["cond.b1.pass"]["total"]) == (2, 2)
    assert (got["cond.b1.fail"]["hits"], got["cond.b1.fail"]["total"]) == (0, 1)
    # ④：「?」按不成立记
    assert (got["cond.b4.fail"]["hits"], got["cond.b4.fail"]["total"]) == (2, 3)
    assert "cond.b4.pass" not in got
    assert "cond.b6.pass" not in got                      # ⑥ 不进逐条的账
    assert (got["cond.c3.pass"]["hits"], got["cond.c3.pass"]["total"]) == (1, 1)
    assert "1✓" in got["cond.b1.pass"]["note"] and "4✓" in got["cond.b1.pass"]["note"]


def test_bottom_warning_counter_is_recorded_for_both_count_conventions(tmp_path):
    """底部警告格（F21 监测的同一个定义）：①–⑤ 全不成立。旧口径由文字解析出来。"""
    _issue(tmp_path, "26999", "3 1 * 3 3 3 3 3 3 0 0 0 0 0")
    path = tmp_path / "26999-packet.json"
    doc = json.loads(path.read_text("utf-8"))
    doc["rows"][0] = {"no": "1", "tier": "B", "k": 1, "n": 6,
                      "cond": "① ✗ ② ✗ ③ ✗ ④ ? ⑤ ✗ ⑥ ✓"}
    doc["rows"][1] = {"no": "2", "tier": "b", "k": 0, "n": 5,
                      "marks": {"1": "✗", "2": "✗", "3": "✗", "4": "✗", "5": "✗"}}
    doc["rows"][3] = {"no": "4", "tier": "B", "k": 1, "n": 5,
                      "marks": {"1": "✗", "2": "✗", "3": "✗", "4": "✗", "5": "✓"}}
    path.write_text(json.dumps(doc, ensure_ascii=False), "utf-8")

    got = {r["counter"]: r for r in it.mechanical(tmp_path, "26999")}

    assert (got["licence.bottom"]["hits"], got["licence.bottom"]["total"]) == (1, 2)
    assert (got["licence.rest"]["hits"], got["licence.rest"]["total"]) == (1, 1)


def test_recomputing_an_issue_replaces_all_of_its_mechanical_counters(tmp_path):
    """重算要整期替换：定义改了以后不再出现的机械计数不能留着旧记录（2026-11-23 实际发生）。
    手工记的计数项不动，别的期不动。"""
    ledger = tmp_path / "t.jsonl"
    it.upsert(ledger,
              it.record("26999", "licence.bottom", hits=3, total=3, note="旧定义留下的"),
              it.record("26999", "cond.b1.pass", hits=1, total=1),
              it.record("26999", "upset_weak_flip", hits=1, total=2, note="手工记的"),
              it.record("26998", "licence.bottom", hits=0, total=1))

    it.replace_mechanical(ledger, "26999", [it.record("26999", "licence.rest", hits=2, total=2)])

    got = {(r["issue"], r["counter"]) for r in it.load(ledger)}
    assert got == {("26999", "licence.rest"), ("26999", "upset_weak_flip"),
                   ("26998", "licence.bottom")}


def test_per_issue_rows_already_inside_the_migrated_baseline_are_not_counted_twice(tmp_path):
    """2026-11-23：`shape.d0` 的基线行记的是 26149–26161 共 13 期，回跑 `tally auto` 又给
    26152–26161 各写了一条逐期行，累计读成 10/30（应为 6/20）。基线有数的计数项，
    期号不晚于基线末期的逐期行只留作明细，不进累计。"""
    ledger = tmp_path / "issue-tallies.jsonl"
    it.upsert(ledger,
              it.record("≤26161", "shape.d0", hits=4, total=13, note="26149–26161"),
              it.record("26160", "shape.d0", hits=0, total=1),
              it.record("26161", "shape.d0", hits=1, total=1),
              it.record("26162", "shape.d0", hits=1, total=1),
              # 基线只有文字的计数项：逐期行是唯一的数，照常累计
              it.record("≤26161", "sale_day_recheck", note="旧账只有文字"),
              it.record("26159", "sale_day_recheck", hits=1, total=3),
              # 没有基线的计数项：照常累计
              it.record("26155", "licence.k4", hits=2, total=2))
    rows = it.load(ledger)
    s = it.summary(rows)
    assert (s["shape.d0"]["hits"], s["shape.d0"]["total"], s["shape.d0"]["issues"]) == (5, 14, 1)
    assert [r["issue"] for r in s["shape.d0"]["in_baseline"]] == ["26160", "26161"]
    assert (s["sale_day_recheck"]["hits"], s["sale_day_recheck"]["total"]) == (1, 3)
    assert (s["licence.k4"]["hits"], s["licence.k4"]["total"]) == (2, 2)
    text = it.render(rows, counter="shape.d0")
    assert "累计 5/14（1 期＋迁移基线）" in text
    assert "26161 1/1" in text and "已在基线内" in text


# ---------------------------------------------------------------------------
# 2026-12-08（26177 复盘提议 3，Jun 选「加」）：实票的两项计数
# ---------------------------------------------------------------------------

_A = "3 3 3 3 3 3 3 3 3 * * * * *"            # 场 1–9 全单主
_B = "3 31 30 310 * * * * * 3 3 0 30 10"       # 与 A 共有 1–4：只有 1 一起排掉 10（40%）


def _bought(data_dir: Path, slip_id: str, faces: str, *, fair=True, trial=False) -> None:
    from nutmeg.decision.betslip import register_slip
    from nutmeg.decision.precheck import build_slip

    price = {str(n): {"home": 0.60, "draw": 0.25, "away": 0.15} for n in range(1, 15)}
    register_slip(data_dir, build_slip(
        slip_id=slip_id, channel="renjiu", placed_at="2026-12-04", faces=faces, issue="26999",
        fair=price if fair else {}, trial=trial, data_dir=data_dir))


def test_ticket_counters_count_shared_excluded_faces_and_d_tier_picks(tmp_path):
    zdir = tmp_path / "zucai"
    _issue(zdir, "26999", "0 1 * 3 3 3 3 3 3 0 0 0 0 0")
    _bought(tmp_path, "26999-T1", _A)
    _bought(tmp_path, "26999-T2", _B)
    _bought(tmp_path, "26999-B1", _A.replace("3 3 3 3 3 3 3 3 3", "1 1 1 1 1 1 1 1 1"),
            trial=True)                                   # 试玩票不算

    got = {r["counter"]: r for r in it.mechanical(zdir, "26999")}

    shared = got["tickets.shared_excluded_open"]
    assert (shared["hits"], shared["total"]) == (1, 1)    # 1 排 10（40%）开 0
    assert shared["note"].startswith("2 张实票：1排10 40% 开0✓")
    assert "按价期望开出 0.40" in shared["note"]
    d = got["tickets.d_in_nine"]                           # D 档：5–14（packet 档）
    # T1 5–9 单主都开主 5/5；T2 10·3 ✗、11·3 ✗、12·0 ✓、13·30 ✓、14·10 ✓
    assert (d["hits"], d["total"]) == (8, 10)
    assert "T1·5(3) 开3✓" in d["note"] and "T2·10(3) 开0✗" in d["note"]


def test_ticket_counters_write_unknown_instead_of_guessing(tmp_path):
    zdir = tmp_path / "zucai"
    _issue(zdir, "26999", "0 1 * 3 3 3 3 3 3 0 0 0 0 0")
    _bought(tmp_path, "26999-T1", _A)
    _bought(tmp_path, "26999-T2", _B, fair=False)          # 票上没有 fair

    got = {r["counter"]: r for r in it.mechanical(zdir, "26999")}
    assert got["tickets.shared_excluded_open"]["hits"] is None
    assert got["tickets.shared_excluded_open"]["note"].startswith("unknown：场 1、2、3、4")

    rows = it.ticket_tallies(tmp_path, "26999", "0 1 * 3 3 3 3 3 3 0 0 0 0 0".split(),
                             packet={}, legs={})          # 档位无处可读
    d = next(r for r in rows if r["counter"] == "tickets.d_in_nine")
    assert d["hits"] is None and d["note"].startswith("unknown：档位读不到")


def test_ticket_counters_need_two_bought_tickets_for_the_shared_count(tmp_path):
    zdir = tmp_path / "zucai"
    _issue(zdir, "26999", "0 1 * 3 3 3 3 3 3 0 0 0 0 0")
    _bought(tmp_path, "26999-T1", _A)
    got = {r["counter"] for r in it.mechanical(zdir, "26999")}
    assert "tickets.shared_excluded_open" not in got and "tickets.d_in_nine" in got
    assert "tickets." in it.MECHANICAL_PREFIXES          # 整期重算会一起替换


def test_pick_and_the_two_draw_counters_are_mechanical(tmp_path):
    _issue(tmp_path, "26999", "3 1 * 1 3 1 3 1 3 0 0 0 0 0")
    doc = json.loads((tmp_path / "26999-packet.json").read_text("utf-8"))
    doc["pick"] = {"faces": {str(n): "31" for n in range(1, 10)}}
    for i, row in enumerate(doc["rows"]):
        row["draw_rank"] = f"第 {i + 1}/14，估计 30%"
    doc["rows"][1]["draw_read"] = {"tier": "最像平", "reason": "a"}        # 开平 ✓
    doc["rows"][2]["draw_read"] = {"tier": "有明确平局理由", "reason": "b"}  # 作废，不计
    doc["rows"][4]["draw_read"] = {"tier": "有明确平局理由", "reason": "c"}  # 开主胜 ✗
    doc["rows"][5]["draw_read"] = {"tier": "不像平", "reason": "d"}         # 不在前两档
    (tmp_path / "26999-packet.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")

    got = {r["counter"]: r for r in it.mechanical(tmp_path, "26999")}
    assert (got["shape.pick"]["hits"], got["shape.pick"]["total"]) == (1, 1)
    assert (got["draw_read_top2"]["hits"], got["draw_read_top2"]["total"]) == (1, 2)
    # 前 7 位：1–7 场，3 作废；开平的是 2、4、6
    assert (got["draw_rank_top7"]["hits"], got["draw_rank_top7"]["total"]) == (3, 6)
    assert "旁车 draw_rank 名次" in got["draw_rank_top7"]["note"]


def test_draw_rank_falls_back_to_the_market_and_hand_records_win(tmp_path):
    _issue(tmp_path, "26999", "3 1 * 1 3 1 3 1 3 0 0 0 0 0")
    got = {r["counter"]: r for r in it.mechanical(tmp_path, "26999")}
    assert "draw_read_top2" not in got                                   # 一行都没写定稿
    assert "按市场平局概率排" in got["draw_rank_top7"]["note"]
    ledger = tmp_path / "issue-tallies.jsonl"
    it.upsert(ledger, it.record("26999", "draw_rank_top7", hits=2, total=7, note="手记"))
    it.replace_mechanical(ledger, "26999", it.mechanical(tmp_path, "26999"))
    rows = [r for r in it.load(ledger) if r["counter"] == "draw_rank_top7"]
    assert [r["note"] for r in rows] == ["手记"]
    ledger.unlink()
    it.replace_mechanical(ledger, "26999", it.mechanical(tmp_path, "26999"))
    it.replace_mechanical(ledger, "26999", it.mechanical(tmp_path, "26999"))
    rows = [r for r in it.load(ledger) if r["counter"] == "draw_rank_top7"]
    assert len(rows) == 1 and rows[0]["source"].startswith(it.AUTO_SOURCE)


def test_veto_two_gates_and_c_draw_counters_are_mechanical(tmp_path):
    """2026-12-14 Jun：否决项（有/无）、两道门、C 档平局三个计数项由 `retro tally auto` 算。"""
    _issue(tmp_path, "26999", "3 1 * 3 3 3 3 3 3 0 0 0 0 0")
    fair = {"home": 0.60, "draw": 0.25, "away": 0.15}
    clean = {"anchor_integrity": "pass", "license_questions": {
        "q5_no_rotation_window": True, "q3a_opponent_scores": True}, "_hole": {"side": "home"}}
    legs = {str(n): {"fair": fair} for n in range(1, 15)}
    legs["1"] = {"fair": fair, **clean}                                   # 无否决、两道门开
    legs["2"] = {"fair": fair, **clean, "anchor_integrity": "fail",       # 锚方 fail
                 "_hole": {"side": "away"}}
    (tmp_path / "26999-legs-base.json").write_text(json.dumps({"legs": legs}), "utf-8")
    path = tmp_path / "26999-packet.json"
    doc = json.loads(path.read_text("utf-8"))
    doc["rows"][0] = {"no": "1", "tier": "B", "k": 2, "n": 5}             # 开主胜
    doc["rows"][1] = {"no": "2", "tier": "b", "k": 3, "n": 5}             # 开平
    doc["rows"][4] = {"no": "5", "tier": "C", "k": 1, "n": 5}             # 开主胜
    doc["rows"][5] = {"no": "6", "tier": "C", "k": 0, "n": 5}             # 开主胜
    path.write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    (tmp_path / "official-results.json").write_text(
        json.dumps({"26999": "3 1 * 3 3 3 3 3 3 0 0 0 0 0"}), encoding="utf-8")

    got = {r["counter"]: r for r in it.mechanical(tmp_path, "26999")}

    assert (got["veto.none"]["hits"], got["veto.none"]["total"]) == (1, 1)
    assert (got["veto.any"]["hits"], got["veto.any"]["total"]) == (0, 1)
    assert (got["gates2.yes"]["hits"], got["gates2.yes"]["total"]) == (1, 1)
    assert (got["gates2.no"]["hits"], got["gates2.no"]["total"]) == (0, 1)
    assert (got["draw.c"]["hits"], got["draw.c"]["total"]) == (0, 2)
    assert "市场平局 P 合计 0.50" in got["draw.c"]["note"]
    assert {"veto.", "gates2.", "draw."} <= set(it.MECHANICAL_PREFIXES)


def test_fatigue_two_step_is_its_own_family_from_26185(tmp_path):
    """翻车两步（2026-12-15）：≥57% 热门按两步读数分组记热门开出，26185 起；不动 veto / gates2。"""
    z = tmp_path / "zucai"
    z.mkdir()
    rows = [{"no": str(n), "tier": "D"} for n in range(1, 15)]
    fair = {"home": 0.70, "draw": 0.18, "away": 0.12}
    leg = {"fair": fair, "license_questions": {"q3a_opponent_scores": True},
           "strength_balance": {"underdog_path": {"side": "away", "exists": True,
                                                  "strength": "real", "routes": ["快速反击"]}}}
    legs = {str(n): {"fair": {"home": 0.4, "draw": 0.3, "away": 0.3}} for n in range(1, 15)}
    legs["1"] = legs["2"] = leg
    load = {"1": {"key": "x-1", "home_load": {"rest_days": 3, "matches_14d": 4},
                  "away_load": {"rest_days": 6, "matches_14d": 2}},
            "2": {"key": "x-2", "home_load": {"rest_days": 6, "matches_14d": 2},
                  "away_load": {"rest_days": 6, "matches_14d": 2}}}
    for issue in ("26184", "26185"):
        (z / f"{issue}-packet.json").write_text(json.dumps({"rows": rows}), "utf-8")
        (z / f"{issue}-legs-base.json").write_text(json.dumps({"legs": legs}), "utf-8")
        (z / f"{issue}-team-load.json").write_text(json.dumps({"rows": load}), "utf-8")
    (z / "official-results.json").write_text(json.dumps(
        {"26184": "0 3 3 3 3 3 3 3 3 3 3 3 3 3", "26185": "0 3 3 3 3 3 3 3 3 3 3 3 3 3"}), "utf-8")
    assert not [r for r in it.mechanical(z, "26184") if r["counter"].startswith("fatigue2.")]
    got = {r["counter"]: r for r in it.mechanical(z, "26185")
           if r["counter"].startswith("fatigue2.")}
    # 场 1 疲劳高（短休·少休 + 密集，两条已够）× 能抓，开了客胜；
    # 场 2 台账看不累，但没有研究原件（上一场、轮换都缺）→ 缺，不记进「不疲劳」（12-15 晚改严）
    assert (got["fatigue2.yes"]["hits"], got["fatigue2.yes"]["total"]) == (0, 1)
    assert (got["fatigue2.hh"]["hits"], got["fatigue2.hh"]["total"]) == (0, 1)
    assert "fatigue2.no" not in got and "fatigue2.unknown" not in got
    assert got["fatigue2.yes"]["expected"] == pytest.approx(0.70, abs=1e-3)
    assert "fatigue2." in it.MECHANICAL_PREFIXES


def test_licensed_singles_count_draws_and_the_draw_flip_from_26185(tmp_path):
    """2026-12-15 Jun「许可单开平从 26185 起单独计数」：分母＝当期许可口径可单且默认面是单的场；
    单面开出（接手记 licensed_dan_open）、开平、研究翻车面写平的开平，都带市场预期；旧期不记。"""
    results = "1 3 * 3 1 3 3 3 3 0 0 0 0 0"
    clean = {"anchor_integrity": "pass", "license_questions": {"q5_no_rotation_window": True}}
    fair = {"home": 0.60, "draw": 0.25, "away": 0.15}
    legs = {str(n): {"fair": fair, **clean} for n in range(1, 15)}
    legs["4"] = {**legs["4"], "anchor_integrity": "fail"}                      # 否决
    rows = [{"no": str(n), "tier": "D", "k": None, "n": None, "default": "310"}
            for n in range(1, 15)]
    rows[0] = {"no": "1", "tier": "B", "k": 5, "n": 5, "default": "3",
               "flip": "弱方·弱·价内·低位拖平 → 1(25)"}                         # 开平
    rows[1] = {"no": "2", "tier": "b", "k": 4, "n": 5, "default": "3",
               "c1": {"path": "弱方·真实·价内 → 0(15)"}}                        # 开 3
    rows[2] = {"no": "3", "tier": "B", "k": 5, "n": 5, "default": "3"}         # 作废，不计
    rows[3] = {"no": "4", "tier": "B", "k": 5, "n": 5, "default": "3"}         # 锚方 fail 否决
    rows[4] = {"no": "5", "tier": "B", "k": 3, "n": 5, "default": "3"}         # 开平；翻车面缺
    rows[5] = {"no": "6", "tier": "B", "k": 5, "n": 5, "default": "31"}        # 双，不计

    got = {r["counter"]: r for r in it.licence_single_tallies(
        "26185", {"rows": rows}, legs, results.split())}
    one = got["licence.single"]
    assert (one["hits"], one["total"]) == (1, 3) and one["expected"] == pytest.approx(1.8)
    draw = got["licence.single_draw"]
    assert (draw["hits"], draw["total"]) == (2, 3) and draw["expected"] == pytest.approx(0.75)
    flip = got["licence.single_draw_flip1"]
    assert (flip["hits"], flip["total"]) == (1, 1) and flip["expected"] == pytest.approx(0.25)
    assert "翻车面读不到 5" in flip["note"]
    assert all(k.startswith(it.MECHANICAL_PREFIXES) for k in got)
    assert it.licence_single_tallies("26184", {"rows": rows}, legs, results.split()) == []

    only_missing = [r for r in rows if r["no"] != "1"]
    gap = {r["counter"]: r for r in it.licence_single_tallies(
        "26185", {"rows": only_missing}, legs, results.split())}["licence.single_draw_flip1"]
    assert gap["hits"] is None and "翻车面读不到 5" in gap["note"]


def _upset_issue(zdir: Path, issue: str, results: str) -> None:
    """翻车形状：1 主 60 开平（标真实、写平）、2 主 60 开客（标弱、写平）、3 作废、4 平局是模态
    开客（不计）、5 主 60 开主（没翻）、6 主 60 开平（翻车面列认不出标签，研究写 weak；写两面）、
    7 legs-base 没有，旁车 market 客 50 开主（标强、写主）；其余主 60 开主。"""
    _issue(zdir, issue, results)
    legs = json.loads((zdir / f"{issue}-legs-base.json").read_text(encoding="utf-8"))["legs"]
    legs["4"] = {"fair": {"home": 0.30, "draw": 0.40, "away": 0.30}}
    legs["6"]["strength_balance"] = {"underdog_path": {"strength": "weak"}}
    del legs["7"]
    (zdir / f"{issue}-legs-base.json").write_text(json.dumps({"legs": legs}), encoding="utf-8")
    rows = [{"no": str(n), "tier": "D", "k": None} for n in range(1, 15)]
    rows[0]["flip"] = "乙·真实·价内·低位拖平 → 1(25)"
    rows[1]["flip"] = "乙·弱·价内·定位球 → 1(25)"
    rows[5]["flip"] = "乙·价内 → 研究第二面 1(25)／系统第二面 0(15)"
    rows[6].update(flip="甲·强·价内·主场 → 3(30)", market={"3": 30.0, "1": 20.0, "0": 50.0})
    (zdir / f"{issue}-packet.json").write_text(json.dumps({"rows": rows}), encoding="utf-8")


def test_upset_shape_is_counted_by_the_machine_from_26161(tmp_path):
    """Jun 2026-12-15「翻车形状改成机器自动记并补齐」：模态没开＝翻车，开平记平、开第三面记负，
    标弱 / 标真实分开；平局是模态、作废场不计；26161 以前的期是手记，不回算。"""
    _upset_issue(tmp_path, "26999", "1 0 * 0 3 1 3 3 3 3 3 3 3 3")
    got = {r["counter"]: r for r in it.mechanical(tmp_path, "26999")
           if r["counter"].startswith("upset_shape.")}
    assert {k: (r["hits"], r["total"]) for k, r in got.items()} == {
        "upset_shape.all": (2, 4), "upset_shape.weak": (1, 2), "upset_shape.real": (1, 1)}
    note = got["upset_shape.all"]["note"]
    assert note.startswith("平 2 / 负 2：1 模3·60→1 写1✓ 真实、2 模3·60→0 写1✗ 弱")
    assert "6 模3·60→1 写两面 弱(研究)" in note and "7 模0·50→3 写3✓ 强" in note
    assert "写面对 2/3" in note and "平局为模态不计 4" in note
    assert all(r["source"].startswith(it.AUTO_SOURCE) for r in got.values())

    _upset_issue(tmp_path, "26160", "1 0 * 0 3 1 3 3 3 3 3 3 3 3")
    assert not [r for r in it.mechanical(tmp_path, "26160")
                if r["counter"].startswith("upset_shape.")]


def test_upset_shape_hand_records_survive_recompute_and_only_backfill(tmp_path):
    _upset_issue(tmp_path, "26999", "1 0 * 0 3 1 3 3 3 3 3 3 3 3")
    ledger = tmp_path / "issue-tallies.jsonl"
    it.upsert(ledger, it.record("26999", "upset_shape.all", hits=3, total=5, note="手记",
                                source="scoreboard.tags.upset_shape"),
              it.record("26999", "shape.d0", hits=0, total=1, note="旧"))
    it.replace_mechanical(ledger, "26999", it.mechanical(tmp_path, "26999"))
    rows = {r["counter"]: r for r in it.load(ledger)}
    assert rows["upset_shape.all"]["note"] == "手记"                 # 手记的不覆盖
    assert rows["upset_shape.real"]["hits"] == 1                      # 没手记的照写

    ledger.unlink()
    it.upsert(ledger, it.record("26999", "shape.d0", hits=0, total=1, note="旧"))
    result = runner.invoke(app, ["retro", "tally", "auto", "--issue", "26999", "--zucai-dir",
                                 str(tmp_path), "--ledger", str(ledger), "--only", "upset_shape."])
    assert result.exit_code == 0, result.output
    rows = {r["counter"]: r for r in it.load(ledger)}
    assert rows["shape.d0"]["note"] == "旧"                            # 只回填这一族
    assert sorted(k for k in rows if k.startswith("upset_shape.")) == [
        "upset_shape.all", "upset_shape.real", "upset_shape.weak"]
    # 重跑同值覆盖，不重复
    runner.invoke(app, ["retro", "tally", "auto", "--issue", "26999", "--zucai-dir",
                        str(tmp_path), "--ledger", str(ledger), "--only", "upset_shape."])
    assert len([r for r in it.load(ledger) if r["counter"] == "upset_shape.all"]) == 1


def test_every_family_the_machine_counts_is_cleared_on_a_recount(tmp_path):
    """`dropbasis.` / `cutorder.` / `quad.` 以前不在前缀表里：重算后不再出现的格会留着旧记录。"""
    from nutmeg.decision import double_basis, match_shape

    for key in (*double_basis.COUNTERS, *match_shape.COUNTERS):
        assert key.startswith(it.MECHANICAL_PREFIXES), key
    ledger = tmp_path / "t.jsonl"
    for key in ("dropbasis.none", "cutorder.cut", "quad.gap"):
        it.upsert(ledger, it.record("26190", key, hits=1, total=1, note="旧", source="x"))
        it.upsert(ledger, it.record("26189", key, hits=1, total=1, note="别的期", source="x"))
    it.replace_mechanical(ledger, "26190", [])
    assert {r["issue"] for r in it.load(ledger)} == {"26189"} and len(it.load(ledger)) == 3
