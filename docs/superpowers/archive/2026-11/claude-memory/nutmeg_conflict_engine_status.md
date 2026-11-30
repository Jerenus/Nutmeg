---
name: nutmeg-conflict-engine-status
description: 冲突引擎已建成、校准、§5 验收 PASS；数据源 = 500.com 无配额欧赔；胜平负聚焦、OBSERVE 阶段
metadata: 
  node_type: memory
  type: project
  originSessionId: ba6d944f-5778-4019-88d6-49745c9eb97a
---

2026-05-17 大改造完成状态。整合改造 4 期完成（spec `2026-05-17-nutmeg-consolidation-design.md`）：项目收敛为聚焦的体彩投注助手，非投注模块归档删除，`cli.py` 拆 `cli/` 包。

**冲突引擎 = `ValueBoardService`**：Dixon-Coles 校准模型概率 vs 独立市场公允概率 → edge → 串关候选。接入 `jczq-daily-brief`（「赔率冲突点」节）。

**数据源 = 500.com（默认通路）**：`nutmeg/data/fcom500.py` 的 `Fcom500OddsProvider`/`Fcom500ValueBridge` 抓 500.com 静态页（gb2312），按**竞彩编号**直接对齐 —— 无 API 配额、赔率侧 ~100% 覆盖、不需别名表对齐 odds。`build_jczq_value_bridge(use_fcom500=True)` 是 brief 默认；API-Football 降为 fallback。
- **只胜平负**：500.com 实测只有 match_winner 欧赔是干净的独立信号（总进球只有体彩派生赔率、比分 JS 渲染抓不到、让球是 2-way 亚盘不匹配）。冲突引擎因此**胜平负聚焦**。
- **模型侧别名**：`build_model_identity` 用 `jczq_team_aliases.json` 把中文队名译英文喂 soccerdata。`60d319a` 已把 5 大联赛(英超/西甲/意甲各 20、法甲/德甲各 18)补成 **2025-26 全队覆盖** —— 含体彩缩写 KEY + understat 标准英文 VALUE,30 队实测全部 soccerdata 可解析。故 5 大联赛的场次全部能出冲突;非 5 大联赛(日职/韩职/荷甲/德乙/美职等)仍无模型身份 —— 那是冲突引擎的设计范围之外。
- 模型 snapshot API-Football 不可用时优雅降级 soccerdata-only（`5a010ef`）→ 整链路无 API 配额依赖。
- **finalize 直出结构化方案**：`jczq-debate-finalize` 现经 `jczq_final_plan_builder.py` 产出 PDF-ready 的结构化 `final-plan.json`(混合式:人写 `debate/final-plan-input.json` 票面骨架 → 机器补全腿细节/赔率/集中度审计;无骨架则退回 thin stub 不崩)。提交 `e251e5a`。

**模型校准（spec/plan `2026-05-17-dixon-coles-model-calibration*`）**：根因是预期进球失真 —— ① 实力只用近 5 场（状态噪声）② `expected_goals_from_snapshot` 无主场优势项。Stage 1 修复：窗口 5→38（`_STRENGTH_WINDOW_MATCHES`）+ 主场项 `_HOME_ADVANTAGE=1.18`。**§5 数值验收 PASS**（2026-05-17 经 500.com 无配额通路实测）：方向一致率 15/15、模型 P(主胜) vs 市场相关系数 0.73、strong edge 收敛 4/15（校准前是 13/14 场 fade 热门）。Stage 2（联赛归一强度比模型）不触发。

**How to apply**：冲突引擎现处 **OBSERVE 阶段** —— 模型已校准验证（不失真），但引擎无实绩 ROI 记录,故每日方案小注/纸面起步,注金阶梯按累积 ROI 实测放量。新路径**只用 3 条规则**（Rule O + 集中度上限 + 注金阶梯），不堆 R1-R28 跑步机式约束 —— edge 来自"模型 vs 独立市场",不来自加规则。旧 Poisson generator + R1-R28 仅作小联赛 fallback。

关联 [[jczq_generator_flaws]]、[[jczq_daily_brief_script]]、[[jczq_daily_decision_sop]]。
