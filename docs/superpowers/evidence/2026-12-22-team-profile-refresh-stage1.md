# 球队画像更新第二步：英超六队名单、近况数字命令、象限标签预演（2026-12-22）

接 `2026-12-22-team-profile-refresh-stage0.md`。全部只预演，没有写生产画像库，没有调研究模型；实写由协调者做。

## 1. 结论

1. **英超六队能认了**：预演写 12 条（每队中轴、防线各 1），取代季前那 12 条。原文在 §2。
2. **近况数字命令 `decision-profile-form-facts` 可用**：全库 424 支队，203 支各写 1 条，221 支没有数据。会把 132 支队的 270 条旧笔记标为被取代。在草稿副本上真写过一遍，条数相同；同一天重跑写 0 条。
3. **象限标签没有写库**：现有笔记机制做不到「存着但不进提示」。134 支队的标签正文已预演成文件，要改的五处在 §4。

## 2. 英超六队名单

**认不出的原因**：命令从旧笔记的证据网址里读 ESPN 球队 id，这六队的季前笔记证据是前瞻文章，不是名单网址。
**改法**：`roster_refresh.py` 加小对照表 `ESPN_TEAMS`（联赛、球队 id、上季联赛），笔记里有网址时仍以笔记为准。伊普斯维奇上季在英冠，要单独写：按英超去查它的上季名单，27 人全是 0 出场，认不出谁离队。

**取代时会一起离开提示的内容**：这六队的旧防线笔记除了人名，还写着上季主客场失球和当时的伤情（如切尔西改三中卫、维拉奥纳纳十字韧带）。新笔记只有本季首发事实，不含这些。旧条留在库里，可恢复。

#### 布莱顿（`eng-brighton`）

- 会写 `squad_spine_2026_12_22`：本季联赛实际中轴（ESPN 英超本季联赛名单，截至 2026-12-22；线索不是结论）：上一条 squad_spine_2026_27（写于 2026-08-20）列了但首发不到四成或没出场：Pascal Struijk（D，首发 6/出场 9）、Kaoru Mitoma（M，首发 0/出场 0）、Jack Hinshelwood（M，首发 4/出场 10）、Yankuba Minteh（F，首发 0/出场 5）、Stefanos Tzimas（F，首发 0/出场 0）；上一条提到、本季名单里没有（离队或外租）：Danny Welbeck；本季首发七成以上（全部位置）：Bart Verbruggen（G，首发 16/出场 16）、Diego Gómez（M，首发 16/出场 16）、Luka Vuskovic（D，首发 16/出场 16）、Maxim De Cuyper（D，首发 16/出场 16）、Pascal Gross（M，首发 16/出场 16）、Olivier Boscagli（D，首发 14/出场 14）、Charalambos Kostoulas（F，首发 12/出场 16）、Ferdi Kadioglu（D，首发 12/出场 13）、Yasin Ayari（M，首发 12/出场 15）。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 16 轮；伤停、轮换、冬窗变化以本场最新消息为准
  - 证据：https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/331/roster?season=2026 ｜ appearances、subIns 逐人（2026-12-22 取）
  - 会取代 `squad_spine_2026_27`（2026-08-20）：中轴转为新中卫Vuskovic/Struijk配Gross-Hinshelwood,边路依赖Mitoma/Minteh,年轻中锋Kostoulas/Tzimas承担Welbeck离队后的终结;后防和9号位同时年轻化
- 会写 `defence_profile_2026_12_22`：本季联赛实际防线（ESPN 英超本季联赛名单，截至 2026-12-22；线索不是结论）：上一条 defence_profile_2026_27（写于 2026-08-20）列了但首发不到四成或没出场：Pascal Struijk（D，首发 6/出场 9）、Michael Svoboda（D，首发 1/出场 4）；上一条提到、本季名单里没有（离队或外租）：Adam Webster、Joël Veltman、Jan Paul van Hecke；本季首发七成以上（门将与后卫）：Bart Verbruggen（G，首发 16/出场 16）、Luka Vuskovic（D，首发 16/出场 16）、Maxim De Cuyper（D，首发 16/出场 16）、Olivier Boscagli（D，首发 14/出场 14）、Ferdi Kadioglu（D，首发 12/出场 13）。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 16 轮；伤停、轮换、冬窗变化以本场最新消息为准
  - 证据：https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/331/roster?season=2026 ｜ appearances、subIns 逐人（2026-12-22 取）
  - 会取代 `defence_profile_2026_27`（2026-08-20）：官方终榜失46球(主20/客26),上季底座稳;但Van Hecke/Coppola/Webster/Veltman等多名后卫离队,Vuskovic/Struijk/Svoboda进入,开季防线属于换血后的新组合

