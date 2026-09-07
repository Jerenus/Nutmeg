# 2026-27 Ligue 1 Ontology Intelligence

截止时间：2026-09-07（Asia/Shanghai）

本文是 `fra-ligue1` 与当季 18 支球队的证据档案。它保存可复算底座、正式首发观测、
来源缺口与刷新条件，不生成单场方向、概率偏移或出票裁决。当前 Match 仍须从当时的
canonical Snapshot 开始；本文也不把普通 form 或前三轮比分解释为自动强弱调整。

## Authority And Cutoff

- 成员边界先读 LFP 官方竞赛页，再由 ESPN 2026 teams/standings 交叉核验。LFP：
  https://ligue1.com/en/competitions/ligue1mcdonalds
- 18 队身份与 ESPN team ID 取自 2026 teams feed，抓取日 2026-09-07：
  https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams?season=2026
- 上季赛果只纳入 `status.type.completed == true`；本季阵型和首发只取 ESPN summary 中
  `starter == true` 的 27 场终场比赛，不从缺席推断伤因：
  https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/scoreboard?dates=20260801-20260907&limit=100
- 主帅优先使用俱乐部任命公告或当期官方赛报；跨季名单差分只是发现转会核验对象的
  代理，可能混有租借、青训上调或 provider 修订。没有完整资料时明确保留缺口，不能把
  “未取得”读成“无变动”或“全员健康”。

## 2026-27 Official Boundary

- `season_format_2026_27`：LFP 与 ESPN 均列 18 队；ESPN 赛程为每队 34 轮的主客双循环。
  欧战、降级与附加赛资格在具体使用窗口必须回读当季官方规程，不由本档案补推：
  https://ligue1.com/en/competitions/ligue1mcdonalds
- `schedule_congestion_2026_27`：国内杯与欧战参赛身份只作为赛前重新核验赛程、轮换和
  正式首发的触发器，不产生方向。官方赛程入口：
  https://ligue1.com/en/competitions/ligue1mcdonalds
- `promoted_context_2026_27`：勒芒与特鲁瓦的 2025-26 底座来自 Ligue 2，不能与其余
  16 队的 Ligue 1 样本无说明横比。两级积分榜入口：
  https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025
  及 https://site.api.espn.com/apis/v2/sports/soccer/fra.2/standings?season=2025

官方成员（ESPN ID）为 Auxerre `172`、Monaco `174`、Angers `7868`、Brest `6997`、
Le Havre `3236`、Le Mans `2697`、Lens `175`、Lille `166`、Lorient `273`、Lyon `167`、
Marseille `176`、Nice `2502`、Paris FC `6851`、Paris Saint-Germain `160`、Rennes `169`、
Strasbourg `180`、Toulouse `179`、Troyes `170`。南特和梅斯不是本季法甲成员。

## 2025-26 League Baseline

- `result_baseline_2025_26`：ESPN scoreboard 返回 306 个 event；排除未完成事件后为
  **305 场、141 主胜、74 平、90 客胜**。完成样本逐场复算入口：
  https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/scoreboard?dates=20250801-20260630&limit=500
- `goal_regime_2025_26`：完成样本共 **863 球**，即 2.830 球/场；大 2.5 为 161 场，
  BTTS 为 155 场，0:0 为 23 场。它们是描述性联赛底座，不是单场大小球规则。来源同一
  完整 scoreboard：
  https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/scoreboard?dates=20250801-20260630&limit=500
- `home_away_regime_2025_26`：主胜 46.23%、平 24.26%、客胜 29.51%；只描述上季完成
  样本。Toulouse n=33，因为 Toulouse-Nantes event `746714` 的状态是
  `STATUS_ABANDONED`，不得按 34 场补数：
  https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=746714

## Team Evidence Matrix

以下 R1/R2/R3 固定指各队 2026-27 前三轮，按开球时间排序。`Repeated starters` 仅指
三场中至少两次进入正式首发，不代表下一场可用或必然首发。

### `fra-auxerre`

ESPN team ID `172`；规范名 Auxerre / 欧塞尔。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/172?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 15，34 分，8-10-16，34-44，净胜 -10；这是跨季客观底座，不以
前三轮 0 分改写。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Will Still 于 2026-06-12 获官方任命；前三轮观测为 4-3-3、4-3-3、4-2-3-1，只记录
形态变化，不从教练姓名推断打法。官方证据：
https://www.aja.fr/will-still-nouvel-entraineur-de-laj-auxerre/

#### `squad_spine_2026_27`

三轮可确认重复中轴包括 Mamadou Diop、Clément Akpa、Lamine Sy、Arthur Piedfort、
Kévin Danois、Naouirou Ahamada、Danny Namaso；完整重复集合见连续性块。比赛证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876472

#### `attack_profile_2026_27`

上季 34 球；本季前三轮 4 球。Namaso 三场均首发，Labeau Lascary 两次首发；仅把他们
记作当前进攻人员通道，不从 3 场产量生成概率。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 44 球；本季前三轮失 11 球。Diop、Akpa、Sy 均 3/3 首发，Makosso 2/3；这是
人员和结果事实，不解释失球原因。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876472

#### `home_away_profile_2025_26`

Ligue 1 主场 6-4-7、18-17；客场 2-6-9、16-27，各 n=17。逐场来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/172/schedule?season=2025

#### `summer_window_2026`

官方确认夏季换帅为 Will Still。ESPN 跨季注册名单代理为上季 32 人、本季 36 人、保留
21 人；新增可见 Cameron Archer、Arthur Piedfort、Christ Makosso、Mamadou Diop 等，
上季名单本季未见 Donovan Léon、Elisha Owusu、Gideon Mensah 等。该差分不是完整官宣
转会表。名单证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/172/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 证明 9 月 4 日可出场者为 Mamadou Diop；Elikya Legros、Christ Makosso、
Clément Akpa、Lamine Sy；Naouirou Ahamada、Arthur Piedfort、Kévin Danois；Cameron
Archer、Remy Labeau Lascary、Danny Namaso。其他球员状态未完整取得，不等于健康。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876472

#### `cohesion_2026_09_07`

跨季名单代理保留 21/32；直接实战观测的相邻首发重叠为 9/11、9/11。两类口径分开，
不把重叠值自动解释成强弱。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/172/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-3-3; R2=4-3-3; R3=4-2-3-1
Adjacent overlap: R1->R2=9/11; R2->R3=9/11
Repeated starters (>=2/3): Arthur Piedfort, Christ Makosso, Clément Akpa, Danny Namaso,
Elikya Legros, Kévin Danois, Lamine Sy, Mamadou Diop, Naouirou Ahamada, Remy Labeau Lascary,
Romain Faivre, Sinaly Diomande.
三场证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876490

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式首发、Will Still 首次稳定阵型变化、实名伤停/停赛官宣、或
ESPN 与俱乐部名单发生冲突时刷新；赛前重新采集，不以本文替代当前窗口。入口：
https://www.aja.fr/

