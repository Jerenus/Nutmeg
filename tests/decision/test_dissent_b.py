# ruff: noqa: E501
"""前瞻实验 F25b（Jun 2026-12-21「26189 起，反方条目的异议面……改，另登一版，原 F25 停在 26188」）：
反方条目的异议面取反方原文主张（`adv_face`），同意 / 不表态另记；其余照 F25；F25 停在 26188。"""
import json
from pathlib import Path

import pytest

from nutmeg.decision import dissent as ds
from nutmeg.decision import dissent_b as db
from nutmeg.decision import issue_tallies as it

ROOT = Path(__file__).resolve().parents[2]
REG = ROOT / "experiments" / "registry"
P = {"3": 50.0, "1": 30.0, "0": 20.0}
CLOSES = "2026-12-23T21:30:00+08:00"
RESULTS = "3 1 0 1 3 * 3 3 3 3 3 3 3 3".split()


def _c(key, source, no, a, b, *, adv=None, kind="叙事陷阱", lean="a"):
    c = {"key": key, "source": source, "kind": kind, "no": no, "a": "终审", "b": "异议",
         "a_face": a, "b_face": b, "lean": lean, "impact": "", "a_basis": "", "b_basis": ""}
    if adv is not None:
        c["adv_face"] = adv
    return c


def _packet(conflicts, rulings=None, **final):
    rows = [{"no": str(n), "market": P} for n in range(1, 15)]
    return {"built_at": "2026-12-22T15:00:00+08:00", "rows": rows,
            "final": {"at": "2026-12-22T16:00+08:00", "conflicts": conflicts, "rulings": rulings or {}, **final}}


CONFLICTS = [
    _c("adv:1", "反方", "1", "3", "31", adv="31"),              # 反方主张 31（与第二种同面）
    _c("adv:2", "反方", "2", "31", "30", adv="同意", lean="b"),  # 同意：不计格（F25 会算一格）
    _c("adv:3", "反方", "3", "31", "3", adv="30", lean="b"),     # 主张 30 ≠ 第二种 3：倾向 b 也不算被采
    _c("adv:4", "反方", "4", "31", "30", adv="不表态"),          # 不表态：不计格
    _c("adv:5", "反方", "5", "3", "31", adv="3"),               # 主张面与终审同面：记同意
    _c("adv:6", "反方", "7", "31", "30"),                       # 没写 adv_face：缺
    _c("adv:7", "反方", "-", None, None, adv="不表态", kind="共因"),  # 落不到一场的不表态：照记不表态
    _c("adv:8", "反方", "8", "31", "30", adv="ab"),             # 写得不合格式：缺
    _c("adv:9", "反方", "9", "31", "10", adv="01", lean="b"),    # 面串按 310 归一（01 → 10）；倾向 b 且第二种同面 → 被采
    _c("adv:10", "反方", "6", "3", "31", adv="31"),             # 作废场：不计
    _c("r:3", "模型", "3", "31", "30", kind="两读不同"),          # 第二读，与 adv:3 同一对面：合并去重
    _c("r:5", "模型", "5", "310", "3", kind="两读不同"),          # 第二读照 F25：不看 adv_face
    _c("x:m4", "模型", "4", "31", "30", kind="场 4 改面"),        # 终审自己列的待裁项：不计
]


def test_adversary_cells_take_the_adversarys_own_claim_and_count_agree_and_silent_apart():
    got = db.cells(_packet(CONFLICTS), {}, RESULTS, CLOSES)
    assert [(m["no"], m["a"], m["b"], m["taken"]) for m in got["by_source"]["adv"]] == [
        ("1", "3", "31", False), ("3", "31", "30", False), ("9", "31", "10", True)]
    assert [(m["no"], m["b"]) for m in got["by_source"]["r2"]] == [("3", "30"), ("5", "3")]
    assert [(m["no"], m["src"]) for m in got["pooled"]] == [("1", "adv"), ("3", "adv"), ("9", "adv"), ("5", "r2")]
    assert got["agree"] == ["adv:2", "adv:5"] and got["silent"] == ["adv:4", "adv:7"]
    assert got["gap"] == ["反方 adv:6（没写反方结论 adv_face）",
                          "反方 adv:8（反方结论写成「ab」，不是一组面、同意或不表态）"]
    # 同一份清单按 F25 的口径：反方 8 格（含同意、不表态与没写结论的条目）
    assert len(ds.cells(_packet(CONFLICTS), {}, RESULTS, CLOSES)["by_source"]["adv"]) == 8


