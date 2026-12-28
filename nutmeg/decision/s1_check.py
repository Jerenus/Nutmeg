"""系统一每期自检、开球前补齐、每期对照记录（2026-12-15 Jun：「我需要他每一期都能正确地工作，这样我们才能
持续观察，在后续的迭代中让他越工作越好，越像一个人的第一感觉。」）

三件事，都是影子：只展示、不拦票、不进 belief、不改档位 / 许可 / 否决项 / 默认动作。

- **自检**（`check_issue` / `check_day`，命令 `research s1-check`）：逐场看类型卡、局面卡（开球前写的？
  当时该用的最新模型？标签版本与启用门是不是写卡那一刻的现行版？）、两条往后攒的信号有没有记进去、分析包里
  那一格画不画得出、最像的 k 场够不够。汇总一行「系统一本期 N/14 场正常」，缺的逐场列原因。
  「正常」按写卡那一刻的规矩判（旧期不因后来改版算错）；另报一栏「现行口径 b/14」。
- **开球前补齐**（`refresh`）：在每 15 分钟的 `zucai-lineup-watch` 末尾跑（不新增作业）。今天、昨天的竞彩
  研究与近几天截止的足彩期里，还没开球的场：没卡、研究改过版、标签版本或启用门不是现行、模型不是最新、
  缺往后攒的信号——就重出（零模型，不联网）；类型卡缺或落后于研究也补。开球之后一律不写
  （`s1_monthly.score_research` 守住），被换下来的旧版整份记进同目录 `situ-log.jsonl`（只增）。
  所以每场留在盘上的那一张就是「开球前的最后一版」，训练只认它。
- **每期对照记录**（`write_issue_record`，挂在每日结算的赛后画像之后）：官方彩果出了的期，落
  `s1/issues/<期>.{json,md}`（已存在就不写，只增不改），再重算滚动汇总 `s1/issues/rolling.{json,md}`。
  读数口径 `READINGS_VERSION="r1"` 写死在这里，改口径另立版本，旧记录不重算。
"""
# ruff: noqa: E501  （报告文本一行一句）
from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.decision.bj_time import BJ, parse_bj
from nutmeg.decision.files import read_json, write_text_atomic

# ---------------- 口径的历史（判「写卡那一刻的现行版」用；时刻取合入 main 的提交时刻）----------------

VIEW_HISTORY = (("v1", "2026-12-01T00:00:00+08:00"),       # 工作版首版
                ("v2", "2026-12-15T11:15:54+08:00"),       # e3506814：+8 条（含两条往后攒的）
                ("v3", "2026-12-15T12:21:02+08:00"),       # 0ef2f6f9：疲劳两条改三态（缺记缺）
                ("v4", "2026-12-21T17:30:00+08:00"))       # 赛事类型认法修正（合入 main 的时刻）
GATE_HISTORY = (("se1", "2026-12-01T00:00:00+08:00"),      # 均值 < −一倍标准误
                ("ci95", "2026-12-15T11:30:57+08:00"))     # 69a91c42：95% 区间上界 < 0（Jun「收紧门槛」）
FORWARD_FROM = "v2"          # 两条往后攒的信号从这个标签版本起才有

READINGS_VERSION = "r1"      # 每期对照记录的读数口径（2026-12-15 写定，改了另立版本）
RECORD_FROM = "26180"        # 对照记录从这一期起（基线：26180–26184 是改版前的卡，照实记）
BOOT = 1000                  # 滚动汇总的按期整簇自助次数（固定种子）
MIN_ISSUES_FOR_CI = 3        # 少于这么多期不出区间

OK, BAD, NA, WARN_MARK = "✓", "✗", "–", "⚠"


def in_force(history: tuple[tuple[str, str], ...], at: str | None) -> str | None:
    """写卡那一刻的现行版本；早于第一版或时刻不明 → None。"""
    t = parse_bj(at)
    if t is None:
        return None
    got = None
    for version, since in history:
        if parse_bj(since) <= t:
            got = version
    return got


def model_at(data_dir: Path, at: str | None) -> Path | None:
    """写卡那一刻「该用的最新模型」：截止日 ≤ 那天、且那一刻已经拟合出来（`built_at` ≤ 那一刻）的最新一份。"""
    from nutmeg.decision.s1_monthly import MODEL_PREFIX

    t = parse_bj(at)
    if t is None:
        return None
    day = t.astimezone(BJ).date().isoformat()
    best = None
    for p in sorted((Path(data_dir) / "models").glob(f"{MODEL_PREFIX}*")):
        doc = read_json(p / "model.json", None)
        if not isinstance(doc, dict) or p.name[len(MODEL_PREFIX):] > day:
            continue
        built = parse_bj(doc.get("built_at"))
        if built is not None and built > t:
            continue
        best = p
    return best


# ---------------- 一期 / 一天有哪些场 ----------------

@dataclass
class Slot:
    no: str                  # 足彩场号或竞彩场次
    name: str
    kickoff: str | None
    research: Path | None


def issue_slots(data_dir: Path, issue: str) -> tuple[list[Slot], dict]:
    from nutmeg.decision.fact_check import issue_research_by_no

    doc = read_json(Path(data_dir) / "zucai" / f"{issue}-issue.json", {}) or {}
    found = issue_research_by_no(Path(data_dir), issue, doc)
    out = []
    for m in doc.get("matches") or []:
        no = str(m.get("match_no"))
        name = f"{m.get('home') or m.get('home_team') or ''}-{m.get('away') or m.get('away_team') or ''}".strip("-")
        out.append(Slot(no=no, name=name, kickoff=m.get("kickoff_bj"),
                        research=found.get(int(no)) if no.isdigit() else None))
    return out, doc