#### 伊普斯维奇（`eng-ipswich-town`）

- 会写 `squad_spine_2026_12_22`：本季联赛实际中轴（ESPN 英超本季联赛名单，截至 2026-12-22；线索不是结论）：上一条 squad_spine_2026_27（写于 2026-08-20）列了但首发不到四成或没出场：Kjell Scherpen（G，首发 4/出场 4）、Cedric Kipre（D，首发 0/出场 2）、Chuba Akpom（F，首发 0/出场 10）；上一条提到、本季名单里没有（离队或外租）：无；本季首发七成以上（全部位置）：Dara O'Shea（D，首发 16/出场 16）、Issa Diop（D，首发 16/出场 16）、Julio Enciso（M，首发 16/出场 16）、Leif Davis（D，首发 16/出场 16）、Emersonn（F，首发 14/出场 15）、Abdoul Ouattara（D，首发 12/出场 16）、Christian Walton（G，首发 12/出场 12）。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 16 轮；伤停、轮换、冬窗变化以本场最新消息为准
  - 证据：https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/373/roster?season=2026 ｜ appearances、subIns 逐人（2026-12-22 取）
  - 会取代 `squad_spine_2026_27`（2026-08-20）：新中轴可由Scherpen、Diop/Kipre、Florentino/Lukic、Fatawu/Maeda与Emersonn/Akpom组成;门将、中卫、后腰、边锋和中锋均有新援候选,旧升级轴的首发份额尚未稳定
- 会写 `defence_profile_2026_12_22`：本季联赛实际防线（ESPN 英超本季联赛名单，截至 2026-12-22；线索不是结论）：上一条 defence_profile_2026_27（写于 2026-08-20）列了但首发不到四成或没出场：Kjell Scherpen（G，首发 4/出场 4）、Cedric Kipre（D，首发 0/出场 2）；上一条提到、本季名单里没有（离队或外租）：无；本季首发七成以上（门将与后卫）：Dara O'Shea（D，首发 16/出场 16）、Issa Diop（D，首发 16/出场 16）、Leif Davis（D，首发 16/出场 16）、Abdoul Ouattara（D，首发 12/出场 16）、Christian Walton（G，首发 12/出场 12）。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 16 轮；伤停、轮换、冬窗变化以本场最新消息为准
  - 证据：https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/373/roster?season=2026 ｜ appearances、subIns 逐人（2026-12-22 取）
  - 会取代 `defence_profile_2026_27`（2026-08-20）：英冠46场失47球,主场仅失17而客场失30;Scherpen、Diop、Kipre与Florentino使门将-中卫-屏障全换,纸面补强明确,但也意味着升级季防守协同不可直接继承

#### 布伦特福德（`eng-brentford`）

- 会写 `squad_spine_2026_12_22`：本季联赛实际中轴（ESPN 英超本季联赛名单，截至 2026-12-22；线索不是结论）：上一条 squad_spine_2026_27（写于 2026-08-20）列了但首发不到四成或没出场：Jannik Schuster（D，首发 3/出场 4）、Callum Wilson（F，首发 2/出场 9）；上一条提到、本季名单里没有（离队或外租）：Jordan Henderson；本季首发七成以上（全部位置）：Caoimhín Kelleher（G，首发 16/出场 16）、Keane Lewis-Potter（F，首发 16/出场 16）、Kristoffer Ajer（D，首发 15/出场 15）、Michael Kayode（D，首发 15/出场 16）、Vitaly Janelt（M，首发 15/出场 15）、Igor Thiago（F，首发 13/出场 13）、Dango Ouattara（F，首发 12/出场 16）、Mamadou Sangare（M，首发 12/出场 16）。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 16 轮；伤停、轮换、冬窗变化以本场最新消息为准
  - 证据：https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/337/roster?season=2026 ｜ appearances、subIns 逐人（2026-12-22 取）
  - 会取代 `squad_spine_2026_27`（2026-08-20）：核心由van den Berg-Kayode-Sangare-周边推进与Thiago/Schade终结组成,新援Schuster补中卫、Callum Wilson补锋线;Henderson/Onyeka离队改变中场经验层但非整轴拆除
