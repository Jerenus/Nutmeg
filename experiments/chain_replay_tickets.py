# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""遮挡包 → 票面（不接赛果）。每个环节一个开关，环节的规则全部复用现役函数。

本模块只收 `chain_replay_load.read_masked` 给出的遮挡包：没有生产目录的参数，也不 import 计分模块。
环节、开关与「基本不动票面」的读法见设计 §3、§6。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from nutmeg.decision import double_basis as db
from nutmeg.decision.final_review import (
    NOTE_YUAN,
    RENJIU_CAP_YUAN,
    RULING_BY_DELEGATED,
    SFC_CAP_YUAN,
    fav_of,
    flip_rule,
    jun_default,
)
from nutmeg.decision.packet_pick import market_p, skeleton
from nutmeg.decision.zucai_draft import maxp_reference

STAGES = {
    "dan": "胆表（条件 ≥2/5 → 单）",
    "bu": "补面（补平 / 补翻车面）",
    "final": "终审判断的面",
    "second": "第二读",
    "adverse": "反方",
    "delegated": "人裁·代裁",
    "jun": "人裁·亲裁",
    "gates": "预审四道门（照实记、不拦票）",
}
CUTS = ("judge", "machine", "recorded")
NINES = ("d0", "dict")
FACE_KEY = {"3": "home", "1": "draw", "0": "away"}
ALIVE = {k: {"state": "alive"} for k in FACE_KEY.values()}


@dataclass(frozen=True)
class Options:
    off: frozenset = field(default_factory=frozenset)
    nine: str = "d0"
    cut: str = "judge"
    cap_sfc: int = SFC_CAP_YUAN
    cap_rj: int = RENJIU_CAP_YUAN

    def __post_init__(self):
        bad = set(self.off) - set(STAGES)
        if bad or self.nine not in NINES or self.cut not in CUTS:
            raise ValueError(f"不认得的开关：{sorted(bad) or (self.nine, self.cut)}")

    def on(self, stage: str) -> bool:
        return stage not in self.off


def canon(face) -> str | None:
    s = str(face or "")
    return "".join(f for f in "310" if f in s) if s and set(s) <= set("310") else None


def stake(faces: dict[str, str]) -> int:
    n = NOTE_YUAN
    for f in faces.values():
        n *= len(f)
    return n


# —— 判断的面 ——————————————————————————————————————————————————————


def mech_face(row: dict, leg: dict, opt: Options, catch: dict | None = None) -> tuple[str, str]:
    """没有终审时的面 → (面, 由哪个环节定的)。价格只认这一场的 fair（旁车不带价进来）。"""
    base = skeleton(market_p({}, leg), 2)
    fav = fav_of({}, leg)
    if not row or fav not in ("3", "0"):
        return base, "价格"
    read = jun_default(row)
    if read == "单":
        return (fav, "胆表") if opt.on("dan") else (base, "价格")
    if not opt.on("bu") or (read is None and row.get("tier") not in ("C", "D")):
        return base, "价格"
    if read == "补平":
        return canon(fav + "1"), "补面"
    other = flip_rule(row, leg, catch)["rule"]
    return (canon(fav + other), "补面") if other and other != fav else (base, "价格")


def _apply_rulings(judged: dict[str, str], final: dict, opt: Options, trace: dict) -> None:
    """分歧清单：选中两面以上的才改判断面；选中单面的是「放不下收成单」，归收单环节。"""
    rulings = final.get("rulings") or {}
    items = [c for c in final.get("conflicts") or []
             if canon(c.get("a_face")) and canon(c.get("b_face")) and str(c.get("no", "")).isdigit()]
    items.sort(key=lambda c: str(c["key"]).startswith("x:"))        # Jun 直接点的场最后落
    for c in items:
        kind = str(c["key"]).split(":")[0]
        a, b, no = canon(c["a_face"]), canon(c["b_face"]), str(int(c["no"]))
        r = rulings.get(c["key"]) or {}
        if r.get("superseded_by") or (kind == "m" and not opt.on("final")):
            continue
        lean = c.get("lean") if c.get("lean") in ("a", "b") else "a"
        who = None if r.get("pick") not in ("a", "b") else (
            "delegated" if r.get("by") == RULING_BY_DELEGATED else "jun")
        pick = r["pick"] if who and opt.on(who) else lean
        face = b if pick == "b" else a
        reader = {"r": "second", "adv": "adverse"}.get(kind)
        if reader and not opt.on(reader):
            # 没有这位读者就没人提 b；终审已按 b 写进判断面的，退回 a
            if pick == "b" and judged.get(no) == b and len(a) >= 2:
                judged[no], trace[no] = a, f"关掉{STAGES[reader]}"
            continue
        if not opt.on("final") and (kind != "x" or not who) and pick == "a":
            continue                                                  # a 是终审自己的面
        if len(face) >= 2 and judged.get(no) != face:
            judged[no], trace[no] = face, c["key"]


