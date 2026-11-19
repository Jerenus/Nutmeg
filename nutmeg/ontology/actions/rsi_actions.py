"""RSI 实验对象的 typed Actions。

八个 action_type，权限在迁移 v29 的 action_permissions 里：
- rsi_register_experiment / rsi_amend_experiment / rsi_approve_deployment：只许 judge_operator
- rsi_record_verdict：只许 deterministic_system（人不能替 falsifier 说话）
- 其余两者皆可。

实验事实只追加；schedule 可清理尚未履行的过时实例，已履行证据永不删除。
状态是 nutmeg.ontology.rsi.models.project_status 的投影。
"""
from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from nutmeg.ontology.actions.models import ActionCommand, ActionOutcome, ActorRole, ObjectRef
from nutmeg.ontology.actions.service import ActionService
from nutmeg.ontology.repository.rsi import (
    AmendmentRow,
    DeploymentRow,
    DutyInstanceRow,
    DutyRow,
    ExperimentRow,
    GradeRow,
    ObservationRow,
    VerdictRow,
)
from nutmeg.ontology.rsi.models import (
    FROZEN_FIELDS,
    SECOND_LOOK_N,
    VERDICT_PROTOCOL,
    DeploymentDecision,
    Falsifier,
    GradeMode,
    Layer,
    Population,
    Tier,
    Verdict,
    frozen_hash,
    validate_tier_for_layer,
    window_contains,
)

_REQUIRED_DOC_KEYS = ("exp_id", "claim", "mechanism", "tier", "layer", "population", "min_tier",
                      "window", "falsifier", "stop_rule", "quota_slot", "source_doc",
                      "registered_at")
_FORBIDDEN_HUMAN_IDENTIFIERS = {
    "", "ai", "claude", "gpt", "codex", "assistant", "system", "auto"
}
_HUMAN_IDENTIFIER_ERROR = "--by 必须是人的标识；这三条动作按 RSI 设计只许人执行"


def _human_identifier(value: str) -> str:
    normalized = value.strip()
    if normalized.casefold() in _FORBIDDEN_HUMAN_IDENTIFIERS:
        raise ValueError(_HUMAN_IDENTIFIER_ERROR)
    return normalized


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


@dataclass(frozen=True, slots=True)
class RegisterExperimentRequest:
    doc: dict
    acted_by: str
    actor_id: str
    actor_role: ActorRole
    idempotency_key: str
    requested_at: datetime


@dataclass(frozen=True, slots=True)
class AmendExperimentRequest:
    exp_id: str
    what: str
    why: str
    rule_check: str
    mechanism_note: str | None
    touches: dict            # 想改的字段 → 值；命中 FROZEN_FIELDS 一律拒绝
    acted_by: str
    actor_id: str
    actor_role: ActorRole
    idempotency_key: str
    requested_at: datetime


@dataclass(frozen=True, slots=True)
class ScheduleDutiesRequest:
    day: str                                  # 业务日 YYYY-MM-DD
    earliest_kickoff: str                     # 当天两板最早开球 ISO
    issue: str | None                         # 足彩期号（有则填，供 {issue} 占位）
    match_kickoffs: dict = field(default_factory=dict)   # match_id → kickoff ISO（scope=match 用）
    population_match_kickoffs: dict = field(default_factory=dict)
    actor_id: str = "sys:rsi"
    actor_role: ActorRole = ActorRole.DETERMINISTIC_SYSTEM
    idempotency_key: str = ""
    requested_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class FulfillDutyRequest:
    exp_id: str
    duty_name: str
    day: str
    artifact_path: str
    artifact_bytes: bytes
    n_rows: int
    population_stratum: str | None
    judgment_tier_hist: dict
    captured_at: datetime
    earliest_kickoff: str
    match_id: str = ""
    actor_id: str = "sys:rsi"
    actor_role: ActorRole = ActorRole.DETERMINISTIC_SYSTEM
    idempotency_key: str = ""
    requested_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class GradeExperimentRequest:
    exp_id: str
    mode: str
    stratum: str
    n_cum: int
    metric_value_pp: float
    ci_low_pp: float
    ci_high_pp: float
    cost_axis_pp: float | None
    as_of_policy: str
    computed_by: str
    inputs_hash: str
    actor_id: str
    actor_role: ActorRole
    idempotency_key: str
    requested_at: datetime