- 会写 `defence_profile_2026_12_22`：本季联赛实际防线（ESPN 英超本季联赛名单，截至 2026-12-22；线索不是结论）：上一条 defence_profile_2026_27（写于 2026-08-20）列了但首发不到四成或没出场：Jannik Schuster（D，首发 3/出场 4）、Fábio Carvalho（M，首发 0/出场 6）、Antoni Milambo（M，首发 0/出场 0）；上一条提到、本季名单里没有（离队或外租）：无；本季首发七成以上（门将与后卫）：Caoimhín Kelleher（G，首发 16/出场 16）、Kristoffer Ajer（D，首发 15/出场 15）、Michael Kayode（D，首发 15/出场 16）。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 16 轮；伤停、轮换、冬窗变化以本场最新消息为准
  - 证据：https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/337/roster?season=2026 ｜ appearances、subIns 逐人（2026-12-22 取）
  - 会取代 `defence_profile_2026_27`（2026-08-20）：上季失52球,主场21/客场31;主场防守可用,客场承压明显。Schuster加入后场,Milambo/Carvalho两名中场膝伤会削弱轮换与前场反抢层

#### 纽卡斯尔联（`eng-newcastle-united`）

- 会写 `squad_spine_2026_12_22`：本季联赛实际中轴（ESPN 英超本季联赛名单，截至 2026-12-22；线索不是结论）：上一条 squad_spine_2026_27（写于 2026-08-20）列了但首发不到四成或没出场：Ewen Jaouen（G，首发 0/出场 0）、Sean Steur（M，首发 4/出场 9）、Aladji Bamba（M，首发 0/出场 7）、Bazoumana Touré（F，首发 0/出场 7）；上一条提到、本季名单里没有（离队或外租）：Kieran Trippier、Bruno Guimarães、Sandro Tonali、Anthony Gordon；本季首发七成以上（全部位置）：Harvey Barnes（M，首发 16/出场 16）、Lewis Hall（D，首发 16/出场 16）、Lukás Hornícek（G，首发 16/出场 16）、Malick Thiaw（D，首发 14/出场 15）、Lewis Miley（M，首发 13/出场 14）。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 16 轮；伤停、轮换、冬窗变化以本场最新消息为准
  - 证据：https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/361/roster?season=2026 ｜ appearances、subIns 逐人（2026-12-22 取）
  - 会取代 `squad_spine_2026_27`（2026-08-20）：新轴候选为Hornicek/Jaouen-现有中卫-Bamba/Steur-Toure与新终结点;Isak、Bruno Guimaraes、Tonali、Gordon、Trippier均离开,原门将-中场-创造-终结链只剩局部旧人
- 会写 `defence_profile_2026_12_22`：本季联赛实际防线（ESPN 英超本季联赛名单，截至 2026-12-22；线索不是结论）：上一条 defence_profile_2026_27（写于 2026-08-20）列了但首发不到四成或没出场：Tino Livramento（D，首发 2/出场 6）、Aladji Bamba（M，首发 0/出场 7）；上一条提到、本季名单里没有（离队或外租）：Kieran Trippier、Sandro Tonali；本季首发七成以上（门将与后卫）：Lewis Hall（D，首发 16/出场 16）、Lukás Hornícek（G，首发 16/出场 16）、Malick Thiaw（D，首发 14/出场 15）。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 16 轮；伤停、轮换、冬窗变化以本场最新消息为准
  - 证据：https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/361/roster?season=2026 ｜ appearances、subIns 逐人（2026-12-22 取）
  - 会取代 `defence_profile_2026_27`（2026-08-20）：上季失55球(主30/客25),主场开放度反高;Tonali/Bruno的中场控制和Trippier边路经验离开,新后腰Bamba成年首发有限,Livramento又有大腿伤,攻守转换保护需要重建

