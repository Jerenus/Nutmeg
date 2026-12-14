"""分析包起草员（类 Super-agent S5.1，2026-11-17 计划）。

为一期足彩起草 `/zucai-packet` 的 A 三屏（§0–§2 + 旁车），只写 `zucai/drafts/<期>/<run_id>/`：
- 确定性的格由代码出（packet_defaults）；模型只写逐场散文与条件逐条标记（14 次闭合调用）
  和一次组合散文；④⑤ 机械 lint 只许往下改；
- shadow：停售前对谁都不可见（卡片、brief、看门狗都不显示），只落事件——这是唯一的无锚定对照期；
  live：卡片注释显示草稿；
- 永不写 live 包（`<期>-packet.md/json`）、不调 notify、不进提案收件箱；转正只由人跑
  `nutmeg packet promote`（拒过期草稿）。

开关（`NUTMEG_AGENT_PACKET_DRAFTER`，默认 off）是真调模型的最后一道闸：`run()` 不注入 `call`
时现读设置，off 一律不调——CLI、`--manual`、路由、Python 直调都一样，没有旁路；
默认调用每次调用前还会再现读一次（开着跑到一半被关掉，余下的调用也不发）。
"""
from __future__ import annotations

import fcntl
import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.agent.workers.packet_defaults import (
    CIRCLED,
    N_BY_TIER,
    computed_tier,
    mechanical_q4,
    row_default,
)
from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.files import read_json
from nutmeg.decision.packet_doc import VETO_TIERS, c_marks_12, licence

REPO = Path(__file__).resolve().parents[3]
MODES = ("off", "shadow", "live")
LANE = "packet_draft"
TOO_CLOSE = timedelta(hours=3)
LINEUP_BEFORE_KICKOFF = timedelta(minutes=60)


@dataclass(frozen=True)
class Skip:
    reason: str
    detail: str = ""


class DraftInputError(ValueError):
    pass


@dataclass
class MatchInputs:
    no: str
    name: str
    fair: dict[str, float]
    research_path: str
    research: dict
    tier: str
    edge_down: bool
    prescription: str | None
    market_read: str | None
    anchor_fail: bool
    anchor_contradicted: list[str]
    rest_days: int | None
    lineup_at: str | None
    lineup_before_close: bool
    rotation_window: bool
    crowd_row: dict | None = None
    leg: dict | None = None            # legs-base 这一场：许可否决项的预警、C 档 ①② 机械判


@dataclass
class DraftInputs:
    issue: str
    deadline: datetime
    matches: list[MatchInputs]
    # 路径 → sha256（manifest 存，查「输入已变」）
    files: dict[str, str] = field(default_factory=dict)


def current_setting() -> str:
    """开关现读 `.env`（不用带缓存的 get_settings：改了 .env 路由进程里残留的旧值不算数）。"""
    from nutmeg.config.settings import AppSettings

    return AppSettings().agent_packet_drafter


def effective_mode(requested: str | None, *, manual: bool, setting: str | None = None) -> str:
    """有效档位＝min(参数, 设置)。设置为 off → off（`--manual` 也绕不过）；
    `--manual`（Jun 手动校准）最高 shadow、永不 live。"""
    if setting is None:
        setting = current_setting()
    if setting == "off":
        return "off"
    want = requested or setting
    if manual:
        want = MODES[min(MODES.index(want), MODES.index("shadow"))]
    return MODES[min(MODES.index(want), MODES.index(setting))]


def drafts_dir(data_dir, issue: str) -> Path:
    return Path(data_dir) / "zucai" / "drafts" / str(issue)


def runs(data_dir, issue: str) -> list[dict]:
    """各次运行的 manifest（不含进行中的 .tmp-*），按 run_id 升序。"""
    root = drafts_dir(data_dir, issue)
    out = []
    for path in sorted(root.glob("*/manifest.json")) if root.exists() else []:
        if not path.parent.name.startswith("."):
            out.append(json.loads(path.read_text(encoding="utf-8")) | {"dir": str(path.parent)})
    return out


