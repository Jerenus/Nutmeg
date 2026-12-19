# tests/decision/test_profile_notes.py
"""画像笔记时效层（2026-12-14，26184 勒沃库森带着 11-04 伤停进研究）。"""
import json
from datetime import date

import pytest

from nutmeg.decision.entities import add_profile_note, merge_profile_notes, sync_entities
from nutmeg.decision.ontology import Team
from nutmeg.decision.premise_card import build_card
from nutmeg.decision.profile_notes import (
    STANDING,
    TIMELY,
    apply_cleanup,
    assess_notes,
    backup_store,
    classify,
    plan_cleanup,
    render_profile,
    research_state_notes,
    restore_note,
    retire_note,
    select_notes,
    writeback_research,
)
from nutmeg.decision.store import DecisionStore

TODAY = date(2026, 12, 14)


def _note(key, at, text=None, **extra):
    return {"key": key, "note": text or key, "evidence": "https://x.test/a", "at": at, **extra}


LEVERKUSEN = [
    _note("strength_baseline_2026_27", "2026-08-20", "上季德甲第6"),
    _note("coach_system_2026_27", "2026-08-20", "主帅 Carles Martínez Novell"),
    _note("availability_2026_08_20", "2026-08-20"),
    _note("injury_terrier_2026_10_17", "2026-10-17", "Terrier 12月前回不来"),
    _note("injuries_2026_11_04", "2026-11-04", "Kofane、Ben Seghir、Diaby、Doué、Badé缺阵"),
    _note("league_position_2026_10_18", "2026-10-18", "第6"),
    _note("league_position_2026_12_04", "2026-12-04", "第5"),
    _note("league_position_2026_12_09", "2026-12-09", "25分第3"),
    _note("injury_andrich_2026_12_04", "2026-12-04", "Andrich小腿伤缺"),
    _note("medina_domestic_ban_2026_12", "2026-12-05", "Medina德甲禁赛3场"),
    _note("cup_path_2026_12_02", "2026-12-04", "德国杯出局"),
    _note("europa_league_path_2026_12_09", "2026-12-09", "欧联第4"),
]


@pytest.mark.parametrize(("key", "family", "kind"), [
    ("strength_baseline_2026_27", "strength_baseline", STANDING),
    ("coach_system_2026_27", "coach_system", STANDING),
    ("squad_spine_2026_27", "squad_spine", STANDING),
    ("attack_profile_2026_27", "attack_profile", STANDING),
    ("home_away_profile_2025_26", "home_away_profile", STANDING),
    ("coach_2026_10_08", "coach", STANDING),
    ("injuries_2026_11_04", "availability", TIMELY),
    ("injury_terrier_2026_10_17", "availability", TIMELY),
    ("medina_domestic_ban_2026_12", "availability", TIMELY),
    ("baleba_status", "availability", TIMELY),
    ("availability_2026_10_window", "availability", TIMELY),
    ("long_term_injuries_2026_11", "long_absence", TIMELY),
    ("league_position_2026_12_09", "standing", TIMELY),
    ("league_pos_2026_10_31", "standing", TIMELY),
    ("status_2026_12_08", "standing", TIMELY),
    ("nl_standing_2026_11", "standing", TIMELY),
    ("form_2026_10_window", "form", TIMELY),
    ("cup_path_2026_12_02", "cup", TIMELY),
    ("europa_league_path_2026_12_09", "europe", TIMELY),
    ("ucl_league_phase_2026_12_07", "europe", TIMELY),
    ("starting_xi_continuity_2026_08_20", "lineup", TIMELY),
    ("state-2026-09-07", "state", TIMELY),
    ("state_2026_12_13", "state", TIMELY),
    ("watchlist_2026_08_20", "watchlist", TIMELY),
    ("tag:new_cb_pairing", "tag:new_cb_pairing", TIMELY),
    ("tag:promoted", "tag:promoted", STANDING),            # 赛季内有效的标签是常设
    ("result_baseline_2025_26", "result_baseline", STANDING),
    ("season_format", "season_format", STANDING),          # 表外：常设、照发
    ("uefa_list_chavez", "uefa_registration", STANDING),   # 欧战名单是赛季级
])
def test_classify_table(key, family, kind):
    assert classify(key) == (family, kind)


def test_note_fields_override_table():
    rows = assess_notes([_note("odd_key", "2026-12-01", kind=TIMELY, family="availability")],
                        TODAY)
    assert (rows[0].family, rows[0].kind) == ("availability", TIMELY)


def test_select_latest_per_family_and_drop_expired():
    keys = [str(r.note["key"]) for r in select_notes(LEVERKUSEN, TODAY)]
    # 常设照发
    assert "strength_baseline_2026_27" in keys and "coach_system_2026_27" in keys
    # 11-04 的伤停、10-17 的 Terrier 过期不发
    assert "injuries_2026_11_04" not in keys and "injury_terrier_2026_10_17" not in keys
    # 排名族只发最新一条
    assert [k for k in keys if k.startswith("league_position")] == ["league_position_2026_12_09"]
    # 单人伤停互不取代；国内杯赛不被欧战取代
    assert {"injury_andrich_2026_12_04", "medina_domestic_ban_2026_12",
            "cup_path_2026_12_02", "europa_league_path_2026_12_09"} <= set(keys)


