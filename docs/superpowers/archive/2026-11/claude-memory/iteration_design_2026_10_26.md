---
name: iteration-design-2026-10-26
description: 2026-10-26 无赛日两周盘点与迭代设计提案页（未执行）·三条断开回路：研究产出↔消费（r3 belief＝市场、因子 21/25 不可分辨、研究零遥测）/ 实验判决↔SOP 口径（22 实验 9 活全未到期、两周改四次口径、退役实验义务仍报红）/ 人的偏离↔代价（24 张带理由票 −5,991、开球后补理由 6 张 −1,664、三次挪线）·运维 33/629 失败 22 sweep + 7 settle 结构性假红 + 3 verdict SIGKILL·Tier1 七条我可直接做、Tier2–4 十二条待 Jun 签
metadata:
  type: project
  originSessionId: e7d05d28-3ca6-46fb-8f9d-bda859740d73
  modified: 2026-10-26T04:28:05.420Z
---

**页面**：https://claude.ai/artifact/VKduMTqCGGW6EmCF7swa8E（源 `docs/superpowers/plans/2026-10-26-iteration-design.md`，未提交）。Jun 问「总结经验迭代系统…是否有值得重新设计/不稳定的环节」。

**证据要点（10-12→10-26）**：runs.jsonl 629 次 33 失败——rsi.sweep 22（F9 已 concluded 仍有 active duty 07:00 「成功未登记」五次；F16 已 retired 但 registry duty `status: active` 10-14 连红 16 小时）、day.settle 7（09:45 results 步在赛果未封存日必 exit 1，封存在 15:30 backfill）、day.verdict 3 次 SIGKILL（10-18 9.2 小时；裁腿修复未 commit）。研究 run json 无 model/usage/duration/cost。rsi loop 10-25 因子提案 25 个：21 indistinguishable、2 hold、0 可拨；F14/F11 v2 证伪，F14b n=15 未过 N0 地板。rsi_loop.py 文档路径写 `analytics/` 实际 `.nutmeg-data/analytics/`。29 文件两周未提交。

**提案分层**：Tier1（我做，不改规则）sweep 跳过 retired/concluded duty、settle 未封存 exit 0、commit、研究遥测、首发复核/停售播报 launchd 化只推受影响票格、account 实质余量行、文档路径。Tier2（Jun 裁）研究契约瘦身为结构六字段不出概率项、研究单位从场改票格（选项 a 全砍竞彩非重叠 / b 每日 ≤8 场采样，与 09-27 并集池冲突）、入库桥形式类拒收改 WARN、structure_align.py。Tier3 实验收敛（主指标 F14b+N0/F10/F19；K2 监测；CR2/F17/F18 降 retro 计数行）、口径变更开新 epoch、因子提案只报变化。Tier4 选择账 20 期（≈11-10）、越线期 §2 不出票形、理由先于开球打 late 标、第四次越线动作 Jun 现在写。

**Jun 10-26 下午定案**：Tier1 开工（积压 29 文件已提交 158a0702/9fdc18ee；四路分叉并行：sweep 去噪+日报去噪 / settle 假红+账房实质余量+研究遥测 / lineup-watch 播报去会话化 / 入库只警告+structure_align）。**Tier2：单位保持「场」、竞彩全板研究保留（样本养料）→ #8 契约瘦身、#9 改票格撤回**。**Tier3：RSI 验证完直接进 SOP 是工作结构产物，要新指标能马上用 → 改成「指标两段式」（回溯预筛→展示中当天→前瞻 n_min 按效应量 ≥10pp→60→拦截；口径变更开 epoch），已写进 RULEBOOK「〇」**。**Tier4：越线期 §2 也要出票形（#17 撤回）**；#16/#18/#19 待签。

