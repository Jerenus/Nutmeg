# ruff: noqa: E501  —— 表头与表行是长字符串，拆行只会更难读
"""翻车形式盖法回测（2026-12-18，只读，不改任何规则、阈值、票面或数据）。

Jun 12-18：每场先看优势队，再按研究信号判「翻车级别」（会不会翻）和「翻车形式」（翻成平还是翻成负），
用来决定双选盖平还是盖翻；现行票面规则不改（双选仍排价格最小面），先验证。

两种盖法，只比含热门面的双：
  A 价格法：留热门 + 价格次面，排价格最小面（现行规则）。
  B 翻车形式法：留热门 + 研究翻车面（旁车 `flip`「→」后写的面），排另一面。
  翻车面就是价格次面 → 两法相同（单独计数）；翻车面写了两个不同的面、没写、或写的是热门面 → B 记「缺」。

数据（只读，全部是赛前写的字段；赛果只用来判活）：
  P  `<data>/zucai/<期>-packet.json` 行：档 `tier`、默认 `default`、翻车面 `flip`（→ 面与 真实/弱/强 标签）、
     洞位 `hole`、平局判读 `draw_read`（26185 起）；同期 `<期>-legs-base.json`（fair 价、研究表态
     `research_stance`、锚方 `anchor_integrity`、q3a）；`<期>-team-load.json` 与研究原件（翻车两步）；
     `official-results.json`（赛果）。价＝legs-base fair 比例去水（与 `upset_shape` / 机械计数同一份），
     没有再用行上的 `market`。
  S  `experiments/decision-samples-v1.jsonl` 里研究表态为双（`stance_structure=double`）、表态面是热门、
     研究写于开球前、有赛果的场（竞彩＋足彩）：B′＝留热门 + 研究 `stance_cover`。这是「研究表态面」
     的补充样本，与 P 的足彩 26152+ 有重叠，另报去掉重叠的部分。
  参照：`experiments/issue-tallies.jsonl` 的 upset_shape.all、upset_real_face_right、e1_coin 累计（赛后记账，
     只作对照，不进分组）。

    uv run python experiments/flip_form_backtest.py --data /Users/jz71/Projects/Nutmeg/.nutmeg-data \
        [--first 26152] [--last 26185] [--json <rows.json>] [--out <tables.md>]

统计：差＝B 活 − A 活（只在两法不同的格上有差）；95% 区间按逐格差的样本方差正态近似。
「市场预期差」＝Σ(P 翻车面 − P 价格次面)，按 A 排的就是最小面，所以它恒 ≤ 0；「对市场」＝实际差 − 市场预期差，
区间按市场方差 Σ[p_m + p_s − (p_m − p_s)²]。分层多、样本小，不做多重比较校正，只当分布看。
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from nutmeg.decision import fatigue_upset as fu
from nutmeg.decision.files import read_json
from nutmeg.decision.packet_doc import licence_warnings
from nutmeg.decision.packet_merged import fav_face, flip_label, hole_level, price_of, raw_tier
from nutmeg.decision.upset_shape import written_faces

VOID = "*"
FACES = "310"
LABEL_CN = {"real": "真实", "weak": "弱", "strong": "强", None: "缺"}
FATIGUE_CN = {"yes": "两步成立", "partial": "只成立一步", "no": "不疲劳", "unknown": "判不了", None: "不适用（<57%）"}
POST_KICKOFF_BUILT = ("26158", "26173", "26177", "26185")
"""旁车 `built_at` 晚于本期第一场开球的期（复盘时重排过）。逐行查过没有赛后措辞，另报去掉这几期的结果。"""


# ───────────────────────── 取数 ─────────────────────────

def _first_kickoff(issue_doc: dict) -> str:
    ko = sorted(str(m.get("kickoff_bj") or "") for m in issue_doc.get("matches") or [] if m.get("kickoff_bj"))
    return ko[0] if ko else ""


def packet_rows(data: Path, first: int, last: int) -> tuple[list[dict], Counter]:
    zdir = data / "zucai"
    results = read_json(zdir / "official-results.json", {}) or {}
    out, skipped = [], Counter()
    for issue in range(first, last + 1):
        res = str(results.get(str(issue)) or "").split()
        pk = read_json(zdir / f"{issue}-packet.json", None)
        if len(res) != 14 or not isinstance(pk, dict):
            continue
        legs = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
        rows = [r for r in pk.get("rows") or [] if isinstance(r, dict) and str(r.get("no", "")).strip().isdigit()]
        nos = [str(int(str(r["no"]).strip())) for r in rows]
        try:
            load_rows, studies = fu.load_inputs(data, str(issue), nos)
        except (OSError, ValueError):
            load_rows, studies = {}, {}
        for r, no in zip(rows, nos, strict=True):
            opened = res[int(no) - 1]
            if opened == VOID:
                skipped["作废"] += 1
                continue
            leg = legs.get(no) or legs.get(str(r["no"]))
            m = r.get("market") if isinstance(r.get("market"), dict) else {}
            page = [m.get(k) for k in FACES]
            p = price_of(leg, page if all(isinstance(x, (int, float)) for x in page) else None)
            if not p:
                skipped["价缺"] += 1
                continue
            fav = fav_face(p)
            if fav is None:
                skipped["平局为模态"] += 1
                continue
            by_face = dict(zip(FACES, p, strict=True))
            second, low = sorted((f for f in FACES if f != fav), key=lambda f: -by_face[f])
            wf = written_faces(r.get("flip"))
            flip = wf[0] if len(wf) == 1 else None
            flip_state = ("ok" if flip and flip != fav else "fav" if flip == fav
                          else "two" if len(wf) > 1 else "none")
            stance = (leg or {}).get("research_stance") or {}
            tier_raw = raw_tier(p)
            two = fu.two_step(r, leg, load_row=load_rows.get(no), research=studies.get(no), fav=fav) \
                if tier_raw in ("A", "B", "b") else {"state": None, "exploit": None}
            warns = licence_warnings(leg)
            default = str(r.get("default") or "")
            out.append({
                "issue": str(issue), "no": no, "tier": r.get("tier"), "tier_raw": tier_raw,
                "default": default,
                "kind": ("double" if len(default) == 2 and set(default) <= set(FACES)
                         else "single" if len(default) == 1 and default in FACES
                         else "full" if default == "310" else "drop" if default == "丢" else default),
                "p": {f: round(by_face[f] / 100, 4) for f in FACES}, "fav": fav, "second": second, "low": low,
                "flip_text": r.get("flip"), "flip": flip, "flip_state": flip_state,
                "label": flip_label(r.get("flip")),
                "stance_face": stance.get("face"), "stance_cover": stance.get("cover"),
                "stance_structure": stance.get("structure"),
                "hole_level": hole_level(r, leg, fav)["level"],
                "anchor_fail": None if warns is None else "锚方 fail" in warns,
                "fatigue2": two.get("state"),
                "exploit": (two.get("exploit") or {}).get("level") if two.get("exploit") else None,
                "draw_read": (r.get("draw_read") or {}).get("tier") if isinstance(r.get("draw_read"), dict) else None,
                "cover_drop": (r.get("cover_if_double") or {}).get("drop") if isinstance(r.get("cover_if_double"), dict) else None,
                "opened": opened, "post_kickoff_built": str(issue) in POST_KICKOFF_BUILT,
            })
    return out, skipped


def sample_rows(path: Path) -> list[dict]:
    """S：研究表态双、表态面＝热门、研究写于开球前、有赛果的场。"""
    out = []
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        r, res = d.get("research") or {}, d.get("result") or {}
        if r.get("stance_structure") != "double" or not res.get("face"):
            continue
        cap, ko = str(r.get("captured_at") or ""), str(d.get("kickoff") or "")
        if not cap or not ko or cap[:16] >= ko[:16]:
            continue
        fair = ((d.get("price_read_time") or {}).get("fair") or (d.get("belief") or {}).get("market") or {})
        if not all(isinstance(fair.get(f), (int, float)) for f in FACES):
            continue
        p = [float(fair[f]) * 100 for f in FACES]
        fav = fav_face(p)
        if fav is None or r.get("stance_face") != fav or r.get("stance_cover") not in FACES or r.get("stance_cover") == fav:
            continue
        by_face = dict(zip(FACES, p, strict=True))
        second, low = sorted((f for f in FACES if f != fav), key=lambda f: -by_face[f])
        z = d.get("zucai") or {}
        out.append({"key": d.get("key"), "lane": "zucai" if z else "jczq",
                    "issue": str(z.get("issue") or "") if isinstance(z, dict) else "",
                    "p": {f: by_face[f] / 100 for f in FACES}, "fav": fav, "second": second, "low": low,
                    "flip": r.get("stance_cover"), "flip_state": "ok", "label": r.get("upset_label"),
                    "tier_raw": raw_tier(p), "opened": res["face"]})
    return out


# ───────────────────────── 统计 ─────────────────────────

def compare(rows: list[dict]) -> dict:
    """两法对比：rows 已限定在「B 可判」的格（flip_state == ok）。"""
    same = [r for r in rows if r["flip"] == r["second"]]
    diff = [r for r in rows if r["flip"] == r["low"]]
    a_alive = sum(r["opened"] in (r["fav"], r["second"]) for r in diff)
    b_alive = sum(r["opened"] in (r["fav"], r["low"]) for r in diff)
    d = [int(r["opened"] == r["low"]) - int(r["opened"] == r["second"]) for r in diff]
    n = len(d)
    tot = sum(d)
    if n > 1:
        mean = tot / n
        s2 = sum((x - mean) ** 2 for x in d) / (n - 1)
        half = 1.96 * math.sqrt(n * s2)
    else:
        half = float("nan")
    exp = sum(r["p"][r["low"]] - r["p"][r["second"]] for r in diff)
    mvar = sum(r["p"][r["low"]] + r["p"][r["second"]] - (r["p"][r["low"]] - r["p"][r["second"]]) ** 2 for r in diff)
    fav_open = sum(r["opened"] == r["fav"] for r in diff)
    return {"n_all": len(rows), "n_same": len(same),
            "same_alive": sum(r["opened"] in (r["fav"], r["second"]) for r in same),
            "n": n, "a": a_alive, "b": b_alive, "diff": tot, "lo": tot - half, "hi": tot + half,
            "exp": exp, "vs_mkt": tot - exp, "vs_lo": tot - exp - 1.96 * math.sqrt(mvar),
            "vs_hi": tot - exp + 1.96 * math.sqrt(mvar), "fav_open": fav_open,
            "a_only": sum(x == -1 for x in d), "b_only": sum(x == 1 for x in d)}


def fmt_cmp(name: str, c: dict) -> str:
    if c["n"] == 0:
        return f"| {name} | {c['n_all']} | {c['n_same']} | 0 | — | — | — | — | — |"
    small = "（样本少）" if c["n"] < 10 else ""
    return (f"| {name} | {c['n_all']} | {c['n_same']}（活 {c['same_alive']}） | {c['n']}{small} | {c['a']} | {c['b']} | "
            f"{c['diff']:+d} [{c['lo']:+.1f}, {c['hi']:+.1f}] | {c['exp']:+.1f} | {c['vs_mkt']:+.1f} [{c['vs_lo']:+.1f}, {c['vs_hi']:+.1f}] |")


CMP_HEAD = ("| 分组 | B 可判格 | 两法相同 | 两法不同 n | A 活 | B 活 | 差 B−A [95%] | 市场预期差 | 对市场 [95%] |\n"
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|")


def resid_line(name: str, rows: list[dict]) -> str:
    n = len(rows)
    if not n:
        return f"| {name} | 0 | — | — | — | — |"
    hit = sum(r["opened"] == r["fav"] for r in rows)
    exp = sum(r["p"][r["fav"]] for r in rows)
    var = sum(r["p"][r["fav"]] * (1 - r["p"][r["fav"]]) for r in rows)
    res = (hit - exp) / n
    half = 1.96 * math.sqrt(var) / n
    small = "（样本少）" if n < 10 else ""
    return (f"| {name} | {n}{small} | {hit}（{hit / n:.0%}） | {exp / n:.0%} | {res * 100:+.1f}pp "
            f"[{(res - half) * 100:+.1f}, {(res + half) * 100:+.1f}] | {sum(r['opened'] == '1' for r in rows)} |")


RESID_HEAD = ("| 信号 | 场 | 热门开出 | 市场预期 | 差 [95%] | 其中开平 |\n|---|---:|---:|---:|---:|---:|")


def layered(rows: list[dict], key, order, names=None) -> list[str]:
    groups = defaultdict(list)
    for r in rows:
        groups[key(r)].append(r)
    lines = []
    for k in order + [k for k in groups if k not in order]:
        if k in groups:
            lines.append(fmt_cmp((names or {}).get(k, str(k)), compare(groups[k])))
    return lines


def report(prows: list[dict], skipped: Counter, srows: list[dict]) -> str:
    out = []
    issues = sorted({r["issue"] for r in prows})
    fav_rows = prows
    doubles = [r for r in prows if r["kind"] == "double" and r["fav"] in r["default"]]
    dbl_nofav = [r for r in prows if r["kind"] == "double" and r["fav"] not in r["default"]]
    states = Counter(r["flip_state"] for r in doubles)
    ok = [r for r in doubles if r["flip_state"] == "ok"]
    out.append(f"样本 P：{issues[0]}–{issues[-1]}，{len(issues)} 期，有热门且未作废的场 {len(prows)}"
               f"（另：{'、'.join(f'{k} {v}' for k, v in skipped.items())}）。")
    out.append(f"默认是双且含热门面的格 {len(doubles)}；双但不含热门面 {len(dbl_nofav)}（不比）。"
               f"翻车面可判 {states['ok']}、写两面 {states['two']}、没写 {states['none']}、写的是热门面 {states['fav']}。")
    actual_a = sum(r["default"] == "".join(sorted({r['fav'], r['second']}, key=FACES.index)) for r in doubles)
    out.append(f"实际默认双与价格法 A 一致的格 {actual_a}/{len(doubles)}（不一致的是 Jun / 研究改过排哪面，或出包时价格与 legs-base 不同）。")
    out.append("")
    out.append("### 1. 实际双选格：A 价格法 vs B 翻车形式法\n")
    out.append(CMP_HEAD)
    out.append(fmt_cmp("全部", compare(ok)))
    out.append(fmt_cmp("去掉赛后重排过的 4 期", compare([r for r in ok if not r["post_kickoff_built"]])))
    out.append("\n按档位（旁车 `tier`）：\n")
    out.append(CMP_HEAD)
    out += layered(ok, lambda r: r["tier"], ["A", "B", "b", "C", "D"])
    out.append("\n按翻车标签：\n")
    out.append(CMP_HEAD)
    out += layered(ok, lambda r: LABEL_CN[r["label"]], ["真实", "弱", "强", "缺"])
    out.append("\n按翻车两步（只有 ≥57% 热门判）：\n")
    out.append(CMP_HEAD)
    out += layered(ok, lambda r: FATIGUE_CN.get(r["fatigue2"], str(r["fatigue2"])),
                   ["两步成立", "只成立一步", "不疲劳", "判不了", "不适用（<57%）"])
    out.append("\n按洞级（洞在热门 0–3 级）：\n")
    out.append(CMP_HEAD)
    out += layered(ok, lambda r: "缺" if r["hole_level"] is None else f"{r['hole_level']} 级", ["0 级", "1 级", "2 级", "3 级", "缺"])
    out.append("\n按两法不同时 B 盖的面（翻车面是价格最小面：最小面是平＝B 盖平，最小面是负＝B 盖翻）：\n")
    out.append(CMP_HEAD)
    out += layered(ok, lambda r: "B 盖平（价格最小面是平）" if r["low"] == "1" else "B 盖负（价格最小面是负）",
                   ["B 盖平（价格最小面是平）", "B 盖负（价格最小面是负）"])
    dr = [r for r in ok if r["draw_read"]]
    if dr:
        out.append("\n按平局判读（26185 起才有，样本极少）：\n")
        out.append(CMP_HEAD)
        out += layered(dr, lambda r: r["draw_read"], [])

    out.append("\n### 2. 假设每场有热门的场都放双（扩大样本，非实际票面）\n")
    allok = [r for r in fav_rows if r["flip_state"] == "ok"]
    out.append(CMP_HEAD)
    out.append(fmt_cmp("全部有热门的场", compare(allok)))
    out += layered(allok, lambda r: r["tier_raw"] or "缺", ["A", "B", "b", "C", "D"],
                   {t: f"原始档 {t}" for t in "ABbCD"})
    out += layered(allok, lambda r: "标" + LABEL_CN[r["label"]], ["标真实", "标弱", "标强", "标缺"])

    out.append("\n### 3. 研究表态面补充样本 S（decision-samples-v1：表态双、表态面＝热门、cover 面＝B′）\n")
    out.append(CMP_HEAD)
    out.append(fmt_cmp("全部", compare(srows)))
    out += layered(srows, lambda r: r["lane"], ["zucai", "jczq"], {"zucai": "足彩", "jczq": "竞彩"})
    pre = [r for r in srows if not (r["lane"] == "zucai" and r["issue"].isdigit() and int(r["issue"]) >= int(issues[0]))]
    out.append(fmt_cmp(f"去掉与 P 重叠的（足彩 ≥{issues[0]}）", compare(pre)))
    out += layered(srows, lambda r: "标" + LABEL_CN.get(r["label"], "缺"), ["标真实", "标弱"])
    out += layered(srows, lambda r: f"原始档 {r['tier_raw']}", [f"原始档 {t}" for t in "ABbCD"])

    out.append("\n### 4. 翻车级别：信号亮时热门开出率（P 全部有热门的场）\n")
    out.append(RESID_HEAD)
    out.append(resid_line("全部有热门的场", fav_rows))
    big = [r for r in fav_rows if r["tier_raw"] in ("A", "B", "b")]
    out.append(resid_line("≥57% 热门（A/B/b）", big))
    for st in ("yes", "partial", "no", "unknown"):
        out.append(resid_line(f"≥57%·翻车两步 {FATIGUE_CN[st]}", [r for r in big if r["fatigue2"] == st]))
    out.append(resid_line("洞 ≥2 级", [r for r in fav_rows if (r["hole_level"] or 0) >= 2]))
    out.append(resid_line("洞 0–1 级", [r for r in fav_rows if r["hole_level"] is not None and r["hole_level"] < 2]))
    out.append(resid_line("洞 3 级（两道门＋标真实）", [r for r in fav_rows if r["hole_level"] == 3]))
    out.append(resid_line("锚方 fail", [r for r in fav_rows if r["anchor_fail"] is True]))
    out.append(resid_line("锚方未 fail", [r for r in fav_rows if r["anchor_fail"] is False]))
    out.append(resid_line("翻车标真实", [r for r in fav_rows if r["label"] == "real"]))
    out.append(resid_line("翻车标弱", [r for r in fav_rows if r["label"] == "weak"]))
    out.append(resid_line("任一信号亮（两步成立 / 洞 ≥2 / 锚方 fail）",
                          [r for r in fav_rows if r["fatigue2"] == "yes" or (r["hole_level"] or 0) >= 2 or r["anchor_fail"]]))
    out.append(resid_line("三个信号都不亮", [r for r in fav_rows if not (r["fatigue2"] == "yes" or (r["hole_level"] or 0) >= 2 or r["anchor_fail"])]))

    out.append("\n### 5. 翻车场的形状与写面（P，市场模态没开的场）\n")
    flips = [r for r in fav_rows if r["opened"] != r["fav"]]
    draws = sum(r["opened"] == "1" for r in flips)
    out.append(f"- 翻车场 {len(flips)}：开平 {draws}（{draws / len(flips):.0%}），开负 {len(flips) - draws}。")
    for lab in ("real", "weak"):
        g = [r for r in flips if r["label"] == lab and r["flip_state"] == "ok"]
        right = sum(r["opened"] == r["flip"] for r in g)
        out.append(f"- 标{LABEL_CN[lab]}且写了一个翻车面的翻车场 {len(g)}：面写对 {right}（{right / len(g):.0%}）。" if g else f"- 标{LABEL_CN[lab]}：0")
    g = [r for r in flips if r["flip_state"] == "ok"]
    right = sum(r["opened"] == r["flip"] for r in g)
    sec = sum(r["opened"] == r["second"] for r in g)
    out.append(f"- 全部写了一个翻车面的翻车场 {len(g)}：翻车面写对 {right}（{right / len(g):.0%}）；价格次面对 {sec}（{sec / len(g):.0%}）。")
    flip_face_dist = Counter(("写平" if r["flip"] == "1" else "写负") + "·" + ("是价格次面" if r["flip"] == r["second"] else "是价格最小面")
                             for r in fav_rows if r["flip_state"] == "ok")
    out.append(f"- 翻车面写法分布（全部有热门的场）：{dict(flip_face_dist)}。")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/Users/jz71/Projects/Nutmeg/.nutmeg-data")
    ap.add_argument("--first", type=int, default=26152)
    ap.add_argument("--last", type=int, default=26185)
    ap.add_argument("--samples", default="experiments/decision-samples-v1.jsonl")
    ap.add_argument("--json")
    ap.add_argument("--out")
    a = ap.parse_args()
    prows, skipped = packet_rows(Path(a.data), a.first, a.last)
    srows = sample_rows(Path(a.samples))
    text = report(prows, skipped, srows)
    if a.json:
        Path(a.json).write_text(json.dumps({"packet": prows, "samples": srows}, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
