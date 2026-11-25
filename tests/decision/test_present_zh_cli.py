"""`nutmeg research translate`：开关默认关；`--dry-run` 只数不调；开了才逐份回译写旁车。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from nutmeg.decision import present_zh as pz
from nutmeg.interfaces.cli import app
from tests.decision.test_present_zh import SMALL, TABLE, _translator

DAY = "2026-11-24"
ARGS = ["research", "translate", "--day", DAY]


def _day(tmp_path) -> Path:
    """一份英文研究（周二006，4 个待译串）和一份中文旧研究（周二007）。"""
    day_dir = tmp_path / "jczq" / "daily" / DAY
    day_dir.mkdir(parents=True)
    chinese = {"name": "甲 vs 乙", "summary": "甲更强，中轴完整。",
               "stance": {"face": "3", "falsifier": "甲 90 分钟没赢即作废。"}}
    for code, doc in (("周二006", SMALL), ("周二007", chinese)):
        (day_dir / f"research-{code}.json").write_text(
            json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return day_dir


def _run(tmp_path, *extra):
    return CliRunner().invoke(app, [*ARGS, "--data-dir", str(tmp_path), *extra])


def test_switch_is_off_unless_the_env_turns_it_on(monkeypatch):
    from nutmeg.config.settings import AppSettings

    monkeypatch.delenv("NUTMEG_PRESENT_TRANSLATE", raising=False)
    assert AppSettings(_env_file=None).present_translate is False
    monkeypatch.setenv("NUTMEG_PRESENT_TRANSLATE", "true")
    assert AppSettings(_env_file=None).present_translate is True


def test_env_example_documents_the_switch_as_off():
    example = Path(__file__).resolve().parents[2] / ".env.example"
    assert "NUTMEG_PRESENT_TRANSLATE=false" in example.read_text(encoding="utf-8").splitlines()


def test_cli_translate_is_off_by_default_but_dry_run_still_lists(tmp_path, monkeypatch):
    day_dir = _day(tmp_path)
    monkeypatch.delenv("NUTMEG_PRESENT_TRANSLATE", raising=False)
    monkeypatch.setattr(pz, "_claude_cli", lambda p, s: pytest.fail("开关关着不该调译者"))

    r = _run(tmp_path)
    assert r.exit_code == 2 and "NUTMEG_PRESENT_TRANSLATE" in r.output, r.output

    r = _run(tmp_path, "--dry-run")
    assert r.exit_code == 0, r.output
    assert "research-周二006.json en 待译 4 串 旁车无" in r.output
    assert "research-周二007.json zh 不译" in r.output
    assert "要回译 1 份、4 串" in r.output
    assert not list(day_dir.glob("zh-*.json"))                        # 只数，不写


def test_cli_translate_writes_sidecars_for_english_research_only(tmp_path, monkeypatch):
    day_dir = _day(tmp_path)
    monkeypatch.setenv("NUTMEG_PRESENT_TRANSLATE", "1")
    calls: list = []
    monkeypatch.setattr(pz, "_claude_cli", _translator(calls=calls))

    r = _run(tmp_path)
    assert r.exit_code == 0 and len(calls) == 1, r.output
    assert "research-周二006.json 译 4 串，重译 0，未译 0" in r.output
    assert "research-周二007.json" not in r.output                    # 中文研究不出声
    assert "回译 1 份，4 串，未译 0 串" in r.output
    side = json.loads((day_dir / "zh-周二006.json").read_text(encoding="utf-8"))
    assert side["strings"] == {pz.fingerprint(en): zh for en, zh in TABLE.items()}
    assert not (day_dir / "zh-周二007.json").exists()

    r = _run(tmp_path, "--dry-run")
    assert "research-周二006.json en 待译 4 串 旁车最新" in r.output and "要回译 0 份" in r.output
    r = _run(tmp_path)
    assert r.exit_code == 0 and len(calls) == 1, r.output             # 同一份研究不译第二次
    assert "回译 0 份" in r.output and "已是最新 1 份" in r.output
    r = _run(tmp_path, "--force")
    assert len(calls) == 2 and "回译 1 份" in r.output


def test_cli_translate_reports_untranslated_strings_and_failed_files(tmp_path, monkeypatch):
    day_dir = _day(tmp_path)
    monkeypatch.setenv("NUTMEG_PRESENT_TRANSLATE", "1")
    partial = {k: v for k, v in TABLE.items() if k != "set-piece headers"}
    monkeypatch.setattr(pz, "_claude_cli", _translator(table=partial))
    r = _run(tmp_path)
    assert r.exit_code == 0, r.output
    assert "research-周二006.json 译 4 串，重译 1，未译 1" in r.output
    assert "回译 1 份，4 串，未译 1 串" in r.output

    monkeypatch.setattr(pz, "_claude_cli", lambda p, s: (1, ""))
    r = _run(tmp_path, "--force")
    assert r.exit_code == 1 and "⚠️ research-周二006.json" in r.output, r.output
    assert "失败 1 份" in r.output
    assert json.loads((day_dir / "zh-周二006.json").read_text(encoding="utf-8"))["checks"] == {
        "total": 4, "retried": 1, "failed": 1}                        # 失败不覆盖已有旁车


def test_cli_translate_wants_a_day_or_an_issue(tmp_path):
    r = CliRunner().invoke(app, ["research", "translate", "--data-dir", str(tmp_path)])
    assert r.exit_code == 2
