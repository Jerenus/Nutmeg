"""预筛批量提名（S5.3 P3，2026-11-30 开工）：目录冻结要 Jun 本人签过的族口径提案；一周一批先占位
后跑、逐个查揭示预算、dry-run 只算开发段、诱饵与面无关、批量自成一族。"""
import json
from datetime import datetime

import numpy as np
import pytest

from nutmeg.decision import nominate as nm
from nutmeg.decision.bj_time import BJ
from tests.decision.test_prescreen import _cells

NOW = datetime(2026, 11, 23, 3, 0, tzinfo=BJ)


@pytest.fixture(autouse=True)
def _fast_bootstrap(monkeypatch):
    monkeypatch.setattr(nm.ps, "BOOTS", 200)


def _catalog(tmp_path, entries=None):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(entries or [
        {"id": "a", "factor": {"all": [{"field": "face", "op": "==", "v": "1"},
                                       {"field": "move_pp", "op": ">=", "v": 2}]},
         "direction": "pos"},
        {"id": "b", "factor": {"all": [{"field": "face", "op": "==", "v": "3"},
                                       {"field": "p_face", "op": ">=", "v": 60}]},
         "direction": "neg"}]), "utf-8")
    return path


def test_repo_catalog_is_valid():
    entries, sha = nm.load_catalog(nm.CATALOG)
    assert len(entries) == nm.PER_WEEK and len(sha) == 16


def test_catalog_rejects_three_leaves_and_unknown_fields(tmp_path):
    three = [{"id": "x", "direction": "pos", "factor": {"all": [
        {"field": "face", "op": "==", "v": "1"}, {"field": "p_face", "op": ">=", "v": 1},
        {"field": "is_fav", "op": "==", "v": True}]}}]
    with pytest.raises(nm.Refused, match="叶子"):
        nm.load_catalog(_catalog(tmp_path, three))
    with pytest.raises(ValueError):
        nm.load_catalog(_catalog(tmp_path, [{"id": "y", "direction": "pos",
                                             "factor": {"field": "xg", "op": "==", "v": 1}}]))


def test_leaves_are_counted_through_any_and_not(tmp_path):
    nested = [{"id": "z", "direction": "pos", "factor": {"any": [
        {"field": "face", "op": "==", "v": "1"},
        {"not": {"field": "is_fav", "op": "==", "v": True}},
        {"field": "p_face", "op": ">=", "v": 1}]}}]
    with pytest.raises(nm.Refused, match="叶子"):
        nm.load_catalog(_catalog(tmp_path, nested))


def _signed_proposal(data_dir, verdict="sign", by="jun"):
    """测试里模拟 Jun 在收件箱的答复（tmp 账本）；生产里这一步只能 Jun 本人做。"""
    from nutmeg.decision import proposals

    pid = proposals.propose(data_dir, title="族口径", body="b", default="stale",
                            at="2026-11-20T10:00:00+08:00")
    proposals.answer(data_dir, pid, verdict, words="可以" if verdict != "modify" else "改成 x",
                     by=by, at="2026-11-21T10:00:00+08:00")
    return pid


def test_freeze_needs_a_proposal_jun_really_signed(tmp_path):
    cat = _catalog(tmp_path)
    with pytest.raises(nm.Refused, match="Jun"):
        nm.freeze(tmp_path, by="session", proposal="P-00000000", fingerprint="f1", now=NOW,
                  catalog_path=cat)
    with pytest.raises(nm.Refused, match="未签"):
        nm.freeze(tmp_path, by="jun", proposal="P-00000000", fingerprint="f1", now=NOW,
                  catalog_path=cat)
    expired = _signed_proposal(tmp_path / "x", verdict="stale", by="default")
    with pytest.raises(nm.Refused, match="未签"):
        nm.freeze(tmp_path / "x", by="jun", proposal=expired, fingerprint="f1", now=NOW,
                  catalog_path=cat)
    pid = _signed_proposal(tmp_path)
    doc = nm.freeze(tmp_path, by="jun", proposal=pid, fingerprint="f1", now=NOW, catalog_path=cat)
    assert nm.state(tmp_path)["fd_fingerprint"] == "f1" and doc["proposal"] == pid


