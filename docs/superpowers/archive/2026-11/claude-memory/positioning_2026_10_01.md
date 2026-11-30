---
name: positioning_2026_10_01
description: ⭐⭐2026-10-01 Jun 同意的项目定位：机器不再是最终决策者（403 天回放无边）；机器＝风控官（V1/V2 否决）+ 账房 + 实验员，人＝下注者；每日流程 初判与解读（竞彩不出票；足彩初稿必出，Jun 同日补正）→ Jun 出/改方案 → 机器审票 → 讨论定案 → 登记
metadata:
  node_type: memory
  type: feedback
  originSessionId: 6fc2eb44-ae28-4393-9a17-d6cc69fb5bb7
  modified: 2026-10-01T07:28:50.401Z
---

**定位（Jun 2026-10-01「同意这个定位」）**：belief≈市场、帽内 max-P 403 天 −20%、没有任何策略族 ROI 为正且 CI 不含 0 → 机器不再出票、不再是最终决策者。机器＝**风控官**（否决已知坏结构）+ **账房**（诚实账本：月净 vs 空仓、Brier vs 市场、F14 结构命中、证伪数）+ **实验员**（预登记实验、小额探索预算）；人＝下注者。目标函数：少亏多少 + 证伪了几条。

**每日流程（Jun 定）**：机器出**初判与解读**（signals/verdict/brief，每场 belief vs 市场、表态面、旗；竞彩不出票）+ **足彩初稿**（Jun 同日补正「传统足彩的初稿还是需要出的，这个不能省略」：`nutmeg judgment draft --issue`，处方忠实＝处方面集合装进帽、只丢场不降档、附刹车档与 max-P 对照、初稿自己过审票）→ Jun 出/改当日方案 → 机器**审票**（`betslip preview`：⛔V1 期望回报率<0.5、⛔V2 与已购票共享裸单、⚠️V3 倍投/重注；有 ⛔ 退出码 1，改票后再审）→ 讨论 → 成立最终出票方案 → `betslip register`。否决是"改票后再审"，人坚持可登记（登记是事实）。

**命令对应**：初判包 `nutmeg judgment brief --day <日>|--issue <期> [--write]`（`--issue` 同时附初稿）；足彩初稿 `nutmeg judgment draft --issue <期> [--cap 400]`；审票 `nutmeg betslip preview …`（⛔ 退出码 1）；登记 `betslip register`；账房 `nutmeg account month [--month]`；行权 `decision-audit-legs --user-override`（只写 Adjudication，无需 token）；Dream v3 规则行 `rule_v3`（期望回报率 <0.5 否决，<1 空仓）。

**唯一作战面板（2026-10-01 晚）**：`daily/<日>/brief.md`（`/today` 读 `session.md`）——账房一行 + 竞彩初判包/已登记票审票行 + 足彩在售期初判/机器初稿/已登记票审票行；`current_issue` 只认截止在未来的期（假期曾连续三天把已开奖的 26134 当在售期）；判决页同步带初稿表与 ⛔ 标；任务栏 B5＝初判+初稿、B5b＝审初稿。

**2026-10-02 晚补**：足彩 legs-base 由并集池刷新自动建（不覆盖手工版），初稿不再依赖手跑 B4；截止播报只提醒未登记实票（足彩停售前 / 竞彩预审后）。结构总图 `docs/ARCHITECTURE.md`。

**探索预算**：≤¥30/日、只给预登记实验（G1 等）、`--note "EXP:<号>"`；策略样本外过线前机器不得用主账出票。工程进入维护模式：每日链为攒前瞻样本而跑。

**Why:** 5 个月 + 403 天回放的证据（evidence/2026-10-01-replay-gym.md、history-expansion.md）；RSI 模式是对的认识论，错的是把它当盈利机器。
**How to apply:** 竞彩"今天怎么打"→ 给初判包，不给票；足彩 → 初判包 + 初稿（不能省）；收到 Jun 方案 → 逐票 preview 审；不要替人决定下注，只否决 V1/V2。足彩 V1 用奖金模型（市场口径×判断溢价；b≈1 ⇒ 形状不改 EV，钱只押判断≠市场的面），不用全局中位数——它把热板票高估十倍。相关：[[replay_gym_2026_10_01]] [[design_series_2026_10_01]] [[feedback_no_pandering_independent_analysis]]


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐⭐项目定位(2026-10-01 Jun 同意)·机器不再是最终决策者：风控官(V1/V2 否决)+账房+实验员，人＝下注者；每日 初判与解读(竞彩不出票；**足彩初稿必出** `judgment draft`)→Jun 出/改方案→机器审票(betslip preview)→讨论定案→登记](positioning_2026_10_01.md) — 403 天回放无边；足彩 V1 用奖金模型(市场口径×判断溢价，b≈1 形状不改 EV)；探索预算 ≤¥30/日只给预登记实验；**凡与之冲突的「机器构票/出票」旧条目以本条为准**
