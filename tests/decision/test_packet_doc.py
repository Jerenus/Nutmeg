import json

from nutmeg.decision.packet_doc import load_packet


def _write(tmp_path, doc):
    z = tmp_path / "zucai"
    z.mkdir(exist_ok=True)
    (z / "26151-packet.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")


def test_missing_packet_is_reported_not_raised(tmp_path):
    out = load_packet(tmp_path, "26151")
    assert out["rows"] == [] and out["errors"] == ["缺 26151-packet.json（/zucai-packet 未出旁车）"]


def test_rows_keyed_and_bad_rows_named(tmp_path):
    _write(tmp_path, {"issue": "26151", "rows": [
        {"no": "13", "tier": "B", "k": 4, "n": 6, "default": "31"},
        {"no": "2", "tier": "B"}],
        "main_shape": {"label": "W4", "faces": {"13": "3"}}})
    out = load_packet(tmp_path, "26151")
    assert [r["no"] for r in out["rows"]] == ["2", "13"]          # 按场号排
    assert out["by_no"]["13"]["k"] == 4
    assert out["errors"] == ["场 2 缺字段：default、k、n"]
    assert out["main_shape"]["faces"] == {"13": "3"}


def test_full_contract_rows_load_clean(tmp_path):
    full = {"no": "13", "tier": "B", "k": 4, "n": 6, "default": "31",
            "cond": "① ✗ ② ✓ ③ ✓ ④ ✗ ⑤ ✓ ⑥ ✓", "flip": "卡利亚里·弱·价内 → 1(19)",
            "dead": "排 0 10", "lineup_at": "02:45", "lineup_before_close": False,
            "unknowable": "首发 02:45（停售后 9 小时）", "watch": "Gollini、Koné 替代者",
            "anchor": "fail：门将 Svilar、后腰 Koné 缺", "hole": "锚方·门将·价内",
            "consistency": "同向", "crowd": "PM $45k 反卡利亚里 −$1.0k", "converged": True,
            "sfc_default": None,
            "c1": {"path": "卡利亚里·弱·价内 → 1(19)", "move": "低位反击、定位球",
                   "q3a": "弱：8 轮 6 球", "fav": "罗马近 2 场失 7",
                   "weak_check": "① 缺 ② ✗ ③ ✗"},
            "d1": {"cell": "B·锚方·价内·弱·球员", "layer": "档×洞位×价态×标签", "n": 20,
                   "open": "16/2/2", "hot_pct": 80, "p1": 71, "diff": 9}}
    coin = {"no": "1", "tier": "D", "k": None, "n": None, "default": "丢", "sfc_default": "31",
            "c1": None, "d1": {"cell": "D·无洞·价内·真实·无", "layer": "档×洞位", "n": 40,
                               "open": "19/11/10", "hot_pct": 48, "p1": 40, "diff": 7}}
    _write(tmp_path, {
        "issue": "26151", "built_at": "2026-10-27T10:25:00+08:00",
        "default": {"action": "空仓", "reason": "许可证层：许可胆 0"},
        "rows": [full, coin],
        "main_shape": {"label": "W4 4单5双", "faces": {"13": "3", "4": "10"},
                       "price": 64, "p": 0.0784},
        "alternatives": [{"label": "W1 1单8双", "role": "替代", "faces": {"13": "3", "2": "31"}}],
        "signed_bold": []})
    out = load_packet(tmp_path, "26151")
    assert out["errors"] == []
    assert out["by_no"]["1"]["c1"] is None and out["by_no"]["13"]["d1"]["diff"] == 9
    assert out["default"]["action"] == "空仓" and out["built_at"].startswith("2026-10-27")
    assert out["alternatives"][0]["role"] == "替代"


def test_non_canonical_faces_named(tmp_path):
    _write(tmp_path, {"issue": "26151", "rows": [
        {"no": "4", "tier": "B", "k": 2, "n": 6, "default": "01"}],
        "main_shape": {"label": "W4", "faces": {"4": "01", "13": "3"}},
        "alternatives": [{"label": "W1", "faces": {"9": "13"}}]})
    out = load_packet(tmp_path, "26151")
    assert out["errors"] == ["场 4 默认面 01 应写 10",
                             "W4 场 4 面 01 应写 10",
                             "W1 场 9 面 13 应写 31"]


