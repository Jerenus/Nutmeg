# 系统一工作版 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 每场赛前由代码贴局面标签，用带收缩的岭回归给出「局面让热门胜 / 平局 / 四类比分形态 / 盘口走向偏离市场多少」，写影子侧车；月度出样本外读数、侧车走向结账与风格台账。

**Architecture:** `research_view`（研究块口径，从建表脚本挪出，训练与打分共用）→ `s1_situations`（视图 + 标签规则）→ `s1_calib`（目标、岭回归、日分组交叉验证、预测）→ `s1_style`（赛后风格台账）→ `s1_monthly`（取样本、拟合存盘、侧车、月度报告）→ `research` CLI 三条命令。全部只写新文件，不动 belief、档位、许可、默认动作。

**Tech Stack:** Python 3.12、numpy（已在依赖里）、typer；测试 pytest。设计稿 `docs/superpowers/specs/2026-12-01-s1-working-version-design.md`。

**项目纪律（覆盖本模板的默认步骤）：** 提交与推送要 Jun 当次明确要求——下面每个任务的最后一步是「列入待提交清单」，不执行 `git commit`。分支：`feat/2026-12-01-s1-working-version`（main 上新开）。

---

## 文件结构

| 文件 | 职责 |
|---|---|
| Create `nutmeg/decision/research_view.py` | `prospective` / `hole_from_research` / `research_block`：原样从 `experiments/decision_samples_build.py` 挪来 |
| Modify `experiments/decision_samples_build.py` | 删掉这三个函数，改为 import（行为不变） |
| Create `nutmeg/decision/s1_situations.py` | `competition_kind`、`corrected`、`MatchView`、`view_from_sample`、`view_from_live`、`SITUATIONS`、`situations` |
| Create `nutmeg/decision/s1_calib.py` | `TARGETS`、`implied_types`、`ridge`、`oof`、`fit_target`、`fit`、`predict` |
| Create `nutmeg/decision/s1_style.py` | `ledger`、`render` |
| Create `nutmeg/decision/s1_monthly.py` | `load_views`、`fit_and_save`、`latest_model`、`score_research`、`oos_month`、`grade_sidecars`、`monthly` |
| Modify `nutmeg/decision/research_supplement.py` | 加 `situ_path`（与 `card_path` 同一套命名） |
| Modify `nutmeg/interfaces/cli/research.py` | 加 `s1-fit`、`situations`、`s1-monthly` 三条命令 |
| Tests `tests/decision/test_research_view.py`、`test_s1_situations.py`、`test_s1_calib.py`、`test_s1_style.py`、`test_s1_monthly.py` | 单测与 CLI 冒烟 |

---

### Task 1: research_view（只挪不改）

**Files:**
- Create: `nutmeg/decision/research_view.py`
- Modify: `experiments/decision_samples_build.py`（删 `prospective`、`hole_from_research`、`research_block` 三个函数定义，加 import）
- Test: `tests/decision/test_research_view.py`

- [ ] **Step 1: 写失败测试**

```python
"""研究块口径（样本表与系统一打分共用一处）。"""
import importlib.util
from pathlib import Path

from nutmeg.decision import research_view as rv


def test_hole_v2_side_maps_to_fav_or_dog():
    rs = {"hole_location": {"side": "away", "unit": "defense", "priced_in": False}}
    assert rv.hole_from_research(rs, "0")["rel"] == "fav"
    assert rv.hole_from_research(rs, "3")["rel"] == "dog"
    assert rv.hole_from_research(rs, "3")["schema"] == "v2"


def test_research_block_reads_rubric_and_licence():
    rs = {"stance": {"face": "3", "structure": "single", "market_read": "agree"},
          "anchor_integrity": "fail",
          "license_questions": {"q1_spine": False, "q4_no_context_flag": True},
          "rubric": {"items": {"F_absence_home": {"p": 0.9, "answer": "yes"}}},
          "nondirectional_flags": ["dressing_room_turmoil"],
          "captured_at": "2026-11-30T13:02:00+08:00"}
    b = rv.research_block(rs, "3", "2026-12-01T01:30:00+08:00")
    assert b["anchor_integrity"] == "fail"
    assert b["license_questions"]["q1_spine"] is False
    assert b["rubric"]["F_absence_home"]["answer"] == "yes"
    assert b["prospective"] is True
    assert b["schema"] == "v2"


def test_builder_uses_the_same_functions():
    path = Path(__file__).parents[2] / "experiments" / "decision_samples_build.py"
    spec = importlib.util.spec_from_file_location("dsb", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.research_block is rv.research_block
    assert mod.hole_from_research is rv.hole_from_research
```

