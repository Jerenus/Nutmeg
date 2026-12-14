"""14 场看法稿（2026-12-14 Jun 拍板）。

Jun 的定义：不计成本、只看不买的一张稿，把我们对 14 场每一场的最终看法平铺出来——单 / 双 / 包。
单和双要判得严；**包只在实在看不透时才用：包等于这场样本作废（浪费钱也浪费样本），所以包也必须
留下一个判断**——出包的 agent 在旁车每个看法为包的行上写 `full_lean`（一个面 3/1/0）和
`full_why`（一句为什么看不透），写法与 `draw_read` 同处（`rows[i]` 上）。

数据源就是现成的研究处方：`<期>-draft.json` 的 `prescription.faces`（＝legs-base 处方；初稿 D0
就是从它按盖住概率挑 9 场）。本模块只读：不改处方的面、不改初稿算法、不写任何文件。市场价取
同一份 draft.json 每场的 `market`（＝legs-base 去水价）。

用处三个：分析包与报告页的票形对照第一行与 §2 的 14 格面、§1 一览与决策卡每场的「看法」
小标记（`label`）；`judgment packet-check` 对 26185 起的期查包的倾向面（`errors`）；
`retro tally auto` 按期记单 / 双命中与市场预期、包的场数与倾向面命中
（`issue_tallies.view_tallies`）。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.decision.files import read_json

VIEW_FROM = 26185            # 这一期起看法为包的场必写 full_lean / full_why
LEAN_FACES = ("3", "1", "0")
LABEL = "14 场看法稿（不计成本，只看不买）"
_KEY = {"3": "home", "1": "draw", "0": "away"}


def _norm(face) -> str | None:
    face = "".join(d for d in "310" if d in str(face or ""))
    return face or None


def kind(face: str) -> str:
    return {1: "single", 2: "double"}.get(len(face), "full")


def of_draft(draft: dict | None) -> dict | None:
    """draft.json → {faces {场号: 面}, market {场号: {3,1,0}}, counts, sfc_yuan, p}；
    没有处方 → None。
    `p`＝按市场价的 14 场全对概率（每场盖住的面的市场概率之和连乘；缺价 → None）。"""
    if not isinstance(draft, dict):
        return None
    pres = draft.get("prescription") if isinstance(draft.get("prescription"), dict) else {}
    raw = pres.get("faces") if isinstance(pres.get("faces"), dict) else {}
    faces = {str(int(no)): f for no, face in raw.items()
             if str(no).isdigit() and (f := _norm(face))}
    if not faces:
        return None
    faces = dict(sorted(faces.items(), key=lambda kv: int(kv[0])))
    legs = draft.get("legs") if isinstance(draft.get("legs"), dict) else {}
    market: dict[str, dict[str, float]] = {}
    for no in faces:
        m = (legs.get(no) or {}).get("market") or (legs.get(no) or {}).get("belief") or {}
        if all(isinstance(m.get(k), (int, float)) for k in _KEY.values()):
            market[no] = {c: float(m[k]) for c, k in _KEY.items()}
    counts = {"single": 0, "double": 0, "full": 0}
    for face in faces.values():
        counts[kind(face)] += 1
    p = None
    if len(market) == len(faces):
        p = 1.0
        for no, face in faces.items():
            p *= sum(market[no][c] for c in face)
    sfc = pres.get("sfc_stake_yuan")
    return {"faces": faces, "market": market, "counts": counts, "p": p,
            "sfc_yuan": sfc if isinstance(sfc, (int, float)) else None}


def load(zucai_dir: Path | str, issue: str) -> dict | None:
    return of_draft(read_json(Path(zucai_dir) / f"{issue}-draft.json", None))


def lean_of(row: dict | None) -> str | None:
    lean = str((row or {}).get("full_lean") or "").strip()
    return lean if lean in LEAN_FACES else None


def label(face: str | None, row: dict | None = None) -> str:
    """一场的小标记：单 X / 双 XY / 包（倾向 X）；包没写倾向 → 包（倾向 缺）。"""
    if not face:
        return "缺"
    if kind(face) == "full":
        return f"包（倾向 {lean_of(row) or '缺'}）"
    return f"{'单' if kind(face) == 'single' else '双'} {face}"


def shape_text(doc: dict) -> str:
    c = doc["counts"]
    return f"{c['single']}单{c['double']}双{c['full']}包"


def required(issue) -> bool:
    s = str(issue or "").strip()
    return s.isdigit() and int(s) >= VIEW_FROM


def errors(doc: dict | None, rows_by_no: dict, issue) -> list[str]:
    """packet-check 用：看法为包的场要有倾向面与理由（26185 起必填；更早的期写了也照核）。"""
    must = required(issue)
    if doc is None:
        return ([f"draft.json 没有 prescription.faces，看法稿出不来（{VIEW_FROM} 起要它）"]
                if must else [])
    out = []
    for no, face in doc["faces"].items():
        if kind(face) != "full":
            continue
        row = rows_by_no.get(no) or {}
        lean, why = row.get("full_lean"), str(row.get("full_why") or "").strip()
        if lean is None and not why:
            if must:
                out.append(f"场 {no} 看法为包：缺 full_lean（倾向面 3/1/0）与 full_why"
                           f"（为什么看不透），{VIEW_FROM} 起必填")
            continue
        if lean_of(row) is None:
            out.append(f"场 {no} full_lean 只能是 3 / 1 / 0 中的一个面（现为「{lean}」）")
        if not why:
            out.append(f"场 {no} full_why 要写一句为什么看不透")
    return out
