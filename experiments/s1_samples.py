#!/usr/bin/env python
"""系统一训练样本构建器（2026-11-23；Jun 定的格式）。

一套格式，两种来源：
  · 外部场（football-data 联赛表）：输入只有赛前的东西——赛前均价、大小球均价；深研块留空；
  · 深研场（`decision-samples-v1.jsonl` 里研究早于开球且可证明的场）：同样的输入，再加深研块。
标签一律只来自赛后比分，由 `nutmeg.decision.match_types.label_post` 按类型表打。

隔离是硬规则，不靠自觉：
  · 样本分 `input` 与 `post` 两半，`assert_isolated` 逐键检查赛后字段没有进 `input`；
  · 深研块不带分析员的结论（表态、信心、belief、对结果与价格的判断题），只带观察与事实；
  · 研究的 `captured_at` 不早于开球、或早晚无法证明的，整场不收——**绝不给过去的比赛事后补做深研**；
  · 外部场用赛前均价，不用收盘价（收盘含临场首发，比深研时看到的晚）。
进球类的价两边都要有：外部场用大小球 2.5 均价；深研场用当天体彩板面的总进球分布（`ttg`），
「大 2.5」＝总进球 ≥3 的概率（`over25_src` 记来源，两种价的水位不同，不能当同一个数用）。
早期研究没有问题表答案的，取读者 B 对同一份赛前证据的侧车答案（`answers_src` 记是谁答的）；
风格对位与战术剧本当时没写的就空着，不事后补写。
切分只按时间（Jun 2026-11-23 定）：测试＝一个整月（默认 2026-11）；测试月之前的全部是训练；
之后的记 later（留给下一个测试月）。两个来源用同一个切分，同一场比赛不会一份在训练、一份在测试。
不单独留验证段——深研场太少，留一段就少一段训练；调参用轮换：训练行按比赛日分成 5 折
（`fold`），同一天的比赛永远在同一折。
外部场只取近几个赛季（默认 2024/25 起），并给训练行加权：深研场的权重＝外部训练场数 ÷ 深研训练
场数，两边总权重相等，深研场不会被淹没。
测试月的主读数用 `test_pairs`：同一批深研场，一份带深研块、一份遮掉深研块，成对比较。

用法：uv run python experiments/s1_samples.py --out <样本.jsonl> [--test-month 2026-11]
"""
from __future__ import annotations

import argparse
import copy
import csv
import importlib.util
import json
from datetime import date, datetime
from pathlib import Path

from nutmeg.decision import match_types as mt
from nutmeg.decision.bj_time import aware
from nutmeg.decision.rubric_reader import sidecar_path
from nutmeg.decision.s1_market import before as _before
from nutmeg.decision.s1_market import lottery_ttg
from nutmeg.decision.s1_model import TEXT_FIELDS, market_line, text_block

TEST_MONTH = "2026-11"
FOLDS = 5
FD_FROM = "2425"
"""外部场从哪个赛季起收。再早的比赛离现在的市场太远，量又会淹没深研场。"""
POST_KEYS = frozenset({"post", "ft", "ht", "labels", "result", "face", "score", "FTHG", "FTAG",
                       "HTHG", "HTAG", "FTR", "HTR", "closing", "price_closing"})
"""这些键只许出现在 `post` 里。"""
RESEARCH_FACTS = ("anchor_side", "anchor_integrity", "hole_location", "directional_flags",
                  "nondirectional_flags", "crash_markers")
ANSWERS = ("F_absence_home", "F_absence_away", "F_suspension", "F_rotation", "F_goalkeeper",
           "F_venue", "O_other_event", "S_anchor_side", "S_spine_intact", "S_underdog_path",
           "S_draw_mode")
"""问题表里的事实与观察题。对结果、价格的判断题（翻车候选、死面、市场读法）是结论，不收。"""


def split_of(day: str, *, test_month: str = TEST_MONTH) -> str:
    if day[:7] == test_month:
        return "test"
    return "later" if day[:7] > test_month else "train"


def fold_of(day: str) -> int:
    """轮换验证的折号：只由比赛日决定，同一天的比赛在同一折。"""
    return date.fromisoformat(day).toordinal() % FOLDS


