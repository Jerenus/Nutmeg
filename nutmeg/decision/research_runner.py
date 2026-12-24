"""Run headless per-match research with explicit budget and leakage guards."""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from threading import Event, Lock
from uuid import uuid4

from nutmeg.decision.bj_time import BJ
from nutmeg.decision.claude_models import (
    MAX_TURNS_MARKERS,
    is_auth_failure,
    is_limit_failure,
    is_outage,
    model_label,
    research_effort,
    research_fallback_model,
    research_model,
    run_claude_json,
)
from nutmeg.decision.files import locked, read_json
from nutmeg.decision.research_lang import CJK_SHARE_MAX, check_lang, cjk_share, lang_of
from nutmeg.decision.research_ledger import ResearchRunLedger, _atomic_json_write
from nutmeg.decision.research_prompt import render_brief, system_prompt
from nutmeg.decision.research_sources import Pages, Probe, attach_sources, research_coverage
from nutmeg.decision.rsi_wiring import _cli_invoke
from nutmeg.decision.stance import validate_stance

# 2026-10-25 Jun：40 → 10000（预算不再是进样瓶颈；只剩开球前能否研完）
RESEARCH_DAILY_BUDGET = 10000
MAX_ATTEMPTS = 2
RETRY_MARKER = "⚠️RETRY-AFTER-MAX-TURNS"
# 首轮轮数（2026-10-07）：10-06 起 18/18 场首轮都撞 12 轮上限、24 轮重试才成，
# 白烧一次尝试、40 次/日预算实际只够 20 场。首轮给 24，带标记重试放宽到 36。
FIRST_MAX_TURNS = "24"
RETRY_MAX_TURNS = "36"
RETRY_NOTE = (
    f"\n\n{RETRY_MARKER}：上一次在 {FIRST_MAX_TURNS} 轮内没有产出 JSON。"
    "这次：最多 4 次检索，然后必须输出契约 JSON；"
    "查不到的字段写「未证实」，不要继续搜。"
)


def retry_note(lang: str = "zh") -> str:
    """撞轮数上限后追加在简报末尾的话；两种语言都带 `RETRY_MARKER`（`_claude_cli` 靠它放宽轮数）"""
    if lang == "en":
        from nutmeg.decision.research_prompt_en import RETRY_NOTE_EN

        return RETRY_NOTE_EN
    return RETRY_NOTE


# 英文试跑通道（2026-11-25 第 ② 块 4.4）：产物、拒收件、运行账都落在这里。现役的发现规则只扫
# `jczq/daily/<日>/research-*.json` 与 `zucai/<期>-research-m*.json`，谁都扫不到这个目录。
TRIAL_NAME = "research-en"
KICKED_OFF = "kicked_off"
# 已开球而跳过的状态名：现役沿用 2026-09-19 的旧名，试跑通道用自己的（带 reason）
PAST_KICKOFF = {False: "skipped_past_kickoff", True: f"skipped_{KICKED_OFF}"}


def trial_root(data_dir: Path | str, name: str = TRIAL_NAME) -> Path:
    return Path(data_dir) / "trials" / name


def trial_path(data_dir: Path | str, live_path: Path | str, name: str = TRIAL_NAME) -> Path:
    """一份现役研究文件（或它的拒收件）在试跑通道里对应的位置：竞彩场按日
    `<日>/research-<场次>.json`，足彩独有场次按期 `<期>/<期>-research-m<N>.json`。
    `name`：哪一条试跑通道（缺省＝英文试跑；2026-12-03 起另有新表试跑 `fields-v1`）。"""
    live_path = Path(live_path)
    filename = live_path.name
    if "-research-m" in filename:
        return trial_root(data_dir, name) / filename.split("-research-m")[0] / filename
    return trial_root(data_dir, name) / live_path.parent.name / filename

# (退出码, 文本) 或 (退出码, 文本, 遥测 dict)——真 CLI 走 `run_claude_json` 带遥测，
# 测试里的假回调仍可只回两元（2026-10-26 Tier 1 #4）
Claude = Callable[[str, str], tuple]
TELEMETRY_KEYS = ("model", "duration_s", "input_tokens", "cache_read_input_tokens",
                  "cache_creation_input_tokens", "output_tokens", "cost_usd", "num_turns",
                  "web_searches")
# 研究引用制 / 覆盖门（2026-10-27 P1/P2）：每行再落来源与收敛读数，
# 日报按它报「带 URL n/m、收敛 k/m」
SOURCE_KEYS = ("urls_cited", "sites_cited", "probe_ok", "converged", "stop_reason",
               "tipster_urls", "quotes_checked", "quotes_found", "quotes_missing")

# claude CLI 没登录/登录过期：环境问题，不是这场比赛的问题（2026-10-06 launchd 下 OAuth
# 过期，12 场各试 2 次、各记一份「永久拒绝」，烧掉 24 次预算）。撞到即停整轮，
# 不重试、不记拒绝、不占预算。
# 2026-11-17：额度用尽（Fable limit）同样是环境停摆——同一套「停、退还、不记拒绝」
_is_auth_failure = is_outage
EXIT_ERROR = "claude 退出码"


def _outage_error(error: str) -> bool:
    """`attempt_errors` 里的一条是不是停摆：只认退出码非 0 的，格式不合的那条带着研究正文。"""
    return EXIT_ERROR in error.split("\n", 1)[0] and is_outage(error)


def _hit_max_turns(text: str) -> bool:
    return any(marker in text for marker in MAX_TURNS_MARKERS)


Fulfill = Callable[[list[str]], tuple[int, str]]
Profile = Callable[[str], dict]
Now = Callable[[], datetime]

_REQUIRED = (
    "name",
    "summary",
    "confidence",
    "anchor_integrity",
    "license_questions",
    "death_three_proofs",
    "directional_flags",
    "nondirectional_flags",
    "crash_markers",
    "precedents",
    "stance",
)


