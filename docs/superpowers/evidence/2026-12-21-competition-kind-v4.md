# 标签 v4：赛事类型认法修正（2026-12-21）

> Jun 2026-12-21：「国家队、杯赛的标签误判要修吗（升标签版本，F27 仍钉旧版）？」→「修（交 worker）」。
> 来由：同日国家队外部回测（`2026-12-21-natl-fav-external-backtest.md` §误判）核出 `s1_situations.competition_kind`
> 把欧预赛 / 世预赛认成联赛、金杯赛认成杯赛、titan007 的「球会友谊」认成国家队。

## 结论

1. **改了 46 个赛事名**（体彩：足彩历史 g90/g94、竞彩 leagueAbbName / leagueAllName、样本表；titan007：联赛清单。
   两套名单共 246 个名字逐个过）。下表是全部改动。
2. **现役深研场 0 场变**：主工作区样本表（只读）2,285 个视图、其中前瞻深研 1,120 场（最晚开球 2026-12-22），
   「国家队」117→117、「国内杯赛」40→40、「洲际俱乐部赛」182→182，新亮 0、熄灭 0；其余全部标签逐场相同。
   改到的名字眼下都没有深研场——欧预赛 / 世预赛这类到 2027-03 国家队窗口才会出现。
   样本表全部视图里只有 2 场变，都是没研究的竞彩场：2026-08-12 欧超杯（杯赛→洲际）、2026-08-16 英社区盾（联赛→杯赛）。
3. **F27 不受影响**：F27 钉 v3/h1。F27 只读「≥57% 热门」与核心警示四条（翻车两步、洞 3 级、锚方 fail、否决项预警 ≥2），
   不读赛事类型标签；唯一沾到赛事类型的是翻车两步里「上一场是不是欧战 / 杯赛」（`fatigue_upset.prev_kind`），
   这一处**钉 v3 认法**（`PREV_KIND_RULES = "v3"`），不跟 v4。生产样本表上放宽到 2026-05-01 起全部前瞻场核对：
   F27 认法 370 场、F28 认法 81 场，新旧逐场相同（场、分组、读数）。
   测试 `tests/decision/test_competition_kind_v4.py` 用真实 `situations`（不打桩）新旧各算一遍：除三条赛事标签外
   全部标签、核心警示、分组、F27 / F28 的场与读数逐场相同；另一条反证测试表明夹具碰得到这一步
   （若 `prev_kind` 跟着换成 v4，F27 分组会变）。
4. **其余已登记实验**：K1 / K2（rubric 一致性）、F25b、F26（崩塌队）不读 `competition_kind`；
   议题计数里的翻车两步（fatigue2.*）走 `fatigue_upset`，同样钉 v3，不变。F28 没登记（同日 Jun「不登记」），
   它的认法也显式用 v3（`competition_kind(..., rules=PIN_VIEW)`）。
5. **会变的**：局面卡与样本库里三条赛事标签、样本库相似度的「赛事类型相同」加分、类型卡的 `competition_kind` 字段。
   影子模型系数不动；每周重训 12-28 起自然用 v4 标签（没有手动重跑周作业）。`s1_check` 刷新时把 v3 的未开球卡
   当旧版重写（「标签 v3→v4」），这是升版本的既有行为。

## 改动清单（v3 → v4）

场数＝该名字在各来源名单里出现的场数合计（titan007 竞彩历史 2016–2026 的联赛清单〔国家队回测时抓的〕、体彩足彩历史、竞彩日盘、样本表），只说明常见程度。

