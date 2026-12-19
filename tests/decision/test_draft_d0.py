"""初稿 D0（Jun 2026-12-19）：研究齐后第一次落盘的那版另存 `<期>-draft-d0.json`、只写一次；
draft.json 照旧滚动；D0 的读者改读它、没有退回 draft.json；两版不同时两版都显示；
S2 与计数口径不动。"""
import json

from typer.testing import CliRunner

from nutmeg.decision import draft_d0, final_review, packet_front
from nutmeg.decision import issue_tallies as it
from nutmeg.decision import packet_page as pp
from nutmeg.decision.draft_selection import draft_kept
from nutmeg.decision.zucai_draft import build_draft
from nutmeg.interfaces.cli import app
from tests.decision import test_zucai_draft as tz
from tests.decision.test_packet_page import ISSUE as PAGE_ISSUE
from tests.decision.test_view_draft import _page_root

runner = CliRunner()
RESEARCHED = {f: {"state": "alive", "source": "research-周六001.json#death_three_proofs"}
              for f in ("home", "draw", "away")}


def _researched(data, issue=tz.ISSUE, *, only=None):
    path = data / "zucai" / f"{issue}-legs-base.json"
    doc = json.loads(path.read_text("utf-8"))
    for no, leg in doc["legs"].items():
        if only is None or no in only:
            leg["face_status"] = RESEARCHED
    path.write_text(json.dumps(doc), "utf-8")


def _represcribe(data, faces, issue=tz.ISSUE):
    path = data / "zucai" / f"{issue}-legs-base.json"
    doc = json.loads(path.read_text("utf-8"))
    doc["prescription"] = dict(faces)
    path.write_text(json.dumps(doc), "utf-8")


def _deadline(data, issue=tz.ISSUE, when="2099-01-01T22:00:00+08:00"):
    path = data / "zucai" / f"{issue}-issue.json"
    doc = json.loads(path.read_text("utf-8"))
    doc["sale_deadline"] = when
    path.write_text(json.dumps(doc), "utf-8")


def test_price_only_drafts_are_not_d0_and_the_first_researched_draft_is(tmp_path, capsys):
    data = tz._data(tmp_path)
    zdir = data / "zucai"
    _researched(data, only={"1", "2"})                     # 研究没齐：纯价格版不算 D0
    build_draft(data, tz.ISSUE, write=True)
    assert not draft_d0.d0_path(zdir, tz.ISSUE).exists()
    _researched(data)
    doc = build_draft(data, tz.ISSUE, write=True)
    d0 = json.loads(draft_d0.d0_path(zdir, tz.ISSUE).read_text("utf-8"))
    assert d0["hash"] == doc["hash"] and d0["d0_of"]["rule"].startswith("研究齐后第一次落盘")
    assert draft_d0.d0_md_path(zdir, tz.ISSUE).read_text("utf-8").startswith("# ")
    assert doc["d0"] == {"hash": doc["hash"], "file": f"{tz.ISSUE}-draft-d0.json", "same": True,
                         "frozen_now": True}
    assert "初稿 D0 定版" in capsys.readouterr().err


def test_a_rebuild_never_overwrites_d0_and_says_so_when_the_hash_moves(tmp_path, capsys):
    data = tz._data(tmp_path)
    zdir = data / "zucai"
    _researched(data)
    first = build_draft(data, tz.ISSUE, write=True)
    d0_bytes = draft_d0.d0_path(zdir, tz.ISSUE).read_bytes()
    d0_md = draft_d0.d0_md_path(zdir, tz.ISSUE).read_bytes()
    capsys.readouterr()
    build_draft(data, tz.ISSUE, write=True)                # 同输入重建：不提示
    assert "初稿已更新" not in capsys.readouterr().err
    _represcribe(data, {str(i): ("3" if i <= 6 else "31") for i in range(1, 15)})
    second = build_draft(data, tz.ISSUE, write=True)
    assert second["hash"] != first["hash"]
    err = capsys.readouterr().err
    assert f"初稿已更新 {second['hash']}：D0 {first['hash']} 保留在 {tz.ISSUE}-draft-d0.json" in err
    assert draft_d0.d0_path(zdir, tz.ISSUE).read_bytes() == d0_bytes
    assert draft_d0.d0_md_path(zdir, tz.ISSUE).read_bytes() == d0_md
    rolling = json.loads((zdir / f"{tz.ISSUE}-draft.json").read_text("utf-8"))
    assert rolling["hash"] == second["hash"]                # draft.json 照旧滚动
    assert rolling["d0"] == {"hash": first["hash"], "file": f"{tz.ISSUE}-draft-d0.json",
                             "same": False, "frozen_now": False}


