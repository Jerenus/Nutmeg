# RULEBOOK — 判读规则注册表

> 本表只放**现行**规则：「〇」实证表、仍为满级的规则、「八」审票否决、「九」判断 rubric、「十」人群假说。
> 2026-09-27 前的判读条文（表达阶梯 / 证据与偏移 / 旗系统 / 砍腿与双选 / 构票与预算 / 跨渠道）与 **audit 代码化映射（C0–C19 + INFO 参考表）**
> 原文在 `RULEBOOK-archive.md`（2026-10-08 归档，只作检索；偏离登记的条名仍用那里的 ID）。
> 战绩数字的唯一事实源是 `.nutmeg-data/scoreboard.json`；本表引用不复制。

## 〇、规则实证表（2026-09-27 规则瘦身，Jun 定：只保留有正向实证的规则）

**原则**：一条判断类规则只有在前瞻样本上证明「它标记的面比市场给的概率更常/更少开出」，才能影响票面。
没有实证的规则只记账（INFO），不提示、不拦截；判断统一由 belief 承载，票面结构由帽内按判断概率最大化 P 决定。
复核命令：`uv run nutmeg rsi weights propose --all`（T13，严格=可证前瞻样本）。（代码侧 `legs_audit.EVIDENCE_POLICY` 与整组审计门 2026-10-13 已删，实证表只在本文。）

**实验登记门（2026-11-13，Jun 签 P-574c4d0b ⑤）**：不再新增判断类因子实验；在途 5 个（F14b / F17 / F18 / CR2 / N0）跑到判决为止（2026-11-18 现状：F17 11-16 已判 falsified，N0 11-18 已判 falsified、判决口径待 Jun 复核；F14b 2026-12-01 已判 falsified（n=120）；F18 仍在途，以 `nutmeg rsi status` 为准；CR2 2026-11-22 已判 falsified（n=30），2026-12-30 按 Jun 的话在内核里退役，60 期那一步不再等）。新的判断类主张要登记，原件必须带 `external_prescreen`（外部样本 n ≥5,000、CI 不含 0、可复跑的脚本），`rsi register` 否则拒登记——内部样本只用来确认，不用来发现（24 个实验没有一条成为拦截或拨动规则；外部 6–8 万场回测两次改写内部小样本读数：平局排序、损耗格）。结构类实验与口径变更的续登记不受限。
**同日三条收缩（P-574c4d0b ②③）**：读者 B 从每日全量改为抽样（约一成、每周约 20 场，去留按文件标识哈希定；K1 已成立、K2 只监测，κ 不进任何排序）；损耗台账停逐场义务与机器旗标（F16 已退役，样本外 4,685 场与外部 79,595 场回测效应≈0），台账文件照写、只列事实，六条件④ 的机械判照读它。

