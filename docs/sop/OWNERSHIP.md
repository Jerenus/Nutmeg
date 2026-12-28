# OWNERSHIP — 归属账（每条规则、阈值、做法是谁定的、凭什么、要改走哪条路）

> 2026-11-23 立。**只存这一处**；三件套、ARCHITECTURE、CLAUDE.md、AGENTS.md 只放指针。
> 本账不是规则原文。原文仍在 `CONSTITUTION.md`（原则）、`RULEBOOK.md`（规则）、`RUNBOOK.md`（执行）、`.claude/commands/zucai-packet.md`（分析包）与代码常量里；本账只回答四个问题：归谁、哪天定的、凭什么、要改走哪条路。
> 原文与本账不一致时以原文为准，并回来改本账。盘点方法与逐条的提交记录在 `docs/superpowers/evidence/2026-11-23-project-upgrade.md` 第 2 节。
> 守卫：`tests/test_wealth_pointers.py` 检查本账与三件套点名的证据文件、脚本与常量仍然存在。

## 怎么读

每条归到下面四类之一。类别决定改动路径，不决定这条规则对不对。

| 类 | 含义 | 谁能改、怎么改 |
|---|---|---|
| **甲 Jun 的个人考虑** | 风险偏好、金额线、阅读与表达习惯、他签字定下的取舍。不需要实证 | 只有 Jun。他说了就改，改数时在原文记下那一刻的账面（宪法 §4 的先例）。与证据冲突时两边都写，不替他改 |
| **乙 项目财富** | 有可复跑证据的结论（成立的和证伪的），以及由事故换来的做法 | 拿出比原证据更强的新证据，明写「这推翻了某日某条」，走判决协议或 RULEBOOK「九」的治理步骤，Jun 签 |
| **丙 在途的假设与纪律** | 还没有实证、正在计数或监测的。它现在约束动作，但不是有实证的预测主张 | 等它登记的那个数到了再读；到数之前不加码也不拆。提前改＝Jun 定 |
| **丁 过期的** | 理由已经不成立，或对象已经删除 | 建议删除或归档；涉及规则原文的由 Jun 改，改法见 `plans/2026-11-23-decisions-for-jun.md` |

「出处」一栏的写法：`Jun 定 / Jun 签 P-xxxx / Jun 批` 是他的原话或签字；`主循环` 是机器提案后被采纳；证据文件写仓内路径；`事故` 指 `INCIDENTS.md` 的条目。出处写「未记」的，是文档里查不到谁在哪天定的。

## 一、钱：注金、帽、止损、刹车

| 条目 | 现值 | 类 | 出处 | 代码 | 备注 |
|---|---|---|---|---|---|
| 月度止损 | 月净（含待结票按全损）≤ −¥8,000 → 停买到月底 | 甲 | 主循环 2026-10-01 提 3,000；Jun 10-11 改 6,000；Jun 10-18 20:15 改 8,000（宪法 §4 记了两次改数时的账面） | `bankroll.MONTHLY_STOP_LOSS_YUAN`、`STOP_LOSS_HISTORY` | 两次改线都在逼近或越线之后；这是事实记录，不是评价 |
| 止损触发的效力 | 预审记 ⛔（退出码 1），登记不拦 | 乙 | Jun 2026-10-06 授权「按最能考虑人性博弈的角度决策」；`evidence/2026-10-06-human-game-decisions.md` | `precheck.month_brake` | 「登记是事实，拦登记只会让人不登记」 |
| 实质余量口径 | 已结净值减待结实购票注金 | 乙 | 事故：26149 / 26150 两期报余 ¥766 实 ¥78（RUNBOOK B10） | `bankroll.with_pending`（守卫 `effective_room`） | 只许一处实现 |
| 足彩单票复式基准 | ¥800 | 甲 | Jun 2026-10-12 定 400→800（宪法 §4） | `bankroll.ZUCAI_SLIP_CAP_YUAN`、`zucai_draft.LEGACY_CAP_YUAN` | **预审里没有非刹车期的单票 ≤¥800 检查**，只作刹车基数与 26189 及以前的初稿帽（清单 K3）；26190 起初稿帽 ¥512（`zucai_draft.DRAFT_CAP_YUAN`，Jun 2026-12-24 同意跟 12-19 定额走），初稿刹车档随之是 ¥256，`issue_brake` 的单票 ¥400 没动 |
| 足彩两票合计 | ≤¥1,600 | 甲 | 宪法 §4；未记决定时刻（2026-08-25 建档时已有） | 无常量、无检查 | 只在文档层（清单 K3） |
| 日总帽 | 同一下单日所有渠道 ≤¥2,000 | 甲 | 宪法 §4 原数；2026-10-12 入预审 | `bankroll.DAILY_CAP_YUAN` | 预审否决，登记记 `DAYCAP` |
| 竞彩日帽 | ≤¥400 | 甲 | 宪法 §4；未记决定时刻 | `review(cap_day=400)`、`gym/policy.py` | 只用来算 V3 警告，没有否决（清单 K3） |
| 期级刹车 | 连续两期全灭 → 次期复式 ≤¥400、合计 ≤¥800 | 甲 | 宪法 §4；2026-10-06 改成预审否决 | `bankroll.issue_brake`、`BRAKE_*` | 早期行权两次都是负样本，累计多亏 677（RULEBOOK「八」）；10–11 月对照账里听钱的纪律（止损、刹车等）比实际少 43,104，主要是 26152 一期。两边都记 |
| 期前定额 | 开包前写下本期上限，只能收紧 | 甲 | Jun 2026-11-08 批（宪法 §4） | `bankroll.write_precommit` | |
| 常设期前定额 | 自 26180 起每期本期合计 ≤¥1,000；单票 26180–26184 ≤¥520，自 26185 起 ≤¥800（2026-12-14 Jun 改）；**自 26187 起胜负彩一张 ≤¥512、任九 1–2 张合计 ≤¥512、一期最多 3 张、合计 ≤¥1,024（2026-12-19 Jun「替换成新口径」，经协调会话转达；单票与合计走 `account standing --from-issue 26187 --slip-yuan 512 --issue-yuan 1024`，任九合计 `bankroll.renjiu_cap_check`，张数 `slip_group.tickets_per_issue`）**；不再每期问；刹车、当期承诺、刹车覆盖在时取更严 | 甲 | Jun 2026-12-07 会话内原话「预算不用每次都问我，每个月8000，每期 1000，单张最多520，按照这样定」（P-a8878d96 改签）；2026-12-14 Jun 拍板单票 ¥520 → ¥800，每期 ≤¥1,000、月止损 −¥8,000 不变（按 ¥800 帽补测票形：reports/2026-12-14-shape-difficulty-backtest.md §六） | `bankroll.standing_caps`、记分牌 `adjudications.precommit-standing`、`nutmeg account standing` | 数只在记分牌里，改数再写一次；「每月 8000」按现行月度止损线读，没有另设按投入算的月线。有了它，非刹车期的预审才第一次有单票与合计检查（补上 K3 的缺口） |
| 一期最多两张 | 第二张的增量 <3pp 视同一注 | 甲 | Jun 2026-11-08 批 | `slip_group.TICKETS_PER_ISSUE`、`SECOND_TICKET_MIN` | `zucai-packet.md` 桥上另写「<1pp 是一注」，两条线（清单 K4） |
| 同场不共排 | 一期买两张以上时，不在同一场里一起排掉市场概率 ≥30% 的那一面；预审记 ⛔「同场共排」、登记记码 `COEXCL`，不拦登记 | 甲 | Jun 2026-12-08 在 Orca 事项里对「要签这条承诺吗：一期买两张以上时，不在同一场里一起排掉概率 ≥30% 的那一面？」选「签」（P-5ca6bdc7；26177 复盘提议 2） | `slip_group.PACT_EXCLUDED_MIN`、`shared_excluded_pact_check` | 与 V2 共享排除面同一算术、同一条线（30%）：V2 是证据否决（乙，二节），这条是他自己签的承诺，改线只由他。计数 `tickets.shared_excluded_open` 回补到 26179：51/141 开出（38 期，按价期望 64.33） |
| 同一条未许可的单不出现在本期所有票上 | 一期两张以上足彩票时，任何一条未许可的单至少一张票给第二面；竞彩同场的胜平负腿也算票（11-30 追记）；同一场有一张票放了双就算守住（12-01 追记）。机器读法：带着同一场的票 ≥2 张、合起来只有一个面、这场按当期许可口径不许可＝破；预审与登记各报一行「本期承诺：守 / 破」，不是否决、不记码、不改退出码、不拦登记 | 甲 | Jun 2026-12-11 对 P-6b6f1c73 答「都可以」（26181 复盘后；提案 11-29 起草，26172–26175、26180 五期追记） | `single_pact.pact_lines`、`precheck.single_pact_lines` | 只看带着这一场的票：只在一张票上的单不算（12-01 追记没记 26175 场 4、9），没选这一场的任九票也不算给了第二面（12-10 追记把 26180 四张带场 4 的票同单 3 记作同一死法）。2026-12-15 落码；回放 26172–26175、26182 五期都是「破」 |
| 中奖后不加码 | 中奖后 3 期，合计不高于中奖前三期均投入 | 甲 | Jun 2026-11-08 批；依据 Jun 29 期实票（中奖后下一期均 ¥750，连亏 ≥3 期 ¥639） | `bankroll.POST_WIN_ISSUES`、`post_win_check` | |
| 胜负彩一期合计 | ≤¥512 | 甲 | Jun 2026-11-23 签 P-b3047174（≤¥100），2026-11-24 改签 ≤¥512（P-85fd1e02）；`evidence/2026-11-17-prize-model-refit.md`（常见复式真实回报 0.07–0.19） | `bankroll.SFC_ISSUE_CAP_YUAN` | 26190 起机器初稿按 ¥512 出（Jun 2026-12-24 同意，清单 K5 了结）；26189 及以前的初稿不重写 |
| 进球彩 | 只入账，进月净值与止损；不审票，不进期级刹车 | 甲 | Jun 2026-11-23 签 P-08b2406b | `betslip.JQC_CHANNEL`、`precheck` | |
| 探索预算 | ≤¥30/日，只给预登记实验 | 丁 | 宪法 §4（2026-10-01）；当时为 G1 设 | `account.EXP_BUDGET_PER_DAY` | G1 已退役，本月 0 张 `EXP:` 票；条款在空转（清单 K6） |
| 没入账＝没打 | 以登记簿为准 | 乙 | 宪法 §4；事故：账空则刹车失去输入（RUNBOOK B9c） | `betslip.register_slip` | |
| 白防线 | 一赔条件 ≥0.80 的双只提醒 | 丙 | Jun 2026-11-08 批；`experiments/prescreen/2026-11-08-white-line-regime.py`、`2026-11-08-white-defense.py` | `white_line.LINE` | 等 `shape.white_line` 满 10 期（现 8 期，3/8） |