def test_tallies_start_at_26189_with_agree_silent_and_gap_counters():
    packet = _packet(CONFLICTS)
    assert db.tallies("26188", packet, {}, RESULTS, source="x", sale_deadline=CLOSES) == []
    got = {r["counter"]: r for r in db.tallies("26189", packet, {}, RESULTS, source="x", sale_deadline=CLOSES)}
    assert list(got) == list(db.COUNTERS)
    assert {k: r["total"] for k, r in got.items() if k.endswith(".b")} == {
        "dissentb.all.b": 4, "dissentb.adv.taken.b": 1, "dissentb.adv.left.b": 2,
        "dissentb.r2.taken.b": 0, "dissentb.r2.left.b": 2}
    assert (got["dissentb.adv.agree"]["hits"], got["dissentb.adv.agree"]["total"]) == (2, 10)
    assert (got["dissentb.adv.silent"]["hits"], got["dissentb.adv.silent"]["total"]) == (2, 10)
    assert got["dissentb.adv.agree"]["note"] == "同意：adv:2、adv:5"
    assert (got["dissentb.gap"]["hits"], got["dissentb.gap"]["total"]) == (2, 12)
    assert got["dissentb.all.b"]["expected"] == pytest.approx(0.8 + 0.7 + 0.5 + 0.5)
    late = db.tallies("26189", _packet(CONFLICTS, revised_at="2026-12-24T09:00+08:00"), {}, RESULTS, source="x", sale_deadline=CLOSES)
    assert all(r["total"] is None and "停售后改过" in r["note"] for r in late)
    for r in got.values():
        it.record("26189", **r)                                      # 计数项都登在 COUNTERS 里


def _mech(tmp_path, issue):
    z = tmp_path / "zucai"
    z.mkdir(exist_ok=True)
    (z / f"{issue}-packet.json").write_text(json.dumps(_packet(CONFLICTS), ensure_ascii=False), "utf-8")
    (z / f"{issue}-issue.json").write_text(json.dumps({"sale_deadline": CLOSES}), "utf-8")
    old = json.loads((z / "official-results.json").read_text("utf-8")) if (z / "official-results.json").exists() else {}
    (z / "official-results.json").write_text(json.dumps({**old, issue: " ".join(RESULTS)}), "utf-8")
    return it.mechanical(z, issue)


def test_f25_stops_at_26188_and_f25b_takes_over_from_26189(tmp_path):
    fams = lambda recs: {r["counter"].split(".")[0] for r in recs if r["counter"].startswith("dissent")}  # noqa: E731
    assert fams(_mech(tmp_path, "26188")) == {"dissent"}
    assert fams(_mech(tmp_path, "26189")) == {"dissentb"}
    ledger = tmp_path / "issue-tallies.jsonl"
    for issue in ("26188", "26189"):
        it.replace_mechanical(ledger, issue, _mech(tmp_path, issue))
    rows = it.load(ledger)
    text = it.render(rows)
    assert f"dissentb.all.b｜{it.COUNTERS['dissentb.all.b']}：进度 4/{db.READ_AT} 个异议格" in text
    assert f"dissent.all.b｜{it.COUNTERS['dissent.all.b']}：进度 10/{ds.READ_AT} 个异议格" in text
    assert "开3" not in it.render(rows, counter="dissentb.all.b")
    assert ds.progress(rows)["n"] == 10 and ds.progress(rows)["last"] == "26188"
    assert db.progress(rows) == {"n": 4, "gate": 110, "left": 106, "issues": 1, "last": "26189", "adv": 3, "r2": 2,
                                 "agree": 2, "silent": 2, "gap": 2}
    from nutmeg.decision import hole_catch as hc

    old, new = hc.page_html("26188", rows), hc.page_html("26189", rows)
    assert ds.REGISTRATION["name"] + "</h3>" in old and db.REGISTRATION["name"] not in old
    assert db.REGISTRATION["name"] in new and ds.REGISTRATION["name"] + "</h3>" not in new
    assert "<b>4</b> / 110 个异议格" in new and "反方同意终审 2 条、不表态 2 条" in new
    col = db.page_column("26189", rows)
    assert "开出" not in col.split("登记原文")[0] and db.page_column("26188", rows) == ""


