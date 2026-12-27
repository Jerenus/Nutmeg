"""系统一工作版·取样本、拟合存盘、局面卡侧车、月度报告（设计稿 §7、§9）。

全部只写新文件：模型 `models/s1-situ-<截止日>/model.json`（目录已存在就拒绝），侧车
`situ-<场次>.json`（研究原件与 `s1-` 类型卡不动），月报 `s1/monthly/<月>/`。
侧车是影子账：不进 belief、不改档位、许可与默认动作；RSI 登记与分析包展示要 Jun 签（P-8b642a9f）。
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from nutmeg.decision import s1_style
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.files import read_json, write_text_atomic
from nutmeg.decision.research_supplement import card_fair, situ_path
from nutmeg.decision.s1_calib import (
    FEATURES,
    GATE,
    GATE_BEFORE,
    MIN_ROWS,
    MODEL_VERSION,
    TARGETS,
    design,
    fit,
    fit_arrays,
    predict,
    rel_delta,
    training_rows,
)
from nutmeg.decision.s1_situations import (
    FORWARD,
    NAMES,
    VIEW_VERSION,
    MatchView,
    competition_kind,
    view_from_live,
    view_from_sample,
)

SAMPLES = Path("experiments/decision-samples-v1.jsonl")
SCORES = Path("experiments/s1-scores.json")
MODEL_PREFIX = "s1-situ-"
SITU_LOG = "situ-log.jsonl"     # 被换下来的局面卡（只增；2026-12-15）
MODE = {"market": "照市场", "intercept": "只校准常数", "situations": "局面修正"}
STALE_DAYS = 7
SIGN_PP = 0.0025          # 预期走向分组：≤ −0.25pp / 中间 / ≥ +0.25pp
_ZUCAI = re.compile(r"(?P<issue>\d{5})-research-m(?P<n>\d+)\.json$")
_JCZQ = re.compile(r"^research-(?P<code>.+)\.json$")


def fingerprint(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]


def _richness(v: MatchView) -> tuple:
    return (bool((v.research or {}).get("prospective")), v.face is not None, v.ft is not None,
            v.closing is not None)


def forward_from_sidecars(data_dir: Path | None) -> dict[str, dict]:
    """只能往后攒的信号（`s1_situations.FORWARD`）：从早于开球写下的局面卡侧车里取，match_id → 值。
    同一场有几份侧车时取开球前最晚的一份。侧车写在开球之后的不要（防赛后信息混进来）。"""
    if data_dir is None:
        return {}
    from nutmeg.decision.bj_time import parse_bj

    got: dict[str, tuple[str, dict]] = {}
    for p in _sidecars(Path(data_dir)):
        doc = read_json(p, {}) or {}
        fwd, mid = doc.get("forward"), doc.get("match_id")
        written, kick = parse_bj(doc.get("written_at") or ""), parse_bj(doc.get("kickoff") or "")
        if not (isinstance(fwd, dict) and mid and written and kick) or not written < kick:
            continue
        at = written.isoformat()
        if mid not in got or got[mid][0] < at:
            got[mid] = (at, {k: fwd.get(k) for k in FORWARD})
    return {mid: val for mid, (_, val) in got.items()}


def load_views(samples: Path = SAMPLES, scores: Path = SCORES, *, data_dir: Path | None = None
               ) -> tuple[list[MatchView], dict[str, MatchView]]:
    """样本表 → 视图（按 主、客、开球日 去重〔`entities.pair_key`〕，留信息最全的一行）
    + match_id → 视图 索引。
    重复挂牌的影子行（同一场提前几天上板）指向同一个视图。给了 `data_dir` 就把侧车里记下的
    只能往后攒的信号（`forward_from_sidecars`）并进视图的 `extra`。"""
    from nutmeg.decision.entities import load_team_alias_table, pair_key

    table = load_team_alias_table()
    sc = read_json(scores, {}) or {}
    fwd = forward_from_sidecars(data_dir)
    groups: dict[tuple, list[tuple[dict, MatchView]]] = {}
    with open(samples, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            v = view_from_sample(row, sc)
            if v is None:
                continue
            named = row.get("home") and row.get("away")
            key = (pair_key(row["home"], row["away"], v.day, table) if named
                   else (row["key"],))
            groups.setdefault(key, []).append((row, v))
    views, index = [], {}
    for members in groups.values():
        keep = max((v for _, v in members), key=_richness)
        extra = next((fwd[r["match_id"]] for r, _ in members if r.get("match_id") in fwd), None)
        if extra is not None:
            keep = dataclasses.replace(keep, extra=extra)
        views.append(keep)
        for row, _ in members:
            if row.get("match_id"):
                index[row["match_id"]] = keep
    views.sort(key=lambda v: (v.day or "", v.key))
    return views, index


def model_dir_for(data_dir: Path, cutoff: str) -> Path:
    return Path(data_dir) / "models" / f"{MODEL_PREFIX}{cutoff}"


def fit_and_save(data_dir: Path, *, cutoff: str, samples: Path = SAMPLES,
                 scores: Path = SCORES, boot: int = 300) -> Path:
    """截止日之前拟合，写 `models/s1-situ-<cutoff>/model.json`；目录已存在就拒绝（不覆盖）。
    样本表最晚的赛果早于截止日 STALE_DAYS 天以上就拒绝：先重建样本表（月初定时作业的第二段）。"""
    out = model_dir_for(data_dir, cutoff)
    if out.exists():
        raise FileExistsError(f"{out} 已存在（模型目录只新增不改）")
    views, _ = load_views(samples, scores, data_dir=data_dir)
    last = max((v.day for v in views if v.face is not None and v.day), default="")
    floor = (date.fromisoformat(cutoff) - timedelta(days=STALE_DAYS)).isoformat()
    if last < floor:
        raise ValueError(f"样本表最晚赛果 {last or '无'}，"
                         f"早于截止日 {cutoff} 超过 {STALE_DAYS} 天："
                         "先重建样本表（experiments/decision_samples_build.py）")
    model = fit(views, cutoff=cutoff, fingerprint=fingerprint(samples), boot=boot)
    model["built_at"] = datetime.now(BJ).isoformat(timespec="seconds")
    model["samples"] = str(samples)
    out.mkdir(parents=True)
    write_text_atomic(out / "model.json", json.dumps(model, ensure_ascii=False, indent=1))
    return out


def latest_model(data_dir: Path, day: str) -> Path | None:
    """截止日 ≤ day 的最新模型目录。"""
    base = Path(data_dir) / "models"
    got = sorted(p for p in base.glob(f"{MODEL_PREFIX}*")
                 if (p / "model.json").exists() and p.name[len(MODEL_PREFIX):] <= day)
    return got[-1] if got else None


def live_context(research_path: Path, data_dir: Path) -> dict:
    """一份当天研究的开球、赛事、损耗台账行与 match_id。"""
    path = Path(research_path)
    zm = _ZUCAI.search(path.name)
    if zm and path.parent.name == "zucai":
        issue, n = zm["issue"], str(int(zm["n"]))
        zdir = path.parent
        iss = read_json(zdir / f"{issue}-issue.json", {}) or {}
        match = next((m for m in iss.get("matches") or [] if str(m.get("match_no")) == n), {})
        load = ((read_json(zdir / f"{issue}-team-load.json", {}) or {}).get("rows") or {}).get(n)
        sid = (read_json(zdir / f"{issue}-store-ids.json", {}) or {}).get(n) or {}
        return {"key": f"{issue}-{n}", "kickoff": match.get("kickoff_bj"),
                "competition": match.get("competition"), "load_row": load,
                "match_id": sid.get("match_id")}
    jm = _JCZQ.search(path.name)
    code = jm["code"] if jm else path.stem
    day_dir = path.parent
    leg = ((read_json(day_dir / "jczq-legs-base.json", {}) or {}).get("legs") or {}).get(code) or {}
    load = ((read_json(day_dir / "team-load.json", {}) or {}).get("rows") or {}).get(code)
    return {"key": f"{day_dir.name}|{code}", "kickoff": leg.get("kickoff_bj"),
            "competition": leg.get("competition"), "load_row": load,
            "match_id": leg.get("match_id")}


def _without_bulk_research(notes: list) -> list:
    """当成单队联网研究没写过：去掉它的笔记，也去掉它给旧笔记盖的取代标记——不然它取代掉的
    每场研究伤停就从「有时效笔记」变成「没有」，信号反向失真。板面外比赛的赛后记录
    （2026-12-24 起每队每场都有）同理去掉，和以前攒的可比。"""
    from nutmeg.decision.team_profile_research import SOURCE_PREFIX

    bulk = {n.get("key") for n in notes
            if isinstance(n, dict) and (str(n.get("source") or "").startswith(SOURCE_PREFIX)
                                        or (n.get("facts") or {}).get("offboard"))}
    return [{k: v for k, v in n.items() if k != "superseded_by"}
            if (n.get("superseded_by") or {}).get("key") in bulk else n
            for n in notes if isinstance(n, dict) and n.get("key") not in bulk]


def forward_signals(data_dir: Path, load_row: dict | None, fav_side: str | None,
                    day: str | None, *, store=None) -> dict:
    """只能往后攒的两条信号（打分当天读画像）：热门有没有开着的赛后观察项、热门画像有没有当前
    有效的时效笔记。热门的 team_id 取损耗台账行的 `<side>_key`；读不到 store、实体或日期 →
    两条都是 None。"""
    out = dict.fromkeys(FORWARD)
    team_id = (load_row or {}).get(f"{fav_side}_key") if fav_side else None
    if not team_id or not day:
        return out
    try:
        from nutmeg.decision.ontology import Team
        from nutmeg.decision.profile_notes import assess_notes
        from nutmeg.decision.store import DecisionStore

        store = store or DecisionStore(Path(data_dir) / "jczq" / "decision")
        team = store.get(Team, team_id)
    except Exception:          # noqa: BLE001  store 缺、实体不在：只记缺，不拦局面卡
        return out
    if team is None:
        return out
    rows = assess_notes(_without_bulk_research(getattr(team, "profile_notes", None) or []),
                        date.fromisoformat(day[:10]))
    out["fav_obs_open"] = any(r.family == "observation" and r.current for r in rows)
    # 本季近况数字、比赛形状、单队联网研究是批量写的，几乎每队都有：算进来这条信号就恒为假，
    # 和以前攒的不可比
    out["fav_profile_stale"] = not any(
        r.timely and r.current and r.family not in ("form_facts", "match_shape") for r in rows)
    return out


def _model_gate(model: dict) -> str:
    """模型文件拟合时用的门：12-15 之前写的模型没记，按当时的「一倍标准误」。"""
    gates = {m.get("gate") for m in (model.get("targets") or {}).values() if isinstance(m, dict)}
    gates.discard(None)
    return gates.pop() if len(gates) == 1 else GATE_BEFORE


def build_card(research_path: Path, *, data_dir: Path, model_dir: Path | None, now: str,
               ext_model_dir: Path | None = None, forward: bool = True) -> dict:
    """一份研究 → 局面卡（不写盘；`score_research` 写侧车，分析包页在没有侧车时现算）。
    没有价只写局面缺失；没有模型只写局面。`forward=False` 时不读画像（两条往后攒的信号记缺）。"""
    path = Path(research_path)
    research = read_json(path, {}) or {}
    fair, src = card_fair(research, path)
    ctx = live_context(path, data_dir)
    v = view_from_live(key=ctx["key"], kickoff=ctx["kickoff"], fair=fair,
                       price_src=src or "none", competition=ctx["competition"],
                       research_raw=research, load_row=ctx["load_row"],
                       match_id=ctx["match_id"])
    doc = {"version": MODEL_VERSION, "view_version": VIEW_VERSION, "shadow": True,
           "research": path.name, "research_captured_at": research.get("captured_at"),
           "written_at": now, "key": ctx["key"], "match_id": ctx["match_id"],
           "kickoff": v.kickoff if v else ctx["kickoff"], "competition": ctx["competition"],
           "competition_kind": competition_kind(ctx["competition"]), "price_src": src,
           "fair": None, "fair_c": None, "fav": None, "situations": None, "on": [],
           "model": None, "predictions": None}
    if v is None:
        doc["skipped"] = "no_price"
        return doc
    if forward:
        extra = forward_signals(data_dir, ctx["load_row"], v.fav_side, now[:10])
        v = dataclasses.replace(v, extra=extra)
        doc["forward"] = extra
    doc.update(fair=v.fair, fair_c={k: round(x, 4) for k, x in v.fair_c.items()}, fav=v.fav)
    if model_dir is not None:
        model = read_json(Path(model_dir) / "model.json", {}) or {}
        pred = predict(model, v)
        doc.update(situations=pred["situations"], on=pred["on"],
                   predictions=pred["predictions"],
                   model={"dir": Path(model_dir).name, "cutoff": model.get("cutoff"),
                          "fingerprint": model.get("fingerprint"),
                          "view_version": model.get("view_version"),
                          "n_train": model.get("n_train"), "gate": GATE,
                          "gate_fit": _model_gate(model)})
    else:
        from nutmeg.decision.s1_situations import situations
        s = situations(v)
        doc.update(situations=s, on=[k for k, on in s.items() if on])
    # 亮着的分队标记说的是哪一队、依据哪一句（2026-12-22，只展示，不进打分与训练）
    from nutmeg.decision.situ_basis import basis_of
    doc["tag_basis"] = basis_of(v, research, doc["situations"])
    # 卡上显示哪几条（2026-12-24 收紧后的条件；`situations` / `on` 仍是 v4 旧条件，训练只读它们）
    from nutmeg.decision.situ_show import show
    doc["show"] = show(v, research, doc["situations"])
    if ext_model_dir is not None:
        from nutmeg.decision import s1_calib_ext as sx

        ext = read_json(Path(ext_model_dir) / "model.json", {}) or {}
        doc.update(predictions_ext=sx.predict(ext, v),
                   model_ext={"dir": Path(ext_model_dir).name, "cutoff": ext.get("cutoff"),
                              "version": ext.get("version")})
    return doc


def score_research(research_path: Path, *, data_dir: Path, model_dir: Path | None,
                   now: str, ext_model_dir: Path | None = None, library=None) -> dict:
    """一份研究 → 局面卡侧车 `situ-*.json`（影子）。没有价只写局面缺失；没有模型只写局面。
    `ext_model_dir`（2026-12-03）：外部场版校准器的模型目录，给了就在卡上并排多放一栏
    `predictions_ext`。2026-12-15 起多记一栏 `forward`（只能往后攒的信号，训练时从这里取）。

    2026-12-15（每期自检）三条：
    - **开球后不写**：`now` ≥ 开球就不动盘上那张（返回 `skipped="after_kickoff"`）——留在盘上的
      就是开球前最后一版，训练与每期对照只认它；
    - **换下来的旧版留痕**：覆盖前把旧卡整份追加进同目录 `situ-log.jsonl`（只增不改）；
    - 给了样本库（`library`）就把「最像的 k 场」当时的结果一并记进 `near`（开球前留存，
      赛后对照不用事后重算）。"""
    from nutmeg.decision.bj_time import parse_bj

    doc = build_card(research_path, data_dir=data_dir, model_dir=model_dir, now=now,
                     ext_model_dir=ext_model_dir)
    kick, at = parse_bj(doc.get("kickoff")), parse_bj(now)
    if kick is not None and at is not None and at >= kick:
        return {**doc, "skipped": "after_kickoff"}
    if library is not None and doc.get("situations") is not None:
        from nutmeg.decision import packet_situ
        from nutmeg.decision import s1_library as sl

        q = packet_situ.case_from_card(doc, key=str(doc.get("match_id") or doc.get("key")))
        if q is not None:
            near = sl.nearest(q, [c for c in library if c.day < q.day])
            doc["near"] = {**near, "k_target": sl.K, "library_n": len(library)}
    target = situ_path(Path(research_path))
    old = read_json(target, None)
    if isinstance(old, dict):
        log = target.parent / SITU_LOG
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"replaced_at": now, "file": target.name, "doc": old},
                                ensure_ascii=False) + "\n")
    write_text_atomic(target, json.dumps(doc, ensure_ascii=False, indent=1))
    return doc


def oos_month(views: list[MatchView], month: str) -> dict:
    """用月初之前的行拟合、给本月打分：逐目标报折外（样本外）对市场、对只拟合常数的差与日簇区间。"""
    start = f"{month}-01"
    out = {}
    for t in TARGETS:
        train = training_rows(views, t, cutoff=start)
        test = training_rows(views, t, month=month)
        if len(train) < MIN_ROWS or not test:
            out[t.id] = {"name": t.name, "n": len(test), "n_train": len(train),
                         "skipped": "样本不足"}
            continue
        res = fit_arrays(design([v for v, _ in train]), [x for _, x in train],
                         [v.day for v, _ in train], FEATURES, boot=0)
        beta = np.array([res["beta"][f] for f in FEATURES])   # market 模式下全是 0
        r = np.array([x for _, x in test])
        days = [v.day for v, _ in test]
        p = res["b0"] + design([v for v, _ in test]) @ beta
        p0 = res["b0_fit"] if res["mode"] != "market" else res["mean_resid"]
        d_mkt = (r - p) ** 2 - r ** 2
        d_int = (r - p) ** 2 - (r - p0) ** 2
        out[t.id] = {"name": t.name, "kind": t.kind, "n": len(test), "n_train": len(train),
                     "lam": res["lam"], "mode": res["mode"], "mean_resid": float(r.mean()),
                     "pred_mean": float(p.mean()),
                     "vs_market": rel_delta(d_mkt, r ** 2, days),
                     "vs_intercept": rel_delta(d_int, (r - p0) ** 2, days)}
    return out


def _sidecars(data_dir: Path) -> list[Path]:
    root = Path(data_dir)
    return (sorted((root / "jczq" / "daily").glob("*/situ-*.json"))
            + sorted((root / "zucai").glob("*-situ-m*.json")))


def grade_sidecars(data_dir: Path, month: str, index: dict[str, MatchView]) -> dict:
    """结账：本月开球的侧车，预期盘口走向 vs 实际（样本表终盘价 − 侧车记下的读判时价）。"""
    rows, unmatched, seen = {"clv_fav": [], "clv_draw": []}, 0, 0
    for p in _sidecars(data_dir):
        doc = read_json(p, {}) or {}
        if not str(doc.get("kickoff") or "").startswith(month) or not doc.get("predictions"):
            continue
        seen += 1
        v = index.get(doc.get("match_id") or "")
        if v is None or v.closing is None or not doc.get("fair"):
            unmatched += 1
            continue
        for tid, face in (("clv_fav", doc["fav"]), ("clv_draw", "1")):
            pred = (doc["predictions"].get(tid) or {}).get("adj")
            if pred is not None:
                rows[tid].append((str(doc["kickoff"])[:10], pred,
                                  v.closing[face] - doc["fair"][face], doc.get("price_src")))
    out = {"sidecars": seen, "unmatched": unmatched}
    for tid, got in rows.items():
        if len(got) < 2:
            out[tid] = {"n": len(got)}
            continue
        days = [d for d, *_ in got]
        pred = np.array([x for _, x, _, _ in got])
        real = np.array([y for _, _, y, _ in got])
        d = (real - pred) ** 2 - real ** 2
        groups = {}
        for lab, mask in (("预期降", pred <= -SIGN_PP), ("预期平", np.abs(pred) < SIGN_PP),
                          ("预期升", pred >= SIGN_PP)):
            groups[lab] = {"n": int(mask.sum()),
                           "mean_real": float(real[mask].mean()) if mask.any() else None}
        corr = float(np.corrcoef(pred, real)[0, 1]) if pred.std() > 0 and real.std() > 0 else None
        out[tid] = {"n": len(got), "corr": corr, "groups": groups,
                    "vs_zero": rel_delta(d, real ** 2, days),
                    "price_src": sorted({s for *_, s in got if s})}
    return out


def grade_ext(data_dir: Path, month: str, index: dict[str, MatchView]) -> dict:
    """并排结账（2026-12-03）：本月开球、两栏都有的侧车，在热门胜与平局上比现役版与外部场版
    各自对赛果的均方误差。两栏用的是同一个基线（修正去水）。"""
    rows: dict[str, list] = {"fav_win": [], "draw": []}
    for p in _sidecars(data_dir):
        doc = read_json(p, {}) or {}
        if (not str(doc.get("kickoff") or "").startswith(month) or not doc.get("predictions")
                or not doc.get("predictions_ext")):
            continue
        v = index.get(doc.get("match_id") or "")
        if v is None or v.face is None:
            continue
        for tid, face in (("fav_win", doc["fav"]), ("draw", "1")):
            live, ext = doc["predictions"].get(tid) or {}, doc["predictions_ext"].get(tid) or {}
            if None in (live.get("p"), ext.get("p"), live.get("base")):
                continue
            y = float(v.face == face)
            rows[tid].append((str(doc["kickoff"])[:10], (y - live["base"]) ** 2,
                              (y - live["p"]) ** 2, (y - ext["p"]) ** 2))
    out = {}
    for tid, got in rows.items():
        if len(got) < 2:
            out[tid] = {"n": len(got)}
            continue
        days = [d for d, *_ in got]
        base, live, ext = (np.array([g[i] for g in got]) for i in (1, 2, 3))
        out[tid] = {"n": len(got),
                    "live_vs_market": rel_delta(live - base, base, days),
                    "ext_vs_market": rel_delta(ext - base, base, days),
                    "ext_vs_live": rel_delta(ext - live, live, days)}
    return out


def _rel(d: dict) -> str:
    return f"{d['rel_pct']:+.2f}% [{d['rel_ci'][0]:+.2f}, {d['rel_ci'][1]:+.2f}]"


def render_report(month: str, oos: dict, grade: dict) -> str:
    lines = [f"# 系统一工作版 月度读数 {month}", "",
             "## 样本外（用月初之前拟合，给本月打分）", "",
             "差＝修正后的均方误差相对对照的变化（%，负＝更准）；区间按比赛日整簇自助。", "",
             "| 目标 | n | 训练 n | 模式 | λ | 对市场 | 对只拟合常数 |",
             "|---|---|---|---|---|---|---|"]
    for t in TARGETS:
        r = oos.get(t.id) or {}
        if "vs_market" not in r:
            lines.append(f"| {t.name} | {r.get('n', 0)} | {r.get('n_train', 0)} | — | — | "
                         f"{r.get('skipped', '—')} | — |")
            continue
        m, i = r["vs_market"], r["vs_intercept"]
        lines.append(f"| {t.name} | {r['n']} | {r['n_train']} | {MODE[r['mode']]} | "
                     f"{r['lam']:g} | "
                     f"{_rel(m)} | {_rel(i)} |")
    lines += ["", "## 侧车结账（预期盘口走向 vs 实际）", "",
              f"本月开球的侧车 {grade.get('sidecars', 0)} 份，"
              f"对不上终盘价 {grade.get('unmatched', 0)} 份。", ""]
    for tid in ("clv_fav", "clv_draw"):
        g = grade.get(tid) or {}
        if "vs_zero" not in g:
            lines.append(f"- {tid}：n={g.get('n', 0)}，不够结账")
            continue
        grp = "；".join(f"{k} n={v['n']} 实际均值 "
                       + ("—" if v["mean_real"] is None else f"{v['mean_real'] * 100:+.2f}pp")
                       for k, v in g["groups"].items())
        corr = "—" if g["corr"] is None else round(g["corr"], 3)
        lines.append(f"- {tid}：n={g['n']}，相关 {corr}，"
                     f"对预测 0 {_rel(g['vs_zero'])}；{grp}")
    ext = grade.get("ext") or {}
    if any("ext_vs_live" in (ext.get(tid) or {}) for tid in ("fav_win", "draw")):
        lines += ["", "## 外部场版并排（影子卡，对赛果）", "",
                  "同一批卡、同一个基线：差＝均方误差相对对照的变化（%，负＝更准）。", "",
                  "| 目标 | n | 现役版对市场 | 外部场版对市场 | 外部场版对现役版 |",
                  "|---|---|---|---|---|"]
        names = {t.id: t.name for t in TARGETS}
        for tid in ("fav_win", "draw"):
            g = ext.get(tid) or {}
            if "ext_vs_live" not in g:
                lines.append(f"| {names[tid]} | {g.get('n', 0)} | — | — | — |")
                continue
            lines.append(f"| {names[tid]} | {g['n']} | {_rel(g['live_vs_market'])} | "
                         f"{_rel(g['ext_vs_market'])} | {_rel(g['ext_vs_live'])} |")
    return "\n".join(lines) + "\n"


def monthly(data_dir: Path, *, month: str, samples: Path = SAMPLES, scores: Path = SCORES,
            boot: int = 300) -> dict:
    """月报：样本外读数 + 侧车结账 + 风格台账，写 `s1/monthly/<月>/`。"""
    views, index = load_views(samples, scores)
    oos = oos_month(views, month)
    grade = grade_sidecars(data_dir, month, index)
    grade["ext"] = grade_ext(data_dir, month, index)
    style_rows = [r for r in s1_style.ledger(views) if r["month"] == month]
    out = Path(data_dir) / "s1" / "monthly" / month
    report = {"month": month, "built_at": datetime.now(BJ).isoformat(timespec="seconds"),
              "samples": str(samples), "fingerprint": fingerprint(samples),
              "oos": oos, "grade": grade, "situation_names": NAMES}
    write_text_atomic(out / "report.json", json.dumps(report, ensure_ascii=False, indent=1))
    write_text_atomic(out / "report.md", render_report(month, oos, grade))
    write_text_atomic(out / "style.json", json.dumps(style_rows, ensure_ascii=False, indent=1))
    write_text_atomic(out / "style.md", f"# 风格台账 {month}\n\n" + s1_style.render(style_rows))
    return {"dir": str(out), "oos": oos, "grade": grade, "style_rows": len(style_rows)}
