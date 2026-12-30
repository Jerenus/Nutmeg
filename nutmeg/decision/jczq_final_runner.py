# ruff: noqa: E501  （口径与说明一行一句，不折行）
"""竞彩终审：读额度 → 挑场打包 → 起一个会话 → 逐场核契约并冻结 → 记账。

- **额度闸**（Jun 2026-12-30「到 85% 才停」）：起会话前现读每周额度，Fable 那条 ≥ `GATE_PCT` 就不起，当次各场记缺「额度闸」，不补。
  **读不到也不起，同样记「额度闸」**：读不到时不知道会不会挤掉足彩终审，宁可少一次。
- **一个会话**：无工具、不联网、不读仓库、不留记录（`run_claude_closed`），材料只有那一包。模型 `MODEL`；撞额度没写出东西，
  用 `FALLBACK` 再起一次。文件里记会话回报的真实模型，不是请求的模型。
- **不重写、不补判**：某场不合契约就记「字段缺」，别的场照写；会话没有任何输出的记「会话失败」，当天下一次可以再做。
- 每次一行进当日目录 `jfinal-runs.jsonl`；材料与原始回复留在 `jfinal-runs/<run_id>/`。
"""
from __future__ import annotations

import fcntl
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from nutmeg.decision import jczq_final as jf
from nutmeg.decision import jczq_final_pack as pack_mod
from nutmeg.decision.bj_time import BJ

MODEL, FALLBACK = "claude-fable-5-2", "claude-opus-5-6"
EFFORT = "high"
GATE_PCT = 85
TIMEOUT = 60 * 60
USD_BASE, USD_PER_MATCH = 3.0, 3.0
"""单次会话的花费上限＝底数＋每场；约为预估的两倍，只防跑飞。"""


def gate(usage: dict[str, int]) -> tuple[bool, str]:
    """(能不能起, 说明)。只看 Fable 那条每周额度。"""
    week = [pct for label, pct in usage.items() if "week" in label.lower() and "fable" in label.lower()]
    if not week:
        return False, "读不到 Fable 那条每周额度"
    return max(week) < GATE_PCT, f"Fable 每周额度 {max(week)}%（到 {GATE_PCT}% 停）"


def _usage(read: Callable[[], dict]) -> tuple[dict, str]:
    try:
        return read() or {}, ""
    except Exception as exc:  # noqa: BLE001 —— 超时、命令不在：都当读不到
        return {}, type(exc).__name__


def _session(pack: dict, call: Callable) -> tuple[object, list[dict]]:
    """起会话；撞额度才换模型再起一次。→ (最后一次的结果, 每次的账)。"""
    tried = []
    system = f"{jf.prompt_text()}\n\n---\n\n{jf.ruler_text()}"
    for model in (MODEL, FALLBACK):
        n = len(pack["matches"])
        got = call(system, json.dumps(pack, ensure_ascii=False), model=model, schema=jf.reply_schema(),
                   budget_usd=USD_BASE + USD_PER_MATCH * n, timeout=TIMEOUT, effort=EFFORT)
        tried.append({"asked": model, "model": got.meta.get("model"), "failure": got.failure, "detail": got.detail[-200:],
                      **{k: got.meta.get(k) for k in ("cost_usd", "model_costs", "duration_s", "input_tokens", "cache_read_input_tokens",
                                                       "cache_creation_input_tokens", "output_tokens", "num_turns")}})
        if got.failure != "limit":
            break
    return got, tried


def _reads(text: str) -> dict[str, list]:
    """会话回复 → {场次: [写的每一份]}；不是约定的形状 → {}。"""
    try:
        rows = json.loads(text)["matches"]
    except (ValueError, TypeError, KeyError):
        return {}
    out: dict[str, list] = {}
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict):
            out.setdefault(str(row.get("code")), []).append({k: v for k, v in row.items() if k != "code"})
    return out