**Tier1 已落地（10-26 六个 commit 158a0702/9fdc18ee/737ff903/59a4ecd3/30bd6b5a/3f6e14e9，证据 evidence/2026-10-26-iteration-tier1.md）**：sweep 已结案实验义务照跑不红（F9/F16 duty 未置 retired，数据仍被损耗列/位移列读）；settle 未封存 exit 0 waiting_backfill；研究遥测（claude CLI json：每场 cache_creation ~3 万 token $0.24＝成本大头，待优化）；`account month` 第二行实质余量；rsi loop 日报折叠 + 研究成本节；`nutmeg zucai-lineup-watch` + launchd `com.nutmeg.zucai.lineups` 每 15 分**已装载**（无票不打网；26150 场 14 周二 02:15–02:45 首次真查）；入库桥 ERROR 只剩 missing_core（stance.market_read 枚举外值仍在 stance.py 拒，另案）；`experiments/structure_align.py --issue`；「95 份 m 文件缺口」实为重叠场副本已入表（zucai_twin）。**Tier2/3/4 同日落地（207fd00b）**：`structure_align --indicator-json` 预筛（日簇 bootstrap + 选择置换地板）——**首跑 F19 真实·未价 −10.9pp 不过地板、F10 b 档 +13.6pp 不过地板**；`rsi register --prescreen`（display_only / n_min 60）；`rsi epoch --exp --reason`；K2 role=monitor；`account choices --from 26136` 三列同钱账（Jun −6,053 / 机器默认 −3,247 / 退役形 +362，退役形全是重建+小票放大，20 期再读）；market_read 归一、三证不足降 alive；**研究缓存根因＝每场换临时 cwd，固定目录后每场固定前缀 $0.30→$0.0075**。待：#19、epoch 触发规则 Jun 写；预筛口径（选择置换）与 N0（打乱赛果）不同，RULEBOOK 已注明。

**Why:** 三条账都指向回路断开而不是缺分析；Jun 要的是重新设计点，不是再加一层。
**收尾（10-27 00:45，a6537931）**：本轮九 + 一个 commit（158a0702→a6537931），设计稿 §5 改成状态表，报告页 V3。首轮验证 10-26 13:00→10-27 00:41 定时作业 74 次零失败（基线两周 629 次 33 失败）。工作树里 `public_report.py`/`day_runner.py`/`cli/day.py`/report 模板是**另一会话 10-26 15:10 的对外日报改动，未提交，不是本轮的，别顺手 add**。

**How to apply:** 下次无赛日按设计稿 §1e 同口径数 runs.jsonl 做第二次盘点；≈11-10 读 `account choices` 满 20 期；#19 与 epoch 触发规则等 Jun 写；新指标一律先 `structure_align --indicator-json` 预筛再 `rsi register --prescreen`。关联 [[zucai-26150-retro]]、[[rsi-design-audit-2026-10-19]]、[[ops-verdict-combos-hang-2026-10-25]]、[[human-game-decisions-2026-10-06]]、[[nutmeg-launchd-state]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐迭代设计提案页(2026-10-26 无赛日盘点·未执行)·三条断开回路：研究产出↔消费(r3 belief＝市场·因子 21/25 不可分辨·研究零遥测)/实验↔口径(22 实验 9 活全未到期·退役实验 duty 仍报红)/人的偏离↔代价(24 张带理由票 −5,991·开球后补理由 6 张)·运维 33/629 失败全是 sweep/settle 假红 + verdict SIGKILL·**10-26 Jun 定案：单位保持场/竞彩全板研究保留(#8#9 撤)·Tier3 改「指标两段式」入 RULEBOOK〇·越线期 §2 照出票形(#17 撤)·Tier1 六 commit+launchd zucai.lineups 已装载·**Tier2/3/4 207fd00b：预筛工具首跑 F19/F10 都不过地板·rsi register --prescreen/epoch·account choices 15 期(退役形 +362 是重建+放大，20 期再读)·研究缓存根因 cwd 每场 $0.30→$0.0075**·**10-27 收尾 a6537931·首轮 74 次零失败**](iteration_design_2026_10_26.md) — 页 V3 VKduMTqCGGW6EmCF7swa8E；待 #19/epoch 触发规则 Jun 写；工作树 public_report 是别的会话的
