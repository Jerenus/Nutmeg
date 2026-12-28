"""足彩初稿（2026-10-01 Jun：「传统足彩的初稿还是需要出的，这个不能省略」）。

B 泳道：机器出**首版票面初稿** → Jun 改 → 机器审票（V1/V2/V3）→ 讨论定案 → `betslip register`。

初稿规则 = **处方忠实**（不是帽内 max-P，那个形状 403 天回放 −58%）：
1. 面集合 = 处方面（legs-base `prescription` / 腿 `faces` / judgment-v1 action）——研究的结构判断；
2. 进帽只许丢场（任九 14 选 9）不许降档（8/08 铁律）；所有组合都装不下时才降档：
   每一步砍掉票内判断概率最低的那个面，降了几档逐条明写；
3. 同为最少降档的组合里取 P(全对) 最高，再取更便宜的；
4. 期望回报用奖金模型（`review.zucai_return`）：市场口径 × 判断溢价——钱只该押在判断与市场
   不同的面上，全包面的溢价恒为 1；
5. 初稿自己过审票；帽按期号取（`default_cap`：26190 起 ¥512，以前 ¥800）；附刹车档（¥400，与预审的
   刹车单票帽同一个数，Jun 2026-12-28）与帽内 max-P 参考点（只作对照）。

产物：`<期>-draft.json` / `<期>-draft.md` / `<期>-legs-draft-<channel>.json`（可直接给
`betslip preview --legs-file`），并作为 `draft@<hash>` 候选进工作台时间线（幂等）。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

from nutmeg.decision.betslip import ZUCAI_CHANNELS, BetSlip, SlipLeg
from nutmeg.decision.faces import FACE_OF, FACES
from nutmeg.decision.files import read_json
from nutmeg.decision.tier_edge import TIER_LINE
from nutmeg.decision.white_line import budget as white_line_budget
from nutmeg.decision.white_line import reference as white_line_reference

RENJIU_PICK = 9
PRICE_PER_NOTE = 2
# 这一期起初稿帽＝现行一张票的上限（Jun 2026-12-19 定额，12-24 同意初稿跟着改）
DRAFT_CAP_FROM = 26190
DRAFT_CAP_YUAN = 512     # 胜负彩一张 ≤¥512；任九 1–2 张合计 ≤¥512
LEGACY_CAP_YUAN = 800    # 26189 及以前（2026-10-12 Jun 400→800）；旧期重出仍按当时的帽
CHANNEL_CN = {"renjiu": "任九", "shengfucai": "胜负彩"}


def default_cap(issue: str | int) -> int:
    """这一期机器初稿的帽（元）。刹车档不看它，取 `bankroll.BRAKE_SLIP_YUAN`（`build_draft`）。"""
    return DRAFT_CAP_YUAN if int(issue) >= DRAFT_CAP_FROM else LEGACY_CAP_YUAN


def load_board(data_dir: Path, issue: str) -> dict:
    """legs-base（+judgment-v1 兜底）→ {no: {name, faces, belief, market, confidence, raw}}。"""
    zdir = Path(data_dir) / "zucai"
    doc = read_json(zdir / f"{issue}-legs-base.json", None)
    if not doc:
        raise FileNotFoundError(f"{issue}-legs-base.json 缺失：先跑 B4 zucai-build-reads")
    if (doc.get("auto") or {}).get("complete") is False:
        missing = ", ".join((doc["auto"].get("missing") or {}).keys())
        raise ValueError(f"{issue} 自动腿表不完整，缺场 {missing}：补齐报价后再出整期初稿")
    legs_raw = doc.get("legs") or {k: v for k, v in doc.items() if str(k).isdigit()}
    prescription = doc.get("prescription") or {}
    judgment = read_json(zdir / f"{issue}-judgment-v1.json", {}) or {}
    issue_doc = read_json(zdir / f"{issue}-issue.json", {}) or {}
    names = {str(m.get("match_no")): f"{m.get('home_team')}-{m.get('away_team')}"
             for m in issue_doc.get("matches") or []}
    legs: dict[str, dict] = {}
    for no in sorted(legs_raw, key=int):
        leg = legs_raw[no]
        faces = (str(prescription.get(no) or leg.get("faces")
                     or (judgment.get(no) or {}).get("action") or "310"))
        faces = "".join(d for d in "310" if d in faces) or "310"
        belief = leg.get("fair") or {}
        market = leg.get("prior") or belief
        if not belief:
            raise ValueError(f"场 {no} 无 fair：legs-base 不完整")
        legs[no] = {"name": leg.get("name") or names.get(no, ""), "faces": faces,
                    "belief": {f: float(belief[f]) for f in FACES},
                    "market": {f: float(market[f]) for f in FACES},
                    "confidence": leg.get("confidence"), "raw": leg}
    return legs


def _notes(faces: dict[str, str]) -> int:
    n = 1
    for fs in faces.values():
        n *= len(fs)
    return n


def _p_all(legs: dict[str, dict], faces: dict[str, str]) -> float:
    p = 1.0
    for no, fs in faces.items():
        p *= sum(legs[no]["belief"][FACE_OF[d]] for d in fs)
    return p


def prescription_point(legs: dict[str, dict], *, channel: str, cap_yuan: int) -> dict | None:
    """处方忠实点：最少降档 → P(全对) 最高 → 更便宜。装不下 → None。"""
    need = RENJIU_PICK if channel == "renjiu" else len(legs)
    cap_notes = cap_yuan // PRICE_PER_NOTE
    ordered = sorted(legs, key=int)
    if len(ordered) < need:
        return None
    best: dict | None = None
    for subset in combinations(ordered, need):
        faces = {no: legs[no]["faces"] for no in subset}
        steps: list[dict] = []
        while _notes(faces) > cap_notes:
            cands = [(legs[no]["belief"][FACE_OF[d]], no, d)
                     for no in subset if len(faces[no]) > 1 for d in faces[no]]
            if not cands:
                break
            p, no, d = min(cands)
            faces[no] = faces[no].replace(d, "")
            steps.append({"no": no, "dropped": d, "p": round(p, 4), "to": faces[no]})
        notes = _notes(faces)
        if notes > cap_notes:
            continue
        p_all = _p_all(legs, faces)
        key = (len(steps), -p_all, notes)
        if best is None or key < best["_key"]:
            best = {"_key": key, "faces": faces, "notes": notes,
                    "stake_yuan": notes * PRICE_PER_NOTE, "p_all": round(p_all, 6),
                    "downgrades": steps,
                    "dropped": [no for no in ordered if no not in subset]}
    if best:
        best.pop("_key")
    return best


def maxp_reference(legs_raw: dict[str, dict], *, channel: str, cap_yuan: int) -> dict | None:
    """帽内 max-P（`enumerate_frontier` belief 模式）——只作对照，403 天回放 −58%。"""
    from nutmeg.decision.structure_space import NoFaceStatusError, enumerate_frontier

    try:
        result = enumerate_frontier(legs_raw, channel=channel, cap_yuan=cap_yuan, mode="belief")
    except (NoFaceStatusError, KeyError, ValueError):
        return None
    points = [p for p in result.get("points") or [] if p["stake_yuan"] <= cap_yuan]
    if not points:
        return None
    pt = max(points, key=lambda p: (p["p_all"], -p["stake_yuan"]))
    faces = {str(k): str(v) for k, v in sorted(pt["faces"].items(), key=lambda kv: int(kv[0]))}
    return {"faces": faces, "notes": pt["notes"], "stake_yuan": pt["stake_yuan"],
            "p_all": round(pt["p_all"], 6)}


DROP_C_SINGLE_MIN = TIER_LINE["b"]      # A/B/b 档下限（b 57–64）
DROP_C_PACK_MIN = 0.25        # 包位：三面都 ≥25%（票形字典 V5 口径）


def drop_c_reference(legs: dict[str, dict], *, channel: str, cap_yuan: int) -> dict | None:
    """丢光 C 档形（2026-10-25 Jun 批：与字典形并排计数 10 期，只作对照）。

    26149 四场 C 档双选全开排除面、两张 9/9 都是这个形。规则：A/B/b 档（最大面 ≥57%）全单，
    D 档（三面 ≥25%）全包，C 档全丢；任九凑 9 场：单全留（多于 9 留最强 9 条），包按第三面
    从大到小补；帽放不下先把最弱的包降成双；仍不够 9 场才拿 C 档 top-2 双补入（记进 note）。
    只算术，不产生判断。"""
    if channel != "renjiu":
        return None
    code_of = {v: k for k, v in FACE_OF.items()}
    cap_notes = cap_yuan // PRICE_PER_NOTE

    def top2(no: str) -> str:
        order = sorted(FACES, key=lambda f: -legs[no]["belief"][f])[:2]
        return "".join(d for d in "310" if d in {code_of[f] for f in order})

    top = {no: max(legs[no]["belief"].values()) for no in legs}
    singles = sorted((no for no in legs if top[no] >= DROP_C_SINGLE_MIN), key=lambda no: -top[no])
    packs = sorted((no for no in legs if no not in singles
                    and min(legs[no]["belief"].values()) >= DROP_C_PACK_MIN),
                   key=lambda no: -min(legs[no]["belief"].values()))
    c_tier = sorted((no for no in legs if no not in singles and no not in packs),
                    key=lambda no: -sum(legs[no]["belief"][f] for f in
                                        sorted(FACES, key=lambda f: -legs[no]["belief"][f])[:2]))
    singles = singles[:RENJIU_PICK]
    packs = packs[:RENJIU_PICK - len(singles)]
    doubles: list[str] = []
    note = ""
    while len(singles) + len(packs) + len(doubles) < RENJIU_PICK and c_tier:
        doubles.append(c_tier.pop(0))
        note = f"C 档不够丢：补 {len(doubles)} 场双"
    if len(singles) + len(packs) + len(doubles) < RENJIU_PICK:
        return None
    while 3 ** len(packs) * 2 ** len(doubles) > cap_notes and packs:
        doubles.append(packs.pop())            # 最弱的包降成双
    if 3 ** len(packs) * 2 ** len(doubles) > cap_notes:
        return None
    faces = {no: code_of[max(FACES, key=lambda f: legs[no]["belief"][f])] for no in singles}
    faces.update({no: "310" for no in packs})
    faces.update({no: top2(no) for no in doubles})
    faces = dict(sorted(faces.items(), key=lambda kv: int(kv[0])))
    notes = _notes(faces)
    return {"faces": faces, "notes": notes, "stake_yuan": notes * PRICE_PER_NOTE,
            "p_all": round(_p_all(legs, faces), 6),
            "dropped": [no for no in legs if no not in faces], "note": note}


def to_slip(issue: str, legs: dict[str, dict], faces: dict[str, str], *, channel: str,
            slip_id: str, placed_at: str = "") -> BetSlip:
    slip_legs = [SlipLeg(key=no, name=legs[no]["name"], market="had",
                         selections=tuple(FACE_OF[d] for d in fs), fair=legs[no]["belief"])
                 for no, fs in sorted(faces.items(), key=lambda kv: int(kv[0]))]
    return BetSlip(slip_id=slip_id, channel=channel, placed_at=placed_at, legs=slip_legs,
                   issue=issue, purchased=False, faces=dict(faces))


def review_candidate(slip: BetSlip, data_dir: Path, *, model: dict, market: dict) -> dict:
    """同伴 = 本期已登记实购票（Jun 已买的）→ V2；V1 用奖金模型 + 市场分布。"""
    from nutmeg.decision.review_runner import review_slip

    out = review_slip(slip, data_dir, model=model, market=market)
    return {"ratio": out["ratio"], "detail": out["detail"], "vetoed": out["vetoed"],
            "lines": out["lines"], "shared_naked": out["diagnosis"].get("shared_naked") or []}


def _prescription_summary(legs: dict[str, dict]) -> dict:
    shape = {"singles": 0, "doubles": 0, "fulls": 0}
    for leg in legs.values():
        n = len(leg["faces"])
        shape["singles" if n == 1 else "doubles" if n == 2 else "fulls"] += 1
    sfc_notes = _notes({no: leg["faces"] for no, leg in legs.items()})
    return {"faces": {no: leg["faces"] for no, leg in legs.items()}, "shape": shape,
            "sfc_stake_yuan": sfc_notes * PRICE_PER_NOTE}


def build_draft(data_dir: Path, issue: str, *, cap_yuan: int | None = None,
                channels: tuple[str, ...] = ZUCAI_CHANNELS, write: bool = True,
                placed_at: str = "") -> dict:
    from nutmeg.decision.bankroll import BRAKE_SLIP_YUAN
    from nutmeg.decision.review import prize_model

    data_dir = Path(data_dir)
    cap_yuan = default_cap(issue) if cap_yuan is None else cap_yuan
    legs = load_board(data_dir, issue)
    legs_raw = {no: leg["raw"] for no, leg in legs.items()}
    market = {no: leg["market"] for no, leg in legs.items()}
    model = prize_model(data_dir)
    candidates: list[dict] = []
    for channel in channels:
        for label, cap in (("初稿", cap_yuan), ("刹车档", min(cap_yuan, BRAKE_SLIP_YUAN))):
            pt = prescription_point(legs, channel=channel, cap_yuan=cap)
            if not pt:
                candidates.append({"label": label, "channel": channel, "cap_yuan": cap,
                                   "faces": None, "note": "处方装不进帽（即使降档）"})
                continue
            candidates.append({"label": label, "channel": channel, "cap_yuan": cap, **pt,
                               "rule": "prescription"})
        ref = maxp_reference(legs_raw, channel=channel, cap_yuan=cap_yuan)
        if ref:
            candidates.append({"label": "参考·帽内max-P", "channel": channel,
                               "cap_yuan": cap_yuan, **ref, "rule": "max_p",
                               "dropped": [no for no in legs if no not in ref["faces"]],
                               "downgrades": []})
        dc = drop_c_reference(legs, channel=channel, cap_yuan=cap_yuan)
        if dc:
            candidates.append({"label": "参考·丢光C档形", "channel": channel,
                               "cap_yuan": cap_yuan, **dc, "rule": "drop_c", "downgrades": []})
        wl_cap = min(cap_yuan, white_line_budget(data_dir, issue))
        wl = white_line_reference(legs, channel=channel, cap_yuan=wl_cap)
        if wl:
            candidates.append({"label": "参考·白防线形", "channel": channel,
                               "cap_yuan": wl_cap, **wl, "rule": "white_line", "downgrades": []})
    for i, cand in enumerate(candidates):
        if not cand.get("faces"):
            continue
        slip = to_slip(issue, legs, cand["faces"], channel=cand["channel"],
                       slip_id=f"draft-{issue}-{i}", placed_at=placed_at)
        cand["review"] = review_candidate(slip, data_dir, model=model, market=market)
    doc = {"issue": issue, "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "cap_yuan": cap_yuan, "rule": "prescription_faithful",
           "prescription": _prescription_summary(legs),
           "legs": {no: {"name": leg["name"], "faces": leg["faces"], "belief": leg["belief"],
                         "market": leg["market"], "confidence": leg["confidence"]}
                    for no, leg in legs.items()},
           "prize_model": {ch: {k: v for k, v in (model.get(ch) or {}).items()}
                           for ch in channels},
           "candidates": candidates}
    doc["hash"] = hashlib.sha256(json.dumps(
        [(c["channel"], c["label"], c.get("faces")) for c in candidates],
        sort_keys=True).encode()).hexdigest()[:12]
    if write:
        _write_outputs(data_dir, issue, doc, legs_raw)
    return doc


CROWD_HEADING = "## 人群地图"


def crowd_section_of(text: str) -> str:
    """初稿 md 里从「## 人群地图」起到文末的那一段；没有 → ""。"""
    for marker in (f"\n{CROWD_HEADING}", CROWD_HEADING):
        at = text.find(marker)
        if at >= 0 and (marker.startswith("\n") or at == 0):
            return text[at:].lstrip("\n")
    return ""


