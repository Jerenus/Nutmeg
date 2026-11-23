# 记忆目录归档（2026-11-23）

> 2026-11-23 项目升级时从 Claude 的项目记忆目录移出的 216 条，加上 24 条在记忆里留了短版的原文：逐期分析包与复盘、按日复盘、已删除的旧引擎与已并入的工程阶段记录。
> 它们是写下那天的事实，**不是现行规则**：现行规则看 `docs/sop/`，谁定的看 `docs/sop/OWNERSHIP.md`。留在这里是为了能查到当时发生了什么。
> 逐期的数字以 `.nutmeg-data/scoreboard.json` 与 `experiments/issue-tallies.jsonl` 为准；26095、26096、26106、26108 四期在记分牌与规则归档里都没有逐期记录，这里是唯一的记述。
> 文中的局域网地址已遮蔽；一条含第三方接口密钥的条目没有归档。

## 旧引擎与早期竞彩（2026-05 至 2026-08）（40 条）

- [`jczq_5_08_review_landed_rules`](jczq_5_08_review_landed_rules.md) — 2026-05-08 复盘从 5/07 失败 (P/L -36元) 抽出的 8 条新规则全部落地，含 R1-R8 + R4 + R7
- [`jczq_5_10_review_landed_rules`](jczq_5_10_review_landed_rules.md) — 2026-05-10 复盘 5/09（人审版 +1396 元大胜，C 票 074.80x 命中）后从 generator 视角落地 6 条规则
- [`jczq_5_12_review_landed_rules`](jczq_5_12_review_landed_rules.md) — 2026-05-12 复盘 5/11 (人审版 -100 元全输) 后从 generator 视角落地 4 条规则 R17-R20
- [`jczq_5_13_review_landed_rules`](jczq_5_13_review_landed_rules.md) — 2026-05-13 复盘 5/12（人工融裁决 6 张票净 +2.25 微盈，A 救场，5/5 alpha 全 miss）后落地 R21
- [`jczq_5_14_f1_f4_landed`](jczq_5_14_f1_f4_landed.md) — 2026-05-14 落地 F1 (Dixon-Coles 低分校正) + F4 (ttg-over-crs 优先策略) — 完成 F1-F4 比分预测框架迭代全套
- [`jczq_5_14_f2_landed`](jczq_5_14_f2_landed.md) — 2026-05-14 落地 F2 (经验残差自校准) — 用 130 条 poisson_residuals 自动衰减系统性偏差的 alpha edge
- [`jczq_5_14_f3_landed`](jczq_5_14_f3_landed.md) — 2026-05-14 落地 F3 (日级 alpha 集中度警告) — 元规则检测今日 alpha 是否系统性偏向某方向
- [`jczq_5_14_review_landed_rules`](jczq_5_14_review_landed_rules.md) — 2026-05-14 复盘 5/13（人工 6 张票净 +19.25 元 A 救场，6/8 alpha 全 miss，C 票连失 3 天）后落地 R22-R25
- [`jczq_5_15_review_landed_rules`](jczq_5_15_review_landed_rules.md) — 5/14 复盘（人审 -72 元全输，0:0 单核 + hafu 平/平 + hhad 强让胜三连失）后落地 R26 crs 全面退出 poisson_solo + R27 hafu 全面下架（含 extreme）
- [`jczq_5_16_review_landed_rules`](jczq_5_16_review_landed_rules.md) — 5/15 复盘（人审 -9.86 元，A 让球底仓连续 3 天救场）+ poisson_solo 11 天回测后退役整张 C 单核票
- [`jczq_5_18_review_landed`](jczq_5_18_review_landed.md) — 5/18 回测（过渡日）+ 落地 bold-combo spec §14 欧赔快照 + §15 主题剧本票
- [`jczq_5_19_review_landed`](jczq_5_19_review_landed.md) — 5/19 回测沉淀进 bold-combo spec §17（4 条结构性补丁 + 1 段心智校准）
- [`jczq_5_21_review_landed`](jczq_5_21_review_landed.md) — 5/20 战报回测后落地 spec §19-§22 + 代码 + 测试（4 条诚实公示，不动选腿）
- [`jczq_5_25_review_landed`](jczq_5_25_review_landed.md) — 5/24 复盘后落地 bold-combo spec §24 主题汰留下半段（30 腿门槛达成且 0 ticket_hits → Phase A 跳过保送、Phase B 不变、顶部公示）+ 回填 bold-review-history.json
- [`jczq_5_25_tiered_v2_landed`](jczq_5_25_tiered_v2_landed.md) — 5/25 落地 bold-combo v2 → jczq-tiered (4 档 A/B/D/E 风险分层 + 池子加宽根治 §18 + 选腿理由结构化 + 跨档排斥 + 首推一张)
- [`jczq_5_26_v2_1_landed`](jczq_5_26_v2_1_landed.md) — 5/25 v2 首日 0/4 全输 后落地 v2.1 三条硬约束（A 真稳健化 / BDE 跨档去重 / hhad 健康度门控）
- [`jczq_5_27_v2_2_landed`](jczq_5_27_v2_2_landed.md) — 5/26 复盘后落地 v2.2 五条规则（had 源头过滤 + B 强制 ttg + B/D ≤2 hhad + D 首推安全网 + markdown 还原 + v1 deprecated）
- [`jczq_5_28_v2_3_landed`](jczq_5_28_v2_3_landed.md) — 5/27 三版本全军覆没复盘后落地 v2.3 五条规则（D Poisson edge ≤-0.15 / 强胆 hhad 反方向 / ttg 池空警示 / by_version 分组 / 让 -1 shadow）
- [`jczq_5_28_v2_4_landed`](jczq_5_28_v2_4_landed.md) — 5/28 用户问北欧联赛校准 → R25 双向化（avg≤-0.30 + n≥5 → +0.05），意外发现日职/法甲也触发
- [`jczq_5_29_v2_5_landed`](jczq_5_29_v2_5_landed.md) — JCZQ 5/28 复盘 → spec §29 (v2.5) A 档 gap-guard 欧赔同认热门豁免落地
- [`jczq_5_30_calibration_landed`](jczq_5_30_calibration_landed.md) — JCZQ 5/29 回测 → spec §30 (v2.6) 校准驱动迭代元规则，停止单日加规则
- [`jczq_6_11_wc_opening_human_ticket`](jczq_6_11_wc_opening_human_ticket.md) — 2026-06-11 世界杯揭幕日人审票（¥50 2串1）与引擎空仓分开记账；终局结算要等 6/12 中午
- [`jczq_7_04_judgment_bias_retro`](jczq_7_04_judgment_bias_retro.md) — 7/04 判读层 0/4 全灭复盘——四条系统性偏置（低分叙事/疲劳牌/fade钱流/战意故事），深研 agent 提示词必须带反偏置约束
- [`jczq_7_06_system_retro`](jczq_7_06_system_retro.md) — 7/06 两周窗口(6/22-7/04)系统级复盘——手工重建记分牌:WC判读71%/淘汰赛80%、唯一conf5失手、had 2/2 vs hhad 3/9、引擎v2 38票1中−82%;三条基础设施断裂(对账pending/反偏置未固化/7-05收尾缺)
- [`jczq_7_07_dual_axis_landed`](jczq_7_07_dual_axis_landed.md) — 2026-07-07 用户定调落地：双轴表达约束 h/i（打穿共振三条件+换进球轴）、ttg 轴 shadow Read、day-regime 日级诊断，以及票面中文 selection 永不结算 bug 修复+7/06 补结
- [`jczq_7_09_retro_observations`](jczq_7_09_retro_observations.md) — "2026-07-09 竞彩四场复盘的三条入账观察(国际盘修正首胜/欧战资格赛ttg高分方差/正路短串又盈利)——均为小样本入账,未立规"
- [`jczq_7_17_h2h_factor_decomposition`](jczq_7_17_h2h_factor_decomposition.md) — "26092 全灭复盘核心教训——宿敌 H2H\"不败\"因子必须拆胜/平/负分布，不得压缩成\"平局风险\"；另附组合共同暴露盲点与\"恰净胜1\"让胜窄带实证"
- [`jczq_7_18_ticket_audit_toolkit`](jczq_7_18_ticket_audit_toolkit.md) — 26093售前复核沉淀的三件构票审计工具——H2H聚合断言逐场拆解、平局位置审计、战略平vs事故平防御判据
- [`jczq_7_29_decided_leader_trap_retro`](jczq_7_29_decided_leader_trap_retro.md) — "7/29复盘(9/9全灭-¥360):⭐判决表处方本可5/6而钱票0/9——表达层弃模态面两次全死(001让负/006受让胜)+已决次回合领先方90'陷阱(波兹南4:1领先0:3,conf4锚¥210归零)+跨层机理传导失败(26097文件7/27已写明)+恰净胜1窄带(卡拉特1:0)+串关共用腿
- [`jczq_8_07_retro_baseline_in_variance_window`](jczq_8_07_retro_baseline_in_variance_window.md) — "⭐8/07复盘:票-¥100但我全部\"边缘可打\"追加建议若执行会翻倍亏;核心教训=联赛基线在方差窗口里不是先验+单向推理+我的画像修正三场方向全对却Brier全部差于市场"
- [`jczq_8_08_anchor_integrity_and_crash_scan`](jczq_8_08_anchor_integrity_and_crash_scan.md) — "⭐26101 任九 7/9 −¥972 复盘:胆的判据从 fair 改为'锚方结构完整度';预算压缩只许丢场不许降档;翻车场扫描 p 条已获官方奖金确认(实际机会成本 ¥47,113)"
- [`jczq_bold_combo_engine`](jczq_bold_combo_engine.md) — 娱乐性质大胆串关引擎 — 2026-05-18 落地，已取代冲突引擎成为每日出方案路径
- [`jczq_daily_brief_script`](jczq_daily_brief_script.md) — `nutmeg jczq-daily-brief` — one-shot daily-brief generator (CLI port of the old scripts/jczq_daily_brief.py)
- [`jczq_daily_decision_sop`](jczq_daily_decision_sop.md) — Standard operating procedure for reproducing the 2026-05-04 ticket-recommendation flow in fresh sessions
- [`jczq_decision_chain_critique`](jczq_decision_chain_critique.md) — 2026-06-04 决策链结构性复盘——根因在 agent 编排层 + 拟订单一入口 jczq-today
- [`jczq_generator_flaws`](jczq_generator_flaws.md) — Original audit and what's been fixed; remaining gaps as of 2026-05-05
- [`jczq_m2_cutover_decision_ontology_live`](jczq_m2_cutover_decision_ontology_live.md) — "2026-07-07 M2 切换完成——决策本体成为唯一 live JCZQ 系统,旧 tiered/bold/generator/worldcup 全删"
- [`jczq_report_champion_pick_red_herring`](jczq_report_champion_pick_red_herring.md) — "jczq-report 跑出 \"predictions 校验失败: champion_pick 必须含 team\" 是无害红鲱鱼,别误判为落库坏了"
- [`nutmeg_conflict_engine_status`](nutmeg_conflict_engine_status.md) — 冲突引擎已建成、校准、§5 验收 PASS；数据源 = 500.com 无配额欧赔；胜平负聚焦、OBSERVE 阶段
- [`wc2026_worldcup_layer`](wc2026_worldcup_layer.md) — 2026-06-11 世界杯专题层全套落地——jczq-today 内嵌 §E 赛事预测 + jczq-report PDF 日报 + SOP 第 6 条收尾动作