@dataclass(frozen=True, slots=True)
class RecordVerdictRequest:
    exp_id: str
    actor_id: str
    actor_role: ActorRole
    idempotency_key: str
    requested_at: datetime


@dataclass(frozen=True, slots=True)
class ApproveDeploymentRequest:
    exp_id: str
    decision: str
    reason: str
    rule_id: str | None
    adjudication_ref: str | None
    extend_to_exp_id: str | None
    acted_by: str
    actor_id: str
    actor_role: ActorRole
    idempotency_key: str
    requested_at: datetime
    keep_duties: bool = False   # 退役但义务照跑：观察仪的产物另有读者（F5 price-band → 日报漂移列）


class RsiActions:
    def __init__(self, action_service: ActionService) -> None:
        self._svc = action_service

    # ── register ──────────────────────────────────────────────────
    def register_experiment(self, request: RegisterExperimentRequest) -> ActionOutcome:
        doc = request.doc
        missing = [k for k in _REQUIRED_DOC_KEYS if k not in doc]
        if missing:
            raise ValueError(f"登记原件缺字段: {missing}")
        tier, layer = Tier(doc["tier"]), Layer(doc["layer"])
        validate_tier_for_layer(tier, layer)
        Population(doc["population"])
        Falsifier.from_dict(doc["falsifier"])          # 结构化校验
        fh = frozen_hash(doc)
        command = ActionCommand.for_request(
            "rsi_register_experiment", request,
            {"exp_id": doc["exp_id"], "frozen_hash": fh, "acted_by": request.acted_by})

        def handler(uow, _cmd) -> tuple[ObjectRef, ...]:
            acted_by = _human_identifier(request.acted_by)
            if uow.rsi.experiment(doc["exp_id"]) is not None:
                raise ValueError(f"{doc['exp_id']} 已登记；要改用 amend，要换判据另立新 exp_id")
            uow.rsi.insert_experiment(ExperimentRow(
                exp_id=doc["exp_id"], claim=doc["claim"], mechanism=doc["mechanism"],
                tier=tier.value, layer=layer.value, population=doc["population"],
                min_tier=doc["min_tier"], window=dict(doc["window"]),
                falsifier=dict(doc["falsifier"]), stop_rule=doc["stop_rule"],
                quota_slot=bool(doc["quota_slot"]), buckets=list(doc.get("buckets") or []),
                rule_ids=list(doc.get("rule_ids") or []), replay_spec=doc.get("replay_spec"),
                dream_ref=doc.get("dream_ref"), variants_tried=doc.get("variants_tried"),
                source_doc=doc["source_doc"], registered_at=doc["registered_at"],
                frozen_hash=fh, created_at=_iso(request.requested_at), acted_by=acted_by))
            refs = [ObjectRef("rsi_experiment", doc["exp_id"])]
            for d in doc.get("duties") or []:
                duty_id = f"{doc['exp_id']}:{d['name']}"
                uow.rsi.insert_duty(DutyRow(
                    duty_id=duty_id, exp_id=doc["exp_id"], recurrence="per_day",
                    scope=d.get("scope", "day"), deadline_rule=d["deadline_rule"],
                    instrument=list(d["instrument"]), artifact_glob=d["artifact_glob"],
                    description=d.get("description", ""),
                    status=d.get("status", "active")))
                refs.append(ObjectRef("rsi_duty", duty_id))
            return tuple(refs)

        return self._svc.execute(command, handler)

    # ── amend ─────────────────────────────────────────────────────
    def amend_experiment(self, request: AmendExperimentRequest) -> ActionOutcome:
        frozen_hit = sorted(k for k in request.touches if k in FROZEN_FIELDS)
        if frozen_hit:
            raise ValueError(f"修正案碰到冻结字段 {frozen_hit}：判据不可修，只能另立新实验")
        command = ActionCommand.for_request(
            "rsi_amend_experiment", request,
            {"exp_id": request.exp_id, "what": request.what,
             "acted_by": request.acted_by})

        def handler(uow, _cmd) -> tuple[ObjectRef, ...]:
            acted_by = _human_identifier(request.acted_by)
            if uow.rsi.experiment(request.exp_id) is None:
                raise ValueError(f"{request.exp_id} 未登记")
            aid = _new_id("rsiam")
            uow.rsi.insert_amendment(AmendmentRow(
                amendment_id=aid, exp_id=request.exp_id, what=request.what, why=request.why,
                rule_check=request.rule_check, mechanism_note=request.mechanism_note,
                amended_at=_iso(request.requested_at), acted_by=acted_by))
            return (ObjectRef("rsi_amendment", aid),)

        return self._svc.execute(command, handler)

    # ── schedule ──────────────────────────────────────────────────
    def schedule_duties(self, request: ScheduleDutiesRequest) -> ActionOutcome:
        requested_at = request.requested_at or datetime.now().astimezone()
        command = ActionCommand.for_request(
            "rsi_schedule_duties", request,
            {"day": request.day, "earliest_kickoff": request.earliest_kickoff,
             "issue": request.issue,
             "match_kickoffs": dict(request.match_kickoffs),
             "population_match_kickoffs": {
                 population: dict(kickoffs)
                 for population, kickoffs
                 in request.population_match_kickoffs.items()
             }},
            idempotency_key=request.idempotency_key or f"rsi-sched:{request.day}",
            requested_at=requested_at)

        def handler(uow, _cmd) -> tuple[ObjectRef, ...]:
            refs: list[ObjectRef] = []
            for duty in uow.rsi.all_duties():
                # retired：实验废止时义务随之退役（2026-10-05 前这里只跳 pending_instrument，
                # 退役的 F4 每天照排、sweep 每小时去跑已删除的 `nutmeg plan`）
                if duty.status in ("pending_instrument", "retired"):
                    continue
                experiment = uow.rsi.experiment(duty.exp_id)
                if experiment.layer == "structural" and not window_contains(
                    experiment.window, issue=request.issue, day=request.day
                ):
                    continue
                if duty.scope == "day":
                    targets = [("", request.earliest_kickoff)]
                else:
                    match_kickoffs = request.population_match_kickoffs.get(
                        experiment.population, request.match_kickoffs
                    )
                    targets = list(match_kickoffs.items())
                uow.rsi.delete_unfulfilled_duty_instances_except(
                    duty.duty_id,
                    request.day,
                    {match_id for match_id, _ in targets},
                )
                for match_id, due_at in targets:
                    existing = uow.rsi.duty_instance(duty.duty_id, request.day, match_id)
                    if existing is not None:
                        # 同日先按竞彩排（issue=None）再按足彩期排：日级行已被竞彩那次占住，
                        # 这里把期号和该期的截止补上（2026-09-24 F4 整天 issue=NULL）。
                        if (duty.scope == "day" and request.issue and existing.issue is None
                                and existing.fulfilled_at is None):
                            uow.rsi.bind_duty_instance_issue(
                                duty.duty_id, request.day, match_id,
                                issue=request.issue, due_at=due_at)
                        continue                       # 已排过：幂等
                    uow.rsi.insert_duty_instance(DutyInstanceRow(
                        duty_id=duty.duty_id, day=request.day, match_id=match_id,
                        issue=request.issue, due_at=due_at, fulfilled_at=None,
                        artifact_path=None, artifact_hash=None))
                    refs.append(ObjectRef("rsi_duty_instance", f"{duty.duty_id}@{request.day}"))
            return tuple(refs)

        return self._svc.execute(command, handler)

    # ── fulfill + observation ─────────────────────────────────────
    def fulfill_duty(self, request: FulfillDutyRequest) -> ActionOutcome:
        requested_at = request.requested_at or datetime.now().astimezone()
        duty_id = f"{request.exp_id}:{request.duty_name}"
        artifact_hash = hashlib.sha256(request.artifact_bytes).hexdigest()
        captured = _iso(request.captured_at)
        # prospective：采样时刻早于当天最早开球（U8-④ 前缀纪律的采样端）
        prospective = request.captured_at < datetime.fromisoformat(request.earliest_kickoff)
        # 键带产物 hash：同日重做（研究被驳回后重跑）是新请求而不是「同键异请求」冲突；
        # 字节相同的重放才走幂等 no-op。
        default_key = (
            f"rsi-ful:{duty_id}:{request.day}:{request.match_id}:{artifact_hash[:16]}"
        )
        command = ActionCommand.for_request(
            "rsi_fulfill_duty", request,
            {"duty_id": duty_id, "day": request.day, "artifact_hash": artifact_hash,
             "prospective": prospective},
            idempotency_key=request.idempotency_key or default_key,
            requested_at=requested_at)

        def handler(uow, _cmd) -> tuple[ObjectRef, ...]:
            experiment = uow.rsi.experiment(request.exp_id)
            if experiment is None:
                raise ValueError(f"{request.exp_id} 未登记")
            registered_stratum = Falsifier.from_dict(experiment.falsifier).stratum
            if (
                request.population_stratum is not None
                and request.population_stratum != registered_stratum
            ):
                raise ValueError(
                    f"--stratum {request.population_stratum} 与 {request.exp_id} 注册的 "
                    f"falsifier.stratum={registered_stratum} 不一致"
                )
            inst = uow.rsi.duty_instance(duty_id, request.day, request.match_id)
            if inst is None:
                raise ValueError(f"{duty_id} 在 {request.day} 没有排过（先 rsi schedule）")
            # 只有前瞻产物才算履行义务；赛后补的产物留观察记录但这一天仍是 gap。
            # 同日重做且仍前瞻：实例改指最新产物（旧版本留在观测链里）。
            if prospective and (
                inst.fulfilled_at is None or inst.artifact_hash != artifact_hash
            ):
                uow.rsi.mark_duty_fulfilled(duty_id, request.day, request.match_id,
                                            fulfilled_at=captured,
                                            artifact_path=request.artifact_path,
                                            artifact_hash=artifact_hash)
            obs_base = f"{request.exp_id}:{request.day}" + (
                f":{request.match_id}" if request.match_id else "")
            base = uow.rsi.observation(obs_base)
            tip = uow.rsi.latest_observation_version(obs_base)
            if tip is not None and tip.artifact_hash == artifact_hash:
                return (ObjectRef("rsi_observation", tip.observation_id),)   # 同内容：no-op
            # 同内容的早先版本（含 base 行）已存在 → 那一行重新成为链尾，不再插一行
            same_content = next(
                (
                    row
                    for row in (base, uow.rsi.observation(f"{obs_base}:{artifact_hash[:16]}"))
                    if row is not None and row.artifact_hash == artifact_hash
                ),
                None,
            )
            if same_content is not None:
                obs_id = same_content.observation_id
                uow.rsi.set_observation_superseded_by(obs_id, None)
            else:                                    # 内容变化：新版本一行
                obs_id = obs_base if base is None else f"{obs_base}:{artifact_hash[:16]}"
                uow.rsi.insert_observation(ObservationRow(
                    observation_id=obs_id, exp_id=request.exp_id, day=request.day,
                    population_stratum=registered_stratum, n_rows=request.n_rows,
                    captured_at=captured, prospective=prospective,
                    judgment_tier_hist=dict(request.judgment_tier_hist),
                    artifact_hash=artifact_hash))
            if tip is not None:                      # 旧链尾指向新版本；只有链尾计入 n
                uow.rsi.set_observation_superseded_by(tip.observation_id, obs_id)
            return (ObjectRef("rsi_observation", obs_id),)

        return self._svc.execute(command, handler)

    # ── grade ─────────────────────────────────────────────────────
    def grade_experiment(self, request: GradeExperimentRequest) -> ActionOutcome:
        GradeMode(request.mode)
        command = ActionCommand.for_request(
            "rsi_grade_experiment", request,
            {"exp_id": request.exp_id, "mode": request.mode, "stratum": request.stratum,
             "n_cum": request.n_cum, "inputs_hash": request.inputs_hash})

        def handler(uow, _cmd) -> tuple[ObjectRef, ...]:
            exp = uow.rsi.experiment(request.exp_id)
            if exp is None:
                raise ValueError(f"{request.exp_id} 未登记")
            f = Falsifier.from_dict(exp.falsifier)
            gid = _new_id("rsig")
            uow.rsi.insert_grade(GradeRow(
                grade_id=gid, exp_id=request.exp_id, mode=request.mode, stratum=request.stratum,
                n_cum=request.n_cum, metric=f.metric, metric_value_pp=request.metric_value_pp,
                ci_low_pp=request.ci_low_pp, ci_high_pp=request.ci_high_pp,
                distance_to_falsifier_pp=f.distance_pp(ci_low=request.ci_low_pp,
                                                       ci_high=request.ci_high_pp),
                cost_axis_pp=request.cost_axis_pp,      # 独立轴，从不与 metric 合成
                as_of_policy=request.as_of_policy, computed_by=request.computed_by,
                inputs_hash=request.inputs_hash, graded_at=_iso(request.requested_at)))
            return (ObjectRef("rsi_grade", gid),)

        return self._svc.execute(command, handler)

    # ── verdict（只许系统；只读 prospective；只读 CI 边界）────────
    def record_verdict(self, request: RecordVerdictRequest) -> ActionOutcome:
        """协议 v2 + 序贯三看（2026-11-16，Jun 授权推进 P-f01e77cd ②③）。

        看点＝n_min 的 1/3、2/3、全量（登记原件 falsifier.looks=1 退回 v2 单次结账）。
        第 k 看只认「首次 n_cum 达到第 k 个看点的那份 grade」——什么时候调都是同一份，没有可选停止。
        中间看：按主张方向的 z（估计−阈值，除以 CI 宽度/3.92）≥ 3.471 / 2.454 → 提前成立；
        z ≤ −1 → 提前止损（判 falsified）；否则继续。
        那份 grade 已到 n_min 的直接按终看判（v2 原规则）。
        没写 date_to 的登记，到期＝登记日 + 182 天。"""
        command = ActionCommand.for_request(
            "rsi_record_verdict", request,
            {"exp_id": request.exp_id})

        def handler(uow, _cmd) -> tuple[ObjectRef, ...]:
            d = decide_verdict(uow, request.exp_id, request.requested_at)
            exp, verdict, primary = d["exp"], d["verdict"], d["primary"]
            look_n, sequential = d["look_n"], d["sequential"]
            expired, implied_to = d["expired"], d["implied_to"]
            vid = _new_id("rsiv")
            uow.rsi.insert_verdict(VerdictRow(
                verdict_id=vid, exp_id=request.exp_id, verdict=verdict.value,
                grade_id=primary.grade_id,
                criterion_snapshot={**exp.falsifier, "protocol": VERDICT_PROTOCOL,
                                    "look_n": look_n, "settlement_n": primary.n_cum,
                                    "settlement_graded_at": primary.graded_at,
                                    "sequential": sequential,
                                    **({"expired": True} if expired else {}),
                                    **({"implied_date_to": implied_to} if expired and implied_to
                                       else {})},
                decided_at=_iso(request.requested_at)))
            return (ObjectRef("rsi_verdict", vid),)

        return self._svc.execute(command, handler)

    # ── deployment（只许人）──────────────────────────────────────
    def approve_deployment(self, request: ApproveDeploymentRequest) -> ActionOutcome:
        decision = DeploymentDecision(request.decision)
        command = ActionCommand.for_request(
            "rsi_approve_deployment", request,
            {"exp_id": request.exp_id, "decision": decision.value,
             "rule_id": request.rule_id, "acted_by": request.acted_by,
             "keep_duties": request.keep_duties})

        def handler(uow, _cmd) -> tuple[ObjectRef, ...]:
            acted_by = _human_identifier(request.acted_by)
            exp = uow.rsi.experiment(request.exp_id)
            if exp is None:
                raise ValueError(f"{request.exp_id} 未登记")
            if not request.reason.strip():
                raise ValueError("deployment 必须带 reason")
            if decision is DeploymentDecision.DEPLOY:
                if exp.layer != Layer.STRUCTURAL.value or exp.tier != Tier.DEPLOY_ELIGIBLE.value:
                    raise ValueError("只有 structural 层且 deploy_eligible 的实验可上线")
                v = uow.rsi.latest_verdict(request.exp_id)
                if v is None or v.verdict != Verdict.SURVIVED.value:
                    raise ValueError("只有 verdict=survived 的实验可上线")
                if not request.rule_id:
                    raise ValueError("deploy 必须指明目标 rule_id")
            if decision is DeploymentDecision.EXTEND and not request.extend_to_exp_id:
                raise ValueError("extend 必须给新 exp_id（不许原地延窗）")
            if decision is DeploymentDecision.RETIRE and not request.keep_duties:
                # 退役＝不再观察：义务停用，排程/到期/巡检都只认 active（2026-10-02 F2/F1c 退役时
                # 发现只追加部署记录不停义务，每小时巡检还会照跑观察仪）。
                # keep_duties（2026-10-19）：观察仪产物另有读者时义务照跑，理由里写明谁在读
                uow.rsi.set_duty_status(request.exp_id, "retired")
            did = _new_id("rsid")
            uow.rsi.insert_deployment(DeploymentRow(
                deployment_id=did, exp_id=request.exp_id, decision=decision.value,
                rule_id=request.rule_id, reason=request.reason,
                adjudication_ref=request.adjudication_ref,
                extend_to_exp_id=request.extend_to_exp_id, actor_id=request.actor_id,
                decided_at=_iso(request.requested_at), acted_by=acted_by))
            return (ObjectRef("rsi_deployment", did),)

        return self._svc.execute(command, handler)