#### 切尔西（`eng-chelsea`）

- 会写 `squad_spine_2026_12_22`：本季联赛实际中轴（ESPN 英超本季联赛名单，截至 2026-12-22；线索不是结论）：上一条 squad_spine_2026_27（写于 2026-08-20）列了但首发不到四成或没出场：Reece James（D，首发 3/出场 4）、Danny Welbeck（F，首发 4/出场 14）、João Pedro（F，首发 6/出场 7）；上一条提到、本季名单里没有（离队或外租）：无；本季首发七成以上（全部位置）：Morgan Rogers（M，首发 16/出场 16）、Cole Palmer（M，首发 15/出场 16）、Levi Colwill（D，首发 14/出场 15）、Pedro Neto（F，首发 14/出场 16）、Emiliano Martínez（G，首发 12/出场 12）、Romeo Lavia（M，首发 12/出场 14）。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 16 轮；伤停、轮换、冬窗变化以本场最新消息为准
  - 证据：https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/363/roster?season=2026 ｜ appearances、subIns 逐人（2026-12-22 取）
  - 会取代 `squad_spine_2026_27`（2026-08-20）：新轴拟由Colwill/Lacroix-James-Caicedo/Enzo-Palmer/Rogers-Joao Pedro构成,Henderson与Welbeck补经验;人才深但同位置拥挤,核心问题是Alonso能否固定首发层而非纸面人数
- 会写 `defence_profile_2026_12_22`：本季联赛实际防线（ESPN 英超本季联赛名单，截至 2026-12-22；线索不是结论）：上一条 defence_profile_2026_27（写于 2026-08-20）列了但首发不到四成或没出场：无；上一条提到、本季名单里没有（离队或外租）：Trevoh Chalobah、Marc Cucurella；本季首发七成以上（门将与后卫）：Levi Colwill（D，首发 14/出场 15）、Emiliano Martínez（G，首发 12/出场 12）。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 16 轮；伤停、轮换、冬窗变化以本场最新消息为准
  - 证据：https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/363/roster?season=2026 ｜ appearances、subIns 逐人（2026-12-22 取）
  - 会取代 `defence_profile_2026_27`（2026-08-20）：上季失52球(主25/客27),主客近对称;Alonso改三中卫,Lacroix加入而Cucurella/Chalobah离队,Fofana首轮停赛,后场站位和边翼卫保护尚无正式比赛样本

#### 阿斯顿维拉（`eng-aston-villa`）

- 会写 `squad_spine_2026_12_22`：本季联赛实际中轴（ESPN 英超本季联赛名单，截至 2026-12-22；线索不是结论）：上一条 squad_spine_2026_27（写于 2026-08-20）列了但首发不到四成或没出场：Amadou Onana（M，首发 0/出场 0）、Alejandro Garnacho（F，首发 0/出场 4）；上一条提到、本季名单里没有（离队或外租）：Emiliano Martínez、Ezri Konsa、Youri Tielemans、Ollie Watkins、Morgan Rogers；本季首发七成以上（全部位置）：Boubacar Kamara（M，首发 15/出场 15）、Nicolas Jackson（F，首发 15/出场 15）、Zion Suzuki（G，首发 15/出场 15）、John McGinn（M，首发 14/出场 16）、Victor Lindelöf（D，首发 14/出场 14）、Ian Maatsen（D，首发 13/出场 13）、Johan Manzambi（M，首发 12/出场 13）。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 16 轮；伤停、轮换、冬窗变化以本场最新消息为准
  - 证据：https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/362/roster?season=2026 ｜ appearances、subIns 逐人（2026-12-22 取）
  - 会取代 `squad_spine_2026_27`（2026-08-20）：原中轴Martinez-Konsa-Onana-Rogers/ Tielemans-Watkins被拆:Onana十字韧带、Rogers/Tielemans离队,Martinez去留未定;新中场Joao Gomes/Manzambi和前场Garnacho需要接管,Watkins仍是连续6季队内头号射手
