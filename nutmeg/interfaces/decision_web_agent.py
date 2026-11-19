"""总台的路由（类 Super-agent 完整改造 W3，2026-11-19；前身是 S3 的线程页 `/agent`）。

`/` 是应用的首页：「等你」置顶、一线程一卡带下一步、一个输入框。页面不判、不算，只排版——
卡全来自 `nutmeg.agent.cards.brief`（与 `nutmeg agent brief` 同一实现），「等你」与每张卡的
下一步在这里从卡的通用字段推出（线程种类不写死：没见过的种类只是没有跳转）。

读接口只读（不桥内核、不起作业、不落账、不建库），读不出只进 `errors`、不 500：
- `/api/agent` → {now, cards[+href, href_label, actions], waiting, dispatch_on, router,
  errors}；
  `router` 读路由心跳：在跑 / 没装载或没在跑 / 读不到，三种之一；页面开着时定期重取；
- `/api/agent/timeline/{thread}?limit=` → 最近 limit 条事件（1–200），旧→新；
- `/api/agent/say` → 最近说过的话与分诊结局、今天网页已说几条；
- `/api/agent/dispatch?verb=&thread=` → 白名单派发的预览（`dispatch.request(dry_run=True)`）。

写接口两个，都过全局的同源校验与密码门（非本机必须已登录）：
- `POST /action/say {text}` → 记一条 `human.message`（渠道 web，与 `nutmeg agent say --channel web`
  逐键相同；这不是签字）。慢路径没开时照实说「不会自动回复」。每天上限同 `asks.DAILY_CAP`；
- `POST /action/dispatch {verb, thread}` → `dispatch.request`：只写一条请求，路由复核后才起作业；
  派发开关没开时它自己会拒，这里不绕过任何校验。回执带上当时的路由状态（不再是一句固定提示）。
"""
from __future__ import annotations

import json
import re
import shlex
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from nutmeg.interfaces.decision_web_shell import app_now

TIMELINE_MAX = 200
SAY_LOG = 8                     # 总台上列最近几条说过的话
CHANNEL = "web"
VERB_LABELS = {"research-run": "补研究", "refresh": "刷新判读", "fact-check": "核验"}
# 线程键的头 → (跳转, 按钮上的字)；`{rest}` 是冒号后那段，过了格式才拼进路径
_LINKS: dict[str, tuple[str, str, str | None]] = {
    "zucai": ("/issue/{rest}", "打开期页", r"\d{5}"),
    "jczq": ("/jczq/{rest}", "打开竞彩页", r"\d{4}-\d{2}-\d{2}"),
    "wallet": ("/ledger/{rest}", "看账房", r"\d{4}-\d{2}"),
    "inbox": ("/inbox", "去待签", None),
    "ops": ("/runs", "看作业进度", None),
    "slips": ("/ledger", "看账房", None),
    "slip": ("/ledger", "看账房", None),
    "exps": ("/lab", "看实验室", None),
    "exp": ("/lab", "看实验室", None),
}


def _link(thread: str) -> tuple[str | None, str | None]:
    head, _, rest = str(thread).partition(":")
    found = _LINKS.get(head)
    if found is None:
        return None, None
    url, label, pattern = found
    if pattern is None:
        return url, label
    return (url.format(rest=rest), label) if re.fullmatch(pattern, rest) else (None, None)


