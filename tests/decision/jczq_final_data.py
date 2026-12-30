# ruff: noqa: E501  （测试数据一行一场）
"""竞彩终审几份测试共用的假数据。"""
from nutmeg.decision import jczq_final as jf

DAY = "2027-01-05"
KICK = f"{DAY}T20:00:00+08:00"


def read(**change) -> dict:
    """一场合格的终审回复（不含 code）。"""
    return {"checks": {"P1": "✗", "P2": "✓", "K1": "✗", "K2": "✗", "K3": "✓", "K4": "✓", "why": "近 6 场 0 胜"},
            "win_path": "薄", "win_path_why": "近 6 场 0 胜", "hole_side": "主", "hole_type": "功能：近 6 场 3 场没进球",
            "catch": "不明", "catch_why": "K1 ✗", "consistency": "中性", "consistency_why": "实力接近",
            "alt_final": "平", "alt_why": "弱方进攻弱", "draw_read": {"tier": "不像平", "reason": "没有依据"},
            "combos": {k: {"strength": "中", "sources": ["依据"]} for k in jf.COMBOS},
            "crowd": "分散", "price": "跟", "verdict": "无故事", "collapse_teams": [],
            "face": "31", "face_why": "主队强", "excluded": [{"face": "0", "basis": "路径薄", "specific": True}], "notes": "", **change}


def item(code: str, *, kickoff: str = KICK, fair: dict | None = None, **change) -> dict:
    """打包时冻结用的那一份。"""
    return {"day": DAY, "code": code, "match_id": f"match-{code}", "home": "甲", "away": "乙", "competition": "测试联赛",
            "kickoff": kickoff, "packed_at": f"{DAY}T18:00:00+08:00",
            "price": {"fair": fair or {"home": 0.50, "draw": 0.28, "away": 0.22}, "opening": None, "captured_at": f"{DAY}T17:00:00+08:00", "src": "国际欧赔比例去水"},
            "draw_draft": {"tier": "不像平", "reason": "-"}, "form_missing": [], "inputs": {"research": "aa"}, **change}