def test_readers_fall_back_to_draft_json_without_a_d0_file(tmp_path):
    data = tz._data(tmp_path)
    zdir = data / "zucai"
    _deadline(data)
    build_draft(data, tz.ISSUE, write=True)                # 没研究 → 没有 D0 文件
    assert not draft_d0.d0_path(zdir, tz.ISSUE).exists()
    doc, src = draft_d0.d0_or_latest(zdir, tz.ISSUE)
    assert src == f"{tz.ISSUE}-draft.json" and doc["hash"]
    assert draft_d0.d0_kept(zdir, tz.ISSUE) == draft_kept(zdir, tz.ISSUE) != {}
    assert draft_d0.versions(zdir, tz.ISSUE) is None


def test_two_versions_are_reported_with_the_matches_that_differ(tmp_path):
    data = tz._data(tmp_path)
    zdir = data / "zucai"
    _deadline(data)
    _researched(data)
    build_draft(data, tz.ISSUE, write=True)
    assert draft_d0.versions(zdir, tz.ISSUE) is None        # 只有一版
    _represcribe(data, {str(i): ("3" if i <= 6 else "31") for i in range(1, 15)})
    build_draft(data, tz.ISSUE, write=True)
    v = draft_d0.versions(zdir, tz.ISSUE)
    assert v and v["diff"] and v["d0_hash"] != v["latest_hash"]
    text = draft_d0.diff_text(v)
    assert text.startswith(f"场{v['diff'][0]} D0 ") and "→最新 " in text
    # D0 读 d0 文件，S2 照旧读 draft.json（停售前最后一版）
    d0 = json.loads(draft_d0.d0_path(zdir, tz.ISSUE).read_text("utf-8"))
    assert draft_d0.d0_kept(zdir, tz.ISSUE) == draft_d0.kept_of(d0, "2099-01-01T22:00:00+08:00")
    assert draft_kept(zdir, tz.ISSUE) == draft_d0.latest_kept(zdir, tz.ISSUE)


def test_the_skeleton_versions_conflict_only_when_the_nine_differ():
    nine = {n: n <= 9 for n in range(1, 15)}
    other = {n: (n <= 8 or n == 12) for n in range(1, 15)}
    packet = {"rows": []}
    got = final_review.mechanical_conflicts(None, packet, {}, d0_kept=nine, latest_kept=other)
    assert [c["key"] for c in got] == ["m:draft_versions:-"]
    assert "D0 留场 9、最新版换成场 12（差 1 场）" in got[0]["text"]
    assert final_review.mechanical_conflicts(None, packet, {}, d0_kept=nine, latest_kept=nine) == []
    assert final_review.mechanical_conflicts(None, packet, {}, d0_kept=nine) == []


# ---------- 分析包页面与 final-scan ----------

NINE_A = {str(n): "3" for n in range(1, 10)}
NINE_B = {**{str(n): "3" for n in (1, 3, 4, 5, 6, 7, 8, 9)}, "12": "31"}   # 换掉场 2


