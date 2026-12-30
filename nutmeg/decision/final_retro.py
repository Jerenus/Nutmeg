# ruff: noqa: E501  （说明与表头一行一句，不折行）
"""复盘 §5「终审逐步」表（Jun 2026-12-19「我提的问题要完整考虑并且实现逻辑链」；26187 起）。

官方开奖后由 `uv run nutmeg judgment final-retro --issue <期>` 出一段 markdown，原样贴进 §5。只读，不写账；
计数仍由 `retro tally auto` 记（`final.*` / `flip_rule.*` / `shape.final_*`）。逐步的口径：

- T1：`t1.direct` 写了的场（会放弃→直接单）单面开没开；热门没赢的场，「对手能抓」读成什么、原翻车面与
  规则翻车面（抓不住→平）各写对没有。
- T2：A/a/B/b 档每场 Jun 读法与机器许可（否决项口径）各自对没对。可核对的口径：读成「单」→ 单面开出算对；
  补平 / 补翻 / 反门双 → 盖的两面开出算对；「规避」不判（只列）；机器「可单」→ 热门开出算对，「不可单」→
  热门没开算对（不单是对的）、热门开了记「白让」。
- T3：终审选了两面的场：终审组合、本地模型最强组合（局面卡）、价格法（丢价格最小面）各自活没活。
- T4（27001 起；口径见 `story_price.py`）：被看衰的队从存价到收盘胜率涨了几个点，涨＝价格没信故事、跌＝价格跟了故事，
  两种判读都算，不打 ✓✗。26190 及以前照旧口径，不和新的混：叙事判读的可核对口径只有一条——判「故事未进价」的场，收盘价（`<期>-closing-odds.json` sharp 去水）
  有没有往故事那边走（热门概率比终审时的市场价低算走了）；结果（热门赢没赢）并列写，不当对错。其余判读只列不判。
- T5：每条冲突「我的倾向」与 Jun 的裁决：写了 `a_face` / `b_face` 的按开出判哪边对；没写面的只列。
- T6/T7：定稿票（胜负彩 14 场、任九 1–2 张）对比初稿 D0（任九九场、胜负彩初稿）与字典主形：各对几场、中没中。
  初稿 D0 取只写一次的 `<期>-draft-d0.json`（研究齐后第一次落盘，2026-12-19；没有退回 draft.json）；
  滚动的 draft.json 任九初稿与它不同时另列一行「初稿最新版·任九」。胜负彩初稿照旧取 draft.json。
- 双选排掉的面与收单顺序（2026-12-22，26189 起；口径见 `double_basis.py`）：票面上的双按排掉的面「有具体依据 /
  没有具体依据」分开，各几格、排掉的面开出几格；帽逼成的单对几格，判断序与机器序收的格不同时各对几格。
  复盘「各环节记分」照抄这一段末尾两行。
- 热门不胜三档（F38，27001 起；口径见 `fav_miss.py`）逐场列，不打 ✓✗；大奖形判断排序版对按价版、单选否决次日倒没倒（`jackpot_watch.py`）。
- 系统对 Jun（2026-12-30，27001 起；口径见 `system_final.py`）：T6/T7 表加裁决前的系统定稿、按价形、Jun 实票各张，
  另出「三方不同的格」一表；只记分，不进规则、不进票。
- 末行（2026-12-19，26186 起）：未讨论的改动——实购票对初稿、对登记时标的讨论版，改错 / 改对 / 无影响的
  本期数与累计（口径见 `undiscussed.py`；累计读 `experiments/issue-tallies.jsonl`）。只记数。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.decision import (
    d0_hits_watch,
    double_basis,
    draft_d0,
    fav_miss,
    jackpot_watch,
    match_shape,
    recommended,
    story_price,
    system_final,
    two_paths_watch,
)
from nutmeg.decision import final_review as fr
from nutmeg.decision.files import read_json
from nutmeg.decision.zucai_official import VOID

_CN = fr.FACE_CN


def _cn(faces: str | None) -> str:
    return "".join(_CN.get(f, f) for f in faces) if faces else "缺"


def _mark(ok: bool | None) -> str:
    return "—" if ok is None else ("✓" if ok else "✗")


def _hits(faces, results: list[str]) -> tuple[int, int] | None:
    """票面 {场: 面} → (对几场, 几场)；作废场算对。面写坏 → None。"""
    got = fr._faces(faces)
    if not got:
        return None
    ok = sum(1 for no, f in got.items()
             if results[int(no) - 1] == VOID or results[int(no) - 1] in f)
    return ok, len(got)


def load(zucai_dir: Path, issue: str) -> dict:
    zdir = Path(zucai_dir)
    draw = (read_json(zdir / "official-results.json", {}) or {}).get(str(issue))
    return {"packet": read_json(zdir / f"{issue}-packet.json", {}) or {},
            "legs": (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {},
            "results": str(draw or "").split(),
            "issue_doc": read_json(zdir / f"{issue}-issue.json", {}) or {},
            "draft": read_json(zdir / f"{issue}-draft.json", {}) or {},
            "draft_d0": draft_d0.d0_or_latest(zdir, issue)[0],
            "versions": draft_d0.versions(zdir, issue),
            "closing": read_json(zdir / f"{issue}-closing-odds.json", {}) or {},
            "zdir": zdir}


def _closing_fav(closing: dict, no: str, fav: str) -> float | None:
    fp = (((closing or {}).get(no) or {}).get("sharp") or {}).get("fair_probability") or {}
    key = {"3": "home", "1": "draw", "0": "away"}[fav]
    got = fp.get(key)
    return float(got) if isinstance(got, (int, float)) else None


def steps(zucai_dir: Path, issue: str) -> list[str]:
    """→ markdown 行。官方开奖没出 / 包缺 → 一句说明。"""
    d = load(zucai_dir, issue)
    packet, legs, res = d["packet"], d["legs"], d["results"]
    if len(res) != 14:
        return [f"终审逐步 {issue}：官方开奖未出，等 `zucai-official --issue {issue}` 之后再跑。"]
    rows = {str(r.get("no")): r for r in packet.get("rows") or [] if isinstance(r, dict)}
    final = packet.get("final") if isinstance(packet.get("final"), dict) else None
    out = [f"### 终审逐步（{issue}，`judgment final-retro`；口径见 `nutmeg/decision/final_retro.py`）", ""]
    if not final:
        out += ["本期旁车没有 `final`（26187 以前不适用，或终审没做）：T1–T5 缺，只列 T6/T7 的初稿与字典形。", ""]
    t1, t2, t3, t4 = (fr._by_no((final or {}).get(k)) for k in ("t1", "t2", "t3", "t4"))

    def opened(no):
        return res[int(no) - 1]

    def leg(no):
        return legs.get(no)

    if final:
        out += _t1(rows, t1, leg, opened)
        out += _t2(rows, t2, leg, opened)
        out += _t3(rows, t3, leg, opened, d["zdir"], issue)
        if story_price.shows(issue):
            out += story_price.retro_lines(issue, packet, system_final.load(d["zdir"], issue), d["closing"], res,
                                           sale_deadline=d["issue_doc"].get("sale_deadline"))
        else:
            out += _t4(rows, t4, leg, opened, d["closing"])
        out += fav_miss.retro_lines(issue, packet, system_final.load(d["zdir"], issue), jackpot_watch.load(d["zdir"], issue), res,
                                    sale_deadline=d["issue_doc"].get("sale_deadline"))
        out += _t5(final, opened)
    out += double_basis.retro_lines(packet, legs, res, issue)
    out += two_paths_watch.retro_lines(issue, packet, packet.get("two_paths"), res, issue_doc=d["issue_doc"])
    out += match_shape.retro_lines(packet, legs, res, issue)
    vs_rows, vs_lines = _vsjun(d["zdir"], issue, res)
    vs_rows = [*recommended.retro_tickets(issue, packet.get(recommended.FIELD)), *vs_rows]
    out += _t67(final, d["draft"], packet, res, d0=d["draft_d0"], versions=d["versions"], extra=vs_rows)
    out += vs_lines
    out += jackpot_watch.retro_lines(issue, jackpot_watch.load(d["zdir"], issue), res)
    out += d0_hits_watch.retro_lines(issue, draft_d0.d0_doc(d["zdir"], issue), res, issue_doc=d["issue_doc"])
    out += [_undiscussed_line(d["zdir"], issue, res), ""]
    return out


def _vsjun(zdir: Path, issue: str, res: list[str]) -> tuple[list, list[str]]:
    """系统对 Jun：（T6/T7 表加的行, 三方不同的格一段）；`system_final.FROM` 以前都是空的。"""
    if not system_final.required(issue):
        return [], []
    doc, slips = system_final.load(zdir, issue), system_final.jun_slips(Path(zdir).parent, issue)
    return system_final.retro_tickets(doc, slips), system_final.retro_lines(issue, doc, slips, res)


def _undiscussed_line(zdir: Path, issue: str, res: list[str]) -> str:
    """§5 一行：未讨论的改动本期数与累计（2026-12-19；本期现算，累计读计数账其余期）。"""
    from nutmeg.decision import issue_tallies, undiscussed

    try:
        rows = issue_tallies.load(issue_tallies.LEDGER)
    except (OSError, ValueError):
        rows = []
    return undiscussed.retro_line(Path(zdir).parent, issue, res, rows)


def _t1(rows, t1, leg, opened) -> list[str]:
    out = ["**T1 逐场标记**", ""]
    direct = [(no, r) for no, r in sorted(t1.items(), key=lambda x: int(x[0])) if r.get("direct")]
    if direct:
        cells = []
        for no, r in direct:
            if opened(no) == VOID:
                cells.append(f"场{no} 直接单 {_cn(str(r['direct']))}（作废）")
                continue
            cells.append(f"场{no} 直接单 {_cn(str(r['direct']))} 开{_cn(opened(no))} {_mark(opened(no) in str(r['direct']))}")
        out.append("直接单（会放弃）：" + "；".join(cells))
    else:
        out.append("直接单（会放弃）：本期没有。")
    out += ["", "| 场 | 热门 | 开 | 对手能抓（来源） | 原翻车面 | 规则翻车面 |", "|---|---|---|---|---|---|"]
    n = orig_ok = rule_ok = 0
    for no in sorted(rows, key=int):
        r, o = rows[no], opened(no)
        rule = fr.flip_rule(r, leg(no), t1.get(no))
        if not rule["fav"] or o in (VOID, rule["fav"]):
            continue
        n += 1
        a = None if rule["orig"] is None else rule["orig"] == o
        b = None if rule["rule"] is None else rule["rule"] == o
        orig_ok += bool(a)
        rule_ok += bool(b)
        out.append(f"| {no} | {_cn(rule['fav'])} | {_cn(o)} | {rule['catch']}（{rule['source']}） "
                   f"| {_cn(rule['orig'])} {_mark(a)} | {_cn(rule['rule'])} {_mark(b)} |")
    out += ["", f"热门没赢 {n} 场：原翻车面写对 {orig_ok}、规则翻车面写对 {rule_ok}。" if n else "热门全赢，翻车面不比。", ""]
    return out


def _single_face(r: dict, row: dict, leg) -> str | None:
    face = str(r.get("face") or "")
    return face if len(face) == 1 else fr.fav_of(row, leg)


def _jun_ok(read: str, face: str | None, fav: str | None, o: str) -> bool | None:
    dog = fr._DOG_OF.get(fav or "")
    if read == "单":
        return None if not face else o == face
    if read == "补平":
        return None if not fav else o in (fav, "1")
    if read == "补翻":
        return None if not fav else o in (fav, dog)
    if read == "反门双":
        return None if len(face or "") != 2 else o in face
    return None                      # 规避：不判


def _t2(rows, t2, leg, opened) -> list[str]:
    out = ["**T2 胆表两种读法**", "", "| 场 | 档 | 条件 | Jun 读法 | 对 | 机器许可 | 对 | 开 |", "|---|---|---|---|---|---|---|---|"]
    tally = {"jun": [0, 0], "jun_single": [0, 0], "m_single": [0, 0], "m_not": [0, 0]}
    for no in sorted(t2, key=int):
        row = rows.get(no)
        if row is None or opened(no) == VOID:
            continue
        o, lg = opened(no), leg(no)
        fav = fr.fav_of(row, lg)
        read = str(t2[no].get("jun_read") or "")
        face = _single_face(t2[no], row, lg) if read == "单" else str(t2[no].get("face") or "") or None
        j = _jun_ok(read, face, fav, o)
        m = fr.machine_single(row, lg)
        mk = (o == fav) if m else (o != fav)
        if j is not None:
            tally["jun"][0] += j
            tally["jun"][1] += 1
        if read == "单" and j is not None:
            tally["jun_single"][0] += j
            tally["jun_single"][1] += 1
        key = "m_single" if m else "m_not"
        tally[key][0] += mk
        tally[key][1] += 1
        k = fr.passed(row)
        out.append(f"| {no} | {row.get('tier')} | {'?' if k is None else k}/5 | {read or '缺'}"
                   f"{'' if read != '单' else ' ' + _cn(face)} | {_mark(j) if read != '规避' else '不判'} "
                   f"| {'可单' if m else '不可单'} | {'✓' if mk else ('✗' if m else '白让')} | {_cn(o)} |")
    out += ["", f"Jun 读法可判的 {tally['jun'][1]} 条对 {tally['jun'][0]}（其中读成单的 {tally['jun_single'][1]} 条对 {tally['jun_single'][0]}）；"
            f"机器可单 {tally['m_single'][1]} 条热门开 {tally['m_single'][0]}，不可单 {tally['m_not'][1]} 条热门没开 {tally['m_not'][0]}"
            f"（其余是白让）。", ""]
    return out


def _t3(rows, t3, leg, opened, zdir, issue) -> list[str]:
    out = ["**T3 补面：终审组合 / 本地模型 / 价格法**", "", "| 场 | 档 | 开 | 终审选 | 活 | 本地模型最强 | 活 | 价格法 | 活 |", "|---|---|---|---|---|---|---|---|---|"]
    n = a = b = c = nm = 0
    for no in sorted(t3, key=int):
        row = rows.get(no)
        choice = str(t3[no].get("choice") or "")
        if row is None or opened(no) == VOID or len(choice) != 2:
            continue
        o, lg = opened(no), leg(no)
        p = fr.price(row, lg)
        sig = fr.model_combos(fr.situ_card(zdir, issue, no), None, row)
        best = sig["combos"][sig["best"]]["faces"] if sig and sig.get("best") else None
        low = min(fr.FACES, key=lambda f: (p[f], -fr.FACES.index(f))) if p else None
        price_keep = "".join(f for f in fr.FACES if f != low) if low else None
        ok = (o in choice, None if not best else o in best, None if not price_keep else o in price_keep)
        n += 1
        a += ok[0]
        b += bool(ok[1])
        nm += ok[1] is not None
        c += bool(ok[2])
        out.append(f"| {no} | {row.get('tier')} | {_cn(o)} | {_cn(choice)} | {_mark(ok[0])} "
                   f"| {_cn(best) if best else '缺'}{'（' + sig['best'] + '）' if best else ''} | {_mark(ok[1])} "
                   f"| {_cn(price_keep)} | {_mark(ok[2])} |")
    out += ["", f"选双 {n} 场：终审活 {a}、价格法活 {c}；本地模型有信号 {nm} 场、活 {b}。" if n else "本期 T3 没有选双的场。", ""]
    return out


def _t4(rows, t4, leg, opened, closing) -> list[str]:
    out = ["**T4 叙事判读**（可核对口径只有「故事未进价」→ 收盘价有没有往故事那边走；其余只列）", "",
           "| 场 | 人群 | 价格 | 判读 | 终审时热门 | 收盘热门 | 往故事走 | 热门赢没赢 |", "|---|---|---|---|---|---|---|---|"]
    judged = moved = 0
    for no in sorted(t4, key=int):
        row = rows.get(no)
        if row is None:
            continue
        r, lg = t4[no], leg(no)
        fav = fr.fav_of(row, lg)
        p = fr.price(row, lg)
        now = p[fav] / 100 if p and fav else None
        close = _closing_fav(closing, no, fav) if fav else None
        verdict = str(r.get("verdict") or "缺")
        toward = None
        if verdict == "故事未进价" and now is not None and close is not None:
            toward = close < now
            judged += 1
            moved += toward
        o = opened(no)
        won = "作废" if o == VOID else ("赢" if o == fav else "没赢")
        out.append(f"| {no} | {r.get('crowd') or '缺'} | {r.get('price') or '缺'} | {verdict} "
                   f"| {'缺' if now is None else f'{100 * now:.1f}'} | {'缺' if close is None else f'{100 * close:.1f}'} "
                   f"| {'只列' if verdict != '故事未进价' else _mark(toward)} | {won} |")
    out += ["", f"「故事未进价」可判 {judged} 场，收盘往故事走 {moved} 场。" if judged else "本期没有可判的「故事未进价」（或收盘价缺）。", ""]
    return out


def _t5(final, opened) -> list[str]:
    rulings = final.get("rulings") if isinstance(final.get("rulings"), dict) else {}
    out = ["**T5 人裁清单：我的倾向 vs Jun 的裁决**", "", "| 冲突 | 场 | 倾向 | 裁决 | a 面 | b 面 | 开 | 哪边对 |", "|---|---|---|---|---|---|---|---|"]
    lean_ok = rule_ok = judged = 0
    deleg_ok = deleg_n = 0      # 代裁（by=nutmeg-delegated）：不算「Jun 裁决对」，另起一行
    for c in final.get("conflicts") or []:
        if not isinstance(c, dict):
            continue
        no = str(c.get("no") or "")
        o = opened(no) if no.isdigit() and 1 <= int(no) <= 14 else None
        r = rulings.get(c.get("key")) if isinstance(rulings.get(c.get("key")), dict) else {}
        pick = r.get("pick")
        by_proxy = fr.delegated(r) and pick in ("a", "b")
        fa, fb = c.get("a_face"), c.get("b_face")
        side = "只列（没写面）"
        if o and o != VOID and fa and fb:
            ra, rb = o in str(fa), o in str(fb)
            side = "两边都对" if ra and rb else "a" if ra else "b" if rb else "两边都错"
            if ra != rb:
                judged += 1
                lean_ok += (c.get("lean") == "a") == ra
                if by_proxy:
                    deleg_n += 1
                    deleg_ok += (pick == "a") == ra
                elif pick in ("a", "b"):
                    rule_ok += (pick == "a") == ra
        out.append(f"| {c.get('key')} | {no or '-'} | {c.get('lean') or '缺'} | {(f'{pick}（代裁）' if by_proxy else pick) or '未裁'} | {_cn(str(fa)) if fa else '-'} "
                   f"| {_cn(str(fb)) if fb else '-'} | {_cn(o) if o else '-'} | {side} |")
    out += ["", f"两边分得出对错的 {judged} 条：倾向对 {lean_ok}、Jun 裁决对 {rule_ok}（未裁的不算裁决对）。" if judged else "没有写了两面且分得出对错的冲突（只列）。", ""]
    if deleg_n:
        out[-2] = out[-2].replace("（未裁的不算裁决对）", "（未裁、代裁的不算 Jun 裁决对）")
        out.insert(-1, f"其中代裁 {deleg_n} 条：代裁对 {deleg_ok}（Jun 委托 Nutmeg 替他裁，与 Jun 裁决各算各的）。")
    return out


def _t67(final, draft, packet, res, *, d0: dict | None = None, versions: dict | None = None, extra: list | None = None) -> list[str]:
    out = ["**T6/T7 定稿票 vs 初稿 D0 vs 字典主形**", "", "| 票 | 对几场 | 中没中 |", "|---|---|---|"]
    lines: list[tuple[str, object]] = []
    if final:
        lines.append(("胜负彩定稿（14 场）", (final.get("sfc") or {}).get("faces")))
        for i, t in enumerate((final.get("renjiu") or {}).get("tickets") or [], 1):
            lines.append((f"任九定稿第 {i} 张", (t or {}).get("faces")))
    rj = draft_d0.initial(d0 if d0 is not None else draft)
    if rj:
        lines.append(("初稿 D0·任九", rj.get("faces")))
    if versions:
        lines.append((f"初稿最新版·任九（{versions.get('latest_hash')}；{draft_d0.diff_text(versions)}）",
                      versions["latest"].get("faces")))
    sfc = draft_d0.initial(draft, channel="shengfucai")
    if sfc:
        lines.append(("胜负彩初稿", sfc.get("faces")))
    lines.append(("字典主形", (packet.get("main_shape") or {}).get("faces")))
    lines += extra or []
    for name, faces in lines:
        got = _hits(faces, res)
        if got is None:
            out.append(f"| {name} | 缺 | — |")
            continue
        ok, n = got
        out.append(f"| {name} | {ok}/{n} | {'中' if ok == n else '没中'} |")
    return out + [""]