| 规则 / 码 | 实测（2026-09-27） | 处理 |
|---|---|---|
| 包非硬币（2026-10-23） | 26136–26147 实票 18 处包 7 处第三面 <25% | **V5 警告**，只展示 |
| 博胆 ≤1（2026-10-23） | 排掉 ≥55% 模态面 n=5 死 5/5（期望 3.2） | **V5 警告**，只展示；n 小 |
| 薄单 <56%（2026-10-23） | 52 条死 23（44%）≈ 面均值 0.43＝市场 | **INFO**，§4 六查① 照列 |
| 任九死一格（2026-10-23） | 16 张 7 张 8/9，死格 5/7 为 20–28% 排除面；P 之和 1.66 实中 1 | 结构事实，不是规则；retro 不读成判断错 |
| 丢光 C 档形 vs 字典形（2026-10-25 计数账，Jun 批） | 26149 四场 C 档双选全开排除面，9/9 只有丢光 C 档的两形（max-P ¥648 / 4单5包 ¥486）；回放 26147–26149 的 `drop_c` 参考点 6.2% / 8.6% / 13.6% | **只计数（Jun 2026-12-14 淘汰：不再进包、不再新记 `shape.drop_c`，历史保留）**：`judgment draft` 出「参考·丢光C档形」与主形并排，§5 记两者 9/9；攒 10 期再议升实验，不拦票 |
| **期计数账**（2026-10-28 起每期 §5 更新；只计数不拦票） | **2026-11-23 起存在结构化文件 `experiments/issue-tallies.jsonl`**（P-090f8ff0，Jun 签）：每期每个计数项一条记录，累计用 `uv run nutmeg retro tally show` 现算，逐期明细加 `--counter <键>`，词表 `retro tally keys`。并排形 9/9（初稿、主形、丢光 C（2026-12-14 起不再新记）、白防线）、**14 场看法稿 `view.single|double|full|full_lean`（Jun 2026-12-14：单 / 双命中带市场预期，包的场数与倾向面命中；26152–26184 已回填，旧期倾向面记「缺」）**、B/b 档条件分档（旧包 k/6 记 `licence.k*`、26169 起 k/5 记 `licence5.k*`）、**条件逐条的 ✓ 组 / ✗ 组（`cond.b<条>.pass|fail`，C 档 `cond.c<条>.*`，2026-11-23 Jun 批）**与底部警告格（`licence.bottom`，①–⑤ 全不成立）、**否决项与两道门、C 档平局（2026-12-14 Jun 拍板）：`veto.none|any`（B/b 档有没有否决项：热门开出 / 场，26184 及以前按同一定义回算）、`gates2.yes|no`（B/b 档洞在热门 × 弱方能进球：热门开出 / 场）、`draw.c`（C 档开平 / 场，备注带市场平局 P 合计）**、**实票两项（2026-12-08 Jun 选「加」，26177 复盘提议 3）：`tickets.shared_excluded_open` 同期 ≥2 张实票同场一起排掉、市场 ≥30% 的面开出 / 场，`tickets.d_in_nine` D 档场放进实购任九九场盖住 / 票×场（26122 起已回补；26176 B1/B2 付款未明记 unknown）**、**许可单三项（2026-12-15 Jun「许可单开平从 26185 起单独计数」，26185 起、不回补）：分母＝当期许可口径可单且默认面是单的场，`licence.single` 单面开出（手记 `licensed_dan_open` 的机械版，手记记到 26184，两键不相加）、`licence.single_draw` 开平、`licence.single_draw_flip1` 其中研究翻车面写平的开平，都带市场预期；只计数，不进许可、默认动作与 packet-check**由 `retro tally auto --issue <期>` 从机读包、初稿与官方开奖串（实票两项另读登记簿）整期重算、整期替换，其余在复盘时用 `retro tally add` 记。到 26161 的旧账作为基线迁入（键 `≤26161`），原文逐字保留在 `docs/sop/RULEBOOK-archive.md`「期计数账原文」；26162–26168 七期的增量已补记，各期 §5 的计数原文整段存在键 `other` 下。不新增计数项；新增先改 `nutmeg/decision/issue_tallies.py` 的词表。**2026-12-19 加终审一族（26187 起，旧期不回填，只计数不拦票）**：`final.jun_single` 对 `final.machine_single`（Jun 胆表读法 ≥2/5 单 对 机器否决项许可的单，热门开出 / 条）、`final.double`（终审胜负彩的双）、`final.guide_model|final|price`（T3 选双的场：本地决策模型信号最强 / 终审选的 / 价格法）、`final.lean` 对 `final.ruling`（人裁清单我的倾向 / Jun 亲裁；Jun 委托的代裁 `by: nutmeg-delegated` 另记 `final.ruling_delegated`，并排各算各的）、`flip_rule.orig` 对 `flip_rule.rule`（翻车面原面 / 「对手抓不住→平」规则面）、`shape.final_sfc|final_rj`；口径在 `final_review.tallies`；每期逐步对错另由 `judgment final-retro` 出表贴 §5（只读，不进账） | 每格 n 到 10 期才读；凡 CI 含 0 不升实验；n=16 的 15/16 是热门串，不读成「不许可＝更稳」；T1 9/9 是退役形 n=1，学位置不学形 |
| C1 方向旗裸单、C2 旗面未盖、C10 | directional_flag_nonmodal n=61，p=0.68，与置换基线分不开 | ERROR→**INFO** |
| C4 conf 裸单 | conf_level n=61，p=0.20 | **INFO** |
| C5/C13 锚方完整度 | anchor_integrity 严格 n=47（<60），全样本 −11pp | **INFO**（未证实） |
| C6 无方向旗未全包 | nondirectional_flag_third_face n=61，p=0.44 | **INFO** |
| C7 活先例 | c7_live_precedent n=142，p=0.95 | **INFO** |
| C8 伪精确锚定 | belief_offset_anchor n=21 | **INFO**（未证实） |
| C9 开季刀 | crash_marker_modal n=61 | **INFO** |
| C11 虚假方向带 / C12 平局低估带 | 各 n=121，p=0.59 / 0.95 | **INFO** |
| C14 昂贵排除（死亡三证） | death_proof_count n=182，p=0.26 | **INFO** |
| C17 读判-票面一致性 | 「第三面更易开」n=130 已证伪 | **INFO** |
| m-四问③b、处方偏离未命名 | 从未量化 | **INFO** |
| ~~C19 研究点名保险却裸单~~ | 09-27 研究点名的保险面实开 33.3% vs 市场 26.9%（n=33，+6.4±15.1pp）；**F11 前瞻 v2 结账 2026-10-17 n=80 CI[−35.1,+0.1] 证伪**（保险点名没有翻车识别力） | **永久退休**（2026-10-19，按 F11 冻结原文） |
| C3 弃模态面、全包分配、C15/C15b 多票共享死点、C18 跨渠道矛盾 | 结构算术 / 自洽，不是预测主张 | **保留原级别** |
| 注金帽/刹车、没入账=没打、数据纪律 | 宪法 §4-§5 | 不变 |

**判决协议 v2（2026-10-19，Jun 裁「冻结原文为准」）**：实验按登记的 bound 判、在首次 n ≥ n_min 的结算 grade 上**只判一次**（此前每天重判＝可选停止）、带 `date_to` 的到期未够数记 expired；结算后只有监测实验（F9；2026-10-26 起加 K2）继续每日 grade。重判结果：F14 **证伪**（10-12 n=77，由 F14b 接替：表态 vs 市场同尺寸 top-k 逐场配对）、F11 **证伪**（→ C19 永久退休）、F9 跨线（转有害监测）、K1 成立（合并 κ，由 K2 逐项 κ 接替）；F5/F8/F13/F15/F16/G1 退役，R0/R1 转运维覆盖率指标。证据 `docs/superpowers/evidence/2026-10-19-rsi-protocol-v2.md`；`nutmeg rsi status` 是实时事实源。

**截至 2026-09-27 没有任何判断类规则拦截出票**；`decision-audit-legs` 的 ERROR 通道空置两周后于 2026-10-13 随审计门一组删除。将来有实证的规则（T13 严格 n≥60 且显著）接回 `betslip preview` 的否决层（V 系列），不再另设门。

**事前登记待检验（不影响票面；状态字样 2026-11-18 按 `nutmeg rsi status` 更新）**：F10 热门低估（历史 60–80% 模态面 n=378 实开 74.9% vs 市场 68.1%，单次扫描；前瞻 2026-11-04 结账 survived，n=150 CI[+3.1,+16.5]，未 deploy，只进分析包「热门带」列）；F14b 表态偏离市场排序时是否比市场准（在途 85/120）；F18 单关许可证（在途 6/60；许可证已作胆的门槛——在 F18 结账前它是纪律，不是有实证的预测主张）。~~F17 名气热门被高估~~（2026-11-16 序贯第一看提前止损，判 falsified，n=40）、~~F11~~（2026-10-17 证伪）、~~F16~~（2026-10-19 退役：有效样本 1%，台账照常只展示）。