## 二、审票：否决、警告、提醒

| 条目 | 现值 | 类 | 出处 | 代码 | 备注 |
|---|---|---|---|---|---|
| V1 期望回报率 | <0.5 否决；0.5–0.65 警告 | 乙 | 403 天回放（帽内 max-P 竞彩 −20%、任九 −58%）；奖金模型 `scripts/zucai_prize_model.py`；`evidence/2026-10-01-replay-gym.md` | `review.VETO_RATIO`、`WARN_RATIO` | 任九 V1 几乎不随票形变，只能当上界读（`evidence/2026-11-17-prize-model-refit.md`）；前瞻实票上没有分辨力。对照账：两个月里只听审票（V1 / V2 / V4）比实际少 3,087，见指标评估 |
| V1 任九税后口径 | ×0.96（近 30 期） | 丙 | Jun 签 P-6736c958（2026-12-02；11-30 曾到期落成「不做」，代码自 11-16 起一直在跑） | `pool_ev.TAX`、`review.py` | 清单 K1 已清（12-02） |
| V2 共享裸单 | 与已购票共享裸单 → 否决 | 乙 | 复盘：26122 四票联死 73.8%、26133 ≈60%、09-28 五票同死；回放里真票与机器的差额来自这类结构 | `review.py`、`slip_group.py` | 实购足彩票 68 张里 44 张带 V2；它现在描述的是买法，不是例外（指标评估） |
| V2 共享排除面 | 所有票同时排掉 ≥30% 的面 | 乙 | Jun 2026-10-14 批；26138–26140 复盘 | `slip_group.SHARED_EXCLUDED_MIN` | |
| V3 倍投 / 重注 | 倍数 >10 或单票 > 日帽一半，只警告 | 乙 | 26121 ×50 中过一次、26129 四票全灭；方向不一致所以只记录 | `review.WARN_MULTIPLIER`、`WARN_STAKE_SHARE` | |
| V4 任九 >9 场 | 否决 | 乙 | Jun 2026-10-12：渠道不可购（事实约束） | `review.py`、`betslip.RENJIU_PICK` | |
| V5 包非硬币、博胆 >1 | 只警告 | 丙 | `evidence/2026-10-23-26147-rule-iteration.md`（18 处包 7 处 <25%；博胆 n=5 死 5/5） | `review.PACK_MIN_FACE`、`BOLD_MODAL` | n 小，只展示 |
| V6 中了大约拿多少 | 只提醒 | 乙 | Jun 2026-11-13 签 P-f3689160；奖金模型卷积 | `review.py` | |
| 否决不拦登记 | 登记是事实，审票结论随票入账 | 乙 | 宪法 §6；2026-10-06 | `precheck.register_reviewed` | |
| 理由先于结果 | 开球后才写的偏离理由不进按理由的净值 | 乙 | 2026-10-06（宪法 §6） | `betslip.deviation_at`、`account.deviation_ledger` | |
| 新增否决项的门 | 先有回放或复盘实证，≥2 次独立样本 | 乙 | RULEBOOK「八」末 | 无（治理条） | |
| 买前先预审 | 收到未付款的选号先跑 `preview-set` | 甲 | Jun 2026-11-23 签 P-3448eeb5（不加硬门） | — | 11 月实购 44 张里开球前审过 15 张 |

## 三、许可、档位与默认动作

| 条目 | 现值 | 类 | 出处 | 代码 | 备注 |
|---|---|---|---|---|---|
| 档位线 | 系统最大面 A ≥80 / B 65–79 / b 57–64 / C 45–56 / D <45 | 乙 | Jun 2026-10-12 定；`evidence/2026-10-12-renjiu-shape-backtest.md` | `tier_edge.TIER_LINES`（守卫 `tier_lines`） | 口径定义 |
| 边线按低一档 | 线上方 ≤2pp 的场按下一档 | 丙 | 外部 3 万场标定去水误差 2–4pp（`evidence/2026-11-16-frontier-retrofit.md`）；Jun 签 P-2b35951f（2026-12-02；11-30 曾到期落成「不做」） | `tier_edge.EDGE_PP`、`read_tier_of` | 清单 K1 已清（12-02）；计数 `edge_licence_single` 1/1 |
| 许可：B/b 档否决项（26185 起） | 没有否决项就可单；否决项三条＝①–⑤ 全不成立（底部格）、锚方 fail、预警 ≥2（锚方 fail / 崩塌候选 / 轮换窗口任两项）；没有否决的按市场 P 从高到低取主形要的条数；①–⑤ 全成立标「强」 | 丙 | Jun 2026-12-14 拍板「直接改成否决项规则」（不先跟踪）；证据 `.nutmeg-data/reports/2026-12-14-licence-conditions-review.md`（33 期包：条数分不开热门开不开，拖后腿的是底部格与锚方 fail；回看画线，不是前瞻验证） | `packet_doc.licence`、`licence_rule`（`VETO_FROM=26185`）、`load_packet` 挂 `row["licence"]`；起草员 `row_default(vetoes=…)`、`decide_shapes` 按市场 P 取 | 计数 `veto.none|any`、`gates2.yes|no`（`retro tally auto`）；推翻要比 33 期回看更强的前瞻证据 |
| 许可条件 ①–⑤（展示） | ①②③ 只展示、不进许可；④⑤ 保留展示；「?」算不成立；26185 前的包按历史条数口径（≥4/5，旧包 ≥5/6）读 | 丙 | 条文 2026-10-12 起；⑥ 移出计数 Jun 2026-11-23 批；降为展示 Jun 2026-12-14 | `packet_doc.licensed_single_k`（历史口径与 A 档）、`LICENCE_CONDITIONS`；条件本身不由代码算 | 逐条账 `cond.*` 照记；F21 目标组 30 场（底部格＝否决项之一）；F22（k=2–3）登记不动，读数照出 |
| 规则 a：胆只由许可产生 | 单数不够就降形或规则 a 不出票（26185 起许可＝B/b 档没有否决项） | 丙 | 2026-10-14；Jun 2026-11-10 签定线；2026-12-14 许可改否决项 | 期页、桥、推荐票核对读 `row["licence"]`；起草员一份（默认关） | 纪律，不是有实证的预测主张（RULEBOOK「〇」原话） |
| 规则 a：降形价帽 | 热板 ¥128、半热与冷板 ¥256，超了规则 a 不出票 | 乙 | Jun 2026-11-10 签；128 期回测 `experiments/prescreen/2026-11-07-defense-width.py` | 同上 | 数值来自回测，是否用它属规则 a |
| 规则 a 补条：④ 机械判 | 锚方休 ≤4 天且上一场欧战 / 杯赛且停售前无名单 → ④ 不成立 | 丙 | Jun 2026-10-24 批（26148 复盘）；F16 回放 n=598 负荷已定价，所以只改资格不改概率 | `research_intake.LICENSE_KEYS`、`team_load` | 计数 `rotation_worry` 0/2 |
| 规则 b | 研究「无机制」且无洞的 C 档按硬币，任九先丢 | 丙 | 2026-10-14（26140 场 13） | 只在文档层 | |
| A 档许可口径 | 4/6（读作 3/5）不算许可单 | 丙 | Jun 2026-11-10 签 | `bridge._license` 按不许可；起草员 `LICENSE_K[7]=6` 相反 | 两处代码口径相反（清单 K7） |
| C 档候选博胆 | 五条件 ≥4/5；①② 2026-12-14 重写：① 研究保面≠市场第二面，② Polymarket 热门面比体彩去水高 ≥2pp 且有量 | 丙 | `zucai-packet.md`；①② 重写 Jun 2026-12-14 拍板（旧 ①② 在 26152–26184 的 136 场里一次都没成立） | 起草员 `C_BOLD_K`；①② 机械判 `packet_doc.c_marks_12`（起草员强制、`judgment licence` 列出） | 新定义在 26152–26184 C 档 156 场成立 ① 34、② 8（只看频率，没按赛果调）；C 档默认双不变；计数 `draw.c` |
| 售日复核三件算术 | 档位、许可、双的排除面是否仍是最小面 | 乙 | 事故：26159 场 6 双选方向写反；Jun 2026-11-22 答复 P-909094f6 | `packet_recheck.py` | |
| 售日只重研有新事实的场 | 反证、换档、新名单三类 | 丙 | Jun 签 P-14732093（2026-12-02） | 无（只有 `research fact-flags`） | 清单 K1 已清（12-02）；计数 `reresearch_rewrite` 5/21 |
| 事实核验 | 只核可单选档；锚方有反证 → ④ 记 ✗ | 丙 | 2026-11-16；试点到约 10 期 | `fact_check.py` | 计数 `factcheck_counter` 0/2（3 期） |
| 机器默认空仓合法 | 空仓永远合法 | 甲 | 宪法 §2 | — | |
| 最终方案不强求 P | 追求合理性；✗ 停售前写理由 | 甲 | Jun 2026-10-15 | — | |

## 四、票形与初稿

