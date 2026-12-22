# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""冬歇「不碰段」：按开球时刻判段内、迭代侧剔除、只读一次的闸。

设计：`docs/superpowers/specs/2026-12-22-chain-masked-replay-design.md` §7。登记文件 `holdout-2026-winter.json`。

**挡读的一侧，不挡写的一侧。** 迭代侧（回放、实验脚本、训练调参）读样本之前先过这里；日常运营
（官方结算、每期复盘、已登记实验的计数）不调用本模块。
**现在只有回放（`chain_replay*.py`）接了。** `s1.weekly`、`s1.monthly`、`rsi.loop` 等生产作业没有接，它们照样会读到段内的场。

开球时刻读不出来的一律当段内（宁可少用一场，不放一场进来）。
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Iterable
from datetime import datetime, time
from pathlib import Path

from nutmeg.decision.bj_time import BJ, parse_bj
from nutmeg.decision.files import locked, write_text_atomic

REGISTRY = Path(__file__).with_name("holdout-2026-winter.json")


class HoldoutError(RuntimeError):
    """要读的东西在不碰段里，或者这一段已经读过。"""


def load(path: Path | str = REGISTRY) -> dict:
    """登记文件；没有、写坏、没有起点都报错，不当成「没有不碰段」。"""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise HoldoutError(f"不碰段登记文件读不出来：{Path(path).name}") from err
    start, end = parse_bj(doc.get("start")), parse_bj(doc.get("end"))
    if start is None or (doc.get("end") is not None and (end is None or end <= start)):
        raise HoldoutError("不碰段登记文件的起点或终点不合法")
    return doc


def inside(kickoff, doc: dict | None = None) -> bool:
    """`start ≤ 开球 < end`；终点空着＝没有上界。只有日期的按那天最后一刻对起点、零点对终点（跨界算段内）。"""
    doc = doc or load()
    text = str(kickoff or "").strip()
    first = last = parse_bj(kickoff)
    if first is None:
        return True
    if len(text) == 10:
        last = datetime.combine(first.date(), time.max, BJ)
    end = parse_bj(doc.get("end"))
    return last >= parse_bj(doc["start"]) and (end is None or first < end)


def issue_inside(kickoffs: Iterable, doc: dict | None = None) -> bool:
    """足彩一期：任何一场在段内，整期算段内；一场开球都没有也算。"""
    doc, kicks = doc or load(), list(kickoffs)
    return not kicks or any(inside(k, doc) for k in kicks)


def split(rows: Iterable, kickoff_of: Callable, doc: dict | None = None) -> tuple[list, int]:
    """→ (段外的行, 丢掉几行)。迭代侧读样本用它，并把丢掉几行报出来。"""
    doc, rows = doc or load(), list(rows)
    keep = [r for r in rows if not inside(kickoff_of(r), doc)]
    return keep, len(rows) - len(keep)


def commit_time(commit: str) -> datetime:
    got = subprocess.run(["git", "show", "-s", "--format=%cI", f"{commit}^{{commit}}"], cwd=Path(__file__).parent,
                         capture_output=True, text=True, check=False)
    when = parse_bj(got.stdout.strip()) if got.returncode == 0 else None
    if when is None:
        raise HoldoutError(f"找不到提交 {commit}")
    return when


def claim_read(*, rule_version: str, commit: str, reading: str, now: datetime | None = None,
               path: Path | str = REGISTRY, when_of: Callable[[str], datetime] = commit_time) -> dict:
    """读这一段之前先登记，登记成功才许读；读过一次就永远拒绝。

    `commit`＝要拿这一段检验的规则版本，必须是起点之前提交的：冬歇里改过的版本，改的人已经看过这些赛果。
    （提交时刻可以伪造，这里只防误用。）先写登记再读：读到一半失败也算读过，重读要 Jun 同意。"""
    if not all(str(x or "").strip() for x in (rule_version, commit, reading)):
        raise HoldoutError("规则版本、代码提交、读数定义三样都要写")
    now = now or datetime.now(BJ)
    with locked(path):
        doc = load(path)
        if doc.get("reads") != []:
            raise HoldoutError("这一段已经读过（或读过几次写坏了），拒绝再读")
        if doc.get("end") is None:
            raise HoldoutError("终点还没定（等 Jun 宣布冬歇结束），不许读")
        if now < parse_bj(doc["end"]):
            raise HoldoutError("这一段还没结束，不许读")
        if when_of(commit) >= parse_bj(doc["start"]):
            raise HoldoutError(f"{commit} 是冬歇开始之后提交的，不能拿这一段验")
        doc["reads"] = [{"at": now.isoformat(timespec="seconds"), "rule_version": rule_version,
                         "commit": commit, "reading": reading}]
        write_text_atomic(path, json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    return doc
