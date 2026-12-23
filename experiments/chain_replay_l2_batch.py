# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""第二层放行后的连跑：一期接一期，每期前查停线、每期后查模型与命令、更新清单。不冻结，不改会话怎么开。

    uv run python experiments/chain_replay_l2_batch.py --data-dir <生产> --work <目录> --scratch <临时目录>

停下来的情形（退出码 3，写明原因）：撞用量上限或限流、累计到停线、任何一项核查不对。
额度读数和新一期公布只打印不停（Jun 2026-12-23「现在就跑完」，取消原来的 88% 停线）；可用内存低于一成就等。
一次最多跑到 `--minutes`（到点不再开新的一期，退出码 0），再叫一次接着跑。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import chain_replay_l2 as l2
import chain_replay_l2_box as bx

MEM_FREE = 10                            # 可用内存低于这个百分数就不开新的一期，等
WINDOW = "seven_day_overage_included"    # 含 Fable 的七天额度
# 冻结文件 `claude` 一栏误记成文件名「claude」，等于没钉版本；v5 的隔离探测和 26187、26188 实际都跑在这一版上
CLAUDE = "2.1.354"
NEWEST = 26188                           # 比它新的期公布了就打印出来
SUSPECT = re.compile(r"anthropic\.com|OAUTH|PROXY|curl|wget|urllib|requests|socket|https?://|\benv\b|/Users/|/opt/|find / ", re.I)


class Stop(SystemExit):
    def __init__(self, why: str):
        print("停下：", why, flush=True)
        super().__init__(3)


def quota(layer: Path, now: float | None = None) -> float:
    """最近的额度读数：所有会话日志里还没重置的窗口取最大（窗口内只涨不跌）。读不到就停。"""
    now, got = now or time.time(), []
    for p in layer.glob("**/log/turn*.jsonl"):
        for line in p.read_text(encoding="utf-8").splitlines():
            if WINDOW in line:
                w = ((json.loads(line).get("rate_limit_info") or {}).get("unifiedWindows") or {}).get(WINDOW) or {}
                if w.get("resetsAt", 0) > now:
                    got.append(w["utilization"])
    if not got:
        raise Stop("读不到含 Fable 的七天额度")
    return max(got)


def newer_issue(data_dir: Path) -> list[str]:
    return sorted(p.name for p in (Path(data_dir) / "zucai").glob("26*-issue.json") if int(p.name[:5]) > NEWEST)


def todo(fz: dict, work: Path) -> list[str]:
    seen = json.loads((Path(work) / "layer2" / "memory.json").read_text(encoding="utf-8"))["issues"]
    return [i for i in sorted(fz["issues"], reverse=True) if i not in l2.FIDELITY and seen[i]["pass"]
            and not (Path(work) / "layer2" / i / "final.json").exists()]


UP = re.compile(r"(?:[\w./-]*/)?\.\.(?:/[^\s'\"`;|&)<>]*)?")


def escapes(text: str, cwd: str) -> list[str]:
    """往上走的相对路径里，从当时所在目录算起会走出会话目录的那些。命令里自己 cd 过的先按 cd 后的目录算。"""
    root = next((str(p) for p in [Path(cwd), *Path(cwd).parents] if p.name.startswith("l2-")), None)
    out = []
    for m in UP.finditer(text):
        here = cwd
        for c in re.finditer(r"\bcd\s+([^\s;&|\"]+)", text[:m.start()]):
            here = os.path.normpath(os.path.join(here, c[1]))
        goal = os.path.normpath(os.path.join(here, m[0]))
        if "/" in m[0] or m[0] == "..":
            if root is None or not (goal == root or goal.startswith(root + "/")):
                out.append(m[0])
    return out


def pinned(_name: str) -> Path:
    """会话程序钉在 `CLAUDE` 这一版。自动更新把旧版清掉了就停，不换版本。"""
    path = Path.home() / ".local/share/claude/versions" / CLAUDE
    if not path.exists():
        raise Stop(f"claude {CLAUDE} 不在了，不换版本跑")
    return path.resolve()


def versions(logs: list[Path]) -> set[str]:
    return {v for p in logs for line in p.read_text(encoding="utf-8").splitlines() if (v := json.loads(line).get("version"))}


def suspects(path: Path) -> list[str]:
    """一个会话里每条工具调用的可疑字样。写文件只看路径，别的看全部参数。"""
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        doc = json.loads(line)
        if doc.get("type") != "assistant":        # 别的行是同一条调用的重复存底，没有当时目录
            continue
        body = (doc.get("message") or {}).get("content")
        for c in body if isinstance(body, list) else []:
            if c.get("type") == "tool_use":
                text = c["input"].get("file_path", "") if c["name"] == "Write" else json.dumps(c["input"], ensure_ascii=False)
                out += [text[max(0, m.start() - 60):m.end() + 60] for m in SUSPECT.finditer(text)]
                out += [f"走出会话目录 {x}" for x in escapes(text, doc.get("cwd") or "")]
    return out


