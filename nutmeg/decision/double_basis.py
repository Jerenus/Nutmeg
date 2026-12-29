# ruff: noqa: E501  （说明与提示一行一句，不折行）
"""终审双选的两处补强（Jun 2026-12-22；`FROM`＝26189 起，26188 及以前停售的旁车不回填、不改写）。

来历：新分析链跑了 26187、26188 两期，定稿死掉的 8 场里 6 场开平；写成「主客」双的 9 格里 4 格死在平；
26187 的 6 个错格里 3 个是判断里有平、预算放不下被收成单。Jun 2026-12-22 在事项上定了两处的做法：

- 问「双选里排掉的面没有具体依据的格，怎么处理？」→「给出我理由和洞面后人裁」。
- 问「预算放不下要把双收成单时，按什么顺序收？」→「按终审判断收（第二面最不活的先收）」。

**一、双选排掉的面要写依据。** 终审对票面上每条双选（胜负彩、任九都算；也包括判断里是双、被预算收成单的格）
在旁车 `final.doubles` 写一行：

    {"ticket": "sfc" | "rj1" | "rj2",   # 胜负彩 / 任九第 1、2 张（`final.renjiu.tickets` 的顺序）
     "no": "9",
     "face": "31",                     # 判断里的双（310 顺序的两面）；被收成单的格也写判断里的双
     "drop": "0",                      # 排掉的那一面
     "drop_kind": "具体" | "无具体",    # 有具体依据 / 没有具体依据
     "drop_basis": "一句话依据",        # 具体：点名缺员、风格或机制、T1「弱方赢球路径薄 / 无」、对手抓不住……
                                       #   能指到研究或 T1 里的一句话；无具体：只因为它是价格最小面，或说不出理由
     "second": "1",                    # 第二面（两面里收单时先去掉的那一面）
     "second_live": "活" | "一般" | "不活",
     "second_why": "一句话依据",
     "cut": false}                     # 这格在票面上是不是被预算收成了单（帽逼单）；收成单时票面＝face 去掉 second

「没有具体依据」且还在票面上的双（`cut` 为 false）**一律进人裁清单**：`final.conflicts` 一条，`key`＝
`nb:<ticket>:<场>`（`conflict_key`），`source`＝`SOURCE`（「排面无据」），另写两项——`reason`（理由：留这两面的
理由，和排掉那一面为什么说不出依据，一两句）与 `hole`（洞面：这场的洞在哪一方、对手能不能抓，取 T1 的标记）；
照现有契约写 a（维持）/ b（把排掉的面加回来：胜负彩成包，或任九换出这场，取对全对概率影响小的那种并写明）、
`lean`、`impact`（注数、金额、全对概率用 `betslip preview-set` 算）、`no`、`a_face` / `b_face`。**不许代裁**
（这一类的裁决不写 `by: nutmeg-delegated`）。

**二、预算放不下时的收单顺序。** `final.cut_order`＝{票: [场, …]}，第二面最不活的排最前（不活 → 一般 → 活）；
帽或刹车档放不下时就按这份顺序把双收成单，收到放得下为止——收成单的格（`cut` 为 true）必须是这份顺序的
前几格。机器另算一份对照顺序（`machine_order`）：每条双收成单（留价高的一面）后全对概率掉多少，掉得最少的
排前；口径同 `betslip preview-set`（legs-base fair 连乘；任九选场多于 9 场时是「至少中 9 场」的概率）。
**机器序只展示、只计数，不用它定票面。** 帽逼单不再逐条排进人裁清单最前面（Jun 2026-12-19 那句改写，
2026-12-22），改在页面「收单顺序」小表里标明。

**核对**（`check_lines`）：`packet-check` 26189 起逐条报——票面上的双缺这组字段、判断是双而票面是单却没写行、字段不合格式、收单顺序缺格或
没按第二面最不活的排前、收成单的格不是顺序的前几格、「没有具体依据」的格不在人裁清单里（或缺理由、洞面，
或被代裁）——**只报不拦**，退出码不变。

**五条全不成立的帽逼单**（`ZERO_FROM`＝26190 起；Jun 2026-12-28「不管帽逼单，页面上标出来」）：收成单的格里，
五条条件（旁车 `marks` ①–⑤，「?」算不成立）一条都不成立的，定稿块和逐场卡由机器标明（`zero_cuts`）；判断不了的格
标「缺」并写原因，不猜。不新增要人填的字段。`zero_check` 给 `packet-check` 一行核对：机器得出的格、已出页面上的
标记、旁车里手写的「五条全不成立·帽逼单」三处对不对得上，只报不拦。

**计数**（`tallies`，`retro tally auto` 机械算，`FROM` 起；**机械计数，不是 RSI 实验**，不登记、不进 `rsi`）：
- `dropbasis.concrete` / `dropbasis.none`：票面上的双，排掉的面有具体依据 / 没有具体依据：排掉的面开出 / 格
  （带市场预期；同一场同一排掉面同类只算一格，多张票重复的不重计）；`dropbasis.gap`：票面上的双缺字段 / 票面的双。
- `cutorder.cut`：帽逼成的单（`cut`）：单对 / 格（带市场预期）。
- `cutorder.judge_only` / `cutorder.machine_only`：判断序和机器序收的格不同时——判断序收了、机器序不收的格：
  票面的单对 / 格；机器序会收、判断序没收的格：机器那张单（留价高的一面）对 / 格。机器序收几格＝这张票实际收了
  几格。

复盘：`judgment final-retro` 出「双选排掉的面与收单顺序」一段（`retro_lines`），复盘「各环节记分」照抄两行。
"""
from __future__ import annotations

