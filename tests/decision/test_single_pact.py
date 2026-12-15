"""P-6b6f1c73（Jun 2026-12-11 签）：同一条未许可的单不出现在本期所有票上——只报一行「本期承诺」，
不拦登记、不是否决项、不改退出码。"""
import json
from pathlib import Path

from typer.testing import CliRunner

from nutmeg.decision.betslip import load_slips
from nutmeg.decision.precheck import build_slip, precheck, register_reviewed
from nutmeg.decision.single_pact import issue_state, pact_lines
from nutmeg.interfaces.cli import app

ISSUE = "26170"                                  # 26184 及以前：B/b 档按条数 ≥4/5
_FAIR = {str(i): {"home": 0.5, "draw": 0.3, "away": 0.2} for i in range(1, 15)}


def _packet(data_dir: Path, issue: str = ISSUE) -> None:
    zdir = data_dir / "zucai"
    zdir.mkdir(parents=True, exist_ok=True)
    rows = [{"no": str(n), "tier": "D", "k": None, "n": None, "default": "310"}
            for n in range(1, 15)]
    rows[0] = {"no": "1", "tier": "B", "k": 1, "n": 5, "default": "31"}     # 不许可
    rows[1] = {"no": "2", "tier": "B", "k": 5, "n": 5, "default": "3"}      # 许可
    rows[2] = {"no": "3", "tier": "C", "k": 2, "n": 5, "default": "31"}     # C 档不许可单
    (zdir / f"{issue}-packet.json").write_text(json.dumps({"rows": rows}), "utf-8")


def _slip(slip_id, faces, channel="renjiu", issue=ISSUE):
    return build_slip(slip_id=slip_id, channel=channel, placed_at="2026-12-01", faces=faces,
                      issue=issue, fair=_FAIR)


def _bought(data_dir, slip_id, faces, channel="renjiu"):
    register_reviewed(_slip(slip_id, faces, channel), data_dir)


T1 = "3 3 31 3 3 3 3 3 3 * * * * *"


def test_the_same_unlicensed_single_on_every_ticket_breaks_the_pact(tmp_path):
    _packet(tmp_path)
    _bought(tmp_path, f"{ISSUE}-T1", T1)
    out = precheck(_slip("preview", "3 3 3 3 3 3 3 3 3 * * * * *"), tmp_path, log=False)
    assert len(out["pact_lines"]) == 1
    line = out["pact_lines"][0]
    assert line.startswith(f"本期承诺：破（{ISSUE}，P-6b6f1c73")
    assert "场 1 单3（B 档 不许可（1/5））在 T1、这张 上都是这一面" in line
    assert "场 2" not in line                                   # 许可单可以同单
    assert "场 3" not in line                                   # T1 在场 3 给了第二面
    assert "场 4 单3（D 档不许可单）" in line
    assert line.endswith("只报不拦")
    assert not any("本期承诺" in x for x in out["discipline"])  # 不进纪律、不算否决
    assert not any(x.startswith("⛔") for x in out["pact_lines"])


def test_one_double_anywhere_keeps_the_pact(tmp_path):
    """12-01 追记（26175 场 8）：同一场只要有一张票放了双就算守住；不同的单也是第二面。"""
    _packet(tmp_path)
    _bought(tmp_path, f"{ISSUE}-T1", "3 3 * * * * 31 31 31 3 3 3 3 3")
    _bought(tmp_path, f"{ISSUE}-T2", "31 3 * * * * 10 10 10 1 0 30 10 31")
    state = issue_state(tmp_path, ISSUE, load_slips(tmp_path))
    assert state["broken"] == [] and state["unchecked"] == []
    assert pact_lines(tmp_path, load_slips(tmp_path)[-1:])[0].startswith("本期承诺：守（")


def test_a_single_on_one_ticket_only_is_not_flagged_and_leaving_a_match_out_does_not_save_it(
        tmp_path):
    """12-01 追记：26175 T2 单 4、9 而 T1 没选，不记破；12-10 追记（26180 场 4）：四张带着场 4 的
    票都单 3、T3 没选场 4，照样记破。"""
    _packet(tmp_path)
    _bought(tmp_path, f"{ISSUE}-T1", "3 3 3 3 3 3 3 3 3 * * * * *")
    _bought(tmp_path, f"{ISSUE}-T2", "3 * * * * 31 31 31 31 3 31 31 31 31")
    _bought(tmp_path, f"{ISSUE}-T3", "* 310 310 310 310 310 310 310 310 0 * * * *")
    state = issue_state(tmp_path, ISSUE, load_slips(tmp_path))
    assert [b["no"] for b in state["broken"]] == ["1"]         # 场 1：T1、T2 同单，T3 没选
    assert state["broken"][0]["carriers"] == ["T1", "T2"]
    # 场 10：T2 单 3、T3 单 0——两张不同的单＝给了第二面；场 4、5：只有 T1 一张是单