def day_slots(data_dir: Path, day: str) -> list[Slot]:
    from nutmeg.decision.rubric_reader import research_files

    legs = (read_json(Path(data_dir) / "jczq" / "daily" / day / "jczq-legs-base.json", {}) or {}).get("legs") or {}
    out = []
    for path in research_files(Path(data_dir), day=day):
        code = path.stem[len("research-"):]
        leg = legs.get(code) or {}
        out.append(Slot(no=code, name=str(leg.get("name") or leg.get("match") or ""),
                        kickoff=leg.get("kickoff_bj"), research=path))
    return out


# ---------------- 逐场自检 ----------------

@dataclass
class SlotCheck:
    no: str
    name: str
    kickoff: str | None
    items: list[tuple[str, str, str]] = field(default_factory=list)   # (项, 标记, 原因)
    pre: bool = False          # 开球前有局面卡
    current: bool = False      # 卡是现行口径（标签版本 + 启用门）
    near_k: int | None = None
    situations: dict | None = None      # 局面卡上的标签（有 / 没有 / 缺）

    @property
    def ok(self) -> bool:
        return all(mark != BAD for _, mark, _ in self.items)

    @property
    def reasons(self) -> list[str]:
        return [f"{item}：{why}" for item, mark, why in self.items if mark == BAD]

    def as_dict(self) -> dict:
        return {"no": self.no, "name": self.name, "kickoff": self.kickoff, "ok": self.ok,
                "pre_kickoff_card": self.pre, "current": self.current, "near_k": self.near_k,
                "items": [{"item": i, "mark": m, "why": w} for i, m, w in self.items]}


def _captured(path: Path | None) -> str | None:
    doc = read_json(path, None) if path is not None else None
    return doc.get("captured_at") if isinstance(doc, dict) else None


def check_slot(data_dir: Path, slot: Slot, *, now: datetime, deadline_day: str | None,
               library=None) -> SlotCheck:
    from nutmeg.decision import packet_situ
    from nutmeg.decision.research_supplement import card_path, situ_path
    from nutmeg.decision.s1_calib import GATE
    from nutmeg.decision.s1_library import K
    from nutmeg.decision.s1_situations import VIEW_VERSION

    out = SlotCheck(no=slot.no, name=slot.name, kickoff=slot.kickoff)
    add = out.items.append
    if slot.research is None or not slot.research.exists():
        add(("研究", BAD, "没有研究文件（本期文件与竞彩对号都没找到）"))
        return out
    add(("研究", OK, f"{slot.research.parent.name}/{slot.research.name}"))
    captured = _captured(slot.research)
    kick = parse_bj(slot.kickoff)
    started = kick is not None and now >= kick

    card = read_json(card_path(slot.research), None)
    if not isinstance(card, dict):
        add(("类型卡", BAD, "没有 s1- 类型卡"))
    elif card.get("research_captured_at") != captured:
        add(("类型卡", BAD, "类型卡是旧研究的（研究改过版后没重出）"))
    else:
        add(("类型卡", OK, ""))

    side = read_json(situ_path(slot.research), None)
    if not isinstance(side, dict):
        add(("局面卡", BAD, "没有局面卡" + ("（已开球，补不了）" if started else "")))
    else:
        got = side.get("situations")
        out.situations = got if isinstance(got, dict) else None
        written = side.get("written_at")
        wt = parse_bj(written)
        if kick is None or wt is None:
            add(("开球前", BAD, f"时刻不明（写卡 {written}，开球 {slot.kickoff}）"))
        elif wt >= kick:
            add(("开球前", BAD, f"写于开球后（{written[:16]}，开球 {slot.kickoff}）"))
        else:
            out.pre = True
            add(("开球前", OK, f"写于 {written[:16]}"))
        if side.get("research_captured_at") != captured:
            add(("同一份研究", BAD, "局面卡是旧研究的（研究改过版后没重出）"))
        model = (side.get("model") or {}).get("dir")
        want = model_at(data_dir, written)
        if side.get("skipped"):
            add(("模型", BAD, f"没有价，只记了局面缺失（{side['skipped']}）"))
        elif want is None:
            add(("模型", NA, "写卡时还没有模型"))
        elif model != want.name:
            add(("模型", BAD, f"用的是 {model or '无'}，当时该用 {want.name}"))
        else:
            add(("模型", OK, model))
        vv = side.get("view_version")
        vv_then = in_force(VIEW_HISTORY, written)
        gate = (side.get("model") or {}).get("gate") or ("se1" if model else None)
        gate_then = in_force(GATE_HISTORY, written)
        if vv != vv_then and vv != VIEW_VERSION:
            add(("标签版本", BAD, f"{vv}，写卡时现行 {vv_then}"))
        else:
            add(("标签版本", OK, vv + ("" if vv == VIEW_VERSION else f"（当时现行；现行 {VIEW_VERSION}）")))
        if model and gate != gate_then and gate != GATE:
            add(("启用门", BAD, f"{gate}，写卡时现行 {gate_then}"))
        elif model:
            add(("启用门", OK, gate + ("" if gate == GATE else f"（当时现行；现行 {GATE}）")))
        out.current = vv == VIEW_VERSION and (gate == GATE or not model)
        if vv_then is not None and vv_then < FORWARD_FROM:
            add(("往后攒的信号", NA, f"{vv_then} 没有这两条"))
        elif side.get("skipped"):
            add(("往后攒的信号", NA, "没有价，没算"))
        elif not isinstance(side.get("forward"), dict):
            add(("往后攒的信号", BAD, "开球前没记观察项 / 画像时效"))
        else:
            fw = side["forward"]
            miss = [k for k, x in fw.items() if x is None]
            add(("往后攒的信号", OK, "已记" + (f"（{'、'.join(miss)} 记缺：读不到画像）" if miss else "")))
    try:
        entry = packet_situ.load(data_dir, {slot.no: {"path": slot.research}}, deadline_day or "",
                                 library=library).get(slot.no)
    except Exception as exc:  # noqa: BLE001 — 自检不抛
        entry, why = None, repr(exc)[:120]
    else:
        why = "没有价或没有研究，画不出"
    if not entry:
        add(("分析包那一格", BAD, why))
    else:
        add(("分析包那一格", OK, entry["card"].get("_source", "")))
        near = entry.get("near")
        out.near_k = near["k"] if near else 0
        if near is None:
            add(("最像的 k 场", WARN_MARK, "样本表不在，没算"))
        elif near["k"] < K:
            add(("最像的 k 场", WARN_MARK, f"只有 {near['k']} 场（同档候选 {near['pool']}）"))
        else:
            add(("最像的 k 场", OK, f"{near['k']} 场"))
    return out


