---
name: experiments-intake-2026-10-25
description: 2026-10-25 Jun 批「都做·加速进样」后落地：N0 噪音地板登记并挂主指标 F14b（首账 n=15 观测 +38pp 低于地板 p97.5、不可区分）·`judgment draft` 固定出「参考·丢光C档形」并写进 SOP·新 launchd `jczq.research-pm` 16:30 下午场研究第二遍·R0/R1 缺口真因＝入库桥 q4 拒收（阿贾克斯/斯图加特/卡利亚里 三场）不是漏跑·足彩官方奖金缓存其实有 114 期（我早上报「只有 4 期」是错的）·未 commit
metadata:
  node_type: memory
  type: project
  originSessionId: 7d6cbf85-6417-4b13-bab5-ccf43907f7d5
  modified: 2026-10-25T02:21:32.345Z
---

**N0 噪音地板**（`experiments/registry/N0.json`，`rsi register --by jun` 2026-10-25）：挂主指标 F14b，窗口/n_min 与 F14b 对齐（2026-10-20 起、120）；适配器 `rsi_grading.grade_n0_prospective`：只打乱 F14b 入选行的 `actual`，seed 20260920、n_perm 200、每次 F14b bootstrap 60，metric＝观测 − 地板 p97.5。CLI 走直通分支（与 G1 同，不进样本账）；`rsi_loop.GRADED_EXPERIMENTS` 加了 N0。**首账 n=15：F14b 观测 +38.1pp，地板 p97.5≈+58pp → margin −20pp，CI[−20, +73]**——15 个样本下 F14b 的 +38pp 与噪音不可区分；falsifier ci_upper<0 才证伪。因子层地板早在 `rsi weights propose` 里（地板判定列），N0 补的是实验残差层。

**丢光 C 档形**（`zucai_draft.drop_c_reference`，label「参考·丢光C档形」，rule `drop_c`）：A/B/b（最大面 ≥57）全单、D（三面 ≥25）全包、C 全丢；任九凑 9（单多于 9 留最强；包按第三面补；帽放不下先降最弱的包成双；仍不够才补 C 档 top-2 双并记 note）。回放：26149 `1·3 8·3 9·3 11·3 14·3 ｜ 2·7·10·13 全包` ¥162 P 13.6%（事后 9/9）、26148 ¥162 P 8.6%、26147 ¥18 P 6.2%。SOP 已写：`.claude/commands/zucai-packet.md` §2、RUNBOOK B5。计数 10 期后再议升实验。

**加速进样**：(1) 新 `ops/launchd/com.nutmeg.jczq.research-pm.plist` 16:30 跑 `research run` + `research refresh`（预算 40/日跨 run 累计、skipped_done 幂等），已 `launchctl bootstrap` 装载（launchd 现 16 个）。(2) R0/R1 10-22/23/24 各 1 场缺口＝阿贾克斯-亚特兰大、斯图加特-门兴（26148 场 3）、卡利亚里-博洛尼亚（周六010）——都是**入库桥 q4/two_way_instability 拒收**后没手工 fulfil，不是没跑；第二遍只能重试，桥不改就还会拒。(3) F14b 进样 15/411 前瞻行≈3.6%，瓶颈是 r3 下表态≈市场 top-k，不能靠调阈值加速；F17 的竞彩 Polymarket 快照 `jczq/daily/<日>/polymarket.json` 已自动落（10-09 起 17 天）。(4) 足彩官方奖金缓存 `official-prizes.json` **有 114 期（26035–26148）**，早上说「只有 4 期」是数错顶层键——不是缺口。

**Why:** Jun 的原话「都做。加速进样速度」；这四件事是当天能落地的全部，其余瓶颈是实验定义本身。
**How to apply:** 每日 10:45 loop 后看 `rsi status` 的 N0 行（margin>0 才可说 F14b 可区分）；每期 §2 把「参考·丢光C档形」与主形并排、§5 记 9/9；R0/R1 缺口先查入库桥拒收再查定时器；提交时四个代码文件 + 测试 + plist + SOP 两处一起。关联 [[zucai-26149-retro]]、[[ops-verdict-combos-hang-2026-10-25]]、[[nutmeg-launchd-state]]、[[rsi-design-audit-2026-10-19]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐实验进样落地(2026-10-25 Jun「都做·加速进样」)·N0 噪音地板已登记挂 F14b(首账 n=15 +38pp 不过地板 p97.5)·`judgment draft` 固定出「参考·丢光C档形」并进 SOP/RULEBOOK 计数行·新 launchd jczq.research-pm 16:30·R0/R1 缺口＝入库桥拒收三场·官方奖金缓存其实 114 期·未 commit](experiments_intake_2026_10_25.md) — 看 rsi status 的 N0 行；每期 §2 并排丢光 C 档形
