"""单队联网研究：每支队一次无人值守会话，更新常设画像和当前状态（Jun 2026-12-22 冬歇整轮更新）。

和每场研究（`research_runner`）分开：那边答的是「这一场」，这里只答「这支队现在是什么样」。
复用：无人值守会话与遥测（`claude_models.run_claude_json`）、原句在页核验（`research_sources`）、
取代校验与留痕（`profile_notes.vet_research_supersedes`、`write_notes`、`SUPERSEDE_LOG`）。

三步分开，花钱的和写库的各要一个开关（命令 `decision-profile-team-research`）：
1. `research_team`：开会话，原始产出连同会话记录里核到的模型、出现过的网址落
   `<data-dir>/team-research/<批次>/<team_id>.json`；已有成品的队跳过（断点续跑）。
2. `plan_team`：对成品做机器校验（缺出处、网址没在会话里出现过、日期不对、写了预测的逐条拒），
   算出要写的笔记和会被取代的旧笔记。纯函数，不写库；校验改了不必重新研究。
3. `apply_team`：落库。同内容重复写跳过；库里更新的（人工、终审、更晚的研究）不盖。
"""
from __future__ import annotations

import json
import os
import plistlib
import re
import subprocess
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from nutmeg.decision.bj_time import BJ
from nutmeg.decision.files import locked, read_json, write_text_atomic
from nutmeg.decision.profile_notes import (
    CONFIRMS_COACH,
    STANDING,
    TIMELY,
    assess_notes,
    base_key,
)

MODEL = "claude-opus-5-6"
"""写死、不回退：撞用量上限就停，不换模型（Jun 2026-12-22）。"""
PROMPT_VERSION = 3
"""3＝第一段 9 队之后的五条改进（协调者 2026-12-22 定）；那 9 队的成品是第 2 版。"""
SOURCE_PREFIX = "team-research/"
WINTER_OPENS = date(2027, 1, 1)
"""这天之前不查冬窗（没有官宣可查）；开窗后要补一轮。"""
MAX_TURNS = "40"
TIMEOUT_S = 1200
SESSION_BUDGET_USD = 5.0
"""单个会话的花费上限，防跑飞；按 12 月实测一场约 1.3 美元。"""
MAX_BATCH_USD = 250.0
MAX_WEEK_PCT = 88

LEAGUES: dict[str, str] = {
    "eng-premier": "英超", "esp-laliga": "西甲", "ita-seriea": "意甲", "ger-bundesliga": "德甲",
    "fra-ligue1": "法甲", "eng-championship": "英冠", "ger-bundesliga2": "德乙",
    "fra-ligue2": "法乙", "ned-eerste-divisie": "荷乙",
}
"""足彩常见联赛：近 30 期（26159–26188）出现 10 次以上的国内联赛。"""
DUPLICATES = {"ned-jong-psv-u21": "和 ned-jong-psv（埃因霍温青年队）是同一支队"}

# ── 栏目 ─────────────────────────────────────────────────────────────────────
# 名 → (笔记正文开头, 类, 族, 有效天数, 最多几条)。有效天数 None＝常设，或沿用该族现有的有效期。
# 除 coach / availability 外都用自己的族名：`rotation`、`schedule_load` 若并进现有的首发族、
# 赛程族，会把那两族里更具体的旧笔记（门将状态、某场赛程）一起挤出研究提示。
SLOTS: dict[str, tuple[str, str, str, int | None, int]] = {
    "coach": ("主帅", STANDING, "coach", None, 3),
    "system_profile": ("体系与常用阵型", STANDING, "system_profile", None, 3),
    "style_profile": ("打法", STANDING, "style_profile", None, 4),
    "strengths": ("强项", STANDING, "strengths", None, 3),
    "weaknesses": ("短板", STANDING, "weaknesses", None, 3),
    "home_away_traits": ("主客场差别", STANDING, "home_away_traits", None, 2),
    "season_goal": ("本季目标与处境", STANDING, "season_goal", None, 3),
    "squad_changes": ("本季阵容变化", STANDING, "squad_changes", None, 6),
    "availability": ("伤停与停赛", TIMELY, "availability", None, 12),
    "rotation": ("轮换与近期首发变化", TIMELY, "rotation", 21, 3),
    "winter_window": ("冬窗已官宣", TIMELY, "winter_window", 30, 8),
    "schedule_load": ("赛程负担", TIMELY, "schedule_load", 14, 4),
}
REPLACES: dict[str, frozenset[str]] = {
    "system_profile": frozenset({"coach_system"}),
    "squad_changes": frozenset({"cohesion", "summer_window"}),
}
"""哪一栏可以点名取代哪几族旧笔记。主帅不在这里：带日期的主帅记录本来就取代更旧的那条。
纯数字的几族（上季战绩、主客场、进攻产出、防线、中轴）归近况数字与名单刷新两条命令，不归这里。"""
MAX_TIMELY_AGE = 45
"""伤停、轮换一条事实最老多少天：与长伤的有效期同口径，再老的必须重新找到近期出处。
赛程负担和冬窗不受这条限制：10 月就出局的杯赛到现在仍是出局。"""
AGE_LIMITED = frozenset({"availability", "rotation"})
NEEDS_NUMBER = frozenset({"strengths", "weaknesses", "home_away_traits"})
_FORBIDDEN = re.compile(r"赔率|盘口|投注|下注|让球(?![队员更权])|大小球|胜率预测"
                        r"|预计(?:取胜|会赢|能赢)"
                        r"|有望(?:取胜|赢下|全取)|值得(?:一搏|看好)|看好.{0,6}(?:赢|胜|不败)")