def load_library(data_dir: Path, samples: Path | None, scores: Path | None):
    from nutmeg.decision import packet_situ
    from nutmeg.decision import s1_library as sl
    from nutmeg.decision import s1_monthly as sm

    samples = Path(samples or packet_situ.SAMPLES)
    scores = Path(scores or packet_situ.SCORES)
    if not samples.exists():
        return None
    return sl.build(samples, scores if scores.exists() else None, data_dir=Path(data_dir),
                    forward=sm.forward_from_sidecars(Path(data_dir)))


def all_missing(checks: list[SlotCheck]) -> list[str]:
    """整条信号全缺：每张局面卡上都是「缺」（None）的标签名。至少两张卡才说（一张看不出）。"""
    from nutmeg.decision.s1_situations import SITUATIONS

    cards = [c.situations for c in checks if c.situations]
    if len(cards) < 2:
        return []
    return [s.name for s in SITUATIONS if all(x.get(s.id) is None for x in cards)]


def _summary(checks: list[SlotCheck], total: int, label: str) -> dict:
    ok = sum(c.ok for c in checks)
    pre = sum(c.pre for c in checks)
    cur = sum(c.current for c in checks)
    line = (f"系统一{label} {ok}/{total} 场正常（开球前有局面卡 {pre}/{total}，现行口径 {cur}/{total}）")
    bad = [f"{c.no}{(' ' + c.name) if c.name else ''}：{'；'.join(c.reasons)}" for c in checks if not c.ok]
    return {"ok": ok, "total": total, "pre_kickoff": pre, "current": cur, "line": line,
            "all_missing": all_missing(checks), "missing": bad, "matches": [c.as_dict() for c in checks]}


def check_issue(data_dir: Path | str, issue: str, *, now: datetime | None = None,
                samples: Path | None = None, scores: Path | None = None, library=None) -> dict:
    """一期 14 场的自检。只读。"""
    data_dir = Path(data_dir)
    now = now or datetime.now(BJ)
    slots, doc = issue_slots(data_dir, issue)
    if library is None:
        library = load_library(data_dir, samples, scores)
    deadline = str(doc.get("sale_deadline") or "")[:10] or None
    if not slots:
        return {"issue": issue, "checked_at": now.isoformat(timespec="seconds"), "ok": 0, "total": 0,
                "pre_kickoff": 0, "current": 0, "all_missing": [], "missing": [], "matches": [],
                "line": f"系统一本期：没有 {issue}-issue.json，没法自检"}
    checks = [check_slot(data_dir, s, now=now, deadline_day=deadline, library=library) for s in slots]
    return {"issue": issue, "checked_at": now.isoformat(timespec="seconds"),
            **_summary(checks, len(slots), "本期")}


def check_day(data_dir: Path | str, day: str, *, now: datetime | None = None,
              samples: Path | None = None, scores: Path | None = None, library=None) -> dict:
    """一个竞彩日（有研究的场）的自检。只读。"""
    data_dir = Path(data_dir)
    now = now or datetime.now(BJ)
    slots = day_slots(data_dir, day)
    if library is None:
        library = load_library(data_dir, samples, scores)
    checks = [check_slot(data_dir, s, now=now, deadline_day=day, library=library) for s in slots]
    return {"day": day, "checked_at": now.isoformat(timespec="seconds"),
            **_summary(checks, len(slots), "当天")}


def all_missing_line(rep: dict) -> list[str]:
    """「整条信号全缺」一行；没有就空。只提醒，不算哪一场不正常。"""
    names = rep.get("all_missing") or []
    return [f"⚠ 整条信号全缺（每一场都是缺，多半是数据来源断了）：{'、'.join(names)}"] if names else []


def render_check(rep: dict) -> str:
    lines = [rep["line"], *all_missing_line(rep)]
    for m in rep["matches"]:
        mark = OK if m["ok"] else BAD
        bits = "；".join(f"{i['item']}{i['mark']}" + (f"（{i['why']}）" if i["mark"] in (BAD, WARN_MARK) else "")
                         for i in m["items"])
        lines.append(f"  {mark} {m['no']} {m['name']}｜{bits}")
    return "\n".join(lines)


