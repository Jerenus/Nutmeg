"""系统一每期自检、开球前补齐、每期对照记录（2026-12-15）。"""
import json
from datetime import datetime

from typer.testing import CliRunner

from nutmeg.decision import s1_check as c
from nutmeg.decision import s1_monthly as sm
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.research_supplement import card_path, situ_path, write_card
from nutmeg.decision.s1_situations import SITUATIONS
from nutmeg.interfaces.cli import app
from tests.decision.test_s1_monthly import _samples

ISSUE = "26990"
KICK = "2026-12-20 20:00"
BEFORE = "2026-12-20T10:00:00+08:00"
AFTER = "2026-12-20T21:00:00+08:00"


def _at(text):
    return datetime.fromisoformat(text).astimezone(BJ)


def _model(tmp_path):
    p, s = _samples(tmp_path)
    out = sm.fit_and_save(tmp_path, cutoff="2026-10-20", samples=p, scores=s, boot=5)
    doc = json.loads((out / "model.json").read_text("utf-8"))
    doc["built_at"] = "2026-10-21T00:00:00+08:00"          # 测试里的「当时」早于真实拟合时刻
    (out / "model.json").write_text(json.dumps(doc), "utf-8")
    return out, p, s


def _issue(tmp_path, n=2, *, kick=KICK):
    z = tmp_path / "zucai"
    z.mkdir(parents=True, exist_ok=True)
    (z / f"{ISSUE}-issue.json").write_text(json.dumps({
        "issue_id": ISSUE, "sale_deadline": "2026-12-20 19:00",
        "matches": [{"match_no": i, "home": f"H{i}", "away": f"A{i}", "competition": "Serie A",
                     "kickoff_bj": kick} for i in range(1, n + 1)]}), "utf-8")
    paths = []
    for i in range(1, n + 1):
        rp = z / f"{ISSUE}-research-m{i}.json"
        rp.write_text(json.dumps({"captured_at": "2026-12-20T09:00:00+08:00",
                                  "anchor_integrity": "fail",
                                  "price_given": {"home": 0.6, "draw": 0.25, "away": 0.15}}),
                      "utf-8")
        paths.append(rp)
    return paths


def _items(rep, no):
    m = next(x for x in rep["matches"] if x["no"] == str(no))
    return {i["item"]: i["mark"] for i in m["items"]}, m


# ---------------- score_research：开球后不写、换下来的留痕、最像的 k 场留存 ----------------

def test_score_research_refuses_after_kickoff_and_logs_replacements(tmp_path):
    model, p, s = _model(tmp_path)
    rp = _issue(tmp_path, 1)[0]
    first = sm.score_research(rp, data_dir=tmp_path, model_dir=model, now=BEFORE)
    assert situ_path(rp).exists() and "skipped" not in first
    second = sm.score_research(rp, data_dir=tmp_path, model_dir=model,
                               now="2026-12-20T15:00:00+08:00")
    log = [json.loads(x) for x in (rp.parent / sm.SITU_LOG).read_text("utf-8").splitlines()]
    assert len(log) == 1 and log[0]["doc"]["written_at"] == BEFORE      # 旧版整份留痕
    assert log[0]["file"] == situ_path(rp).name and second["written_at"].startswith("2026-12-20T15")
    late = sm.score_research(rp, data_dir=tmp_path, model_dir=model, now=AFTER)
    assert late["skipped"] == "after_kickoff"
    on_disk = json.loads(situ_path(rp).read_text("utf-8"))
    assert on_disk["written_at"] == "2026-12-20T15:00:00+08:00"          # 开球前最后一版没被动
    assert len((rp.parent / sm.SITU_LOG).read_text("utf-8").splitlines()) == 1


def test_score_research_keeps_the_nearest_k_from_before_kickoff(tmp_path):
    model, p, s = _model(tmp_path)
    rp = _issue(tmp_path, 1)[0]
    library = c.load_library(tmp_path, p, s)
    doc = sm.score_research(rp, data_dir=tmp_path, model_dir=model, now=BEFORE, library=library)
    assert doc["near"]["k"] == 10 and doc["near"]["k_target"] == 10
    assert sum(doc["near"]["outcomes"].values()) == 10