**指标两段式（2026-10-26 Jun 定「RSI 验证完直接进 SOP、新指标要能马上用」；设计见 `docs/superpowers/plans/2026-10-26-iteration-design.md` Tier 3）**：
① **回溯预筛（当天）**：新指标先在 `experiments/decision-samples-v1.jsonl` 前瞻有赛果行上跑同口径残差与地板，过不了地板不登记。工具：`uv run python experiments/structure_align.py --indicator-json '{"id":…,"select":{"field":…,"equals":…},"face":"underdog|modal|home|draw|away"}' --json-out pre.json`（残差 CI 按日簇 bootstrap 与 rsi_grading 同口径；地板＝同池随机抽同 n 行 200 次的选择置换带，因为打乱赛果对简单残差无效）。**首跑 10-26**：F19 真实·未价 28 行 −10.9pp CI[−23.8,+4.8] 地板 [−16.1,+11.8] 不过；F10 b 档热门 85 行 +13.6pp 地板 [−6.0,+14.9] 不过——两条现役展示列按本口径都只是展示。
② **展示中（登记当天可用）**：过预筛即进分析包 §1 决策表一列，本表记「展示中·前瞻 n=0」；只展示，不拨 belief、不拦票。登记：`rsi register --by Jun <原件> --prescreen pre.json [--n-min ≥60] [--dry-run]`——不过地板 exit 1 拒登记；|效应| <10pp 写 `role: display_only`（status 列「展示中」，不 grade 不判决）。
③ **前瞻确认**：n_min 按预筛效应量定——|效应| ≥10pp 登记 n_min=60（每日 15–30 场约 3–6 周到期），<10pp 不登记拦截候选、永久只展示；判决仍按 v2 单次结账，survived 才接 `betslip preview` V 系列。 K2 10-26 起 `role: monitor`（只 grade 不判决，与 F9 同）。
④ **口径变更＝新 epoch**：SOP 改动涉及指标输入时开 `<指标>.v2`，旧 epoch 冻结结账，展示列不中断。命令：`rsi epoch --exp <id> --reason "<口径变更>" --by Jun [--dry-run]`（旧 epoch 先试 v2 结账再 retire 标 epoch_closed；副本 `experiments/registry/<id>.v2.json` 沿用 spec/duties、n 从 0；只许人跑，不自动触发）。
再快只能降 N0 地板＝用假阳性换速度，不做。现役展示中：F19 价内/未价、F18 许可证、人群列（PM 钱向/CR2）；2026-11-23 起加三条前瞻监测——「例外提示」里的真实·洞在热门（F20）、B/b 档许可条件 ①–⑤ 全不成立的底部格（F21，目标组 n_min 30）与「初稿留丢」（S2），都只展示，不进默认动作。2026-11-30 Jun「丰富许可单的读法」：B/b 档 k/5 在分析包里读作「强·5/5 / 可单·现行 / 新读法可单·试行（k=2–3）/ 不许可 / 底部格」（`packet_doc.licence_reading`，只展示），同日登记 F22（k=2–3 这一格的热门残差 > 0，目标组 n_min 120，CI 上界 < 0 才证伪）；**许可门槛当时仍是 ≥4/5**，F22 结账成立后由 Jun 另签才改规则 a。**2026-12-14 Jun 拍板 B/b 档许可直接改看否决项（26185 起，见「规则 a 改条」），不等 F22 结账；F22 登记不动、读数照出，读法标签随之改成「强·可单 / 可单 / 否决 / 底部格」**。同日对「损耗、近期状态、强度评分能不能并进许可条件」跑了外部预筛（≥57% 热门，开发段 30,172 场）：休息 ≤3 天、休息比对手少 ≥2 天、近 5 场积分比对手少 ≥4 / 多 ≥6、表内 Elo 期望比市场低 ≥5 / 高 ≥5 个点，六个因子开发段都没过 z≥2（试验账 `fav57_*`），不进条件，损耗与状态仍只作事实展示。**2026-12-15 Jun 要求「翻车分两步」**：热门疲劳（无/中/高/unknown）× 对手能抓（无/中/高/unknown），两步都成立（疲劳 高 × 能抓 ≥中）才在分析包合并读数、一览、洞卡里出整行，只成立一步写小字、不加权；**不进否决项、不改许可、不改 F18 与 F20 的定义**；新开独立计数列 `fatigue2.yes|hh|partial|no`（期计数账，26185 起，`retro tally auto` 机械算）。样本内回看 26152–26184 两步组 54 场热门开 63%、市场 70%（−6.8pp，CI 含 0，规则看过结果后改过）——不是证据，只是方向不反。规则与阈值见 `nutmeg/decision/fatigue_upset.py`、归属账第五节。

**观察量（2026-10-27 探照灯 P2/P3，不是指标、不登记实验、不进票面）**：① **理由引用矩阵行 k/n**——桥后改动的理由能指到 §1c 反证矩阵某一行的占比（retro §5⑪），量的是「研究产出↔消费」回路有没有接上，20 期后读；② **未收敛场许可胆 开/总**——研究 `coverage.converged=false`（◇）的场里许可胆的命中，20 期后决定 ◇ 是否升为门。两者在回路接上之前都只是读数，不改任何格。

**退休（沿用 2026-09-26）**：l-归零；死亡三证作排面前提（代码里残留的「三证判死的面在 belief 里清零」2026-11-13 删除，P-70233890：各档证数的面开出率都≈市场价，3/3 两个多月只出现 1 次，那一次把 belief 挪了 22pp）；B5c 矩阵作出票前提；**「弱势方路径 real/strong → 至少双选」**（2026-09-27 退休：弱方路径的强度改为拨 belief，结构交给 P）；**胜负彩大胆单选渠道规则**（2026-09-27 退休：C1/C19 在所有渠道都已不拦截，渠道差异不再需要）。

## 仍为满级的规则（2026-10-08 按代码核对；条文全文在 `RULEBOOK-archive.md`）

