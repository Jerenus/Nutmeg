# ruff: noqa: E501  （研究脚本：中文表头与说明行宽）
"""终审人工读法的历史回测（2026-12-19，只读；给 Jun 裁 26187 冲突用）。

用法：
    uv run python experiments/final_review_backtest.py --data-dir /Users/jz71/Projects/Nutmeg/.nutmeg-data \
        [--from 26152 --to 26186] [--out <md>] [--json <json>]

五块：
1. 胆表读法：A/a/B/b 档按 ①–⑤ 成立数分 ≥2 / 1 / 0 三组的开出；「≥2/5 当单」对比现行否决项许可当单。
2. 翻车形式：热门没赢的场开平 / 开负，按档、主客热门、洞在不在热门分。
3. 「对手能不能抓」候选尺子：每把尺子的分组比例，与「抓不住」组热门没赢时开平的比例（对照市场条件预期）。
4. 补哪一面：正平 / 正反覆盖，及同格（§1d）、最像 k 场、本地模型、价格法各自指的组合活没活。
5. 选场骨架：初稿 D0 九场与字典九场按自己的票面各对几场、全对几期。

纪律：样本内、没有多重比较校正；每格给 n；不改任何规则与阈值。热门＝市场三面最大的面（旁车 market 优先，
再退 legs-base fair）；作废场不计。p 值是双侧 Fisher 精确检验，只作参考。
"""

from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.draft_selection import DRAFT_LABEL
from nutmeg.decision.fatigue_upset import UNKNOWN, exploit
from nutmeg.decision.files import read_json
from nutmeg.decision.final_review import combo_faces, fav_of, model_combos, passed, price
from nutmeg.decision.packet_doc import licence, row_marks
from nutmeg.decision.zucai_official import VOID

FACES = ("3", "1", "0")
DOG = {"3": "0", "0": "3"}
T2 = ("A", "a", "B", "b")
CN = {"3": "主胜", "1": "平", "0": "客胜"}


# —— 读数 ————————————————————————————————————————————————————————


def load_issue(zdir: Path, issue: str, results_all: dict) -> dict | None:
    packet = read_json(zdir / f"{issue}-packet.json", None)
    draw = str((results_all or {}).get(issue) or "").split()
    if not isinstance(packet, dict) or len(draw) != 14:
        return None
    legs = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
    meta = read_json(zdir / f"{issue}-issue.json", {}) or {}
    deadline = parse_bj(meta.get("sale_deadline"))
    built = parse_bj(packet.get("built_at"))
    return {
        "issue": issue,
        "packet": packet,
        "legs": legs,
        "results": draw,
        "deadline": deadline,
        "late_packet": bool(built and deadline and built >= deadline),
        "draft": read_json(zdir / f"{issue}-draft.json", {}) or {},
    }


def hole_in_fav(row: dict, fav: str | None) -> str:
    """洞在不在热门：锚方 / 两边 → 在；弱方 / 无 → 不在；写主队 / 客队按热门在哪边；别的 → 缺。"""
    head = str(row.get("hole") or "").split("·")[0].strip()
    if head.startswith("锚方") or head.startswith("两边"):
        return "在热门"
    if head.startswith("弱方") or head.startswith("无"):
        return "不在热门"
    if head.startswith("主队") and fav:
        return "在热门" if fav == "3" else "不在热门"
    if head.startswith("客队") and fav:
        return "在热门" if fav == "0" else "不在热门"
    return "缺"


_NUM = {
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}
_FORM = re.compile(
    r"近\s*([0-9一二两三四五六七八九十]+)\s*(?:场|轮|战)[^。；;|｜]{0,20}?进\s*(\d+)"
)


def dog_goals_per_game(leg: dict | None, fav: str, row: dict | None = None) -> float | None:
    """弱方场均进球：q3a 文字「N 轮 X 球」优先，再读 legs-base 弱方状态「近 N 场进 X」（读不到 → None）。"""
    q = str(
        (((row or {}).get("c1") or {}) if isinstance((row or {}).get("c1"), dict) else {}).get(
            "q3a"
        )
        or ""
    )
    if (m := _SEASON.search(q)) and int(m.group(1)):
        return int(m.group(2)) / int(m.group(1))
    sb = (leg or {}).get("strength_balance") or {}
    text = str(sb.get("away_state" if fav == "3" else "home_state") or "")
    hit = _FORM.search(text)
    if not hit:
        return None
    n_raw = hit.group(1)
    n = int(n_raw) if n_raw.isdigit() else _NUM.get(n_raw)
    if not n:
        return None
    return int(hit.group(2)) / n