def latest(data_dir, issue: str) -> dict | None:
    done = runs(data_dir, issue)
    return done[-1] if done else None


def live_ready(data_dir, issue: str) -> dict | None:
    """卡片与看门狗唯一能看到的草稿：live 档、已就位的最近一份。shadow 一律不给（盲测）。"""
    live = [m for m in runs(data_dir, issue) if m.get("mode") == "live"
            and m.get("status") == "ready"]
    return live[-1] if live else None


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() if Path(path).exists() else "-"


def input_changed(manifest: dict) -> bool:
    """输入文件有变。`provenance:` 前缀的只作出处、`override:` 前缀的是内容哈希，
    都不按路径重算。"""
    return any(_sha(Path(p)) != sha for p, sha in (manifest.get("files") or {}).items()
               if not p.startswith(("provenance:", "override:")))


def preflight(data_dir, issue: str, *, now: datetime, mode: str) -> Skip | None:
    """零模型、只读：这一期现在能不能起草。"""
    from nutmeg.agent import budget
    from nutmeg.agent.cards import zucai_card
    from nutmeg.config.settings import AppSettings

    if mode == "off":
        return Skip("flag_off")
    card = zucai_card(data_dir, issue, now=now)
    if card is None:
        return Skip("no_issue")
    state = {name: (ok, note) for name, ok, note in card.steps}
    if not state.get("研究", (False, ""))[0]:
        return Skip("research_incomplete", state.get("研究", (False, ""))[1])
    if not state.get("核验", (False, ""))[0]:
        return Skip("factcheck_incomplete", state.get("核验", (False, ""))[1])
    deadline = parse_bj(card.deadline)
    if deadline is None or deadline - now < TOO_CLOSE:
        return Skip("too_close", str(card.deadline))
    zdir = Path(data_dir) / "zucai"
    if mode == "live" and ((zdir / f"{issue}-packet.md").exists()
                           or (zdir / f"{issue}-packet.json").exists()):
        return Skip("live_packet_exists")
    if len(runs(data_dir, issue)) >= AppSettings().packet_draft_max_runs:
        return Skip("max_runs")
    if (why := budget.degraded(data_dir, now=now)):
        return Skip("auth_or_limit_down", why)
    return None


