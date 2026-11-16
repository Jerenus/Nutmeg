"""起草员草稿的转正与盲测指标（S5.1）。

`promote` 只由人（或会话在 Jun 要求时）跑，永远不进路由白名单：原子创建（O_EXCL），live 文件
任一已存在即拒（会话的包永不被覆盖）；输入已变即拒（过期草稿）；shadow 草稿停售前不许转正（盲测）。
`draft_stats` 停售后才算：逐格一致率（带 Wilson 区间）+ 按赛果的「人改对 / 人改错」。
改动量单看不算质量——人会锚定草稿；验收只读 shadow 期（无锚定）的盲测差异。
"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime
from pathlib import Path

from nutmeg.agent.workers.packet_drafter import drafts_dir, input_changed, runs
from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.files import read_json

FIELDS = ("tier", "k", "default", "sfc_default")
OPTIONAL = ("counter-matrix.md", "structure-align.md", "dead-align.md")
ON_TIME_HOURS = 6.0               # 路线图 S5.1 验收：截止前 6 小时初稿就位


class PromoteRefused(ValueError):
    pass


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def _run(data_dir, issue: str, run_id: str) -> dict:
    found = next((m for m in runs(data_dir, issue) if m["run_id"] == run_id), None)
    if found is None:
        raise PromoteRefused(f"没有草稿 {run_id}")
    if found.get("status") != "ready":
        raise PromoteRefused(f"草稿 {run_id} 状态 {found.get('status')}，不能转正")
    return found


def _create(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def promote(data_dir, issue: str, run_id: str, *, now: datetime) -> dict:
    """草稿 → live 包。先查（盲测期、过期、已有 live），再原子创建；任一步不过整体不写。"""
    zdir = Path(data_dir) / "zucai"
    for name in (f"{issue}-packet.json", f"{issue}-packet.md"):
        if (zdir / name).exists():
            raise PromoteRefused(f"live 包已存在（{name}）：会话在出包，先 diff 再手并")
    manifest = _run(data_dir, issue, run_id)
    deadline = parse_bj(manifest.get("deadline"))
    if manifest.get("mode") == "shadow" and deadline is not None and now < deadline:
        raise PromoteRefused("shadow 草稿停售前不许转正（盲测期；要用就改 live 再起草）")
    if input_changed(manifest):
        raise PromoteRefused("输入已变（研究/核验/override/腿表），草稿已过期：重跑起草或会话手出")
    run_dir = Path(manifest["dir"])
    doc = json.loads((run_dir / f"{issue}-packet.json").read_text(encoding="utf-8"))
    stamp = now.isoformat(timespec="seconds")
    doc["promoted_at"] = stamp
    captured = parse_bj(manifest.get("captured_at"))
    hours = (now - captured).total_seconds() / 3600 if captured else float("nan")
    md = (run_dir / f"{issue}-packet.md").read_text(encoding="utf-8").replace(
        "（售日复核前请重跑 §0 命令）",
        f"（转正于 {stamp}，§0 已过 {hours:.1f} 小时；售日复核前请重跑 §0 命令）", 1)
    created: list[Path] = []
    try:
        for name, data in ((f"{issue}-packet.json",
                            json.dumps(doc, ensure_ascii=False, indent=1).encode()),
                           (f"{issue}-packet.md", md.encode())):
            _create(zdir / name, data)
            created.append(zdir / name)
    except FileExistsError as exc:
        for path in created:
            path.unlink()
        raise PromoteRefused(f"live 包已存在（{Path(exc.filename).name}）：会话在出包，"
                             "先 diff 再手并") from exc
    copied = [p.name for p in created]
    for suffix in OPTIONAL:
        src, dst = run_dir / f"{issue}-{suffix}", zdir / f"{issue}-{suffix}"
        if src.exists():
            try:
                _create(dst, src.read_bytes())
                copied.append(dst.name)
            except FileExistsError:
                pass
    (run_dir / "promoted.json").write_text(json.dumps({"at": stamp, "copied": copied},
                                                      ensure_ascii=False), encoding="utf-8")
    return {"run_id": run_id, "copied": copied}


def _alive(face: str | None, opened: str) -> bool | None:
    if not face or face == "丢" or opened not in "310":
        return None
    return opened in face


def draft_stats(data_dir, issue: str, *, now: datetime) -> dict:
    """停售后：最后一份停售前就位的草稿 vs live 包，逐格一致率与按赛果的改动对错。"""
    zdir = Path(data_dir) / "zucai"
    issue_doc = read_json(zdir / f"{issue}-issue.json", {}) or {}
    deadline = parse_bj(issue_doc.get("sale_deadline"))
    if deadline is None or now < deadline:
        raise PromoteRefused("停售后才能算（盲测）")
    ready = [m for m in runs(data_dir, issue) if m.get("status") == "ready"
             and parse_bj(m.get("ready_at")) is not None and parse_bj(m["ready_at"]) < deadline]
    if not ready:
        raise PromoteRefused("停售前没有就位的草稿")
    manifest = ready[-1]
    draft = json.loads((Path(manifest["dir"]) / f"{issue}-packet.json").read_text("utf-8"))
    final = read_json(zdir / f"{issue}-packet.json", None)
    if not isinstance(final, dict):
        raise PromoteRefused("没有 live 包可比")
    blind = (manifest.get("mode") == "shadow" and not manifest.get("revealed")
             and final.get("drafted_by") != "packet-drafter")
    a = {r["no"]: r for r in draft["rows"]}
    b = {r["no"]: r for r in final.get("rows") or []}
    total = changed = 0
    for no in sorted(set(a) & set(b), key=int):
        for key in FIELDS:
            total += 1
            changed += a[no].get(key) != b[no].get(key)
    fa = (draft.get("main_shape") or {}).get("faces") or {}
    fb = (final.get("main_shape") or {}).get("faces") or {}
    for no in sorted(set(fa) | set(fb), key=int):
        total += 1
        changed += fa.get(no) != fb.get(no)
    # official-results.json 的赛果串带空格（`zucai_official`：「3 1 0 …」），去掉空白再按位取
    opened = "".join(str((read_json(zdir / "official-results.json", {}) or {})
                         .get(str(issue)) or "").split())
    outcome = {"draft_alive": 0, "final_alive": 0, "human_fixed": 0, "human_broke": 0,
               "scored": 0}
    if len(opened) == 14:
        for no in sorted(set(a) & set(b), key=int):
            da = _alive(a[no].get("default"), opened[int(no) - 1])
            fb_ = _alive(b[no].get("default"), opened[int(no) - 1])
            if da is None or fb_ is None:
                continue
            outcome["scored"] += 1
            outcome["draft_alive"] += da
            outcome["final_alive"] += fb_
            outcome["human_fixed"] += (not da) and fb_
            outcome["human_broke"] += da and not fb_
    agree = total - changed
    lead = (deadline - parse_bj(manifest["ready_at"])).total_seconds() / 3600
    out = {"issue": str(issue), "run_id": manifest["run_id"], "mode": manifest.get("mode"),
           "lead_hours": round(lead, 2), "on_time": lead >= ON_TIME_HOURS,
           "blind": blind, "final_source": final.get("drafted_by") or "session",
           "cells": {"total": total, "changed": changed,
                     "agree_rate": round(agree / total, 4) if total else None,
                     "ci": list(wilson(agree, total))},
           "outcome": outcome, "computed_at": now.isoformat(timespec="seconds")}
    (drafts_dir(data_dir, issue) / "stats.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out
