"""深研第二段「补充考虑」（2026-11-23 试行；Jun 定「分三段」）。

三段：①主体——取证、强弱天平、问题表、表态，写的时候**看不到**系统一的分类（两个系统独立）；
②补充考虑（本模块）——系统一过门槛的类各带几条封闭追问，深研写完之后再答，答案进侧车；
③研究深度——只有被系统一点到的场多做这一段，其余场不加活（先加不减，覆盖义务不动）。

这里不联网：追问只对着研究原件里已经写下的证据答，证据里没有就答 unknown——「答不出」本身
是一条信息（这一类最该看的东西研究没查）。另记「追问之后表态改不改、改成什么、为什么」，
赛后按类型结账：改了之后对还是错。

侧车 `supplement-<场次>.json` / `<期>-supplement-m<N>.json`；研究原件只读，不改判断、
不进 belief、不拦票。系统一的卡在同目录 `s1-<场次>.json` / `<期>-s1-m<N>.json`。
"""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from nutmeg.decision import claude_models as cm
from nutmeg.decision import match_types as mt
from nutmeg.decision import s1_market
from nutmeg.decision.rubric_reader import state_text

Claude = Callable[[str, str], tuple[int, str]]
NOTE_MAX = 60
PROMPT = """你在给一份已经写完的足球赛前研究做「补充考虑」。输入是一个 JSON：
state＝研究里写下的证据；stance＝研究已经给出的表态；system_one＝另一个只看市场价的分类器
认为这场比较像的类型与概率；questions＝针对这些类型要补问的封闭题。
逐题作答，只能依据 state 里写下的内容，不要搜索、不要凭记忆补事实；state 里没有就答 unknown。
答完再判断：这些补问会不会让 stance 的首选面改变。多数时候不会——只有 state 里确有与
表态相反、而表态没有考虑到的证据时才改，改就写一句理由。
只输出一个 JSON 对象，不要别的文字：
{"answers": [{"id": "<题号>", "answer": "<该题 options 之一>",
              "note": "<依据，60 字以内>"}],
 "stance_changed": true|false, "changed_to": "3"|"1"|"0"|null,
 "reason": "<改的理由，没改就空串>"}"""


def _claude_cli(prompt: str, stdin: str) -> tuple[int, str]:
    return cm.with_limit_fallback(
        lambda model: cm.run_claude(prompt, stdin, model=model, timeout=240),
        cm.judgment_model(), cm.judgment_fallback_model())


def _swap(research_path: Path, word: str) -> Path:
    name = research_path.name
    if name.startswith("research-"):
        return research_path.with_name(f"{word}-" + name[len("research-"):])
    return research_path.with_name(name.replace("-research-m", f"-{word}-m", 1))


def sidecar_path(research_path: Path) -> Path:
    return _swap(research_path, "supplement")


def card_path(research_path: Path) -> Path:
    return _swap(research_path, "s1")


def situ_path(research_path: Path) -> Path:
    """系统一工作版的局面卡侧车（`s1_monthly.score_research`，影子）。"""
    return _swap(research_path, "situ")


def _faces(home, draw, away) -> dict | None:
    faces = {"3": home, "1": draw, "0": away}
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0
               for v in faces.values()):
        return None
    return {k: float(v) for k, v in faces.items()}


def fair_of(research: dict) -> dict | None:
    """研究写下时看到的去水价（`market_snapshot`）→ 3/1/0 三面；缺任何一面就是 None。"""
    snap = research.get("market_snapshot")
    snap = snap if isinstance(snap, dict) else {}
    return _faces(snap.get("fair_home"), snap.get("fair_draw"), snap.get("fair_away"))


def given_of(research: dict) -> dict | None:
    """系统落盘时盖在研究上的那份价（`price_given`：它交给分析员的去水价）→ 3/1/0 三面。"""
    given = research.get("price_given")
    given = given if isinstance(given, dict) else {}
    return _faces(given.get("home"), given.get("draw"), given.get("away"))


def card_fair(research: dict, research_path: Path) -> tuple[dict | None, str | None]:
    """类型卡用的市场价与它的出处，依次是：系统落盘时盖的那份（`given`，2026-11-28 起的研究才有）、
    研究按约定回抄的价（`research`）、系统给这一场的赛前价（`read_prior`，`s1_market.read_prior`）；
    都没有是 (None, None)。"""
    for fair, src in ((given_of(research), "given"), (fair_of(research), "research")):
        if fair:
            return fair, src
    fair = s1_market.read_prior(research_path)
    return (fair, "read_prior") if fair else (None, None)


