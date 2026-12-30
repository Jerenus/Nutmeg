# ruff: noqa: E501
"""两条路并排（Jun 2026-12-30）：按价对照形的算法、交叉格、packet-check 与页面。"""
import copy
import json
from itertools import product
from math import prod

import pytest
from typer.testing import CliRunner

from nutmeg.decision import double_basis as db
from nutmeg.decision import packet_final, slip_group
from nutmeg.decision import two_paths as tp
from nutmeg.interfaces.cli import app
from tests.decision.test_double_basis import _full

ISSUE = "26191"
AT = "2026-12-30T10:00:00+08:00"
FACES = ("3", "1", "0", "31", "30", "10", "310")
FAST = {"starts": 2, "steps": 500}


def _fair(n=14):
    """每场不同、没有并列的价。"""
    out = {}
    for i in range(1, n + 1):
        h, d = 0.38 + 0.027 * ((i * 5) % 14), 0.21 + 0.004 * ((i * 3) % 14)
        out[str(i)] = {"home": round(h, 4), "draw": round(d, 4), "away": round(1 - h - d, 4)}
    return out


def _doc():
    return {"built_at": AT, "legs": {n: {"fair": f} for n, f in _fair().items()}}


def _packet():
    rows, final = _full()
    return {"rows": rows, "final": final}


def _build(packet=None, **kw):
    return tp.build(packet or _packet(), _doc(), **{**FAST, "at": AT, **kw})


def _p(t, fair):
    return db.ticket_p(t, fair, sfc=True)


@pytest.mark.parametrize("cap", [1, 7, 12, 40])
def test_single_ticket_is_the_true_optimum(cap):
    fair = _fair(5)
    want = max(_p(dict(zip(fair, fs, strict=True)), fair)
               for fs in product(FACES, repeat=5) if prod(map(len, fs)) <= cap)
    got = tp.best_single(fair, list(fair), cap)
    assert prod(map(len, got.values())) <= cap and _p(got, fair) == pytest.approx(want, abs=1e-12)


def test_free_pick_is_the_true_optimum():
    fair = _fair(5)
    options = ("", *FACES)
    want = max(_p({n: f for n, f in zip(fair, fs, strict=True) if f}, fair) for fs in product(options, repeat=5)
               if sum(map(bool, fs)) == 3 and prod(len(f) for f in fs if f) <= 6)
    got = tp.best_single(fair, list(fair), 6, pick=3)
    assert len(got) == 3 and _p(got, fair) == pytest.approx(want, abs=1e-12)


def test_group_search_finds_the_brute_force_best_and_repeats():
    fair = _fair(3)
    tickets = [dict(zip(fair, fs, strict=True)) for fs in product(FACES, repeat=3) if prod(map(len, fs)) <= 4]
    want = max(slip_group.p_any([a, b], fair) for a in tickets for b in tickets
               if prod(map(len, a.values())) + prod(map(len, b.values())) <= 6)
    run = lambda: tp.best_group(fair, [list(fair)] * 2, slip_notes=4, total_notes=6, starts=4, steps=2000)  # noqa: E731
    (got, same), again = run(), run()
    assert slip_group.p_any(got, fair) == pytest.approx(want, abs=1e-12) and same >= 1
    assert again == (got, same)


def test_defaults_follow_the_main_shape_and_numbers_come_from_shared_functions():
    got = _build()
    fair = db.fair_of(_doc()["legs"])
    main, price, b = got["main"], got["price"], got["budget"]
    assert (b["sfc_yuan"], b["renjiu_tickets"], b["renjiu_yuan"]) == (main["sfc"]["price"], 1, main["renjiu"]["price"])
    assert price["sfc"]["price"] <= b["sfc_yuan"] and price["sfc"]["p"] >= main["sfc"]["p"]
    assert price["sfc"]["p"] == db.ticket_p(price["sfc"]["faces"], fair, sfc=True)
    assert set(price["renjiu"]["tickets"][0]["faces"]) == set(main["renjiu"]["tickets"][0]["faces"])
    assert got["free"]["any"] >= price["renjiu"]["any"] and price["renjiu"]["method"] == tp.EXACT
    assert got["price_built_at"] == AT


def test_overrides_and_two_tickets_stay_inside_the_budget():
    got = _build(sfc_cap=64, renjiu_tickets=2, renjiu_cap=200)
    assert got["price"]["sfc"]["price"] <= 64
    rj = got["price"]["renjiu"]
    assert len(rj["tickets"]) == 2 and rj["price"] <= 200 and rj["method"] == tp.SEARCH
    assert "参数给的" in got["budget"]["source"]
    assert got["free"]["any"] >= rj["any"]


def test_no_final_or_missing_price_is_refused():
    with pytest.raises(tp.TwoPathsError, match="终审定稿"):
        tp.build({"rows": [], "final": None}, _doc())
    doc = _doc()
    doc["legs"]["4"]["fair"] = None
    with pytest.raises(tp.TwoPathsError, match="缺价：场 4"):
        tp.build(_packet(), doc)


def _rule(key, no, *, a="维持", a_face=None, by="jun", at="2026-12-30T09:00+08:00", note=""):
    c = {"key": key, "no": no, "a": a, "b": "另一种", "lean": "a", "source": "模型"}
    return (c | ({"a_face": a_face} if a_face else {})), {"pick": "a", "by": by, "at": at, "note": note}


def _final_with(*rules):
    return {"conflicts": [c for c, _ in rules], "rulings": {c["key"]: r for c, r in rules}}