def _two_version_page(tmp_path, *, same=False):
    root = _page_root(tmp_path)
    z = root / "zucai"
    latest = json.loads((z / f"{PAGE_ISSUE}-draft.json").read_text("utf-8"))
    latest["hash"], latest["built_at"] = "bbbbbbbbbbbb", "2026-01-01T00:00:00+00:00"
    for c in latest["candidates"]:
        if c["channel"] == "renjiu" and c["label"] in ("初稿", "刹车档"):
            c["faces"] = dict(NINE_A if same else NINE_B)
    d0 = json.loads(json.dumps(latest))
    d0["hash"], d0["d0_of"] = "aaaaaaaaaaaa", {"rule": draft_d0.RULE, "hash": "aaaaaaaaaaaa"}
    for c in d0["candidates"]:
        if c["channel"] == "renjiu" and c["label"] in ("初稿", "刹车档"):
            c["faces"] = dict(NINE_A)
    (z / f"{PAGE_ISSUE}-draft.json").write_text(json.dumps(latest), "utf-8")
    draft_d0.d0_path(z, PAGE_ISSUE).write_text(json.dumps(d0), "utf-8")
    issue = json.loads((z / f"{PAGE_ISSUE}-issue.json").read_text("utf-8"))
    issue["sale_deadline"] = "2099-01-01T22:00:00+08:00"
    (z / f"{PAGE_ISSUE}-issue.json").write_text(json.dumps(issue), "utf-8")
    return root


def test_the_page_reads_d0_from_the_d0_file_and_adds_the_latest_row_when_they_differ(tmp_path):
    root = _two_version_page(tmp_path)
    view = pp.load(root, PAGE_ISSUE)
    five = packet_front.five_shapes(view)
    assert len(five) == 5 and five[1]["shape"]["src"] == "draft-d0.json「初稿」"
    assert five[1]["shape"]["faces"] == NINE_A
    shapes = pp.render(view)
    assert "② 附 初稿最新版" in shapes and "初稿最新版 bbbbbbbbbbbb" in shapes
    assert "与 D0 aaaaaaaaaaaa 不同：场2 D0 3→最新 丢；场12 D0 丢→最新 31" in shapes


def test_the_page_has_no_latest_row_when_the_two_versions_agree(tmp_path):
    root = _two_version_page(tmp_path, same=True)
    view = pp.load(root, PAGE_ISSUE)
    assert packet_front.latest_companion(view) is None
    assert "② 附 初稿最新版" not in pp.render(view)


def test_final_scan_shows_the_latest_kept_beside_d0_and_lists_the_conflict(tmp_path):
    root = _two_version_page(tmp_path)
    r = runner.invoke(app, ["judgment", "final-scan", "--issue", PAGE_ISSUE,
                            "--data-dir", str(root)])
    assert r.exit_code == 0, r.output
    assert "初稿两版不同：D0 aaaaaaaaaaaa" in r.output and "最新版 bbbbbbbbbbbb" in r.output
    assert "D0 留·最新 留" in r.output and "D0 留·最新 丢" in r.output     # 场 1、场 2
    assert "m:draft_versions:-" in r.output
    r = runner.invoke(app, ["judgment", "final-scan", "--issue", PAGE_ISSUE, "--json",
                            "--data-dir", str(root)])
    doc = json.loads(r.output)
    assert doc["draft_versions"]["diff"] == ["2", "12"]
    assert {x["no"]: x["latest_kept"] for x in doc["rows"]} == {"1": True, "2": False}


def test_final_scan_is_unchanged_when_there_is_one_version(tmp_path):
    root = _two_version_page(tmp_path, same=True)
    r = runner.invoke(app, ["judgment", "final-scan", "--issue", PAGE_ISSUE,
                            "--data-dir", str(root)])
    assert r.exit_code == 0 and "初稿两版不同" not in r.output and "·最新" not in r.output
    assert "m:draft_versions" not in r.output


