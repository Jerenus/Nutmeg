# ruff: noqa: E501
"""推荐位接进流程（27001 起）：旁车、首页两行、packet-check 两项、预审与登记的估计奖金、复盘与计数。"""
import copy
import json

import pytest
from typer.testing import CliRunner

from nutmeg.decision import issue_tallies, two_paths
from nutmeg.decision import jackpot_ticket as jt
from nutmeg.decision import packet_page as pp
from nutmeg.decision import packet_steps as ps
from nutmeg.decision import recommended as rec
from nutmeg.decision.betslip import load_slips
from nutmeg.decision.precheck import build_slip, own_way, precheck, register_reviewed
from nutmeg.gym.prizes import load_prizes
from nutmeg.interfaces.cli import app
from tests.decision.test_jackpot_ticket import DOC
from tests.decision.test_packet_steps import root as steps_root  # noqa: F401

FAIR = DOC["fair"]["26188"]
BUILT = "2027-01-01T18:45:05+08:00"
END = "2099-01-01 22:00"


@pytest.fixture
def root(tmp_path):
    z = tmp_path / "zucai"
    z.mkdir()
    prizes = {("26190" if k == "26188" else k): v for k, v in DOC["prizes"].items()}
    (z / "official-prizes.json").write_text(json.dumps({"issues": prizes}), "utf-8")
    for name, doc in (("legs-base", {"built_at": BUILT, "legs": {n: {"fair": f} for n, f in FAIR.items()}}),
                      ("issue", {"issue_id": "27001", "sale_deadline": END,
                                 "matches": [{"match_no": n, "kickoff_bj": "2099-01-01 22:30"} for n in range(1, 15)]}),
                      ("packet", {"issue": "27001", "rows": []})):
        (z / f"27001-{name}.json").write_text(json.dumps(doc), "utf-8")
    (tmp_path / "scoreboard.json").write_text('{"tickets": {}}', "utf-8")
    return tmp_path


def _write(root, *args):
    out = CliRunner().invoke(app, ["judgment", "jackpot-ticket", "--issue", "27001", "--write", *args, "--data-dir", str(root)])
    side = json.loads((root / "zucai" / "27001-packet.json").read_text("utf-8"))
    return out, side.get(rec.FIELD)


def _check(root, doc):
    return rec.check_lines(doc, "27001", json.loads((root / "zucai/27001-legs-base.json").read_text("utf-8")),
                           load_prizes(root / "zucai"))


def _slip(ticket, sid="27001-T1", channel="shengfucai", at=BUILT):
    row = " ".join(ticket["faces"].get(n, "*") for n in jt.NOS)
    return build_slip(slip_id=sid, channel=channel, placed_at=at, faces=row, issue="27001", fair=FAIR)


def test_the_command_writes_the_sidecar_field(root):
    out, doc = _write(root)
    assert out.exit_code == 0 and "已写" in out.output, out.output
    assert doc["price_built_at"] == BUILT and doc["pool_spent"] is False
    assert len(doc["sfc"]) == 2 and sum(t["price"] for t in doc["sfc"]) <= 768 and doc["renjiu"]["price"] <= 256
    assert min(t["prize_min"] for t in doc["sfc"]) >= 100_000
    assert _check(root, doc) == []


def test_nothing_is_written_after_the_sale(root):
    path = root / "zucai" / "27001-issue.json"
    path.write_text(path.read_text("utf-8").replace(END, "2020-01-01 22:00"), "utf-8")
    out, doc = _write(root)
    assert out.exit_code == 1 and "已停售" in out.output and doc is None


def test_a_spent_pool_halves_the_jackpot_tickets(root, monkeypatch):
    monkeypatch.setattr(rec, "pool_spent", lambda *_: True)
    out, doc = _write(root)
    assert "月池已用完" in out.output and doc["pool_spent"] is True
    assert sum(t["price"] for t in doc["sfc"]) <= 512 and _check(root, doc) == []


def test_the_pool_is_read_by_the_day_of_purchase(root):
    (root / "scoreboard.json").write_text(json.dumps({"tickets": {"jczq-20270101": {"stake": 15000, "payout": 0, "net": -15000}}}), "utf-8")
    assert rec.pool_spent(root, "2027-01-02") is True and rec.pool_spent(root, "2026-12-31") is False


def test_the_two_check_items(root):
    _, doc = _write(root)
    assert rec.check_lines(None, "26190", {}, {}) == []
    assert [x[:9] for x in _check(root, None)] == ["推荐位缺任九高命中", "推荐位缺胜负彩大奖"]
    old = {**doc, "price_built_at": "2027-01-01T10:00:00+08:00"}
    assert all("要重算" in x for x in _check(root, old)) and len(_check(root, old)) == 2
    bad = copy.deepcopy(doc)
    bad["renjiu"]["price"] = 384
    bad["sfc"][1] = {**bad["sfc"][0], "price": 512}
    rj, sfc = _check(root, bad)
    assert "¥384 超过 ¥256" in rj and "两张有重复的组合" in sfc and "超过最多 2 张" in sfc
    hot = copy.deepcopy(doc)
    hot["sfc"] = [two_paths.ticket(two_paths.best_single(FAIR, jt.NOS, 192), FAIR, sfc=True)]
    assert "不到 ¥100,000" in _check(root, hot)[0]
    assert _check(root, {**doc, "sfc": []}) == []                       # 没有合格的票，不出：不算缺
    out = CliRunner().invoke(app, ["judgment", "packet-check", "--issue", "27001", "--data-dir", str(root)])
    assert "推荐位" not in out.output


