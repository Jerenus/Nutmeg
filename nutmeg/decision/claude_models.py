"""定时 `claude -p` 的模型分档与无人值守认证。

读 settings（.env / NUTMEG_MODEL_*）；空串＝不传 --model，继承 Claude Code 默认。

认证：launchd 下的 `claude -p` 用钥匙串里的交互登录，过期后刷新失败（2026-10-06
12 场深研全挂）。`claude setup-token` 生成的长期 token 放在仓外私有文件里
（默认 `~/.config/nutmeg/claude-oauth-token`，`NUTMEG_CLAUDE_TOKEN_FILE` 可改），
`claude_env()` 把它注入 `CLAUDE_CODE_OAUTH_TOKEN`。token 不进 git、不打印。"""
from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

INHERIT = "default"
TOKEN_ENV = "CLAUDE_CODE_OAUTH_TOKEN"
TOKEN_FILE_ENV = "NUTMEG_CLAUDE_TOKEN_FILE"
DEFAULT_TOKEN_FILE = Path("~/.config/nutmeg/claude-oauth-token")


# claude CLI 没登录/登录过期：环境问题，不是某场比赛的问题（2026-10-06）
AUTH_FAILURE_MARKERS = (
    "Failed to authenticate",
    "OAuth session expired",
    "Invalid API key",
    "Please run /login",
    "disabled Claude subscription access",      # 12-14 08:00 五场因此被记成永久拒绝
)


def is_auth_failure(text: str) -> bool:
    return any(marker in (text or "") for marker in AUTH_FAILURE_MARKERS)


# 额度用尽（与登录失效分开：等额度回来即可，不用重写凭据）。真实样本只有一条
# （2026-11-07/08：「You've reached your Fable limit … manage usage credits to continue.」）；
# 2026-12-24 按 CLI 程序里的字样补 hit your …limit / out of extra usage。
# 措辞变了会落进 'error'——照样计入预算，只是不降级。见到新措辞就补进来。
# 只拿失败的输出来问（调用方先看退出码）：正常的研究正文里也可能出现这些字。
LIMIT_MARKERS = (
    "You've reached your",
    "usage limit",
    "manage usage credits",
)
_LIMIT_PATTERN = re.compile(
    r"hit your (?:\S*[^\s,;:.!?] ){0,5}limits?\b|out of extra usage", re.IGNORECASE)


def is_limit_failure(text: str) -> bool:
    text = (text or "").replace("’", "'")
    return any(marker in text for marker in LIMIT_MARKERS) or bool(_LIMIT_PATTERN.search(text))


STDERR_TAIL = 800


def is_outage(text: str) -> bool:
    """登录失效或额度用尽：整轮该停、不记拒绝、退还预算（2026-11-17 S5 前置）。"""
    return is_auth_failure(text) or is_limit_failure(text)


def _with_stderr(proc) -> str:
    """失败时把 stderr 尾部接到输出后面——认证/额度原文常只在 stderr（2026-11-17 S5 前置修复）。
    成功时原样返回 stdout：研究要把它当 JSON 解析。"""
    out = proc.stdout or ""
    err = (proc.stderr or "").strip()
    if proc.returncode != 0 and err:
        out = f"{out}\n[stderr] {err[-STDERR_TAIL:]}"
    return out


@dataclass(frozen=True)
class CallResult:
    """一次 `claude -p` 的结局。failure：None / auth / limit / timeout / error。
    `detail` 只取 stderr+stdout 的末 200 字，永远不含 argv 与系统提示。"""
    code: int
    text: str
    meta: dict
    failure: str | None
    detail: str = ""


def classify_failure(code: int, stdout: str, stderr: str, meta: dict, text: str) -> str | None:
    blob = f"{stdout or ''}\n{stderr or ''}"
    bad = code != 0 or bool(meta.get("is_error"))
    # 模型的正常回答里也可能出现「usage limit」这类字样：只在失败或输出不是 JSON 时才认停摆
    suspect = bad or not (text or "").lstrip().startswith("{")
    if suspect and is_auth_failure(blob):
        return "auth"
    if suspect and is_limit_failure(blob):
        return "limit"
    return "error" if bad else None