- 会写 `defence_profile_2026_12_22`：本季联赛实际防线（ESPN 英超本季联赛名单，截至 2026-12-22；线索不是结论）：上一条 defence_profile_2026_27（写于 2026-08-20）列了但首发不到四成或没出场：Amadou Onana（M，首发 0/出场 0）；上一条提到、本季名单里没有（离队或外租）：Emiliano Martínez、Lucas Digne、Ezri Konsa；本季首发七成以上（门将与后卫）：Zion Suzuki（G，首发 15/出场 15）、Victor Lindelöf（D，首发 14/出场 14）、Ian Maatsen（D，首发 13/出场 13）。口径：只含联赛、不含杯赛欧战，首发＝出场−替补登场，约 16 轮；伤停、轮换、冬窗变化以本场最新消息为准
  - 证据：https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/362/roster?season=2026 ｜ appearances、subIns 逐人（2026-12-22 取）
  - 会取代 `defence_profile_2026_27`（2026-08-20）：上季失49球(主22/客27),防守并非前四级压制;Digne离队、Onana ACL令左侧与中场屏障重组,Konsa世界杯后零季前分钟,Martinez转会谈判又使门将轴不稳

## 3. 近况数字命令

`uv run nutmeg decision-profile-form-facts --team <id>（可重复）| --issue <期> | --all [--date] [--no-fetch] [--apply] [-v]`

### 3.1 口径

- 数据是 football-data 当季 CSV，只含联赛，只收截止日（含）以前的比赛。进球、失球是合计，xG、射门、射正是场均；一段里有一场缺就写「缺」，不拿剩下的场充数。这次 203 队没有一格是「缺」。
- **有效期 7 天**，从截止日算：联赛大约一周一轮，满七天多半又踢过一场。不从最近一场算，否则冬歇的队一写就过期。
- **重跑**：没有新比赛且上一条没过期就跳过；过期了，即使没有新比赛也续一条。
- 近 6 场放最前，因为前提卡每条笔记只留前 170 字。
- 留出段开关不用在这条命令上：它写的是事实，不是拿来量规则的。第一步的对照脚本仍过开关。

### 3.2 哪些旧笔记算「已被本季事实替代」

只看现在仍进提示、写于 2026-09-15 以前的常设笔记，而且这支队本季要满 10 场（这次 203 队都满）。

| 类 | 算不算 | 这次标几条 | 理由 |
|---|---|---:|---|
| 上季战绩 `strength_baseline` | 算 | 131 | 上季积分榜数字 |
| 上季主客场 `home_away_profile` | 算 | 132 | 上季主客场数字 |
| 进攻产出 `attack_profile`，正文写着「无可用跨季球员统计」 | 算 | 7 | 只有进球数（法乙 7 队） |
| 进攻产出，写了球员或打法 | 不算 | 0（这 203 队里留 124） | 点名和打法，数字替代不了 |
| 体系、名单连续性、夏窗、主帅、风格、标签、单独写的条目 | 不算 | 0 | 要靠研究 |
| 中轴、防线 | 不算 | 0 | 归名单刷新命令管 |

- 每队条数：7 队 3 条、124 队 2 条、1 队 1 条、71 队 0 条。逐队清单在 `form-facts-replaced.csv`。
- **蒙扎的上季战绩**（12-18 改过）和 **AC 米兰的进攻产出**（12-19 改过）不动；**伊普斯维奇**那条没有日期的 `strength_baseline` 也不动。
- 英超英冠的 `strength_baseline` 有些在数字后面带一两句分析或升级说明，会随整条一起离开提示。

### 3.3 没有数据的 221 队

国家队 59、荷乙 21、日职 20、巴甲 19、瑞超 15、挪超 / 澳超 / 韩职各 12、美职 11、日乙 10、其他 30。它们不写笔记，旧笔记也不动。逐队在 `form-facts-missing.csv`。

### 3.4 三条样例原文