PRIMARY_COOLDOWN_S = 1800
_primary_down_until = [0.0]     # 主模型额度用尽后，在这之前直接走回退（进程内；monotonic 秒）


def _claude_cli(prompt: str, brief: str) -> tuple[int, str, dict]:
    """一次深研调用。主模型撞到额度用尽且配了回退模型 → 同一场用回退模型重跑
    （2026-12-03 Jun：能用 Fable 就用 Fable，额度不够换最新 Opus）；登录失效不回退。"""
    effort = research_effort()

    turns = RETRY_MAX_TURNS if RETRY_MARKER in brief else FIRST_MAX_TURNS
    extra = ("--effort", effort) if effort else ()

    def run(model: str) -> tuple[int, str, dict]:
        return run_claude_json(prompt, brief, model=model, allowed_tools="WebSearch,WebFetch",
                               max_turns=turns, timeout=900, extra_argv=extra)

    fallback = research_fallback_model()
    if fallback and time.monotonic() < _primary_down_until[0]:
        return run(fallback)
    code, text, meta = run(research_model())
    if fallback and code != 0 and is_limit_failure(text):
        _primary_down_until[0] = time.monotonic() + PRIMARY_COOLDOWN_S
        return run(fallback)
    return code, text, meta


def _merge_telemetry(total: dict, meta: dict) -> dict:
    """多次尝试的遥测合一：数值相加、model 取最后一个非空。"""
    if not meta:
        return total
    out = dict(total)
    for key in TELEMETRY_KEYS:
        value = meta.get(key)
        if key == "model":
            out["model"] = value or out.get("model")
        elif isinstance(value, int | float):
            out[key] = round((out.get(key) or 0) + value, 4)
    return out


def _sources_from_matches(matches: list[dict]) -> dict:
    """研究引用制读数：done 的行里几场带 URL、几场收敛、轮数合计（P1 验收：带 URL ≥90%）。"""
    done = [m for m in matches if isinstance(m, dict) and m.get("status") == "done"]
    turns = [m["num_turns"] for m in done if m.get("num_turns") is not None]
    return {
        "done": len(done),
        "cited": sum(1 for m in done if (m.get("urls_cited") or 0) >= 1),
        "converged": sum(1 for m in done if m.get("converged")),
        "stop_reasons": dict(Counter(str(m.get("stop_reason") or "undeclared") for m in done)),
        "total_num_turns": sum(turns),
        "avg_num_turns": round(sum(turns) / len(turns), 1) if turns else None,
        # 2026-11-16：检索是否执行、原句是否在页、荐彩赔率页占比（只展示）
        "no_search": sum(1 for m in done if m.get("web_searches") == 0),
        "urls": sum(m.get("urls_cited") or 0 for m in done),
        "tipster_urls": sum(m.get("tipster_urls") or 0 for m in done),
        "quotes_checked": sum(m.get("quotes_checked") or 0 for m in done),
        "quotes_found": sum(m.get("quotes_found") or 0 for m in done),
        "quotes_missing": sum(m.get("quotes_missing") or 0 for m in done),
    }


def _telemetry_from_matches(matches: list[dict]) -> dict:
    """一天所有 research-run 行 → 汇总 {matches, total_*, by_model, sources}
    （成本只数带 cost_usd 的行）。"""
    rows = [m for m in matches if isinstance(m, dict) and m.get("cost_usd") is not None]
    by_model: dict[str, dict] = {}
    for row in rows:
        bucket = by_model.setdefault(str(row.get("model") or "?"),
                                     {"matches": 0, "cost_usd": 0.0, "duration_s": 0.0})
        bucket["matches"] += 1
        bucket["cost_usd"] = round(bucket["cost_usd"] + float(row["cost_usd"]), 4)
        bucket["duration_s"] = round(bucket["duration_s"] + float(row.get("duration_s") or 0), 1)
    return {
        "matches": len(rows),
        "total_cost_usd": round(sum(float(r["cost_usd"]) for r in rows), 4),
        "total_duration_s": round(sum(float(r.get("duration_s") or 0) for r in rows), 1),
        "total_input_tokens": sum(int(r.get("input_tokens") or 0) for r in rows),
        "total_output_tokens": sum(int(r.get("output_tokens") or 0) for r in rows),
        "by_model": by_model,
        "sources": _sources_from_matches(matches),
    }


def research_telemetry_summary(data_dir: Path, day: str, *, jczq_dir: Path | None = None) -> dict:
    """某日研究层成本一览（给日报用）：读 `research-run-<day>.json` 的 matches 汇总。
    文件不存在 → 全 0。"""
    path = Path(jczq_dir or Path(data_dir) / "jczq") / "daily" / day / f"research-run-{day}.json"
    if not path.exists():
        return _telemetry_from_matches([])
    document = json.loads(path.read_text(encoding="utf-8"))
    return _telemetry_from_matches(document.get("matches") or [])


def _attach_telemetry(projection_path: Path) -> None:
    """给 ledger 写出的日投影补 `telemetry` 顶层字段（每次 run 追加时重算）。"""
    document = json.loads(projection_path.read_text(encoding="utf-8"))
    document["telemetry"] = _telemetry_from_matches(document.get("matches") or [])
    _atomic_json_write(projection_path, document)


def _empty_profile(_match_id: str) -> dict:
    return {}


def _check_english(doc: dict) -> None:
    """英文那一轮多出来的三条（第 ② 块 4.1）：`lang`、`names_en`、正文确实是英文。
    不合就按契约违例拒收（与缺字段同一条路：重试一次，再不合落拒收件）。"""
    if lang_of(doc) != "en":
        raise ValueError(f'英文研究必须写 "lang": "en"，实得 {doc.get("lang")!r}')
    doc["lang"] = "en"
    names = doc.get("names_en")
    blank = [key for key in ("home", "away", "league")
             if not (isinstance(names, dict) and isinstance(names.get(key), str)
                     and names[key].strip())]
    if blank:
        raise ValueError(f"names_en 缺 {blank}（要 home / away / league 三个非空的英文名）")
    share = cjk_share(doc.get("summary"))
    if share > CJK_SHARE_MAX:
        raise ValueError(
            f"English run answered in Chinese：summary 的字母里中日韩文字占 {share:.0%}"
            f"（上限 {CJK_SHARE_MAX:.0%}）")


