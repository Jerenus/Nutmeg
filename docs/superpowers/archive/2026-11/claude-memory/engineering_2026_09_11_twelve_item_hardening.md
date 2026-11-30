---
name: engineering_2026_09_11_twelve_item_hardening
description: 2026-09-11 工程包：实票登记(betslip)/候选穷举/判读桥/身份映射/C15+四问③拆分/记分牌一键镜像/热冷板分档 全部落地；并修掉 FAILED 幂等键挡住修正重试与 store-ids 按 fair 反查抢错身份两个真 bug
metadata:
  type: project
---

# 2026-09-11 十二条工程包（已并入工作树，待提交）

**新模块**：`nutmeg/decision/betslip.py`（实票登记/解析/多市场+串关结算，注数公式用 26122 七张实票逐张反算核对）、`candidate_builder.py`（声明空间穷举 + 单点/两点替换报告）、`read_builder.py`（judgment-v1 → reads/legs 转录桥）、`zucai_identity.py`（canonical 键查 store-ids，禁 fair 反查）。CLI：`nutmeg betslip register|list|settle|parse`、`zucai-build-reads`、`zucai-candidates`、`scoreboard settle-issue`、`scoreboard cutover-readiness`、`workflow grade-rx`、`decision-audit-legs --with-legs-file`、`zucai-prep --slot morning`。

**两个真 bug（不是新功能）**：
1. `ActionService`：请求哈希检查排在 FAILED 之前 → **失败的尝试挡住对它的修正**（26121 镜像因缺 supersedes 失败后，带 supersedes 的重试全被判"reused with a different request"，唯一出路是改 detail 扰动哈希）。改为 FAILED 先释放键。
2. store-ids 按 **fair 值反查** match_id → 同队同日也在竞彩板上时必然抢错身份。26122 场2/6/7 三条 Read 挂到了竞彩 Match 上，已按 canonical 键重落 `-fix1`（原记录留审计）。

**规则层入码**：C15 shared_exclusion（多票共享 >20% 被排面）、四问③拆 ③a 会进球/③b 会取分（只有 ③b 封牌照，26121 三牌照 + 26122 AZ 共 4/4 实证）、排面≠翻面四级分级 + 模态平带（top1−top2 <1pp 的弃模态降 WARN）、ttg 形状锚缺失标记。RULEBOOK/RUNBOOK/CLAUDE.md/AGENTS.md 已同步。

**部署门热冷板分档**：fair≥70 强锚数 ≥5=热板（26120/26121 中位锚高估 34/204 倍）、≤2=冷板候选（26118 低估 21 倍）。只报告，不排序不阻断。

**经验**：INFO 级 finding 不能进 operator 候选审计契约（只登记 WARN/ERROR），否则每张带双选的候选都会因 severity 未注册而整条动作失败——参考信息不该有阻断能力。