def test_the_pact_needs_two_zucai_tickets(tmp_path):
    _packet(tmp_path)
    assert precheck(_slip("preview", T1), tmp_path, log=False)["pact_lines"] == []
    assert issue_state(tmp_path, ISSUE, [_slip("a", T1)]) is None


def test_licence_it_cannot_read_is_not_guessed(tmp_path):
    _bought(tmp_path, f"{ISSUE}-T1", T1)                       # 没有分析包
    line = precheck(_slip("preview", T1), tmp_path, log=False)["pact_lines"][0]
    assert line.startswith("本期承诺：没核完（")
    assert "都是单、许可读不到，没核" in line


def test_jczq_had_legs_on_the_same_match_count_as_tickets(tmp_path):
    """11-30 追记：竞彩票里与足彩同场的腿也算「所有票」；只认胜平负、只认对号表。"""
    _packet(tmp_path)
    zdir = tmp_path / "zucai"
    (zdir / f"{ISSUE}-channel-map.json").write_text(json.dumps({"m1": 1, "m3": 3}), "utf-8")
    day = tmp_path / "jczq" / "daily" / "2026-12-01"
    day.mkdir(parents=True)
    (day / "jczq-legs-base.json").write_text(json.dumps({"legs": {
        "周二001": {"match_id": "m1"}, "周二003": {"match_id": "m3"}}}), "utf-8")
    _bought(tmp_path, f"{ISSUE}-T1", "3 * 3 3 3 3 3 3 3 3 * * * *")
    _bought(tmp_path, f"{ISSUE}-T2", "31 * 3 3 3 3 3 3 3 3 * * * *")
    jczq = build_slip(slip_id="20261201-J1", channel="jczq", placed_at="2026-12-01", legs=[
        {"key": "周二001", "market": "had", "selections": ["draw"], "odds": [3.0]},
        {"key": "周二003", "market": "hhad", "line": -1, "selections": ["away"], "odds": [2.0]},
    ])
    lines = pact_lines(tmp_path, [jczq])
    assert len(lines) == 1 and lines[0].startswith(f"本期承诺：破（{ISSUE}")
    assert "场 1 单" not in lines[0]                      # T1 3、T2 31、竞彩 1：有第二面
    assert "场 3 单3（C 档 不许可（2/5））在 T1、T2 上都是这一面" in lines[0]   # 让球腿不算面


def test_register_reports_the_pact_without_a_code_and_trial_tickets_stay_out(tmp_path):
    _packet(tmp_path)
    _bought(tmp_path, f"{ISSUE}-T1", T1)
    trial = build_slip(slip_id=f"{ISSUE}-B1", channel="renjiu", placed_at="2026-12-01",
                       faces=T1, issue=ISSUE, fair=_FAIR, trial=True)
    assert not any("本期承诺" in x for x in register_reviewed(trial, tmp_path)["lines"])
    done = register_reviewed(_slip(f"{ISSUE}-T2", T1), tmp_path)
    assert any(x.startswith("本期承诺：破（") for x in done["lines"])
    codes = load_slips(tmp_path, issue=ISSUE)[-1].diagnosis["review"]["codes"]
    assert not any("PACT" in c or "承诺" in c for c in codes)


def test_preview_prints_the_line_and_keeps_its_exit_code(tmp_path):
    _packet(tmp_path)
    _bought(tmp_path, f"{ISSUE}-T1", T1)
    args = ["betslip", "preview", "--channel", "renjiu", "--placed-at", "2026-12-01",
            "--issue", ISSUE, "--data-dir", str(tmp_path)]
    fair = tmp_path / "fair.json"
    fair.write_text(json.dumps(_FAIR), "utf-8")
    kept = CliRunner().invoke(app, [*args, "--faces", "1 3 31 1 1 1 1 1 1 * * * * *",
                                    "--fair-file", str(fair)])
    broken = CliRunner().invoke(app, [*args, "--faces", "3 3 31 1 1 1 1 1 1 * * * * *",
                                      "--fair-file", str(fair)])
    assert "本期承诺：守（" in kept.output and "本期承诺：破（" in broken.output
    assert kept.exit_code == broken.exit_code               # 破不改退出码


def test_preview_set_reports_the_whole_group_once(tmp_path):
    _packet(tmp_path)
    plan = tmp_path / "plan.json"
    (tmp_path / "fair.json").write_text(json.dumps(_FAIR), "utf-8")
    plan.write_text(json.dumps([
        {"label": "A", "channel": "renjiu", "placed_at": "2026-12-01", "issue": ISSUE,
         "faces": T1, "fair_file": "fair.json"},
        {"label": "B", "channel": "renjiu", "placed_at": "2026-12-01", "issue": ISSUE,
         "faces": "3 3 31 * * * * * 0 3 3 3 3 3", "fair_file": "fair.json"},
    ]), "utf-8")
    out = CliRunner().invoke(app, ["betslip", "preview-set", "--plan", str(plan),
                                   "--data-dir", str(tmp_path)])
    assert out.output.count("本期承诺：") == 1
    assert "本期承诺：破（" in out.output
    assert "场 1 单3（B 档 不许可（1/5））在 A、B 上" in out.output