- [ ] **Step 2: 跑，确认失败**：`uv run pytest tests/decision/test_research_view.py -q` → `ModuleNotFoundError: nutmeg.decision.research_view`

- [ ] **Step 3: 实现**：新建 `nutmeg/decision/research_view.py`，文件头写来由；把建表脚本第 80–203 行的三个函数逐字搬过来（`prospective` 用 `nutmeg.decision.prospective.prospective_fields`，`research_block` 用模块内 `FACES`、`KEY`）。建表脚本删掉这三个定义，在 import 区加：

```python
from nutmeg.decision.research_view import hole_from_research, prospective, research_block  # noqa: F401  2026-12-01 挪出，训练与打分共用
```

- [ ] **Step 4: 跑测试**：`uv run pytest tests/decision/test_research_view.py tests/test_single_source.py -q` → 全过
- [ ] **Step 5: 列入待提交清单**（不 commit）

---

### Task 2: 局面标签

**Files:**
- Create: `nutmeg/decision/s1_situations.py`
- Test: `tests/decision/test_s1_situations.py`

- [ ] **Step 1: 写失败测试**

```python
"""局面标签：只看赛前信息；缺字段是 None；训练与打分两个视图给同一组标签。"""
from nutmeg.decision import s1_situations as ss

FAIR = {"3": 0.25, "1": 0.25, "0": 0.50}


def _row(**kw):
    row = {"key": "k1", "date": "2026-11-30", "kickoff": "2026-12-01T01:30:00+08:00",
           "competition": "Serie A", "price_read_time": {"fair": dict(FAIR)},
           "load": {"home": {"rest_days": 6, "next_days": None, "long_break": False},
                    "away": {"rest_days": 3, "next_days": 3, "long_break": False}},
           "research": {"prospective": True, "anchor_integrity": "fail",
                        "hole": {"rel": "fav"}, "market_read": "agree",
                        "license_questions": {"q1_spine": True, "q4_no_context_flag": False},
                        "rubric": {"F_absence_home": {"answer": "yes"},
                                   "F_absence_away": {"answer": "no"},
                                   "S_spine_intact": {"answer": "unknown"}},
                        "nondirectional_flags": [], "upset_label": "weak"},
           "result": {"face": "1", "ft": [1, 1], "ht": [0, 0]}}
    row.update(kw)
    return row


def test_competition_kind():
    assert ss.competition_kind("亚冠杯") == "continental"
    assert ss.competition_kind("UEFA Nations League") == "national"
    assert ss.competition_kind("德国杯") == "cup"
    assert ss.competition_kind("Copa Libertadores") == "continental"
    assert ss.competition_kind("Premier League") == "league"
    assert ss.competition_kind(None) is None


def test_away_favourite_maps_sides():
    v = ss.view_from_sample(_row())
    assert v.fav == "0" and v.fav_side == "away" and v.dog_side == "home"
    s = ss.situations(v)
    assert s["fav_away"] is True
    assert s["fav_short_rest"] is True          # 客队热门休 3 天
    assert s["fav_less_rest"] is True           # 3 − 6 = −3
    assert s["fav_next_soon"] is True
    assert s["fav_absence"] is False            # 热门是客队，客队 F_absence＝no
    assert s["dog_absence"] is True
    assert s["anchor_fail"] is True and s["hole_fav"] is True
    assert s["context_flag"] is True
    assert s["spine_gap"] is False              # rubric unknown → 看 q1_spine=True
    assert s["turmoil"] is False
    assert s["dog_route_real"] is False


def test_missing_fields_are_none():
    v = ss.view_from_sample(_row(research=None, load=None, competition=None))
    s = ss.situations(v)
    assert s["anchor_fail"] is None and s["fav_short_rest"] is None and s["cup"] is None
    assert s["fav_away"] is True                # 价格类不缺


def test_no_price_no_view():
    assert ss.view_from_sample(_row(price_read_time=None)) is None


def test_sporttery_fallback_and_scores_fill():
    row = _row(price_read_time=None, price_sporttery={"fair": dict(FAIR)},
               result={"face": "3"}, match_id="m-1")
    v = ss.view_from_sample(row, {"m-1": {"ft": [2, 0], "ht": [1, 0]}})
    assert v.price_src == "sporttery" and v.ft == (2, 0) and v.ht == (1, 0)


def test_live_and_sample_views_agree():
    raw = {"anchor_integrity": "fail", "hole_location": {"side": "away", "unit": "defense"},
           "stance": {"face": "0", "market_read": "agree"},
           "license_questions": {"q1_spine": True, "q4_no_context_flag": False},
           "rubric": {"items": {"F_absence_home": {"answer": "yes"},
                                "F_absence_away": {"answer": "no"}}},
           "nondirectional_flags": [], "captured_at": "2026-11-30T13:02:00+08:00",
           "strength_balance": {"underdog_path": {"strength": "weak"}}}
    live = ss.view_from_live(key="k1", kickoff="2026-12-01 01:30", fair=FAIR, price_src="given",
                             competition="Serie A", research_raw=raw,
                             load_row={"home_load": {"rest_days": 6}, "away_load": {"rest_days": 3, "next_days": 3}})
    s_live = ss.situations(live)
    assert live.kickoff == "2026-12-01T01:30:00+08:00"
    for k in ("fav_away", "anchor_fail", "hole_fav", "fav_absence", "dog_absence",
              "context_flag", "fav_short_rest", "fav_less_rest", "fav_next_soon", "dog_route_real"):
        assert s_live[k] == ss.situations(ss.view_from_sample(_row()))[k], k


def test_corrected_raises_favourite():
    c = ss.corrected({"3": 0.70, "1": 0.18, "0": 0.12})
    assert c["3"] > 0.70 and abs(sum(c.values()) - 1) < 1e-9
```

