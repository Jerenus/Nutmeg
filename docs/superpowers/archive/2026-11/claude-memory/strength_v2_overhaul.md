---
name: strength-v2-overhaul
description: 2026-09-26 Jun 批准直接改造——判断层改为两队「强弱天平」，赔率降为噪声识别器，规则只留硬门 C1/C19，<5pp 不再归零，前沿按判断概率
metadata:
  node_type: memory
  type: project
  originSessionId: 440ba1ff-9e25-46b0-a272-48e7edd6226b
  modified: 2026-09-26T01:56:02.694Z
---

2026-09-26 Jun 要求（原话要点）：规则「太严格」，下注不可能做到完全覆盖；要识别**真的利空利好（不同事件不同程度）**，最终结果是两队「最终强度对比」——本场状态、强弱天平、风格打法、战术可能性、**弱势方取胜路径是否成立**；不完全从 310 角度判断，赔率作噪声识别器与情绪面参考；历史规则重新思考。**不要影子期，直接按最终目标改造。**

已落地（commits 16bdc16 / 3a20c30 / 2207a7b / c8147de，方案 docs/superpowers/plans/2026-09-26-strength-v2-judgment-overhaul.md）：
- 宪法 §2 改写：第一序=强弱天平；赔率=噪声识别器；第二序=帽内按**判断概率**最大化 P；§6 WARN 只记账。
- 硬门 ERROR 只剩 C1（方向旗裸单）+ 新 C19 `research_cover_naked`（研究建议保险却裸单，26128 场14/26132 场2/场11）；C2/C3/C4/C5/C17 降 WARN；l-归零、死亡三证作前提、B5c 矩阵作门 → 退休。
- stance：`shift` 多面位移、`state` 档 0–3pp、强弱类 kind；深研契约新增必答 `strength_balance`（verdict/home_state/away_state/style_matchup/tactical_scenarios/underdog_path/events）。
- `plan frontier` 默认 belief 模式；matrix/strict 只作对照。

**Why:** 旧规则连续多期帽内零解（26125–28、26132、26133），且多条立论已被自家闭环证伪；归零让 belief≡prior，判断力从未被表达。
**How to apply:** 判读时先写强弱天平与事件分级再落 belief；不要再引用已退休规则当否决理由；记忆里凡写「<5pp 归零」「机制活→盖住或丢整场」「WARN 逐条裁决」的条目均已被本条取代。赛后用 F9（judge=claude-strength-v2）量 Brier vs 市场——这是检验新框架是否有效的唯一口径。

**运维要点（2026-09-26 首日）**：F9 只量**跑 `rsi balance` 那一刻**落盘的 reads。定时 10:00 的 reads 是深研原稿；主循环改判后必须重跑 `uv run nutmeg rsi balance --day <日>`（同内容重跑是 no-op，开球后重跑不会覆盖前瞻履约），否则 F9 量的是未审版本。竞彩主循环改判走「研究文件写 main_loop_rulings → research intake --write → jczq-build-reads → 只把未开球场次的新 Read 交 decision-read，reads.json 合并保留已开球场次旧 Read」。首日竞彩 15 场 7 场拨动（003/005/006/008/010/011/013），007/011 两处驳回研究「重复计已被开盘位移吸收的消息」。
**晚间加场（2026-09-26 22:40 修，355f0b9）**：体彩 17:15 刷新会把美职/友谊赛加上板；此前刷新是覆盖式（冲掉当日判断、删掉已开球场），且没人重建 Read → 新场 F9/语料全漏。现已改为合并式+自动入库重建。**仍未自动化**：竞彩 Read 从不自动 `decision-read` 进本体（10:00 那批从没进过内核），内核 forecast lane 只有主循环手动提交的场次——需要时手动交，且只交未开球场次。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐⭐strength-v2 方法论改造(2026-09-26 Jun 批准,直接生效)](strength_v2_overhaul.md) — 判断=两队强弱天平+事件分级;赔率=噪声识别器;硬门只剩 C1/C19;<5pp 不再归零;前沿按判断概率。**凡与之冲突的旧条目以本条为准**