# ---------------- 开球前补齐（每 15 分钟的巡检末尾）----------------

ISSUE_WINDOW_DAYS = 3        # 截止日在今天前后几天内的期都看（没开球的场才会动）


def _needs(data_dir: Path, research: Path, *, model: Path | None) -> str | None:
    """这份研究的局面卡要不要重出；要就返回原因。"""
    from nutmeg.decision.research_supplement import situ_path
    from nutmeg.decision.s1_calib import GATE
    from nutmeg.decision.s1_situations import VIEW_VERSION

    side = read_json(situ_path(research), None)
    if not isinstance(side, dict):
        return "没有局面卡"
    if side.get("research_captured_at") != _captured(research):
        return "研究改过版"
    if side.get("view_version") != VIEW_VERSION:
        return f"标签 {side.get('view_version')}→{VIEW_VERSION}"
    if side.get("skipped"):                      # 没有价：研究不改版就没什么可重出的
        return None
    have = (side.get("model") or {})
    if model is not None and have.get("dir") != model.name:
        return f"模型 {have.get('dir')}→{model.name}"
    if model is not None and have.get("gate") != GATE:
        return f"启用门 {have.get('gate')}→{GATE}"
    if not isinstance(side.get("forward"), dict):
        return "缺往后攒的信号"
    return None


def refresh_targets(data_dir: Path, now: datetime) -> list[tuple[Path, str | None]]:
    """(研究, 开球) ：今天与昨天的竞彩研究、截止日在前后 `ISSUE_WINDOW_DAYS` 天内的足彩期的 14 场研究。"""
    from nutmeg.decision.fact_check import issue_research_by_no
    from nutmeg.decision.s1_monthly import live_context

    data_dir = Path(data_dir)
    today = now.astimezone(BJ).date()
    seen: dict[Path, str | None] = {}
    for back in (1, 0):
        day = (today - timedelta(days=back)).isoformat()
        for s in day_slots(data_dir, day):
            seen.setdefault(s.research, s.kickoff)
    lo, hi = (today - timedelta(days=ISSUE_WINDOW_DAYS)).isoformat(), (today + timedelta(days=ISSUE_WINDOW_DAYS)).isoformat()
    for path in sorted((data_dir / "zucai").glob("*-issue.json")):
        doc = read_json(path, {}) or {}
        deadline = str(doc.get("sale_deadline") or "")[:10]
        if not (lo <= deadline <= hi):
            continue
        issue = str(doc.get("issue_id") or path.name.split("-")[0])
        kicks = {str(m.get("match_no")): m.get("kickoff_bj") for m in doc.get("matches") or []}
        for no, research in issue_research_by_no(data_dir, issue, doc).items():
            seen.setdefault(research, kicks.get(str(no)) or live_context(research, data_dir).get("kickoff"))
    return [(p, k) for p, k in seen.items() if p is not None]


def refresh(data_dir: Path | str, *, now: datetime | None = None, samples: Path | None = None,
            scores: Path | None = None, dry_run: bool = False) -> dict:
    """没开球的场：局面卡不是现行就重出，类型卡缺或落后就补。开球后不动。零模型、不联网。"""
    from nutmeg.decision import s1_calib_ext as sx
    from nutmeg.decision import s1_monthly as sm
    from nutmeg.decision.research_supplement import card_path, write_card

    data_dir = Path(data_dir)
    now = now or datetime.now(BJ)
    stamp = now.isoformat(timespec="seconds")
    model = sm.latest_model(data_dir, stamp[:10])
    ext = sx.latest_model(data_dir, stamp[:10])
    library = None
    report = {"checked": 0, "situ": [], "types": [], "skipped_started": 0, "errors": []}
    for research, kickoff in refresh_targets(data_dir, now):
        kick = parse_bj(kickoff)
        if kick is not None and now >= kick:
            report["skipped_started"] += 1
            continue
        report["checked"] += 1
        try:
            card = read_json(card_path(research), None)
            if not isinstance(card, dict) or card.get("research_captured_at") != _captured(research):
                report["types"].append(research.name)
                if not dry_run:
                    write_card(research, now=stamp)
            why = _needs(data_dir, research, model=model)
            if why is None:
                continue
            report["situ"].append(f"{research.parent.name}/{research.name}（{why}）")
            if dry_run:
                continue
            if library is None:
                library = load_library(data_dir, samples, scores) or []
            sm.score_research(research, data_dir=data_dir, model_dir=model, now=stamp,
                              ext_model_dir=ext, library=library or None)
        except Exception as exc:  # noqa: BLE001 — 一场出错不挡其余，也不挡巡检
            report["errors"].append(f"{research.name}: {exc!r}"[:200])
    return report


# ---------------- 每期对照记录（只增不改）----------------

def _face_outcome(face: str | None, fav: str | None) -> str | None:
    if face is None or fav is None:
        return None
    if face == fav:
        return "fav"
    return "draw" if face == "1" else "dog"


def _market3(fair_c: dict, fav: str) -> dict:
    """市场的热门胜 / 平 / 冷三分（与样本库 `nearest` 的 expected 同一口径）。"""
    p_fav = float(fair_c[fav])
    p_draw = float(fair_c["1"]) if fav != "1" else 0.0
    return {"fav": p_fav, "draw": p_draw, "dog": max(0.0, 1.0 - p_fav - p_draw)}