def write_card(research_path: Path, *, now: str,
               types: tuple[mt.MatchType, ...] | None = None,
               model: Callable[[dict, dict], dict] | None = None) -> dict:
    """给一份研究出系统一的卡并落盘。「点到」只看市场隐含概率（研究当时看到的价）。
    `model`：本地模型（`s1_model.model_block`）——给了就在卡里并排记一栏 `model`（影子），
    不改 `probs` 与 `flagged`。"""
    research = json.loads(research_path.read_text(encoding="utf-8"))
    fair, src = card_fair(research, research_path)
    card = mt.classify(fair, at=now, types=types)
    card = {"research": research_path.name, "research_captured_at": research.get("captured_at"),
            **card, "fair_src": src}
    if model is not None:
        card["model"] = model(research, card["probs"])
    card_path(research_path).write_text(json.dumps(card, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    return card


def _first_json(text: str) -> dict:
    start = text.find("{")
    if start < 0:
        raise ValueError("补充考虑没有输出 JSON")
    doc, _ = json.JSONDecoder().raw_decode(text, start)
    if not isinstance(doc, dict):
        raise ValueError("补充考虑的输出不是 JSON 对象")
    return doc


def _answers(doc: dict, asked: list[mt.Followup]) -> list[dict]:
    by_id = {a.get("id"): a for a in (doc.get("answers") or []) if isinstance(a, dict)}
    out = []
    for q in asked:
        got = by_id.get(q.id) or {}
        row = {"id": q.id, "answer": got.get("answer"),
               "note": str(got.get("note") or "")[:NOTE_MAX]}
        if row["answer"] not in q.options:
            row.update(answer="unknown", coerced=True)
        out.append(row)
    return out


def supplement(research: dict, card: dict, *, claude: Claude | None = None,
               types: tuple[mt.MatchType, ...] | None = None) -> dict | None:
    """一份研究 + 系统一的卡 → 补充考虑；没有过门槛的类或没有追问 → None（不调模型）。"""
    table = mt.TYPES if types is None else types
    flagged = [t for t in card.get("flagged") or []]
    asked = mt.followups_for(flagged, types=table)
    if not asked:
        return None
    names = {t.id: t.name for t in table}
    probs = card.get("probs") or {}
    stdin = json.dumps({
        "match": research.get("name"),
        "state": state_text(research),
        "stance": research.get("stance"),
        "system_one": [{"type": names[i], "p": probs.get(i)} for i in flagged if i in names],
        "questions": [{"id": q.id, "text": q.text, "options": list(q.options)} for q in asked],
    }, ensure_ascii=False)
    code, text = (claude or _claude_cli)(PROMPT, stdin)
    if code != 0:
        raise ValueError(f"补充考虑退出码 {code}")
    doc = _first_json(text)
    changed = doc.get("stance_changed") is True
    to, reason = doc.get("changed_to"), str(doc.get("reason") or "").strip()
    notes = []
    if changed and (to not in mt.FACES or not reason):
        changed, notes = False, ["stance_change_dropped"]
    out = {"types_version": card.get("version"), "flagged": flagged,
           "answers": _answers(doc, asked), "stance_changed": changed,
           "changed_to": to if changed else None, "reason": reason if changed else ""}
    if notes:
        out["notes"] = notes
    return out


def needs_supplement(research_path: Path) -> bool:
    """有系统一的卡、且这份研究（按 captured_at）还没补问过。"""
    if not card_path(research_path).exists():
        return False
    side = sidecar_path(research_path)
    if not side.exists():
        return True
    done = json.loads(side.read_text(encoding="utf-8"))
    research = json.loads(research_path.read_text(encoding="utf-8"))
    return done.get("research_captured_at") != research.get("captured_at")


def run_file(research_path: Path, *, now: str, claude: Claude | None = None,
             types: tuple[mt.MatchType, ...] | None = None) -> dict | None:
    """补问一份研究并落侧车；没有卡或没有可问的 → None。失败抛 ValueError、不落盘。"""
    card_file = card_path(research_path)
    if not card_file.exists():
        return None
    research = json.loads(research_path.read_text(encoding="utf-8"))
    card = json.loads(card_file.read_text(encoding="utf-8"))
    doc = supplement(research, card, claude=claude, types=types)
    if doc is None:
        return None
    doc = {"research": research_path.name, "research_captured_at": research.get("captured_at"),
           "answered_at": now, **doc}
    sidecar_path(research_path).write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
    return doc