### `fra-monaco`

ESPN team ID `174`；规范名 AS Monaco / 摩纳哥。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/174?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 7，54 分，16-6-12，60-54，净胜 +6。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Filipe Luís 于 2026-07-06 获官方任命，合同至 2028-06；前三轮均为 4-2-3-1。
官方证据：
https://www.asmonaco.com/en/news/press-release-filipe-luis-new-head-coach-of-as-monaco

#### `squad_spine_2026_27`

前三轮完全相同的 11 人为 Lukas Hradecky、Eric Dier、Sadibou Sané、Názinho、Vanderson、
Aleksandr Golovin、Denis Zakaria、Lamine Camara、Paris Brunner、Stanis Idumbo、
Mamadou Coulibaly。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876469

#### `attack_profile_2026_27`

上季 60 球；本季前三轮 5 球。Golovin、Brunner、Idumbo、Coulibaly 均 3/3 首发，作为
当前进攻人员事实保留，不由短样本生成打法标签。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 54 球；本季前三轮失 1 球。Hradecky、Dier、Sané、Názinho、Vanderson 三轮均
首发；不把 3 场失球直接外推。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876469

#### `home_away_profile_2025_26`

Ligue 1 主场 10-2-5、33-23；客场 6-4-7、27-31，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/174/schedule?season=2025

#### `summer_window_2026`

官方确认夏季换帅为 Filipe Luís。ESPN 注册名单由上季 34 人变为本季 31 人，保留 22；
新增可见 Názinho、Sadibou Sané、Matthis Abline 等，本季名单未见 Caio Henrique、
Maghnes Akliouche、Thilo Kehrer 等。差分可能包含租借或数据修订，不替代转会官宣。
证据：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/174/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Hradecky；Dier、Sané、Názinho、Vanderson；Golovin、Zakaria、Camara；
Brunner、Idumbo、Coulibaly。它只证明 9 月 4 日当场出场资格，未完整取得其余伤停。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876469

#### `cohesion_2026_09_07`

跨季名单代理保留 22/34；三轮正式首发两次均 11/11 重合，当前观测人员完全连续。
证据：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/174/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-2-3-1; R2=4-2-3-1; R3=4-2-3-1
Adjacent overlap: R1->R2=11/11; R2->R3=11/11
Repeated starters (>=2/3): Aleksandr Golovin, Denis Zakaria, Eric Dier, Lamine Camara,
Lukas Hradecky, Mamadou Coulibaly, Názinho, Paris Brunner, Sadibou Sané, Stanis Idumbo, Vanderson.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876492

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI、首次非 4-2-3-1、实名缺阵或 Filipe Luís 职责结构官宣时
刷新；11/11 只代表已赛三轮。俱乐部入口：https://www.asmonaco.com/en/

### `fra-angers`

ESPN team ID `7868`；规范名 Angers / 昂热。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/7868?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 13，36 分，9-9-16，29-48，净胜 -19。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Stéphane Gilli 于 2026-06-09 获官方任命，合同至 2028；前三轮均为 4-2-3-1。
官方证据：https://angers-sco.fr/stephane-gilli-nomme-entraineur-dangers-sco/

#### `squad_spine_2026_27`

Anthony Lopes、Jordan Lefort、Ousmane Camara、Branco van den Boomen、Yassin Belkhdim、
Amine El Ouazzani、Anthony Bermont、Jim Allevinah 均为三轮重复中轴。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876475

#### `attack_profile_2026_27`

上季 29 球；本季前三轮 4 球。El Ouazzani、Bermont、Allevinah 均 3/3 首发，记录为
当前进攻人员事实。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 48 球；本季前三轮失 5 球。Lopes、Lefort、Ousmane Camara 均 3/3 首发，Arcus
及 Joseph Kalulu Kyatengwa 为 2/3。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876475

#### `home_away_profile_2025_26`

Ligue 1 主场 6-5-6、18-20；客场 3-4-10、11-28，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/7868/schedule?season=2025

#### `summer_window_2026`

官方确认 Gilli 接替 Dujeux。ESPN 名单代理为上季 31 人、本季 26 人、保留 18；新增可见
Anthony Lopes、El Ouazzani、Bermont、Allevinah 等，本季未见 Hervé Koffi、Pierrick
Capelle 等。不是完整转会官宣表。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/7868/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Lopes；Lefort、Ousmane Camara、Kalulu Kyatengwa、Arcus；Sbaï、
van den Boomen、Belkhdim；El Ouazzani、Bermont、Allevinah。其他人员状态仍须重采。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876475

#### `cohesion_2026_09_07`

跨季名单代理保留 18/31；相邻正式首发重叠从 9/11 到 11/11。该序列只描述人员稳定度。
证据：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/7868/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-2-3-1; R2=4-2-3-1; R3=4-2-3-1
Adjacent overlap: R1->R2=9/11; R2->R3=11/11
Repeated starters (>=2/3): Amine El Ouazzani, Amine Sbaï, Anthony Bermont, Anthony Lopes,
Branco van den Boomen, Carlens Arcus, Jim Allevinah, Jordan Lefort, Joseph Kalulu Kyatengwa,
Ousmane Camara, Yassin Belkhdim.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876493

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式首发、Gilli 首次换阵、实名伤停/停赛或窗后名单修订时刷新。
俱乐部入口：https://angers-sco.fr/equipe-pro/effectif/

### `fra-brest`

ESPN team ID `6997`；规范名 Brest / 布雷斯特。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/6997?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 12，39 分，10-9-15，43-55，净胜 -12。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Julien Lachuer 于 2026-06-27 获官方任命，合同两季；前三轮均为 4-2-3-1。
官方证据：https://www.sb29.bzh/27-06-26-julien-lachuer-dans-la-continuite-d-eric-roy.php

#### `squad_spine_2026_27`

Selvik、Locko、Lala、Le Guen、Chotard、Doumbia、Ajorque、Mboup 均 3/3 首发，是当前
可确认骨架。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876474

#### `attack_profile_2026_27`

上季 43 球；本季前三轮 6 球。Ajorque 与 Mboup 均三轮首发，Del Castillo 2/3；不以
短样本推断稳定产出率。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 55 球；本季前三轮失 5 球。Selvik、Locko、Lala、Le Guen 均三轮首发，Lloris
2/3。证据：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876474

#### `home_away_profile_2025_26`

Ligue 1 主场 7-5-5、28-23；客场 3-4-10、15-32，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/6997/schedule?season=2025

#### `summer_window_2026`

