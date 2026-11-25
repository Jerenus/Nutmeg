# 第 ② 块设计：深研改用英文写（2026-11-25，Jun 当日定「第二第三块要做」）

状态：设计稿，等 Jun 过目。本稿只定做法，不改任何现役文件；每一步落地前要的同意列在最后一节。
配套：第 ③ 块 `2026-11-25-presentation-zh-design.md`（展现层译回中文）；第 ① 块
`2026-11-24-s1-english-design.md`（系统一模型，已完成）。

## 一、要做成什么

深研（系统二）落盘的研究文件里，所有自由文字用英文写；机器之间传的都是英文；中文只在给人看的
地方出现（第 ③ 块）。现役流程在整期试跑通过、Jun 点头之前不换。

**这件事的理由要说清楚。** 第 ① 块两轮模型（多语言版与英文原版）都没有显示出「读深研文字比市场
隐含概率更准」，所以「给系统一模型供料」不是理由。做第 ② 块的理由只有三条，其中第一条量过之后
已经弱了很多：

1. 信源与正文同一种语言：现在的研究用中文写，但查的、引的已经基本是外文——2026-11-18 到 11-24 的
   73 份竞彩研究里，带原句的引文 924 条，其中 872 条（94%）是拉丁字母文字，中文 52 条。所以「换成
   英文能查到更多英文来源」这一条**基本不成立**，检索早就是英文的了；剩下的可能好处是正文不必再把
   英文原句转述成中文（少一道转述出错的机会），这一点没有量过。
2. 机器内部一种语言：系统一、读者 B、事实核查、补充考虑、分析包起草员读的都是研究文字，换成英文后
   不再中英混杂。
3. 以后任何英文小模型（包括系统一下一轮）可以直接读原生文字，不用再译。

**现在不知道的事**：英文写的研究，判断质量比中文写的更好、一样还是更差。一期 14 场的试跑回答不了
这个问题（n 太小），它只验工程上能不能用。要回答，得做第五节的随机对照。

## 二、现状（2026-11-25 摸底，代码位置见文末附表）

- 写的一侧全是中文：分析员定义 `.claude/agents/jczq-match-analyst.md`、输出契约
  `research_prompt.RESEARCH_JSON_CONTRACT`、rubric 问题表 `rubric_items`、逐场简报 `render_brief`。
- 研究文件里的**枚举值已经全是英文**（`anchor_side`、`stance.*`、`strength_balance.verdict`、
  `underdog_path.strength`、rubric 的 `answer` 等）；要换语言的只有自由文字字段（`summary`、
  `hole_location.detail`、`stance.falsifier`、`strength_balance` 里的状态与情景、`events[].event`、
  `underdog_path.routes`、`schedule.*`、`rubric.items.*.note`、`premise_corrections` 等）。
- 体量：现有研究 1,181 份；每份含中文的字符串中位约 3,000 字；近一周竞彩每天 4–21 份，足彩每期
  自有 1–14 份。
- 依赖中文的代码有五处（改成英文会坏或失效）：
  1. `research_intake._NO_PRECEDENT_PROSE`：靠「无先例 / 查无 / 未查到」识别「其实没查到先例」。
  2. `research_intake._PROSE_MARKERS`：在 `summary` 里找「①脊柱 … 成立 / 不成立」核对布尔字段，
     窗口 24 个字符。
  3. `lineup_watch`：从文字里把拉丁字母的大写词当球员名、用「缺 / 伤 / 停赛」和 `out` 等子串判缺阵；
     英文文字里队名、句首词都会被当成人名，`out` 还会命中 without、about。
  4. 按字符数卡的长度：`stance.MIN_FALSIFIER_CHARS = 8`、展示截断（260 / 300 / 40 / 60 / 120 字）、
     `packet_prompt.MAX_STDIN = 24000`。同样内容英文字符数约为中文的 2.5–3 倍。
  5. 前提纠正：`premise_corrections[].correct` 的文字会写进球队画像库，再喂回下一次研究的简报。
- 研究文件的发现规则是「`research-*.json` 与 `<期>-research-m*.json`」。**英文版不能放在同目录下
  叫类似的名字**，否则会被刷新、类型卡、事实核查、判决页当成多出来的研究。

## 三、三种做法

| 做法 | 内容 | 取舍 |
|---|---|---|
| **A 原生英文（建议）** | 提示词、契约、简报加一个语言参数；同一套结构与枚举，文字用英文写 | 调用次数不变；要改五处依赖中文的代码；研究工具本身换了，是一次结构性变化 |
| B 写中文、落盘后译英文 | 现役不动，每份研究多一次翻译调用，存旁车 | 这是第 ① 块设计稿里的过渡步骤 B；每份多一次调用，英文是二手的；检索仍按中文思路走，拿不到理由 1 |
| C 一次调用同时写中英两份 | 输出翻倍 | 两份会不一致，校验要做两遍，拒收率会升 |