def knn_forecasts(near: dict, market: dict) -> dict:
    """r1 写定的两种「最像的 k 场当预测」：
    - `laplace`：(c + 1) / (k + 3)；
    - `half_market`：(c + k·q) / (2k)，q＝这一场的市场三分（一半邻居、一半市场）。"""
    k = int(near.get("k") or 0)
    c = near.get("outcomes") or {}
    if k <= 0:
        return {}
    lap = {o: (c.get(o, 0) + 1) / (k + 3) for o in ("fav", "draw", "dog")}
    half = {o: (c.get(o, 0) + k * market[o]) / (2 * k) for o in ("fav", "draw", "dog")}
    return {"laplace": lap, "half_market": half}


def _ll(p: float) -> float:
    return -math.log(max(p, 1e-9))


def record_match(data_dir: Path, slot: Slot, face: str | None, *, deadline_day: str | None,
                 library) -> dict:
    """一场的对照：开球前那张局面卡（盘上留的就是开球前最后一版）给了什么 vs 赛果。"""
    from nutmeg.decision import packet_situ
    from nutmeg.decision.research_supplement import situ_path
    from nutmeg.decision.s1_library import WARN

    row: dict = {"no": slot.no, "name": slot.name, "kickoff": slot.kickoff, "face": face,
                 "research": f"{slot.research.parent.name}/{slot.research.name}" if slot.research else None}
    side = read_json(situ_path(slot.research), None) if slot.research else None
    kick = parse_bj(slot.kickoff)
    wt = parse_bj(side.get("written_at")) if isinstance(side, dict) else None
    if not isinstance(side, dict) or kick is None or wt is None or wt >= kick or not side.get("fair_c"):
        row["card"] = None
        row["why_missing"] = ("没有局面卡" if not isinstance(side, dict) else
                              "局面卡写于开球后或时刻不明" if (kick is None or wt is None or wt >= kick) else "没有价")
        return row
    fav = side["fav"]
    lit = sorted(k for k, x in (side.get("situations") or {}).items() if x)
    preds = side.get("predictions") or {}
    row["card"] = {
        "written_at": side.get("written_at"), "view_version": side.get("view_version"),
        "model": (side.get("model") or {}).get("dir"),
        "gate": (side.get("model") or {}).get("gate") or ("se1" if side.get("model") else None),
        "lit": lit, "signals": [k for k in WARN if k in lit],
        "tag_basis": side.get("tag_basis"), "forward": side.get("forward"),
        "predictions": {t: {k: (preds.get(t) or {}).get(k) for k in ("mode", "base", "p", "adj", "situ", "calib")}
                        for t in ("fav_win", "draw", "clv_fav", "clv_draw") if preds.get(t)},
        "adjusted": packet_situ.adjusted({"card": side}),
    }
    row["fav"] = fav
    row["market"] = {k: round(v, 4) for k, v in _market3(side["fair_c"], fav).items()}
    row["outcome"] = _face_outcome(face, fav)
    from nutmeg.decision import s1_hot

    situ = side.get("situations") or {}
    row["hot57"] = {"hot": s1_hot.is_hot(side.get("fair"), fav),
                    "core": {f: situ.get(f) for f in s1_hot.CORE}}
    near, src = side.get("near"), "开球前留存"
    if near is None and library is not None:
        q = packet_situ.case_from_card(side, key=str(side.get("match_id") or side.get("key")))
        if q is not None:
            from nutmeg.decision import s1_library as sl

            before = min(q.day, deadline_day) if deadline_day else q.day
            near, src = sl.nearest(q, [c for c in library if c.day < before]), "赛后重算（开球前没有留）"
    if near is not None:
        row["near"] = {"src": src, "k": near["k"], "pool": near["pool"], "outcomes": near["outcomes"],
                       "expected": near["expected"], "keys": [r["key"] for r in near.get("rows") or []]}
        from nutmeg.decision import s1_library as sl

        shown = sl.blind(near)     # 有 F27 计数场：另记展示用的分布（读数仍用上面的全量）
        if shown is not near:
            row["near"]["shown"] = {"masked": shown["masked"], "outcomes": shown["outcomes"],
                                    "expected": shown["expected"]}
    return row


def f27_blind_row(r: dict) -> bool:
    """这一场是 F27 计数场（登记后开球的 ≥57% 热门、核心警示 ≥3）：展示层不显示它的开出（Jun 2026-12-21）。"""
    from nutmeg.decision import s1_hot

    h = r.get("hot57") or {}
    return bool(h.get("hot")) and s1_hot.f27_blind(h.get("core"), (r.get("kickoff") or "")[:10] or None)