def judged_faces(bundle: dict, opt: Options) -> tuple[dict[str, str], dict[str, str]]:
    """→ ({场: 预算之前的面}, {场: 定这一面的环节})。"""
    final = bundle.get("final") or {}
    catch = {str(r.get("no")): r for r in final.get("t1") or []} if opt.on("final") else {}
    judged, trace = {}, {}
    for no, leg in sorted(bundle["legs"].items(), key=lambda kv: int(kv[0])):
        judged[no], trace[no] = mech_face((bundle.get("rows") or {}).get(no) or {}, leg, opt, catch.get(no))
    if opt.on("final"):
        for block, key in (("t2", "face"), ("t3", "choice")):
            for r in final.get(block) or []:
                if face := canon(r.get(key)):
                    judged[str(int(r["no"]))], trace[str(int(r["no"]))] = face, "终审"
    if final:
        _apply_rulings(judged, final, opt, trace)
    return judged, trace


# —— 收到放得下 ————————————————————————————————————————————————————


def _machine(faces: dict[str, str], legs: dict, sfc: bool) -> list[str]:
    """现役机器序：每条双收成单后全对概率掉得最少的排前（`double_basis.machine_order`）。"""
    tid = "sfc" if sfc else "rj1"
    final = {"sfc": {"faces": faces}} if sfc else {"renjiu": {"tickets": [{"faces": faces}]}}
    final["doubles"] = [{"ticket": tid, "no": n, "face": f} for n, f in faces.items() if len(f) == 2]
    return [x["no"] for x in db.machine_order(final, legs).get(tid, [])]


def fit(judged: dict[str, str], legs: dict, cap: int, *, sfc: bool,
        order: list[str] | None = None, recorded: dict[str, str] | None = None) -> tuple[dict[str, str], list[str]]:
    """双收成单、收到不超帽 → (票面, 收过的场)。双收完还放不下，再把包降成双，接着收。

    `recorded`：照当时票面收（只给保真检查）——当时写成单、判断里不是单的格先收成当时那一面。"""
    out, cut = dict(judged), []
    for no, face in (recorded or {}).items():
        if no in out and len(face) == 1 and len(out[no]) > 1 and face in out[no]:
            out[no] = face
            cut.append(no)
    todo = [n for n in order or [] if len(out.get(n, "")) == 2]
    todo += [n for n in _machine(out, legs, sfc) if n not in todo]
    fair = db.fair_of(legs)
    while stake(out) > cap:
        if todo:
            no = todo.pop(0)
            out[no] = db.machine_single(out[no], fair, no)
        else:
            full = [n for n, f in out.items() if len(f) == 3]
            if not full:
                raise ValueError(f"帽 {cap} 放不下一注")
            no = min(full, key=lambda n: (min(fair[n].values()), int(n)))      # 排掉的面最小的先降
            out[no] = skeleton(market_p({}, legs[no]), 2)
            todo = _machine(out, legs, sfc)
        cut.append(no)
    return out, cut


# —— 一期的票 ——————————————————————————————————————————————————————


def nine_of(bundle: dict, opt: Options) -> list[str] | None:
    if opt.nine == "d0":
        got = list(((bundle.get("d0") or {}).get("rj") or {}))
    else:
        got = (bundle.get("final") or {}).get("dict_nine") or bundle.get("dict_nine") or []
    got = sorted({str(int(n)) for n in got}, key=int)
    return got if len(got) == 9 else None


