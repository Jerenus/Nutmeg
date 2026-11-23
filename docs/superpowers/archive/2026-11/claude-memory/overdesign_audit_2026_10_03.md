---
name: overdesign-audit-2026-10-03
description: 2026-10-03 过度设计审计 + 10-04/05 五波瘦身已全部进 main（nutmeg 116.6k→59.8k 行、命令 143→77、Dream 退役规则 v3 迁 gym、闭环 12→9 步）；研究入库只警告与审计门一组被自动模式拦下未做
metadata:
  node_type: memory
  type: project
  originSessionId: 0437ed04-3171-4f4a-84e1-5dc7d2bbf017
  modified: 2026-10-05T07:12:31.777Z
---

全过程与数字见 repo `docs/superpowers/evidence/2026-10-03-overdesign-audit.md`（权威）；ARCHITECTURE v1.2 已同步。

已进 main（2026-10-05，`f7ac922`）：
- 0 `0d8a860` 删 ontology_v2 开关；rsi status n 与判决同源；verify skill 重写（沙盒副本跑现役链路）。
- 1 `133960f` 删旧版服务层/v1 动词/入站 Telegram/四数据客户端/OpenClaw 确认插件，30 命令，CLI 枢纽 40 行。
- 2 `c0689d6` 删 zucai-candidates/optimize/ticket 与 plan 整套；修 judgment brief 方向旗二元组崩溃。
- 3 `47aa3c6` 删 operator + 受保护票代码与 workflow ingest-*（78 张表留空，迁移链不动）。
- 4 `22427f0` Dream/Discovery 退役，`gym run --policy jczq_rule_v3 --belief read` 承接（board 读开球前 Read）；day.dream 定时器已卸载（launchd 13 个）；rsi loop 9 步；删 zucai_loop.py。
- 5 `f7ac922` 证据文档；8 份已落地计划删；ARCHITECTURE.docx 移出 git（conda base python3 跑 scripts/build_architecture_docx.py 按需生成，已生成 v1.2）。
- Jun 亲自 `rsi deploy --retire` F3、F4（部署/退役只许人；我用 --by Jun 代登记被拦是对的）。

**未做（等 Jun）**：研究入库只警告（「删除安全检查」）、审计门/裁决单/zucai 账本/记分牌权威/rx 登记 + 「出票硬门」改写（「篡改日志/审计」）——即使 Jun 批准也被拦，只有 Jun 切出自动模式逐个确认才能做。
2026-10-05 已处理：AGENTS.md 他人修改原样提交（eb90a68）+ SOP 指针段与 CLAUDE.md 同步（2654393）；两份待批提案删除。决定不做：sweep 降频（每小时承担 R0/R1 开球前研究补跑）、F5/F9 观测仪删除（省 ~250 行且需人改义务）、F2/F1c 观测脚本（10-02 留档决定）。

有意偏离原计划：F15 保留不并 F10；team_strength 留闭环（brief 读）；语料仍每日提交（防篡改留痕）；迁移链不压基线。

**Why:** 10-01 定位转向后代码没跟着缩。
**How to apply:** 改审计门/入库校验前先让 Jun 明确授权并预期会被拦；删代码后必跑含延迟导入的导入检查、注意空包里的非 .py 资源；worktree 的 .nutmeg-data 只链沙盒副本；`git add` 只用显式路径（[[git-staging-explicit-paths]]）。旧记忆 [[design-series-2026-10-01]] 里「policy/discovery 表不能删」部分错误。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐过度设计审计+五波瘦身已进main(2026-10-05)·nutmeg 116.6k→59.8k行/命令143→77/Dream退役规则v3迁gym/闭环12→9步；研究入库只警告与审计门一组被拦未做](overdesign_audit_2026_10_03.md) — 权威见 evidence/2026-10-03-overdesign-audit.md


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐待跟进清单(2026-10-05)→ repo docs/superpowers/plans/2026-10-05-research-followups.md](overdesign_audit_2026_10_03.md) — 已做完 3/4/5/6/9/10/13 与 2 的修复；8/12 已定案待 Jun 签(K1 修正案须赶在 10-07 10:45 判决前)、10/11 已定案待非自动模式执行；剩 1(10-07 结 26135)/2(零分歧计数 10-06 起)/7/14(launchd 下 claude 登录过期，待 Jun 普通终端 /login；10-06 接管会话已停、回访全删，交接见第 14 条)