| 条目 | 现值 | 类 | 出处 | 代码 | 备注 |
|---|---|---|---|---|---|
| 足彩初稿必出 | 处方忠实：只丢场不降档 | 甲 | Jun 2026-10-01 补正「初稿不能省略」 | `zucai_draft.build_draft` | 留丢是否有信息：S2 已证伪；Jun 2026-12-22 定了留「初稿留丢」列并标「已证伪，仅供选场参考」，`retro loop` 不再催（`lab.KEPT_FALSIFIED_COLUMNS`）；S2 停在 26189，26190 起帽改 ¥512、另登 S2b 重新计（Jun 2026-12-27，登记原件 `experiments/registry/S2b.json`） |
| 初稿 D0 只写一次（2026-12-19） | 研究齐后第一次落盘的那版另存 `<期>-draft-d0.json` / `.md`，独占创建、任何重建都不覆盖；`draft.json` 照旧滚动；终审 / final-scan / final-retro / 包 ② 读 D0（没有退回 draft.json），两版任九初稿不同时并排显示最新版并多一条机械冲突 `m:draft_versions:-` | 甲 | Jun 2026-12-19「初稿 D0 要一直保留，重跑不得覆盖原初稿文件」；「研究齐后第一次」与方案 B 由协调者 2026-12-19 定 | `draft_d0.py`、`zucai_draft._write_outputs`、`final_review.mechanical_conflicts`、`packet_front.latest_companion` | S2 `draft_kept`、`shape.d0`、选择账机器默认、gym 仍读 draft.json（停售前最后一版）；任九骨架默认用哪版、计数两版并记、历史回填等 Jun 定 |
| 票形字典 | 包是唯一稳定亏损装置；默认 2单7双；≥2 包的形退役 | 乙 | 102 期回测 `evidence/2026-10-12-renjiu-shape-backtest.md`、`scripts/renjiu_shape_backtest.py`；Jun 2026-10-12 定 | 只在文档层 | 只避坏装置，不选形追回报 |
| 帽内 max-P | 只作对照 | 乙 | 403 天回放 −58% | `structure_space.py` | |
| 丢光 C 档形并排 | 只计数 → **2026-12-14 Jun 淘汰**：不再进包、不再新记 `shape.drop_c`（历史保留；draft.json 照出，选择账读它） | 丙 | Jun 2026-10-25 批（26149 复盘） | `zucai_draft.DROP_C_*` | **已到读数门槛**：20 期里 5 期 9/9（初稿 6/20、主形 3/20），三者分不开，见指标评估 |
| 白防线形并排 | 只计数 | 丙 | Jun 2026-11-08 批 | `white_line.py` | 3/8，差 2 期 |
| 难度细档与版型建议（2026-12-15） | logP9 七分位 7 档；每档建议照事前判据：换形要配对 ΔROI 95% 下界 >0、倍投要主形去最大一注 ROI >0 且中 ≥5、冲 14 场要 14 场形一等 ≥2 且 ROI >0、分析价值 ≥1.5 / <0.67；首跑七档全是 2单7双、不倍投、不冲 14 场 | 丙 | Jun 2026-12-15 要求细档与版型建议；数据 `.nutmeg-data/reports/2026-12-15-shape-difficulty-backtest.md`（150 期，¥800 帽） | `experiments/shape_difficulty_backtest.py --fine-bands`（`SWITCH_CI_LO`、`MULT_MIN_HITS`、`SFC_MIN_HITS`、`VALUE_HI/LO`）；页面 `board_difficulty.fine_band`、`packet_front.render_fine` | 档数 7 与四个判据阈值是默认值，没有数据另行支持，改要 Jun 点头；推翻「不换形」要过同一判据的新回测 |
| 推荐票必填理由 `pick.why`（2026-12-15） | 26185 起 `pick` 必须带 `why`；缺 `pick` 页面写醒目「缺」，机械形不能顶替；与机械形同面时标「同面（机械形）」 | 甲 | Jun 2026-12-15 | `packet_pick.audit` / `render`、`packet-check` | 只管写没写，不管选得对不对；`shape.pick` 照旧计数 |
| 桥只走一次、五条自检 | 定稿即登记 B1 试玩票 | 丙 | 2026-10-14 / 10-23（`zucai-packet.md` §3） | `bridge.py` | 计数 `no_bridge_issue` 4/4：有实票的期都没走桥 |

## 五、判断层与实验协议

