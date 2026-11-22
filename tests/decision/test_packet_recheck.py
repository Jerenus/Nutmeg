# tests/decision/test_packet_recheck.py
from nutmeg.decision.packet_recheck import recheck, render, tier_of


def _store(**fair):
    keys = ("home", "draw", "away")
    return {no: {"fair": dict(zip(keys, v, strict=True))} for no, v in fair.items()}


PACKET = {"rows": [{"no": "1", "tier": "B", "default": "3"},
                   {"no": "2", "tier": "C", "default": "30"},
                   {"no": "3", "tier": "C", "default": "丢", "sfc_default": "31"}],
          "main_shape": {"faces": {"1": "3", "2": "30"}}}


def test_tier_lines():
    assert [tier_of(x) for x in (80, 79.9, 65, 57, 45, 44.9)] == ["A", "B", "B", "b", "C", "D"]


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
