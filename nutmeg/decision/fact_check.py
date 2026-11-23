"""承重事实的独立检索核验（2026-11-16，试点工具，只记录）。

读者 B 复读同一份证据只能量噪声，加不了信息；文献里引文出错率 3–13%，
而足球研究的前提错误率没人量过。
这里另起一次检索：从研究的事件分级里取最重的三条陈述，**不给原来源**，只给比赛与陈述，
让核验员自己搜一遍，逐条回 confirmed / contradicted / not_found 加它找到的 URL 与原句。
结果写研究文件旁的 `factcheck-<场次>.json`；研究原件只读，不改判断、不进 belief、不拦截。
试点口径：连跑约 10 期（约 420 条）后看「contradicted 占比」与「纠正会不会改变许可」，再议去留。

2026-11-16 试点三期 125 条：相反 14，多是缺阵 / 回归 / 停赛说反，且多落在锚方中轴上——
六条件④（中轴齐）与「洞在谁」正是由这类事实撑着。所以 `flags` 把每条反证按锚方 / 弱方归位：
锚方有反证 → ④不得记 ✓、该场只许降档（与售日复核「升档难于降档」同一方向）。
截止日备料后自动跑一次（`rsi_wiring.after_prep`），同日再跑只核换过的研究。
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


def needs_check(research_path: Path, *, today: str) -> bool:
    """没核过、研究换过（售日重研）、或者不是今天核的 → 要核；今天核过同一份研究 → 不花钱。"""
    side = sidecar_path(research_path)
    if not side.exists():
        return True
    done = json.loads(side.read_text(encoding="utf-8"))
    research = json.loads(research_path.read_text(encoding="utf-8"))
    return (done.get("research_captured_at") != research.get("captured_at")
            or str(done.get("checked_at") or "")[:10] < today)


def check_file(research_path: Path, *, claude: Claude | None = None,
               now: str | None = None, also: tuple[str, ...] = ()) -> dict | None:
    """核一份研究 → 侧车文档；没有事件陈述 → None（不调模型）。失败抛 ValueError、不落盘。
    `also`：事件同时归到的线程（并集池研究落在竞彩目录，按期核时期次线程也要看到）。"""
    research = json.loads(research_path.read_text(encoding="utf-8"))
    asked = claims(research)
    if not asked:
        return None
    stdin = json.dumps({"match": research.get("name"), "claims": asked}, ensure_ascii=False)
    code, text, *rest = (claude or _claude_cli)(PROMPT, stdin)
    if code != 0:
        from nutmeg.decision.claude_models import is_auth_failure, is_limit_failure

        tag = ("（claude CLI 认证失败）" if is_auth_failure(text)
               else "（claude 额度用尽）" if is_limit_failure(text) else "")
        raise ValueError(f"核验员退出码 {code}{tag}")
    doc = {"research": research_path.name, "research_captured_at": research.get("captured_at"),
           "checked_at": now, "checks": _parse(text, asked), "telemetry": rest[0] if rest else {}}
    sidecar_path(research_path).write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
    from nutmeg.agent.emitters import factcheck_done

    factcheck_done(research_path, research, doc, also=also)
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


ANCHOR_RULE = ("锚方有反证：涉及名单 / 伤停的，六条件④不得记 ✓；其余写进反证矩阵；"
               "该场只许降档，核实后改判走 research override")
WEAK_RULE = "弱方有反证：「洞在谁」写待核，不改档"
_WHERE = {True: "锚方", False: "弱方"}


def _match_id(research_path: Path) -> str:
    return research_path.name.split("research-", 1)[1].removesuffix(".json")


def flags(research_paths: list[Path]) -> dict:
    """每场的反证归位：落在研究锚方还是弱方，反证页面是不是晚于研究（多半是之后变了）。"""
    rows, unchecked = [], []
    for path in research_paths:
        side = sidecar_path(path)
        if not side.exists():
            unchecked.append(_match_id(path))
            continue
        doc = json.loads(side.read_text(encoding="utf-8"))
        research = json.loads(path.read_text(encoding="utf-8"))
        anchor = research.get("anchor_side")
        hits = [{"where": _WHERE[c.get("side") == anchor] if anchor in ("home", "away")
                 else "未定锚方",
                 "side": c.get("side"), "claim": c["claim"], "url": c.get("url") or "",
                 "quote": c.get("quote") or "", "published": c.get("published") or "",
                 "later": later_than_research(c, doc)}
                for c in doc["checks"] if c["verdict"] == "contradicted"]
        if hits:
            rule = ANCHOR_RULE if any(h["where"] == "锚方" for h in hits) else WEAK_RULE
            rows.append({"match": _match_id(path), "name": research.get("name") or "",
                         "anchor": anchor, "hits": hits, "rule": rule})
    return {"checked": len(research_paths) - len(unchecked), "unchecked": unchecked,
            "rows": rows}


def single_candidates(research_paths: list[Path], *, data_dir: Path, issue: str | None = None,
                      day: str | None = None) -> list[Path] | None:
    """可单选档（A/B/b，系统 P ≥57%）的研究；没有 legs-base → None（不猜，调用方决定核不核）。

    r3 起 belief＝市场，研究事实只经六条件决定「能不能单」；双选的排除面按系统 P 最小面定，
    C/D 档不进单——所以只有这几场的事实会改变决定（2026-11-16，费用约为全核的三分之一）。"""
    from nutmeg.decision.tier_edge import tier_of

    path = (Path(data_dir) / "zucai" / f"{issue}-legs-base.json" if issue
            else Path(data_dir) / "jczq" / "daily" / str(day) / "jczq-legs-base.json")
    if not path.exists():
        return None
    legs = json.loads(path.read_text(encoding="utf-8")).get("legs") or {}
    out = []
    for research_path in research_paths:
        key = _match_id(research_path)
        leg = legs.get(key[1:] if issue and key.startswith("m") else key) or {}
        dist = leg.get("fair") or leg.get("prior") or {}
        if dist and tier_of(max(float(v) for v in dist.values())) in ("A", "B", "b"):
            out.append(research_path)
    return out


def issue_research_by_no(data_dir: Path, issue: str, doc: dict | None = None) -> dict[int, Path]:
    """一期逐场研究 {场号: 文件}，与 `packet_doc.check_delivery` / 自动转录同一定位：先找本期
    `<期>-research-m<n>.json`，没有就按对号表到截止日前后的竞彩目录找并集池研究。
    状态卡、`research fact-check / fact-flags --issue` 与前提纠正回写共用这一处（2026-11-19：
    此前核验只扫本期文件，联赛期重叠场落在竞彩目录，卡上「核验」永远不 ✓；2026-11-23：前提纠正
    同样只扫本期文件，竞彩侧研究里的纠正静默丢失）。"""
    from nutmeg.decision.zucai_auto_judgment import _jczq_research_by_match_id, _research_path
    from nutmeg.decision.zucai_identity import load_channel_map

    root = Path(data_dir)
    zdir = root / "zucai"
    if doc is None:
        try:
            doc = json.loads((zdir / f"{issue}-issue.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            doc = {}
    nos = [str(m.get("match_no")) for m in doc.get("matches") or [] if m.get("match_no")]
    nos = nos or [str(i) for i in range(1, 15)]
    day = str(doc.get("sale_deadline") or "")[:10]
    mapped = {no: mid for mid, no in load_channel_map(zdir, issue).items()}
    try:
        jczq = _jczq_research_by_match_id(root, day) if day else {}
    except ValueError:
        jczq = {}
    found = {int(no): _research_path(zdir, issue, no, mapped, jczq) for no in nos}
    return {no: path for no, path in found.items() if path is not None}


def issue_research(data_dir: Path, issue: str, doc: dict | None = None) -> list[Path]:
    return list(issue_research_by_no(data_dir, issue, doc).values())


def issue_candidates(data_dir: Path, issue: str, research: list[Path]) -> list[Path] | None:
    """一期里可单选档的研究：本期文件按期次 legs-base 定档，并集池的竞彩研究按它那天的竞彩板定档。
    没有期次 legs-base → None。"""
    root = Path(data_dir)
    own = [p for p in research if p.parent.name == "zucai"]
    out = single_candidates(own, data_dir=root, issue=issue)
    if out is None:
        return None
    by_day: dict[str, list[Path]] = {}
    for path in research:
        if path.parent.name != "zucai":
            by_day.setdefault(path.parent.name, []).append(path)
    for day, paths in sorted(by_day.items()):
        out += single_candidates(paths, data_dir=root, day=day) or []
    return out
