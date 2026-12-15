# tests/decision/test_research_supersedes.py
"""研究声明取代（2026-12-15，Jun「研究纠正画像时写明推翻了哪条旧笔记」）：
`premise_corrections[].supersedes` / `confirms_coach` 的解析、写库前校验、留痕、撤销、
前提卡一节。"""
import json
from datetime import date

from typer.testing import CliRunner

from nutmeg.decision.ontology import Team
from nutmeg.decision.premise_card import build_card, collect_corrections, format_cards
from nutmeg.decision.profile_notes import (
    SUPERSEDE_LOG,
    apply_reclassify,
    assess_notes,
    load_overrides,
    plan_reclassify,
    read_supersede_log,
    render_profile,
    vet_research_supersedes,
    writeback_research,
)
from nutmeg.decision.store import DecisionStore

D16 = date(2026, 12, 16)
TEAM = "ita-napoli"


def _note(key, at, text=None, **extra):
    return {"key": key, "note": text or key, "evidence": "https://x.test/a", "at": at, **extra}


BASE = [
    _note("coach_system_2026_27", "2026-08-20", "现任主帅 Allegri；体系重装"),
    _note("attack_profile_2026_27", "2026-08-20", "进攻靠 Lukaku 支点"),
    _note("striker_lukaku_2026_10_01", "2026-10-01", "Lukaku 是首发中锋",
          family="striker", kind="standing"),
    _note("formation_2026_11_25", "2026-11-25", "四后卫", family="lineup", kind="timely",
          classified_by="manual"),
    _note("keeper_2026_09_01", "2026-09-01", "门将 Meret", family="keeper", kind="standing",
          classified_by="manual"),
    _note("later_2026_12_20", "2026-12-20", "比研究还新的一条", family="misc",
          kind="standing"),
    _note("old_retired_2026_09_01", "2026-09-01", "退役的", family="misc2", kind="standing",
          retired={"at": "x", "by": "t", "reason": "r"}),
]


def _store(tmp_path, notes=None):
    store = DecisionStore(tmp_path / "decision")
    store.upsert(Team(team_id=TEAM, name_zh="那不勒斯",
                      profile_notes=list(notes if notes is not None else BASE)))
    return store


def _research(*corrections, day="2026-12-16"):
    return {"captured_at": f"{day}T08:00:00+08:00", "premise_corrections": [
        {"subject": TEAM, "subject_type": "team", "evidence": "https://x.test/e",
         "as_of": day, **c} for c in corrections]}


def _status(store, today=D16):
    return {r.note["key"]: r for r in assess_notes(store.get(Team, TEAM).profile_notes, today)}


def test_old_research_without_new_fields_parses_as_before():
    old = collect_corrections({"match_no": 3, "premise_corrections": [
        {"subject": TEAM, "field": "coach_2026_12_16", "correct": "c", "evidence": "e"}]})
    assert old[0].supersedes == () and old[0].confirms_coach is None
    parsed = collect_corrections({"match_no": 3, "premise_corrections": [
        {"subject": TEAM, "field": "coach_2026_12_16", "correct": "c", "evidence": "e",
         "supersedes": "a, b", "confirms_coach": "Allegri"},
        {"subject": TEAM, "field": "coach_2026_12_17", "correct": "c", "evidence": "e",
         "confirms_coach": False},
        {"subject": TEAM, "field": "coach_2026_12_18", "correct": "c", "evidence": "e",
         "confirms_coach": ""}]})
    assert parsed[0].supersedes == ("a", "b") and parsed[0].confirms_coach == "Allegri"
    assert parsed[1].confirms_coach is False and parsed[2].confirms_coach is None


def test_vet_keeps_only_same_entity_current_older_unprotected_keys():
    new = {"key": "striker_hojlund_2026_12_16", "at": "2026-12-16"}
    vetted = vet_research_supersedes(BASE, new, [
        "striker_lukaku_2026_10_01",      # 收
        "nope_2026_01_01",                # 本实体没有
        "striker_hojlund_2026_12_16",     # 本条自己
        "old_retired_2026_09_01",         # 已退役
        "later_2026_12_20",               # 比本条新
        "keeper_2026_09_01",              # 人审定为常设
    ])
    assert vetted["accepted"] == ["striker_lukaku_2026_10_01"]
    assert {d["key"]: d["reason"] for d in vetted["dropped"]} == {
        "nope_2026_01_01": "本实体没有这个 key", "striker_hojlund_2026_12_16": "就是本条自己",
        "old_retired_2026_09_01": "已退役", "later_2026_12_20": "比本条新（2026-12-20）"}
    assert vetted["conflicts"] == [{"key": "keeper_2026_09_01", "reason": "人审定为常设"}]
    # 已经不在现行画像的（时效笔记过期）不收；人审改成时效的不受保护
    expired = vet_research_supersedes(BASE, {"key": "x_2027_02_01", "at": "2027-02-01"},
                                      ["formation_2026_11_25"])
    assert not expired["accepted"] and "已不在现行画像" in expired["dropped"][0]["reason"]