def run_claude_checked(system_prompt: str, stdin: str, *, model: str | None, timeout: int = 120,
                       extra_argv: tuple[str, ...] = (), max_turns: str = "1",
                       scrub_session: bool = False) -> CallResult:
    """S4 分诊专用：无工具、一轮、json 输出、固定空目录；保留 stderr 并分类失败。
    旧六处调用（研究、核验、应答员、截图、读者 B、逻辑层）不走这里，行为不变。
    环境里有 ANTHROPIC_API_KEY 就不调：CLI 会优先用它按量计费，分诊只许走订阅 token。
    S5（2026-11-17）：`max_turns` / `scrub_session` 给闭合调用 `run_claude_closed` 用，缺省不变。"""
    import subprocess

    if claude_env().get("ANTHROPIC_API_KEY"):
        return CallResult(-1, "", {}, "error",
                          "ANTHROPIC_API_KEY 在环境里：分诊只走订阅 token，拒调")
    try:
        proc = _run_claude_proc(system_prompt, stdin, model=model, allowed_tools="",
                                max_turns=str(max_turns), timeout=timeout, output_format="json",
                                extra_argv=tuple(extra_argv),
                                env=claude_env(scrub_session=scrub_session))
    except subprocess.TimeoutExpired:
        # str(exc) 带整条 argv（含 --system-prompt 全文）——永远不进回复与账
        return CallResult(-1, "", {"duration_s": float(timeout)}, "timeout",
                          f"timeout after {timeout}s")
    except OSError as exc:
        return CallResult(-1, "", {}, "error", type(exc).__name__)
    text, meta = parse_claude_json_output(proc.stdout)
    if meta.get("structured_output") is not None:
        text = json.dumps(meta["structured_output"], ensure_ascii=False)
    failure = classify_failure(proc.returncode, proc.stdout, proc.stderr, meta, text)
    detail = "" if failure is None else f"{proc.stderr or ''}\n{proc.stdout or ''}".strip()[-200:]
    return CallResult(proc.returncode, text, meta, failure, detail)


# —— 闭合调用（S5 起草员唯一的模型入口，2026-11-17）————————————————————————
# 不加载用户级 CLAUDE.md/hooks/插件/技能/MCP、没有任何工具、不留会话记录、输出受 schema
# 约束、单次有成本上限、清掉会话环境变量。`--bare` 不能用：它不读 OAuth。
CLOSED_FLAGS = ("--safe-mode", "--disable-slash-commands", "--strict-mcp-config",
                "--no-session-persistence")
MAX_TURNS_MARKERS = ("error_max_turns", "Reached max turns")


def closed_extra_argv(*, schema: dict, budget_usd: float,
                      effort: str | None = None) -> tuple[str, ...]:
    """接在 S4 `run_claude_checked` 后面的闭合参数
    （它自带 `--allowedTools ""`、json 输出、空目录）。"""
    return ("--tools", "", *CLOSED_FLAGS,
            "--json-schema", json.dumps(schema, ensure_ascii=False),
            "--max-budget-usd", f"{budget_usd:.2f}",
            *(("--effort", effort) if effort else ()))


def _schema_failure(text: str, schema: dict) -> bool:
    try:
        doc = json.loads(text)
    except (ValueError, TypeError):
        return True
    required = schema.get("required") or []
    if (schema.get("type") == "object" or required) and not isinstance(doc, dict):
        return True
    return any(key not in doc for key in required)


def run_claude_closed(system_prompt: str, stdin: str, *, model: str | None, schema: dict,
                      budget_usd: float, timeout: int, max_turns: str = "3",
                      effort: str | None = None) -> CallResult:
    """闭合调用：S4 `run_claude_checked` 加闭合参数与会话变量清理，失败再细分两类——
    `max_turns`（轮数用尽）与 `schema`（退出 0 但结果不合 schema 的 required）。
    failure：None｜auth｜limit｜timeout｜max_turns｜schema｜error。"""
    result = run_claude_checked(system_prompt, stdin, model=model, timeout=timeout,
                                max_turns=max_turns, scrub_session=True,
                                extra_argv=closed_extra_argv(schema=schema, budget_usd=budget_usd,
                                                             effort=effort))
    failure = result.failure
    if failure == "error" and (result.meta.get("subtype") == "error_max_turns" or any(
            marker in result.detail for marker in MAX_TURNS_MARKERS)):
        failure = "max_turns"
    elif failure is None and _schema_failure(result.text, schema):
        failure = "schema"
    if failure == result.failure:
        return result
    detail = result.detail or result.text[-200:]
    return CallResult(result.code, result.text, result.meta, failure, detail)