选 A。B 只在 A 试跑不过时作退路；C 不做。

## 四、设计（做法 A）

### 4.1 语言是研究文件的一个属性

- 研究文件顶层加 `lang`：`"en"` 或 `"zh"`；没有这个字段的旧文件按 `zh` 处理。再加
  `names_en: {home, away, league}`（与第 ① 块样本结构里的同名字段一致）。`name` 仍用简报给的中文
  对阵名，展示与对号不受影响；球队身份靠 store id，不靠名字。
- 契约版本号升一位并带语言（现行契约 + `-en1`），rubric 版本仍是 r3：**题目、选项、分档规则一个字
  不改**，只把题目文字译成英文。rubric 的英文题面是这块里最需要 Jun 过目的东西（15 题）。
- 结构、必填键、枚举、数值字段全部不变。旧文件不迁移、不回译（历史译文账只给实验用）。

### 4.2 写的一侧

- `research_prompt.system_prompt(lang)`、`rubric_contract(lang)`、`render_brief(..., lang)`：英文版
  三段各一份，与中文版逐段对应；`rubric_items` 每题加英文题面。
- 分析员定义：新增 `.claude/agents/jczq-match-analyst-en.md`（英文正文），中文那份不动。无头调用
  按语言选文件；主循环的「深度分析」仍用中文那份，直到切换。
- **固定词表进提示词**：与历史译文同一张表（锚方 anchor side、中轴 spine、洞 hole、价内 / 未价
  priced in / not priced in、翻车 upset、强弱天平 strength balance、表态 stance、未证实
  unconfirmed 等，现存 `experiments/s1-translate-instructions.md`）。词表收成一处数据
  `nutmeg/decision/glossary.py`，三个地方共用：英文研究提示词、历史译文说明、第 ③ 块的回译。
- 约定句式换成英文并写死：`summary` 首句的「前提纠正：…」→ `Premise correction: …`；查不到 →
  `unconfirmed`；没有先例 → `No precedent found`。
- 检索不限语言：提示词写明「哪种语言的来源最好就查哪种（英文、当地语言、中文），引文保留原文，
  正文用英文写」。体彩规则、中超、日职等中文信息更全的题目不能因为换了语言就少查。
- 简报里的球队画像是库里的中文，原样给，注明「画像可能是中文，照读，用英文写」。

### 4.3 校验与读的一侧（按语言分支，中文路径一行不改）

| 位置 | 英文路径怎么办 |
|---|---|
| `_NO_PRECEDENT_PROSE` | 加英文模式（`no precedent`、`none found`、`not found`），配 4.2 的固定句式 |
| `_PROSE_MARKERS` | 英文标记（`spine` / `main line` + `holds` / `does not hold`），窗口按词数 |
| `MIN_FALSIFIER_CHARS` | 英文按词数（至少 5 个词） |
| 展示截断、`NOTE_MAX`、`MAX_STDIN` | 一个共用函数 `clip(text, zh_chars, lang)`，英文按中文上限的 3 倍字符并在词边界截；截断一律在展示时做，存盘的是全文（见第 ③ 块） |
| `lineup_watch` | 英文关键词用整词匹配（`\bout\b`、`injur\w*`、`suspend\w*`、`doubt\w*`、`ruled out`），按英文标点分句；人名仍以「在公布的首发名单里对得上」为准，对不上的丢弃 |
| 读者 B、事实核查、补充考虑 | 提示词跟随研究的 `lang`；补充考虑的追问用 `match_types.english()` 已有的英文定义，备注上限按词数 |
| 系统一 `--model` | 直接读原生英文（`research_en_src: native`）；读数按「译文场 / 原生场」分开报 |
| 前提纠正 → 画像库 | 画像条目带 `lang`；英文条目照存，给人看时走第 ③ 块。试跑期间不写库 |
| 实验样本（`decision-samples`、`s1_samples`） | 加 `lang` 列；`underdog_routes` 的短语按语言分开统计，不混 |

### 4.4 开关与试跑通道（现役流程不换）

- 开关 `NUTMEG_RESEARCH_LANG`：`zh`（默认）或 `en`，决定现役研究用哪种语言。由 Jun 本人改 `.env`。
- 试跑通道：`nutmeg research run --lang en --trial`。和现役研究**同一时刻、同一份简报、赛前**各写一份，
  英文那份落在 `.nutmeg-data/trials/research-en/<日或期>/`，任何现役读者都扫不到这个目录；试跑不调
  刷新、不进 Read 与内核、不写画像库、不推送。**只能赛前跑；比赛开球后拒绝运行**（「绝不给过去的比赛
  补深研」在代码里卡住，不靠自觉）。
