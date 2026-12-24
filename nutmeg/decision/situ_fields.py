"""研究的三样新提问 `situation_notes`（2026-12-24 Jun 同意；26189 停售后上线）。

旧标记里拆不开的三条——更衣室动荡、弱方路线真实、两头不稳——靠这一格分清：每队帅位状态与有无公开
冲突、弱方那条路通向赢球还是只够拖平、每队进攻端与防守端各缺谁。只给局面卡显示用：旧旗、旧字段的
定义与挂旗标准一字不动，不进训练、不进样本表、不进研究正文（F30 读正文六节）。
没填、填错的一律记 `MISSING`，不挡入库、不猜。
"""
from __future__ import annotations

KEY = "situation_notes"
MISSING = "缺"
SIDES = ("home", "away")
BENCH = ("stable", "pressure", "new", "caretaker")
CONFLICT = ("yes", "no")
LEADS = ("win", "draw")
ENDS = ("attack", "defence")

CONTRACT_ZH = """
**situation_notes（2026-12-24，只加记录）**：顶层再加一个键，只供页面显示。它不改变上面任何字段的
定义，也不影响挂不挂旗、strength 和 hole_location 怎么填；内容不要另写进 summary 或各段正文。
"situation_notes": {
  "home": {"bench": "stable|pressure|new|caretaker|not_found", "conflict": "yes|no|not_found",
           "basis": str, "missing_attack": [str]|"not_found", "missing_defence": [str]|"not_found"},
  "away": {同 home},
  "underdog_path_leads_to": "win|draw|not_found"}
- bench（主帅）：stable 位子稳；pressure 还在任，但被公开质疑、限期或传下课；new 近 14 天内换了正式
  主帅；caretaker 现在是临时主帅带队。
- conflict：有没有报道说球员、教练、管理层之间公开冲突，或欠薪、罢训。只有帅位压力或只是换帅，
  写 no。
- basis：bench 不是 stable 或 conflict 是 yes 时，写一句依据（≤60 字）；否则写空串。
- missing_attack / missing_defence：确认缺阵的主力，逐个写人名。进攻端＝中锋、射手、前腰或组织核；
  防守端＝后腰、中卫、门将。存疑的、不是主力的不写；查过没有就写 []。
- underdog_path_leads_to：上面 underdog_path 写的那条路，主要通向弱方赢球（win）还是只够拖平
  （draw）；没有路或判不了写 not_found。
查不到写 "not_found"，不要猜，也不用为这一格多搜。
""".strip()

CONTRACT_EN = """
**situation_notes (2026-12-24; a record only)**: one more top-level key, used for page display only.
It changes no definition above and does not affect whether a flag is raised or how strength and
hole_location are filled in; do not repeat its content in summary or the other prose fields.
"situation_notes": {
  "home": {"bench": "stable|pressure|new|caretaker|not_found", "conflict": "yes|no|not_found",
           "basis": str, "missing_attack": [str]|"not_found", "missing_defence": [str]|"not_found"},
  "away": {same as home},
  "underdog_path_leads_to": "win|draw|not_found"}
- bench (head coach): stable = secure; pressure = still in charge but publicly questioned, given a
  deadline or reported close to the sack; new = a permanent head coach appointed within the last 14
  days; caretaker = currently led by an interim coach.
- conflict: are there reports of an open conflict among players, coaches and management, or of
  unpaid wages or a training strike? Pressure on the coach alone, or a change of coach alone, is no.
- basis: when bench is not stable or conflict is yes, one sentence of grounds (≤30 words);
  otherwise an empty string.
- missing_attack / missing_defence: first-choice players confirmed out, by name. Attacking end =
  centre-forward, goalscorer, attacking midfielder or main playmaker; defensive end = holding
  midfielder, centre-back, goalkeeper. Leave out doubtful and non-first-choice players; checked and
  nobody is missing → [].
- underdog_path_leads_to: does the route written in underdog_path above mainly lead to the underdog
  winning (win) or only to holding a draw (draw)? No route, or cannot tell → not_found.
Write "not_found" for anything you cannot find; do not guess, and do not search more just for this.
""".strip()


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def _pick(x, allowed: tuple) -> str:
    got = x.strip().lower() if isinstance(x, str) else None
    return got if got in allowed else MISSING


def _names(x) -> list[str] | str:
    if not isinstance(x, list):
        return MISSING
    got = [" ".join(n.split()) for n in x if isinstance(n, str) and n.strip()]
    return MISSING if x and not got else got


def read(research: dict | None) -> dict:
    """研究原件 → 归一后的三样；没有这一格（旧研究）时每一格都是「缺」。"""
    raw = _dict(_dict(research).get(KEY))
    out: dict = {}
    for side in SIDES:
        got = _dict(raw.get(side))
        basis = got.get("basis")
        out[side] = {"bench": _pick(got.get("bench"), BENCH),
                     "conflict": _pick(got.get("conflict"), CONFLICT),
                     "basis": " ".join(basis.split()) if isinstance(basis, str) else "",
                     **{f"missing_{end}": _names(got.get(f"missing_{end}")) for end in ENDS}}
    out["leads_to"] = _pick(raw.get("underdog_path_leads_to"), LEADS)
    return out