def test_writeback_end_to_end_supersedes_logs_and_stays_idempotent(tmp_path):
    store = _store(tmp_path)
    research = _research({"field": "striker_hojlund_2026_12_16", "correct": "中锋已是 Højlund",
                          "supersedes": ["striker_lukaku_2026_10_01", "nope", "keeper_2026_09_01"]})
    report = writeback_research(store, research, home_id=TEAM, away_id=None,
                                origin="26186-research-m3.json",
                                log_file="zucai/26186-research-m3.json")
    assert report["written"] == 1
    notes = {n["key"]: n for n in store.get(Team, TEAM).profile_notes}
    assert notes["striker_hojlund_2026_12_16"]["supersedes"] == ["striker_lukaku_2026_10_01"]
    stamp = notes["striker_lukaku_2026_10_01"]["superseded_by"]
    assert stamp["key"] == "striker_hojlund_2026_12_16"
    assert "26186-research-m3.json#premise_corrections" in stamp["reason"]
    rows = _status(store)
    assert rows["striker_lukaku_2026_10_01"].status == "superseded"
    assert rows["keeper_2026_09_01"].current                       # 人审保护的没动
    assert "Lukaku 是首发中锋" not in render_profile(store.get(Team, TEAM).profile_notes, D16)
    log = read_supersede_log(store)
    assert len(log) == 1 and log[0]["file"] == "zucai/26186-research-m3.json"
    assert log[0]["accepted"] == ["striker_lukaku_2026_10_01"]
    assert log[0]["conflicts"][0]["key"] == "keeper_2026_09_01" and log[0]["needs_review"]
    # 重跑：同 key 同内容跳过，不再记一行
    writeback_research(store, research, home_id=TEAM, away_id=None,
                       origin="26186-research-m3.json", log_file="zucai/26186-research-m3.json")
    assert len(read_supersede_log(store)) == 1
    # 预演不写库、不留痕
    dry = writeback_research(_store(tmp_path / "b"), research, home_id=TEAM, away_id=None,
                             dry_run=True)
    assert dry["supersede_log"] and not (tmp_path / "b" / "decision" / SUPERSEDE_LOG).exists()


def test_coach_records_confirm_change_or_need_review(tmp_path):
    same = _store(tmp_path / "same")
    writeback_research(same, _research({"field": "coach_2026_12_16", "correct": "Allegri 仍在任",
                                        "confirms_coach": "Allegri"}),
                       home_id=TEAM, away_id=None, origin="m1.json")
    rows = _status(same)
    assert rows["coach_system_2026_27"].current and not rows["attack_profile_2026_27"].caveat
    mark = {n["key"]: n for n in same.get(Team, TEAM).profile_notes}["coach_2026_12_16"]
    assert mark["confirms_coach"]["source"] == "research"
    assert read_supersede_log(same)[0]["confirms_coach"] == "Allegri"
    assert not read_supersede_log(same)[0]["needs_review"]

    changed = _store(tmp_path / "changed")
    writeback_research(changed, _research({"field": "coach_2026_12_16", "correct": "Conte 接任",
                                           "confirms_coach": False}),
                       home_id=TEAM, away_id=None, origin="m1.json")
    rows = _status(changed)
    assert rows["coach_system_2026_27"].status == "superseded"
    assert rows["attack_profile_2026_27"].caveat
    assert read_supersede_log(changed)[0]["needs_review"] == []

    unclear = _store(tmp_path / "unclear")
    writeback_research(unclear, _research({"field": "coach_2026_12_16", "correct": "?"}),
                       home_id=TEAM, away_id=None, origin="m1.json")
    assert _status(unclear)["coach_system_2026_27"].status == "superseded"   # 按默认换帅
    assert "主帅记录没写是否同一主帅" in read_supersede_log(unclear)[0]["needs_review"][0]


