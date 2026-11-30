---
name: signal-retention-2026-09-27
description: 研究原件只读、主循环改判走 research override 记 overrides.jsonl、每次刷新重写 signals.md 供 Jun 人工裁决；首轮改判账 10 场合计 −9.77（冰岛 −14）
metadata:
  type: project
---

Jun 2026-09-27：「决策几乎没有大的方向改动，方向上的改动只能通过捕捉到的信号来帮助我做决策」，要求一次完整分析后能拿到这些信号做人工裁决。落地 f272404：

- **禁止手改 research-*.json**。改判用 `uv run nutmeg research override --day <日> --code <场次> --note ... (--market|--tilt-json)`，写同目录 `overrides.jsonl`（原/新拨动、两个 belief、理由、时间），入库时 `effective_research` 叠加。
- `daily/<日>/signals.md`（`research signals`，每次 `research refresh` 自动重写）：置顶「主循环改判了研究的信号」「同场两份研究打架」（竞彩↔足彩按对号表配对），其余按信号强度排；有赛果后给研究原判 vs 终判 Brier。
- 证据 captured_at 由研究器盖章，研究员自填值存 `captured_at_declared`。
- 09-26 改判账补录 11 条（007 原件是按会话记录重建，已标注）；09-27 周日001/003 两条。

**首轮计分（09-26，10 场已开赛）**：7 场改判小幅有益、3 场有害，合计 −9.77（Brier×100），冰岛一场 −14。**待观察形态**：两次砍掉研究的平局拨动（010 +4→+2、011 +7→+2）都开平——n=2，只记不改规则。

**Why:** 26133 场4 的平+7 被主循环覆盖、10:00 Read 没进本体、足彩侧从未看见竞彩那份研究，原判只剩一份手工备份。
**How to apply:** 给 Jun 出分析时附 signals.md 的置顶两段；主循环改判前先看改判账累计得失，若「砍研究拨动」持续为负就停止这种改判。关联 [[rule-diet-2026-09-27]]、[[feedback-no-pandering-independent-analysis]]。

**判决参考页（e96d0e9）**：`com.nutmeg.day.verdict`（已装载）每天 12:30 主版 / 18:45 晚版自动 refresh + `research verdict` → `daily/<日>/verdict.html`（本地 /verdict/<日>，/runs 可见）。时点依据：当日开球 18:00–23:00 为主、次日凌晨约 2/3，足彩截止 17:30–22:00；08:00 研究 ~08:20 完成，足彩截止日 11:00 备料后 12:00 研究足彩；17:15 加场 18:00 研究、18:30 足彩复核。主循环会话里改判后要手动重跑 `research verdict`。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐信号留存·改判账·判决参考页(2026-09-27)](signal_retention_2026_09_27.md) — 研究原件只读、改判走 research override；verdict.html 每天 12:30/18:45；首轮改判账 −9.77（冰岛 −14）
