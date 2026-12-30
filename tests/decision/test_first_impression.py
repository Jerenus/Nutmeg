# ruff: noqa: E501
"""系统一盲看第一印象（F30，2026-12-22）：删价、侧车的计数版本、开球后不写、分析包一行、盲显示、结账。"""
import json

import pytest

from nutmeg.decision import first_impression as fi

ISSUE = "26990"
KICK = "2026-12-23 20:00"
BEFORE = "2026-12-23T10:00:00+08:00"
LATER = "2026-12-23T15:00:00+08:00"
AFTER = "2026-12-23T21:00:00+08:00"
CAL = {"a": 0.0, "b": 1.0}


@pytest.fixture
def cal(monkeypatch):
    monkeypatch.setattr(fi, "HAIKU_CAL", dict(CAL))
    monkeypatch.setattr(fi, "MARKET_CAL", dict(CAL))


def _research(**extra):
    doc = {"name": "H1-A1（意甲）", "captured_at": "2026-12-23T09:00:00+08:00",
           "price_given": {"home": 0.62, "draw": 0.23, "away": 0.15},
           "summary": "主队近况好，中轴齐整。市场给主队 62%，赔率 1.55。主队控球 60% 以上。",
           "strength_balance": {"home_state": "主队 5 轮 4 胜，xG 1.85。", "away_state": "客队缺两名中卫。",
                                "style_matchup": "主队压上，客队反击。亚盘让一球。",
                                "tactical_scenarios": ["主队先进球 2-0（约 45%）", "客队偷一球 1-1"]}}
    doc.update(extra)
    return doc


def _issue(tmp_path, n=1, *, kick=KICK, research=None):
    z = tmp_path / "zucai"
    z.mkdir(parents=True, exist_ok=True)
    (z / f"{ISSUE}-issue.json").write_text(json.dumps({
        "issue_id": ISSUE, "sale_deadline": "2026-12-23 19:00",
        "matches": [{"match_no": i, "home_team": f"H{i}", "away_team": f"A{i}", "competition": "意甲",
                     "kickoff_bj": kick} for i in range(1, n + 1)]}, ensure_ascii=False), "utf-8")
    (z / f"{ISSUE}-store-ids.json").write_text(json.dumps(
        {str(i): {"match_id": f"match-{i}"} for i in range(1, n + 1)}), "utf-8")
    paths = []
    for i in range(1, n + 1):
        rp = z / f"{ISSUE}-research-m{i}.json"
        rp.write_text(json.dumps(research or _research(), ensure_ascii=False), "utf-8")
        paths.append((rp, f"H{i}", f"A{i}"))
    return paths


class FakeCall:
    def __init__(self, *outs):
        self.outs = list(outs)
        self.seen = []

    def __call__(self, prompt, stdin):
        self.seen.append(stdin)
        out = self.outs.pop(0) if self.outs else {"favourite_wins": 0.5, "draw_if_not": 0.6,
                                                    "shape": "upset"}
        if isinstance(out, str):
            return None, out, {"model": fi.MODEL}
        return out, None, {"model": fi.MODEL, "cost_usd": 0.002}


# ---------------- 删价 ----------------

def test_price_sentences_are_cut_in_chinese_and_english_and_stats_are_kept():
    cut = ["市场给主队 62%。", "亚盘让一球，水位偏低。", "机构把主胜压到 1.55。", "初盘半球，终盘一球。",
           "主队先进球 2-0（约 45%）。", "The market has home at 55%.", "38.5%的fair根本不构成锚。",
           "半全场倾向胜/胜。", "这是一个大热门。", "35.6/27.5/36.9 三项接近。"]
    keep = ["主队 5 轮 4 胜，xG 1.85。", "主队控球 60% 以上，射门 15 次。", "客队缺两名中卫。",
            "主场比赛在大球场举行。", "Home pressed high and won 2-0."]
    for s in cut:
        assert fi.price_sentence(s), s
    for s in keep:
        assert not fi.price_sentence(s), s


