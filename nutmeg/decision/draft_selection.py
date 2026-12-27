"""机器初稿的任九选场（S2，2026-11-23 登记；26190 起归 S2b）：`<期>-draft.json` 里初稿留、丢哪几场。

只认停售前落盘的初稿——赛后重建的初稿不是事前选场。唯一的读取处；语料构建把结果写进足彩行的
`draft_kept`，结账适配器只读那一格。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.files import read_json

DRAFT_LABEL = "初稿"


def _before_deadline(built_at: object, deadline: object) -> bool:
    built, closes = parse_bj(built_at), parse_bj(deadline)
    return built is not None and closes is not None and built < closes


def draft_kept(zucai_dir: Path, issue: str) -> dict[int, bool]:
    """{场号: True 留 / False 丢}。缺文件、初稿不早于停售、初稿不是九场 → {}（这期不计）。"""
    zdir = Path(zucai_dir)
    draft = read_json(zdir / f"{issue}-draft.json", {}) or {}
    deadline = (read_json(zdir / f"{issue}-issue.json", {}) or {}).get("sale_deadline")
    if not _before_deadline(draft.get("built_at"), deadline):
        return {}
    for cand in draft.get("candidates") or []:
        faces = cand.get("faces")
        if (cand.get("label") == DRAFT_LABEL and cand.get("channel") == "renjiu"
                and isinstance(faces, dict)):
            nine = {int(no) for no in faces}
            return {n: n in nine for n in range(1, 15)} if len(nine) == 9 else {}
    return {}