def claude_bin() -> str:
    """`claude` 的绝对路径。launchd 的 PATH 不一定含 ~/.local/bin（rsi.loop 的 plist 没设，
    `launchctl submit` 也没有），按名字调会 FileNotFoundError（2026-10-06 12:37）。"""
    import shutil

    found = shutil.which("claude")
    if found:
        return found
    fallback = Path("~/.local/bin/claude").expanduser()
    return str(fallback) if fallback.is_file() else "claude"


def token_file() -> Path:
    return Path(os.environ.get(TOKEN_FILE_ENV) or DEFAULT_TOKEN_FILE).expanduser()


SESSION_ENV = ("CLAUDE_EFFORT", "CLAUDECODE")
SESSION_ENV_PREFIXES = ("CLAUDE_CODE_SESSION", "CLAUDE_CODE_MESSAGING_", "CLAUDE_CODE_ENTRYPOINT")


def claude_env(*, scrub_session: bool = False) -> dict[str, str]:
    """`claude -p` 子进程的环境：继承当前环境，缺 token 时从私有文件补上。

    `scrub_session=True`（闭合调用，2026-11-17 S5）：剔除会话带进来的变量（effort、会话号、
    消息端口），让无人值守调用不继承交互会话的设定；token 注入逻辑不变。

    已显式设置 `CLAUDE_CODE_OAUTH_TOKEN` 的不覆盖；文件不存在就原样继承（退回钥匙串登录）。
    文件对他人可读时收紧为 600（同 ssh 私钥的约定），不因权限放弃使用——
    放弃只会退回已过期的登录，让失败更难查。
    """
    env = dict(os.environ)
    if scrub_session:
        for key in list(env):
            if key in SESSION_ENV or key.startswith(SESSION_ENV_PREFIXES):
                env.pop(key)
    if env.get(TOKEN_ENV):
        return env
    path = token_file()
    if not path.is_file():
        return env
    if path.stat().st_mode & 0o077:
        path.chmod(0o600)
    token = path.read_text(encoding="utf-8").strip()
    if token:
        env[TOKEN_ENV] = token
    return env


def run_claude(system_prompt: str, stdin: str, *, model: str | None, allowed_tools: str = "",
               max_turns: str = "1", timeout: int = 300) -> tuple[int, str]:
    """一次 `claude -p`（文本输出、在空的临时目录里跑、带无人值守认证）→ (退出码, stdout)。

    研究（`research_runner`）、读者 B（`rubric_reader`）、逻辑层（`brief_writer`）共用的唯一实现
    （2026-10-08 B5，此前三份）。"""
    proc = _run_claude_proc(system_prompt, stdin, model=model, allowed_tools=allowed_tools,
                            max_turns=max_turns, timeout=timeout, output_format="text")
    return proc.returncode, _with_stderr(proc)


def run_claude_json(system_prompt: str, stdin: str, *, model: str | None,
                    allowed_tools: str = "", max_turns: str = "1",
                    timeout: int = 300, cwd: str | None = None,
                    extra_argv: tuple[str, ...] = (),
                    scrub_session: bool = False) -> tuple[int, str, dict]:
    """同 `run_claude`，但以 `--output-format json` 跑 → (退出码, 结果文本, 遥测)。

    遥测（2026-10-26 Tier 1 #4：研究层此前零遥测）：`model / duration_s / input_tokens /
    cache_read_input_tokens / cache_creation_input_tokens / output_tokens / cost_usd`。
    外层 JSON 解析不出来 → 结果文本退回原 stdout、遥测 {}，不影响调用方照旧处理。
    `cwd` 缺省＝固定空目录（不读仓里 CLAUDE.md）；应答员要读仓，传仓根并用 `extra_argv`
    带 `--disallowedTools` / `--add-dir`。`scrub_session`：不继承交互会话的变量（单队研究用）。"""
    proc = _run_claude_proc(system_prompt, stdin, model=model, allowed_tools=allowed_tools,
                            max_turns=max_turns, timeout=timeout, output_format="json",
                            cwd=cwd, extra_argv=extra_argv,
                            env=claude_env(scrub_session=True) if scrub_session else None)
    text, meta = parse_claude_json_output(proc.stdout)
    if proc.returncode != 0 and (proc.stderr or "").strip():
        text = f"{text}\n[stderr] {proc.stderr.strip()[-STDERR_TAIL:]}"
    return proc.returncode, text, meta


