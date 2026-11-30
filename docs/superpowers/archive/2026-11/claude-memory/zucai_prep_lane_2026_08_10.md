---
name: zucai-prep-lane-2026-08-10
description: "⭐足彩备料定时链已建成但未启用:nutmeg zucai-prep 有期才干活、无期发心跳;刻意只出事实+确定性算术,判读留白(防初稿锚定)"
metadata: 
  node_type: memory
  type: project
  originSessionId: 796b75eb-bbbc-444f-8f6c-0b5a047bea31
  modified: 2026-08-10T07:08:11.148Z
---

2026-08-10 决策链改造第一步落地(26102 复盘之后、用户"所有定时任务先停一停"之后)。
**⭐2026-08-12 已通电(用户批准)**:enable+bootstrap 完成,双冒烟通过(第一次抓出 `_notify` 误用 `dispatch`、正确 API 是 `publish`——冒烟测试的价值实证);首个心跳实测:「今日无期。下一期 26104 截止 2026-08-14 22:00」。

## 形状:14:00 备料 + 18:30 位移复核,门控在"今天是不是销售截止日"

`nutmeg zucai-prep --slot afternoon|revision [--issue X] [--no-fetch] [--dispatch-telegram]`

- **门控** `nutmeg/decision/zucai_gate.py`:抓 `https://trade.500.com/sfc/`,解析
  `当前第<期号>期` + `官方售彩截止时间：MM-DD HH:MM`。触发日 = **销售截止日**,不是开奖日
  (26102 截止 8/09、开奖 8/10)。期次频率约每周 3-4 期,故门控必要。
- **三种状态都说话**:有期 / 无期(报下一期与截止时间) / 探测失败(明确"不可当作今日无期")。
  ⚠️这条是 7/21 那次 launchd 静默死亡三周的直接对策——**不说话的任务和死掉的任务从外面看一样**。
- **18:30 只做 diff**:与当日 14:00 快照比 fair 位移(门槛 1.0pp),不重判。
  ⭐**位移窗口由我们自己的两次快照定义**,不依赖任何外部"开盘"源——这解决了 26102 时
  `<issue>-euro.json` 的 `euro_open` 需手工准备的缺口。

## ⭐刻意不做的事:不生成"SOP 初稿"

产出只含**事实 + 确定性算术**(对阵/去水 fair/DC 比分矩阵/进球带/净胜/让球三路)
与**纯机械可算**的筛选(fair top1≥70% 强锚候选池、top1<45% 抛硬币、平局面值最肥 5 场、
丢锚清单、未对齐清单);**旗 / 共振级 / 四级动作阶梯 / 选面 全部是空表**。
三条理由(前两条是 26102 复盘直接产物):
1. SOP 本体:判断永不入脚本;
2. **预生成的初稿会锚定后续判读** —— 26102 根因之一正是"错误的出发点掩盖更好的选项",
   而"在一场上研究越多越倾向相信自己的结论"是同一偏差;初稿是它的机器版,更隐蔽因为看着很完整;
3. 14:00 的盘不是终盘(26102 实测 09:18→15:11 有 4 条 1.0-1.7pp 确认位移)。
⇒ `strong_anchors` 明确标注是**候选池不是结论**:p 条要求"fair≥70% ∧ 带方向性旗",
而"有没有旗"必须人判。

## 新模块与两个真实缺口的修复

- `nutmeg/decision/dcfit.py` —— 把逐期复制的 `scripts/zucai_<issue>_dcfit.py` 拟合器模块化
  (函数体不变,同参同解),剥离 per-issue 硬编码。
- `nutmeg/decision/zucai_prep.py` —— 对齐 + 筛选 + brief/diff 渲染 + 编排。
- ⭐**对齐改用别名表而不是字面匹配**:足彩写"埃因霍温"、体彩写"PSV埃因霍温"(后缀关系,
  前缀规则必漏);"萨堡" vs "萨尔普斯堡" 同理。`jczq_club_team_aliases.json` 把两种写法
  映到同一英文名,**别名表本来就是这个问题的现成答案**。
- ⭐**板面要跨业务日加载**:一期 14 场常横跨两天,且深夜场的体彩业务日归前一天。
  只读 run_date 那一份会漏。修完 26101 未对齐从 4 场降到 2 场(剩下 2 场是真·不在竞彩板:
  英联赛杯首轮、斯达属挪甲)。

## 验证

26101 真实数据离线重算,fair 与复盘值逐场吻合:场6 埃因霍温 **80.17%**(复盘 80.2)、
场10 里斯本竞技 **76.57%**(76.5)、场12 维京 **67.43%**(67.4)、场5 前进之鹰 56.57%(56.6)、
场7 AZ 64.49%(64.5);平局最肥四场 28.1/28.0/27.3/27.1 与 ledger 记的一致;
强锚筛选正好命中当晚那两个翻车候选。21 个新单测 + 全量套件通过,ruff 干净。
无期日心跳已实跑(2026-08-10 当天恰好无期,下一期 26103 截止 8/11 22:00)。

## 启用方式(**未执行**,需用户点头)

plist 已写好但**未拷入 `~/Library/LaunchAgents`、未加载**:
`ops/launchd/com.nutmeg.zucai.prep.plist`(14:00)与 `...prep-revision.plist`(18:30)。
⚠️旧 lane `com.nutmeg.zucai.{afternoon,revision}.plist`(跑 `zucai-auto-run`,命令仍在)
**原样保留未动**,新旧同名冲突已避开。启用需:拷贝 plist →
`launchctl enable gui/$(id -u)/com.nutmeg.zucai.prep` → `launchctl bootstrap`。
参见 [[nutmeg_launchd_agents_dead_since_0721]](三个 decision 任务 8/10 起已硬 disable)。

关联 [[zucai_26102_retro_insurance_allocation]]、[[jczq_verdict_table_sop]]、
[[entity_layer_ops_2026_08_05]]、[[zucai_renjiu_flow_and_waf]]。


**索引原文（2026-11-02 压缩 MEMORY.md 时移入，内容以本文件正文为准）**：[⭐足彩备料定时链(8/12已通电)](zucai_prep_lane_2026_08_10.md) — 14:00备料+18:30位移diff；只出事实判读留空