官方确认 Lachuer 接任。ESPN 名单代理为上季 27 人、本季 26 人、保留 14；新增可见
Selvik、Gautier Lloris、Djylian N'Guessan 等，本季名单未见 Majecki、Junior Dina
Ebimbe，也未列 Romain Del Castillo；但三轮 summary 明确证明 Del Castillo 2/3 首发。
因此后者是 provider 内部冲突，不能被登记成离队，且整组差分不等于完整转会事实。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/6997/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Selvik；Lloris、Le Guen、Locko、Lala；Doumbia、Magnetti、Chotard；
Ajorque、Mboup、Mama Baldé。未取得完整伤停表，不把未入 XI 解释为伤病。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876474

#### `cohesion_2026_09_07`

跨季名单代理保留 14/27；相邻正式首发均重叠 9/11。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/6997/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-2-3-1; R2=4-2-3-1; R3=4-2-3-1
Adjacent overlap: R1->R2=9/11; R2->R3=9/11
Repeated starters (>=2/3): Bradley Locko, Egil Selvik, Gautier Lloris, Joris Chotard,
Kamory Doumbia, Kenny Lala, Ludovic Ajorque, Pathé Mboup, Raphaël Le Guen, Romain Del Castillo.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876491

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI、Lachuer 首次阵型变化、实名伤停/停赛或名单差分经俱乐部
官宣确认时刷新。俱乐部入口：https://www.sb29.bzh/effectif.php

### `fra-le-havre`

ESPN team ID `3236`；规范名 Le Havre AC / 勒阿弗尔。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/3236?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 14，35 分，7-14-13，32-44，净胜 -12。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Didier Digard 由俱乐部 2026-09-05 赛后稿确认为在任主帅；前三轮均为 3-4-2-1。
官方证据：https://hac.football/fr/posts/apres-hac-stade-brestois-29-les-reactions

#### `squad_spine_2026_27`

Mpasi、Mwanga、Seko、Richardson、Ebonog、Pembélé、Samatta、Ndiaye 均 3/3 首发，构成
当前可确认骨架。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876474

#### `attack_profile_2026_27`

上季 32 球；本季前三轮 2 球。Samatta、Ndiaye 三轮首发，最新 XI 加入 Maja；只保存
人员和产量事实。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 44 球；本季前三轮失 4 球。Mpasi、Mwanga、Seko 三轮首发，Touba 2/3。
证据：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876474

#### `home_away_profile_2025_26`

Ligue 1 主场 5-8-4、20-18；客场 2-6-9、12-26，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/3236/schedule?season=2025

#### `summer_window_2026`

ESPN 名单代理为上季 35 人、本季 28 人、保留 14；新增可见 Touba、Richardson、Jelert、
Maja、Mwanga 等，本季未见 Sangante、Youte Kinkoue、Mory Diaw、Yassine Kechta 等。
同一 roster 还漏列前三轮已首发的 Fodé Doucouré、Yanis Zouaoui，故计数只作不完整代理；
未取得完整逐笔官方转会清单，不得解释为其余没有变动。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/3236/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Mpasi；Mwanga、Touba、Seko；Richardson、Ebonog、Pembélé、Jelert；
Maja、Samatta、Ndiaye。该证据只覆盖 9 月 5 日出场者。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876474

#### `cohesion_2026_09_07`

跨季名单代理保留 14/35；相邻正式首发从 8/11 升至 9/11。数字只用于决定复核优先级。
证据：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/3236/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=3-4-2-1; R2=3-4-2-1; R3=3-4-2-1
Adjacent overlap: R1->R2=8/11; R2->R3=9/11
Repeated starters (>=2/3): Ahmed Touba, Amir Richardson, Ayumu Seko, Junior Mwanga,
Lionel Mpasi, Mbwana Samatta, Rassoul Ndiaye, Simon Ebonog, Timothee Pembélé.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876492

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI、首个非 3-4-2-1、官方实名缺阵/复出、或低覆盖名单差分
得到官宣解释时刷新。俱乐部入口：https://hac.football/

### `fra-le-mans`

ESPN team ID `2697`；规范名 Le Mans / 勒芒。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/2697?season=2026

#### `strength_baseline_2026_27`

2025-26 **Ligue 2** 第 2，62 分，16-14-4，50-31，净胜 +19；是升级前跨级底座，
不得与法甲队的 34 场样本直接等价。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.2/standings?season=2025

#### `coach_system_2026_27`

Patrick Videira 由俱乐部 2026-09-05 官方赛报确认为在任主帅；前三轮从 3-5-2 转为
3-1-4-2、3-1-4-2。官方证据：
https://www.lemansfc.fr/index.php?section=actualites-contenu&actu=4148

#### `squad_spine_2026_27`

Bourabaa、Lauray、Guèye、Mafouta、Boissé 均 3/3 首发；Voyer、Calodat、Rayan Bamba
等至少 2/3。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876470

#### `attack_profile_2026_27`

上季 Ligue 2 共 50 球；本季法甲前三轮 5 球。Guèye、Mafouta 三轮均首发，不把跨级
产量直接等同法甲预期。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季 Ligue 2 失 31 球；本季法甲前三轮失 6 球。Boissé 三轮首发，Voyer 2/3；当前
防线仍以逐轮正式 XI 更新。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876470

#### `home_away_profile_2025_26`

**Ligue 2** 主场 9-6-2、20-8；客场 7-8-2、30-23，各 n=17；保留原级别标签。
来源：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.2/teams/2697/schedule?season=2025

#### `summer_window_2026`

升入法甲是首要结构变化。ESPN 的 `fra.1` 上季 roster 对勒芒返回 0 人，无法形成合法
跨季连续率；本季可见 29 人，不能把全部 29 人标成引援。逐笔转会未完整取得，须用
俱乐部官宣补录。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/2697/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 ESPN 所写 Ewan Hatfout；Torrente、Voyer、Boissé；Lauray、Vercruysse、
Bourabaa、Calodat、Bamba；Guèye、Mafouta。俱乐部赛报写作 `Erwan Hatfout`，拼写冲突
保留待核，不静默合并。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876470

#### `cohesion_2026_09_07`

跨季名单代理不可用；直接实战相邻首发重叠为 8/11、7/11，是当前唯一同口径连续性。
证据：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876478

#### `starting_xi_continuity_2026_09_07`

Formations: R1=3-5-2; R2=3-1-4-2; R3=3-1-4-2
Adjacent overlap: R1->R2=8/11; R2->R3=7/11
Repeated starters (>=2/3): Adil Bourabaa, Alexandre Lauray, Dame Guèye, Harold Voyer,
Louis Mafouta, Lucas Buades, Lucas Calodat, Nicolas Kocik, Noa Boissé, Rayan Bamba, Théo Eyoum.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876491

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI、门将 Ewan/Erwan 拼写得到官方名单统一、阵型再次变化、
或实名伤停/停赛出现时刷新。俱乐部入口：https://www.lemansfc.fr/

### `fra-lens`