- [ ] **Step 2: 跑，确认失败**：`uv run pytest tests/decision/test_s1_situations.py -q` → ModuleNotFoundError

- [ ] **Step 3: 实现** `nutmeg/decision/s1_situations.py`（完整代码见执行时落盘的文件；要点）：
  - `competition_kind`：国家队 → 洲际 → 杯赛 → 联赛 的关键词顺序；
  - `corrected(fair)`：3/1/0 ↔ home/draw/away 换键后调 `tier_edge.corrected`；
  - `MatchView`（frozen dataclass，字段同设计稿 §4）与 `fav / fav_side / dog_side` 属性；
  - `view_from_sample(row, scores=None)`：读判时价优先、缺则体彩价；比分缺时用 `s1-scores`；终盘价只认 `closing_odds.*`；
  - `view_from_live(...)`：`bj_time.bj_iso` 规范开球时刻，研究原件经 `research_view.research_block`；
  - `SITUATIONS`（23 条，id 与设计稿 §4 表一致）与 `situations(view)`；rubric 的 `unknown` 视同缺失。

- [ ] **Step 4: 跑测试** → 全过
- [ ] **Step 5: 列入待提交清单**

---

### Task 3: 收缩校准

**Files:**
- Create: `nutmeg/decision/s1_calib.py`
- Test: `tests/decision/test_s1_calib.py`

- [ ] **Step 1: 写失败测试**

