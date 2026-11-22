"""接线只加一行：备料链跑完 → rsi schedule + due；观察仪落盘 → rsi fulfill；
结算跑完 → rsi grade (+verdict)。用假 invoker 验参数。"""

from nutmeg.decision.rsi_wiring import (
    after_am,
    after_observation_artifact,
    after_prep,
    after_settle,
)


def test_after_prep_schedules_then_lists_due(tmp_path):
    calls = []
    after_prep(issue="26129", day="2026-09-19", data_dir=tmp_path,
               invoke=lambda argv: calls.append(argv) or (0, ""))
    # 带期号入本体才有 store-ids，足彩场次才能进并集池（2026-09-27）
    assert calls[0][:3] == ["decision-am", "--run-date", "2026-09-19"] and "26129" in calls[0]
    assert calls[1][:2] == ["rsi", "schedule"] and "--issue" in calls[1] and "26129" in calls[1]
    assert calls[2][:2] == ["rsi", "due"] and calls[2][-2:] == ["--issue", "26129"]


def test_after_am_builds_research_board_then_schedules_match_duties(tmp_path):
    calls = []
    after_am(day="2026-09-19", data_dir=tmp_path,
             invoke=lambda argv: calls.append(argv) or (0, ""))
    # 刷新后立即重建两渠道 Read：新上板的场次当场有 Read，F9 才能在开球前履约（2026-09-26）
    # Polymarket 关注度快照（2026-10-09）随入板一起抓，失败只告警
    assert [call[:2] for call in calls] == [
        ["research", "board"], ["rsi", "schedule"], ["research", "refresh"],
        ["crowd", "polymarket"]]
    assert calls[-1][2:4] == ["--day", "2026-09-19"]