def test_strip_block_reads_the_six_sections_only_and_counts_cuts():
    from nutmeg.decision.s1_model import text_block

    block = text_block(_research(market_snapshot={"fair_home": 0.62}))
    out, n, cut = fi.strip_block(block)
    body = fi.body_of(out)
    assert "62%" not in body and "1.55" not in body and "让一球" not in body and "45%" not in body
    assert "中轴齐整" in body and "xG 1.85" in body and "客队缺两名中卫" in body
    assert cut >= 3 and n > cut
    for pat in ("strict_price_words", "odds_numbers_non_stats"):
        assert not fi.AUDIT[pat].search(body)


# ---------------- 侧车：计数版本、重写另记、失败记缺、开球后不写 ----------------

def test_first_research_is_the_counted_version_and_rewrites_are_kept_apart(tmp_path, cal):
    targets = _issue(tmp_path)
    call = FakeCall({"favourite_wins": 0.70, "draw_if_not": 0.6, "shape": "one_sided"},
                    {"favourite_wins": 0.40, "draw_if_not": 0.6, "shape": "upset"})
    rep = fi.run_paths(targets, data_dir=tmp_path, now=BEFORE, call=call)
    assert rep["counted"] == 1 and rep["todo"] == 1
    assert "Favourite: home side." in call.seen[0] and "H1 vs A1" in call.seen[0]
    assert "62%" not in call.seen[0] and "1.55" not in call.seen[0]
    again = fi.run_paths(targets, data_dir=tmp_path, now=LATER, call=call)
    assert again["todo"] == 0 and len(call.seen) == 1                # 同一版研究不重问
    rp = targets[0][0]
    rp.write_text(json.dumps(_research(captured_at="2026-12-23T14:00:00+08:00"), ensure_ascii=False),
                  "utf-8")
    third = fi.run_paths(targets, data_dir=tmp_path, now=LATER, call=call)
    assert third["later"] == 1
    doc = json.loads(fi.sidecar_path(rp).read_text("utf-8"))
    assert doc["counted"]["raw"]["favourite_wins"] == 0.70          # 计数版本不动
    assert doc["counted"]["model"] == "claude-haiku-5-5" and doc["counted"]["prompt_fp"] == fi.PROMPT_FP
    assert doc["counted"]["strip_version"] == fi.STRIP_VERSION and doc["counted"]["kickoff"] == KICK
    assert doc["counted"]["match_id"] == "match-1" and doc["counted"]["written_at"].startswith("2026-12-23T")
    assert doc["later"][0]["raw"]["favourite_wins"] == 0.40
    assert fi.sidecar_path(rp).name == f"{ISSUE}-fi-m1.json"


def test_failures_are_recorded_as_missing_and_filled_on_the_next_refresh(tmp_path, cal):
    targets = _issue(tmp_path)
    call = FakeCall("limit", {"favourite_wins": 0.66, "draw_if_not": 0.5, "shape": "cagey"})
    rep = fi.run_paths(targets, data_dir=tmp_path, now=BEFORE, call=call)
    assert rep["missing"] == 1 and rep["failures"] == {"limit": 1} and rep["counted"] == 0
    doc = json.loads(fi.sidecar_path(targets[0][0]).read_text("utf-8"))
    assert doc["counted"] is None and doc["missing"][0]["failure"] == "limit"
    assert fi.line_for(fi.row_for(targets[0][0])).startswith("第一印象（盲看，未验证）：缺")
    rep = fi.run_paths(targets, data_dir=tmp_path, now=LATER, call=call)
    assert rep["counted"] == 1


def test_nothing_is_written_after_kickoff_or_without_a_favourite(tmp_path, cal):
    targets = _issue(tmp_path)
    call = FakeCall()
    rep = fi.run_paths(targets, data_dir=tmp_path, now=AFTER, call=call)
    assert rep["todo"] == 0 and not call.seen and not fi.sidecar_path(targets[0][0]).exists()
    flat = _issue(tmp_path / "flat", research=_research(price_given={"home": 0.38, "draw": 0.30,
                                                                     "away": 0.32}))
    rep = fi.run_paths(flat, data_dir=tmp_path / "flat", now=BEFORE, call=call)
    assert rep["todo"] == 0 and not call.seen
    # 锁内再查一次：问完时已经开球 → 不落盘
    plan = fi.plan_file(targets[0][0], data_dir=tmp_path, now=BEFORE)
    got = fi.write_result(targets[0][0], plan["record"], {"favourite_wins": 0.5, "draw_if_not": 0.5,
                                                          "shape": None}, None, {}, now=AFTER)
    assert got["status"] == "after_kickoff" and not fi.sidecar_path(targets[0][0]).exists()