import html
import re

from nutmeg.decision import final_review as fr
from nutmeg.decision.zucai_official import VOID

FROM = 26189
"""这一期起 `packet-check` 报缺、计数开始记（Jun 2026-12-22）；26188 及以前停售的旁车不回填。"""

ZERO_FROM = 26190
"""这一期起机器标「五条全不成立的帽逼单」（Jun 2026-12-28）；以前的期页面不变。"""

FIELD = "doubles"
ORDER_FIELD = "cut_order"
KINDS = ("具体", "无具体")
KIND_CN = {"具体": "有具体依据", "无具体": "没有具体依据"}
LIVE = ("不活", "一般", "活")
"""第二面活不活；收单顺序按这个次序排（不活的先收）。"""
SOURCE = "排面无据"
"""「没有具体依据」的格进人裁清单时的 `source`（页面与计数靠它识别）。"""
KEY_PREFIX = "nb"
SFC = "sfc"
RENJIU_PICK = 9
_FAIR_KEY = {"3": "home", "1": "draw", "0": "away"}

e = html.escape


def required(issue) -> bool:
    s = str(issue or "").strip()
    return s.isdigit() and int(s) >= FROM


def conflict_key(ticket: str, no) -> str:
    return f"{KEY_PREFIX}:{ticket}:{_no(no)}"


def _no(no) -> str:
    s = str(no).strip()
    return str(int(s)) if s.isdigit() else s


def ticket_label(tid: str) -> str:
    if tid == SFC:
        return "胜负彩"
    if tid.startswith("rj") and tid[2:].isdigit():
        return f"任九{tid[2:]}"
    return tid


# —— 票面 ————————————————————————————————————————————————————————

def tickets(final: dict | None) -> dict[str, dict[str, str]]:
    """{票: {场: 面}}：胜负彩 `sfc`，任九按 `renjiu.tickets` 顺序 `rj1` / `rj2`。面写坏的票跳过。"""
    final = final if isinstance(final, dict) else {}
    out: dict[str, dict[str, str]] = {}
    sfc = (final.get("sfc") or {}).get("faces") if isinstance(final.get("sfc"), dict) else None
    if isinstance(sfc, dict):
        out[SFC] = {_no(k): str(v) for k, v in sfc.items()}
    rj = final.get("renjiu") if isinstance(final.get("renjiu"), dict) else {}
    for i, t in enumerate(rj.get("tickets") or [], 1):
        if isinstance(t, dict) and isinstance(t.get("faces"), dict):
            out[f"rj{i}"] = {_no(k): str(v) for k, v in t["faces"].items()}
    return out


def rows(final: dict | None) -> list[dict]:
    """`final.doubles` 里写成对象的行（`no` 归一成不带前导零的串）。没有 → []。"""
    got = (final or {}).get(FIELD) if isinstance(final, dict) else None
    return [{**r, "no": _no(r.get("no"))} for r in got or [] if isinstance(r, dict) and r.get("no") is not None]


def _canon(face) -> str | None:
    s = str(face or "")
    return s if s and all(c in fr.FACES for c in s) and s == "".join(c for c in fr.FACES if c in s) else None


def row_errors(r: dict, ticket_face: str | None) -> list[str]:
    """一行的格式与票面一致性 → 错误短句列表。"""
    out = []
    face = _canon(r.get("face"))
    if face is None or len(face) != 2:
        out.append("face 要写判断里的两面（310 顺序）")
        face = None
    drop = str(r.get("drop") or "")
    if face and (len(drop) != 1 or drop in face or drop not in fr.FACES):
        out.append(f"drop 要写排掉的那一面（{face} 排掉的是 {''.join(c for c in fr.FACES if c not in face)}）")
    if r.get("drop_kind") not in KINDS:
        out.append(f"drop_kind 只能是 {'/'.join(KINDS)}（有具体依据 / 没有具体依据）")
    if not str(r.get("drop_basis") or "").strip():
        out.append("drop_basis 要写一句依据")
    second = str(r.get("second") or "")
    if face and (len(second) != 1 or second not in face):
        out.append(f"second 要写两面里的第二面（{face} 里的一面）")
    if r.get("second_live") not in LIVE:
        out.append(f"second_live 只能是 {'/'.join(reversed(LIVE))}")
    if not str(r.get("second_why") or "").strip():
        out.append("second_why 要写一句依据")
    if not isinstance(r.get("cut"), bool):
        out.append("cut 要写 true/false（这格是不是被预算收成了单）")
    elif face and ticket_face is not None and len(second) == 1 and second in face:
        want = face.replace(second, "") if r["cut"] else face
        if ticket_face != want:
            out.append(f"票面是 {ticket_face}，按 cut={str(r['cut']).lower()} 应是 {want}")
    return out