# ---------------- 自检 ----------------

def test_check_issue_all_normal_when_cards_are_current_and_before_kickoff(tmp_path):
    model, p, s = _model(tmp_path)
    for rp in _issue(tmp_path):
        write_card(rp, now=BEFORE)
        sm.score_research(rp, data_dir=tmp_path, model_dir=model, now=BEFORE)
    rep = c.check_issue(tmp_path, ISSUE, now=_at(AFTER), samples=p, scores=s)
    assert rep["line"].startswith("系统一本期 2/2 场正常（开球前有局面卡 2/2，现行口径 2/2）")
    marks, m = _items(rep, 1)
    assert marks["模型"] == "✓" and marks["启用门"] == "✓" and marks["往后攒的信号"] == "✓"
    assert marks["最像的 k 场"] == "✓" and m["near_k"] == 10


def test_check_issue_names_each_missing_match_and_why(tmp_path):
    model, p, s = _model(tmp_path)
    r1, r2 = _issue(tmp_path)
    write_card(r1, now=BEFORE)
    sm.score_research(r1, data_dir=tmp_path, model_dir=model, now=BEFORE)
    rep = c.check_issue(tmp_path, ISSUE, now=_at(AFTER), samples=p, scores=s)
    assert rep["ok"] == 1 and rep["pre_kickoff"] == 1
    assert len(rep["missing"]) == 1
    assert rep["missing"][0].startswith("2 H2-A2：类型卡：没有 s1- 类型卡")
    assert "没有局面卡（已开球，补不了）" in rep["missing"][0]
    # 研究开球前改过版、局面卡没重出 → 点名
    r1.write_text(json.dumps({"captured_at": "2026-12-20T12:00:00+08:00",
                              "price_given": {"home": 0.6, "draw": 0.25, "away": 0.15}}), "utf-8")
    marks, _ = _items(c.check_issue(tmp_path, ISSUE, now=_at(AFTER), samples=p, scores=s), 1)
    assert marks["同一份研究"] == "✗" and marks["类型卡"] == "✗"


def test_check_judges_versions_by_what_was_in_force_when_written(tmp_path):
    model, p, s = _model(tmp_path)
    rp = _issue(tmp_path, 1)[0]
    write_card(rp, now=BEFORE)
    sm.score_research(rp, data_dir=tmp_path, model_dir=model, now=BEFORE)
    side = json.loads(situ_path(rp).read_text("utf-8"))
    old = {**side, "view_version": "v1", "written_at": "2026-12-10T16:30:00+08:00",
           "model": {**side["model"], "gate": None}}
    old.pop("forward")
    situ_path(rp).write_text(json.dumps(old), "utf-8")
    rep = c.check_issue(tmp_path, ISSUE, now=_at(AFTER), samples=p, scores=s)
    marks, _ = _items(rep, 1)
    assert rep["ok"] == 1 and rep["current"] == 0       # 当时的现行版：正常，但不是现行口径
    assert marks["往后攒的信号"] == "–" and marks["标签版本"] == "✓"
    late = {**old, "written_at": "2026-12-16T16:30:00+08:00"}        # v2 已上线后还写 v1 → 错
    situ_path(rp).write_text(json.dumps(late), "utf-8")
    marks, _ = _items(c.check_issue(tmp_path, ISSUE, now=_at(AFTER), samples=p, scores=s), 1)
    assert marks["标签版本"] == "✗" and marks["启用门"] == "✗" and marks["往后攒的信号"] == "✗"


def test_check_flags_a_card_written_after_kickoff_and_a_stale_model(tmp_path):
    model, p, s = _model(tmp_path)
    rp = _issue(tmp_path, 1)[0]
    write_card(rp, now=BEFORE)
    sm.score_research(rp, data_dir=tmp_path, model_dir=None, now=BEFORE)      # 有模型却没用
    side = json.loads(situ_path(rp).read_text("utf-8"))
    situ_path(rp).write_text(json.dumps({**side, "written_at": AFTER}), "utf-8")
    marks, m = _items(c.check_issue(tmp_path, ISSUE, now=_at(AFTER), samples=p, scores=s), 1)
    assert marks["开球前"] == "✗" and marks["模型"] == "✗" and not m["pre_kickoff_card"]