```python
"""岭回归 + 日分组交叉验证：噪声里收缩到 0，真效应样本多了恢复出来。"""
import numpy as np

from nutmeg.decision import s1_calib as sc


def _synth(n, beta, noise, seed):
    rng = np.random.default_rng(seed)
    X = (rng.random((n, len(beta))) < 0.3).astype(float)
    y = X @ np.array(beta) + rng.normal(0, noise, n)
    days = [f"2026-10-{1 + i % 28:02d}" for i in range(n)]
    return X, y, days


def test_ridge_recovers_signal_with_many_rows():
    X, y, days = _synth(4000, [0.05, 0.0, -0.03], 0.1, 1)
    res = sc.fit_arrays(X, y, days, ["a", "b", "c"], boot=50)
    assert abs(res["beta"]["a"] - 0.05) < 0.01
    assert abs(res["beta"]["c"] + 0.03) < 0.01
    assert res["oof_vs_market"]["delta"] < 0


def test_pure_noise_shrinks_to_zero():
    X, y, days = _synth(300, [0.0, 0.0, 0.0], 0.45, 2)
    res = sc.fit_arrays(X, y, days, ["a", "b", "c"], boot=50)
    assert max(abs(b) for b in res["beta"].values()) < 0.03
    assert res["lam"] >= 100


def test_more_rows_less_shrinkage():
    small = sc.fit_arrays(*_synth(200, [0.06, 0, 0], 0.4, 3), ["a", "b", "c"], boot=20)
    big = sc.fit_arrays(*_synth(6000, [0.06, 0, 0], 0.4, 3), ["a", "b", "c"], boot=20)
    assert abs(big["beta"]["a"] - 0.06) < abs(small["beta"]["a"] - 0.06)


def test_infinite_lambda_is_intercept_only():
    X, y, _ = _synth(100, [0.1, 0, 0], 0.1, 4)
    b0, beta = sc.ridge(X, y, sc.GRID[-1])
    assert np.allclose(beta, 0) and abs(b0 - y.mean()) < 1e-12


def test_targets_on_a_view():
    from nutmeg.decision import s1_situations as ss
    row = {"key": "k", "date": "2026-11-01", "kickoff": "2026-11-01T20:00:00+08:00",
           "price_read_time": {"fair": {"3": 0.6, "1": 0.25, "0": 0.15}},
           "price_closing": {"fair": {"3": 0.62, "1": 0.24, "0": 0.14}, "src": "closing_odds.sharp"},
           "research": {"prospective": True}, "result": {"face": "1", "ft": [0, 0], "ht": [0, 0]}}
    v = ss.view_from_sample(row)
    got = {t.id: (t.y(v), t.base(v)) for t in sc.TARGETS}
    assert got["fav_win"][0] == 0.0 and got["draw"][0] == 1.0
    assert got["stalemate"][0] == 1.0 and got["cagey"][0] == 1.0 and got["rout"][0] == 0.0
    assert abs(got["clv_fav"][0] - 0.02) < 1e-9 and got["clv_fav"][1] == 0.0
    assert 0 < got["stalemate"][1] < 1
```

- [ ] **Step 2: 跑，确认失败** → ModuleNotFoundError
- [ ] **Step 3: 实现** `s1_calib.py`：`Target(id, name, kind, base, y, eligible)`；`TARGETS` 八个（fav_win、draw、stalemate、cagey、shootout、rout、clv_fav、clv_draw）；`implied_types(fair)` 缓存；`ridge`（中心化闭式解，λ≥1e8 时只拟合常数）；`oof`（按比赛日轮转分 5 折）；`fit_arrays`（λ 网格选折外 MSE 最小、并列取大 λ；报折外对市场、对常数的差与日簇区间；β 日簇自助区间）；`fit(views, cutoff, fingerprint)`（只用截止前、研究前瞻的行）；`predict(model, view)`。
- [ ] **Step 4: 跑测试** → 全过
- [ ] **Step 5: 列入待提交清单**

---

### Task 4: 风格台账

**Files:** Create `nutmeg/decision/s1_style.py`；Test `tests/decision/test_s1_style.py`

- [ ] **Step 1: 写失败测试**

```python
from nutmeg.decision import s1_situations as ss
from nutmeg.decision import s1_style as st


def _v(ft, comp="Serie A", day="2026-11-02", fair=None):
    fair = fair or {"3": 0.5, "1": 0.27, "0": 0.23}
    row = {"key": f"{comp}{day}{ft}", "date": day, "kickoff": f"{day}T20:00:00+08:00",
           "competition": comp, "price_read_time": {"fair": fair},
           "result": {"face": "3" if ft[0] > ft[1] else "1" if ft[0] == ft[1] else "0", "ft": ft}}
    return ss.view_from_sample(row)


def test_ledger_counts_and_rates():
    views = [_v([0, 0]), _v([1, 1]), _v([4, 2]), _v([3, 0]), _v([2, 1], comp="La Liga")]
    rows = {(r["competition"], r["month"]): r for r in st.ledger(views)}
    a = rows[("Serie A", "2026-11")]
    assert a["n"] == 4
    assert a["actual"]["stalemate"] == 0.5      # 0:0、1:1
    assert a["actual"]["shootout"] == 0.25      # 4:2
    assert a["actual"]["rout"] == 0.25          # 3:0
    assert a["draw_rate"] == 0.5 and a["goals"] == 2.75
    assert 0 < a["implied"]["stalemate"] < 1


def test_render_marks_small_cells():
    md = st.render(st.ledger([_v([0, 0])]), min_n=10)
    assert "只列" in md
```

