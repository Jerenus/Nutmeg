# tests/decision/test_rsi_prereg.py
import json
from copy import deepcopy
from pathlib import Path

import pytest

from nutmeg.decision.rsi_prereg import is_observation_only, load_registry_doc, render_instrument

GOOD = {
    "exp_id": "F2", "claim": "c", "mechanism": "m", "tier": "observation", "layer": "judgment",
    "population": "zucai", "min_tier": "price_only",
    "window": {"issue_from": "26126", "issue_to": "26137"},
    "falsifier": {"metric": "home_resid_pp", "stratum": "zucai", "n_min": 140,
                  "bound": "ci_upper", "threshold_pp": 2.0, "direction": "lt_means_falsified"},
    "stop_rule": "n≥140", "quota_slot": False, "buckets": ["a"], "rule_ids": [],
    "source_doc": "experiments/prereg-26126-F1c-F2.json", "registered_at": "2026-09-14",
    "duties": [{"name": "f2-observation", "scope": "day", "deadline_rule": "earliest_kickoff",
                "instrument": ["python", "scripts/zucai_f2_observe.py", "record",
                               "--issue", "{issue}"],
                "artifact_glob": ".nutmeg-data/zucai/{issue}-f2-observation.json"}],
}


def test_load_accepts_a_well_formed_doc(tmp_path):
    p = tmp_path / "F2.json"
    p.write_text(json.dumps(GOOD), encoding="utf-8")
    doc = load_registry_doc(p)
    assert doc["exp_id"] == "F2" and doc["duties"][0]["name"] == "f2-observation"


@pytest.mark.parametrize("bad,msg", [
    ({"falsifier": {**GOOD["falsifier"], "bound": "point"}}, "bound"),
    ({"window": {}}, "window"),
    ({"registered_at": "9/14"}, "registered_at"),
    ({"duties": [{"name": "x", "scope": "day", "deadline_rule": "whenever",
                  "instrument": [], "artifact_glob": "y"}]}, "deadline_rule"),
    ({"duties": [{"name": "x", "scope": "day", "deadline_rule": "earliest_kickoff",
                  "instrument": ["python", "x.py"], "artifact_glob": "y"}]}, "instrument"),
])
def test_load_rejects_malformed_docs(tmp_path, bad, msg):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({**GOOD, **bad}), encoding="utf-8")
    with pytest.raises(ValueError, match=msg):
        load_registry_doc(p)


def test_exits_are_optional_but_closed_when_written(tmp_path):
    """2026-10-19 Jun 裁 4：没写出口的照样登记（观察型、作为正样本）；写了就得是封闭动作。"""
    p = tmp_path / "F2.json"
    p.write_text(json.dumps(GOOD), encoding="utf-8")
    assert is_observation_only(load_registry_doc(p))
    with_exits = {**GOOD, "exits": {"on_survived": "packet_column:表态面",
                                    "on_falsified": "retire_rule:C19", "on_expired": "none"}}
    p.write_text(json.dumps(with_exits), encoding="utf-8")
    assert not is_observation_only(load_registry_doc(p))
    for bad in ({"on_survived": "加注"}, {"on_win": "none"}):
        p.write_text(json.dumps({**GOOD, "exits": bad}), encoding="utf-8")
        with pytest.raises(ValueError, match="exits"):
            load_registry_doc(p)


def test_render_instrument_fills_placeholders():
    argv = render_instrument(["python", "x.py", "--issue", "{issue}", "--day", "{day}"],
                             issue="26129", day="2026-09-19")
    assert argv == ["python", "x.py", "--issue", "26129", "--day", "2026-09-19"]
    with pytest.raises(ValueError, match="issue"):
        render_instrument(["--issue", "{issue}"], issue=None, day="2026-09-19")


def test_pending_instrument_duty_allows_todo_without_placeholder(tmp_path):
    doc = deepcopy(GOOD)
    doc["duties"][0] = {
        **doc["duties"][0],
        "status": "pending_instrument",
        "instrument": ["TODO"],
    }
    path = tmp_path / "pending.json"
    path.write_text(json.dumps(doc), encoding="utf-8")

    loaded = load_registry_doc(path)

    assert loaded["duties"][0]["status"] == "pending_instrument"