**阿森纳**（`eng-arsenal`，会取代 2 条：上季战绩、上季主客场）

> 本季联赛数字（取于 2026-12-22，只含联赛，「对」前是本队、后是对手，xG 与射门类是场均）：最近一场 2026-12-20；近 6 场 2 胜 4 平 0 负、进 13 失 9，xG 2.02 对 1.71，射门 12.8 对 14.5，射正 5.5 对 4.2；近 10 场 6 胜 4 平 0 负、进 18 失 9，xG 1.74 对 1.32，射门 13.7 对 13.3，射正 5.1 对 3.2；全季 16 场 11 胜 4 平 1 负、进 28 失 14，xG 1.77 对 1.12，射门 13.4 对 12.3，射正 5.1 对 3.2；本季主场 8 场 7 胜 1 平 0 负、进 19 失 7，xG 2.04 对 0.98，射门 15.9 对 11.5，射正 6.8 对 3.8；本季客场 8 场 4 胜 3 平 1 负、进 9 失 7，xG 1.50 对 1.25，射门 11.0 对 13.1，射正 3.4 对 2.6；近 6 场场均减全季场均：进球 +0.42、失球 +0.62、xG +0.25、被 xG +0.60、射门 -0.60、被射门 +2.19、射正 +0.44、被射正 +0.98
>
> 证据 https://football-data.co.uk/mmz4281/2627/E0.csv ｜ football-data 当季 CSV，2026-12-22 取，最近一场 2026-12-20

**罗德兹**（`fra-rodez`，会取代 3 条，另加没有球员名的进攻产出）

> 本季联赛数字（取于 2026-12-22，只含联赛，「对」前是本队、后是对手，xG 与射门类是场均）：最近一场 2026-12-11；近 6 场 3 胜 0 平 3 负、进 8 失 7，xG 1.70 对 1.34，射门 14.5 对 16.3，射正 5.0 对 6.5；近 10 场 3 胜 0 平 7 负、进 11 失 17，xG 1.53 对 1.53，射门 14.5 对 15.1，射正 4.9 对 6.0；全季 15 场 5 胜 1 平 9 负、进 22 失 28，xG 1.47 对 1.67，射门 14.7 对 14.4，射正 5.1 对 5.5；本季主场 7 场 2 胜 1 平 4 负、进 9 失 12，xG 1.41 对 1.46，射门 14.6 对 13.4，射正 5.6 对 4.1；本季客场 8 场 3 胜 0 平 5 负、进 13 失 16，xG 1.52 对 1.85，射门 14.9 对 15.2，射正 4.8 对 6.8；近 6 场场均减全季场均：进球 -0.13、失球 -0.70、xG +0.23、被 xG -0.32、射门 -0.23、被射门 +1.93、射正 -0.13、被射正 +0.97
>
> 证据 https://football-data.co.uk/mmz4281/2627/F2.csv ｜ football-data 当季 CSV，2026-12-22 取，最近一场 2026-12-11

**安德莱赫特**（`bel-anderlecht`，没有季前数字类笔记，取代 0 条）

> 本季联赛数字（取于 2026-12-22，只含联赛，「对」前是本队、后是对手，xG 与射门类是场均）：最近一场 2026-12-20；近 6 场 5 胜 1 平 0 负、进 12 失 2，xG 1.79 对 0.83，射门 15.8 对 12.7，射正 5.3 对 3.5；近 10 场 8 胜 1 平 1 负、进 18 失 7，xG 1.67 对 0.98，射门 15.5 对 12.2，射正 5.4 对 4.3；全季 15 场 10 胜 2 平 3 负、进 21 失 12，xG 1.65 对 0.91，射门 16.1 对 11.1，射正 5.2 对 3.9；本季主场 7 场 6 胜 1 平 0 负、进 14 失 2，xG 2.24 对 0.67，射门 19.3 对 9.0，射正 6.3 对 2.7；本季客场 8 场 4 胜 1 平 3 负、进 7 失 10，xG 1.13 对 1.11，射门 13.2 对 12.9，射正 4.2 对 4.9；近 6 场场均减全季场均：进球 +0.60、失球 -0.47、xG +0.14、被 xG -0.07、射门 -0.23、被射门 +1.60、射正 +0.13、被射正 -0.37
>
> 证据 https://football-data.co.uk/mmz4281/2627/B1.csv ｜ football-data 当季 CSV，2026-12-22 取，最近一场 2026-12-20

