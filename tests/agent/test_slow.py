"""慢路径开关：缺文件＝关闭；开要 Jun 签过的、`slow propose` 起草且与这次配置逐字对应的提案；
关随时可以。"""
from datetime import datetime

import pytest

from nutmeg.agent import slow
from nutmeg.decision import proposals
from nutmeg.decision.bj_time import BJ

NOW = datetime(2026, 11, 30, 9, 0, tzinfo=BJ)


def test_missing_file_means_off(tmp_path):
    assert slow.mode(tmp_path) == "off" and not slow.enabled(tmp_path)
    assert not slow.enabled(tmp_path, "human")
    assert not (tmp_path / "agent").exists()                          # 读开关不建目录


def test_enable_needs_the_matching_proposal_jun_signed(tmp_path):
    with pytest.raises(PermissionError, match="签"):
        slow.enable(tmp_path, proposal="P-nothere", now=NOW)
    pid = slow.propose(tmp_path, classes=("human", "news"), now=NOW)
    row = next(r for r in proposals.load(tmp_path) if r["id"] == pid)
    assert row["ref"] == "agent.slow:on:human,news:watchdog" and row["default"] == "stale"
    assert row["source"] == slow.REF_PREFIX
    with pytest.raises(PermissionError, match="签"):
        slow.enable(tmp_path, proposal=pid, now=NOW)                   # 待签不算
    proposals.answer(tmp_path, pid, "stale", by="default")
    with pytest.raises(PermissionError, match="签"):
        slow.enable(tmp_path, proposal=pid, now=NOW)                   # 到期落账不算
    proposals.answer(tmp_path, pid, "sign", by="session")
    with pytest.raises(PermissionError, match="签"):
        slow.enable(tmp_path, proposal=pid, now=NOW)                   # 不是 Jun 记的签不算
    proposals.answer(tmp_path, pid, "sign")                            # 测试里模拟 Jun 本人签
    other = proposals.propose(tmp_path, title="无关的提案", source="session")
    proposals.answer(tmp_path, other, "sign")
    with pytest.raises(PermissionError, match="签"):
        slow.enable(tmp_path, proposal=other, now=NOW)                 # 别的签过的提案不能拿来开
    with pytest.raises(PermissionError, match="签"):
        slow.enable(tmp_path, proposal=pid, classes=("human", "news", "dispatch"), now=NOW)
    with pytest.raises(PermissionError, match="签"):
        slow.enable(tmp_path, proposal=pid, classes=("human",), now=NOW)   # 缩小也要新提案
    with pytest.raises(PermissionError, match="签"):
        slow.enable(tmp_path, proposal=pid, classes=("human", "news"), shadow=(), now=NOW)
    with pytest.raises(PermissionError, match="签"):
        slow.enable(tmp_path, proposal=pid, mode="rules", classes=("human", "news"), now=NOW)
    doc = slow.enable(tmp_path, proposal=pid, classes=("human", "news"), now=NOW)
    assert doc["mode"] == "on" and slow.enabled(tmp_path, "human")
    assert not slow.enabled(tmp_path, "dispatch") and slow.shadow(tmp_path, "watchdog")
    slow.disable(tmp_path, now=NOW)
    assert slow.mode(tmp_path) == "off" and slow.state(tmp_path)["proposal"] == pid


def test_a_forged_proposal_with_the_right_ref_but_another_source_cannot_enable(tmp_path):
    ref = slow.proposal_ref("on", ("human", "news"), ("watchdog",))
    forged = proposals.propose(tmp_path, title="开慢路径", ref=ref, source="session")
    proposals.answer(tmp_path, forged, "sign")
    with pytest.raises(PermissionError, match="签"):
        slow.enable(tmp_path, proposal=forged, now=NOW)


def test_bad_mode_or_class_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="分类"):
        slow.propose(tmp_path, classes=("human", "betting"), now=NOW)
    with pytest.raises(ValueError, match="分类"):
        slow.propose(tmp_path, classes=(), now=NOW)
    pid = slow.propose(tmp_path, now=NOW)
    proposals.answer(tmp_path, pid, "sign")
    with pytest.raises(ValueError, match="mode"):
        slow.enable(tmp_path, proposal=pid, mode="yolo", now=NOW)
    with pytest.raises(ValueError, match="分类"):
        slow.enable(tmp_path, proposal=pid, classes=("human", "betting"), now=NOW)


def test_garbage_file_reads_as_off(tmp_path):
    (tmp_path / "agent").mkdir()
    (tmp_path / "agent" / "slow.json").write_text("{not json", encoding="utf-8")
    assert slow.mode(tmp_path) == "off"
    (tmp_path / "agent" / "slow.json").write_text('{"mode": "yolo", "classes": ["human"]}',
                                                  encoding="utf-8")
    assert slow.mode(tmp_path) == "off" and not slow.enabled(tmp_path, "human")
