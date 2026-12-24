# ruff: noqa: E501  （登记原文与说明一行一句，不折行）
"""前瞻实验「终审和第二读、反方写了不同面的格，各活几格」（Jun 2026-12-20「登记，照例走内核正式登记」）。

来历：26187 复盘（`zucai/26187-tools/final-fable/handback-retro.md`「各环节记分」）——反方写了不同面、
又分得出对错的 5 格里对 4 格，只被采了 2 格；第二读 3 格里对 1 格。一期读不出，之前也没有机器计数。
26187 只作背景，**不计入前瞻计数**（结果已知）。

只记数、只展示：不改终审、反方、第二读的做法，不改任何票面规则、许可、定稿；**读数前不许被引用成任何票面的理由**。

口径冻结在这里（期计数账、分析包页面与内核结账 `rsi grade --exp F25` 都调这里的函数）：

- 计哪些条目：终审旁车 `final.conflicts` 里 `source`＝反方，或 `source`＝模型且 `kind`＝两读不同（第二读；
  `source`＝模型的其余条目是终审自己列的待裁项，不是异议，不计）；落到一场（`no` 是 1–14 的一个数）、
  `a_face` 与 `b_face` 都写了、都只由 3/1/0 组成、而且两组面不同。没写全的条目进 `dissent.gap`。
- 哪一面是谁的：`a` 是终审的写法、`b` 是异议方的写法（`.claude/commands/zucai-packet.md` 终审 T5、反方原件
  `final-adversary` 的 a/b 都是这个次序；26187、26188 两期带面的条目逐条读过，没有例外）。终审采纳了异议
  用 `lean`＝b 表示，不对调 a/b。
- 被采：停售前的裁决（`rulings[key].pick`，`at` 早于停售）优先，没有就看 `lean`；是 b ＝ 被采。
- 去重：同一期同一场同一来源只算一格（按清单次序取第一条）；合并组（主组）再按「场＋终审面＋异议面」
  跨来源去重，第二读和反方对同一场写了同一对面只算一格。
- 只认停售前落盘的包：包 `built_at`、终审 `final.at` 与 `final.revised_at` 都要早于停售，否则整期不计（写明原因）。
- 市场预期：一组面的市场预期＝这几个面的去水概率之和（出包时旁车 `market` 优先，再退 legs-base `fair`，
  三面归一）；格的读数 X＝异议面活（1/0）− 终审面活（1/0），市场期望＝P(异议面) − P(终审面)。

期计数账（`retro tally auto` 机械算，开奖后；`FROM` 起）：`dissent.all.b|a`（主组：异议面活 / 格、终审面活 / 格）、
`dissent.adv.taken|left.b|a`（反方，被采 / 没被采）、`dissent.r2.taken|left.b|a`（第二读，同上）、`dissent.gap`
（没写全两种面或落不到一场的条目 / 条目）。`.b` 行的 `variance`＝各格 X 的方差之和（结账算区间用）。
满门槛前 `retro tally show`、`retro loop`、分析包页面与 `rsi grade` 只显示进度（`issue_tallies.BLIND_PREFIXES`）。

**一份数据两处读**：计数账是唯一数据；`rsi grade --exp F25` → `rsi_grading.grade_f25_prospective` → 本模块
`reading`，内核不另算逐格。
"""
from __future__ import annotations

import re

from nutmeg.decision.zucai_official import VOID

FROM = 26188
"""前瞻计数从这一期起记。条件：内核登记在 26188 官方开奖（12-21 上午）之前完成；赶不上就改成 26189 再登记。"""

READ_AT = 110
"""第一次读数门槛（主组累计格数）。`experiments/dissent_threshold.py` 按「想分辨的最小差别」给三档
（每 100 格 20 / 15 / 10 → 60 / 110 / 240 格；按每期约 13.5 格是 5 / 9 / 18 期），这里先放中间一档，**等 Jun 选**；选了别的档，
登记前同时改这里和 `experiments/registry/F25.json` 的两处 n_min。登记进内核后改门槛＝改判据，走 `rsi amend` / 新 epoch。"""

EXP_ID = "F25"
PREFIX = "dissent."
MAIN = "dissent.all.b"
SOURCES = {"adv": "反方", "r2": "第二读"}
FACES = "310"