def test_newer_team_snapshot_supersedes_single_player_notes():
    notes = [*LEVERKUSEN, _note("availability_2026_12_13", "2026-12-13", "Andrich伤缺、Medina停赛")]
    keys = [str(r.note["key"]) for r in select_notes(notes, TODAY)]
    assert "availability_2026_12_13" in keys
    assert "injury_andrich_2026_12_04" not in keys
    assert "medina_domestic_ban_2026_12" not in keys


def test_state_snapshot_covers_older_standing_and_availability():
    notes = [*LEVERKUSEN, _note("state_2026_12_13", "2026-12-13", "25分第3；Andrich伤缺")]
    rows = {str(r.note["key"]): r for r in assess_notes(notes, TODAY)}
    assert rows["state_2026_12_13"].current
    assert rows["league_position_2026_12_09"].status == "superseded"
    assert rows["injury_andrich_2026_12_04"].status == "superseded"
    assert rows["europa_league_path_2026_12_09"].current      # 欧战不归 state 覆盖


def test_valid_until_and_undated_and_ttl_override(monkeypatch):
    notes = [_note("injury_x", "2026-11-01", valid_until="2026-12-31"),
             {"key": "injuries", "note": "无日期", "evidence": "e"}]
    rows = {str(r.note["key"]): r for r in assess_notes(notes, TODAY)}
    assert rows["injury_x"].current                       # 笔记自带有效期优先
    assert rows["injuries"].status == "undated"           # 无日期的时效笔记不发
    monkeypatch.setenv("NUTMEG_PROFILE_TTL", "standing=1")
    rows = assess_notes([_note("league_position_2026_12_12", "2026-12-12")], TODAY)
    assert rows[0].status == "expired"


def test_render_marks_timely_notes_and_keeps_standing_plain():
    text = render_profile(LEVERKUSEN, TODAY)
    assert "上季德甲第6" in text and "上季德甲第6（截至" not in text
    assert "25分第3（截至 2026-12-09，赛前须按本场最新消息重核）" in text
    assert "Kofane" not in text and "12月前回不来" not in text
    assert "as of 2026-12-09; re-verify" in render_profile(LEVERKUSEN, TODAY, lang="en")


def test_premise_card_only_carries_current_notes():
    card = build_card({"home": "不来梅", "away": "勒沃"}, match_no=7, fair={},
                      profiles={"勒沃": LEVERKUSEN}, today=TODAY)
    rendered = card.render()
    assert "Kofane" not in rendered and "league_position_2026_10_18" not in rendered
    assert "截至 2026-12-09，赛前须按本场最新消息重核" in rendered


# ── 退役 / 恢复 / 种子回灌 ──────────────────────────────────────────────────────

def _store(tmp_path, notes=None):
    store = DecisionStore(tmp_path / "decision")
    store.upsert(Team(team_id="ger-bayer-leverkusen", name_zh="勒沃库森",
                      profile_notes=list(notes if notes is not None else LEVERKUSEN)))
    return store


def test_retire_is_soft_and_leaves_trace(tmp_path):
    store = _store(tmp_path)
    with pytest.raises(ValueError):
        retire_note(store, team_id="ger-bayer-leverkusen", key="injuries_2026_11_04",
                    reason="", by="jun")
    retire_note(store, team_id="ger-bayer-leverkusen", key="injuries_2026_11_04",
                reason="Kofane 已复出", by="jun")
    notes = store.get(Team, "ger-bayer-leverkusen").profile_notes
    note = next(n for n in notes if n["key"] == "injuries_2026_11_04")
    assert note["retired"]["by"] == "jun" and note["retired"]["reason"] == "Kofane 已复出"
    assert note["history"][-1]["op"] == "retire"
    assert len(notes) == len(LEVERKUSEN)                   # 留在 store
    restore_note(store, team_id="ger-bayer-leverkusen", key="injuries_2026_11_04", by="jun")
    note = next(n for n in store.get(Team, "ger-bayer-leverkusen").profile_notes
                if n["key"] == "injuries_2026_11_04")
    assert "retired" not in note and [h["op"] for h in note["history"]] == ["retire", "restore"]


def test_retired_note_not_revived_by_seed_merge_but_new_fact_overrides():
    seed = [_note("injuries_2026_11_04", "2026-11-04")]
    store_side = [{**seed[0], "retired": {"at": "2026-12-14T10:00:00+08:00", "by": "jun",
                                          "reason": "过期"},
                   "updated_at": "2026-12-14T10:00:00+08:00"}]
    assert merge_profile_notes(store_side, seed)[0].get("retired")        # 种子→store
    assert merge_profile_notes(seed, store_side)[0].get("retired")        # store→种子
    newer = [_note("injuries_2026_11_04", "2026-12-13", "新事实")]
    merged = merge_profile_notes(store_side, newer)[0]
    assert merged["note"] == "新事实" and not merged.get("retired")


def test_sync_entities_does_not_revive_retired_seed_note(tmp_path, monkeypatch):
    import nutmeg.decision.entities as entities

    seed_team = Team(team_id="ger-bayer-leverkusen", name_zh="勒沃库森",
                     profile_notes=[_note("injuries_2026_11_04", "2026-11-04")])
    monkeypatch.setattr(entities, "load_seed_entities", lambda: ([seed_team], []))
    store = _store(tmp_path, [_note("injuries_2026_11_04", "2026-11-04")])
    retire_note(store, team_id="ger-bayer-leverkusen", key="injuries_2026_11_04",
                reason="过期", by="cleanup")
    sync_entities(store)
    note = store.get(Team, "ger-bayer-leverkusen").profile_notes[0]
    assert note.get("retired")