def gather(data_dir, issue: str, *, now: datetime) -> DraftInputs:
    """只读收集一期的输入，并记下每个输入文件的 sha（manifest 用来判「输入已变」）。"""
    from nutmeg.decision.fact_check import flags, sidecar_path
    from nutmeg.decision.overrides import effective_research, load_overrides
    from nutmeg.decision.zucai_auto_judgment import _jczq_research_by_match_id, _research_path
    from nutmeg.decision.zucai_identity import load_channel_map

    data_dir = Path(data_dir)
    zdir = data_dir / "zucai"
    issue_doc = read_json(zdir / f"{issue}-issue.json", None)
    if not issue_doc:
        raise DraftInputError(f"缺 {issue}-issue.json")
    deadline = parse_bj(issue_doc.get("sale_deadline"))
    if deadline is None:
        raise DraftInputError(f"{issue}-issue.json 没有停售时刻")
    legs = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
    draft = read_json(zdir / f"{issue}-draft.json", {}) or {}
    presc = (draft.get("prescription") or {}).get("faces") or {}
    team = dict((read_json(zdir / f"{issue}-team-load.json", {}) or {}).get("rows") or [])
    poly = read_json(zdir / f"{issue}-polymarket.json", {}) or {}
    poly_rows = ((poly.get("snapshots") or [{}])[-1].get("rows") or {}) if poly else {}
    day = str(issue_doc.get("sale_deadline") or "")[:10]
    mapped = {no: mid for mid, no in load_channel_map(zdir, issue).items()}
    jczq = _jczq_research_by_match_id(data_dir, day) if day else {}
    files = {}
    for name in ("issue.json", "legs-base.json", "draft.json", "team-load.json", "polymarket.json"):
        path = zdir / f"{issue}-{name}"
        files[str(path)] = _sha(path)
    # §1d/§1e 读仓库样本表（假设 5）：记 sha 只作出处；键带 `provenance:` 前缀，input_changed 跳过它
    samples = REPO / "experiments" / "decision-samples-v1.jsonl"
    files[f"provenance:{samples}"] = _sha(samples)
    matches = []
    for m in issue_doc.get("matches") or []:
        no = str(m["match_no"])
        path = _research_path(zdir, issue, no, mapped, jczq)
        if path is None:
            raise DraftInputError(f"场 {no} 缺研究")
        fair = {f: float(p) for f, p in ((legs.get(no) or {}).get("fair") or {}).items()}
        if len(fair) != 3:
            raise DraftInputError(f"场 {no} legs-base 缺 fair")
        research = effective_research(path)
        files[str(path)] = _sha(path)
        files[str(sidecar_path(path))] = _sha(sidecar_path(path))
        override = [r for r in load_overrides(path.parent) if r.get("research") == path.name]
        files[f"override:{path.name}"] = hashlib.sha256(
            json.dumps(override, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        anchor = research.get("anchor_side")
        hits = [h["claim"] for row in flags([path])["rows"] for h in row["hits"]
                if h["where"] == "锚方"]
        load = ((team.get(no) or {}).get(f"{anchor}_load") or {}) \
            if anchor in ("home", "away") else {}
        kickoff = parse_bj(m.get("kickoff_bj"))
        lineup = kickoff - LINEUP_BEFORE_KICKOFF if kickoff else None
        tier, edge = computed_tier(fair)
        q5 = (research.get("license_questions") or {}).get("q5_no_rotation_window")
        matches.append(MatchInputs(
            no=no, name=f"{m.get('home_team')}-{m.get('away_team')}", fair=fair,
            research_path=str(path), research=research, tier=tier, edge_down=edge,
            prescription=presc.get(no),
            market_read=(research.get("stance") or {}).get("market_read"),
            anchor_fail=research.get("anchor_integrity") == "fail",
            anchor_contradicted=hits, rest_days=load.get("rest_days"),
            lineup_at=lineup.strftime("%H:%M") if lineup else None,
            lineup_before_close=bool(lineup and lineup <= deadline),
            rotation_window=q5 is False,
            # 足彩 polymarket 快照按场号记键（2026-11 实况）；老格式「期-场」也认
            crowd_row=poly_rows.get(no) or poly_rows.get(f"{issue}-{no}"),
            leg=legs.get(no) if isinstance(legs.get(no), dict) else None))
    return DraftInputs(issue=str(issue), deadline=deadline, matches=matches, files=files)


def input_hash(inputs: DraftInputs) -> str:
    blob = json.dumps(sorted(inputs.files.items()), ensure_ascii=False).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def validate_row(raw: dict, m: MatchInputs) -> tuple[dict, list[str]]:
    """模型的一行 → 决策表一行：条件补齐、④⑤ 只许降、k/n 与默认动作由代码算。"""
    lint: list[str] = []
    n = N_BY_TIER[m.tier]
    k, cond, marks = None, "—", None
    if n is not None:
        given = {int(c.get("no", 0)): c for c in raw.get("conds") or [] if isinstance(c, dict)}
        if sorted(given) != list(range(1, n + 1)):
            lint.append(f"场 {m.no} 条件数 {len(given)}≠{n}：缺的记 ?")
        conds = []
        for i in range(1, n + 1):
            c = given.get(i) or {"mark": "?", "why": "模型未给"}
            conds.append([c.get("mark") if c.get("mark") in ("✓", "✗", "?") else "?",
                          str(c.get("why") or "")])
        if m.tier in ("B", "b"):
            forced = mechanical_q4(contradicted=m.anchor_contradicted, rest_days=m.rest_days,
                                   lineup_before_close=m.lineup_before_close,
                                   rotation_window=m.rotation_window)
            if forced and conds[3][0] == "✓":
                lint.append(f"场 {m.no} ④ 模型记 ✓，机械判 {forced[0]}：{forced[1]}")
                conds[3] = list(forced)
            if raw.get("consistency") != "同向" and conds[4][0] == "✓":
                lint.append(f"场 {m.no} ⑤ 一致性为「{raw.get('consistency')}」，✓ 改 ✗")
                conds[4] = ["✗", f"一致性「{raw.get('consistency')}」"]
        if m.tier == "C":
            # C 档 ①② 由代码判（2026-12-14 重写：研究保面≠市场第二面、PM 热门面 +2pp 且有量）
            for i, (mark, why) in c_marks_12(m.leg, m.crowd_row).items():
                idx = int(i) - 1
                if conds[idx][0] != mark:
                    lint.append(f"场 {m.no} C 档 {CIRCLED[idx]} 模型记 {conds[idx][0]}，"
                                f"机械判 {mark}：{why}")
                conds[idx] = [mark, why]
        k = sum(1 for mark, _ in conds if mark == "✓")
        cond = " ".join(f"{CIRCLED[i]} {mark} {why}".strip() for i, (mark, why) in enumerate(conds))
        marks = {str(i + 1): mark for i, (mark, _) in enumerate(conds)}
    vetoes = None
    if m.tier in VETO_TIERS:
        vetoes = licence({"tier": m.tier, "k": k, "n": n, "marks": marks}, m.leg)["vetoes"]
    d = row_default(tier=m.tier, k=k, n=n, fair=m.fair, prescription=m.prescription,
                    market_read=m.market_read, anchor_fail=m.anchor_fail,
                    coin_rule_b=bool(raw.get("rule_b_coin")), vetoes=vetoes)
    if m.edge_down:
        lint.append(f"场 {m.no} 边线：按下一档 {m.tier}")
    if m.tier == "D" and raw.get("c1"):
        lint.append(f"场 {m.no} D 档 c1 已置空")
    row = {"no": m.no, "tier": m.tier, "edge_down": m.edge_down, "fair": m.fair, "k": k, "n": n,
           "marks": marks,
           "cond": cond, "default": d["default"], "sfc_default": d["sfc_default"],
           "default_note": d["default_note"], "licensed": d["licensed"], "dead": d["dead"],
           "anchor": raw.get("anchor"), "hole": raw.get("hole"), "flip": raw.get("flip"),
           "consistency": raw.get("consistency"), "crowd": raw.get("crowd"),
           "converged": raw.get("converged"), "watch": raw.get("watch"),
           "lineup_at": m.lineup_at, "lineup_before_close": m.lineup_before_close,
           "unknowable": raw.get("unknowable"),
           "c1": None if m.tier == "D" else raw.get("c1"), "d1": None,
           "evidence_md": raw.get("evidence_md") or ""}
    return row, lint


# —— 编排（Task 17）——————————————————————————————————————————————————————
MAX_ROW_RETRIES = 3
ROW_CONCURRENCY = 3
ROW_TIMEOUT_S = 300
COMPOSE_TIMEOUT_S = 600
WALL = timedelta(minutes=75)          # 低于 S3 的 JOB_STUCK=2h，看门狗不误报


class Outage(RuntimeError):
    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


class DraftFailed(RuntimeError):
    def __init__(self, kind: str, detail: str = ""):
        super().__init__(f"{kind}：{detail}")
        self.kind, self.detail = kind, detail


def _default_call():
    """真模型调用：S4/S5 闭合调用。构造时与每次调用前都现读开关——off 就拒（没有旁路）。"""
    from nutmeg.config.settings import AppSettings
    from nutmeg.decision.claude_models import run_claude_closed

    s = AppSettings()
    if s.agent_packet_drafter == "off":
        raise DraftFailed("flag_off", "NUTMEG_AGENT_PACKET_DRAFTER=off：不真调模型")

    def call(system: str, stdin: str, *, schema: dict, budget_usd: float, timeout: int):
        if current_setting() == "off":
            raise DraftFailed("flag_off", "运行中开关被关：余下调用不发")
        return run_claude_closed(system, stdin, model=s.model_packet or None, schema=schema,
                                 budget_usd=budget_usd, timeout=timeout,
                                 effort=s.packet_draft_effort or None)

    return call


def _log(kind: str, no: str | None, attempt: int, res) -> dict:
    return {"kind": kind, "no": no, "attempt": attempt, "code": res.code, "failure": res.failure,
            "meta": res.meta, "detail": (res.detail or "")[-200:]}


def _check_outage(results) -> None:
    for res in results:
        if res.failure in ("auth", "limit"):
            raise Outage(res.failure)


def draft_rows(inputs: DraftInputs, *, system: str, call, row_usd: float, wall_at: float,
               calls_log: list) -> tuple[list[dict], list[str]]:
    """14 行并发起草；失败的行最多重试 MAX_ROW_RETRIES 行、每行一次；登录 / 额度失效即中止。"""
    import time
    from concurrent.futures import ThreadPoolExecutor

    from nutmeg.agent.workers.packet_prompt import ROW_SCHEMA, row_stdin

    def one(m: MatchInputs, attempt: int):
        res = call(system, row_stdin(m), schema=ROW_SCHEMA, budget_usd=row_usd,
                   timeout=ROW_TIMEOUT_S)
        calls_log.append(_log("row", m.no, attempt, res))
        return m.no, res

    with ThreadPoolExecutor(ROW_CONCURRENCY) as pool:
        results = dict(pool.map(lambda m: one(m, 1), inputs.matches))
    _check_outage(results.values())
    failed = [m for m in inputs.matches if results[m.no].failure is not None]
    if len(failed) > MAX_ROW_RETRIES:
        raise DraftFailed("schema", f"{len(failed)} 行失败，重试上限 {MAX_ROW_RETRIES}")
    for m in failed:
        if time.monotonic() > wall_at:
            raise DraftFailed("wall", "整次运行超过 75 分钟")
        no, res = one(m, 2)
        results[no] = res
    _check_outage(results.values())
    still = [no for no, res in results.items() if res.failure is not None]
    if still:
        raise DraftFailed("schema", "重试后仍失败：" + ",".join(still))
    rows, lint = [], []
    for m in inputs.matches:
        row, more = validate_row(json.loads(results[m.no].text), m)
        rows.append(row)
        lint += more
    return rows, lint


def compose(issue: str, rows: list[dict], shapes: dict, *, system: str, call,
            compose_usd: float, calls_log: list) -> dict:
    from nutmeg.agent.workers.packet_prompt import SHAPES_SCHEMA, compose_stdin

    for attempt in (1, 2):
        res = call(system, compose_stdin(issue, rows, shapes), schema=SHAPES_SCHEMA,
                   budget_usd=compose_usd, timeout=COMPOSE_TIMEOUT_S)
        calls_log.append(_log("compose", None, attempt, res))
        _check_outage([res])
        if res.failure is None:
            return json.loads(res.text)
    raise DraftFailed("schema", "组合散文两次失败")


def _emit(data_dir, topic: str, issue: str, payload: dict) -> None:
    from nutmeg.agent import events

    events.emit(data_dir, topic, f"zucai:{issue}", payload, source="packet-drafter")


def _skip(data_dir, issue: str, skip: Skip, dry_run: bool) -> dict:
    if not dry_run:
        _emit(data_dir, "packet.draft.skipped", issue, {"reason": skip.reason,
                                                        "detail": skip.detail})
    return {"status": "skipped", "reason": skip.reason, "detail": skip.detail}


def _write(path: Path, content) -> None:
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False,
                                                                indent=1)
    path.write_text(text, encoding="utf-8")


def run(data_dir, issue: str, *, now: datetime, mode: str, call=None, capture=None,
        dry_run: bool = False, manual: bool = False) -> dict:
    """起草一期。`call=None`＝真调模型：此时现读开关，`mode` 高于有效档位（开关 off 时有效档位
    就是 off，`manual` 也一样）就直接跳过、一次都不调——开关的最后一道闸在这里，不只在 CLI。
    `dry_run`：不调模型、不写盘，只报最坏次数与标价。测试一律注入 `call`。"""
    import os
    import time

    from nutmeg.agent import budget
    from nutmeg.agent.workers.packet_defaults import decide_shapes
    from nutmeg.agent.workers.packet_prompt import system_prompt
    from nutmeg.agent.workers.packet_render import d1_line, render_md
    from nutmeg.agent.workers.packet_sections import capture_sections
    from nutmeg.config.settings import AppSettings
    from nutmeg.decision.packet_doc import check_delivery
    from nutmeg.decision.white_line import budget as white_line_budget
    from nutmeg.decision.zucai_draft import load_board

    data_dir = Path(data_dir).resolve()
    settings = AppSettings()
    if call is None and not dry_run and mode != effective_mode(
            mode, manual=manual, setting=settings.agent_packet_drafter):
        return _skip(data_dir, issue, Skip("flag_off", f"设置 {settings.agent_packet_drafter}"),
                     dry_run)
    skip = preflight(data_dir, issue, now=now, mode=mode)
    if skip:
        return _skip(data_dir, issue, skip, dry_run)
    try:
        inputs = gather(data_dir, issue, now=now)
    except DraftInputError as exc:
        return _skip(data_dir, issue, Skip("inputs_missing", str(exc)), dry_run)
    digest = input_hash(inputs)
    prev = latest(data_dir, issue)
    if prev and prev.get("input_hash") == digest and prev.get("status") == "ready":
        return _skip(data_dir, issue, Skip("same_inputs_drafted", prev["run_id"]), dry_run)
    calls_max = len(inputs.matches) + MAX_ROW_RETRIES + 2
    usd_cap = round((len(inputs.matches) + MAX_ROW_RETRIES) * settings.packet_draft_row_usd
                    + 2 * settings.packet_draft_compose_usd, 2)
    if dry_run:
        return {"status": "dry_run", "mode": mode, "input_hash": digest, "calls_max": calls_max,
                "usd_cap": usd_cap}
    if call is None:
        try:
            call = _default_call()
        except DraftFailed as exc:
            return _skip(data_dir, issue, Skip(exc.kind, exc.detail), False)
    root = drafts_dir(data_dir, issue)
    root.mkdir(parents=True, exist_ok=True)
    with open(root / ".lock", "a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        reservation = budget.reserve_lane(data_dir, LANE, calls=calls_max, usd_cap=usd_cap,
                                          now=now)
        if reservation is None:
            return _skip(data_dir, issue, Skip("budget_exhausted"), False)
        run_id = f"{now:%Y%m%dT%H%M%S}-{digest[:6]}"
        tmp, final = root / f".tmp-{run_id}", root / run_id
        tmp.mkdir()
        calls_log: list[dict] = []
        stamp = now.isoformat(timespec="seconds")
        manifest = {"run_id": run_id, "issue": str(issue), "mode": mode, "status": "running",
                    "failure": None, "input_hash": digest, "files": inputs.files,
                    "started_at": stamp, "deadline": inputs.deadline.isoformat(),
                    "visible_from": stamp if mode == "live" else inputs.deadline.isoformat(),
                    "manual": manual, "model": settings.model_packet or "default", "lint": []}
        _emit(data_dir, "packet.draft.started", issue, {"run_id": run_id, "mode": mode,
                                                        "input_hash": digest})
        started_mono = time.monotonic()
        wall_at = started_mono + WALL.total_seconds()
        try:
            row_sys, prompt_sha = system_prompt(REPO, role="row")
            compose_sys, _ = system_prompt(REPO, role="compose")
            manifest["prompt_sha"] = prompt_sha
            sections = (capture or capture_sections)(data_dir, issue, tmp, now=stamp)
            manifest["captured_at"] = stamp
            rows, lint = draft_rows(inputs, system=row_sys, call=call,
                                    row_usd=settings.packet_draft_row_usd, wall_at=wall_at,
                                    calls_log=calls_log)
            for row in rows:
                row["d1"] = d1_line(sections.get("structure-align", ""), row["no"])
            board = load_board(data_dir, issue)
            shapes = decide_shapes(board, rows, budget_yuan=white_line_budget(data_dir, issue))
            if time.monotonic() > wall_at:
                raise DraftFailed("wall", "整次运行超过 75 分钟")
            prose = compose(str(issue), rows, shapes, system=compose_sys, call=call,
                            compose_usd=settings.packet_draft_compose_usd, calls_log=calls_log)
            # 就位时刻＝注入的起始时钟 + 实际耗时（测试注入时钟可复现；验收读「停售前 ≥6h 就位」）
            done_at = now + timedelta(seconds=time.monotonic() - started_mono)
            manifest.update(status="ready", lint=lint,
                            ready_at=done_at.isoformat(timespec="seconds"),
                            lead_hours=round((inputs.deadline - done_at).total_seconds() / 3600, 2))
            doc = {"issue": str(issue), "built_at": manifest["ready_at"],
                   "drafted_by": "packet-drafter", "run_id": run_id, "prompt_sha": prompt_sha,
                   "input_hash": digest, "mode": mode, "default": shapes["default"],
                   "rows": rows, "main_shape": shapes["main_shape"],
                   "alternatives": shapes["alternatives"], "signed_bold": []}
            _write(tmp / f"{issue}-packet.json", doc)
            _write(tmp / f"{issue}-packet.md", render_md(doc, sections, prose, manifest))
            check = check_delivery(data_dir, issue, overlay=tmp)
            _write(tmp / "check.json", check)
            manifest.update(check_ok=bool(check["ready"]), check_errors=len(check["errors"]))
        except Outage as exc:
            budget.mark_degraded(data_dir, exc.kind, now=now, detail="packet-drafter")
            manifest.update(status="failed", failure=exc.kind)
        except DraftFailed as exc:
            manifest.update(status="failed", failure=exc.kind, detail=exc.detail)
        except Exception as exc:  # noqa: BLE001 —— 任何意外都要落 manifest、退预算、发 failed 事件
            manifest.update(status="failed", failure="error",
                            detail=f"{type(exc).__name__}: {exc}"[:200])
        finally:
            used = sum(float((c["meta"] or {}).get("cost_usd") or 0) for c in calls_log)
            budget.settle_lane(data_dir, reservation, calls_used=len(calls_log), usd_used=used)
            zdir = data_dir / "zucai"
            manifest.update(calls=len(calls_log), cost_usd=round(used, 4),
                            superseded_by_session=(zdir / f"{issue}-packet.md").exists()
                            or (zdir / f"{issue}-packet.json").exists())
            (tmp / "calls.jsonl").write_text(
                "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in calls_log), "utf-8")
            _write(tmp / "manifest.json", manifest)
            os.rename(tmp, final)
    payload = {k: manifest.get(k) for k in ("run_id", "mode", "check_ok", "check_errors",
                                            "calls", "cost_usd", "failure", "lead_hours",
                                            "superseded_by_session")}
    topic = "packet.draft.ready" if manifest["status"] == "ready" else "packet.draft.failed"
    _emit(data_dir, topic, issue, payload)
    if manifest.get("failure") == "auth":
        print("⚠️ claude CLI 认证失败（登录过期）：起草已停，预算已退还，未记永久", flush=True)
    return manifest | {"dir": str(final)}
