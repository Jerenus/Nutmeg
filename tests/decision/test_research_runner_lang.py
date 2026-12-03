"""深研的语言参数与英文试跑通道（第 ② 块 4.1、4.4）。

一律用假的 claude 回调，不调模型。试跑通道的硬规矩在这里卡住：只往
`<data-dir>/trials/research-en/` 写、现役目录一个字节不动、开球后的比赛绝不补研究。"""
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from nutmeg.decision.research_lang import has_cjk
from nutmeg.decision.research_prompt import system_prompt
from nutmeg.decision.research_runner import RETRY_MARKER, _validate, run_day

BJ = ZoneInfo("Asia/Shanghai")
DAY = "2026-11-24"
LEG = {"match_id": "m-1", "name": "科莫-雅典AEK", "competition": "欧冠",
       "kickoff_bj": "2026-11-25T04:00:00+08:00",
       "fair": {"home": 0.74, "draw": 0.15, "away": 0.11}, "hhad_line": -1}


def _doc(**over) -> dict:
    """一份合契约的英文研究（最小集）。"""
    doc = {
        "lang": "en",
        "names_en": {"home": "Como", "away": "AEK Athens", "league": "UEFA Champions League"},
        "name": "科莫-雅典AEK",
        "summary": "Como are clearly the stronger side at home and should control the match.",
        "confidence": 3,
        "anchor_side": "home",
        "anchor_integrity": "pass",
        "license_questions": {"q1_spine": True, "q2_route": True, "q3a_opponent_scores": False,
                              "q3b_opponent_takes_points": False, "q4_no_context_flag": True},
        "death_three_proofs": {},
        "directional_flags": [],
        "nondirectional_flags": [],
        "crash_markers": [],
        "precedents": [],
        "stance": {"face": "3", "structure": "single", "cover": None, "confidence": 3,
                   "falsifier": "Void if Como fail to win within 90 minutes",
                   "why_not_market": "none", "tilt": None, "alt_face": "1",
                   "market_read": "agree"},
        "rubric": {"version": "r3", "items": {"S_anchor_side": {"answer": "home"}}},
    }
    doc.update(over)
    return doc


GOOD_EN = json.dumps(_doc(), ensure_ascii=False)
ZH_ANSWER = json.dumps(_doc(
    summary="科莫主场明显更强，近八场赢了七场，雅典AEK欧冠客场一场未胜，主胜是最可能的结果。",
    stance={**_doc()["stance"], "falsifier": "科莫九十分钟没赢即作废"},
), ensure_ascii=False)
GOOD_ZH = json.dumps({k: v for k, v in json.loads(ZH_ANSWER).items()
                      if k not in ("lang", "names_en")}, ensure_ascii=False)


# —— 校验：英文那一轮多三条，中文那一轮照旧 ————————————————————————

def test_english_run_accepts_a_document_that_declares_lang_and_names_en():
    doc = _validate(GOOD_EN, dict(LEG), lang="en")
    assert doc["lang"] == "en" and doc["names_en"]["league"] == "UEFA Champions League"
    assert doc["name"] == "科莫-雅典AEK"                 # 对阵名仍是简报给的中文名


def test_english_run_rejects_a_missing_or_wrong_lang():
    for bad in (_doc(lang="zh"), {k: v for k, v in _doc().items() if k != "lang"}):
        with pytest.raises(ValueError, match="lang"):
            _validate(json.dumps(bad, ensure_ascii=False), dict(LEG), lang="en")


def test_english_run_rejects_missing_or_empty_names_en():
    cases = (
        {k: v for k, v in _doc().items() if k != "names_en"},
        _doc(names_en={"home": "Como", "away": "AEK Athens"}),
        _doc(names_en={"home": "Como", "away": "AEK Athens", "league": "  "}),
        _doc(names_en={"home": "Como", "away": None, "league": "UEFA Champions League"}),
        _doc(names_en="Como v AEK Athens"),
    )
    for bad in cases:
        with pytest.raises(ValueError, match="names_en"):
            _validate(json.dumps(bad, ensure_ascii=False), dict(LEG), lang="en")


def test_english_run_rejects_a_summary_written_in_chinese():
    with pytest.raises(ValueError, match="English run answered in Chinese"):
        _validate(ZH_ANSWER, dict(LEG), lang="en")
    # 英文正文里夹一个中文队名、引一句中文原话：不到三成，照收
    mixed = _doc(summary="Como (科莫) are clearly the stronger side; the local report says "
                         "「主力中锋都在」 and nothing in the squad news contradicts it.")
    assert _validate(json.dumps(mixed, ensure_ascii=False), dict(LEG), lang="en")["lang"] == "en"