def test_add_note_classifies_and_replay_does_not_revive(tmp_path):
    store = _store(tmp_path, [])
    add_profile_note(store, team_id="ger-bayer-leverkusen", key="league_position_2026_12_12",
                     note="第3", evidence="https://x.test", at="2026-12-12")
    note = store.get(Team, "ger-bayer-leverkusen").profile_notes[0]
    assert (note["kind"], note["family"]) == (TIMELY, "standing")
    retire_note(store, team_id="ger-bayer-leverkusen", key="league_position_2026_12_12",
                reason="r", by="b")
    message = add_profile_note(store, team_id="ger-bayer-leverkusen",
                               key="league_position_2026_12_12", note="第3",
                               evidence="https://x.test", at="2026-12-12")
    assert "未复活" in message
    assert store.get(Team, "ger-bayer-leverkusen").profile_notes[0].get("retired")


# ── 一次性清理 ──────────────────────────────────────────────────────────────────

def test_cleanup_retires_superseded_and_expired_timely_notes_only(tmp_path):
    store = _store(tmp_path)
    plan = plan_cleanup(store, TODAY)
    keys = {row["key"] for row in plan}
    assert {"injuries_2026_11_04", "injury_terrier_2026_10_17",
            "league_position_2026_12_04", "league_position_2026_10_18"} <= keys
    assert "strength_baseline_2026_27" not in keys and "league_position_2026_12_09" not in keys
    backup = backup_store(store, tmp_path / "backups")
    assert (backup / "teams.jsonl").exists()
    stats = apply_cleanup(store, TODAY, by="cleanup")
    assert stats["retired"] == len(plan) and stats["entities"] == 1
    notes = store.get(Team, "ger-bayer-leverkusen").profile_notes
    assert len(notes) == len(LEVERKUSEN)
    assert all(n.get("family") and n.get("kind") for n in notes)
    assert plan_cleanup(store, TODAY) == []                # 幂等


# ── 研究后回写 ─────────────────────────────────────────────────────────────────

RESEARCH = {
    "captured_at": "2026-12-13T01:49:25+08:00",
    "strength_balance": {
        "home_state": "12轮19分第6；左后卫三人缺阵。https://a.test/bremen ｜ all injured",
        "away_state": "25分第3；Andrich伤缺、Medina停赛。https://a.test/lev ｜ only ones out",
    },
    "schedule": {"away_prev": "12-10 欧联4-0胜贝西克塔斯"},
    "rubric": {"items": {
        "F_absence_home": {"answer": "yes", "note": "Stage缺阵", "source": "https://a.test/h"},
        "F_absence_away": {"answer": "yes", "note": "Andrich缺阵", "source": "https://a.test/l"},
        "F_suspension": {"answer": "away", "note": "Medina停赛", "source": "https://a.test/s"},
        "O_other_event": {"answer": "away", "note": "Schick存疑", "source": ""},
    }},
    "premise_corrections": [
        {"subject": "ger-werder-bremen", "subject_type": "team", "field": "standing_2026_12_12",
         "correct": "19分第6", "evidence": "https://a.test/b", "as_of": "2026-12-12"},
        {"subject": "ger-werder-bremen", "subject_type": "team", "field": "coach",
         "correct": "无证据", "evidence": "", "as_of": "2026-12-12"},
    ],
}


def test_research_state_notes_need_url_and_date():
    notes = research_state_notes(RESEARCH, "away")
    by_key = {n["key"]: n for n in notes}
    assert by_key["state_2026_12_13"]["note"].startswith("25分第3")
    assert "https://a.test/lev" in by_key["state_2026_12_13"]["evidence"]
    assert "上一场：12-10" in by_key["state_2026_12_13"]["note"]
    avail = by_key["availability_2026_12_13"]
    assert "Andrich缺阵" in avail["note"] and "Medina停赛" in avail["note"]
    assert "Schick" not in avail["note"]                 # 无 URL 的不写
    no_url = {**RESEARCH, "strength_balance": {"home_state": "第6，没有出处"}, "rubric": {}}
    assert research_state_notes(no_url, "home") == []
    assert research_state_notes({**RESEARCH, "captured_at": ""}, "home") == []


def test_writeback_supersedes_old_notes_and_is_idempotent(tmp_path):
    store = _store(tmp_path)
    store.upsert(Team(team_id="ger-werder-bremen", name_zh="不来梅", profile_notes=[]))
    report = writeback_research(store, RESEARCH, home_id="ger-werder-bremen",
                                away_id="ger-bayer-leverkusen", origin="m7.json")
    assert report["written"] == 5        # 双方 state+availability 共 4 条 + 1 条有证据的纠正
    again = writeback_research(store, RESEARCH, home_id="ger-werder-bremen",
                               away_id="ger-bayer-leverkusen", origin="m7.json")
    assert again["written"] == 0
    lev = store.get(Team, "ger-bayer-leverkusen").profile_notes
    text = render_profile(lev, TODAY)
    assert ("25分第3；Andrich伤缺、Medina停赛；上一场：12-10 欧联4-0胜贝西克塔斯"
            "（截至 2026-12-13") in text
    assert "第5" not in text and "Andrich小腿伤缺" not in text
    bremen = {n["key"]: n for n in store.get(Team, "ger-werder-bremen").profile_notes}
    assert bremen["standing_2026_12_12"]["family"] == "standing"
    assert "coach" not in bremen