def test_the_display_line_compares_with_the_market_after_frozen_recalibration(tmp_path, cal):
    targets = _issue(tmp_path)
    fi.run_paths(targets, data_dir=tmp_path, now=BEFORE,
                 call=FakeCall({"favourite_wins": 0.50, "draw_if_not": 0.6, "shape": "upset"}))
    row = fi.row_for(targets[0][0])
    assert row["stance"] == "看衰" and row["p_fi"] == pytest.approx(0.50)
    assert row["p_mkt"] == pytest.approx(fi.market_fav({"3": 0.62, "1": 0.23, "0": 0.15}, "3"))
    line = fi.line_for(row)
    assert line.startswith("第一印象（盲看，未验证）：热门胜 50%，市场 ") and line.endswith("→ 看衰")
    assert fi.stance(0.64, 0.66) == "一致" and fi.stance(0.71, 0.66) == "看好"


# ---------------- 读数：去重、冻结项、盲显示、只读一次 ----------------

def _rec(mid, kick, written, p_fi, mkt, fav="3", **kw):
    return {"counted": {"match_id": mid, "kickoff": kick, "written_at": written, "fav": fav,
                        "market_c": mkt, "raw": {"favourite_wins": p_fi, "draw_if_not": 0.5,
                                                 "shape": "upset"},
                        "fair": {"3": mkt, "1": 0.25, "0": 1 - mkt - 0.25},
                        "model": fi.MODEL, "prompt_fp": fi.PROMPT_FP,
                        "strip_version": fi.STRIP_VERSION, **kw}}


def test_counted_rows_dedupe_by_match_and_drop_late_or_foreign_versions(cal):
    docs = [_rec("m1", "2026-12-24T20:00:00+08:00", "2026-12-24T10:00:00+08:00", 0.5, 0.6),
            _rec("m1", "2026-12-24T20:00:00+08:00", "2026-12-24T09:00:00+08:00", 0.7, 0.6),
            _rec("m2", "2026-12-24T20:00:00+08:00", "2026-12-24T21:00:00+08:00", 0.5, 0.6),
            _rec("m3", "2026-12-24T20:00:00+08:00", "2026-12-24T09:00:00+08:00", 0.5, 0.6,
                 model="claude-other"),
            _rec("m4", "2026-12-22T20:00:00+08:00", "2026-12-22T09:00:00+08:00", 0.5, 0.6)]
    rows = fi.counted_rows(docs, ids={}, date_from="2026-12-23", date_to="2028-06-30")
    assert [r["match_id"] for r in rows] == ["m1"] and rows[0]["raw"]["favourite_wins"] == 0.7


def _side(key, mid, home, away, kick, written, p_fi=0.8):
    return _rec(mid, kick, written, p_fi, 0.6, key=key, home=home, away=away)


def _twins(tmp_path, docs, *, channel=None, rows=()):
    """`channel`：{期: {竞彩 id: 场号}}；`rows`：样本表的行。返回 (计数的场, ids)。"""
    (tmp_path / "zucai").mkdir(exist_ok=True)
    for issue, doc in (channel or {}).items():
        (tmp_path / "zucai" / f"{issue}-channel-map.auto.json").write_text(json.dumps(doc), "utf-8")
    table = tmp_path / "samples.jsonl"
    table.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")
    ids = fi.match_ids(docs, data_dir=tmp_path, samples=table)
    return fi.counted_rows(docs, ids=ids, date_from="2026-12-23", date_to="2028-06-30"), ids


Z_KICK, J_KICK = "2026-12-26 23:00", "2026-12-26T23:00:00+08:00"
EARLY, LATE = "2026-12-24T23:56:00+08:00", "2026-12-26T14:27:00+08:00"