| 规则 | 现行动作 | 代码 |
|---|---|---|
| C3 弃模态面（含 top1−top2 <1pp 噪音带）、模态组合错配、全包名额被同价支配、排面与对位机制相反 | WARN，记账 | （代码 2026-10-13 已删：原 `legs_audit` 的 `modal_face_dropped(_flat)` / `modal_stack_mismatch` / `full_cover_allocation_dominated` / `excluded_face_contradicts_read`）；审票时由 `betslip preview` 的摘要与 `/zucai-packet` §1 决策表看 |
| C15 / C15b 多票共享被排面、共享裸单（含联合同死概率） | WARN；与已购票共享裸单在审票侧是 **V2 否决**（「八」） | `shared_exclusion` / `shared_naked_single` / `shared_naked_joint`；`review.py` |
| C18 / C18b 跨渠道立场矛盾、买回足彩已排的面 | WARN；未显式映射身份只报 INFO | `cross_channel_stance_conflict` / `cross_channel_excluded_face` |
| **l-权重表 + 锚归零**：拨动须含官宣或确证结构级证据，否则归零；`form_state` 每条 ≤1pp；shift 峰值 ≤ 证据预算；无官宣 ≤10pp、有官宣 ≤15pp | rubric 派生的 tilt 同样过这道算术 | `stance.TIER_PP` / `ANCHOR_TIERS` / `KIND_PP_CAP` / `apply_tilt` |
| **g-scope 身份脊柱**：一场一个内核 `match_id`；竞彩编号、足彩场号、titan007/500 id 都是别名，只走别名表（`<期>-channel-map(.auto).json`），缺一环显式跳过，不按队名或 fair 值反查 | 校验强制 | `zucai_identity`、C18、`zucai-night-calibrate` |
| **规则 a 定线·降形价帽（2026-11-10 Jun 签）**：许可单凑不够字典主形时可降一形，但票价不得高于该板型降形价帽——热板 ¥128、半热板 ¥256、冷板 ¥256（128 期回测全中时奖金中位以下的最贵一形：热 ¥159 / 半热 ¥428 / 冷 2单7双 ¥283、1单8双 ¥491，每格中 7–12 次）；高于就不出票，1单8双 ¥512 不再是降形落点；A 档（≥80）六条件 4/6 不算许可单。近五期两读并排：降形读 3 张 ¥512 全灭（三条单全开、死在双），26162 全中单注 ¥132。取代包里的「两读并列」 | 许可证纪律，`/zucai-packet` §2 规则 a 与 §2a 票形字典；只在文档层，`judgment draft` 未入码 | `experiments/prescreen/2026-11-07-defense-width.py` |
| **规则 a 补条·边线场按低一档（2026-11-16，P-2b35951f，Jun 授权推进）**：系统 P 在某条档位线（A 80 / B 65 / b 57 / C 45）上方不到 2pp 的场，默认动作与许可单资格按下一档算——比例去水有 2–4pp 的误差带（外部 3 万场标定），78.9% 与 80.3% 不是两种状态；线下方的本来就在下一档。只降不升；`judgment tier-edges --issue` 列出这些场 | 26163 场 11 苏格兰 78.9%（修正口径 80.1%）、26165 场 6 希腊 66.4% 与场 14 葡萄牙 66.4%（B 线上方 1.4pp → 按 b） |
| **售日重研只重研有新事实的场（2026-11-16，P-14732093，Jun 授权推进）**：提前一天出包的期，截止日只重研三类场——`research fact-flags --issue` 有反证的场、档位变了的场、截止日新官宣名单的场；其余沿用前一天研究。重研前先把旧研究文件（含竞彩侧 reused 副本）移走。理由：26158 / 26160 都做过售日全量重研 14/14（26160 改写研究处方 9/14 场），费用等于再研究一整期；改写本身有没有让票变好没有统计过，只核有新事实的场是把钱花在能改决定的地方 | 截止日 11:00 备料后自动核验 → 读 fact-flags |
| **规则 a 补条·六条件④机械判（2026-10-24 Jun 批，26148 复盘）**：胆的六条件④「无欧战轮换」不得靠「未官宣」记 ✓——锚方 `rest_days ≤4` 且上一场欧战/杯赛且停售前无名单 → ④ 记「?」＝不成立（研究 q5_no_rotation_window=false 同义）；只改胆的资格，不改 P（F16 回放 n=598 负荷已定价）；损耗台账覆盖补 API-Football 全联赛日程（`nutmeg load fetch-schedule`） | 许可证纪律，`/zucai-packet` §1 条件列 + §2 胆表「停售前拿不到的信息」列 | `team_load.SCHEDULE_DIR` / `research_intake.LICENSE_KEYS` q5 |
| **规则 a 补条·⑥ 移出计数、逐条标记进机读字段（2026-11-23 Jun 批）**：许可条件原第 ⑥ 条「不与其他票共享」不再计入 k——它管的是票的结构不是这场比赛（26152–26168 能解析的 B/b 档行里恒为 ✓），共享裸单由审票 V2 否决管。26169 起 B/b 档记 k/5（①–⑤），门槛顺移一格、线不变：≥4/5 单、3/5 双并标缺、≤2/5 不生胆（**这道条数门槛是 26169–26184 的历史口径，26185 起 B/b 档被下一行「许可改否决项」取代**）；上面定线里「A 档 4/6 不算许可单」读作 3/5；26168 及以前的包仍按 ≥5/6 读。条件逐条的 ✓/✗/? 同时写进旁车 `marks`（B/b/C 档必填），复盘按条记账（期计数账 `cond.*`）。只改记法，不改许可的松紧；门槛改不改等逐条的账与 F21（①–⑤ 全不成立的底部格）有读数再议 | 许可证纪律，`/zucai-packet` §1 条件列 | `packet_doc.licensed_single` / `LICENCE_MIN` / `marks` 校验；`bridge._license`；`issue_tallies.mechanical` |
| **规则 a 改条·B/b 档许可改看否决项（2026-12-14 Jun 拍板「直接改成否决项规则」，不先跟踪；26185 起）**：B/b 档**没有否决项就可单**。否决项三条：① ①–⑤ 全不成立（底部格，F21 的同一格）；② 锚方 fail（研究 `anchor_integrity=fail`）；③ 预警 ≥2——锚方 fail / 崩塌候选（rubric `S_crash_candidate=yes`）/ 轮换窗口（`q5_no_rotation_window=false`）任两项。研究转录缺、条件标记缺都按「核不了」不许可。没有否决的候选**按市场 P（最大面）从高到低**取主形要的条数（降形价帽、板型字典、不出票的条件不变）；①–⑤ 全成立标「强」。①②③ 降为展示、不进许可；④⑤ 保留展示（④ 的轮换另由预警管）；`marks` 照旧必填、逐条账照记。A 档仍按条数（≥4/5，A 档的否决项口径未定）；C/D 档不许可单。26184 及以前的包按历史条数口径读，页面与桥按期号自动选口径。依据：`.nutmeg-data/reports/2026-12-14-licence-conditions-review.md`——33 期包 B/b 134 场，条数分不开热门开不开（2–3 条 80%、4–5 条 67%，市场都约 68%；门槛 ≥4/5 只挑出 12 场开 8），拖后腿的是底部格（11/24）与锚方 fail（29 场开 48%）；回看画线，「无否决 94 场开 83%、有否决 40 场开 48%」是同一批数据上的描述，不是前瞻验证。这是放宽：B/b 约七成的场没有否决项 | 许可证纪律；推翻或回改要比这份回看更强的前瞻证据：期计数账 `veto.none` / `veto.any`（`retro tally auto` 机械算，26184 及以前按同一定义回算），有否决组满 30 场读一次 | `packet_doc.licence` / `licence_rule`（`VETO_FROM=26185`）/ `licence_warnings`；`load_packet` 挂 `row["licence"]`；`bridge._license`；`packet_pick.audit`；起草员 `row_default(vetoes=…)`、`decide_shapes`；`judgment licence --issue` 列新旧对照 |
| **C 档五条件 ①② 重写（2026-12-14 Jun 拍板；26185 起）**：旧 ①「研究面≠市场模态或系统差 ≥3pp」与旧 ②「人群在另一边」在 26152–26184 的 136 场 C 档里一次都没成立（r3 后系统＝市场、C 档研究表态面全等于市场模态；PM 在 C 档热门面上从没低于体彩 1pp），C 档 ≥4/5 的门打不开。新定义只用出包前已有的字段：**① 研究排的第二面与市场不同**——研究保面 `research_stance.cover` 不是市场第二面（研究不保面记 ✗）；**② 人群压在热门**——Polymarket 热门面 mid 比体彩去水高 ≥2pp，且该场 PM 成交 ≥ 展示门槛 $20k（PM 无此场或量小记 ✗）。③④⑤ 不变；C 档默认双不变，≥4/5 仍只是候选博胆。新定义在 26152–26184 C 档 156 场成立 ① 34 场、② 8 场（只看成立频率，没有按赛果调参数） | 许可证纪律（C 档博胆的门）；计数 `cond.c1|c2.*` 照记，另记 `draw.c`（C 档平局：开平 / 场，备注带市场平局 P 合计） | `packet_doc.c_marks_12`、`pm_rows`；起草员对 C 档 ①② 强制机械判；`judgment licence --issue` 列出 |
| **规则 a 补条·作废场（2026-11-28 Jun 批，原话「可以规则迭代」，26172 复盘）**：停售前有**两个来源**确认某场改期 / 取消（500 足彩比分页状态栏标改期类字样，加各家报价整体停盘；或联赛 / 俱乐部官方公告）→ 这场按作废场摆：九场里任放一面，不算单也不算双，占掉字典主形里的一个单位；剩下的场照原字典与许可规则走，许可单要求的条数相应减去作废场的场数（冷板两场作废＝七场全双也可出），票价仍受降形价帽与期内各条注金线约束。只有一个来源时当普通场。作废与否以官方开奖为准（补赛期限的条文未核，票的备注里写明这条风险）。信号由 `zucai-lineup-watch` 在停售前 4 小时内巡检并推送，只展示不改票；预审对作废场的全对概率仍按普通场算，摆法与概率由人在备注里写明 | 26172 场 10、13（荷乙改期）：约 295 家公司的最后改价停在 19:22 / 19:40，停售 22:00；同价 ¥256 全对概率 7.26% → 21.00%（两场各放一面、七场全双）。用当晚页面回放，报价停盘这一路 21:36 报出场 10、21:52 两场都报出，偏晚，主要看状态栏。149 期里 6 期有作废场；有奖金数据的 4 期任九单注 3,838–177,668，没有看到被摊薄 | `nutmeg/decision/void_watch.py`；`lineup_watch.watch(void_watch=True)`；`tests/decision/test_void_watch.py` |
| 封闭词典（方向 / 无方向旗、`crash_markers`、先例 `alive/dead/none`、标签）：词典外的剥离进 note 并留痕，不阻断 | 入库桥 | `research_intake` + `legs_audit` 词典（2026-10-13 起 `legs_audit` 只剩词典） |

