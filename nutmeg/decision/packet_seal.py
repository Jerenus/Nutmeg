"""分析包旁车的停售指纹（Jun 2026-12-24 同意；26190 起）。

实验计数（`retro tally auto`）读的是开奖后磁盘上的 `<期>-packet.json`，此前没有办法知道它停售后
被改过没有。停售后第一次巡检（`zucai-lineup-watch`，每 15 分钟一次）把旁车逐格做成指纹，写进
`<期>-packet-seal.json`，只写一次。计数前拿现在的旁车与它比对：对不上只提醒、写明哪一格不同，
**不改数、不拦计数**。

- 停售后旁车只补 `results`（赛果），所以这一格不进指纹。
- 26189 及以前没有指纹：计数照旧，只标「无指纹」，也不事后补（事后补的证明不了停售时的样子）。
- 指纹是「第一次巡检时的旁车」，不是「停售那一刻的旁车」：迟到多久、旁车的修改时间是不是已经晚于
  停售，都写在指纹里，比对时照实说。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from nutmeg.decision.bj_time import BJ, parse_bj
from nutmeg.decision.draft_d0 import _link_exclusive
from nutmeg.decision.files import read_json

SEAL_FROM = 26190
FILL_LATER = ("results",)            # 停售后允许补的格（顶层键）
SHOW_MAX = 12                        # 提醒里最多列几格，其余只报个数
_ROW_KEYS = ("no", "key", "id")      # 列表里的行用这几个字段认，插一行不会让后面全算不同


def seal_path(zucai_dir: Path, issue: str) -> Path:
    return Path(zucai_dir) / f"{issue}-packet-seal.json"


def _digest(value: object) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _row_label(item: object, index: int, seen: dict[str, int]) -> str:
    label = str(index)
    if isinstance(item, dict):
        key = next((k for k in _ROW_KEYS if item.get(k) not in (None, "")), None)
        if key:
            label = f"{key}={item[key]}"
    seen[label] = seen.get(label, 0) + 1
    return label if seen[label] == 1 else f"{label}#{seen[label]}"


def leaves(value: object, path: str = "") -> dict[str, str]:
    """{格的路径: 指纹}，如 `rows[no=3].default`、`final.t2[no=4].note`；空字典、空列表也算一格。"""
    if isinstance(value, dict) and value:
        out: dict[str, str] = {}
        for key, sub in value.items():
            if not path and key in FILL_LATER:
                continue
            out |= leaves(sub, f"{path}.{key}" if path else str(key))
        return out
    if isinstance(value, list) and value:
        out, seen = {}, {}
        for index, sub in enumerate(value):
            out |= leaves(sub, f"{path}[{_row_label(sub, index, seen)}]")
        return out
    return {path: _digest(value)}


def seal(zucai_dir: Path, issue: str, *, now: datetime) -> str | None:
    """停售后第一次调用时写指纹 → 提示行；没到时候、已经写过、没有旁车、旧期 → None。"""
    zdir = Path(zucai_dir)
    path = seal_path(zdir, issue)
    if not str(issue).isdigit() or int(issue) < SEAL_FROM or path.exists():
        return None
    deadline = parse_bj((read_json(zdir / f"{issue}-issue.json", {}) or {}).get("sale_deadline"))
    side = zdir / f"{issue}-packet.json"
    if deadline is None or now < deadline or not side.exists():
        return None
    changed_at = datetime.fromtimestamp(side.stat().st_mtime, BJ)
    packet = json.loads(side.read_text(encoding="utf-8"))
    doc = {"issue": str(issue), "sealed_at": now.isoformat(timespec="seconds"),
           "sale_deadline": deadline.isoformat(timespec="seconds"),
           "late_minutes": int((now - deadline).total_seconds() // 60),
           "packet_changed_at": changed_at.isoformat(timespec="seconds"),
           "changed_after_deadline": changed_at > deadline,
           "excluded": list(FILL_LATER), "leaves": leaves(packet)}
    if not _link_exclusive(path, json.dumps(doc, ensure_ascii=False, indent=1)):
        return None
    note = "；旁车在停售之后、留指纹之前已被改过" if doc["changed_after_deadline"] else ""
    return (f"{issue} 旁车指纹已留：{len(doc['leaves'])} 格，停售后 {doc['late_minutes']} 分钟"
            f"{note} → {path.name}")


def compare(zucai_dir: Path, issue: str) -> dict:
    """现在的旁车对停售指纹 → {state: none / same / changed, changed, added, removed, seal}。"""
    zdir = Path(zucai_dir)
    doc = read_json(seal_path(zdir, issue), None)
    if not isinstance(doc, dict) or not isinstance(doc.get("leaves"), dict):
        return {"state": "none", "changed": [], "added": [], "removed": [], "seal": None}
    was, now = doc["leaves"], leaves(read_json(zdir / f"{issue}-packet.json", {}) or {})
    got = {"changed": sorted(k for k in was if k in now and was[k] != now[k]),
           "added": sorted(k for k in now if k not in was),
           "removed": sorted(k for k in was if k not in now)}
    return {"state": "changed" if any(got.values()) else "same", **got, "seal": doc}


def check_lines(zucai_dir: Path, issue: str) -> list[str]:
    """计数前打印的提醒；只读，不影响计数。"""
    got = compare(zucai_dir, issue)
    if got["state"] == "none":
        return [f"旁车指纹：{issue} 无指纹（{SEAL_FROM} 起才在停售时留），计数照现在的旁车走。"]
    doc = got["seal"]
    tail = ("；留指纹前旁车在停售后已被改过，这份指纹证明不了停售时的样子"
            if doc.get("changed_after_deadline") else "")
    head = f"旁车指纹：{issue} 停售后 {doc.get('late_minutes')} 分钟留（{doc.get('sealed_at')}）"
    if got["state"] == "same":
        return [f"{head}，与现在的旁车一致{tail}。"]
    out = [f"⚠️ {head}，与现在的旁车对不上——计数照现在的旁车走、没有改数，请先查清再用{tail}："]
    for key, word in (("changed", "改了"), ("added", "多了"), ("removed", "少了")):
        if got[key]:
            more = f" 等 {len(got[key])} 格" if len(got[key]) > SHOW_MAX else ""
            out.append(f"   {word} {len(got[key])} 格：{'、'.join(got[key][:SHOW_MAX])}{more}")
    return out