def test_writeback_does_not_revive_retired_identical_note(tmp_path):
    store = _store(tmp_path, [])
    writeback_research(store, RESEARCH, home_id=None, away_id="ger-bayer-leverkusen")
    retire_note(store, team_id="ger-bayer-leverkusen", key="state_2026_12_13",
                reason="人工判错", by="jun")
    writeback_research(store, RESEARCH, home_id=None, away_id="ger-bayer-leverkusen")
    note = next(n for n in store.get(Team, "ger-bayer-leverkusen").profile_notes
                if n["key"] == "state_2026_12_13")
    assert note.get("retired")


def test_refresh_hook_writes_back_day_research(tmp_path, monkeypatch):
    from nutmeg.interfaces.cli import research as research_cli

    day = "2026-12-13"
    day_dir = tmp_path / "jczq" / "daily" / day
    day_dir.mkdir(parents=True)
    (day_dir / "jczq-legs-base.json").write_text(json.dumps({"legs": {"周日007": {
        "home_team": "不来梅", "away_team": "勒沃库森"}}}), encoding="utf-8")
    (day_dir / "research-周日007.json").write_text(json.dumps(RESEARCH), encoding="utf-8")
    store = DecisionStore(tmp_path / "jczq" / "decision")
    store.upsert(Team(team_id="ger-bayer-leverkusen", name_zh="勒沃库森", profile_notes=[]))
    monkeypatch.setattr("nutmeg.decision.profile_notes._team_ids",
                        lambda home, away: (None, "ger-bayer-leverkusen"))
    research_cli._profile_writeback(day, tmp_path)
    keys = {n["key"] for n in store.get(Team, "ger-bayer-leverkusen").profile_notes}
    assert {"state_2026_12_13", "availability_2026_12_13"} <= keys


# ── 2026-12-15：常设笔记被取代的漏洞（水晶宫主帅、佛罗伦萨主帅、那不勒斯欧冠两条）──

from nutmeg.decision.profile_notes import (  # noqa: E402
    apply_reclassify,
    load_overrides,
    plan_reclassify,
    render_note,
    supersede_note,
    write_entity_notes,
)

D15 = date(2026, 12, 15)

PALACE = [
    _note("strength_baseline_2026_27", "2026-08-20", "上季第15", family="", kind=""),
    _note("coach_system_2026_27", "2026-08-20", "Pierre Sage接替Glasner"),
    _note("cohesion_2026_08_20", "2026-08-20", "磨合标签=高不确定:新帅"),
    _note("defence_profile_2026_27", "2026-08-20", "新帅防线职责未定"),
    _note("home_away_profile_2025_26", "2026-08-20", "主场19战4胜"),
    # 第一版表自动补的族/类（库里现状）：按现行表重算
    _note("gk_henderson_2026_10_31", "2026-10-29", "Henderson已伤愈归队",
          family="gk_henderson", kind=STANDING),
    _note("coach_2026_11_16", "2026-11-29", "Sage 11-12 被解雇，Frank 11-16 接任",
          family="coach", kind=STANDING),
]


def _status(rows):
    return {r.note["key"]: r for r in rows}


def test_newer_coach_record_supersedes_preseason_coach_system():
    rows = _status(assess_notes(PALACE, D15))
    assert rows["coach_system_2026_27"].status == "superseded"
    assert "coach_2026_11_16" in rows["coach_system_2026_27"].reason
    assert rows["coach_2026_11_16"].current
    current = [r.note["key"] for r in select_notes(PALACE, D15)]
    assert "coach_system_2026_27" not in current
    # 季前体系类画像不隐藏，标「写于主帅记录之前」；记录类（上季战绩）不标
    cohesion = rows["cohesion_2026_08_20"]
    assert cohesion.current and cohesion.caveat
    assert "写于 2026-08-20，早于主帅记录 coach_2026_11_16（2026-11-29）" in render_note(cohesion)
    assert "written 2026-08-20, before the head-coach record" in render_note(cohesion, lang="en")
    assert rows["defence_profile_2026_27"].caveat
    assert not rows["home_away_profile_2025_26"].caveat
    assert not rows["strength_baseline_2026_27"].caveat
    assert render_note(rows["home_away_profile_2025_26"]) == "主场19战4胜"


def test_new_season_coach_system_supersedes_last_season_coach_record():
    notes = [_note("coach_2026_03_01", "2026-03-01", "主帅 A"),
             _note("coach_system_2026_27", "2026-08-20", "主帅 B")]
    rows = _status(assess_notes(notes, D15))
    assert rows["coach_2026_03_01"].status == "superseded"
    assert rows["coach_system_2026_27"].current and not rows["coach_system_2026_27"].caveat


def test_coach_status_is_timely_and_does_not_unseat_coach_system():
    notes = [_note("coach_system_2026_27", "2026-08-20", "现任主帅 Allegri"),
             _note("cohesion_2026_08_20", "2026-08-20", "中等换血"),
             # 库里第一版表自动补的是 coach/standing
             _note("coach_status_2026_12_08", "2026-12-08", "帅位悬空",
                   family="coach", kind=STANDING)]
    rows = _status(assess_notes(notes, D15))
    assert rows["coach_system_2026_27"].current
    assert not rows["cohesion_2026_08_20"].caveat
    status = rows["coach_status_2026_12_08"]
    assert (status.family, status.kind, status.current) == ("coach_status", TIMELY, True)
    later = _status(assess_notes(notes, date(2027, 1, 2)))
    assert later["coach_status_2026_12_08"].status == "expired"


