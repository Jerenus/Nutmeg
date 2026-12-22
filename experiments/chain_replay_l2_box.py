# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""第二层的隔离启动器：一个 Claude Code 会话关进一个目录里跑。

三道硬隔离，都不靠指令里写「请不要看」：
1. **文件**：macOS `sandbox-exec`。`/Users`、临时目录、外接盘整块拒读拒写，只放行本次会话自己的目录和 claude 程序文件；
2. **网络**：沙箱里只许连本机一个端口，那头的代理只给 `api.anthropic.com` 开隧道，别的主机一律 403 并记账；
3. **工具**：只给读写文件和跑命令。检索、抓网页走模型服务端，沙箱挡不住，所以靠工具白名单整个不给；MCP、子 agent、技能同样不给。

跑完从会话记录核两件事：实际用的模型、有没有白名单以外的工具（`audit`）。
"""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from nutmeg.decision.bj_time import BJ
from nutmeg.decision.claude_models import claude_bin, claude_env

TOOLS = ("Bash", "Read", "Write", "Edit", "Grep", "Glob")
# 被安全分类器拦下时报错停住，不自动换成别的模型（Claude Code 默认会换）
SETTINGS = '{"switchModelsOnFlag": false}'
API_HOST = "api.anthropic.com"
# 每百万 token 美元：输入、写缓存 5 分钟、写缓存 1 小时、读缓存、输出
PRICES = {"claude-fable-5-2": (8.0, 10.0, 16.0, 0.20, 40.0), "claude-opus-5-5": (4.0, 5.0, 8.0, 0.20, 20.0)}
LIMIT_WORDS = ("usage limit", "limit reached", "hit your limit", "out of extra usage", "rate_limit")
EXEC_DENY = ("/usr/bin/open", "/usr/bin/osascript", "/bin/launchctl", "/usr/bin/ssh", "/usr/bin/at", "/usr/bin/crontab",
             "/usr/bin/sudo", "/usr/bin/security", "/usr/bin/mdfind", "/usr/bin/sandbox-exec", "/usr/bin/pbpaste")
READ_DENY = ("/Users", "/System/Volumes/Data/Users", "/private/tmp", "/private/var/tmp", "/private/var/folders",
             "/Volumes", "/opt/homebrew/var", "/usr/local/var")
WRITE_OK = ("/dev",)


class Proxy:
    """只给一个主机开 CONNECT 隧道；每次尝试都记下来。"""

    def __init__(self):
        self.log: list[dict] = []
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(c,), daemon=True).start()

    def _one(self, c: socket.socket):
        try:
            head = b""
            while b"\r\n\r\n" not in head and len(head) < 65536:
                got = c.recv(4096)
                if not got:
                    return
                head += got
            line = head.split(b"\r\n", 1)[0].decode("latin1").split()
            ok = len(line) >= 2 and line[0] == "CONNECT" and line[1] == f"{API_HOST}:443"
            self.log.append({"at": now(), "target": " ".join(line[:2])[:200], "ok": ok})
            if not ok:
                c.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                return
            up = socket.create_connection((API_HOST, 443), timeout=30)
            up.settimeout(None)
            c.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            t = threading.Thread(target=_pump, args=(up, c), daemon=True)
            t.start()
            _pump(c, up)
            t.join()
        except OSError:
            pass
        finally:
            c.close()

    def close(self):
        self.srv.close()


def _pump(a: socket.socket, b: socket.socket):
    try:
        while data := a.recv(65536):
            b.sendall(data)
    except OSError:
        pass
    finally:
        for s in (a, b):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def now() -> str:
    return datetime.now(BJ).isoformat(timespec="seconds")


def profile(root: Path, claude: Path, port: int) -> str:
    """沙箱规则：后写的压过先写的，所以先整块拒，再放行本次目录。"""
    q = json.dumps
    up = {str(p) for x in (root, claude) for p in x.parents}
    return "\n".join([
        "(version 1)", "(allow default)",
        "(deny network*)", f'(allow network-outbound (remote ip "localhost:{port}"))',
        "(deny file-write*)",
        "(deny file-read* file-write* " + " ".join(f"(subpath {q(p)})" for p in READ_DENY) + ")",
        "(allow file-read-metadata " + " ".join(f"(literal {q(p)})" for p in sorted(up)) + ")",
        f"(allow file-read* (literal {q(str(claude))}) (subpath {q(str(root))}))",
        f"(allow file-write* (subpath {q(str(root))}) " + " ".join(f"(subpath {q(p)})" for p in WRITE_OK) + ")",
        "(deny mach-lookup)",
        '(allow mach-lookup (global-name "com.apple.system.notification_center") (global-name "com.apple.system.logger")'
        ' (global-name "com.apple.SystemConfiguration.configd") (global-name "com.apple.trustd.agent"))',
        "(deny appleevent-send)", "(deny job-creation)",
        "(deny process-exec* " + " ".join(f"(literal {q(p)})" for p in EXEC_DENY) + ")", ""])


@dataclass
class Box:
    """一次会话的目录：work（模型看到的工作目录）、config、home、tmp、log。"""

    root: Path
    model: str
    effort: str
    tools: tuple = TOOLS
    session: str = field(default_factory=lambda: str(uuid.uuid4()))
    turns: int = 0
    claude: Path | None = None

    @classmethod
    def new(cls, scratch: Path, model: str, effort: str, tools: tuple = TOOLS) -> Box:
        root = Path(tempfile.mkdtemp(prefix="l2-", dir=scratch)).resolve()
        for d in ("work", "config", "home", "tmp", "log"):
            (root / d).mkdir()
        return cls(root, model, effort, tools)

    @property
    def work(self) -> Path:
        return self.root / "work"

    def argv(self, claude: Path, usd: float) -> list[str]:
        """启动参数。冻结文件抄的就是这里（会话号与钱数除外）。"""
        sid = ["--resume", self.session] if self.turns else ["--session-id", self.session]
        return [str(claude), "-p", "--model", self.model, "--effort", self.effort,
                "--tools", ",".join(self.tools), "--permission-mode", "bypassPermissions",
                "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
                "--settings", SETTINGS,
                "--max-budget-usd", f"{usd:.2f}", "--output-format", "stream-json", "--verbose", *sid]

    def env(self, port: int) -> dict[str, str]:
        """不继承调用者的环境，只带登录 token 和必要的几项。"""
        token = claude_env(scrub_session=True).get("CLAUDE_CODE_OAUTH_TOKEN")
        if not token:
            raise RuntimeError("没有无人值守用的登录 token")
        proxy = f"http://127.0.0.1:{port}"
        return {"PATH": "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(self.root / "home"),
                "TMPDIR": str(self.root / "tmp"), "CLAUDE_CODE_TMPDIR": str(self.root / "tmp"),
                "CLAUDE_CONFIG_DIR": str(self.root / "config"), "LANG": "zh_CN.UTF-8", "TZ": "Asia/Shanghai",
                "SHELL": "/bin/zsh", "TERM": "dumb", "CLAUDE_CODE_OAUTH_TOKEN": token,
                "HTTPS_PROXY": proxy, "HTTP_PROXY": proxy, "DISABLE_AUTOUPDATER": "1", "DISABLE_TELEMETRY": "1",
                "DISABLE_ERROR_REPORTING": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
                "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "ENABLE_CLAUDEAI_MCP_SERVERS": "false"}

    def ask(self, prompt: str, usd: float, timeout: int = 7200) -> dict:
        """跑一轮 → {text, usd, usage, models, tools, secs, limit, error, proxy}。同一个 Box 再问就是接着聊。"""
        claude = self.claude or Path(claude_bin()).resolve()
        px = Proxy()
        prof = self.root / "log" / "box.sb"
        prof.write_text(profile(self.root, claude, px.port), encoding="utf-8")
        before = usage_of(self.transcripts())
        t0 = time.time()
        try:
            p = subprocess.run(["/usr/bin/sandbox-exec", "-f", str(prof), *self.argv(claude, usd)], input=prompt,
                               text=True, capture_output=True, cwd=self.work, env=self.env(px.port), timeout=timeout)
            out, err, code = p.stdout, p.stderr, p.returncode
        except subprocess.TimeoutExpired as exc:
            out, err, code = (exc.stdout or b"").decode() if isinstance(exc.stdout, bytes) else exc.stdout or "", "超时", -1
        finally:
            px.close()
        self.turns += 1
        n = self.turns
        (self.root / "log" / f"turn{n}.jsonl").write_text(out, encoding="utf-8")
        (self.root / "log" / f"turn{n}.err").write_text(err, encoding="utf-8")
        result = next((d for line in reversed(out.splitlines()) if (d := _json(line)).get("type") == "result"), {})
        after = usage_of(self.transcripts())
        used = {m: [a - b for a, b in zip(v, before.get(m, [0] * 6), strict=True)] for m, v in after.items()}
        text = str(result.get("result") or "")
        failed = code != 0 or bool(result.get("is_error")) or not result
        low = (text + err).lower()
        return {"turn": n, "text": text, "usd": cost(used), "usd_cli": result.get("total_cost_usd"), "usage": used,
                "secs": round(time.time() - t0, 1), "error": (text or err)[-600:] if failed else None,
                "limit": failed and any(w in low for w in LIMIT_WORDS), "model_usage": result.get("modelUsage"),
                "proxy": px.log, **audit(self.transcripts())}

    def transcripts(self) -> list[Path]:
        return sorted((self.root / "config" / "projects").glob("**/*.jsonl"))

    def keep(self, dest: Path) -> None:
        """原始记录拷到留档目录（不含登录信息：token 只在环境变量里）。"""
        dest.mkdir(parents=True, exist_ok=False)
        shutil.copytree(self.work, dest / "work")
        shutil.copytree(self.root / "log", dest / "log")
        for p in self.transcripts():
            shutil.copy2(p, dest / p.name)


def _json(line: str) -> dict:
    try:
        d = json.loads(line)
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


def _messages(paths: list[Path]):
    for p in paths:
        for line in p.read_text(encoding="utf-8").splitlines():
            m = _json(line).get("message")
            if isinstance(m, dict) and m.get("role") == "assistant":
                yield m


def usage_of(paths: list[Path]) -> dict[str, list[int]]:
    """会话记录里的用量，同一条消息只算一次 → {模型: [输入, 写5分, 写1时, 读缓存, 输出, 条数]}。"""
    seen = {}
    for m in _messages(paths):
        u = m.get("usage")
        if u and m.get("id") and m.get("model") != "<synthetic>":
            cc = u.get("cache_creation") or {}
            w1 = cc.get("ephemeral_1h_input_tokens") or 0
            seen[m["id"]] = (m["model"], u.get("input_tokens") or 0, (u.get("cache_creation_input_tokens") or 0) - w1, w1,
                             u.get("cache_read_input_tokens") or 0, u.get("output_tokens") or 0, 1)
    out: dict = defaultdict(lambda: [0] * 6)
    for model, *xs in seen.values():
        out[model] = [a + b for a, b in zip(out[model], xs, strict=True)]
    return dict(out)


def cost(usage: dict[str, list[int]]) -> float:
    """折价。没有价目的模型按 Fable 价算（宁可多算）。"""
    return round(sum(n * p / 1e6 for m, v in usage.items()
                     for n, p in zip(v[:5], PRICES.get(m, PRICES["claude-fable-5-2"]), strict=True)), 4)


def audit(paths: list[Path]) -> dict:
    """会话记录里实际出现的模型与工具。"""
    models, tools = set(), defaultdict(int)
    for m in _messages(paths):
        if m.get("model") and m["model"] != "<synthetic>":
            models.add(m["model"])
        for c in m.get("content") or []:
            if isinstance(c, dict) and c.get("type") in ("tool_use", "server_tool_use"):
                tools[c.get("name")] += 1
    return {"models": sorted(models), "tools": dict(tools)}


def outside(argv: list[str], scratch: Path, stdin: str = "") -> subprocess.CompletedProcess:
    """不经模型，直接在同一套沙箱里跑一条命令（隔离自检用）。"""
    box = Box.new(scratch, "-", "-")
    px = Proxy()
    prof = box.root / "log" / "box.sb"
    prof.write_text(profile(box.root, Path(claude_bin()).resolve(), px.port), encoding="utf-8")
    env = {k: v for k, v in box.env(px.port).items() if "TOKEN" not in k}
    try:
        return subprocess.run(["/usr/bin/sandbox-exec", "-f", str(prof), *argv], input=stdin, text=True,
                              capture_output=True, cwd=box.work, env=env, timeout=60)
    finally:
        px.close()
        shutil.rmtree(box.root)