def test_delivery_check_rejects_empty_packet_despite_clean_loader(tmp_path):
    from nutmeg.decision.packet_doc import check_delivery

    _write(tmp_path, {"issue": "26151", "rows": []})
    assert load_packet(tmp_path, "26151")["errors"] == []
    out = check_delivery(tmp_path, "26151")
    assert out["ready"] is False
    assert any("14" in e for e in out["errors"])
    assert any("主形" in e for e in out["errors"])


def test_delivery_check_rejects_duplicate_rows_and_uncomputed_shape(tmp_path):
    from nutmeg.decision.packet_doc import check_delivery

    row = {"no": "1", "tier": "B", "k": 2, "n": 6, "default": "31"}
    _write(tmp_path, {"issue": "26151", "rows": [row] * 14,
                     "main_shape": {"label": "未核算", "faces": {"1": "3"}}})
    out = check_delivery(tmp_path, "26151")
    assert any("重复" in e for e in out["errors"])
    assert any("票面" in e for e in out["errors"])


def test_complete_reference_packet_does_not_require_betting_or_bridge(tmp_path):
    from nutmeg.decision.packet_doc import check_delivery

    nos = [str(i) for i in range(1, 15)]
    shape = {"label": "参考", "faces": {n: "31" for n in nos[:9]}, "price": 1024, "p": .1}
    rows = [{"no": n, "tier": "B", "k": 1, "n": 6, "default": "31",
             "anchor": "待首发", "hole": "未确认", "flip": "真实", "cond": "①否，其余未知",
             "watch": "首发", "c1": {"q3a": "未知"}, "d1": {"n": 20}} for n in nos]
    _write(tmp_path, {"issue": "26151", "rows": rows,
                     "default": {"action": "空仓", "reason": "无许可胆"},
                     "main_shape": shape, "alternatives": [{**shape, "role": "替代"}]})
    zdir = tmp_path / "zucai"
    (zdir / "26151-store-ids.json").write_text(json.dumps({n: {
        "match_id": f"m{n}", "snapshot_id": f"s{n}",
        "fair": {"home": .7, "draw": .2, "away": .1}} for n in nos}))
    for n in nos:
        (zdir / f"26151-research-m{n}.json").write_text('{}')
    for suffix in ("packet.md", "judgment-brief.md", "draft.json", "counter-matrix.md",
                   "structure-align.md", "dead-align.md", "team-load.json", "polymarket.json"):
        (zdir / f"26151-{suffix}").write_text('reference fixture')
    out = check_delivery(tmp_path, "26151")
    assert out["ready"] is True and out["errors"] == []
    assert "不表示桥/实购/复盘已完成" in out["scope"]


# —— S5.1 起草员覆盖层（2026-11-17）———————————————————————————————————————
def _full_packet(issue="26999"):
    rows = [{"no": str(i), "tier": "D", "k": None, "n": None, "default": "丢", "anchor": "a",
             "hole": "h", "flip": "f", "cond": "—", "watch": "w", "d1": {"line": "x"}}
            for i in range(1, 15)]
    shape = {"label": "2单7双", "faces": {str(i): "31" for i in range(1, 10)}, "price": 256,
             "p": 0.01}
    return {"issue": issue, "default": {"action": "空仓", "reason": "r"}, "rows": rows,
            "main_shape": shape, "alternatives": [shape | {"role": "替代"}],
            "drafted_by": "packet-drafter", "run_id": "R1", "prompt_sha": "p",
            "input_hash": "h"}


def test_overlay_is_strict_and_never_falls_back_to_stale_zdir_artifacts(tmp_path):
    from nutmeg.decision.packet_doc import check_delivery

    zdir = tmp_path / "zucai"
    zdir.mkdir()
    for suffix in ("counter-matrix.md", "structure-align.md", "dead-align.md"):
        (zdir / f"26999-{suffix}").write_text("旧会话产物", "utf-8")       # 上一轮会话留下的
    overlay = tmp_path / "draft"
    overlay.mkdir()
    (overlay / "26999-packet.json").write_text(json.dumps(_full_packet()), "utf-8")
    (overlay / "26999-packet.md").write_text("md", "utf-8")
    out = check_delivery(tmp_path, "26999", overlay=overlay)
    assert "缺产物 26999-counter-matrix.md（草稿目录）" in out["errors"]
    assert "缺产物 26999-structure-align.md（草稿目录）" in out["errors"]
    assert not any("缺 26999-packet.json" in e for e in out["errors"])     # 旁车读的是草稿
    assert out["overlay"] == str(overlay)
    live = check_delivery(tmp_path, "26999")
    assert "缺产物 26999-counter-matrix.md" not in live["errors"] and live["overlay"] is None


