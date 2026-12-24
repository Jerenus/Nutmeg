# ruff: noqa: E501  （登记原文与说明一行一句，不折行）
"""前瞻实验 F25b「终审和第二读、反方写了不同面的格，各活几格（反方按原文主张）」——F25 的后续版本
（Jun 2026-12-21：「26189 起，反方条目的异议面要不要改成反方原文的倾向？」→「改，另登一版，原 F25 停在 26188」）。

来历：F25（`dissent.py`，冻结）把人裁清单每条的第二种写法算异议方。反方条目是终审会话整理进清单的，第二种
写法常是反方讨论过的另一种读法、不是反方的结论：26188 按 F25 口径反方 11 格，反方原件「倾向」里自己主张
不同面的只有 3 格（adv:1 场 14、adv:3 场 5、adv:9 场 6），7 格和终审同面，1 格没表态。

**只改一处**：反方条目的异议面＝反方原件结论行自己主张的面（人裁清单字段 `adv_face`）；反方同意终审或不表态的
条目不计格，另记条数（同意 / 不表态），不算缺。其余照 F25 原样——第二读条目、a 终审 / b 异议方、停售前裁决
或倾向定被采、同来源同场一格、主组跨来源同对面去重、只认停售前落盘的包与终审、市场期望、读数、门槛 110 格、
单次结账、2027-03-20 到期、出口全 none、读数前的禁止条款；这些都直接调 `dissent.py` 的冻结函数，不另写。

`adv_face` 三选一（`.claude/commands/zucai-packet.md` 终审第 6 步；反方原件每条一行「结论」照抄）：
- 一组面（3/1/0 组成，如 `10`）＝反方主张这场写这组面；和终审面相同的按「同意」记；
- `同意`＝同意终审现在的写法；
- `不表态`＝没有主张哪一面。
没写、写了别的 → `dissentb.gap`（缺），`packet-check` 26189 起逐条报一行，只报不拦。

被采（反方格）：停售前的裁决（没有就看倾向）选第二种、而第二种的面正是反方主张的面；第二读照 F25。

期计数账（`retro tally auto`，开奖后；`FROM` 起）：`dissentb.all.b|a`（主组）、`dissentb.adv|r2.taken|left.b|a`、
`dissentb.adv.agree`（反方同意终审：条 / 反方条目）、`dissentb.adv.silent`（反方不表态：条 / 反方条目）、
`dissentb.gap`。满门槛前只显示进度（`issue_tallies.BLIND_PREFIXES`）。

**一份数据两处读**：`rsi grade --exp F25b` → `rsi_grading.grade_f25b_prospective` → 本模块 `reading`
（把 `dissentb.*` 行改名后交给 F25 冻结的 `dissent.reading`，不另算）。
"""
from __future__ import annotations

from nutmeg.decision import dissent
from nutmeg.decision.zucai_official import VOID

FROM = 26189
"""前瞻计数从这一期起记（Jun 2026-12-21「26189 起……改，另登一版」）。26188 及以前归 F25。"""

F25_LAST = FROM - 1
"""F25 记到这一期为止（「原 F25 停在 26188」）：`issue_tallies.mechanical` 只在这期及以前调 `dissent.tallies`。"""

READ_AT = 110
"""第一次读数门槛（主组累计格数），照 F25 原样（Jun 2026-12-20 选的中间一档）。"""

EXP_ID = "F25b"
PREFIX = "dissentb."
MAIN = "dissentb.all.b"
SOURCES = dissent.SOURCES
FIELD = "adv_face"
AGREE = "同意"
SILENT = "不表态"


def counters() -> tuple[str, ...]:
    out = ["dissentb.all.b", "dissentb.all.a"]
    out += [f"dissentb.{s}.{t}.{side}" for s in SOURCES for t in ("taken", "left") for side in ("b", "a")]
    return (*out, "dissentb.adv.agree", "dissentb.adv.silent", "dissentb.gap")


COUNTERS = counters()

