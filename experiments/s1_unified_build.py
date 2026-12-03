"""系统一统一样本表（2026-12-03，Jun 同意：并表、补价格时点、字段两读）。

只读整理：不改 `s1_samples.py` 的输出（那份带冻结指纹），另出一张并好的表。
每行三块分开存——
  input      截点前可用的输入（沿用原样本；另加 `prices`：每个价格带 kind 与时刻）
  judgments  当时各方的判断：analyst（深研分析员的结构字段、表态、许可四问、rubric）、
             reader_b（Haiku 复读事实题的逐题一致）、haiku_probe / fable_probe（2026-12-03 对照）
  post       赛后：比分、28 类标签、`move`（截点价 → 收盘价，每面的位移，pp）、外部场的射门 / xG
缺的字段记 None，不填 0、不丢场。`weight` 一律 1.0；原来的加权另存 `weight_v1`。
外部场全收（2019/20 起约 5.6 万场），`in_v1_train` 标出原样本表用过的 2024/25 起那批。
深研场与外部场同日同对阵的，在外部行上记 `dup_of`（按英文队名粗对，只作去重提示）。

用法：uv run python experiments/s1_unified_build.py [--out 路径.jsonl.gz]
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
sys.path.insert(0, str(_HERE))

import s1_samples as s1  # noqa: E402

from nutmeg.decision.bj_time import parse_bj  # noqa: E402

SRC = Path(".nutmeg-data/models/s1-samples/s1-samples-en-2026-12-01.jsonl.gz")
TABLE = Path("experiments/decision-samples-v1.jsonl")
FD_ROOT = Path(".nutmeg-data/external/football-data")
PROBE = Path(".nutmeg-data/models/s1-haiku-probe")
OUT = Path(".nutmeg-data/models/s1-samples/s1-unified-2026-12-03.jsonl.gz")
FACES = ("3", "1", "0")
STATS = ("HS", "AS", "HST", "AST", "HC", "AC", "HY", "AY", "HR", "AR", "HxG", "AxG")
PROBE_FIELDS = ("upset", "stalemate", "cagey", "shootout", "rout", "label", "hole_rel",
                "priced_in", "anchor_integrity")


def _move(a: dict | None, b: dict | None) -> dict | None:
    if not a or not b:
        return None
    return {f: round(100 * (b[f] - a[f]), 2) for f in FACES}


def _after(fetched, kickoff) -> bool:
    """`fetched` 是否不早于 `kickoff`（不带时区的按北京时间读）。任一缺失 → False。"""
    a, b = parse_bj(fetched), parse_bj(kickoff)
    return bool(a and b and a >= b)


def _norm(name) -> str:
    return re.sub(r"[^a-z]", "", str(name or "").lower())[:5]


def _num(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _probe(tag: str) -> dict:
    path, out = PROBE / f"{tag}.jsonl", {}
    if path.exists():
        for line in path.open(encoding="utf-8"):
            doc = json.loads(line)
            if doc.get("ok"):
                out[doc["id"]] = {k: doc.get(k) for k in PROBE_FIELDS}
    return out


def own_rows() -> list[dict]:
    table = {}
    for line in TABLE.open(encoding="utf-8"):
        doc = json.loads(line)
        for key in (doc.get("match_id"), doc.get("key"),
                    f"{doc.get('date')}|{doc.get('jczq_code')}" if doc.get("jczq_code") else None):
            if key:
                table.setdefault(key, doc)
    haiku, haiku2, fable = _probe("run1"), _probe("run2"), _probe("fable-high")
    out = []
    with gzip.open(SRC, "rt", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row["source"] != "own":
                continue
            doc = table.get(row["id"].split("|", 1)[1]) or {}
            research, belief = doc.get("research") or {}, doc.get("belief") or {}
            closing = dict(doc.get("price_closing") or {})
            # 真收盘价只认开球之后取的那一份：足彩独有场的「收盘价」文件是开球前约 16 小时取的
            #（2026-12-03 查到 124 场），不能当收盘用——记成 `pre_kickoff_snapshot`，不算位移
            true_close = _after(closing.get("fetched_at"), doc.get("kickoff"))
            close_fair = closing.get("fair") if true_close else None
            block = row["input"].get("research") or {}
            cut = row["input"]["market"]["fair"]
            prices = [{"kind": "opening", "at": None, "fair": closing.get("opening")},
                      {"kind": row["input"]["market"].get("kind"),
                       "at": belief.get("made_at") or row["meta"].get("research_at"), "fair": cut},
                      {"kind": "closing" if true_close else "pre_kickoff_snapshot",
                       "at": closing.get("fetched_at"), "fair": closing.get("fair")}]
            hole = research.get("hole") or {}
            analyst = {
                "model": row["meta"].get("research_model"), "at": research.get("captured_at"),
                "anchor_integrity": block.get("anchor_integrity"),
                "hole_rel": hole.get("rel"), "hole_unit": hole.get("unit"),
                "priced_in": (hole.get("priced_in")
                              if isinstance(hole.get("priced_in"), bool) else None),
                "label": (block.get("underdog_path") or {}).get("strength"),
                "verdict": block.get("verdict"),
                "stance_face": research.get("stance_face"),
                "stance_cover": research.get("stance_cover"),
                "stance_structure": research.get("stance_structure"),
                "confidence": research.get("confidence"),
                "market_read": research.get("market_read"),
                "license_questions": research.get("license_questions"),
                "answers": block.get("answers"), "answers_src": block.get("answers_src"),
            }
            row["weight_v1"], row["weight"] = row.get("weight"), 1.0
            row["in_v1_train"] = True
            row["input"]["prices"] = prices
            row["judgments"] = {"analyst": analyst, "reader_b": doc.get("reader_b"),
                                "haiku_probe": haiku.get(row["id"]),
                                "haiku_probe_retest": haiku2.get(row["id"]),
                                "fable_probe": fable.get(row["id"])}
            row["post"]["move"] = _move(cut, close_fair)
            row["post"]["stats"] = None
            out.append(row)
    return out


def fd_rows(own: list[dict]) -> list[dict]:
    seen = {(r["day"], _norm((r.get("names_en") or {}).get("home")),
             _norm((r.get("names_en") or {}).get("away"))): r["id"] for r in own}
    out = []
    for path in sorted(FD_ROOT.glob("*/*.csv")):
        season, div = path.parent.name, path.stem
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as handle:
            for i, raw in enumerate(csv.DictReader(handle)):
                day = s1._fd_day(raw.get("Date") or "")
                fair = s1._fair([raw.get("AvgH"), raw.get("AvgD"), raw.get("AvgA")])
                ft = s1._goals(raw, "FTHG", "FTAG")
                if not (day and fair and ft):
                    continue
                over = s1._over(raw.get("Avg>2.5"), raw.get("Avg<2.5"))
                market = {"fair": fair, "kind": "pre_match_avg", "over25": over,
                          "over25_src": "ou_avg" if over is not None else None, "ttg": None}
                row = s1._sample(sid=f"fd|{season}|{div}|{i}", source="fd", day=day, league=div,
                                 home=raw.get("HomeTeam"), away=raw.get("AwayTeam"), market=market,
                                 research=None, ht=s1._goals(raw, "HTHG", "HTAG"), ft=ft,
                                 test_month="2026-12")
                close = s1._fair([raw.get("AvgCH"), raw.get("AvgCD"), raw.get("AvgCA")])
                row["weight_v1"], row["weight"] = None, 1.0
                row["in_v1_train"] = season >= s1.FD_FROM
                row["input"]["prices"] = [{"kind": "pre_match_avg", "at": None, "fair": fair},
                                          {"kind": "closing_avg", "at": None, "fair": close}]
                row["judgments"] = None
                row["post"]["move"] = _move(fair, close)
                stats = {k: _num(raw.get(k)) for k in STATS}
                row["post"]["stats"] = stats if any(v is not None for v in stats.values()) else None
                row["dup_of"] = seen.get(
                    (day, _norm(raw.get("HomeTeam")), _norm(raw.get("AwayTeam"))))
                out.append(row)
    return out


def summary(rows: list[dict]) -> dict:
    def part(rs):
        n = len(rs)
        has = lambda fn: sum(1 for r in rs if fn(r))  # noqa: E731
        return {"n": n,
                "半场比分": has(lambda r: r["post"].get("ht")),
                "真收盘价": has(lambda r: r["post"].get("move")),
                "赛况（射门等）": has(lambda r: r["post"].get("stats")),
                "xG": has(lambda r: (r["post"].get("stats") or {}).get("HxG") is not None),
                "大小球价": has(lambda r: r["input"]["market"].get("over25") is not None),
                "深研文字": has(lambda r: r["input"].get("has_research")),
                "分析员判断": has(lambda r: (r.get("judgments") or {}).get("analyst")),
                "读者 B 两读": has(lambda r: (r.get("judgments") or {}).get("reader_b")),
                "Haiku 对照": has(lambda r: (r.get("judgments") or {}).get("haiku_probe")),
                "Fable 对照": has(lambda r: (r.get("judgments") or {}).get("fable_probe")),
                "与深研场重复": has(lambda r: r.get("dup_of"))}
    own = [r for r in rows if r["source"] == "own"]
    fd = [r for r in rows if r["source"] == "fd"]
    return {"深研场": part(own), "外部场": part(fd),
            "外部场（原样本表用过的）": part([r for r in fd if r["in_v1_train"]]),
            "外部场按赛季": dict(sorted(Counter(r["id"].split("|")[1] for r in fd).items())),
            "深研场截点价种类": dict(Counter(r["input"]["market"].get("kind") for r in own))}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    own = own_rows()
    rows = own + fd_rows(own)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(args.out, "wt", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    doc = summary(rows)
    args.out.with_suffix("").with_suffix(".summary.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(doc, ensure_ascii=False, indent=1))
    print(f"{len(rows)} 行 → {args.out}")


if __name__ == "__main__":
    main()
