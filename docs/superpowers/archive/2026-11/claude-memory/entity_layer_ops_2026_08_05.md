---
name: entity-layer-ops-2026-08-05
description: "2026-08-05 实体层从\"只读的死数据\"改成可运维管道(sync/profile/alias-audit),荷甲葡超本体已就位;别名未命中=静默丢欧赔锚是历史最贵的隐性 bug"
metadata: 
  node_type: memory
  type: project
  originSessionId: ab17add4-3135-4a49-9779-e539d7603f0a
  modified: 2026-08-05T15:16:27.005Z
---

2026-08-05 为荷甲/葡超新赛季（8/07 首轮）补实体层，做之前发现三个静默缺口并全部修掉：

1. **`seed_entities_if_empty` 在非空 store 上恒 no-op** → 新增联赛永远进不去。改成
   `sync_entities`（幂等 upsert + 笔记按 key 合并），CLI `decision-entities-sync`，
   `--write-seed` 反向回灌消漂移（store 曾单向领先：bra-serie-a 只在 store）。
2. **`profile_notes` 整整一个月零消费者**（只有 dataclass 定义和测试引用它）。现在
   `profiles_for_board` 注入 `scheduler-context.json`，另有 `decision-profile` 读写命令
   （`--add-note` 强制 evidence）。
3. **别名未命中 = 该场丢国际欧赔 fair 锚、prior 静默退化成体彩去水**。⭐规模远超预期：
   `decision-alias-audit --history` 首跑显示历史 **1099 场里只有 45.9% 拿到欧赔锚**，
   瑞超 104 / 挪超 91 / 韩职 69 / 芬超 61 / 日职 35 场 **100% 丢锚**；对应
   **526 条结算里只有 21 条(4%)有 CLV**（closing 端「欧赔缺就不落」）——
   即双轴检验里的「CLV 快信息轴」在过去几个月基本是空的（Brier 慢真相轴不受影响）。
   补完别名后覆盖率 **45.9% → 94.4%**；余下缺口为解放者杯 32 场、沙职 7 场等长尾。
   2026-08-04 整板 7 场全丢锚、`bold_odds.json` 根本没生成，没有任何告警。新增 `decision-alias-audit`
   （已内嵌 decision-am）。同类隐性失败：`uefa-qualifiers` 的 name_zh 是"欧战资格赛"、
   板面写"欧冠"，7/29 复盘落的画像从未挂到任何一场——League 因此新增 `aliases` 字段。

**判读可直接用的联赛基线**（API-Football 2022-24 全场次算得，非嘴算）：荷甲 n=957
场均 3.10 球 / 大2.5 59.6% / 净胜≥2 44.9% / 恰净胜1 30.6%；葡超 n=923 场均 2.65 /
大2.5 50.9% / 净胜≥2 35.9% / **恰净胜1 41.4%**。→ 打穿共振条件②在荷甲天然易达、
葡超天然难达；**葡超整数让一球盘的"让平"档特别肥**（呼应
[[jczq_hhad_3way_vs_asian_handicap]]）。

**API-Football 免费档边界**（决定了能自动化什么）：100 req/day、`/teams`+`/fixtures`
按 league+season 限 2022-2024、`/fixtures?date=` 只开 today±1、`/teams?search=` 不限。
→ 当季 standings/球队统计拿不到，联赛基线只能用历史赛季，当季结构靠 web 研究。

相关：[[decision_ontology_design]]、[[jczq_verdict_table_sop]]、
[[jczq_7_29_decided_leader_trap_retro]]（约束 o 夹心分级）。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐实体层运维化 + 别名覆盖 45.9%→94.4%](entity_layer_ops_2026_08_05.md) — sync/profile/alias-audit 三命令；未命中=丢国际锚 prior 静默退化