### 3.5 顺带处理的两件事

- **过期不退役**：现有清理命令会退役过期笔记；取代者一退役，季前那条会重新进提示。所以 `form_facts` 进了 `LIFECYCLE_FAMILIES`，有测试。
- **系统一的影子信号不变**：`fav_profile_stale` 看「有没有新鲜的时效笔记」。这类笔记几乎每队都有，算进去信号就恒为假，和以前攒的不可比，所以不算。

### 3.6 实写后的影响

- 这 203 队的画像文字中位数从 1,709 字变成约 2,146 字（取代的减掉、新写的加上），会进研究提示。
- 要接的话接在哪一步：每期研究刷新之前，对当期 28 队跑 `--issue <期> --apply`；这一轮没有接，等 Jun 定。

## 4. 象限标签

预演 134 条，每队一条；对不上库的 16 支队（葡超 2、比甲 14）没有建实体。样例：

> 比赛形状（读图，2026-12-22，DataGaffer）：横轴约 236.1、纵轴约 48.3、象限＝左下 少丢球权·机会少（催眠无聊局）、贴线；量的是这支队的比赛两队合计，不是球队强弱；站点 12-21 的节奏指数是 53.8

证据写站点网址加「读图（把握高 / 中 / 低）」。来源：https://www.datagaffer.com/ratings_info 、https://www.datagaffer.com/football_indexes 。

**为什么没写库**：一条笔记只要没退役、没结案、没被取代、没过期，就会进提示。借「过期」或「退役」藏它，是把状态用错，清理命令和按日列画像的命令还会照样处理或列出它。要做到得改五处：

1. 笔记加一个字段，如 `hold: true`；
2. `profile_notes.assess_notes` 最前面加一支：有这个字段就判为「只存不发」（研究提示和前提卡都从这里取）；
3. `entities.add_profile_note` 和 `decision-profile --add-note` 能带这个字段；
4. `decision-profile` 的列表显示这个状态，按日列画像的出口也要挡；
5. `decision-profile-cleanup` 跳过它。

## 5. 实写命令与预期（协调者在主工作区跑）

| 顺序 | 命令 | 预期 |
|---|---|---|
| 1 | `uv run nutmeg decision-profile-roster-refresh --team eng-brighton --team eng-ipswich-town --team eng-brentford --team eng-newcastle-united --team eng-chelsea --team eng-aston-villa --apply` | 已写 12 条，取代 12 条 |
| 2 | `uv run nutmeg decision-profile-form-facts --all --apply` | 已写 203 条，标被取代 270 条，跳过 221 队 |
| 3 | 再跑一次第 2 条 | 已写 0 条，跳过 203 队＋221 队 |

- 两条都先去掉 `--apply` 看一遍；第 2 条不加 `--no-fetch` 会先拉新 CSV，正文数字可能比这里新，条数应不变。
- 换一天跑，笔记名里的日期跟着变，条数不变。
- 都不加 `--export-seed`：近况数字不该进种子文件。用现有笔记模拟过一次种子合并，取代标记一条没丢。

## 6. 验证

- 在草稿副本上真写：两条命令合计新增 215 条；被标取代的 282 条旧笔记，正文、证据、日期都没变，只多了取代标记与留痕。
- 预演用的画像库副本跑完后与生产库逐字节相同。
- 全量测试与 ruff 通过。

## 7. 没做的

- 其余 271 支认不出 ESPN 球队 id 的队：按派工这一轮不补。
- 荷乙、日职、北欧、南美等 221 队：football-data 当季文件里没有，没有另找来源。
- 10 场、7 天、09-15 三个数是机器默认，没有回测。
- 象限标签没有写库；没有接定时作业和出包流程。

原件（不进 git）：`.nutmeg-data/reports/team-profile-stage1-2026-12-22/`。