- [ ] **Step 2: 跑，确认失败**
- [ ] **Step 3: 实现**：`ledger(views)` 只用有比分的视图，按（赛事原名或「未标赛事」, 开球月）汇总 n、五类（upset/stalemate/cagey/shootout/rout，用 t0 原口径：比例去水价）实际率与隐含率、平局率、场均进球；`render(rows, min_n)` 出 markdown，n<min_n 的行尾标「只列」。
- [ ] **Step 4: 跑测试** → 全过
- [ ] **Step 5: 列入待提交清单**

---

### Task 5: 月度与侧车

**Files:** Create `nutmeg/decision/s1_monthly.py`；Modify `nutmeg/decision/research_supplement.py`（加 `situ_path`）；Test `tests/decision/test_s1_monthly.py`

- [ ] **Step 1: 写失败测试**（临时数据目录：两份竞彩研究 + legs-base + team-load；一份合成样本表 60 天 × 每天 6 场）

```python
import json

from nutmeg.decision import s1_monthly as sm
from nutmeg.decision.research_supplement import situ_path


def _samples(tmp_path, n_days=60):
    rows = []
    for d in range(n_days):
        day = f"2026-{9 + d // 30:02d}-{1 + d % 30:02d}"
        for k in range(6):
            fav_home = (d + k) % 2 == 0
            fair = {"3": 0.6, "1": 0.24, "0": 0.16} if fav_home else {"3": 0.2, "1": 0.27, "0": 0.53}
            face = ["3", "1", "0"][(d * 7 + k) % 3]
            ft = {"3": [2, 1], "1": [1, 1], "0": [0, 1]}[face]
            rows.append({"key": f"m{d}-{k}", "match_id": f"m{d}-{k}", "date": day,
                         "home": f"H{d}{k}", "away": f"A{d}{k}", "kickoff": f"{day}T20:00:00+08:00",
                         "competition": "Serie A", "price_read_time": {"fair": fair},
                         "price_closing": {"fair": fair, "src": "closing_odds.sharp"},
                         "research": {"prospective": True, "anchor_integrity": "fail" if k == 0 else "pass"},
                         "result": {"face": face, "ft": ft, "ht": [0, 0]}})
    p = tmp_path / "samples.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    s = tmp_path / "scores.json"
    s.write_text("{}", encoding="utf-8")
    return p, s


def test_fit_and_save_writes_new_dir(tmp_path):
    p, s = _samples(tmp_path)
    out = sm.fit_and_save(tmp_path, cutoff="2026-10-20", samples=p, scores=s, boot=20)
    assert out.name == "s1-situ-2026-10-20" and (out / "model.json").exists()
    model = json.loads((out / "model.json").read_text())
    assert set(model["targets"]) >= {"fav_win", "draw", "clv_fav"}
    assert model["n_train"] > 0 and all(v.day < "2026-10-20" for v in [])


def test_score_research_writes_sidecar_and_leaves_inputs(tmp_path):
    p, s = _samples(tmp_path)
    model_dir = sm.fit_and_save(tmp_path, cutoff="2026-10-20", samples=p, scores=s, boot=20)
    day = tmp_path / "jczq" / "daily" / "2026-11-30"
    day.mkdir(parents=True)
    research = {"anchor_integrity": "fail", "captured_at": "2026-11-30T13:00:00+08:00",
                "price_given": {"home": 0.25, "draw": 0.25, "away": 0.5}}
    rp = day / "research-周一001.json"
    rp.write_text(json.dumps(research), encoding="utf-8")
    (day / "jczq-legs-base.json").write_text(json.dumps({"legs": {"周一001": {
        "competition": "Serie A", "kickoff_bj": "2026-12-01T01:30:00+08:00", "match_id": "x1"}}}))
    (day / "team-load.json").write_text(json.dumps({"rows": {"周一001": {
        "home_load": {"rest_days": 6}, "away_load": {"rest_days": 3}}}}))
    before = {q: q.read_bytes() for q in day.iterdir()}
    doc = sm.score_research(rp, data_dir=tmp_path, model_dir=model_dir, now="2026-11-30T14:00:00+08:00")
    assert situ_path(rp).exists() and doc["shadow"] is True
    assert doc["situations"]["anchor_fail"] is True and doc["match_id"] == "x1"
    assert "clv_fav" in doc["predictions"]
    for q, b in before.items():
        assert q.read_bytes() == b


def test_monthly_report(tmp_path):
    p, s = _samples(tmp_path)
    rep = sm.monthly(tmp_path, month="2026-10", samples=p, scores=s, boot=20)
    d = tmp_path / "s1" / "monthly" / "2026-10"
    assert (d / "report.md").exists() and (d / "style.md").exists()
    assert rep["oos"]["fav_win"]["n"] > 0
```