def _validate(text: str, leg: dict, *, retried: bool = False, lang: str = "zh") -> dict:
    from nutmeg.decision.research_intake import intake

    # 模型会在 JSON 前后加说明、围栏，偶尔输出两份（周六007/010/014 因此整份被拒）：
    # 取第一个完整 JSON 对象；找不到 `{` 时按原文解析以保留原报错
    start = text.find("{")
    if start < 0:
        doc = json.loads(text)
    else:
        doc, _end = json.JSONDecoder().raw_decode(text, start)
    if not isinstance(doc, dict):
        raise ValueError("research output must be a JSON object")
    missing = [key for key in _REQUIRED if key not in doc]
    if missing:
        raise ValueError(f"缺字段 {missing}")
    if lang == "en":
        _check_english(doc)
    # 覆盖门要数「研究员真正答了几题」：归一后缺项与弃权分不开，所以在 soften 前记下
    raw_rubric = doc.get("rubric") if isinstance(doc.get("rubric"), dict) else {}
    raw_item_map = raw_rubric.get("items") if isinstance(raw_rubric.get("items"), dict) else {}
    raw_items = list(raw_item_map)
    if not 1 <= int(doc["confidence"]) <= 5:
        raise ValueError("confidence 不在 1-5")
    stance_notes: list[str] = []
    for face, proofs in (doc.get("death_three_proofs") or {}).items():
        if not isinstance(proofs, dict) or str(proofs.get("verdict", "alive")).lower() != "dead":
            continue
        count = sum(
            bool(proofs.get(key))
            for key in (
                "a_no_scoring_mechanism",
                "b_precedent_carrier_gone",
                "c_anchor_pass",
            )
        )
        if count < 3:
            # 2026-10-26：与 intake `core_proofs_incomplete`（WARN）同口径——不再整份拒收；
            # 宪法口径三证 3/3 才判死，所以未证的 dead 按 alive 读，原件留痕
            proofs["verdict"] = "alive"
            proofs["verdict_raw"] = "dead"
            stance_notes.append(f"{face} 宣告 dead 但三证 {count}/3 → 按 alive（不拒收）")
    # 判断 rubric r1（2026-10-02）：逐项校验（无来源的"是"强制弃权）→ 从答案派生 stance.tilt
    from nutmeg.decision.rubric import derive_stance, soften, validate_rubric

    softened, notes = soften(doc.get("rubric"))
    norm_rubric, rubric_issues = validate_rubric(softened, kickoff=leg.get("kickoff_bj"))
    if rubric_issues:                    # soften 之后仍不合法（理论上不会）：整块按弃权处理
        notes.append("rubric 校验失败 → 全部弃权：" + "; ".join(i.message for i in rubric_issues))
        norm_rubric, _ = validate_rubric({"version": softened["version"], "items": {}})
    if notes:
        doc["rubric_notes"] = notes
    doc["rubric_missing"] = not isinstance(doc.get("rubric"), dict)
    doc["rubric"] = norm_rubric
    doc["stance"] = derive_stance(doc.get("stance"), norm_rubric, leg.get("fair"))
    norm, stance_issues = validate_stance(
        doc.get("stance"),
        confidence=doc.get("confidence"),
        death_three_proofs=doc.get("death_three_proofs") or {},
        lang=lang_of(doc),
    )
    if stance_issues:
        raise ValueError("stance: " + "; ".join(i.message for i in stance_issues))
    # 归一后的 market_read 写回原件（枚举外值 → 最近合法值，原值留 market_read_raw）；
    # 校验层留痕的 normalized 一并落成 stance_notes，入库时可见
    doc["stance"]["market_read"] = norm["market_read"]
    if "market_read_raw" in norm:
        doc["stance"]["market_read_raw"] = norm["market_read_raw"]
    stance_notes.extend(norm.get("normalized") or [])
    if stance_notes:
        doc["stance_notes"] = stance_notes
    intake_result = intake(doc, dict(leg))
    errors = [issue.message for issue in intake_result.issues if issue.level == "ERROR"]
    if errors:
        raise ValueError("research intake ERROR: " + "; ".join(errors))
    # 覆盖门（2026-10-27 P2）：只算三条、只留痕；未收敛不拒收，分析包 §1 标 ◇
    doc["coverage"] = research_coverage(doc, raw_items=raw_items, retried=retried)
    return doc


