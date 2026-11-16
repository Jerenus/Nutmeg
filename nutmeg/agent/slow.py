"""慢路径开关（类 Super-agent S4）。`<data_dir>/agent/slow.json`，缺失或读不出＝关闭。

mode：off（路由不起分诊、`agent triage` 拒跑、`agent dispatch` 只能 --dry-run）/
rules（起分诊但永不调模型，按卡片规则回答——门 B 演练与降级同一条路）/ on。
classes：human（Jun 的自由文本）、news（核验反证要不要重研）、watchdog（作业有没有实质进展）、
dispatch（允许真派发）。shadow：这些分类的派发与起草只记进 triage.done，不落地。

开启要一条专为「开慢路径」起草的提案（`propose` 写的：source＝agent.slow），由 Jun 本人签
（最近一次答复＝签、by＝jun；到期默认、会话代记都不算），而且提案的 ref 必须与这次的
mode / 分类 / 影子逐字相同——别的签过的提案、范围不同（更大或更小）的提案都开不了；
会话不能替他签。关随时可以。
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

PATH = Path("agent") / "slow.json"
MODES = ("off", "rules", "on")
CLASSES = frozenset({"human", "news", "watchdog", "dispatch"})
DEFAULT_SHADOW = ("watchdog",)
REF_PREFIX = "agent.slow"
SIGNER = "jun"


def _path(data_dir) -> Path:
    return Path(data_dir) / PATH


def state(data_dir) -> dict:
    try:
        doc = json.loads(_path(data_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    doc = doc if isinstance(doc, dict) else {}
    return {"mode": doc.get("mode") if doc.get("mode") in MODES else "off",
            "proposal": doc.get("proposal"),
            "classes": [c for c in doc.get("classes") or [] if c in CLASSES],
            "shadow": [c for c in doc.get("shadow", DEFAULT_SHADOW) or [] if c in CLASSES],
            "enabled_at": doc.get("enabled_at"), "changed_at": doc.get("changed_at")}


def mode(data_dir) -> str:
    return state(data_dir)["mode"]


def enabled(data_dir, cls: str | None = None) -> bool:
    s = state(data_dir)
    return s["mode"] != "off" and (cls is None or cls in s["classes"])


def shadow(data_dir, cls: str) -> bool:
    return cls in state(data_dir)["shadow"]


def _write(data_dir, doc: dict) -> None:
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def _validate(mode: str, classes, shadow) -> None:
    if mode not in ("rules", "on"):
        raise ValueError(f"mode 须为 rules / on（收到 {mode!r}）")
    unknown = (set(classes) | set(shadow)) - CLASSES
    if unknown:
        raise ValueError(f"不认识的分类：{sorted(unknown)}（只有 {sorted(CLASSES)}）")
    if not set(classes):
        raise ValueError(f"至少开一个分类（{sorted(CLASSES)}）")


def proposal_ref(mode: str, classes, shadow) -> str:
    """开关配置 → 提案 ref。签的是哪一份配置，就只能开哪一份。"""
    return f"{REF_PREFIX}:{mode}:{','.join(sorted(set(classes)))}:{','.join(sorted(set(shadow)))}"


def propose(data_dir, *, mode: str = "on", classes=("human", "news"), shadow=DEFAULT_SHADOW,
            now: datetime, body: str = "") -> str:
    """起草「开慢路径」提案（机器只起草、到期不做）→ 提案 id。签字只在 /inbox 由 Jun 本人。"""
    from nutmeg.decision.proposals import propose as draft

    _validate(mode, classes, shadow)
    cls, sh = ",".join(sorted(set(classes))), ",".join(sorted(set(shadow)))
    sh_arg = sh or '""'
    return draft(data_dir, title=f"开启慢路径分诊（S4）：{mode}｜{cls}｜影子 {sh or '无'}",
                 body=body or (f"日 20 次 / 时 6 次 / $3。开启命令：nutmeg agent slow enable "
                               f"--proposal <本提案> --mode {mode} --classes {cls} --shadow "
                               f"{sh_arg}。随时 nutmeg agent slow disable。"),
                 ref=proposal_ref(mode, classes, shadow), source=REF_PREFIX, default="stale",
                 at=now.isoformat(timespec="seconds"))


def _signed_by_jun(data_dir, proposal: str, ref: str) -> bool:
    """专为这份配置起草（source＝agent.slow、ref 逐字相同）且最近一次答复是 Jun 本人签。"""
    from nutmeg.decision.proposals import load

    row = next((r for r in load(data_dir) if r.get("id") == proposal), None)
    return (bool(row) and row.get("source") == REF_PREFIX and row.get("ref") == ref
            and row.get("verdict") == "sign" and row.get("by") == SIGNER)


def enable(data_dir, *, proposal: str, mode: str = "on", classes=("human", "news"),
           shadow=DEFAULT_SHADOW, now: datetime) -> dict:
    """开慢路径：配置只取提案签下的那一份（ref 逐字比对），绝不比提案宽。"""
    _validate(mode, classes, shadow)
    ref = proposal_ref(mode, classes, shadow)
    if not _signed_by_jun(data_dir, proposal, ref):
        raise PermissionError(f"提案 {proposal} 不是 Jun 签过的「{ref}」：慢路径不开"
                              "（nutmeg agent slow propose 起草，/inbox 由 Jun 本人签）")
    stamp = now.isoformat(timespec="seconds")
    doc = {"mode": mode, "proposal": proposal, "classes": sorted(set(classes)),
           "shadow": sorted(set(shadow)), "enabled_at": stamp, "changed_at": stamp}
    _write(data_dir, doc)
    return doc


def disable(data_dir, *, now: datetime) -> dict:
    doc = {**state(data_dir), "mode": "off", "changed_at": now.isoformat(timespec="seconds")}
    _write(data_dir, doc)
    return doc