| 条目 | 现值 | 类 | 出处 | 代码 | 备注 |
|---|---|---|---|---|---|
| 定位 | 机器＝风控官＋账房＋实验员，人下注；目标函数＝少亏多少＋证伪了几条 | 甲 | Jun 2026-10-01 同意；`evidence/2026-10-01-replay-gym.md`、`2026-10-01-history-expansion.md` | — | 证据支持，取舍是他的 |
| 判断字典序 | 强弱天平 → 帽内按判断概率定结构 → 奖池破平；EV 禁入决策层 | 甲 | Jun 2026-09-26 批准改写（宪法 §2） | — | |
| 只有正向实证的规则能拦截 | 判断类规则无一拦截 | 乙 | Jun 2026-09-27 定；`evidence/2026-09-27-rule-diet.md` | — | |
| 判断 rubric r3 | 全部上限退役，belief＝市场 | 乙 | 逐项结账 `evidence/2026-10-19-rsi-protocol-v2.md`；Jun 10-19「可以」、10-20「批」 | `rubric_items.py` | 恢复上限按 RULEBOOK「九」治理 |
| 拨动算术 | 无锚归零、`form_state` ≤1pp、单面 ≤10 / 15pp | 丁 | Jun 2026-09-26 / 09-30 定 | `stance.py` | r3 之后不生效；竞彩 Read 最后一次偏离市场是 10-20（整理计划 J2） |
| 判决协议 v2 | 按登记 bound、首次 n ≥ n_min 只判一次 | 乙 | Jun 2026-10-19 裁「冻结原文为准」；`evidence/2026-10-19-rsi-protocol-v2.md` | `ontology/rsi/models.VERDICT_PROTOCOL` | 属判决协议，只有 Jun 能改 |
| 序贯三看、182 天到期、出口分道 | n_min 的 1/3、2/3、全量；z≤−1 提前止损 | 丙 | `specs/2026-11-16-rsi-fast-lane-design.md`；Jun 签 P-f01e77cd（2026-12-02；11-30 曾到期落成「不做」） | `rsi_actions.SEQ_*`、`EXPIRY_DAYS` | 清单 K1 已清（12-02）；N0 的判决与这条有口径冲突（整理计划 J1） |
| 实验登记门 | 新的判断类主张必须带外部预筛（n ≥5,000、区间不含 0、可复跑） | 乙 | Jun 2026-11-13 签 P-574c4d0b ⑤；24 个实验没有一条成为规则，外部回测两次改写内部读数 | `rsi_prereg.EXTERNAL_N_MIN` | |
| 指标两段式 | 回溯预筛 → 展示 → 前瞻确认；口径变更开新 epoch | 乙 | Jun 2026-10-26 定；`plans/2026-10-26-iteration-design.md` | `rsi_prereg.py`、`experiments/structure_align.py` | |
| 预筛跑器的门 | 开发段 z≥2 才揭留出段；族校正 q=0.10 | 丙 | 2026-11-16；参数未记谁定 | `prescreen.DEV_GATE_Z`、`Q` | P-a6e20cec（批量自成一族 q=0.05）待签 |
| 待签提案 14 天到期 | 到期按默认动作落账 | 甲 | Jun 2026-11-13 签（宪法 §6） | `proposals.DEFAULT_TTL_DAYS` | |
| 翻车两步：热门疲劳 × 对手能抓（2026-12-15） | 两步都成立（疲劳 高 × 能抓 ≥中）才进分析包「合并读数」整行、一览标签、洞卡；只一步写小字不加权；缺的输入补上可能改结论就记缺（unknown，页面写「缺」与缺哪一项；Jun 2026-12-15 晚「缺上一场信息的要记成『缺』，把这个读法改严」）；不改洞级、否决项、许可，**F18、F20 定义不动** | 丙 | Jun 2026-12-15 要求；样本内回看 26152–26184（`experiments/fatigue_upset_lookback.py`）改严后两步组 53 场热门开 62% vs 市场 70%，−7.4pp [−19.6, +4.8]，不显著（改严前 54 场 −6.8pp）；157 场里 67 场记缺；规则看过结果后改过几次 | `nutmeg/decision/fatigue_upset.py`（`EURO_REST_MAX=4`、`DENSE_MAX=5`、≥2 信号＝高、能抓路线正则）；`packet_merged.fatigue_line`、`packet_hole_card`、`packet_pick.audit` 提示 | 独立新列 `fatigue2.yes|hh|partial|no`（`retro tally auto`，**26185 起**，`FATIGUE_FROM`，不回填）；阈值都是默认值；要进否决项或许可得先过外部预筛（实验登记门），12-14 单看休息两条已没过 |
| 按翻车形式盖双（2026-12-18） | 逐场卡并排写「留热门＋研究翻车面」的盖法与全对影响；计数 `flip_form.cover`（两法不同格 B 活 / 格）、对照 `flip_form.price` 与 `flip_form.same`（两法相同格），26187 起；同日 Jun 再定：放宽到所有有热门的场（每场两法各记一次），第一次读数攒满 100 个两法不同格，之前只显示进度 n/100；**票面仍排价格最小面，票形对照与初稿 D0 不动** | 丙 | Jun 2026-12-18 要求「先验证，两步都做」；回测 26152–26185 实际双选两法不同 34 格，B−A＝−3 [−9.5, +3.5]，`.nutmeg-data/reports/2026-12-18-flip-form-backtest.md` | `flip_form.py`、`issue_tallies.py`、`packet_page._flip_form` | 只展示不拦票；改成按翻车形式排面要 Jun 签 |
| 胆分析表（2026-12-21） | 分析包 §2 现有胆表下加一张表：热门价 ≥45% 的场每场一行（热门与价·档、研究强弱对价、能不能单、翻平还是翻负、系统一与崩塌故事、停售前拿不到）；格都从现有字段取，没有的写「缺」并点名字段；研究强弱对价以热门线 57% 为界（价 ≥57% 要研究站热门一边「明显强」、45%–57% 要站热门一边才算一致；研究弱于价＝价强实弱，研究明显强而价 <57%＝价弱实强），是展示口径不是判断；26189 起热门 ≥45% 的场各档都写正平 / 正反 / 平反三格（终审 `fav_combos`，缺了只报不拦） | 丙 | Jun 2026-12-21 要求「凡是有明显实力差的场都要出胆分析」，范围热门 ≥45%（Jun 定）；同日 Jun 定「用热门线 57%」「所有 ≥45% 的场都写」三格；没有回测 | `packet_banker.py`（`FAV_MIN`＝C 线、`HOT_MIN`＝b 线，都取 `tier_edge.TIER_LINE`；`combos_check_lines`）、`final_review` 契约 `fav_combos`、`packet_page._banker`、`judgment banker` | 只展示不拦票；判断、档位、许可、默认动作、票面都不动；改读法或范围要 Jun 签 |
| 两条前瞻实验：洞不在热门 / 对手抓不住（2026-12-19，26188 起） | 只记数与展示：`hole_fav.out|in|gap`（洞不在 / 在热门：热门开出 / 场）、`catch_draw.no|yes|gap`（对手抓不住组 / 另一组热门没赢：开平 / 场），都带市场预期，`retro tally auto` 机械算；第一次读数主组累计满 240 / 260 场，之前账照记、`tally show`、`retro loop` 与分析包页面只显示进度；分析包底稿末尾「前瞻实验」一节并排写进度，不进首页推荐票的理由与决策层；**口径冻结在 `hole_catch.py`，回测脚本从那里 import；不改任何票面规则、档位、许可、定稿与「对手能不能抓」的机械读法** | 丙 | Jun 2026-12-19「两条都登记」；样本内背景（26152–26185，474 场，未校正）：洞不在热门 166 场热门开 104 / 预期 89.5，洞在热门 300 场开 163 / 162.1；抓不住组热门没赢开平 47/79（59%，预期 51%），另一组 61/125（49%），p≈0.15；门槛由 `experiments/hole_catch_threshold.py` 算（双侧 95%、功效 80%、按样本内效应量），Jun 2026-12-19「按建议：240 场和 260 场」；RSI 内核正式登记 F23 / F24，Jun 2026-12-19「现在就走正式登记」（判断类、展示道、要研究才能算 → 按 `rsi_prereg.require_external_first` 的 2026-11-16 条款不要外部样本，先例 F20–F22） | `hole_catch.READ_AT`、`REGISTRATION`；原件 `experiments/registry/F23.json`、`F24.json`；结账 `rsi_grading.grade_f23/f24_prospective` → `hole_catch.reading`（只读期计数账，一份数据两处读）；只认停售前落盘的包 | 登记后改门槛、口径、到期日＝改判据，走 `rsi amend` / 新 epoch；看不看开出数（满门槛前 `rsi grade` 不写 grade）由 Jun 定 |
| 前瞻实验 F25：终审对反方 / 第二读写了不同面的格（2026-12-20，26188 起） | 只记数与展示：人裁清单里反方、第二读（模型·两读不同）与终审写了不同面的格，`dissent.all.b|a`（主组：异议面活 / 终审面活，带市场预期）、按来源 × 被采分组、`dissent.gap`，`retro tally auto` 机械算；只认停售前落盘的包与终审；满门槛前账照记、页面与复盘命令只显示进度；**读数前不许被引用成任何票面的理由；不改终审、反方、第二读的做法** | 丙 | Jun 2026-12-20「登记，照例走内核正式登记」；26187 背景（结果已知、不计）：反方 8 格异议对 4、终审对 1、都对 3，第二读 3 格各 1；门槛三档（每 100 格 20 / 15 / 10 → 60 / 110 / 240 格）由 `experiments/dissent_threshold.py` 算，Jun 2026-12-20 选 110 格「110 格（分辨每 100 格差 15，约 9 期，1 月初满）」，起算「26188 起：今晚停售后落本地主分支并登记，不推送」，到期 2027-03-20（写在问他的说明里，没改）；判断类展示道 → 按 `rsi_prereg.require_external_first` 2026-11-16 条款不要外部样本 | `dissent.FROM`、`READ_AT`、`REGISTRATION`；原件 `experiments/registry/F25.json`；结账 `rsi_grading.grade_f25_prospective` → `dissent.reading`（只读期计数账，一份数据两处读） | 门槛、起算期、到期日、「被采」读法由 Jun 定（前三项 2026-12-20 已定）；登记后改＝改判据，走 `rsi amend` / 新 epoch |
| 前瞻实验 F25b：同上，反方按原文主张（2026-12-21，26189 起；F25 停在 26188） | 只改 F25 的一处：反方条目的异议面＝反方原件结论行自己主张的面（清单字段 `adv_face`：一组面 / 同意 / 不表态），同意与不表态不计格、另记 `dissentb.adv.agree|silent`；其余照 F25（第二读、被采、去重、停售前落盘、市场期望、读数、门槛 110 格、2027-03-20 到期、出口全 none、禁止条款）；反方原件每条加一行结论、`packet-check` 缺字段只报不拦，**不改终审、反方、第二读的判断做法** | 丙 | Jun 2026-12-21（事项 168）「26188 这期 F25 怎么记？」→「照登记的口径记，反方原文倾向并排作对照」；「26189 起，反方条目的异议面要不要改成反方原文的倾向？」→「改，另登一版，原 F25 停在 26188」；26188 按 F25 口径反方 11 格，反方原文自己主张不同面的只有 3 格 | `dissent_b.FROM`、`F25_LAST`、`REGISTRATION`；原件 `experiments/registry/F25b.json`；结账 `rsi_grading.grade_f25b_prospective` → `dissent_b.reading`（改名后调 F25 冻结的 `dissent.reading`）；F25 的停由 Jun 跑 `rsi deploy --exp F25 --retire` | 门槛、到期日照 F25 原样；因晚一期起算、每期格数变少要不要改由 Jun 定；登记后改＝改判据，走 `rsi amend` / 新 epoch |
| 前瞻实验 F26：被说崩塌的那支队输得比价格少吗（2026-12-21，26189 起） | 只记数与展示：终审 t4 新字段 `collapse_teams`（被说崩塌的队：队名、主 / 客、判读；A–D 各档都写）一条一个队·场，`collapse.loss`（主组：输了 / 队·场，带市场预期）、分层 `collapse.loss.fav|dog|home|away`、`collapse.draw`、`collapse.wd` 对 `collapse.top2`（防它胜平对价格最大两面）、`collapse.skip`（价格逆着故事走、不计）、`collapse.gap`，`retro tally auto` 机械算；只认停售前落盘的包与终审；满门槛前只显示进度；**不做票面规则，读数前不作任何票面的理由**；与 F24 重叠，两份账分开读 | 丙 | Jun 2026-12-21：「崩塌队『胜平都防』要不要做成票面标记？」→「不做票面规则，只登记成前瞻观察」；「若登记前瞻观察，门槛取哪一档？」→「300 场（约 67 期）」；「终审要不要加一格结构化的『被说崩塌的队』，让 B 档的也能计进来？」→「加（交 worker 改终审契约）」；回测 `docs/superpowers/evidence/2026-12-21-collapse-team-backtest.md`（26187+26188 9 队负 2 对预期 3.7；大样本三层都没看到少输） | `collapse_team.FROM`、`READ_AT`、`REGISTRATION`；原件 `experiments/registry/F26.json`；结账 `rsi_grading.grade_f26_prospective` → `collapse_team.reading`（只读期计数账）；终审契约 `final_review.py` 文首、`zucai-packet.md` 终审 T4 | 门槛、起算期、到期日、认法由 Jun 定（前两项 2026-12-21 已定）；登记后改＝改判据，走 `rsi amend` / 新 epoch |
| 前瞻实验 F27：核心警示 ≥3 的热门少赢（2026-12-21，北京开球日 12-22 起） | 只记数与展示：≥57% 热门（`s1_hot.is_hot`，h1 同口径）按 `s1_hot.buckets` 严格读法分组，主组＝四条核心警示亮 ≥3 条，热门胜「实际 − 修正去水市场价」每 100 场；市场价 `price_read_time.fair` 优先、退 `price_sporttery.fair`，再 `tier_edge.corrected`；只认研究前瞻、有赛果的样本表场；序贯三看 25 / 50 / 75 场，看点前只显示进度；并排 0 / 1 / 2 条组只作参照；**读数前不作任何票面的理由；认法、市场价来源、门槛读数前不改** | 丙 | Jun 2026-12-21「『核心警示 ≥3』要不要事前登记成前瞻实验（门槛 3、12-15 起、约 75 场再读）？」→「登记」；门槛 75 场＝真实差 −15 个点、双侧 95%、功效 80%（诊断 `docs/superpowers/evidence/2026-12-21-s1-price-outside-info.md` 第三节）；起点由「12-15 起」改为登记次日 12-22（已看过的场不计，任务书要求）；到期 2027-09-30（每周约 2.8 场约 27 周、每周 2 场约 38 周） | `match_prospective.F27`、`f27_rows`、`f27_reading`、`grade_f27`；原件 `experiments/registry/F27.json`；结账 `rsi grade --exp F27` 专门分支（读样本表视图，不读语料与期计数账）；标签版本钉 `PIN_VIEW` / `PIN_TABLE` | 门槛、起点、到期日、看点由 Jun 定（2026-12-21 已定）；登记后改＝改判据，走 `rsi amend` / 新 epoch；展示层盲读 Jun 2026-12-21「藏起来，只显示进度」：12-22 起开球的 ≥3 组场在 h1 表（每期对照记录、`s1/issues/rolling.md`、周报与 ≥57% 影子版回放）里不进任何一行、只记场数与 F27 进度，逐场行与彩果串里遮住开出，逐信号小计与「实际 − 市场」不含这些场（`s1_hot.f27_blind`、`s1_check.f27_blind_row`）；到看点后读数只由 `rsi grade` 出，展示层照旧不显示 |
| 前瞻实验 F28：国家队热门被低估（2026-12-21，只读 2027-03 窗口）——**2026-12-21 外部回测 +1.0 [−0.8, +2.7]，Jun『不登记』，代码不接** | 只记数与展示：北京开球日 2027-03-22 至 03-31、局面标签「国家队」、比例去水热门 ≥45% 的研究前瞻场，热门胜「实际 − 修正去水市场价」每 100 场；市场价同 F27；窗口结束（04-01 起）且赛果齐了读一次，少于 25 场记看不出；**读数前不作任何票面的理由；认法、市场价来源、门槛读数前不改** | 丙 | Jun 2026-12-21「『国家队热门被低估』要不要在 2027-03 国家队窗口前登记？」→「登记」；背景 2026-09 / 11 窗口样本内 +9.9 个点 [+5.3, +15.3]（n=81，诊断第二节）；窗口起止按 FIFA 2027-03 窗口（03-22 至 03-30 当地）；n_min 25、到期 2027-04-30 由 worker 定、写明理由 | `match_prospective.F28`、`f28_rows`、`grade_f28`；原件 `experiments/registry/F28.json`；结账 `rsi grade --exp F28` 专门分支 | 主张只用价格就能算，按 2026-11-16「能回溯的因子全部走大样本回溯」的本意应先做外部回测（没做，原件写明）：照原件登记还是先补回测由 Jun 定；登记后改＝改判据，走 `rsi amend` / 新 epoch |
| 前瞻实验 F29：类型卡五类外部逐类再校准（2026-12-21，比赛日 12-22 起） | 只记数与展示：外部（football-data 22 联赛当季表 `AvgC*` 收盘比例去水）与深研场（样本表视图研究前瞻、读判时价）各自五类合并「再校准 − 现役」对数损失，比赛日整簇自助 95%；外部满 6,100 场且同一截止日前深研场 ≥300 场时读一次；满门槛前 `rsi grade` 只报进度；**读数前类型卡、门槛、点到、展示都不动，不作任何票面的理由；系数、认法、价源、门槛读数前不改** | 丙 | Jun 2026-12-21「『外部系数逐类再校准』要不要登记成前瞻实验，用 12 月以后的新外部场和同期深研场再考一次，过了才改类型卡展示？」→「登记，照例走内核正式登记」；判法两条（外部上沿 < 0、深研点估计 ≤ 0）与主读数由协调会话任务书写死；系数拟合段（外部全段 ≤11-30）、起点（登记次日 12-22，不取 12-01）、门槛 6,100（§25 留出段效应 −0.0006、功效 80%）、单次读、到期 2027-12-31、深研场至少 300 场由 worker 定、写明理由（证据 `2026-11-23-match-types-t0.md` §26） | `card_recal.F29`、`COEFS`、`f29_reading`、`grade_f29`；原件 `experiments/registry/F29.json`（`frozen_coefficients`）；结账 `rsi grade --exp F29` 专门分支（拉 22 个级别进 `football-data-live`，`--no-fetch` 只用本地）；拟合 `experiments/f29_card_recal_fit.py` | 过了也只是「可以改类型卡展示」，改不改、怎么改由 Jun 签；起点、门槛、到期日要改由 Jun 定；登记后改＝改判据，走 `rsi amend` / 新 epoch |
| 终审（2026-12-19，26187 起） | A 三屏之后、B 桥之前由写包模型按 T1–T8 清单做完，旁车 `final` 与留痕 `<期>-final-review.md`；首页终审定稿 → 人裁清单接替推荐票；`packet-check` 26187 起查；机械冲突一条不漏进人裁清单；独立子 agent 反方复核；没裁的按「我的倾向」出票并标未裁 | 丙 | Jun 2026-12-19 要求（经协调会话转达任务书）；清单结构由协调会话定，契约与代码 `final_review.py`、`packet_final.py` | `final_review.validate`、`packet_doc._final_errors` | 判断写在旁车，代码只核结构、现算注数金额、扫冲突；改清单步骤或必查项要 Jun 点头 |
| 双选排掉的面要写依据（2026-12-22，26189 起） | 终审对票面每条双写 `final.doubles`：排掉的面、依据类别（具体：能指到研究或 T1 的一句话 / 无具体：只因价格最小或说不出）、一句依据；「无具体」且还在票面上的格一律进人裁清单（`nb:<票>:<场>`、`source: 排面无据`、`reason` 理由与 `hole` 洞面、a 维持 / b 把排掉的面加回来），**不许代裁**；`packet-check` 缺了只报不拦；计数 `dropbasis.*` 是机械计数、不是 RSI 实验 | 甲 | Jun 2026-12-22 在事项上答「给出我理由和洞面后人裁」（经协调会话转达任务书；来由：26187、26188 定稿死掉的 8 场里 6 场开平，写成主客双的 9 格里 4 格死在平） | `decision/double_basis.py`、`final_review.SOURCES`、`packet_final._nobasis_row` | 字段名、`nb:` 键与 `排面无据` 由实现会话按旁车结构定 |
| 预算放不下时的收单顺序（2026-12-22，26189 起） | 终审写 `final.cut_order`：第二面最不活的先收（不活 → 一般 → 活），帽或刹车档放不下就按它收到放得下为止；机器对照序（收单后全对概率掉得最少的先收，`preview-set` 口径）只展示、只计数；**帽逼单不再逐条列进人裁清单最前面**（改写 2026-12-19「帽把不该单的格逼成单时，列成人裁清单最前面一条交 Jun 裁」），改在页面「收单顺序」小表标明；计数 `cutorder.*` | 甲 | Jun 2026-12-22 答「按终审判断收（第二面最不活的先收）」，没有选「维持现状，逐条问我」 | `double_basis.machine_order` / `render_html` / `tallies` | 机器序不定票面 |
| Jun 胆表读法（终审 T2） | A/a/B/b 档条件 ≥2/5 单、1/5 补平、0/5 规避或补翻（必要时反门双）；推翻 ≥2/5 的单要 ≥2 条独立依据；**现行否决项许可与阈值不动**，两种读法用 `final.jun_single` 对 `final.machine_single` 计数对照 | 甲 | Jun 2026-12-19 原话整理（「条件 2/5–5/5 的直接单，1/5 的补平，0/5 的规避或直接补翻车」） | `final_review.jun_default`、`OVERRIDE_MIN_BASIS` | 终审层读法，不拦票；推翻许可规则要按 RULEBOOK「〇」 |
| 「会放弃」直接定单的门 | 至少两条独立依据；只有一条进人裁清单 | 甲 | Jun 2026-12-11（战意、轮换、天气不单独当改票理由）；2026-12-19 任务书沿用 | `final_review.QUIT_MIN_BASIS` | |
| 翻车面新规则 | 先判对手能不能抓住热门的弱点，抓不住翻车面写平；写包阶段落（研究提示词、研究原件、旁车 `flip` 不动），原面与规则面并排，计数 `flip_rule.orig|rule` 26187 起 | 甲 | Jun 2026-12-19（26186 场 12、26185 场 8 是这个形状）；落点由实现会话按「对样本口径影响最小」选 | `final_review.flip_rule`；对手能抓默认读 `fatigue_upset.exploit` | 机械读法在 26186–26187 的 28 场里 27 场读「能」，规则实际靠终审 T1 改判，改判自动进人裁清单。2026-12-19 第二段回测（26152–26185，474 场，`.nutmeg-data/reports/2026-12-19-final-review-backtest.md`）试 11 把候选尺子，统计上都分不开 → 不换机械口径，逐条判据（`final_review.catch_criteria`）只展示；换尺子要 Jun 点头 |
| 本地决策模型三组合与「热门不胜时开平」目标 | 局面模型热门胜与平 → 正平 / 正反 / 平反三组合，并排市场、差、最像 k 场与同格；新目标 `upset_draw` 只在热门没赢的样本上学，纪律同其余目标（折外不明确胜过市场就照市场、拟合值照记、影子）；12-21 周重训起自动带上，周作业「模型已存在就跳过」不动；计数 `final.guide_model|final|price` | 丙 | Jun 2026-12-19「用现在本地的决策模型方式来完成实现」（取代原设计的三道类型化问题） | `final_review.model_combos`、`s1_calib.TARGETS`（`upset_draw`） | 影子：不改默认动作与许可，不当第二个证据 |
| 进球彩节 | 终审 T8 只出分析、不出票：四场进球判断 + 市场隐含分布 + JQ1 当期纸面票并排；JQ1 规则、出票、结算代码不动 | 甲 | Jun 2026-12-19「只出分析，不出票」 | `final_review.validate`（写票报错）、`final_review.jqc_team_errors` / `jqc_vs_market`、`packet_final._jqc` | 2026-12-19 第二段加固定做法：26188 起四场八队逐队倾向 0/1/2/3+、三项依据（进攻 / 对手防守 / 阵容）、这场一边倒 / 对攻 / 闷局，与市场差在哪一格由代码算 |
| 进球彩留格（2026-12-28，26190 起） | 终审 T8：每队留的两格照价上最大的两格，研究不换格，只决定哪队多留一格。写法说明（先存 `jqc insale` 快照再抄四格概率与格序、首选只在这两格里标、收成单留的一格也在前两格里、不拿连续纪录或小样本或上一期的教训换格、价动了按定稿那一刻重抄、价缺不留格）在命令文件 T8「留哪两格」，由协调会话拟，不是 Jun 的原话；只出分析、不出票不变 | 甲 | Jun 2026-12-28 在事项上对「进球彩每队留的两格，要不要定成『照价上最大的两格，研究不换格、只决定哪队多留一格』？」答「现在就定成固定做法」（经协调会话转达；协调会话推荐的是「先不定，攒够再定」，他没选） | 无：旁车字段与 `packet-check` 的契约没改，机器不核这一条 | 定的时候手上的数（`.nutmeg-data/jqc/26270-analysis/26270-retro.md` 第四节，只算线索）：26266、26267、26269 三期加 26270 已踢的三场共 30 格，价取各期 JQ1 纸面票出票时的表；系统留的两格和价的前两格不同 5 次，丢 3 格、无影响 2 次、救回 0 格；价的前两格对 24 格，系统两格对 21 格；首选一层系统对而价的最大格错 5 次、反过来 2 次。样本小，没有登记成实验，也没有计数项。JQ1 的规则、纸面票、结算不受这条影响 |
| 终审逐步复盘表 | 26187 起官方开奖后 `judgment final-retro` 出 T1–T7 每步对没对，原样贴进 §5；每步的可核对口径写在 `final_retro.py` 文首（T4 只判「故事未进价」看收盘价，其余只列） | 丙 | Jun 2026-12-19「我提的问题要完整考虑并且实现逻辑链」（经协调会话转达） | `nutmeg/decision/final_retro.py` | 只读，不写账；口径改动要 Jun 点头 |
| 终审标记进样本表 | 样本行 `final_review`（T1 洞在谁 / 对手能不能抓 / 会放弃、T3 组合、T4 判读）；候选标签 `s1_situations.FINAL_CANDIDATES` 不进 `SITUATIONS`、不进重训 | 丙 | Jun 2026-12-19（同上） | `final_review.sample_marks`、`experiments/decision_samples_build.py` | 启用照 `s1_calib` 纪律（样本够、折外赢市场），由 Jun 定 |
| 平局判读写法：单队赛季平局数 | 单支球队一个赛季的平局场数不能单独当「不像平」的依据，要与联赛平局基准、市场平局价并列写 | 甲 | Jun 2026-12-19（26186 场 12 的教训，经协调会话转达） | 只改写法（zucai-packet.md §1g），代码阈值不动 | |
| 系统一工作版：启用修正的门（2026-12-15） | 折外对市场的均方误差差，95% 比赛日整簇自助区间整体好于市场（上界 < 0）才启用「局面修正」或「只校准常数」，否则照市场；拟合（s1-fit / s1-weekly / 月报 / 学习曲线）与局面卡、分析包展示同一条 | 甲 | Jun 2026-12-15「收紧门槛」，选「收紧：区间整体好于市场才显示修正，否则照市场」；依据学习曲线回放（12 个周界，旧门「均值 < −一倍标准误」下热门胜全期比市场差 +0.81% [+0.11, +1.55]，`evidence/2026-12-15-s1-weekly-curve.md`） | `s1_calib.GATE`、`gate_passes`、`select_mode`；旧门拟合的模型读时 `regate` 重判，盘上文件不改 | 影子，只展示、不拦票、不进 belief。12-01 至 12-15 的旧门记 `GATE_BEFORE="se1"` |
| 局面卡的标记名与显示条件（2026-12-24） | 名单与新条件见 `docs/superpowers/evidence/2026-12-24-situation-tag-names.md`；只管局面卡显示，标签的编号、亮灯条件、版本 v4 不动 | 甲 | Jun 2026-12-24 看过名单：照做；「翻车两步成立」只在局面卡上改叫「热门负担重，对手有办法打」，分析包不动；研究的三样新提问等 26189 停售后再上 | `s1_situations.FORMER`、`situ_show.show`；`tests/decision/test_situ_show.py` 锁旧标签 | 改名字或显示条件要 Jun 点头；改旧条件要升标签版本，先看 F27、F20 等的登记口径 |
| 判断永不入脚本、判据必须入代码 | 两条元原则 | 乙 | 宪法 §3；事故：四票之死、两次先例失效 | — | |