def _research_one(
    *,
    prompt: str,
    brief: str,
    leg: dict,
    claude: Claude,
    claim_attempt: Callable[[], bool],
    max_attempts: int = MAX_ATTEMPTS,
    lang: str = "zh",
) -> dict:
    started = time.monotonic()
    last_text = ""
    last_error = ""
    attempts = 0
    error_signatures: list[str] = []
    permanent = False
    same_exit_error = False
    telemetry: dict = {}
    for _attempt in range(1, max_attempts + 1):
        if not claim_attempt():
            break
        attempts += 1
        try:
            return_code, text, *rest = claude(prompt, brief)
            telemetry = _merge_telemetry(telemetry, rest[0] if rest else {})
            last_text = text
            if return_code != 0 and _is_auth_failure(text):
                return {
                    "status": "auth_failed",
                    "raw_output": text,
                    "error": f"claude 退出码 {return_code}",
                    "seconds": round(time.monotonic() - started, 1),
                    "attempts": attempts,
                    "telemetry": telemetry,
                }
            if return_code != 0:
                raise ValueError(f"claude 退出码 {return_code}")
            research = _validate(text, leg, retried=RETRY_MARKER in brief, lang=lang)
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            error_signatures.append(f"{last_error}\n{last_text.strip()}")
            if _hit_max_turns(last_text):
                if RETRY_MARKER in brief:
                    # 带标记的重试仍撞 max turns → 永久
                    permanent = True
                    break
                # 第一次撞 max turns：带标记、放宽轮数再试一次
                brief = brief + retry_note(lang)
                continue
            if (
                len(error_signatures) >= 2
                and error_signatures[-1] == error_signatures[-2]
                and EXIT_ERROR in last_error
            ):
                # 断网、账号、服务端这类环境问题：只退避，不记永久（2026-12-24）
                same_exit_error = True
                break
            continue
        return {
            "status": "done",
            "research": research,
            "seconds": round(time.monotonic() - started, 1),
            "attempts": attempts,
            "telemetry": telemetry,
        }
    if attempts == 0:
        return {"status": "skipped_budget", "seconds": 0.0, "attempts": 0, "telemetry": {}}
    return {
        "status": "rejected",
        "raw_output": last_text,
        "error": last_error,
        "seconds": round(time.monotonic() - started, 1),
        "attempts": attempts,
        # 计入当天每场次数上限的次数：隔几秒连撞两次同样的退出码报错只算一次，
        # 否则三次上限两轮就用完，环境恢复后这场当天也不再试
        "counted_attempts": 1 if same_exit_error else attempts,
        "permanent": permanent,
        "attempt_errors": error_signatures,
        "telemetry": telemetry,
    }


def _retry_after(last_attempt_at: datetime, attempts_total: int) -> datetime | None:
    if attempts_total == 1:
        return last_attempt_at + timedelta(hours=1)
    if attempts_total == 2:
        return last_attempt_at + timedelta(hours=4)
    return None


def _load_rejected(path: Path) -> dict:
    document = json.loads(path.read_text(encoding="utf-8"))
    attempts_total = int(document.get("attempts_total", document.get("attempts", 0)))
    last_attempt_at = document.get("last_attempt_at")
    if not last_attempt_at:
        last_attempt_at = datetime.fromtimestamp(path.stat().st_mtime, tz=BJ).isoformat(
            timespec="seconds"
        )
    last_attempt = datetime.fromisoformat(last_attempt_at)
    if last_attempt.tzinfo is None:
        last_attempt = last_attempt.replace(tzinfo=BJ)
    permanent = bool(document.get("permanent", False))
    attempt_errors = list(document.get("attempt_errors") or [])
    auth_only = bool(attempt_errors) and all(_outage_error(e) for e in attempt_errors)
    if auth_only:
        # 修复前把认证失败记成了拒绝：按没试过处理
        permanent = False
    elif _hit_max_turns(str(document.get("raw_output", ""))):
        # 旧记录里 attempts_total == 1 的 max-turns 拒绝仍允许带标记重试一次
        if attempts_total >= 2:
            permanent = True
    else:
        # 2026-12-24 前「两次同样的退出码报错」也记永久；现在只有撞轮数上限才永久
        permanent = False
    next_retry = (None if permanent or auth_only
                  else _retry_after(last_attempt, attempts_total))
    normalized = {
        **document,
        **({"auth_only": True} if auth_only else {}),
        "attempts_total": attempts_total,
        "last_attempt_at": last_attempt.isoformat(timespec="seconds"),
        "next_retry_after": (
            next_retry.isoformat(timespec="seconds") if next_retry is not None else None
        ),
        "permanent": permanent,
    }
    if normalized != document:
        _atomic_json_write(path, normalized)
    return normalized


def _auth_refund(path: Path) -> int:
    """修复前认证失败记成拒绝的尝试数（没调到模型，退回当天预算）。"""
    if not path.exists():
        return 0
    document = _load_rejected(path)
    if "auth_refund" in document:
        return int(document["auth_refund"])
    return int(document.get("attempts_total", 0)) if document.get("auth_only") else 0


def _used_attempts(run: dict) -> int:
    if "used_attempts" in run:
        return int(run["used_attempts"])
    return sum(int(row.get("attempts", 0)) for row in run.get("matches", []))


def _fulfill_research(fulfill: Fulfill, *, exp: str, stratum: str, day: str,
                      match_id: str, artifact: Path, data_dir: Path | str,
                      issue: str | None) -> None:
    fulfill([
        "rsi", "fulfill", "--exp", exp, "--duty", "match-research",
        "--day", day, "--match", match_id, "--artifact", str(artifact),
        "--n-rows", "1", "--stratum", stratum, "--data-dir", str(data_dir),
        # 足彩独有场次不在竞彩板上，rsi 只能凭期号查开球（2026-09-28 R1 全拒）
        *(["--issue", issue] if issue else []),
    ])


def _overlap_threads(data_dir, day: str) -> list[str]:
    """竞彩板上与当日截止足彩期次重叠的场：研究落竞彩目录，事件也归到这些期次线程。"""
    try:
        from nutmeg.decision.zucai_identity import closing_issues

        return [f"zucai:{issue}" for issue, _ in closing_issues(Path(data_dir) / "zucai", day)]
    except Exception:  # noqa: BLE001 —— 只影响事件归线程，不挡研究
        return []


def _landed(path: Path) -> bool:
    """这场的研究原件在盘上且读得出（半截或空文件不算，当没做过）。"""
    return bool(read_json(path)) if path.exists() else False