def test_reading_is_the_frozen_f25_reading_on_renamed_rows_and_ignores_f25_rows():
    def row(issue, counter, hits, total, expected, variance=None):
        return it.record(str(issue), counter, hits=hits, total=total, expected=expected, variance=variance, note="", source="auto：x")

    mine = [row(26189, "dissentb.all.b", 30, 60, 25.0, 15.0), row(26189, "dissentb.all.a", 24, 60, 28.0),
            row(26190, "dissentb.all.b", 20, 50, 20.0, 12.0), row(26190, "dissentb.all.a", 25, 50, 22.0),
            row(26189, "dissentb.adv.left.b", 5, 10, 4.0, 2.0), row(26189, "dissentb.adv.left.a", 3, 10, 5.0)]
    f25 = [row(26188, "dissent.all.b", 9, 9, 1.0, 1.0), row(26188, "dissent.all.a", 0, 9, 8.0),
           row(26188, "dissentb.all.b", 9, 9, 1.0, 1.0)]                              # 起算前不计
    r = db.reading(mine + f25, n_min=100)
    want = ds.reading([{**x, "counter": x["counter"].replace("dissentb.", "dissent.")} for x in mine], n_min=100, issue_from=26189)
    assert r == {**want, "exp": "F25b"} and r["issues"] == ["26189", "26190"] and r["n"] == 110
    assert r["groups"]["adv.left"]["n"] == 10


def test_packet_check_reports_missing_adversary_claims_without_blocking():
    packet = _packet(CONFLICTS)
    assert db.check_lines(packet, "26188") == []
    lines = db.check_lines(packet, "26189")
    assert len(lines) == 2 and "adv:6 没写 adv_face" in lines[0] and "「ab」" in lines[1]
    assert db.check_lines(_packet([_c("adv:1", "反方", "1", "3", "31", adv="同意")]), "26189") == []


def test_the_registry_doc_carries_the_registration_text_and_f25_stays_frozen():
    from nutmeg.decision.rsi_prereg import (
        is_observation_only,
        lane,
        load_registry_doc,
        require_external_first,
    )
    from nutmeg.ontology.rsi.models import frozen_hash

    f25 = json.loads((REG / "F25.json").read_text("utf-8"))
    assert frozen_hash(f25).startswith("b2a51005")                    # 原 F25 一个字没动
    doc = load_registry_doc(REG / "F25b.json")
    r = db.REGISTRATION
    for field in ("name", "hypothesis", "groups", "primary", "baseline", "verdict", "forbidden", "background", "read_at_how"):
        assert r[field] in json.dumps(doc, ensure_ascii=False), field
    assert r["read_at"].format(n=db.READ_AT) in doc["stop_rule"]
    assert doc["authorization"]["choice"] == r["authorization"]
    assert "「改，另登一版，原 F25 停在 26188」" in r["authorization"] and "「照登记的口径记，反方原文倾向并排作对照」" in r["authorization"]
    assert doc["window"] == {"date_from": "2026-12-21", "n_min": 110, "date_to": "2027-03-20", "issue_from": "26189"}
    assert doc["window"]["date_to"] == f25["window"]["date_to"] and doc["window"]["n_min"] == f25["window"]["n_min"]
    assert doc["exits"] == f25["exits"] and doc["exp_id"] == db.EXP_ID == "F25b"
    assert {k: v for k, v in doc["falsifier"].items() if k != "computed_by"} == {k: v for k, v in f25["falsifier"].items() if k != "computed_by"}
    assert doc["falsifier"]["computed_by"] == "nutmeg.decision.dissent_b.reading"
    assert r["primary"] == ds.REGISTRATION["primary"] and r["verdict"] == ds.REGISTRATION["verdict"]
    assert lane(doc) == "display" and is_observation_only(doc)
    require_external_first(doc)


