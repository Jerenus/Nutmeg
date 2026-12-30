"""`rsi status` 的一屏文字：每条实验的状态 / n / 区间 / 距判据 / 缺口 / 待接义务。

2026-11-23 从 `interfaces/cli/rsi.py` 搬到决策层：判决页此前靠 `CliRunner` 反调不带
`--data-dir` 的 `rsi status` 再解析文本，于是总在**当前目录**的 `.nutmeg-data` 打开并初始化内核，
对着沙盒出页也会碰主树的生产库。现在命令行与判决页共用这一处，数据根由调用方给。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.decision.kernel_open import open_kernel
from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork
from nutmeg.ontology.rsi.models import VERDICT_PROTOCOL, Falsifier, project_status

REGISTRY_DIR = Path(__file__).resolve().parents[2] / "experiments" / "registry"
PRIMARY = ("F14b", "F10", "F9")      # 主指标、热门带、有害监测（判决页「判断力账本」只列这三条）


def _n0_floor_note(uow, exp: str) -> str:
    """F14b 的结账文本并排 N0 噪音地板（2026-10-26）：N0 与 F14b 同窗同入选行，
    metric = 观测 − 地板 p97.5，>0 才算过地板。只对 F14b 生效；N0 还没 grade 时不加。"""
    if exp != "F14b":
        return ""
    n0 = uow.rsi.latest_grade("N0", mode="prospective", stratum="pooled")
    if n0 is None:
        return ""
    passed = n0.metric_value_pp > 0
    return (f"  ‖ N0 地板 CI[{n0.ci_low_pp:+.1f},{n0.ci_high_pp:+.1f}] "
            f"{'过' if passed else '不过'}地板（n={n0.n_cum} 同窗）")


def status_lines(kernel, registry_dir: Path | str, *, exp: str | None = None,
                 now_iso: str, data_dir: Path | str | None = None) -> list[str]:
    """`exp` 给了却没登记 → LookupError。"""
    from nutmeg.decision.rsi_loop import GRADED_EXPERIMENTS, UNGRADED
    from nutmeg.decision.rsi_prereg import base_exp_id, registry_role

    out: list[str] = []
    unplaced: list[str] = []
    with OntologyUnitOfWork(kernel.engine) as uow:
        exps = [uow.rsi.experiment(exp)] if exp else uow.rsi.experiments()
        for e in exps:
            if e is None:
                raise LookupError(f"{exp} 未登记")
            f = Falsifier.from_dict(e.falsifier)
            g = uow.rsi.latest_grade(e.exp_id, mode="prospective", stratum=f.stratum)
            v = uow.rsi.latest_verdict(e.exp_id)
            d = uow.rsi.latest_deployment(e.exp_id)
            settled = v is not None and v.criterion_snapshot.get("protocol") == VERDICT_PROTOCOL
            retired = d is not None and d.decision == "retire"
            role = registry_role(registry_dir, e.exp_id)
            if not (settled or retired or e.exp_id.startswith("CR") or role == "display_only"
                    or base_exp_id(e.exp_id) in GRADED_EXPERIMENTS or e.exp_id in UNGRADED):
                unplaced.append(e.exp_id)
            st = project_status(n_observations=uow.rsi.count_observations(e.exp_id),
                                latest_prospective_n=g.n_cum if g else 0, n_min=f.n_min,
                                latest_verdict=v.verdict if v else None,
                                latest_deployment=d.decision if d else None)
            if retired and str(d.reason or "").startswith("epoch_closed"):
                st = "epoch_closed"
            elif role == "display_only" and st == "registered":
                st = "展示中"
            gaps = uow.rsi.gaps(e.exp_id, now=now_iso)
            # n 与判决同源：有 grade 就显示 grade 的 n_cum（判决只认它）。2026-10-03 前
            # F5/F9 显示的是观测行数——F5 显示 148/120 像已到期，判决却按 n_cum=37 拒绝。
            # 没有 grade 的覆盖率实验（R0/R1）才按前瞻观测行数显示。
            obs_n = uow.rsi.prospective_n_rows(e.exp_id, window=e.window, stratum=f.stratum)
            display_n = g.n_cum if g else obs_n
            side = None
            if data_dir is not None and base_exp_id(e.exp_id) == "BQ1":
                # 满门槛前没有 grade：n 写有效读数，不写出票的期数；累计遮住
                from nutmeg.decision.bqc_paper import status_line

                n_valid, side = status_line(Path(data_dir), window=e.window, falsifier=e.falsifier)
                display_n = g.n_cum if g else n_valid
            line = f"{e.exp_id:6} {st:13} n={display_n:>4}/{f.n_min}"
            if g and obs_n and obs_n != display_n:
                line += f"（观测 {obs_n} 行，不计入 n）"
            if g:
                line += (f"  CI[{g.ci_low_pp:+.1f},{g.ci_high_pp:+.1f}]"
                         f" 距falsifier {g.distance_to_falsifier_pp:+.1f}pp")
            if settled:
                sg = uow.rsi.grade(v.grade_id)
                line += (f"  ‖ v2 结账 {v.verdict}：n={sg.n_cum} "
                         f"CI[{sg.ci_low_pp:+.1f},{sg.ci_high_pp:+.1f}] @ {sg.graded_at[:10]}")
            if e.exp_id in UNGRADED:
                line += f"  ‖ 不结账：{UNGRADED[e.exp_id]}"
            if role == "monitor":
                line += "  ‖ 监测：只 grade 不判决"
            elif role == "display_only":
                line += "  ‖ 展示中：预筛过地板、|效应| <10pp，只做分析包列"
            if retired and st == "epoch_closed":
                line += f"  ‖ {d.reason}"
            if g:
                line += _n0_floor_note(uow, e.exp_id)
            if gaps:
                line += f"  gaps={gaps}"
            out.append(line)
            if data_dir is not None and base_exp_id(e.exp_id) == "JQ1":
                # JQ1 修订 2026-12-16：读数分「全体彩价 / 含补价」两组展示（判决不分组）
                from nutmeg.decision.jqc_paper import split_line

                out.append(split_line(Path(data_dir), window=e.window,
                                      model_hash=(e.falsifier or {}).get("model_hash"),
                                      n_min=f.n_min))
            if side:
                out.append(side)
            orphan_counts: dict[str, int] = {}
            for observation in uow.rsi.observations(e.exp_id):
                if observation.population_stratum == f.stratum:
                    continue
                actual = observation.population_stratum
                orphan_counts[actual] = orphan_counts.get(actual, 0) + 1
            for actual, count in sorted(orphan_counts.items()):
                out.append(
                    f"orphan: {e.exp_id} {count} 条观测 stratum={actual}，而 "
                    f"falsifier.stratum={f.stratum}（不计入 n）"
                )
        pending = [
            duty
            for duty in uow.rsi.all_duties()
            if duty.status == "pending_instrument"
            and (exp is None or duty.exp_id == exp)
        ]
        for duty in pending:
            out.append(f"pending: {duty.duty_id}（待实现采集器）")
    for exp_id in unplaced:
        out.append(f"⚠️未接结账：{exp_id} 未退役、未结账，却既不在结账清单也不在不结账清单"
                   "（nutmeg/decision/rsi_loop.py）")
    return out


def primary_of(lines: list[str]) -> list[str]:
    return [line.strip() for line in lines if line.split() and line.split()[0] in PRIMARY]


def primary_lines(data_dir: Path | str, registry_dir: Path | str = REGISTRY_DIR, *,
                  now_iso: str) -> list[str]:
    """判决页「判断力账本」：主指标三条的状态行；内核打不开 → []（页面照出，不带这一段）。"""
    try:
        kernel = open_kernel(data_dir, readonly=True)
        return primary_of(status_lines(kernel, registry_dir, now_iso=now_iso))
    except Exception:  # noqa: BLE001 - 判决页不因实验层读不到而整页失败
        return []