| 赛事名 | 场数 | v3 → v4 | 出现在 |
|---|---:|---|---|
| 世预赛 | 1562 | league→national | 体彩足彩 |
| 欧预赛 | 781 | league→national | 体彩足彩 |
| 球会友谊 | 327 | national→league | titan |
| 英锦赛 | 305 | league→cup | titan |
| 欧洲冠军联赛 | 250 | league→continental | 竞彩All |
| 世俱杯 | 230 | cup→continental | titan,体彩足彩 |
| 世青杯 | 142 | cup→national | titan |
| 奥运男足 | 137 | league→national | titan,体彩足彩 |
| 欧洲国家联赛 | 125 | league→national | 竞彩All |
| 美金杯 | 123 | cup→national | titan |
| 奥运女足 | 114 | league→national | titan,体彩足彩 |
| 欧青U21 | 103 | league→national | titan |
| 美公开赛 | 82 | league→cup | titan |
| 金杯赛 | 81 | cup→national | 体彩足彩 |
| 美冠杯 | 80 | cup→continental | titan |
| 欧青U21外 | 69 | league→national | titan |
| 欧锦预 | 50 | league→national | 体彩足彩 |
| 澳足总 | 47 | league→cup | titan |
| 欧锦赛 | 46 | league→national | 体彩足彩 |
| 世杯女 | 36 | cup→national | 体彩足彩 |
| 欧超杯 | 31 | cup→continental | titan,体彩足彩,样本表,竞彩Abb |
| 亚洲冠军精英联赛 | 31 | league→continental | 竞彩All |
| 女欧国杯 | 27 | cup→national | titan |
| 东南锦 | 26 | league→national | titan |
| 东亚杯 | 21 | cup→national | titan |
| 女亚杯 | 20 | cup→national | titan |
| 欧洲协会联赛 | 19 | league→continental | 竞彩All |
| 阿夏赛 | 19 | league→national | titan |
| 东亚女足 | 18 | league→national | titan |
| 洲际杯 | 16 | cup→national | titan |
| 英足总 | 15 | league→cup | 体彩足彩 |
| 联合会杯 | 14 | cup→national | 体彩足彩 |
| 麒麟杯 | 13 | cup→national | titan |
| 中国杯 | 12 | cup→national | titan |
| 英社盾 | 10 | league→cup | titan |
| 英社区盾 | 8 | league→cup | 体彩足彩,样本表,竞彩Abb |
| 加拿冠 | 8 | league→cup | titan |
| 南美超杯 | 7 | cup→continental | titan |
| FIFA系列赛 | 7 | league→national | titan |
| 世俱洲际杯 | 5 | cup→continental | titan |
| 欧　冠 | 4 | league→continental | 体彩足彩 |
| 解放杯 | 3 | cup→continental | 体彩足彩 |
| 亚洲冠军乙级联赛 | 3 | league→continental | 竞彩All |
| 欧洲超级杯 | 2 | cup→continental | 竞彩All |
| 中北美国联 | 2 | league→national | titan |
| 社区盾 | 1 | league→cup | 体彩足彩 |

注：
- 「洲际杯」是 titan007 对 2017 联合会杯的叫法（参赛方核过是国家队）。
- 「英锦赛」（titan）是英格兰联赛锦标赛（EFL Trophy，俱乐部杯赛）。
- 「欧洲国家联赛」（竞彩全称）与「UEFA Nations League」都认国家队；改名单时一度把空白全删、使后者退成联赛，
  已改成只去掉全角空格（体彩旧名「欧　冠」），回归测试钉住。

## 规则（`s1_situations.KIND_RULES["v4"]`，先命中先算）

1. 「球会」→ 联赛（俱乐部友谊赛）。
2. 俱乐部洲际赛里名字带「杯」「联赛」的：世俱、欧洲冠军联赛、欧洲协会联赛、亚洲冠军、欧超杯、欧洲超级杯、南美超杯、美冠杯、解放杯 → 洲际。
3. 国家队：v3 全部关键词 ＋ 预赛、欧锦、金杯、联合会杯、洲际杯、东亚杯、麒麟杯、中国杯、东南锦、阿夏赛、FIFA系列赛、国联、
   国家联赛、女足、世杯女、女亚杯、女欧国杯、世青、欧青、奥运、U23、U21、U20。
4. 洲际：v3 关键词。
5. 杯赛：v3 关键词 ＋ 英锦赛、社区盾、社盾、足总、公开赛、加拿冠。
6. 其余 → 联赛。

v1–v3 共用旧规则（`KIND_RULES["v3"]`，原样保留，测试钉住）。

## 怎么复现

只读主工作区 `experiments/decision-samples-v1.jsonl` 与 `s1-scores.json`（没改、没重建），
`s1_monthly.load_views` 读视图，`situations` 默认（v4）与把 `competition_kind` 换成 `partial(rules="v3")` 各算一遍逐场比。