ESPN team ID `175`；规范名 Lens / 朗斯。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/175?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 2，70 分，22-4-8，66-35，净胜 +31。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Dino Toppmöller 于 2026-06-16 接任；前三轮均为 3-4-2-1。俱乐部一手任命证据：
https://www.rclens.fr/fr/dino-toppmoller-nouvel-entraineur-rclens-20260616

#### `squad_spine_2026_27`

Risser、Ganiou、Nawrocki、Sagnan、Udol、Titraoui、Cuisance、Sima、Ivanovic、Thauvin
均至少 2/3 首发，构成当前可确认骨架。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876473

#### `attack_profile_2026_27`

上季 66 球；本季前三轮 6 球。Sima、Ivanovic、Thauvin 均至少两次首发，最新 XI 另有
Hazard；不由三场产量外推。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 35 球；本季前三轮失 5 球。Risser、Ganiou、Nawrocki、Sagnan、Udol 是重复
首发人员，不把换人或缺席自动解释为伤病。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876473

#### `home_away_profile_2025_26`

Ligue 1 主场 14-0-3、35-13；客场 8-4-5、31-22，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/175/schedule?season=2025

#### `summer_window_2026`

官方离任公告确认 Pierre Sage 离开，后由 Toppmöller 接任。ESPN 名单代理为上季 32 人、
本季 31 人、保留 20；新增可见 Ivanovic、Todibo、Nawrocki、Skoras、Cuisance、Sagnan、
Hazard、Titraoui 等，本季未见 Adrien Thomasson、Malang Sarr、Wesley Saïd 等。不是
完整官宣表。证据：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/175/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Risser；Ganiou、Udol、Kyllian Antonio；Titraoui、Amadou Haidara、
Skoras、Ruben Aguilar；Sima、Hazard、Thauvin。其他球员状态未完整取得。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876473

#### `cohesion_2026_09_07`

跨季名单代理保留 20/32；相邻正式首发从 10/11 降至 7/11。它标记下一轮核验优先级，
不直接形成方向。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/175/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=3-4-2-1; R2=3-4-2-1; R3=3-4-2-1
Adjacent overlap: R1->R2=10/11; R2->R3=7/11
Repeated starters (>=2/3): Abdallah Sima, Florian Thauvin, Franjo Ivanovic, Maik Nawrocki,
Matthieu Udol, Michal Skoras, Michaël Cuisance, Pierre Ganiou, Robin Risser, Souleymane Sagnan,
Yassine Titraoui.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876490

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI 是否延续第三轮 7/11 换血、实名伤停/复出、或首次阵型
变化时刷新。俱乐部入口：https://www.rclens.fr/

### `fra-lille`

ESPN team ID `166`；规范名 Lille / 里尔。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/166?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 3，61 分，18-7-9，52-37，净胜 +15。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Davide Ancelotti 于 2026-06-01 获官方任命；前三轮均为 4-2-3-1。官方证据：
https://www.losc.fr/actualites/2026-06-01/davide-ancelotti-est-le-nouvel-entraineur-du-losc

#### `squad_spine_2026_27`

Özer、Alexsandro、Ngoy、Perraud、Tiago Santos、André、Bentaleb、Haraldsson、Giroud、
Ethan Mbappé 均至少 2/3 首发。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876468

#### `attack_profile_2026_27`

上季 52 球；本季前三轮 5 球。Giroud、Haraldsson、Ethan Mbappé 均重复首发，最新 XI
另有 Sahraoui；短样本仅作当前人员事实。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 37 球；本季前三轮失 2 球。Özer、Alexsandro、Ngoy、Perraud、Tiago Santos 是
重复首发防守人员。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876468

#### `home_away_profile_2025_26`

Ligue 1 主场 8-5-4、24-17；客场 10-2-5、28-20，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/166/schedule?season=2025

#### `summer_window_2026`

官方确认 Ancelotti 接替 Génésio。ESPN 名单代理为上季 37 人、本季 26 人、保留 18；
新增可见 Ueda、Bakwa、Kjaergaard、Nianzou 等，本季未见 Bouaddi、Mandi、Mbemba、
Meunier 等；同一 roster 漏列前三轮已首发的 Felix Correia，故差分计数不是完整转会
事实。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/166/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Özer；Alexsandro、Ngoy、Verdonk、Tiago Santos；Haraldsson、Bentaleb、
André；Giroud、Sahraoui、Ethan Mbappé。未入 XI 者不能直接标伤停。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876468

#### `cohesion_2026_09_07`

跨季名单代理保留 18/37；两次相邻正式首发均为 9/11。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/166/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-2-3-1; R2=4-2-3-1; R3=4-2-3-1
Adjacent overlap: R1->R2=9/11; R2->R3=9/11
Repeated starters (>=2/3): Alexsandro, Benjamin André, Berke Özer, Ethan Mbappé,
Hákon Haraldsson, Nabil Bentaleb, Nathan Ngoy, Olivier Giroud, Romain Perraud, Tiago Santos.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876493

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI、Ancelotti 首次换阵、实名伤停/停赛或名单差分获官宣解释
时刷新。俱乐部入口：https://www.losc.fr/

### `fra-lorient`

ESPN team ID `273`；规范名 Lorient / 洛里昂。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/273?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 9，45 分，11-12-11，48-51，净胜 -3。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Alexandre Dujeux 于 2026-06-09 接任；前三轮均为 3-4-2-1。俱乐部一手任命证据：
https://www.fclorient.bzh/alexandre-dujeux-nomme-entraineur-du-fc-lorient/

#### `squad_spine_2026_27`

Mvogo、Talbi、Adjei、Sylla、Kouassi、Avom、Cadiou、Makengo、Koné、Bernardeau 均至少
2/3 首发。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876473

#### `attack_profile_2026_27`

上季 48 球；本季前三轮 2 球。Koné、Makengo、Bernardeau 是重复首发进攻端人员，
只记录人员通道，不把结果归因于阵型。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 51 球；本季前三轮失 2 球。Mvogo、Talbi、Adjei、Sylla、Kouassi 均重复首发。
证据：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876473

#### `home_away_profile_2025_26`

Ligue 1 主场 8-6-3、31-25；客场 3-6-8、17-26，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/273/schedule?season=2025

#### `summer_window_2026`

确认夏季换帅为 Dujeux。ESPN 名单代理为上季 33 人、本季 27 人、保留 17；新增可见
Mendy、Jensen、Mbamba、Obaretin、Faye 等，本季未见 Abergel、Bamba Dieng、Yongwa、
Pagis 等。差分可能含租借和 provider 修订。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/273/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Mvogo；Talbi、Adjei、Sylla；Mbamba、Cadiou、Kouassi、Katseris；Koné、
Makengo、Bernardeau。完整伤停和资格资料未取得。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876473

#### `cohesion_2026_09_07`