def readings(rows: list[dict]) -> dict:
    """r1：一期的几项读数（逐场的和与 n；汇总时再除）。"""
    out = {"n": len(rows), "pre_kickoff": sum(1 for r in rows if r.get("card")),
           "s1_vs_market": {}, "knn": {}, "signals": {}}
    for tid, hit in (("fav_win", lambda o: o == "fav"), ("draw", lambda o: o == "draw")):
        n = d = 0.0
        for r in rows:
            p = ((r.get("card") or {}).get("predictions") or {}).get(tid) or {}
            if r.get("outcome") is None or p.get("p") is None or p.get("base") is None:
                continue
            y = 1.0 if hit(r["outcome"]) else 0.0
            d += (y - p["p"]) ** 2 - (y - p["base"]) ** 2
            n += 1
        out["s1_vs_market"][tid] = {"n": int(n), "sum_sq_diff": round(d, 6)}
    for kind in ("laplace", "half_market"):
        n = d = 0.0
        for r in rows:
            if r.get("outcome") is None or not r.get("near"):
                continue
            f = knn_forecasts(r["near"], r["market"]).get(kind)
            if not f:
                continue
            d += _ll(f[r["outcome"]]) - _ll(r["market"][r["outcome"]])
            n += 1
        out["knn"][kind] = {"n": int(n), "sum_logloss_diff": round(d, 6)}
    out["signals_skip_f27"] = 0          # 逐信号小计不含 F27 计数场（单期一两场就能看出它的胜负）
    for r in rows:
        if r.get("outcome") is None or not r.get("card"):
            continue
        if f27_blind_row(r):
            out["signals_skip_f27"] += 1
            continue
        for s in r["card"]["signals"]:
            g = out["signals"].setdefault(s, {"n": 0, "fav_won": 0, "market_fav": 0.0})
            g["n"] += 1
            g["fav_won"] += r["outcome"] == "fav"
            g["market_fav"] = round(g["market_fav"] + r["market"]["fav"], 4)
    return out


def issue_record_path(data_dir: Path, issue: str) -> Path:
    return Path(data_dir) / "s1" / "issues" / f"{issue}.json"


def build_issue_record(data_dir: Path | str, issue: str, *, samples: Path | None = None,
                       scores: Path | None = None, library=None, now: datetime | None = None) -> dict | None:
    """官方彩果出了才有记录；否则 None。"""
    data_dir = Path(data_dir)
    draw = (read_json(data_dir / "zucai" / "official-results.json", {}) or {}).get(str(issue))
    if not isinstance(draw, str) or not draw.split():
        return None
    slots, doc = issue_slots(data_dir, issue)
    faces = dict(zip([s.no for s in slots], draw.split(), strict=False))
    deadline = str(doc.get("sale_deadline") or "")[:10] or None
    if library is None:
        library = load_library(data_dir, samples, scores)
    rows = [record_match(data_dir, s, faces.get(s.no), deadline_day=deadline, library=library) for s in slots]
    now = now or datetime.now(BJ)
    rec = {"issue": str(issue), "readings_version": READINGS_VERSION,
           "written_at": now.isoformat(timespec="seconds"), "sale_deadline": doc.get("sale_deadline"),
           "draw": draw, "matches": rows, "readings": readings(rows)}
    from nutmeg.decision import s1_hot

    if str(issue) >= s1_hot.TABLE_FROM:
        rec["hot57"] = hot_readings(rows)
    return rec


def hot_readings(rows: list[dict]) -> dict:
    """判单场景读数（`s1_hot.TABLE_VERSION`）：开球前那张卡上热门 ≥57% 的场，按核心警示条数与翻车两步分组。"""
    from nutmeg.decision import s1_hot

    hot = [r for r in rows if (r.get("hot57") or {}).get("hot")]
    items = [(r["hot57"]["core"], r["market"]["fav"], None if r.get("outcome") is None else r["outcome"] == "fav",
              (r.get("kickoff") or "")[:10] or None)      # 开球日：F27 计数场只记场数（`s1_hot.f27_blind`）
             for r in hot]
    return {"version": s1_hot.TABLE_VERSION, "n_hot": len(hot), "tally": s1_hot.tally(items)}