def counters() -> tuple[str, ...]:
    out = ["dissent.all.b", "dissent.all.a"]
    out += [f"dissent.{s}.{t}.{side}" for s in SOURCES for t in ("taken", "left") for side in ("b", "a")]
    return (*out, "dissent.gap")


COUNTERS = counters()

_SRC_ZH = {"adv": "反方", "r2": "第二读"}
_T_ZH = {"taken": "被采", "left": "没被采"}
COUNTER_NOTES = {
    "dissent.all.b": "前瞻实验：反方 / 第二读与终审写了不同面的格（合并去重）：异议方的面活 / 格（带市场预期；主组）",
    "dissent.all.a": "前瞻实验：同一批异议格：终审的面活 / 格（带市场预期）",
    **{f"dissent.{s}.{t}.{side}": f"前瞻实验：{_SRC_ZH[s]}{_T_ZH[t]}的异议格：{'异议方' if side == 'b' else '终审'}的面活 / 格（带市场预期）"
       for s in ("adv", "r2") for t in ("taken", "left") for side in ("b", "a")},
    "dissent.gap": "前瞻实验：反方 / 第二读条目里没写全两种面或落不到一场的：缺 / 条目",
}


# —— 冻结口径 ————————————————————————————————————————————————————————

def which_source(conflict: dict) -> str | None:
    """反方 → adv；模型且「两读不同」→ r2（第二读）；其余 → None（不是异议，不计）。"""
    src, kind = conflict.get("source"), conflict.get("kind")
    if src == "反方":
        return "adv"
    if src == "模型" and kind == "两读不同":
        return "r2"
    return None


def face_set(value) -> str | None:
    """「31」「310」「3」…… → 按 310 顺序的面串；空、含别的字符 → None。"""
    s = str(value or "").strip()
    if not s or any(ch not in FACES for ch in s):
        return None
    return "".join(f for f in FACES if f in s)


def match_no(conflict: dict) -> str | None:
    s = str(conflict.get("no") if conflict.get("no") is not None else "").strip()
    return str(int(s)) if s.isdigit() and 1 <= int(s) <= 14 else None


def probs(row: dict | None, leg: dict | None) -> dict[str, float] | None:
    """{面: 概率}，三面归一；没价 → None。"""
    from nutmeg.decision.final_review import price

    if not row:
        return None
    p = price(row, leg)
    if not p or sum(p.values()) <= 0:
        return None
    total = sum(p.values())
    return {f: p[f] / total for f in FACES}


def adopted(conflict: dict, rulings: dict, sale_deadline) -> bool:
    """被采＝停售前的裁决选 b；没有停售前的裁决就看 `lean`。"""
    from nutmeg.decision.bj_time import parse_bj

    r = (rulings or {}).get(conflict.get("key")) or {}
    at, closes = parse_bj(r.get("at")), parse_bj(sale_deadline)
    if r.get("pick") in ("a", "b") and at is not None and closes is not None and at < closes:
        return r["pick"] == "b"
    return conflict.get("lean") == "b"


_STAMP = re.compile(r"\s*(\d{4}-\d{2}-\d{2})[T\s]\s*"
                    r"(\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?\s?(?:Z|[+-]\d{2}:?\d{2})?)")


def _stamp(value):
    """`revised_at` 可能带说明文字：取开头的时刻（日期与时间之间写 T 或空格都行）。
    只有日期、没有时刻 → None：不当成当天 00:00，免得停售后的修改混进赛前计数。"""
    from nutmeg.decision.bj_time import parse_bj

    got = _STAMP.match(str(value or ""))
    return parse_bj("T".join(got.groups()).replace(" ", "")) if got else None


def late(packet: dict, sale_deadline) -> str | None:
    """包或终审不是停售前落盘的 → 原因；都在停售前 → None。"""
    from nutmeg.decision.bj_time import parse_bj
    from nutmeg.decision.hole_catch import late_packet

    if why := late_packet(packet, sale_deadline):
        return why
    final = packet.get("final") or {}
    closes = parse_bj(sale_deadline)
    at = parse_bj(final.get("at"))
    if at is None:
        return f"终审时刻读不出（final.at={final.get('at')}），整期不计"
    if at >= closes:
        return f"终审在停售后才写（final.at={final.get('at')}），整期不计"
    if final.get("revised_at") is not None:
        rev = _stamp(final.get("revised_at"))
        if rev is None:
            return "终审修订时刻读不出（final.revised_at），整期不计"
        if rev >= closes:
            return f"终审在停售后改过（final.revised_at 开头 {rev.isoformat(timespec='minutes')}），整期不计"
    return None