def test_unknown_duty_status_is_rejected(tmp_path):
    doc = deepcopy(GOOD)
    doc["duties"][0]["status"] = "blocked"
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(doc), encoding="utf-8")

    with pytest.raises(ValueError, match="duty.status"):
        load_registry_doc(path)


_ROOT = Path(__file__).resolve().parents[2]
_REGISTRY = _ROOT / "experiments" / "registry"


def test_all_registry_docs_load_and_keep_their_original_registration_dates():
    """（2026-10-08 由一次性迁移脚本 rsi_migrate_preregs 的测试移来：它钉的是现役注册表。）"""
    docs = {
        p.stem: load_registry_doc(p)
        for p in sorted(_REGISTRY.glob("*.json"))
        if not p.name.startswith("_draft_")
    }
    # 2026-10-02：K1（判断 rubric 两读 kappa）登记；2026-10-09：F16（赛程负荷）、F17（名气热卖）
    # 登记，CR2（高关注大热被人群多买，Jun 签字）入册
    # 2026-10-14：F18（单关许可证）登记
    # 2026-10-16：F19（「真实＝已定价」）登记（f2fdab8c 漏改本断言）
    # 2026-10-19：F14b（接替 v2 证伪的 F14）、K2（接替 K1）登记，带 date_to 与出口
    # 2026-10-25：N0（噪音地板，挂 F14b，同窗同 n_min）登记
    # 2026-12-15：JQ1（进球彩 30 期纸面跟踪，Jun「开，并登记成正式的前瞻实验」）登记
    # 2026-12-19：F23 / F24（Jun「两条都登记」「现在就走正式登记」）
    # 2026-12-20：F25（Jun「登记，照例走内核正式登记」）
    # 2026-12-21：F25b（Jun「改，另登一版，原 F25 停在 26188」）
    # 2026-12-21：F26（Jun「不做票面规则，只登记成前瞻观察」）
    # 2026-12-21：F27 / F28（Jun 两问都答「登记」）
    # 2026-12-21：F29（Jun「登记，照例走内核正式登记」）
    # 2026-12-22：F30（Jun「可以，做」；原件写好，生产登记由 Jun 做）
    # 2026-12-29：F31（Jun「登记，照例走内核正式登记」；原件写好，待生产登记）
    # 2026-12-29：F32（Jun「1,442 场，到期 2027-12-31」「照常计」；原件写好，待生产登记）
    # 2026-12-30：F33（Jun「940 场，约 82 期，到期 2027-12-31」）
    # 2026-12-30：F34（Jun「190 期」「看 D0 自己，按价票并排」）
    # 2026-12-30：F35（Jun「中间档：396 场、289 场」「照常计」；原件写好，待生产登记）
    # 2026-12-30：F36（同一句答复；原件写好，待生产登记）
    # 2026-12-30：BQ1（Jun「60 个有效读数」；原件写好，待生产登记）
    # 2026-12-30：F37（Jun「登记，294 场」；原件写好，待生产登记）
    # 2026-12-31：F38（Jun「登记，只记分」「396 格」；原件写好，待生产登记）
    # 2027-01-02：F39（Jun「480 场」；原件写好，待生产登记）
    assert set(docs) == {"BQ1", "CR2", "F1c", "F10", "F11", "F13", "F14", "F14b", "F15", "F16",
                         "F17", "F18", "F19", "F2", "F20", "F21", "F22", "F23", "F24", "F25",
                         "F25b", "F26", "F27", "F28", "F29", "F30", "F31", "F32", "F33", "F34",
                         "F35", "F36", "F37", "F38", "F39",
                         "F3", "F4",
                         "F5",
                         "F8", "F9",
                         "G1", "JQ1",
                         "K1", "K2", "N0", "R0", "R1", "S2", "S2b"}
    # 2026-12-27：S2b（Jun「S2 停在 26189，照例另登一版从 26190 起重新计」）：只换窗口与初稿规则
    old, new = docs["S2"], docs["S2b"]
    for key in ("claim", "tier", "layer", "population", "min_tier", "falsifier", "quota_slot",
                "buckets", "rule_ids", "exits"):
        assert new[key] == old[key], key
    assert new["window"] == {"date_from": "2026-12-27", "n_min": 270, "date_to": "2027-05-24",
                             "issue_from": "26190"}
    assert new["supersedes"] == "S2" and "zucai_draft.default_cap" in new["stop_rule"]
    assert [docs[e]["window"] for e in ("F20", "S2")] == [
        {"date_from": "2026-11-24", "n_min": 120, "date_to": "2027-05-24"},
        {"date_from": "2026-11-24", "n_min": 270, "date_to": "2027-05-24"}]
    assert (docs["F14b"]["registered_at"], docs["F14b"]["window"]) == (
        "2026-10-19", {"date_from": "2026-10-20", "n_min": 120, "date_to": "2026-12-31"})
    assert (docs["N0"]["registered_at"], docs["N0"]["window"]) == (
        "2026-10-25", {"date_from": "2026-10-20", "n_min": 120, "date_to": "2026-12-31"})
    assert docs["K2"]["window"]["date_to"] == "2026-11-30" and docs["K2"]["exits"]
    assert (docs["F18"]["registered_at"], docs["F18"]["window"]) == (
        "2026-10-14", {"date_from": "2026-10-15", "n_min": 60})
    assert (docs["F17"]["registered_at"], docs["F17"]["window"]) == (
        "2026-10-09", {"date_from": "2026-10-10", "n_min": 120})
    assert (docs["F16"]["registered_at"], docs["F16"]["window"]) == (
        "2026-10-09", {"date_from": "2026-10-10", "n_min": 150})
    # F13/F14：2026-09-30 登记（崩塌叙事锚方 / 表态面集合命中率）
    assert docs["F13"]["registered_at"] == docs["F14"]["registered_at"] == "2026-09-30"
    # R1：并集样本池深研覆盖（Jun 2026-09-27），R0 冻结不动
    assert (docs["R1"]["registered_at"], docs["R1"]["population"]) == ("2026-09-27", "both")
    assert docs["F2"]["registered_at"] == "2026-09-14"
    assert docs["F1c"]["registered_at"] == "2026-09-14"
    assert docs["F4"]["registered_at"] == "2026-09-18"
    assert docs["F5"]["registered_at"] == "2026-09-18"
    assert docs["F8"]["registered_at"] == "2026-09-19"
    assert docs["F9"]["registered_at"] == "2026-09-19"
    # 在跑的窗口不重新索引（U9-②）
    assert docs["F2"]["window"] == {"issue_from": "26126", "issue_to": "26137"}
    assert docs["F1c"]["window"] == {"issue_from": "26129", "issue_to": "26140"}
    # 每份都指回旧文件
    for d in docs.values():
        # 原件冻结不改；source_doc 允许「文件 + 空格 + 片段」（F13/F14 指向 scoreboard 的键）
        # 指向运行数据的（F13/F14 → 记分牌）不核文件在不在：数据目录不入库，CI 与新工作区
        # 没有它，命令还会自动建一个空的（2026-11-19）
        source = d["source_doc"].split(" ")[0]
        if source.startswith(".nutmeg-data/"):
            continue
        assert (_ROOT / source).exists(), d["source_doc"]
    # F1c/F2 各带一条按日义务；结构专项接线后 F4 由资金方案 commit 产观察。
    assert [x["name"] for x in docs["F2"]["duties"]] == ["f2-observation"]
    assert [x["name"] for x in docs["F1c"]["duties"]] == ["dispersion-observation"]
    assert docs["F4"]["tier"] == "observation"
    assert [(x["name"], x["scope"]) for x in docs["F4"]["duties"]] == [
        ("capital-plan", "day")
    ]
    assert [(x["name"], x["scope"], x["deadline_rule"]) for x in docs["F5"]["duties"]] == [
        ("price-band-observation", "match", "match_kickoff")
    ]