## 六、研究与采集（本轮不改）

| 条目 | 现值 | 类 | 出处 | 代码 | 备注 |
|---|---|---|---|---|---|
| 研究原件只读，改判走 override | 落到项，理由封闭枚举 | 乙 | Jun 2026-09-27 定；2026-10-02 起只许落到项 | `research override` | |
| 并集样本池 | 足彩优先 ∪ 竞彩 | 乙 | Jun 2026-09-27 定 | `research_runner.py` | |
| 研究预算 | 10,000 场 / 日 | 甲 | Jun 2026-10-25（原 40） | `research_runner.RESEARCH_DAILY_BUDGET` | |
| 研究引用制与覆盖门 | URL＋原句；7 题 / 反例 / ≥3 URL ≥2 站点 | 丙 | 2026-10-27；`evidence/2026-10-27-searchlight-p1-p3.md` | `research_sources.py` | 观察量 20 期后读 |
| 读者 B 抽样 | 约一成 | 乙 | Jun 2026-11-13 签 P-574c4d0b；K1 成立、K2 只监测 | `rubric_reader.SAMPLE_RATE` | |
| 封闭词典 | 词典外的剥离进 note，不阻断 | 乙 | 事故 `INCIDENTS.md` §B3b | `research_intake.py`、`legs_audit.py` | |
| 身份脊柱 | 一场一个内核 `match_id`，别名只走别名表 | 乙 | 事故：26122 场 2 / 6 / 7 被反查抢错身份 | `zucai_identity.py`（守卫 `channel_map`） | |
| 前提卡 | 只写 store 里有的，其余写「未提供」 | 乙 | 事故 `INCIDENTS.md` §B3a（26128、26130） | `premise_card.py` | |
| 画像只发当前有效的笔记 | 常设照发；时效笔记每族只发最新的、过期不发、标「截至 <日>，须重核」；研究后自动回写双方状态；软退役不被种子复活 | 乙 | Jun 2026-12-14 原话「每一场比赛每支队伍的情况是跟着最新的状况来的，而不是一开始过期的笔记追进去的」；事故 `INCIDENTS.md` §B3a（26184） | `profile_notes.RULES`、`select_notes`、`writeback_research`；`entities.merge_profile_notes` | 分类表按 2026-12-14 全库 3,088 条笔记的 key 普查定 |
| 研究回写不盖库里更新的笔记 | 研究回写遇同 key、内容不同：库里那条没有研究来源（人工 `--add-note`、终审、种子、赛后写的），或它的写入时刻晚于这份研究的落盘时刻（`captured_at` 与文件修改时刻取晚的）→ 不覆盖，回写结果逐条报「跳过：库里更新」；研究比库里那条新 → 照旧覆盖；同内容照旧静默跳过。研究纠正（`premise_corrections`）同样适用：要改人工笔记得用同族带日期新 key 加 `supersedes` | 乙 | 事故 2026-12-19 26187 场 7：12:30 `research refresh --day` 用 10:37 落盘的研究把 11:48 / 12:11 终审手改的勒沃库森、法兰克福 `state_2026_12_19`、`availability_2026_12_19` 盖回旧文字（「缺泰里耶」复活）；2026-12-19 分支提案，未落 main | `profile_notes.keep_newer`、`research_landed_at`、`SKIP_NEWER`；`writeback_research` | 只管研究回写这一路，人工写入、赛后写入、种子同步的合并规则不变；输出格式不变（新增的跳过条走原有「跳过」列表） |
| 时效笔记有效期 | 伤停 10 天、状态快照 / 排名 / 近况 / 赛程 14 天、首发 / 欧战 / 杯赛 / 帅位悬空 / 名单快照 21 天、观察清单 / 情境标签 / 旧前提纠正 / 带日期的欧战名单 30 天、长伤 45 天 | 丙 | 机器 2026-12-14 定的默认（联赛一周一轮、欧战两到三周一轮）；没有回测，等 Jun 定 | `profile_notes.TTL_DAYS`；环境变量 `NUTMEG_PROFILE_TTL` 覆盖；笔记自带 `valid_until` 优先 | 改数＝Jun 定；只影响进不进提示，不删笔记 |
| 点名类常设画像的时效标注 | 中轴、防线、进攻、名单连续性四族的常设笔记进研究提示与前提卡时标「写于 <日>」；超过 45 天没更新或确认（`confirmed_at`）的标「只当线索，人员以本季事实为准」；照发不隐藏 | 丙 | 2026-12-19 分支提案，待 Jun 定（未落 main）；事故：季前种子按上季出场写的中轴条四个月没换掉，26187 场 7 把轮换后腰当中轴洞 | `profile_notes.REVIEW_FAMILIES`、`REVIEW_DAYS`、`CONFIRMED_AT`、`render_note`；环境变量 `NUTMEG_PROFILE_REVIEW_DAYS` 覆盖 | 45 天是机器默认、没回测，改数＝Jun 定；只改提示里的标注，不删、不隐藏笔记 |
| 按 ESPN 本季名单刷新中轴、防线 | `decision-profile-roster-refresh --team/--issue [--apply] [--export-seed]`：按 ESPN 本季联赛首发写 `squad_spine_<日>`（全部位置）、`defence_profile_<日>`（门将与后卫），先列上一条点名但首发不到四成、没出场或已不在名单的人，再列首发七成以上的人；`supersedes` 上一条；上一条写于 14 天内的不动；默认预演、不接定时任务 | 丙 | 2026-12-19 分支提案，待 Jun 定（未落 main）；同日手工按同一口径给 26187、26188 的 54 支队写过（对照表 `.nutmeg-data/reports/seed-notes-supersede-table-2026-12-19.md`） | `roster_refresh.py`（`REGULAR_SHARE` 0.7、`FEW_SHARE` 0.4、`MIN_AGE_DAYS` 14）；种子回灌同 `decision-entities-sync --write-seed` | 七成 / 四成 / 14 天是机器默认、没回测，改数＝Jun 定；先认笔记证据里的 ESPN 名单网址；网址认不出的查小对照表 `ESPN_TEAMS`（2026-12-22 加，只有英超六队：布莱顿、伊普斯维奇、布伦特福德、纽卡斯尔、切尔西、阿斯顿维拉，带上季所在联赛），两处都没有的跳过并写明 |
| 本季近况数字 | `decision-profile-form-facts --team/--issue/--all [--apply]`：football-data 当季 CSV → 每队一条 `form_facts_<日>` 时效笔记（近 6 / 近 10 / 全季 / 主 / 客的胜平负、进失球、xG、射门、射正，近 6 减全季），只写数、缺写「缺」；本季满 10 场的队把 09-15 以前写的 `strength_baseline`、`home_away_profile`、没有球员名的 `attack_profile` 标为被取代（留库、可恢复）；默认预演、不接定时任务 | 丙 | Jun 2026-12-22 派工（画像更新第二步）；预演 `docs/superpowers/evidence/2026-12-22-team-profile-refresh-stage1.md` | `form_facts.py`（`MIN_GAMES` 10、`REPLACED_FAMILIES`）；有效期 7 天 `profile_notes.TTL_DAYS`；不算进 `fav_profile_stale` | 10 场 / 7 天 / 09-15 是机器默认、没回测，改数＝Jun 定；接不接定时作业或出包流程＝Jun 定 |
| 比赛形状象限只作参考 | 每队一条 `match_shape_<日>` 笔记进研究提示；26189 起终审底稿、逐场卡、进球彩节显示两队象限，逐场卡、竞彩判决页、网页期页抽屉与日报站另画两队坐标图，竞彩初判包、当日报告写文字版；可以用来描述比赛怎么踢，不当选面、改面的依据；旁车 `final.shape_basis` 记仍被写成依据的格（应当是 0），只报不拦、只计数 | Jun | 2026-12-22 晚 Jun「四象限就作为参考吧」，取代当天下午「也喂给研究和终审，当判断输入之一」；我们自己的数据里看不出它在收盘价之外有预测力（`docs/superpowers/evidence/2026-12-22-team-profile-refresh-stage0.md`） | `match_shape.py`、`match_shape_chart.py`；读图 `experiments/pace-quadrant-2026-12-22.txt`、站点指数 `experiments/pace-index-2026-12-21.txt`；SOP `zucai-packet.md` 终审 T4 下 | 用不用＝Jun 定；分界线 258.2 / 50、贴线 3、45 天、纵轴近似口径是机器写法，改前重跑预演 |
| 常设笔记被取代 | 主帅主题：更新的带日期主帅记录（`coach_<日>`）取代季前 `coach_system` 的「现任主帅」，但带 `confirms_coach` 标记（确认同一主帅、附两条笔记里的主帅名作依据）的不取代 `coach_system`、不触发标注（Jun 2026-12-15：没换帅的 12 队不隐藏、不标注；新写的主帅记录默认按换帅处理），季前体系类画像（磨合、攻防、中轴）不隐藏、标「写于主帅记录之前」；同 key 族更新的版本取代旧的；同日两条按写入时刻取新、全同一起留；显式标记 `supersedes` / `superseded_by`（不删、可恢复，取代者被退役则原条回来）；分类表第二版把键名带日期的帅位、门将、名单快照、欧战名单条挪进时效族 | 丙 | Jun 2026-12-15「常设笔记被取代的漏洞补上」；现象：水晶宫 Sage/Frank、佛罗伦萨 Grosso/Vanoli 两条主帅同时进提示，那不勒斯欧冠路径两条同日并存 | `profile_notes.TOPICS`、`COACH_SENSITIVE`、`RULES_V2_PREPEND`、`assess_notes`、`stamp_superseded`、`CONFIRMS_COACH`；迁移 `decision-profile-reclassify --overrides`（人审清单：改族 / 确认主帅 / 显式取代） | 真换帅队的体系类季前画像标注不隐藏、34 条按人审清单归（Jun 2026-12-15 同意）；只影响进不进提示，不删笔记 |
| 研究声明取代 | 研究纠正（`premise_corrections`）可带 `supersedes`（推翻的旧笔记 key）与 `confirms_coach`（主帅名＝同一主帅 / false＝换人 / 不写＝说不清→按换帅并列「需人看」）；写库前校验：只收同实体、现行、事实日期不晚于本条、没被人审保护的 key，其余丢弃留痕；人审（定为常设、确认同一主帅、撤销过取代）优先，研究声明推翻不了、记冲突；同一份研究对一队一次取代超过 3 条照常执行、列「需人看」；不删、可撤（人审清单 `restore` 行） | 丙 | Jun 2026-12-15「研究提示里加一行，让研究纠正画像时写明推翻了哪条旧笔记」「帮我想好以后完成实施和后续的使用」 | `profile_notes.vet_research_supersedes`、`_protected`、`SUPERSEDE_LOG`、`RESEARCH_SUPERSEDE_REVIEW_OVER`、`research_prompt.RESEARCH_JSON_CONTRACT`（英文同）；看 `decision-profile --supersede-log`；撤销 `decision-profile-reclassify --overrides` | 「超过 3 条需人看」是机器默认、没回测；研究取代被撤销的比例未入账（留痕足够事后算）。2026-12-19 分支提案（待 Jun 定，未落 main）：契约把「本季实际中轴与防线」列为可纠正项，要求同族带日期新 key 加 `supersedes`，不许改写成会过期的 `goalkeeper_*` / `squad_*`（事故：季前种子中轴条四个月没换掉，26187 场 7） |
| 单队联网研究 | `decision-profile-team-research --team/--league/--teams-file/--all-common [--research] [--apply]`：每队一次会话，写 12 栏笔记——常设（主帅、体系、打法、强项、短板、主客场差别、目标与处境、本季阵容变化）、时效（伤停沿用 10 天、轮换 21 天、冬窗 30 天、赛程负担 14 天）；每条要有本次会话里真出现过的网址和事实日期，缺的、写预测的逐条拒；研究点名才取代本季 9 月 15 日前写的 `coach_system`、`cohesion`、`summer_window`，旧主帅记录按主帅主题规则取代；数字类（上季战绩、主客场、进攻产出、中轴、防线）不归它管；默认不开会话、不写库；停线＝批次折算 $250、任一条七天额度 88%；避开写画像库的定时作业前 5 分钟到后 15 分钟，可用内存低于 10% 也等；不算进系统一的 `fav_profile_stale`；不接定时任务 | 乙 | Jun 2026-12-22「现在就用 Opus 跑足彩常见联赛 176 队」；模型写死 `claude-opus-5-6`、不回退（Jun 12-03：不用 Fable 时用最新 Opus） | `team_profile_research.py`（`SLOTS`、`REPLACES`、`PROFILE_JOBS`、`MAX_BATCH_USD`、`MAX_WEEK_PCT`）；留档 `evidence/2026-12-22-team-profile-research-stage1.md`、`evidence/2026-12-22-team-profile-research-stage2.md` | 有效天数、每栏条数、45 天的事实年龄上限是机器默认、没回测，改数＝Jun 定；只影响进不进提示，不删笔记 |
| 赛后画像与观察项 | 复盘阶段给两队各写一条赛后表现（只写事实，缺的写 unknown）；观察项类型封闭、规则写死，开着的进研究提示与前提卡，窗口走完自动结案；结案记 `watch.*` 计数；联赛近期读数只发最新一条 | 乙 | Jun 2026-12-15 原话「每支球队和联赛的画像，要在每一场新比赛之前更新；或者在复盘阶段，把两支参赛队伍这场的状态和表现记录下来，作为近期后续比赛持续观察指标的依据」 | `postmatch.py`（`WATCH_TYPES`、`FACT_FIELDS`、`LEAGUE_DIVS`）；`decision-profile-postmatch`（每天随 `day run --job settle` 自动跑，Jun 2026-12-15「挂进去，每天自动跑」）；ESPN 第二来源 `data/espn_match.py`（Jun 2026-12-24 同意；只补笔记、观察项看不见）；板面外的场 `postmatch_rest.py`（Jun 2026-12-24「现在每场比赛后都要补纪录更新最新状态」；不开观察项、不计数；回看 5 天是机器定的默认）；`issue_tallies.WATCH_TYPE_NAMES` | 新增类型＝改代码 + 测试 + 计数词表，不许模型自由发明；只进提示、不拦票 |
| 观察项门槛与窗口 | xG 份额 < 40% 连续两场；进球 − xG ≥ 1.0 连续两场；短休 ≤3 天且下半场失球多于上半场；赛前胜率 ≥ 50% 没赢；连续两场 0 进球；红牌。窗口 2 场可评估 / 21 天（短休 2 场 / 30 天，红牌 1 场 / 14 天）；「成立」＝窗口内可评估的场过半成立 | 丙 | 机器 2026-12-15 定的默认，没有回测 | `postmatch.XG_SUPPRESSED_SHARE` 等常量与 `WATCH_TYPES` | 改数＝Jun 定；`watch.*` 计数满 10 期再读哪类有用 |
| 赛后笔记与联赛读数有效期 | 赛后表现 21 天、联赛近期读数 14 天（近期窗口 14 天）；被新一场取代的赛后笔记留作观察项依据，清理不退役 | 丙 | 机器 2026-12-15 定的默认，没有回测 | `profile_notes.TTL_DAYS`、`postmatch.LEAGUE_RECENT_DAYS`、`profile_notes.LIFECYCLE_FAMILIES` | 改数＝Jun 定 |
| 赛果三源制、禁嘴算 | 数字只来自 store 或本体函数 | 乙 | 宪法 §5 | 守卫 `devig`、`outcome_90`、`brier` | |
| 前瞻样本首次入选即冻结 | 样本账有锁与原子写 | 乙 | `evidence/2026-10-05-sample-ledger.md` | `rsi_samples.py` | |
| 首发复核窗口 | 开球前 20–75 分 | 乙 | 2026-10-26 去会话化（26150 的首发复核没发出）；10-27 下限 45→20（事故 `INCIDENTS.md` §B8） | `lineup_watch.LINEUP_WINDOW_MIN` | 来源顺序 Jun 2026-11-23 定 |
| 双源混合 | titan007 与 500 等权；任一面差 >30pp 不混，模态面不一致时 >15pp 不混 | 乙 | 2026-09-15 双源可比 n=264：等权混合 BSS +0.57% [+0.01, +1.15]（纯 titan007 的区间含 0）；出处只在代码文档串 | `zucai_prep.BLEND_*` | 文档里此前查不到这条，归属账是第一处 |
| Jun 点名的标签全部继续采集 | 分析包只调编排，不删采集 | 甲 | Jun 2026-11-23 | — | |