_EMPTY = re.compile(r"状态(?:很|非常|极)?(?:好|差|佳|火热|低迷|不佳|出色)|士气(?:高涨|低落)")


def preseason_cutoff(today: date) -> date:
    """「季前、季初写的」分界：本赛季的 9 月 15 日（与 2026-12-22 家底盘点同一条线）。"""
    return date(today.year if today.month >= 7 else today.year - 1, 9, 15)


# ── 提示 ─────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """你是足球资料研究员。任务：联网查清一支球队**现在**是什么样，只写有出处的事实。
你只有 WebSearch 和 WebFetch 两个工具。只输出一个 JSON 对象，前后不要任何文字。

## 规矩
1. 每一条都要有出处：`url` 是你在本次会话里真的搜到或打开过的完整网址，`quote` 是支撑它的原句
   （原文语言，不超过 40 个词），`date` 是那篇报道或那场比赛的日期（YYYY-MM-DD）。没有出处的不要写。
2. 查不到就放进 `missing`，写明查过什么。不许猜，不许用记忆补——你的知识可能过期一个赛季。
3. 只写事实。不写赛果预测、投注或赔率、「状态很好 / 很差」这类评语。荐彩站不能当出处。
4. `text` 用中文，一条只说一件事，不超过 90 个字；人名用拉丁字母拼写。阵型、比分、场次写具体数字。
5. 搜索和打开网页合计大约 12–16 次。优先：俱乐部官网、联赛官网、当地体育媒体的赛前发布会和伤停报道、
   本赛季的战术分析、维基百科本赛季页面（主帅、转会、赛程）。够答完各栏就停。
6. 赛程表、积分榜、首发名单、转会表也是出处：把那一行原样抄进 `quote`（如 "26 Dec Charlton (A)"）。
   可以自己数场次、累加比分，`text` 里写明「按赛程页逐场数，截至某日」。
7. 伤停必须来自最近两周的报道或伤停名单页；早先报道过的伤，要确认现在仍缺阵才写。

## 栏目（每栏是一个数组，元素是 {"text", "as_of", "sources": [{"url", "quote", "date"}]}）
`as_of`＝这条事实截至哪天成立（不晚于今天）。
常设：
每栏先写最要紧的，超过上限的会被丢掉。
- `coach`（最多 3 条）：现任主帅是谁、何时上任。
  `as_of` 用最近一次能证明其仍在任的日期（比如最近的发布会）。
- `system_profile`（最多 3 条）：本赛季实际用的阵型和场次，中途换过就写何时换成什么；
  没有现成统计就写最近几场首发名单上的阵型，写明是哪几场。
- `style_profile`（最多 4 条）：控球还是转换、压迫高低、定位球攻防、主要从哪里进攻得分。
- `strengths` / `weaknesses`：各最多 3 条，每条必须带本赛季的比赛（日期、对手、比分）或数据。
- `home_away_traits`（最多 2 条）：输入写明「近况数字：已有」的，只写打法上的主客差别（阵型、压迫、
  控球、用人），不重复主客场胜平负和进失球，查不到就放进 `missing`；写明「近况数字：没有」的，
  写主客场各自的场次、胜平负、进失球（按赛程页逐场数），再写打法差别。
- `season_goal`（最多 3 条）：俱乐部公开的目标，和现在的积分榜处境（名次、积分、已赛场次）。
- `squad_changes`（最多 6 条，同类的并成一条）：夏窗进出里谁成了主力、谁走了留下什么空缺；
  名单延续了多少。
时效：
- `availability`（最多 12 条）：一人一条——谁、什么伤或停赛、预计何时回来（没查到就写「未公布」）。
  只写现在仍不能出场或存疑的；已经伤愈复出、进了比赛名单的不写。