def test_check_without_issue_file_says_so(tmp_path):
    rep = c.check_issue(tmp_path, "26991", now=_at(AFTER))
    assert rep["total"] == 0 and "没有 26991-issue.json" in rep["line"]


def test_check_day_covers_jczq_research(tmp_path):
    from tests.decision.test_s1_monthly import _jczq_day

    _, rp = _jczq_day(tmp_path)
    sm.score_research(rp, data_dir=tmp_path, model_dir=None, now="2026-11-30T14:00:00+08:00")
    rep = c.check_day(tmp_path, "2026-11-30", now=_at("2026-12-01T03:00:00+08:00"))
    assert rep["total"] == 1 and rep["pre_kickoff"] == 1
    assert "类型卡：没有 s1- 类型卡" in rep["missing"][0]


# ---------------- 开球前补齐 ----------------

def test_refresh_fills_missing_cards_before_kickoff_only_and_is_idempotent(tmp_path, monkeypatch):
    model, p, s = _model(tmp_path)
    r1, r2 = _issue(tmp_path)
    _issue_doc = json.loads((tmp_path / "zucai" / f"{ISSUE}-issue.json").read_text("utf-8"))
    _issue_doc["matches"][1]["kickoff_bj"] = "2026-12-20 09:30"        # 第 2 场已开球
    (tmp_path / "zucai" / f"{ISSUE}-issue.json").write_text(json.dumps(_issue_doc), "utf-8")
    now = _at(BEFORE)
    first = c.refresh(tmp_path, now=now, samples=p, scores=s)
    assert first["checked"] == 1 and first["skipped_started"] == 1 and not first["errors"]
    assert situ_path(r1).exists() and card_path(r1).exists()
    assert not situ_path(r2).exists() and not card_path(r2).exists()
    side = json.loads(situ_path(r1).read_text("utf-8"))
    assert side["model"]["dir"] == model.name and side["near"]["k"] == 10 and "forward" in side
    again = c.refresh(tmp_path, now=now, samples=p, scores=s)
    assert again["situ"] == [] and again["types"] == []                 # 已是现行：不重出
    # 研究改版 → 重出，旧版进留痕
    r1.write_text(json.dumps({"captured_at": "2026-12-20T09:40:00+08:00",
                              "price_given": {"home": 0.55, "draw": 0.27, "away": 0.18}}), "utf-8")
    third = c.refresh(tmp_path, now=now, samples=p, scores=s)
    assert len(third["situ"]) == 1 and "研究改过版" in third["situ"][0] and third["types"]
    assert (r1.parent / sm.SITU_LOG).exists()
    dry = c.refresh(tmp_path, now=_at(AFTER), samples=p, scores=s, dry_run=True)
    assert dry["checked"] == 0                                         # 都开球了：一张不动


def test_refresh_does_not_loop_on_a_no_price_card(tmp_path):
    rp = _issue(tmp_path, 1)[0]
    rp.write_text(json.dumps({"captured_at": "2026-12-20T09:00:00+08:00"}), "utf-8")
    first = c.refresh(tmp_path, now=_at(BEFORE))
    assert len(first["situ"]) == 1 and json.loads(situ_path(rp).read_text("utf-8"))["skipped"]
    assert c.refresh(tmp_path, now=_at(BEFORE))["situ"] == []


def test_lineup_watch_runs_the_refresh_even_without_open_issues(tmp_path, monkeypatch):
    from nutmeg.decision import lineup_watch

    monkeypatch.setattr(lineup_watch, "watch", lambda *a, **k: {"now": BEFORE, "issues": {}})
    model, p, s = _model(tmp_path)
    rp = _issue(tmp_path, 1)[0]
    r = CliRunner().invoke(app, ["zucai-lineup-watch", "--data-dir", str(tmp_path), "--now",
                                 BEFORE])
    assert r.exit_code == 0, r.output
    assert "s1-refresh" in r.output and situ_path(rp).exists()