_SRC_ZH = {"adv": "反方（按原文主张）", "r2": "第二读"}
_T_ZH = {"taken": "被采", "left": "没被采"}
COUNTER_NOTES = {
    "dissentb.all.b": "前瞻实验 F25b：反方（按原文主张）/ 第二读与终审写了不同面的格（合并去重）：异议方的面活 / 格（带市场预期；主组）",
    "dissentb.all.a": "前瞻实验 F25b：同一批异议格：终审的面活 / 格（带市场预期）",
    **{f"dissentb.{s}.{t}.{side}": f"前瞻实验 F25b：{_SRC_ZH[s]}{_T_ZH[t]}的异议格：{'异议方' if side == 'b' else '终审'}的面活 / 格（带市场预期）"
       for s in ("adv", "r2") for t in ("taken", "left") for side in ("b", "a")},
    "dissentb.adv.agree": "前瞻实验 F25b：反方原文同意终审（含主张的面与终审同面）的条目：条 / 反方条目（不计格）",
    "dissentb.adv.silent": "前瞻实验 F25b：反方原文不表态的条目：条 / 反方条目（不计格）",
    "dissentb.gap": "前瞻实验 F25b：反方没写结论（adv_face）、第二读没写全两种面或落不到一场的：缺 / 条目",
}


# —— 口径（读数前不改） ————————————————————————————————————————————————————

def adv_claim(conflict: dict) -> tuple[str, str | None]:
    """反方条目的结论 → ("face", 面) / ("agree", None) / ("silent", None) / ("missing", None) / ("bad", 原文)。"""
    raw = conflict.get(FIELD)
    s = str(raw if raw is not None else "").strip()
    if not s:
        return "missing", None
    if s == AGREE:
        return "agree", None
    if s == SILENT:
        return "silent", None
    face = dissent.face_set(s)
    return ("face", face) if face else ("bad", s)


def cells(packet: dict, legs: dict, results: list[str], sale_deadline=None) -> dict:
    """→ {"by_source", "pooled", "gap", "agree", "silent"}；格的字段同 `dissent.cells`。
    与 F25 只差反方条目：异议面取 `adv_face`；同意 / 不表态 / 主张面与终审同面 → 记条数、不计格。"""
    final = packet.get("final") or {}
    rows = {str(int(r["no"])): r for r in packet.get("rows") or []
            if isinstance(r, dict) and str(r.get("no", "")).isdigit()}
    legs = legs if isinstance(legs, dict) else {}
    by_source: dict[str, list[dict]] = {s: [] for s in SOURCES}
    seen: set[tuple[str, str]] = set()
    gap: list[str] = []
    agree: list[str] = []
    silent: list[str] = []
    for c in final.get("conflicts") or []:
        if not isinstance(c, dict) or (src := dissent.which_source(c)) is None:
            continue
        tag = f"{SOURCES[src]} {c.get('key')}"
        claim = None
        if src == "adv":
            kind, claim = adv_claim(c)
            if kind == "missing":
                gap.append(f"{tag}（没写反方结论 {FIELD}）")
                continue
            if kind == "bad":
                gap.append(f"{tag}（反方结论写成「{claim}」，不是一组面、{AGREE}或{SILENT}）")
                continue
            if kind == "agree":
                agree.append(str(c.get("key")))
                continue
            if kind == "silent":
                silent.append(str(c.get("key")))
                continue
        no = dissent.match_no(c)
        if no is None:
            gap.append(f"{tag}（落不到一场）")
            continue
        a = dissent.face_set(c.get("a_face"))
        b = claim if src == "adv" else dissent.face_set(c.get("b_face"))
        if a is None or b is None:
            gap.append(f"{tag}（场 {no} 终审面没写）" if src == "adv" else f"{tag}（场 {no} 两种面没写全）")
            continue
        if a == b:
            if src == "adv":
                agree.append(str(c.get("key")))           # 反方主张的面就是终审的面：记同意
            continue
        if int(no) > len(results) or results[int(no) - 1] == VOID:
            continue
        if (src, no) in seen:
            gap.append(f"{tag}（场 {no} 同来源已有一格，不重复计）")
            continue
        p = dissent.probs(rows.get(no), legs.get(no))
        if p is None:
            gap.append(f"{tag}（场 {no} 没价）")
            continue
        seen.add((src, no))
        taken = dissent.adopted(c, final.get("rulings") or {}, sale_deadline)
        if src == "adv":
            taken = taken and dissent.face_set(c.get("b_face")) == b
        by_source[src].append({"no": no, "key": c.get("key"), "src": src, "a": a, "b": b,
                               "opened": results[int(no) - 1],
                               "pa": sum(p[f] for f in a), "pb": sum(p[f] for f in b),
                               "ps": sum(p[f] for f in a if f in b), "taken": taken})
    pooled, keys = [], set()
    for src in SOURCES:
        for m in by_source[src]:
            k = (m["no"], m["a"], m["b"])
            if k not in keys:
                keys.add(k)
                pooled.append(m)
    return {"by_source": by_source, "pooled": pooled, "gap": gap, "agree": agree, "silent": silent}