def cells(packet: dict, legs: dict, results: list[str], sale_deadline=None) -> dict:
    """→ {"by_source": {adv|r2: [格]}, "pooled": [格], "gap": [原因]}；格＝{no, key, src, a, b, opened,
    pa, pb, ps（两组共有面的概率）, taken}。作废场不计。"""
    final = packet.get("final") or {}
    rows = {str(int(r["no"])): r for r in packet.get("rows") or []
            if isinstance(r, dict) and str(r.get("no", "")).isdigit()}
    legs = legs if isinstance(legs, dict) else {}
    by_source: dict[str, list[dict]] = {s: [] for s in SOURCES}
    seen: set[tuple[str, str]] = set()
    gap: list[str] = []
    for c in final.get("conflicts") or []:
        if not isinstance(c, dict) or (src := which_source(c)) is None:
            continue
        tag = f"{SOURCES[src]} {c.get('key')}"
        no = match_no(c)
        if no is None:
            gap.append(f"{tag}（落不到一场）")
            continue
        a, b = face_set(c.get("a_face")), face_set(c.get("b_face"))
        if a is None or b is None:
            gap.append(f"{tag}（场 {no} 两种面没写全）")
            continue
        if a == b:
            continue                                    # 面相同：不是面的异议
        if int(no) > len(results) or results[int(no) - 1] == VOID:
            continue
        if (src, no) in seen:
            gap.append(f"{tag}（场 {no} 同来源已有一格，不重复计）")
            continue
        p = probs(rows.get(no), legs.get(no))
        if p is None:
            gap.append(f"{tag}（场 {no} 没价）")
            continue
        seen.add((src, no))
        by_source[src].append({"no": no, "key": c.get("key"), "src": src, "a": a, "b": b,
                               "opened": results[int(no) - 1],
                               "pa": sum(p[f] for f in a), "pb": sum(p[f] for f in b),
                               "ps": sum(p[f] for f in a if f in b),
                               "taken": adopted(c, final.get("rulings") or {}, sale_deadline)})
    pooled, keys = [], set()
    for src in SOURCES:
        for m in by_source[src]:
            k = (m["no"], m["a"], m["b"])
            if k not in keys:
                keys.add(k)
                pooled.append(m)
    return {"by_source": by_source, "pooled": pooled, "gap": gap}


def x_of(m: dict) -> int:
    """格的读数：异议面活 − 终审面活（−1 / 0 / 1）。"""
    return int(m["opened"] in m["b"]) - int(m["opened"] in m["a"])


def var_of(m: dict) -> float:
    """X 的方差：q1＝P(只在异议面)＝pb−ps，q2＝P(只在终审面)＝pa−ps；Var＝q1＋q2−(q1−q2)²。"""
    q1, q2 = m["pb"] - m["ps"], m["pa"] - m["ps"]
    return q1 + q2 - (q1 - q2) ** 2


