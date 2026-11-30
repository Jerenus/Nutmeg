---
name: ontology-tie-flow-rule-proposal-2026-08-12
description: ⭐本体第二次修订提案已写(未采纳):补Tie系列赛对象+身份解析前置(须赶Package 5 cutover前)+画像时效regime+TeamIntegrity快照+Rule生命周期;明确不建Player;检验标准=会不会改变Read或Ticket
metadata: 
  node_type: memory
  type: project
  originSessionId: 796b75eb-bbbc-444f-8f6c-0b5a047bea31
  modified: 2026-08-12T05:46:11.495Z
---

2026-08-12 落盘 `docs/superpowers/specs/2026-08-12-ontology-tie-flow-rule-layer-proposal.md`
（状态：**提案，未采纳**，需用户裁决）。缘起：用户问"League/Team/Match 三级本体是否合理、
要不要调整"，结合 26101-26103 实战复盘作答——**骨架对（存量侧），缺的恰是流量侧与中间海拔**。

五条提案（按 Tier）：
- **Tier 1（须赶 Ontology Kernel v2 Package 5 cutover 前，schema 最后窗口）**：
  ① **Tie 系列赛对象**——两回合总分状态是本周预测力最强变量（7/7 分型：持平 2/2 开 90'平、
  1球差 5/5 分胜负）却无家可归，14 个 agent 重复考证赛制；
  ② **身份解析前置**——match_id 改由 team_id 生成 + UTC 开球日，消灭
  `日尔曼-维拉` vs `巴黎圣曼-维拉` 式 canonical 分裂，别名表升级为解析器。
- **Tier 2**：⑤ **Rule 对象**（判决表条款 + 预登记证伪的生命周期，reconcile 自动核验
  falsifier 更新 n_for/n_against——补学习平面闭环）。
- **Tier 3（JSONL 可先长）**：③ 画像 note 加 as_of/valid_regime/review_after
  （8/07 日职揭幕教训制度化）；④ **TeamIntegrity 快照**（锚方结构完整度判定持久化,
  本菲卡中轴卖空被重复考证 4 次的解药——本体存结论,agent 采原料）。

**明确不做**：Player/Appearance（维持 7/07 判断:过早,价值半衰期以天计）、Team 画像加厚、
判断进画像。**检验标准：任何新对象入本体前问——它会改变某条 Read 或某张 Ticket 吗？**

**同日追加**：L3 升级路线图落盘 `docs/superpowers/plans/2026-08-12-l3-asymmetric-autonomy-roadmap.md`
（Roadmap 级,待用户定优先级）。五个 Package：A 学习闭环(falsifier 自动核验/CLV 开球感知捕获/
官方赛果奖金自动回填)、B 本体 Tier1(⚠️卡 Package 5 cutover 前)、C 数据平面自愈(别名自愈提案器/
League onboarding/WAF 重试/心跳统一)、D 确定性算术收敛(zucai-ticket CLI/ledger CLI/**AET口径守卫**)、
E 定时链分级复启(E1 prep→E2 am→E3 close-settle,判读永不进调度)。
⭐建议启动序:D3+A3(8/14 结算即用)→E1(已建成只差通电)→B(赶cutover窗口)。
⚠️结算链核查:_zucai_outcomes 读人工 outcomes.json 现状安全,但 API-Football `goals` 含加时
(博德 90'=2-2/goals=3-2),未来自动化必须取 score.fulltime——已进 D3。

关联 [[ontology_kernel_v2_rebuild_progress]]、[[decision_ontology_design]]、
[[zucai_26103_night1_retro]]、[[entity_layer_ops_2026_08_05]]。

**⭐同日第二批落地(用户"继续完成本轮所有改造")**:A1(rules_registry:falsifier 机器核验,
check 是**封闭谓词词典** outcome_eq/outcome_count/margin——判断进不来是刻意设计;26103 五条
预登记已录入 `.nutmeg-data/jczq/decision/rules.jsonl`,`nutmeg decision-rules --verify-issue 26103`
8/14 开奖后一键核验) + C1(`decision-alias-propose`:**对手推断法**——一边已解析就用 API 当日
fixtures 里它的对手当候选,确定性零LLM;双缺场如实报"需人工/agent 补位") + C2 手动闭账
(解放者杯/欧超杯 League 实体入 seed,audit 全绿,画像注记含"客场进球 2022 已废/欧超杯 90'平
直接点球"等本轮实证) + D1(`zucai-ticket`:26103 实票逐位对账 432注/9.03%/¥9,563) +
D2(`zucai-ledger --add/list`)。**本轮总计:1011 测试全过,lint 干净。**
剩余:B1/B2(需单独实现计划,卡 cutover 窗口)、A2、C3/C4、E2/E3(需 C3/C4 先行+观察期)。
