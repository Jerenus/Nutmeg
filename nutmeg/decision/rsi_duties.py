"""RSI 义务排期与结账用到的取数、对号与台账助手。

2026-11-23 从 `interfaces/cli/rsi.py` 原样搬来（函数体未改，只去掉名字前的下划线）：这些函数
不碰命令行，却住在命令行层里，决策层别的模块用不到它们。内容分四组——业务日与开球时刻
（`business_day`、`*_kickoffs`）、足彩与竞彩两侧身份的对号（`scheduled_*`、`channel_twins`、
`keep_scheduled_identity`）、从已登记实验派生新登记原件（`fork_registry_doc`、
`doc_from_source`）、巡检与结账的台账读数（`duty_ledger`、`concluded_experiments`、
`balance_reads_ready`、`official_zucai_outcomes`、`same_grade`）。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.decision.bj_time import BJ, bj_iso
from nutmeg.decision.faces import FACE_OF
from nutmeg.decision.files import write_text_atomic
from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork


def write_registry_doc(target_path: Path, doc: dict) -> None:
    write_text_atomic(target_path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


def business_day(at: datetime) -> str:
    local = at.astimezone(BJ)
    if local.hour < 7:
        local -= timedelta(days=1)
    return local.date().isoformat()


def earliest_kickoff(data_dir: Path, issue: str | None) -> str | None:
    if not issue:
        return None
    p = data_dir / "zucai" / f"{issue}-issue.json"
    if not p.exists():
        return None
    matches = json.loads(p.read_text("utf-8"))["matches"]
    kos = [bj_iso(str(m["kickoff_bj"])) for m in matches if m.get("kickoff_bj")]
    return min(kos) if kos else None


def jczq_match_kickoffs(data_dir: Path, day: str) -> dict[str, str]:
    path = data_dir / "jczq" / "daily" / day / "jczq-legs-base.json"
    if not path.exists():
        return {}
    legs = json.loads(path.read_text(encoding="utf-8")).get("legs") or {}
    return {
        str(leg["match_id"]): bj_iso(str(leg["kickoff_bj"]))
        for leg in legs.values()
        if leg.get("match_id") and leg.get("kickoff_bj")
    }


def zucai_match_kickoffs(data_dir: Path, issue: str | None) -> dict[str, str]:
    if issue is None:
        return {}
    issue_path = data_dir / "zucai" / f"{issue}-issue.json"
    ids_path = data_dir / "zucai" / f"{issue}-store-ids.json"
    if not issue_path.exists() or not ids_path.exists():
        return {}
    matches = json.loads(issue_path.read_text(encoding="utf-8")).get("matches") or []
    kickoff_by_no = {
        int(match["match_no"]): bj_iso(str(match["kickoff_bj"]))
        for match in matches
        if match.get("match_no") is not None and match.get("kickoff_bj")
    }
    payload = json.loads(ids_path.read_text(encoding="utf-8"))
    rows = payload.values() if isinstance(payload, dict) else payload
    return {
        str(row["match_id"]): kickoff_by_no[int(row["match_no"])]
        for row in rows
        if row.get("match_id") and int(row["match_no"]) in kickoff_by_no
    }


def population_match_kickoffs(
    data_dir: Path,
    *,
    day: str,
    issue: str | None,
    populations: set[str],
    kernel=None,
) -> dict[str, dict[str, str]]:
    from nutmeg.decision.rsi_population import matches_for_population

    jczq = jczq_match_kickoffs(data_dir, day)
    zucai = zucai_match_kickoffs(data_dir, issue)
    kickoff_by_match = {**zucai, **jczq}
    out = {
        population: {
            row["match_id"]: kickoff_by_match[row["match_id"]]
            for row in matches_for_population(
                population, day=day, issue=issue, data_dir=data_dir
            )
            if row["match_id"] in kickoff_by_match
        }
        for population in populations
    }
    if kernel is not None and "both" in out and issue:
        out["both"] = keep_scheduled_identity(kernel, data_dir, day=day, issue=issue,
                                               kickoffs=out["both"])
    return out


def scheduled_zucai_alias(kernel, data_dir: Path, *, day: str, issue: str) -> dict[str, str]:
    """{竞彩侧 match_id: 这一天已按足彩侧 id 排过义务的 match_id}。

    并集池里竞彩/足彩重叠的场在内核有两个 Match id（足彩 `<期>-store-ids` 一套、竞彩
    legs-base 一套），对号靠 channel-map。只返回两侧 id 不同且足彩侧已排义务的场。"""
    from nutmeg.decision.zucai_identity import load_channel_map

    zdir = Path(data_dir) / "zucai"
    mapping = load_channel_map(zdir, issue)
    if not mapping:
        return {}
    store_path = zdir / f"{issue}-store-ids.json"
    store = json.loads(store_path.read_text(encoding="utf-8")) if store_path.exists() else {}
    with OntologyUnitOfWork(kernel.engine) as uow:
        scheduled = {
            row.match_id
            for duty in uow.rsi.all_duties()
            for row in uow.rsi.duty_instances_for_day(duty.duty_id, day)
        }
    out: dict[str, str] = {}
    for jczq_id, match_no in mapping.items():
        zucai_id = (store.get(str(match_no)) or {}).get("match_id")
        if zucai_id and zucai_id != jczq_id and zucai_id in scheduled:
            out[jczq_id] = zucai_id
    return out


def channel_twins(data_dir: Path, issue: str) -> dict[str, str]:
    """{竞彩侧 id: 足彩侧 id} ∪ {足彩侧 id: 竞彩侧 id}：同一场在内核的两个身份
    （channel-map × store-ids）。"""
    from nutmeg.decision.zucai_identity import load_channel_map

    zdir = Path(data_dir) / "zucai"
    store_path = zdir / f"{issue}-store-ids.json"
    store = json.loads(store_path.read_text(encoding="utf-8")) if store_path.exists() else {}
    out: dict[str, str] = {}
    for jczq_id, match_no in load_channel_map(zdir, issue).items():
        zucai_id = (store.get(str(match_no)) or {}).get("match_id")
        if zucai_id and zucai_id != jczq_id:
            out[jczq_id] = zucai_id
            out[zucai_id] = jczq_id
    return out


def scheduled_duty_identities(kernel, data_dir: Path, *, duty_id: str, day: str, match: str,
                               issue: str | None) -> list[str]:
    """履约认两侧身份（2026-10-14）。重叠场的义务可能按足彩侧 id 排（keep_scheduled_identity）、
    也可能两侧各一条；研究只按竞彩板的 id 履约 → 足彩侧那条到开球即过期：R1 自 10-10 起每天
    5–7 个假缺口（26140 六场、26141 六场），同 F9 10-12 的死法。
    返回这一天排过的身份（本 id、对上的另一侧 id），都没排过就原样返回让动作照旧报错。"""
    with OntologyUnitOfWork(kernel.engine) as uow:
        rows = uow.rsi.duty_instances_for_day(duty_id, day)
    scheduled = {row.match_id for row in rows}
    issues = {row.issue for row in rows if row.issue}
    resolved = issue or (next(iter(issues)) if len(issues) == 1 else None)
    twin = channel_twins(data_dir, resolved).get(match) if resolved else None
    found = [m for m in (match, twin) if m and m in scheduled]
    return found or [match]


def keep_scheduled_identity(kernel, data_dir: Path, *, day: str, issue: str,
                             kickoffs: dict[str, str]) -> dict[str, str]:
    """并集池同一场比赛只排一条义务（2026-10-05）。channel-map 18:30 才落地：之前足彩场按
    足彩侧 id 排过并已履约，对上竞彩后又按竞彩侧 id 排一条——永远空着，10-05 R1 七个假缺口。
    这一天已按足彩侧 id 排过的场，继续用足彩侧 id。"""
    out = dict(kickoffs)
    for jczq_id, zucai_id in scheduled_zucai_alias(
        kernel, data_dir, day=day, issue=issue
    ).items():
        if jczq_id in out and zucai_id not in out:
            out[zucai_id] = out.pop(jczq_id)
    return out


def fork_registry_doc(
    *,
    kernel,
    target_path: Path,
    fork_from: str,
    population: str,
    window_from: str,
) -> dict:
    from nutmeg.ontology.rsi.models import Population

    Population(population)
    with OntologyUnitOfWork(kernel.engine) as uow:
        source = uow.rsi.experiment(fork_from)
        if source is None:
            raise ValueError(f"{fork_from} 未登记")
        if uow.rsi.latest_verdict(fork_from) is not None:
            raise ValueError(f"{fork_from} 已结账，不得 fork")
        duties = uow.rsi.duties(fork_from)
    if target_path.exists():
        raise ValueError(f"目标原件已存在：{target_path}")
    try:
        datetime.strptime(window_from, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("--window-from 必须是 YYYY-MM-DD") from exc
    falsifier = {**source.falsifier}
    falsifier["stratum"] = "pooled" if population == "both" else population
    doc = doc_from_source(
        source, duties, exp_id=target_path.stem, population=population,
        window={"date_from": window_from, "n_min": falsifier["n_min"]}, falsifier=falsifier,
        registered_at=source.registered_at, forked_from=fork_from)
    write_registry_doc(target_path, doc)
    return doc


def doc_from_source(source, duties, *, exp_id: str, population: str, window: dict,
                     falsifier: dict, registered_at: str, **extra) -> dict:
    """内核里的实验 + 义务 → 一份登记原件（fork 与 epoch 共用；spec 字段原样复制）。"""
    doc = {
        "exp_id": exp_id,
        "claim": source.claim,
        "mechanism": source.mechanism,
        "tier": source.tier,
        "layer": source.layer,
        "population": population,
        "min_tier": source.min_tier,
        "window": window,
        "falsifier": falsifier,
        "stop_rule": source.stop_rule,
        "quota_slot": source.quota_slot,
        "buckets": source.buckets,
        "rule_ids": source.rule_ids,
        "source_doc": source.source_doc,
        "registered_at": registered_at,
        **extra,
        "duties": [
            {
                "name": duty.duty_id.split(":", 1)[1],
                "scope": duty.scope,
                "deadline_rule": duty.deadline_rule,
                "instrument": duty.instrument,
                "artifact_glob": duty.artifact_glob,
                "description": duty.description,
            }
            for duty in duties
        ],
    }
    for key in ("replay_spec", "dream_ref", "variants_tried"):
        if getattr(source, key) is not None:
            doc[key] = getattr(source, key)
    return doc


def duty_ledger(kernel, day: str):
    with OntologyUnitOfWork(kernel.engine) as uow:
        duties = {duty.duty_id: duty for duty in uow.rsi.all_duties()}
        instances = [
            row
            for duty_id in duties
            for row in uow.rsi.duty_instances_for_day(duty_id, day)
        ]
    return duties, instances


def concluded_experiments(kernel) -> set[str]:
    """已结账（协议 v2 单次判决）或已退役的实验——与 `rsi status` 同一口径。

    它们的义务若仍 active，是 `--keep-duties` 留下的观察仪（F5 价格带 / F9 位移账 / F16 损耗
    台账：day_brief 与分析包在读产物），sweep 照跑；但实验不再有前瞻资格要守，产物落了
    却没登记到某条实例（该场 reads 未到、台账行缺 kickoff、排程占位将被清理）不再算失败。
    2026-10-12→26 巡检 33 次红灯里 22 次是这一类 DUTY_NOT_FULFILLED / DUTY_EXPIRED。"""
    from nutmeg.ontology.rsi.models import VERDICT_PROTOCOL

    out: set[str] = set()
    with OntologyUnitOfWork(kernel.engine) as uow:
        for e in uow.rsi.experiments():
            v = uow.rsi.latest_verdict(e.exp_id)
            d = uow.rsi.latest_deployment(e.exp_id)
            settled = v is not None and v.criterion_snapshot.get("protocol") == VERDICT_PROTOCOL
            if settled or (d is not None and d.decision == "retire"):
                out.add(e.exp_id)
    return out


def is_balance_instrument(argv: list[str]) -> bool:
    return argv[:5] == ["uv", "run", "nutmeg", "rsi", "balance"]


def research_deferred_count(argv: list[str], stdout: str) -> int:
    if argv[:5] == ["uv", "run", "nutmeg", "jqc", "paper"]:
        # JQ1 进球彩纸面票（2026-12-15）：四场体彩价不齐、下一次巡检还赶得上停售 → 本轮不履行，
        # 下一小时再试；不是命令失败
        return int(any(line.startswith("jqc-paper deferred") for line in stdout.splitlines()))
    if argv[:5] == ["uv", "run", "nutmeg", "bqc", "paper"]:      # BQ1 半全场纸面票：同上
        return int(any(line.startswith("bqc-paper deferred") for line in stdout.splitlines()))
    if argv[:5] != ["uv", "run", "nutmeg", "research", "run"]:
        return 0
    deferred = {
        "skipped_backoff",
        "skipped_permanent",
        "skipped_retry_limit",
        "skipped_budget",
        # 同日另一轮研究正在跑（2026-10-07 加锁）：下一次 sweep 再看
        "skipped_busy",
        # 已研过 / 入库拒收：义务留作 gap，不该每小时报成命令失败（2026-09-30）
        "skipped_done",
        "rejected",
    }
    return sum(
        len(parts) >= 2 and parts[1] in deferred
        for line in stdout.splitlines()
        if (parts := line.strip().split())
    )


def balance_reads_ready(
    data_dir: Path, *, day: str, issue: str | None
) -> bool:
    jczq_reads = data_dir / "jczq" / "daily" / day / "reads.json"
    zucai_reads = data_dir / "zucai" / f"{issue}-reads.json" if issue else None
    return jczq_reads.exists() or (zucai_reads is not None and zucai_reads.exists())


def official_zucai_outcomes(data_dir: Path, issue: str, reads: list[dict]) -> dict | None:
    path = data_dir / "zucai" / "official-results.json"
    if not path.exists():
        return None
    result = json.loads(path.read_text(encoding="utf-8")).get(issue)
    if not isinstance(result, str):
        return None
    face = FACE_OF
    codes = result.split()
    outcomes: dict[str, str] = {}
    for index, read in enumerate(reads):
        if index >= len(codes) or codes[index] not in face:
            continue
        actual = face[codes[index]]
        for key in (
            read.get("match_id"),
            read.get("read_id"),
            read.get("match_no"),
            index + 1,
        ):
            if key is not None:
                outcomes[str(key)] = actual
    return outcomes or None


def same_grade(row, g) -> bool:
    return (row.inputs_hash == g.inputs_hash and row.computed_by == g.computed_by
            and row.n_cum == g.n_cum
            and all(abs(float(a) - float(b)) < 1e-9 for a, b in (
                (row.metric_value_pp, g.metric_value_pp), (row.ci_low_pp, g.ci_low_pp),
                (row.ci_high_pp, g.ci_high_pp))))
