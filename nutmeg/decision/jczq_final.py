# ruff: noqa: E501  （口径与说明一行一句，不折行）
"""竞彩终审（纸面）逐场契约：一场一份 `jfinal-<场次>.json`，只写一次，开球前 5 分钟冻结。

Jun 2026-12-30「丙：竞彩也做整套终审」「只开终审一个」；方案见 `docs/superpowers/specs/2026-12-30-jczq-final-review-design.md`。
只写判断：不出票、不登记、不进净值，也不写回研究原件和样本表。

每格进哪里（`FIELD_USE`）：只有 `win_path` 进主读数（前瞻实验 F36，`jczq_path_watch`）；「并排」跟着 F36 一起读、不单独判；
「只记」什么读数都不进。

尺子和指令是两份仓库文件，指纹写死在这里：**改尺子或指令＝换口径**，要换版本号、停旧的、另登记一条，不接着旧的数。
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.decision.bj_time import BJ, parse_bj
from nutmeg.decision.draw_read import TIERS as DRAW_TIERS
from nutmeg.decision.final_review import CROWD, PRICE_MOVE, STRENGTH, VERDICTS

SCHEMA = "jfinal-1"
PROMPTS = Path(__file__).parent / "prompts"
RULER_VERSION, RULER_SHA = "jf1", "4851c7d84690e944"
PROMPT_VERSION, PROMPT_SHA = "v1", "c36a1244a9589e9f"
FREEZE = timedelta(minutes=5)
"""开球前这么久冻结：到点还没写完就记「写晚了」，不补。"""

MARKS = ("✓", "✗", "缺")
CHECKS = ("P1", "P2", "K1", "K2", "K3", "K4")
PATHS = ("有", "薄", "无")
CATCH = ("能", "不能", "不明")
HOLE_SIDES = ("主", "客", "两边", "无")
CONSISTENCY = ("同向", "中性", "打架")
ALT = ("平", "负")
COMBOS = ("正平", "正反", "平反")
FACES = "310"
SIDE_FACE = {"home": "3", "draw": "1", "away": "0"}

FIELD_USE = {
    "win_path": "主读数", "win_path_why": "只记",
    "checks": "只记",
    "hole_side": "并排", "hole_type": "只记",
    "catch": "只记", "catch_why": "只记",
    "consistency": "并排", "consistency_why": "只记",
    "alt_final": "并排", "alt_why": "只记",
    "draw_read": "只记", "combos": "只记",
    "crowd": "只记", "price": "只记", "verdict": "只记", "collapse_teams": "只记",
    "face": "并排", "face_why": "只记", "excluded": "并排",
    "notes": "只记",
}
"""终审会话写的每一格怎么用。机器另写的 `machine.price_face` 并排，其余机器格用来判这场算不算。"""


class FinalError(ValueError):
    """这一场不能落盘。`reason` 是记缺的原因（`jczq_path_watch.GAPS` 里的一个）。"""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}：{detail}")
        self.reason, self.detail = reason, detail


def _pinned(name: str, want: str) -> str:
    raw = (PROMPTS / name).read_bytes()
    got = hashlib.sha256(raw).hexdigest()[:16]
    if got != want:
        raise ValueError(f"{name} 被改过（{got}，登记的是 {want}）：改尺子或指令等于换口径，要换版本号并另登记")
    return raw.decode("utf-8")


def ruler_text() -> str:
    return _pinned(f"jczq_final_ruler_{RULER_VERSION}.md", RULER_SHA)


def prompt_text() -> str:
    return _pinned(f"jczq_final_prompt_{PROMPT_VERSION}.md", PROMPT_SHA)


# ---------------- 会话要交的格 ----------------

def _enum(*values) -> dict:
    return {"type": "string", "enum": list(values)}


def _obj(**props) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


_TEXT = {"type": "string"}


def reply_schema() -> dict:
    """给 `claude -p --json-schema` 的形状；细的规矩由 `check` 再核一遍。"""
    combo = _obj(strength=_enum(*STRENGTH), sources={"type": "array", "items": _TEXT})
    match = _obj(
        code=_TEXT,
        checks=_obj(**{k: _enum(*MARKS) for k in CHECKS}, why=_TEXT),
        win_path=_enum(*PATHS), win_path_why=_TEXT,
        hole_side=_enum(*HOLE_SIDES), hole_type=_TEXT,
        catch=_enum(*CATCH), catch_why=_TEXT,
        consistency=_enum(*CONSISTENCY), consistency_why=_TEXT,
        alt_final=_enum(*ALT), alt_why=_TEXT,
        draw_read=_obj(tier=_enum(*DRAW_TIERS), reason=_TEXT),
        combos=_obj(**{k: combo for k in COMBOS}),
        crowd=_enum(*CROWD), price=_enum(*PRICE_MOVE), verdict=_enum(*VERDICTS),
        collapse_teams={"type": "array", "items": _obj(team=_TEXT, side=_enum("主", "客"), verdict=_enum(*VERDICTS[:3]))},
        face=_enum("3", "1", "0", "31", "30", "10", "310"), face_why=_TEXT,
        excluded={"type": "array", "items": _obj(face=_enum(*FACES), basis=_TEXT, specific={"type": "boolean"})},
        notes=_TEXT)
    return _obj(matches={"type": "array", "items": match})


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def check(read) -> list[str]:
    """会话写的一场合不合契约 → 错误清单，空＝合格。不合格就记缺：不重写、不补判。"""
    if not isinstance(read, dict):
        return ["不是一个对象"]
    bad = []
    for key, allowed in (("win_path", PATHS), ("hole_side", HOLE_SIDES), ("catch", CATCH), ("consistency", CONSISTENCY),
                         ("alt_final", ALT), ("crowd", CROWD), ("price", PRICE_MOVE), ("verdict", VERDICTS)):
        if read.get(key) not in allowed:
            bad.append(f"{key} 只能是 {'/'.join(allowed)}（现为 {read.get(key)!r}）")
    bad += [f"{key} 没写" for key in ("win_path_why", "hole_type", "catch_why", "consistency_why", "alt_why", "face_why")
            if not _text(read.get(key))]
    marks = read.get("checks") if isinstance(read.get("checks"), dict) else {}
    bad += [f"checks.{k} 只能是 {'/'.join(MARKS)}" for k in CHECKS if marks.get(k) not in MARKS]
    if not _text(marks.get("why")):
        bad.append("checks.why 没写")
    draw = read.get("draw_read") if isinstance(read.get("draw_read"), dict) else {}
    if draw.get("tier") not in DRAW_TIERS or not _text(draw.get("reason")):
        bad.append("draw_read 要写 tier（五档之一）和 reason")
    combos = read.get("combos") if isinstance(read.get("combos"), dict) else {}
    for name in COMBOS:
        c = combos.get(name) if isinstance(combos.get(name), dict) else {}
        if c.get("strength") not in STRENGTH or not isinstance(c.get("sources"), list) or (
                c["strength"] != "缺" and not any(_text(s) for s in c["sources"])):
            bad.append(f"combos.{name} 要写 strength 和依据 sources")
    teams = read.get("collapse_teams")
    if not isinstance(teams, list) or any(
            not isinstance(t, dict) or not _text(t.get("team")) or t.get("side") not in ("主", "客")
            or t.get("verdict") not in VERDICTS[:3] for t in teams):
        bad.append("collapse_teams 要是列表，每条写 team / side / verdict")
    face = read.get("face")
    if not _text(face) or face != "".join(f for f in FACES if f in face):
        bad.append(f"face 要按 3、1、0 的顺序写 1–3 面（现为 {face!r}）")
    else:
        out = read.get("excluded")
        if (not isinstance(out, list) or any(not isinstance(x, dict) or not _text(x.get("basis"))
                                             or not isinstance(x.get("specific"), bool) for x in out)
                or sorted(str(x.get("face")) for x in out) != sorted(set(FACES) - set(face))):
            bad.append("excluded 要给没选的每一面各写一条 face / basis / specific")
    if not isinstance(read.get("notes"), str):
        bad.append("notes 要是字符串（没有写空）")
    bad += [f"多了一格 {k}" for k in read if k not in FIELD_USE and k != "code"]
    return bad


# ---------------- 机器算的格 ----------------

def path_by_checks(checks: dict) -> str:
    """按尺子 jf1 第 3 节，从 K1、K2、K4 直接推出的路径档。只记：和会话写的不同不改、不剔。"""
    k1, k2, k4 = (checks[k] for k in ("K1", "K2", "K4"))
    if k1 == "✓" and "✓" in (k2, k4):
        return "有"
    return "无" if k1 == k2 == k4 == "✗" else "薄"


def price_view(fair: dict) -> dict:
    """去水价 {home, draw, away} → 热门、弱方、弱方胜的概率、平局是不是最大。"""
    p = {SIDE_FACE[k]: float(fair[k]) for k in SIDE_FACE}
    fav = "3" if p["3"] >= p["0"] else "0"
    dog = "0" if fav == "3" else "3"
    return {"fav": fav, "dog": dog, "dog_p": p[dog], "draw_top": p["1"] > p[fav], "faces": p}


def price_face(fair: dict, n: int) -> str:
    """按价取同样多的面。"""
    p = price_view(fair)["faces"]
    top = sorted(FACES, key=lambda f: -p[f])[:n]
    return "".join(f for f in FACES if f in top)


# ---------------- 冻结 ----------------

def final_path(day_dir: Path, code: str) -> Path:
    return Path(day_dir) / f"jfinal-{code}.json"


def freeze(day_dir: Path, *, item: dict, read, model: str | None, run: dict, now: datetime) -> Path:
    """核契约 → 核时刻 → 写一场。文件已在、写晚了、格不合都抛 `FinalError`，什么都不写。

    `item` 是打包时的那一场（`jczq_final_pack.build` 的 `frozen`）；`model` 是会话回报的真实模型。"""
    kickoff = parse_bj(item["kickoff"])
    bad = check(read)
    if bad:
        raise FinalError("字段缺", "；".join(bad)[:400])
    if not _text(model):
        raise FinalError("会话失败", "没读到实际模型")
    if now > kickoff - FREEZE:
        raise FinalError("写晚了", f"{now.astimezone(BJ):%H:%M} 写完，{kickoff:%H:%M} 开球")
    view = price_view(item["price"]["fair"])
    doc = {"schema": SCHEMA, **{k: item[k] for k in ("day", "code", "match_id", "home", "away", "competition", "kickoff")},
           "ruler": {"version": RULER_VERSION, "sha": RULER_SHA}, "prompt": {"version": PROMPT_VERSION, "sha": PROMPT_SHA},
           "model": model, "run": run, "packed_at": item["packed_at"], "written_at": now.astimezone(BJ).isoformat(timespec="seconds"),
           "price": {**item["price"], **{k: view[k] for k in ("fav", "dog", "dog_p", "draw_top")}},
           "inputs": item["inputs"],
           "machine": {"price_face": price_face(item["price"]["fair"], len(read["face"])),
                       "path_by_checks": path_by_checks(read["checks"]), "draw_draft": item.get("draw_draft"),
                       "form_missing": item.get("form_missing") or []},
           "read": {k: read[k] for k in FIELD_USE}}
    path = final_path(day_dir, item["code"])
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        os.link(tmp, path)                      # 已有就失败：一场只写一次，两个进程同时写也只成一个
    except FileExistsError:
        raise FinalError("已写过", path.name) from None
    finally:
        tmp.unlink(missing_ok=True)
    path.chmod(0o444)
    return path


def frozen_error(doc) -> str | None:
    """计数时再核一遍已落盘的文件：能用 → None，否则记缺的原因。"""
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        return "字段缺"
    if (doc.get("ruler") or {}) != {"version": RULER_VERSION, "sha": RULER_SHA}:
        return "尺子不同"
    if check(doc.get("read")) or not _text(doc.get("model")):
        return "字段缺"
    price = doc.get("price") or {}
    if price.get("dog") not in ("3", "0") or not isinstance(price.get("dog_p"), float) or not 0 < price["dog_p"] < 1:
        return "没价"
    written, kickoff = parse_bj(doc.get("written_at")), parse_bj(doc.get("kickoff"))
    if written is None or kickoff is None or written > kickoff - FREEZE:
        return "写晚了"
    return None
