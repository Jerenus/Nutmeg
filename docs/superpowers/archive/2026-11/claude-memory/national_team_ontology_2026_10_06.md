---
name: national-team-ontology-2026-10-06
description: 国家队本体 2026-10-06 已建（欧国联/国际赛两赛事 + 57 队 322 条画像）；team_id 规则、笔记 key 词典、2026-11 窗口前要刷新
metadata:
  node_type: memory
  type: project
  originSessionId: ef2c3c11-ec0c-428f-bd20-840c860edc4c
  modified: 2026-10-06T07:15:28.711Z
---

2026-10-06 应 Jun 要求建成，起因是 10-05/06 每份深研都以「画像为空」开头。提交 `f2e5d19`、`2065425`，档案 `docs/research/2026-10-06-national-teams-ontology.md`，已登记 INDEX。

- 赛事实体：`uefa-nations-league`（欧国联，2026-27）、`intl-friendlies`（竞彩「国际赛」＋足彩「友谊赛」）。
- **team_id ＝ slugify(API-Football 英文名)**，与 `jczq_national_team_aliases.json` 解析结果一致，例如 `england`、`bosnia-herzegovina`、`türkiye`（重音保留）、`czech-republic`、`usa`。不要另起 `nat-` 前缀。
- 笔记只用 6 个固定 key：`coach_2026_10`、`competition_2026_27`、`form_2026_10_window`、`squad_core_2026_10`、`availability_2026_10_window`、`style_2026_10`。全部只取自窗口内深研原文，`evidence` 写研究文件路径加原文引用的媒体。`*_window` 两个 key 过窗即失效。
- 匈牙利、奥地利、爱尔兰、马尔代夫的研究里没写主帅，暂缺这一条（没有拿记忆补）。
- 覆盖：9-20 至 10-06 竞彩国家队比赛 88/88 场赛事、176/176 支球队都解析到带画像的实体，前提卡已能带出这些笔记。
- **How to apply:** 下一个国际窗口（2026-11）开窗前刷新：新开 `*_2026_11` key，旧档案标 `superseded`。增量写入走 `decision-profile --add-note`，再 `decision-entities-sync --write-seed`。批量建档做法：从 sporttery `leagueAbbName` 和 issue.json 列出队名，每队取近 4 份研究里自己那一侧的原文，交子代理只做提炼，校验后写入种子，再 sync。见 [[entity-layer-ops-2026-08-05]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐国家队本体(2026-10-06)·欧国联/国际赛+57队322条画像·team_id=slugify(API-Football名)·2026-11窗口前刷新](national_team_ontology_2026_10_06.md) — 板面 176/176 解析；*_window 笔记过窗失效；塔吉克/马尔代夫已补别名表