def with_crowd_section(body: str, section: str) -> str:
    """正文（去掉它自带的人群地图段）接上给定的人群地图段；段为空就只留正文。"""
    old = crowd_section_of(body)
    base = body[: len(body) - len(old)] if old and body.endswith(old) else body
    base = base.rstrip("\n") + "\n"
    return base + ("\n" + section.strip("\n") + "\n" if section.strip() else "")


def write_crowd_section(data_dir: Path, issue: str, section: str) -> None:
    """把人群地图段写进已落盘的初稿 md（替换旧段，不叠加）。初稿还没落盘就不写。"""
    md = Path(data_dir) / "zucai" / f"{issue}-draft.md"
    if md.exists():
        md.write_text(with_crowd_section(md.read_text(encoding="utf-8"), section),
                      encoding="utf-8")


def _write_outputs(data_dir: Path, issue: str, doc: dict, legs_raw: dict) -> None:
    from nutmeg.decision import draft_d0
    from nutmeg.decision.workbench import append_candidate

    zdir = data_dir / "zucai"
    zdir.mkdir(parents=True, exist_ok=True)
    md = zdir / f"{issue}-draft.md"
    # 人群地图段由 `judgment draft` 命令在初稿之后追加；12:30 / 18:45 判决页作业重建初稿时只写
    # 正文，此前会把那一段冲掉（26163–26165 的终版都没有人群地图）。重建时原样接回上一次的。
    carried = crowd_section_of(md.read_text(encoding="utf-8")) if md.exists() else ""
    md_text = with_crowd_section(render_draft(doc), carried)
    # 初稿 D0（2026-12-19）：研究齐后第一次落盘的那版另存一份、只写一次；draft.json 照旧滚动
    doc["d0"] = draft_d0.freeze(zdir, issue, doc, md_text,
                                researched=draft_d0.legs_researched(legs_raw))
    (zdir / f"{issue}-draft.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                                              encoding="utf-8")
    md.write_text(md_text, encoding="utf-8")
    for cand in doc["candidates"]:
        if cand["label"] != "初稿" or not cand.get("faces"):
            continue
        legs_doc = _legs_file_from_faces(legs_raw, cand["faces"], issue, cand["channel"])
        legs_doc["draft"] = {"hash": doc["hash"], "rule": doc["rule"], "cap_yuan": cand["cap_yuan"]}
        (zdir / f"{issue}-legs-draft-{cand['channel']}.json").write_text(
            json.dumps(legs_doc, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        day = _day_of(issue, data_dir)
    except (OSError, ValueError, KeyError, IndexError):
        return
    existing = _candidate_versions(data_dir, day, issue)
    for cand in doc["candidates"]:
        if not cand.get("faces"):
            continue
        version = f"draft:{cand['channel']}:{cand['label']}@{doc['hash']}"
        if version in existing:
            continue
        vetoed = (cand.get("review") or {}).get("vetoed")
        reason = f"机器初稿 {cand['label']}（{cand.get('rule')}，帽 ¥{cand['cap_yuan']}）"
        append_candidate(data_dir / "jczq", day, obj_id=f"ticket:{issue}", version=version,
                         faces=cand["faces"], notes=cand["notes"], stake_yuan=cand["stake_yuan"],
                         p_all=cand["p_all"], verdict="rejected" if vetoed else "considered",
                         reason=reason + ("；审票否决" if vetoed else ""))


# ── 写出初稿时用的小工具（2026-10-03 自已删的 plan_flow 迁入）──



def _day_of(issue: str, data_dir: Path) -> str:
    """期次业务日 = 最早开球的北京日期。"""
    doc = json.loads((data_dir / "zucai" / f"{issue}-issue.json").read_text("utf-8"))
    kickoffs = sorted(str(m["kickoff_bj"]) for m in doc["matches"] if m.get("kickoff_bj"))
    return kickoffs[0][:10]


def _candidate_versions(data_dir: Path, day: str, issue: str) -> set[str]:
    from nutmeg.decision.workbench import read_events

    return {
        str(event["payload"]["version"])
        for event in read_events(data_dir / "jczq", day)
        if event.get("kind") == "candidate" and event.get("obj_id") == f"ticket:{issue}"
    }


def _legs_file_from_faces(legs: dict, faces: dict, issue: str, channel: str) -> dict:
    out = {}
    for match_no, face_string in faces.items():
        leg = legs[match_no]
        out[match_no] = {
            **{key: value for key, value in leg.items() if not key.startswith("_")},
            "faces": face_string,
            "selections": [FACE_OF[digit] for digit in face_string],
        }
    return {"issue": issue, "channel": channel, "legs": out}


def _dist(d: dict) -> str:
    return "/".join(f"{d[f] * 100:.0f}" for f in FACES)


def _cand_header(c: dict) -> str:
    ch = CHANNEL_CN[c["channel"]]
    if not c.get("faces"):
        return f"## {c['label']}·{ch}（帽 ¥{c['cap_yuan']}）：{c.get('note')}"
    rv = c.get("review") or {}
    detail = rv.get("detail") or {}
    ratio = rv.get("ratio")
    text = (f"## {c['label']}·{ch}：¥{c['stake_yuan']:,}（{c['notes']} 注，帽 ¥{c['cap_yuan']}）"
            f"｜P(全对) {c['p_all'] * 100:.1f}%")
    if ratio is not None:
        text += f"｜期望回报 {ratio:.2f}"
        if detail.get("basis") == "model":
            text += f"（市场 {detail['ratio_market']:.2f} × 判断溢价 {detail['premium']:.2f}）"
    return text


def render_draft(doc: dict) -> str:
    legs = doc["legs"]
    pres = doc["prescription"]
    shape = pres["shape"]
    lines = [f"# 足彩初稿 · {doc['issue']}（帽 ¥{doc['cap_yuan']}，规则：处方忠实）",
             f"处方 {len(legs)} 场：单 {shape['singles']} / 双 {shape['doubles']} / 全包 "
             f"{shape['fulls']}；处方原价胜负彩 ¥{pres['sfc_stake_yuan']:,}", "",
             "| 场 | 对阵 | 处方 | 判断 3/1/0 | 市场 3/1/0 | 信心 |", "|---|---|---|---|---|---|"]
    for no, leg in legs.items():
        lines.append(f"| {no} | {leg['name']} | {leg['faces']} | {_dist(leg['belief'])} "
                     f"| {_dist(leg['market'])} | {leg.get('confidence') or ''} |")
    for c in doc["candidates"]:
        lines += ["", _cand_header(c)]
        if not c.get("faces"):
            continue
        row = " ".join(f"{no}:{fs}" for no, fs in c["faces"].items())
        lines.append(f"票面：`{row}`")
        if c.get("dropped"):
            dropped = "、".join(f"{no}({legs[no]['faces']})" for no in c["dropped"])
            lines.append(f"丢场：{dropped}")
        if c.get("downgrades"):
            steps = "、".join(f"{s['no']} 砍{s['dropped']}({s['p'] * 100:.0f}%)→{s['to']}"
                             for s in c["downgrades"])
            lines.append(f"降档 {len(c['downgrades'])} 步：{steps}")
        if c["label"] == "参考·帽内max-P":
            lines.append("（帽内 max-P 形状 403 天回放 −58%，只作对照，不是建议）")
        elif c["label"] == "参考·丢光C档形":
            lines.append("（丢光 C 档形：A/B/b 全单 + D 全包 + C 全丢；2026-10-25 起与字典形并排"
                         "计数 10 期，只作对照，不是建议"
                         + (f"；{c['note']}" if c.get("note") else "") + "）")
        elif c["label"] == "参考·白防线形":
            lines.append("（白防线形：全单起步，一赔条件 p1/(p1+p2) 从低到高补双到预算"
                         "（默认 ¥256，期前定额更低取它），线 0.80 以上留单；"
                         "2026-11-08 起并排计数，只作对照，规则 a 未改"
                         + (f"；{c['note']}" if c.get("note") else "") + "）")
            for a in c.get("alerts") or []:
                lines.append(f"⚠️预警 {len(a['flags'])} 条在线以上：场 {a['no']}（{a['ratio']:.2f}）"
                             f"{'、'.join(a['flags'])}——单还是双，开球前复核再定")
        for line in (c.get("review") or {}).get("lines") or []:
            lines.append(f"审票 {line}")
    lines += ["", "> 读法：初稿 = 处方面集合装进帽（只丢场不降档）；市场口径下任何形状的期望回报都"
                  "≈返奖率，差别只在判断溢价（钱押在判断≠市场的面上，全包面溢价恒为 1）。"
                  "Jun 改票后 `betslip preview --faces … --issue …` 再审，"
                  "定案 `betslip register`。"]
    return "\n".join(lines) + "\n"