def run(day: str, *, data_dir: Path, samples: Path, form: Callable, profile: Callable | None, call: Callable,
        read_usage: Callable[[], dict], clock: Callable[[], datetime] = lambda: datetime.now(BJ),
        only: tuple[str, ...] = ()) -> dict:
    """跑一次，返回写进账里的那一行（没有场可做也写一行）。另一次还没跑完 → {"busy": True}，什么都不做。"""
    folder = pack_mod.day_dir(data_dir, day)
    if not (folder / "jczq-legs-base.json").exists():
        return {"day": day, "empty": True, "matches": {}, "skipped": {}}
    with open(folder / ".jfinal.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"day": day, "busy": True, "matches": {}, "skipped": {}}
        return _run(day, folder, data_dir=data_dir, samples=samples, form=form, profile=profile, call=call,
                    read_usage=read_usage, clock=clock, only=only)


def _run(day, folder, *, data_dir, samples, form, profile, call, read_usage, clock, only) -> dict:
    started = clock()
    picked = pack_mod.select(day, data_dir=data_dir, now=started, samples=samples, only=only)
    run_id = f"jf-{started:%Y%m%d-%H%M%S}"
    row = {"run_id": run_id, "day": day, "at": started.isoformat(timespec="seconds"), "ruler": jf.RULER_VERSION,
           "prompt": jf.PROMPT_VERSION, "gate": None, "sessions": [], "failure": None, "skipped": picked["skipped"],
           "matches": {c: {"status": "缺", "reason": r} for c, r in picked["missing"].items()}}
    codes = picked["take"]

    def lost(reason: str, detail: str = "") -> None:
        row["failure"] = reason
        row["matches"].update({c: {"status": "缺", "reason": reason, "detail": detail} for c in codes})

    if codes:
        usage, error = _usage(read_usage)
        ok, why = gate(usage)
        row["gate"] = {"open": ok, "why": why + (f"（{error}）" if error else ""), "usage": usage}
        if not ok:
            lost("额度闸", why)
        else:
            _judge(day, folder, codes, row, lost, data_dir=data_dir, form=form, profile=profile, call=call, clock=clock)
    row["finished_at"] = clock().isoformat(timespec="seconds")
    with open(folder / pack_mod.LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def _judge(day, folder, codes, row, lost, *, data_dir, form, profile, call, clock) -> None:
    try:
        pack, frozen = pack_mod.build(day, codes, data_dir=data_dir, now=clock(), form=form, profile=profile)
    except (pack_mod.PackError, OSError, KeyError, TypeError, ValueError) as exc:
        return lost("会话失败", f"打包没过：{type(exc).__name__} {exc}"[:300])
    keep = folder / "jfinal-runs" / row["run_id"]
    keep.mkdir(parents=True, exist_ok=True)
    (keep / "pack.json").write_text(json.dumps(pack, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        got, row["sessions"] = _session(pack, call)
    except Exception as exc:  # noqa: BLE001 —— 起不来也要有账，不能让各场没有缺因
        return lost("会话失败", f"{type(exc).__name__} {exc}"[:300])
    (keep / "reply.json").write_text(got.text or "", encoding="utf-8")
    reads = _reads(got.text)
    if got.failure or not reads:
        return lost("会话失败", f"{got.failure or '回复不是约定的形状'} {got.detail}"[:300])
    done = clock()
    for code in codes:
        wrote = reads.get(code) or []
        try:
            if len(wrote) != 1:
                raise jf.FinalError("字段缺", "没写这一场" if not wrote else f"写了 {len(wrote)} 份")
            jf.freeze(folder, item=frozen[code], read=wrote[0], model=got.meta.get("model"), run={"id": row["run_id"], "asked": row["sessions"][-1]["asked"]}, now=done)
            row["matches"][code] = {"status": "写成"}
        except jf.FinalError as exc:
            row["matches"][code] = {"status": "缺", "reason": exc.reason, "detail": exc.detail}


def lines(row: dict) -> list[str]:
    """给命令行和日志看的几行。"""
    if row.get("empty"):
        return [f"{row['day']} 没有竞彩板：跳过"]
    if row.get("busy"):
        return [f"{row['day']} 另一次竞彩终审还没跑完：这次不起"]
    wrote = [c for c, m in row["matches"].items() if m["status"] == "写成"]
    out = [f"竞彩终审（纸面）{row['day']}：写成 {len(wrote)} 场，缺 {len(row['matches']) - len(wrote)} 场，不在范围 {len(row['skipped'])} 场"]
    if row["gate"]:
        out.append(f"  额度：{row['gate']['why']}{'' if row['gate']['open'] else '，不起会话'}")
    for s in row["sessions"]:
        cost = s.get("cost_usd")
        out.append(f"  会话：要 {s['asked']}，实际 {s['model'] or '没读到'}，{s.get('duration_s') or 0:.0f} 秒，"
                   f"{'花费没读到' if cost is None else f'${cost:.2f}'}{'，失败 ' + s['failure'] if s['failure'] else ''}")
    out += [f"  {c} 写成" if m["status"] == "写成" else f"  {c} 缺：{m['reason']}{'（' + m['detail'] + '）' if m.get('detail') else ''}"
            for c, m in row["matches"].items()]
    return out + [f"  {c} 不做：{why}" for c, why in row["skipped"].items()]