## 竞彩按日复盘与主题（14 条）

- [`jczq_0902_zero_stake_hits_conf3_misses`](jczq_0902_zero_stake_hits_conf3_misses.md) — "2026-09-02 竞彩周三001-005 复盘——两条 conf3 零旗客胜腿(樱花-柏/水户-鹿岛)全断,两场零注场(町田2:1/萨索洛90'1:1)大胆预测精确兑现;26116 夜2 R1 死于唯一零旗单选场7"
- [`jczq_0907_retro`](jczq_0907_retro.md) — 2026-09-07 竞彩复盘：用户三票¥288 全灭（A 2/6、B 5/7、C 2/4）；共同死点 006 拉齐奥客胜兑现 + 009 我的 K1 让负偏移错；004 本体牌照 4/4 首个竞彩样本兑现；005 新月 79% 主场 0-2 翻车（p 条无旗漏判，通道赛前已点名）；两条对冲旗不叠加
- [`jczq_0928_retro`](jczq_0928_retro.md) — 2026-09-28 复盘：竞彩五票¥350全灭于共享裸单004土耳其主(意大利1-4)；足彩26134夜1处方5/7而两张收窄票即死、R9-324(=主循环C-324)活着待夜2；崩塌叙事越完整越不崩 n=3、大牌带洞正路 7/7；实票绕过审计门
- [`jczq_1005_retro`](jczq_1005_retro.md) — 10-05 竞彩 + 26135 首夜（同 7 场欧国联）复盘：研究表态面 6/7，唯一错面 006 黑山 61% 单选打死 J1/SFC-384/全部机器胜负彩初稿；J2 只买保险面
- [`jczq_1011_retro`](jczq_1011_retro.md) — 10-11 jczq 21:00 前 2串 复盘——我推荐 B(006+009)按期望回报挑、违反「帽内按 P」，A(P 最高)中了；无实票登记；样本入账时点
- [`jczq_1018_plan`](jczq_1018_plan.md) — 2026-10-18 竞彩 25 场逐场判断(1-5/6-25 两组)+三张候选 T1/T2/T3 ¥90 审票全可出·均未登记=没打·止损余 ¥475 压总额
- [`jczq_1115_retro_lessons`](jczq_1115_retro_lessons.md) — 2026-11-15 竞彩 11 场逐场深研复盘出的四条做法——数板口径、体彩旧价不比价、名单前不动把握、战意只决定哪一面不能排
- [`jczq_2026_06_wc_gap_empty_board`](jczq_2026_06_wc_gap_empty_board.md) — 2026 年 6 月初竞彩盘子极薄（世界杯前空窗），且早场快照会漏掉当天晚些才挂出的场次
- [`jczq_arena_rule_competition_2026_11_07`](jczq_arena_rule_competition_2026_11_07.md) — Jun 定竞彩虚拟规则赛 Arena：10–100 倍分档，AI 投规则、评审、封存、前瞻 90 天赛季；全程虚拟，和 best-of-N 随机地板比
- [`jczq_hhad_notwin_gap_2026_11_06`](jczq_hhad_notwin_gap_2026_11_06.md) — 竞彩主让1「让负」＝主不胜，可用国际 fair 平+客精确算；体彩比国际多压主队 ≥3pp 的腿回测 n=195 ROI +5.5% CI 含 0、过同池随机地板，事后切片，只作展示
- [`jczq_mixed_bet_judge_process`](jczq_mixed_bet_judge_process.md) — JCZQ 评判员深研决策流程已固化为可复制 runbook + jczq-match-analyst agent + CLAUDE/AGENTS 默认入口（2026-06-21）
- [`jczq_pure_outcome_odds_as_sentiment`](jczq_pure_outcome_odds_as_sentiment.md) — "用户要判读层只判最终比赛走向(胜平负+比分),不算盈亏平衡/EV;赔率只读市场情绪+侦测信息驱动异动"
- [`jczq_ticket_two_stage_resonance`](jczq_ticket_two_stage_resonance.md) — ⭐构票必须两阶段(共振定面→盖率定场);不许从判决表的机械降格出发;同价 +7.4pp 命中率、门槛降 17%
- [`jczq_verdict_table_sop`](jczq_verdict_table_sop.md) — 2026-07-27 落库的判读判决表 SOP(四级动作阶梯/证据权重表/尾巴旗映射/翻面三门槛/夹心分级)+42 Read 实证底座+¥2000日帽分流规则

## 足彩逐期分析包与复盘（93 条）

