import json
from pathlib import Path

from typer.testing import CliRunner

from nutmeg.interfaces.cli import app

runner = CliRunner()


def test_retro_encode_reports_missing_inputs_instead_of_inventing_them(tmp_path: Path):
    result = runner.invoke(app, ["retro", "encode", "--date", "2026-09-28", "--issue", "26134",
                                 "--data-dir", str(tmp_path)])
    assert result.exit_code == 0, result.output
    out = json.loads(result.stdout.strip().splitlines()[-1])
    assert out["jczq"]["status"] == "no_results" and out["zucai"]["status"] == "no_official_draw"
    assert runner.invoke(app, ["retro", "encode", "--data-dir", str(tmp_path)]).exit_code == 1


def _zucai_dir_with_draw(tmp_path: Path, issue: str) -> Path:
    zdir = tmp_path / "zucai"
    zdir.mkdir()
    (zdir / "official-results.json").write_text(
        json.dumps({issue: "3 3 3 1 0 3 1 3 3 3 0 3 1 0"}), encoding="utf-8")
    return zdir


def test_retro_encode_refreshes_the_prize_cache_when_this_issue_is_missing(tmp_path, monkeypatch):
    # 26168：官方刚开奖时 encode 先于 prizes-cache，胜负彩两档奖金取不到，票留在待结
    zdir = _zucai_dir_with_draw(tmp_path, "26999")
    calls = []
    monkeypatch.setattr("nutmeg.gym.prizes.build_prize_cache", lambda d: calls.append(Path(d)))

    result = runner.invoke(app, ["retro", "encode", "--issue", "26999",
                                 "--data-dir", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert calls == [zdir]


def test_retro_encode_leaves_the_prize_cache_alone_when_it_has_this_issue(tmp_path, monkeypatch):
    zdir = _zucai_dir_with_draw(tmp_path, "26999")
    (zdir / "official-prizes.json").write_text(json.dumps({"issues": {"26999": {
        "renjiu": {"stake_count": 10, "stake_amount": 100.0},
        "sfc_first": {"stake_count": 1, "stake_amount": 9000.0}}}}), encoding="utf-8")
    calls = []
    monkeypatch.setattr("nutmeg.gym.prizes.build_prize_cache", lambda d: calls.append(Path(d)))

    result = runner.invoke(app, ["retro", "encode", "--issue", "26999",
                                 "--data-dir", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert calls == []


def test_retro_encode_still_encodes_when_the_prize_cache_cannot_be_refreshed(tmp_path, monkeypatch):
    _zucai_dir_with_draw(tmp_path, "26999")

    def boom(_dir):
        raise OSError("network down")

    monkeypatch.setattr("nutmeg.gym.prizes.build_prize_cache", boom)

    result = runner.invoke(app, ["retro", "encode", "--issue", "26999",
                                 "--data-dir", str(tmp_path)])

    assert result.exit_code == 0, result.output
    out = json.loads(result.stdout.strip().splitlines()[-1])
    assert out["zucai"]["issue"] == "26999"


def test_retro_encode_does_not_fetch_prizes_for_an_undrawn_issue(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("nutmeg.gym.prizes.build_prize_cache", lambda d: calls.append(d))

    result = runner.invoke(app, ["retro", "encode", "--issue", "26999",
                                 "--data-dir", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert calls == []