def test_s2_and_shape_d0_ignore_the_d0_file(tmp_path):
    """计数口径不改（Jun 未定）：有没有 D0 文件，S2 的 draft_kept 与 shape.d0 的输出逐字相同。"""
    root = _two_version_page(tmp_path)
    z = root / "zucai"
    (z / "official-results.json").write_text(json.dumps(
        {PAGE_ISSUE: " ".join(["3"] * 14)}), "utf-8")
    with_d0 = (draft_kept(z, PAGE_ISSUE), it.mechanical(z, PAGE_ISSUE))
    draft_d0.d0_path(z, PAGE_ISSUE).unlink()
    without = (draft_kept(z, PAGE_ISSUE), it.mechanical(z, PAGE_ISSUE))
    assert json.dumps(with_d0, sort_keys=True, ensure_ascii=False) == \
        json.dumps(without, sort_keys=True, ensure_ascii=False)
    assert with_d0[0] == {n: n in (1, 3, 4, 5, 6, 7, 8, 9, 12) for n in range(1, 15)}  # 最新版


# ---------- 回填（落 main 时给 26187 / 26188 用） ----------

def test_backfill_from_an_archived_draft_writes_once_and_is_dry_run_by_default(tmp_path):
    data = tz._data(tmp_path)
    zdir = data / "zucai"
    first = build_draft(data, tz.ISSUE, write=True)          # 没研究 → 没 D0
    archive = tmp_path / "archive"
    archive.mkdir()
    (archive / f"{tz.ISSUE}-draft.json").write_text(json.dumps(first), "utf-8")
    (archive / f"{tz.ISSUE}-draft.md").write_text("# 存档正文\n", "utf-8")
    args = ["judgment", "draft-d0", "--issue", tz.ISSUE, "--data-dir", str(data),
            "--from-file", str(archive / f"{tz.ISSUE}-draft.json")]
    r = runner.invoke(app, args)
    assert r.exit_code == 0 and '"status": "dry_run"' in r.output
    assert not draft_d0.d0_path(zdir, tz.ISSUE).exists()
    r = runner.invoke(app, [*args, "--write"])
    assert r.exit_code == 0 and '"status": "written"' in r.output
    d0 = json.loads(draft_d0.d0_path(zdir, tz.ISSUE).read_text("utf-8"))
    assert d0["hash"] == first["hash"] and d0["d0_of"]["backfilled_from"].endswith("-draft.json")
    assert draft_d0.d0_md_path(zdir, tz.ISSUE).read_text("utf-8") == "# 存档正文\n"
    r = runner.invoke(app, [*args, "--write"])                 # 第二次：已在，不动
    assert '"status": "exists"' in r.output
    assert json.loads(draft_d0.d0_path(zdir, tz.ISSUE).read_text("utf-8")) == d0


def test_backfill_from_the_workbench_lists_versions_then_writes_the_chosen_one(tmp_path):
    data = tz._data(tmp_path)
    zdir = data / "zucai"
    build_draft(data, tz.ISSUE, write=True)
    first = json.loads((zdir / f"{tz.ISSUE}-draft.json").read_text("utf-8"))["hash"]
    _represcribe(data, {str(i): ("3" if i <= 6 else "31") for i in range(1, 15)})
    build_draft(data, tz.ISSUE, write=True)
    versions = draft_d0.workbench_versions(data, tz.ISSUE)
    assert [v["hash"] for v in versions][0] == first and len(versions) == 2
    base = ["judgment", "draft-d0", "--issue", tz.ISSUE, "--data-dir", str(data),
            "--from-workbench"]
    r = runner.invoke(app, base)
    assert r.exit_code == 0 and first in r.output and "任九初稿留" in r.output
    assert not draft_d0.d0_path(zdir, tz.ISSUE).exists()
    r = runner.invoke(app, [*base, "--hash", first, "--write"])
    assert r.exit_code == 0 and '"status": "written"' in r.output
    d0 = draft_d0.d0_doc(zdir, tz.ISSUE)
    assert d0["hash"] == first and draft_d0.initial(d0)["faces"]
    assert draft_d0.versions(zdir, tz.ISSUE) is not None         # 最新版已变 → 两版对照