## 七、阅读、表达与协作（都是甲类）

| 条目 | 出处 |
|---|---|
| 对话用简体中文，命令与文件名保持原文 | Jun 2026-11-16 |
| 分析要客观独立、不迎合，含对他自己的规则；结论带 n 与区间 | Jun 2026-09-27 |
| 分析包按他的固定问题排，深研到齐后一次出齐；26169 起试读版式 | Jun 2026-10-14、2026-11-23 |
| 完整 SOP 任务不以中间包交差 | Jun 2026-11-13 |
| 崩塌故事启发式保留作参考，与条件表冲突两边都写 | Jun 2026-10-13 |
| 人群层标资金去向并查「富勒姆型」 | Jun 2026-10-18 |
| 死亡场同构对位、赛程损耗表（含国家队窗口）、平局排序常驻分析包 | Jun 2026-10-28、2026-11-06、2026-11-19 |
| 分析包首页四块（今日盘面难度 P9、Nutmeg 当日推荐票、洞卡、票形对照），不再用「空仓」作结论词；§1g 平局排序换成平局判读（五档＋理由，前两档计数与旧前 7 位并排 10 期） | Jun 2026-12-14（规则 a、许可证、字典形不改） |
| 分析包票形清单按单票帽 ¥800：主形 2单7双 ¥256；并排白防线 ¥256、2单6双1包 ¥384（新增跟踪）、丢光 C（帽 ¥800）；易段再并排 4单5双 ¥64；1单8双只在他要时列；胜负彩 14 场形、5单4双、9双不再列；半热板 3单6双标「跟踪中」并列 2单7双；首页读 ¥800 帽版回测小 JSON | Jun 2026-12-14（经协调会话转达；常设定额单票同日由 `account standing --from-issue 26185 --slip-yuan 800 --issue-yuan 1000` 写进记分牌，26185 起 ≤¥800） |
| 分析包票形只留五形：14 场看法稿（新）、初稿 D0（原价，刹车生效换刹车档）、胜负彩初稿、字典主形 2单7双、白防线形；淘汰替代 3单6双、盖平变体、易段 4单5双、1单8双、帽内 max-P、丢光 C（`shape.drop_c` 不再新记、历史保留）。14 场看法稿＝研究处方平铺 14 场，不计成本只看不买；包＝这场样本作废，所以包也要留倾向面与看不透的理由（26185 起 `packet-check` 查 `full_lean`/`full_why`）；计数 `view.*` 逐期记 | Jun 2026-12-14（取代同日上一行的票形清单；处方的面、初稿 D0 算法不改） |
| Telegram 只推需要他动作的事 | Jun 2026-10-05 |
| 竞彩建议不把「今天不打」当默认答案；叙述性分析要有明确判断 | Jun（记忆 `jczq_advice_style`、`wc_report_bold_opinion_feedback`） |
| 治理建议不能只加门槛，要同时给提速方案 | Jun 2026-11-16 |
| 票面截图＝真实下单，除非他明说是试玩或未付款 | Jun（记忆 `user_screenshots_are_real_purchases`） |
| 约束他将来行为的承诺由他签，机器不代签；提案签字只能他本人记 | Jun 2026-10-06 |
| 并回 main、推送、装载定时作业、对外发送，都要他当次同意 | Jun 2026-11-19、2026-11-23 |

