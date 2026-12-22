"""单队联网研究（2026-12-22）：校验、取代、断点续跑、停线、避让定时作业。全部离线。"""
import json
from datetime import date, datetime

import pytest
from typer.testing import CliRunner

from nutmeg.decision import team_profile_research as tpr
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.ontology import Team
from nutmeg.decision.profile_notes import CONFIRMS_COACH, assess_notes
from nutmeg.decision.store import DecisionStore
from nutmeg.interfaces.cli import app

DAY = date(2026, 12, 22)
URL = "https://club.example/news/1"


def _old(key, text="季前写的", at="2026-08-20", **extra):
    return {"key": key, "note": text, "evidence": "https://x.example/a", "at": at, **extra}


OLD = [_old("coach_system_2026_27", "现任主帅 Jane Roe"), _old("cohesion_2026_08_20"),
       _old("summer_window_2026"), _old("strength_baseline_2026_27"),
       _old("home_away_profile_2025_26"), _old("attack_profile_2026_27")]


def _item(text, as_of="2026-12-20", url=URL, quote="a quote", **extra):
    return {"text": text, "as_of": as_of,
            "sources": [{"url": url, "quote": quote, "date": as_of}] if url else [], **extra}


def _doc(**over):
    doc = {"team": "Test FC", "coach_name": "Jane Roe", "coach_status": "same",
           "notes": {"coach": [_item("Jane Roe，2025-07-01 上任")],
                     "system_profile": [_item("15 场里 12 场用 4-3-3")],
                     "squad_changes": [_item("夏窗新援 A 首发 14/15")],
                     "availability": [_item("B，膝伤，1 月中旬回"),
                                      _item("C，停赛 1 场", as_of="2026-12-18")]},
           "supersedes": {"system_profile": ["coach_system_2026_27"],
                          "squad_changes": ["cohesion_2026_08_20", "summer_window_2026"]},
           "missing": [{"slot": "winter_window", "tried": "官网"}], "outdated": []}
    doc["notes"].update(over.pop("notes", {}))
    return {**doc, **over}


def _product(doc=None, states=None, team_id="t"):
    doc = doc or _doc()
    return {"team_id": team_id, "batch": "b", "day": str(DAY), "status": "done", "doc": doc,
            "finished_at": "2026-12-22T18:00:00+08:00", "cost_usd": 1.0,
            "url_states": states or {u: "opened" for u in tpr.cited_urls(doc)}}


def _team(notes=OLD, team_id="t"):
    return Team(team_id=team_id, name_zh="测试队", name_en="Test FC",
                competition_ids=["eng-premier"], profile_notes=[dict(n) for n in notes])


def test_plan_replaces_only_the_preseason_families_the_research_named():
    plan = tpr.plan_team(_team(), _product())
    notes = {n["key"]: n for n in plan["notes"]}
    assert set(notes) == {f"{s}_2026_12_22" for s in
                          ("coach", "system_profile", "squad_changes", "availability")}
    assert notes["coach_2026_12_22"][CONFIRMS_COACH]["coach"] == "Jane Roe"
    assert {r["key"] for r in plan["superseded"]} == {
        "coach_system_2026_27", "cohesion_2026_08_20", "summer_window_2026"}
    # 正文带栏目名；事实日期不同的条目各标各的日期；证据带网址、原句、日期
    text = notes["availability_2026_12_22"]["note"]
    assert text == "伤停与停赛：B，膝伤，1 月中旬回；C，停赛 1 场（2026-12-18）"
    assert notes["availability_2026_12_22"]["at"] == "2026-12-20"
    assert f"{URL} ｜ a quote（2026-12-20）" in notes["availability_2026_12_22"]["evidence"]


def test_numeric_families_and_recent_notes_cannot_be_named():
    notes = [*OLD, _old("cohesion_2026_12_01", at="2026-12-01")]
    doc = _doc(supersedes={"squad_changes": ["strength_baseline_2026_27", "cohesion_2026_12_01"]})
    plan = tpr.plan_team(_team(notes), _product(doc))
    assert not any(n.get("supersedes") for n in plan["notes"])
    dropped = {d["key"] for e in plan["log"] for d in e["dropped"]}
    assert dropped == {"strength_baseline_2026_27", "cohesion_2026_12_01"}