def tallies(issue: str, packet: dict, legs: dict, results: list[str], *, source: str,
            start: int | None = FROM, sale_deadline: str | None = None) -> list[dict]:
    """期计数账十四项（`issue_tallies.record` 的参数字典）。`start` 以前的期 / 开奖串不是 14 场 / 没有终审 → []；
    包或终审不是停售前落盘 → 全部只记文字（整期不计）。`start=None` 只给重算用（不看期号与落盘时刻）。"""
    if start is not None and (not str(issue).isdigit() or int(issue) < start):
        return []
    if len(results) != 14 or not isinstance(packet.get("final"), dict):
        return []
    if start is not None and (why := dissent.late(packet, sale_deadline)):
        return [{"counter": c, "hits": None, "total": None, "note": why, "source": source} for c in COUNTERS]
    got = cells(packet, legs, results, sale_deadline)

    def pair(prefix: str, ms: list[dict], empty: str) -> list[dict]:
        if not ms:
            return [{"counter": f"{prefix}.{side}", "hits": 0, "total": 0, "note": empty, "source": source}
                    for side in ("b", "a")]
        desc = "、".join(f"{m['no']} 终{m['a']}/异{m['b']} 开{m['opened']}" for m in ms)
        eb, ea = sum(m["pb"] for m in ms), sum(m["pa"] for m in ms)
        return [{"counter": f"{prefix}.b", "hits": sum(m["opened"] in m["b"] for m in ms), "total": len(ms),
                 "expected": eb, "variance": sum(dissent.var_of(m) for m in ms),
                 "note": f"{desc}；异议面市场预期 {eb:.2f}", "source": source},
                {"counter": f"{prefix}.a", "hits": sum(m["opened"] in m["a"] for m in ms), "total": len(ms),
                 "expected": ea, "note": f"同一批格；终审面市场预期 {ea:.2f}", "source": source}]

    out = pair("dissentb.all", got["pooled"], "本期没有写了不同面的异议格")
    for src, name in SOURCES.items():
        ms = got["by_source"][src]
        out += pair(f"dissentb.{src}.taken", [m for m in ms if m["taken"]], f"本期{name}没有被采的异议格")
        out += pair(f"dissentb.{src}.left", [m for m in ms if not m["taken"]], f"本期{name}没有没被采的异议格")
    conflicts = [c for c in (packet["final"].get("conflicts") or []) if isinstance(c, dict)]
    n_adv = sum(1 for c in conflicts if dissent.which_source(c) == "adv")
    for key, zh in (("agree", AGREE), ("silent", SILENT)):
        keys = got[key]
        out.append({"counter": f"dissentb.adv.{key}", "hits": len(keys), "total": n_adv,
                    "note": f"{zh}：" + "、".join(keys) if keys else f"本期没有{zh}的反方条目", "source": source})
    total = sum(1 for c in conflicts if dissent.which_source(c))
    out.append({"counter": "dissentb.gap", "hits": len(got["gap"]), "total": total,
                "note": "缺：" + "；".join(got["gap"]) if got["gap"] else "本期没有缺", "source": source})
    return out


def _gap_reason(c: dict, src: str, reason: str) -> str:
    """`cells` 记缺的原因 → 说清缺哪一格、场号写成了什么。"""
    if reason.startswith("落不到一场"):
        return f"场号写成「{c.get('no') if c.get('no') is not None else ''}」，落不到一场（no 要写 1–14 里的一个数，两场拆成两条）"
    if "没写" in reason:
        names = ("a_face",) if src == "adv" else ("a_face", "b_face")
        bad = "、".join(f"{k}（现为 {c.get(k)!r}）" for k in names if dissent.face_set(c.get(k)) is None)
        return f"场 {dissent.match_no(c)} 缺 {bad}"
    return reason


