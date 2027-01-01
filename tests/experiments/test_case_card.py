# ruff: noqa: E501
"""相似案例卡：不碰段不读、材料里没有赛果、先封存后翻、只写一次、到花费上限就停。"""
import json
from datetime import datetime, timedelta

import pytest

from experiments import case_card as cc
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.claude_models import CallResult

NOW = datetime(2026, 12, 31, 18, tzinfo=BJ)
FAIR = {"3": 0.5, "1": 0.28, "0": 0.22}


def _row(i, kickoff="2026-12-01T20:00:00+08:00", home=None, away=None, p=0.5):
    fair = {"3": p, "1": 0.28, "0": round(0.72 - p, 4)}
    return {"key": f"k{i}", "kickoff": kickoff, "competition": "英超", "home": home or f"主{i}", "away": away or f"客{i}",
            "price_read_time": {"fair": fair},
            "research": {"prospective": True, "src": f"r{i}.json", "stance_face": "3", "stance_cover": "1", "verdict": "赔率合理"},
            "result": {"face": "0", "ft": [7, 9]}}


@pytest.fixture
def world(tmp_path, monkeypatch):
    data = tmp_path / ".nutmeg-data"
    (data / "zucai").mkdir(parents=True)
    rows = [_row(i, p=0.5 + i / 1000) for i in range(8)]
    rows += [_row(20, home="甲"), _row(21, home="主0"), _row(22, kickoff="2026-12-23T00:30:00+08:00"), _row(23, p=0.58)]
    for r in rows:
        (data / r["research"]["src"]).write_text(json.dumps({"summary": f"赛前文字 {r['key']}"}), encoding="utf-8")
    samples = tmp_path / "s.jsonl"
    samples.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    ms = [{"match_no": n, "home_team": "甲", "away_team": "乙", "competition": "英超", "kickoff_bj": "2027-01-01T22:00:00+08:00"} for n in (1, 2)]
    (data / "zucai" / "27001-issue.json").write_text(json.dumps({"matches": ms, "sale_deadline": "2027-01-01T20:00:00+08:00"}), encoding="utf-8")
    fair = {"home": 0.5, "draw": 0.28, "away": 0.22}
    (data / "zucai" / "27001-legs-base.json").write_text(json.dumps({"legs": {"1": {"fair": fair}, "2": {"fair": fair}}}), encoding="utf-8")
    (data / "t.json").write_text(json.dumps({"summary": "目标场"}), encoding="utf-8")
    monkeypatch.setattr("nutmeg.decision.fact_check.issue_research_by_no", lambda *a, **k: {1: data / "t.json"})
    return data, samples


class Model:
    def __init__(self, cost=0.1, picks=("C1", "C2", "C3"), known=(), fail=()):
        self.cost, self.picks, self.known, self.fail, self.seen = cost, picks, list(known), list(fail), []

    def __call__(self, system, stdin, *, model, schema, budget_usd, timeout, effort):
        self.seen.append((model, stdin))
        meta = {"cost_usd": self.cost, "model": model}
        if self.fail:
            return CallResult(1, "", meta, self.fail.pop(0), "x")
        reply = ({"picks": [{"id": p, "alike": "a", "unlike": "b"} for p in self.picks], "known": self.known, "note": ""}
                 if schema is cc.PICK_SCHEMA else {"call": "weaker", "why": "w", "wrong_if": "i"})
        return CallResult(0, json.dumps(reply, ensure_ascii=False), meta, None, "")


def test_rows_from_the_sealed_window_are_not_even_parsed(tmp_path):
    p = tmp_path / "s.jsonl"
    p.write_text(json.dumps(_row(1)) + '\n{"kickoff": "2026-12-23T00:00:00+08:00", 坏行\n', encoding="utf-8")
    assert [r["key"] for r in cc.rows_before(p)] == ["k1"]


def test_pack_filters_and_carries_no_result(world):
    doc = cc.pack(world[0], "27001", world[1])
    got = doc["matches"]["1"]["candidates"]
    keys = {c["key"] for c in got}
    assert "k20" not in keys                      # 有目标场的球队
    assert len(keys & {"k0", "k21"}) == 1         # 同一支队只出现一次
    assert not keys & {"k22", "k23"}              # 不碰段、价差过大
    text = json.dumps(doc, ensure_ascii=False)
    assert "result" not in text and "赔率合理" not in text and "[7, 9]" not in text
    assert doc["missing"] == {"2": "还没有赛前研究"} and set(doc["unresolved"]) == {"甲", "乙"}