def tallies(issue: str, packet: dict, legs: dict, results: list[str], *, source: str,
            start: int | None = FROM, sale_deadline: str | None = None) -> list[dict]:
    """期计数账十一项（`issue_tallies.record` 的参数字典）。`start` 以前的期 / 开奖串不是 14 场 → []；
    没有终审 → []（26187 以前的期）。包或终审不是停售前落盘 → 十一项都只记文字（整期不计）。
    `start=None` 只给门槛脚本重算用（不看期号与落盘时刻）。"""
    if start is not None and (not str(issue).isdigit() or int(issue) < start):
        return []
    if len(results) != 14 or not isinstance(packet.get("final"), dict):
        return []
    if start is not None and (why := late(packet, sale_deadline)):
        return [{"counter": c, "hits": None, "total": None, "note": why, "source": source} for c in COUNTERS]
    got = cells(packet, legs, results, sale_deadline)

    def pair(prefix: str, ms: list[dict], empty: str) -> list[dict]:
        if not ms:
            return [{"counter": f"{prefix}.{side}", "hits": 0, "total": 0, "note": empty, "source": source}
                    for side in ("b", "a")]
        desc = "、".join(f"{m['no']} 终{m['a']}/异{m['b']} 开{m['opened']}" for m in ms)
        eb, ea = sum(m["pb"] for m in ms), sum(m["pa"] for m in ms)
        return [{"counter": f"{prefix}.b", "hits": sum(m["opened"] in m["b"] for m in ms), "total": len(ms),
                 "expected": eb, "variance": sum(var_of(m) for m in ms),
                 "note": f"{desc}；异议面市场预期 {eb:.2f}", "source": source},
                {"counter": f"{prefix}.a", "hits": sum(m["opened"] in m["a"] for m in ms), "total": len(ms),
                 "expected": ea, "note": f"同一批格；终审面市场预期 {ea:.2f}", "source": source}]

    out = pair("dissent.all", got["pooled"], "本期没有写了不同面的异议格")
    for src, name in SOURCES.items():
        ms = got["by_source"][src]
        out += pair(f"dissent.{src}.taken", [m for m in ms if m["taken"]], f"本期{name}没有被采的异议格")
        out += pair(f"dissent.{src}.left", [m for m in ms if not m["taken"]], f"本期{name}没有没被采的异议格")
    total = sum(1 for c in (packet["final"].get("conflicts") or []) if isinstance(c, dict) and which_source(c))
    out.append({"counter": "dissent.gap", "hits": len(got["gap"]), "total": total,
                "note": "缺：" + "；".join(got["gap"]) if got["gap"] else "本期没有缺", "source": source})
    return out


# —— 读数（内核结账与门槛脚本共用；冻结） ——————————————————————————————————————

Z975 = 1.959964


def _pair_sum(rows_b: list[dict], rows_a: list[dict]) -> dict:
    """同一批期的 .b / .a 两行 → n、异议面活、终审面活、两种市场预期、读数（每 100 格）与 95% 区间。"""
    n = sum(int(r["total"]) for r in rows_b)
    hb = sum(int(r["hits"]) for r in rows_b)
    ha = sum(int(r["hits"]) for r in rows_a)
    eb = sum(float(r.get("expected") or 0.0) for r in rows_b)
    ea = sum(float(r.get("expected") or 0.0) for r in rows_a)
    bad = sorted({r["issue"] for r in rows_b if int(r["total"]) and not isinstance(r.get("variance"), (int, float))}, key=int)
    if bad:
        raise ValueError(f"计数账这几期缺 variance：{'、'.join(bad)}——先重跑 `nutmeg retro tally auto --issue <期>`")
    var = sum(float(r.get("variance") or 0.0) for r in rows_b)
    out = {"n": n, "hits_b": hb, "hits_a": ha, "expected_b": eb, "expected_a": ea, "variance": var}
    if not n:
        return {**out, "metric_pp": 0.0, "ci_low_pp": 0.0, "ci_high_pp": 0.0}
    metric = ((hb - ha) - (eb - ea)) / n * 100
    half = Z975 * var ** 0.5 / n * 100
    return {**out, "metric_pp": metric, "ci_low_pp": metric - half, "ci_high_pp": metric + half}