def check_lines(packet: dict, issue: str, *, legs: dict | None = None) -> list[str]:
    """`packet-check` 的提示（只报不拦）：`FROM` 起，反方条目没写 `adv_face` 或写得不合格式的，各一行；
    其余 `cells` 会记进缺的条目（反方、第二读：场号写错、面没写全、同来源同场重复、没价）也各一行。
    `legs` 没给时不报「没价」（分不清是真缺还是没读）。"""
    if not str(issue).isdigit() or int(issue) < FROM:
        return []
    final = packet.get("final") if isinstance(packet.get("final"), dict) else {}
    out = []
    for c in final.get("conflicts") or []:
        if not isinstance(c, dict) or dissent.which_source(c) != "adv":
            continue
        kind, raw = adv_claim(c)
        if kind == "missing":
            out.append(f"反方条目 {c.get('key')} 没写 {FIELD}（反方原件结论行：一组面 / {AGREE} / {SILENT}；F25b 计数用）")
        elif kind == "bad":
            out.append(f"反方条目 {c.get('key')} 的 {FIELD}「{raw}」不是一组面、{AGREE}或{SILENT}")
    if not final:
        return out
    # 开奖串只用来过「作废」这一关，不看开出：给一串占位，逐条走同一份口径
    for gap in cells(packet, legs or {}, ["3"] * 14)["gap"]:
        head, _, tail = gap.partition("（")
        reason = tail.removesuffix("）")
        if FIELD in reason or reason.startswith("反方结论写成") or (legs is None and reason.endswith("没价")):
            continue                                        # 前两种上面报过
        c = next((x for x in final.get("conflicts") or [] if isinstance(x, dict)
                  and (s := dissent.which_source(x)) and f"{SOURCES[s]} {x.get('key')}" == head), {})
        out.append(f"{head} 进不了 F25b 计数：{_gap_reason(c, dissent.which_source(c), reason)}")
    return out


# —— 读数（照 F25 冻结的 `dissent.reading`） ———————————————————————————————————

def as_f25_rows(rows: list[dict]) -> list[dict]:
    """只留 `dissentb.*` 行并改名成 `dissent.*`（F25 自己的 `dissent.*` 行丢掉），交给冻结的读数函数。"""
    return [{**r, "counter": dissent.PREFIX + str(r["counter"])[len(PREFIX):]}
            for r in rows if str(r.get("counter", "")).startswith(PREFIX)]


def reading(rows: list[dict], *, n_min: int | None = None, issue_from: int = FROM, keep=None) -> dict:
    """登记的主要读数：`dissent.reading` 原样（只认 `dissentb.*` 行、`FROM` 起）。"""
    return {**dissent.reading(as_f25_rows(rows), n_min=n_min, issue_from=issue_from, keep=keep), "exp": EXP_ID}


# —— 事前登记（读数前不改） ——————————————————————————————————————————————————