# ---------------- 每期对照记录 ----------------

def test_knn_forecasts_fixed_smoothings():
    near = {"k": 10, "outcomes": {"fav": 6, "draw": 3, "dog": 1}}
    market = {"fav": 0.5, "draw": 0.3, "dog": 0.2}
    f = c.knn_forecasts(near, market)
    assert abs(f["laplace"]["fav"] - 7 / 13) < 1e-12
    assert abs(f["half_market"]["fav"] - (6 + 5) / 20) < 1e-12
    assert abs(sum(f["half_market"].values()) - 1) < 1e-12
    assert c.knn_forecasts({"k": 0, "outcomes": {}}, market) == {}


def test_issue_record_is_append_only_and_rolls_up(tmp_path):
    model, p, s = _model(tmp_path)
    r1, r2 = _issue(tmp_path)
    library = c.load_library(tmp_path, p, s)
    sm.score_research(r1, data_dir=tmp_path, model_dir=model, now=BEFORE, library=library)
    assert c.write_issue_record(tmp_path, ISSUE, library=library)["status"] == "no_results"
    (tmp_path / "zucai" / "official-results.json").write_text(json.dumps({ISSUE: "3 0"}), "utf-8")
    assert c.record_targets(tmp_path) == [ISSUE]
    out = c.write_issue_record(tmp_path, ISSUE, library=library)
    assert out["status"] == "written" and out["pre_kickoff"] == 1 and out["n"] == 2
    rec = json.loads(c.issue_record_path(tmp_path, ISSUE).read_text("utf-8"))
    m1, m2 = rec["matches"]
    assert m1["outcome"] == "fav" and m1["near"]["src"] == "开球前留存" and m1["card"]["model"]
    assert m2["card"] is None and m2["why_missing"] == "没有局面卡"
    rd = rec["readings"]
    assert rd["s1_vs_market"]["fav_win"]["n"] == 1 and rd["knn"]["laplace"]["n"] == 1
    assert "anchor_fail" in rd["signals"] and rd["signals"]["anchor_fail"]["fav_won"] == 1
    md = c.issue_record_path(tmp_path, ISSUE).with_suffix(".md").read_text("utf-8")
    assert "开球前有局面卡 1/2" in md and "缺：没有局面卡" in md
    roll = json.loads((tmp_path / "s1" / "issues" / "rolling.json").read_text("utf-8"))
    assert roll["coverage"] == {"pre_kickoff": 1, "n": 2} and roll["knn"]["laplace"]["ci"] is None
    before = c.issue_record_path(tmp_path, ISSUE).read_bytes()
    assert c.write_issue_record(tmp_path, ISSUE, library=library)["status"] == "exists"
    assert c.issue_record_path(tmp_path, ISSUE).read_bytes() == before
    assert c.record_targets(tmp_path) == []


def test_issue_record_carries_the_hot57_table_from_its_first_issue_only(tmp_path, monkeypatch):
    from nutmeg.decision import s1_hot

    model, p, s = _model(tmp_path)
    r1, _ = _issue(tmp_path)
    library = c.load_library(tmp_path, p, s)
    sm.score_research(r1, data_dir=tmp_path, model_dir=model, now=BEFORE, library=library)
    (tmp_path / "zucai" / "official-results.json").write_text(json.dumps({ISSUE: "3 0"}), "utf-8")
    monkeypatch.setattr(s1_hot, "TABLE_FROM", str(int(ISSUE) + 1))
    assert "hot57" not in c.build_issue_record(tmp_path, ISSUE, library=library)   # 之前的期不带
    monkeypatch.undo()
    assert c.write_issue_record(tmp_path, ISSUE, library=library)["status"] == "written"
    rec = json.loads(c.issue_record_path(tmp_path, ISSUE).read_text("utf-8"))
    m1, m2 = rec["matches"]
    assert m1["hot57"]["hot"] is True and set(m1["hot57"]["core"]) == set(s1_hot.CORE)
    assert m1["hot57"]["core"]["anchor_fail"] is True
    assert "hot57" not in m2                                     # 没卡的场没有这一栏
    h = rec["hot57"]
    assert h["version"] == s1_hot.TABLE_VERSION and h["n_hot"] == 1
    core = {k: g["n"] for k, g in h["tally"].items() if k.startswith("core") and g["n"]}
    assert sum(core.values()) == 1 and h["tally"][next(iter(core))]["won"] == 1
    md = c.issue_record_path(tmp_path, ISSUE).with_suffix(".md").read_text("utf-8")
    assert "判单场景读数（h1，热门 ≥57% 的 1 场）" in md
    roll = json.loads((tmp_path / "s1" / "issues" / "rolling.json").read_text("utf-8"))
    assert roll["hot57"]["issues"] == [ISSUE] and roll["hot57"]["baseline"] is None
    assert roll["hot57"]["tally"] == h["tally"]
    assert all(x is None for x in roll["hot57"]["ci"].values())
    text = (tmp_path / "s1" / "issues" / "rolling.md").read_text("utf-8")
    assert "基准模型还没拟合，暂缺" in text