def test_form_facts_and_match_shape_are_left_alone():
    """近况数字与比赛形状归另外两条命令：点名也不取代，两条都还进研究提示。"""
    extra = [_old(f"{f}_2026_12_22", "旧数字原文", at="2026-12-22", kind="timely", family=f)
             for f in ("form_facts", "match_shape")]
    doc = _doc(supersedes={"squad_changes": ["form_facts_2026_12_22", "match_shape_2026_12_22"]})
    team = _team([*OLD, *extra])
    plan = tpr.plan_team(team, _product(doc))
    assert not {r["family"] for r in plan["superseded"]} & {"form_facts", "match_shape"}
    assert not {n["family"] for n in plan["notes"]} & {"form_facts", "match_shape"}
    assert "旧数字原文" not in tpr.build_brief(team, league="英超", today=DAY)


def test_coach_system_stays_when_no_coach_was_found():
    plan = tpr.plan_team(_team(), _product(_doc(notes={"coach": []})))
    assert "coach_system_2026_27" not in {r["key"] for r in plan["superseded"]}


def test_changed_coach_replaces_the_old_record_and_marks_nothing():
    plan = tpr.plan_team(_team(), _product(_doc(coach_status="changed", supersedes={})))
    assert CONFIRMS_COACH not in plan["notes"][0]
    assert {r["key"] for r in plan["superseded"]} == {"coach_system_2026_27"}


@pytest.mark.parametrize(("slot", "item", "reason"), [
    ("style_profile", _item("高位压迫", url=None), "缺出处"),
    ("style_profile", _item("高位压迫", url="https://made.up/x"), "出处网址没在会话里出现过"),
    ("style_profile", _item("高位压迫", as_of="2026-12-25"), "事实日期在今天之后（2026-12-25）"),
    ("style_profile", _item("高位压迫", as_of="2026-03-01"), "不是本赛季的事实（2026-03-01）"),
    ("rotation", _item("换了四人", as_of="2026-10-01"), "时效事实太旧（2026-10-01）"),
    ("style_profile", _item("下一场有望取胜"), "写了预测或投注"),
    ("rotation", _item("全队状态很好"), "没有事实支撑的评语"),
    ("strengths", _item("定位球很强"), "没有本赛季的比赛或数据"),
])
def test_items_that_break_a_rule_are_rejected_with_the_reason(slot, item, reason):
    doc = _doc(notes={slot: [item]})
    states = {u: "absent" if "made.up" in u else "opened" for u in tpr.cited_urls(doc)}
    out = tpr.vet_product(_product(doc, states))
    assert [r["reason"] for r in out["rejected"]] == [reason]
    assert not any(n["family"] == slot for n in out["notes"])


def test_an_old_cup_exit_is_still_a_fact():
    doc = _doc(notes={"schedule_load": [_item("联赛杯第四轮出局", as_of="2026-10-28")]})
    assert tpr.vet_product(_product(doc))["rejected"] == []


def test_strengths_keep_at_most_three():
    doc = _doc(notes={"strengths": [_item(f"强项 {i}") for i in range(4)]})
    out = tpr.vet_product(_product(doc))
    assert [r["reason"] for r in out["rejected"]] == ["超过 3 条"]


def test_apply_twice_writes_once_and_keeps_the_old_notes(tmp_path):
    store = DecisionStore(tmp_path)
    store.upsert(_team())
    first = tpr.apply_team(store, "t", _product())
    second = tpr.apply_team(store, "t", _product())
    assert (first["written"], second["written"], second["unchanged"]) == (4, 0, 4)
    notes = {n["key"]: n for n in store.get(Team, "t").profile_notes}
    assert set(notes) >= {n["key"] for n in OLD}
    assert notes["cohesion_2026_08_20"]["superseded_by"]["key"] == "squad_changes_2026_12_22"
    current = {r.note["key"] for r in assess_notes(list(notes.values()), DAY) if r.current}
    assert {"strength_baseline_2026_27", "attack_profile_2026_27"} <= current


def test_a_note_written_by_hand_on_the_same_facts_wins():
    hand = _old("availability_2026_12_20_review", at="2026-12-20")
    plan = tpr.plan_team(_team([hand]), _product())
    assert "availability_2026_12_22" not in {n["key"] for n in plan["notes"]}
    assert "跳过：库里更新" in plan["skipped"][0]


def test_new_families_do_not_push_out_existing_lineup_and_schedule_notes():
    old = [_old("goalkeeper_status_2026_12_10", at="2026-12-10"),
           _old("schedule_2026_12_15", at="2026-12-15")]
    doc = _doc(notes={"rotation": [_item("换了四人")], "schedule_load": [_item("杯赛还在")]})
    assert tpr.plan_team(_team(old), _product(doc))["superseded"] == []


# ── 会话 ──────────────────────────────────────────────────────────────────────

