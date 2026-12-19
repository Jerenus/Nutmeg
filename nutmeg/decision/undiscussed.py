"""「没讨论过的改动」计数（Jun 2026-12-19「设这个计数」）：每期记改对几格、改错几格、无影响几格。

只记数——不改规则、不拦票、不进审票与默认动作。两个比较基准分开记，各自写明是哪一版：

- `undiscussed.draft.*`：实购足彩票（任九 / 胜负彩）对**同渠道停售前最后一版初稿**——
  `<期>-draft.json` 里 label＝「初稿」的候选（`built_at` 写进来源；初稿在本期最早开球之后才重建的，
  备注标 ⚠）。这是「人对机器初稿的全部改动」，不分讨论过没有。
- `undiscussed.talk.*`：实购票对**登记时标的讨论版**（登记簿 `discussed`：桥后票 / Jun 定过的
  草案，`betslip register --discussed-faces`；事后补标走 `betslip discussed`，补标写
  at_registration=false）。
  与讨论版不同的格＝未讨论的格。没有讨论版标记的票不进这一项，备注点名。

一格的判法（作废场按「活」算）：
- 同一场两边都有、面不同：基准活、实票死＝改错；基准死、实票活＝改对；其余＝无影响。
- 实票加了基准没有的场：实票死＝改错，活＝无影响（任九多押一场只会多一个死法）。
- 实票丢了基准有的场：基准死＝改对，活＝无影响。

每族三项 `wrong|right|neutral`，hits＝该类格数，total＝本期改过的格数（三项 total 相同）。
**26186 起记**（26186 由这里回填，与当期复盘手数一致：对初稿 17 格 错 6 对 1 无影响 10；对讨论版
10 格 错 4 对 1 无影响 5），旧期不回填。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.decision.files import read_json
from nutmeg.decision.zucai_official import VOID

FROM_ISSUE = "26186"
KINDS = ("wrong", "right", "neutral")
KIND_ZH = {"wrong": "改错", "right": "改对", "neutral": "无影响"}
FAMILIES = {"draft": "停售前最后一版初稿", "talk": "登记时标的讨论版"}
SOURCE = "auto："


def _alive(face: str | None, opened: str) -> bool | None:
    if face is None:
        return None
    return opened == VOID or opened in str(face)


def classify(base: str | None, real: str | None, opened: str) -> str:
    """一格 → wrong / right / neutral（口径见文首）。"""
    lb, lr = _alive(base, opened), _alive(real, opened)
    if base is None:                      # 加场
        return "neutral" if lr else "wrong"
    if real is None:                      # 丢场
        return "right" if lb is False else "neutral"
    if lb and not lr:
        return "wrong"
    if lr and not lb:
        return "right"
    return "neutral"


def compare(base: dict, real: dict, results: list[str]) -> list[dict]:
    """两版票面 → 改过的格 [{no, base, real, opened, kind}]，按场号排。"""
    out = []
    for no in sorted(set(base) | set(real), key=int):
        b, r = base.get(no), real.get(no)
        if b == r:
            continue
        opened = results[int(no) - 1]
        out.append({"no": no, "base": b, "real": r, "opened": opened,
                    "kind": classify(b, r, opened)})
    return out


def _cell_text(tag: str, c: dict) -> str:
    if c["base"] is None:
        move = f"加场 {c['real']}"
    elif c["real"] is None:
        move = f"丢场（原 {c['base']}）"
    else:
        move = f"{c['base']}→{c['real']}"
    return f"{tag}·{c['no']} {move} 开{c['opened']}"


def _first_kickoff(slips) -> str:
    stamps = sorted(s.first_kickoff for s in slips if s.first_kickoff)
    return stamps[0] if stamps else ""


def cells(data_dir: Path, issue: str, results: list[str]) -> dict:
    """本期两族的逐格结果：{family: {"cells": [(tag, cell)], "base": 说明, "missing": [...]}}。
    没有实购足彩票 → {}。"""
    from nutmeg.decision.betslip import ZUCAI_CHANNELS, load_slips
    from nutmeg.decision.bj_time import aware

    slips = [s for s in load_slips(data_dir, issue=str(issue))
             if s.purchased and s.channel in ZUCAI_CHANNELS and s.faces]
    if not slips:
        return {}
    slips.sort(key=lambda s: s.slip_id)
    zdir = Path(data_dir) / "zucai"
    draft = read_json(zdir / f"{issue}-draft.json", {}) or {}
    firsts = {c.get("channel"): c.get("faces") for c in draft.get("candidates") or []
              if c.get("label") == "初稿" and isinstance(c.get("faces"), dict)}
    built = str(draft.get("built_at") or "")
    kick = _first_kickoff(slips)
    late = bool(built and kick and aware(built) >= aware(kick))
    out = {"draft": {"cells": [], "missing": [],
                     "base": f"{issue}-draft.json「初稿」（同渠道；built_at {built or '缺'}"
                             + ("；⚠ 在本期最早开球之后重建过" if late else "") + "）"},
           "talk": {"cells": [], "missing": [], "base": "登记簿 discussed（登记时标的讨论版）"}}
    for s in slips:
        tag = s.slip_id.removeprefix(f"{issue}-")
        base = firsts.get(s.channel)
        if base:
            out["draft"]["cells"] += [(tag, c) for c in compare(base, s.faces, results)]
        else:
            out["draft"]["missing"].append(f"{tag}（{s.channel} 没有初稿）")
        talk = (s.discussed or {}).get("faces")
        if talk:
            out["talk"]["cells"] += [(tag, c) for c in compare(talk, s.faces, results)]
            out["talk"].setdefault("labels", []).append(
                f"{tag}＝{s.discussed.get('label') or '缺'}"
                + ("" if s.discussed.get("at_registration") else "（补标）"))
        else:
            out["talk"]["missing"].append(f"{tag}（没有讨论版标记）")
    return out


def tallies(data_dir: Path, issue: str, results: list[str]) -> list[dict]:
    """→ `issue_tallies.record` 的参数字典列表（counter/hits/total/note/source）。
    `FROM_ISSUE` 以前的期、没有实购足彩票的期 → []。"""
    if str(issue) < FROM_ISSUE or len(results) != 14:
        return []
    got = cells(data_dir, issue, results)
    out: list[dict] = []
    for fam, d in got.items():
        src = f"{SOURCE}betslips 实购＋{d['base']}＋官方开奖"
        if not d["cells"] and d["missing"] and fam == "talk" and not d.get("labels"):
            out.append({"counter": f"undiscussed.{fam}.wrong",
                        "note": "缺：本期实票都没有讨论版标记（" + "、".join(d["missing"]) + "）",
                        "source": src})
            continue
        total = len(d["cells"])
        tail = []
        if d.get("labels"):
            tail.append("讨论版 " + "；".join(d["labels"]))
        if d["missing"]:
            tail.append("不进本项 " + "、".join(d["missing"]))
        for kind in KINDS:
            mine = [_cell_text(tag, c) for tag, c in d["cells"] if c["kind"] == kind]
            note = (f"{KIND_ZH[kind]} {len(mine)}/{total}"
                    + (("：" + "、".join(mine)) if mine else "")
                    + ("｜" + "｜".join(tail) if tail else ""))
            out.append({"counter": f"undiscussed.{fam}.{kind}", "hits": len(mine),
                        "total": total, "note": note, "source": src})
    return out


def _fmt(counts: dict, fam: str) -> str:
    c = counts.get(fam)
    if not c or c.get("total") is None:
        return "缺"
    return (f"{c['total']} 格：改错 {c['wrong']}、改对 {c['right']}、无影响 {c['neutral']}")


def _counts(rows: list[dict]) -> tuple[dict, set]:
    """账行 → {fam: {total, wrong, right, neutral}}（total 按期取一次）、计入的期。"""
    out: dict[str, dict] = {}
    issues: set[str] = set()
    for r in rows:
        parts = r["counter"].split(".")
        if len(parts) != 3 or parts[0] != "undiscussed" or r.get("hits") is None:
            continue
        _, fam, kind = parts
        c = out.setdefault(fam, {"total": 0, "wrong": 0, "right": 0, "neutral": 0, "_seen": set()})
        c[kind] += r["hits"]
        if r["issue"] not in c["_seen"]:
            c["_seen"].add(r["issue"])
            c["total"] += r["total"]
        issues.add(r["issue"])
    return out, issues


def retro_line(data_dir: Path, issue: str, results: list[str], ledger_rows: list[dict]) -> str:
    """复盘 §5 一行：本期数（现算）＋累计（账里其余期＋本期）。只记数。"""
    if str(issue) < FROM_ISSUE:
        return f"**未讨论的改动**（只记数，{FROM_ISSUE} 起）：本期在起记期之前，不记。"
    mine = [{"issue": str(issue), **r} for r in tallies(data_dir, issue, results)]
    now, _ = _counts(mine)
    rest = [r for r in ledger_rows if r["issue"] != str(issue)
            and r["counter"].startswith("undiscussed.")]
    cum, issues = _counts(rest + mine)
    n = len(issues)
    return ("**未讨论的改动**（只记数，不改规则、不拦票；`undiscussed.*`）："
            f"本期对初稿 {_fmt(now, 'draft')}；对讨论版 {_fmt(now, 'talk')}"
            f"｜累计 {n} 期（{FROM_ISSUE} 起）对初稿 {_fmt(cum, 'draft')}"
            f"；对讨论版 {_fmt(cum, 'talk')}"
            "｜基准：初稿＝停售前最后一版 `<期>-draft.json`「初稿」（同渠道），"
            "讨论版＝登记时标的 `discussed`。")