跨季名单代理保留 17/33；相邻正式首发从 11/11 变为 9/11。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/273/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=3-4-2-1; R2=3-4-2-1; R3=3-4-2-1
Adjacent overlap: R1->R2=11/11; R2->R3=9/11
Repeated starters (>=2/3): Arsène Kouassi, Arthur Avom, Dembo Sylla, Gabin Bernardeau,
Jean-Victor Makengo, Mamadou Koné, Montassar Talbi, Nathaniel Adjei, Noah Cadiou, Théo Le Bris,
Yvon Mvogo.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876488

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI、Dujeux 首次换阵、实名伤停/停赛或转会官宣补齐时刷新。
俱乐部入口：https://www.fclorient.bzh/

### `fra-lyon`

ESPN team ID `167`；规范名 Lyon / 里昂。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/167?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 4，60 分，18-6-10，53-40，净胜 +13。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Paulo Fonseca 由俱乐部当前 staff 档案确认为在任；前三轮依次为 4-3-3、4-2-3-1、
4-3-2-1，人员相邻重叠曾降至 4/11。俱乐部一手证据：
https://www.ol.fr/en/football/roster/staffs/paulo-fonseca

#### `squad_spine_2026_27`

Greif、Bacher、Niakhaté、Athekame、Morton、Tolisso、Bidstrup、Openda、Nuamah 均至少
2/3 首发；这是三轮实战骨架。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876472

#### `attack_profile_2026_27`

上季 53 球；本季前三轮 6 球。Openda、Nuamah 至少 2/3 首发，最新 XI 另有 Pavel Sulc；
不将前三轮产量当稳定攻击率。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 40 球；本季前三轮失 2 球。Greif、Bacher、Niakhaté、Athekame 是重复首发防守
人员；R1 到 R2 的 4/11 变化需与赛前人员消息共同核验。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876472

#### `home_away_profile_2025_26`

Ligue 1 主场 12-1-4、30-18；客场 6-5-6、23-22，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/167/schedule?season=2025

#### `summer_window_2026`

ESPN 名单代理为上季 34 人、本季 32 人、保留 23；新增可见 Bacher、Duranville、
Nakamura、Openda、Bidstrup、Athekame 等，本季未见 Maitland-Niles、Endrick、Fofana、
Mangala 等。未取得完整逐笔官宣表。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/167/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Greif；Niakhaté、Bacher、Abner、Athekame；Morton、Tolisso、Bidstrup；
Openda、Sulc、Nuamah。只证明 9 月 4 日当场可用。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876472

#### `cohesion_2026_09_07`

跨季名单代理保留 23/34；相邻首发先为 4/11、后为 9/11，显示三轮间存在一次大幅人员
变化，但不解释原因。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/167/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-3-3; R2=4-2-3-1; R3=4-3-2-1
Adjacent overlap: R1->R2=4/11; R2->R3=9/11
Repeated starters (>=2/3): Corentin Tolisso, Dominik Greif, Ernest Nuamah, Felix Bacher,
Kail Boudache, Loïs Openda, Mads Bidstrup, Moussa Niakhaté, Tyler Morton, Zachary Athekame.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876486

#### `watchlist_2026_09_07`

Refresh trigger: 下一场 XI 用于确认 R2-R3 的 9/11 是否延续；实名伤停、阵型或教练状态
变化时同步刷新。俱乐部入口：https://www.ol.fr/fr/football/effectif/joueurs

### `fra-marseille`

ESPN team ID `176`；规范名 Marseille / 马赛。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/176?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 5，59 分，18-5-11，63-45，净胜 +18。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Bruno Génésio 于 2026-07-01 接任；前三轮为 4-2-3-1、4-2-3-1、4-1-4-1。俱乐部一手
发布会证据：
https://www.om.fr/fr/actualites/conference-de-presse-avec-bruno-genesio-et-gregory-lorenzi

#### `squad_spine_2026_27`

de Lange、Egan-Riley、Emerson、Kondogbia、Højbjerg、Weah、Angel Gomes、Abdelli、
Paixão、Harit、Gouiri 均至少 2/3 首发。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876471

#### `attack_profile_2026_27`

上季 63 球；本季前三轮 6 球。Paixão、Harit、Gouiri 重复首发，Angel Gomes 与 Abdelli
也是重复中前场人员。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 45 球；本季前三轮失 5 球。de Lange、Egan-Riley、Emerson、Kondogbia、Højbjerg
均重复首发；只保存结构事实。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876471

#### `home_away_profile_2025_26`

Ligue 1 主场 11-4-2、41-20；客场 7-1-9、22-25，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/176/schedule?season=2025

#### `summer_window_2026`

官方确认 Habib Beye 离任，Génésio 接任。ESPN 名单代理为上季 35 人、本季 24 人、
保留 16；新增可见 Harit、Angel Gomes、Cornelius 等，本季未见 Rulli、Balerdi、
Greenwood、Aubameyang 等；同一 roster 漏列前三轮已首发的 Quinten Timber，故差分
不替代逐笔官宣。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/176/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 de Lange；Aguerd、Egan-Riley、Højbjerg、Emerson；Weah、Angel Gomes、
Abdelli、Paixão、Harit；Gouiri。其他伤停和资格状态未完整取得。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876471

#### `cohesion_2026_09_07`

跨季名单代理保留 16/35；相邻正式首发从 10/11 到 9/11。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/176/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-2-3-1; R2=4-2-3-1; R3=4-1-4-1
Adjacent overlap: R1->R2=10/11; R2->R3=9/11
Repeated starters (>=2/3): Amine Gouiri, Amine Harit, Angel Gomes, CJ Egan-Riley, Emerson,
Geoffrey Kondogbia, Himad Abdelli, Igor Paixão, Jeffrey de Lange, Pierre-Emile Højbjerg,
Timothy Weah.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876489

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI、4-1-4-1 是否延续、实名伤停/停赛或名单差分获官方确认
时刷新。俱乐部入口：https://www.om.fr/

### `fra-nice`

ESPN team ID `2502`；规范名 Nice / 尼斯。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/2502?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 16，32 分，7-11-16，37-60，净胜 -23。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Olivier Pantaloni 于 2026-06-17 接任；俱乐部 2026-08 当期赛后稿确认仍在任，前三轮均为
3-4-2-1。俱乐部一手证据：
https://www.ogcnice.com/fr/article/130797/olivier-pantaloni-on-aurait-aime-offrir-cette-victoire-au-peuple-nicois.html

#### `squad_spine_2026_27`

Diouf、Abdelmoneim、Witsel、Ndayishimiye、Mandza Tsiendi、Bard、Clauss、Coulibaly、
Sofiane Diop、N'Goumou、Hein 均至少 2/3 首发。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876470

#### `attack_profile_2026_27`

上季 37 球；本季前三轮 1 球。Sofiane Diop、N'Goumou、Hein 重复首发，最新 XI 有 Wahi；
低产短样本不自动授权看空。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 60 球；本季前三轮失 4 球。Diouf、Abdelmoneim、Witsel、Ndayishimiye、Mandza
Tsiendi、Bard、Clauss 是重复首发防守人员。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876470

