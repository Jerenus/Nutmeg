"""实验室（2026-10-28 产品形态第 8 阶段 Task 8.1）：每个登记实验走到哪一步了。只读内核与登记原件。

实证标签（实证 / 已证伪 / 测不出 / 未证 n/n_min / 退役）原本只写在 CLI `rsi columns` 里；搬到这里
成为唯一实现，`rsi columns` 与实验室页都调它，不再各写一份。

数字（n / n_min / metric / CI / verdict）照抄 `account.experiment_board`（已结账的显示判决所依的
结算 grade）；判决与退役按 `rsi columns` 的读法从内核读。分析包对应哪一列来自登记原件的
`exits` 里的 `packet_column:<列>`（内核不存出口）。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.decision.rsi_prereg import lane, load_registry_doc

_PACKET_COLUMN = "packet_column:"

WITHDRAWN_COLUMNS = {
    "关注度": "F17 已证伪；Jun 2026-12-22 撤列",
    "表态面": "F14b 已证伪；Jun 2026-12-22 撤列",
}
"""已证伪、Jun 定了撤的分析包列
（Jun 2026-12-22「撤『关注度』『表态面』，留『初稿留丢』并标明已证伪」）。
登记原件的 `exits` 不改（实验记录、判决、历史读数都不动）：
`rsi columns` 与 `retro loop` 读到这些列名时跳过，不再报成「仍挂着」。"""

KEPT_FALSIFIED_COLUMNS = {
    "初稿留丢": "已证伪，仅供选场参考",
}
"""已证伪、Jun 定了留的分析包列（同一句）：列照常出，列头或例外提示标「已证伪，仅供选场参考」；
`retro loop` 不再催。"""

KEPT_COLUMN_SUCCESSOR = {
    "初稿留丢": ("S2", "S2b", 26190),
}
"""留着的列换了新一版实验：(旧版, 新版, 新版起算的期)（Jun 2026-12-27「S2 停在 26189，照例另登一版
从 26190 起重新计」）。旧版的证伪结论不写成新版的；新版的读数看 `rsi columns`。"""


def kept_column_note(col: str, issue: str) -> tuple[str, str]:
    """分析包里这一列的标签：(归哪条实验, 说明)。26189 及以前照旧文。"""
    old, new, start = KEPT_COLUMN_SUCCESSOR[col]
    if str(issue).isdigit() and int(issue) >= start:
        return new, f"旧版已证伪，新版 {start} 起另计；仅供选场参考"
    return old, KEPT_FALSIFIED_COLUMNS[col]


def shown_columns(columns) -> list[str]:
    """登记出口里的分析包列去掉已撤的列（`WITHDRAWN_COLUMNS`）。"""
    return [c for c in columns if c not in WITHDRAWN_COLUMNS]


REVERSE_Z = -2.0      # 展示道：当前读数与主张反向、离阈值两个标准误以上 → 标「监测反向」


def _monitor_text(g, f) -> str:
    """展示道的当前读数：「监测 n 估计[下界,上界]」；与主张反向且 z≤−2 时加「·监测反向」。"""
    if g is None or g.n_cum == 0:
        return f"监测 0/{f.n_min}"
    text = f"监测 {g.n_cum} {g.metric_value_pp:+.1f}[{g.ci_low_pp:+.1f},{g.ci_high_pp:+.1f}]"
    width = g.ci_high_pp - g.ci_low_pp
    if width > 0:
        sign = -1.0 if getattr(f, "direction", "") == "gt_means_falsified" else 1.0
        threshold = float(getattr(f, "threshold_pp", 0.0) or 0.0)
        z = sign * (g.metric_value_pp - threshold) / (width / 3.92)
        if z <= REVERSE_Z:
            text += "·监测反向"
    return text


def evidence_label(e, v, d, g, f, *, lane: str = "decision") -> str:
    """列的实证标签。展示道（2026-11-16 Jun：先上列、前瞻只做监测）把当前读数一起写上。"""
    from nutmeg.ontology.rsi.models import VERDICT_PROTOCOL

    if d is not None and d.decision == "retire":
        return "退役"
    verdict = None
    if v is not None and v.criterion_snapshot.get("protocol") == VERDICT_PROTOCOL:
        verdict = ("测不出（到期）" if v.criterion_snapshot.get("expired")
                   else {"survived": "实证", "falsified": "已证伪",
                         "inconclusive": "测不出"}.get(v.verdict, v.verdict))
        early = (v.criterion_snapshot.get("sequential") or {}).get("early")
        if early:   # 序贯三看在中间看点结账（2026-11-16）
            verdict += "（提前成立）" if early == "efficacy" else "（提前止损）"
    if lane == "display":
        return f"{verdict}·{_monitor_text(g, f)}" if verdict else _monitor_text(g, f)
    return verdict or f"未证 {g.n_cum if g else 0}/{f.n_min}"


def registry_docs(registry_dir: Path | str, errors: list[str] | None = None) -> dict[str, dict]:
    """{exp_id: 登记原件}，按文件名升序。`_` 开头的（`_draft_*` 草稿）不是登记原件，跳过。
    给了 `errors` 时坏原件只记一行、跳过；没给就照旧抛（CLI 遇坏原件直接报错）。"""
    out: dict[str, dict] = {}
    for path in sorted(Path(registry_dir).glob("*.json")):
        if path.name.startswith("_"):
            continue
        try:
            doc = load_registry_doc(path)
        except (OSError, ValueError) as exc:
            if errors is None:
                raise
            errors.append(f"登记原件 {path.name} 读不出：{exc}"[:200])
            continue
        out[doc["exp_id"]] = doc
    return out


def _columns(doc: dict | None) -> list[str]:
    exits = (doc or {}).get("exits") or {}
    return sorted({a.split(":", 1)[1] for a in exits.values() if a.startswith(_PACKET_COLUMN)})


def lab_board(data_dir: Path | str, registry_dir: Path | str) -> dict:
    """{"live": [行], "settled": [行], "errors": [..]}，行＝{exp_id, claim, layer, tier, n, n_min,
    metric_pp, ci, label, verdict, columns, window, source_doc}，按内核登记顺序（同 `rsi status`）。

    settled＝已结账（协议 v2，含到期）或退役；其余 live。内核读不出 → 两表皆空，只进 errors。
    claim / window / source_doc 取内核冻结的登记文本（内核是唯一权威，原件只是登记时的文本）。"""
    from nutmeg.decision.account import experiment_board
    from nutmeg.decision.kernel_open import KernelMissing, open_kernel
    from nutmeg.ontology.repository.unit_of_work import OntologyUnitOfWork
    from nutmeg.ontology.rsi.models import VERDICT_PROTOCOL, Falsifier

    data_dir = Path(data_dir).expanduser().resolve()
    errors: list[str] = []
    docs = registry_docs(registry_dir, errors)
    nums = experiment_board(data_dir)
    if "_error" in nums:
        return {"live": [], "settled": [], "errors": [*errors, f"内核读不出：{nums['_error']}"]}
    live: list[dict] = []
    settled: list[dict] = []
    try:
        try:
            kernel = open_kernel(data_dir, readonly=True)
        except KernelMissing:
            return {"live": [], "settled": [], "errors": errors}
        with OntologyUnitOfWork(kernel.engine) as uow:
            for e in uow.rsi.experiments():
                f = Falsifier.from_dict(e.falsifier)
                v = uow.rsi.latest_verdict(e.exp_id)
                d = uow.rsi.latest_deployment(e.exp_id)
                g = uow.rsi.latest_grade(e.exp_id, mode="prospective", stratum=f.stratum)
                num = dict(nums.get(e.exp_id) or {})
                road = lane(docs.get(e.exp_id) or {})
                if road == "display" and g is not None:
                    # 展示道：结账后仍在监测，页上给最新读数（账房里的数仍是结算读数）
                    num.update(n=g.n_cum, metric_pp=round(g.metric_value_pp, 2),
                               ci=[round(g.ci_low_pp, 2), round(g.ci_high_pp, 2)])
                row = {
                    "exp_id": e.exp_id, "claim": e.claim,
                    "layer": num.get("layer", e.layer), "tier": num.get("tier", e.tier),
                    "n": num.get("n", 0), "n_min": num.get("n_min", f.n_min),
                    "metric_pp": num.get("metric_pp"), "ci": num.get("ci"),
                    "label": evidence_label(e, v, d, g, f, lane=road),
                    "verdict": v.verdict if v else None,
                    "columns": _columns(docs.get(e.exp_id)),
                    "window": e.window, "source_doc": e.source_doc,
                }
                done = ((v is not None and v.criterion_snapshot.get("protocol") == VERDICT_PROTOCOL)
                        or (d is not None and d.decision == "retire"))
                (settled if done else live).append(row)
    except Exception as exc:  # noqa: BLE001 —— 实验室页不能因内核故障整页空白
        return {"live": [], "settled": [], "errors": [*errors, f"内核读不出：{exc!r}"[:200]]}
    return {"live": live, "settled": settled, "errors": errors}


def columns_line(board: dict) -> str:
    """`rsi columns` 的那一行（分析包 §0 原样抄）：列 → 指向它的实验与实证标签。
    列内按登记原件文件名排（`<exp_id>.json`，与旧 CLI 逐个 glob 原件的顺序一致）。
    已撤的列（`WITHDRAWN_COLUMNS`）不出；已证伪而留着的列（`KEPT_FALSIFIED_COLUMNS`）列名后标明。"""
    by_column: dict[str, list[str]] = {}
    rows = sorted([*board["live"], *board["settled"]], key=lambda r: f"{r['exp_id']}.json")
    for row in rows:
        for col in shown_columns(row["columns"]):
            by_column.setdefault(col, []).append(f"{row['exp_id']} {row['label']}")
    if not by_column:
        return "列实证：（没有登记出口指向分析包的实验）"

    known = {row["exp_id"] for row in rows}

    def head(col: str) -> str:
        old, new, start = KEPT_COLUMN_SUCCESSOR.get(col, (None, None, 0))
        if new in known:
            return (f"{col}（仅供选场参考；旧版 {old} 已证伪、停在 {start - 1}，"
                    f"新版 {new} 自 {start} 起另计）")
        return f"{col}（{KEPT_FALSIFIED_COLUMNS[col]}）" if col in KEPT_FALSIFIED_COLUMNS else col

    cells = (f"{head(col)} {'·'.join(v)}" for col, v in sorted(by_column.items()))
    return ("列实证：" + " ｜ ".join(cells)
            + "（未证与监测中的列只是展示或纪律，不是有实证的判据）")