def _by_ticket(final: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in rows(final):
        out.setdefault(str(r.get("ticket")), []).append(r)
    return out


def order_of(final: dict, tid: str) -> list[str]:
    got = (final.get(ORDER_FIELD) or {}).get(tid) if isinstance(final.get(ORDER_FIELD), dict) else None
    return [_no(x) for x in got] if isinstance(got, list) else []


def ruled(final: dict, tid: str, no: str) -> list[dict]:
    """这张票这一场最近一次裁决选的面 → [{key, face, faces（两种读法的面）}]；没裁或条目没写面 → []。
    `nb:<票>:<场>` 只管那张票；同一场多条裁决取时刻最晚的（有一条没写时刻就都算）。"""
    from nutmeg.decision.bj_time import parse_bj
    from nutmeg.decision.dissent import face_set, match_no

    rulings = final.get("rulings") if isinstance(final.get("rulings"), dict) else {}
    got = []
    for c in final.get("conflicts") or []:
        if not isinstance(c, dict) or match_no(c) != no:
            continue
        key = str(c.get("key"))
        if key.startswith(f"{KEY_PREFIX}:") and key != conflict_key(tid, no):
            continue
        r = rulings.get(key)
        pick = r.get("pick") if isinstance(r, dict) else None
        faces = {k: face_set(c.get(f"{k}_face")) for k in fr.LEANS}
        if pick in fr.LEANS and faces[pick]:
            got.append({"key": key, "face": faces[pick], "faces": set(faces.values()) - {None},
                        "at": parse_bj(r.get("at"))})
    if got and all(g["at"] for g in got):
        last = max(g["at"] for g in got)
        got = [g for g in got if g["at"] == last]
    return got


def judged_double(final: dict, row: dict, tid: str, no: str) -> tuple[str, str] | None:
    """这一场终审的判断是不是双 → (面, 出处)；不是双 → None。依次看裁决、T3 `choice`、
    T1 直接单或 T2 读成单（算单）、现行默认动作。"""
    choice = _canon((fr._by_no(final.get("t3")).get(no) or {}).get("choice"))
    faces = [r["face"] for r in ruled(final, tid, no)]
    if faces:
        face, src = min(faces, key=len), "裁决"
    elif choice:
        face, src = choice, "T3"
    elif ((fr._by_no(final.get("t1")).get(no) or {}).get("direct")
          or (fr._by_no(final.get("t2")).get(no) or {}).get("jun_read") == "单"):
        return None
    else:
        face, src = _canon(row.get("default")) or _canon(row.get("sfc_default")), "默认动作"
    return (face, src) if face and len(face) == 2 else None


def check_lines(packet: dict, issue) -> list[str]:
    """packet-check（`FROM` 起；只报不拦）：票面双缺字段、字段格式、收单顺序、「没有具体依据」进人裁清单。"""
    if not required(issue):
        return []
    final = packet.get("final") if isinstance(packet, dict) else None
    if not isinstance(final, dict):
        return []
    out: list[str] = []
    faces = tickets(final)
    by_t = _by_ticket(final)
    seen = set()
    for r in rows(final):
        tid, no = str(r.get("ticket")), r["no"]
        tag = f"final.doubles {ticket_label(tid)} 场 {no}"
        if tid not in faces or no not in faces[tid]:
            out.append(f"{tag}：票面上没有这一场（ticket 只能是 {'/'.join(faces) or 'sfc/rj1/rj2'}）")
            continue
        if (tid, no) in seen:
            out.append(f"{tag}：同一张票同一场写了两行")
        seen.add((tid, no))
        out += [f"{tag} {x}" for x in row_errors(r, faces[tid][no])]
    by_no = {_no(r.get("no")): r for r in packet.get("rows") or [] if isinstance(r, dict)}
    for tid, tf in faces.items():
        for no, face in sorted(tf.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 99):
            if len(face) == 1 and (tid, no) not in seen:
                got = judged_double(final, by_no.get(no) or {}, tid, no)
                if got:
                    out.append(f"final.doubles 缺 {ticket_label(tid)} 场 {no}：判断是 {got[0]}（{got[1]}），票面是单 {face}，"
                               "没写收成单的行（cut 写 true，cut_order 也要排上）")
            if len(face) == 2 and (tid, no) not in seen:
                out.append(f"final.doubles 缺 {ticket_label(tid)} 场 {no}（{face}）：排掉的面依据与第二面活不活")
    for tid, rs in by_t.items():
        if tid not in faces:
            continue
        order = order_of(final, tid)
        want = {r["no"] for r in rs}
        if sorted(order) != sorted(want) or len(order) != len(set(order)):
            out.append(f"final.cut_order.{tid} 要把这张票的双（判断里是双的格）各排一次：{'、'.join(sorted(want, key=_int))}")
            continue
        live = {r["no"]: r.get("second_live") for r in rs}
        ranks = [LIVE.index(live[n]) for n in order if live[n] in LIVE]
        if ranks != sorted(ranks):
            out.append(f"final.cut_order.{tid} 没按第二面最不活的排前（不活 → 一般 → 活）")
        cut = {r["no"] for r in rs if r.get("cut") is True}
        if cut and set(order[:len(cut)]) != cut:
            out.append(f"{ticket_label(tid)} 收成单的格（{'、'.join(sorted(cut, key=_int))}）不是收单顺序的前 {len(cut)} 格")
    conflicts = {str(c.get("key")): c for c in final.get("conflicts") or [] if isinstance(c, dict)}
    rulings = final.get("rulings") if isinstance(final.get("rulings"), dict) else {}
    for r in rows(final):
        tid = str(r.get("ticket"))
        if r.get("drop_kind") != "无具体" or r.get("cut") is True or tid not in faces:
            continue
        key = conflict_key(tid, r["no"])
        c = conflicts.get(key)
        tag = f"{ticket_label(tid)} 场 {r['no']} 排掉的面没有具体依据"
        if c is None:
            out.append(f"{tag}，要进人裁清单：key {key}、source「{SOURCE}」、写 reason（理由）与 hole（洞面）")
            continue
        if c.get("source") != SOURCE:
            out.append(f"人裁清单 {key} 的 source 要写「{SOURCE}」")
        for k, zh in (("reason", "理由"), ("hole", "洞面")):
            if not str(c.get(k) or "").strip():
                out.append(f"人裁清单 {key} 缺 {k}（{zh}）")
    for key, c in conflicts.items():
        if c.get("source") == SOURCE and fr.delegated(rulings.get(key)):
            out.append(f"人裁清单 {key}（{SOURCE}）不许代裁：裁决的 by 不能是 {fr.RULING_BY_DELEGATED}，交 Jun 裁")
    return out


# —— 五条全不成立的帽逼单（机器标，Jun 2026-12-28） ——————————————————————————————

def zero_cuts(packet: dict, issue) -> list[dict]:
    """帽逼单里五条全不成立的格 → [{ticket, no, face, gap}]：`gap` 是 None＝确定是，写了字＝信息不够、标「缺」。
    帽逼单看 `final.doubles` 的 `cut`；判断是双、票面是单却没写收单行的格，条件有成立的不列，其余标缺。"""
    final = packet.get("final") if isinstance(packet, dict) else None
    if not (str(issue).isdigit() and int(issue) >= ZERO_FROM and isinstance(final, dict)):
        return []
    by_no = {_no(r.get("no")): r for r in packet.get("rows") or [] if isinstance(r, dict)}
    have = {(str(r.get("ticket")), r["no"]): r for r in rows(final)}
    out = []
    for tid, tf in tickets(final).items():
        for no, face in sorted(tf.items(), key=lambda kv: _int(kv[0])):
            row, r = by_no.get(no) or {}, have.get((tid, no))
            if r is None:
                if len(face) != 1 or not judged_double(final, row, tid, no):
                    continue
                gap = "判断是双、票面是单，没写收单行"
            elif r.get("cut") is False or (len(face) != 1 and r.get("cut") is not True):
                continue
            else:
                gap = None if r.get("cut") is True and len(face) == 1 else "收单行和票面对不上"
            k = fr.passed(row)
            if k:
                continue
            if k is None:
                gap = "D 档不数五条条件" if row.get("tier") == "D" else "五条条件的标记不全"
            out.append({"ticket": tid, "no": no, "face": face, "gap": gap})
    return out


def _zero_text(cells: list[dict]) -> str:
    return "、".join(f"场 {x['no']}（单 {x['face']}）" for x in cells)


def zero_ticket_html(cells: list[dict], tid: str) -> str:
    """定稿块里那张票的一行；没有 → 空串。`data-zero-cut` 给 `zero_check` 读。"""
    mine = [x for x in cells if x["ticket"] == tid]
    sure, gaps = [x for x in mine if not x["gap"]], [x for x in mine if x["gap"]]
    out = ""
    if sure:
        keys = " ".join(f"{tid}:{x['no']}" for x in sure)
        out += (f'<p class="fn-line fn-zero" data-zero-cut="{e(keys)}"><b>五条全不成立的帽逼单</b>：{e(_zero_text(sure))}'
                "——预算放不下才收成单，不是判断单。</p>")
    if gaps:
        out += ('<p class="fn-line">五条全不成立的帽逼单，缺：'
                + e("；".join(f"场 {x['no']}（{x['gap']}）" for x in gaps)) + "</p>")
    return out


def zero_card_html(cells: list[dict], no: str) -> str:
    """逐场卡里的一行；没有 → 空串。"""
    mine = [x for x in cells if x["no"] == _no(no)]
    bits = [f"{ticket_label(x['ticket'])}单 {x['face']}" + (f"：缺（{x['gap']}）" if x["gap"] else "") for x in mine]
    return f'<b class="fn-zero">五条全不成立的帽逼单</b> {e("、".join(bits))}' if bits else ""


_ZERO_HAND = re.compile(r"五条全不成立·帽逼单】?((?:[、，\s]*场\s*\d+（单\s*[310]）)+)")
_ZERO_HAND_LABEL = re.compile(r"((?:[、，\s]*场\s*\d+)+)\s*是五条全不成立·帽逼单")


def _zero_hand(final: dict) -> set[tuple[str, str]]:
    """旁车里手写的标记（26190 出包会话的写法）：`【五条全不成立·帽逼单】场 2（单 0）、…` 与票名里的
    `场 5 是五条全不成立·帽逼单`。只读每张票的 `label` 与 `why`。"""
    rj = final.get("renjiu") if isinstance(final.get("renjiu"), dict) else {}
    blocks = {SFC: final.get("sfc"), **{f"rj{i}": t for i, t in enumerate(rj.get("tickets") or [], 1)}}
    return {(tid, _no(no)) for tid, b in blocks.items() if isinstance(b, dict)
            for text in (str(b.get("label") or ""), str(b.get("why") or ""))
            for rx in (_ZERO_HAND, _ZERO_HAND_LABEL) for run in rx.findall(text)
            for no in re.findall(r"场\s*(\d+)", run)}


def zero_check(packet: dict, issue, page: str | None) -> str | None:
    """`packet-check` 的一行（只报不拦）；`page` 是已出的 `<期>-packet.html` 全文，没有传 None。旧期 → None。"""
    final = packet.get("final") if isinstance(packet, dict) else None
    if not (str(issue).isdigit() and int(issue) >= ZERO_FROM and isinstance(final, dict)):
        return None
    cells = zero_cuts(packet, issue)
    want = {(x["ticket"], x["no"]) for x in cells if not x["gap"]}

    def name(got) -> str:
        by: dict[str, list[str]] = {}
        for tid, no in sorted(got, key=lambda x: (x[0] != SFC, x[0], _int(x[1]))):
            by.setdefault(tid, []).append(no)
        return "；".join(f"{ticket_label(t)} 场 {'、'.join(v)}" for t, v in by.items()) or "没有"

    parts = [f"机器得出 {name(want)}"]
    if gaps := [x for x in cells if x["gap"]]:
        parts.append("缺 " + "、".join(f"{ticket_label(x['ticket'])} 场 {x['no']}（{x['gap']}）" for x in gaps))
    bad = False
    marked = {tuple(k.split(":")) for run in re.findall(r'data-zero-cut="([^"]*)"', page or "") for k in run.split()}
    if page is None:
        parts.append("页面还没出")
    elif marked != want:
        bad = True
        parts.append(f"页面标的是 {name(marked)}，对不上，重出页面再核")
    else:
        parts.append("页面标的一致")
    hand = _zero_hand(final)
    if hand and hand != want:
        bad = True
        parts.append(f"旁车手写的是 {name(hand)}，对不上")
    elif hand:
        parts.append("旁车手写的一致")
    return ("⚠ " if bad else "") + "五条全不成立的帽逼单：" + "；".join(parts) + "（只报不拦）"


def _int(x: str) -> int:
    return int(x) if str(x).isdigit() else 99


# —— 机器序（只展示、只计数） ————————————————————————————————————————————

def fair_of(legs: dict | None) -> dict[str, dict]:
    """legs-base fair（`betslip preview-set` 不给 --fair-file 时的同一口径）→ {场: {home, draw, away}}。"""
    out = {}
    for no, leg in (legs or {}).items():
        f = (leg or {}).get("fair") if isinstance(leg, dict) else None
        if isinstance(f, dict) and all(isinstance(f.get(k), (int, float)) for k in _FAIR_KEY.values()):
            out[_no(no)] = f
    return out


def _mass(fair: dict, no: str, faces: str) -> float | None:
    f = fair.get(no)
    return None if f is None else sum(float(f[_FAIR_KEY[c]]) for c in faces)


def ticket_p(faces: dict[str, str], fair: dict, *, sfc: bool) -> float | None:
    """全对概率：胜负彩与 9 场任九是连乘；任九选场多于 9 场是「至少中 9 场」。缺 fair → None。"""
    ps = []
    for no, face in faces.items():
        m = _mass(fair, no, face)
        if m is None:
            return None
        ps.append(m)
    if sfc or len(ps) <= RENJIU_PICK:
        out = 1.0
        for p in ps:
            out *= p
        return out
    dist = [1.0]                      # 命中场数的分布（Poisson-binomial）
    for p in ps:
        nxt = [0.0] * (len(dist) + 1)
        for k, q in enumerate(dist):
            nxt[k] += q * (1 - p)
            nxt[k + 1] += q * p
        dist = nxt
    return sum(dist[RENJIU_PICK:])


def machine_single(face: str, fair: dict, no: str) -> str | None:
    """机器收单留价高的一面（平价时按 310 顺序取前一面）。"""
    ps = [(_mass(fair, no, c), c) for c in face]
    if any(p is None for p, _ in ps):
        return None
    return max(ps, key=lambda x: (x[0], -fr.FACES.index(x[1])))[1]


def machine_order(final: dict, legs: dict | None) -> dict[str, list[dict]]:
    """{票: [{no, keep, drop_pp, rel}]}，按收成单后全对概率掉得最少排前。全对概率在「判断的票」上算——
    被收成单的格先还原成判断里的双。缺 fair → 那张票 []。"""
    fair = fair_of(legs)
    faces = tickets(final)
    out: dict[str, list[dict]] = {}
    for tid, rs in _by_ticket(final).items():
        tf = faces.get(tid)
        if tf is None:
            continue
        judged = dict(tf)
        good = [r for r in rs if _canon(r.get("face")) and len(r["face"]) == 2 and r["no"] in tf]
        for r in good:
            judged[r["no"]] = r["face"]
        base = ticket_p(judged, fair, sfc=tid == SFC)
        items = []
        for r in good:
            keep = machine_single(r["face"], fair, r["no"])
            if base is None or keep is None:
                items = []
                break
            after = ticket_p({**judged, r["no"]: keep}, fair, sfc=tid == SFC)
            items.append({"no": r["no"], "keep": keep, "drop_pp": (base - after) * 100,
                          "rel": (base - after) / base if base else None})
        out[tid] = sorted(items, key=lambda x: (x["drop_pp"], _int(x["no"])))
    return out


def order_table(final: dict, legs: dict | None) -> list[dict]:
    """页面「收单顺序」小表的行：每张票按判断序排，带机器序名次与收单后全对掉多少。"""
    faces = tickets(final)
    mach = machine_order(final, legs)
    out = []
    for tid, rs in _by_ticket(final).items():
        if tid not in faces:
            continue
        by_no = {r["no"]: r for r in rs}
        order = [n for n in order_of(final, tid) if n in by_no] or sorted(by_no, key=_int)
        order += [n for n in sorted(by_no, key=_int) if n not in order]
        m_rank = {x["no"]: (i + 1, x) for i, x in enumerate(mach.get(tid) or [])}
        k = sum(1 for r in rs if r.get("cut") is True)
        m_cut = {x["no"] for x in (mach.get(tid) or [])[:k]}
        for i, no in enumerate(order, 1):
            r = by_no[no]
            rank, mx = m_rank.get(no, (None, None))
            out.append({"ticket": tid, "rank": i, "no": no, "face": r.get("face"), "second": r.get("second"),
                        "second_live": r.get("second_live"), "second_why": r.get("second_why"),
                        "drop": r.get("drop"), "drop_kind": r.get("drop_kind"), "drop_basis": r.get("drop_basis"),
                        "cut": r.get("cut") is True, "ticket_face": faces[tid].get(no),
                        "m_rank": rank, "m_keep": (mx or {}).get("keep"), "m_drop_pp": (mx or {}).get("drop_pp"),
                        "m_rel": (mx or {}).get("rel"), "m_cut": no in m_cut, "k": k})
    return out


# —— 页面 ————————————————————————————————————————————————————————

CSS = """
.cut-order td.cut{font-weight:600}
.cut-order .diff{color:var(--hit);font-weight:600}
"""


def _cn(faces) -> str:
    return "".join(fr.FACE_CN.get(c, c) for c in str(faces or "")) or "缺"


def render_html(view: dict) -> str:
    """胆与票一块的「收单顺序」小表：判断序与机器序并排，帽逼单标出来。只照旁车排版、机器序现算。
    没写 `final.doubles` 的期：`FROM` 以前返回空串（页面不变），之后写一行「缺」。"""
    packet = view.get("packet") or {}
    final = packet.get("final") if isinstance(packet.get("final"), dict) else None
    if final is None:
        return ""
    if not rows(final):
        if not required(view.get("issue")):
            return ""
        return ('<div class="cut-order" id="cutorder"><h3>收单顺序</h3><p class="pk-missing">'
                '缺：旁车 final.doubles / final.cut_order（终审对票面每条双写排掉的面依据与第二面活不活，26189 起）。</p></div>')
    trs = []
    for x in order_table(final, view.get("legs")):
        m = "缺" if x["m_rank"] is None else f"{x['m_rank']}（留{_cn(x['m_keep'])}，全对 −{x['m_drop_pp']:.2f}pp" + (
            f"，−{x['m_rel'] * 100:.0f}%）" if isinstance(x["m_rel"], float) else "）")
        diff = x["cut"] != x["m_cut"] and x["k"] > 0
        mark = (f'<b>收成单 {e(str(x["ticket_face"] or "缺"))}</b>（帽逼单）' if x["cut"] else
                f'双 {e(str(x["ticket_face"] or "缺"))}')
        if diff:
            mark += ('<div class="diff">机器序不收这格</div>' if x["cut"] else '<div class="diff">机器序会收这格</div>')
        trs.append(f'<tr><td>{e(ticket_label(x["ticket"]))}</td><td>{x["rank"]}</td><td>{e(x["no"])}</td>'
                   f'<td>{e(str(x["face"] or "缺"))}</td>'
                   f'<td>{e(_cn(x["second"]))} {e(str(x["second_live"] or "缺"))}<div class="sub">{e(str(x["second_why"] or ""))}</div></td>'
                   f'<td>{e(_cn(x["drop"]))}·{e(KIND_CN.get(x["drop_kind"], "缺"))}<div class="sub">{e(str(x["drop_basis"] or ""))}</div></td>'
                   f'<td>{e(m)}</td><td{" class=cut" if x["cut"] else ""}>{mark}</td></tr>')
    return ('<div class="cut-order" id="cutorder"><h3>收单顺序</h3>'
            '<p class="sub">预算（帽、刹车档）放不下时按终审的判断序把双收成单：第二面最不活的先收（Jun 2026-12-22）。'
            '机器序＝每条双收成单（留价高的一面）后全对概率掉得最少的排前，口径同 betslip preview-set，只展示、只计数，不定票面。'
            '帽逼单不再逐条排进人裁清单，在这里标明。</p>'
            '<div class="fn-wrap"><table class="fn"><thead><tr><th>票</th><th>判断序</th><th>场</th><th>判断的双</th>'
            '<th>第二面·活不活</th><th>排掉的面·依据</th><th>机器序（收单后全对掉）</th><th>票面</th></tr></thead>'
            f'<tbody>{"".join(trs)}</tbody></table></div></div>')


def conflict_extra(c: dict, final: dict) -> tuple[str, str] | None:
    """人裁清单里「排面无据」一类的两行：(理由, 洞面)；洞面没写时取 T1 标记并注明。别的条目 → None。"""
    if c.get("source") != SOURCE:
        return None
    reason = str(c.get("reason") or "").strip() or "缺"
    hole = str(c.get("hole") or "").strip()
    if not hole:
        t1 = fr._by_no(final.get("t1")).get(_no(c.get("no"))) or {}
        hole = (f"缺（取 T1：洞在{t1.get('hole_side') or '缺'}，对手{t1.get('catch') or '缺'}抓）" if t1 else "缺")
    return reason, hole


# —— 复盘与计数 ——————————————————————————————————————————————————————

def _opened(results: list[str], no: str) -> str | None:
    if not no.isdigit() or not 1 <= int(no) <= len(results):
        return None
    got = results[int(no) - 1]
    return None if got == VOID else got


def _expect(fair: dict, no: str, faces: str | None) -> float | None:
    return None if not faces else _mass(fair, no, faces)


def readings(packet: dict, legs: dict | None, results: list[str]) -> dict:
    """复盘与计数共用：{drop: {kind: [(no, drop, 开, 预期)]}, gap: (缺, 票面双), cut: [...], judge_only: [...],
    machine_only: [...]}；作废场不计。"""
    final = packet.get("final") if isinstance(packet.get("final"), dict) else {}
    fair = fair_of(legs)
    faces = tickets(final)
    out: dict = {"drop": {k: [] for k in KINDS}, "gap": [0, 0], "cut": [], "judge_only": [], "machine_only": []}
    seen = set()
    have = {(str(r.get("ticket")), r["no"]): r for r in rows(final)}
    for tid, tf in faces.items():
        for no, face in tf.items():
            if len(face) != 2:
                continue
            out["gap"][1] += 1
            r = have.get((tid, no))
            if r is None or row_errors(r, face):
                out["gap"][0] += 1
    for (tid, no), r in sorted(have.items(), key=lambda kv: (kv[0][0], _int(kv[0][1]))):
        o = _opened(results, no)
        if tid not in faces or no not in faces[tid] or o is None or row_errors(r, faces[tid][no]):
            continue
        if not r["cut"] and (no, r["drop"], r["drop_kind"]) not in seen:
            seen.add((no, r["drop"], r["drop_kind"]))
            out["drop"][r["drop_kind"]].append((no, r["drop"], o, _expect(fair, no, r["drop"])))
        if r["cut"]:
            single = faces[tid][no]
            out["cut"].append((no, single, o, _expect(fair, no, single), tid))
    mach = machine_order(final, legs)
    for tid, rs in _by_ticket(final).items():
        if tid not in faces:
            continue
        good = [r for r in rs if r["no"] in faces[tid] and not row_errors(r, faces[tid][r["no"]])]
        cut = {r["no"] for r in good if r["cut"]}
        items = mach.get(tid) or []
        if not cut or not items:
            continue
        m_cut = {x["no"]: x["keep"] for x in items[:len(cut)]}
        for no in sorted(cut - set(m_cut), key=_int):
            o = _opened(results, no)
            if o is not None:
                single = faces[tid][no]
                out["judge_only"].append((no, single, o, _expect(fair, no, single), tid))
        for no in sorted(set(m_cut) - cut, key=_int):
            o = _opened(results, no)
            if o is not None:
                out["machine_only"].append((no, m_cut[no], o, _expect(fair, no, m_cut[no]), tid))
    return out


COUNTERS = ("dropbasis.concrete", "dropbasis.none", "dropbasis.gap",
            "cutorder.cut", "cutorder.judge_only", "cutorder.machine_only")
COUNTER_NOTES = {
    "dropbasis.concrete": "终审票面上的双，排掉的面有具体依据：排掉的面开出 / 格（带市场预期；同一场同一面多张票只算一格；26189 起；机械计数）",
    "dropbasis.none": "终审票面上的双，排掉的面没有具体依据（进人裁清单「排面无据」）：排掉的面开出 / 格（带市场预期；26189 起；机械计数）",
    "dropbasis.gap": "终审票面上的双缺排面依据或第二面字段（final.doubles）：缺 / 票面的双（26189 起）",
    "cutorder.cut": "帽逼成的单（final.doubles cut=true，按终审收单顺序收）：单对 / 格（带市场预期；26189 起）",
    "cutorder.judge_only": "判断序收了、机器序不收的格：票面的单对 / 格（带市场预期；26189 起；机器序只展示）",
    "cutorder.machine_only": "机器序会收、判断序没收的格：机器那张单（留价高的一面）对 / 格（带市场预期；26189 起）",
}


def tallies(issue, packet: dict, legs: dict | None, results: list[str], *, source: str) -> list[dict]:
    """→ `issue_tallies.record` 的参数字典列表。`FROM` 以前、开奖串不是 14 场、没有 `final` → []。"""
    if not required(issue) or len(results) != 14 or not isinstance(packet.get("final"), dict):
        return []
    got = readings(packet, legs, results)
    out = []

    def rec(counter: str, cells, *, hit, empty: str, marks: tuple[str, str] = ("✓", "✗")) -> None:
        exp = [x[3] for x in cells if isinstance(x[3], (int, float))]
        note = "、".join(f"{x[0]} {_cn(x[1])} 开{_cn(x[2])}{marks[0] if hit(x) else marks[1]}" for x in cells) or empty
        expected = sum(exp) if cells and len(exp) == len(cells) else None
        if cells and expected is None:
            note += "；市场预期缺"
        out.append({"counter": counter, "hits": sum(1 for x in cells if hit(x)), "total": len(cells),
                    "expected": expected, "note": note, "source": source})

    def opened_dropped(x) -> bool:
        return x[2] == x[1]

    def single_right(x) -> bool:
        return x[2] in x[1]

    rec("dropbasis.concrete", got["drop"]["具体"], hit=opened_dropped, empty="本期没有有具体依据的双",
        marks=("（排掉的面开了）", ""))
    rec("dropbasis.none", got["drop"]["无具体"], hit=opened_dropped, empty="本期没有排面无据的双",
        marks=("（排掉的面开了）", ""))
    out.append({"counter": "dropbasis.gap", "hits": got["gap"][0], "total": got["gap"][1], "expected": None,
                "note": f"票面的双 {got['gap'][1]} 格，缺字段 {got['gap'][0]} 格", "source": source})
    rec("cutorder.cut", got["cut"], hit=single_right, empty="本期没有帽逼成的单")
    rec("cutorder.judge_only", got["judge_only"], hit=single_right, empty="判断序与机器序收的格相同（或没有收单）")
    rec("cutorder.machine_only", got["machine_only"], hit=single_right, empty="判断序与机器序收的格相同（或没有收单）")
    return out


def retro_lines(packet: dict, legs: dict | None, results: list[str], issue) -> list[str]:
    """`judgment final-retro` 的一段（复盘「各环节记分」照抄末尾两行）。"""
    final = packet.get("final") if isinstance(packet.get("final"), dict) else None
    head = ["**双选排掉的面与收单顺序**（26189 起；口径见 `nutmeg/decision/double_basis.py`）", ""]
    if not final or not rows(final):
        if not required(issue):          # 26188 及以前：旧旁车没有这组字段，不显示
            return []
        return head + ["本期旁车没有 `final.doubles`（终审没写）：两类排掉的面与收单顺序缺。", ""]
    got = readings(packet, legs, results)
    out = head + ["| 票 | 场 | 判断的双 | 排掉 | 依据 | 收成单 | 开 | 排掉的面开没开 |", "|---|---|---|---|---|---|---|---|"]
    faces = tickets(final)
    for r in sorted(rows(final), key=lambda r: (str(r.get("ticket")), _int(r["no"]))):
        tid, no = str(r.get("ticket")), r["no"]
        o = _opened(results, no)
        bad = tid not in faces or no not in faces[tid] or row_errors(r, faces[tid][no])
        hit = "—" if bad or o is None else ("开了 ✗" if o == r.get("drop") else "没开 ✓")
        out.append(f"| {ticket_label(tid)} | {no} | {_cn(r.get('face'))} | {_cn(r.get('drop'))} "
                   f"| {KIND_CN.get(r.get('drop_kind'), '缺')} | {('是 ' + _cn(faces[tid].get(no))) if r.get('cut') is True and not bad else '否'} "
                   f"| {_cn(o) if o else '作废'} | {'字段不全' if bad else hit} |")

    def cnt(cells, hit) -> str:
        return f"{len(cells)} 格，{sum(1 for x in cells if hit(x))}"

    con, non = got["drop"]["具体"], got["drop"]["无具体"]
    line1 = (f"双选排掉的面：有具体依据 {len(con)} 格、排掉的面开出 {sum(1 for x in con if x[2] == x[1])}；"
             f"没有具体依据 {len(non)} 格、开出 {sum(1 for x in non if x[2] == x[1])}"
             f"（票面上的双、同一场同一面多张票只算一格；缺字段 {got['gap'][0]}/{got['gap'][1]}）。")
    cut = got["cut"]
    jo, mo = got["judge_only"], got["machine_only"]

    def nos(cells) -> str:
        return "、".join(f"{ticket_label(x[4])}场{x[0]}" for x in cells) or "无"

    line2 = (f"帽逼成的单 {len(cut)} 格（{nos(cut)}）：单对 {sum(1 for x in cut if x[2] in x[1])}；"
             f"判断序与机器序不同的格：判断序收、机器序不收 {cnt(jo, lambda x: x[2] in x[1])} 对（{nos(jo)}）；"
             f"机器序会收、判断序没收 {cnt(mo, lambda x: x[2] in x[1])} 对（{nos(mo)}）。")
    return out + ["", line1, line2, ""]