#### `home_away_profile_2025_26`

Ligue 1 主场 4-8-5、19-27；客场 3-3-11、18-33，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/2502/schedule?season=2025

#### `summer_window_2026`

确认夏季换帅为 Pantaloni。ESPN 名单代理为上季 41 人、本季 31 人、保留 17；新增可见
Witsel、Hein、Amoura、N'Goumou、Nkounkou 等，本季未见 Dante、Mohamed-Ali Cho、
Ndombele 等；同一 roster 漏列前三轮已首发的 Melvin Bard，故不是完整转会官宣表。
证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/2502/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Diouf；Ndayishimiye、Mandza Tsiendi、Abdelmoneim；Witsel、Coulibaly、
Nkounkou、Clauss；Wahi、Sofiane Diop、N'Goumou。完整伤停资料未取得。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876470

#### `cohesion_2026_09_07`

跨季名单代理保留 17/41；相邻正式首发从 8/11 到 9/11。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/2502/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=3-4-2-1; R2=3-4-2-1; R3=3-4-2-1
Adjacent overlap: R1->R2=8/11; R2->R3=9/11
Repeated starters (>=2/3): Axel Witsel, Djibril Coulibaly, Gauthier Hein, Jonathan Clauss,
Melvin Bard, Mohamed Abdelmoneim, Nathan N'Goumou, Sofiane Diop, Xavier Junior Mandza Tsiendi,
Yehvann Diouf, Youssouf Ndayishimiye.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876488

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI、首次非 3-4-2-1、官方实名缺阵/复出或转会证据补齐时
刷新。俱乐部入口：https://www.ogcnice.com/

### `fra-paris-fc`

ESPN team ID `6851`；规范名 Paris FC / 巴黎FC；`巴黎` 不属于该实体。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/6851?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 11，44 分，11-11-12，47-50，净胜 -3。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Liam Rosenior 于 2026-07-07 获官方任命；前三轮从 4-2-3-1、4-2-3-1 变为 3-4-2-1。
官方证据：
https://parisfc.fr/equipe-pro/le-paris-fc-ouvre-un-nouveau-chapitre-de-son-projet-avec-la-nomination-de-liam-rosenior/

#### `squad_spine_2026_27`

Trapp、Coppola、Chergui、Lees-Melou、Maxime López、Koleosho、Camara、Sinayoko、Pagis、
Kebbal 均至少 2/3 首发，是当前可确认骨架。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876471

#### `attack_profile_2026_27`

上季 47 球；本季前三轮 6 球。Koleosho、Sinayoko、Pagis、Kebbal 均重复首发；仅保存
当前人员和产量事实。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 50 球；本季前三轮失 2 球。Trapp、Coppola、Chergui、Lees-Melou、López 是
重复首发防守/中场连接点，不从短样本推断长期防守率。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876471

#### `home_away_profile_2025_26`

Ligue 1 主场 7-4-6、28-27；客场 4-7-6、19-23，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/6851/schedule?season=2025

#### `summer_window_2026`

官方确认 Rosenior 接任。ESPN 名单代理为上季 35 人、本季 25 人、保留 19；新增可见
Sinayoko、Pagis、Yoan Koré、Emmanuel Mbemba 等，本季未见 Immobile、Munetsi、
Cafaro 等。该差分不是完整转会官宣表。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/6851/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Trapp；Coppola、Hamari Traoré、Chergui；Lees-Melou、López、Koleosho、
Camara；Sinayoko、Pagis、Kebbal。其余人员伤停和资格未完整取得。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876471

#### `cohesion_2026_09_07`

跨季名单代理保留 19/35；相邻正式首发从 8/11 到 9/11，且第三轮改变阵型。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/6851/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-2-3-1; R2=4-2-3-1; R3=3-4-2-1
Adjacent overlap: R1->R2=8/11; R2->R3=9/11
Repeated starters (>=2/3): Adama Camara, Diego Coppola, Ilan Kebbal, Kevin Trapp,
Lassine Sinayoko, Luca Koleosho, Maxime López, Otavio, Pablo Pagis, Pierre Lees-Melou,
Samir Chergui.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876485

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI 是否延续 3-4-2-1、实名伤停/停赛或名单差分获官宣解释
时刷新；实体解析持续检查不与 PSG 合并。俱乐部入口：https://parisfc.fr/

### `fra-paris-saint-germain`

ESPN team ID `160`；规范名 Paris Saint-Germain / 巴黎圣日耳曼；`巴黎` 仅归此实体。
身份源：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/160?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 1，76 分，24-4-6，74-29，净胜 +45。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Luis Enrique 在 2026-27 人员表中继续任职；前三轮为 4-3-3、4-3-3、4-1-2-1-2。
俱乐部教练档案：https://www.psg.fr/staff/luis-enrique/

#### `squad_spine_2026_27`

Safonov、Pacho、Marquinhos、Hakimi、João Neves、Zaïre-Emery、Fabián Ruiz、Vitinha、
Doué、Kvaratskhelia、Akliouche 均至少 2/3 首发。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876469

#### `attack_profile_2026_27`

上季 74 球；本季前三轮 5 球。Doué、Kvaratskhelia、Akliouche 及中场三人组重复首发，
只记录实际人员路径，不从 3 场结果下结论。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 29 球；本季前三轮失 6 球。Safonov、Pacho、Marquinhos、Hakimi 是重复首发后场
人员；不把短期失球解释为永久画像。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876469

#### `home_away_profile_2025_26`

Ligue 1 主场 13-2-2、41-12；客场 11-2-4、33-17，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/160/schedule?season=2025

#### `summer_window_2026`

ESPN 名单代理为上季 36 人、本季 24 人、保留 19；新增可见 Ferran Torres、Lucas Digne、
Akliouche、Mika Godts、Longoni，本季未见 Barcola、Gonçalo Ramos、Lee Kang-In 等。
未取得完整逐笔官方转会清单，不得将差分直接等同永久离队。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/160/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Safonov；Pacho、Marquinhos；João Neves、Zaïre-Emery、Hakimi、Akliouche、
Fabián Ruiz、Vitinha；Kvaratskhelia、Doué。其他球员状态须赛前重采。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876469

#### `cohesion_2026_09_07`

跨季名单代理保留 19/36；相邻正式首发从 7/11 到 9/11，第三轮阵型改变。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/160/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-3-3; R2=4-3-3; R3=4-1-2-1-2
Adjacent overlap: R1->R2=7/11; R2->R3=9/11
Repeated starters (>=2/3): Achraf Hakimi, Désiré Doué, Fabián Ruiz, João Neves,
Khvicha Kvaratskhelia, Maghnes Akliouche, Marquinhos, Matvei Safonov, Vitinha,
Warren Zaïre-Emery, Willian Pacho.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876487

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI、4-1-2-1-2 是否延续、实名伤停/轮换官宣或欧战密集窗口
出现时刷新。俱乐部入口：https://www.psg.fr/