`decision-audit-legs` 及审计门一组已于 2026-10-13 删除（ERROR 通道自 09-27 起为空）；出票前真正的否决只在 `betslip preview`（「八」）。

## 八、审票否决表（2026-10-01 定位：机器＝风控官，`nutmeg/decision/review.py`）

| 码 | 级别 | 规则 | 实证 |
|---|---|---|---|
| **V1** | 否决 | 期望回报率 E[派奖]/投入 < 0.5（竞彩：每串 P(全中)×模态赔率连乘；足彩：**奖金模型** `zucai/prize-model.json`，E[奖金·1{中}] = e^{a+sd²/2}·Π_i Σ_{A_i} q_i·p_i^{−b}，报「市场口径 × 判断溢价」；无模型文件退回 P(全对)×中位数并标明）；0.5–0.65 警告 | 403 天回放：帽内 max-P 竞彩 −20%、任九 −58%，CI 不含 0；"中了也亏"的双选×双选（jczq-combos 盲区）。奖金模型（`scripts/zucai_prize_model.py`，2026-10-01）：任九 n=41 log(prize)=−5.25+1.007·S，corr 0.95，b 的 CI95 [0.91,1.11]；胜负彩 n=38 b=1.13。中位数口径把热板票高估十倍（max-P 42 期中 11 次，中时奖金中位 ¥215 vs 全局 ¥4,098）；b≈1 ⇒ 市场口径下任何票面形状的期望回报≈返奖率（回测 max-P 模型 0.84 vs 实际 0.43，差在 11 次命中全落热板） |
| **V2** | 否决 | 与同日/同期/跨渠道**已购**票共享裸单（自由票自己不审；审常规票时，自由票也算已购票，27001 起） | 26122 四票联死 73.8%、26133 两票联死 ≈60%、09-28 五票同死 004；gym 里真票 vs 机器同日/同期差额全来自此类结构 |
| V3 | 警告 | 倍数 >10，或单票 > 日帽一半 | 26121 ×50 中过一次（+600）、26129 四票 ¥1,164 全灭——方向不一致，只记录 |
| 止损 | 否决（预审） | 月度止损已触发（宪法 §4）：常规票 `betslip preview`/`preview-set` 退出码 1，登记不受限（2026-10-06）；自由票不受此限（27001 起），但越线后自由票里不能有胜负彩；**越线后 Jun 实买传统足彩 14 场时只买任九，胜负彩只按纸面出，自由额度之外的预审照记 ⛔（2026-12-27 Jun 定；进球彩、竞彩不在本句内，2026-12-29 Jun 定；条文在宪法 §4）** | 纪律不是预测主张；刹车行权两次均为负样本（记分牌，累计多亏 677）——事后都证明那一刻最不该靠意志力 |
| 日帽 | 否决（预审） | 同一下单日已登记实购（所有渠道，含自由票）+ 这张常规票 > ¥2,000（宪法 §4，2026-10-12 入代码）；`preview-set` 把组内同日的票先累加；登记不受限，审票记录记 `DAYCAP` | 纪律不是预测主张 |
| 本期合计 | 否决（预审） | 27001 起：一期里所有按期的玩法（胜负彩、任九、进球彩、半全场）实票合计 > ¥1,024，刹车或当期承诺更严取更严；算在常规票上（宪法 §4「自由额度」）；登记不受限，记 `BRAKE`（进球彩只入账、不记码） | 纪律不是预测主张 |
| **V5** | 警告 | （2026-10-23）包放在第三面 <25% 的场；一张票博胆 >1（排掉 ≥55% 模态面的单/双） | 26136–26147 实票：18 处包里 7 处在非硬币场（含 26137 退役三包形、26147-T1 ¥256 买 17% 的面）；博胆 n=5 死 5/5（市场期望死 3.2，n 小）。只展示不否决，证据页 `docs/superpowers/evidence/2026-10-23-26147-rule-iteration.md`。**2026-11-06（26159）**：研究处方全包的场，V5 的包警告在桥与审票里读作「研究包」不读作浪费（26159 四张实票包 1 米兰，第三面 11.5%，开 0-2；`preview` 代码未改，只改读法） |
| V6 | 提醒 | （2026-11-13，Jun 签 P-f3689160）任九票「中了大约拿多少」：奖金模型 log(奖金)=a+b·S 在「这张票中了」的条件下逐场卷积出 S 的分布，报每注奖金中位数、±1sd 带与「中了也不回本」的概率（奖金 < 票价）；概率过半记 ⚠️，否则 ℹ️。**只提醒不否决，不改规则 a**。2026-11-17 起期页头部也列出初稿各任九形的这一句（取 `judgment draft` 落盘时的审票原句，不另算） | 26162：T2 1单8双 ¥512 中了估派 ¥284（约 −¥228），同样 9/9 的 W2 ¥256 估 +¥28、W3 ¥128 估 +¥156；形状越宽，票价涨得比中时奖金快。事前口径下同一张 T2 的不回本概率 18%、26156-T2 30%（实中 ¥1,471）——是概率不是定论 |
| **V4** | 否决 | 任九选 >9 场（容错复式）：渠道目前不可购（2026-10-12 Jun）。注数算法支持 >9 场，但买不到的票不该过预审 | 事实约束不是预测主张；票形回测里 10–12 场容错形曾是唯一「不靠胆不靠包」的族，渠道不支持即退役（`docs/superpowers/evidence/2026-10-12-renjiu-shape-backtest.md`） |

