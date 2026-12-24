# ruff: noqa: E501  （说明与提示一行一句，不折行）
"""终审定稿的对账（Jun 2026-12-24 同意；`FROM`＝26189 起）：只提醒、只显示，不拦、不改票面与许可。

票常在最后一步改，旁边手填的数和依据没跟着改时没人提示。这里核三件事，`packet-check` 各报一行 ⚠：

1. **本期实际的帽**（`caps` / `cap_lines`）：`bankroll.issue_brake`（刹车、当期承诺、常设定额取更严；Jun 的覆盖
   已算在里面）。胜负彩和任九每一张比单票帽，两种玩法合计比整期帽。读不到记分牌时退回代码里的常设定额，写明。
2. **全对概率**（`p_lines`）：用 `double_basis.ticket_p`（口径同 `betslip preview-set`）按票面重算，和旁车写的
   `p` 差过容差就提醒；写成百分数的认出来。
3. **票面与判断**（`face_lines`）：停售前裁决选的面、T3 的 `choice` 与票面不同，又没有收成单的行（`final.doubles`
   里 `cut` 为 true）。任九没选进来的场不算。判断是双、票面是单、没写行的归 `double_basis.check_lines` 报。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.decision import double_basis as db
from nutmeg.decision import final_review as fr

FROM = 26189
P_ABS = 0.00006
"""旁车的 p 照抄到小数点后四位（0.12% 写 0.0012），舍入最多差 0.00005；再留一点余量。"""
P_REL = 0.02
"""另容相对 2%：出票价与 legs-base 之间的小幅刷新。单改一格双 / 单，全对概率至少变一成以上。"""


def required(issue) -> bool:
    s = str(issue or "").strip()
    return s.isdigit() and int(s) >= FROM


# —— 本期实际的帽 ——————————————————————————————————————————————————

def caps(data_dir: Path | str, issue) -> dict:
    """{slip_yuan, issue_yuan, reason}：本期单票帽、整期帽与原因。"""
    from nutmeg.decision.bankroll import STANDING_PRECOMMIT_KEY, issue_brake

    slip, total = fr.SFC_CAP_YUAN, fr.SFC_CAP_YUAN + fr.RENJIU_CAP_YUAN
    try:
        got = issue_brake(Path(data_dir), str(issue))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        got = None
    if got is None:
        return {"slip_yuan": slip, "issue_yuan": total, "reason": "常设定额（代码里的数；记分牌里没读到本期的帽）"}
    if STANDING_PRECOMMIT_KEY in got["reason"]:
        return dict(got)
    return {"slip_yuan": min(slip, got["slip_yuan"]), "issue_yuan": min(total, got["issue_yuan"]),
            "reason": f"{got['reason']}；常设定额（代码里的数）"}


def caps_text(cap: dict) -> str:
    return f"单票 ≤¥{cap['slip_yuan']:,}、整期 ≤¥{cap['issue_yuan']:,}（{cap['reason']}）"


def costs(final: dict) -> list[tuple[str, int]]:
    """[(票, 金额)]：注数按票面现算；面写坏的票跳过（`validate` 另报）。"""
    sfc = final.get("sfc") if isinstance(final.get("sfc"), dict) else {}
    rj = final.get("renjiu") if isinstance(final.get("renjiu"), dict) else {}
    out = [("胜负彩", fr.sfc_cost(sfc.get("faces")))]
    tickets = rj.get("tickets") if isinstance(rj.get("tickets"), list) else []
    out += [(f"任九第 {i} 张", fr.renjiu_cost(t.get("faces"))) for i, t in enumerate(tickets, 1) if isinstance(t, dict)]
    return [(name, cost["price"]) for name, cost in out if cost]


def cap_lines(final: dict, cap: dict) -> list[str]:
    tail = f"（{cap['reason']}）；要照出由 Jun 行权覆盖，并记一条裁决"
    got = costs(final)
    out = [f"{name}定稿 ¥{price:,} 超过本期单票帽 ¥{cap['slip_yuan']:,}，超 ¥{price - cap['slip_yuan']:,}{tail}"
           for name, price in got if price > cap["slip_yuan"]]
    total = sum(price for _, price in got)
    if total > cap["issue_yuan"]:
        out.append(f"整期定稿合计 ¥{total:,}（{'＋'.join(f'{n} ¥{p:,}' for n, p in got)}）超过本期整期帽 "
                   f"¥{cap['issue_yuan']:,}，超 ¥{total - cap['issue_yuan']:,}{tail}")
    return out


# —— 全对概率 ————————————————————————————————————————————————————

def _close(written: float, calc: float) -> bool:
    return abs(written - calc) <= max(P_ABS, P_REL * calc)


def p_lines(final: dict, legs: dict | None) -> list[str]:
    fair = db.fair_of(legs)
    rj = final.get("renjiu") if isinstance(final.get("renjiu"), dict) else {}
    tickets = rj.get("tickets") if isinstance(rj.get("tickets"), list) else []
    out = []
    for tid, faces in db.tickets(final).items():
        sfc = tid == db.SFC
        good = fr.sfc_cost(faces) if sfc else fr.renjiu_cost(faces)
        p = (final["sfc"] if sfc else tickets[int(tid[2:]) - 1]).get("p")
        if good is None or isinstance(p, bool) or not isinstance(p, int | float):
            continue                                     # 面或 p 写坏了：`validate` 已报
        name = db.ticket_label(tid)
        calc = db.ticket_p(faces, fair, sfc=sfc)
        if calc is None:
            out.append(f"{name}的全对概率没核：legs-base 缺价")
        elif not _close(p, calc):
            why = ("像是写成了百分数，p 要写小数" if _close(p / 100, calc)
                   else "改票或换价后要重跑 betslip preview-set 再抄")
            out.append(f"{name}写的全对概率 p={p:g} 与票面对不上：按 legs-base 价重算是 {calc:.5f}（{calc * 100:.2f}%）；{why}")
    return out


# —— 票面与判断 ——————————————————————————————————————————————————

def face_lines(final: dict) -> list[str]:
    cut = {(str(r.get("ticket")), r["no"]) for r in db.rows(final) if r.get("cut") is True}
    t3 = fr._by_no(final.get("t3"))
    out = []
    for tid, faces in db.tickets(final).items():
        for no, face in sorted(faces.items(), key=lambda kv: db._int(kv[0])):
            if (tid, no) in cut:
                continue
            name = f"{db.ticket_label(tid)} 场 {no}"
            ruled = db.ruled(final, tid, no)
            want = [r["face"] for r in ruled]
            if want and face not in want:
                if len(min(want, key=len)) == 2 and len(face) == 1:
                    continue                             # 双收成单没写行：`double_basis.check_lines` 报
                out.append(f"{name} 票面 {face}，裁决 {ruled[0]['key']} 选的是 {want[0]}，没有收成单的行：票面或裁决有一处没跟着改")
                continue
            choice = db._canon((t3.get(no) or {}).get("choice"))
            if choice and len(choice) == 2 and len(face) == 1:
                continue
            if choice and face != choice and not any(choice in r["faces"] for r in ruled):
                out.append(f"{name} 票面 {face}，T3 选的是 {choice}，没有收成单的行：票面或 T3 有一处没跟着改")
    return out


def check_lines(packet: dict, issue, *, data_dir: Path | str, legs: dict | None = None) -> list[str]:
    """packet-check（`FROM` 起；只报不拦）。"""
    final = packet.get("final") if isinstance(packet, dict) else None
    if not required(issue) or not isinstance(final, dict):
        return []
    return cap_lines(final, caps(data_dir, issue)) + p_lines(final, legs) + face_lines(final)