def decide_verdict(uow, exp_id: str, requested_at) -> dict:
    """`record_verdict` 的判定部分，只读：此刻判会得到什么。未登记 / 已结账 / 未到期 / 没有
    prospective grade → ValueError（与写入时同一句话）。CLI 先在只读事务里问一遍——
    每日闭环对每个实验都会调一次，预期内的拒绝不该落成 FAILED 审计行。"""
    exp = uow.rsi.experiment(exp_id)
    if exp is None:
        raise ValueError(f"{exp_id} 未登记")
    f = Falsifier.from_dict(exp.falsifier)
    # 协议 v2：单次结账。已有 v2 判决 → 拒绝（冻结原文写了第二次结账的除外）
    settled = [v for v in uow.rsi.verdicts(exp_id)
               if v.criterion_snapshot.get("protocol") == VERDICT_PROTOCOL]
    look_n = f.n_min
    if settled:
        second = SECOND_LOOK_N.get(exp_id)
        last = settled[-1]
        if (second is None or len(settled) >= 2
                or last.verdict != Verdict.INCONCLUSIVE.value):
            raise ValueError(
                f"已结账（{VERDICT_PROTOCOL}）：{exp_id} → {last.verdict} "
                f"@ {last.decided_at[:10]}；判决只判一次")
        look_n = second
    looks = 1 if settled else int((exp.falsifier or {}).get("looks") or SEQ_LOOKS)
    early = _interim_look(uow, exp_id, f, looks) if looks > 1 else None
    primary = uow.rsi.settlement_grade(exp_id, mode="prospective",
                                       stratum=f.stratum, n_min=look_n)
    expired = False
    implied_to = None
    if early is not None:
        primary = early["grade"]
    elif primary is None:
        latest = uow.rsi.latest_grade(exp_id, mode="prospective",
                                      stratum=f.stratum)
        if latest is None:
            raise ValueError("没有 prospective 档的 grade——重放结果进不了判决")
        date_to = (exp.window or {}).get("date_to")
        if not date_to:
            implied_to = (date.fromisoformat(str(exp.registered_at)[:10])
                          + timedelta(days=EXPIRY_DAYS)).isoformat()
            date_to = implied_to
        if _iso(requested_at)[:10] <= str(date_to):
            raise ValueError(
                f"未到期：n_cum={latest.n_cum}，距 n_min 还差 {look_n - latest.n_cum}")
        # 窗口截止仍未够数＝到期（2026-10-19）：按登记的 on_expired 出口处理，判一次
        primary, expired = latest, True
    if early is not None:
        verdict = early["verdict"]
    else:
        verdict = (Verdict.INCONCLUSIVE if expired else
                   f.evaluate(n_cum=primary.n_cum, ci_low=primary.ci_low_pp,
                              ci_high=primary.ci_high_pp))
        final_z = (exp.falsifier or {}).get("final_z")
        z = _claim_z(f, primary)
        if verdict is Verdict.SURVIVED and final_z is not None and (
                z is None or z < float(final_z)):
            verdict = Verdict.INCONCLUSIVE     # 决策道第二证据：成立但不够终看门槛
    sequential = ({k: v for k, v in early.items() if k not in ("grade", "verdict")}
                  if early is not None else {"look": looks, "looks": looks})
    # 分层优先：population=both 时两层符号相反且 CI 不重叠 → 合并层 inconclusive
    if exp.population == Population.BOTH.value and verdict is Verdict.SURVIVED:
        z = uow.rsi.latest_grade(exp_id, mode="prospective", stratum="zucai",
                                 at_or_before=primary.graded_at)
        j = uow.rsi.latest_grade(exp_id, mode="prospective", stratum="jczq",
                                 at_or_before=primary.graded_at)
        if z is not None and j is not None:
            opposite = (z.metric_value_pp > 0) != (j.metric_value_pp > 0)
            disjoint = z.ci_low_pp > j.ci_high_pp or j.ci_low_pp > z.ci_high_pp
            if opposite and disjoint:
                verdict = Verdict.INCONCLUSIVE
    return {"exp": exp, "verdict": verdict, "primary": primary, "look_n": look_n,
            "sequential": sequential, "expired": expired, "implied_to": implied_to}


