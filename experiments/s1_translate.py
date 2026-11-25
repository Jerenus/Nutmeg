#!/usr/bin/env python
"""系统一：把历史深研的中文文字译成英文，进训练样本（2026-11-24，Jun 定系统一全程英文）。

只动样本的 `input` 一侧：研究块里含汉字的字符串，加上主队、客队、赛事三个名字。形状不变、
枚举值不动。译文记在一份账里（`experiments/s1-research-en.jsonl`），每条带中文原文的指纹；
原文变了指纹对不上，样本脚本拒绝使用旧译文。这是翻译已经写下的赛前文字，不是给过去的比赛
补做深研；译者只看到赛前输入，赛后字段不出本机。

译者照 `experiments/s1-translate-instructions.md` 做（统一说明与固定词表，版本 `tr1`）；改了那份
说明就要升 `PROMPT`，新旧译文不混用。

子命令（都只要标准库）：
  chunks  从样本表切出待译的分片（账里已有且指纹一致的跳过）
  merge   收回译文、逐条核对、并入账

用法：uv run python experiments/s1_translate.py chunks --samples … --out-dir …
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
from pathlib import Path

LEDGER = Path("experiments/s1-research-en.jsonl")
PROMPT = "tr1"
NAMES = ("home", "away", "league")
_CJK = re.compile(r"[一-鿿]")


def _walk(node, where: str = ""):
    """按键名排序、列表按原顺序，逐个给出（位置, 字符串）。"""
    if isinstance(node, dict):
        for key in sorted(node):
            yield from _walk(node[key], f"{where}.{key}" if where else str(key))
    elif isinstance(node, list):
        for i, item in enumerate(node):
            yield from _walk(item, f"{where}[{i}]")
    elif isinstance(node, str):
        yield where, node


def zh_strings(block: dict) -> list[tuple[str, str]]:
    return [(where, text) for where, text in _walk(block) if _CJK.search(text)]


def apply(block: dict, en: list[str]) -> dict:
    """把译文按同样的顺序放回去；不含汉字的串与其余字段原样保留。"""
    want = len(zh_strings(block))
    if len(en) != want:
        raise ValueError(f"原文有 {want} 段中文，译文给了 {len(en)} 段")
    queue = iter(en)

    def swap(node):
        if isinstance(node, dict):
            done = {key: swap(node[key]) for key in sorted(node)}
            return {key: done[key] for key in node}
        if isinstance(node, list):
            return [swap(item) for item in node]
        if isinstance(node, str) and _CJK.search(node):
            return next(queue)
        return node

    return swap(copy.deepcopy(block))


def _source(row: dict) -> list[tuple[str, str]]:
    names = [(f"@{k}", str(row.get(k) or "")) for k in NAMES]
    return names + zh_strings(row["input"]["research"])


def src_sha(row: dict) -> str:
    text = json.dumps([zh for _, zh in _source(row)], ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def request(row: dict) -> dict:
    return {"id": row["id"], "fields": [{"k": str(i), "where": where, "zh": zh}
                                        for i, (where, zh) in enumerate(_source(row))]}


def entry(row: dict, answer: dict, *, translator: str, prompt: str, at: str) -> dict:
    fields, n = answer.get("fields") or {}, len(_source(row))
    lost = [str(i) for i in range(n) if not isinstance(fields.get(str(i)), str)]
    if lost or len(fields) != n:
        raise ValueError(f"{row['id']} 译文缺 {lost or '（多出了键）'}")
    return {"id": row["id"], "src_sha": src_sha(row), "en": [fields[str(i)] for i in range(n)],
            "translator": translator, "prompt": prompt, "at": at}


def english(row: dict, item: dict) -> tuple[dict, dict]:
    """账里的一条 → （三个英文名字, 英文研究块）。原文指纹对不上就拒绝。"""
    if item["src_sha"] != src_sha(row):
        raise ValueError(f"{row['id']} 的中文原文在翻译之后变了，译文作废，要重译")
    en = item["en"]
    names = dict(zip(NAMES, en[:len(NAMES)], strict=True))
    return names, apply(row["input"]["research"], en[len(NAMES):])


def cjk_share(text: str) -> float:
    """汉字占「汉字 + 字母数字」的比例（标点不计）。"""
    body = re.findall(r"[A-Za-z0-9\u4e00-\u9fff]", text)
    return len(_CJK.findall(text)) / len(body) if body else 0.0


def load_ledger(path: Path = LEDGER) -> dict:
    if not Path(path).exists():
        return {}
    with open(path, encoding="utf-8") as handle:
        return {item["id"]: item for item in map(json.loads, handle)}


def _research_rows(samples: Path) -> list[dict]:
    with open(samples, encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    return [r for r in rows if r["input"].get("has_research") and r["input"].get("research")]


def cmd_chunks(args) -> None:
    ledger = load_ledger(args.ledger)
    todo = [r for r in _research_rows(args.samples)
            if (ledger.get(r["id"]) or {}).get("src_sha") != src_sha(r)]
    todo.sort(key=lambda r: r["id"])
    args.out_dir.mkdir(parents=True, exist_ok=True)
    chunks, size = [[]], 0
    for row in todo:
        chars = sum(len(zh) for _, zh in _source(row))
        if chunks[-1] and size + chars > args.chars:
            chunks.append([])
            size = 0
        chunks[-1].append(request(row))
        size += chars
    chunks = [c for c in chunks if c]
    for k, chunk in enumerate(chunks):
        (args.out_dir / f"zh-{k:03d}.json").write_text(
            json.dumps(chunk, ensure_ascii=False, indent=0), encoding="utf-8")
    total = sum(len(f["zh"]) for c in chunks for req in c for f in req["fields"])
    print(f"待译 {len(todo)} 场、{total} 字，切成 {len(chunks)} 片 → {args.out_dir}")


def cmd_merge(args) -> None:
    rows = {r["id"]: r for r in _research_rows(args.samples)}
    ledger = load_ledger(args.ledger)
    answers, broken = {}, []
    for path in sorted(args.in_dir.glob("en-*.json")):
        try:
            for item in json.loads(path.read_text(encoding="utf-8")):
                answers[item["id"]] = item
        except (ValueError, KeyError, TypeError) as exc:
            broken.append(f"{path.name}: {exc}")
    added, bad = 0, []
    for sid, answer in answers.items():
        if sid not in rows:
            bad.append(f"{sid}: 样本表里没有这个编号")
            continue
        try:
            item = entry(rows[sid], answer, translator=args.translator, prompt=PROMPT, at=args.at)
        except ValueError as exc:
            bad.append(str(exc))
            continue
        heavy = [i for i, text in enumerate(item["en"]) if cjk_share(text) > args.max_cjk]
        empty = [i for i, (text, (_, zh)) in enumerate(zip(item["en"], _source(rows[sid]),
                                                           strict=True)) if zh and not text.strip()]
        if heavy or empty:
            bad.append(f"{sid}: 第 {heavy + empty} 段没译（仍是中文或为空）")
            continue
        ledger[sid] = item
        added += 1
    have = [sid for sid, row in rows.items()
            if (ledger.get(sid) or {}).get("src_sha") == src_sha(row)]
    with open(args.ledger, "w", encoding="utf-8") as handle:
        for sid in sorted(ledger):
            handle.write(json.dumps(ledger[sid], ensure_ascii=False) + "\n")
    print(f"收回 {len(answers)} 场，入账 {added} 场；账里可用 {len(have)} / {len(rows)} 场；"
          f"坏文件 {len(broken)}，被拒 {len(bad)}")
    for line in (broken + bad)[:12]:
        print("  ", line)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, func in (("chunks", cmd_chunks), ("merge", cmd_merge)):
        p = sub.add_parser(name)
        p.add_argument("--samples", type=Path, required=True)
        p.add_argument("--ledger", type=Path, default=LEDGER)
        p.add_argument("--out-dir", type=Path)
        p.add_argument("--in-dir", type=Path)
        p.add_argument("--chars", type=int, default=22000)
        p.add_argument("--translator", default="claude-sonnet（会话内子任务）")
        p.add_argument("--at", default="")
        p.add_argument("--max-cjk", type=float, default=0.3)
        p.set_defaults(func=func)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