def test_english_run_holds_the_falsifier_to_five_words():
    short = _doc(stance={**_doc()["stance"], "falsifier": "Como fail to win"})
    with pytest.raises(ValueError, match="falsifier"):
        _validate(json.dumps(short, ensure_ascii=False), dict(LEG), lang="en")


def test_chinese_run_validates_exactly_as_before_and_never_asks_for_lang():
    doc = _validate(GOOD_ZH, dict(LEG))
    assert "lang" not in doc and "names_en" not in doc
    assert doc["stance"]["falsifier"] == "科莫九十分钟没赢即作废"
    assert _validate(GOOD_ZH, dict(LEG), lang="zh") == doc


# —— 现役路径：语言参数一路传到提示词、简报、重试提示 ————————————————————

def _live_board(root: Path, *, hours_ahead: float = 5) -> Path:
    day_dir = root / "daily" / DAY
    day_dir.mkdir(parents=True)
    kickoff = (datetime.now(BJ) + timedelta(hours=hours_ahead)).isoformat(timespec="seconds")
    (day_dir / "jczq-legs-base.json").write_text(json.dumps(
        {"day": DAY, "legs": {"周二006": {**LEG, "kickoff_bj": kickoff,
                                          "judgment_tier": "price_only", "faces": "310"}}},
        ensure_ascii=False), encoding="utf-8")
    return day_dir


def test_default_run_still_sends_the_chinese_prompt_and_brief(tmp_path):
    day_dir = _live_board(tmp_path)
    seen = []
    report = run_day(day=DAY, jczq_dir=tmp_path, data_dir=tmp_path,
                     claude=lambda system, brief: (seen.append((system, brief)) or (0, GOOD_ZH)),
                     fulfill=lambda argv: (0, ""), profile=lambda match_id: {})
    assert [row["status"] for row in report["matches"]] == ["done"]
    system, brief = seen[0]
    assert system == system_prompt() and brief.startswith("# 竞彩 周二006 · 科莫-雅典AEK（欧冠）")
    assert "lang" not in report and "trial" not in report        # 现役运行账的键不变
    assert "lang" not in json.loads((day_dir / "research-周二006.json").read_text("utf-8"))


def test_live_english_run_sends_english_prompt_and_brief_and_lands_in_the_live_dir(tmp_path):
    day_dir = _live_board(tmp_path)
    seen, fulfills = [], []
    report = run_day(day=DAY, jczq_dir=tmp_path, data_dir=tmp_path, lang="en",
                     claude=lambda system, brief: (seen.append((system, brief)) or (0, GOOD_EN)),
                     fulfill=lambda argv: fulfills.append(argv) or (0, ""),
                     profile=lambda match_id: {"home": "高位逼抢", "home_id": "ita-como"})
    assert [row["status"] for row in report["matches"]] == ["done"]
    system, brief = seen[0]
    assert system == system_prompt(lang="en")
    assert brief.startswith("# Jingcai 周二006 · 科莫-雅典AEK (欧冠)")
    assert "Home side store id: ita-como" in brief and "高位逼抢" in brief
    written = json.loads((day_dir / "research-周二006.json").read_text("utf-8"))
    assert written["lang"] == "en" and written["names_en"]["home"] == "Como"
    assert report["lang"] == "en" and "trial" not in report
    assert [argv[3] for argv in fulfills] == ["R0", "R1"]        # 现役英文照常登记
    assert not (tmp_path / "trials").exists()


def test_english_run_retries_after_max_turns_with_the_english_note(tmp_path):
    _live_board(tmp_path)
    briefs = []

    def fake(system, brief):
        briefs.append(brief)
        return (1, "Error: Reached max turns (24)") if len(briefs) == 1 else (0, GOOD_EN)

    report = run_day(day=DAY, jczq_dir=tmp_path, data_dir=tmp_path, lang="en", claude=fake,
                     fulfill=lambda argv: (0, ""), profile=lambda match_id: {})
    assert [row["status"] for row in report["matches"]] == ["done"]
    note = briefs[1][len(briefs[0]):]
    assert RETRY_MARKER in note and "at most 4 searches" in note and not has_cjk(note)


