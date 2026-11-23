# tests/decision/test_packet_recheck.py
from nutmeg.decision.packet_recheck import recheck, render
from nutmeg.decision.tier_edge import read_tier_of, tier_of


def _store(**fair):
    keys = ("home", "draw", "away")
    return {no: {"fair": dict(zip(keys, v, strict=True))} for no, v in fair.items()}


PACKET = {"rows": [{"no": "1", "tier": "B", "default": "3"},
                   {"no": "2", "tier": "C", "default": "30"},
                   {"no": "3", "tier": "C", "default": "丢", "sfc_default": "31"}],
          "main_shape": {"faces": {"1": "3", "2": "30"}}}


def test_tier_lines():
    assert [tier_of(x / 100) for x in (80, 79.9, 65, 57, 45, 44.9)] == [
        "A", "B", "B", "b", "C", "D"]
    # 2026-11-23：档位线此前三处各写一份，恰在线上的场已经算出两个档
    #（0.57×100＝56.99999999999999 在百分数那份里掉进 C；0.67−0.65 的浮点差略大于 2pp）
    assert tier_of(0.57) == tier_of(0.57 * 100 / 100) == "b"
    assert [read_tier_of(p) for p in (0.67, 0.6701, 0.80, 0.821, 0.45, 0.44)] == [
        "b", "B", "B", "A", "D", "D"]


def test_nothing_changed_stays_quiet():
    out = recheck(PACKET, _store(**{"1": (0.70, 0.18, 0.12), "2": (0.47, 0.25, 0.28),
                                    "3": (0.46, 0.29, 0.25)}))
    assert out["changes"] == [] and out["checked"] == 3
    assert "都没变" in render("26199", out)


def test_reports_tier_move_wrong_excluded_face_and_nine_membership():
    """三件事各出一行：场 1 掉档；场 2 的双排的不再是最小面（26159 场 6 的形状）；
    场外的场 3 最大面高过了场内的场 2。"""
    out = recheck(PACKET, _store(**{"1": (0.64, 0.21, 0.15), "2": (0.46, 0.28, 0.26),
                                    "3": (0.50, 0.27, 0.23)}))
    text = "\n".join(out["changes"])
    assert "场 1 档位 B→b" in text
    assert "场 2 双 30 排的是 1" in text and "当前最小面是 0" in text
    assert "九场成员：场外的场 3" in text
    assert render("26199", out).startswith("售日复核 26199：3 处有变")


EDGE_PACKET = {"rows": [{"no": "3", "tier": "C", "edge_down": True, "default": "31"},
                        {"no": "9", "tier": "D", "edge_down": True, "default": "丢",
                         "sfc_default": "30"},
                        {"no": "14", "tier": "b", "edge_down": False, "default": "31"}],
               "main_shape": {"faces": {"3": "31", "14": "31"}}}


def test_edge_read_tier_is_not_reported_as_a_move():
    """26168：包把线上方不到 2pp 的场按下一档读（3 不来梅 58.0 读 C、9 皇社 46.7 读 D），
    复核拿数字档去比读法档，每一档备料都报「3 处有变」，其中只有一处是真的。
    包带 edge_down 字段时按同一读法比：仍在边线带里 → 不算变。"""
    out = recheck(EDGE_PACKET, _store(**{"3": (0.580, 0.222, 0.198), "9": (0.298, 0.234, 0.467),
                                         "14": (0.652, 0.197, 0.152)}))
    assert out["changes"] == []


def test_edge_read_tier_reports_a_real_move_out_of_the_band():
    out = recheck(EDGE_PACKET, _store(**{"3": (0.600, 0.210, 0.190), "9": (0.298, 0.234, 0.467),
                                         "14": (0.652, 0.197, 0.152)}))
    assert out["changes"] == ["场 3 档位 C→b（按边线读法；3/1/0＝60.0/21.0/19.0，最大面 60.0）"]


def test_push_goes_to_the_ledger_under_the_given_data_dir_and_only_when_something_changed(
        tmp_path):
    """2026-11-23：`judgment recheck --notify` 直接调 `notify()`、不给账本，对着沙盒跑时用的是
    生产的通知账，会真的发出去。"""
    from types import SimpleNamespace

    from nutmeg.decision.packet_recheck import push_changes

    calls = []

    def fake(kind, key, fingerprint, text, *, ledger):
        calls.append((kind, key, fingerprint, ledger))
        return SimpleNamespace(status="sent")

    quiet = {"changes": [], "checked": 3}
    assert push_changes(tmp_path, "26168", quiet, notify_fn=fake) is None and calls == []
    moved = recheck(PACKET, _store(**{"1": (0.60, 0.25, 0.15), "2": (0.47, 0.25, 0.28),
                                      "3": (0.46, 0.29, 0.25)}))
    assert moved["changes"]
    assert push_changes(tmp_path, "26168", moved, notify_fn=fake) == "sent"
    assert calls[0][:2] == ("zucai.recheck", "26168")
    assert calls[0][3] == tmp_path / "notifications" / "ledger.jsonl"