- `rotation`（最多 3 条）：最近几场首发变化、轮换习惯。
- `winter_window`（最多 8 条）：冬窗**已官宣**的进出。只有传闻的不写；还没有官宣就放进 `missing`。
  输入写明「冬窗：窗口未开」的，不要搜，给空数组，在 `missing` 里写「窗口未开」。
- `schedule_load`（最多 4 条）：国内杯赛还在不在、冬歇前后的比赛密度和下一场日期。
  欧战必须单独写一条：还在（哪项、排名、剩余场次）、已出局，或「无欧战」（出处用本赛季页面上的
  参赛项目或赛程表）。

## 旧笔记
输入里会列出画像库里的旧笔记，每条带 [键]。它们可能过期，不能当出处。
- `coach_status`：和旧笔记里的主帅是同一人写 "same"，换了人写 "changed"，旧笔记没写主帅写 "new"。
- `supersedes`：你查到的新情况足以替换某条旧笔记时，把键写在对应栏目下：
  `system_profile` 只能替换 coach_system_*，`squad_changes` 只能替换 cohesion_* 和 summer_window_*。
  没查到新情况就不要写。写清了夏窗谁进谁出、新援首发了多少场，就足以替换 cohesion_*，
  不需要新的名单延续比例。
- `outdated`：别的旧笔记里你查到已经不成立的，列出键、哪里不成立、出处网址，由人处理。

## 输出
{"team": str, "coach_name": str, "coach_status": "same|changed|new",
 "notes": {"coach": [...], "system_profile": [...], ...上面 12 栏，查不到的给空数组},
 "supersedes": {"system_profile": [键], "squad_changes": [键]},
 "missing": [{"slot": 栏目名, "tried": 查过什么}],
 "outdated": [{"key": 键, "why": str, "url": str}]}