def q3a(row: dict) -> bool | None:
    text = str(
        ((row.get("c1") or {}) if isinstance(row.get("c1"), dict) else {}).get("q3a") or ""
    ).strip()
    if text.startswith("✓"):
        return True
    if text.startswith("✗"):
        return False
    return None


_SOFT = re.compile(r"弱|但|低产|窄|几乎不|有限|乏力|哑火")


def q3a_soft(row: dict) -> bool | None:
    """q3a 干脆 ✓ → True；✗ 或 ✓ 后面带「弱 / 但 / 低产…」限定 → False；没写 → None。"""
    text = str(
        ((row.get("c1") or {}) if isinstance(row.get("c1"), dict) else {}).get("q3a") or ""
    ).strip()
    if text.startswith("✗"):
        return False
    if text.startswith("✓"):
        return not _SOFT.search(text[:30])
    return None


_SEASON = re.compile(r"(\d+)\s*(?:轮|场|战)\s*(?:进|打进|共进)?\s*(\d+)\s*球")


def flip_label(row: dict) -> str | None:
    parts = str(row.get("flip") or "").split("·")
    if len(parts) < 2:
        return None
    lab = parts[1]
    if lab.startswith("弱"):
        return "弱"
    if "强" in lab or "真实" in lab:
        return "真实/强"
    return None


def path_strength(leg: dict | None, fav: str) -> str | None:
    up = ((leg or {}).get("strength_balance") or {}).get("underdog_path")
    if not isinstance(up, dict):
        return None
    if up.get("exists") is False:
        return "weak"
    return up.get("strength")


# —— 一场的记录 ————————————————————————————————————————————————————


def match_rows(item: dict, zdir: Path) -> list[dict]:
    out = []
    issue, packet, legs, res = item["issue"], item["packet"], item["legs"], item["results"]
    for row in packet.get("rows") or []:
        if not isinstance(row, dict) or not str(row.get("no", "")).isdigit():
            continue
        no = str(int(row["no"]))
        opened = res[int(no) - 1]
        if opened == VOID:
            continue
        leg = legs.get(no)
        p = price(row, leg)
        fav = fav_of(row, leg)
        if not p or fav not in DOG:
            continue
        pr = {f: p[f] / 100 for f in FACES}
        dog = DOG[fav]
        lic = licence(row, leg, rule="veto")
        ex = exploit("away" if fav == "3" else "home", row=row, leg=leg)
        marks = row_marks(row)
        card = read_json(zdir / f"{issue}-situ-m{no}.json", None)
        card_ok = None
        if isinstance(card, dict):
            written = parse_bj(card.get("written_at"))
            card_ok = bool(written and item["deadline"] and written < item["deadline"])
        sig = (
            model_combos(card, (card or {}).get("near") if isinstance(card, dict) else None, row)
            if isinstance(card, dict)
            else None
        )
        d1 = row.get("d1") if isinstance(row.get("d1"), dict) else {}
        out.append(
            {
                "issue": issue,
                "no": no,
                "tier": row.get("tier"),
                "fav": fav,
                "dog": dog,
                "opened": opened,
                "p": pr,
                "passed": passed(row),
                "veto_single": bool(lic["licensed"]) and row.get("tier") in T2,
                "default": str(row.get("default") or ""),
                "hole": hole_in_fav(row, fav),
                "flip_label": flip_label(row),
                "path": path_strength(leg, fav),
                "q3a": q3a(row),
                "c3": marks.get("3") if row.get("tier") == "C" else None,
                "exploit": None if ex["level"] == UNKNOWN else ex["level"],
                "dog_gpg": dog_goals_per_game(leg, fav, row),
                "q3a_soft": q3a_soft(row),
                "d1_open": d1.get("open"),
                "sig": sig,
                "card_ok": card_ok,
                "near": _near(card),
                "late_packet": item["late_packet"],
            }
        )
    return out


def _near(card) -> list[int] | None:
    out = (((card or {}).get("near") or {}).get("outcomes") or {}) if isinstance(card, dict) else {}
    if not isinstance(out, dict) or not out:
        return None
    return [int(out.get(k) or 0) for k in ("fav", "draw", "dog")]