**任九票形字典（2026-10-12，`docs/superpowers/evidence/2026-10-12-renjiu-shape-backtest.md`；只避坏装置，不选形追 ROI）**：102 期市场口径回测，奖金模型 b≈1 ⇒ 票形不改期望；唯一 CI 不含 0 的稳定亏损装置是「包」（3单3双3包 −53% [−77,−23]、3单4双2包 −56% [−84,−16]、4单3双2包 −51% [−81,−12]）；单票基准 ¥800（2026-10-12）下 9 场形的梯子 9双¥1,024（超帽）→1单8双¥512→**2单7双¥256**→3单6双¥128→4单5双¥64→5单4双¥32；默认 2单7双（1单8双 去最大奖后 −58% vs −26%，CI 互含，只在第 2 条单 <65% 时用）。按系统 P 四档的场数选主形见 `/zucai-packet` §2a；退役形＝≥2 包的任何形、第 3 条单 <75% 的形。

否决＝改票后再审；人坚持原票可登记（登记是事实），审票行随票入账。**自由票不进本表（宪法 §4「自由额度」，2026-12-30 Jun 签，27001 起）**：登记时标「自由票」，不出审票结论、不记码、不记破例；两条已签的承诺（同一条未许可的单不放在本期所有票上、同场不一起排掉 ≥30% 的面）各报一行守或破，只报不拦。新增否决项必须先有回放或复盘实证（≥2 次独立样本），与「〇、规则实证表」同纪律。

## 九、判断 rubric（r1 2026-10-02 / r2 2026-10-19 上限退役 / **r3 2026-10-20 全部上限退役**，`nutmeg/decision/rubric_items.py` / `rubric.py`）

研究层对固定问题表逐项作答（每项：答案、成立概率、来源、采集时间、可弃权）；`stance.tilt` **由答案派生**，不再手写。参考 Jev（类型化问题→概率，不生成解释）、HealthBench（逐例二值标准 + 负分项 + 评分器被评测）、协议级 rubric（分阶段合取、一票作废）。