def test_register_f25b_grade_blind_and_retire_f25(tmp_path, monkeypatch):
    from datetime import datetime

    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app
    from nutmeg.interfaces.cli import rsi as rsi_cli
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork

    data_dir = tmp_path / "data"
    z = data_dir / "zucai"
    z.mkdir(parents=True)
    for k in range(3):
        (z / f"{26188 + k}-issue.json").write_text(json.dumps({"sale_deadline": f"2026-12-{20 + k}T21:30:00+08:00"}), "utf-8")
    ledger = tmp_path / "issue-tallies.jsonl"
    rec = it.record
    it.upsert(ledger, rec("26188", "dissent.all.b", hits=30, total=60, expected=25.0, variance=15.0),
              rec("26188", "dissent.all.a", hits=24, total=60, expected=28.0),
              rec("26189", "dissentb.all.b", hits=20, total=40, expected=20.0, variance=12.0),
              rec("26189", "dissentb.all.a", hits=25, total=40, expected=22.0))
    runner = CliRunner()
    for path in ("F25.json", "F25b.json"):
        r = runner.invoke(app, ["rsi", "register", str(REG / path), "--by", "Jun", "--data-dir", str(data_dir)])
        assert r.exit_code == 0 and "观察型" in r.output, r.output
    monkeypatch.setattr(rsi_cli, "_now", lambda: datetime.fromisoformat("2026-12-21T12:00:00+08:00"))
    grade = ["rsi", "grade", "--exp", "F25b", "--data-dir", str(data_dir), "--registry-dir", str(REG), "--tallies", str(ledger)]
    r = runner.invoke(app, grade)
    assert r.exit_code == 0 and "F25b [prospective] 满门槛前只看进度：主组 40/110 格（1 期）" in r.output, r.output
    r = runner.invoke(app, ["rsi", "deploy", "--exp", "F25", "--retire", "--by", "Jun", "--data-dir", str(data_dir),
                            "--reason", "epoch_closed → F25b：Jun 2026-12-21「改，另登一版，原 F25 停在 26188」"])
    assert r.exit_code == 0 and "F25 → retire" in r.output, r.output
    r = runner.invoke(app, ["rsi", "grade", "--exp", "F25", "--data-dir", str(data_dir), "--registry-dir", str(REG), "--tallies", str(ledger)])
    assert r.exit_code == 0 and "F25 已退役（2026-12-21），不再结账" in r.output, r.output
    with OntologyUnitOfWork(rsi_cli._kernel(data_dir).engine) as uow:
        assert uow.rsi.experiment("F25").frozen_hash.startswith("b2a51005")
        assert uow.rsi.latest_grade("F25", mode="prospective", stratum="zucai") is None
        assert uow.rsi.latest_grade("F25b", mode="prospective", stratum="zucai") is None
    r = runner.invoke(app, ["rsi", "status", "--data-dir", str(data_dir), "--registry-dir", str(REG)])
    assert r.exit_code == 0, r.output
    line = next(x for x in r.output.splitlines() if x.startswith("F25 "))
    assert "epoch_closed" in line and "F25b" in line, r.output