- 对照报告：`nutmeg research trial-report --issue <期>`，只读两边文件，不调模型。

## 五、怎么验

### 5.1 一期并行试跑（工程验收，不回答「哪个更准」）

选一期足彩（14 场），每场中英各写一份。事先写死的通过条件：

| 项 | 条件 |
|---|---|
| 校验通过率 | 英文一次通过的场数不少于中文的场数减 1；没有因语言被拒收的（缺键、枚举写成自然语言） |
| 来源 | 每份可核验来源数、引文命中率不低于中文那份的同场中位；另报英文 / 当地语言 / 中文来源各占多少 |
| 覆盖 | `research_coverage` 的缺项数不多于中文 |
| 下游 | 在沙盒里用英文文件走一遍刷新、Read 投影、判决页、类型卡（含 `--model`）、补充考虑、事实核查、起草员影子稿，全部跑通，无异常 |
| 耗时与轮数 | 报出两边中位，不设门槛 |

另报、不设门槛（14 场分不出好坏，只作描述）：强弱天平、表态面、锚方、弱方路径强度、rubric 各题答案
两边一致的场数。同一份提示词跑两次本来就会不一样，所以不一致不等于英文更差。

代价：多 14 次研究调用（联网，每场上限 36 轮、15 分钟）。

### 5.2 随机对照（回答「哪个更准」，要 Jun 签登记）

试跑通过后、整体切换之前，按场随机分语言（每场抛一次硬币，用场次编号做种子，事先可复算），跑若干
周。读数用现成的：rubric belief 对赛果的对数损失、表态对市场同尺寸 top-k（F14b 的口径）、翻车标签。
按 RSI 序贯三看的规矩登记，n 与界在登记时写死。这一步期间 Jun 读到的包一半出自英文研究，所以第 ③
块要先能用。

不做这一步也可以直接切换，但要明白代价：换语言等于换了研究工具，之后 F14b、F10 等序列在切换日
有一个断点，前后不能直接比，也永远不知道换语言本身是帮了忙还是添了乱。我的建议是做，哪怕只做
四周。

### 5.3 切换

Jun 改 `.env` 的 `NUTMEG_RESEARCH_LANG=en`。同一天所有样本表开始带 `lang` 列，RSI 各序列在记录里
标出切换日。退回只要把开关改回 `zh`，两种文件可以并存。

## 六、分步与每步要 Jun 点头的事

| 步 | 内容 | 要 Jun 点头的 |
|---|---|---|
| ②-0 | 代码按语言分支（4.1–4.3），默认 `zh`，现役行为不变；测试覆盖两条路径 | 新增 `jczq-match-analyst-en.md`；rubric 15 题的英文题面；提交 |
| ②-1 | 一期并行试跑（5.1）与对照报告 | 选哪一期；多 14 次研究调用 |
| ②-2 | 随机对照（5.2） | RSI 登记由 Jun 签；n 与界 |
| ②-3 | 切换（5.3） | 改 `.env`；RUNBOOK 泳道 A / B 与 `/zucai-packet` 命令文件里相应的句子 |

顺序上，第 ③ 块的词表、回译与展示函数要先于 ②-1 做好，Jun 才读得了试跑期的英文研究。

## 七、不做

- 不回头改写或重做任何历史研究；历史译文只留在实验样本里。
- 不改 rubric 的题目内容、分档规则、契约结构与枚举。
- 试跑与对照期间不让英文研究影响现役的 Read、内核、画像库与推送（随机对照期除外，那时被分到英文的
  场就是现役研究）。
- 不为了系统一模型做这件事；模型留在影子位，与本块的去留无关。

## 附：代码位置（2026-11-25）

- 写：`nutmeg/interfaces/cli/research.py:117` → `research_runner.run_day`（:422）→
  `research_prompt.system_prompt`（:92）、`render_brief`（:97）；模型调用 `claude_models.py:298`
  （`claude -p`，只许 WebSearch / WebFetch）。落盘 `jczq/daily/<日>/research-<场次>.json`、
  `zucai/<期>-research-m<N>.json`。
- 依赖中文：`research_intake.py:63–70, 443–452`、`lineup_watch.py:45–48`、`stance.py:50`、
  `signals.py:65–71`、`judgment_brief.py:35`、`zucai_auto_judgment.py:78`、`research_supplement.py:25`、
  `research_sources.py:275`、`packet_prompt.py:10`。
- 读：`jczq_reads.py`、`read_builder.py`、`signals.py`、`verdict_page.py`、`rubric_reader.py`、
  `fact_check.py`、`counter_matrix.py`、`day_brief.py`、`premise_card.py:246`、
  `agent/workers/packet_drafter.py`、`packet_prompt.py`；发现规则 `rubric_reader.research_files`（:230）。
