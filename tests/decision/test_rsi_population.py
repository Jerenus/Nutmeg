import json
from pathlib import Path

import pytest

from nutmeg.decision.rsi_population import matches_for_population

# 夹具＝生产 09-19 / 09-20 竞彩板与 26130 / 26131 对号表的裁剪副本（只留身份字段；
# 2026-11-19：测试不再读生产数据目录）
DATA_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "rsi_population"


def test_both_uses_explicit_channel_map_for_recorded_26131_board():
    day = "2026-09-20"
    issue = "26131"
    jczq = matches_for_population("jczq", day=day, issue=issue, data_dir=DATA_DIR)
    zucai = matches_for_population("zucai", day=day, issue=issue, data_dir=DATA_DIR)
    both = matches_for_population("both", day=day, issue=issue, data_dir=DATA_DIR)

    assert len(jczq) == 30
    assert len(zucai) == 14
    assert len(both) == 30
    assert sum(row["source"] == "both" for row in both) == 14
    assert not any(row.get("unmapped") for row in both)


def test_both_respects_existing_explicit_26130_channel_map():
    day = "2026-09-19"
    issue = "26130"
    jczq = matches_for_population("jczq", day=day, issue=issue, data_dir=DATA_DIR)
    both = matches_for_population("both", day=day, issue=issue, data_dir=DATA_DIR)

    assert len(both) == len(jczq)
    assert sum(row["source"] == "both" for row in both) == 14
    assert not any(row.get("unmapped") for row in both)


def test_both_marks_shared_match_once(tmp_path):
    day = "2026-09-20"
    day_dir = tmp_path / "jczq" / "daily" / day
    zucai_dir = tmp_path / "zucai"
    day_dir.mkdir(parents=True)
    zucai_dir.mkdir()
    day_dir.joinpath("jczq-legs-base.json").write_text(
        json.dumps(
            {
                "legs": {
                    "周日001": {"match_id": "shared", "code": "ignored"},
                    "周日002": {"match_id": "jczq-only"},
                }
            }
        ),
        encoding="utf-8",
    )
    zucai_dir.joinpath("26131-store-ids.json").write_text(
        json.dumps(
            {
                "1": {"match_id": "shared", "match_no": 1},
                "2": {"match_id": "zucai-only", "match_no": 2},
            }
        ),
        encoding="utf-8",
    )
    zucai_dir.joinpath("26131-channel-map.json").write_text(
        json.dumps({"shared": 1}), encoding="utf-8"
    )

    result = matches_for_population(
        "both", day=day, issue="26131", data_dir=tmp_path
    )

    assert all(
        set(row) == {
            "match_id",
            "code",
            "match_no",
            "canonical_id",
            "source",
            "unmapped",
        }
        for row in result
    )
    assert result == [
        {
            "match_id": "shared",
            "code": "周日001",
            "match_no": 1,
            "canonical_id": None,
            "source": "both",
            "unmapped": False,
        },
        {
            "match_id": "jczq-only",
            "code": "周日002",
            "match_no": None,
            "canonical_id": None,
            "source": "jczq",
            "unmapped": False,
        },
        {
            "match_id": "zucai-only",
            "code": None,
            "match_no": 2,
            "canonical_id": None,
            "source": "zucai",
            "unmapped": True,
        },
    ]


def test_both_without_an_issue_degrades_to_jczq():
    assert matches_for_population(
        "both", day="2026-09-20", issue=None, data_dir=DATA_DIR
    ) == matches_for_population(
        "jczq", day="2026-09-20", issue=None, data_dir=DATA_DIR
    )


def test_historical_replay_root_has_no_prospective_match_population(tmp_path):
    day = "2026-09-19"
    day_dir = tmp_path / "jczq" / "daily" / day
    day_dir.mkdir(parents=True)
    day_dir.joinpath("jczq-legs-base.json").write_text(
        json.dumps({"legs": {"周六001": {"match_id": "replay-match"}}}),
        encoding="utf-8",
    )
    tmp_path.joinpath(f"replay-input-manifest-{day}.json").write_text(
        "{}", encoding="utf-8"
    )

    assert matches_for_population(
        "jczq", day=day, issue=None, data_dir=tmp_path
    ) == []
    assert matches_for_population(
        "both", day=day, issue=None, data_dir=tmp_path
    ) == []


def test_unknown_population_is_rejected():
    with pytest.raises(ValueError, match="population"):
        matches_for_population(
            "unknown", day="2026-09-20", issue=None, data_dir=DATA_DIR
        )


def test_both_falls_back_to_the_prep_auto_channel_map(tmp_path):
    """26132/26133 没有人工对号表，F9 并集把同一场算了两次（2026-09-26 39 场里 7 场重复）。"""
    day = "2026-09-26"
    day_dir = tmp_path / "jczq" / "daily" / day
    zucai_dir = tmp_path / "zucai"
    day_dir.mkdir(parents=True)
    zucai_dir.mkdir()
    day_dir.joinpath("jczq-legs-base.json").write_text(json.dumps(
        {"legs": {"周六008": {"match_id": "jczq-008"}}}), encoding="utf-8")
    zucai_dir.joinpath("26133-store-ids.json").write_text(json.dumps(
        {"2": {"match_id": "zucai-2", "match_no": 2}}), encoding="utf-8")
    zucai_dir.joinpath("26133-channel-map.auto.json").write_text(
        json.dumps({"jczq-008": 2}), encoding="utf-8")

    result = matches_for_population("both", day=day, issue="26133", data_dir=tmp_path)

    assert [(row["match_id"], row["match_no"], row["source"]) for row in result] == [
        ("jczq-008", 2, "both")]


def test_both_still_lists_zucai_matches_when_the_jczq_board_is_missing(tmp_path):
    """2026-09-28：08:00 体彩 WAF 降级没有竞彩板，rsi schedule 读板 FileNotFoundError，
    连带足彩 26134 的 R1 义务一条都排不上。"""
    zucai_dir = tmp_path / "zucai"
    zucai_dir.mkdir()
    (zucai_dir / "26134-store-ids.json").write_text(json.dumps({
        "1": {"match_no": 1, "match_id": "z-1", "canonical_id": "M-1"}}), encoding="utf-8")
    both = matches_for_population("both", day="2026-09-28", issue="26134", data_dir=tmp_path)
    assert [row["match_id"] for row in both] == ["z-1"]
    assert matches_for_population("jczq", day="2026-09-28", issue=None, data_dir=tmp_path) == []