def _fair(odds: list[str | None]) -> dict | None:
    try:
        inv = [1 / float(o) for o in odds]
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    total = sum(inv)
    return {face: v / total for face, v in zip(mt.FACES, inv, strict=True)}


def _over(over: str | None, under: str | None) -> float | None:
    """大小球 2.5 的去水「大」概率。"""
    try:
        o, u = 1 / float(over), 1 / float(under)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return o / (o + u)


def _goals(row: dict, home: str, away: str) -> list[int] | None:
    try:
        return [int(float(row[home])), int(float(row[away]))]
    except (KeyError, TypeError, ValueError):
        return None


def _fd_day(text: str) -> str | None:
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(text.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


INPUT_KEYS = frozenset({"market", "market_line", "has_research", "research", "research_en",
                        "research_en_src"})
"""输入一侧只有这几样。`research_en` 与中文块同形，模型只读它；`market_line` 是市场块的一行英文。"""


def _meta(kickoff: str | None, research_at: str | None, research: dict | None,
          model: str | None) -> dict:
    """只记赛前的时刻与研究的版本信息——不进模型输入，用来复核隔离与分版本读数。"""
    lead = None
    if kickoff and research_at:
        lead = round((aware(kickoff) - aware(research_at)).total_seconds() / 3600, 1)
    fields = sorted(k for _, keys in TEXT_FIELDS for k in keys if (research or {}).get(k))
    return {"kickoff": kickoff, "research_at": research_at, "lead_hours": lead,
            "research_model": model, "sections": fields}


def _sample(*, sid: str, source: str, day: str, league, home, away, market: dict,
            research: dict | None, ht, ft, test_month: str, meta: dict | None = None) -> dict:
    split = split_of(day, test_month=test_month)
    return {
        "id": sid, "source": source, "day": day, "league": league, "home": home, "away": away,
        "split": split, "fold": fold_of(day) if split == "train" else None, "weight": 1.0,
        "meta": meta or _meta(None, None, None, None),
        "input": {"market": market, "market_line": market_line(market["fair"], market["over25"]),
                  "has_research": research is not None, "research": research,
                  "research_en": None, "research_en_src": None},
        "post": {"ht": ht, "ft": ft, "labels": mt.label_post(ht, ft, market["fair"])},
    }


def fd_samples(root: Path, *, test_month: str = TEST_MONTH,
               from_season: str = FD_FROM) -> list[dict]:
    """外部联赛表 → 样本。要有赛前均价与全场比分；半场比分缺就只是半场类标签为空。"""
    out = []
    for path in sorted(Path(root).glob("*/*.csv")):
        season, div = path.parent.name, path.stem
        if season < from_season:
            continue
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as handle:
            for i, row in enumerate(csv.DictReader(handle)):
                day = _fd_day(row.get("Date") or "")
                fair = _fair([row.get("AvgH"), row.get("AvgD"), row.get("AvgA")])
                ft = _goals(row, "FTHG", "FTAG")
                if not (day and fair and ft):
                    continue
                over = _over(row.get("Avg>2.5"), row.get("Avg<2.5"))
                market = {"fair": fair, "kind": "pre_match_avg", "over25": over,
                          "over25_src": "ou_avg" if over is not None else None, "ttg": None}
                out.append(_sample(sid=f"fd|{season}|{div}|{i}", source="fd", day=day, league=div,
                                   home=row.get("HomeTeam"), away=row.get("AwayTeam"),
                                   market=market, research=None, ht=_goals(row, "HTHG", "HTAG"),
                                   ft=ft, test_month=test_month))
    return out


def _answers(items) -> dict:
    items = items.get("items", items) if isinstance(items, dict) else {}
    return {k: (items[k].get("answer") if items[k].get("answer") is not None
                else items[k].get("p"))
            for k in ANSWERS if isinstance(items.get(k), dict) and not items[k].get("abstain")}


def research_block(research: dict, *, reader: dict | None = None) -> dict:
    """深研块：观察与事实。表态、信心、belief、判断题一概不带。
    `reader`：读者 B 的侧车答案。早期研究没有问题表，读者对着同一份赛前证据答过一遍——
    那是复读已经写下的东西，不是补做深研；分析员自己答过的以分析员为准。"""
    block: dict = text_block(research)          # 文字部分与每日打分共用一处（s1_model）
    block.update({k: research[k] for k in RESEARCH_FACTS
                  if research.get(k) not in (None, "", [], {})})
    sb = research.get("strength_balance") or {}
    if sb.get("verdict") not in (None, "", [], {}):
        block["verdict"] = sb["verdict"]
    path = sb.get("underdog_path")
    if isinstance(path, dict):
        block["underdog_path"] = {k: path.get(k) for k in ("side", "strength", "routes")}
    for src, items in (("analyst", research.get("rubric")), ("reader", reader)):
        answers = _answers(items)
        if answers:
            block.update(answers=answers, answers_src=src)
            break
    return block


def _reader_items(research_path: Path) -> dict | None:
    side = sidecar_path(research_path)
    if not side.exists():
        return None
    try:
        return (json.loads(side.read_text(encoding="utf-8")).get("b") or {}).get("items")
    except ValueError:
        return None


SCORES = Path("experiments/s1-scores.json")
"""补来的比分账（`experiments/s1_scores.py`）：官方只给胜平负的场，从公开赛事接口补的比分。"""


def _face(ft) -> str:
    return "3" if ft[0] > ft[1] else "0" if ft[0] < ft[1] else "1"


def _score(row: dict, scores: dict) -> tuple[list | None, list | None]:
    """这一行的（全场, 半场）比分：样本表自己有就用它；没有就查比分账，且必须与官方胜平负一致。"""
    result = row.get("result") or {}
    if result.get("ft"):
        return result["ft"], result.get("ht")
    extra = scores.get(str(row.get("key"))) or {}
    if extra.get("ft") and result.get("face") and _face(extra["ft"]) == result["face"]:
        return extra["ft"], extra.get("ht")
    return None, None


def own_samples(table: Path, data_dir: Path, *, test_month: str = TEST_MONTH,
                scores: dict | None = None) -> list[dict]:
    """样本表里研究可证明早于开球的场 → 样本。价格取研究当时的价，绝不取收盘价。
    `scores`：补来的比分账；None＝读 `experiments/s1-scores.json`（没有就当空）。"""
    if scores is None:
        scores = json.loads(SCORES.read_text(encoding="utf-8")) if SCORES.exists() else {}
    out = []
    with open(table, encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            meta = row.get("research") or {}
            ft, ht = _score(row, scores)
            if not (ft and meta.get("src") and meta.get("prospective") is True):
                continue
            if not _before(meta.get("captured_at"), row.get("kickoff")):
                continue
            fair, kind = (row.get("price_read_time") or {}).get("fair"), "read_time"
            if not fair:
                fair, kind = (row.get("belief") or {}).get("market"), "judge_time"
            path = Path(data_dir) / meta["src"]
            if not fair or not path.exists():
                continue
            research = json.loads(path.read_text(encoding="utf-8"))
            written = research.get("captured_at") or research.get("researched_at")   # 旧文件的叫法
            if not _before(written, row.get("kickoff")):
                continue
            ttg = lottery_ttg(data_dir, row.get("date"), row.get("jczq_code"), row.get("kickoff"))
            over = sum(v for k, v in ttg.items() if int(k[-1]) >= 3) if ttg else None
            market = {"fair": {f: float(fair[f]) for f in mt.FACES}, "kind": kind, "over25": over,
                      "over25_src": "sporttery_ttg" if ttg else None, "ttg": ttg}
            block = research_block(research, reader=_reader_items(path))
            out.append(_sample(sid=f"own|{row.get('key')}", source="own",
                               day=str(row.get("kickoff"))[:10], league=row.get("competition"),
                               home=row.get("home"), away=row.get("away"), market=market,
                               research=block, ht=ht, ft=ft, test_month=test_month,
                               meta=_meta(row.get("kickoff"), written, block,
                                          research.get("model"))))
    return out


def _keys(node) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in _keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in _keys(v)}
    return set()


def assert_isolated(sample: dict) -> None:
    """赛后字段不许出现在输入里；输入只有市场块、有无深研、深研块三样。"""
    assert set(sample["input"]) == INPUT_KEYS, sorted(sample["input"])
    leaked = _keys(sample["input"]) & POST_KEYS
    assert not leaked, f"赛后字段进了输入：{sorted(leaked)}"
    assert set(sample["post"]) == {"ht", "ft", "labels"}


def mask_research(sample: dict) -> dict:
    """同一场、遮掉深研块的副本——检验深研增量时与原样本成对比较。"""
    out = copy.deepcopy(sample)
    out["input"].update(has_research=False, research=None, research_en=None,
                        research_en_src=None)
    return out


def add_order(rows: list[dict]) -> None:
    """按开球时间给每行一个序号（外部场只有日期，排在同一天有开球时刻的场之前）。"""
    ranked = sorted(rows, key=lambda r: (r["day"], r["meta"]["kickoff"] or "", r["id"]))
    for i, row in enumerate(ranked):
        row["order"] = i


def _translator():
    spec = importlib.util.spec_from_file_location("s1_translate",
                                                  Path(__file__).with_name("s1_translate.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def add_english(rows: list[dict], ledger: dict | None = None) -> dict:
    """把译文账里的英文研究块并进样本（形状与中文块相同）。账里没有、或中文原文在翻译之后
    变过的，英文块留空并计数——模型对这样的场只读得到市场行。"""
    tr = _translator()
    ledger = tr.load_ledger() if ledger is None else ledger
    counts = {"translated": 0, "missing": 0}
    for row in rows:
        if not row["input"]["has_research"]:
            continue
        item = ledger.get(row["id"])
        try:
            names, block = tr.english(row, item) if item else (None, None)
        except ValueError:
            names, block = None, None
        if block is None:
            counts["missing"] += 1
            continue
        row["names_en"] = names
        row["input"].update(research_en=block, research_en_src="translated")
        counts["translated"] += 1
    return counts


def add_weights(rows: list[dict]) -> None:
    """训练行加权：深研场权重＝外部训练场数 ÷ 深研训练场数（两边总权重相等）；其余都是 1。"""
    n = {src: sum(1 for r in rows if r["source"] == src and r["split"] == "train")
         for src in ("own", "fd")}
    boost = n["fd"] / n["own"] if n["own"] and n["fd"] else 1.0
    for row in rows:
        row["weight"] = boost if row["source"] == "own" and row["split"] == "train" else 1.0


def test_pairs(rows: list[dict]) -> list[tuple[dict, dict]]:
    """测试月的深研场，每场一对：（带深研块，遮掉深研块）。两份的市场块与标签完全相同。"""
    return [(row, mask_research(row)) for row in rows
            if row["source"] == "own" and row["split"] == "test"]


def summary(rows: list[dict]) -> dict:
    out: dict = {}
    for row in rows:
        part = out.setdefault(row["source"], {})
        part[row["split"]] = part.get(row["split"], 0) + 1
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--test-month", default=TEST_MONTH)
    ap.add_argument("--fd-from", default=FD_FROM, help="外部场从哪个赛季起收，如 2425")
    ap.add_argument("--samples", type=Path, default=Path("experiments/decision-samples-v1.jsonl"))
    ap.add_argument("--data-dir", type=Path, default=Path(".nutmeg-data"))
    ap.add_argument("--fd-root", type=Path, default=Path(".nutmeg-data/external/football-data"))
    args = ap.parse_args()
    rows = (fd_samples(args.fd_root, test_month=args.test_month, from_season=args.fd_from)
            + own_samples(args.samples, args.data_dir, test_month=args.test_month))
    add_weights(rows)
    add_order(rows)
    english = add_english(rows)
    for row in rows:
        assert_isolated(row)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"样本 {len(rows)} 行 → {args.out}（测试月 {args.test_month}，隔离检查全部通过）")
    for source, parts in summary(rows).items():
        print(f"  {source}: " + "、".join(f"{k} {parts[k]}" for k in
                                         ("train", "test", "later") if k in parts))
    print(f"  英文研究块：已并入 {english['translated']} 场，缺 {english['missing']} 场"
          "（缺的场模型只读市场行；补译见 experiments/s1_translate.py）")
    boost = max((r["weight"] for r in rows), default=1.0)
    print(f"  深研训练场每场权重 {boost:.1f}（外部训练场 1.0）；"
          f"测试月成对样本 {len(test_pairs(rows))} 对")


if __name__ == "__main__":
    main()
