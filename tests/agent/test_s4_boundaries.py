"""S4 模块不碰签字、答复、出票、登记、部署、装载、子进程，也不碰有写副作用的读路径。"""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULES = ("nutmeg/agent/triage.py", "nutmeg/agent/dispatch.py", "nutmeg/agent/budget.py",
           "nutmeg/agent/slow.py")
NAMES = {"betslip", "launchctl", "Popen", "subprocess", "register", "deploy", "amend",
         "set_status", "auth_check"}
ATTRS = {("proposals", "answer"), ("proposals", "terms"), ("proposals", "done"),
         ("proposals", "expire"), ("proposals", "inbox"), ("proposals", "pending_count"),
         ("bridge", "sync")}
FROM_IMPORTS = {"answer", "terms", "done", "expire", "inbox", "pending_count", "sync",
                "set_status", "run_claude", "run_claude_json"}


def offences(path: Path) -> list[str]:
    out = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Name) and node.id in NAMES:
            out.append(f"{node.lineno}:{node.id}")
        elif isinstance(node, ast.Attribute):
            if node.attr in NAMES:
                out.append(f"{node.lineno}:.{node.attr}")
            if isinstance(node.value, ast.Name) and (node.value.id, node.attr) in ATTRS:
                out.append(f"{node.lineno}:{node.value.id}.{node.attr}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if any(w in module for w in ("betslip", "subprocess", "launchctl")):
                out.append(f"{node.lineno}:from {module}")
            if any(a.name in FROM_IMPORTS for a in node.names):
                out.append(f"{node.lineno}:import {[a.name for a in node.names]}")
        elif isinstance(node, ast.Import):
            out += [f"{node.lineno}:import {a.name}" for a in node.names
                    if a.name in ("subprocess",)]
    return out


@pytest.mark.parametrize("rel", MODULES)
def test_s4_modules_hold_no_authority(rel):
    assert offences(ROOT / rel) == []


def test_detector_catches_planted_offences(tmp_path):
    planted = tmp_path / "x.py"
    planted.write_text("import subprocess\nfrom nutmeg.decision import proposals\n"
                       "proposals.answer('P-1', 'sign')\n"
                       "from nutmeg.decision.proposals import inbox\n", encoding="utf-8")
    assert len(offences(planted)) == 3


def test_only_claude_models_runs_claude():
    text = (ROOT / "nutmeg/agent/triage.py").read_text(encoding="utf-8")
    assert "run_claude_checked" in text and '"-p"' not in text and "claude_bin" not in text


def test_the_cli_never_exposes_the_sandbox_bypasses():
    """require_enabled=False / check_mode=False 只给 Task 14 沙盒演练用：
    命令行、路由、网页都不许带。"""
    for rel in ("nutmeg/interfaces/cli/agent.py", "nutmeg/agent/router.py",
                "nutmeg/agent/rules.py", "nutmeg/interfaces/decision_web_agent.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "require_enabled=False" not in text and "check_mode=False" not in text, rel


def test_the_dispatch_whitelist_is_closed():
    from nutmeg.agent import dispatch, rules

    assert set(dispatch.VERBS) == {"research-run", "refresh", "fact-check"}
    assert {s.rule for s in dispatch.VERBS.values()} <= rules.RULE_NAMES
    assert rules.SLOW == frozenset({("agent", "triage")}) and not rules.SLOW & rules.ALLOWED
