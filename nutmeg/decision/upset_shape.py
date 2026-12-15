"""翻车形状的机器计数（Jun 2026-12-15「翻车形状改成机器自动记并补齐」）。

复盘 D 段原文：翻了的场「形状平/负各记一笔进 scoreboard.tags（n=40 前只记不用）、标弱/标真实
分开计数」。2026-10-16 起手记在 `scoreboard.tags.upset_shape`，停在 26160；这里把同一口径写成
代码，随 `retro tally auto` 进计数账（`experiments/issue-tallies.jsonl`）。

口径（照手记的 `detail`「口径」一句，2026-10-16 立）：
- **翻车**＝市场模态没开。模态取 legs-base `fair` 比例去水（`packet_merged.price_of`，与其余机械
  计数同一份价），legs-base 没有这场再用旁车行的 `market`；平局是模态的场没有热门，不计；
  作废场不计。
- **形状**：开平记「平」；开第三面（热门输）记「负」（手记 26158 起写作「第三面」，同一件事）。
- **标签**：旁车 §1 翻车面列（`flip`）的 弱 / 真实 / 强（`packet_merged.flip_label`）；列里认不出
  再读 legs-base 研究的 `strength_balance.underdog_path.strength`；都没有记「缺」。
- **写面**：翻车面列「→」后写的面；写了两个不同的面不判，没写记缺。只写进备注，不另立计数——
  标真实的写面对不对已有手记键 `upset_real_face_right`，标弱的翻没翻已有 `upset_weak_flip`。

只计数：不进许可、不改默认动作、不进 `packet-check`。`UPSET_FROM` 以前的期是手记（26142、26148、
26158、26159、26160 五期，2026-12-15 原样迁进计数账），不回算。
"""
from __future__ import annotations

import re

UPSET_FROM = 26161
KEYS = ("upset_shape.all", "upset_shape.weak", "upset_shape.real")
LABEL_CN = {"weak": "弱", "real": "真实", "strong": "强"}
_ARROW_FACES = re.compile(r"([310])\s*\(")
_STRENGTH = {"weak": "weak", "real": "real", "strong": "strong"}


def written_faces(flip) -> list[str]:
    """翻车面列「→」之后写的面（去重、保序）。
    '… → 研究第二面 1(26)／系统第二面 0(28)' → ['1', '0']。"""
    text = str(flip or "")
    if "→" not in text:
        return []
    out: list[str] = []
    for face in _ARROW_FACES.findall(text.split("→", 1)[1]):
        if face not in out:
            out.append(face)
    return out


def label_of(row: dict | None, leg: dict | None) -> tuple[str | None, str]:
    """→ (weak/real/strong 或 None, 出处)。"""
    from nutmeg.decision.packet_merged import flip_label

    got = flip_label((row or {}).get("flip"))
    if got:
        return got, "flip"
    path = ((leg or {}).get("strength_balance") or {}).get("underdog_path") or {}
    got = _STRENGTH.get(str(path.get("strength") or "").strip().lower())
    return (got, "research") if got else (None, "")


def cells(packet: dict, legs: dict, results: list[str]) -> dict:
    """一期的翻车场 → {"flips": [...], "draw_modal": [...], "no_price": [...], "void": [...]}。
    每个翻车场 {no, fav, p, opened, shape(平/负), label, label_src, written, face_ok}。"""
    from nutmeg.decision.packet_merged import fav_face, price_of
    from nutmeg.decision.zucai_official import VOID

    rows = {}
    for r in packet.get("rows") or []:
        if isinstance(r, dict) and str(r.get("no", "")).strip().isdigit():
            rows[str(int(str(r["no"]).strip()))] = r
    legs = legs if isinstance(legs, dict) else {}
    out: dict[str, list] = {"flips": [], "draw_modal": [], "no_price": [], "void": []}
    for i, opened in enumerate(results, start=1):
        no = str(i)
        if opened == VOID:
            out["void"].append(no)
            continue
        row, leg = rows.get(no), legs.get(no)
        m = (row or {}).get("market") if isinstance((row or {}).get("market"), dict) else {}
        page = [m.get(k) for k in ("3", "1", "0")]
        price = price_of(leg, page if all(isinstance(x, (int, float)) for x in page) else None)
        if not price:
            out["no_price"].append(no)
            continue
        fav = fav_face(price)
        if fav is None:
            out["draw_modal"].append(no)
            continue
        if opened == fav:
            continue
        label, src = label_of(row, leg)
        written = written_faces((row or {}).get("flip"))
        out["flips"].append({
            "no": no, "fav": fav, "p": max(price), "opened": opened,
            "shape": "平" if opened == "1" else "负", "label": label, "label_src": src,
            "written": written,
            "face_ok": (opened == written[0]) if len(written) == 1 else None,
        })
    return out


def _cell_note(c: dict) -> str:
    written = ("写" + c["written"][0] + ("✓" if c["face_ok"] else "✗") if len(c["written"]) == 1
               else "写两面" if c["written"] else "写面缺")
    label = LABEL_CN.get(c["label"], "标签缺")
    if c["label_src"] == "research":
        label += "(研究)"
    return f"{c['no']} 模{c['fav']}·{c['p']:.0f}→{c['opened']} {written} {label}"


def tallies(issue: str, packet: dict, legs: dict, results: list[str], *, source: str) -> list[dict]:
    """→ 计数账记录（`issue_tallies.record` 的参数字典列表，由调用方套 `record`）。
    `UPSET_FROM` 以前的期 → []（手记为准）。整期没有一场取得到价 → 只有文字的「缺」。"""
    if not str(issue).isdigit() or int(issue) < UPSET_FROM or len(results) != 14:
        return []
    got = cells(packet, legs, results)
    flips = got["flips"]
    tail = []
    if got["draw_modal"]:
        tail.append(f"平局为模态不计 {'、'.join(got['draw_modal'])}")
    if got["no_price"]:
        tail.append(f"价缺 {'、'.join(got['no_price'])}")
    if len(got["no_price"]) + len(got["void"]) == 14:
        return [{"counter": "upset_shape.all", "hits": None, "total": None,
                 "note": "缺：这一期 legs-base 与旁车都没有市场价", "source": source}]
    out = []
    groups = (("upset_shape.all", flips),
              ("upset_shape.weak", [c for c in flips if c["label"] == "weak"]),
              ("upset_shape.real", [c for c in flips if c["label"] == "real"]))
    for counter, group in groups:
        if counter != "upset_shape.all" and not group:
            continue
        draws = sum(c["shape"] == "平" for c in group)
        note = f"平 {draws} / 负 {len(group) - draws}"
        if group:
            note += "：" + "、".join(_cell_note(c) for c in group)
        if counter == "upset_shape.all":
            ok = [c["face_ok"] for c in group if c["face_ok"] is not None]
            note += f"；写面对 {sum(ok)}/{len(ok)}" if ok else ""
            note += ("；" + "；".join(tail)) if tail else ""
        out.append({"counter": counter, "hits": draws, "total": len(group), "note": note,
                    "source": source})
    return out