def parse_claude_json_output(stdout: str) -> tuple[str, dict]:
    """`claude -p --output-format json` 的 stdout → (result 文本, 遥测 dict)；
    不是 JSON → (原文, {})；是 JSON 但没有 result（出错、预算截断）→ (原文, 遥测)——成本照记。"""
    try:
        doc = json.loads(stdout)
    except (ValueError, TypeError):
        return stdout, {}
    if not isinstance(doc, dict):
        return stdout, {}
    usage = doc.get("usage") if isinstance(doc.get("usage"), dict) else {}
    model_usage = doc.get("modelUsage") if isinstance(doc.get("modelUsage"), dict) else {}
    duration_ms = doc.get("duration_ms")
    meta = {
        "model": _main_model(model_usage),
        "duration_s": round(float(duration_ms) / 1000, 1) if duration_ms is not None else None,
        "input_tokens": usage.get("input_tokens"),
        "cache_read_input_tokens": usage.get("cache_read_input_tokens"),
        "cache_creation_input_tokens": usage.get("cache_creation_input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "cost_usd": doc.get("total_cost_usd"),
        # 轮数（2026-10-27 P1）：json 输出不带工具调用明细，num_turns 是「搜了几次」的最近代理
        "num_turns": doc.get("num_turns"),
        # WebSearch 次数（2026-11-16）：只有 modelUsage.<模型>.webSearchRequests 可靠——
        # usage.server_tool_use 实测搜过也是 0；不含 WebFetch。旧输出没有这个键 → None
        "web_searches": _web_searches(model_usage),
        # 逐模型花费（2026-12-22）：打开网页时 CLI 用小模型读页，主模型一个名字看不出来
        "model_costs": {name: usage_.get("costUSD") for name, usage_ in model_usage.items()
                        if isinstance(usage_, dict)},
    }
    # 2026-11 S4：失败形状与结构化输出（--json-schema）；只在出现时加键，旧输出的 meta 不变
    for key in ("is_error", "subtype", "structured_output"):
        if key in doc:
            meta[key] = doc[key]
    if "result" not in doc:
        return stdout, meta
    return str(doc.get("result") or ""), meta


def _main_model(model_usage: dict) -> str | None:
    """modelUsage 里的主模型：费用最大的那个，费用一样再比输出 token，都没有才按出现顺序。

    2026-12-19：此前取第一个键；CLI 会顺带调辅助小模型（Haiku），它排在前面时整场被记成
    Haiku——26186 七场、26185 场 4、26187 场 9 的研究都是 Fable 量级的费用（$3.7–7.4、
    1.7–2.3 万输出 token）却记成 claude-haiku-5-5。"""
    def weight(item: tuple[int, tuple[str, object]]) -> tuple[float, float, int]:
        index, (_, usage) = item
        usage = usage if isinstance(usage, dict) else {}
        cost = usage.get("costUSD")
        out = usage.get("outputTokens")
        return (float(cost) if isinstance(cost, int | float) else 0.0,
                float(out) if isinstance(out, int | float) else 0.0,
                -index)
    if not model_usage:
        return None
    return max(enumerate(model_usage.items()), key=weight)[1][0]


def _web_searches(model_usage: dict) -> int | None:
    counted = [usage["webSearchRequests"] for usage in model_usage.values()
               if isinstance(usage, dict) and "webSearchRequests" in usage]
    return sum(int(n) for n in counted) if counted else None


def _run_claude_proc(system_prompt: str, stdin: str, *, model: str | None, allowed_tools: str,
                     max_turns: str, timeout: int, output_format: str,
                     cwd: str | None = None, extra_argv: tuple[str, ...] = (),
                     env: dict[str, str] | None = None):
    import subprocess

    argv = [claude_bin(), "-p", *model_argv(model), "--system-prompt", system_prompt,
            "--allowedTools", allowed_tools, "--max-turns", str(max_turns),
            "--output-format", output_format, *extra_argv]
    return subprocess.run(argv, input=stdin, capture_output=True, text=True,
                          timeout=timeout, cwd=cwd or neutral_cwd(),
                          env=claude_env() if env is None else env, check=False)


def neutral_cwd() -> str:
    """`claude -p` 的工作目录：**固定**的空目录（不是每次新建的临时目录）。

    空目录是为了不读仓里的 CLAUDE.md；固定是为了提示缓存——CLI 把 cwd 写进它自己的
    上下文前缀，每次换目录前缀就变，我方 ~1.85 万 token 的系统提示每场重建缓存
    （2026-10-26 对照：随机目录两次 cache_read 18.6k/创建 18.4k $0.15；固定目录第二次
    cache_read 37.1k/创建 0 $0.0075）。"""
    path = Path(tempfile.gettempdir()) / "nutmeg-claude-neutral"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def model_argv(name: str | None) -> list[str]:
    name = (name or "").strip()
    return ["--model", name] if name else []


def model_label(name: str | None) -> str:
    name = (name or "").strip()
    return name or INHERIT


def logic_model() -> str:
    from nutmeg.config.settings import get_settings

    return get_settings().model_logic


def research_model() -> str:
    from nutmeg.config.settings import get_settings

    return get_settings().model_research


def judgment_model() -> str:
    """判断档（追问、解读句、应答员）：没单独配就沿用逻辑层。"""
    from nutmeg.config.settings import get_settings

    settings = get_settings()
    return settings.model_judgment or settings.model_logic


def judgment_fallback_model() -> str:
    from nutmeg.config.settings import get_settings

    return get_settings().model_judgment_fallback


def factcheck_model() -> str:
    """核验档（事实核验）：没单独配就沿用逻辑层。"""
    from nutmeg.config.settings import get_settings

    settings = get_settings()
    return settings.model_factcheck or settings.model_logic


def with_limit_fallback(run, primary: str, fallback: str):
    """`run(模型) → (退出码, 文本, …)`。主模型撞到额度用尽且配了另一个回退模型 → 用回退再跑一次；
    登录失效等别的失败原样返回。"""
    result = run(primary)
    if fallback and fallback != primary and result[0] != 0 and is_limit_failure(result[1] or ""):
        return run(fallback)
    return result


def research_fallback_model() -> str:
    """深研主模型额度用尽时的回退模型；空串＝不回退。"""
    from nutmeg.config.settings import get_settings

    return get_settings().model_research_fallback


def research_effort() -> str:
    from nutmeg.config.settings import get_settings

    return get_settings().research_effort


def reader_model() -> str:
    """系统一读者（判断 rubric 两读 / 历史重打分）。"""
    from nutmeg.config.settings import get_settings

    return get_settings().model_reader


def auth_check(*, run=None) -> dict:
    """无人值守认证自检：token 文件状态 + 真调一次 `claude -p`。**报告里永远没有 token。**"""
    import subprocess
    import tempfile
    import time

    run = run or subprocess.run
    path = token_file()
    exists = path.is_file()
    env = claude_env()          # 顺带把过宽的文件权限收紧
    stat = path.stat() if exists else None
    with tempfile.TemporaryDirectory() as neutral:
        proc = run([claude_bin(), "-p", "--max-turns", "1", "--output-format", "text"],
                   input="reply with the single word ok", capture_output=True, text=True,
                   timeout=120, cwd=neutral, env=env, check=False)
    output = f"{proc.stdout or ''}\n{proc.stderr or ''}"
    explicit = bool(os.environ.get(TOKEN_ENV))
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "auth_failure": is_auth_failure(output),
        "source": ("env" if explicit else
                   "token_file" if TOKEN_ENV in env else "inherited_login"),
        "file": str(path),
        "file_exists": exists,
        "file_mode": f"{stat.st_mode & 0o777:o}" if stat else None,
        "file_age_days": int((time.time() - stat.st_mtime) // 86400) if stat else None,
        "detail": "" if proc.returncode == 0 else output.strip()[:200],
    }
