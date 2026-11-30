---
name: rubric_judgment_contract_2026_10_02
description: ⭐⭐判断 rubric r1 已落地(2026-10-02 Jun 批准)：研究层对固定类型化问题表逐项给概率+来源，stance.tilt 由 rubric 派生不再手写；读者 B(haiku)两读 kappa；逐项 T13 因子 + K1；loop 步 rubric_read；SOP RULEBOOK「九」
metadata:
  node_type: memory
  type: project
  originSessionId: 6fc2eb44-ae28-4393-9a17-d6cc69fb5bb7
  modified: 2026-10-02T06:46:19.561Z
---

**契约（Jun 2026-10-02「可以，开始……参考 jev 的设计理念」）**：研究 JSON 必含 `rubric {version:"r1", items:{id:{p|answer, source, captured_at}}, belief}`；`stance.tilt` 写 null，由 `rubric.rubric_to_tilt` 派生（pp＝项目上限×概率；事实层无一成立或均势→归零；`M_facts_priced`→事实 pp×0.5；峰值 ≤15pp）。答是无来源/晚于开球→强制弃权并记 `coerced`。派生 tilt 走原 `validate_stance/apply_tilt`，下游（C19/F14/signals/面板）接口不变。问题表与 RULEBOOK「九」都由 `rubric_items.question_table()` 生成。

**读者 B**：`nutmeg rubric read --day|--issue`（`NUTMEG_MODEL_READER=haiku`）只读证据层（不含 stance/rubric），输出侧车 `rubric-<code>.json` / `<期>-rubric-m<N>.json`（a/b/kappa/at/prospective）；`rubric report --day` → `analytics/rubric/<日>.md`。10:45 loop 第二步 `rubric_read` 自动跑。`--free` 模式＝不看表只答整体概率（防游戏对照）。

**结账**：11 个逐项因子 `rubric_<id>`（`experiments/rubric_rows.py`，factors.json 已登记，权重 0）；K1 两读合并 kappa×100（registry 已登记 `--by op:jun`，n_min 100 项次，CI 下界 <40 证伪）。`scripts/rubric_rescore.py` 对 260 份历史研究跑读者 B（赛后读＝非前瞻，只看可读性）。

**其它环节（2026-10-02 晚，Jun 批准 1/2/治理/后续）**：①改判必须落到 rubric 项（`research override --items-json --reason`，枚举 new_official_info/evidence_tier_too_low/priced_in/research_contradiction/market_only），有 rubric 的研究拒收 `--tilt-json`，改判账按理由分层；②人的偏离：`betslip register --deviation <fact_self_judged|price_instinct|stake_allocation|structure_preference|other> --prediction`，对照初稿报加/丢/宽/窄/换面，账房按理由结账；③治理：`SUPPORTED_VERSIONS/RUBRIC_CHANGELOG/since/until`，评分器按版本过滤，`nutmeg rubric items`，改表必须先有证据文档；④来源层级 `source_tier` 只采集不加权，等 K1 过 100 项次。

**历史重打分（2026-10-02 晚，260/260，190 行入语料，非前瞻口径）**：公开缺阵/门将/中轴受损成立时所押方向比市场少中 6–11pp（已定价甚至过度定价，与 09-22 弱点标签 +11.6pp、26128 锚方 PASS 推翻同向）；唯一正向是弱方路径 +2.3（n=100）与轮换 +2.4（n=27）；r1 事实项上限大概率要下调，但只在前瞻 n≥60 后动。表在 evidence §6，脚本 `experiments/rubric_b_explore.py`。

**事实修正**：研究文件只有 260 份（09-19 起），"1,578"是语料行数——历史重打分的 n 上限是 260。

**Why:** Jev/HealthBench/作弊研究/协议级 rubric 的共同教训：标准要原子、二值、可弃权、有负分项、分阶段合取、评分器自身被评测；本项目有赛果真值，可以逐项按结果结账而不靠专家共识。
**运行层修订（2026-10-02 晚）**：rubric 永不导致深研拒收（缺失＝全部弃权 `rubric_missing`，不合法改弃权 `rubric_notes`）；闭环 `rubric_read` 读当天+前一天、并发 4；`noise_floor.analyze` 能解析 rubric 因子（否则 propose 步 KeyError）。

**How to apply:** 历史重打分 2026-10-02 下午在后台跑（haiku ≈55 秒/份，260 份≈4 小时），中断就再跑 `uv run python scripts/rubric_rescore.py --lane all`（已有侧车自动跳过）；跑完 `nutmeg rsi loop` 的 corpus_build + `experiments/factor_registry.py propose --all --log` 看逐项 n。新研究缺 `rubric` 会被运行器拒收；改判仍用 `research override`（研究标 `rubric_overridden`）；看逐项一致率 `analytics/rubric/<日>.md`，kappa<0.4 的项先重写；上限只许经 `rsi deploy` 往下调或退役，不许事前加。相关：[[research_stance_contract_2026_09_23]] [[strength_v2_overhaul]] [[t13_factor_registry_and_prep_2026_09_22]] [[positioning_2026_10_01]]


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐判断 rubric r1(2026-10-02；**现役 r3 2026-10-20 全部上限退役，belief＝市场**)·研究层对固定类型化问题表逐项给概率+来源，stance.tilt 由 rubric 派生；读者 B(haiku)两读 κ；逐项 T13 因子+K1；loop 步 rubric_read；RULEBOOK「九」](rubric_judgment_contract_2026_10_02.md) — 答是无来源→强制弃权；事实层无成立项→归零；历史研究只有 260 份(非 1,578)；上限只许往下调