def _ready(tmp_path, entries=None):
    cat = _catalog(tmp_path, entries)
    nm.freeze(tmp_path, by="jun", proposal=_signed_proposal(tmp_path), fingerprint="f1", now=NOW,
              catalog_path=cat)
    return cat


def _batch(tmp_path, cat, **kw):
    return nm.run_batch(tmp_path, week="2026-W48", cells=_cells(3000, lift_draw_when_moved=0.3),
                        fingerprint=kw.pop("fingerprint", "f1"), now=NOW, catalog_path=cat,
                        manual_ledger=tmp_path / "manual.jsonl", **kw)


def _wrap_measure(real):
    def spy(*a, **kw):
        spy.calls.append(kw)
        return real(*a, **kw)
    spy.calls = []
    return spy


def test_dry_run_never_reveals_and_writes_nothing(tmp_path, monkeypatch):
    cat = _ready(tmp_path)
    before = sorted(p.name for p in nm.root(tmp_path).iterdir())
    monkeypatch.setattr(nm.ps, "_measure", _spy := _wrap_measure(nm.ps._measure))
    out = _batch(tmp_path, cat, dry_run=True)
    assert out["status"] == "dry_run" and _spy.calls and all(c["dev_only"] for c in _spy.calls)
    assert not nm.ledger(tmp_path).exists()
    assert sorted(p.name for p in nm.root(tmp_path).iterdir()) == before


def test_dry_run_works_before_the_catalog_is_frozen(tmp_path):
    """启用顺序第 3 步：Jun 冻结前先看候选与开发段 z——没冻结也能 dry-run，且一个字不写。"""
    out = _batch(tmp_path, _catalog(tmp_path), dry_run=True)
    assert out["status"] == "dry_run" and out["frozen"] is False
    assert [c["id"] for c in out["candidates"]] == ["a", "b"]
    assert not nm.root(tmp_path).exists()
    with pytest.raises(nm.Refused, match="未冻结"):
        _batch(tmp_path, _catalog(tmp_path))


def test_manifest_first_and_resume_does_not_take_new_candidates(tmp_path, monkeypatch):
    cat = _ready(tmp_path)
    real = nm.ps.run
    n = {"i": 0}

    def crash_second(*a, **kw):
        n["i"] += 1
        if n["i"] == 2:
            raise RuntimeError("被看门狗杀了")
        return real(*a, **kw)

    monkeypatch.setattr(nm.ps, "run", crash_second)
    with pytest.raises(RuntimeError):
        _batch(tmp_path, cat)
    manifest = json.loads((nm.root(tmp_path) / "manifest-2026-W48.json").read_text("utf-8"))
    assert manifest["status"] == "started"
    assert [c["id"] for c in manifest["candidates"]] == ["a", "b"]
    monkeypatch.setattr(nm.ps, "run", real)
    out = _batch(tmp_path, cat)
    rows = nm.ps.read_trials(nm.ledger(tmp_path))
    assert out["status"] == "done"
    assert sorted(r["id"] for r in rows if not r.get("decoy")) == ["nom-2026-W48-a",
                                                                   "nom-2026-W48-b"]
    assert sum(1 for r in rows if r.get("decoy")) == nm.DECOYS
    assert all(r["fd_fingerprint"] == "f1" for r in rows)
    assert _batch(tmp_path, cat)["status"] == "already"


def test_reveal_budget_is_checked_before_each_candidate(tmp_path, monkeypatch):
    cat = _ready(tmp_path)
    monkeypatch.setattr(nm, "REVEAL_BUDGET", 0)
    _batch(tmp_path, cat)
    manifest = json.loads((nm.root(tmp_path) / "manifest-2026-W48.json").read_text("utf-8"))
    assert {c["status"] for c in manifest["candidates"]} == {"skipped_budget"}


def test_fingerprint_change_refuses(tmp_path):
    cat = _ready(tmp_path)
    with pytest.raises(nm.Refused, match="指纹"):
        _batch(tmp_path, cat, fingerprint="f2")


