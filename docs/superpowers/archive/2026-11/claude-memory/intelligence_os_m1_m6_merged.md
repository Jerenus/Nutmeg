---
name: intelligence-os-m1-m6-merged
description: 2026-08-25 Intelligence OS M1-M6 全部并入 main；真实发布仍 BLOCKED，四个用户门待批
metadata: 
  node_type: memory
  type: project
  originSessionId: 6f9af872-a8e1-466a-942a-3f782f6de134
  modified: 2026-08-27T15:36:26.789Z
---

2026-08-25：Nutmeg Intelligence OS M1–M6（feature/nutmeg-intelligence-os-m1，79 提交约 4 万行）合并进 main（merge 1a3eadf）。产品层 = `nutmeg/product`（契约/查询/动作网关/readiness）+ `nutmeg app`（FastAPI+SSR，<IP>）+ 九个工作区模板；本体扩至 schema 14（workflow/tickets/scoreboard/reliability 四组新表）。生产本体库仍是 schema 9，首次对生产跑 v2 命令会自动迁移 9→14（已在副本演练，0 问题）。

两轮独立评审全部闭环：第一轮 5 个修复（933c5ab..33e5753），第二轮 3 个 Important（幂等键毒化 676d3e8、CLI 未来时刻/退出码 a41caa8、generic 证据校验过松 9e7aa77），证据在 `docs/superpowers/evidence/m6/README.md`。

**仍待用户批准的四个治理门（工程侧全部就绪）**：
1. launchd 三调度恢复（cutover runbook 步骤 5，按 [[l3-asymmetric-autonomy]] 评分）；
2. 真实 14 天双泳道 soak（`nutmeg reliability record --kind soak_run` 逐日录入，jczq+zucai 各需 14 个不同日）；
3. 记分牌权威切换（[[memory-ontology-sop-redesign]] 的 M5 门控迁移，scoreboard.json → 本体投影）；
4. ReleaseApproval（六门全绿后 Jun 本人 `reliability approve-release`）。

测试环境注意：生产 `.env` 带 `NUTMEG_ONTOLOGY_V2=1`，tests/decision/conftest.py 的 autouse fixture 显式钉 =0（e5bee55）——新增 decision CLI 测试不要依赖环境 flag。

**2026-08-27 脊柱工程落地（feat/rx-objectification 分支，待合并）**：生产库已迁 **schema 15**（prediction subject 化，match_id 可空+subject_type/subject_id；备份 `ontology-pre-v15-20260827.db`）；新 CLI `nutmeg workflow register-rx / grade-prediction`（rx 散文→typed 对象，已决/未决分拣，幂等验证过）。26111 已回填：P1-P5 五预测（P1=refuted/miss、P2=confirmed/hit）+6 已决 ADJ。**门 3 的影子期已开跑**：首条治理观察（o 条降级，证据挂 P1 prediction 对象）+首次 shadow review `sbr-2724a9dc…`（succeeded：1 formal_manual + 17 unexplained=soak 清偿清单）。已知缺口：decision-calibrate 自我过期（[[zucai-26111-process-and-backlog]] 待办 9，绕行=CalibrateService.build 直调）。