@pytest.mark.parametrize(("key", "family", "kind"), [
    ("gk_henderson_2026_10_31", "lineup", TIMELY),
    ("gk_injuries_2026_11_13", "availability", TIMELY),
    ("squad_2026_10_28", "squad_status", TIMELY),
    ("squad_spine_2026_27", "squad_spine", STANDING),
    ("uel_squad_2026_12_10", "uefa_squad", TIMELY),
    ("angulo_uel_squad_2026_10_16", "uefa_squad", TIMELY),
    ("uefa_list_chavez_2026_12_07", "uefa_squad", TIMELY),
    ("uefa_list_2026_10", "uefa_registration", STANDING),
    ("away_record_2026_11_02", "standing", TIMELY),
    ("coach_status_2026_12_08", "coach_status", TIMELY),
    ("coach_2026_11_16", "coach", STANDING),
    ("adingra_2026_10_14", "adingra", STANDING),     # 拿不准：只是球员名，不进表
])
def test_classify_v2_rules(key, family, kind):
    assert classify(key) == (family, kind)


def test_v1_auto_fields_rederived_but_manual_fields_kept():
    auto = _note("gk_henderson_2026_10_31", "2026-10-29", family="gk_henderson", kind=STANDING)
    manual = {**auto, "classified_by": "manual"}
    assert assess_notes([auto], D15)[0].status == "expired"
    kept = assess_notes([manual], D15)[0]
    assert (kept.family, kept.kind, kept.status) == ("gk_henderson", STANDING, "current")
    # 自带的族与第一版表不同 → 视为人定，照旧以笔记为准
    odd = _note("odd_key", "2026-12-01", kind=TIMELY, family="availability")
    assert (assess_notes([odd], D15)[0].family) == "availability"


def test_same_asof_tie_broken_by_write_time_full_tie_keeps_both():
    napoli = [_note("ucl_path_2026_12_08", "2026-12-08", "5轮4分"),
              _note("ucl_path_2026_12_13", "2026-12-08", "6轮7分",
                    updated_at="2026-12-14T21:45:58+08:00")]
    rows = _status(assess_notes(napoli, D15))
    assert rows["ucl_path_2026_12_08"].status == "superseded"
    assert rows["ucl_path_2026_12_13"].current
    # 无 updated_at 时按键名里的日期
    plain = [_note("ucl_path_2026_12_13", "2026-12-08", "新"),
             _note("ucl_path_2026_12_08", "2026-12-08", "旧")]
    assert [r.note["note"] for r in select_notes(plain, D15)] == ["新"]
    # 同一次回写落的两条（日期、写入时刻全同）一起留
    stamp = "2026-12-14T21:45:57+08:00"
    same = [_note("availability_2026_12_13", "2026-12-13", "后防四人伤缺", updated_at=stamp),
            _note("injuries_2026_12_13", "2026-12-13", "Beelen骨折", updated_at=stamp)]
    assert len(select_notes(same, D15)) == 2


def test_newer_dated_standing_version_supersedes_same_key_family():
    notes = [_note("transfers_2026_10_14", "2026-10-14", "夏窗签 Timber"),
             _note("transfers_2026_12_01", "2026-12-01", "冬窗前名单"),
             _note("transfers_summer", "", "无日期的不参与")]
    rows = _status(assess_notes(notes, D15))
    assert rows["transfers_2026_10_14"].status == "superseded"
    assert rows["transfers_2026_12_01"].current and rows["transfers_summer"].current


def test_explicit_supersedes_stamps_old_note_and_is_reversible(tmp_path):
    store = _store(tmp_path, [_note("summer_window_2026", "2026-08-20", "引入 A、B"),
                              _note("cohesion_2026_08_20", "2026-08-20", "中等换血")])
    written = write_entity_notes(store, Team, "ger-bayer-leverkusen", [
        {**_note("squad_rebuild_2026_12_10", "2026-12-10", "A 已离队"),
         "supersedes": ["summer_window_2026", "no_such_key"], "source": "m3.json"}])
    assert written == 1
    notes = {n["key"]: n for n in store.get(Team, "ger-bayer-leverkusen").profile_notes}
    old = notes["summer_window_2026"]
    assert old["note"] == "引入 A、B"                       # 不删
    assert old["superseded_by"]["key"] == "squad_rebuild_2026_12_10"
    assert old["history"][-1]["op"] == "supersede"
    rows = _status(assess_notes(list(notes.values()), D15))
    assert rows["summer_window_2026"].status == "superseded"
    assert "被 squad_rebuild_2026_12_10 取代" in rows["summer_window_2026"].reason
    assert rows["cohesion_2026_08_20"].current
    # 取代者被判错退役 → 原笔记自动回来
    retire_note(store, team_id="ger-bayer-leverkusen", key="squad_rebuild_2026_12_10",
                reason="判错", by="jun")
    back = _status(assess_notes(store.get(Team, "ger-bayer-leverkusen").profile_notes, D15))
    assert back["summer_window_2026"].current
    # 恢复撤掉显式标记
    restore_note(store, team_id="ger-bayer-leverkusen", key="summer_window_2026", by="jun")
    restored = {n["key"]: n for n in store.get(Team, "ger-bayer-leverkusen").profile_notes}
    assert "superseded_by" not in restored["summer_window_2026"]


