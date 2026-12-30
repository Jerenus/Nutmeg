"""初稿 D0：每期只写一次的原初稿（Jun 2026-12-19「初稿 D0 要一直保留，重跑不得覆盖原初稿文件」）。

`<期>-draft.json` 照旧滚动（输入一变就由日报 / 判决页 / `judgment brief --write` 重建，
看法稿、面板、审票腿文件都读它）；另有一份只写一次的 `<期>-draft-d0.json` / `.md`：

- **哪一版算 D0**：研究齐后第一次落盘的那版——出初稿用的 legs-base 每一场都带研究
  （`legs_researched`）；早于研究齐的纯价格版不算，照旧只写 draft.json。
- **怎么保证不被冲掉**：独占创建（先写临时文件，再 `os.link` 到目标名，目标已存在就放弃），
  所有重建都走 `zucai_draft._write_outputs` → `freeze`，D0 一旦在就一个字不动。
- **谁读 D0**：final-scan / 终审的「初稿 D0 留丢」与骨架冲突、`final-retro` T6/T7、
  前瞻实验 F34（没有就记缺、不退回）、
  分析包 ② 初稿 D0；没有 D0 文件（旧期、研究还没齐）就退回 draft.json。
  滚动最新版的任九初稿与 D0 不同时两版都显示（`versions`）。
- **不动**：`draft_selection.draft_kept`（S2 已登记）、`retro tally auto` 的 `shape.d0`、
  `choice_ledger` 机器默认、gym——它们照旧读 draft.json（停售前最后一版），计数口径改不改等 Jun 定。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from nutmeg.decision.files import read_json

DRAFT_LABEL = "初稿"
RULE = "研究齐后第一次落盘（Jun 2026-12-19）"


def d0_path(zucai_dir: Path, issue: str) -> Path:
    return Path(zucai_dir) / f"{issue}-draft-d0.json"


def d0_md_path(zucai_dir: Path, issue: str) -> Path:
    return Path(zucai_dir) / f"{issue}-draft-d0.md"


def _leg_researched(leg: object) -> bool:
    """这一场的腿是从研究转录的：死门证据来自研究（`face_status.attach_face_status` 的
    basis=researched，或来源是研究文件；没研究时是 default / `market#…`），或带研究表态。"""
    if not isinstance(leg, dict):
        return False
    status = leg.get("face_status")
    if isinstance(status, dict):
        sides = [side for side in status.values() if isinstance(side, dict)]
        if any(side.get("basis") == "researched" or "research" in str(side.get("source") or "")
               for side in sides):
            return True
    return bool(leg.get("research_stance"))


def legs_researched(legs_raw: dict) -> bool:
    """legs-base 的腿（`{场号: 腿}`）每一场都带研究 → True；空表 → False。"""
    return bool(legs_raw) and all(_leg_researched(leg) for leg in legs_raw.values())


def _link_exclusive(path: Path, text: str) -> bool:
    """写到 path，目标已存在就不写 → 写了没有。临时文件 + 硬链接：要么完整出现，要么不出现。"""
    if path.exists():
        return False
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        try:
            os.link(tmp, path)
        except FileExistsError:
            return False
        return True
    finally:
        os.unlink(tmp)


def freeze(zucai_dir: Path, issue: str, doc: dict, md_text: str, *, researched: bool) -> dict:
    """重建初稿时调：D0 还没有且研究齐 → 把这一版写成 D0（json + md）。

    → {"hash": D0 的 hash 或 None, "file": D0 文件名, "same": 这一版与 D0 同 hash,
       "frozen_now": 这次刚写}；同时往 stderr 打一行提示（定版 / 初稿已更新、D0 保留）。"""
    zdir = Path(zucai_dir)
    path = d0_path(zdir, issue)
    frozen_now = False
    if not path.exists() and researched:
        frozen_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        body = {**doc, "d0_of": {"rule": RULE, "hash": doc.get("hash"), "frozen_at": frozen_at}}
        frozen_now = _link_exclusive(path, json.dumps(body, ensure_ascii=False, indent=1))
        if frozen_now:
            md = d0_md_path(zdir, issue)
            md.unlink(missing_ok=True)      # 只会是上次写 json 前中断留下的半份
            _link_exclusive(md, md_text)
    d0 = read_json(path, None) if path.exists() else None
    d0_hash = (d0 or {}).get("hash")
    info = {"hash": d0_hash, "file": path.name, "same": d0_hash == doc.get("hash"),
            "frozen_now": frozen_now}
    if frozen_now:
        print(f"初稿 D0 定版 {d0_hash} → {path.name}（{RULE}；之后的重建不覆盖它）",
              file=sys.stderr)
    elif d0_hash and not info["same"]:
        print(f"初稿已更新 {doc.get('hash')}：D0 {d0_hash} 保留在 {path.name}，不覆盖",
              file=sys.stderr)
    return info


def d0_doc(zucai_dir: Path, issue: str) -> dict | None:
    return read_json(d0_path(zucai_dir, issue), None) or None


def latest_doc(zucai_dir: Path, issue: str) -> dict:
    return read_json(Path(zucai_dir) / f"{issue}-draft.json", {}) or {}


def d0_or_latest(zucai_dir: Path, issue: str) -> tuple[dict, str]:
    """→ (D0 文档, 来源文件名)；没有 D0 文件退回 draft.json。"""
    doc = d0_doc(zucai_dir, issue)
    if doc:
        return doc, d0_path(zucai_dir, issue).name
    return latest_doc(zucai_dir, issue), f"{issue}-draft.json"


def initial(doc: dict | None, channel: str = "renjiu", label: str = DRAFT_LABEL) -> dict | None:
    """文档里某通道「初稿」（或给定标签）的候选；没有 → None。"""
    for cand in (doc or {}).get("candidates") or []:
        if (cand.get("label") == label and cand.get("channel") == channel
                and isinstance(cand.get("faces"), dict)):
            return cand
    return None


def kept_of(doc: dict | None, deadline: object) -> dict[int, bool]:
    """{场号: 留/丢}；口径同 `draft_selection.draft_kept`（停售前落盘、任九初稿九场），
    文档由调用方给。"""
    from nutmeg.decision.draft_selection import _before_deadline

    if not _before_deadline((doc or {}).get("built_at"), deadline):
        return {}
    cand = initial(doc)
    if not cand:
        return {}
    nine = {int(no) for no in cand["faces"]}
    return {n: n in nine for n in range(1, 15)} if len(nine) == 9 else {}


def _deadline(zucai_dir: Path, issue: str) -> object:
    return (read_json(Path(zucai_dir) / f"{issue}-issue.json", {}) or {}).get("sale_deadline")


def d0_kept(zucai_dir: Path, issue: str) -> dict[int, bool]:
    """D0 的任九留丢；没有 D0 文件退回 draft.json（此时与 `draft_selection.draft_kept` 相同）。"""
    return kept_of(d0_or_latest(zucai_dir, issue)[0], _deadline(zucai_dir, issue))


def latest_kept(zucai_dir: Path, issue: str) -> dict[int, bool]:
    return kept_of(latest_doc(zucai_dir, issue), _deadline(zucai_dir, issue))


def versions(zucai_dir: Path, issue: str) -> dict | None:
    """D0 文件在、且滚动最新版的任九初稿（九场或面）与它不同 → 两版对照；否则 None。

    → {d0_hash, latest_hash, d0, latest（两版的初稿候选）, diff [场号…]（留丢或面不同的场）,
       kept_diff（九场差几场）}。"""
    d0 = d0_doc(zucai_dir, issue)
    if not d0:
        return None
    latest = latest_doc(zucai_dir, issue)
    a, b = initial(d0), initial(latest)
    if not a or not b:
        return None
    fa = {str(k): str(v) for k, v in a["faces"].items()}
    fb = {str(k): str(v) for k, v in b["faces"].items()}
    if fa == fb:
        return None
    diff = sorted((no for no in set(fa) | set(fb) if fa.get(no) != fb.get(no)), key=int)
    return {"d0_hash": d0.get("hash"), "latest_hash": latest.get("hash"), "d0": a, "latest": b,
            "diff": diff, "kept_diff": len(set(fa) - set(fb))}


def diff_text(v: dict) -> str:
    """两版差在哪几场的一句：场 3 D0 丢 → 最新 31；场 7 D0 30 → 最新 丢。"""
    fa = {str(k): str(f) for k, f in v["d0"]["faces"].items()}
    fb = {str(k): str(f) for k, f in v["latest"]["faces"].items()}
    parts = [f"场{no} D0 {fa.get(no, '丢')}→最新 {fb.get(no, '丢')}" for no in v["diff"]]
    return "；".join(parts)


# ── 回填（落 main 时给 26187 / 26188 用；历史回填等 Jun 定）──

def workbench_versions(data_dir: Path, issue: str) -> list[dict]:
    """工作台 `ticket:<期>` 的机器初稿事件按 hash 分版：[{hash, at（这一版第一次落的时刻）,
    candidates}]，按时刻排。工作台只追加，滚动重建冲不掉它。"""
    from nutmeg.decision.workbench import read_events

    by_hash: dict[str, dict] = {}
    for day_dir in sorted((Path(data_dir) / "jczq" / "daily").glob("*")):
        if not (day_dir / "workbench.jsonl").exists():
            continue
        for ev in read_events(Path(data_dir) / "jczq", day_dir.name):
            payload = ev.get("payload") or {}
            version = str(payload.get("version") or "")
            if ev.get("kind") != "candidate" or ev.get("obj_id") != f"ticket:{issue}" \
                    or not version.startswith("draft:") or "@" not in version:
                continue
            head, digest = version.rsplit("@", 1)
            _, channel, label = head.split(":", 2)
            row = by_hash.setdefault(digest, {"hash": digest, "at": ev.get("at"), "candidates": []})
            if str(ev.get("at") or "") < str(row["at"] or ""):
                row["at"] = ev.get("at")
            if not any(c["channel"] == channel and c["label"] == label for c in row["candidates"]):
                row["candidates"].append({
                    "label": label, "channel": channel, "faces": payload.get("faces"),
                    "notes": payload.get("notes"), "stake_yuan": payload.get("stake_yuan"),
                    "p_all": payload.get("p_all")})
    return sorted(by_hash.values(), key=lambda r: str(r["at"] or ""))


def doc_from_workbench(issue: str, version: dict) -> dict:
    """工作台的一版 → 只有候选的初稿文档（D0 的读者只用候选的面、注数、价、P 与 built_at）。"""
    return {"issue": issue, "built_at": version["at"], "hash": version["hash"],
            "rule": "prescription_faithful", "candidates": version["candidates"],
            "partial": "工作台回填：只有候选，没有处方与逐场价"}


def _brief_md(doc: dict, source: str) -> str:
    lines = [f"# 足彩初稿 D0 · {doc.get('issue')}（{doc.get('hash')}）", "",
             f"回填自 {source}；落盘时刻 {doc.get('built_at')}。", ""]
    for c in doc.get("candidates") or []:
        faces = " ".join(f"{no}:{f}" for no, f in sorted((c.get("faces") or {}).items(),
                                                        key=lambda kv: int(kv[0])))
        lines.append(f"- {c.get('channel')}「{c.get('label')}」¥{c.get('stake_yuan')} "
                     f"P={c.get('p_all')}：{faces}")
    return "\n".join(lines) + "\n"


def backfill(zucai_dir: Path, issue: str, doc: dict, *, source: str, md_text: str | None = None,
             write: bool = False) -> dict:
    """把给定的一版写成 D0（只在 D0 文件不存在时）。`write=False` 只报会写什么。"""
    path = d0_path(zucai_dir, issue)
    if path.exists():
        return {"status": "exists", "hash": (d0_doc(zucai_dir, issue) or {}).get("hash"),
                "file": path.name}
    if str(doc.get("issue") or issue) != str(issue) or not initial(doc):
        return {"status": "bad_source", "file": path.name,
                "reason": "来源不是这一期，或没有任九「初稿」候选"}
    if not write:
        return {"status": "dry_run", "hash": doc.get("hash"), "built_at": doc.get("built_at"),
                "file": path.name}
    frozen_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    body = {**doc, "d0_of": {"rule": RULE, "hash": doc.get("hash"), "frozen_at": frozen_at,
                             "backfilled_from": source}}
    if not _link_exclusive(path, json.dumps(body, ensure_ascii=False, indent=1)):
        return {"status": "exists", "file": path.name}
    md = d0_md_path(zucai_dir, issue)
    md.unlink(missing_ok=True)
    _link_exclusive(md, md_text if md_text is not None else _brief_md(doc, source))
    return {"status": "written", "hash": doc.get("hash"), "file": path.name}
