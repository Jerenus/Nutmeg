"""`nutmeg research run --lang/--trial` 与 `research trial-report`（第 ② 块 4.4）。不调模型。"""
import json

import pytest
from typer.testing import CliRunner

import nutmeg.interfaces.cli.research as mod
from nutmeg.decision.research_prompt import system_prompt
from nutmeg.decision.research_trial_report import HEADLINE, build_report
from nutmeg.interfaces.cli import app
from tests.decision.test_research_runner_lang import DAY, GOOD_EN, GOOD_ZH, _snapshot, _world
from tests.decision.test_research_trial_report import ISSUE, _issue_world


@pytest.fixture
def cli(monkeypatch):
    """假模型 + 把现役的收尾动作都换成记录器：试跑时一个都不许被调到。"""
    calls = {"claude": [], "fulfill": [], "refresh": [], "read_pending": []}
    state = {"answer": GOOD_EN}

    def claude(system, brief):
        calls["claude"].append((system, brief))
        return 0, state["answer"]

    monkeypatch.setattr(mod, "_claude", claude)
    monkeypatch.setattr(mod, "_fulfill", lambda argv: calls["fulfill"].append(argv) or (0, ""))
    monkeypatch.setattr(mod, "_refresh", lambda day, data_dir: calls["refresh"].append(day))
    monkeypatch.setattr(mod, "_read_pending",
                        lambda data_dir: calls["read_pending"].append(data_dir))
    calls["state"] = state
    return calls


def _run(data_dir, jczq_dir, *extra):
    return CliRunner().invoke(app, ["research", "run", "--day", DAY, "--jczq-dir", str(jczq_dir),
                                    "--data-dir", str(data_dir), "--no-probe", *extra])


def test_live_english_is_refused_while_the_switch_says_chinese(tmp_path, cli):
    data_dir, jczq_dir = _world(tmp_path)
    before = _snapshot(data_dir)
    result = _run(data_dir, jczq_dir, "--lang", "en")
    assert result.exit_code == 2
    lines = [line for line in result.output.splitlines() if line.strip()]
    assert len(lines) == 1                                   # 一行提示，不是一屏报错
    assert "NUTMEG_RESEARCH_LANG" in lines[0] and "--trial" in lines[0]
    assert cli["claude"] == [] and cli["refresh"] == []
    assert _snapshot(data_dir) == before


def test_trial_flag_requires_lang_en(tmp_path, cli):
    data_dir, jczq_dir = _world(tmp_path)
    before = _snapshot(data_dir)
    for extra in (("--trial",), ("--trial", "--lang", "zh")):
        result = _run(data_dir, jczq_dir, *extra)
        assert result.exit_code == 2, extra
        assert "--lang en" in result.output
    assert cli["claude"] == [] and _snapshot(data_dir) == before


def test_unknown_language_is_refused(tmp_path, cli):
    data_dir, jczq_dir = _world(tmp_path)
    result = _run(data_dir, jczq_dir, "--lang", "fr")
    assert result.exit_code == 2 and "zh" in result.output and "en" in result.output
    assert cli["claude"] == []


def test_trial_run_writes_only_under_trials_and_skips_every_live_follow_up(tmp_path, cli):
    data_dir, jczq_dir = _world(tmp_path)
    before = _snapshot(data_dir)

    result = _run(data_dir, jczq_dir, "--lang", "en", "--trial")

    assert result.exit_code == 0, result.output
    after = _snapshot(data_dir)
    added = sorted(set(after) - set(before))
    assert added and all(path.startswith("trials/research-en/") for path in added), added
    assert {path: after[path] for path in before} == before
    # 现役的收尾一个都没发生：不刷新（Read 投影、内核、信号面板、损耗台账）、不叫读者 B、
    # 不登记 RSI 义务
    assert cli["refresh"] == [] and cli["read_pending"] == [] and cli["fulfill"] == []
    assert len(cli["claude"]) == 3
    assert all(system == system_prompt(lang="en") for system, _ in cli["claude"])
    assert all(brief.startswith(("# Jingcai ", "# Zucai ")) for _, brief in cli["claude"])
    assert "周二003 skipped_kicked_off" in result.output
    assert "trials/research-en" in result.output and "written=3" in result.output


def test_trial_run_ignores_the_switch_so_it_works_while_live_is_chinese(tmp_path, cli):
    data_dir, jczq_dir = _world(tmp_path)
    result = _run(data_dir, jczq_dir, "--lang", "en", "--trial", "--code", "周二002")
    assert result.exit_code == 0 and "周二002 done" in result.output
    assert not (jczq_dir / "daily" / DAY / "research-周二002.json").exists()


