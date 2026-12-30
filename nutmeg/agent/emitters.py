"""各接缝往事件账里写什么（类 Super-agent S1，2026-11-17）。

调用处只加一行、只传手头已有的对象；线程键与载荷在这里统一定。全部旁路（只调 `events.emit`）。
"""
from __future__ import annotations

import functools
import sys
from pathlib import Path

from nutmeg.agent.events import data_dir_of, emit, thread_of


def _bypass(fn):
    """整个接缝都是旁路：取参数、拼载荷出了错也只在 stderr 打一行，宿主照常往下走。"""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 —— 记账失败不能拖垮备料 / 研究 / 登记
            print(f"⚠️事件账没记上（不影响主任务）：{fn.__name__} {type(exc).__name__}: {exc}",
                  file=sys.stderr)
    return wrapper


@_bypass
def ops_segment(data_dir, result) -> None:
    """`ops_run.run_job` 每跑完一段（`SegmentResult`）。"""
    emit(data_dir, "ops.run.ok" if result.exit == 0 else "ops.run.failed", "ops",
         {"label": result.label, "step": result.step, "n": result.n, "exit": result.exit,
          "secs": result.secs, "tail": result.tail}, source="ops-run", occurred_at=result.ts)


@_bypass
def prep_done(data_dir, issue: str, slot: str, *, prep_path=None, diff_path=None) -> None:
    emit(data_dir, "zucai.prep", f"zucai:{issue}",
         {"slot": slot, "prep": str(prep_path or ""), "diff": str(diff_path or "")},
         source="zucai-prep")


@_bypass
def research_done(data_dir, output, research: dict, *, day: str, also=()) -> None:
    """`also`：同时归到的线程（竞彩板上的并集场替足彩期次研究，落在竞彩目录，期次也要看到）。"""
    coverage = research.get("coverage") or {}
    quotes = (research.get("evidence_sources") or {}).get("quotes") or {}
    payload = {"file": Path(output).name, "name": research.get("name"),
               "converged": coverage.get("converged"), "quotes_missing": quotes.get("missing")}
    home = thread_of(output) or f"jczq:{day}"
    for thread in [home, *[t for t in also if t != home]]:
        emit(data_dir, "research.done", thread, payload, source="research-run")


@_bypass
def factcheck_done(research_path, research: dict, doc: dict, *, also=()) -> None:
    """`also`：同时归到的线程（并集池研究按期核验时，期次线程也要看到反证）。"""
    root = data_dir_of(research_path)
    if root is None:
        return
    hits = [{"side": c.get("side"), "claim": str(c.get("claim"))[:80],
             "published": c.get("published", "")}
            for c in doc.get("checks") or [] if c.get("verdict") == "contradicted"]
    home = thread_of(research_path) or "ops"
    for thread in [home, *[t for t in also if t != home]]:
        emit(root, "factcheck.done", thread,
             {"file": Path(research_path).name, "anchor": research.get("anchor_side"),
              "contradicted": hits}, source="fact-check")


def slip_thread(issue: str, placed_at: str) -> str:
    from nutmeg.decision.betslip import bqc_issue_no, is_bqc_key, is_jqc_key, jqc_issue_no

    if is_jqc_key(issue):                      # 进球彩只入账：自成一类线程，不混进足彩期
        return f"jqc:{jqc_issue_no(issue)}"
    if is_bqc_key(issue):
        return f"bqc:{bqc_issue_no(issue)}"
    return f"zucai:{issue}" if issue else f"jczq:{str(placed_at)[:10]}"


@_bypass
def slip_registered(data_dir, slip) -> None:
    try:
        stake = slip.stake_yuan
    except Exception:  # noqa: BLE001 —— 旧票缺过关方式时注金算不出，不挡登记
        stake = None
    emit(data_dir, "slip.registered", slip_thread(slip.issue, slip.placed_at),
         {"slip_id": slip.slip_id, "channel": slip.channel, "stake": stake,
          "purchased": slip.purchased}, source="betslip")


@_bypass
def slip_previewed(data_dir, *, placed_at: str, channel: str, issue: str, stake: int,
                   vetoed: bool) -> None:
    emit(data_dir, "slip.previewed", slip_thread(issue, placed_at),
         {"channel": channel, "stake": stake, "vetoed": vetoed}, source="betslip-preview")


@_bypass
def proposal_event(data_dir, row: dict) -> None:
    keep = {k: row[k] for k in ("id", "title", "verdict", "by", "default", "deadline")
            if k in row}
    emit(data_dir, f"proposal.{row.get('op')}", "inbox", keep, source="inbox")


@_bypass
def prizes_added(zucai_dir, issues: dict, before) -> None:
    """`before`＝这次抓取前已有官方奖金的期；这次新出奖金的期各记一条（同一期只记一次）。"""
    from nutmeg.gym.prizes import has_prizes

    root = Path(zucai_dir).parent
    for issue in sorted(i for i in set(issues) - set(before) if has_prizes(issues[i])):
        row = issues[issue] or {}
        emit(root, "zucai.prizes.official", f"zucai:{issue}",
             {"renjiu": row.get("renjiu"), "sfc_first": row.get("sfc_first"),
              "pool_after": row.get("pool_after")},
             source="prizes-cache", dedupe_key=f"prizes:{issue}")


@_bypass
def official_results(zucai_dir, draw) -> None:
    codes = " ".join(str(draw.results.get(str(i), "*")) for i in range(1, 15))
    emit(Path(zucai_dir).parent, "zucai.results.official", f"zucai:{draw.issue}",
         {"results": codes, "draw_date": draw.draw_date}, source="zucai-official",
         dedupe_key=f"results:{draw.issue}:{codes}")


@_bypass
def notify_logged(ledger, *, kind: str, key: str, error: str | None) -> None:
    path = Path(ledger)
    if path.parent.name != "notifications":
        return
    emit(path.parent.parent, "notify.failed" if error else "notify.sent", "notify",
         {"kind": kind, "key": key, "error": error}, source="notify")