### `fra-rennes`

ESPN team ID `169`；规范名 Stade Rennais / 雷恩。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/169?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 6，59 分，17-8-9，59-50，净胜 +9。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Franck Haise 在 2026-27 人员表中继续任职；前三轮为 4-1-4-1、4-3-3、4-1-4-1。
俱乐部续约公告：
https://www.staderennais.com/actualites/equipe-pro/franck-haise-et-ses-adjoints-prolongent

#### `squad_spine_2026_27`

Samba、Aït Boudlal、Cresswell、Rongier、Merlin、Frankowski、Thomasson、Szymanski、
Al-Tamari、Soumaré、Lepaul 均至少 2/3 首发。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876475

#### `attack_profile_2026_27`

上季 59 球；本季前三轮 7 球。Szymanski、Al-Tamari、Soumaré、Lepaul 重复首发，
最新 XI 另有 Blas；不从前三轮形成自动方向。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 50 球；本季前三轮失 5 球。Samba、Aït Boudlal、Cresswell、Rongier、Merlin、
Frankowski 是重复首发防守连接点。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876475

#### `home_away_profile_2025_26`

Ligue 1 主场 10-4-3、30-17；客场 7-4-6、29-33，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/169/schedule?season=2025

#### `summer_window_2026`

ESPN 名单代理为上季 31 人、本季 28 人、保留 18；新增可见 Thomasson、Cresswell、
Boulaye Dia、Bryan Reynolds、Issa Soumaré 等，本季未见 Embolo、Brassier、Jacquet 等。
未取得完整逐笔官宣表。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/169/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Samba；Rouault、Cresswell；Rongier、Merlin、Frankowski、Camara、
Szymanski；Al-Tamari、Blas、Lepaul。其他球员状态未完整取得。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876475

#### `cohesion_2026_09_07`

跨季名单代理保留 18/31；相邻正式首发从 9/11 到 7/11，且阵型来回切换。数字不解释
变动原因。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/169/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-1-4-1; R2=4-3-3; R3=4-1-4-1
Adjacent overlap: R1->R2=9/11; R2->R3=7/11
Repeated starters (>=2/3): Abdelhamid Aït Boudlal, Adrien Thomasson, Brice Samba,
Charlie Cresswell, Esteban Lepaul, Issa Soumaré, Mousa Al-Tamari, Przemyslaw Frankowski,
Quentin Merlin, Sebastian Szymanski, Valentin Rongier.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876487

#### `watchlist_2026_09_07`

Refresh trigger: 下一场 XI 是否延续第三轮换血、阵型再次变化、实名伤停/停赛或转会差分
得到官宣确认时刷新。俱乐部入口：https://www.staderennais.com/actualites

### `fra-strasbourg`

ESPN team ID `180`；规范名 Strasbourg / 斯特拉斯堡。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/180?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 8，53 分，15-8-11，58-47，净胜 +11。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2025

#### `coach_system_2026_27`

Hugo Oliveira 于 2026-07-12 获官方任命；前三轮为 4-2-3-1、4-3-3、4-3-3。
官方证据：
https://www.rcstrasbourgalsace.fr/hugo-oliveira-nomme-entraineur-du-racing-club-de-strasbourg-alsace/

#### `squad_spine_2026_27`

Jørgensen、Omobamidele、Mitchell、Høgsberg、Antwi、Pape Diop、Giovanni Reyna、Sousa、
Ortega Conde、Nanasi、Yassine 均至少 2/3 首发。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876467

#### `attack_profile_2026_27`

上季 58 球；本季前三轮 8 球。Reyna、Ortega Conde、Nanasi、Yassine 重复首发，只作为
新季人员通道事实。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季失 47 球；本季前三轮失 7 球。Jørgensen、Omobamidele、Mitchell、Høgsberg、Antwi
是重复首发后场人员；不从比分归因。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876467

#### `home_away_profile_2025_26`

Ligue 1 主场 9-3-5、30-19；客场 6-5-6、28-28，各 n=17。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/180/schedule?season=2025

#### `summer_window_2026`

官方确认 Oliveira 接任。ESPN 名单代理为上季 35 人、本季 34 人、保留 14；新增可见
Jørgensen、Reyna、Sousa、Antwi、Pape Diop、Mitchell、Ortega Conde 等，本季未见
Emegha、Guela Doué、Diego Moreira 等；同一 roster 漏列前三轮已首发的 Omobamidele
和 Guela Doué，故差分规模与逐项身份都必须由官宣复核。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/180/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Jørgensen；Doukouré、Mitchell、Oso、Antwi；Pape Diop、Reyna、Sousa；
Ortega Conde、Nanasi、Yassine。其余伤停和资格资料未完整取得。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876467

#### `cohesion_2026_09_07`

跨季名单代理保留 14/35；相邻正式首发从 7/11 到 9/11，阵型在第二轮转为 4-3-3。
证据：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/180/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-2-3-1; R2=4-3-3; R3=4-3-3
Adjacent overlap: R1->R2=7/11; R2->R3=9/11
Repeated starters (>=2/3): Andrew Omobamidele, Diogo Sousa, Filip Jørgensen, Genesis Antwi,
Gessime Yassine, Giovanni Reyna, Jacobo Ortega Conde, Jeyland Mitchell, Lucas Høgsberg,
Pape Diop, Sebastian Nanasi.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876489

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI、4-3-3 是否稳定、实名伤停/停赛或大幅名单差分获官宣解释
时刷新。俱乐部入口：https://www.rcstrasbourgalsace.fr/leffectif-pro-26-27/

### `fra-toulouse`

ESPN team ID `179`；规范名 Toulouse / 图卢兹。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/179?season=2026

#### `strength_baseline_2026_27`

2025-26 Ligue 1 第 10，44 分，12-8-13，47-46，净胜 +1；**Toulouse n=33**，不是
34 场，因为对 Nantes 的一场为 abandoned。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/179/schedule?season=2025

#### `coach_system_2026_27`

Jens Berthel Askou 于 2026 年接任；俱乐部当前职业队 staff 页确认其在任，前三轮均为
4-2-3-1。俱乐部一手证据：
https://www.toulousefc.com/equipes/equipe-professionnelle/staff

#### `squad_spine_2026_27`

Restes、Nicolaisen、McKenzie、Tapé、Diallo、Jørgensen、Vossah、Cásseres、Russell-Rowe、
Vignolo、Hidalgo、Gboho 均至少 2/3 首发。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876468

#### `attack_profile_2026_27`

上季完成的 33 场进 47 球；本季前三轮 2 球。Russell-Rowe、Vignolo、Hidalgo、Gboho
是重复首发进攻人员；不以小样本自动看空。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季完成的 33 场失 46 球；本季前三轮失 5 球。Restes、Nicolaisen、McKenzie、Tapé、
Diallo 是重复首发后场人员。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876468

