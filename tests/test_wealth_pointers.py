"""财富指针不许悬空（2026-11-23 项目升级）。

项目的价值在账本、可复跑的证据和已证伪的结论。归属账与 SOP 三件套用路径和常量名指向它们；
谁把证据文档、预筛脚本或常量删了、挪了而没改指针，这里在提交时就失败，而不是等到有人想复跑
才发现找不到。撞上了：要么把指针改到新位置（归档也算，写归档后的路径），要么确认这条结论
已不需要并从账里删掉那一行。
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOP = ROOT / "docs" / "sop"
LEDGER = SOP / "OWNERSHIP.md"
# 账里的简写前缀 → 仓内目录
PREFIXES = {
    "evidence/": "docs/superpowers/evidence/",
    "plans/": "docs/superpowers/plans/",
    "specs/": "docs/superpowers/specs/",
}
ROOTS = ("docs/", "experiments/", "scripts/", "nutmeg/", "tests/", ".claude/", ".agents/")
_CODE = re.compile(r"`([^`\n]+)`")
_PATH = re.compile(r"^[\w./*<>\-]+\.(?:md|py|json|jsonl)(?:#[\w\-]+)?$")
_ATTR = re.compile(r"^([a-z_]+(?:/[a-z_]+)*)\.([A-Za-z_][A-Za-z0-9_]*\*?)$")
# 每天 10:45 闭环重建、不入库的产物：文档可以点名，仓里不必有
GENERATED = {"experiments/corpus-v2.json"}
# 常量所在模块的查找顺序（账里只写模块短名）
MODULE_DIRS = ("nutmeg/decision", "nutmeg/agent", "nutmeg/gym", "nutmeg/ontology/actions",
               "nutmeg/ontology/rsi", "nutmeg")


def _spans(path: Path) -> list[str]:
    return _CODE.findall(path.read_text(encoding="utf-8"))


def _resolve(token: str) -> list[Path] | None:
    """账里的一个路径写法 → 仓内匹配到的文件；不是仓内路径写法 → None。"""
    token = token.split("#")[0]
    for short, full in PREFIXES.items():
        if token.startswith(short):
            token = full + token[len(short):]
            break
    if not token.startswith(ROOTS) or "<" in token or token in GENERATED:
        return None                  # `<期>-packet.md` 这类是数据目录里的模式，不是仓内文件
    return sorted(ROOT.glob(token)) if "*" in token else (
        [ROOT / token] if (ROOT / token).exists() else [])


def _module_file(module: str) -> Path | None:
    for base in MODULE_DIRS:
        candidate = ROOT / base / f"{module}.py"
        if candidate.is_file():
            return candidate
    return None


def test_every_evidence_and_script_the_ownership_ledger_names_still_exists() -> None:
    missing = []
    for token in _spans(LEDGER):
        if not _PATH.match(token):
            continue
        found = _resolve(token)
        if found is not None and not found:
            missing.append(token)
    assert not missing, "归属账指向的文件不在了（改指针或删这一行）：\n" + "\n".join(missing)


def test_every_constant_the_ownership_ledger_names_still_exists() -> None:
    missing = []
    for token in _spans(LEDGER):
        match = _ATTR.match(token)
        if not match:
            continue
        module, name = match.group(1), match.group(2)
        path = _module_file(module)
        if path is None or name in ("py", "md", "json", "jsonl"):
            continue                 # `betslip preview` 之类不是「模块.常量」
        needle = name.rstrip("*")
        if not re.search(rf"\b{re.escape(needle)}", path.read_text(encoding="utf-8")):
            missing.append(f"{token}（{path.relative_to(ROOT)}）")
    assert not missing, "归属账点名的常量或函数不在了：\n" + "\n".join(missing)


def test_sop_documents_do_not_point_at_missing_repo_files() -> None:
    """三件套、事故档与归档规则表里写到的仓内路径都要在（数据目录下的运行文件不在此列）。"""
    missing = []
    for doc in sorted(SOP.glob("*.md")):
        for token in _spans(doc):
            if not _PATH.match(token):
                continue
            found = _resolve(token)
            if found is not None and not found:
                missing.append(f"{doc.name}: {token}")
    assert not missing, "SOP 文档指向的仓内文件不在了：\n" + "\n".join(missing)


def test_registered_experiments_keep_their_source_documents() -> None:
    """登记原件的 `source_doc` 是这条实验凭什么登记的出处，归档时不许把它挪丢。"""
    import json

    missing = []
    for path in sorted((ROOT / "experiments" / "registry").glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        source = str(doc.get("source_doc") or "").split("#")[0].strip()
        if source.startswith((".nutmeg-data", "http")):
            continue                 # 生产数据里的出处（某期分析包、记分牌的某一格）不在仓内
        if source and not (ROOT / source).exists():
            missing.append(f"{path.name}: {source}")
    assert not missing, "登记原件的 source_doc 指向的文件不在了：\n" + "\n".join(missing)