def render_issue_record(rec: dict) -> str:
    from nutmeg.decision.s1_situations import NAMES
    from nutmeg.decision.situ_basis import label

    rd = rec["readings"]
    blind = [f27_blind_row(r) for r in rec["matches"]]
    draw = rec["draw"]
    if any(blind) and isinstance(draw, str):
        toks = draw.split()
        draw = " ".join("·" if i < len(blind) and blind[i] else t for i, t in enumerate(toks))
    lines = [f"# 系统一 · {rec['issue']} 期对照记录（读数口径 {rec['readings_version']}，影子）", "",
             f"开球前有局面卡 {rd['pre_kickoff']}/{rd['n']}；官方彩果 `{draw}`"
             + ("（「·」＝F27 计数场，看点前不显示开出）" if any(blind) else "") + f"；记于 {rec['written_at'][:16]}。",
             "每行是开球前留在盘上的最后一版局面卡给了什么，对照实际赛果。只展示，不进 belief、不拦票。", "",
             "| 场 | 对阵 | 开 | 热门 P | 卡（版本·门·模型） | 亮的信号 | 系统一 热门胜 | 最像的 k 场 热/平/冷（市场） |",
             "|---|---|---|---|---|---|---|---|"]
    out_zh = {"fav": "热门胜", "draw": "平", "dog": "冷", None: "—"}
    for r, hide in zip(rec["matches"], blind, strict=True):
        c = r.get("card")
        if not c:
            lines.append(f"| {r['no']} | {r['name']} | {r.get('face') or '—'} | — | 缺：{r.get('why_missing')} | — | — | — |")
            continue
        fw = (c["predictions"].get("fav_win") or {})
        s1 = ("—" if fw.get("p") is None else f"{fw['p'] * 100:.1f}%（{fw.get('mode')}）")
        near = r.get("near")
        nv = (near or {}).get("shown") or near     # F27 计数场的开出不进展示的分布
        nk = "—" if not near else (f"{nv['outcomes']['fav']}/{nv['outcomes']['draw']}/{nv['outcomes']['dog']}"
                                    f"（{nv['expected']['fav']:.1f}/{nv['expected']['draw']:.1f}/{nv['expected']['dog']:.1f}）"
                                    + (f"，{nv['masked']} 场 F27 遮住" if nv is not near else "")
                                    + ("" if near["src"] == "开球前留存" else " 赛后重算"))
        # 12-22 以前的卡没记队，照旧只写名字；记了的带上哪一队
        sig = "、".join(label(s, c["tag_basis"]) if isinstance(c.get("tag_basis"), dict)
                        else NAMES.get(s, s) for s in c["signals"]) or "—"
        got = "F27 计数场·不显示" if hide else f"{r.get('face')}·{out_zh[r.get('outcome')]}"
        lines.append(f"| {r['no']} | {r['name']} | {got} | {r['market']['fav'] * 100:.1f}% | "
                     f"{c['view_version']}·{c['gate']}·{c['model'] or '无'} | {sig} | {s1} | {nk} |")
    lines += ["", "## 本期读数（r1）", ""]
    for tid, g in rd["s1_vs_market"].items():
        mean = g["sum_sq_diff"] / g["n"] if g["n"] else None
        lines.append(f"- 系统一 {tid} 对市场的均方误差差：n={g['n']}，均值 " + ("—" if mean is None else f"{mean:+.5f}") + "（负＝比市场准；照市场时为 0）")
    for kind, g in rd["knn"].items():
        mean = g["sum_logloss_diff"] / g["n"] if g["n"] else None
        lines.append(f"- 最像的 k 场当预测（{kind}）对市场的对数损失差：n={g['n']}，均值 " + ("—" if mean is None else f"{mean:+.4f}") + "（负＝比市场准）")
    for s, g in rd["signals"].items():
        lines.append(f"- 信号「{NAMES.get(s, s)}」：{g['n']} 场，热门打出 {g['fav_won']}，市场预期 {g['market_fav']:.2f}")
    if rd.get("signals_skip_f27"):
        lines.append(f"- 上面逐信号小计不含 F27 计数场 {rd['signals_skip_f27']} 场（看点前不显示开出）")
    if rec.get("hot57"):
        from nutmeg.decision import s1_hot

        h = rec["hot57"]
        lines += ["", f"## 判单场景读数（{h['version']}，热门 ≥57% 的 {h['n_hot']} 场）", "", s1_hot.TABLE_NOTE, ""]
        lines += s1_hot.render_table(h["tally"])
    return "\n".join(lines) + "\n"


def _boot_mean(groups: list[tuple[float, int]], seed: int = 11) -> tuple[float, float] | None:
    """按期整簇自助：每期 (和, n)，均值＝Σ和/Σn。"""
    if len(groups) < MIN_ISSUES_FOR_CI or not sum(n for _, n in groups):
        return None
    rng = random.Random(seed)
    got = []
    for _ in range(BOOT):
        pick = [groups[rng.randrange(len(groups))] for _ in groups]
        n = sum(x[1] for x in pick)
        if n:
            got.append(sum(x[0] for x in pick) / n)
    got.sort()
    return got[int(0.025 * len(got))], got[int(0.975 * len(got)) - 1]


def rolling(data_dir: Path | str) -> dict:
    """所有期记录的滚动汇总（派生物，每次重算）。只汇总同一读数口径的记录。"""
    base = Path(data_dir) / "s1" / "issues"
    recs = [read_json(p, None) for p in sorted(base.glob("[0-9]*.json"))]
    recs = [r for r in recs if isinstance(r, dict) and r.get("readings_version") == READINGS_VERSION]
    out = {"readings_version": READINGS_VERSION, "issues": [r["issue"] for r in recs],
           "coverage": {"pre_kickoff": sum(r["readings"]["pre_kickoff"] for r in recs),
                        "n": sum(r["readings"]["n"] for r in recs)},
           "s1_vs_market": {}, "knn": {}, "signals": {}}
    for tid in ("fav_win", "draw"):
        groups = [(r["readings"]["s1_vs_market"][tid]["sum_sq_diff"], r["readings"]["s1_vs_market"][tid]["n"]) for r in recs]
        n = sum(g[1] for g in groups)
        out["s1_vs_market"][tid] = {"n": n, "mean": (sum(g[0] for g in groups) / n) if n else None,
                                    "ci": _boot_mean(groups)}
    for kind in ("laplace", "half_market"):
        groups = [(r["readings"]["knn"][kind]["sum_logloss_diff"], r["readings"]["knn"][kind]["n"]) for r in recs]
        n = sum(g[1] for g in groups)
        out["knn"][kind] = {"n": n, "mean": (sum(g[0] for g in groups) / n) if n else None,
                            "ci": _boot_mean(groups)}
    for r in recs:
        for s, g in r["readings"]["signals"].items():
            t = out["signals"].setdefault(s, {"n": 0, "fav_won": 0, "market_fav": 0.0})
            t["n"] += g["n"]
            t["fav_won"] += g["fav_won"]
            t["market_fav"] = round(t["market_fav"] + g["market_fav"], 4)
    out["signals_skip_f27"] = sum(int(r["readings"].get("signals_skip_f27", 0)) for r in recs)
    out["hot57"] = hot_rolling(Path(data_dir), recs)
    return out


