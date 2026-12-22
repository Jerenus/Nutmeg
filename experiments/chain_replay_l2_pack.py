# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""第二层的文字包：一期一个目录，只从停售前就在、之后没人再写过的材料里抄。

收四样（设计 §5）：14 场研究原件、旁车决策表、初稿 D0、价格；另放 SOP 原文、字段契约、机械底稿和一个算注数的小脚本。
证明档与第一层同一套（`chain_replay_load`）。SOP 里点名某期某场、等于说出赛果的句子按 `CUTS` 逐条删，删了什么写进冻结文件。
"""

from __future__ import annotations

import ast
import json
import re
import shutil
from pathlib import Path

import chain_replay_load as load
import chain_replay_tickets as tk

from nutmeg.decision import double_basis as db
from nutmeg.decision import final_review as fr

HERE = Path(__file__).with_name("chain-replay-l2")
REPO = Path(__file__).resolve().parents[1]
SOP = ".claude/commands/zucai-packet.md"
# 26187、26188 的旁车后来写进了终审与裁决，保真要用终审之前那一版
BEFORE_FINAL = {"26187": "zucai/26187-tools/final-fable/packet_before_final.json",
                "26188": "zucai/26188-tools/fable/packet-before-final-1603.json"}
DROP_KEYS = ("final", "pick", "results", "retro", "workflow_status", "signed_bold")
HEAD_WORDS = re.compile(r"赛果|开奖|复盘")
# (原文, 改成什么)。每条必须在原文里恰好出现一次，SOP 改了对不上就停
CUTS = [
    ("；抓不住，翻车面写平（26186 场 12、26185 场 8 是这个形状）。", "；抓不住，翻车面写平。"),
    ("B 档的（如 26187 场 1 考文垂）只能从这里计进来", "B 档的只能从这里计进来"),
]
CONTRACT_CUT = re.compile(r"来历：新分析链跑了 26187、26188 两期.*?\n\n", re.S)
NAMED = re.compile(r"26\d{3}\s*(?:期)?\s*场\s*\d")


def sop_text() -> str:
    """终审一节全文 + 两条写清单的约定（反方、第二读条目怎么写）。除 `CUTS` 外一个字不动。"""
    text = (REPO / SOP).read_text(encoding="utf-8")
    body = text[text.index("## 终审（A′"):text.index("## B 桥")]
    for old, new in CUTS:
        if body.count(old) != 1:
            raise ValueError(f"SOP 原文对不上，删句清单要重看：{old[:30]}")
        body = body.replace(old, new)
    notes = [x for x in text.splitlines() if x.startswith("- **写清单的约定")]
    if len(notes) != 2:
        raise ValueError("SOP 里写清单的约定不是两条")
    out = body.rstrip() + "\n\n### 写清单的约定（上文提到的两条）\n\n" + "\n".join(notes) + "\n"
    if got := NAMED.search(out):
        raise ValueError(f"SOP 摘录里还点着某期某场：{got.group(0)}")
    return out


def contract_text() -> str:
    """旁车 `final` 的字段契约＝两个模块的文档串（删掉一段写明两期开出情况的来历）。"""
    out = []
    for mod in (fr, db):
        doc = ast.get_docstring(ast.parse(Path(mod.__file__).read_text(encoding="utf-8")))
        if mod is db:
            doc, n = CONTRACT_CUT.subn("", doc)
            if n != 1:
                raise ValueError("契约里的来历段对不上")
        out.append(doc)
    text = "\n\n---\n\n".join(out) + "\n"
    if got := NAMED.search(text):
        raise ValueError(f"契约里还点着某期某场：{got.group(0)}")
    return text


# —— 材料 ————————————————————————————————————————————————————————


def packet_path(data_dir: Path, issue: str, cutoff) -> Path:
    if issue in BEFORE_FINAL:
        path = Path(data_dir) / BEFORE_FINAL[issue]
        if load.proof_of(path, cutoff) != load.PROVEN:
            raise load.LeakError(f"{issue}：终审之前那版旁车证明不了早于截止")
        return path
    path, _ = load.packet_source(Path(data_dir) / "zucai", issue, cutoff)
    if path is None:
        raise load.LeakError(f"{issue}：没有能证明早于截止的旁车")
    return path


def clean_packet(doc: dict) -> dict:
    out = {k: v for k, v in doc.items() if k not in DROP_KEYS}
    bare = json.loads(json.dumps(out))
    for r in bare.get("rows") or []:
        if isinstance(r.get("d1"), dict):
            r["d1"].pop("open", None)        # §1d 同格历史开出场数，是当时就有的底稿数，不是这一期的赛果
    load.assert_masked(bare)
    return out


def research_paths(data_dir: Path, issue: str, cutoff) -> dict[str, Path]:
    """{场号: 研究原件}。文件名从 legs-base 逐场抄；同名多处取截止前最后落盘的那份。"""
    zdir = Path(data_dir) / "zucai"
    legs = load._read(zdir / f"{issue}-legs-base.json").get("legs") or {}
    out = {}
    for no, leg in legs.items():
        names = set(load._RESEARCH.findall(json.dumps(leg, ensure_ascii=False))) or {f"{issue}-research-m{int(no)}.json"}
        got = []
        for name in names:
            for p in (zdir / name, *(data_dir / "jczq" / "daily" / d / name for d in _days(cutoff))):
                if load.proof_of(p, cutoff) == load.PROVEN:
                    got.append(p)
        if got:
            out[str(int(no))] = max(got, key=load.mtime)
    return out


def _days(cutoff) -> list[str]:
    from datetime import timedelta

    return [(cutoff - timedelta(days=d)).strftime("%Y-%m-%d") for d in range(5)]


def check_text(doc, where: str) -> None:
    """带赛后键，或有「赛果 / 开奖 / 复盘」段落的文件整份不收。"""
    bad = {k for k in load._keys(doc) if k in {"results", "retro", "postmortem", "closing", "prize", "prizes"}
           or HEAD_WORDS.search(k)}
    if bad:
        raise load.LeakError(f"{where}：有赛后段落 {sorted(bad)}")


def fixtures(data_dir: Path, issue: str) -> dict[str, dict]:
    """赛程只抄白名单：对阵、赛事、开球。"""
    meta = load._read(Path(data_dir) / "zucai" / f"{issue}-issue.json")
    return {str(int(m["match_no"])): {"home": m.get("home_team"), "away": m.get("away_team"),
                                      "competition": m.get("competition"), "kickoff_bj": m.get("kickoff_bj")}
            for m in meta.get("matches") or []}


def scan_rows(packet: dict, legs: dict, kept: dict[int, bool]) -> list[dict]:
    """`judgment final-scan` 的逐场机械读数（同一批函数，数据只来自遮挡过的材料）。"""
    out = []
    for r in packet["rows"]:
        no = str(r["no"])
        leg, rule = legs.get(no), fr.flip_rule(r, legs.get(no), None)
        d1 = r.get("d1") if isinstance(r.get("d1"), dict) else {}
        dr = r.get("draw_read")
        out.append({"no": no, "tier": r.get("tier"), "default": r.get("default"), "passed": fr.passed(r),
                    "jun_default": fr.jun_default(r), "machine_single": fr.machine_single(r, leg),
                    "catch_mech": fr.catch_mech(r, leg)["catch"], "fav": rule["fav"],
                    "catch_criteria": fr.catch_criteria(r, leg), "flip_orig": rule["orig"], "flip_rule": rule["rule"],
                    "d1_diff": d1.get("diff"), "d0_kept": kept.get(int(no)),
                    "draw_read": dr.get("tier") if isinstance(dr, dict) else None})
    return out


def build(data_dir: Path, issue: str, versions: list[dict] | None = None) -> dict:
    """→ {files: {相对路径: 内容}, sources, packet, legs, kept}。证明不了的一律不打开。"""
    data_dir = Path(data_dir)
    bundle, src = load.build_bundle(data_dir, issue, versions=versions)
    cutoff = load.schedule(data_dir / "zucai", issue)["cutoff"]
    pk = packet_path(data_dir, issue, cutoff)
    packet = clean_packet(load._read(pk))
    check_text(packet, f"{issue} 旁车")
    fx, legs, d0 = fixtures(data_dir, issue), bundle["legs"], bundle["d0"]
    if d0 is None:
        raise load.LeakError(f"{issue}：没有能证明早于截止的初稿 D0")
    kept = {int(n): n in {str(int(x)) for x in d0["rj"]} for n in legs}
    price = {n: {**fx[n], "fair": leg["fair"]} for n, leg in legs.items()}
    sources = {"packet": _src(data_dir, pk), "legs": src["legs"], "d0": src["d0"]}
    intl = data_dir / "zucai" / f"{issue}-odds-intl.json"
    if load.proof_of(intl, cutoff) == load.PROVEN:
        doc = load._read(intl)
        check_text(doc, f"{issue} 国际盘")
        sources["odds_intl"] = _src(data_dir, intl)
        for m in doc.get("matches") or []:
            if str(m.get("match_no")) in price:
                price[str(m["match_no"])]["intl"] = {k: m.get(k) for k in ("opening_odds", "odds", "micro")}
    files = {"材料/旁车.json": packet, "材料/价格.json": price, "材料/初稿D0.json": d0,
             "材料/机械底稿.json": {"rows": scan_rows(packet, legs, kept),
                                "mechanical_conflicts": fr.mechanical_conflicts(None, packet, legs, d0_kept=kept)}}
    sources["research"] = {}
    for no, path in sorted(research_paths(data_dir, issue, cutoff).items(), key=lambda kv: int(kv[0])):
        doc = load._read(path)
        check_text(doc, f"{issue} 场 {no} 研究")
        files[f"材料/研究/m{int(no):02d}.json"] = doc
        sources["research"][no] = _src(data_dir, path)
    if len(sources["research"]) != 14:
        raise load.LeakError(f"{issue}：能证明早于截止的研究只有 {len(sources['research'])} 场")
    return {"issue": issue, "files": files, "sources": sources, "packet": packet, "legs": legs, "kept": kept, "fixtures": fx}


def _src(data_dir: Path, path: Path) -> dict:
    return {"file": str(path.relative_to(data_dir)), "sha256": load.sha256(path), "mtime": load._iso(load.mtime(path))}


def lay(pack: dict, work: Path, prompt: str) -> None:
    """把文字包铺进会话的工作目录。"""
    for rel, doc in pack["files"].items():
        path = work / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (work / "材料" / "SOP-终审.md").write_text(sop_text(), encoding="utf-8")
    (work / "材料" / "字段契约.md").write_text(contract_text(), encoding="utf-8")
    shutil.copy2(HERE / "tally.py", work / "算票.py")
    (work / "输出").mkdir(exist_ok=True)
    (work / "任务.md").write_text(prompt, encoding="utf-8")


# —— 交回来的终审：机械核对 ————————————————————————————————————————————————


def errors_of(final, pack: dict) -> list[str]:
    """现役的契约核对（`final_review.validate` ＋ `double_basis.check_lines`，按 26189 起的契约）。只报格式与算术。"""
    out = fr.validate(final, pack["packet"], double_from(), legs=pack["legs"], d0_kept=pack["kept"])
    return out + db.check_lines({**pack["packet"], "final": final}, double_from())


def double_from() -> int:
    return db.FROM


def cut_order_ok(final: dict) -> bool:
    """每张票上判断里是双的格都排进了收单顺序。缺了这一期判不合格，不用机器序补。"""
    rows, orders = db.rows(final), final.get(db.ORDER_FIELD)
    if not isinstance(orders, dict):
        return False
    for tid, faces in db.tickets(final).items():
        want = {r["no"] for r in rows if r.get("ticket") == tid} | {n for n, f in faces.items() if len(f) == 2}
        if sorted(want) != sorted(db.order_of(final, tid)):
            return False
    return bool(db.tickets(final).get("sfc"))


def own_ticket_errors(final: dict) -> list[str]:
    """终审自己写的票（读法 v3 的主读数）：面合法、张数对、金额在帽内。"""
    cost, out = fr.sfc_cost((final.get("sfc") or {}).get("faces")), []
    if cost is None or cost["price"] > fr.SFC_CAP_YUAN:
        out.append("胜负彩票面不合法或超帽")
    rj = [fr.renjiu_cost(t.get("faces")) for t in (final.get("renjiu") or {}).get("tickets") or []]
    if len(rj) not in (1, 2) or None in rj or sum(c["price"] for c in rj) > fr.RENJIU_CAP_YUAN:
        out.append("任九票面不合法、张数不对或超帽")
    return out


def bundle_with(masked: dict, final: dict) -> dict:
    """把重写的终审接回第一层的出票函数：没有裁决，一律用终审倾向。

    倾向 a＝维持终审自己的写法，判断面已经在 t2 / t3 里；这类条目的 a_face 常是被帽收过之后的票面
    （如 `nb:sfc:12` 写 31，判断是包 310），拿来当判断面就把包弄丢了，所以只交倾向 b 的条目。"""
    taken = [c for c in final.get("conflicts") or [] if isinstance(c, dict) and c.get("lean") == "b"]
    return {**masked, "final": load.mask_final({**final, "conflicts": taken, "rulings": {}})}


def judged_and_ticket(masked: dict, final: dict, cap_sfc: int, cap_rj: int) -> dict:
    return tk.issue_tickets(bundle_with(masked, final), tk.Options(cap_sfc=cap_sfc, cap_rj=cap_rj))