def issue_tickets(bundle: dict, opt: Options | None = None) -> dict:
    opt = opt or Options()
    judged, trace = judged_faces(bundle, opt)
    final = bundle.get("final") or {}
    orders = (final.get("cut_order") or {}) if opt.cut == "judge" else {}
    rec = (final.get("recorded") or {}) if opt.cut == "recorded" else {}
    legs, notes = bundle["legs"], []
    if opt.cut == "judge" and not orders:
        notes.append("缺判断收单序，用机器序代")
    if not opt.on("bu") and not opt.on("dan"):
        notes.append("只剩价格两面")
    out = {"judged": judged, "trace": trace, "notes": notes}
    out["sfc"], out["sfc_cut"] = fit(judged, legs, opt.cap_sfc, sfc=True,
                                     order=orders.get("sfc"), recorded=rec.get("sfc"))
    nine = nine_of(bundle, opt)
    if nine:
        out["rj"], out["rj_cut"] = fit({n: judged[n] for n in nine}, legs, opt.cap_rj, sfc=False,
                                       order=orders.get("rj1"), recorded=(rec.get("rj") or [None])[0])
    else:
        out["rj"], out["rj_cut"] = None, []
        notes.append(f"没有九场骨架（{opt.nine}）")
    return out


def baseline(legs: dict, cap: int, channel: str) -> dict[str, str]:
    """只按价格、同样预算：`zucai_draft.maxp_reference`（复盘并排计分用的同一个函数），三面都活。"""
    ref = maxp_reference({n: {"fair": leg["fair"], "face_status": ALIVE} for n, leg in legs.items()},
                         channel=channel, cap_yuan=cap)
    if ref is None:
        raise ValueError("算不出只按价格的票")
    return ref["faces"]


# —— 每个环节动几格 ————————————————————————————————————————————————————


def cells(a: dict[str, str] | None, b: dict[str, str] | None) -> list[str]:
    """两张票哪几场不同（没选＝空）。"""
    a, b = a or {}, b or {}
    return sorted((n for n in {*a, *b} if a.get(n) != b.get(n)), key=int)


def variants(opt: Options | None = None) -> dict[str, Options]:
    opt = opt or Options()
    out = {s: replace(opt, off=opt.off | {s}) for s in STAGES}
    out["cut"] = replace(opt, cut="machine")
    out["nine"] = replace(opt, nine="dict")
    return out


def usable(bundle: dict, stage: str) -> bool:
    """这一期有没有这个环节的材料。没有材料的「0 格」不是「不动票面」，是没法量。"""
    final = bundle.get("final") or {}
    items = [c for c in final.get("conflicts") or [] if canon(c.get("a_face")) and canon(c.get("b_face"))]
    kinds = {str(c["key"]).split(":")[0] for c in items}
    who = {("delegated" if r.get("by") == RULING_BY_DELEGATED else "jun")
           for r in (final.get("rulings") or {}).values()}
    if stage in ("dan", "bu"):
        return bool(bundle.get("rows"))
    if stage in ("second", "adverse"):
        return {"second": "r", "adverse": "adv"}[stage] in kinds
    if stage in ("delegated", "jun"):
        return stage in who
    if stage == "cut":
        return bool(final.get("cut_order"))
    if stage == "nine":
        return bool(nine_of(bundle, Options()) and nine_of(bundle, Options(nine="dict")))
    return bool(final)                       # final、gates


def stage_moves(bundle: dict, opt: Options | None = None) -> dict[str, dict]:
    """全开一版，逐个关掉 → {环节: {sfc, rj, judged 各是哪几场变了, 关掉后的票}}；这期没有该环节的材料 → None。"""
    full = issue_tickets(bundle, opt)
    out = {}
    for name, o in variants(opt).items():
        if not usable(bundle, name):
            out[name] = None
            continue
        got = issue_tickets(bundle, o)
        out[name] = {"sfc": cells(full["sfc"], got["sfc"]), "rj": cells(full["rj"], got["rj"]),
                     "judged": cells(full["judged"], got["judged"]),
                     "off_sfc": got["sfc"], "off_rj": got["rj"]}
    return out


def expected_diff(a: dict[str, str], b: dict[str, str], legs: dict) -> tuple[float, float]:
    """只用市场价：两张票「活的格数」之差的期望与方差。不看赛果，用来估要多少期才看得出。"""
    mean = var = 0.0
    for no, leg in legs.items():
        p = {f: leg["fair"][k] for f, k in FACE_KEY.items()}
        total = sum(p.values())
        d = {f: (f in a.get(no, "")) - (f in b.get(no, "")) for f in p}
        m = sum(p[f] * d[f] for f in p) / total
        mean += m
        var += sum(p[f] * d[f] ** 2 for f in p) / total - m * m
    return mean, var