def reading(rows: list[dict], *, n_min: int | None = None, issue_from: int = FROM, keep=None) -> dict:
    """登记的主要读数（冻结；`rsi_grading.grade_f25_prospective` 与复盘只调这一份）：只读计数账。

    - 期：`issue_from` 起、有数的行（整期不计的只有文字的行跳过），`keep(期号)` 为假的跳过；按期号顺序
      累计主组格数，**算到让主组首次满 `n_min` 的那一期为止**，之后的期不进这次读数（只判一次）。
    - 主组（`dissent.all`）：（异议面活 − 终审面活）−（异议面市场预期 − 终审面市场预期），折成每 100 格；
      95% 区间＝± 1.96·√ΣVar(X) / n（正态近似）。
    - 分组（反方 / 第二读 × 被采 / 没被采）：同一批期、同一口径，只作参照。"""
    usable = [r for r in rows if str(r.get("issue", "")).isdigit() and int(r["issue"]) >= issue_from
              and str(r.get("counter", "")).startswith(PREFIX)
              and r.get("total") is not None and r.get("hits") is not None
              and (keep is None or keep(str(r["issue"])))]
    main = sorted((r for r in usable if r["counter"] == MAIN), key=lambda r: int(r["issue"]))
    picked, n = [], 0
    for r in main:
        if n_min is not None and n >= n_min:
            break
        picked.append(r)
        n += int(r["total"])
    issues = [r["issue"] for r in picked]
    chosen = set(issues)

    def of(counter: str) -> list[dict]:
        return [r for r in usable if r["counter"] == counter and r["issue"] in chosen]

    groups = {f"{s}.{t}": _pair_sum(of(f"dissent.{s}.{t}.b"), of(f"dissent.{s}.{t}.a"))
              for s in SOURCES for t in ("taken", "left")}
    return {"exp": EXP_ID, "issues": issues, **_pair_sum(picked, of("dissent.all.a")),
            "crossed": n_min is not None and n >= n_min, "groups": groups}


# —— 事前登记（读数前不改） ——————————————————————————————————————————————————

REGISTRATION = {
    "name": "终审和第二读、反方写了不同面的格，各活几格",
    "hypothesis": "反方或第二读和终审写了不同面的格里，异议方的面比终审的面多活，多出的部分超过市场本来就给的差（异议面与终审面去水概率之差）。",
    "groups": "计哪些条目：终审的人裁清单里来源是反方，或来源是模型且类别是「两读不同」（第二读）的条目；来源是模型的其余条目是终审自己列的待裁项，不计。要落到一场（场号是 1–14 的一个数），终审面与异议面都写了、都只由 3/1/0 组成、两组面不同。清单每条的第一种写法是终审的、第二种是异议方的；终审采纳异议用「倾向第二种」表示，不对调。被采＝停售前的裁决选第二种，没有停售前的裁决就看倾向。同一期同一场同一来源只算一格（按清单次序取第一条）；主组再按「场＋终审面＋异议面」跨来源去重。没写全两种面或落不到一场的条目记缺，不补。作废场不计。只认停售前落盘的分析包与终审：包、终审与终审修订的时刻都要早于停售，否则整期不计，写明原因。",
    "primary": "主组（反方与第二读合并去重后的全部异议格）：每格读数＝异议面开出（1/0）− 终审面开出（1/0），减去市场期望（异议面去水概率之和 − 终审面去水概率之和），折成每 100 格多活几格，带 95% 区间（正态近似，方差＝各格读数方差之和）。",
    "baseline": "市场期望（多活 0 格）。分组并排记、只作参照：反方被采 / 反方没被采 / 第二读被采 / 第二读没被采，各记异议面活 / 格与终审面活 / 格，各带市场预期。",
    "from": FROM,
    "read_at": "主组累计满 {n} 格（不按期数；三档 60 / 110 / 240 里的中间一档，Jun 2026-12-20 选定）",
    "read_at_how": "没有历史回测可取效应量（26187 以前没有终审）：门槛按「想分辨的最小差别」算（双侧 95% 区间、功效 80%，每格方差取 26187、26188 两期实际异议格的均值），每格方差均值 0.300；三档 每 100 格 20 / 15 / 10 → 60 / 110 / 240 格（每期约 13.5 格，约 5 / 9 / 18 期），模拟核对功效 81–83%；真实差别只有一半时功效约三成。",
    "unit": "个异议格",
    "verdict": "只判一次，在第一次满门槛的那期复盘后判（按期号顺序累计，算到让主组首次满门槛的那一期为止，之后的期不进这次读数）：区间下界 ≥ 0 → 异议方多活（扣掉市场差后）；区间上界 < 0 → 终审多活；其余 → 看不出。分组同样给区间，只作参照。到期仍不满门槛记作到期、不判方向。",
    "forbidden": "读数前不改计哪些条目、谁是哪一面、被采与去重的读法、市场期望算法与门槛；不改终审、反方、第二读的做法；读数前这条实验不许被引用成任何票面（定稿、人裁清单的倾向与裁决、推荐票、许可、默认动作）的理由；不提前看开出数（账照记，页面、复盘命令与实验结账在满门槛前都只显示进度）。",
    "background": "26187（结果已知，不计入前瞻计数）按同一口径：反方 8 格，反方面活、终审面没活 4（场 11、10、8、1），反过来 1（场 6），两边都活 3（13、3、7）；第二读 3 格（另有 3 条第二读文字里写了不同面、但没落两种面的字段，记缺），各 1 / 1 / 1（11 / 8 / 3）。一期样本，只作背景。",
    "authorization": ("Jun 2026-12-20「终审和第二读、反方写了不同面的格，各活几格」登记成往后读的实验，「登记，照例走内核正式登记」；"
                      "门槛「110 格（分辨每 100 格差 15，约 9 期，1 月初满）」；起算「26188 起：今晚停售后落本地主分支并登记，不推送」；"
                      "到期日 2027-03-20 写在问他的说明里，他没有改"),
}
"""事前登记原文。`read_at` 里的 {n} 取 `READ_AT`。"""