def _transcript(tmp_path, model=tpr.MODEL):
    rows = [
        {"type": "assistant", "message": {"id": "m1", "model": model, "content": [
            {"type": "tool_use", "id": "a", "name": "WebFetch", "input": {"url": URL}},
            {"type": "tool_use", "id": "b", "name": "WebFetch", "input": {"url": URL + "bad"}}]}},
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "a", "content": "page"},
            {"type": "tool_result", "tool_use_id": "b", "content": "404", "is_error": True},
            {"type": "tool_result", "tool_use_id": "c",
             "content": [{"type": "text", "text": "hit https://www.Found.example/z/"}]}]}},
        {"type": "assistant", "message": {"id": "m2", "model": "<synthetic>", "content": []}}]
    path = tmp_path / "s.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return path


def _research(tmp_path, reply, model=tpr.MODEL):
    path = _transcript(tmp_path, model)
    return tpr.research_team(_team(), league="英超", batch="b", today=DAY,
                             session=lambda *_a, **_k: reply, transcript=lambda _sid: path)


def test_session_product_records_model_and_url_provenance(tmp_path):
    doc = _doc(notes={"coach": [_item("a", url=URL), _item("b", url="https://found.example/z"),
                                _item("c", url="https://made.up/x")]})
    out = _research(tmp_path, (0, "说明 " + json.dumps(doc), {"cost_usd": 1.2}))
    assert out["status"] == "done" and out["models"] == {tpr.MODEL: 1}
    assert out["url_states"] == {URL: "opened", "https://found.example/z": "searched",
                                 "https://made.up/x": "absent"}


@pytest.mark.parametrize(("reply", "model", "status"), [
    ((1, "You've reached your Opus limit", {}), tpr.MODEL, "outage"),
    ((1, "API Error: 429 too many", {}), tpr.MODEL, "outage"),
    ((0, json.dumps({"notes": {}}), {}), "claude-other", "wrong_model"),
    ((1, "Reached max turns", {"cost_usd": 2.0}), tpr.MODEL, "failed"),
    ((0, "查不到", {}), tpr.MODEL, "failed"),
])
def test_session_failures_are_told_apart(tmp_path, reply, model, status):
    assert _research(tmp_path, reply, model)["status"] == status


def test_brief_shows_standing_notes_only():
    team = _team([*OLD, _old("availability_2026_12_20", "旧伤停", at="2026-12-20")])
    brief = tpr.build_brief(team, league="英超", today=DAY)
    assert "[cohesion_2026_08_20]" in brief and "旧伤停" not in brief


def test_brief_says_whether_form_facts_exist_and_the_window_is_shut():
    facts = _old("form_facts_2026_12_22", "数字", at="2026-12-22", kind="timely",
                 family="form_facts")
    have = tpr.build_brief(_team([facts]), league="英超", today=DAY)
    lack = tpr.build_brief(_team([]), league="荷乙", today=date(2027, 1, 1))
    assert "近况数字：已有" in have and "冬窗：窗口未开" in have
    assert "近况数字：没有" in lack and "窗口未开" not in lack


def test_home_away_needs_numbers_only_without_form_facts():
    product = _product(_doc(notes={"home_away_traits": [_item("客场改打五后卫，主场四后卫")]}))
    assert [r["slot"] for r in tpr.vet_product(product)["rejected"]] == ["home_away_traits"]
    assert not tpr.vet_product({**product, "form_facts": True})["rejected"]
    product["doc"]["notes"]["home_away_traits"].append(_item("主场 10 场 4 胜，客场 10 场 2 胜"))
    assert not tpr.vet_product(product)["rejected"]


def test_letting_the_team_play_is_not_a_handicap():
    assert not tpr._FORBIDDEN.search("主帅让球队收缩防守，客场让球更多")
    assert tpr._FORBIDDEN.search("让球 -1")


# ── 整批 ──────────────────────────────────────────────────────────────────────

WEEK = {"Current week (all models)": 14, "Current week (Fable)": 21}


def _run(tmp_path, ids, research, **kwargs):
    kwargs.setdefault("usage", lambda: WEEK)
    kwargs.setdefault("memory", lambda: 50)
    done = []
    report = tpr.run_batch([(_team(team_id=i), "英超") for i in ids], root=tmp_path,
                           research=research, on_done=done.append, concurrency=1,
                           echo=lambda _t: None, **kwargs)
    return report, [p["team_id"] for p in done]