# ── 指标两段式（2026-10-26）──────────────────────────────────────────────

def _prescreen(**over):
    base = {"id": "F20_x", "n": 48, "residual_pp": 12.3, "ci": [3.0, 21.0], "floor_pp": 9.8,
            "floor_low_pp": -9.5, "passes_floor": True, "effect_abs_pp": 12.3,
            "suggested_n_min": 60}
    return {**base, **over}


def test_apply_prescreen_sets_n_min_60_and_keeps_the_prescreen_doc():
    from nutmeg.decision.rsi_prereg import apply_prescreen

    doc = deepcopy(GOOD)
    out = apply_prescreen(doc, _prescreen())
    assert out["window"]["n_min"] == 60 and out["falsifier"]["n_min"] == 60
    assert out["prescreen"]["id"] == "F20_x" and "role" not in out
    assert GOOD["falsifier"]["n_min"] == 140          # 原 doc 不被改
    assert apply_prescreen(doc, _prescreen(), n_min=90)["window"]["n_min"] == 90


def test_apply_prescreen_display_only_when_effect_small_and_refuses_below_floor():
    from nutmeg.decision.rsi_prereg import apply_prescreen

    out = apply_prescreen(deepcopy(GOOD), _prescreen(suggested_n_min=None, effect_abs_pp=4.0))
    assert out["role"] == "display_only" and out["falsifier"]["n_min"] == 140
    with pytest.raises(ValueError, match="不过地板"):
        apply_prescreen(deepcopy(GOOD), _prescreen(passes_floor=False))
    with pytest.raises(ValueError, match="≥60"):
        apply_prescreen(deepcopy(GOOD), _prescreen(), n_min=30)
    with pytest.raises(ValueError, match="缺字段"):
        apply_prescreen(deepcopy(GOOD), {"id": "x"})