def test_pick_then_reveal_seals_once(world):
    data, samples = world
    m = Model()
    with pytest.raises(cc.CaseCardError, match="先跑 pick"):
        cc.reveal(data, "27001", samples, call=m, now=NOW)
    cc.pick(data, "27001", samples, call=m, now=NOW)
    assert "opened" not in m.seen[0][1] and '"key"' not in m.seen[0][1]
    out = cc.folder(data, "27001")
    before = (out / "pick-1.json").read_bytes()
    assert cc.pick(data, "27001", samples, call=m, now=NOW) == [] and (out / "pick-1.json").read_bytes() == before
    cc.reveal(data, "27001", samples, call=m, now=NOW)
    assert "process" not in m.seen[0][1] and "7-9" not in m.seen[0][1] and '"score": "7-9"' in m.seen[-1][1]
    assert '"opened": "客胜"' in m.seen[-1][1] and '"stance": "主胜、平"' in m.seen[-1][1]
    assert cc.reveal(data, "27001", samples, call=m, now=NOW) == [] and len(m.seen) == 2
    doc = json.loads((out / "call-1.json").read_text(encoding="utf-8"))
    assert doc["call"] == "weaker" and doc["p_fav"] == 0.5 and cc.spent(out) == pytest.approx(0.2)
    assert "动了 1 场。" in cc.show(data, "27001")


def test_reveal_refuses_until_every_match_is_picked(world):
    data, samples = world
    out = cc.folder(data, "27001")
    out.mkdir(parents=True)
    (out / "pack.json").write_text(json.dumps(cc.pack(data, "27001", samples)), encoding="utf-8")
    m = Model()
    with pytest.raises(cc.CaseCardError, match="还没挑完"):
        cc.reveal(data, "27001", samples, call=m, now=NOW)
    assert not m.seen


@pytest.mark.parametrize("bad", [{"picks": ("C1", "C2", "C99")}, {"picks": ("C1", "C1", "C2")}, {"known": ("C1",)}])
def test_bad_picks_are_sealed_as_missing_and_never_revealed(world, bad):
    data, samples = world
    m = Model(**bad)
    assert "不合格式" in cc.pick(data, "27001", samples, call=m, now=NOW)[0]
    assert cc.reveal(data, "27001", samples, call=m, now=NOW) == [] and len(m.seen) == 1


def test_failed_call_is_billed_and_resumed(world):
    data, samples = world
    m = Model(fail=["limit"])
    with pytest.raises(cc.CaseCardError, match="会话失败"):
        cc.pick(data, "27001", samples, call=m, now=NOW)
    out = cc.folder(data, "27001")
    assert cc.spent(out) == pytest.approx(0.1) and not (out / "pick-1.json").exists()
    assert cc.pick(data, "27001", samples, call=m, now=NOW) and (out / "pick-1.json").exists()


def test_spend_cap_stops_before_the_call(world):
    data, samples = world
    m = Model()
    cc.pick(data, "27001", samples, call=m, now=NOW)
    with pytest.raises(cc.CaseCardError, match="花费到线"):
        cc.reveal(data, "27001", samples, call=m, now=NOW, cap=0.85)
    assert len(m.seen) == 1


def test_gate_needs_a_readable_week():
    assert cc.gate({})[0] is False
    assert cc.gate({"Current week (all models)": 84})[0] and not cc.gate({"Current week (Opus)": 85})[0]


def test_unknown_cost_counts_as_the_full_call(tmp_path):
    (tmp_path / "spend.jsonl").write_text('{"cost_usd": null}\n{"cost_usd": 0.1}\n', encoding="utf-8")
    assert cc.spent(tmp_path) == pytest.approx(cc.CALL_USD + 0.1)


def test_nothing_is_written_after_sales_close(world):
    data, samples = world
    with pytest.raises(cc.CaseCardError, match="停售"):
        cc.pick(data, "27001", samples, call=Model(), now=NOW + timedelta(days=1, hours=2))
    assert not cc.folder(data, "27001").exists()


def test_paid_steps_need_the_flag(world, capsys):
    data, samples = world
    assert cc.main(["pick", "--issue", "27001", "--data-dir", str(data), "--samples", str(samples)]) == 2
    assert not cc.folder(data, "27001").exists()


def test_score_counts_only_the_moved_ones():
    calls = [{"no": "1", "call": "stronger", "fav_face": "3", "p_fav": 0.6}, {"no": "2", "call": "weaker", "fav_face": "0", "p_fav": 0.5},
             {"no": "3", "call": "none", "fav_face": "3", "p_fav": 0.7}, {"no": "4", "call": "weaker", "fav_face": "3", "p_fav": 0.5}]
    got = cc.score(calls, {"1": "3", "2": "1", "3": "3"})
    assert got["n"] == 2 and got["net"] == pytest.approx(0.4 + 0.5) and got["variance"] == pytest.approx(0.49)


def test_no_similar_case_is_sealed_as_no_move_without_a_call(world):
    data, samples = world
    m = Model(picks=())
    assert cc.pick(data, "27001", samples, call=m, now=NOW) == ["场 1：没找到够像的，已封存"]
    assert "没找到够像的" in cc.reveal(data, "27001", samples, call=m, now=NOW)[0] and len(m.seen) == 1
    doc = json.loads((cc.folder(data, "27001") / "call-1.json").read_text(encoding="utf-8"))
    assert doc["call"] == "none" and doc["no_case"] is True and doc["why"].startswith("没找到够像的") and doc["version"] == cc.VERSION


def test_one_good_case_is_enough(world):
    data, samples = world
    assert "挑了 1 场" in cc.pick(data, "27001", samples, call=Model(picks=("C2",)), now=NOW)[0]