def left_text(left: timedelta) -> str:
    """剩余时间给人看的写法：≥1 天写到小时，否则写到分。"""
    minutes = max(0, int(left.total_seconds() // 60))
    days, hours, mins = minutes // 1440, minutes % 1440 // 60, minutes % 60
    if days:
        return f"剩 {days} 天" + (f" {hours} 小时" if hours else "")
    if hours:
        return f"剩 {hours} 小时" + (f" {mins} 分" if mins else "")
    return f"剩 {mins} 分"


def _short_ref(ref: str, root) -> str:
    """卡上的文件指针写成相对数据根的路径：手机上一条绝对路径要占三行。"""
    if root is None:
        return ref
    try:
        return str(Path(ref).resolve().relative_to(Path(root).resolve()))
    except (OSError, ValueError):
        return ref


def desk_view(found: list, *, now: datetime, root=None) -> tuple[list[dict], list[dict]]:
    """卡 → (带下一步的卡, 「等你」行)。
    等你的排法：还没到的截止在前（升序）、已过的其次、没有截止的最后。"""
    from nutmeg.agent.dispatch import VERBS
    from nutmeg.decision.bj_time import parse_bj

    out, waiting = [], []
    for order, card in enumerate(found):
        row = card.to_dict()
        row["refs"] = [_short_ref(str(ref), root) for ref in row.get("refs") or []]
        href, label = _link(card.thread)
        due = parse_bj(card.deadline) if card.deadline else None
        open_ = due is not None and due > now
        row["href"], row["href_label"] = href, label
        row["actions"] = ([{"verb": verb, "label": VERB_LABELS.get(verb, verb), "desc": spec.desc}
                           for verb, spec in VERBS.items()]
                          if open_ and str(card.thread).startswith("zucai:") else [])
        out.append(row)
        rank = (0, due.timestamp()) if open_ else (1, due.timestamp()) if due else (2, 0.0)
        for text in card.waiting:
            waiting.append((rank, order, {
                "thread": card.thread, "title": card.title, "text": text,
                "deadline": card.deadline, "left": left_text(due - now) if open_ else None,
                "href": href, "href_label": label}))
    waiting.sort(key=lambda item: item[:2])
    return out, [item[2] for item in waiting]


def router_state(root, *, now: datetime) -> dict[str, Any]:
    """路由心跳 → {state, at, text}，只读。state 三种：
    `running` 心跳新鲜；`down` 没有心跳或心跳过期（没装载或没在跑，派发了也不会开工）；
    `unknown` 心跳文件读不到。新鲜的阈值就是看门狗判路由停跳的那个常量。"""
    from nutmeg.agent.router import HEARTBEAT
    from nutmeg.agent.watchdog import HEARTBEAT_STALE
    from nutmeg.decision.bj_time import parse_bj

    path = Path(root) / "agent" / HEARTBEAT
    try:
        if not path.exists():
            return {"state": "down", "at": None,
                    "text": "路由没装载或没在跑（没有心跳）：派发了也不会开工。"}
        beat = json.loads(path.read_text(encoding="utf-8"))
        raw = beat.get("at") if isinstance(beat, dict) else None
        at = parse_bj(raw)
        if at is None:
            raise ValueError("心跳文件里没有可读的时刻")
        fresh = now - at <= HEARTBEAT_STALE
    except Exception as exc:  # noqa: BLE001 —— 读不到就说读不到，不猜成在跑或没在跑
        return {"state": "unknown", "at": None,
                "text": f"路由状态读不到（{exc!r}）：派发了会不会开工不知道。"[:200]}
    stamp = at.strftime("%m-%d %H:%M")
    if fresh:
        return {"state": "running", "at": str(raw), "text": f"路由在跑：上次心跳 {stamp}。"}
    minutes = int(HEARTBEAT_STALE.total_seconds() // 60)
    return {"state": "down", "at": str(raw),
            "text": (f"路由没在跑（最后一次心跳 {stamp}，超过 {minutes} 分钟没有新的）："
                     "派发了也不会开工。")}


def _bad(error: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"ok": False, "error": error}, status_code=status)


def register_agent_routes(app: FastAPI, templates) -> None:
    def _root() -> Path:
        return Path(app.state.data_dir)

    @app.get("/")
    def desk_page(request: Request):
        return templates.TemplateResponse(request, "decision/desk.html", {"title": "总台"})

    @app.get("/agent")
    def agent_page():
        return RedirectResponse(url="/", status_code=307)       # 线程页并进总台

    @app.get("/api/agent")
    def agent_api() -> dict:
        from nutmeg.agent import cards, slow

        now = app_now(app)
        shown: list[dict] = []
        waiting: list[dict] = []
        errors: list[str] = []
        try:
            shown, waiting = desk_view(cards.brief(_root(), now=now), now=now, root=_root())
        except Exception as exc:  # noqa: BLE001 —— 读不出要看得见，不能读成「没有线程」
            errors.append(f"线程卡读取失败：{exc!r}"[:200])
        try:
            dispatch_on = slow.enabled(_root(), "dispatch")
        except Exception as exc:  # noqa: BLE001
            dispatch_on = False
            errors.append(f"派发开关读取失败：{exc!r}"[:200])
        return {"now": now.isoformat(timespec="minutes"), "cards": shown, "waiting": waiting,
                "dispatch_on": dispatch_on, "router": router_state(_root(), now=now),
                "errors": errors}

    @app.get("/api/agent/timeline/{thread}")
    def agent_timeline(thread: str, limit: int = 50) -> dict:
        from nutmeg.agent import events

        try:
            rows = events.thread_events(_root(), thread, limit=max(1, min(limit, TIMELINE_MAX)))
            errors: list[str] = []
        except Exception as exc:  # noqa: BLE001 —— 事件账坏了也只进 errors
            rows, errors = [], [f"事件账读取失败：{exc!r}"[:200]]
        return {"thread": thread, "errors": errors,
                "events": [{"at": e.occurred_at, "topic": e.topic, "source": e.source,
                            "payload": e.payload} for e in rows]}

    # ── 说一句 ───────────────────────────────────────────────────────────────
    def _said_today(now: datetime) -> int:
        """今天（北京日）从网页记下的话。只读；没有账 → 0。"""
        from nutmeg.agent import events
        from nutmeg.decision import asks

        day = now.date().isoformat()
        return sum(1 for e in events.recent(_root(), "human.message", limit=asks.DAILY_CAP * 10)
                   if e.occurred_at[:10] == day and e.payload.get("channel") == CHANNEL)

    @app.get("/api/agent/say")
    def say_log() -> dict:
        from nutmeg.agent import events, slow
        from nutmeg.decision import asks

        now = app_now(app)
        out: dict[str, Any] = {"auto": False, "used": 0, "cap": asks.DAILY_CAP, "messages": [],
                               "errors": []}
        try:
            out["auto"] = slow.enabled(_root(), "human")
            done = {e.payload.get("seq"): e for e in
                    reversed(events.recent(_root(), "triage.done", limit=50))}
            for e in events.recent(_root(), "human.message", limit=SAY_LOG):     # 新的在前
                verdict = done.get(e.sequence)
                outcome = None if verdict is None else {
                    "at": verdict.occurred_at,
                    **{k: verdict.payload.get(k) for k in ("kind", "verb", "reply", "reason")}}
                out["messages"].append({
                    "seq": e.sequence, "at": e.occurred_at,
                    "text": str(e.payload.get("text") or ""),
                    "channel": str(e.payload.get("channel") or ""), "outcome": outcome})
            out["used"] = _said_today(now)
        except Exception as exc:  # noqa: BLE001 —— 事件账坏了也只进 errors
            out["messages"] = []
            out["errors"].append(f"事件账读取失败：{exc!r}"[:200])
        return out

    @app.post("/action/say")
    def say_post(payload: dict = Body(...)) -> Any:  # noqa: B008
        """记一条 human.message（渠道 web）。与 `nutmeg agent say` 写的是同一种事件——
        线程 chat、来源 say:<渠道>、payload 四个键；测试把两边钉成逐键相同。"""
        from nutmeg.agent import events, slow
        from nutmeg.decision import asks

        text = payload.get("text")
        if not isinstance(text, str) or not text.strip():
            return _bad("说点什么再发")
        now = app_now(app)
        try:
            said = _said_today(now)
            if said >= asks.DAILY_CAP:
                return _bad(f"今天已在总台说了 {said} 条，到每日上限 {asks.DAILY_CAP}，明天再说")
            row = events.say(_root(), text, channel=CHANNEL,
                             occurred_at=now.isoformat(timespec="seconds"))  # 与每日上限同一只钟
            auto = slow.enabled(_root(), "human")
        except Exception as exc:  # noqa: BLE001 —— 没记上就照实说，不能回「已记下」
            return _bad(f"没记上：{exc!r}"[:200], status=500)
        note = ("已转分诊，约 1 分钟后回到这里看。" if auto
                else "已记下。自动分诊还没开，不会自动回复。")
        return {"ok": True, "seq": row.sequence, "auto": auto, "note": note}

    # ── 白名单派发：预览只读，真派发只写一条请求 ───────────────────────────────
    def _dispatch(verb: Any, thread: Any, *, dry_run: bool) -> Any:
        from nutmeg.agent import dispatch, slow

        if not isinstance(verb, str) or verb not in dispatch.VERBS:
            return _bad(f"不在白名单：只能派 {'、'.join(dispatch.VERBS)}")
        if not isinstance(thread, str) or not dispatch.THREAD_RE.fullmatch(thread):
            return _bad("线程键不合法：只收 zucai:<五位期号>")
        now = app_now(app)
        try:
            action = dispatch.request(_root(), verb, thread, origin=CHANNEL, now=now,
                                      dry_run=dry_run)
            can_confirm = slow.enabled(_root(), "dispatch")
        except dispatch.DispatchError as exc:
            return _bad(str(exc))
        except Exception as exc:  # noqa: BLE001
            return _bad(f"派发读不出：{exc!r}"[:200], status=500)
        commands = [shlex.join(["nutmeg", *argv]) for argv in action.commands]
        router = router_state(_root(), now=now)
        return {"ok": True, "dry": dry_run, "verb": verb, "thread": thread, "key": action.key,
                "label": VERB_LABELS.get(verb, verb), "desc": dispatch.VERBS[verb].desc,
                "commands": commands, "can_confirm": can_confirm,
                # 开关没开时 `agent dispatch` 自己也只肯 --dry-run：给 Jun 的是能直接跑的那几条
                "cli": " && ".join(f"uv run {c}" for c in commands),
                "router": router,
                "note": ("只看不做：确认后才记请求。" if dry_run
                         else "请求已记，路由复核后才起作业。" + router["text"])}

    @app.get("/api/agent/dispatch")
    def dispatch_preview(verb: str = "", thread: str = "") -> Any:
        return _dispatch(verb, thread, dry_run=True)

    @app.post("/action/dispatch")
    def dispatch_post(payload: dict = Body(...)) -> Any:  # noqa: B008
        return _dispatch(payload.get("verb"), payload.get("thread"), dry_run=False)