def test_manual_supersede_and_add_note_supersedes(tmp_path):
    store = _store(tmp_path, [_note("coach_contract_2026_11", "2026-11-01", "合同到 2027"),
                              _note("tactics_old", "2026-08-20", "四后卫")])
    msg = supersede_note(store, team_id="ger-bayer-leverkusen", key="tactics_old",
                         superseded_by="coach_contract_2026_11", by="jun", reason="换体系")
    assert "已标为被 coach_contract_2026_11 取代" in msg
    with pytest.raises(ValueError):
        supersede_note(store, team_id="ger-bayer-leverkusen", key="tactics_old",
                       superseded_by="nope", by="jun")
    add_profile_note(store, team_id="ger-bayer-leverkusen", key="contract_2026_12_10",
                     note="提前续约", evidence="https://x.test/c", at="2026-12-10",
                     supersedes=["coach_contract_2026_11"], kind=STANDING)
    notes = {n["key"]: n for n in store.get(Team, "ger-bayer-leverkusen").profile_notes}
    assert notes["coach_contract_2026_11"]["superseded_by"]["key"] == "contract_2026_12_10"
    assert notes["contract_2026_12_10"]["classified_by"] == "manual"
    assert [r.note["key"] for r in select_notes(list(notes.values()), D15)] == [
        "contract_2026_12_10"]


def test_same_key_overwrite_of_standing_note_archives_previous(tmp_path):
    store = _store(tmp_path, [_note("coach_system_2026_27", "2026-08-20", "主帅 Grosso")])
    write_entity_notes(store, Team, "ger-bayer-leverkusen", [
        _note("coach_system_2026_27", "2026-10-17", "主帅 Vanoli", source="m9.json")])
    note = store.get(Team, "ger-bayer-leverkusen").profile_notes[0]
    assert note["note"] == "主帅 Vanoli"
    assert note["history"][-1]["previous"]["note"] == "主帅 Grosso"


def test_writeback_correction_with_supersedes_marks_old_note(tmp_path):
    store = _store(tmp_path, [_note("summer_window_2026", "2026-08-20", "Kean 在队")])
    research = {"captured_at": "2026-12-13T10:00:00+08:00", "premise_corrections": [
        {"subject": "ger-bayer-leverkusen", "subject_type": "team",
         "field": "departures_2026_12_13", "given": "Kean 在队", "correct": "Kean 已去科莫",
         "evidence": "https://x.test/k", "as_of": "2026-12-13",
         "supersedes": ["summer_window_2026"]}]}
    writeback_research(store, research, home_id="ger-bayer-leverkusen", away_id=None)
    notes = {n["key"]: n for n in store.get(Team, "ger-bayer-leverkusen").profile_notes}
    assert notes["summer_window_2026"]["superseded_by"]["key"] == "departures_2026_12_13"


def test_reclassify_migration_plans_applies_and_respects_overrides(tmp_path):
    notes = [
        _note("gk_henderson_2026_10_31", "2026-10-29", family="gk_henderson", kind=STANDING),
        _note("coach_status_2026_12_08", "2026-12-08", family="coach", kind=STANDING),
        _note("adingra_2026_10_14", "2026-10-14", family="adingra", kind=STANDING),
        _note("saliba_2026_12_06", "2026-12-05", family="saliba", kind=STANDING),
        _note("squad_spine_2026_11_29", "2026-11-28", family="squad_spine", kind=STANDING),
        _note("cohesion_2026_08_20", "2026-08-20", family="cohesion", kind=STANDING),
        _note("odd_manual", "2026-12-01", family="availability", kind=TIMELY),
    ]
    store = _store(tmp_path, notes)
    overrides_file = tmp_path / "overrides.json"
    overrides_file.write_text(json.dumps([{"id": "ger-bayer-leverkusen",
                                           "key": "saliba_2026_12_06",
                                           "family": "availability", "kind": TIMELY,
                                           "reason": "伤愈复出＝伤停"}]), encoding="utf-8")
    table = load_overrides(overrides_file)
    plan = plan_reclassify(store, overrides=table)
    assert {r["key"] for r in plan["reclassify"]} == {"gk_henderson_2026_10_31",
                                                      "coach_status_2026_12_08"}
    assert [r["key"] for r in plan["override"]] == ["saliba_2026_12_06"]
    assert {r["key"] for r in plan["uncertain"]} == {"adingra_2026_10_14",
                                                     "squad_spine_2026_11_29"}
    before = json.dumps([n["note"] for n in store.get(Team, "ger-bayer-leverkusen")
                         .profile_notes])
    stats = apply_reclassify(store, by="test", overrides=table)
    assert stats == {"reclassify": 2, "override": 1, "confirm": 0, "supersede": 0,
                     "restore": 0, "entities": 1}
    after = {n["key"]: n for n in store.get(Team, "ger-bayer-leverkusen").profile_notes}
    assert json.dumps([n["note"] for n in after.values()]) == before    # 内容一字不动
    assert (after["gk_henderson_2026_10_31"]["family"],
            after["gk_henderson_2026_10_31"]["kind"]) == ("lineup", TIMELY)
    assert after["gk_henderson_2026_10_31"]["history"][-1]["op"] == "reclassify"
    assert after["saliba_2026_12_06"]["classified_by"] == "manual"
    assert after["adingra_2026_10_14"]["family"] == "adingra"
    # 再跑一遍无事可做
    again = plan_reclassify(store, overrides=table)
    assert not again["reclassify"] and not again["override"]