def test_rulings_prefer_jun_read_mentions_and_keep_ticket_scope():
    final = _final_with(
        _rule("adv:3", "3", a="收场 3 成单 0，场 11 留双 10", a_face="0", note="问：胜负彩第七条单收哪一场"),
        _rule("x:eleven", "11", a_face="31", by="nutmeg-delegated", at="2026-12-30T12:00+08:00"),
        _rule("nb:rj2:8", "8", a_face="30"),
        _rule("x:shape", "9", a="不换，维持现在两张"))
    assert tp.rulings_of(final, "sfc", "11") == {"by": "jun", "key": "adv:3", "face": "10", "other": []}
    assert tp.rulings_of(final, "rj1", "11")["by"] == "nutmeg-delegated"      # 那条只问胜负彩，管不到任九
    assert tp.rulings_of(final, "rj2", "8")["face"] == "30" and tp.rulings_of(final, "rj1", "8")["by"] is None
    got = tp.rulings_of(final, "sfc", "9")
    assert (got["by"], got["face"], got["other"]) == ("jun", None, [{"by": "jun", "key": "x:shape"}])
    assert tp.rulings_of(final, "sfc", "1") == {"by": None, "key": None, "face": None, "other": []}


def test_cells_list_every_difference_and_flag_only_faces_that_leave_the_ruling():
    packet = _packet()
    fair = db.fair_of(_doc()["legs"])
    final = packet["final"]
    for key, no in (("x:six", "6"), ("x:eight", "8")):
        c, r = _rule(key, no, a_face="31")
        final["conflicts"].append(c)
        final["rulings"][key] = r
    main = {"sfc": tp.ticket(db.tickets(final)["sfc"], fair, sfc=True), "renjiu": None}
    faces = {**main["sfc"]["faces"], "6": "31", "8": "3", "1": "31"}
    got = tp.cells(packet, {"main": main, "price": {"sfc": {"faces": faces}, "renjiu": None}}, fair)
    by = {x["no"]: x for x in got}
    assert list(by) == ["1", "6", "8"]
    assert by["6"]["kind"].startswith("帽逼单") and not by["6"]["flipped"]       # 写回裁中的双不算翻
    assert by["6"]["cut_rank"] == [1, 9] and by["6"]["drop_basis"]
    assert by["8"]["flipped"] and by["8"]["ruling"]["by"] == "jun" and by["8"]["kind"] == "双"
    assert by["1"]["kind"] == "判断单" and by["1"]["ruling"]["by"] is None and not by["1"]["flipped"]


def test_packet_check_lines():
    packet = _packet()
    doc = _build(packet)

    def lines(d=doc, p=packet, issue=ISSUE, at=AT):
        return tp.check_lines(p, d, issue, price_built_at=at)

    assert lines() == [] and lines(None, issue="26190") == [] and lines(None, {"final": None}) == []
    (x,) = lines(None)
    assert "没有 two_paths" in x
    (x,) = lines(_build(packet, sfc_cap=64))
    assert "不是同一预算" in x and "胜负彩帽 ¥64" in x
    (x,) = lines(at="2026-12-30T18:00:00+08:00")
    assert "legs-base 已是" in x
    changed = copy.deepcopy(packet)
    changed["final"]["sfc"]["faces"]["7"] = "30"
    (x,) = lines(p=changed)
    assert "主形改过" in x


def _view(packet, doc, issue):
    return {"issue": issue, "packet": packet, "legs": _doc()["legs"], tp.FIELD: doc, "price_built_at": AT}


def test_page_puts_the_main_shape_first_then_the_price_shape():
    packet = _packet()
    html = packet_final.render_front(_view(packet, _build(packet), ISSUE))
    order = [html.index(x) for x in ("<h2>分析链·主形（终审定稿）</h2>", "<h2>按价最优", "只对照，不是推荐", "<h3>交叉格</h3>", 'id="rulings"')]
    assert order == sorted(order) and "空仓" not in html
    missing = packet_final.render_front(_view(packet, None, ISSUE))
    assert "分析链·主形" in missing and "缺：旁车没有 two_paths" in missing
    old = packet_final.render_front(_view(packet, None, "26190"))
    assert "<h2>终审定稿</h2>" in old and "twopaths" not in old


def _store(root, deadline):
    z = root / "zucai"
    z.mkdir()
    packet = _packet() | {"issue": ISSUE}
    for name, doc in (("packet", packet), ("legs-base", _doc()), ("issue", {"sale_deadline": deadline})):
        (z / f"{ISSUE}-{name}.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    return z / f"{ISSUE}-packet.json"


def _run(root, *args):
    return CliRunner().invoke(app, ["judgment", "price-shape", "--issue", ISSUE, "--data-dir", str(root), *args])


def test_command_only_adds_its_own_field(tmp_path):
    side = _store(tmp_path, "2099-01-01 22:00")
    before = json.loads(side.read_text("utf-8"))
    files = {p.name for p in side.parent.iterdir()}
    out = _run(tmp_path)
    assert out.exit_code == 0 and "只对照，不是推荐" in out.output and json.loads(side.read_text("utf-8")) == before
    out = _run(tmp_path, "--write")
    after = json.loads(side.read_text("utf-8"))
    assert out.exit_code == 0 and after.pop(tp.FIELD)["cells"] and after == before
    assert {p.name for p in side.parent.iterdir()} == files


def test_command_does_not_touch_a_closed_issue(tmp_path):
    side = _store(tmp_path, "2020-01-01 22:00")
    before = side.read_bytes()
    out = _run(tmp_path, "--write")
    assert out.exit_code == 1 and "已停售" in out.output
    assert _run(tmp_path, "--out", str(side)).exit_code == 1 and side.read_bytes() == before
    out = _run(tmp_path, "--out", str(tmp_path / "demo.json"))
    assert out.exit_code == 0 and tp.FIELD in json.loads((tmp_path / "demo.json").read_text("utf-8"))
    assert side.read_bytes() == before
