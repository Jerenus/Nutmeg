"""总台 desk.js 的自动刷新（W3，2026-11-20）：页面开着时定期重取 `/api/agent` 并原地更新。

行为在 node 里用最小的假 DOM 演练（`tests/js/desk_harness.js`）；没有 node 的机器跳过。
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DESK_JS = ROOT / "nutmeg/interfaces/web/static/decision/desk.js"
HARNESS = ROOT / "tests/js/desk_harness.js"


def test_desk_js_never_builds_html_from_text():
    code = re.sub(r"//[^\n]*", "", DESK_JS.read_text(encoding="utf-8"))
    for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
        assert banned not in code


@pytest.fixture(scope="module")
def steps():
    node = shutil.which("node")
    if node is None:
        pytest.skip("这台机器没有 node")
    done = subprocess.run([node, str(HARNESS), str(DESK_JS)], capture_output=True, text=True,
                          timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    return {row["step"]: row for row in map(json.loads, done.stdout.splitlines())}


def test_first_load_shows_when_it_was_read_and_schedules_one_refresh(steps):
    row = steps["loaded"]
    assert row["cards"] == 2 and "Jun：出票或登记不买" in row["waiting"]
    assert "更新于 15:00" in row["fresh"] and "刷新失败" not in row["fresh"]
    assert "路由没装载或没在跑" in row["router"] and "派发了也不会开工" in row["router"]
    (ms,) = row["timers"]
    assert 30_000 <= ms <= 60_000 and f"每 {ms // 1000} 秒" in row["fresh"]


def test_refresh_updates_in_place_and_keeps_what_the_reader_was_doing(steps):
    """输入框里正在打的字、展开着的派发预览不能被刷新冲掉；变了的卡照新的画。"""
    before, row = steps["previewed"], steps["refreshed"]
    assert before["panel_hidden"] is False and before["panel_children"] >= 3
    assert row["agent_fetches"] == before["agent_fetches"] + 1
    assert row["cards"] == 3 and "卡在：核验" in row["first_card"]
    assert "卡在：研究" not in row["first_card"]
    assert row["same_box"] and row["panel_in_box"] and row["panel_kept"]
    assert row["panel_hidden"] is False and row["typed"] == "打到一半"
    assert "更新于 15:01" in row["fresh"] and len(row["timers"]) == 1


def test_a_failed_refresh_says_so_and_keeps_the_page(steps):
    row = steps["failed"]
    assert "上次更新 15:01" in row["fresh"] and "刷新失败" in row["fresh"]
    assert "agent-error" in row["fresh_class"]
    assert row["cards"] == 3 and "Jun：出票或登记不买" in row["waiting"] and row["panel_in_box"]
    assert row["typed"] == "打到一半" and len(row["timers"]) == 1          # 下一轮照常再试


def test_hidden_page_stops_polling_and_coming_back_fetches_at_once(steps):
    hidden, back = steps["hidden"], steps["visible"]
    assert hidden["timers"] == [] and hidden["agent_fetches"] == steps["failed"]["agent_fetches"]
    assert back["agent_fetches"] == hidden["agent_fetches"] + 1
    assert "更新于 15:09" in back["fresh"] and "agent-error" not in back["fresh_class"]
    assert back["cards"] == 2 and back["panel_in_box"] and len(back["timers"]) == 1