SEQ_LOOKS = 3
# O'Brien–Fleming K=3 的中间两看门槛（双侧 α≈0.05）；终看沿用 v2 的 CI 规则
SEQ_BOUNDARIES = (3.471, 2.454)
FUTILITY_Z = -1.0
EXPIRY_DAYS = 182


def _claim_z(f: Falsifier, grade) -> float | None:
    """按主张方向的 z：lt_means_falsified＝主张估计不低于阈值，gt 反之；标准误取 CI 宽度 / 3.92。"""
    width = grade.ci_high_pp - grade.ci_low_pp
    if width <= 0:
        return None
    sign = 1.0 if f.direction == "lt_means_falsified" else -1.0
    return sign * (grade.metric_value_pp - f.threshold_pp) / (width / 3.92)


def look_points(n_min: int, looks: int = SEQ_LOOKS) -> list[int]:
    """序贯看点的样本数：n_min 的 1/looks、2/looks … 全量（末项＝n_min）。判决与状态卡共用。"""
    return [max(1, round(n_min * k / looks)) for k in range(1, looks)] + [n_min]


def _interim_look(uow, exp_id: str, f: Falsifier, looks: int) -> dict | None:
    """中间看点有没有提前结账：返回 {grade, verdict, look, looks, z, boundary, early} 或 None。"""
    points = look_points(f.n_min, looks)[:-1]
    for k, n_k in enumerate(points):
        grade = uow.rsi.settlement_grade(exp_id, mode="prospective", stratum=f.stratum,
                                         n_min=n_k)
        if grade is None or grade.n_cum >= f.n_min:
            return None                     # 还没到这一看，或者第一份 grade 就已到终看
        if k + 1 < len(points) and grade.n_cum >= points[k + 1]:
            continue                        # 这份 grade 属于更后的看点
        z = _claim_z(f, grade)
        if z is None:
            continue
        boundary = SEQ_BOUNDARIES[min(k, len(SEQ_BOUNDARIES) - 1)]
        if z >= boundary or z <= FUTILITY_Z:
            return {"grade": grade, "look": k + 1, "looks": looks, "z": round(z, 3),
                    "boundary": boundary, "early": "efficacy" if z >= boundary else "futility",
                    "verdict": Verdict.SURVIVED if z >= boundary else Verdict.FALSIFIED}
    return None