#### `home_away_profile_2025_26`

Ligue 1 主场 n=17：6-6-5、25-24；客场 n=16：6-2-8、22-22；合计 n=33，未把
abandoned 事件补成赛果。来源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/179/schedule?season=2025

#### `summer_window_2026`

确认夏季换帅为 Askou。ESPN 名单代理为上季 34 人、本季 26 人、保留 15；新增可见
Tapé、Odogu、Amougou、Sigur、Jørgensen 等，本季未见 Cresswell、Methalie、Magri、
Kamanzi 等。不是完整转会官宣表。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/179/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Restes；Nicolaisen、McKenzie、Tapé、Messali；Jørgensen、Vossah、
Cásseres；Russell-Rowe、Azizi、Hidalgo。其他状态未完整取得。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876468

#### `cohesion_2026_09_07`

跨季名单代理保留 15/34；相邻正式首发从 9/11 到 8/11，三轮阵型标签相同。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/179/roster?season=2025

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-2-3-1; R2=4-2-3-1; R3=4-2-3-1
Adjacent overlap: R1->R2=9/11; R2->R3=8/11
Repeated starters (>=2/3): Alexis Vossah, Christ Tapé, Cristian Cásseres Jr., Guillaume Restes,
Ismail Diallo, Jacen Russell-Rowe, Julián Vignolo, Mark McKenzie, Rasmus Nicolaisen,
Santiago Hidalgo, Thomas Jørgensen, Yann Gboho.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876486

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI、Askou 首次换阵、实名伤停/停赛或 abandoned 样本被官方
更正时刷新；不得把 n=33 静默改成 34。俱乐部入口：https://www.toulousefc.com/

### `fra-troyes`

ESPN team ID `170`；规范名 Troyes / 特鲁瓦。身份源：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/170?season=2026

#### `strength_baseline_2026_27`

2025-26 **Ligue 2** 第 1，67 分，20-7-7，60-33，净胜 +27；是升级前跨级底座，
不能与法甲样本直接等价。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.2/standings?season=2025

#### `coach_system_2026_27`

Stéphane Dumont 在 2026-27 人员表中继续任职；前三轮从 4-3-3 转为 4-2-3-1、
4-2-3-1；俱乐部公告确认其续约至 2028：
https://www.estac.fr/stephane-dumont-prolonge-a-lestac-2028/

#### `squad_spine_2026_27`

Beach、Diaz、Monfray、Ouzenadji、Maronnier、Mouhamed Diop、Mille、Ripart、Picard、
Ifnaoui、Iron Gomis 均至少 2/3 首发。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876467

#### `attack_profile_2026_27`

上季 Ligue 2 共 60 球；本季法甲前三轮 4 球。Ripart、Picard、Ifnaoui 重复首发；
跨级产量不能直接转成法甲进球预期。证据：
https://site.api.espn.com/apis/v2/sports/soccer/fra.1/standings?season=2026

#### `defence_profile_2026_27`

上季 Ligue 2 失 33 球；本季法甲前三轮失 7 球。Beach、Diaz、Monfray、Ouzenadji、
Maronnier 是重复首发后场人员。证据：
https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876467

#### `home_away_profile_2025_26`

**Ligue 2** 主场 14-1-2、40-17；客场 6-6-5、20-16，各 n=17；保留原级标签。
来源：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.2/teams/170/schedule?season=2025

#### `summer_window_2026`

升入法甲是首要结构变化。ESPN 的 `fra.1` 上季 roster 返回 0 人，本季返回 28 人，
因此不能合法计算跨季保留率，也不能把 28 人全写成引援；完整转会官宣仍须补采。
证据：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/teams/170/roster?season=2026

#### `availability_2026_09_07`

最新正式 XI 为 Beach；Diaz、Monfray、Ouzenadji、Maronnier；Dermane Karim、Mouhamed
Diop、Mille；Ripart、Picard、Ifnaoui。其余伤停和资格未完整取得。
Latest XI evidence: https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876467

#### `cohesion_2026_09_07`

跨季名单代理不可用；直接实战相邻首发重叠为 9/11、10/11，后两轮阵型相同。
证据：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876482

#### `starting_xi_continuity_2026_09_07`

Formations: R1=4-3-3; R2=4-2-3-1; R3=4-2-3-1
Adjacent overlap: R1->R2=9/11; R2->R3=10/11
Repeated starters (>=2/3): Adrien Monfray, Anis Ouzenadji, Antoine Mille, Hugo Picard,
Iron Gomis, Lucas Maronnier, Merwan Ifnaoui, Michel Diaz, Mouhamed Diop, Patrick Beach,
Renaud Ripart.
三场入口：https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/summary?event=401876485

#### `watchlist_2026_09_07`

Refresh trigger: 下一场正式 XI、4-2-3-1 是否延续、完整 Ligue 2 到 Ligue 1 名单映射、
实名伤停/停赛或主帅状态变化时刷新。俱乐部入口：https://www.estac.fr/actualites/

## Superseded Historical Note

旧 `fra-ligue1.goal_residual_drift` 原文归档如下，不作改写：

> 泊松残差历史双向漂移(5/13 -0.10→5/28 +0.05),联赛画像必须 rolling 复核不可静态引用

- 原 evidence：`memory jczq-5-28-v2-4 R25`
- 原日期：`2026-05-28`
- 状态：`superseded`。Poisson/R25 决策体系已于 `2026-07-07` 退役；本档只保留历史
  审计链，不得恢复旧权重或用它覆盖当前 Snapshot。退役背景见
  `docs/superpowers/specs/2026-09-07-ligue-1-ontology-profiles-design.md`。

## Refresh Triggers

具体比赛窗口必须重新采集；本文的 `active` 指可复用基线，不代表动态状态永久有效。

1. 每场 T-48/T-24 重新采俱乐部实名伤停、停赛、注册资格与赛程负荷；正式首发公布后
   以本场 XI 覆盖 2026-09-07 的可用性快照。
2. 每轮终场后追加阵型、相邻 XI overlap 与重复首发观测；不覆盖旧日期快照，不把 form
   自动翻译为方向或概率。
3. 任何主帅变更、俱乐部转会官宣、provider 名字纠错或成员升降级均触发实体同步；名单
   差分得到官宣后才能升级为已确认转会事实。
4. ESPN summary 缺失 11 名 starter、比赛状态不为终场、或 ESPN/俱乐部姓名冲突时停止
   自动归一化并登记纠错；勒芒门将 `Ewan` / `Erwan Hatfout` 是当前已知实例。
5. `decision-profile --run-date` 读取画像；`decision-sense` 与 `decision-sense-zucai` 只解析
   Team ID，不假装自动注入本文。任何当前比赛判断仍服从 SOP 与 canonical Snapshot。