def test_settle_hook_writes_records_and_never_raises(tmp_path, monkeypatch):
    from nutmeg.decision import day_runner

    class Ctx:
        data_dir = tmp_path
        root = tmp_path

    assert day_runner._s1_records(Ctx) == ""                             # 没有该记的期：一字不写
    _issue(tmp_path)
    (tmp_path / "zucai" / "official-results.json").write_text(json.dumps({ISSUE: "3 0"}), "utf-8")
    assert "系统一对照 26990 开球前有卡 0/2" in day_runner._s1_records(Ctx)
    monkeypatch.setattr(c, "record_targets", lambda d: 1 / 0)
    assert day_runner._s1_records(Ctx).startswith("｜系统一对照失败")


# ---------------- CLI 与验收 ----------------

def test_cli_s1_check(tmp_path):
    model, p, s = _model(tmp_path)
    _issue(tmp_path)
    r = CliRunner().invoke(app, ["research", "s1-check", "--issue", ISSUE, "--samples", str(p),
                                 "--scores", str(s), "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert r.output.startswith("系统一本期 0/2 场正常") and "缺的场：" in r.output
    r = CliRunner().invoke(app, ["research", "s1-check", "--data-dir", str(tmp_path)])
    assert r.exit_code == 2


def test_packet_check_warns_but_keeps_its_exit_code(tmp_path):
    _issue(tmp_path)
    r = CliRunner().invoke(app, ["judgment", "packet-check", "--issue", ISSUE,
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 1                             # 没有包：照旧不过（与系统一无关）
    assert "⚠ 系统一本期工作状态 0/2 场正常" in r.output and "不拦交付" in r.output
    assert "⚠ 1 H1-A1：" in r.output


def test_situations_cli_leaves_started_matches_alone(tmp_path):
    rp = _issue(tmp_path, 1)[0]
    z = tmp_path / "zucai"
    (z / f"{ISSUE}-store-ids.json").write_text(json.dumps({"1": {"match_id": "z1"}}), "utf-8")
    r = CliRunner().invoke(app, ["research", "situations", "--issue", ISSUE, "--now", AFTER,
                                 "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert "已开球不动 1 份" in r.output and not situ_path(rp).exists()


# ---------------- 整条信号全缺（Jun 2026-12-28）----------------

def test_a_signal_missing_on_every_card_is_reported_once():
    def slot(no, **tags):
        full = {s.id: False for s in SITUATIONS} | tags
        return c.SlotCheck(no=no, name="", kickoff=None, situations=full)
    both = [slot("1", fav_next_soon=None, cup=None), slot("2", fav_next_soon=None)]
    assert c.all_missing(both) == ["热门马上还有比赛"]
    rep = c._summary(both, 2, "本期")
    assert "整条信号全缺" in c.render_check(rep).splitlines()[1] and rep["ok"] == 2
    assert c.all_missing(both[:1]) == [] and c.all_missing_line({"all_missing": []}) == []