def test_overlay_flags_missing_polymarket_flow(tmp_path):
    from nutmeg.decision.packet_doc import flow_gaps

    zdir = tmp_path / "zucai"
    zdir.mkdir()
    snap = {"fetched_at": "t", "rows": {"26999-1": {"volume": 50_000.0},
                                        "26999-2": {"volume": 50_000.0, "flow": {"home": 1}},
                                        "26999-3": {"volume": 10.0}}}
    (zdir / "26999-polymarket.json").write_text(json.dumps({"issue": "26999",
                                                            "snapshots": [snap]}), "utf-8")
    assert flow_gaps(zdir, "26999") == ["26999-1"]


def test_provenance_defaults_to_session_and_reads_drafter_fields(tmp_path):
    from nutmeg.decision.packet_doc import provenance

    zdir = tmp_path / "zucai"
    zdir.mkdir()
    assert provenance(tmp_path, "26999")["drafted_by"] == "session"
    (zdir / "26999-packet.json").write_text(json.dumps(_full_packet()), "utf-8")
    p = provenance(tmp_path, "26999")
    assert p["drafted_by"] == "packet-drafter" and p["run_id"] == "R1"


def test_cli_packet_check_draft_reads_the_overlay(tmp_path):
    from typer.testing import CliRunner

    from nutmeg.interfaces.cli import app

    overlay = tmp_path / "draft"
    overlay.mkdir()
    (tmp_path / "zucai").mkdir()
    r = CliRunner().invoke(app, ["judgment", "packet-check", "--issue", "26999", "--draft",
                                 str(overlay), "--data-dir", str(tmp_path)])
    assert r.exit_code == 1 and "（草稿目录）" in r.output


def test_hand_written_oddities_become_errors_not_exceptions(tmp_path):
    """旁车是手写的：场号写成整数、写成非数字、替代票里混进非对象，都只进 errors，不抛、不静默。"""
    from nutmeg.decision.packet_doc import check_delivery

    _write(tmp_path, {"issue": "26151", "rows": [
        {"no": 13, "tier": "D", "default": "丢", "sfc_default": None},
        {"no": "第2场", "tier": "D", "default": "丢", "sfc_default": None}],
        "main_shape": "W4 4单5双",
        "alternatives": ["W1 1单8双", {"label": "W2", "role": "替代", "faces": {"13": "3"}}]})
    out = load_packet(tmp_path, "26151")
    assert [r["no"] for r in out["rows"]] == ["13"] and out["by_no"]["13"]["tier"] == "D"
    assert "场号 第2场 不是数字" in out["errors"]
    assert "替代票第 1 项不是对象" in out["errors"]
    assert [s["label"] for s in out["alternatives"]] == ["W2"]
    assert out["main_shape"] is None and "字典主形不是对象" in out["errors"]
    assert check_delivery(tmp_path, "26151")["errors"]          # 不抛


# ---------------------------------------------------------------------------
# 2026-11-23（Jun 批）：B/b 档许可条件去掉 ⑥，改记 k/5；逐条 ✓/✗ 进机读字段 marks
# ---------------------------------------------------------------------------

def test_licensed_single_reads_both_count_conventions():
    from nutmeg.decision.packet_doc import licensed_single

    assert licensed_single("B", 4, 5) and licensed_single("b", 5, 5) and licensed_single("A", 4, 5)
    assert not licensed_single("B", 3, 5)
    assert licensed_single("B", 5, 6) and not licensed_single("B", 4, 6)      # 26168 及以前
    assert not licensed_single("C", 4, 5)          # C 档 ≥4/5 只是候选博胆
    assert not licensed_single("A", 7, 7)          # 七项口径未定
    assert not licensed_single("B", None, 5)



def test_licence_reading_is_display_only_and_only_for_b_tiers_on_five_conditions():
    """2026-11-30 Jun「丰富许可单的读法」：B/b 档 k/5 分五种读法（F22 试行）；现行许可不变。"""
    from nutmeg.decision.packet_doc import licence_reading

    keys = {k: licence_reading("B", k, 5)["key"] for k in range(6)}
    assert keys == {0: "bottom", 1: "weak", 2: "trial", 3: "trial", 4: "current", 5: "strong"}
    trial = licence_reading("b", 3, 5)
    assert trial["licensed_now"] is False and "F22" in trial["note"]
    assert licence_reading("b", 4, 5)["licensed_now"] is True
    assert licence_reading("A", 5, 5) is None and licence_reading("C", 5, 5) is None
    assert licence_reading("B", 5, 6) is None and licence_reading("B", None, 5) is None