| id | 阶段 | 类型 | 选项 | 效应 | 上限 pp | 来源 | 派生 tier | 版本 |
|---|---|---|---|---|---|---|---|---|
| `F_absence_home` | fact | noul | p∈[0,1]/null | down:home | 0（r2 退役，原 6） | 必填 | — | r1 |
| `F_absence_away` | fact | noul | p∈[0,1]/null | down:away | 0（r2 退役，原 6） | 必填 | — | r1 |
| `F_suspension` | fact | choice | home/away/both/none/unknown | down:side | 0（r3 退役，原 4） | 必填 | official | r1 |
| `F_rotation` | fact | choice | home/away/both/none/unknown | down:side | 0（r2 退役，原 3） | 必填 | — | r1 |
| `F_goalkeeper` | fact | choice | home/away/none/unknown | down:side | 0（r2 退役，原 3） | 必填 | — | r1 |
| `F_venue` | fact | choice | home/away/none/unknown | down:side | 0（r2 退役，原 2） | 必填 | — | r1 |
| `O_other_event` | fact | choice | home/away/none/unknown | down:side | 0（r2 退役，原 2） | 必填 | — | r1 |
| `S_anchor_side` | structure | choice | home/away/none/unknown | 只记录 | — | — | — | r1 |
| `S_spine_intact` | structure | noul | p∈[0,1]/null | down:anchor:no | 0（r2 退役，原 3） | 必填 | — | r1 |
| `S_underdog_path` | structure | noul | p∈[0,1]/null | up:underdog | 0（r2 退役，原 2） | — | — | r1 |
| `S_draw_mode` | structure | noul | p∈[0,1]/null | up:draw | 0（r2 退役，原 2） | — | — | r1 |
| `S_crash_candidate` | structure | noul | p∈[0,1]/null | down:anchor | 0（r2 退役，原 2） | — | — | r1 |
| `S_dead_face` | structure | choice | 3/1/0/none/unknown | 只记录 | — | — | — | r1 |
| `M_market_read` | price | choice | agree/overpriced_fav/underpriced_fav/underpriced_draw/unknown | 只记录 | — | — | — | r1 |
| `M_facts_priced` | price | noul | p∈[0,1]/null | 只记录 | — | — | — | r1 |

**聚合（协议级，`rubric_to_tilt`）**：pp_i = 上限_i × p_i（p<0.5 不成立）；效应把 pp 从一侧挪到另两面按市场比例分配；**事实层（7 项）无一成立 → 预算 0（无锚归零）**；`S_anchor_side=none` → 全部归零；`M_facts_priced` 成立 → 事实层 pp ×0.5；shift 峰值 ≤15pp；派生 tilt 的 evidence 逐项带 `item/tier/kind/pp/source/captured_at`，走原 `validate_stance/apply_tilt`。
**强制弃权（反"把没说的当成说了"）**：标"必填"的项答是/有效选项而无 source、或 captured_at 非法/晚于开球 → 改为弃权并记 `coerced`，不拒收整份研究。**rubric 永不导致拒收（2026-10-02 晚，保护池子）**：分析员漏写 rubric＝全部弃权跟市场（记 `rubric_missing`），表外选项/越界概率/不合法整体分布改为弃权或丢弃（记 `rubric_notes`）——拒收会烧 40 场/日预算并在 R0/R1 覆盖上留缺口；漏答率在两读报表里数。
**r2（2026-10-19，Jun 裁「可以」）**：按本节「结账与退役」的规则执行——9 项 T13 propose_zero（F_absence_home/F_absence_away/F_goalkeeper/F_venue/O_other_event/S_spine_intact/S_underdog_path/S_draw_mode/S_crash_candidate）+ F_rotation（propose_change −14.1pp，与效应方向相反）**上限退役**；问题照问、照记账、T13 逐项照测（`EFFECT_ITEMS`），拨动只剩 `F_suspension`。问题表一字未改，r1/r2 答案一起结账（`SUPPORTED_VERSIONS`）；`derived_from` 记聚合用的版本。逐项数字见 `docs/superpowers/evidence/2026-10-19-rsi-protocol-v2.md#rubric-r2`。

**r3（2026-10-20，Jun 裁「批」）**：语料补回板面通路孪生的研究标签后，`F_suspension` 严格 n 136→191、observed +9.5→+0.6pp（p 0.04→0.90），T13 propose_zero（收件箱 RSI-f94e4c）→ 上限退役。**起没有任何一项拨动，belief＝市场；研究的作用只剩表态面（F14b 量）与逐项记账。**问题表一字未改，r1/r2/r3 答案一起结账；某项将来逐项结账出线（above_floor 且两窗同号），按本节治理以新版本恢复上限。证据 `docs/superpowers/evidence/2026-10-19-rsi-protocol-v2.md#rubric-r3`。
**负分项**：`X_narrative_only`（有拨动而事实层全弃权＝归零）、`X_post_kickoff`（T12）由代码派生；~~`X_risk_named_naked`（C19）~~ 2026-10-19 随 C19 退休。
**两读**：读者 B（`NUTMEG_MODEL_READER`，默认 haiku）只读分析员写下的证据层（不含 stance/rubric），对同一张表作答 → 侧车 `rubric-<code>.json` / `<期>-rubric-m<N>.json`；逐项一致率在 `analytics/rubric/<日>.md`；K1（合并 kappa）2026-10-08 v2 结账 survived，但合并 κ 被词表异质抬高——**K2**（2026-10-19 登记）逐项 κ 按项次加权，n_min 1,500 项次、CI 下界 <40 证伪；只收开球前的研究与开球前读的侧车。两读不独立（B 读的是 A 写下的证据），κ 只量「能否从证据复原答案」。
**结账与退役**：每个带效应的项是 T13 因子 `rubric_<id>`（`experiments/rubric_rows.py`）；`propose_zero` → 该项上限退役；`propose_change` 只许把上限往下截；kappa<0.4 的项列入重写/删除清单。改判 `research override --tilt-json` 仍直接替换 tilt，研究标 `rubric_overridden`。
**读者 B 的 `belief`**（整体概率）只记账，不进 belief——F9 已证 LLM 整体概率≈市场。
**改判（2026-10-02 起）**：有 rubric 的研究，`research override` 必须落到项（`--items-json` + `--reason`）或 `--market`，不得直接写 tilt；tilt 从合并后的 rubric 按**当前版本**上限重新派生（`derived_from: rubric:<版本>+override`；r3 起无拨动项，改判只记账不动 belief）。理由封闭枚举：`new_official_info / evidence_tier_too_low / priced_in / research_contradiction / market_only`（无 rubric 的旧研究自动记 `legacy_tilt`）。改判账在判决页按理由分层（Brier 得失），净负的理由类停用。
**人的偏离（2026-10-02 起）**：`betslip register/preview` 对照机器初稿（`<期>-draft.json` 的「初稿」）报加场/丢场/放宽/收窄/换面；有差异时带 `--deviation`（`fact_self_judged / price_instinct / stake_allocation / structure_preference / other`）+ `--prediction`（一句赛后可核验）。不带只警告不阻断（登记是事实），但不进「人的偏离」账；账房 `account month` 按理由列净值与预测。**理由先于结果（2026-10-06）**：登记簿记 `deviation_at`（理由写下的时刻；同 slip_id 补登记沿用，换理由才记新时刻）与 `first_kickoff`（票内最早开球）；`deviation_at ≥ first_kickoff` 的理由单列「开球后才写理由」，不进按理由的净值——看过结果再写的理由是回看，拿它给理由类记功过会把运气记成判断。
**来源层级（只采集）**：事实项可带 `source_tier`（`club_official / league_official / press / aggregator / social / unknown`），r1–r3 不按层级加权；K2 结账后按层级看逐项有效性，再决定下一版是否按层级定上限。
**治理**：增删项 ①先写证据文档（结账数据或两读 kappa）→ ②`RUBRIC_CHANGELOG` 加一条 → ③`RUBRIC_VERSION` 升号，`SUPPORTED_VERSIONS` 决定评分器混不混旧版 → ④退役项写 `until`、新项写 `since`、只退上限写 `cap_until` → ⑤K2 与逐项因子按 `rubric_version` 过滤。`nutmeg rubric items [--version]` 打印当前表与变更记录。没有证据文档不许改表。

