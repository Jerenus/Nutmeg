"""线程页的路由（类 Super-agent S3，2026-11-17）：`/agent` 一线程一卡。

只读：不桥内核、不起作业、不落账。卡全来自 `nutmeg.agent.cards.brief`（与 `nutmeg agent brief`
同一实现）；时间线来自事件账 `nutmeg.agent.events.thread_events`，没有账就是空的、不建库。
- `/api/agent` → {now, cards, errors}；
- `/api/agent/timeline/{thread}?limit=` → {thread, events, errors}，最近 limit 条（1–200），旧→新。
读不出只进 `errors`，接口不 500。
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request

from nutmeg.interfaces.decision_web_shell import app_now

TIMELINE_MAX = 200


def register_agent_routes(app: FastAPI, templates) -> None:
    @app.get("/agent")
    def agent_page(request: Request):
        return templates.TemplateResponse(request, "decision/agent.html", {"title": "线程"})

    @app.get("/api/agent")
    def agent_api() -> dict:
        from nutmeg.agent import cards

        now = app_now(app)
        try:
            found, errors = cards.brief(Path(app.state.data_dir), now=now), []
        except Exception as exc:  # noqa: BLE001 —— 读不出要看得见，不能读成「没有线程」
            found, errors = [], [f"线程卡读取失败：{exc!r}"[:200]]
        return {"now": now.isoformat(timespec="minutes"),
                "cards": [card.to_dict() for card in found], "errors": errors}

    @app.get("/api/agent/timeline/{thread}")
    def agent_timeline(thread: str, limit: int = 50) -> dict:
        from nutmeg.agent import events

        try:
            rows = events.thread_events(Path(app.state.data_dir), thread,
                                        limit=max(1, min(limit, TIMELINE_MAX)))
            errors: list[str] = []
        except Exception as exc:  # noqa: BLE001 —— 事件账坏了也只进 errors
            rows, errors = [], [f"事件账读取失败：{exc!r}"[:200]]
        return {"thread": thread, "errors": errors,
                "events": [{"at": e.occurred_at, "topic": e.topic, "source": e.source,
                            "payload": e.payload} for e in rows]}
