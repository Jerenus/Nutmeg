---
name: operator-workbench-rebuild-merged
description: 2026-09-10 双泳道操作台重构（包1-13）已并入 main；生产仍 legacy_read_only，四道行权门未过
metadata: 
  node_type: memory
  type: project
  originSessionId: 3f53e043-768f-4ad4-9680-29bf364f1f1d
  modified: 2026-09-10T11:51:52.773Z
---

2026-09-10：`docs/superpowers/plans/2026-09-04-dual-lane-operator-workbench-rebuild.md`
的包 1-13 全部并入 `main`（merge commit `cec2ea1`）。门：ruff 干净、2,413 passed / 0 failed
（decision+ontology+product+analytics+migration+scoreboard）、openclaw/telegram 65 passed、
node --test 7/7、插件校验通过。

**包 13 是重构期外新增的**：判断层原本不存 `anchor_integrity` 与被排面先例，候选审计因此拿
`unknown`/空造 Leg —— C5（锚方 FAIL 还裸单，ERROR）、C7、C13 在应用里是死码，C14 则在任何
被排面 >20% 的候选上永远亮 WARN 且无合法出口。schema 28 两张只增子表把两项事实接回判断层，
判读表单强制填（无默认值）。设计依据见该 spec §19，实现清单见 plan Package 13。
关联 [[jczq_8_08_anchor_integrity_and_crash_scan]]、[[legs_audit_gate_2026_08_11]]。

**当前状态**：生产本体 schema 28（备份 `.nutmeg-data/archive/ontology-v28-20260910-172900.db`，
sha256 `f398234e…2122`）；`operator_surface_mode` 仍是默认 `legacy_read_only`、
`operator_accepted_commit` 为空。生产库里 operator v2 对象全为 0 —— 官方赛程导入器从未对生产跑过，
所以 `/operator-next` 的 Today 显示"赛程待恢复 / 处理方：外部采集"，这是真实状态不是故障。

**下一步的顺序**：① 由采集泳道对生产跑官方赛程导入，Today 才会有真任务；② Jun 亲自走一遍
`docs/application-operator-manual.md` 验收；③ 之后才轮到四道行权门（root 激活 / scoreboard
cutover / soak / ReleaseApproval），这四道我永远不碰。