def test_more_than_three_in_one_research_needs_review(tmp_path):
    notes = [_note(f"misc{i}_2026_10_0{i}", f"2026-10-0{i}", family=f"m{i}", kind="standing")
             for i in range(1, 5)]
    store = _store(tmp_path, notes)
    research = _research(
        {"field": "big_2026_12_16", "correct": "x", "supersedes": [n["key"] for n in notes[:2]]},
        {"field": "big2_2026_12_16", "correct": "y", "supersedes": [n["key"] for n in notes[2:]]})
    writeback_research(store, research, home_id=TEAM, away_id=None, origin="m1.json")
    log = read_supersede_log(store)
    assert all("一次取代 4 条" in r["needs_review"][-1] for r in log)
    assert all(_status(store)[n["key"]].status == "superseded" for n in notes)   # 照常执行


def test_restore_override_undoes_research_supersede_and_blocks_next_claim(tmp_path):
    store = _store(tmp_path)
    writeback_research(store, _research({"field": "striker_hojlund_2026_12_16", "correct": "c",
                                         "supersedes": ["striker_lukaku_2026_10_01"]}),
                       home_id=TEAM, away_id=None, origin="m1.json")
    path = tmp_path / "ov.json"
    path.write_text(json.dumps([{"id": TEAM, "key": "striker_lukaku_2026_10_01",
                                 "restore": True, "reason": "Lukaku 仍首发"}]))
    table = load_overrides(path)
    plan = plan_reclassify(store, overrides=table)
    assert plan["restore"][0]["claimed_by"] == ["striker_hojlund_2026_12_16"]
    assert apply_reclassify(store, by="jun", overrides=table)["restore"] == 1
    assert _status(store)["striker_lukaku_2026_10_01"].current
    notes = {n["key"]: n for n in store.get(Team, TEAM).profile_notes}
    assert "superseded_by" not in notes["striker_lukaku_2026_10_01"]
    assert notes["striker_hojlund_2026_12_16"]["supersedes"] == []
    assert not plan_reclassify(store, overrides=table)["restore"]           # 再跑无事可做
    # 之后研究再点它：记冲突、不执行
    writeback_research(store, _research({"field": "striker_x_2026_12_17", "correct": "d",
                                         "supersedes": ["striker_lukaku_2026_10_01"]},
                                        day="2026-12-17"),
                       home_id=TEAM, away_id=None, origin="m2.json")
    assert _status(store, date(2026, 12, 17))["striker_lukaku_2026_10_01"].current
    assert read_supersede_log(store)[-1]["conflicts"][0]["reason"] == "人审撤销过对它的取代"


def test_brief_profile_carries_keys_only_when_asked():
    text = render_profile(BASE, D16, keys=True)
    assert "[striker_lukaku_2026_10_01] Lukaku 是首发中锋" in text
    assert "[" not in render_profile(BASE, D16)


def test_premise_card_section_lists_this_issue_or_says_none():
    card = build_card({"home": "那不勒斯", "away": "米兰"}, match_no=1,
                      fair={"home": 0.4, "draw": 0.3, "away": 0.3},
                      profiles={"那不勒斯": BASE}, today=D16)
    assert "本期研究推翻的旧笔记" not in format_cards([card], issue="26186", today=D16)
    empty = format_cards([card], issue="26186", today=D16, superseded=[])
    assert "## 本期研究推翻的旧笔记" in empty and "  无（" in empty
    row = {"day": "2026-12-16", "file": "zucai/26186-research-m1.json", "entity": TEAM,
           "key": "striker_hojlund_2026_12_16", "accepted": ["striker_lukaku_2026_10_01"],
           "dropped": [{"key": "nope", "reason": "本实体没有这个 key"}], "conflicts": [],
           "confirms_coach": None, "needs_review": []}
    text = format_cards([card], issue="26186", today=D16, superseded=[row])
    assert ("2026-12-16 zucai/26186-research-m1.json ita-napoli [striker_hojlund_2026_12_16]："
            "推翻 striker_lukaku_2026_10_01；丢弃 nope（本实体没有这个 key）") in text


def test_cli_supersede_log_lists_entries(tmp_path):
    from nutmeg.interfaces.cli import app

    store = _store(tmp_path / "jczq")
    writeback_research(store, _research({"field": "coach_2026_12_16", "correct": "?"}),
                       home_id=TEAM, away_id=None, origin="m1.json")
    result = CliRunner().invoke(app, ["decision-profile", "--output-dir", str(tmp_path / "jczq"),
                                      "--supersede-log", "--team", TEAM])
    assert result.exit_code == 0, result.output
    assert "研究声明取代留痕 1 条（需人看 1 条）" in result.output
    assert "⚠️需人看：主帅记录没写是否同一主帅" in result.output