"""


def has_form_facts(team, today: date) -> bool:
    """库里有没有现行的本季近况数字（`form_facts`，含主客场战绩）。"""
    return any(r.current and r.family == "form_facts"
               for r in assess_notes(team.profile_notes, today))


def build_brief(team, *, league: str, today: date) -> str:
    """一支队的输入：队名、今天、画像库里现行的常设旧笔记（时效笔记不给，免得把旧伤停抄回来）。"""
    aliases = "、".join(a for a in team.aliases if a not in (team.name_zh, team.name_en))
    lines = [f"今天：{today.isoformat()}（北京时间）", f"球队：{team.name_en}（{team.name_zh}）",
             f"联赛：{league}"]
    if aliases:
        lines.append(f"别名：{aliases}")
    lines.append("近况数字：" + ("已有（主客场战绩、进失球不用再写）" if has_form_facts(team, today)
                              else "没有"))
    if today < WINTER_OPENS:
        lines.append("冬窗：窗口未开")
    old = [r for r in assess_notes(team.profile_notes, today) if r.current and not r.timely]
    lines.append("\n画像库里的旧笔记：" + ("" if old else "无（这支队从来没写过）"))
    lines += [f"[{r.note.get('key')}]（{r.as_of}）{str(r.note.get('note') or '')[:400]}"
              for r in old]
    return "\n".join(lines)


# ── 会话记录：实际模型、出现过的网址 ────────────────────────────────────────────

def find_transcript(session_id: str) -> Path | None:
    root = Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser()
    return next(iter((root / "projects").glob(f"*/{session_id}.jsonl")), None)


def _url_key(url: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", str(url).split("#")[0]).rstrip("/").lower()


def read_transcript(path: Path | None) -> dict:
    """会话记录 → {"models": {模型: 回合数}, "opened": [网址键], "seen": 工具结果全文（小写）}。
    `opened` 只收打开成功的；`seen` 用来认「搜到过、没打开」的网址。"""
    out: dict = {"models": {}, "opened": [], "seen": ""}
    if path is None:
        return out
    calls: dict[str, str] = {}
    seen: list[str] = []
    turns: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        message = row.get("message") if isinstance(row, dict) else None
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        if row.get("type") == "assistant":
            model = str(message.get("model") or "?")
            if model != "<synthetic>":       # CLI 自己插的提示行，不是模型回合
                turns[str(message.get("id") or row.get("uuid"))] = model
            for block in blocks:
                if block.get("type") == "tool_use" and block.get("name") == "WebFetch":
                    calls[str(block.get("id"))] = str((block.get("input") or {}).get("url") or "")
        for block in blocks:
            if block.get("type") != "tool_result":
                continue
            seen.append(json.dumps(block.get("content"), ensure_ascii=False))
            url = calls.get(str(block.get("tool_use_id")))
            if url and not block.get("is_error"):
                out["opened"].append(_url_key(url))
    for model in turns.values():
        out["models"][model] = out["models"].get(model, 0) + 1
    out["seen"] = "\n".join(seen).lower()
    return out


def cited_urls(doc: dict) -> list[str]:
    urls = [str(s.get("url") or "") for items in (doc.get("notes") or {}).values()
            if isinstance(items, list) for item in items if isinstance(item, dict)
            for s in item.get("sources") or [] if isinstance(s, dict)]
    return list(dict.fromkeys(u for u in urls if u))


def url_states(doc: dict, transcript: dict) -> dict[str, str]:
    """引用的每个网址：opened（打开过）/ searched（只在搜索结果里出现过）/ absent（会话里没有）。"""
    opened = set(transcript["opened"])
    return {url: "opened" if _url_key(url) in opened
            else "searched" if _url_key(url) in transcript["seen"] else "absent"
            for url in cited_urls(doc)}


# ── 机器校验 ───────────────────────────────────────────────────────────────────

def _day(text) -> date | None:
    try:
        return date.fromisoformat(str(text or "")[:10])
    except ValueError:
        return None


def _vet_item(slot: str, item, *, states: dict[str, str], today: date,
              needs_number: frozenset[str] = NEEDS_NUMBER) -> tuple[dict | None, str]:
    """一条 → (收下的, 拒的理由)。"""
    from nutmeg.decision.research_sources import TIPSTER_SITES, site_of

    if not isinstance(item, dict) or not str(item.get("text") or "").strip():
        return None, "没有正文"
    text = str(item["text"]).strip().rstrip("。；; ")
    sources = [s for s in item.get("sources") or [] if isinstance(s, dict)
               and str(s.get("url") or "").startswith("http")]
    if not sources:
        return None, "缺出处"
    known = [s for s in sources if states.get(str(s["url"])) in ("opened", "searched")]
    if not known:
        return None, "出处网址没在会话里出现过"
    day = _day(item.get("as_of")) or max(
        (d for d in (_day(s.get("date")) for s in known) if d), default=None)
    if day is None:
        return None, "没有事实日期"
    if day > today:
        return None, f"事实日期在今天之后（{day}）"
    if slot in AGE_LIMITED and (today - day).days > MAX_TIMELY_AGE:
        return None, f"时效事实太旧（{day}）"
    if slot not in AGE_LIMITED and day < date(preseason_cutoff(today).year, 6, 1):
        return None, f"不是本赛季的事实（{day}）"
    if _FORBIDDEN.search(text):
        return None, "写了预测或投注"
    if _EMPTY.search(text) and not re.search(r"\d", text):
        return None, "没有事实支撑的评语"
    if slot in needs_number and not re.search(r"\d", text):
        return None, "没有本赛季的比赛或数据"
    if all(site_of(str(s["url"])) in TIPSTER_SITES for s in known):
        return None, "出处只有荐彩或赔率站"
    return {"text": text, "day": day, "sources": known}, ""


def _note(slot: str, items: list[dict], *, run_day: date, source: str) -> dict:
    label, kind, family, valid_days, _ = SLOTS[slot]
    latest = max(i["day"] for i in items)
    text = "；".join(i["text"] + (f"（{i['day']}）" if i["day"] != latest else "") for i in items)
    evidence = list(dict.fromkeys(
        f"{s['url']} ｜ {str(s.get('quote') or '').strip()[:240]}"
        f"（{str(s.get('date') or '日期缺')[:10]}）"
        for i in items for s in i["sources"]))
    note = {"key": f"{slot}_{run_day:%Y_%m_%d}", "note": f"{label}：{text}",
            "evidence": " ; ".join(evidence), "at": latest.isoformat(), "kind": kind,
            "family": family, "source": source}
    if valid_days is not None:
        note["valid_until"] = (latest + timedelta(days=valid_days)).isoformat()
    return note


def vet_product(product: dict) -> dict:
    """成品 → {"notes", "rejected": [{slot, text, reason}], "missing", "outdated"}。不看画像库。"""
    doc, today = product["doc"], date.fromisoformat(product["day"])
    source = f"{SOURCE_PREFIX}{product['batch']}/{product['team_id']}.json"
    out: dict = {"notes": [], "rejected": [],
                 "missing": [m for m in doc.get("missing") or [] if isinstance(m, dict)],
                 "outdated": [o for o in doc.get("outdated") or [] if isinstance(o, dict)]}
    raw = doc.get("notes") if isinstance(doc.get("notes"), dict) else {}
    # 战绩数字已在近况数字里的队，主客场栏只写打法差别，不强求带数字
    # 没有的队，只要有一条带了数字，其余打法差别也收
    traits = [str(i.get("text") or "") for i in raw.get("home_away_traits") or []
              if isinstance(i, dict)]
    needs = NEEDS_NUMBER - ({"home_away_traits"} if product.get("form_facts")
                            or any(re.search(r"\d+\s*(?:场|战|轮)", x) for x in traits) else set())
    for slot, (_, _, _, _, limit) in SLOTS.items():
        kept = []
        for item in raw.get(slot) or []:
            good, why = _vet_item(slot, item, states=product["url_states"], today=today,
                                  needs_number=needs)
            if good and len(kept) >= limit:
                good, why = None, f"超过 {limit} 条"
            if good:
                kept.append(good)
            else:
                text = item.get("text") if isinstance(item, dict) else item
                out["rejected"].append({"slot": slot, "text": str(text or ""), "reason": why})
        if kept:
            out["notes"].append(_note(slot, kept, run_day=today, source=source))
    return out


# ── 计划与落库 ─────────────────────────────────────────────────────────────────

def _newer_by_hand(notes: list[dict], note: dict, today: date) -> str:
    """伤停这类和现有族共用的栏目：库里现行的人工 / 终审笔记（`availability_<日>`、`…_review`）
    事实日期不早于本条 → 不写。单个球员的笔记不算。"""
    from nutmeg.decision.profile_notes import SKIP_NEWER, _research_source

    for row in assess_notes(notes, today):
        if (row.current and row.family == note["family"] and row.as_of is not None
                and str(row.note.get("key") or "").startswith(f"{row.family}_20")
                and not _research_source(row.note)
                and row.as_of >= date.fromisoformat(note["at"])):
            return f"{SKIP_NEWER}（人工或终审写的 {row.note.get('key')}，{row.as_of}）"
    return ""


def plan_team(team, product: dict, *, today: date | None = None) -> dict:
    """成品 + 库里现有笔记 → {"notes", "rejected", "skipped", "superseded", "log", ...}。不写库。

    `superseded`＝写完后不再进研究提示的旧笔记（点名取代的，和按现有规则自动被取代的）。"""
    from nutmeg.decision.entities import merge_profile_notes
    from nutmeg.decision.profile_notes import (
        _same,
        keep_newer,
        research_coach_mark,
        research_landed_at,
        stamp_superseded,
        supersede_log_entry,
        vet_research_supersedes,
    )

    doc, run_day = product["doc"], date.fromisoformat(product["day"])
    today = today or run_day
    existing = [n for n in team.profile_notes if isinstance(n, dict)]
    by_key = {str(n.get("key") or ""): n for n in existing}
    vetted = vet_product(product)
    plan = {"team_id": team.id, "notes": [], "skipped": [], "log": [], "unchanged": 0,
            **{k: vetted[k] for k in ("rejected", "missing", "outdated")}}
    landed = research_landed_at({"captured_at": product["finished_at"]})
    families = {str(r.note.get("key") or ""): r for r in assess_notes(existing, today)}
    has_coach = any(n["family"] == "coach" for n in vetted["notes"])
    asked = doc.get("supersedes") if isinstance(doc.get("supersedes"), dict) else {}
    for note in vetted["notes"]:
        slot = base_key(note["key"])
        status = str(doc.get("coach_status") or "")
        confirms = {"same": str(doc.get("coach_name") or ""), "changed": False}.get(status)
        if slot == "coach":
            mark = research_coach_mark(confirms, evidence=note["evidence"][:200],
                                       origin=note["source"])
            if mark:
                note[CONFIRMS_COACH] = mark
        requested, wrong = [], []
        for key in asked.get(slot) or []:
            row = families.get(str(key))
            if row is None or row.family not in REPLACES.get(slot, frozenset()):
                wrong.append({"key": str(key), "reason": "这一栏不管这类旧笔记"})
            elif row.as_of is None or row.as_of >= preseason_cutoff(today):
                wrong.append({"key": str(key), "reason": "不是季前、季初写的"})
            elif row.family == "coach_system" and not has_coach:
                wrong.append({"key": str(key), "reason": "本次没查到主帅，取代了就没有主帅记录"})
            else:
                requested.append(str(key))
        checked = vet_research_supersedes(existing, note, requested)
        checked["dropped"] += wrong
        if checked["accepted"]:
            note["supersedes"] = checked["accepted"]
        prior = by_key.get(note["key"])
        if prior is not None and _same(prior, note):
            plan["unchanged"] += 1
            continue
        why = keep_newer(prior, note, landed) or _newer_by_hand(existing, note, today)
        if why:
            plan["skipped"].append(f"{note['key']}：{why}")
            continue
        entry = supersede_log_entry(
            entity_id=team.id, cls="Team", key=note["key"], at=note["at"],
            origin=note["source"], day=product["day"],
            requested=[*requested, *(w["key"] for w in wrong)], vetted=checked,
            family=note["family"], confirms_coach=confirms)
        if entry:
            if status == "new":      # 库里本来就没有主帅记录，不存在「没写是否同一主帅」
                entry["needs_review"] = [r for r in entry["needs_review"] if "同一主帅" not in r]
            plan["log"].append(entry)
        plan["notes"].append(note)
    after = merge_profile_notes(existing, plan["notes"])
    for note in plan["notes"]:
        after = stamp_superseded(after, note)
    left = {str(r.note.get("key") or ""): r for r in assess_notes(after, today)}
    plan["superseded"] = [
        {"key": key, "family": row.family, "at": str(row.as_of or ""), "reason": left[key].reason,
         "note": str(row.note.get("note") or "")}
        for key, row in families.items() if row.current and not left[key].current]
    # 写进去就不进提示的（事实日期已过有效期、库里有更新的同族笔记）：留作历史，报出来
    plan["inactive"] = [f"{n['key']}：{left[n['key']].reason}" for n in plan["notes"]
                        if not left[n["key"]].current]
    return plan


def apply_team(store, team_id: str, product: dict, *, today: date | None = None) -> dict:
    """落库：锁内重读这支队、重算计划、写入并留痕。返回计划，`written`＝实际写入条数。"""
    from nutmeg.decision.ontology import Team
    from nutmeg.decision.profile_notes import log_research_supersedes, write_notes

    with store.lock():
        plan = plan_team(store.get(Team, team_id), product, today=today)
        plan["written"] = write_notes(store, team_id=team_id, notes=plan["notes"])
        if plan["written"]:
            log_research_supersedes(store, plan["log"])
    return plan


# ── 一支队的会话 ───────────────────────────────────────────────────────────────

_RATE_LIMITED = re.compile(r"hit your (?:\w+ )?limit|rate[ _-]?limit|\b429\b", re.IGNORECASE)
"""限速的措辞，只在会话失败时认；用量上限另有 `is_limit_failure`。"""


def _parse_doc(text: str) -> dict:
    start = text.find("{")
    if start < 0:
        raise ValueError("没有输出 JSON")
    doc, _ = json.JSONDecoder().raw_decode(text, start)
    if not isinstance(doc, dict) or not isinstance(doc.get("notes"), dict):
        raise ValueError("输出里没有 notes")
    return doc


def claude_session(brief: str, *, session_id: str, effort: str) -> tuple[int, str, dict]:
    """只给两个联网工具；不加载用户级说明、钩子、插件和 MCP，免得把项目或个人信息带进会话。"""
    from nutmeg.decision.claude_models import run_claude_json

    return run_claude_json(
        SYSTEM_PROMPT, brief, model=MODEL, allowed_tools="WebSearch,WebFetch",
        max_turns=MAX_TURNS, timeout=TIMEOUT_S, scrub_session=True,
        extra_argv=("--tools", "WebSearch,WebFetch", "--safe-mode", "--disable-slash-commands",
                    "--strict-mcp-config", "--session-id", session_id,
                    "--max-budget-usd", f"{SESSION_BUDGET_USD:.2f}",
                    *(("--effort", effort) if effort else ())))


def research_team(team, *, league: str, batch: str, today: date, effort: str = "high",
                  session: Callable = claude_session, transcript: Callable = find_transcript,
                  pages: Callable | None = None) -> dict:
    """开一次会话 → 成品。`status`：done / failed / outage（登录失效、用量上限、限速：整轮该停）/
    wrong_model（会话记录里出现别的模型：不收，整轮停）。"""
    from nutmeg.decision.claude_models import is_outage
    from nutmeg.decision.research_sources import check_quotes

    session_id = str(uuid4())
    began = time.monotonic()
    out: dict = {"team_id": team.id, "name": team.name_zh, "league": league, "batch": batch,
                 "day": today.isoformat(), "session_id": session_id,
                 "prompt_version": PROMPT_VERSION, "model_requested": MODEL, "effort": effort,
                 "form_facts": has_form_facts(team, today)}
    code, text, meta, error = -1, "", {}, ""
    try:
        code, text, meta = session(build_brief(team, league=league, today=today),
                                   session_id=session_id, effort=effort)
    except subprocess.TimeoutExpired:
        error = f"超过 {TIMEOUT_S} 秒"
    record = read_transcript(transcript(session_id))
    out |= {"finished_at": datetime.now(BJ).isoformat(timespec="seconds"),
            "seconds": round(time.monotonic() - began, 1), "models": record["models"],
            "model_costs": meta.get("model_costs") or {}, "cost_usd": meta.get("cost_usd"),
            "num_turns": meta.get("num_turns"), "web_searches": meta.get("web_searches"),
            "pages_opened": len(record["opened"]), "output_tokens": meta.get("output_tokens")}
    failed = code != 0 or bool(meta.get("is_error"))
    if not error and failed:
        error = f"退出码 {code} {meta.get('subtype') or ''}：{text[-300:]}"
    if failed and (is_outage(text) or _RATE_LIMITED.search(text)):
        return out | {"status": "outage", "error": error}
    if set(record["models"]) - {MODEL}:
        return out | {"status": "wrong_model", "error": f"会话记录里的模型：{record['models']}"}
    if not error and not record["models"]:
        error = "找不到会话记录，核不了模型和出处"
    if not error:
        try:
            doc = _parse_doc(text)
        except ValueError as exc:
            error = str(exc)
    if error:
        return out | {"status": "failed", "error": error, "raw": text[-4000:]}
    out |= {"status": "done", "doc": doc, "url_states": url_states(doc, record)}
    if pages is not None:           # 原句在不在页面里：只记录，不拒收（译文、动态页都会对不上）
        pairs = [(str(s["url"]), str(s["quote"])) for items in doc["notes"].values()
                 if isinstance(items, list) for item in items if isinstance(item, dict)
                 for s in item.get("sources") or []
                 if isinstance(s, dict) and s.get("url") and s.get("quote")]
        out["quotes"] = check_quotes(pairs, pages(list(dict.fromkeys(u for u, _ in pairs))))
    return out


# ── 闸：额度、花费、定时作业时段 ─────────────────────────────────────────────────

_USAGE = re.compile(r"^\s*(Current .+?):\s*(\d+)% used", re.MULTILINE)


def read_usage() -> dict[str, int]:
    """用量页面上每条额度：{原文标签: 百分比}。长期 token 没有读用量的权限，所以走交互登录。"""
    from nutmeg.decision.claude_models import TOKEN_ENV, claude_bin, claude_env, neutral_cwd

    env = {k: v for k, v in claude_env(scrub_session=True).items() if k != TOKEN_ENV}
    proc = subprocess.run([claude_bin(), "-p", "/usage"], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=90, cwd=neutral_cwd(), env=env,
                          check=False)
    return {label: int(pct) for label, pct in _USAGE.findall(proc.stdout or "")}


MIN_FREE_MEMORY_PCT = 10
"""可用内存低于这个百分比就不开新的队（2026-12-22 17:27 这台机器因内存耗尽崩溃过）。"""


def free_memory_pct() -> int | None:
    """`memory_pressure` 报的可用百分比；没有这个命令、读不出 → None（不拦）。"""
    try:
        proc = subprocess.run(["memory_pressure"], capture_output=True, text=True, timeout=30,
                              check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = re.search(r"free percentage:\s*(\d+)%", proc.stdout or "")
    return int(found[1]) if found else None


PROFILE_JOBS = ("decision.am", "jczq.research", "day.verdict", "day.settle",
                "jczq.research-pm", "decision.pm")
"""会写画像库的定时作业：研究刷新（回写双方状态）和赛后画像。"""
QUIET_BEFORE, QUIET_AFTER = timedelta(minutes=5), timedelta(minutes=15)


def job_times(plist_dir: Path, jobs: Iterable[str] = PROFILE_JOBS) -> list[tuple[int, int]]:
    """这些作业每天的 (时, 分)，读仓里的作业定义。"""
    out = set()
    for job in jobs:
        with (Path(plist_dir) / f"com.nutmeg.{job}.plist").open("rb") as handle:
            slots = plistlib.load(handle).get("StartCalendarInterval") or []
        for slot in slots if isinstance(slots, list) else [slots]:
            out.add((int(slot["Hour"]), int(slot.get("Minute", 0))))
    return sorted(out)


def quiet_until(now: datetime, times: Iterable[tuple[int, int]]) -> datetime | None:
    """现在在不在某个作业的前 5 分钟到后 15 分钟里；在就返回这段（连着的并起来）何时结束。"""
    end = None
    spans = sorted((now.replace(hour=h, minute=m, second=0, microsecond=0) + timedelta(days=d))
                   for h, m in times for d in (0, 1))
    for start in spans:
        if start - QUIET_BEFORE <= (end or now) < start + QUIET_AFTER:
            end = start + QUIET_AFTER
    return end


# ── 整批 ─────────────────────────────────────────────────────────────────────

def batch_dir(data_dir: Path, batch: str) -> Path:
    return Path(data_dir) / "team-research" / batch


def load_product(root: Path, team_id: str) -> dict | None:
    """这支队在本批次里做完的成品；没有 → None（没做成的另存 `<team_id>.failed.json`）。"""
    doc = read_json(root / f"{team_id}.json")
    return doc if isinstance(doc, dict) and doc.get("status") == "done" else None


def spent_usd(root: Path) -> float:
    """本批次累计折算花费（按日志，含没做成的）。会话超时拿不到花费的按单会话上限算。"""
    path = root / "log.jsonl"
    if not path.exists():
        return 0.0
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return sum(SESSION_BUDGET_USD if r.get("cost_usd") is None else float(r["cost_usd"])
               for r in rows if r.get("event") == "research" and r.get("status") != "outage")


def append_log(root: Path, row: dict) -> None:
    root.mkdir(parents=True, exist_ok=True)
    with locked(root / "log.jsonl"), (root / "log.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"logged_at": datetime.now(BJ).isoformat(timespec="seconds"),
                                 **row}, ensure_ascii=False) + "\n")


def run_batch(teams: list[tuple], *, root: Path, research: Callable, on_done: Callable,
              concurrency: int = 2, max_usd: float = MAX_BATCH_USD,
              max_week_pct: int = MAX_WEEK_PCT, usage: Callable = read_usage,
              times: Iterable[tuple[int, int]] = (), now: Callable | None = None,
              sleep: Callable = time.sleep, echo: Callable = print,
              memory: Callable = free_memory_pct) -> dict:
    """逐队开会话。`teams`＝[(Team, 联赛名)]；`on_done(成品)` 在每队做完后立刻调（落库在那里）。

    每开一队之前过闸：花费、周额度（读不出也停）、定时作业时段和可用内存（不行就等）。停线与环境故障只
    拦新的队，已开的跑完。一队失败记日志、继续下一队。返回 {"done", "failed", "left", "stop"}。"""
    now = now or (lambda: datetime.now(BJ))
    times = list(times)
    queue = list(teams)
    report: dict = {"done": [], "failed": [], "left": [], "stop": ""}
    gate = threading.Lock()
    running = [0]

    def blocked() -> str:
        spent = spent_usd(root)
        # 在跑的几队花费还没入账，各按单会话上限预留，保证不越线
        if spent + SESSION_BUDGET_USD * (running[0] + 1) > max_usd:
            return f"累计折算花费 ${spent:.2f}，再开一队可能超过 ${max_usd:.0f}"
        limits = usage()
        append_log(root, {"event": "usage", "limits": limits})   # 事后能看出哪条额度跟着涨
        weeks = {k: v for k, v in limits.items() if "week" in k.lower()}
        if not weeks:
            return "读不出用量页面，不开新的队"
        label, pct = max(weeks.items(), key=lambda kv: kv[1])
        return f"「{label}」已到 {pct}%（停线 {max_week_pct}%）" if pct >= max_week_pct else ""

    def take():
        with gate:
            while queue and not report["stop"]:
                end = quiet_until(now(), times)
                if end is not None:
                    echo(f"定时作业时段，等到 {end:%H:%M}")
                    sleep(max(1.0, (end - now()).total_seconds()))
                    continue
                free = memory()
                if free is not None and free < MIN_FREE_MEMORY_PCT:
                    echo(f"可用内存 {free}%，等一分钟再看")
                    sleep(60.0)
                    continue
                report["stop"] = blocked()
                if report["stop"]:
                    return None
                running[0] += 1
                return queue.pop(0)
        return None

    def worker() -> None:
        while (item := take()) is not None:
            team, league = item
            try:
                product = research(team, league)
            except Exception as exc:  # noqa: BLE001 —— 一队出错不拦别的队
                product = {"team_id": team.id, "status": "failed", "cost_usd": None,
                           "error": f"{type(exc).__name__}: {exc}"}
            suffix = "" if product["status"] == "done" else ".failed"
            write_text_atomic(root / f"{team.id}{suffix}.json",
                              json.dumps(product, ensure_ascii=False, indent=1) + "\n")
            row = {k: product.get(k) for k in (
                "team_id", "status", "seconds", "cost_usd", "models", "model_costs", "num_turns",
                "web_searches", "pages_opened", "session_id", "error")}
            with gate:
                append_log(root, {"event": "research", **row})
                running[0] -= 1
                if product["status"] in ("outage", "wrong_model"):
                    report["stop"] = report["stop"] or str(product.get("error"))
            if product["status"] != "done":
                report["left" if product["status"] == "outage" else "failed"].append(
                    {"team_id": team.id, "error": str(product.get("error"))})
                echo(f"  ✗ {team.id} {product.get('error')}")
                continue
            try:
                on_done(product)
                report["done"].append(team.id)
            except Exception as exc:  # noqa: BLE001
                append_log(root, {"event": "apply_failed", "team_id": team.id, "error": str(exc)})
                report["failed"].append({"team_id": team.id, "error": f"写库失败：{exc}"})

    with locked(root / "run"), ThreadPoolExecutor(max_workers=concurrency) as pool:
        for future in [pool.submit(worker) for _ in range(concurrency)]:
            future.result()
    report["left"] += [{"team_id": team.id, "error": "没开"} for team, _ in queue]
    return report