_F25 = dissent.REGISTRATION
REGISTRATION = {
    "name": "终审和第二读、反方写了不同面的格，各活几格（反方按原文主张）",
    "hypothesis": "反方原文自己主张的面、或第二读写的面和终审写了不同面的格里，异议方的面比终审的面多活，多出的部分超过市场本来就给的差（异议面与终审面去水概率之差）。",
    "groups": "照 F25 原样，只改反方条目的异议面：反方条目的异议面＝反方原件每条结论行自己主张的面（人裁清单字段 adv_face，三选一：一组面 / 同意 / 不表态），不再取清单的第二种写法。反方同意终审、不表态、或主张的面与终审面相同的条目不计格，另记条数（同意 / 不表态），不算缺；没写结论或写得不合格式的反方条目记缺，不补。反方格的被采＝停售前的裁决选第二种（没有停售前的裁决就看倾向）、而第二种的面正是反方主张的面。第二读条目不变：来源是模型且类别是「两读不同」，第二种写法是第二读的面。其余照 F25：来源是模型的其余条目不计；要落到一场（场号是 1–14 的一个数），面都只由 3/1/0 组成、两组面不同；清单每条的第一种写法是终审的；同一期同一场同一来源只算一格（按清单次序取第一条）；主组再按「场＋终审面＋异议面」跨来源去重；作废场不计；只认停售前落盘的分析包与终审：包、终审与终审修订的时刻都要早于停售，否则整期不计，写明原因。",
    "primary": _F25["primary"],
    "baseline": _F25["baseline"] + "另记反方同意终审 / 不表态各几条（不计格）。",
    "from": FROM,
    "read_at": "主组累计满 {n} 格（不按期数；照 F25：三档 60 / 110 / 240 里的中间一档，Jun 2026-12-20 选定）",
    "read_at_how": "照 F25 原样，不重算（F25 的算法：" + _F25["read_at_how"] + "）。按本口径 26188 的反方格从 11 格降到 3 格，每期格数会比 F25 估的少，满门槛要更多期。",
    "unit": "个异议格",
    "verdict": _F25["verdict"],
    "forbidden": _F25["forbidden"].replace("计哪些条目、谁是哪一面", "计哪些条目、谁是哪一面（含反方结论的读法）"),
    "background": "F25（2026-12-20 登记、26188 起）把清单每条的第二种写法算异议方；26188 的 11 格反方条目里，反方原文自己主张不同面的只有 3 格（adv:1 场 14 写 10、adv:3 场 5 写 30、adv:9 场 6 写 30），7 格和终审同面（adv:2、adv:5、adv:6、adv:8、adv:10、adv:11、adv:12），adv:13 场 8 没表态。26188 照 F25 登记的口径记在 F25（反方原文倾向由 26188 复盘 §5 手写并排），不回填本实验；F25 停在 26188。",
    "authorization": ("Jun 2026-12-21（事项 168）：「26188 这期 F25 怎么记？」→「照登记的口径记，反方原文倾向并排作对照」；"
                      "「26189 起，反方条目的异议面要不要改成反方原文的倾向？」→「改，另登一版，原 F25 停在 26188」。"
                      "门槛 110 格、到期 2027-03-20、出口全 none、读数前的禁止条款照 F25 原样"),
}
"""事前登记原文。`read_at` 里的 {n} 取 `READ_AT`。"""


def progress(rows: list[dict], issue: str | None = None) -> dict:
    """{n, gate, left, issues, last, adv, r2, agree, silent, gap}：只数格数与条数，不碰开出数。"""
    keep = [r for r in rows if str(r.get("issue", "")).isdigit() and int(r["issue"]) >= FROM
            and (issue is None or int(r["issue"]) <= int(issue)) and r.get("total") is not None
            and str(r.get("counter", "")).startswith(PREFIX)]
    main = [r for r in keep if r["counter"] == MAIN]
    n = sum(int(r["total"]) for r in main)

    def cnt(src: str) -> int:
        return sum(int(r["total"]) for r in keep if r["counter"] in (f"dissentb.{src}.taken.b", f"dissentb.{src}.left.b"))

    def hits(counter: str) -> int:
        return sum(int(r["hits"]) for r in keep if r["counter"] == counter)

    return {"n": n, "gate": READ_AT, "left": max(0, READ_AT - n), "issues": len({r["issue"] for r in main}),
            "last": max((r["issue"] for r in main), default=None, key=int), "adv": cnt("adv"), "r2": cnt("r2"),
            "agree": hits("dissentb.adv.agree"), "silent": hits("dissentb.adv.silent"), "gap": hits("dissentb.gap")}


def shows(issue: str) -> bool:
    """页尾前瞻实验第三栏：`FROM` 起显示本实验，之前的期照旧显示 F25。"""
    return str(issue).isdigit() and int(issue) >= FROM


def page_column(issue: str, rows: list[dict] | None) -> str:
    """分析包页尾「前瞻实验」一节里这一条的一栏（`FROM` 起接替 F25 那一栏）。`FROM` 以前的期 → ""。只写格数与条数。"""
    from html import escape as e

    if not shows(issue):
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
                f'反方同意终审 {g["agree"]} 条、不表态 {g["silent"]} 条（不计格）；缺 {g["gap"]} 条（不补）。'
                f'F25 停在 {F25_LAST}，本栏从 {FROM} 起。</p>')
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