## 八、已经证伪或退役的结论（财富：挡住重复劳动）

每条都能从证据或脚本复跑。重开其中任何一条，要先拿出比原证据更强的新证据。

| 结论 | 读数 | 证据 |
|---|---|---|
| 判断层≈市场，没有策略族回报为正 | 403 天回放 | `evidence/2026-10-01-replay-gym.md`、`nutmeg gym run` |
| F14 表态面集合命中高于市场覆盖 | 证伪，n=77（量到的是热门低估） | `evidence/2026-10-19-rsi-protocol-v2.md` |
| F11 研究点名的保险面有翻车识别力 | 证伪，n=80，[−35.1, +0.1] → C19 永久退休 | 同上 |
| F17 名气热门被高估 | 证伪，n=40（序贯第一看止损） | `evidence/2026-10-09-polymarket-attention.md`、`nutmeg rsi status` |
| CR2 高关注大热被全国人群多买 | 证伪，30 期，[−37.4, +34.0] | `nutmeg rsi status`（2026-11-22 判） |
| N0 噪音地板 | 判 falsified，n=80；判决口径有争议（整理计划 J1） | `nutmeg rsi status` |
| F9 拨动天平的场次 Brier 优于市场 | 跨线，转有害监测；r3 后无拨动场 | `evidence/2026-10-19-rsi-protocol-v2.md` |
| F19 真实·价内的翻车路径有残差 | 结账 inconclusive，n=51，只展示 | `nutmeg rsi status` |
| rubric 11 个带效应项的上限 | 逐项结账 propose_zero，全部退役 | `evidence/2026-10-19-rsi-protocol-v2.md#rubric-r2`、`#rubric-r3` |
| 审计码 C1–C14、C17 的拦截力 | 与置换基线分不开，降为记录 | `evidence/2026-09-27-rule-diet.md`、RULEBOOK「〇」 |
| 平局排序有超出市场价的信息 | 外部 64,485 场：队与联赛平局率无信息 | `experiments/prescreen/2026-11-06-draw-signals.py` |
| 赛程损耗格改变热门开出率 | 样本外 4,685 场与外部 79,595 场：效应≈0 → F16 退役 | `experiments/prescreen/2026-11-06-load-cells-*.py`、`evidence/2026-10-09-team-load-replay.md` |
| 近期状态差是未定价信息 | 已定价 | `evidence/2026-10-16-recent-form-check.md` |
| 休息、状态、Elo 六个因子能并进许可条件 | 开发段 30,172 场都没过 z≥2 | `experiments/prescreen/trials.jsonl`（`fav57_*`） |
| 研究标签及其组合有可复现信号 | 五轮挖掘无信号，只有热门带三源同向 | `experiments/prescreen/2026-11-10-factor-mining*.py` |
| 热门带 60–80% 被低估可以拿来下注 | F10 成立（n=150，[+3.1, +16.5]），但主要是比例去水的形状，不可 deploy | `experiments/prescreen/2026-11-16-devig-exponent.py`、`2026-11-04-F10s-*.json` |
| 胜负彩一二三赔个数能选场 | 个数是价格的副产品 | `experiments/prescreen/2026-11-07-sfc-*.py` |
| 任九 V1 锚到 0.64 能校准 | 样本量锚不住，锚了也不分票形 | `evidence/2026-11-17-prize-model-refit.md` |
| 「全国人群多买平局」 | 读法偏强；胜负彩对照后系数 −0.09 | `evidence/2026-11-16-frontier-retrofit.md`、`experiments/prescreen/2026-11-16-sfc-draw-control.py` |
| 读者两读 κ 能排把握 | κ 不进任何排序 | `evidence/2026-10-18-kappa-vs-outcome.md` |
| 2026-07-07 之前的旧引擎与规则 A–J、R1–R28 | 全部废止 | `CLAUDE.md`「历史警戒」；代码已删，git 可取回 |
| 审计门一组（`decision-audit-legs` 等） | ERROR 通道空置两周后删除 | `evidence/2026-10-13-audit-gate-removal.md` |

