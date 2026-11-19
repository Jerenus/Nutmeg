import json

from nutmeg.decision.overrides import record_override
from nutmeg.decision.signals import build_signals, render_signals

DAY = "2026-09-26"
PRIOR = {"home": 0.745, "draw": 0.168, "away": 0.087}
TILT7 = {"face": "1", "expires_if": "x", "evidence": [
    {"tier": "official", "kind": "goalkeeper_change", "pp": 4, "source": "s",
     "captured_at": "2026-09-26T08:19:00+08:00"},
    {"tier": "confirmed_structural", "kind": "anchor_integrity_fail", "pp": 3, "source": "s",
     "captured_at": "2026-09-26T08:19:00+08:00"}]}


def _write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def _setup(tmp_path):
    day_dir = tmp_path / "jczq" / "daily" / DAY
    _write(day_dir / "jczq-legs-base.json", {"legs": {"周六011": {
        "match_id": "j-011", "name": "冰岛-爱沙尼亚", "kickoff_bj": "2026-09-27T00:00:00+08:00",
        "fair": PRIOR}}})
    _write(day_dir / "reads.json", [{"match_id": "j-011", "prior": PRIOR,
                                     "belief": {"home": 0.725, "draw": 0.188, "away": 0.087}}])
    _write(day_dir / "research-周六011.json", {
        "name": "冰岛-爱沙尼亚", "confidence": 3,
        "stance": {"face": "3", "structure": "double", "cover": "1", "tilt": TILT7},
        "strength_balance": {"verdict": "home_edge", "underdog_path": {"strength": "real"},
                             "events": [{"event": "门将肾脏手术", "priced_in": False}]}})
    record_override(day_dir / "research-周六011.json", tilt=None, note="已定价",
                    at="2026-09-26T14:15:00+08:00", judge="claude", prior=PRIOR)
    _write(tmp_path / "jczq" / "jc-results.json", {DAY: {"周六011": {"ft_home": 1, "ft_away": 1}}})
    zdir = tmp_path / "zucai"
    _write(zdir / "26133-issue.json", {"issue_id": "26133", "sale_deadline": f"{DAY} 20:30",
                                       "matches": []})
    _write(zdir / "26133-store-ids.json", {
        "4": {"match_no": 4, "match_id": "z-4", "name": "冰岛-爱沙尼", "fair": PRIOR},
        "1": {"match_no": 1, "match_id": "z-1", "name": "中国-新西兰",
              "fair": {"home": 0.36, "draw": 0.28, "away": 0.36}}})
    _write(zdir / "26133-channel-map.auto.json", {"j-011": 4})
    _write(zdir / "26133-research-m4.json", {"name": "冰岛", "confidence": 3,
                                             "stance": {"face": "3", "structure": "single"}})
    return tmp_path


def test_signals_keep_the_research_signal_the_main_loop_cut_and_score_it(tmp_path):
    rows = build_signals(day=DAY, data_dir=_setup(tmp_path))
    iceland = next(r for r in rows if r["key"] == "周六011")
    assert iceland["override"]["note"] == "已定价"
    assert round(iceland["research"]["shift"]["draw"], 1) == 7.0
    assert iceland["research"]["unpriced"] == ["门将肾脏手术"]
    assert iceland["outcome"] == "1"
    assert iceland["brier_research"] < iceland["brier_final"]      # 砍掉 +7 是亏的


def test_signals_pair_both_channels_and_flag_the_disagreement(tmp_path):
    rows = build_signals(day=DAY, data_dir=_setup(tmp_path))
    iceland = next(r for r in rows if r["key"] == "周六011")
    assert iceland["paired"]["key"] == "足彩26133-04"
    assert any("结构" in item for item in iceland["disagreement"])
    assert any(r["key"] == "足彩26133-01" for r in rows)            # 足彩独有场次也进面板
    text = render_signals(rows, day=DAY)
    assert "主循环改判了研究的信号" in text and "同场两份研究打架" in text


def test_zucai_only_override_enters_the_panel_and_the_ledger(tmp_path):
    """2026-09-28：足彩独有场次的主循环改判写在 zucai/overrides.jsonl，面板只读竞彩目录，
    改判账因此永远量不到足彩改判的得失。"""
    root = _setup(tmp_path)
    zdir = root / "zucai"
    _write(zdir / "26133-research-m1.json", {"name": "中国-新西兰", "confidence": 2,
                                             "stance": {"face": "0", "structure": "double"}})
    record_override(zdir / "26133-research-m1.json",
                    tilt={"face": "1", "expires_if": "x", "evidence": [
                        {"tier": "state", "kind": "form_state", "pp": 2, "source": "s",
                         "captured_at": "2026-09-26T09:00:00+08:00"}]},
                    note="同组交叉", at="2026-09-26T10:00:00+08:00", judge="claude",
                    prior={"home": 0.36, "draw": 0.28, "away": 0.36})
    rows = build_signals(day=DAY, data_dir=root)
    china = next(r for r in rows if r["key"] == "足彩26133-01")
    assert china["override"]["note"] == "同组交叉"
    assert "同组交叉" in render_signals(rows, day=DAY)


def test_zucai_only_rows_carry_kickoff_and_skip_void_matches(tmp_path):
    """足彩独有场 kickoff 恒空 → 判决页永远把它算成「未开球」；开奖串里的作废场 `*` 不是赛果，
    不记 outcome、不算 Brier。"""
    root = _setup(tmp_path)
    zdir = root / "zucai"
    _write(zdir / "26133-issue.json", {
        "issue_id": "26133", "sale_deadline": f"{DAY} 20:30",
        "matches": [{"match_no": 1, "kickoff_bj": "2026-09-27 19:35"},
                    {"match_no": 2, "kickoff_bj": ""}]})
    store = json.loads((zdir / "26133-store-ids.json").read_text("utf-8"))
    store["2"] = {"match_no": 2, "match_id": "z-2", "name": "延期-场",
                  "fair": {"home": 0.5, "draw": 0.3, "away": 0.2}}
    _write(zdir / "26133-store-ids.json", store)
    belief = {"home": 0.36, "draw": 0.28, "away": 0.36}
    _write(zdir / "26133-reads.json", [{"match_id": "z-1", "belief": belief},
                                       {"match_id": "z-2", "belief": belief}])
    for no in ("1", "2"):
        _write(zdir / f"26133-research-m{no}.json", {
            "name": "x", "confidence": 2, "stance": {"face": "0", "structure": "double"}})
    _write(zdir / "official-results.json", {"26133": "0 * 3 1 3 3 3 3 3 3 3 3 3 3"})

    rows = {r["key"]: r for r in build_signals(day=DAY, data_dir=root)}

    china, void = rows["足彩26133-01"], rows["足彩26133-02"]
    assert china["kickoff"] == "2026-09-27T19:35:00+08:00"       # 与竞彩行同一种写法，可比大小
    assert china["outcome"] == "0" and "brier_market" in china
    assert void["kickoff"] is None                                # 期次文件没写 → 不猜
    assert void["outcome"] is None and "brier_market" not in void