def _settle_landed(landed: list[dict], *, day: str, data_dir: Path | str, fulfill: Fulfill,
                   save: Callable[[], None]) -> dict[str, str]:
    """已落盘原件的收尾：记事件账、登记 RSI 义务；返回要标 deep_research 的 {编号: match_id}。
    在全部场次结束后统一跑（2026-12-22 原件提前到逐场落盘，后处理的时点不变）；断掉的一轮由
    下一轮接着跑，做过的（`settled`）不重做。跑到一半被刷新驳回、原件已删的场跳过。"""
    from nutmeg.agent.emitters import research_done

    researched: dict[str, str] = {}
    for item in landed:
        output = Path(item["output"])
        if not _landed(output):
            continue
        zucai = item["zucai"]
        if not zucai:
            researched[item["code"]] = item["match_id"]
        if item.get("settled"):
            continue
        research_done(data_dir, output, read_json(output), day=day,
                      also=_overlap_threads(data_dir, day) if item["zucai_overlap"] else ())
        # R0 冻结只量竞彩；R1 量并集池（足彩独有场次只有 R1）
        targets = [("R1", "pooled")] if zucai else [("R0", "jczq"), ("R1", "pooled")]
        for exp, stratum in targets:
            _fulfill_research(fulfill, exp=exp, stratum=stratum, day=day,
                              match_id=item["match_id"], artifact=output,
                              data_dir=data_dir, issue=item["issue"])
        item["settled"] = True
        save()
    return researched


def _mark_deep_research(board_path: Path, researched: dict[str, str]) -> None:
    if not researched or not board_path.exists():
        return
    # 重读现文件再补 tier：一轮研究几十分钟，其间的刷板（改价、加场）与入板
    # （stance / faces）不能被开跑时读进来的旧板盖掉（2026-11-19）；读-改-写在板面锁里
    with locked(board_path):
        fresh = json.loads(board_path.read_text(encoding="utf-8"))
        marked = False
        for board_code, match_id in researched.items():
            fresh_leg = (fresh.get("legs") or {}).get(board_code)
            if fresh_leg is not None and fresh_leg.get("match_id") == match_id:
                fresh_leg["judgment_tier"] = "deep_research"
                marked = True
        if marked:
            _atomic_json_write(board_path, fresh)


def _recover_partials(ledger: ResearchRunLedger, *, run_id: str, board_path: Path, day: str,
                      data_dir: Path | str, fulfill: Fulfill, trial: bool) -> int:
    """接手没收尾的轮（进程被杀、机器崩溃）：补完已落盘场次的收尾，把那一轮以
    `interrupted: true` 记进运行账（尝试数、花费照算）。返回接手了几场已落盘的研究。"""
    recovered = 0
    for run in ledger.partials():
        landed = run.pop("landed")
        paths = {item["code"]: Path(item["output"]) for item in landed}
        for row in run["matches"]:
            # 账先写、原件后写：断在两步之间的那场没有原件，不能算做完
            if row["status"] == "done" and not _landed(paths[row["code"]]):
                row["status"] = "interrupted"
        if not trial:
            def save(run: dict = run, landed: list[dict] = landed) -> None:
                ledger.save_partial({**run, "landed": landed})

            _mark_deep_research(board_path, _settle_landed(
                landed, day=day, data_dir=data_dir, fulfill=fulfill, save=save))
        done = sum(row["status"] == "done" for row in run["matches"])
        recovered += done
        ledger.append({**run, "written": done, "interrupted": True, "recovered_by": run_id})
    return recovered