# ── 2026-12-15 第二轮：没换帅的队，确认同一主帅的记录不取代 coach_system、不加标注 ──

CITY = [
    _note("coach_system_2026_27", "2026-08-20", "Maresca接替Guardiola;重视控球位置结构"),
    _note("cohesion_2026_08_20", "2026-08-20", "新体系装配"),
    _note("coach_2026_10_13", "2026-10-13", "现任主帅 Enzo Maresca",
          confirms_coach={"coach": "Enzo Maresca", "basis": "两条都写 Maresca"}),
]


def test_confirming_coach_record_keeps_coach_system_and_adds_no_caveat():
    rows = _status(assess_notes(CITY, D15))
    assert rows["coach_system_2026_27"].current
    assert rows["coach_2026_10_13"].current
    assert not rows["cohesion_2026_08_20"].caveat
    # 没带标记的主帅记录默认仍按换帅处理
    plain = [{k: v for k, v in n.items() if k != "confirms_coach"} for n in CITY]
    assert _status(assess_notes(plain, D15))["coach_system_2026_27"].status == "superseded"


def test_confirming_record_still_supersedes_older_coach_records_and_later_change_wins():
    bayern = [
        _note("coach_system_2026_27", "2026-08-20", "现任主帅 Kompany"),
        _note("cohesion_2026_08_20", "2026-08-20", "延续"),
        _note("coach_2026_10_31", "2026-10-30", "Kompany 住院，Danks 代理",
              confirms_coach={"coach": "Kompany", "basis": "仍是主帅"}),
        _note("coach_2026_11_28", "2026-11-28", "Kompany 已回归",
              confirms_coach={"coach": "Kompany", "basis": "回归"}),
    ]
    rows = _status(assess_notes(bayern, D15))
    assert rows["coach_2026_10_31"].status == "superseded"      # 被更新的确认记录取代
    assert rows["coach_system_2026_27"].current and rows["coach_2026_11_28"].current
    assert not rows["cohesion_2026_08_20"].caveat
    # 之后真换帅：取代 coach_system 和旧确认记录；标注指向现行主帅记录
    fired = [*bayern, _note("coach_2026_12_10", "2026-12-10", "Kompany 下课，X 接任")]
    rows = _status(assess_notes(fired, D15))
    assert rows["coach_system_2026_27"].status == "superseded"
    assert rows["coach_2026_11_28"].status == "superseded"
    assert rows["cohesion_2026_08_20"].caveat[2] == "coach_2026_12_10"
    # 换帅后再写确认：确认记录成为现行主帅记录，标注仍在（季前体系写于换帅前）
    again = [*fired, _note("coach_2026_12_14", "2026-12-14", "X 在任",
                           confirms_coach={"coach": "X", "basis": "确认"})]
    rows = _status(assess_notes(again, D15))
    assert rows["coach_system_2026_27"].status == "superseded"
    assert rows["coach_2026_12_10"].status == "superseded"
    assert rows["cohesion_2026_08_20"].caveat[2] == "coach_2026_12_14"


def test_overrides_confirm_and_supersede_rows(tmp_path):
    store = _store(tmp_path, [
        _note("coach_system_2026_27", "2026-08-20", "现任主帅 Maresca"),
        _note("coach_2026_10_13", "2026-10-13", "现任主帅 Enzo Maresca"),
        _note("roster_forwards_2026_10_16", "2026-10-15", "锋线 Jesus 中锋"),
        _note("striker_2026_12_08", "2026-12-08", "主力中锋拉菲尼亚"),
    ])
    path = tmp_path / "ov.json"
    path.write_text(json.dumps([
        {"id": "ger-bayer-leverkusen", "key": "coach_2026_10_13",
         "confirms_coach": "Enzo Maresca", "basis": "coach_system 写 Maresca；本条写 Maresca"},
        {"id": "ger-bayer-leverkusen", "key": "roster_forwards_2026_10_16",
         "superseded_by": "striker_2026_12_08", "reason": "中锋已是拉菲尼亚"},
    ]), encoding="utf-8")
    table = load_overrides(path)
    plan = plan_reclassify(store, overrides=table)
    assert [r["key"] for r in plan["confirm"]] == ["coach_2026_10_13"]
    assert [r["key"] for r in plan["supersede"]] == ["roster_forwards_2026_10_16"]
    assert not plan["uncertain"] and not plan["missing"]
    stats = apply_reclassify(store, by="test", overrides=table)
    assert (stats["confirm"], stats["supersede"]) == (1, 1)
    notes = store.get(Team, "ger-bayer-leverkusen").profile_notes
    rows = _status(assess_notes(notes, D15))
    assert rows["coach_system_2026_27"].current
    assert rows["roster_forwards_2026_10_16"].status == "superseded"
    by_key = {n["key"]: n for n in notes}
    assert by_key["coach_2026_10_13"]["confirms_coach"]["coach"] == "Enzo Maresca"
    assert by_key["coach_2026_10_13"]["history"][-1]["op"] == "confirm_coach"
    assert not plan_reclassify(store, overrides=table)["confirm"]      # 再跑无事可做
    # 清单错：同一条两次、非主帅记录标确认、取代者不存在、库里没有这条
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([{"id": "x", "key": "k", "family": "a", "kind": TIMELY},
                               {"id": "x", "key": "k", "family": "b", "kind": TIMELY}]))
    with pytest.raises(ValueError):
        load_overrides(bad)
    for row in ({"id": "ger-bayer-leverkusen", "key": "striker_2026_12_08",
                 "confirms_coach": "X", "basis": "b"},
                {"id": "ger-bayer-leverkusen", "key": "striker_2026_12_08",
                 "superseded_by": "nope"}):
        bad.write_text(json.dumps([row]))
        with pytest.raises(ValueError):
            plan_reclassify(store, overrides=load_overrides(bad))
    bad.write_text(json.dumps([{"id": "ger-bayer-leverkusen", "key": "gone",
                                "family": "a", "kind": TIMELY}]))
    assert plan_reclassify(store, overrides=load_overrides(bad))["missing"]
    with pytest.raises(ValueError):
        apply_reclassify(store, by="t", overrides=load_overrides(bad))


