"""承重事实的独立检索核验（2026-11-16，试点工具，只记录）。

读者 B 复读同一份证据只能量噪声，加不了信息；文献里引文出错率 3–13%，
而足球研究的前提错误率没人量过。
这里另起一次检索：从研究的事件分级里取最重的三条陈述，**不给原来源**，只给比赛与陈述，
让核验员自己搜一遍，逐条回 confirmed / contradicted / not_found 加它找到的 URL 与原句。
结果写研究文件旁的 `factcheck-<场次>.json`；研究原件只读，不改判断、不进 belief、不拦截。
试点口径：连跑约 10 期（约 420 条）后看「contradicted 占比」与「纠正会不会改变许可」，再议去留。
"""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from nutmeg.decision.claude_models import logic_model, run_claude_json

VERDICTS = ("confirmed", "contradicted", "not_found")
MAX_CLAIMS = 3
_GRADE = {"major": 0, "moderate": 1, "minor": 2}
PROMPT = """你是事实核验员。下面给你一场足球比赛和几条关于它的陈述，每条都是别人写的、未经核实。
对每一条：用 WebSearch / WebFetch 自己找一手或可靠报道核对，不要凭记忆判断。
每条至少搜两次：一次用英文，一次用球队所在国的语言或当地媒体常用的写法（球员名用原文拼写）；
搜到标题相关的页面要打开看正文，再下结论。
- confirmed：找到了说同一件事的来源；
- contradicted：找到了说法相反或明显不符的来源（例如说缺阵的人其实在名单里）；
- not_found：搜过了，没有来源能证实或否定。
只输出一个 JSON 对象，不要别的文字：
{"checks": [{"i": <陈述编号>, "verdict": "confirmed|contradicted|not_found",
             "url": "<你依据的页面完整 URL，没有就空串>", "quote": "<页面里的原句，40 字以内>",
             "published": "<那个页面的发布日期 YYYY-MM-DD，页面上看不到就空串>"}]}
每条陈述都要有一项。不要评价比赛，不要给概率。"""

Claude = Callable[[str, str], tuple]


def _claude_cli(prompt: str, stdin: str) -> tuple[int, str, dict]:
    return run_claude_json(prompt, stdin, model=logic_model(), allowed_tools="WebSearch,WebFetch",
                           max_turns="14", timeout=420)


def claims(research: dict) -> list[dict]:
    """研究里最重的至多三条事件陈述（major → moderate → minor，同级按原顺序）；来源不带。"""
    events = [e for e in ((research.get("strength_balance") or {}).get("events") or [])
              if isinstance(e, dict) and str(e.get("event") or "").strip()]
    ranked = sorted(enumerate(events), key=lambda x: (_GRADE.get(x[1].get("grade"), 3), x[0]))
    return [{"i": i, "side": event.get("side"), "claim": str(event["event"]).strip()}
            for i, (_, event) in enumerate(ranked[:MAX_CLAIMS])]


def _parse(text: str, asked: list[dict]) -> list[dict]:
    start = text.find("{")
    if start < 0:
        raise ValueError("核验员没有输出 JSON")
    doc, _ = json.JSONDecoder().raw_decode(text, start)
    by_i = {c.get("i"): c for c in (doc.get("checks") or []) if isinstance(c, dict)}
    out = []
    for claim in asked:
        check = by_i.get(claim["i"]) or {}
        if check.get("verdict") not in VERDICTS:
            raise ValueError(f"陈述 {claim['i']} 的 verdict 不合法：{check.get('verdict')!r}")
        out.append({**claim, "verdict": check["verdict"], "url": str(check.get("url") or ""),
                    "quote": str(check.get("quote") or "")[:80],
                    "published": str(check.get("published") or "")[:10]})
    return out


def sidecar_path(research_path: Path) -> Path:
    return research_path.with_name(research_path.name.replace("research-", "factcheck-", 1))


def check_file(research_path: Path, *, claude: Claude = _claude_cli,
               now: str | None = None) -> dict | None:
    """核一份研究 → 侧车文档；没有事件陈述 → None（不调模型）。失败抛 ValueError、不落盘。"""
    research = json.loads(research_path.read_text(encoding="utf-8"))
    asked = claims(research)
    if not asked:
        return None
    stdin = json.dumps({"match": research.get("name"), "claims": asked}, ensure_ascii=False)
    code, text, *rest = claude(PROMPT, stdin)
    if code != 0:
        raise ValueError(f"核验员退出码 {code}")
    doc = {"research": research_path.name, "research_captured_at": research.get("captured_at"),
           "checked_at": now, "checks": _parse(text, asked), "telemetry": rest[0] if rest else {}}
    sidecar_path(research_path).write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
    return doc


def later_than_research(check: dict, doc: dict) -> bool:
    """反证页面发布日期晚于研究落盘日：多半是「之后变了」，不是研究时就错（11-16 试点后加）。"""
    published, captured = check.get("published") or "", str(doc.get("research_captured_at") or "")
    return bool(published and captured) and published > captured[:10]


def summarize(docs: list[dict]) -> dict:
    checks = [c for d in docs for c in d["checks"]]
    return {"files": len(docs), "claims": len(checks),
            **{v: sum(1 for c in checks if c["verdict"] == v) for v in VERDICTS},
            "contradicted_later": sum(1 for d in docs for c in d["checks"]
                                      if c["verdict"] == "contradicted"
                                      and later_than_research(c, d)),
            "no_search": sum(1 for d in docs
                             if (d.get("telemetry") or {}).get("web_searches") == 0)}
