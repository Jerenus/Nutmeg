"""S2 初稿选场的事实来源：`<期>-draft.json` 里任九初稿留了哪九场、丢了哪五场。"""
import json
from pathlib import Path

from nutmeg.decision.draft_selection import draft_kept


def _write(zdir: Path, issue: str, *, built_at: str, deadline: str = "2026-11-22 20:30",
           faces: dict | None = None, label: str = "初稿") -> None:
    zdir.mkdir(parents=True, exist_ok=True)
    nine = faces if faces is not None else {str(n): "3" for n in range(1, 10)}
    (zdir / f"{issue}-draft.json").write_text(json.dumps({
        "issue": issue, "built_at": built_at,
        "candidates": [{"label": "参考·帽内max-P", "channel": "renjiu",
                        "faces": {str(n): "3" for n in range(6, 15)}},
                       {"label": label, "channel": "renjiu", "faces": nine},
                       {"label": "初稿", "channel": "shengfucai",
                        "faces": {str(n): "3" for n in range(1, 15)}}]}), encoding="utf-8")
    (zdir / f"{issue}-issue.json").write_text(
        json.dumps({"issue_id": issue, "sale_deadline": deadline}), encoding="utf-8")


def test_draft_kept_marks_the_nine_renjiu_matches_of_the_draft_and_the_five_it_dropped(tmp_path):
    _write(tmp_path, "26168", built_at="2026-11-22T10:45:11+00:00")      # 北京 18:45，停售 20:30

    kept = draft_kept(tmp_path, "26168")

    assert [n for n in range(1, 15) if kept[n]] == list(range(1, 10))
    assert [n for n in range(1, 15) if not kept[n]] == [10, 11, 12, 13, 14]


def test_a_draft_rebuilt_after_the_sale_deadline_is_not_a_pre_match_selection(tmp_path):
    _write(tmp_path, "26168", built_at="2026-11-22T12:30:00+00:00")      # 北京 20:30，不早于停售

    assert draft_kept(tmp_path, "26168") == {}


def test_missing_files_or_a_draft_that_is_not_nine_matches_give_no_selection(tmp_path):
    assert draft_kept(tmp_path, "26168") == {}
    _write(tmp_path, "26169", built_at="2026-11-22T10:45:11+00:00",
           faces={str(n): "3" for n in range(1, 9)})
    assert draft_kept(tmp_path, "26169") == {}
    _write(tmp_path, "26170", built_at="2026-11-22T10:45:11+00:00", label="刹车档")
    assert draft_kept(tmp_path, "26170") == {}