def test_default_run_follows_the_switch_and_stays_chinese(tmp_path, cli):
    data_dir, jczq_dir = _world(tmp_path)
    cli["state"]["answer"] = GOOD_ZH
    result = _run(data_dir, jczq_dir, "--code", "周二002")
    assert result.exit_code == 0 and "周二002 done" in result.output
    system, brief = cli["claude"][0]
    assert system == system_prompt() and brief.startswith("# 竞彩 周二002")
    assert cli["refresh"] == [DAY]                           # 现役照常刷新
    assert (jczq_dir / "daily" / DAY / "research-周二002.json").exists()
    assert not (data_dir / "trials").exists()


def test_live_english_runs_once_the_switch_is_english(tmp_path, cli, monkeypatch):
    monkeypatch.setenv("NUTMEG_RESEARCH_LANG", "en")
    data_dir, jczq_dir = _world(tmp_path)
    result = _run(data_dir, jczq_dir, "--code", "周二002")           # 不给 --lang：跟开关
    assert result.exit_code == 0 and "周二002 done" in result.output
    system, brief = cli["claude"][0]
    assert system == system_prompt(lang="en") and brief.startswith("# Jingcai 周二002")
    written = json.loads((jczq_dir / "daily" / DAY / "research-周二002.json").read_text("utf-8"))
    assert written["lang"] == "en"
    assert cli["refresh"] == [DAY] and not (data_dir / "trials").exists()
    # 开关是 en 时仍可点名跑中文（退回只要改开关；临时一场也行）
    cli["state"]["answer"] = GOOD_ZH
    (data_dir / "zucai" / "26169-research-m3.json").unlink()        # 让这一场待研究
    result = _run(data_dir, jczq_dir, "--code", "足彩26169-03", "--lang", "zh")
    assert result.exit_code == 0
    assert cli["claude"][-1][0] == system_prompt()


# —— trial-report ——————————————————————————————————————

def test_trial_report_prints_the_caveat_first_and_writes_the_same_as_json(tmp_path):
    data = _issue_world(tmp_path)
    before = _snapshot(data)
    out = tmp_path / "report.json"
    result = CliRunner().invoke(app, ["research", "trial-report", "--issue", ISSUE,
                                      "--data-dir", str(data), "--out", str(out)])
    assert result.exit_code == 0, result.output
    assert result.output.splitlines()[0] == HEADLINE
    assert "英文（试跑）收 2 拒 1 缺 0" in result.output
    assert json.loads(out.read_text("utf-8")) == json.loads(
        json.dumps(build_report(data, issue=ISSUE), ensure_ascii=False))
    assert _snapshot(data) == before                         # 只读


def test_trial_report_by_day_and_argument_errors(tmp_path):
    data = _issue_world(tmp_path)
    runner = CliRunner()
    result = runner.invoke(app, ["research", "trial-report", "--day", DAY,
                                 "--data-dir", str(data)])
    assert result.exit_code == 0 and "周二006" in result.output
    for argv in (["research", "trial-report", "--data-dir", str(data)],
                 ["research", "trial-report", "--day", DAY, "--issue", ISSUE,
                  "--data-dir", str(data)]):
        result = runner.invoke(app, argv)
        assert result.exit_code == 2 and "给且只给一个" in result.output


def test_fields_trial_writes_only_under_its_own_trial_dir_and_skips_live_follow_ups(tmp_path, cli):
    """新表试跑（2026-12-03）：中文、提示词接后缀；现役的刷新、读者 B、义务登记一个都不发生。"""
    from nutmeg.decision.research_fields_trial import FIELDS_SUFFIX

    data_dir, jczq_dir = _world(tmp_path)
    before = _snapshot(data_dir)
    cli["state"]["answer"] = GOOD_ZH

    result = _run(data_dir, jczq_dir, "--trial-fields")

    assert result.exit_code == 0, result.output
    after = _snapshot(data_dir)
    added = sorted(set(after) - set(before))
    assert added and all(path.startswith("trials/fields-v1/") for path in added), added
    assert {path: after[path] for path in before} == before
    assert cli["refresh"] == [] and cli["read_pending"] == [] and cli["fulfill"] == []
    assert all(system == system_prompt() + FIELDS_SUFFIX for system, _ in cli["claude"])
    assert "trials/fields-v1" in result.output and "written=3" in result.output


def test_the_two_trial_lanes_cannot_be_combined(tmp_path, cli):
    data_dir, jczq_dir = _world(tmp_path)
    result = _run(data_dir, jczq_dir, "--lang", "en", "--trial", "--trial-fields")
    assert result.exit_code == 2 and cli["claude"] == []
    assert not (data_dir / "trials").exists()
