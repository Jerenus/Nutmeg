# ruff: noqa: E501
"""复盘 §5「终审逐步」表（2026-12-19）：T1–T7 每步的可核对口径。"""
import json

from nutmeg.decision import final_retro
from tests.decision.test_final_review import _covered, _final, _rows

#            1  2  3  4  5  6  7  8  9  10 11 12 13 14
RESULTS = "3 1 0 3 3 3 1 3 0 3 3 3 3 3"


def _setup(tmp_path, final, *, results=RESULTS):
    rows = _rows()
    z = tmp_path / "zucai"
    z.mkdir()
    (z / "26187-packet.json").write_text(json.dumps({"rows": rows, "final": final,
                                                      "main_shape": {"faces": {str(n): "3" for n in range(1, 10)}}},
                                                     ensure_ascii=False), "utf-8")
    (z / "official-results.json").write_text(json.dumps({"26187": results}), "utf-8")
    (z / "26187-draft.json").write_text(json.dumps({"candidates": [
        {"label": "初稿", "channel": "renjiu", "faces": {str(n): "31" for n in range(1, 10)}},
        {"label": "初稿", "channel": "shengfucai", "faces": {str(n): "310" for n in range(1, 15)}}]}), "utf-8")
    (z / "26187-closing-odds.json").write_text(json.dumps({"3": {"sharp": {"fair_probability": {"home": 0.55, "draw": 0.27, "away": 0.18}}}}), "utf-8")
    return z, rows


def test_without_official_results_it_says_wait(tmp_path):
    rows = _rows()
    z, _ = _setup(tmp_path, _covered(_final(rows), rows), results="3 1")
    assert "官方开奖未出" in final_retro.steps(z, "26187")[0]


def test_steps_judge_each_reading_by_its_own_rule(tmp_path):
    rows = _rows()
    final = _covered(_final(rows), rows)
    final["t1"][2]["catch"] = "不能"                       # 场 3：抓不住 → 规则翻车面平；开客 → 原面对、规则面错
    final["t1"][0]["direct"] = "3"
    final["t4"][2] |= {"story": True, "verdict": "故事未进价"}   # 收盘热门 55 < 终审时 60 → 往故事走
    final["conflicts"].append({"key": "x:1", "kind": "x", "no": "2", "a": "单", "a_basis": "p", "b": "补平", "b_basis": "q",
                               "lean": "a", "impact": "改一格", "source": "反方", "a_face": "3", "b_face": "31"})
    final["rulings"] = {"x:1": {"pick": "b"}}
    z, _ = _setup(tmp_path, final)
    # 场 3 有局面卡：模型热门胜 50、平 20 → 正反 80 最强（盖主客），开客 → 活
    (z / "26187-situ-m3.json").write_text(json.dumps({"fav": "3", "fair_c": {"3": 0.6, "1": 0.25, "0": 0.15},
                                                      "predictions": {"fav_win": {"p": 0.5}, "draw": {"p": 0.2}}}), "utf-8")
    text = "\n".join(final_retro.steps(z, "26187"))
    assert "| 3 | C | 客 | 主平 | ✗ | 主客（正反） | ✓ | 主平 | ✗ |" in text
    assert "场1 直接单 主 开主 ✓" in text
    assert "| 3 | 主 | 客 | 不能（终审） | 客 ✓ | 平 ✗ |" in text
    assert "热门没赢 4 场：原翻车面写对 2、规则翻车面写对 1。" in text      # 场 2/7 开平、3/9 开客
    # T2：场 1 Jun 单 3 开 3 ✓；场 2 规避不判
    assert "| 1 | B | 2/5 | 单 主 | ✓ |" in text
    assert "| 2 | B | 0/5 | 规避 | 不判 |" in text
    # T3：C/D 档 12 场都选 31，场 3、9 开客 → 终审死；价格法排客（15 最小）同样死
    assert "选双 12 场：终审活 10、价格法活 10；本地模型有信号 1 场、活 1。" in text
    assert "「故事未进价」可判 1 场，收盘往故事走 1 场。" in text
    assert "| x:1 | 2 | a | b | 主 | 主平 | 平 | b |" in text
    assert "倾向对 0、Jun 裁决对 1" in text
    assert "| 初稿 D0·任九 | 7/9 | 没中 |" in text and "| 胜负彩初稿 | 14/14 | 中 |" in text
    assert "| 字典主形 | 5/9 | 没中 |" in text


def test_issue_without_final_only_lists_the_shapes(tmp_path):
    z, _ = _setup(tmp_path, None)
    text = "\n".join(final_retro.steps(z, "26187"))
    assert "T1–T5 缺" in text and "**T1" not in text and "| 字典主形 | 5/9 | 没中 |" in text