def _acquire_day_lock(day_dir: Path):
    """同日只许一轮研究在跑（2026-10-07：15:53 手动一轮未完，16:00 sweep 又起一轮，
    6 场研究两遍、多烧 12 次预算，第二轮还覆盖了读者 B 已读过的原件）。拿不到锁返回 None。"""
    import fcntl

    day_dir.mkdir(parents=True, exist_ok=True)
    handle = open(day_dir / ".research-run.lock", "w")  # noqa: SIM115 — 持有到本轮结束
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def run_day(
    *,
    day: str,
    jczq_dir: Path,
    data_dir: Path,
    claude: Claude = _claude_cli,
    fulfill: Fulfill = _cli_invoke,
    profile: Profile = _empty_profile,
    budget: int = RESEARCH_DAILY_BUDGET,
    code: str | None = None,
    concurrency: int = 2,
    run_id: str | None = None,
    now: Now | None = None,
    probe: Probe | None = None,
    pages: Pages | None = None,
    lang: str = "zh",
    trial: bool = False,
    trial_name: str = TRIAL_NAME,
    prompt_suffix: str = "",
) -> dict:
    """`probe`：研究引用制的回抓（2026-10-27 P1）。None＝不回抓（测试与离线）；CLI 传
    `research_sources.probe_sources`。回抓结果只写进原件 `evidence_sources.probe`，不影响入库。
    `pages`（2026-11-16）：原句在页核验的正文抓取器，CLI 传 `research_sources.fetch_pages`；
    同样只记录。
    `lang`（2026-11-25 第 ② 块）：提示词、简报、重试提示、校验用哪种语言；默认 `zh`＝照旧。
    `trial`：英文试跑通道（只许 `lang="en"`）。同一份板面、同一份简报内容，产物、拒收件、运行账、
    锁全部落在 `<data-dir>/trials/research-en/`，现役目录只读不写：不认现役研究为「已研究」、
    不复用足彩研究（也就不补落对号表）、不记事件账、不登记 RSI 义务、不给竞彩板标
    deep_research、不占现役当天的预算账。开球后的比赛一律跳过并记 `kicked_off`——轮到这场时、
    每次重试前、结果回来时各看一次钟。
    `trial_name` / `prompt_suffix`（2026-12-03 结构字段重写第 1 阶段）：另一条试跑通道——同样只写
    `<data-dir>/trials/<trial_name>/`、同样的开球闸与隔离；语言不限，提示词在现役那份后面接
    `prompt_suffix`（新表的编码规则）。缺省值＝英文试跑通道，行为不变。"""
    check_lang(lang)
    if trial and trial_name == TRIAL_NAME and lang != "en":
        raise ValueError('英文试跑通道（trial）只有英文：trial=True 必须配 lang="en"')
    if prompt_suffix and not trial:
        raise ValueError("prompt_suffix 只给试跑通道用：现役提示词不接后缀")
    current_time = now or (lambda: datetime.now(BJ))
    started_at = current_time()
    resolved_run_id = run_id or f"rr-{uuid4().hex}"
    day_dir = Path(jczq_dir) / "daily" / day
    board_path = day_dir / "jczq-legs-base.json"
    # 竞彩板没入库（08:00 WAF 降级）不该连带足彩并集池一场都研究不了（2026-09-28）。
    board = (json.loads(board_path.read_text(encoding="utf-8"))
             if board_path.exists() else None)
    legs = board["legs"] if board else {}
    order = sorted(legs, key=lambda value: (legs[value]["kickoff_bj"], value))
    if code is not None:
        order = [value for value in order if value == code]
    entries = [
        {"key": value, "leg": legs[value], "zucai": False,
         "output": day_dir / f"research-{value}.json",
         "rejected": day_dir / f"research-{value}.rejected.json"}
        for value in order
    ]
    # 并集样本池（Jun 2026-09-27）：当天截止足彩期次里不在竞彩板上的场次也研究，且优先
    from nutmeg.decision.pool import (
        reusable_zucai_research,
        zucai_overlap_match_ids,
        zucai_pool_entries,
    )

    # 竞彩板晚开售时对号表要在这里补生成，足彩池才能去掉重叠场次（2026-09-28）
    # 试跑不复用：`reusable_zucai_research` 会就地补落 `.auto` 对号表（写现役目录）
    reusable = (reusable_zucai_research(day=day, data_dir=Path(data_dir),
                                        jczq_dir=Path(jczq_dir))
                if board is not None and not trial else {})
    overlap = zucai_overlap_match_ids(day=day, data_dir=Path(data_dir)) if board else set()
    for entry in entries:
        entry["zucai_overlap"] = str(entry["leg"].get("match_id")) in overlap
    # `--code` 同样点得到足彩独有场次（2026-09-28 前它会把整个足彩池跳过）
    entries += [
        {**entry, "zucai": True}
        for entry in sorted(
            zucai_pool_entries(day=day, data_dir=Path(data_dir)),
            key=lambda entry: (entry["leg"]["kickoff_bj"], entry["key"]),
        )
        if code is None or entry["key"] == code
    ]

    run_dir = day_dir
    if trial:
        for entry in entries:
            entry["output"] = trial_path(data_dir, entry["output"], trial_name)
            entry["rejected"] = trial_path(data_dir, entry["rejected"], trial_name)
        run_dir = trial_root(data_dir, trial_name) / day

    if concurrency < 1:
        raise ValueError("concurrency 必须 >= 1")
    day_lock = _acquire_day_lock(run_dir)
    if day_lock is None:
        return {
            "run_id": resolved_run_id, "day": day, "budget": budget,
            "used_attempts": 0, "written": 0, "auth_failed": False, "outage": [], "busy": True,
            "concurrency": concurrency,
            "started_at": started_at.isoformat(timespec="seconds"),
            "finished_at": current_time().isoformat(timespec="seconds"),
            "matches": [{"code": entry["key"], "status": "skipped_busy"} for entry in entries],
        }
    prompt = system_prompt(lang) + prompt_suffix
    ledger = ResearchRunLedger(run_dir)
    recovered = _recover_partials(ledger, run_id=resolved_run_id, board_path=board_path, day=day,
                                  data_dir=data_dir, fulfill=fulfill, trial=trial)
    prior_used_attempts = max(0, sum(_used_attempts(run) for run in ledger.runs())
                              - sum(_auth_refund(entry["rejected"]) for entry in entries))
    available_attempts = max(0, budget - prior_used_attempts)
    used_attempts = 0
    written = 0
    extra_attempts_used = 0
    attempt_lock = Lock()
    auth_down = Event()
    outage_kinds: set[str] = set()

    def watched_claude(system: str, brief: str) -> tuple:
        reply = claude(system, brief)
        return_code, text = reply[0], reply[1]
        if return_code != 0 and _is_auth_failure(text):
            outage_kinds.add("auth" if is_auth_failure(text) else "limit")
            auth_down.set()
        return reply

    rows_by_code: dict[str, dict] = {}
    runnable: list[tuple[str, dict, str, int, dict]] = []
    # 本轮已落盘的原件（收尾要用的几个字段）；进 `.partial` 账，断掉后由下一轮接着收尾
    landed: list[dict] = []
    run_head = {
        "run_id": resolved_run_id,
        "idempotency_key": f"research-run:{day}:{resolved_run_id}",
        "day": day,
        "budget": budget,
    }
    # 现役中文那一轮的运行账不多一个键；英文与试跑才标
    run_tail = {
        **({"lang": lang} if lang != "zh" else {}),
        **({"trial": True} if trial else {}),
        **({"trial_name": trial_name} if trial and trial_name != TRIAL_NAME else {}),
    }

    def save_progress() -> None:
        """重写本轮的 `.partial` 账（调用方拿着 `attempt_lock`）。账写不进不挡研究。"""
        try:
            ledger.save_partial({
                **run_head, "used_attempts": used_attempts, "written": written,
                "auth_failed": auth_down.is_set(), "outage": sorted(outage_kinds),
                "concurrency": concurrency,
                "started_at": started_at.isoformat(timespec="seconds"), "finished_at": None,
                "matches": [rows_by_code.get(item[0], {"code": item[0], "status": "interrupted"})
                            for item in runnable],
                # 绝对路径：接手的那一轮可能从别的目录起
                "landed": [{**item, "output": str(Path(item["output"]).absolute())}
                           for item in landed],
                **run_tail,
            })
        except OSError as exc:
            print(f"⚠️研究进行中的账没写上（不影响研究）：{exc}", file=sys.stderr)

    def claim_extra_attempt() -> bool:
        nonlocal extra_attempts_used, used_attempts
        with attempt_lock:
            if auth_down.is_set():
                return False
            if extra_attempts_used >= extra_attempts_available:
                return False
            extra_attempts_used += 1
            used_attempts += 1
            save_progress()
            return True

    pending: list[tuple[str, dict, str, int, dict]] = []
    # 本轮研究落盘的竞彩板编号 → match_id；收尾只把这些腿标成 deep_research
    researched: dict[str, str] = {}
    for entry in entries:
        board_code, leg, output = entry["key"], entry["leg"], entry["output"]
        if _landed(output):
            rows_by_code[board_code] = {"code": board_code, "status": "skipped_done"}
            continue
        reuse = None if entry["zucai"] else reusable.get(str(leg["match_id"]))
        if reuse is not None:
            research = json.loads(reuse.read_text(encoding="utf-8"))
            research["reused_from"] = str(reuse)
            _atomic_json_write(output, research, durable=True)
            researched[board_code] = leg["match_id"]
            # 只补 R0：R1 并集池里这场已由足彩研究计过一次，再记就是重复计数
            _fulfill_research(fulfill, exp="R0", stratum="jczq", day=day,
                              match_id=leg["match_id"], artifact=output,
                              data_dir=data_dir, issue=None)
            rows_by_code[board_code] = {"code": board_code, "status": "reused_zucai"}
            continue
        rejected_path = entry["rejected"]
        attempts_total = 0
        rejected = _load_rejected(rejected_path) if rejected_path.exists() else None
        if rejected is not None and not rejected.get("auth_only"):
            attempts_total = int(rejected["attempts_total"])
            if rejected["permanent"]:
                rows_by_code[board_code] = {
                    "code": board_code,
                    "status": "skipped_permanent",
                }
                continue
            if attempts_total >= 3:
                rows_by_code[board_code] = {
                    "code": board_code,
                    "status": "skipped_retry_limit",
                }
                continue
            next_retry_after = rejected.get("next_retry_after")
            if next_retry_after and datetime.fromisoformat(next_retry_after) > started_at:
                rows_by_code[board_code] = {
                    "code": board_code,
                    "status": "skipped_backoff",
                }
                continue
        if datetime.fromisoformat(leg["kickoff_bj"]) <= started_at:
            rows_by_code[board_code] = {
                "code": board_code, "status": PAST_KICKOFF[trial],
                **({"reason": KICKED_OFF} if trial else {})}
            continue
        if available_attempts <= 0:
            rows_by_code[board_code] = {"code": board_code, "status": "skipped_budget"}
            continue

        brief = render_brief(
            code=board_code,
            leg=leg,
            profile_notes=profile(leg["match_id"]),
            lang=lang,
        )
        pending.append((board_code, leg, brief, attempts_total, entry))

    # 预算先给今天还没试过的场次，再给重试（稳定排序：同类内仍按开球先后）；
    # 否则白天的格式重试会把晚上新上板的场次饿死（2026-09-26 024/025）
    # 足彩优先（Jun 2026-09-27）：同为未试过时足彩独有场次排在竞彩前
    pending.sort(key=lambda item: (item[3] > 0, not (item[4]["zucai"]
                                                       or item[4].get("zucai_overlap"))))
    runnable = pending[:available_attempts]
    for board_code, _leg, _brief, _attempts_total, _entry in pending[available_attempts:]:
        rows_by_code[board_code] = {"code": board_code, "status": "skipped_budget"}

    reserved_attempts = len(runnable)
    extra_attempts_available = available_attempts - reserved_attempts

    def reserved_claim() -> Callable[[], bool]:
        first = True

        def claim() -> bool:
            nonlocal first, used_attempts
            if first:
                first = False
                with attempt_lock:
                    if auth_down.is_set():
                        return False
                    used_attempts += 1
                    save_progress()
                return True
            return claim_extra_attempt()

        return claim

    def research_before_kickoff(*, leg: dict, claim_attempt: Callable[[], bool],
                                **kwargs) -> dict:
        """开球闸（硬规矩：绝不给过去的比赛补深研）。一轮研究要排队几十分钟，开跑时没开球
        不等于轮到时没开球：轮到这场时、每次重试前、结果回来时各看一次钟；过了开球就不调
        模型，已经回来的结果也不落盘（开球后写完的研究可能已经看到了比赛）。试跑通道先有
        这道闸，2026-11-25 起现役路径同用（此前现役只在开跑时看一次）。"""
        kickoff = datetime.fromisoformat(leg["kickoff_bj"])
        skipped = {"status": PAST_KICKOFF[trial], "seconds": 0.0, "attempts": 0,
                   "telemetry": {}}
        if kickoff <= current_time():
            return skipped
        result = _research_one(
            leg=leg, claim_attempt=lambda: kickoff > current_time() and claim_attempt(),
            **kwargs)
        if kickoff <= current_time() and result["status"] in ("done", "skipped_budget"):
            return {**skipped, **{key: result[key] for key in ("seconds", "attempts",
                                                                "telemetry")}}
        return result

    model_used = model_label(research_model() if claude is _claude_cli else None)

    def land(item: tuple[str, dict, str, int, dict], result: dict) -> None:
        """一场的会话一结束就落盘（收下或被拒），不等别的场（2026-12-22：三场做完两场时机器
        崩溃，等齐再写把两场一起丢了）。事件账、RSI 义务、标 tier 仍留到全部结束后。"""
        nonlocal used_attempts, written
        board_code, leg, _brief, previous_attempts, entry = item
        output = entry["output"]
        if result["status"] == "auth_failed":
            with attempt_lock:
                used_attempts -= result["attempts"]     # 没调到模型，不占预算
            result = {**result, "attempts": 0}
        elif result["status"] == "skipped_budget" and auth_down.is_set():
            result = {**result, "status": "skipped_auth"}
        document, target = None, output
        if result["status"] == "done":
            research = result.pop("research")
            research["captured_at"] = current_time().isoformat(timespec="seconds")
            # 证据时间由系统盖（2026-09-27）：研究员自填的采集时刻不可信（26133 场4 研究
            # 08:19 落盘，证据却写 12:00）；原值留在 captured_at_declared
            tilt = (research.get("stance") or {}).get("tilt")
            for evidence in (tilt or {}).get("evidence") or []:
                if isinstance(evidence, dict):
                    evidence["captured_at_declared"] = evidence.get("captured_at")
                    evidence["captured_at"] = research["captured_at"]
            for item in ((research.get("rubric") or {}).get("items") or {}).values():
                if isinstance(item, dict) and not item.get("abstain"):
                    item["captured_at_declared"] = item.get("captured_at")
                    item["captured_at"] = research["captured_at"]
            # 实际跑的模型以遥测为准（有回退时配置名说明不了是谁写的）；假回调没有遥测，沿用配置名
            research["model"] = (result.get("telemetry") or {}).get("model") or model_used
            # 交给分析员的那份去水价由系统盖（2026-11-28）：`market_snapshot` 是分析员自由回抄的，
            # 字段名不固定，系统一的类型卡因此出过空卡；分析员自己写的同名字段不算数
            research.pop("price_given", None)
            if isinstance(leg.get("fair"), dict):
                research["price_given"] = {k: leg["fair"].get(k) for k in ("home", "draw", "away")}
            # 研究引用制（2026-10-27 P1）：来源账 + 可选回抓，落原件；行上留读数给日报
            sources = attach_sources(research, probe=probe, pages=pages)
            coverage = research.get("coverage") or {}
            quotes = sources.get("quotes") or {}
            result["sources_row"] = {
                "urls_cited": len(sources["urls"]), "sites_cited": len(sources["sites"]),
                "probe_ok": sources.get("probe_ok"),
                "converged": coverage.get("converged"), "stop_reason": coverage.get("stop_reason"),
                "tipster_urls": sources["tipster_urls"],
                "quotes_checked": quotes.get("checked"), "quotes_found": quotes.get("found"),
                "quotes_missing": quotes.get("missing"),
            }
            document = research
        elif result["status"] == "rejected":
            last_attempt_at = current_time()
            attempts_total = previous_attempts + result["counted_attempts"]
            rejected_path = entry["rejected"]
            previous_errors: list[str] = []
            auth_refund = _auth_refund(rejected_path)
            if rejected_path.exists():
                previous_document = json.loads(
                    rejected_path.read_text(encoding="utf-8")
                )
                previous_errors = [
                    error for error in previous_document.get("attempt_errors") or []
                    if not _outage_error(error)
                ]
            attempt_errors = previous_errors + result["attempt_errors"]
            permanent = bool(result["permanent"])
            next_retry_after = (
                None
                if permanent
                else _retry_after(last_attempt_at, attempts_total)
            )
            rejected = {
                "code": board_code,
                "attempts": result["attempts"],
                "attempts_total": attempts_total,
                "last_attempt_at": last_attempt_at.isoformat(timespec="seconds"),
                "next_retry_after": (
                    next_retry_after.isoformat(timespec="seconds")
                    if next_retry_after is not None
                    else None
                ),
                "permanent": permanent,
                "attempt_errors": attempt_errors,
                "error": result["error"],
                "raw_output": result["raw_output"],
                **({"auth_refund": auth_refund} if auth_refund else {}),
            }
            document, target = rejected, rejected_path
        telemetry = result.get("telemetry") or {}
        row = {
            "code": board_code,
            "status": result["status"],
            **({"reason": KICKED_OFF} if result["status"] == f"skipped_{KICKED_OFF}" else {}),
            "seconds": result["seconds"],
            "attempts": result["attempts"],
            "model": telemetry.get("model") or model_used,
            # 研究遥测（2026-10-26）：真 CLI 走 json 输出才有；假回调为 None
            **{key: telemetry.get(key) for key in TELEMETRY_KEYS if key != "model"},
            **{key: None for key in SOURCE_KEYS},
            **(result.get("sources_row") or {}),
        }
        with attempt_lock:
            rows_by_code[board_code] = row
            if result["status"] == "done":
                written += 1
                landed.append({"code": board_code, "output": str(output),
                               "match_id": leg["match_id"], "zucai": entry["zucai"],
                               "zucai_overlap": bool(entry.get("zucai_overlap")),
                               "issue": entry["issue"] if entry["zucai"] else None})
            # 账先写、原件后写：断在两步之间，下一轮看得出这场没有原件；反过来就会留下
            # 查不到是哪一轮写的原件
            save_progress()
        if document is not None:
            _atomic_json_write(target, document, durable=True)

    def research_and_land(item: tuple[str, dict, str, int, dict]) -> None:
        _board_code, leg, brief, attempts_total, _entry = item
        land(item, research_before_kickoff(
            prompt=prompt,
            brief=brief,
            leg=leg,
            claude=watched_claude,
            claim_attempt=reserved_claim(),
            max_attempts=min(MAX_ATTEMPTS, 3 - attempts_total),
            lang=lang,
        ))

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(research_and_land, item) for item in runnable]
    for future in futures:
        future.result()

    if not trial:
        # 按排队顺序收尾，与逐场落盘之前一致
        rank = {item[0]: index for index, item in enumerate(runnable)}
        landed.sort(key=lambda item: rank[item["code"]])
        researched.update(_settle_landed(landed, day=day, data_dir=data_dir, fulfill=fulfill,
                                         save=save_progress))
    _mark_deep_research(board_path, researched)
    report = {
        **run_head,
        "used_attempts": used_attempts,
        "written": written,
        "auth_failed": auth_down.is_set(),
        "outage": sorted(outage_kinds),
        "concurrency": concurrency,
        "started_at": started_at.isoformat(timespec="seconds"),
        "finished_at": current_time().isoformat(timespec="seconds"),
        "matches": [rows_by_code[entry["key"]] for entry in entries],
        # 接手了上一轮断掉时已落盘的几场（CLI 据此照样刷新）；平时没有这个键
        **({"recovered": recovered} if recovered else {}),
        **run_tail,
    }
    ledger.append(report)
    projection = run_dir / f"research-run-{day}.json"
    ledger.write_daily_projection(projection)
    _attach_telemetry(projection)
    day_lock.close()
    return report