## 十、人群偏离假说（CR，2026-10-07，`nutmeg/decision/crowd_*.py`）

足彩是奖池均分：edge 只能来自「和全国人群分开、且人群错」的地方。逐场人群比例拿不到，人群偏离从**官方任九奖金反推**。设计：`docs/superpowers/specs/2026-10-07-zucai-crowd-notebook-design.md`（r2）。

- **模型**：`log 任九奖金 = a + b·S + γ·X`。S = −Σ ln p(实际赛果)（非作废场）；X = 触发面「实开数 − 市场期望数」；p 统一取 zgzcw `europeSp` 去水（全部期次同一源，混源会把源差当成人群偏离）。γ 用 Frisch–Waugh 两步 OLS + 按期 bootstrap 2,000 次。观测单位是**期**（每期一个奖金）。
- **方向**：γ>0 = 全国人群**少买**触发面（`crowd_bias=under`，role `cover`）；γ<0 = **多买**（`over`，role `fade`）。
- **结账**：`rsi grade --exp CR<k> --mode replay|prospective`；metric = 方向符号 × γ × 100（每多开一个触发面奖金变化 %，正数＝假说方向成立）；CI 下界 ≥0 survived，上界 <0 falsified，否则 inconclusive；**判决只认 prospective**，n_min 30 期，60 期仍跨线提 retire。grade 先核登记原件与内核冻结指纹，不符拒绝（改 trigger 走 `rsi amend`）。
- **trigger DSL（封闭）**：粒度 (场, 面)；字段 `face` `p_face` `p_home` `p_draw` `p_away`（%）`fav_face` `is_fav` `league` `league_group`(national/top5/other) `board_hot_count`（最大面 ≥65% 的场数）；**`pm_volume_k`（Polymarket 成交量，千美元）`pm_rank`（本期 14 场按成交量的名次，1＝最受关注）——2026-10-09 加，没上 Polymarket＝空，空值的叶子一律为假**；运算 `>= <= == in not_in`；`all/any/not` 至多 2 层；表外字段登记即拒。回放用 `crowd polymarket-backfill`（终场总成交，与赛前口径不同，所以触发用名次）。**CR2**「高关注大热被全国人群多买」（2026-10-09 Jun 签字，前瞻 26137 起；回放两块不一致：26090–26135 γ −53.3% 显著、26035–26089 −3.8% 为零）见 `docs/superpowers/evidence/2026-10-09-polymarket-attention.md`。
- **advisory → 约束**：只有 `rsi deploy` 过的 CR 的线索成为枚举约束（●）；之前一律 ⚑，只看不用。线索在字典序第三序以内：事实层否决 → 帽内结构 → 人群分开。
- **提名**：48 桶（3 纯面 + 面 × 5 市场档 × 3 联赛组）；门＝CI 不含 0 且窗口内实开 ≥8 次；**按 z = |γ|/标准误排序**（不按 |γ|：首轮 |γ| 前三全是稀有桶，未看过的块上翻号）；与已登记或已选候选触发集合重叠 ≥50% 不提。48 桶在 5% 水平期望约 2.4 个假阳性——候选只是提名。
- **签字**：候选写了 `mechanism`（为什么全国人群会这么偏）才能 `crowd sign`；首轮提名块 26090–26135，回放验证块 26035–26089；之后的提名扫全部已结期，验证只靠前瞻。
- **首轮读数（2026-10-07，zgzcw 口径）**：平局 z=4.42，26090–26135 γ=−24.1% CI[−34.0,−12.6]（n=46，提名块，预检时已看过）；**26035–26089 γ=−21.2% CI[−32.6,−9.5]（n=55，未看过的块）**——全国人群多买平局。另两条候选（五大联赛大热客胜 65%+、其他联赛主胜 35–50%）在未看过的块上翻号，未签。
- **对照读数（2026-11-16，不改上面的规则）**：同一写法放到没有选场自由的胜负彩二等奖金上，平局系数只有 −0.09 [−0.16, −0.01]（任九 −0.20），按中奖注数的口径看不到效应；任九奖金对热七场赛果的斜率 1.12、冷七场 0.74，扣掉胜负彩对照后差 0.26 [0.11, 0.40]——任九人群偏选热门场上票，平局面超额与选场搅在一起。所以「全国人群多买平局」的读法偏强；外部文献（瑞典、西班牙公布份额）方向是少买。CR-cand-1 维持未签。证据 `docs/superpowers/evidence/2026-11-16-frontier-retrofit.md` 四、五。

## 已退休/引擎时代常数（禁区，不再复述理由）

hafu 0/18 下架｜高赔串整票 0/38｜胜平负押冷门 0/23｜"3条冷腿堆100x" 必死｜恰净胜N 窄带禁区｜EV 语言否决判读（e条）