def test_run_day_rejects_an_unknown_language_and_a_trial_that_is_not_english(tmp_path):
    _live_board(tmp_path)
    common = dict(day=DAY, jczq_dir=tmp_path, data_dir=tmp_path,
                  claude=lambda system, brief: (0, GOOD_EN), fulfill=lambda argv: (0, ""))
    with pytest.raises(ValueError):
        run_day(lang="fr", **common)
    with pytest.raises(ValueError, match="trial"):
        run_day(trial=True, **common)                  # 试跑通道只有英文
    with pytest.raises(ValueError, match="trial"):
        run_day(trial=True, lang="zh", **common)
    assert not (tmp_path / "trials").exists()
    assert not (tmp_path / "daily" / DAY / "research-周二006.json").exists()


# —— 试跑通道 ——————————————————————————————————————————

def _snapshot(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def _world(tmp_path: Path, *, hours: tuple[float, ...] = (5, 6, -1)) -> tuple[Path, Path]:
    """一个像样的数据根：竞彩板三场（第三场已开球）、一份现役中文研究、一期足彩里一场独有场次。"""
    data_dir = tmp_path / ".nutmeg-data"
    day_dir = data_dir / "jczq" / "daily" / DAY
    day_dir.mkdir(parents=True)
    now = datetime.now(BJ)
    legs = {
        f"周二00{i}": {**LEG, "match_id": f"m-{i}", "name": f"主{i}-客{i}",
                       "kickoff_bj": (now + timedelta(hours=h)).isoformat(timespec="seconds"),
                       "judgment_tier": "price_only", "faces": "310"}
        for i, h in enumerate(hours, start=1)
    }
    (day_dir / "jczq-legs-base.json").write_text(
        json.dumps({"day": DAY, "legs": legs}, ensure_ascii=False), encoding="utf-8")
    # 现役中文研究已经在：试跑不能把它当成「已研究」，也不能盖掉它
    (day_dir / "research-周二001.json").write_text(GOOD_ZH, encoding="utf-8")
    zdir = data_dir / "zucai"
    zdir.mkdir()
    kickoff = (now + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")
    (zdir / "26169-issue.json").write_text(json.dumps({
        "issue_id": "26169", "sale_deadline": f"{DAY} 20:30",
        "matches": [{"match_no": 3, "competition": "英冠", "home_team": "甲", "away_team": "乙",
                     "kickoff_bj": kickoff}]}, ensure_ascii=False), encoding="utf-8")
    (zdir / "26169-store-ids.json").write_text(json.dumps({"3": {
        "match_no": 3, "match_id": "z-3", "fair": {"home": 0.4, "draw": 0.3, "away": 0.3}}}),
        encoding="utf-8")
    (zdir / "26169-research-m3.json").write_text(GOOD_ZH, encoding="utf-8")
    return data_dir, data_dir / "jczq"


def _trial(data_dir, jczq_dir, claude, **kwargs) -> dict:
    def no_fulfill(argv):
        raise AssertionError(f"试跑不许登记 RSI 义务：{argv}")

    return run_day(day=DAY, jczq_dir=jczq_dir, data_dir=data_dir, lang="en", trial=True,
                   claude=claude, fulfill=no_fulfill, profile=lambda match_id: {},
                   concurrency=1, **kwargs)


def test_trial_run_adds_files_only_under_trials_research_en(tmp_path):
    data_dir, jczq_dir = _world(tmp_path)
    before = _snapshot(data_dir)
    seen = []

    report = _trial(data_dir, jczq_dir,
                    lambda system, brief: (seen.append((system, brief)) or (0, GOOD_EN)))

    after = _snapshot(data_dir)
    added = sorted(set(after) - set(before))
    assert added and all(path.startswith("trials/research-en/") for path in added), added
    assert {path: after[path] for path in before} == before      # 原有文件一个字节不动
    status = {row["code"]: row["status"] for row in report["matches"]}
    assert status == {"周二001": "done", "周二002": "done", "周二003": "skipped_kicked_off",
                      "足彩26169-03": "done"}
    assert report["lang"] == "en" and report["trial"] is True
    # 落点：竞彩场按日、足彩独有场次按期；运行账与拒收件在旁边
    trial_root = data_dir / "trials" / "research-en"
    for rel in (f"{DAY}/research-周二001.json", f"{DAY}/research-周二002.json",
                "26169/26169-research-m3.json", f"{DAY}/research-run-{DAY}.json"):
        assert (trial_root / rel).is_file(), rel
    assert not (trial_root / DAY / "research-周二003.json").exists()
    written = json.loads((trial_root / DAY / "research-周二001.json").read_text("utf-8"))
    assert written["lang"] == "en" and written["captured_at"]
    # 假回调收到的是英文提示词与英文简报
    assert len(seen) == 3
    assert all(system == system_prompt(lang="en") for system, _ in seen)
    assert {brief.splitlines()[0] for _, brief in seen} == {
        "# Jingcai 周二001 · 主1-客1 (欧冠)", "# Jingcai 周二002 · 主2-客2 (欧冠)",
        "# Zucai 26169-03 · 甲-乙 (英冠)"}
    # 现役那份中文研究还在原地、还是中文；竞彩板没被标成 deep_research
    live = json.loads((jczq_dir / "daily" / DAY / "research-周二001.json").read_text("utf-8"))
    assert "lang" not in live
    board = json.loads((jczq_dir / "daily" / DAY / "jczq-legs-base.json").read_text("utf-8"))
    assert {leg["judgment_tier"] for leg in board["legs"].values()} == {"price_only"}


def test_trial_skips_a_match_that_has_kicked_off_and_records_why(tmp_path):
    data_dir, jczq_dir = _world(tmp_path)
    calls = []
    report = _trial(data_dir, jczq_dir,
                    lambda system, brief: (calls.append(brief) or (0, GOOD_EN)), code="周二003")
    assert report["matches"] == [
        {"code": "周二003", "status": "skipped_kicked_off", "reason": "kicked_off"}]
    assert calls == [] and report["written"] == 0
    assert not list((data_dir / "trials").rglob("research-周二003*"))


def test_trial_does_not_call_the_model_for_a_match_that_kicks_off_while_it_waits(tmp_path):
    """排队期间开球的场：轮到它时已经开球，不调模型。"""
    data_dir, jczq_dir = _world(tmp_path, hours=(1, 1.2, -1))
    clock = [datetime.now(BJ)]
    calls = []

    def fake(system, brief):
        calls.append(brief.splitlines()[0])
        clock[0] += timedelta(hours=1, minutes=30)     # 第一场研究完，第二场已经开球
        return 0, GOOD_EN

    report = _trial(data_dir, jczq_dir, fake, now=lambda: clock[0])
    status = {row["code"]: row for row in report["matches"]}
    # 足彩独有场次排在最前（8 小时后开球），研究它的 90 分钟里竞彩两场先后过了开球
    assert calls == ["# Zucai 26169-03 · 甲-乙 (英冠)"]
    assert status["足彩26169-03"]["status"] == "done"
    for code in ("周二001", "周二002", "周二003"):
        assert status[code]["status"] == "skipped_kicked_off", code
        assert status[code]["reason"] == "kicked_off", code
    assert sorted(p.name for p in (data_dir / "trials").rglob("*research-*.json")
                  if "research-run" not in p.name) == ["26169-research-m3.json"]


def test_trial_discards_a_result_that_comes_back_after_kickoff(tmp_path):
    """研究途中开球：结果不落盘——开球后写下的研究可能已经看到了比赛。"""
    data_dir, jczq_dir = _world(tmp_path, hours=(1, -1, -1))
    clock = [datetime.now(BJ)]

    def fake(system, brief):
        clock[0] += timedelta(hours=2)
        return 0, GOOD_EN

    report = _trial(data_dir, jczq_dir, fake, now=lambda: clock[0], code="周二001")
    assert report["matches"][0]["status"] == "skipped_kicked_off"
    assert report["matches"][0]["reason"] == "kicked_off"
    assert report["written"] == 0
    assert not list((data_dir / "trials").rglob("research-周二001.json"))


def test_trial_rejects_a_fake_that_answers_in_chinese_and_keeps_the_rejection_in_trials(tmp_path):
    data_dir, jczq_dir = _world(tmp_path)
    before = _snapshot(data_dir)
    report = _trial(data_dir, jczq_dir, lambda system, brief: (0, ZH_ANSWER), code="周二002")
    assert [(row["code"], row["status"]) for row in report["matches"]] == [("周二002", "rejected")]
    trial_day = data_dir / "trials" / "research-en" / DAY
    rejected = json.loads((trial_day / "research-周二002.rejected.json").read_text("utf-8"))
    assert "English run answered in Chinese" in rejected["error"]
    assert not (trial_day / "research-周二002.json").exists()
    after = _snapshot(data_dir)
    assert all(path.startswith("trials/research-en/") for path in set(after) - set(before))
    assert {path: after[path] for path in before} == before


def test_second_trial_run_skips_only_what_the_trial_itself_already_wrote(tmp_path):
    data_dir, jczq_dir = _world(tmp_path)
    _trial(data_dir, jczq_dir, lambda system, brief: (0, GOOD_EN))
    calls = []
    again = _trial(data_dir, jczq_dir,
                   lambda system, brief: (calls.append(brief) or (0, GOOD_EN)))
    status = {row["code"]: row["status"] for row in again["matches"]}
    assert status == {"周二001": "skipped_done", "周二002": "skipped_done",
                      "周二003": "skipped_kicked_off", "足彩26169-03": "skipped_done"}
    assert calls == []
    ledger = json.loads((data_dir / "trials" / "research-en" / DAY
                         / f"research-run-{DAY}.json").read_text("utf-8"))
    assert ledger["run_count"] == 2


def test_trial_budget_is_counted_on_its_own_ledger_not_the_live_one(tmp_path):
    """现役当天已经把预算用完，也不挡试跑；试跑用掉的也不记到现役账上。"""
    data_dir, jczq_dir = _world(tmp_path)
    runs = jczq_dir / "daily" / DAY / "research-runs"
    runs.mkdir()
    (runs / "live.json").write_text(json.dumps({
        "run_id": "rr-live", "idempotency_key": "x", "day": DAY, "budget": 2,
        "used_attempts": 2, "started_at": "2026-11-24T08:00:00+08:00", "matches": []}),
        encoding="utf-8")
    report = _trial(data_dir, jczq_dir, lambda system, brief: (0, GOOD_EN), budget=2)
    done = [row["code"] for row in report["matches"] if row["status"] == "done"]
    assert len(done) == 2 and report["used_attempts"] == 2
    assert [p.name for p in runs.iterdir()] == ["live.json"]


# —— 新表试跑通道（2026-12-03：结构字段重写第 1 阶段，中文、同一次调用里多填一张事实表）——————

def test_fields_trial_runs_in_chinese_with_the_suffix_and_lands_only_in_its_own_trial_dir(tmp_path):
    from nutmeg.decision.research_fields_trial import FIELDS_SUFFIX, FIELDS_TRIAL

    data_dir, jczq_dir = _world(tmp_path)
    before = _snapshot(data_dir)
    seen = []
    answer = json.dumps({**json.loads(GOOD_ZH), "fact_notes": [{"fact": "x"}],
                         "fact_table": {"motivation_low": "no"}}, ensure_ascii=False)

    def no_fulfill(argv):
        raise AssertionError(f"试跑不许登记 RSI 义务：{argv}")

    report = run_day(day=DAY, jczq_dir=jczq_dir, data_dir=data_dir, trial=True,
                     trial_name=FIELDS_TRIAL, prompt_suffix=FIELDS_SUFFIX,
                     claude=lambda system, brief: (seen.append((system, brief)) or (0, answer)),
                     fulfill=no_fulfill, profile=lambda match_id: {}, concurrency=1)

    after = _snapshot(data_dir)
    added = sorted(set(after) - set(before))
    assert added and all(path.startswith(f"trials/{FIELDS_TRIAL}/") for path in added), added
    assert {path: after[path] for path in before} == before      # 现役目录一个字节不动
    status = {row["code"]: row["status"] for row in report["matches"]}
    assert status == {"周二001": "done", "周二002": "done", "周二003": "skipped_kicked_off",
                      "足彩26169-03": "done"}
    assert report["trial"] is True and report["trial_name"] == FIELDS_TRIAL
    # 中文提示词原样 + 新表那一段；简报仍是中文
    assert all(system == system_prompt() + FIELDS_SUFFIX for system, _ in seen)
    assert all(brief.startswith("# ") and "Jingcai" not in brief for _, brief in seen)
    written = json.loads((data_dir / "trials" / FIELDS_TRIAL / DAY / "research-周二001.json")
                         .read_text("utf-8"))
    assert written["fact_table"] == {"motivation_low": "no"} and written["fact_notes"]
    assert not (data_dir / "trials" / "research-en").exists()


def test_the_english_trial_lane_still_refuses_chinese(tmp_path):
    data_dir, jczq_dir = _world(tmp_path)
    with pytest.raises(ValueError, match="trial"):
        run_day(day=DAY, jczq_dir=jczq_dir, data_dir=data_dir, trial=True, lang="zh",
                claude=lambda s, b: (0, GOOD_ZH), fulfill=lambda argv: (0, ""),
                profile=lambda match_id: {})