def test_a_withdrawn_signature_stops_the_batch(tmp_path):
    from nutmeg.decision import proposals

    cat = _ready(tmp_path)
    proposals.answer(tmp_path, nm.state(tmp_path)["proposal"], "reject", by="jun",
                     at="2026-11-22T10:00:00+08:00")
    with pytest.raises(nm.Refused, match="签字状态"):
        _batch(tmp_path, cat)


def test_factors_already_in_the_manual_ledger_are_not_retried(tmp_path):
    cat = _catalog(tmp_path)
    entry = json.loads(cat.read_text("utf-8"))[0]
    (tmp_path / "manual.jsonl").write_text(json.dumps(
        {"hash": nm.ps.trial_hash("fd", entry["factor"], entry["direction"]), "id": "m"}) + "\n",
        "utf-8")
    out = _batch(tmp_path, cat, dry_run=True)
    assert [c["id"] for c in out["candidates"]] == ["b"]


def test_decoy_mask_is_face_independent():
    mask = nm.decoy_mask(30000, "2026-W48", 0)
    faces = np.array([i % 3 for i in range(30000)])
    rates = [mask[faces == f].mean() for f in range(3)]
    assert max(rates) - min(rates) < 0.01 and abs(np.mean(mask) - nm.DECOY_RATE) < 0.005


def test_batch_family_is_its_own_and_survivors_need_ci_excluding_zero():
    rows = [{"hash": h, "id": h, "revealed": True, "holdout": {"p_one": p, "ci": ci,
                                                               "excess_pp": 1.0}}
            for h, p, ci in (("h1", 0.001, [0.5, 2.0]), ("h2", 0.002, [-0.1, 2.0]),
                             ("h3", 0.9, [-2.0, 1.0]))]
    rows.append({"hash": "d", "id": "decoy-x", "decoy": True, "revealed": False, "holdout": None})
    fam = nm.batch_family(rows)
    assert fam["q"] == nm.Q_BATCH and fam["revealed"] == 3
    assert [r["hash"] for r in fam["survivors"]] == ["h1"]


def test_propose_survivors_dedupes_by_trial_hash_without_week_in_title(tmp_path):
    from nutmeg.decision import proposals

    cands = {"survivors": [{"id": "nom-2026-W48-a", "hash": "h1", "p_one": 0.001,
                            "excess_pp": 1.2, "ci": [0.3, 2.0]}]}
    first = nm.propose_survivors(tmp_path, cands, now=NOW)
    again = nm.propose_survivors(tmp_path, cands, now=NOW.replace(day=30))
    assert len(first) == 1 and again == []
    (row,) = proposals.load(tmp_path)
    assert row["ref"] == "nominate:h1" and "W48" not in row["title"]


def test_status_shows_only_the_batch_family(tmp_path):
    cat = _ready(tmp_path)
    _batch(tmp_path, cat)
    out = nm.status(tmp_path)
    assert set(out) == {"state", "weeks", "reveal_used", "reveal_budget", "family", "decoys"}
    assert out["decoys"]["verdict"] == "n<200 不下结论" and out["weeks"] == ["2026-W48"]


def test_cli_run_refuses_other_weeks_unless_jun(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    monkeypatch.setenv("NUTMEG_AGENT_NOMINATE", "true")
    r = CliRunner().invoke(app, ["rsi", "nominate", "run", "--week", "2020-W01", "--data-dir",
                                 str(tmp_path)])
    assert r.exit_code == 2 and "只许本周" in r.output
    monkeypatch.setenv("NUTMEG_AGENT_NOMINATE", "false")
    r = CliRunner().invoke(app, ["rsi", "nominate", "run", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0 and "未启用" in r.output


def test_cli_freeze_refuses_without_jun_signature(tmp_path):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    (tmp_path / "external" / "football-data").mkdir(parents=True)
    r = CliRunner().invoke(app, ["rsi", "nominate", "freeze", "--by", "jun", "--proposal",
                                 "P-00000000", "--data-dir", str(tmp_path)])
    assert r.exit_code == 1 and "未签" in r.output and not nm.root(tmp_path).exists()