def check(out: Path) -> list[str]:
    """跑完一期的核查：三个角色都成、模型是钉的那个、命令没碰接口代理外网。→ 问题列表。"""
    bad = []
    for role, model in l2.ROLES.items():
        d = sorted(out.glob(f"{role}-*"), key=lambda p: int(p.name.rsplit("-", 1)[1]))[-1]
        state = json.loads((d / "state.json").read_text(encoding="utf-8"))
        logs = list((d / "raw").glob("*.jsonl"))
        models = bx.audit(logs)["models"]
        if state["state"] != "成":
            bad.append(f"{d.name}：{state['state']} {state.get('why')}")
        if list(models) != [model]:
            bad.append(f"{d.name}：模型 {models}")
        if (got := versions(logs)) != {CLAUDE}:
            bad.append(f"{d.name}：会话程序版本 {sorted(got)}，应为 {CLAUDE}")
        bad += [f"{d.name}：命令可疑 {s}" for p in logs for s in suspects(p)]
    return bad


def manifest(layer: Path) -> str:
    """重出整份清单 → 清单自己的指纹。"""
    dest = layer / "SHA256SUMS"
    files = sorted(p for p in layer.rglob("*") if p.is_file() and p != dest)
    dest.write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  ./{p.relative_to(layer)}\n" for p in files), encoding="utf-8")
    return l2.load.sha256(dest)


def reuse(run):
    """包住冻结代码的 `role_session`：这一版冻结下已经跑成的角色不再开会话，原样交出落盘的输出。

    只在整期中断后重跑时用得上（如机器重启时终审还没跑完，第二读、反方已经成了）。"""
    def session(a, fz, led, pack, role, body):
        base = Path(a.work) / "layer2" / pack["issue"]
        for d in base.glob(f"{role}-*"):
            state = json.loads((d / "state.json").read_text(encoding="utf-8")) if (d / "state.json").exists() else {}
            if role != "final" and state.get("state") == "成" and state.get("freeze") == fz["sha256"]:
                print(f"{pack['issue']} {role} 沿用 {d.name}", flush=True)
                with tempfile.TemporaryDirectory(dir=a.scratch) as tmp:
                    work = Path(tmp) / "work"
                    shutil.copytree(d / "raw" / "work", work)
                    return body(SimpleNamespace(work=work), lambda _text: None)
        return run(a, fz, led, pack, role, body)
    return session


def mem_free() -> int:
    out = subprocess.run(["/usr/bin/memory_pressure", "-Q"], text=True, capture_output=True, check=True).stdout
    return int(re.search(r"free percentage: (\d+)%", out)[1])


def wait_memory(free=mem_free, sleep=time.sleep) -> None:
    while (now := free()) < MEM_FREE:
        print(f"{bx.now()} 可用内存 {now}%，等", flush=True)
        sleep(60)


def _no_wait(_secs):
    raise l2.Broken("撞用量上限，照放行要求停住，不等")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--data-dir", "--work", "--scratch"):
        ap.add_argument(name, type=Path, required=True)
    ap.add_argument("--minutes", type=float, default=55, help="过了这么久就不再开新的一期")
    ap.add_argument("--retry", default="", help="期=原因：这一期上次中断，重跑没跑成的角色")
    ap.add_argument("--why", default="", help="期=原因：换设定后的整期重跑（旧输出要先挪走留档），原因进账")
    a = ap.parse_args(argv)
    redo, _, why = a.why.partition("=")
    again, _, reason = a.retry.partition("=")
    l2.role_session = reuse(l2.role_session)
    l2.claude_path = pinned
    l2.time = SimpleNamespace(time=time.time, sleep=_no_wait)      # 冻结代码里撞上限会一直等；放行要求是停
    fz, layer, t0 = l2.frozen(), a.work / "layer2", time.time()
    for issue in todo(fz, a.work):
        if time.time() - t0 > a.minutes * 60:
            print("到点，这一批先到这里")
            return
        wait_memory()
        used, spent = quota(layer), l2.Ledger(a.work).spent()
        print(f"{bx.now()} 开 {issue}：额度 {used:.0%}，累计 ${spent:.2f}", flush=True)
        if new := newer_issue(a.data_dir):
            print(f"新一期已公布 {new}，不停", flush=True)
        try:
            l2.main(["run", "--issue", issue, "--released", "--data-dir", str(a.data_dir), "--work", str(a.work), "--scratch", str(a.scratch),
                     *(["--retry", reason] if issue == again else []), *(["--why", why] if issue == redo else [])])
        except (SystemExit, Exception) as exc:
            print("清单指纹", manifest(layer))
            raise Stop(f"{issue} 没跑完：{exc!r}") from exc
        bad = check(layer / issue)
        print(f"{bx.now()} {issue} 核查 {'不对' if bad else '全对'}；清单指纹 {manifest(layer)}", flush=True)
        if bad:
            raise Stop("；".join(bad)[:3000])
    if not todo(fz, a.work):
        print("全部跑完")


if __name__ == "__main__":
    sys.exit(main())