def test_role_is_validated_and_epoch_ids_derive(tmp_path):
    from nutmeg.decision.rsi_prereg import base_exp_id, next_epoch_id, registry_role

    p = tmp_path / "F2.json"
    p.write_text(json.dumps({**GOOD, "role": "monitor"}), encoding="utf-8")
    assert load_registry_doc(p)["role"] == "monitor"
    assert registry_role(tmp_path, "F2") == "monitor" and registry_role(tmp_path, "F9") is None
    p.write_text(json.dumps({**GOOD, "role": "boss"}), encoding="utf-8")
    with pytest.raises(ValueError, match="role"):
        load_registry_doc(p)
    assert base_exp_id("F19.v2") == "F19" and base_exp_id("F19") == "F19"
    assert next_epoch_id("F19") == "F19.v2" and next_epoch_id("F19.v2") == "F19.v3"


# ---- 外部样本先行（2026-11-13 Jun 签 P-574c4d0b ⑤） ------------------------

_EXTERNAL = {"source": "football-data 2012–2025", "n": 64485, "effect_pp": 2.4,
             "ci_low_pp": 0.9, "ci_high_pp": 3.9, "script": "experiments/prescreen/x.py"}


def test_new_judgment_experiment_needs_external_evidence_before_registering():
    from nutmeg.decision.rsi_prereg import require_external_first

    new = {**deepcopy(GOOD), "exp_id": "F20", "registered_at": "2026-11-14"}
    with pytest.raises(ValueError, match="外部样本"):
        require_external_first(new)
    require_external_first({**new, "external_prescreen": _EXTERNAL})          # 有证据 → 放行
    with pytest.raises(ValueError, match="n"):
        require_external_first({**new, "external_prescreen": {**_EXTERNAL, "n": 300}})
    with pytest.raises(ValueError, match="含 0"):
        require_external_first(
            {**new, "external_prescreen": {**_EXTERNAL, "ci_low_pp": -0.5}})
    with pytest.raises(ValueError, match="script"):
        require_external_first(
            {**new, "external_prescreen": {k: v for k, v in _EXTERNAL.items() if k != "script"}})