@pytest.mark.parametrize("z_at,j_at,kept", [(EARLY, LATE, 0.8), (LATE, EARLY, 0.4)])
def test_one_match_with_two_ids_counts_once_and_keeps_the_earliest_version(tmp_path, cal, z_at, j_at, kept):
    docs = [_side("26189-7", "z7", "甲", "乙", Z_KICK, z_at, 0.8),
            _side("2026-12-26|周六015", "j15", "甲甲", "丙", J_KICK, j_at, 0.4)]      # 队名对不上，只靠对号表
    rows, ids = _twins(tmp_path, docs, channel={"26189": {"j15": 7}})
    assert ids == {"z7": "j15"} and len(rows) == 1
    assert rows[0]["match_id"] == "j15" and rows[0]["raw"]["favourite_wins"] == kept
    got, pending = fi.scored(rows, {"j15": "3"})
    assert (len(got), pending) == (1, 0)


def test_a_zucai_only_version_finds_the_result_filed_under_the_jczq_id(tmp_path, cal):
    docs = [_side("26189-14", "z14", "甲", "乙", Z_KICK, EARLY)]
    row = {"match_id": "j13", "src": ["jczq", "zucai"], "zucai": {"issue": "26189", "no": 14}}
    rows, _ = _twins(tmp_path, docs, rows=[row])                # 对号表漏了，样本表连上了
    assert len(fi.scored(rows, {"j13": "0"})[0]) == 1
    alone, ids = _twins(tmp_path, docs, rows=[{**row, "src": ["zucai"], "match_id": "z14"}])
    assert ids == {} and [r["match_id"] for r in alone] == ["z14"]


def test_a_match_missing_from_both_tables_is_joined_by_team_alias(tmp_path, cal):
    docs = [_side("26190-3", "z3", "国安", "叻武里", "2026-12-26 00:00", EARLY),
            _side("2026-12-26|周六003", "j3", "北京国安", "叻武里", "2026-12-26T20:15:00+08:00", LATE),
            _side("2026-12-26|周六004", "j4", "北京国安", "神户胜利", "2026-12-26T20:15:00+08:00", LATE),
            _side("2026-12-29|周二003", "j9", "北京国安", "叻武里", "2026-12-29T20:15:00+08:00", LATE)]
    rows, ids = _twins(tmp_path, docs)
    assert ids == {"z3": "j3"} and {r["match_id"] for r in rows} == {"j3", "j4", "j9"}


def test_rows_sort_by_kickoff_time_not_by_how_each_side_writes_it(tmp_path, cal):
    docs = [_side("26190-1", "z1", "甲", "乙", "2026-12-30 03:30", EARLY),
            _side("2026-12-29|周二002", "j2", "丙", "丁", "2026-12-30T02:00:00+08:00", LATE)]
    assert [r["match_id"] for r in _twins(tmp_path, docs)[0]] == ["j2", "z1"]


def test_grade_reports_progress_only_until_the_threshold_then_reads_once(cal):
    docs, results = [], {}
    for i in range(8):
        kick = f"2026-12-{24 + i:02d}T20:00:00+08:00"
        docs.append(_rec(f"m{i}", kick, kick.replace("20:00", "09:00"), 0.40 if i % 2 else 0.80, 0.60))
        results[f"m{i}"] = "3" if i % 2 == 0 else "0"

    class V:
        def __init__(self, mid, face):
            self.match_id, self.face = mid, face

    views = [V(k, v) for k, v in results.items()]
    window = {"date_from": "2026-12-23", "date_to": "2028-06-30", "n_min": 20}
    g, note = fi.grade_f30(docs, views, ids={}, window=window, falsifier={"n_min": 20}, today="2027-01-10")
    assert g is None and "8/20" in note and "不显示开出" in note
    assert "同向偏差" not in note
    window["n_min"] = 6
    g, note = fi.grade_f30(docs, views, ids={}, window=window, falsifier={"n_min": 6}, today="2027-01-10")
    assert g is not None and g.n_cum == 6 and g.metric_value_pp > 0
    assert g.selected_keys == tuple(f"m{i}" for i in range(6))


def test_progress_line_never_shows_outcomes(tmp_path, cal):
    targets = _issue(tmp_path, 2)
    fi.run_paths(targets, data_dir=tmp_path, now=BEFORE,
                 call=FakeCall({"favourite_wins": 0.50, "draw_if_not": 0.6, "shape": "upset"},
                               {"favourite_wins": 0.65, "draw_if_not": 0.6, "shape": "cagey"}))
    p = fi.progress(tmp_path, window={"date_from": "2026-12-23", "date_to": "2028-06-30",
                                      "n_min": 1500})
    assert p == {"counted": 2, "n_min": 1500, "disagree_all": 1}
    line = fi.progress_line(p)
    assert "计数场 2 场" in line and "意见不同 1 场" in line and "开出" in line