def test_decision_am_calls_research_wiring_after_success(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    import nutmeg.interfaces.cli as cli
    from nutmeg.decision.workflow_result import DecisionWorkflowResult

    # 桩掉内核路径，否则本测试真去抓体彩，WAF 降级的早上就红（2026-09-28）
    monkeypatch.setattr(
        "nutmeg.decision.ontology_adapter.run_decision_am_v2",
        lambda run_date, output_dir, **kwargs: DecisionWorkflowResult(
            "decision-am", run_date, (), "stub"
        ),
    )
    hits = []
    monkeypatch.setattr(
        "nutmeg.decision.rsi_wiring.after_am", lambda **kwargs: hits.append(kwargs)
    )

    result = CliRunner().invoke(
        cli.app,
        [
            "decision-am",
            "--run-date",
            "2026-09-19",
            "--output-dir",
            str(tmp_path / "jczq"),
        ],
    )

    assert result.exit_code == 0, result.output
    assert hits == [{"day": "2026-09-19", "data_dir": tmp_path}]


def test_after_observation_artifact_fulfills_with_row_count(tmp_path):
    calls = []
    art = tmp_path / "26129-f2-observation.json"
    art.write_text('{"observations": {"1": {}, "2": {}}}')
    after_observation_artifact(exp="F2", duty="f2-observation", issue="26129", day="2026-09-19",
                               artifact=art, n_rows=2, data_dir=tmp_path,
                               invoke=lambda argv: calls.append(argv) or (0, ""))
    assert calls[0][:2] == ["rsi", "fulfill"] and "--n-rows" in calls[0] and "2" in calls[0]


def test_cli_invoke_never_raises_on_failure(tmp_path, capsys):
    """登记失败只打印警告并返回非零——绝不能让备料链/观察仪的主任务跟着失败。"""
    from nutmeg.decision.rsi_wiring import _cli_invoke

    # 不存在的 issue.json → `rsi schedule` 以退出码 1 结束；接线层必须吞掉而非抛出。
    rc, out = _cli_invoke(["rsi", "schedule", "--day", "2026-09-19", "--issue", "99999",
                           "--data-dir", str(tmp_path / "data")])
    assert rc != 0
    assert isinstance(out, str)
    captured = capsys.readouterr()
    assert "rsi 接线未成功" in captured.err
    # 2026-10-05：警告曾打到 stdout，`decision-am --format json` 的 JSON 后面多出几行，
    # 调度器解析失败并推「am returned invalid structured JSON」——stdout 只留结构化结果
    assert "rsi 接线未成功" not in captured.out


# ---- 结算后：grade → verdict（spec §8.1 第 3 项）----

def _fake_invoke(calls, replies):
    """按 argv[1]（grade/verdict）回放 (exit_code, output)。"""
    def invoke(argv):
        calls.append(argv)
        if argv[1] == "balance":
            return 0, "F9 天平 0/14 拨动"
        return replies[argv[1]]
    return invoke


def test_after_settle_grades_then_verdicts_each_observing_experiment(tmp_path):
    calls = []
    report = after_settle(
        day="2026-09-19", data_dir=tmp_path, experiments=["F2"],
        invoke=_fake_invoke(calls, {
            "grade": (0, "F2 [prospective] n=10"),
            "verdict": (1, "rsi error: 未到期：n_cum=10，距 n_min 还差 130"),
        }))
    assert report == {"F2": "not_due"}
    assert [c[:2] for c in calls] == [
        ["rsi", "balance"],
        ["rsi", "grade"],
        ["rsi", "verdict"],
    ]
    grade = calls[1]
    assert "--exp" in grade and "F2" in grade
    assert grade[grade.index("--mode") + 1] == "prospective"
    assert grade[grade.index("--data-dir") + 1] == str(tmp_path)
    verdict = calls[2]
    assert verdict[verdict.index("--exp") + 1] == "F2"
    assert verdict[verdict.index("--data-dir") + 1] == str(tmp_path)


def test_after_settle_records_balance_before_grading(tmp_path):
    calls = []

    def invoke(argv):
        calls.append(argv)
        if argv[1] == "balance":
            return 0, "F9 天平 0/14 拨动"
        if argv[1] == "grade":
            return 1, "尚未接入"
        raise AssertionError(argv)

    after_settle(
        day="2026-09-19",
        issue="26129",
        data_dir=tmp_path,
        experiments=["F8"],
        invoke=invoke,
    )

    assert calls[0][:4] == ["rsi", "balance", "--issue", "26129"]
    assert calls[1][:2] == ["rsi", "grade"]


def test_after_settle_skips_experiments_without_an_adapter(tmp_path):
    calls = []
    report = after_settle(
        day="2026-09-19", data_dir=tmp_path, experiments=["F5"],
        invoke=_fake_invoke(calls, {
            "grade": (1, "rsi error: F5 的结账适配器尚未接入（replay_spec.harness=...）"),
            "verdict": (0, "should never be called"),
        }))
    assert report == {"F5": "skipped_no_adapter"}
    assert [c[:2] for c in calls] == [["rsi", "balance"], ["rsi", "grade"]]


def test_after_settle_records_a_verdict_when_due(tmp_path):
    calls = []
    report = after_settle(
        day="2026-09-19", data_dir=tmp_path, experiments=["F2"],
        invoke=_fake_invoke(calls, {
            "grade": (0, "F2 [prospective] n=140"),
            "verdict": (0, "F2 → falsified（判据快照 ...）"),
        }))
    assert report == {"F2": "verdict_recorded"}
    assert [c[:2] for c in calls] == [
        ["rsi", "balance"],
        ["rsi", "grade"],
        ["rsi", "verdict"],
    ]


def test_after_settle_never_raises_into_caller(tmp_path, capsys):
    """结算主任务不能因 RSI 结账失败而失败：invoke 抛异常也只登记 error 并继续。"""
    def boom(argv):
        raise RuntimeError("kernel exploded")

    report = after_settle(day="2026-09-19", data_dir=tmp_path, experiments=["F2", "F4"],
                          invoke=boom)
    assert set(report) == {"F2", "F4"}
    assert all(v == "error" for v in report.values())
    assert "rsi" in capsys.readouterr().err


def test_after_settle_historical_replay_never_calls_prospective_actions(tmp_path):
    calls = []

    report = after_settle(
        day="2026-09-19",
        data_dir=tmp_path,
        experiments=["R0", "F5", "F9"],
        historical_replay=True,
        invoke=lambda argv: calls.append(argv) or (0, ""),
    )

    assert report == {
        "R0": "replay_excluded",
        "F5": "replay_excluded",
        "F9": "replay_excluded",
    }
    assert calls == []


# ---- decision-settle 的挂钩：只有 --no-dry-run 才碰 RSI ----

def _spy_after_settle(monkeypatch):
    hits = []
    monkeypatch.setattr("nutmeg.decision.rsi_wiring.after_settle",
                        lambda **kw: hits.append(kw) or {})
    return hits


def _stub_settle(monkeypatch):
    from nutmeg.decision.workflow_result import DecisionWorkflowResult

    monkeypatch.setattr(
        "nutmeg.decision.ontology_adapter.run_decision_settle_v2",
        lambda rd, od, **k: DecisionWorkflowResult("decision-settle", rd, (), "stub"))


def test_decision_settle_dry_run_does_not_touch_rsi(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    import nutmeg.interfaces.cli as cli

    hits = _spy_after_settle(monkeypatch)
    _stub_settle(monkeypatch)
    CliRunner().invoke(cli.app, ["decision-settle", "--run-date", "2026-09-19",
                                 "--output-dir", str(tmp_path), "--dry-run"])
    assert hits == []


def test_decision_settle_calls_after_settle_when_not_dry_run(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    import nutmeg.interfaces.cli as cli

    hits = _spy_after_settle(monkeypatch)
    _stub_settle(monkeypatch)
    result = CliRunner().invoke(cli.app, ["decision-settle", "--run-date", "2026-09-19",
                                          "--output-dir", str(tmp_path), "--no-dry-run"])
    assert result.exit_code == 0, result.output
    assert len(hits) == 1
    assert hits[0]["day"] == "2026-09-19"
    assert hits[0]["data_dir"] == tmp_path.parent


def test_after_prep_schedules_on_issue_closing_day_not_prep_day(tmp_path):
    # 提前一天 `--issue` 强制备料（2026-10-08 26136）：并集池与 research run 按截止日取期，
    # 义务若排在备料日，深研在截止日键下履约对不上 → 两天各 14 个假缺口
    zdir = tmp_path / "zucai"
    zdir.mkdir()
    (zdir / "26136-issue.json").write_text(
        '{"issue_id": "26136", "sale_deadline": "2026-10-09 22:00", "matches": []}',
        encoding="utf-8")
    calls = []
    after_prep(issue="26136", day="2026-10-08", data_dir=tmp_path,
               invoke=lambda argv: calls.append(argv) or (0, ""))
    assert calls[0][:3] == ["decision-am", "--run-date", "2026-10-09"]
    assert calls[1][:4] == ["rsi", "schedule", "--day", "2026-10-09"]
    assert calls[2][:4] == ["rsi", "due", "--day", "2026-10-09"]


def test_after_prep_ends_with_crowd_fetch_then_scan(tmp_path):
    calls = []
    after_prep(issue="26136", day="2026-10-08", data_dir=tmp_path,
               invoke=lambda argv: calls.append(argv) or (0, ""))
    # 扫描要用关注度字段：zgzcw 底座 → Polymarket 快照 → 线索扫描（2026-10-09）
    assert [c[:2] for c in calls[-3:]] == [["crowd", "fetch"], ["crowd", "polymarket"],
                                           ["crowd", "scan"]]
    assert all("26136" in c for c in calls[-3:])


def test_after_prep_fact_checks_only_on_the_closing_day(tmp_path):
    # 2026-11-16 试点：26165 的反证停售前 10 分钟才出来 → 截止日备料后自动核一次
    zdir = tmp_path / "zucai"
    zdir.mkdir()
    (zdir / "26136-issue.json").write_text(
        '{"issue_id": "26136", "sale_deadline": "2026-10-09 22:00", "matches": []}',
        encoding="utf-8")
    for day, expect in (("2026-10-09", True), ("2026-10-08", False)):
        calls = []
        after_prep(issue="26136", day=day, data_dir=tmp_path,
                   invoke=lambda argv, c=calls: c.append(argv) or (0, ""))
        fact = [c for c in calls if c[:2] == ["research", "fact-check"]]
        assert bool(fact) is expect
        if expect:
            assert fact[0][2:4] == ["--issue", "26136"]
            assert "--all" not in fact[0]                   # 默认只核可单选的场（A/B/b）
            assert calls[-1][:2] == ["judgment", "recheck"]  # 之后是售日复核算术（2026-11-22）


def test_after_prep_on_closing_day_ends_with_packet_recheck(tmp_path):
    # P-909094f6（26167）：售日复核挂在会话上没人叫就没做——截止日每档备料后自动核三件算术事
    zdir = tmp_path / "zucai"
    zdir.mkdir()
    (zdir / "26167-issue.json").write_text(
        '{"issue_id": "26167", "sale_deadline": "2026-11-21 22:00", "matches": []}',
        encoding="utf-8")
    calls = []
    after_prep(issue="26167", day="2026-11-21", data_dir=tmp_path,
               invoke=lambda argv: calls.append(argv) or (0, ""))
    assert calls[-2][:2] == ["research", "fact-check"]
    assert calls[-1][:4] == ["judgment", "recheck", "--issue", "26167"] and "--notify" in calls[-1]