## 九、过期的（丁类汇总；改法在 `plans/2026-11-23-decisions-for-jun.md`）

| 条目 | 为什么过期 | 位置 |
|---|---|---|
| 宪法 §4、§6 的「Adjudication 账」「另立裁决」 | 裁决单随审计门 2026-10-13 删除，现在是登记时写 `--deviation` | `CONSTITUTION.md`、预审输出文案 |
| RUNBOOK B9 的 `--user-override`、「同时落 `<issue>-final-tickets.json`」 | 命令选项不存在；该文件 09-26 后无写入方 | `RUNBOOK.md` |
| 探索预算条款 | G1 已退役，没有在用的实验 | `CONSTITUTION.md` §4 |
| 拨动算术与 12:00 逻辑层解释 | r3 后 belief＝市场，11 月 207 张卡全是「跟市场」 | `stance.py`、`brief_writer.py`（整理计划 J2、J3） |
| F5 `price-band`、F9 的每日义务 | F5 已退役；F9 自 r3 起无拨动场 | 登记原件 `duties`（整理计划 J22） |
| 关注度列（F17）、CR2 线索 | 两条都已判 falsified。Jun 2026-12-02「可以撤，如果你觉得没有意义」→ 自 26177 期起只对有信号的场写全（PM−市场差超 ±2pp、富勒姆型三条全中），其余一行短写；取数与 CR 线索 ⚑ 不变。表态面（F14b，12-01 判 falsified，到数分不开）当时不撤。**Jun 2026-12-22「撤『关注度』『表态面』，留『初稿留丢』并标明已证伪」**：两列从决策表、页面、足彩初判包与 `rsi columns` / `retro loop` 撤掉（`lab.WITHDRAWN_COLUMNS`），登记、判决与历史不动；竞彩初判包的关注度格不在这次范围 | `zucai-packet.md` §1b 末段「人群一格瘦身」 |
| `structure_tiers` 的 `C14_*`、`HOT_TOP1`、`COLD_DRAW` 等常量 | 现役调用都是 belief 模式，矩阵模式无人用 | `nutmeg/decision/structure_tiers.py` |
| `zucai-packet.md` 里 10 处「六条件」与第 73 行「B 档 ≥5/6」 | 26169 起是许可条件 k/5、≥4/5 | `.claude/commands/zucai-packet.md` |
| 回放帽 ¥400 与初稿帽（26189 及以前 ¥800，26190 起 ¥512） | 账房「实际 vs 机器初稿」比的不是 Jun 看到的那张（整理计划 J7） | `gym/policy.py`、`account.py` |

## 十、分不清归哪类的（问 Jun，见清单 K 组）

- 提案账上待签、代码与规则表却写着「Jun 授权推进」并已实现的条目：P-6736c958、P-f01e77cd、P-2b35951f、P-14732093 四条 Jun 2026-12-02 都已签（提案账记「已执行」），这一问已清。
- 日总帽 ¥2,000、竞彩日帽 ¥400、两票合计 ¥1,600：文档里查不到谁在哪天定的，按金额线归了甲类。
- 预筛跑器的 z≥2 与 q=0.10、路由与起草员的预算上限：代码注写「改值由 Jun 签」，但初值是主循环计划定的。