def test_precheck_and_registration_carry_the_estimate(root):
    _, doc = _write(root)
    first = doc["sfc"][0]
    out = precheck(_slip(first), root, log=False)
    (line,) = [x for x in out["reminders"] if "估计税后一等奖" in x]
    assert f"¥{first['prize_min']:,.0f}" in line and "不是大奖形" not in line
    done = register_reviewed(_slip(first), root)
    assert any("估计税后一等奖最低" in x for x in done["lines"])
    est = load_slips(root)[0].diagnosis["prize_estimate"]
    assert est["yuan_min"] == round(first["prize_min"]) and est["price_built_at"] == BUILT and est["coef"]
    (root / "zucai" / "27001-legs-base.json").unlink()                  # 后来算不了，原来存的还在
    register_reviewed(_slip(first), root)
    assert load_slips(root)[0].diagnosis["prize_estimate"] == est


def test_the_estimate_is_only_for_new_sfc_tickets(root):
    _, doc = _write(root)
    assert rec.prize_estimate(_slip(doc["sfc"][0], at="2026-12-31T20:00:00+08:00"), root) is None
    assert rec.prize_estimate(_slip(doc["renjiu"], channel="renjiu"), root) is None
    path = root / "zucai" / "27001-legs-base.json"
    path.write_text(path.read_text("utf-8").replace(BUILT, "2099-01-01T23:00:00+08:00"), "utf-8")
    assert "missing" in rec.prize_estimate(_slip(doc["sfc"][0]), root)
    popular = two_paths.ticket(two_paths.best_single(FAIR, jt.NOS, 192), FAIR, sfc=True)
    path.write_text(path.read_text("utf-8").replace("2099-01-01T23:00:00+08:00", BUILT), "utf-8")
    assert "不是大奖形" in rec.estimate_line(rec.prize_estimate(_slip(popular), root))


def test_the_structure_warning_is_marked_as_the_recommended_shape(root):
    _, doc = _write(root)
    slip = _slip(doc["renjiu"], channel="renjiu")
    assert rec.is_recommended(slip, root)
    got = {"lines": ["⚠️V5 包放在非硬币场 8", "审票结论：可出"], "verdicts": [{"code": "V5", "text": "包放在非硬币场 8"}]}
    noted = own_way(slip, root, got)
    assert noted["lines"] == ["⚠️V5 包放在非硬币场 8——推荐位，写法如此", "审票结论：可出"]
    assert noted["verdicts"][0]["text"].endswith("写法如此")
    other = copy.deepcopy(doc["renjiu"])
    no = next(n for n, f in other["faces"].items() if len(f) == 1)
    other["faces"][no] = "31" if other["faces"][no] != "0" else "10"
    assert own_way(_slip(other, channel="renjiu"), root, got) == got


def test_the_front_page_puts_the_two_lines_first(steps_root):  # noqa: F811
    built = jt.build({"built_at": BUILT, "legs": {n: {"fair": f} for n, f in FAIR.items()}}, {"sale_deadline": END}, {}, DOC["prizes"], "26188")
    doc = rec.field(built, at=BUILT, spent=False, caps={})
    view = pp.load(steps_root, "26191")
    old = ps.render(view)
    assert 'id="rec"' not in old and "先谈这个：分析链·主形" in old       # 26191 照旧
    page = ps.render({**view, "issue": "27001", "recommended": doc})
    assert page.index('id="rec"') < page.index("任九高命中形") < page.index("胜负彩大奖形") < page.index('id="p0"')
    assert "对照：分析链·主形" in page and "估计税后一等奖最低 ¥" in page
    assert 'id="twopaths"' in page and page.count('id="rec"') == 1        # 按价形照旧并排
    assert "还没算，跑" in ps.render({**view, "issue": "27001"})
    assert "不出" in ps.render({**view, "issue": "27001", "recommended": {**doc, "sfc": []}})


def test_tallies_and_the_retro_rows(root):
    _, doc = _write(root)
    faces = doc["sfc"][1]["faces"]
    hit = [faces[n][0] for n in jt.NOS]
    rows = {r["counter"]: r for r in rec.tallies("27001", doc, hit, source="x", sale_deadline=END)}
    assert (rows[rec.SFC]["hits"], rows[rec.SFC]["total"]) == (1, 1)
    assert rows[rec.SFC]["expected"] == pytest.approx(sum(t["p"] for t in doc["sfc"]))
    assert rows[rec.RJ]["expected"] == pytest.approx(doc["renjiu"]["p"])
    assert all(issue_tallies.record("27001", **r) for r in rows.values())
    for bad in (None, {**doc, "at": "2099-01-01T23:00:00+08:00"}):
        assert all("hits" not in r and "缺" in r["note"] for r in rec.tallies("27001", bad, hit, source="x", sale_deadline=END))
    assert rec.tallies("26190", doc, hit, source="x", sale_deadline=END) == []
    assert [n for n, _ in rec.retro_tickets("27001", doc)] == ["推荐位·任九高命中形", "推荐位·胜负彩大奖形 1", "推荐位·胜负彩大奖形 2"]
    assert rec.retro_tickets("26190", doc) == []


def test_the_renjiu_total_stays_covered_with_f34(root):
    row = issue_tallies.record("27001", rec.RJ, hits=1, total=1, expected=0.1, source="x")
    text = issue_tallies.render([row])
    assert "一起遮" in text and "累计 1/1" not in text
    row = issue_tallies.record("27001", rec.SFC, hits=0, total=1, expected=0.001, source="x")
    assert "累计 0/1" in issue_tallies.render([row])