# —— 统计小工具 ——————————————————————————————————————————————————


def fisher(a: int, b: int, c: int, d: int) -> float | None:
    """2×2 [[a,b],[c,d]] 双侧 Fisher 精确 p。"""
    n = a + b + c + d
    if n == 0 or (a + b) == 0 or (c + d) == 0 or (a + c) == 0 or (b + d) == 0:
        return None
    r1, c1 = a + b, a + c

    def prob(x):
        return math.comb(c1, x) * math.comb(n - c1, r1 - x) / math.comb(n, r1)

    p0 = prob(a)
    lo, hi = max(0, r1 - (n - c1)), min(r1, c1)
    return min(1.0, sum(prob(x) for x in range(lo, hi + 1) if prob(x) <= p0 * (1 + 1e-9)))


def pct(x: float | None) -> str:
    return "—" if x is None else f"{100 * x:.0f}%"


def fmtp(p: float | None) -> str:
    return "—" if p is None else f"{p:.2f}"


def small(n: int) -> str:
    return "（n 小，看不出）" if n < 15 else ""


# —— 1. 胆表读法 ——————————————————————————————————————————————————


def block_t2(ms: list[dict]) -> tuple[list[str], dict]:
    rows = [m for m in ms if m["tier"] in T2 and m["passed"] is not None]
    groups = {
        "≥2/5": [m for m in rows if m["passed"] >= 2],
        "1/5": [m for m in rows if m["passed"] == 1],
        "0/5": [m for m in rows if m["passed"] == 0],
    }
    lines = [
        "| 组 | n | 热门开 | 平 | 冷 | 市场预期 热/平/冷 | 补平（热+平）活 | 补翻（热+冷）活 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    facts = {}
    for name, g in groups.items():
        n = len(g)
        fw = sum(m["opened"] == m["fav"] for m in g)
        dr = sum(m["opened"] == "1" for m in g)
        dg = n - fw - dr
        ef = sum(m["p"][m["fav"]] for m in g)
        ed = sum(m["p"]["1"] for m in g)
        eg = n - ef - ed
        lines.append(
            f"| {name} | {n} | {fw} | {dr} | {dg} | {ef:.1f}/{ed:.1f}/{eg:.1f} | {fw + dr} | {fw + dg} |"
            f"{small(n)}"
        )
        facts[name] = (n, fw, dr, dg, ef, ed)
    jun = groups["≥2/5"]
    veto = [m for m in rows if m["veto_single"]]
    both = [m for m in jun if m["veto_single"]]
    only_j = [m for m in jun if not m["veto_single"]]
    only_v = [m for m in veto if m["passed"] < 2]

    def alive(g):
        return sum(m["opened"] == m["fav"] for m in g), sum(m["p"][m["fav"]] for m in g), len(g)

    lines += ["", "| 当单口径 | 条数 | 热门开（活） | 市场预期 |", "|---|---|---|---|"]
    for name, g in (
        ("Jun ≥2/5 当单", jun),
        ("现行否决项许可当单", veto),
        ("两者都当单", both),
        ("只有 Jun ≥2/5 当单", only_j),
        ("只有否决项许可当单", only_v),
    ):
        a, e, n = alive(g)
        lines.append(f"| {name} | {n} | {a} | {e:.1f} |{small(n)}")
    facts["jun"], facts["veto"], facts["only_j"], facts["only_v"] = (
        alive(jun),
        alive(veto),
        alive(only_j),
        alive(only_v),
    )
    lines += [
        "",
        "条件数 × 否决项许可（给 26187 冲突对照）：",
        "",
        "| 成立数 | 否决项许可 | n | 热门开 / 市场预期 | 平 | 冷 |",
        "|---|---|---|---|---|---|",
    ]
    for k in range(0, 6):
        for lic in (True, False):
            g = [m for m in rows if m["passed"] == k and m["veto_single"] == lic]
            if not g:
                continue
            fw, dr = sum(m["opened"] == m["fav"] for m in g), sum(m["opened"] == "1" for m in g)
            lines.append(
                f"| {k}/5 | {'可单' if lic else '不可单'} | {len(g)} | {fw} / {sum(m['p'][m['fav']] for m in g):.1f} "
                f"| {dr} | {len(g) - fw - dr} |{small(len(g))}"
            )
    return lines, facts


# —— 2. 翻车形式 ——————————————————————————————————————————————————


def block_flip(ms: list[dict]) -> tuple[list[str], dict]:
    fails = [m for m in ms if m["opened"] != m["fav"]]

    def cut(key, order):
        out = [
            "| 分组 | 热门没赢 n | 开平 | 开负 | 平占比 | 市场条件预期平占比 |",
            "|---|---|---|---|---|---|",
        ]
        for val in order:
            g = [m for m in fails if key(m) == val]
            if not g:
                continue
            n, dr = len(g), sum(m["opened"] == "1" for m in g)
            exp = sum(m["p"]["1"] / (m["p"]["1"] + m["p"][m["dog"]]) for m in g) / n
            out.append(f"| {val} | {n} | {dr} | {n - dr} | {pct(dr / n)} | {pct(exp)} |{small(n)}")
        return out

    n, dr = len(fails), sum(m["opened"] == "1" for m in fails)
    exp = sum(m["p"]["1"] / (m["p"]["1"] + m["p"][m["dog"]]) for m in fails) / max(n, 1)
    lines = [
        f"热门没赢共 {n} 场：开平 {dr}、开负 {n - dr}（平占 {pct(dr / max(n, 1))}，市场条件预期 {pct(exp)}）。",
        "",
        "按档：",
        *cut(lambda m: m["tier"], ("A", "a", "B", "b", "C", "D")),
        "",
        "按主客热门：",
        *cut(lambda m: "主场热门" if m["fav"] == "3" else "客场热门", ("主场热门", "客场热门")),
        "",
        "按洞在不在热门：",
        *cut(lambda m: m["hole"], ("在热门", "不在热门", "缺")),
    ]
    return lines, {"n": n, "draw": dr, "exp": exp}


# —— 3. 对手能不能抓 ————————————————————————————————————————————————

RULERS = {
    "研究翻车面标签（弱 → 抓不住）": lambda m: (
        None if m["flip_label"] is None else ("不能" if m["flip_label"] == "弱" else "能")
    ),
    "legs 弱方路径强度（weak → 抓不住）": lambda m: (
        None if m["path"] is None else ("不能" if m["path"] == "weak" else "能")
    ),
    "c1.q3a 弱方能进球（✗ → 抓不住）": lambda m: (
        None if m["q3a"] is None else ("能" if m["q3a"] else "不能")
    ),
    "q3a 带限定（✗ 或「✓ 但 / 弱 / 低产」→ 抓不住）": lambda m: (
        None if m["q3a_soft"] is None else ("能" if m["q3a_soft"] else "不能")
    ),
    "洞不在热门（弱方 / 无 → 没洞可抓）": lambda m: (
        None if m["hole"] == "缺" else ("不能" if m["hole"] == "不在热门" else "能")
    ),
    "组合：洞不在热门 或 翻车面标签弱": lambda m: (
        None
        if m["hole"] == "缺" and m["flip_label"] is None
        else "不能"
        if (m["hole"] == "不在热门" or m["flip_label"] == "弱")
        else "能"
    ),
    "C 档条件 ③（✗ → 抓不住，只 C 档）": lambda m: (
        None if m["c3"] not in ("✓", "✗") else ("能" if m["c3"] == "✓" else "不能")
    ),
    "fatigue_upset.exploit（无 → 抓不住；现行机械口径）": lambda m: (
        None if m["exploit"] is None else ("不能" if m["exploit"] == "无" else "能")
    ),
    "弱方近况场均进球 <1.0（研究状态文字）": lambda m: (
        None if m["dog_gpg"] is None else ("不能" if m["dog_gpg"] < 1.0 else "能")
    ),
    "组合：翻车面标签弱 或 q3a ✗": lambda m: (
        "不能"
        if (m["flip_label"] == "弱" or m["q3a"] is False)
        else None
        if (m["flip_label"] is None and m["q3a"] is None)
        else "能"
    ),
    "组合：翻车面标签弱 且 q3a 不是 ✓": lambda m: (
        None
        if m["flip_label"] is None
        else "不能"
        if (m["flip_label"] == "弱" and m["q3a"] is not True)
        else "能"
    ),
}


def block_catch(ms: list[dict]) -> tuple[list[str], list[dict]]:
    lines = [
        "| 尺子 | 有热门场 能/不能/不明 | 热门没赢：不能组 平/n | 能组 平/n | 不能组市场条件预期 | 能组市场条件预期 | 不能组热门胜率 vs 市场 | Fisher p（不能 vs 能，平占比） |",
        "|---|---|---|---|---|---|---|---|",
    ]
    lines2 = [
        "| 尺子 | 不能组热门没赢 n | 规则落平对 | 按价格大面（平/负取价高）对 | 差 |",
        "|---|---|---|---|---|",
    ]
    out = []
    for name, f in RULERS.items():
        tag = [(m, f(m)) for m in ms]
        cnt = {k: sum(1 for _, t in tag if t == k) for k in ("能", "不能", None)}
        res = {}
        for side in ("不能", "能"):
            g = [m for m, t in tag if t == side]
            fails = [m for m in g if m["opened"] != m["fav"]]
            n = len(fails)
            dr = sum(m["opened"] == "1" for m in fails)
            exp = (
                sum(m["p"]["1"] / (m["p"]["1"] + m["p"][m["dog"]]) for m in fails) / n
                if n
                else None
            )
            fw = sum(m["opened"] == m["fav"] for m in g)
            efw = sum(m["p"][m["fav"]] for m in g)
            res[side] = {"n": n, "draw": dr, "exp": exp, "all": len(g), "fw": fw, "efw": efw}
        a, b = res["不能"]["draw"], res["不能"]["n"] - res["不能"]["draw"]
        c, d = res["能"]["draw"], res["能"]["n"] - res["能"]["draw"]
        p = fisher(a, b, c, d)
        no, yes = res["不能"], res["能"]
        lines.append(
            f"| {name} | {cnt['能']}/{cnt['不能']}/{cnt[None]} | {no['draw']}/{no['n']}（{pct(no['draw'] / no['n']) if no['n'] else '—'}） "
            f"| {yes['draw']}/{yes['n']}（{pct(yes['draw'] / yes['n']) if yes['n'] else '—'}） | {pct(no['exp'])} | {pct(yes['exp'])} "
            f"| {no['fw']}/{no['all']} vs {no['efw']:.1f} | {fmtp(p)} |{small(no['n'])}"
        )
        fails = [m for m, t in tag if t == "不能" and m["opened"] != m["fav"]]
        rule = sum(m["opened"] == "1" for m in fails)
        by_price = sum(
            m["opened"] == ("1" if m["p"]["1"] >= m["p"][m["dog"]] else m["dog"]) for m in fails
        )
        lines2.append(
            f"| {name} | {len(fails)} | {rule} | {by_price} | {rule - by_price:+d} |{small(len(fails))}"
        )
        out.append(
            {"name": name, "cnt": cnt, "res": res, "p": p, "rule": rule, "by_price": by_price}
        )
    return lines + ["", "翻车面怎么落（只看「抓不住」组里热门没赢的场）：", *lines2], out


# —— 4. 补哪一面 ——————————————————————————————————————————————————


def _pointer(counts: list[int] | None, fav: str) -> str | None:
    """[热, 平, 冷] 计数 → 丢最小那面得到的组合；最小有并列 → None。"""
    if not counts or sum(counts) == 0:
        return None
    lo = min(counts)
    if counts.count(lo) > 1:
        return None
    return {0: "平反", 1: "正反", 2: "正平"}[counts.index(lo)]


def _open_counts(text) -> list[int] | None:
    try:
        got = [int(x) for x in str(text or "").split("/")]
    except ValueError:
        return None
    return got if len(got) == 3 else None


def block_cover(ms: list[dict]) -> tuple[list[str], dict]:
    def covered(m, combo):
        return m["opened"] in combo_faces(combo, m["fav"])

    lines = ["| 分组 | n | 正平活 | 正反活 | 市场预期 正平/正反 |", "|---|---|---|---|---|"]
    groups = [("全部有热门", ms)]
    groups += [
        (f"{t} 档", [m for m in ms if m["tier"] == t]) for t in ("A", "a", "B", "b", "C", "D")
    ]
    groups += [
        ("主场热门", [m for m in ms if m["fav"] == "3"]),
        ("客场热门", [m for m in ms if m["fav"] == "0"]),
    ]
    for name, g in groups:
        if not g:
            continue
        n = len(g)
        zp, zf = sum(covered(m, "正平") for m in g), sum(covered(m, "正反") for m in g)
        ezp = sum(m["p"][m["fav"]] + m["p"]["1"] for m in g)
        ezf = sum(m["p"][m["fav"]] + m["p"][m["dog"]] for m in g)
        lines.append(f"| {name} | {n} | {zp} | {zf} | {ezp:.1f}/{ezf:.1f} |{small(n)}")

    def price_ptr(m):
        lo = min(FACES, key=lambda f: (m["p"][f], -FACES.index(f)))
        return {m["fav"]: "平反", "1": "正反", m["dog"]: "正平"}[lo]

    pointers = {
        "价格法（丢价格最小面）": price_ptr,
        "§1d 同格分布（丢场数最少的一面）": lambda m: _pointer(
            _open_counts(m["d1_open"]), m["fav"]
        ),
        "最像 k 场（局面卡，停售前写的）": lambda m: (
            _pointer(m["near"], m["fav"]) if m["near"] and m["card_ok"] else None
        ),
        "本地模型最强组合（局面卡，停售前写的）": lambda m: (
            m["sig"]["best"] if m["sig"] and m["card_ok"] else None
        ),
    }
    lines += [
        "",
        "| 指向来源 | 有指向的场 | 指向组合活 | 同一批价格法活 | 与价格法不同的场 | 其中指向活 / 价格法活 |",
        "|---|---|---|---|---|---|",
    ]
    facts = {}
    for name, f in pointers.items():
        got = [(m, f(m)) for m in ms]
        got = [(m, c) for m, c in got if c]
        n = len(got)
        alive = sum(covered(m, c) for m, c in got)
        palive = sum(covered(m, price_ptr(m)) for m, _ in got)
        diff = [(m, c) for m, c in got if c != price_ptr(m)]
        da = sum(covered(m, c) for m, c in diff)
        dp = sum(covered(m, price_ptr(m)) for m, _ in diff)
        lines.append(
            f"| {name} | {n} | {alive} | {palive} | {len(diff)} | {da} / {dp} |{small(len(diff))}"
        )
        facts[name] = (n, alive, palive, len(diff), da, dp)
    return lines, facts


def _z(obs: float, ps: list[float]) -> str:
    var = sum(x * (1 - x) for x in ps)
    return "—" if var <= 0 else f"{(obs - sum(ps)) / math.sqrt(var):+.2f}"


def block_extra(ms: list[dict]) -> list[str]:
    """偏离市场的 z（正态近似，样本内、未校正）：热门胜率与热门没赢时的平占比。"""
    lines = [
        "| 分组 | 场 | 热门开 / 市场预期 | z | 热门没赢 n | 平 / 市场条件预期 | z |",
        "|---|---|---|---|---|---|---|",
    ]
    groups = [
        ("洞不在热门", lambda m: m["hole"] == "不在热门"),
        ("洞在热门", lambda m: m["hole"] == "在热门"),
        (
            "洞不在热门 或 翻车面标签弱",
            lambda m: m["hole"] == "不在热门" or m["flip_label"] == "弱",
        ),
        ("C 档", lambda m: m["tier"] == "C"),
    ]
    groups += [
        (f"洞不在热门·{t} 档", lambda m, t=t: m["hole"] == "不在热门" and m["tier"] == t)
        for t in ("B", "b", "C", "D")
    ]
    for name, f in groups:
        g = [m for m in ms if f(m)]
        if not g:
            continue
        fw = sum(m["opened"] == m["fav"] for m in g)
        pf = [m["p"][m["fav"]] for m in g]
        fails = [m for m in g if m["opened"] != m["fav"]]
        q = [m["p"]["1"] / (m["p"]["1"] + m["p"][m["dog"]]) for m in fails]
        dr = sum(m["opened"] == "1" for m in fails)
        lines.append(
            f"| {name} | {len(g)} | {fw} / {sum(pf):.1f} | {_z(fw, pf)} | {len(fails)} | {dr} / {sum(q):.1f} "
            f"| {_z(dr, q)} |{small(len(fails))}"
        )
    return lines


# —— 5. 选场骨架 ——————————————————————————————————————————————————


def block_skeleton(items: list[dict]) -> tuple[list[str], dict]:
    lines = ["| 期 | D0 九场对 | 字典九场对 | 两套重合场 | D0 早于停售 |", "|---|---|---|---|---|"]
    tot = {"d0": [], "dict": []}
    for it in items:
        res = it["results"]

        def hit(faces, res=res):
            if not isinstance(faces, dict) or len(faces) != 9:
                return None
            return sum(
                1
                for no, f in faces.items()
                if res[int(no) - 1] == VOID or res[int(no) - 1] in str(f)
            )

        d0 = None
        for cand in it["draft"].get("candidates") or []:
            if cand.get("label") == DRAFT_LABEL and cand.get("channel") == "renjiu":
                d0 = cand.get("faces")
        built = parse_bj(it["draft"].get("built_at"))
        early = bool(built and it["deadline"] and built < it["deadline"])
        main = (it["packet"].get("main_shape") or {}).get("faces")
        h0, hd = hit(d0), hit(main)
        same = len(set(map(str, d0 or {})) & set(map(str, main or {}))) if d0 and main else None
        if h0 is not None and early:
            tot["d0"].append(h0)
        if hd is not None:
            tot["dict"].append(hd)
        lines.append(
            f"| {it['issue']} | {'—' if h0 is None else f'{h0}/9'} | {'—' if hd is None else f'{hd}/9'} "
            f"| {'—' if same is None else same} | {'是' if early else '否（不计）'} |"
        )
    summ = {
        k: (len(v), sum(v), sum(x == 9 for x in v), sum(x >= 8 for x in v)) for k, v in tot.items()
    }
    return lines, summ


# —— 汇总 ————————————————————————————————————————————————————————


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--from", dest="start", type=int, default=26152)
    ap.add_argument("--to", dest="end", type=int, default=26186)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument(
        "--exclude-late", action="store_true", help="停售后才落盘的包整期不计（敏感性）"
    )
    a = ap.parse_args()
    zdir = a.data_dir / "zucai"
    results_all = read_json(zdir / "official-results.json", {}) or {}
    items, skipped = [], []
    for i in range(a.start, a.end + 1):
        it = load_issue(zdir, str(i), results_all)
        if it and a.exclude_late and it["late_packet"]:
            it = None
        (items if it else skipped).append(it or str(i))
    ms = [m for it in items for m in match_rows(it, zdir)]
    late = sorted({it["issue"] for it in items if it["late_packet"]})
    t2_lines, t2 = block_t2(ms)
    flip_lines, flip = block_flip(ms)
    catch_lines, catch = block_catch(ms)
    cover_lines, cover = block_cover(ms)
    sk_lines, sk = block_skeleton(items)
    doc = {
        "issues": [it["issue"] for it in items],
        "skipped": skipped,
        "late_packets": late,
        "matches": len(ms),
        "t2": {k: v for k, v in t2.items()},
        "flip": flip,
        "catch": [
            {
                "name": c["name"],
                "cnt": {str(k): v for k, v in c["cnt"].items()},
                "res": c["res"],
                "p": c["p"],
            }
            for c in catch
        ],
        "cover": cover,
        "skeleton": sk,
    }
    body = {
        "extra": block_extra(ms),
        "t2": t2_lines,
        "flip": flip_lines,
        "catch": catch_lines,
        "cover": cover_lines,
        "skeleton": sk_lines,
    }
    if a.json:
        a.json.write_text(
            json.dumps({"summary": doc, "tables": body}, ensure_ascii=False, indent=1, default=str)
        )
    if a.out:
        title = {
            "t2": "表 1 胆表读法",
            "flip": "表 2 翻车形式",
            "catch": "表 3 对手能不能抓：候选尺子",
            "cover": "表 4 补哪一面",
            "skeleton": "表 5 选场骨架",
            "extra": "表 0 偏离市场的 z（洞位与 C 档）",
        }
        head = (
            f"样本：{doc['issues'][0]}–{doc['issues'][-1]} 共 {len(doc['issues'])} 期、有热门的非作废场 {len(ms)} 场；"
            f"没开奖或缺包不计：{'、'.join(doc['skipped']) or '无'}；包在停售后才落盘的期（仍计入）："
            f"{'、'.join(late) or '无'}。\n"
        )
        a.out.write_text(
            head
            + "\n"
            + "\n".join(f"### {title[k]}\n\n" + "\n".join(v) + "\n" for k, v in body.items())
        )
    print(json.dumps(doc, ensure_ascii=False, default=str, indent=1)[:6000])


if __name__ == "__main__":
    main()