- [ ] **Step 2: 跑，确认失败**
- [ ] **Step 3: 实现**：
  - `research_supplement.situ_path(p)` = `_swap(p, "situ")`；
  - `load_views(samples, scores)`：读样本表 + 比分账，按（主、客、开球日）去重（无队名按 key），返回视图与 `match_id → 视图` 索引；
  - `fingerprint(path)`：sha256 前 12 位；
  - `fit_and_save(data_dir, cutoff, samples, scores, boot)` → `models/s1-situ-<cutoff>/model.json`（目录已存在则报错，不覆盖）；
  - `latest_model(data_dir, day)`：名字里的截止日 ≤ day 的最新目录；
  - `live_context(research_path, data_dir)`：竞彩读 `jczq-legs-base.json` / `team-load.json`，足彩读 `<期>-issue.json` / `<期>-team-load.json` / `<期>-store-ids.json`；
  - `score_research(path, data_dir, model_dir, now)`：`card_fair` 取价 → `view_from_live` → `situations` → `predict` → 写 `situ-*.json`；
  - `oos_month(views, month, boot)`：用 < 月初 的行拟合，给本月打分，逐目标报 n、折外对市场 / 对常数的差与区间；
  - `grade_sidecars(data_dir, month, by_match_id)`：读本月开球的侧车，用样本表终盘价结账预期走向；
  - `monthly(data_dir, month, samples, scores, boot)`：上面三件 + 风格台账，写 `s1/monthly/<M>/`。
- [ ] **Step 4: 跑测试** → 全过
- [ ] **Step 5: 列入待提交清单**

---

### Task 6: CLI 三条命令

**Files:** Modify `nutmeg/interfaces/cli/research.py`；Test 追加到 `tests/decision/test_s1_monthly.py`

- [ ] **Step 1: 写失败测试**

```python
from typer.testing import CliRunner

from nutmeg.interfaces.cli import app


def test_cli_fit_situations_monthly(tmp_path):
    p, s = _samples(tmp_path)
    r = CliRunner().invoke(app, ["research", "s1-fit", "--cutoff", "2026-10-20", "--samples", str(p),
                                 "--scores", str(s), "--boot", "20", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
    assert "fav_win" in r.output
    r = CliRunner().invoke(app, ["research", "s1-monthly", "--month", "2026-10", "--samples", str(p),
                                 "--scores", str(s), "--boot", "20", "--data-dir", str(tmp_path)])
    assert r.exit_code == 0, r.output
```

- [ ] **Step 2: 跑，确认失败**（No such command）
- [ ] **Step 3: 实现** 三条命令：`s1-fit`（打印每个目标 λ、n、折外对市场的差与区间、|β| 最大的三条）、`situations`（`--day|--issue`、`--model-dir`，逐场一行：触发的局面 + 热门 / 平局修正 + 预期走向）、`s1-monthly`（打印报告路径与主读数）。
- [ ] **Step 4: 跑测试与全量** `uv run pytest tests/decision tests/test_single_source.py tests/experiments -q` → 全过
- [ ] **Step 5: 列入待提交清单**

---

### Task 7: 真实数据验证与记录

- [ ] `uv run nutmeg research s1-fit --cutoff 2026-12-01`：记下每个目标的 λ、n、折外读数与主要 β。
- [ ] `uv run nutmeg research s1-monthly --month 2026-11`：11 月半样本外读数（注明盘口走向预筛用过 11 月）。
- [ ] `uv run nutmeg research situations --issue 26175` 与 `--day 2026-11-30`：侧车落盘；比对 `s1-*.json`、研究原件写前写后字节不变。
- [ ] 证据：`docs/superpowers/evidence/2026-11-23-match-types-t0.md` 加第 23 节；更新 `.claude/commands/s1-experiment.md` 的工作版条目；项目记忆。
- [ ] `/verify` 相关链路（沙盒），向 Jun 报告；提交等他说。