def hot_rolling(data_dir: Path, recs: list[dict]) -> dict:
    """判单场景读数的累计（从 `s1_hot.TABLE_FROM` 起、同一口径版本的期），差的区间按期整簇自助；
    并排训练样本内基准（`s1_hot.baseline`）。"""
    from nutmeg.decision import s1_hot

    hs = [(r["issue"], r["hot57"]) for r in recs
          if (r.get("hot57") or {}).get("version") == s1_hot.TABLE_VERSION]
    ci = {}
    for g, _ in s1_hot.GROUPS:
        groups = [(h["tally"][g]["won"] - h["tally"][g]["market"], h["tally"][g]["n"]) for _, h in hs]
        ci[g] = _boot_mean(groups)
    return {"version": s1_hot.TABLE_VERSION, "from": s1_hot.TABLE_FROM, "issues": [i for i, _ in hs],
            "tally": s1_hot.merge([h["tally"] for _, h in hs]), "ci": ci,
            "baseline_cutoff": s1_hot.BASELINE_CUTOFF, "baseline": s1_hot.baseline(data_dir)}


def render_rolling(roll: dict) -> str:
    from nutmeg.decision.s1_situations import NAMES

    cov = roll["coverage"]

    def ci(x):
        return "—" if not x else f"[{x[0]:+.4f}, {x[1]:+.4f}]"

    lines = [f"# 系统一 · 每期对照的滚动汇总（读数口径 {roll['readings_version']}，影子）", "",
             f"期：{'、'.join(roll['issues']) or '—'}。区间按期整簇自助（{BOOT} 次，≥{MIN_ISSUES_FOR_CI} 期才出）。", "",
             f"- 覆盖率（开球前有局面卡）：{cov['pre_kickoff']}/{cov['n']}"]
    for tid, g in roll["s1_vs_market"].items():
        lines.append(f"- 系统一 {tid} 对市场的均方误差差：n={g['n']}，均值 " + ("—" if g["mean"] is None else f"{g['mean']:+.5f}") + f" {ci(g['ci'])}")
    for kind, g in roll["knn"].items():
        lines.append(f"- 最像的 k 场（{kind}）对市场的对数损失差：n={g['n']}，均值 " + ("—" if g["mean"] is None else f"{g['mean']:+.4f}") + f" {ci(g['ci'])}")
    lines += ["", "| 信号 | 亮的场 | 热门打出 | 市场预期 |", "|---|---|---|---|"]
    for s, g in sorted(roll["signals"].items(), key=lambda x: -x[1]["n"]):
        lines.append(f"| {NAMES.get(s, s)} | {g['n']} | {g['fav_won']} | {g['market_fav']:.2f} |")
    if roll.get("signals_skip_f27"):
        lines += ["", f"逐信号小计不含 F27 计数场 {roll['signals_skip_f27']} 场（看点前不显示开出）。"]
    h = roll.get("hot57")
    if h:
        from nutmeg.decision import s1_hot

        bl = h.get("baseline") or {}
        lines += ["", f"## 判单场景读数（{h['version']}，{h['from']} 起累计）", "",
                  f"期：{'、'.join(h['issues']) or '—'}。{s1_hot.TABLE_NOTE}差的区间按期整簇自助（≥{MIN_ISSUES_FOR_CI} 期才出）。"
                  f"样本内基准＝{h['baseline_cutoff']} 截止的训练行（样本内、规则在同批比赛上定）"
                  + ("" if bl else "：基准模型还没拟合，暂缺") + "。", ""]
        lines += s1_hot.render_table(h["tally"], baseline=bl.get("strict"), ci={
            g: tuple(c) for g, c in h["ci"].items() if c})
        if bl.get("none_as_zero"):
            lines += ["", "同一批训练行、缺当 0 条的旧读法（12-17 核数口径，只对数用）：", ""]
            lines += s1_hot.render_table(bl["none_as_zero"])
    return "\n".join(lines) + "\n"


def write_issue_record(data_dir: Path | str, issue: str, *, samples: Path | None = None,
                       scores: Path | None = None, library=None, now: datetime | None = None) -> dict:
    """落 `s1/issues/<期>.{json,md}`（已存在就不写）并重算滚动汇总。返回 {status, path}。"""
    data_dir = Path(data_dir)
    path = issue_record_path(data_dir, issue)
    if path.exists():
        return {"status": "exists", "path": str(path)}
    rec = build_issue_record(data_dir, issue, samples=samples, scores=scores, library=library, now=now)
    if rec is None:
        return {"status": "no_results", "path": str(path)}
    write_text_atomic(path, json.dumps(rec, ensure_ascii=False, indent=1))
    write_text_atomic(path.with_suffix(".md"), render_issue_record(rec))
    roll = rolling(data_dir)
    write_text_atomic(path.parent / "rolling.json", json.dumps(roll, ensure_ascii=False, indent=1))
    write_text_atomic(path.parent / "rolling.md", render_rolling(roll))
    return {"status": "written", "path": str(path), "pre_kickoff": rec["readings"]["pre_kickoff"],
            "n": rec["readings"]["n"]}


def record_targets(data_dir: Path | str) -> list[str]:
    """官方彩果出了、从 `RECORD_FROM` 起、还没有记录的期。"""
    data_dir = Path(data_dir)
    draws = read_json(data_dir / "zucai" / "official-results.json", {}) or {}
    return [str(i) for i, d in sorted(draws.items())
            if str(i) >= RECORD_FROM and str(d or "").split()
            and not issue_record_path(data_dir, str(i)).exists()]