def test_frozen_items_must_match_the_registration(cal):
    fi.check_frozen(fi.frozen())
    with pytest.raises(ValueError, match="model"):
        fi.check_frozen({**fi.frozen(), "model": "claude-haiku-4"})


def test_registration_freezes_what_the_code_uses():
    from pathlib import Path

    doc = json.loads(Path("experiments/registry/F30.json").read_text("utf-8"))
    assert doc["exp_id"] == "F30" and doc["frozen"] == json.loads(json.dumps(fi.frozen()))
    assert doc["window"]["date_from"] == fi.F30["date_from"]
    assert doc["window"]["date_to"] == fi.F30["date_to"]
    assert doc["window"]["n_min"] == fi.F30["n_min"] == doc["falsifier"]["n_min"]
    assert set(doc["exits"].values()) == {"none"}


# ---------------- 接入：刷新末尾一步、开关、命令 ----------------

def test_refresh_step_is_off_in_tests_and_never_calls_a_model(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import research as cli

    def boom(*a, **k):
        raise AssertionError("测试不许真调模型")

    monkeypatch.setattr(fi, "call_haiku", boom)
    cli._first_impression("2026-12-23", tmp_path)          # 开关在测试里钉成关


def test_refresh_step_runs_when_switched_on_and_failures_do_not_raise(tmp_path, monkeypatch):
    from nutmeg.config import settings
    from nutmeg.interfaces.cli import research as cli

    monkeypatch.setenv("NUTMEG_FIRST_IMPRESSION", "true")
    settings.get_settings.cache_clear()

    def broken(*a, **k):
        raise RuntimeError("坏了")

    monkeypatch.setattr(fi, "run_paths", broken)
    cli._first_impression("2026-12-23", tmp_path)          # 旁路：出错只告警


def test_cli_dry_run_counts_without_calling(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    _issue(tmp_path)
    monkeypatch.setattr(fi, "call_haiku", lambda *a, **k: (_ for _ in ()).throw(AssertionError()))
    out = CliRunner().invoke(app, ["research", "first-impression", "--issue", ISSUE, "--dry-run",
                                   "--data-dir", str(tmp_path)])
    assert out.exit_code == 0, out.output
    assert "要问" in out.output
    off = CliRunner().invoke(app, ["research", "first-impression", "--issue", ISSUE,
                                   "--data-dir", str(tmp_path)])
    assert off.exit_code == 2 and "开关关着" in off.output


# ---------------- 分析包：系统一那一节后面一节，每场一行，只有进度 ----------------

def test_packet_page_shows_one_line_per_match_marked_unverified(tmp_path, cal):
    from nutmeg.decision import packet_page as pp
    from tests.decision import test_packet_page as tpp

    root = tpp._issue(tmp_path)
    rp = root / "zucai" / f"{tpp.ISSUE}-research-m1.json"
    rp.write_text(json.dumps({**tpp.RESEARCH, "summary": "甲队中轴齐整，乙队缺两名中卫。"},
                             ensure_ascii=False), "utf-8")
    plan = fi.plan_file(rp, data_dir=root, now="2026-11-28T09:00:00+08:00", teams=("甲", "乙"))
    assert plan["todo"], plan
    fi.write_result(rp, plan["record"], {"favourite_wins": 0.62, "draw_if_not": 0.6,
                                         "shape": "upset"}, None, {}, now="2026-11-28T09:00:00+08:00")
    page = pp.render(pp.load(root, tpp.ISSUE))
    sec = tpp._between(page, 'id="fi"', "</section>")
    assert "第一印象（盲看，未验证）：热门胜 62%，市场 " in sec and "→ 看衰" in sec
    assert "未验证" in sec and "不进档位、票面、胆表、人裁清单" in sec
    assert "没有研究" in sec                                   # 第 2 场没有研究
    assert "计数场" in sec and "开出" in sec                    # 只报进度
    assert 'href="#fi"' in page                                 # 导航里好找
    assert page.index('id="s1x"') < page.index('id="fi"')        # 紧跟系统一那一节
