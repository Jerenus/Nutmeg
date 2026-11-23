---
name: aoci-evaluation-2026-10-08
description: AOCI-CODE 适配评估（先改造后索引）+ 第二轮瘦身已执行并进 main（2026-10-08，f02897aa）；剩余待决项
metadata:
  node_type: memory
  type: project
  originSessionId: 2c481972-2825-4cbb-ae6b-0e3b48546507
  modified: 2026-10-08T03:47:15.186Z
---

**AOCI（aoci-spec/aoci-code）结论：先改造，稳定后在 worktree 里作预登记实验试点，不直接接入主仓。**
Why：条目绑定文件 SHA，首次 scan 后 Scope 就固定，删文件或并文件会产生 Orphan，还要修 R 关系；先索引会把死代码写成「契约」。
数据库卷不支持 SQLite；`init` 一定会往 AGENTS.md（OpenClaw 契约）写约 13KB 托管块；体量约为 1,800 + 110 × 条目数 token / 新会话。
headless `claude -p` 用 cwd=neutral，不受项目 .mcp.json 影响。试点要先定成败标准：tests 设为 observe，docs/superpowers 设为 exclude。

**第二轮瘦身（Jun 授权 ABC + D，同日执行完并快进进 main）**
- 结果：`nutmeg/` 61,871→50,629 行 / 256 模块；测试 1,708→1,438；研究系统提示词 −28%；RULEBOOK §1–7 移入 `RULEBOOK-archive.md`。
  证据见 `docs/superpowers/evidence/2026-10-08-slim-round-2.md`；ARCHITECTURE v1.4。
- 现在的「只许一处」：赛果 `decision/match_results.py`（内核结算也读 jc-results，未封存日回落 okooo）、每场行 `board_rows.py`、
  面标签 `faces.py`、去水 `data/prices.py`、抓取 `data/http.py`、JSON 读取 `files.py`、北京时间 `bj_time.py`、channel-map `zucai_night.load_channel_map`。
- 通知改为 `nutmeg/notifications/notify.py` + `.nutmeg-data/notifications/ledger.jsonl`，按 kind+key+fingerprint 去重；生产账本已从旧 state.db 导入 162 条，旧库随后删除。
- 同日按 Jun「不需要的文件都删」做了清理：删 `video/`（518MB）等运行残留；v1 DecisionStore 的 8 个 JSONL 挪进 `.nutmeg-data/archive/v1-decision-store-2026-10-08/`（留档，未删）；`media/inbound` 是购票截图，保留。
- `ledger_writeback` 已删：它不是承重的一环（10 月 0 注入账；钱的事实源是 betslips + scoreboard）。内核票据写入链随之删除。
- 迁移 23 与 v19→v26 的一次性修复已删，version / name / fingerprint 不变；`tests/ontology/golden/fresh_schema.sql` 守护新库结构，加迁移时用 `NUTMEG_UPDATE_GOLDEN=1` 重生成。
- `jczq.research` plist 的末步改为 `research refresh`，已重新装载；decision-web 已重启（之前 09-24 起一直在跑旧代码）。

当日收尾（main 34dba826）：Karpathy 视角复查修了两个潜伏回退（零赔率、notify 重发）、8 处吞错、`day.settle` 15:45 二次结算从未生效；
OpenClaw 3 条命令与 17:15 临场刷新在新代码上实跑通过；定时任务两边无冲突（12:30 双写内核靠 WAL、研究有按天锁、08:10 okooo 兜底 + 12:30 jc-results 补齐）。

How to apply：剩余待决的都要 Jun 签字，别自己动——
1. 足彩机器 Read 被记成 judge:owner / committed（约 40 条）；改它会影响样本账。
2. 审计门一组仍冻结。
3. 足彩手工路径与 projection 比对文件仍保留。
（OpenClaw 5 个停用的 Nutmeg 任务 10-09 已删，备份 `.nutmeg-data/backups/openclaw-cron-disabled-nutmeg-2026-10-09.json`；只剩 08:10 / 12:30 / 17:15 三个在用。）
（API-Football 赔率备源已于 10-08 晚删除，main ebda6a41：免费档、API 能用，但当备源 63/127 覆盖、9 月 429×262 一场没补；别名表挪到 `nutmeg/data/team_aliases.py`，`decision-alias-propose` 仍用免费赛程接口。）
不需签字但没做：测试里建库 / 板面构建重复（约 400–600 行，等 nutmeg-06 收工后单做）；`docs/ARCHITECTURE.docx` 停在 v1.3（按需重生成）。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐AOCI 评估(先改造后索引)+第二轮瘦身已进 main(2026-10-08 f02897aa)·nutmeg 61.9k→50.6k 行；赛果/每场行/面/去水/抓取只许一处(match_results·board_rows·faces·data/prices·data/http)；通知改 notify()+ledger.jsonl；ledger_writeback 与 API-Football 赔率备源已删](aoci_evaluation_2026_10_08.md) — 待 Jun 签：足彩机器 Read 记成 judge:owner/committed、审计门冻结组
