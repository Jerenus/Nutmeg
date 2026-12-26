"""进球分布：市场隐含，只展示（2026-11-20，Jun 同意的「总进球线」第 1 项）。

把市场已有的价格换一种读法——每队进球四格 0 / 1 / 2 / 3+（进球彩的格）、总进球八档
0…6、7+（竞彩总进球玩法的档）、最可能的「主格·客格」组合。**不是判断**：不进档位、条件、
默认动作、死门、否决或任何排序。预筛（`experiments/prescreen/2026-11-20-goals-*`）三路都没过
门槛：队伍特点与比赛重要性对市场没有增量信息，竞彩总进球八档合计抽水约 23%，进球彩公众的
集中度≈校准后的市场。

来源只有比分矩阵 `dcfit.matrix(λ主, λ客, ρ)`，零模型调用：
- 足彩期：备料记录里已存的 `lambda`（`zucai_prep.build_prep` 把 `fit_match` 的输出并进 records）
  重建矩阵，老的备料文件也能读；
- 竞彩日：legs-base 的市场 fair + 体彩总进球盘口去水作形状约束 → `fit_match`；总进球八档优先
  直接用体彩盘口去水（预筛实测它自身校准无偏），没有盘口的场用矩阵并照实标出。
四格组合从联合矩阵折（`dcfit.goal_cells`），不许两队边际相乘。读不到市场 fair / λ 的场整行
「—」，不伪造。`nutmeg goals` 是分析包取数的唯一出处（禁嘴算）。
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from statistics import median

from nutmeg.data.prices import devig
from nutmeg.decision.dcfit import fit_match, goal_cells, matrix, ttg_bands
from nutmeg.decision.files import read_json
from nutmeg.decision.zucai_identity import latest_prep_path

CELLS = ("0", "1", "2", "3+")
BINS = ("0", "1", "2", "3", "4", "5", "6", "7+")
NOTE = "市场隐含，只展示：不进档位、条件、默认动作与死门"          # 足彩期（分析包的词）
NOTE_DAY = "市场隐含，只展示：不是判断，不进审票、否决与任何排序"   # 竞彩日
JOINT_NOTE = "「主·客」组合从联合比分矩阵折出，不能两队各自相乘（相乘会把概率算平）"
# 没有体彩总进球盘口时矩阵只由胜平负三个数定：胜平负定得了两队强弱，定不了进球总量
# （26166 场 1 拜仁-科隆：主胜 85% → 拟合出的均进球 4.8、7+ 球 26%）。这种场整行不显示数字
# ——一列看起来精确的错数比一个「—」更糟（2026-11-20 主会话审差异时改）。
NO_TOTALS_WHY = "无总进球盘口：只凭胜平负定不了进球总量，不显示"
SOURCE_LABEL = {"sporttery": "体彩盘口", "matrix_ttg": "按矩阵（体彩盘口作形状约束）"}


def _ttg_odds(pool) -> list[float] | None:
    """体彩总进球八档赔率，键认 `s0…s7`（板面原样）、`"0"…"7"`（`gym.board`）、`total_0…7`。
    八档不齐或有一档不是正数 → None。"""
    if not isinstance(pool, dict):
        return None
    out = []
    for k in range(8):
        raw = next((pool[key] for key in (f"s{k}", str(k), f"total_{k}")
                    if pool.get(key) not in (None, "")), None)
        try:
            price = float(raw)
        except (TypeError, ValueError):
            return None
        if price <= 0:
            return None
        out.append(price)
    return out


def ttg_fair(pool) -> dict[str, float] | None:
    """体彩总进球盘口 → 去水分布 `{total_0…total_7}`（`fit_match` 的形状约束）；不齐八档 → None。
    备料（`zucai_prep.sporttery_pools`）、竞彩判断腿（`jczq_combos`）与本模块共用这一处。"""
    odds = _ttg_odds(pool)
    return devig({f"total_{k}": v for k, v in enumerate(odds)}) if odds else None


def ttg_overround(pool) -> float | None:
    """八档合计抽水＝Σ(1/赔率) − 1；不齐八档 → None。"""
    odds = _ttg_odds(pool)
    return sum(1 / v for v in odds) - 1 if odds else None


def distribution(lh: float, la: float, rho: float) -> dict:
    """(λ主, λ客, ρ) → {home[4], away[4], combos（联合概率最高的三个主·客格）, totals[8]}。"""
    m = matrix(lh, la, rho)
    cells = goal_cells(m)
    bands = ttg_bands(m)
    top = sorted(cells.items(), key=lambda kv: -kv[1])[:3]
    return {
        "home": [sum(p for (i, _), p in cells.items() if i == k) for k in range(4)],
        "away": [sum(p for (_, j), p in cells.items() if j == k) for k in range(4)],
        "combos": [{"home": CELLS[i], "away": CELLS[j], "p": p} for (i, j), p in top],
        "totals": [bands[f"total_{k}"] for k in range(8)],
    }


def _missing(key: str, name: str, why: str) -> dict:
    return {"key": key, "name": name, "home": None, "away": None, "combos": None,
            "totals": None, "totals_matrix": None, "totals_source": None, "overround": None,
            "lambda": None, "why": why}


def _row(key: str, name: str, lam, *, source: str, totals=None, overround=None) -> dict:
    lh, la, rho = (float(v) for v in lam)
    d = distribution(lh, la, rho)
    return {"key": key, "name": name, "home": d["home"], "away": d["away"],
            "combos": d["combos"], "totals": totals if totals is not None else d["totals"],
            "totals_matrix": d["totals"], "totals_source": source, "overround": overround,
            "lambda": [lh, la, rho], "why": ""}


def _view(scope: str, ident: str, rows: list[dict], errors: list[str], source: str = "") -> dict:
    marks = [r["overround"] for r in rows if r["overround"] is not None]
    return {"scope": scope, "id": ident, "rows": rows, "errors": errors, "source": source,
            "overround": median(marks) if marks else None}


def issue_view(data_dir, issue: str) -> dict:
    """足彩一期 14 场：读最新一份备料（`zucai_identity.latest_prep_path`）里的 λ。只读。"""
    zdir = Path(data_dir) / "zucai"
    try:
        path = latest_prep_path(issue, zdir)
    except Exception as exc:  # noqa: BLE001 —— 读坏要看得见，不能读成「没有场」
        return _view("issue", str(issue), [], [f"备料读取失败：{exc!r}"[:200]])
    if path is None:
        return _view("issue", str(issue), [], [f"{issue} 还没有备料（先跑 zucai-prep）"])
    try:
        records = (read_json(path, {}) or {}).get("records") or {}
        return _view("issue", str(issue), prep_rows(records), [], source=str(path))
    except Exception as exc:  # noqa: BLE001 —— 读坏要看得见，不能读成「没有场」
        return _view("issue", str(issue), [], [f"备料读取失败：{exc!r}"[:200]], source=str(path))


def prep_rows(records: dict) -> list[dict]:
    """备料 records → 行。备料只存矩阵推出的八档（体彩盘口原价不落盘），所以总进球一律按矩阵，
    标出有没有用体彩盘口作形状约束。"""
    rows = []
    for no in sorted(records, key=lambda k: int(k) if str(k).isdigit() else 0):
        rec = records[no] or {}
        name = str(rec.get("name") or "")
        lam = rec.get("lambda")
        if not (isinstance(lam, (list, tuple)) and len(lam) == 3):
            rows.append(_missing(str(no), name, "无市场 fair（丢锚），没有 λ"))
            continue
        if not rec.get("ttg_anchor"):
            rows.append(_missing(str(no), name, NO_TOTALS_WHY))
            continue
        rows.append(_row(str(no), name, lam, source="matrix_ttg"))
    return rows


@lru_cache(maxsize=1024)
def _fit(fair: tuple[float, float, float], pool: tuple[float, ...] | None) -> tuple:
    """`fit_match` 带体彩盘口约束一场约 0.08 秒，周末板 30 场以上；`/jczq` 每次请求都现算，
    按（市场 fair、八档赔率）做进程内缓存——盘口不动就不重拟合。"""
    anchor = devig({f"total_{k}": v for k, v in enumerate(pool)}) if pool else None
    return tuple(fit_match(dict(zip(("home", "draw", "away"), fair, strict=True)),
                           ttg_fair=anchor)["lambda"])


def day_view(data_dir, day: str, *, board=None, fair_by: dict | None = None) -> dict:
    """竞彩板面日：板上每场一行。`board` / `fair_by` 调用方读过就传进来（`/jczq` 页），
    否则自己读。"""
    from nutmeg.decision.board_rows import jczq_rows
    from nutmeg.gym.board import load_jczq_board

    data_dir = Path(data_dir)
    errors: list[str] = []
    if board is None:
        try:
            board = load_jczq_board(data_dir, day)
        except FileNotFoundError:
            errors.append(f"{day} 无体彩快照（jczq/daily/{day}/sporttery_markets.json 未抓）")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"体彩快照读取失败：{exc!r}"[:200])
    if board is None:
        return _view("day", day, [], errors)
    if fair_by is None:
        fair_by = {r["code"]: r["leg"].get("fair") for r in jczq_rows(data_dir, day)}
    pool = {**board.extra, **board.matches}
    rows = [match_row(pool[code], fair_by.get(code)) for code in sorted(pool)
            if pool[code].business_date == day]
    return _view("day", day, rows, errors)


def match_row(match, fair: dict | None) -> dict:
    """一场竞彩（`gym.board.JczqMatch`）+ legs-base 的市场 fair → 行。"""
    try:
        triple = tuple(round(float(fair[k]), 6) for k in ("home", "draw", "away"))
    except (KeyError, TypeError, ValueError):
        return _missing(match.code, match.name, "无市场 fair（legs-base 里没有这一场）")
    odds = _ttg_odds(match.ttg)
    if not odds:
        return _missing(match.code, match.name, NO_TOTALS_WHY)
    lam = _fit(triple, tuple(odds))
    return _row(match.code, match.name, lam, source="sporttery",
                totals=list(ttg_fair(match.ttg).values()), overround=ttg_overround(match.ttg))


# ---------------------------------------------------------------------------
# 渲染
# ---------------------------------------------------------------------------

def _pcts(values) -> str:
    return " / ".join(f"{v * 100:.0f}" for v in values) if values else "—"


def combo_text(combos) -> str:
    return "  ".join(f"{c['home']}·{c['away']} {c['p'] * 100:.0f}%" for c in combos) \
        if combos else "—"


def headline(view: dict) -> str:
    """表上面的一句固定说明；抽水从当日板面八档赔率现算（中位数），没有盘口就不写那半句。"""
    note = NOTE if view.get("scope") == "issue" else NOTE_DAY
    if view.get("overround") is None:
        return f"{note}。"
    return f"{note}；竞彩总进球玩法八档合计抽水约 {view['overround'] * 100:.0f}%（当日中位数）。"


def table_lines(rows: list[dict]) -> list[str]:
    out = ["| 场 | 主队 0/1/2/3+ % | 客队 0/1/2/3+ % | 最可能的 主·客 格 "
           "| 总进球 0–6、7+ % | 总进球来源 |",
           "|---|---|---|---|---|---|"]
    for r in rows:
        if r["home"] is None:
            out.append(f"| {r['key']} {r['name']} | — | — | — | — | {r['why']} |")
            continue
        out.append(f"| {r['key']} {r['name']} | {_pcts(r['home'])} | {_pcts(r['away'])} | "
                   f"{combo_text(r['combos'])} | {_pcts(r['totals'])} | "
                   f"{SOURCE_LABEL[r['totals_source']]} |")
    return out


def render_md(view: dict) -> str:
    what = f"足彩 {view['id']}" if view["scope"] == "issue" else f"竞彩 {view['id']}"
    lines = [f"## 进球分布 · {what}", "", f"> {headline(view)}", f"> {JOINT_NOTE}。", ""]
    lines += [f"⚠️ {e}" for e in view["errors"]]
    if view["rows"]:
        lines += table_lines(view["rows"])
    elif not view["errors"]:
        lines.append("（没有场）")
    return "\n".join(lines) + "\n"