def progress(rows: list[dict], issue: str | None = None) -> dict:
    """{n, gate, left, issues, last, adv, r2, gap}：只数格数，不碰开出数（门槛前不看）。"""
    keep = [r for r in rows if str(r.get("issue", "")).isdigit() and int(r["issue"]) >= FROM
            and (issue is None or int(r["issue"]) <= int(issue)) and r.get("total") is not None
            and str(r.get("counter", "")).startswith(PREFIX)]
    main = [r for r in keep if r["counter"] == MAIN]
    n = sum(int(r["total"]) for r in main)

    def cnt(src: str) -> int:
        return sum(int(r["total"]) for r in keep if r["counter"] in (f"dissent.{src}.taken.b", f"dissent.{src}.left.b"))

    return {"n": n, "gate": READ_AT, "left": max(0, READ_AT - n), "issues": len({r["issue"] for r in main}),
            "last": max((r["issue"] for r in main), default=None, key=int), "adv": cnt("adv"), "r2": cnt("r2"),
            "gap": sum(int(r["hits"]) for r in keep if r["counter"] == "dissent.gap")}


def page_column(issue: str, rows: list[dict] | None) -> str:
    """分析包页尾「前瞻实验」一节里这一条的一栏（与 F23、F24 并排）。`FROM` 以前的期 → ""。只写格数。"""
    from html import escape as e

    if not str(issue).isdigit() or int(issue) < FROM:
        return ""
    reg = REGISTRATION
    if rows is None:
        body = '<p class="sub">计数账读不到，进度这一期写缺。</p>'
    else:
        g = progress(rows, issue)
        state = "已满门槛，等复盘读数" if g["left"] == 0 else f"还差 {g['left']} 格"
        since = f"已记 {g['issues']} 期，记到第 {g['last']} 期" if g["last"] else "还没有开奖记数的期"
        body = (f'<p class="lab-n"><b>{g["n"]}</b> / {g["gate"]} {e(reg["unit"])}｜{e(state)}</p>'
                f'<p class="sub">{e(since)}；其中反方 {g["adv"]} 格、第二读 {g["r2"]} 格（合并时同一场同一对面只算一格）；'
                f'没写全两种面的条目 {g["gap"]} 条（不补）。</p>')
    return (f'<div class="lab-col"><h3>{e(reg["name"])}</h3>{body}'
            f'<details class="sec"><summary>登记原文</summary><dl>'
            f'<dt>假设</dt><dd>{e(reg["hypothesis"])}</dd>'
            f'<dt>计哪些格</dt><dd>{e(reg["groups"])}</dd>'
            f'<dt>主要读数</dt><dd>{e(reg["primary"])}</dd>'
            f'<dt>对照</dt><dd>{e(reg["baseline"])}</dd>'
            f'<dt>门槛</dt><dd>{e(reg["read_at"].format(n=READ_AT))}。{e(reg["read_at_how"])}</dd>'
            f'<dt>怎么判</dt><dd>{e(reg["verdict"])}</dd>'
            f'<dt>读数前不做</dt><dd>{e(reg["forbidden"])}</dd>'
            f'<dt>背景</dt><dd>{e(reg["background"])}</dd>'
            f"</dl></details></div>")
