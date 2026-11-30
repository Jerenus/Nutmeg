"""同一推导只许一处实现（2026-10-08 第二轮瘦身的守卫）。

第二轮瘦身发现同一件事各算一份的地方已经算出分歧：赛果六处（内核比 jc-results 少 27 场）、
channel-map 十处（10-05 修的两个缺口）、去水四处（一份遇 0 赔率除零）。B 波把它们收进下表的
「唯一实现」；这个测试让第七份副本在提交时就失败，而不是等复盘才发现。

范围：`nutmeg/`、`scripts/`、`experiments/` 里所有 import 了 nutmeg 的文件。不 import nutmeg 的脚本
（如 `scripts/jczq_result_backfill.py`）按设计自成一体——包坏了它们照样跑——不在守卫内。
撞上了：改用唯一实现；确有不同契约，在 ALLOWED 里写明理由。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCANNED = ("nutmeg", "scripts", "experiments")

# 规则名 → (唯一实现所在文件, 该用的名字)
HOMES = {
    "devig": ("nutmeg/data/prices.py", "devig / devig_rounded / devig_power"),
    "outcome_90": ("nutmeg/decision/match_results.py", "outcome_90"),
    "brier": ("nutmeg/decision/scoring.py", "brier"),
    "read_json": ("nutmeg/decision/files.py", "read_json"),
    "channel_map": ("nutmeg/decision/zucai_identity.py", "load_channel_map"),
    "closing_issues": ("nutmeg/decision/zucai_identity.py", "closing_issues"),
    # 2026-11-23：无参的 datetime.now() / date.today() 跟着机器时区切日、归月，也并进这条
    "beijing_tz": ("nutmeg/decision/bj_time.py",
                   "BJ / aware / parse_bj / today_bj / wall_bj（或 datetime.now(BJ)）"),
    "browser_ua": ("nutmeg/data/http.py", "BROWSER_UA / *_HEADERS"),
    "claude_cli": ("nutmeg/decision/claude_models.py", "claude 可执行文件解析"),
    # 2026-10-13 补三条：ARCHITECTURE §1 列为共享、此前没守
    "board_rows": ("nutmeg/decision/board_rows.py", "jczq_rows"),
    "sporttery_board": ("nutmeg/data/sporttery_board.py", "flatten / selling_rows"),
    # 2026-10-30 Task 10.1：止损「实质余量」在预审、账房、当日报告各算一份，报错 ≥6 次
    "effective_room": ("nutmeg/decision/bankroll.py", "with_pending / precheck.month_brake"),
    # 2026-11-18 整理：实票结算与回放各算一份足彩中奖注数，作废场与任九超 9 场两种情形已分叉
    "winning_notes": ("nutmeg/decision/betslip.py", "winning_notes"),
    "league_group": ("nutmeg/decision/crowd_source.py", "league_group"),
    # 2026-11-19：足彩开奖串进结算只走一处，作废场 `*` → {"void": True} 的换算不许第二份
    "settle_results": ("nutmeg/decision/zucai_official.py", "settle_results"),
    # 2026-11-23 项目升级：「临时文件 + os.replace」七处各写一份（临时名固定，两个写手会互相截断），
    # 记分牌等多写手文件则直接 write_text；原子写与读改写锁收到一处
    "atomic_write": ("nutmeg/decision/files.py", "write_text_atomic / locked"),
    # 档位线三处各写一份，恰在线上的场已经算出两个档（0.57 一处给 b、一处给 C）
    "tier_lines": ("nutmeg/decision/tier_edge.py", "TIER_LINES / TIER_LINE / read_tier_of"),
    # 足彩两渠道的元组八处手抄；进球彩加进来以后「不是竞彩」不再等于「是足彩」
    "zucai_channels": ("nutmeg/decision/betslip.py", "ZUCAI_CHANNELS"),
}

# 函数名规则：在唯一实现之外定义这些名字＝又写了一份
FUNCTION_NAMES = {
    "devig": {"devig", "_devig", "devig_rounded", "devig_power"},
    "outcome_90": {"outcome_90", "_outcome_90", "_result_code", "result_code"},
    "brier": {"brier", "_brier"},
    "read_json": {"read_json", "_read_json", "_load_json"},
    "channel_map": {"load_channel_map", "_load_channel_map", "_read_channel_map"},
    "closing_issues": {"closing_issues", "_closing_issues", "issues_closing_today"},
    "board_rows": {"jczq_rows", "_jczq_rows"},
    "sporttery_board": {"selling_rows", "_selling_rows", "flatten_board", "_flatten_board",
                        "_flatten_sporttery", "flatten_sporttery"},
    "effective_room": {"with_pending", "_with_pending", "effective_room", "_effective_room"},
    "winning_notes": {"winning_notes", "_winning_notes"},
    "league_group": {"league_group", "_league_group", "_group"},
    "settle_results": {"settle_results", "_settle_results", "draw_results", "_draw_results"},
    "tier_lines": {"read_tier_of", "_read_tier_of"},
}

# 只管 `nutmeg/` 的规则：`experiments/`、`scripts/` 里的回测与预筛脚本是证据原件，
# 冻结的是当时的口径（样本表的档位列、10-12 票形回测的分档），现役常量改了它们不跟着变
PACKAGE_ONLY = {"tier_lines", "zucai_channels"}
# 无参时钟只管 `nutmeg/`：脚本里拿它起运行编号、打日志时间戳的不算
PACKAGE_ONLY_WHAT = ("datetime.now()", "_datetime.now()", "date.today()", "_date.today()")

# 确有不同契约的例外：(规则, 文件) → 理由
ALLOWED = {
    ("brier", "nutmeg/analytics/scoring.py"):
        "内核 calibrate 的分布对分布 Brier（y 是分布），与对一个开出面打分的契约不同",
    ("channel_map", "nutmeg/decision/zucai_prep.py"):
        "备料是写 .auto 表的一方，对齐时只认人工表，不能读自己写出的 .auto",
    ("atomic_write", "nutmeg/agent/workers/packet_drafter.py"):
        "草稿目录整目录改名落位（临时目录 → 终名），不是单文件重写",
    ("board_rows", "experiments/corpus_build.py"):
        "语料行以 jc-results 已结算场为主键、跨日找盘并带结果，与当日板面行不同契约（同名而已）",
}

_CHANNEL_MAP_FILE = re.compile(r"channel-map.*\.json")


def _files() -> list[Path]:
    out = []
    for top in SCANNED:
        for path in sorted((ROOT / top).rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            out.append(path)
    return out


def _imports_nutmeg(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("nutmeg"):
            return True
        if isinstance(node, ast.Import) and any(a.name.startswith("nutmeg") for a in node.names):
            return True
    return False


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list):
            for stmt in body:
                if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
                    ids.add(id(stmt.value))
    return ids


def _pending_stake(expr: ast.AST) -> bool:
    """`… - pending["stake"]`、`… - float(pend.get("stake") or 0)` 这类：减的是待结票的注金。"""
    for node in ast.walk(expr):
        base = None
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) \
                and node.slice.value == "stake":
            base = node.value
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "get" and node.args \
                and isinstance(node.args[0], ast.Constant) and node.args[0].value == "stake":
            base = node.func.value
        if isinstance(base, ast.Name) and "pend" in base.id:
            return True
    return False


_B_LINE, _B_UPPER = {0.57, 57, 57.0}, {0.65, 65, 65.0}


def _literal_values(node: ast.AST) -> list:
    return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant)]


_CLOCK_NAMES = {"datetime", "_datetime", "date", "_date"}


def _naive_clock(tree: ast.AST) -> list[tuple[int, str]]:
    """无参的 `datetime.now()`（后面没接 `.astimezone()`）与 `date.today()`：切日跟着机器时区走。"""
    converted = {id(node.func.value) for node in ast.walk(tree)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                 and node.func.attr == "astimezone"}
    out = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in _CLOCK_NAMES and not node.args and not node.keywords):
            continue
        if node.func.attr == "today" or (node.func.attr == "now" and id(node) not in converted):
            out.append((node.lineno, f"{node.func.value.id}.{node.func.attr}()"))
    return out


def _hits(path: Path, tree: ast.AST) -> list[tuple[str, int, str]]:
    hits: list[tuple[str, int, str]] = []
    docstrings = _docstring_nodes(tree)
    hits += [("beijing_tz", line, what) for line, what in _naive_clock(tree)]
    for node in ast.walk(tree):
        if isinstance(node, (ast.Tuple, ast.List, ast.Set, ast.Dict)):
            values = _literal_values(node)
            numbers = {v for v in values if isinstance(v, int | float) and not isinstance(v, bool)}
            if numbers & _B_LINE and numbers & _B_UPPER:
                hits.append(("tier_lines", node.lineno, "档位线字面量（57 与 65 同在一个容器里）"))
            if isinstance(node, (ast.Tuple, ast.List, ast.Set)) and len(node.elts) == 2 \
                    and sorted(map(str, values)) == ["renjiu", "shengfucai"]:
                hits.append(("zucai_channels", node.lineno, '("renjiu", "shengfucai") 字面量'))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for rule, names in FUNCTION_NAMES.items():
                if node.name in names:
                    hits.append((rule, node.lineno, f"def {node.name}"))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Sub) and _pending_stake(
                node.right):
            hits.append(("effective_room", node.lineno, "净值减待结注金"))
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            args = [a.value for a in node.args if isinstance(a, ast.Constant)]
            if name == "ZoneInfo" and "Asia/Shanghai" in args:
                hits.append(("beijing_tz", node.lineno, 'ZoneInfo("Asia/Shanghai")'))
            if name == "timedelta" and any(
                k.arg == "hours" and isinstance(k.value, ast.Constant) and k.value.value == 8
                for k in node.keywords
            ):
                hits.append(("beijing_tz", node.lineno, "timedelta(hours=8)"))
            if name == "which" and "claude" in args:
                hits.append(("claude_cli", node.lineno, 'which("claude")'))
            if name in ("replace", "rename") and isinstance(func, ast.Attribute) \
                    and isinstance(func.value, ast.Name) and func.value.id == "os":
                hits.append(("atomic_write", node.lineno, f"os.{name}"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in docstrings:
                continue
            if "Mozilla/5.0" in node.value:
                hits.append(("browser_ua", node.lineno, "Mozilla/5.0 UA literal"))
            if _CHANNEL_MAP_FILE.search(node.value):
                hits.append(("channel_map", node.lineno, f"path literal {node.value!r}"))
    return hits


def test_each_derivation_has_exactly_one_implementation() -> None:
    violations = []
    for path in _files():
        rel = path.relative_to(ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if not rel.startswith("nutmeg/") and not _imports_nutmeg(tree):
            continue  # 自成一体的脚本，见模块说明
        for rule, line, what in _hits(path, tree):
            home, name = HOMES[rule]
            if rel == home or (rule, rel) in ALLOWED:
                continue
            if rule in PACKAGE_ONLY and not rel.startswith("nutmeg/"):
                continue
            if what in PACKAGE_ONLY_WHAT and not rel.startswith("nutmeg/"):
                continue
            violations.append(f"{rel}:{line}: {what} — 改用 {home} 的 {name}"
                              "（确属不同契约就在 ALLOWED 写明理由）")
    assert not violations, "同一推导出现第二份实现：\n" + "\n".join(violations)


def test_every_home_still_holds_its_implementation() -> None:
    for rule, (home, _name) in HOMES.items():
        path = ROOT / home
        assert path.is_file(), f"{rule}: 唯一实现文件 {home} 不见了"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        assert rule in {hit[0] for hit in _hits(path, tree)}, f"{rule}: {home} 里已找不到它的实现"


def test_allowed_exceptions_are_still_needed() -> None:
    """例外表不许变成垃圾场：对应文件里已经没有那条命中了，就把例外删掉。"""
    for rule, rel in ALLOWED:
        path = ROOT / rel
        assert path.is_file(), f"ALLOWED 里的 {rel} 已不存在"
        rules = {hit[0] for hit in _hits(path, ast.parse(path.read_text(encoding="utf-8")))}
        assert rule in rules, f"ALLOWED[{rule}, {rel}] 已无命中，删掉这条例外"


def test_detector_flags_a_reintroduced_copy() -> None:
    source = '''
"""docstring mentioning 1-channel-map.json and Mozilla/5.0 is fine"""
from zoneinfo import ZoneInfo
def devig(odds):
    return odds
BJ = ZoneInfo("Asia/Shanghai")
UA = "Mozilla/5.0 (X11)"
PATH = "26135-channel-map.json"
import os
os.replace("a.tmp", "a")
LINES = (("A", 80.0), ("B", 65.0), ("b", 57.0), ("C", 45.0))
if channel in ("renjiu", "shengfucai"):
    pass
from datetime import date, datetime
stamp = datetime.now().astimezone().isoformat()
'''
    rules = {hit[0] for hit in _hits(Path("x.py"), ast.parse(source))}
    assert rules == {"devig", "beijing_tz", "browser_ua", "channel_map", "atomic_write",
                     "tier_lines", "zucai_channels"}
    clock = ast.parse("from datetime import date, datetime\na = datetime.now()\nb = date.today()\n"
                      "c = datetime.now().astimezone()\nd = datetime.now(BJ)\n")
    assert [what for _line, what in _naive_clock(clock)] == ["datetime.now()", "date.today()"]


# —— S5 执行者守卫（2026-11-17）：不推、不答、不碰钱；探索员等 season.py ——————————————
def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{a.name}" for a in node.names)
        elif isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
    return names


S5_WORKERS = sorted((ROOT / "nutmeg" / "agent" / "workers").glob("*.py")) + [
    ROOT / "nutmeg" / "decision" / "nominate.py"]
# 名字按 2026-11-17 仓库实况：登记实票＝betslip.register_slip / precheck.register_reviewed，
# 期前定额＝bankroll.write_precommit，提案答复/改条款/执行＝proposals.answer/terms/done/expire
S5_FORBIDDEN = ("nutmeg.notifications", "nutmeg.decision.proposals.answer",
                "nutmeg.decision.proposals.terms", "nutmeg.decision.proposals.done",
                "nutmeg.decision.proposals.expire", "nutmeg.decision.proposals.inbox",
                "nutmeg.decision.proposals.pending_count", "nutmeg.decision.betslip",
                "nutmeg.decision.precheck", "nutmeg.decision.bankroll.write_precommit",
                "nutmeg.decision.arena", "nutmeg.agent.router", "nutmeg.agent.jobs")
# 模块级 import（`from nutmeg.decision import proposals`）之后的属性调用也要拦
S5_FORBIDDEN_ATTRS = {"proposals": {"answer", "terms", "done", "expire"},
                      "notify": None, "register_slip": None, "register_reviewed": None,
                      "write_precommit": None}
# 不含「rsi register」：nominate.py 的文档与候选清单备注要写明「不能 rsi register --from-trial」
S5_FORBIDDEN_TEXT = ("launchctl", "inbox answer", "rsi deploy", "betslip register")


def _forbidden_calls(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            allowed = S5_FORBIDDEN_ATTRS.get(node.value.id, set())
            if allowed is not None and node.attr in allowed:
                hits.append(f"{node.value.id}.{node.attr}")
        if isinstance(node, ast.Name) and node.id in S5_FORBIDDEN_ATTRS \
                and S5_FORBIDDEN_ATTRS[node.id] is None:
            hits.append(node.id)
    return hits


def test_s5_workers_never_push_answer_or_touch_money():
    assert S5_WORKERS[0].parent.name == "workers"                 # 目录在：守卫不是空转
    for path in S5_WORKERS:
        if not path.exists():
            continue
        names = _imports(path)
        bad = [n for n in names if n.startswith(S5_FORBIDDEN)]
        assert not bad, f"{path.name} import 了 {bad}"
        assert not _forbidden_calls(path), f"{path.name} 调了 {_forbidden_calls(path)}"
        text = path.read_text(encoding="utf-8")
        assert not [s for s in S5_FORBIDDEN_TEXT if s in text], path.name
        if path.parent.name == "workers":
            assert "subprocess" not in names or path.name == "packet_sections.py", path.name


def test_s5_drafter_never_names_the_live_packet_as_a_write_target():
    """起草员只写 `zucai/drafts/<期>/`：它的源码里 live 包文件名只许出现在
    「存在就跳过 / 接手标记」里；转正（`packet_stats.promote`）是唯一写 live 包的地方，
    且只给人用。"""
    text = (ROOT / "nutmeg" / "agent" / "workers" / "packet_drafter.py").read_text("utf-8")
    lines = [line for line in text.splitlines() if '{issue}-packet.' in line]
    assert lines
    for line in lines:
        assert ".exists()" in line or "_write(tmp /" in line, line


def test_s5_guard_really_catches_a_violation(tmp_path):
    """守卫自己要能失败：造一个违规文件，三种拦法各中一次。"""
    bad = tmp_path / "bad.py"
    bad.write_text("from nutmeg.decision import proposals\nproposals.answer(1, 2, 'sign')\n"
                   "import subprocess\nsubprocess.run(['launchctl', 'load'])\n", "utf-8")
    assert _forbidden_calls(bad) == ["proposals.answer"]
    assert "launchctl" in bad.read_text("utf-8")
    assert "nutmeg.decision.proposals" in _imports(bad)


def test_no_explorer_module_until_season_machinery_exists():
    """S5.2 暂缓：season.py 落地前不许出现探索员（它没有合法的准入路径）。"""
    assert not (ROOT / "nutmeg" / "decision" / "arena" / "explorer.py").exists() or \
        (ROOT / "nutmeg" / "decision" / "arena" / "season.py").exists()