def test_add_note_confirms_coach(tmp_path):
    store = _store(tmp_path, [_note("coach_system_2026_27", "2026-08-20", "主帅 A")])
    add_profile_note(store, team_id="ger-bayer-leverkusen", key="coach_2026_12_10",
                     note="主帅 A 在任", evidence="https://x.test/c", at="2026-12-10",
                     confirms_coach={"coach": "A", "basis": "两条同名"})
    rows = _status(assess_notes(store.get(Team, "ger-bayer-leverkusen").profile_notes, D15))
    assert rows["coach_system_2026_27"].current
    with pytest.raises(ValueError):
        add_profile_note(store, team_id="ger-bayer-leverkusen", key="standing_2026_12_10",
                         note="第3", evidence="https://x.test/c", at="2026-12-10",
                         confirms_coach={"coach": "A", "basis": "b"})


def test_writeback_spine_correction_with_new_dated_key_retires_the_preseason_seed(tmp_path):
    """2026-12-19：研究按契约新建 squad_spine_<日> 并点名旧条 → 季前种子条被取代、新条进提示。"""
    seed = _note("squad_spine_2026_27", "2026-08-20", "中轴：Andrich(M,32场)")
    store = _store(tmp_path, [seed])
    research = {"captured_at": "2026-12-20T10:00:00+08:00", "premise_corrections": [
        {"subject": "ger-bayer-leverkusen", "subject_type": "team",
         "field": "squad_spine_2026_12_20", "given": "中轴：Andrich(M,32场)",
         "correct": "本季联赛中轴：Flekken 13/13、Tapsoba 13/13；Andrich 首发 1/7",
         "evidence": "https://x.test/roster", "as_of": "2026-12-20",
         "supersedes": ["squad_spine_2026_27"]}]}
    writeback_research(store, research, home_id="ger-bayer-leverkusen", away_id=None)
    notes = store.get(Team, "ger-bayer-leverkusen").profile_notes
    by_key = {n["key"]: n for n in notes}
    assert by_key["squad_spine_2026_27"]["superseded_by"]["key"] == "squad_spine_2026_12_20"
    shown = render_profile(notes, date(2026, 12, 20), keys=True)
    assert "[squad_spine_2026_12_20]" in shown and "squad_spine_2026_27" not in shown


# ── 点名类常设画像的时效标注（2026-12-19，季前种子中轴条四个月没换掉）──────────────

def test_named_standing_notes_carry_their_date_and_turn_into_leads_after_review_days():
    notes = [_note("squad_spine_2026_27", "2026-08-20", "中轴：Andrich(M,32场)"),
             _note("defence_profile_2026_12_19", "2026-12-19", "防线：Tapsoba 13/13"),
             _note("strength_baseline_2026_27", "2026-08-20", "上季德甲第6")]
    text = render_profile(notes, date(2026, 12, 20))
    assert ("中轴：Andrich(M,32场)（写于 2026-08-20，122 天没有更新或确认：只当线索，"
            "人员以本季事实为准）") in text
    assert "防线：Tapsoba 13/13（写于 2026-12-19）" in text
    assert "上季德甲第6；" in text or text.endswith("上季德甲第6")     # 记录类不标
    en = render_profile(notes, date(2026, 12, 20), lang="en")
    assert "written 2026-08-20, not updated or confirmed for 122 days: a lead only" in en


def test_confirmed_at_restarts_the_clock_and_the_threshold_is_configurable(monkeypatch):
    note = _note("squad_spine_2026_27", "2026-08-20", "中轴", confirmed_at="2026-12-01")
    assert render_profile([note], date(2026, 12, 20)) == "中轴（写于 2026-12-01）"
    monkeypatch.setenv("NUTMEG_PROFILE_REVIEW_DAYS", "10")
    assert "19 天没有更新或确认：只当线索" in render_profile([note], date(2026, 12, 20))


def test_review_mark_survives_premise_card_truncation_and_sits_with_the_coach_caveat():
    long_text = "中轴：" + "某某(M,30场)、" * 40
    notes = [_note("squad_spine_2026_27", "2026-08-20", long_text),
             _note("coach_2026_10_18", "2026-10-18", "换帅：Hjulmand")]
    card = build_card({"home": "勒沃", "away": "不来梅"}, match_no=7, fair={},
                      profiles={"勒沃": notes}, today=date(2026, 12, 20))
    line = next(x for x in card.render().splitlines() if "squad_spine_2026_27" in x)
    assert "…（写于 2026-08-20，122 天没有更新或确认：只当线索" in line
    assert "早于主帅记录 coach_2026_10_18" in line
