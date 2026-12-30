"""§0 / §1c / §1d / §1e 命令原样采集（S5.1）。只跑 Task 8 核实为只读的命令
（`docs/superpowers/evidence/2026-11-17-s5-section-readonly.md`）；起草员负责的 overlay 产物
（counter-matrix / structure-align / dead-align）没采到就不落文件，让 packet-check 如实不过——
不写占位骗过检查。§1d 的样本表不重建（那会写仓库文件）。所有输出只写进草稿目录 `out_dir`。"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TIMEOUT_S = 180
NUTMEG = (
    ("rsi-columns", ["rsi", "columns"], None),
    ("crowd-pool", ["crowd", "pool", "--issue", "{issue}"], None),
    ("fact-flags", ["research", "fact-flags", "--issue", "{issue}"], None),
    ("tier-edges", ["judgment", "tier-edges", "--issue", "{issue}"], None),
    ("account-month", ["account", "month"], None),
    ("counter-matrix", ["judgment", "counter-matrix", "--issue", "{issue}", "--no-write"],
     "counter-matrix.md"),
)
SCRIPTS = (
    ("structure-align", ["experiments/structure_align.py", "--issue", "{issue}", "--data-dir",
                         "{data_dir}", "--out", "{out}"], "structure-align.md"),
    ("dead-align", ["experiments/dead_match_align.py", "--issue", "{issue}", "--data-dir",
                    "{data_dir}", "--out", "{out}"], "dead-align.md"),
)
# Task 8 沙盒核实的结果：只有零写盘的命令进这里（改它要更新 evidence 文件）。
# rsi columns：内核库本体 sha 与 mtime 不变，只有 SQLite 关连接时清掉 0 字节的 -wal/-shm。
READONLY_VERIFIED = frozenset({"rsi-columns", "crowd-pool", "fact-flags", "tier-edges",
                               "account-month", "counter-matrix", "structure-align", "dead-align"})
UNVERIFIED = "（未采：命令未证只读，会话出包时手跑）"


def _second_line(text: str) -> str:
    """`account month` 的第二个非空行（净值那一行）。"""
    lines = [line for line in text.splitlines() if line.strip()]
    return lines[1] if len(lines) > 1 else text


def capture_sections(data_dir, issue: str, out_dir: Path, *, now: str,
                     runner=None) -> dict[str, str]:
    """→ {节名: 原样输出}；overlay 产物另写进 `out_dir/<期>-<名>.md`（带采集时刻注释）。"""
    runner = runner or subprocess.run
    uv = shutil.which("uv") or "uv"
    out: dict[str, str] = {}
    jobs = [(name, [uv, "run", "nutmeg", *args, "--data-dir", str(data_dir)], target, False)
            for name, args, target in NUTMEG]
    jobs += [(name, [uv, "run", "python", *args], target, True) for name, args, target in SCRIPTS]
    for name, argv, target, writes_target in jobs:
        dest = Path(out_dir) / f"{issue}-{target}" if target else None
        argv = [a.format(issue=issue, data_dir=data_dir, out=dest) for a in argv]
        if name not in READONLY_VERIFIED:
            out[name] = UNVERIFIED
            continue
        try:
            proc = runner(argv, capture_output=True, text=True, timeout=TIMEOUT_S, cwd=REPO,
                          check=False)
        except (subprocess.TimeoutExpired, OSError) as exc:
            out[name] = f"（命令失败：{type(exc).__name__}）"
            continue
        if proc.returncode != 0:
            out[name] = f"（命令失败：退出码 {proc.returncode}）"
            if dest is not None and dest.exists():
                dest.unlink()
            continue
        text = (proc.stdout or "").strip()
        if name == "account-month":
            text = _second_line(text)
        if dest is not None and writes_target:
            text = dest.read_text(encoding="utf-8").strip() if dest.exists() else text
        out[name] = text
        if dest is not None and text:
            stamp = f"<!-- 采集于 {now} · {' '.join(argv[2:])} -->"
            dest.write_text(f"{stamp}\n{text}\n", encoding="utf-8")
    return out
