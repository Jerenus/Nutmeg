---
name: decision_samples_v1_2026_10_19
description: "决策树样本表 decision-samples-v1 已建(2026-10-19 Jun 要求「历史数据修复」)·2,083 行 05-18→10-18 从当时落盘文件拼回·不含事后补研·结构字段硬下限 09-10/09-20/09-26/10-05·翻车面标签从未编码(q2_route 代理)·决策表列联合扫描 n=208→331 后两个候选信号(系统大下拨反向/even 判定)在早窗口反号被撤回"
metadata:
  node_type: memory
  type: project
  originSessionId: 11db56de-efbd-4761-b1c0-0eca1b5d81db
  modified: 2026-10-19T01:38:13.823Z
---

**事实（2026-10-19）**：Jun 问「RSI 会不会做组合分析 / 市场-系统差异、锚方、洞点、标签组合有没有导向性 / 要不要加列」→ 首次联合扫描（`docs/superpowers/evidence/2026-10-19-decision-table-factor-scan.md` + `2026-10-19-factor-scan.py`）：n=208（10-05+）时 系统下拨 ≥5pp 热门实开 +18.5 ±9.6、verdict=even −21 ±7.7 像信号；扩到 09-19+ n=331 与 corpus-v2 早窗口后 **两者都反号**（下拨 ≤09-25 n=14 −22；even 09-26..10-04 n=8 +11）→ F20/F21 不登记。扩样后仍稳的只有已登记方向：热门低估 F10、洞在弱方的热门更常开 F18（n 42→50+33）、anchor_integrity=fail 已价内（三窗口都 +5）。

Jun 随后要求「历史数据修复还原当时信息作决策树样本」→ 建 `experiments/decision_samples_build.py` → `experiments/decision-samples-v1.jsonl`（2,083 行，竞彩 1,975 / 足彩 336 / 合并 228）+ `.coverage.md` + `docs/superpowers/evidence/2026-10-19-decision-samples-v1.md`。每行：身份 / 赛果 / 三种价格（titan 开终盘·15 家读判时·体彩 HAD）/ belief（reads → 足彩 legs-base → corpus-v2 兜底，1,638 行）/ research 结构块（489，前瞻 405；洞 v1 165 + v2 324 折算成 fav/dog）/ κ / 国际盘位移 / PM / 损耗 / 改判数 / derived。**硬下限**：anchor_integrity 09-10、洞 v2 09-20、verdict 09-26、rubric 10-05；翻车面标签在 `strength_balance.underdog_path`（09-26 起 375/375 份都有；我起初读顶层误报「从未编码」，已更正），原字段 285 行 + 旧研究 `q2_route` 代理 123 行。五大联赛第一轮（08-15）只有价格+belief+赛果。

**下午补全**：首版漏 corpus-v2 586 行（26091–26120 早期足彩 + 内核 lane），构建器加四把钥匙去重后补齐 → 2,478 场 / 有赛果 2,026（corpus 原有≈1,530 + 新拼 496）/ 前瞻研究 403 / 标签原字段 277；基线结论不变。

**基线（同日跑）**：前瞻 n=396 上手写 CART CV AUC 0.61–0.64 < 市场 0.694；残差检验（市场 logit 重校准 + 单特征 LR，5×5 CV）22 个研究/损耗/PM 特征**无一降低对数损失**，只有重校准本身（F10 热门低估）有用。脚本 `experiments/decision_tree_baseline.py`；n 翻倍（6–8 周）后重跑。

**Why**：事后给历史比赛补研究＝看过赛果再写（宪法/RUNBOOK：历史回放永不增加前瞻样本、研究原件只读），所以「修复」只能是拼回当时落盘的东西并带 provenance。
**How to apply**：决策树只学 `research.prospective=True` 行；洞用 `derived.hole_rel`；belief 偏离先按 `belief.src` 分层（两条管道同窗口 23 vs 7 不一致未解）；每周重跑构建器；Jun 10-19 定 `underdog_path.{side,strength}` 必填 → `research_intake._check_underdog_path` WARN 不拒收 + 分析员定义写明；标签进残差检验同样无增量。已提交 main 4049ea96（intake 必填校验 + 样本表 + 基线 + 证据）与 fee4930c（补齐 corpus 漏行 + 去重）。关联 [[zucai_26145_retro]] [[kappa_vs_outcome_2026_10_18]] [[zucai_upset_label_check_2026_10_11]] [[rubric_judgment_contract_2026_10_02]]。

**补注 2026-10-25（Jun 问「403 行是什么、要不要迭代」）**：表 10-19 建、窗口到 10-18 后一周没重跑；10-25 09:5x 按原脚本 `uv run python experiments/decision_samples_build.py --to 2026-10-24` 重建（0.9 秒，确定性，未 commit）：2,478→2,574 行，前瞻研究且有赛果 403→464（新增 61 行＝10-19～10-24 竞彩 + 26146–26149 足彩，26149 赛果来自 jc-results 媒体口径），待结 40 行。**分档后结构差异全进噪声，只有 b 档 57–64 热门溢出一格区间不含市场：旧表 +18（n=65）→ 新表 +14（n=78），新增一周那 13 行是 −7**——一周能挪 4 个点，这就是 F10 热门带要攒到 150 的原因，不提前读。「一致性」列（实力 vs 状态 同向/打架/中性）未编码，Jun 的结构问题缺这一维；提案：research schema 加 `consistency` 字段 + 每周一重跑进 ops 周报（待 Jun 签）。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐决策树样本表 decision-samples-v1 已建(2026-10-19)·2,478 场(有赛果 2,026，前瞻研究 403) 05-18→10-18 从当时落盘文件拼回+provenance·结构字段硬下限 anchor 09-10/洞 v2 09-20/verdict 09-26/rubric 10-05·翻车面标签在 strength_balance.underdog_path(09-26 起，曾误读顶层报「未编码」已更正；10-19 定必填，入库 WARN)·决策表列联合扫描 n=331：候选「系统大下拨反向」「even 判定」早窗口反号已撤回，稳的只有 F10/F18/锚方 fail 已价内](decision_samples_v1_2026_10_19.md) — `experiments/decision_samples_build.py` 每周重跑；只学 prospective=True 行；belief 两管道同窗口 23 vs 7 不一致未解；已提交 4049ea96 + fee4930c