- [`zucai_26095_night_retro`](zucai_26095_night_retro.md) — "26095 期复盘:⚠️500 zucai live 页红格=半场比分(结算三源制教训,用户抓出)+桑托斯conf4胆死于named falsifier+巴甲垫底客队抗性n=3+平局conf门槛双验证+8弃客刀法兑现"
- [`zucai_26096_retro`](zucai_26096_retro.md) — "26096 复盘:连续第2个5平之夜+北欧客胜潮(弃客刀3把全被杀,客胜校准审计升级为必做)+客锚弱主场平局形状n=5+巴甲regime n=5+两个判断双选(9形状/13regime)兑现+盖斯71%胆死于自产尾巴"
- [`zucai_26098_draw_regime_retro`](zucai_26098_draw_regime_retro.md) — "⭐26098复盘(8平/14创纪录):任九A版8/9断在唯一裸胆场1,B版9/9本可中¥7956净+6228——'免费期权'替代结构保险的失败+单票应最大化绝对命中率而非每元效率;高平regime连续四期(5/5/4/8平);弃平表达连死;桑托斯0:0平胆正样本"
- [`zucai_26098_prescription_vs_ticket`](zucai_26098_prescription_vs_ticket.md) — "⭐2026-08-01 26098 复盘（8平之夜）：判决表处方 12/13，实际钱票任九 8/9、胜负彩 7/13 全灭 ¥1376——处方与票面的裂口第二次被实证，且这次裂口就是全部亏损"
- [`zucai_26102_retro_insurance_allocation`](zucai_26102_retro_insurance_allocation.md) — "⭐26102 任九 8/9 断在唯一裸单(本菲卡 2:2);两个翻车候选二选一时保险发给了 fair 更低的波尔图(它赢了);记录为判断参考案例,不加新规则"
- [`zucai_26103_empty_position_predictions`](zucai_26103_empty_position_predictions.md) — "⭐26103 空仓(判读层非空仓,14条Read已入库)+四条事前登记的可证伪预测:o条裁定/p条翻车档修正/三个崩坏锚/两条偏移Read——8/12 开奖后逐条核"
- [`zucai_26103_full_retro`](zucai_26103_full_retro.md) — "⭐26103 终局复盘:判决表处方A首次14/14全板扫清;实票8/9断在'A级排除把握'3进2(第五个更好的理由,audit仅WARN);同价¥864反事实=丢场11补场14即9/9;已决领先方90'正路跌至1/4(j条再获两正样本);o条分型降级为倾向(持平2/3平,1球差6/8分胜负)"
- [`zucai_26103_night1_retro`](zucai_26103_night1_retro.md) — "⭐26103 首夜复盘(欧冠7场):票面5/5存活;总分持平次回合 2/2 开90'平、1球差次回合 5/5 分出胜负——o裁定获最强验证;我的'领先方接受平'保险建议 0/2;26102 奖金回填 ¥21,018(我估中位区,错3.3倍)"
- [`zucai_26104_decision`](zucai_26104_decision.md) — "26104(2026-08-14 截止)构票决策:M1296折中版¥1296 P21.3%,用户显式豁免回撤刹车;门槛¥6,097=中位0.95×(两个月首次落中位下);3条偏移Read(场7/8/9)+场12翻车场第二连测;5条待验预测在 26104-rx.json"
- [`zucai_26104_retro`](zucai_26104_retro.md) — "⭐26104复盘:处方A连续第二期13/14而所有票版同死于场1牌照单选(2:2,失败通道被事前点名);anchor_shield_out签名高分平第三连(兰斯3:3);最便宜9/9=¥768钥匙是1:31;牌照单选2/3待裁定;刀序2/4=砍抛硬币就是抛硬币"
- [`zucai_26105_retro`](zucai_26105_retro.md) — "⭐26105复盘:用户票8/9与处方A 13/14同断于场3(我的'本体信心第一名');用户曾提议的C换血版9/9被我以P支配论否决;shield旗方向0/5整批回归;判大3/3全中;30逻辑2/2;顺板夜全锚兑现两翻车点未翻"
- [`zucai_26106_retro`](zucai_26106_retro.md) — 26106复盘:用户双票9/14与6/9全断在压缩处;草案反事实8/9唯一断腿又是双选被排面(连续第四期);shield签名高分平第4例(阿贾克斯2:2);顺钱流砍腿的钱流错误正样本(阿森纳)
- [`zucai_26108_retro`](zucai_26108_retro.md) — 26108复盘:被排第三面第六连(场12双10排主24.6%开出)+shield方向0/6+弃平三处全活的26098反例+帽内无合规结构赛后穷举证实
- [`zucai_26109_retro`](zucai_26109_retro.md) — "26109复盘:被排面七连(三断全是排面,场9事前已登记观察)+牌照净线2/2確立+r3执行漏洞(处方双选的排面不触发先例检查)+K1两偏移全败Brier差于市场+悬置夹心3/4未赢"
- [`zucai_26111_process_and_backlog`](zucai_26111_process_and_backlog.md) — 26111 首个 schema14 实战期的过程要点与工程优化待办（结算后并入 retro）
- [`zucai_26112_retro`](zucai_26112_retro.md) — 26112复盘——用户行权双票-¥688,门方向对但判因错(奖金锚n=3窗10倍低估);净线牌照首败(贴线60.7);被排面链复发;排平判断与胆面判断完全脱节
- [`zucai_26113_retro`](zucai_26113_retro.md) — "26113复盘——U1024断三腿-¥1,024全是被排面且赛前已点名;开季升班马刀穿双选;旗指平零兑现;两大改革提案(开季regime/旗响应)+砍腿序教训\"识别≠行动\""
- [`zucai_26114_retro`](zucai_26114_retro.md) — 26114复盘——任九7/9(-¥896);claude改买面违反自己当天立的C8致断腿;C11虚假方向带立法当天兑现;C9/C10首次过度保守;我的原始选场本是9/9
- [`zucai_26117_in_progress`](zucai_26117_in_progress.md) — "26117夜账(2026-09-05):赛果0 3 1 1 0 3 3 0 0 1 3 3 0 1;S1_512死于场6贝蒂斯1-0皇马+场8巴黎1-2摩纳哥(两个被排活面全开),全包6/8的S3/Y1/X1与用户U576票全部9/9;26116官方任九¥22,944(硬夜);26115九全对¥1
- [`zucai_26118_in_progress`](zucai_26118_in_progress.md) — "26118(截止2026-09-05 21:00,14场09-05夜)SOP进度——首版C_1152(1单6双2包,P 27.2%)待用户裁ADJ-1刹车/ADJ-2场3曼城/ADJ-3场11国米/ADJ-4场12罗马;X_864(曼城裸单override)P 28.9%部署门PASS;新版RUL
- [`zucai_26118_retro`](zucai_26118_retro.md) — 26118复盘(2026-09-06)：三票¥1,272全灭，死于唯一牌照拜仁0-0(C9在82锚兑现)+被排面不来梅主胜(H2H判死)+拉科客胜；两次临场换面0/2；SOP迭代=死亡三证/临场只加面/崩塌双列/四表共振B5c
- [`zucai_26119_retro`](zucai_26119_retro.md) — 26119复盘(2026-09-07)：硬币板赛果1 3 0 0 3 1 1 1 0 3 1 1 0 0；X2p 8/9死于马赛裸3(无方向旗场未按C6全包)；C12平局带4/5、shield指平3/4、C14排除2/2开出；26118官方任九¥75,521
- [`zucai_26120_in_progress`](zucai_26120_in_progress.md) — [已结算,见 zucai_26120_retro] 26120 终版=用户自构 J864（曼城0/雷克斯汉姆3 两胆；AEK/南安 31、西汉姆/纽卡 01；皇马/布莱克本/加的夫 全包；¥864 P 10.41%，ADJ-10/11 evidence_rejected）；主循环线 R9_768/H
- [`zucai_26120_retro`](zucai_26120_retro.md) — "26120 复盘（2026-09-09）：极热板任九 ¥145；主循环 R1/R7/R9 9/9 仍净 −1,391；用户 J864 8/9 死于雷克斯汉姆裸 3（主循环 31 意见被证实）；被排面连锁双选口径首断、C14 0/3 开出；我的\"逻辑压价格\"偏移 0/2；大名字带洞正路 6/6 
- [`zucai_26121_in_progress`](zucai_26121_in_progress.md) — 26121（截止 2026-09-09 22:00，两夜欧冠 MD1 ×11 + 联赛杯 + 葡超 ×2）进行中：强锚板，牌照候选巴萨/巴黎/拜仁；首版 E_1458（三裸 + 六全包，P 69.5%，0E/0W）待用户裁档位；热板奖金警告
- [`zucai_26121_retro`](zucai_26121_retro.md) — 26121 复盘（欧冠 MD1 强锚板，2026-09-09 截止）：官方串 3 3 3 0 3 3 1 3 3 3 0 3 0 3，任九 ¥14 项目史最低；用户 U1 九裸单×50 倍 9/9(+600)、U2 ¥648 9/9(-634)；主循环 E_1458 未购亦 9/9；处方 14/14
- [`zucai_26122_in_progress`](zucai_26122_in_progress.md) — 26122（截止 2026-09-11 22:00，单夜 14 场：英冠/德甲/德乙×2/意甲/西甲/法甲/法乙×5/荷甲/瑞超）进行中：硬币板，牌照仅 AZ 82.2；其余 13 场全包或丢；用户终版 T1 ¥576+T2 ¥144 防火锅(场7互斥,联合P7.3%,试玩待确认);主循环 V1_1
- [`zucai_26122_retro`](zucai_26122_retro.md) — 26122 复盘（2026-09-11 冷板，模态仅 7/14）：AZ 82.7 平威廉二世＝≥65 牌照第二败，与 26118 拜仁平沙尔克构成「强锚×升班马＝平局 2/2」画像；四票全灭于两个共享被排面（C15 首个前瞻样本即开出）；竞彩 J1 4串1 全中 +277 使当日竞彩净 +98；用户
- [`zucai_26123_in_progress`](zucai_26123_in_progress.md) — 26123（截止 2026-09-12 21:00，欧洲周六单夜 14 场：英超×7/德甲×5/意甲/西甲）进行中：中性板，牌照仅皇马 84.4（四问 3.5/4）；切尔西/多特 ≥70 带 shield＝p 条翻车候选；德甲 MD3 三处 C9；13 场全包或丢；首版 V1_1152 P24.3%
- [`zucai_26123_retro`](zucai_26123_retro.md) — 26123 复盘（2026-09-12 极冷板，7 平/14、模态 4/14 vs 隐含 7.0）：处方 14/14 而票面 8/9，守序 K0 实走 9/9；唯一死点是场4 伊普斯客胜 24.2（买方差档，我排名第 1 的单选本体主场输球）；预测 10✓/1✗；当晚入码的三条新规各得一个反向首测
- [`zucai_26124_in_progress`](zucai_26124_in_progress.md) — 26124 终版组合=M_2592(0E/4W,P50.8%);帽内天花板37.4%且必须裸押里斯本;帽内+不裸里斯本=数学无解
- [`zucai_26124_retro`](zucai_26124_retro.md) — 26124复盘·处方14/14连续两期全对;⛔锚方PASS/FAIL「最强单因子」已被26128闭环(n=70,R≈0)推翻;平局本体排序1/4=零增益;C9连续两期证伪且反样本全在MD4-6;后防单元谓词事前3/3但被用反方向
- [`zucai_26127_retro`](zucai_26127_retro.md) — ⭐26127复盘·hot板三连;试玩9/9而我严格裁决=空仓第三期;脆锚(FAIL/③b)3/3全正路→FAIL是"洞已定价"标签非翻车器;S333本体序9/9,S342降双硬币恰死于研究点名的场7 0-0;新立strict_ruling_vs_override链
- [`zucai_26128_retro`](zucai_26128_retro.md) — ⭐26128 复盘：实票 S333 ¥432 → 7/9 −¥432（断场3 被排面 12.6% + 场14 conf3 裸单开平，两处门都点过名）；四条闭环检验全部零残差；更正『严格空间帽内零解』（门的代价=P 31.4%→6.9%）；语料 v2 并入竞彩共 952 行并当场打中 C11 带错位
- [`zucai_26129_retro`](zucai_26129_retro.md) — ⭐26129 复盘：冷板模态 6/14、平局仅 2；四票全灭 −¥1,164；rx 11 条断言 9✓2✗（S1 七裸单只中 4、R3 场4 开平推翻「丢场4换场8」权衡）；18:30 位移复核首次事前命中死点（场11）；F9 首期入账 belief≡prior、Brier 相对市场精确为 0
- [`zucai_26130_retro`](zucai_26130_retro.md) — 26130 超时空仓；13/14 张候选票死于同一场；唯一 9/9 是崩塌口径合规票
- [`zucai_26132_retro`](zucai_26132_retro.md) — 26132 复盘——两张任九都 8/9，死点都是研究点名要保平却裸单；同期 0925 竞彩六张全灭；26131+26132 连续两期实票全灭触发刹车，Jun 行权维持注金
- [`zucai_26133_retro`](zucai_26133_retro.md) — 26133 复盘——两票全灭 −¥816，死于两张票共享的两条裸单（场4 冰岛平、场13 德国负）；26131-26133 连续三期全灭，brake_override_26133 记负样本；判断层 vs 市场偏好但 CI 含 0；修了赛果桥两个静默 bug
- [`zucai_26136_retro`](zucai_26136_retro.md) — 26136复盘·主单8/9只死西汉姆平、副单7/9、胜负彩11/14，−¥784；过程错误＝怕西汉姆平却把保险放在副单（同价改主单可9/9且整体更优）
- [`zucai_26137_retro`](zucai_26137_retro.md) — 26137复盘·三张¥728全灭(主单7/9、胜负彩9/14、小票6/9)都死在场5拜仁平+场6霍芬海姆负；过程错误＝三票共享两条胆等于一注56%、我把69%的霍芬海姆写成「可以单选」且崩塌故事规则只用了一边；判断层Brier仍差于市场
- [`zucai_26138_retro`](zucai_26138_retro.md) — 26138 复盘定稿(2026-10-12 官方开奖)·三张 ¥800 全死在场 1 硬币双选 1·10 与场 2 共享裸单 2·0(45%，研究要保平)·开球前全组同死门 81% 兑现·机器任九初稿/刹车档 9/9 但任九单注只 ¥283(热板)净 +27/+155·系统 Brier 连续第四期不
- [`zucai_26139_retro`](zucai_26139_retro.md) — 26139 复盘(2026-10-13 08:40 媒体赛果，官方待 10:30)·¥662 四张全灭(任九 7/9、胜负彩 11/14、竞彩 J1/J2)都死在中间档 3·10/8·31 的排除面开第三面(25%/19%)·两条胆 2/9 全对·机器与 §7 所有版本同死·崩塌故事启发式 4/4 
- [`zucai_26140_packet_a`](zucai_26140_packet_a.md) — 足彩 26140 期（停售 2026-10-13 22:00）分析包 A 段已出齐并发布；10-13 凌晨按 Jun 点名补场 4/12 二研；待 B 定案桥/C 审票/D retro；关键读数与报告页链接
- [`zucai_26140_retro`](zucai_26140_retro.md) — 26140 复盘(2026-10-14 08:00 媒体赛果，官方待 10:30)·¥626 四张全灭都死在两条胆 6 国米 78(3-4)/8 拜仁 84(3-3)·连续四期全灭·六条件没许可的胆被 §7a 主形场数提成胆·翻车形状 10 处 5 平 5 负·单关许可证(洞在弱方)历史 n=42 
- [`zucai_26141_packet_a`](zucai_26141_packet_a.md) — 26141 分析包 A 段已出（10-13 22:05）·停售 10-14 22:00·冷板无正路胆·14·31 与 3·10 是仅有两条判断面·报告页 QovWBPfU4E67sPSq7kBbdw·待 B 定案桥
- [`zucai_26141_retro`](zucai_26141_retro.md) — 26141 复盘定稿(10-15 官方·任九 ¥491)·实购四张 ¥676 全死·G 8/9 只死在 D 档 4·10·Jun 草案 C、机器 G2/G3/主形/初稿/刹车档全部 9/9(规则 a 严格默认是空仓)·连续五期全灭
- [`zucai_26142_packet_a`](zucai_26142_packet_a.md) — 26142 分析包 A 三屏已出（2026-10-14 23:30）·14 场全欧联·停售 10-15 22:00·热板 nB=5 但规则 a 许可胆只有 7 本菲卡（5/6，F18 编码 none 打架）·机器默认空仓·行权版 2单7双 ¥256 P 14.3%·3 米兰系统 −14 是本期最大偏
- [`zucai_26142_retro`](zucai_26142_retro.md) — 26142 复盘定稿（2026-10-16 10:55 官方·任九 ¥611·止损余 ¥616）·实票 T1 ¥256 8/9 只死 13 NEC 1-1＝登记时死门第一条 28% 兑现·连续六期全灭·会中的版本全在「13 不排平」一格（R2 13·10 / 13·31 / M1+13 全包 ¥38
- [`zucai_26143_packet_a`](zucai_26143_packet_a.md) — 26143 分析包 A 三屏已出(2026-10-16 10:35)·14 场周五夜欧洲冷板·停售 10-16 22:00·系统 nb1/nC3/nD10 许可胆 0 → 机器默认空仓(连续第三期)·行权主形 2单7双 ¥256 P 4.3%·场 8/9 无头研究两次因 q4/无方向旗形式矛盾被拒收
- [`zucai_26143_retro`](zucai_26143_retro.md) — 26143 复盘(2026-10-17 媒体赛果 03113100010303·官方待出)·无实票＝机器默认空仓兑现(第三期)·死门全在 D 档硬币 3·4 开平、非 D 档热门单 2/11/13/14 四条全开·Jun 16:50 版 ¥288 8/9 最好、机器主形 6/9、刹车内 81 版仅 
- [`zucai_26144_packet_a`](zucai_26144_packet_a.md) — 26144 分析包 A 三屏已出(2026-10-16 18:30，提前一天)·14 场周六五大联赛半热板·停售 10-17 21:00·系统 nB4/nb3/nC2/nD5 许可胆 0 → 机器默认空仓(连续第四期)·行权主形 2单7双 ¥256 P 15% 与刹车档初稿一字不差·11 罗马 −7
- [`zucai_26144_retro`](zucai_26144_retro.md) — "26144 复盘(2026-10-18 两源赛果·官方待出)·三张实票 ¥838 全部只死在场 5 汉堡 1-0 斯图加特(硬币 23.5/23.4 排主＝死门第一条 24% 兑现)·T1 任九 8/9·T2 10/14·J1 3 腿中 回 ¥57·月止损 −6,000 已破 ¥165·M4「主形
- [`zucai_26145_packet_a`](zucai_26145_packet_a.md) — 26145 分析包 A 三屏已出(2026-10-18 01:40)·14 场周日五大联赛冷板·停售 10-18 20:30·系统 nB1/nb2/nC4/nD7 许可胆 0 → 机器默认空仓(连续第五期)·主形 2单7双 ¥256 P 7.26% 与刹车档初稿一字不差·13 洛里昂 −8/5 门兴
- [`zucai_26145_retro`](zucai_26145_retro.md) — 26145 复盘定稿(2026-10-19 官方·任九 ¥590)·T1 任九 ¥384 8/9 只死 8 尤文 0-3(排客 20·死法清单第 6 道)·机器初稿/刹车档/max-P 与预审 59 版全部同死 8·Jun 逆机器 4/4 对仍救不了·连续三期「结构检查全过、死在一格的面」·桥实际走
- [`zucai_26146_packet_a`](zucai_26146_packet_a.md) — 26146 分析包 A 三屏已出(2026-10-18 22:35)·**10-20 收尾：任九最有把握 W1 ¥384 25.0%/胜负彩全 V1 否决/§1 修订 V7/PM 无富勒姆型/竞彩 T1–T5 ¥50 参考·**T1 已登记 ¥384 18.84%·互补 W1b 同死 56.7%**
- [`zucai_26147_packet_a`](zucai_26147_packet_a.md) — 26147 分析包 A 三屏已出（2026-10-21 10:45）·欧联第三轮 14 场·停售 10-22 22:00·nA0/nB2/nb5/nC5/nD2 常态冷板·许可胆 1（5 勒沃 5/6）→ 机器默认空仓第七期·主形 W1 2单7双 ¥256 P 12.5%·研究 0 场逆市场 0 场
- [`zucai_26147_retro`](zucai_26147_retro.md) — 26147 复盘（2026-10-23 媒体赛果·官方待出）·Jun 实票 T1 任九 ¥384 7/9 + T2 胜负彩 ¥96 8/14 全灭 −480（赛后补登记·V2 行权·同死 2·0）·机器空仓第七期·帽内 19 版任九全部死在 2 萨格勒布 0（20% 排除面）或 7 平·唯一 9/9
- [`zucai_26148_packet_a`](zucai_26148_packet_a.md) — 26148 分析包 A 三屏已出（2026-10-23 09:25）·周五夜 14 场当日期次停售 22:00·常态冷板 nA0/nB1/nb3/nC5/nD5·唯一许可胆 3 斯图加特 5/6 → 规则 a 降形 1单8双 ¥512 P 10.5%（机器默认非空仓）·止损实余 ¥766·研究 0 
- [`zucai_26148_retro`](zucai_26148_retro.md) — 26148 复盘（2026-10-24 两源赛果·官方待出）·无登记票＝空仓·唯一许可胆 3 斯图加特 69 欧冠后 3 天六换 2-3 负＝六条件④靠「未官宣」记 ✓ 的错格·损耗台账当晚已标单边密集却没接进许可证·市场模态只开 5/14 平 6·M1 ¥288 7/9 死 3+14·W1 5/9
- [`zucai_26149_packet_a`](zucai_26149_packet_a.md) — 26149 分析包 A 三屏(10-23 20:05)→V2(10-24 10:40 售日刷新+两轮新 SOP)·周六五大联赛 14 场·停售 10-24 21:00·半热板 nA0/nB4/nb1/nC4/nD5·六条件④机械判把 1 阿森纳 5/6→4/6(欧冠后 2 天、首发与停售同刻)·许可
- [`zucai_26149_retro`](zucai_26149_retro.md) — 26149 复盘(2026-10-25 媒体赛果·官方待出)·开 `3 0 0 1 1 0 3 3 3 1 3 3 0 3`·五条热门单全开 3、四场 C 档双选(3/4/5/6)全开排除面(联合 0.3%)·Jun 两张实票 T1 ¥432 8/9 死 6·31、T2 ¥256 8/9 死 5·3
- [`zucai_26150_packet_a`](zucai_26150_packet_a.md) — "⭐26150 分析包 A 三屏已出(2026-10-25 01:45)·周日五大联赛 14 场含国家德比·停售 10-25 21:30·冷板 nA0/nB2/nb3/nC3/nD6 非硬币 8 场·六条件许可胆 0(五个 B/b 热门全漏球、12/9/6 欧战后 3–4 天名单停售后 ④ ?)→机
- [`zucai_26150_retro`](zucai_26150_retro.md) — 26150 复盘(2026-10-26 媒体赛果 13/14·14 巴黎-里昂改周二 03:30·官方待)·开 `0 1 0 1 3 0 1 3 0 0 1 3 0 ?`·翻 7/13 翻车面写中 5/7·Jun 三张 ¥768 全死(T1 8/9 死 7·30 开平、T2 5/9 三客胜单 0/3
- [`zucai_26151_packet_a`](zucai_26151_packet_a.md) — ⭐26151 分析包 A 三屏已出(2026-10-27 10:25)·周二亚冠 4 + 德国杯 6 + 意甲 3 + 瑞超 1·停售 10-27 17:30·热板 nA0/nB6/nb0/nC3/nD5 九场恰好 6B+3C·六条件许可胆 0(13 罗马 4/6 最高，Svilar/Koné 缺)
- [`zucai_26151_retro`](zucai_26151_retro.md) — ⭐26151 复盘(2026-10-28 08:40 API-Football 14/14；**官方 11:40 开奖一致·任九 ¥2,888·胜负彩一等 ¥848,997·`retro encode` −480 已入记分牌·三张实票 settle 已结 → 本月 −9,170 无待结**)·开 `
- [`zucai_26152_packet_a`](zucai_26152_packet_a.md) — "⭐26152 分析包 A 三屏已出(2026-10-28 09:20)·周三英联杯 5+意甲 6+瑞超 3·停售 22:00·冷板 nA0/nB1/nb1/nC6/nD6·许可胆 0(12 哈马比 4/6 最高)+止损已触发 ⛔ −8,690+刹车档 → 机器默认空仓·字典 W2 2单7双 ¥25
- [`zucai_26153_packet_a`](zucai_26153_packet_a.md) — "26153 分析包 A 三屏已出(2026-10-29 23:20)·周五英冠/德甲/德乙2/西甲/法甲2/法乙5/葡超/挪超·停售 10-30 22:00·中冷板 nA0/nB3/nb1/nC4/nD6·许可胆 1(6 巴黎 5/6)·止损 ⛔ 实质 −9,429+刹车档→机器默认空仓·字典 W
- [`zucai_26153_retro`](zucai_26153_retro.md) — "26153 复盘(2026-10-31 10:20 媒体赛果 14/14·官方待)·开 `3 3 3 0 0 0 3 0 3 0 1 3 0 3`·模态 9/14·Jun T1 ¥384 8/9 + T2 ¥108 7/9 同死 5 比利亚雷亚尔 0-1 西班人(14% 面·B 2/6 锚方 fa
- [`zucai_26154_packet_a`](zucai_26154_packet_a.md) — 26154 分析包 A 三屏（2026-10-31 10:55）·周六五大联赛 14 场停售 22:00·许可胆 2（14 巴萨 A、13 贝蒂斯 5/6）→ 机器默认字典 W2 ¥256 P 11.92%·26153 媒体赛果 Jun T1/T2 全死 −492
- [`zucai_26154_retro`](zucai_26154_retro.md) — 26154 复盘(2026-11-01 07:10 API-Football 14/14·官方待)·开 3 3 3 1 3 1 0 0 0 1 0 3 3 3 模态 8/14·Jun 空仓无桥·机器默认 W2 8/9 死 6 硬币格排平·W2r(研究 cover)与初稿 D0 9/9·翻车面面对 5
- [`zucai_26155_packet_a`](zucai_26155_packet_a.md) — 26155 分析包 A 三屏(2026-11-01 08:40)·周日 14 场停售 21:30·冷板 nA0/nB1/nb1/nC3/nD9·许可胆 1(5 拉齐奥 5/6 名单 21:00 停售前可见)→机器默认并排 W1 1单8双 ¥512 P 7.01% 或空仓·9 毕尔巴鄂两份研究打架·国
- [`zucai_26155_retro`](zucai_26155_retro.md) — 26155 复盘(2026-11-02 API-Football 14/14·官方待)·开 0 1 3 3 3 0 3 0 3 3 3 3 0 3 模态 12/14 冷板开热结果·实票 3 张 ¥600 全灭(赛后补登记)·初稿与字典 W1 同死 2·30 开平·9/9 只有包住 2 的 W1q/m
- [`zucai_26156_packet_a`](zucai_26156_packet_a.md) — 26156 分析包 A 三屏(2026-11-02 10:20)·周一 14 场停售 22:00·半热板 nA1/nB3/nb2/nC1/nD7·许可单 1(9 本菲卡 A)→机器默认 W1 1单8双 ¥512 P 16.06%·并排命中装置 W1p(拉进的 D 档 2 改包) ¥768 21.69
- [`zucai_26156_retro`](zucai_26156_retro.md) — "26156 复盘(2026-11-03 08:40 初稿·11:47 官方结账)·开 `0 0 0 3 0 3 0 1 3 1 3 1 3 0` 模态 8/14 翻 6·任九 6,268 注 × ¥1,471·**T2＝机器初稿 D0 原样 9/9 派 ¥1,471，三张足彩 ¥768 净 +70
- [`zucai_26157_packet_a`](zucai_26157_packet_a.md) — 26157 分析包 A+复盘(11-04 08:10 API-Football 14/14·官方待)·开 3 0 3 1 0 3 3 0 0 0 3 3 3 1 模态 9/14·T2 ¥384＝机器初稿 D0 原样 9/9 连续第二期·T1 ¥288 死 9·3 D 单·T3 胜负彩 10/14·字
- [`zucai_26158_packet_a`](zucai_26158_packet_a.md) — 26158 分析包 V1(11-02 22:52)→V1.1(23:25 校准·空仓)→**V2(11-04 11:39 售日重研 14/14)**·亚冠2+欧冠8+英冠3+巴甲1·停售 11-04 17:30·板型 nA1/nB2/nb2/nC7/nD2 半热板·**机器默认 W1 1单8双 ¥5
- [`zucai_26158_retro`](zucai_26158_retro.md) — 26158 复盘(11-05 官方 12:39 关账·任九 ¥2,858 冷)·开 1 1 3 3 0 3 0 0 0 3 1 3 0 3 模态 8/14·账上空仓 encode 已跑·W1 ¥512 事后 6/9 死 3·11·12（单 14 边线翻转对了、死在三条双）·D0 V2 7/9·丢光C
- [`zucai_26159_packet_a`](zucai_26159_packet_a.md) — 26159 分析包 A 三屏（11-04 17:30 提前一天）·周四欧罗巴联赛阶段第 4 轮 14 场·停售 11-05 22:00·首发全在停售后·板型 nA1/nB2/nb2/nC6/nD3 半热板·**机器默认 W1 1单8双 ¥512 P 14.63%（单 10 本菲卡 A 档字典全单，六
- [`zucai_26159_retro`](zucai_26159_retro.md) — "26159 复盘(11-06 官方关账·任九 ¥54,383×198 注·提交 d4e9bd03)·开 0 3 1 0 3 1 0 3 0 3 3 0 0 0 模态 7/14·三个 B/b 主队 1 米兰/13 勒沃/14 桑德兰 同晚输（联合 0.17%）·实票 7 张 ¥1,178 全灭（T2
- [`zucai_26160_packet_a`](zucai_26160_packet_a.md) — 26160 分析包 V1(11-05 14:10 提前一天)→**V2(11-06 11:35 售日重研 14/14)**·周五欧洲联赛日 14 场·停售 11-06 22:00·V2 板型 nA0/nB1/nC7/nD6（13 法马利康 45.3→44.4 掉 D）·**14 哈马比六条件 5/6
- [`zucai_26160_retro`](zucai_26160_retro.md) — 26160 复盘(11-07)·开 33313 31333 01 33·主胜 10/14 P 3.1%·实票 3 张 ¥720 全灭(T3 5/9)·任九 ¥17,707·买前未预审、复盘才补登·机器默认空仓·27 版任九无一 9/9·max-P 8/9·26161 因此进刹车档
- [`zucai_26161_packet_a`](zucai_26161_packet_a.md) — 26161 分析包 V1 指针(11-07 01:06 提前 20 小时·周六四大联赛 14 场·停售 11-07 21:30)·半热板 nA1/nB3/nb2/nC5/nD3·机器默认 W1 ¥512 17.83%(单 1 阿森纳 A 档 4/6，严格读空仓)·替代 W1·14全 ¥768 22.
- [`zucai_26161_retro`](zucai_26161_retro.md) — 26161 复盘（11-08 09:40；14:07 官方对账，任九单注 ¥681）：开 31330133103111 一二三赔 7/3/4；W 一族八形同死 3·10，丢光 C ¥54 与 max-P 9/9；空仓无票；三条结构结论与待签提案
- [`zucai_26162_packet_a`](zucai_26162_packet_a.md) — 26162 分析包 V1 指针(11-07 16:50 提前 28 小时·周日英德意西 14 场·停售 11-08 21:30)·冷板无胆 nA0/nB1/nb3/nC9/nD1·许可单 0→机器默认空仓·⛔刹车档(空仓期不打断)·字典 W2 ¥256 7.82%(单 13、6 未许可)·替代 W2
- [`zucai_26162_retro`](zucai_26162_retro.md) — 26162 复盘(11-09 官方已关账)·开 00310330031330 模态 11/14 热结果·T2 任九 ¥512 9/9 但官方单注 ¥132 净 −380（模型估 ¥284）·T1 9/14·全日 −794，11 月净 −2,805·九形 9/9 只有 D0 7/9·结论：钱在价格不在
- [`zucai_26163_packet_a`](zucai_26163_packet_a.md) — 26163 欧国联 14 场分析包，V2（11-10 复核）——4 西班牙掉出 A 档，许可单只剩 5、11，机器默认 W2 2单7双 ¥256；报告页与售日复核待办
- [`zucai_26163_retro`](zucai_26163_retro.md) — 26163 复盘(11-14，官方未出)·开 10303330033011 模态 10/14·实票 5 张 ¥954 开赛后补登未预审·T4 任九 ¥192 9/9（＝初稿 D0 ¥48 加 5、11 两条白防双）其余四张死 3·7·10·机器任九形除丢光 C 全 9/9、规则 a 空仓错过·11-
- [`zucai_26164_packet_a`](zucai_26164_packet_a.md) — "26164 分析包（11-13 提前一天，国家队窗口 13 场欧国联/友谊赛 + 巴甲）·停售 11-14 19:30·8/9/10 场缺正式报价，整期初稿/主形未出，packet-check 未齐全·许可单 0 默认空仓·期前定额 ¥800/¥1,600·Jun 定缺价「等售日备料」不用辅助价"
- [`zucai_26164_retro`](zucai_26164_retro.md) — 26164 复盘（11-16 官方关账）·开 30330330133301 任九 ¥1,591·无票空仓·九条默认双死三条全开最小面·重研收窄新增错 3·唯一会中的是超帽早版 max-P·计数账积压提案 P-090f8ff0
- [`zucai_26165_packet_a`](zucai_26165_packet_a.md) — 26165 分析包 V4 售日复核（11-16 11:00，赛前终稿）·停售 11-16 22:00·半热板 nB3/nb1/nC6/nD4·5/6 两条（4 冰岛 B、7 斯洛文尼亚 b）·机器默认空仓（字典字面读），宽读 2单7双 ¥256 9.89%·九场 4/14/6/7/2/8/11/5/
- [`zucai_26165_retro`](zucai_26165_retro.md) — 26165 复盘（11-18 官方关账）·开 13333303301310 最大面 10/14·任九 ¥117（131 期第 5 低）·实票三张全中净 +9,367（T2 胜负彩 14/14 一等 1+二等 7 注 ¥9,709）·并排九形全 9/9 但无一回本·胜负彩派奖代码已修·11 月净 +5
- [`zucai_26166_retro`](zucai_26166_retro.md) — 26166 复盘（11-22 官方关账）·开 10303330330330·任九 ¥66,431·实票 3 张全灭净 −730·T1 8/9 只死 1 拜仁双 30 开平（排的不是最小面）·机器形全 7/9 死 1·3、4·3·中奖后不加码线实为 ¥814 不是 ¥576·提案 P-611b2b61
- [`zucai_26167_packet_a`](zucai_26167_packet_a.md) — 26167 分析包 V1（11-21 售日当天 11:10）·停售 11-21 周六 22:00·常态冷板 nA0/nB2/nb4/nC5/nD3·许可单 1 条（6 阿森纳 b 档 5/6）→机器默认空仓·参考形 2单7双 ¥256 11.56%（单 9、13 未许可）·14:00 位移复核与 2

## 工程、实验与治理的阶段记录（65 条）

- [`aoci_evaluation_2026_10_08`](aoci_evaluation_2026_10_08.md) — AOCI-CODE 适配评估（先改造后索引）+ 第二轮瘦身已执行并进 main（2026-10-08，f02897aa）；剩余待决项
- [`app_layer_hardening_2026_09_17`](app_layer_hardening_2026_09_17.md) — 2026-09-17 应用端六项改造已并入 main(bb98cbe)：裁决单/两段式穷举/判读桥/C18跨渠道/前提卡/状态页；另修票级ERROR无法登记与无方向旗不查词典两个真 bug
- [`architecture_doc_2026_10_02`](architecture_doc_2026_10_02.md) — ⭐docs/ARCHITECTURE.md 是现役结构的权威总图（2026-10-02 起）：定位、14+3 定时任务时序、判断层与 rubric、出票审票、RSI 状态机与闭环、Dream/gym、数据对象、全量分析证据链、工程流程、文档地图；10 张 Mermaid 图都经 mmdc 渲染校验
- [`c7_two_layer_split_first_positive`](c7_two_layer_split_first_positive.md) — C7 活先例的概率层已证伪、事实层是否决位——2026-09-19 周六029 是这个区分的首个正样本，别拿它复活概率主张
- [`choice_ledger_26136_2026_10_10`](choice_ledger_26136_2026_10_10.md) — 26136「有一版中了」复盘结论与选择账(2026-10-10)：事后能中的版本不是信息；买的票事前 P 最高；选择账攒期数才读
- [`corpus_v2_enrichment_2026_09_22`](corpus_v2_enrichment_2026_09_22.md) — "2026-09-22 语料 v2 扩到 1,578 行——新增判读文件 lane、内核 forecast lane、titan007 终盘采集器；样本清单文档在 docs/superpowers/evidence/2026-09-22-experiment-sample-inventory.md"
- [`dead_face_zeroing_conflict_2026_10_12`](dead_face_zeroing_conflict_2026_10_12.md) — 26139 场 10 首次触发「研究三证 3/3 判死面 → belief 清零」（2026-10-08 B2 口径，竞彩/足彩两侧）；与宪法 §2（死亡三证非出票前提、拨动 ≤15pp）冲突；当期用主循环 judgment-v1 绕过，代码口径待 Jun 裁
- [`decision_ontology_design`](decision_ontology_design.md) — "2026-07-06 第一性原理重设计定稿+2026-07-07 实体层增补——决策本体系统(九对象+五动词+Brier/CLV双轴+因子生死+Factor.scope/Team/League 实体层),spec 完全自包含"
- [`deep_think_conclusion_must_be_encoded`](deep_think_conclusion_must_be_encoded.md) — 26133 德国/荷兰——12:29 深想轮判对（同组交叉：荷兰压制德国、希腊压制塞尔维亚→弃德国单选），13:23 压成本时被我按模型 P 反转回德国裸单，终票死于德国 0-1；结论只活在聊天里、belief 只挪 3pp，重优化时自然消失
- [`defense_width_2026_11_07`](defense_width_2026_11_07.md) — 防御宽度与资金预筛：场数上确实防过头，但 7-8 场不能当规则；实票防错位置；规则 a 回退把热板推向 1单8双 待 Jun 裁
- [`design_series_2026_10_01`](design_series_2026_10_01.md) — 2026-10-01 设计层改造系列（Jun 批准按序）：①停用 OpenClaw GPT 平行判断链 ②判断唯一事实 P0/P1 已落地(schema 47, judgment project, override 即 revision; P2–P4 等一周比对) ③真票 register 入内核账
- [`dream_rsi_discovery_harness_review_2026_09_22`](dream_rsi_discovery_harness_review_2026_09_22.md) — "2026-09-22 Fable 全量复核 Dream-RSI Discovery Harness D0-D7 并落地 5 项后续；试点改称\"成本裁剪\"；第一个真实世界卡在 operator_v2 行权门"
- [`engineering_2026_09_11_twelve_item_hardening`](engineering_2026_09_11_twelve_item_hardening.md) — 2026-09-11 工程包：实票登记(betslip)/候选穷举/判读桥/身份映射/C15+四问③拆分/记分牌一键镜像/热冷板分档 全部落地；并修掉 FAILED 幂等键挡住修正重试与 store-ids 按 fair 反查抢错身份两个真 bug
- [`experiments_intake_2026_10_25`](experiments_intake_2026_10_25.md) — 2026-10-25 Jun 批「都做·加速进样」后落地：N0 噪音地板登记并挂主指标 F14b（首账 n=15 观测 +38pp 低于地板 p97.5、不可区分）·`judgment draft` 固定出「参考·丢光C档形」并写进 SOP·新 launchd `jczq.research-pm` 
- [`f10_survived_no_deploy_2026_11_04`](f10_survived_no_deploy_2026_11_04.md) — F10 热门带 11-04 结账 survived(n=150 CI[+3.1,+16.5])·判断层永不能 rsi deploy·登记出口 packet_column:热门带 已自动生效·结构层 F10s 预筛不过地板(+9.2pp 地板 [-0.9,+9.8]，效应<10pp)→ 不登记·gym
- [`feedback_coding_disciplines_karpathy`](feedback_coding_disciplines_karpathy.md) — Jun 2026-10-08 要求学习 Karpathy 编码准则并用于开发与维护；按本项目改写的四条纪律 + 两个机械守卫
- [`feedback_crowd_money_direction_block`](feedback_crowd_money_direction_block.md) — 人群层必须标明「资金去的队伍」并查「富勒姆型」异常盘(2026-10-18 Jun)·已进 SOP：crowd polymarket --flow / 分析包 §1b / RUNBOOK B5d / CLAUDE+AGENTS 触发行
- [`feedback_license_q4_no_silent_tick`](feedback_license_q4_no_silent_tick.md) — 2026-10-24 Jun 批三条（26148 复盘讨论）：①六条件④「无欧战轮换」不许靠「未官宣」记 ✓——锚方 rest≤4 且上场欧战/杯赛且停售前无名单 → ④ 记「?」＝不成立，宁可多期空仓；②损耗台账先修覆盖（API-Football 全联赛日程按日落盘，愿付费回放）再谈判据；③「每条
- [`human_game_decisions_2026_10_06`](human_game_decisions_2026_10_06.md) — 2026-10-06 按人性博弈定案剩余待决项 + 落地四个纪律机制（止损/刹车预审否决、审票随票入账、理由先于开球、足彩初稿镜子）；F13 退役不立 F13b；K1 合并 κ≠逐项可读
- [`intelligence_os_m1_m6_merged`](intelligence_os_m1_m6_merged.md) — 2026-08-25 Intelligence OS M1-M6 全部并入 main；真实发布仍 BLOCKED，四个用户门待批
- [`iteration_design_2026_10_26`](iteration_design_2026_10_26.md) — 2026-10-26 无赛日两周盘点与迭代设计提案页（未执行）·三条断开回路：研究产出↔消费（r3 belief＝市场、因子 21/25 不可分辨、研究零遥测）/ 实验判决↔SOP 口径（22 实验 9 活全未到期、两周改四次口径、退役实验义务仍报红）/ 人的偏离↔代价（24 张带理由票 −5,99
- [`judgment_portraits_2026_09`](judgment_portraits_2026_09.md) — ⭐三张判读画像（正确单关/翻车/对手崩盘）的跨期整合，2026-09-12 Fable 二审定稿；每条带 n、机理、反例与 falsifier；用于构票前逐场对照，不是规则
- [`kappa_vs_outcome_2026_10_18`](kappa_vs_outcome_2026_10_18.md) — 两读 κ 与赛果首次结账(2026-10-18 Jun 追问·n=183 竞彩 10-05→10-17)·κ 与系统−市场 Brier/表态面命中相关 ≈0·κ 高的拨动不更准·κ 只量研究可读性，用在 K1 不进把握排序；顺带复核系统 Brier≈市场、读者 B 差市场 0.028、表态面 +6.
- [`knife_criterion_ontology_first`](knife_criterion_ontology_first.md) — "判断目标函数字典序(事实定面→P定结构→奖池只破平局),EV禁入决策层;砍腿=机制生死的事实检验,价格只作对抗质询;无安全尺寸(18.7%/20.2%小面照开)"
- [`legs_audit_gate_2026_08_11`](legs_audit_gate_2026_08_11.md) — "⭐出票前结构校验器 nutmeg decision-audit-legs:把「用新理由撤保险」从散文规则变成非零退出码;第四次同一死法后落地,自查比人工复核多抓2条"
- [`memory_ontology_sop_redesign`](memory_ontology_sop_redesign.md) — "2026-08-23 记忆×本体×SOP三位一体重构:四层记忆架构+四个新对象(Flag/Precedent/Adjudication/Prediction)+记分牌数据化+CLAUDE.md一拆三;P0已执行,P1-P3待批"
- [`nutmeg_concurrent_discovery_loop`](nutmeg_concurrent_discovery_loop.md) — Nutmeg 仓里有足彩 discovery loop 在并发写入，动 git 前必须确认其状态
- [`nutmeg_jczq_domain`](nutmeg_jczq_domain.md) — Project context for Nutmeg's daily Chinese Sports Lottery (竞彩足球) advisor + review pipeline
- [`ontology_kernel_v2_rebuild_progress`](ontology_kernel_v2_rebuild_progress.md) — Ontology Kernel v2 rebuild — Packages 1-5 全并入 main 且 Intelligence OS M1-M6 已在其上合并；唯余 launchd 复启等用户门
- [`ontology_tie_flow_rule_proposal_2026_08_12`](ontology_tie_flow_rule_proposal_2026_08_12.md) — ⭐本体第二次修订提案已写(未采纳):补Tie系列赛对象+身份解析前置(须赶Package 5 cutover前)+画像时效regime+TeamIntegrity快照+Rule生命周期;明确不建Player;检验标准=会不会改变Read或Ticket
- [`operator_workbench_rebuild_merged`](operator_workbench_rebuild_merged.md) — 2026-09-10 双泳道操作台重构（包1-13）已并入 main；生产仍 legacy_read_only，四道行权门未过
- [`ops_audit_2026_10_12`](ops_audit_2026_10_12.md) — "2026-10-12 运维体检：rsi loop 21/21 天零失败；14 个 launchd 全装载；两处红灯根因（F9 天平义务按足彩 match_id 排、Read 按竞彩 match_id 落 → 并集重叠场永不履行，sweep 每小时 exit 1；10-10 板 巴列卡诺 腰斩场未进
- [`ops_verdict_combos_hang_2026_10_25`](ops_verdict_combos_hang_2026_10_25.md) — day.verdict 第二步 research verdict 在周末大板被 SIGKILL(exit 137)/跑 19 小时的根因＝enumerate_combos 全枚举(23 腿×9 选项→5,900 万候选全留内存)；10-25 修：堆维护 top + max_pool=12 裁腿(ve
- [`overdesign_audit_2026_10_03`](overdesign_audit_2026_10_03.md) — 2026-10-03 过度设计审计 + 10-04/05 五波瘦身已全部进 main（nutmeg 116.6k→59.8k 行、命令 143→77、Dream 退役规则 v3 迁 gym、闭环 12→9 步）；研究入库只警告与审计门一组被自动模式拦下未做
- [`project_cleanup_and_daily_surface_2026_09_22`](project_cleanup_and_daily_surface_2026_09_22.md) — 2026-09-22 tag v0.4.0 封存 RSI 阶段；大清理删 227 跟踪文件（一次性脚本/死码/切换前文档/截图/Spec Kit 部分），plist 单一来源改 ops/launchd；每日使用方式 spec 已写待 Jun 裁 Q1–Q6
- [`public_daily_report_2026_10_26`](public_daily_report_2026_10_26.md) — "对外当日报告 `nutmeg day report`（2026-10-26 Jun「先从可迭代的当日比赛分析报告起步，方便分享到各平台；不做 app」）——一份数据出手机长页/长图/500网纯文本，重跑出新版，赛后自动加说中"
- [`recent_form_check_2026_10_16`](recent_form_check_2026_10_16.md) — "Jun 2026-10-16 提案「近期状态差的队本场难质变、越近越有参考价值」→ 403 天终盘回放 n=6,959 队次：状态差各口径相对终盘残差全部 CI 含 0（已定价）；递减权重无信号；唯一 CI 不含 0 的两格方向相反（热状态弱方被市场高估 ~4.6pp / 热门对热弱方 +9pp，
- [`renjiu_shape_dictionary_2026_10_12`](renjiu_shape_dictionary_2026_10_12.md) — 任九票形字典(2026-10-12 Jun 定)·包是唯一 CI 不含 0 的亏损装置·默认 2单7双·>9 场容错渠道不可购(V4)·足彩单票基准 400→800(日帽 2,000 入预审)
- [`replay_gym_2026_10_01`](replay_gym_2026_10_01.md) — 历史回放环境 nutmeg gym（2026-10-01 假期迭代 #1/#3）：134 板面日+42 期精确结算；验收门复现记分牌 −4,721；首轮锦标赛——帽内 max-P 竞彩 −27.6%/任九 −58%（CI 不含 0）、唯一正信号是 ≥0.70 大热但 n 小、换终盘 belief 无
- [`research_stance_contract_2026_09_23`](research_stance_contract_2026_09_23.md) — 2026-09-23 研究表态块 stance 已落地：分析员每场必押面/档/作废条件，A/B 类证据才能拨 belief（l 条算术入代码），max turns 重试一次；起因是 09-22 四场 Read 全抄市场「等于放掉」
- [`rsi_closed_loop_automation_2026_09_22`](rsi_closed_loop_automation_2026_09_22.md) — "2026-09-22 RSI 每日闭环运行器 `nutmeg rsi loop` 已实现并真跑（8 步 21 秒）；F3/F5/F9 前瞻结账适配器接入；plist 已写未装载（Jun 行权门）"
- [`rsi_experiment_persistence_landed`](rsi_experiment_persistence_landed.md) — "⭐RSI 实验对象已进内核(2026-09-19)：`nutmeg rsi status` 是 F1c/F2/F3/F4/F5 状态的唯一事实源；verdict 仅系统、deploy 仅人、原件全冻结；F1c 26125–26128 四期 gap 是永久事实；备料链/观察仪已自动接线"
- [`rubric_judgment_contract_2026_10_02`](rubric_judgment_contract_2026_10_02.md) — ⭐⭐判断 rubric r1 已落地(2026-10-02 Jun 批准)：研究层对固定类型化问题表逐项给概率+来源，stance.tilt 由 rubric 派生不再手写；读者 B(haiku)两读 kappa；逐项 T13 因子 + K1；loop 步 rubric_read；SOP RULEB
- [`rubric_tilt_vs_narrative_reversal_2026_10_12`](rubric_tilt_vs_narrative_reversal_2026_10_12.md) — 26139 场 12 瓦萨-赫火花首例：研究叙事/锚/表态全在客（face 0），rubric 事实项却只成立「客队长期伤缺（研究自注已在价内）」→ 派生拨动反向（主+2 平+3 客−5），belief 最大面被处方排掉；是契约按设计运行，不是 bug；读包时要查「拨动方向 vs 表态方向」
- [`rule_diet_2026_09_27`](rule_diet_2026_09_27.md) — 2026-09-27 规则瘦身——判断类规则按 T13 实测全部不再拦截出票（C1→INFO、C19→WARN），票面结构交帽内 P；F10/F11 事前登记；竞彩只放判断腿
- [`s1_d0_vs_dict_retro_2026_11_04`](s1_d0_vs_dict_retro_2026_11_04.md) — S1「冷板主形＝机器初稿 D0 vs 字典 W」回溯(11-04，36 期 26121–26157 官方奖金)：配对差 CI 全含 0（帽 400 +6,391 P 0.84；帽 800 +41 P 0.46；冷板 n=14 +2,038 P 0.64）→ 不登记为候选，只做 §2 并排计数；D0 
- [`sample_ledger_and_followups_2026_10_05`](sample_ledger_and_followups_2026_10_05.md) — 2026-10-05 夜 follow-ups 4/5/6/9/10/2 落地：前瞻样本账（只增不减）、语料去重三处修、样本养料盘点（n_min 多数会跨线）、读者 B 研究落盘即读、账房规则 v3 三行、preview-set、P2 门三处管道 bug、退役义务、R1 双身份
- [`searchlight_framework_review_2026_10_27`](searchlight_framework_review_2026_10_27.md) — 2026-10-27「AI 探照灯」对照+市场调研+方案页；P1–P3 已落地 commit 3c3fa9b4，P4 缓；宪法 §1「研究层消费者＝读包的人」已加（Jun 定，commit 9320b6e3）
- [`sfc_odds_rank_shape_2026_11_07`](sfc_odds_rank_shape_2026_11_07.md) — 胜负彩一二三赔个数预筛：121 期显示个数是价格的副产品不能选场，真正变量是奖池滚存；研究票不胜同注数市场票；未登记待 Jun 定
- [`signal_retention_2026_09_27`](signal_retention_2026_09_27.md) — 研究原件只读、主循环改判走 research override 记 overrides.jsonl、每次刷新重写 signals.md 供 Jun 人工裁决；首轮改判账 10 场合计 −9.77（冰岛 −14）
- [`slot_differentiation_2026_08_16`](slot_differentiation_2026_08_16.md) — "⭐两条判断经验(只入档不动SOP,反churn):①任九槽位差异化账——干净大热=低差异化降方差腿(人人都有),edge只住在翻车保险面与硬币全包里,'避开热门'是错药、'热门收下+钱花在差异化槽位'是对药;②干净单关生死的区分是不对称质量不是干净程度(3/5:活的全是'自身稳定+对手实名洞',死
- [`sop_first_pass_knife_2026_08_24`](sop_first_pass_knife_2026_08_24.md) — "2026-08-24用户定:SOP第一轮就要交\"砍腿后的首版实票\"+资金使用率分析,处方票价只作难度指数;3进2/2进1由我先裁,翻车/异常点标注\"我裁/需你裁\"分工"
- [`sop_r_clause_2026_08_16`](sop_r_clause_2026_08_16.md) — ⭐SOP r条落库(CLAUDE+AGENTS双副本同步):单关与砍腿裁决五款——勉强PASS按FAIL/废腿两检验(前提链+干净单)/排面双证(直接先例≠form)/叙述完整度≠概率(用户点名腿须单独重审禁P支配否决)/旗只测脆禁署名比分+对手牙口联判
- [`strength_v2_overhaul`](strength_v2_overhaul.md) — 2026-09-26 Jun 批准直接改造——判断层改为两队「强弱天平」，赔率降为噪声识别器，规则只留硬门 C1/C19，<5pp 不再归零，前沿按判断概率
- [`t13_factor_registry_and_prep_2026_09_22`](t13_factor_registry_and_prep_2026_09_22.md) — 2026-09-22 T13 因子注册表落地（20 审计码归 fact/probability/expression，propose 从不写权重）+ 假设批次1 + 记分牌解析器 + attempts.log 统一口；首跑全部 hold/propose_zero
- [`union_sample_pool_2026_09_27`](union_sample_pool_2026_09_27.md) — 2026-09-27 起每天的分析样本池 = 当天截止足彩期次（优先）∪ 竞彩板面；研究/Read/F9/本体全自动，R1 量覆盖率，预算仍 40 次/天
- [`weighted_evidence_framework`](weighted_evidence_framework.md) — ⭐判断层从"非0即1硬判据"改为"价格校正+收缩后的加权残差";42场实测下绝大多数规则归零,只剩4条有权重;规则必须先分成"概率权重"与"表达约束"两类
- [`white_line_money_rules_2026_11_08`](white_line_money_rules_2026_11_08.md) — 白防线与足彩人性纪律已实现（11-08 Jun 批）：白防线形并排、预警提醒、期前定额、两张上限、中奖后不加码、账房白防成本；规则 a 未改；未提交
- [`winrate_maxims_layered_legislation`](winrate_maxims_layered_legislation.md) — 2026-08-26 三金句（模糊/正确/节能）分层适用裁定＋三条 probation 条文入 RULEBOOK；性价比只许在部署门与第三序出现
- [`zucai_discovery_loop`](zucai_discovery_loop.md) — ⭐足彩判断闭环已落地(scripts/zucai_loop.py 8子命令,一转<30秒);首跑证伪「被排面链」并重构零假设=R_excl0意味判断力为零;判读层96%照抄市场,BSS与零无法区分
- [`zucai_model_calibration_2026_09_26`](zucai_model_calibration_2026_09_26.md) — 2026-09-26 校准复核——市场中段校准、60–80% 热门低估 6–8pp、<20% 冷门高估约 3pp；任九 P 模型偏保守，SFC 帽内 P 极小
- [`zucai_official_draw_source`](zucai_official_draw_source.md) — 用户指定的足彩开奖官方参考源——国家体彩通知公告页(lottery.gov.cn)，查胜负彩/任九开奖结果、中奖注数、单注奖金、销售额
- [`zucai_prep_lane_2026_08_10`](zucai_prep_lane_2026_08_10.md) — "⭐足彩备料定时链已建成但未启用:nutmeg zucai-prep 有期才干活、无期发心跳;刻意只出事实+确定性算术,判读留白(防初稿锚定)"
- [`zucai_rule_iteration_2026_10_23`](zucai_rule_iteration_2026_10_23.md) — 26147 对账后的规则迭代（2026-10-23）·V5 审票警告（包非硬币 / 博胆 >1）已入 review.py 只展示·桥后票 B1 trial 登记 + §5 ⑪ 桥后改动账·26136–26147 25 张足彩账 −5,365＝方差不是判断·三条提案待 Jun 签（止损余帽 / 胜负彩
- [`zucai_structure_lane_spec`](zucai_structure_lane_spec.md) — ⭐传统足彩专项（结构层）spec+10 任务计划已定稿(2026-09-19)，待实施；对象=当日足彩资金方案；face_status 三态；B5c 矩阵定级、不许太多全包；任九帽 ≤¥1,200 常设行权；GPT 交接提示词在 docs/superpowers/plans/2026-09-19-g

## 并入仓库文档后移出的四条

- [`feedback_dead_match_align_in_sop`](feedback_dead_match_align_in_sop.md) — 做法已写进 `.claude/commands/zucai-packet.md` §1e
- [`draw_signals_backtest_2026_11_06`](draw_signals_backtest_2026_11_06.md) — 结论已写进 `.claude/commands/zucai-packet.md` §1g 与 `docs/sop/OWNERSHIP.md` 第八节
- [`renjiu_selection_d0_2026_11_23`](renjiu_selection_d0_2026_11_23.md) — 任九选场回看读数（脚本当时没入库）；前瞻监测是 S2
- [`factor_mining_2026_11_10`](factor_mining_2026_11_10.md) — 五轮因子挖掘读数；脚本 `experiments/prescreen/2026-11-10-factor-mining*.py`

## 记忆里留了短版的 24 条（这里是改写前的原文）

`nutmeg_launchd_state`、`positioning_2026_10_01`、`project_tidy_up_2026_11_18`、`ai_app_focus_2026_11_19`、`super_agent_design_2026_11_16`、`zucai_26166_packet_a`、`zucai_26167_retro`、`zucai_26168_packet_a`、`zucai_26168_retro`、`zucai_crowd_notebook_2026_10_07`、`zucai_renjiu_flow_and_waf`、`decision_samples_v1_2026_10_19`、`entity_layer_ops_2026_08_05`、`frontier_survey_retrofit_2026_11_16`、`iteration_2026_11_23_signed_four`、`j1_league_ontology_2026_27`、`kernel_schema_baseline_2026_10_13`、`licence_conditions_review_2026_11_23`、`national_team_ontology_2026_10_06`、`polymarket_attention_cr2_f17_2026_10_09`、`rsi_design_audit_2026_10_19`、`sporttery_sale_open_not_waf`、`team_load_ledger_f16_2026_10_09`、`decision_web_product_surface`。

## 还没并入正式文档的独有句子

这些句子现在只在上面的归档原文里，值得并进括号里的文档；并之前先核对是否仍成立。

- 单场重跑研究的三个坑：先移走旧研究文件、`--budget` 大于已用次数、同一天只跑一个 run（`zucai_26140_packet_a` → RUNBOOK B3）
- 入库桥拒收后的手工绕行，手工入库后要手工 `rsi fulfill`（`zucai_26143_packet_a`、`ops_audit_2026_10_12` → RUNBOOK B3b）
- 手写对号表要先于 `research run`（`zucai_26155_retro` → RUNBOOK B4）
- 有明确害怕的场景时，先搜同价主单把它盖住，再和外挂副单比；选号页浅色格不是选中（`zucai_26136_retro`、`zucai_26146_packet_a` → RUNBOOK B9c）
- API-Football 赛果按日期拉全板再按联赛名过滤；`--results-file` 的键与字段（`zucai_26158_retro`、`zucai_26144_retro` → RUNBOOK B10）
- 「延期场若下期开奖前未补赛则按 310 全对计」——未对官方核实（`zucai_26098_prescription_vs_ticket`）
- `preview-set --alternatives` 不出每张的死法清单，要逐张单跑（`zucai_26159_packet_a` → zucai-packet §2）
- 三张判读画像全文（`judgment_portraits_2026_09` → RULEBOOK-archive）
- 胜负彩一二三赔三句读数（`sfc_odds_rank_shape_2026_11_07` → `evidence/2026-11-16-frontier-retrofit.md`）
- 「预测奖金以近期同冷度期为主」（`zucai_26165_packet_a` → `evidence/2026-11-17-prize-model-refit.md`）
- 26166「09:45 定时结算没结三张，原因没查」（`zucai_26166_retro`，待查项）
