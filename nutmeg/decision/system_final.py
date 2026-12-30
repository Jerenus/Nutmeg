# ruff: noqa: E501  （口径与说明一行一句，不折行）
"""「系统对 Jun」同格配对账（2026-12-30；27001 起）：**只记分，不是登记实验，不进规则、不进票、不拦票。**

来由：终审定稿是滚动改写的，Jun 的裁决和亲定票会写回去（26188 定稿最后就是 Jun 的票），事后分不出哪一格是系统的主意。
所以每期把定稿另存一份 `<期>-system-final.json`，**只写一次**，把 Jun 亲裁改掉的格还原成系统开口前的倾向；
开奖后拿它和 Jun 的实票、同一刻的按价形一场一场比。

- **时刻**（`window`）：基准＝停售与售日 20:00 里早的那个。基准前 165 分钟（17:15）那档价出来后算起；定稿的会话交稿时
  （17:45 前后）跑 `judgment system-final --issue <期> --write`；没跑的，基准前 120 分钟（18:00）起第一次巡检
  （`zucai-lineup-watch`）自动存。停售后不存。用的价或定稿早于 17:15 那一档的照存，写进 `flags`。
- **还原**（`before_jun`）：Jun 亲裁（代裁不算）和系统倾向不同、两面都写了、票面正是裁中的面 → 换回系统倾向的面
  （还原后注数可能超帽，只影响这本账）；条目没写全两面、或票面两边都不是 → 这一格记 `unclear`，不计。落不到一场的裁决
  （张数、钱数），和裁的那场票上没选的（换过场），还原不了，写进 `flags`。
- **逐场算**：一种玩法里一方几张票取平均（盖住某面的张数 ÷ 选了这场的张数）；两方都选了这场、盖法不同才算一场。
  X＝甲盖中 − 乙盖中，市场预期 E＝Σp·X，方差＝Σp·X² − E²，价用文件里冻住的 `fair`。盖得多的一方预期也高，看 X − E。
  任九只有一方选的场不计，在备注里报场数。作废场不计。
- **计数**：`vsjun.{sys_minus_jun, sys_minus_price, jun_minus_price}.{sfc, rj}`；Jun 没买那种玩法就只记系统对按价。
- **遮住**：系统对按价和前瞻实验 F33 几乎是同一批格，Jun 对按价加上系统对 Jun 就能推出它，所以这两项的累计
  跟着 F33 一起遮（`issue_tallies.SEALED`），逐期表照常给；系统对 Jun 的累计不遮。
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.decision import double_basis as db
from nutmeg.decision import final_review as fr
from nutmeg.decision import two_paths as tp
from nutmeg.decision.bj_time import BJ, parse_bj
from nutmeg.decision.dissent import _stamp, face_set, match_no
from nutmeg.decision.draft_d0 import _link_exclusive
from nutmeg.decision.files import read_json
from nutmeg.decision.zucai_official import VOID

FROM = 27001
LEAN = "system_lean_before"
BASE_HOUR = 20
PRICE_LEAD, AUTO_LEAD = timedelta(minutes=165), timedelta(minutes=120)
PREFIX = "vsjun."
CHANNELS = {"sfc": "胜负彩", "rj": "任九"}
SIDES = {"sys": "系统", "jun": "Jun", "price": "按价"}
PAIRS = (("sys", "jun"), ("sys", "price"), ("jun", "price"))
COUNTERS = tuple(f"{PREFIX}{a}_minus_{b}.{ch}" for a, b in PAIRS for ch in CHANNELS)
SEALED = tuple(c for c in COUNTERS if "price" in c)
COUNTER_NOTES = {
    f"{PREFIX}{a}_minus_{b}.{ch}": f"{zh}里{SIDES[a]}与{SIDES[b]}盖法不同的场：{SIDES[a]}净多盖中的格（可为负、可有小数）/ 场"
                                   f"（带市场预期；只记分，{FROM} 起）"
    for a, b in PAIRS for ch, zh in CHANNELS.items()}


class SystemFinalError(ValueError):
    pass


def required(issue) -> bool:
    s = str(issue or "").strip()
    return s.isdigit() and int(s) >= FROM


def path_of(zucai_dir: Path, issue) -> Path:
    return Path(zucai_dir) / f"{issue}-system-final.json"


def window(sale_deadline) -> tuple[datetime, datetime, datetime] | None:
    """→ (17:15 那档价的时刻, 巡检自动存的起点, 停售)；停售时刻读不出 → None。"""
    closes = parse_bj(sale_deadline)
    if closes is None:
        return None
    closes = closes.astimezone(BJ)
    base = min(closes, closes.replace(hour=BASE_HOUR, minute=0, second=0, microsecond=0))
    return base - PRICE_LEAD, base - AUTO_LEAD, closes


# —— 裁决前的系统票面 ——————————————————————————————————————————————————

def before_jun(final: dict) -> dict:
    """→ {`tickets`: {票: {场: 面}}, `restored`, `unclear`, `lost`, `jun_rulings_seen`}。口径见文首。"""
    faces = {tid: dict(f) for tid, f in db.tickets(final).items()}
    seen, restored, unclear, lost = [], [], [], []
    ruled = [c for c in fr.rulings_applied(final) if c["ruled"] and not c["delegated"]]
    late = datetime.max.replace(tzinfo=BJ)
    # 同一格裁过几次：从最后一次往回还原，还到最早那次之前的倾向
    for c in sorted(ruled, key=lambda c: parse_bj(c.get("ruling_at")) or late, reverse=True):
        no, lean = match_no(c), c.get(LEAN) if c.get(LEAN) in fr.LEANS else c.get("lean")
        seen.append({"key": c.get("key"), "no": no, "pick": c["pick"], "lean": lean,
                     "a_face": c.get("a_face"), "b_face": c.get("b_face"), "at": c.get("ruling_at")})
        if lean == c["pick"]:
            continue
        if no is None:
            lost.append(str(c.get("key")))
            continue
        key = str(c.get("key"))
        scope = key.split(":")[1] if key.startswith(f"{db.KEY_PREFIX}:") else tp._scope(
            "".join(str(c.get(k) or "") for k in ("a", "b", "ruling_note")))
        took = face_set(c.get(f"{c['pick']}_face"))
        want = face_set(c.get(f"{lean}_face")) if lean in fr.LEANS else None
        on = [tid for tid, t in faces.items() if no in t and not (scope and not tid.startswith(scope))]
        if not on:
            lost.append(str(c.get("key")))
        for tid in on:
            ticket = faces[tid]
            now = ticket[no]
            if took is None or want is None:
                unclear.append({"ticket": tid, "no": no, "key": c.get("key"), "why": "条目没写全两面或倾向"})
            elif now == want:
                continue
            elif now == took:
                ticket[no] = want
                restored.append({"ticket": tid, "no": no, "from": now, "to": want, "key": c.get("key")})
            else:
                unclear.append({"ticket": tid, "no": no, "key": c.get("key"), "why": f"票面 {now} 两种读法都不是"})
    return {"tickets": faces, "restored": restored, "unclear": unclear, "lost": lost[::-1], "jun_rulings_seen": seen}


def _replace(final: dict, faces: dict[str, dict[str, str]]) -> dict:
    out = copy.deepcopy(final)
    if db.SFC in faces:
        out["sfc"]["faces"] = faces[db.SFC]
    for i, t in enumerate((out.get("renjiu") or {}).get("tickets") or [], 1):
        if f"rj{i}" in faces:
            t["faces"] = faces[f"rj{i}"]
    return out


def _path(doc: dict | None) -> dict[str, dict[str, str]]:
    """`two_paths` 的一边 → {票: {场: 面}}。"""
    doc = doc or {}
    out = {db.SFC: doc["sfc"]["faces"]} if doc.get("sfc") else {}
    return out | {f"rj{i}": t["faces"] for i, t in enumerate((doc.get("renjiu") or {}).get("tickets") or [], 1)}


def _open_move(intl: dict | None) -> dict[str, dict[str, float]]:
    """国际盘开盘到现在各面动了几个点（`<期>-odds-intl.json` 的 `micro.drift_*_pp`）→ {场: {面: 点}}；没有的场不写。"""
    keys = {"3": "drift_home_pp", "1": "drift_draw_pp", "0": "drift_away_pp"}
    return {str(m.get("match_no")): {f: d[k] for f, k in keys.items()} for m in (intl or {}).get("matches") or []
            if isinstance(d := m.get("micro"), dict) and all(isinstance(d.get(k), (int, float)) for k in keys.values())}


def build(issue, packet: dict, legs_doc: dict, sale_deadline, *, now: datetime, by: str, intl: dict | None = None, **search) -> dict:
    """要存的内容。时刻不对、没有定稿、缺价 → `SystemFinalError`。`intl`：国际盘文件，只取开盘以来的位移（F37 并排用）。`search`：按价形搜索的参数（测试用）。"""
    if not required(issue):
        raise SystemFinalError(f"{FROM} 起才存")
    if (w := window(sale_deadline)) is None:
        raise SystemFinalError("停售时刻读不出")
    opens, _, closes = w
    if now >= closes:
        raise SystemFinalError(f"已停售（{closes:%m-%d %H:%M}），不补存")
    if now < opens:
        raise SystemFinalError(f"{opens:%m-%d %H:%M} 那一档价出来以后才存")
    final = packet.get("final") if isinstance(packet.get("final"), dict) else None
    if not final or not db.tickets(final):
        raise SystemFinalError("旁车还没有终审定稿")
    mine = before_jun(final)
    was = packet.get(tp.FIELD)
    if (isinstance(was, dict) and _path(was.get("main")) == mine["tickets"] and was.get("fair")
            and was.get("price_built_at") == legs_doc.get("built_at")):
        paths = was
    else:
        try:
            paths = tp.build({**packet, "final": _replace(final, mine["tickets"])}, legs_doc,
                             at=now.isoformat(timespec="seconds"), **search)
        except tp.TwoPathsError as exc:
            raise SystemFinalError(f"按价形没算——{exc}") from exc
    flags = []
    price_at = parse_bj(legs_doc.get("built_at"))
    if price_at is None or price_at < opens:
        flags.append(f"价是 {legs_doc.get('built_at') or '缺'} 的，早于 {opens:%H:%M} 那一档")
    final_at = _stamp(final.get("revised_at")) or parse_bj(final.get("at"))
    if final_at is None or final_at < opens:
        flags.append(f"定稿最后写于 {final_at.isoformat(timespec='minutes') if final_at else '缺'}，早于 {opens:%H:%M} 那一档")
    from nutmeg.decision import jun_intent

    drawn = [t["faces"] for t in jun_intent.tickets(packet.get(jun_intent.FIELD)) if t["faces"]]
    if same := [tid for tid, f in mine["tickets"].items() if f in drawn]:
        flags.append(f"{'、'.join(db.ticket_label(t) for t in same)}和 Jun 亲定票一格不差，分不出是不是照写回来的")
    if lost := mine["lost"]:
        flags.append(f"有 {len(lost)} 条亲裁落不到票上的一格，还原不了：{'、'.join(lost)}")
    digest = hashlib.sha256(json.dumps(final, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    return {"issue": str(issue), "at": now.isoformat(timespec="seconds"), "by": by, "sale_deadline": closes.isoformat(timespec="seconds"),
            "price_at": legs_doc.get("built_at"), "final_at": final_at.isoformat(timespec="minutes") if final_at else None,
            "final_hash": digest, "fair": paths["fair"], "open_move": _open_move(intl), "cost": paths["budget"],
            "tickets": mine["tickets"], "as_written": db.tickets(final), "price_tickets": _path(paths["price"]),
            "restored": mine["restored"], "unclear": mine["unclear"], "jun_rulings_seen": mine["jun_rulings_seen"], "flags": flags}


def save(data_dir: Path, issue, *, now: datetime, by: str, write: bool = True, **search) -> tuple[dict, bool]:
    """→ (内容, 这次写了没有)。文件已经在 → `SystemFinalError`，一个字不动。"""
    from nutmeg.decision.packet_doc import load_packet

    zdir = Path(data_dir) / "zucai"
    path = path_of(zdir, issue)
    if path.exists():
        raise SystemFinalError(f"{path.name} 已经存过，只写一次、不覆盖")
    if not (zdir / f"{issue}-packet.json").exists():
        raise SystemFinalError("还没有旁车")
    doc = build(issue, load_packet(Path(data_dir), str(issue)), read_json(zdir / f"{issue}-legs-base.json", {}) or {},
                (read_json(zdir / f"{issue}-issue.json", {}) or {}).get("sale_deadline"), now=now, by=by,
                intl=read_json(zdir / f"{issue}-odds-intl.json", {}) or {}, **search)
    if write and not _link_exclusive(path, json.dumps(doc, ensure_ascii=False, indent=1)):
        raise SystemFinalError(f"{path.name} 刚被别的会话存了，不覆盖")
    return doc, write


def auto(data_dir: Path, issue, *, now: datetime, **search) -> str | None:
    """巡检用：到点还没人存就存 → 提示行；不到点、已存、停售、旧期 → None；存不了 → 原因（下一次巡检再试）。"""
    zdir = Path(data_dir) / "zucai"
    if not required(issue) or path_of(zdir, issue).exists():
        return None
    w = window((read_json(zdir / f"{issue}-issue.json", {}) or {}).get("sale_deadline"))
    if w is None or not w[1] <= now < w[2]:
        return None
    try:
        doc, _ = save(data_dir, issue, now=now, by="auto", **search)
    except SystemFinalError as exc:
        return f"{issue} 裁决前的系统定稿还没存成：{exc}"
    return f"{issue} {summary(doc)} → {path_of(zdir, issue).name}"


def summary(doc: dict) -> str:
    bits = [f"裁决前的系统定稿：{len(doc['tickets'])} 张，价 {doc['price_at'] or '缺'}，"
            f"看到 Jun 亲裁 {len(doc['jun_rulings_seen'])} 条、还原 {len(doc['restored'])} 格、分不清 {len(doc['unclear'])} 格"]
    return "；".join(bits + [f"⚠ {f}" for f in doc["flags"]])


# —— packet-check（只报不拦） ————————————————————————————————————————————

def check_lines(packet: dict, issue) -> list[str]:
    """`FROM` 起：人裁清单每条要写 `system_lean_before`；落到一场的还要写全 `a_face` / `b_face`。"""
    final = packet.get("final") if isinstance(packet, dict) else None
    if not required(issue) or not isinstance(final, dict):
        return []
    rows = [c for c in final.get("conflicts") or [] if isinstance(c, dict)]
    lean = [str(c.get("key")) for c in rows if c.get(LEAN) not in fr.LEANS]
    face = [str(c.get("key")) for c in rows if match_no(c) and not (face_set(c.get("a_face")) and face_set(c.get("b_face")))]
    out = []
    if lean:
        out.append(f"人裁清单 {len(lean)} 条没写 Jun 开口前的系统倾向（{LEAN}: a / b）：{'、'.join(lean)}")
    if face:
        out.append(f"人裁清单 {len(face)} 条落到一场却没写全两面（a_face / b_face）：{'、'.join(face)}")
    return out


# —— 逐场比 ——————————————————————————————————————————————————————————

def jun_slips(data_dir: Path, issue) -> list[tuple[str, str, dict[str, str]]]:
    """Jun 实购的足彩票 → [(玩法, 票号, {场: 面})]。"""
    from nutmeg.decision.betslip import load_slips

    channel = {"shengfucai": "sfc", "renjiu": "rj"}
    return [(channel[s.channel], s.slip_id, {str(int(n)): f for n, f in s.faces.items()})
            for s in sorted(load_slips(Path(data_dir), issue=str(issue)), key=lambda s: s.slip_id)
            if s.purchased and s.channel in channel and s.faces]


def sides(doc: dict, slips: list[tuple[str, str, dict[str, str]]]) -> dict[str, dict[str, list[dict[str, str]]]]:
    """{玩法: {sys / jun / price: [票面]}}。"""
    def of(tickets: dict, ch: str) -> list[dict]:
        return [f for tid, f in tickets.items() if tid.startswith(ch)]

    return {ch: {"sys": of(doc["tickets"], ch), "price": of(doc["price_tickets"], ch),
                 "jun": [f for c, _, f in slips if c == ch]} for ch in CHANNELS}


def cover(tickets: list[dict[str, str]], no: str) -> dict[str, float] | None:
    """这一方在这一场盖住各面的张数占比；没有一张选这场 → None。"""
    on = [t[no] for t in tickets if no in t]
    return {f: sum(f in face for face in on) / len(on) for f in fr.FACES} if on else None


def matches(a: list[dict], b: list[dict], fair: dict, results: list[str], skip: set[str] = frozenset()) -> tuple[list[dict], int]:
    """→ ([{no, x, e, var}], 只有一方选的场数)。"""
    out, lone = [], 0
    for no in map(str, range(1, 15)):
        opened = results[int(no) - 1]
        if opened == VOID or no in skip:
            continue
        ca, cb = cover(a, no), cover(b, no)
        if ca is None or cb is None:
            lone += (ca is None) != (cb is None)
            continue
        x = {f: ca[f] - cb[f] for f in fr.FACES}
        if not any(abs(v) > 1e-9 for v in x.values()):
            continue
        whole = sum(fair[no].values())
        p = {f: fair[no][f] / whole for f in fr.FACES}
        e = sum(p[f] * x[f] for f in fr.FACES)
        out.append({"no": no, "x": x[opened], "e": e, "var": sum(p[f] * x[f] ** 2 for f in fr.FACES) - e * e})
    return out, lone


def _skips(doc: dict, ch: str) -> set[str]:
    return {u["no"] for u in doc["unclear"] if u["ticket"].startswith(ch)}


def tallies(issue, doc, slips, results: list[str], *, source: str) -> list[dict]:
    """期计数账各项。没存那份定稿 → 一条只有文字的「缺」。"""
    if not required(issue) or len(results) != 14:
        return []
    if not isinstance(doc, dict):
        return [{"counter": COUNTERS[0], "note": "缺：没有裁决前的系统定稿，本期不记", "source": source}]
    out = []
    for ch, by in sides(doc, slips).items():
        for a, b in PAIRS:
            if not by[a] or not by[b]:
                continue
            skip = _skips(doc, ch) if a == "sys" else set()
            ms, lone = matches(by[a], by[b], doc["fair"], results, skip)
            note = "、".join(f"{m['no']}（{m['x']:+.3g}，预期 {m['e']:+.2f}）" for m in ms) or "没有不同的场"
            note += f"｜只有一方选的 {lone} 场不计" if lone else ""
            note += f"｜裁决前写哪面分不清、不计：场 {'、'.join(sorted(skip, key=int))}" if skip else ""
            out.append({"counter": f"{PREFIX}{a}_minus_{b}.{ch}", "hits": round(sum(m["x"] for m in ms), 4), "total": len(ms),
                        "expected": sum(m["e"] for m in ms), "variance": sum(m["var"] for m in ms), "note": note, "source": source})
    return out


def _read(hits: float, expected: float, variance: float, n: int) -> str:
    half = 1.96 * variance ** 0.5
    gap = hits - expected
    return f"每 100 场多 {gap / n * 100:+.1f}（95% 区间 {(gap - half) / n * 100:+.1f} 到 {(gap + half) / n * 100:+.1f}）"


def total_text(rows: list[dict]) -> str:
    """累计一行：净多盖中、市场预期、扣掉预期以后每 100 场多几格。"""
    got = [r for r in rows if r.get("total")]
    n = sum(r["total"] for r in got)
    if not n:
        return "还没有不同的场"
    hits, exp, var = (sum(float(r.get(k) or 0) for r in got) for k in ("hits", "expected", "variance"))
    return f"{len(got)} 期 {n} 场，净多盖中 {hits:+.4g} 格，市场预期 {exp:+.2f} 格；扣掉预期{_read(hits, exp, var, n)}"


# —— 复盘 ——————————————————————————————————————————————————————————

def retro_tickets(doc, slips) -> list[tuple[str, dict | None]]:
    """T6/T7 表里加的行：Jun 实票、按价形，和它们对的那份系统定稿。"""
    out: list[tuple[str, dict | None]] = []
    for name, field in (("系统定稿（裁决前）", "tickets"), ("按价形（同一刻的价）", "price_tickets")):
        got = doc[field] if isinstance(doc, dict) else None
        out += [(f"{name}·{db.ticket_label(tid)}", f) for tid, f in got.items()] if got else [(name, None)]
    return out + ([(f"Jun 实票·{CHANNELS[ch]} {sid}", f) for ch, sid, f in slips] or [("Jun 实票（本期没买）", None)])


def retro_lines(issue, doc, slips, results: list[str]) -> list[str]:
    """「三方不同的格」一段，只出这一期。"""
    if not required(issue) or len(results) != 14:
        return []
    out = [f"**系统对 Jun：三方不同的格**（{FROM} 起；只记分，不进规则、不进票）", ""]
    if not isinstance(doc, dict):
        return [*out, "缺：本期没有存下裁决前的系统定稿，不比。", ""]
    out += [f"系统＝{doc['at'][:16].replace('T', ' ')} 存的{summary(doc)}。", "",
            "| 玩法 | 场 | 系统 | Jun | 按价 | 开 | 系统−Jun | 系统−按价 | Jun−按价 |", "|---|---|---|---|---|---|---|---|---|"]
    gone = []
    for ch, by in sides(doc, slips).items():
        skip = _skips(doc, ch)
        got = {(a, b): {m["no"]: m for m in matches(by[a], by[b], doc["fair"], results, skip if a == "sys" else set())[0]}
               for a, b in PAIRS}
        for no in map(str, range(1, 15)):
            text = {s: " / ".join(t.get(no, "不选") for t in by[s]) or "没买" for s in SIDES}
            if no in skip:
                gone.append(f"{CHANNELS[ch]}场 {no}")
            if not any(no in g for g in got.values()):
                continue
            cells = [f"{g[no]['x'] - g[no]['e']:+.2f}" if no in g else "—" for g in got.values()]
            out.append(f"| {CHANNELS[ch]} | {no} | {text['sys']}{'（分不清）' if no in skip else ''} | {text['jun']} | {text['price']} "
                       f"| {fr.FACE_CN.get(results[int(no) - 1], '缺')} | {' | '.join(cells)} |")
    out += ["", "后三列＝甲比乙多盖中的格 − 市场预期，正数＝甲好；一方几张票取平均。「—」＝两方盖法相同，或有一方没选这场。"]
    if gone:
        out.append(f"裁决前写哪面分不清、系统那两列不计：{'、'.join(gone)}。")
    for ch in CHANNELS:
        for r in tallies(issue, doc, slips, results, source=""):
            a, b = r["counter"].split(".")[1].split("_minus_")
            if r["counter"].endswith(f".{ch}") and r["total"]:
                out.append(f"- {CHANNELS[ch]} {SIDES[a]}−{SIDES[b]}：不同 {r['total']} 场，净多盖中 {r['hits']:+.3g} 格，"
                           f"市场预期 {r['expected']:+.2f}，差 {r['hits'] - r['expected']:+.2f}。")
    return [*out, "一期的数不说明谁更准。", ""]


def load(zucai_dir: Path, issue) -> dict | None:
    return read_json(path_of(zucai_dir, issue), None) or None