def test_external_first_leaves_old_structural_and_epoch_registrations_alone():
    from nutmeg.decision.rsi_prereg import require_external_first

    require_external_first(deepcopy(GOOD))                                   # 规矩之前登记的
    require_external_first({**deepcopy(GOOD), "exp_id": "S9", "layer": "structural",
                            "registered_at": "2026-11-14"})                  # 结构类不在此列
    require_external_first({**deepcopy(GOOD), "exp_id": "F9.v2", "epoch_of": "F9",
                            "registered_at": "2026-11-14"})                  # 口径变更续登记


def test_mde_line_states_the_detectable_effect_at_n_min():
    from nutmeg.decision.rsi_prereg import mde_line, mde_pp

    assert mde_pp(100) == pytest.approx(14.0, abs=0.05)
    assert mde_pp(500) == pytest.approx(6.26, abs=0.05)
    doc = deepcopy(GOOD)
    doc["falsifier"]["n_min"] = 120
    assert "±12.8 pp" in mde_line(doc) and "n_min=120" in mde_line(doc)


def test_lane_splits_display_exits_from_decision_exits():
    from nutmeg.decision.rsi_prereg import lane

    assert lane({"exits": {"on_survived": "packet_column:表态面", "on_falsified": "display_only",
                           "on_expired": "none"}}) == "display"
    assert lane({}) == "display"                                      # 观察型：没写出口
    assert lane({"exits": {"on_survived": "packet_column:许可证",
                           "on_falsified": "retire_rule:licence-dan-gate"}}) == "decision"
    assert lane({"exits": {"on_survived": "rule:CR2"}}) == "decision"


def test_research_factors_on_the_display_lane_skip_the_external_gate():
    """2026-11-16 Jun：LLM 判断类走展示道先上列、前瞻只做监测；
    能回溯的（price_only）仍要大样本回溯。"""
    from nutmeg.decision.rsi_prereg import require_external_first

    new = {**deepcopy(GOOD), "exp_id": "F30", "layer": "judgment", "registered_at": "2026-11-17",
           "min_tier": "deep_research",
           "exits": {"on_survived": "packet_column:新列", "on_falsified": "display_only",
                     "on_expired": "none"}}
    require_external_first(new)                                         # 展示道 + 要研究 → 放行
    with pytest.raises(ValueError, match="外部样本"):
        require_external_first({**new, "min_tier": "price_only"})       # 能回溯 → 照旧要外部证据
    with pytest.raises(ValueError, match="外部样本"):
        require_external_first({**new, "exits": {"on_survived": "rule:x"}})   # 决策道照旧


def test_registry_lane_reads_the_original_document(tmp_path):
    from nutmeg.decision.rsi_prereg import registry_lane

    (tmp_path / "F30.json").write_text(json.dumps({"exits": {"on_survived": "rule:x"}}),
                                       encoding="utf-8")
    (tmp_path / "F31.json").write_text(json.dumps({"exits": {"on_survived": "packet_column:y"}}),
                                       encoding="utf-8")
    assert registry_lane(tmp_path, "F30") == "decision"
    assert registry_lane(tmp_path, "F31") == "display"
    assert registry_lane(tmp_path, "F99") is None


def test_decision_lane_rules_for_new_judgment_registrations():
    from nutmeg.decision.rsi_prereg import DECISION_FINAL_Z, apply_lane_rules

    base = {**deepcopy(GOOD), "exp_id": "F41", "layer": "judgment", "registered_at": "2026-11-17",
            "exits": {"on_survived": "rule:x", "on_falsified": "none", "on_expired": "none"}}
    research = apply_lane_rules({**base, "min_tier": "deep_research"})
    assert research["falsifier"]["final_z"] == DECISION_FINAL_Z
    with pytest.raises(ValueError, match="from-trial"):
        apply_lane_rules({**base, "min_tier": "price_only", "external_prescreen": {"n": 9000}})
    ok = {**base, "min_tier": "price_only", "external_prescreen": {"trial": "abc"}}
    assert apply_lane_rules(ok) == ok
    shown = {**base, "min_tier": "deep_research", "exits": {"on_survived": "packet_column:y"}}
    assert apply_lane_rules(shown) == shown                          # 展示道不动
    old = {**base, "min_tier": "deep_research", "registered_at": "2026-11-16"}
    assert apply_lane_rules(old) == old                              # 规矩之前的不动