def test_one_failure_does_not_stop_the_batch(tmp_path):
    def research(team, _league):
        if team.id == "b":
            raise RuntimeError("boom")
        return _product(team_id=team.id)

    report, done = _run(tmp_path, "abc", research)
    assert done == ["a", "c"] and [r["team_id"] for r in report["failed"]] == ["b"]
    assert tpr.load_product(tmp_path, "a") and tpr.load_product(tmp_path, "b") is None
    log = [json.loads(x) for x in (tmp_path / "log.jsonl").read_text().splitlines()]
    assert [r["status"] for r in log if r["event"] == "research"] == ["done", "failed", "done"]
    assert [r["limits"] for r in log if r["event"] == "usage"] == [WEEK] * 3


def test_an_outage_stops_new_teams(tmp_path):
    outage = {"status": "outage", "error": "limit", "cost_usd": None}
    report, _ = _run(tmp_path, "abc", lambda t, _l: {"team_id": t.id, **outage})
    assert report["stop"] == "limit" and len(report["left"]) == 3
    assert tpr.spent_usd(tmp_path) == 0


@pytest.mark.parametrize(("kwargs", "said"), [
    ({"usage": lambda: {**WEEK, "Current week (Fable)": 88}}, "88%"),
    ({"usage": dict}, "读不出用量"),
    ({"max_usd": 6.5}, "累计折算花费"),
])
def test_stop_lines(tmp_path, kwargs, said):
    report, _ = _run(tmp_path, "abc", lambda t, _l: {**_product(team_id=t.id), "cost_usd": 2.0},
                     **kwargs)
    assert said in report["stop"] and report["left"]


def test_quiet_windows_follow_the_job_definitions(tmp_path):
    from pathlib import Path

    times = tpr.job_times(Path(__file__).parents[2] / "ops/launchd")
    assert (9, 45) in times and (16, 30) in times

    def at(h, m):
        return tpr.quiet_until(datetime(2026, 12, 22, h, m, tzinfo=BJ), times)

    assert at(9, 39) is None
    assert at(9, 40).strftime("%H:%M") == "10:15"      # 9:45 与 10:00 两段相连
    assert at(20, 0) is None
    assert at(16, 44).strftime("%H:%M") == "16:45" and at(16, 45) is None


def test_the_batch_waits_out_a_quiet_window(tmp_path):
    clock = [datetime(2026, 12, 22, 16, 30, tzinfo=BJ)]
    waits = []

    def sleep(seconds):
        waits.append(seconds)
        clock[0] = datetime(2026, 12, 22, 16, 45, tzinfo=BJ)

    _, done = _run(tmp_path, "a", lambda t, _l: _product(team_id=t.id), times=[(16, 30)],
                   now=lambda: clock[0], sleep=sleep)
    assert waits == [900.0] and done == ["a"]


def test_the_batch_waits_for_memory(tmp_path):
    readings, waits = [4, 9, 10], []
    _, done = _run(tmp_path, "a", lambda t, _l: _product(team_id=t.id),
                   memory=lambda: readings.pop(0), sleep=waits.append)
    assert waits == [60.0, 60.0] and done == ["a"] and not readings


def test_usage_page_is_read_line_by_line():
    text = ("Current week (all models): 14% used · day 1 of 7 · resets Dec 29\n"
            "Current week (Fable): 21% used · resets Dec 29\n  69%  Start fresh")
    assert {k: int(v) for k, v in tpr._USAGE.findall(text)} == WEEK


# ── 命令 ──────────────────────────────────────────────────────────────────────

def test_command_previews_by_default_and_applies_existing_products(tmp_path, monkeypatch):
    monkeypatch.setattr(tpr, "claude_session", lambda *_a, **_k: pytest.fail("不该开会话"))
    store = DecisionStore(tmp_path / "jczq" / "decision")
    store.upsert(_team(team_id="t"))
    store.upsert(_team(team_id="u"))
    root = tpr.batch_dir(tmp_path, "b")
    root.mkdir(parents=True)
    (root / "t.json").write_text(json.dumps(_product()), encoding="utf-8")
    before = (store.base / "teams.jsonl").read_bytes()
    args = ["decision-profile-team-research", "--data-dir", str(tmp_path), "--league",
            "eng-premier", "--batch", "b", "--date", str(DAY)]
    preview = CliRunner().invoke(app, args)
    assert preview.exit_code == 0 and "会写 4 条" in preview.output and "u" in preview.output
    assert (store.base / "teams.jsonl").read_bytes() == before
    applied = CliRunner().invoke(app, [*args, "--apply"])
    assert applied.exit_code == 0 and "写了 4 条" in applied.output
    backups = list((tmp_path / "backups").glob("*/teams.jsonl"))
    assert len(backups) == 1 and backups[0].read_bytes() == before