def test_cards_sealed_under_an_older_prompt_are_left_alone(world):
    data, samples = world
    out = cc.folder(data, "27001")
    out.mkdir(parents=True)
    (out / "pack.json").write_text(json.dumps({"version": "cc1", "prompt_sha": "old", "matches": {"1": {}}}), encoding="utf-8")
    before, m = (out / "pack.json").read_bytes(), Model()
    for step in (cc.pick, cc.reveal):
        with pytest.raises(cc.CaseCardError, match="cc1.*不覆盖"):
            step(data, "27001", samples, call=m, now=NOW)
    assert not m.seen and [p.name for p in out.iterdir()] == ["pack.json"] and (out / "pack.json").read_bytes() == before


@pytest.mark.parametrize(("a", "b", "same"), [
    ("西布罗", "西布罗姆", True), ("曼城", "曼彻斯特城", True), ("莱红牛", "莱比锡红牛", True),      # 编号同
    ("罗马", "罗马尼亚", False), ("赫塔", "赫塔费", False), ("布里斯", "布里斯班", False),            # 开头同、编号不同
    ("哥本哈", "哥本哈根", True), ("没这队", "没这队 ", True), ("没这队", "也没有", False)])          # 编号认不出，按写法
def test_teams_are_matched_by_id_then_by_spelling(a, b, same):
    who = cc.Teams()
    assert who.same(a, b) is same and who.same(b, a) is same


def test_a_teams_own_old_match_under_another_spelling_is_dropped(world):
    data, samples = world
    row = _row(30, home="西布罗姆", p=0.5)
    (data / "r30.json").write_text(json.dumps({"summary": "旧场"}), encoding="utf-8")
    samples.write_text(samples.read_text(encoding="utf-8") + "\n" + json.dumps(row, ensure_ascii=False), encoding="utf-8")
    keys = lambda: {c["key"] for c in cc.pack(data, "27001", samples)["matches"]["1"]["candidates"]}  # noqa: E731
    assert "k30" in keys()
    issue = data / "zucai" / "27001-issue.json"
    issue.write_text(issue.read_text(encoding="utf-8").replace(json.dumps("甲"), json.dumps("西布罗")), encoding="utf-8")
    assert "k30" not in keys()


def test_score_command_reads_only_after_the_draw(world, capsys):
    data, samples = world
    argv = ["score", "--issue", "27001", "--data-dir", str(data)]
    cc.pick(data, "27001", samples, call=Model(), now=NOW)
    cc.reveal(data, "27001", samples, call=Model(), now=NOW)
    assert cc.main(argv) == 1 and "还没有官方彩果" in capsys.readouterr().err
    before = sorted(p.name for p in data.rglob("*"))
    results = data / "zucai" / "official-results.json"
    results.write_text(json.dumps({"27001": " ".join("0" * 14)}), encoding="utf-8")
    assert cc.main(argv) == 0
    text = capsys.readouterr().out
    assert "场 1 削弱热门（热门主胜 50.0%）：开客胜，+50.0" in text and "动了 1 场" in text and "没有卡 13 场" in text
    results.write_text(json.dumps({"27001": " ".join("*" * 14)}), encoding="utf-8")
    assert cc.main(argv) == 0 and "没有读数" in capsys.readouterr().out
    assert sorted(p.name for p in data.rglob("*")) == sorted([*before, "official-results.json"])


@pytest.fixture
def gated(world, monkeypatch):
    """额度 93%、假模型、停售前。"""
    data, samples = world
    m = Model()
    monkeypatch.setattr("nutmeg.decision.team_profile_research.read_usage", lambda: {"Current week (all models)": 65, "Current week (Fable)": 93})
    monkeypatch.setattr("nutmeg.decision.claude_models.run_claude_closed", m)
    monkeypatch.setattr(cc, "datetime", type("Clock", (datetime,), {"now": classmethod(lambda cls, tz=None: NOW)}))
    return data, m, ["--issue", "27001", "--data-dir", str(data), "--samples", str(samples), "--confirm-usd"]


def test_the_gate_still_blocks_without_a_pass(gated):
    data, m, argv = gated
    assert cc.main(["pick", *argv]) == 1 and not m.seen and not cc.folder(data, "27001").exists()


def test_a_blank_reason_does_not_pass(gated):
    data, m, argv = gated
    assert cc.main(["pick", *argv, "--gate-pass", " "]) == 1 and not m.seen and not cc.folder(data, "27001").exists()


def test_a_pass_covers_one_command_and_is_logged(gated):
    data, m, argv = gated
    assert cc.main(["pick", *argv, "--gate-pass", "点名要跑"]) == 0 and len(m.seen) == 1
    assert cc.main(["reveal", *argv]) == 1 and len(m.seen) == 1          # 下一条命令照旧拦
    rows = [json.loads(x) for x in (cc.folder(data, "27001") / "gate-pass.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(r["step"], r["reason"], r["usage"]["Current week (Fable)"]) for r in rows] == [("pick", "点名要跑", 93)]
