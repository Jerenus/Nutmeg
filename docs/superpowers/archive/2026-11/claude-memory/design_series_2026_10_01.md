---
name: design_series_2026_10_01
description: 2026-10-01 设计层改造系列（Jun 批准按序）：①停用 OpenClaw GPT 平行判断链 ②判断唯一事实 P0/P1 已落地(schema 47, judgment project, override 即 revision; P2–P4 等一周比对) ③真票 register 入内核账 ④评估换轴 ⑤内核瘦身勘察修正(S2 取消/S1 是专项/四处小删待 Jun) ⑥夜账改 jc-results ⑦月度止损 −3,000(Jun 已定；2026-10-11 改 −6,000) ⑧Dream 10-31 清单
metadata:
  node_type: memory
  type: project
  originSessionId: 6fc2eb44-ae28-4393-9a17-d6cc69fb5bb7
  modified: 2026-10-01T07:29:03.157Z
---

顺序（Jun 2026-10-01「都很重要，按顺序逐条处理」）：1 → 3 → 4 → 2 → 5 → 6 → 7 → 8。证据逐条在 `docs/superpowers/evidence/2026-10-01-design-series.md`。

- **1 ✅** OpenClaw 停用 5 个 GPT 判断任务；只剩 08:10 内核结算 / 12:30 补结算 / 17:15 刷板。**判断只有 Claude 主循环一个**。
- **3 ✅** `betslip register` 把竞彩实票写成内核 Ticket（`ledger_writeback.py`）；`decision-express/close/ticket-confirmation` 退役。真票只认 preview → 500 app → register。
- **4 ✅** 闭环报告主指标 F14/F10/Dream 对照账；研究契约「结构优先、无锚 tilt=null」。
- **2 ✅ P0/P1/P2（2026-10-01）**：schema 47 给 `forecast_revisions` 加 `kind/board_key/judgment_json`；每条 Read 自报 `kind/board_key/code`（有改判账→`kind=override`）；`decision-read` 存整条；`nutmeg judgment project --day|--issue` 投影+比对；`research override` 记账后立刻 refresh → 改判即内核新 revision。**P0 门由 `scripts/judgment_replay.py` 批量比对承担：755 条历史 Read，能进内核的 432 条投影零分歧**（302 条旧 Read 内核无身份，属数据代差）。**P2 已落地**：`research refresh`/`jczq-build-reads` 建完 Read → 交本体 → 用内核投影覆盖 `reads.json`（投影为空→保留文件标 degraded；足彩映射场从文件带过）；手工 `decision-read` 退役。P3（足彩 judgment-v1/legs-base fair 由投影生成）、P4（退役 overrides.jsonl 写路径）待排。勘察修正：`belief-v2.json` 无人读写；足彩 legs-base `fair`＝belief。
- **5 勘察修正 + 小删已做（ff5e8d7）**：我先前「S1 零风险／S2 删表」是错的——discovery/policy 表是 Dream 影子库同一套迁移，删了夜录就坏 → S2 取消；operator_* 78 表挂 5 个 actions 触发器 + `--user-override`/`workflow ingest-*`/Telegram bot 活路径 + 备份/guarded-init 守卫 → 专项日（前置：`--user-override` 入账改只写 adjudications）。Jun 授权后已删 ReplayActions / correct_outcome / record_flag_instance+link_precedent / Claim verify-dispute-retract；表与权限行留着。
- **收尾清点**（evidence §9）：B3a/B4b 事故迁 INCIDENTS；sweep「成功但未登记」只剩 F2/F1c(已修)与 R0(检疫拒收=设计)；`experiments/` 三文件由 10:45 loop 末尾步 `commit_outputs` 自动提交（pathspec + `--no-verify`，b4d002e，Jun 定）；CLV 收盘入库待裁。
- **operator_* 专项（Jun 让我裁）**：2026-10-09 周四，分支 `kernel/operator-retirement`，15:45 结算后合并。**前置片已于 10-01 提前完成（852c7fe）**：`decision-audit-legs --user-override` 只写 Adjudication（subject 期:场号、evidence_rejected、同日幂等），`--ticket-batch-token` 接受但忽略。
- **定位转向后新增（10-01 下午）**：`nutmeg judgment brief`（初判包）、`nutmeg/decision/review.py`（审票 V1/V2/V3，`betslip preview` 否决退出码 1）、`nutmeg account month`（账房）、Dream 评估器 v3（`rule_v3` 行）。P4-lite（signals/verdict/retro 改读投影 override）未做，overrides.jsonl 仍是改判审计源。**同日 16:30 Jun 补正**：足彩初稿不能省——`nutmeg judgment draft --issue`（处方忠实）+ 奖金模型 `scripts/zucai_prize_model.py`（evidence §11）。
- **6 ✅** 夜账校准走 足彩场号→channel-map→match_id→legs-base→jc-results；af-map/API-Football 夜账路径删除；RULEBOOK g-scope「身份脊柱」。
- **7 ✅ Jun 已定 −¥3,000**：`bankroll.py`，preview/register/plan frontier 打印，只报不拦；9 月回测 −4,721。**2026-10-11 Jun 改为 −¥6,000**（当时 10 月净 −2,940、距旧线 ¥60、26137 刚全灭；宪法 §4 记了「线是在逼近时被挪的」；gym `run` 默认止损随常数变，`_test_lose_big` 测试显式传 3000）。
- **8 清单已记**：10-31 裁评估器 v3 / 录制时刻 / 单关缺口 / n≈30。

**Why:** 09-20 以来真票全走 500 app；GPT 平行链与主循环互不为输入；判断住在 5–6 份文件里靠 refresh 互相重建；夜账每晚报无映射；没有账户级止损。
**How to apply:** 早上验收：`nutmeg judgment project --day <今天>` 应有投影（10:00 研究链后）；出票前 `betslip preview` 看刹车行；改判只用 `research override`；内核删表前先看 evidence §5 的触发器/活路径清单。相关：[[jczq_0928_retro]] [[nutmeg_launchd_state]] [[zucai_26133_retro]]

- ⚠️2026-10-03 审计更正：上面「discovery/policy 表…删了夜录就坏」部分错误，见 [[overdesign-audit-2026-10-03]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐设计系列(2026-10-01 Jun 批准按序 1→3→4→2→5→6→7→8)](design_series_2026_10_01.md) — ①GPT 平行链停用 ②判断唯一事实 P0/P1 落地(schema 47·`judgment project`·override 即 revision·10-08 前每天比对零分歧才做 P2) ③真票 register 入内核 ④主指标 F14/Dream/F10 ⑥夜账改 jc-results 身份链 ⑦月度止损 −3,000→10-11 改 −6,000→**10-18 越线 ¥165 后改 −8,000**；⑤内核瘦身勘察修正：discovery/policy 表是 Dream 影子库同一套迁移不能删、operator_* 删表是专项日、四处小删待 Jun；⑧Dream 口径 10-31 裁