def test_marks_must_cover_every_condition_and_agree_with_k(tmp_path):
    good = {"no": "1", "tier": "B", "k": 3, "n": 5, "default": "31",
            "marks": {"1": "✓", "2": "✗", "3": "✓", "4": "?", "5": "✓"}}
    short = {"no": "2", "tier": "b", "k": 2, "n": 5, "default": "31",
             "marks": {"1": "✓", "2": "✓", "3": "✗"}}
    off = {"no": "3", "tier": "C", "k": 4, "n": 5, "default": "31",
           "marks": {"1": "✓", "2": "✗", "3": "✓", "4": "✗", "5": "✓"}}
    odd = {"no": "4", "tier": "B", "k": 1, "n": 5, "default": "31",
           "marks": {"1": "✓", "2": "否", "3": "✗", "4": "✗", "5": "✗"}}
    _write(tmp_path, {"issue": "26151", "rows": [good, short, off, odd]})
    assert load_packet(tmp_path, "26151")["errors"] == [
        "场 2 marks 要逐条写 ①–⑤（现有 1、2、3）",
        "场 3 marks 里 ✓ 有 3 条，与 k=4 不符",
        "场 4 marks 只能写 ✓ / ✗ / ?（第 2 条写了「否」）"]


def test_delivery_requires_marks_from_26169_on(tmp_path):
    from nutmeg.decision.packet_doc import check_delivery

    rows = [{"no": str(n), "tier": "D", "k": None, "n": None, "default": "丢"}
            for n in range(1, 15)]
    rows[0] = {"no": "1", "tier": "B", "k": 4, "n": 5, "default": "3"}
    rows[1] = {"no": "2", "tier": "C", "k": 1, "n": 5, "default": "31"}
    for issue in ("26168", "26169"):
        z = tmp_path / "zucai"
        z.mkdir(exist_ok=True)
        (z / f"{issue}-packet.json").write_text(json.dumps({"issue": issue, "rows": rows}), "utf-8")
    old = [e for e in check_delivery(tmp_path, "26168")["errors"] if "marks" in e]
    new = [e for e in check_delivery(tmp_path, "26169")["errors"] if "marks" in e]
    assert old == []
    assert new == ["场 1 缺 marks（条件逐条 ✓/✗，26169 起必填）",
                   "场 2 缺 marks（条件逐条 ✓/✗，26169 起必填）"]


def test_marks_with_a_condition_count_out_of_range_is_an_error_not_a_crash():
    """2026-11-23：n 写成 8 或文字时 `_marks_error` 直接抛（状态卡在调它）。"""
    from nutmeg.decision.packet_doc import _marks_error

    for bad in (8, 0, "五", 5.0, True):
        got = _marks_error({"n": bad, "k": 3, "marks": {"1": "✓"}})
        assert got and "n 要写成" in got


def test_delivery_requires_the_pick_and_draw_reads_from_26185_on(tmp_path):
    from nutmeg.decision.packet_doc import check_delivery

    rows = [{"no": str(n), "tier": "D", "k": None, "n": None, "default": "丢"}
            for n in range(1, 15)]
    z = tmp_path / "zucai"
    z.mkdir()
    for issue in ("26184", "26185"):
        (z / f"{issue}-packet.json").write_text(json.dumps({"issue": issue, "rows": rows}), "utf-8")

    def front(issue):
        return [e for e in check_delivery(tmp_path, issue)["errors"]
                if "pick" in e or "draw_read" in e or "推荐票" in e]

    assert front("26184") == []
    new = front("26185")
    assert new[0] == "缺 pick（Nutmeg 当日推荐票，26185 起必填）" and len(new) == 15
    rows[0] = {**rows[0], "draw_read": {"tier": "很像平", "reason": "x"}}
    doc = {"issue": "26184", "rows": rows,
           "pick": {"faces": {"1": "3"}, "price": 2, "p": 0.5, "summary": "s"}}
    (z / "26184-packet.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    old = front("26184")                              # 写了就照核，早于 26185 也一样
    assert "推荐票：pick.faces 要写任九 9 场或胜负彩 14 场" in old
    assert any(e.startswith("场 1 draw_read.tier 只能是") for e in old)
