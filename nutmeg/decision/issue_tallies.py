"""期计数账的结构化存放（P-090f8ff0，Jun 2026-11-23 签「b」）。

RULEBOOK「期计数账」原是一个七千字的表格单元，26162 起三期增量没并进去、累计数读不出来。
这里只换存放方式，不新增计数项：每期每个计数项一条记录（`experiments/issue-tallies.jsonl`），
累计由 `nutmeg retro tally show` 现算。能从机读包、初稿与官方开奖串算出来的几类（并排形 9/9、
B/b 档条件分档、条件逐条、底部警告格）由 `mechanical` 重算，不手抄；其余由复盘时
`retro tally add` 记。计数只记不拦票，读法照 RULEBOOK：每格满 10 期才读，区间含 0 不升实验。

2026-11-23（Jun 批）：B/b 档许可条件去掉 ⑥ 改记 k/5，新包进 `licence5.k*`，旧包（n=6）照旧进
`licence.k*`（⑥ 在能解析的旧包里恒为 ✓，所以旧 k/6 ≈ 新 k/5 加一）；条件逐条的 ✓ 组 / ✗ 组
各记一格（`cond.b<条>.pass|fail`，C 档 `cond.c<条>.*`；「?」按不成立记），旧包由条件格文字解析，
解析不全的场不进逐条账；`licence.bottom` 是 ①–⑤ 全不成立的格，与 F21 监测同一个定义。

2026-12-14（Jun 拍板首页改版）：新增 `shape.pick`（旁车 `pick` 的 Nutmeg 当日推荐票 9/9）与
`draw_read_top2`（§1g 平局判读前两档：开平 / 场），都由 `mechanical` 算；旧 `draw_rank_top7` 也改成
机械算（26185 起；旁车 `draw_rank` 写的名次，没有就按市场平局概率排），两者并排跟踪 10 期。
这两个平局计数项手记过的期以手记为准，`tally auto` 不覆盖（`AUTO_KEYS`）。

2026-12-14（Jun 拍板许可改否决项、C 档 ①② 重写）：新增三族机械计数——`veto.none|any`（B/b 档
有没有否决项：热门开出 / 场；否决项按 `packet_doc.licence` 的否决口径，26184 及以前的期也按同一
定义回算，便于跟踪）、`gates2.yes|no`（B/b 档「两道门」：洞在热门 × 弱方能进球，成立 / 不成立：
热门开出 / 场）、`draw.c`（C 档平局：开平 / 场，备注带市场平局 P 合计）。旧计数照算。

2026-12-14（Jun 拍板加回「14 场看法稿」、淘汰不用的票形）：新增 `view.*` 四项（`view_tallies`，读
`<期>-draft.json` 的研究处方与旁车 `full_lean`）——单、双各记命中 / 场数并带市场预期（`expected`，
按 draft.json 的 legs-base 去水价求和），包记包的场 / 有效场，倾向面记命中 / 写了倾向的包（旧期没写
倾向记成只有文字的「缺」，不编）。`shape.drop_c`（丢光 C 档形）不再新记，历史记录保留：
`RETIRED_KEYS` 在整期重算时也不清。

2026-12-15（Jun：翻车改成「先疲劳、再看对手能不能抓」两步）：新增独立一族 `fatigue2.*`
（`fatigue_upset`），只数 ≥57% 热门（legs-base fair 比例去水后的原始档 A/B/b，与 F20 / 否决项
同一个圈），**26185 起记**，旧期不回填进账（样本内回看在
`experiments/fatigue_upset_lookback.py`）。备注带同组市场预期。
不改 F18 / F20 / `gates2` / `veto` 的定义。

2026-12-15（Jun 要赛后画像与持续观察）：新增 `watch.<类型>.<结论>`——观察项结案时成立 / 不成立 /
数据不足，hits＝开项后第一场热门打出、total＝那一场有赛前市场的结案数；由
`decision-profile-postmatch` 在结案那一轮写（`postmatch.watch_tallies`），从合并日起算。

2026-12-15（Jun：「许可单开平从 26185 起单独计数」）：26171 场 5（4/5）、26182 场 8（5/5）
两条许可单都开平，研究自己写的翻车路径就是低位拖平；许可只问弱方能不能进球，没问能不能拖平。
n=2 不改规则，新增 `licence.single*` 三项（`licence_single_tallies`）：分母＝当期许可口径读成可单
（`licence_of`，与 `load_packet` 挂在行上的 `row["licence"]` 同一读法）且默认面是单的场。
`licence.single` 记单面开出，即手记键 `licensed_dan_open`「许可胆开出 / 条」的机械版：26184 及以前
手记照留，26185 起由它接着记，手记键不再新记，两键不相加。`licence.single_draw` 记开平，
`licence.single_draw_flip1` 记其中研究翻车面写平（旁车 `flip`，没有读 `c1.path`）的开平，都带市场
预期。**26185 起记**，旧期不回填；只计数，不进许可、默认动作与 packet-check。

2026-12-15（Jun「翻车形状改成机器自动记并补齐」）：复盘 D 段「形状平/负各记一笔、标弱/标真实分开
计数（n=40 前只记不用）」原是手改 `scoreboard.tags.upset_shape`，停在 26160。改成 `upset_shape.all|
weak|real`（开平 / 翻车场，口径见 `upset_shape.py`），由 `mechanical` 算、26161 起记；26160 及以前
手记的五期原样迁进来、来源写明，机械重算不覆盖（`AUTO_KEYS`）。读数门槛照原文按场数 n≥40
（`READ_AT_N`），不按期数。

2026-12-19（Jun：把人工审包做进 SOP 的「终审」）：新增 `final.*`（Jun 胆表读法的单对机器许可的单、
终审胜负彩的双、人裁清单「我的倾向」对 Jun 裁决；Jun 委托的代裁另记 `final.ruling_delegated`，不进
`final.ruling`）、`flip_rule.*`（翻车场里研究原翻车面对新规则「对手
抓不住→平」的面）与 `shape.final_sfc|final_rj`（终审两类票面），口径见 `final_review.tallies`；
**26187 起记**，旧期不回填。只计数，不进许可、默认动作；读数照惯例每格满 10 期。

2026-12-18（Jun：双选按「翻车形式」盖平还是盖翻，先验证、票面规则不改）：新增 `flip_form.*`，
口径与回测见 `flip_form.py`；**26187 起记**，旧期不回填。同日 Jun 再定两条：①从实际双选格放宽到
所有有热门的场，每场按两法各记一次——`flip_form.cover`（两法不同格：按研究翻车面盖活 / 格）、
对照 `flip_form.price`（同一批格：按价格排最小面活 / 格）、`flip_form.same`（两法相同格：活 / 格）；
②第一次读数要攒满 100 个两法不同格（`READ_AT_N`，门槛按 `flip_form.cover` 的累计格数算，
`READ_GATE_BY`），之前 `tally show` 与 `retro loop` 只显示进度 n/100、不出胜负（`BLIND_PREFIXES`）。
只计数，不进许可、默认动作与 packet-check。

2026-12-19（Jun「两条都登记」）：终审回测顺带看到的两条登记成前瞻实验，口径冻结在 `hole_catch.py`
（回测脚本从那里 import）——`hole_fav.out|in`（洞不在 / 在热门：热门开出 / 场，带市场预期）、
`catch_draw.no|yes`（对手抓不住组 / 另一组热门没赢的场：开平 / 场，带市场条件预期），各带一项
`*.gap`（缺 / 场）；**26188 起记**，旧期不回填。第一次读数按主组累计场数（`hole_catch.READ_AT`），
之前与 flip_form 一样只显示进度、不出胜负。只计数，不进许可、默认动作、定稿与 packet-check。

2026-12-19（Jun「给没讨论过的改动单独设一个计数」）：新增 `undiscussed.draft.*`（实购票对
停售前最后一版初稿）与 `undiscussed.talk.*`（实购票对登记时标的讨论版，登记簿 `discussed`）两族，
各记改错 / 改对 / 无影响（hits＝该类格数，total＝改过的格），口径见 `undiscussed.py`；
**26186 起记**（26186 回填），旧期不回填。只记数，不改规则、不拦票。

2026-12-20（Jun「终审和第二读、反方写了不同面的格，各活几格」「登记，照例走内核正式登记」）：
新增 `dissent.*`（前瞻实验 F25：人裁清单里反方 / 第二读与终审写了不同面的格，异议面活 / 格与终审面活
/ 格，带市场预期，按来源 × 被采分组，另有 `dissent.gap`），口径见 `dissent.py`；
`dissent.FROM` 起记，
满门槛（`dissent.READ_AT` 个主组格）前只显示进度。只记数，不进任何票面的理由。

2026-12-21（Jun「26189 起，反方条目的异议面……改，另登一版，原 F25 停在 26188」）：
`dissent.*` 只记到 `dissent_b.F25_LAST`（26188）；`dissent_b.FROM`（26189）起改记 `dissentb.*`
（前瞻实验 F25b：反方条目的异议面取反方原文主张的面 `adv_face`，同意 / 不表态另记
`dissentb.adv.agree|silent`），口径见 `dissent_b.py`。

2026-12-21（Jun「不做票面规则，只登记成前瞻观察」「300 场（约 67 期）」）：
`collapse.*`（前瞻实验 F26：终审 t4 结构化字段 `collapse_teams` 写的被说崩塌的队，
输了 / 队·场为主组，带市场预期），`collapse_team.FROM` 起记，
满门槛（`collapse_team.READ_AT` 个队·场）前只显示进度；口径见 `collapse_team.py`。

2026-12-22（Jun「给出我理由和洞面后人裁」「按终审判断收（第二面最不活的先收）」）：
`dropbasis.concrete|none|gap`（终审票面上的双，排掉的面有 / 没有具体依据：排掉的面开出 / 格）与
`cutorder.cut|judge_only|machine_only`（帽逼成的单、判断序与机器序收的格不同时各对几格），
`double_basis.FROM`（26189）起记；**机械计数，不是 RSI 实验**，口径见 `double_basis.py`。

2026-12-22（Jun 当晚「四象限就作为参考吧」）：`quad.basis|gap`（终审仍把象限写成依据的格，应当是 0：
活 / 格；写得不全的），`match_shape.FROM`（26189）起记；**机械计数**，口径见 `match_shape.py`。

2026-12-29（Jun「登记，照例走内核正式登记」「380 场，约 66 期」）：`winpath.*`（前瞻实验 F31：终审
`final.t1` 的 `win_path` 写薄或无的场，弱方赢 / 场为主组，带市场预期），
`win_path.FROM`（26191）起记，满门槛（`win_path.READ_AT` 场）前只显示进度；口径见 `win_path.py`。

2026-12-30（Jun「940 场，约 82 期，到期 2027-12-31」「遮住累计，逐期表照常给」「照常计」）：
`paths.*`（前瞻实验 F33：分析链·主形与按价对照形写法不同的场，主形净多盖中的格 / 场为主读数，
带市场预期；hits 可以是负数），`two_paths_watch.FROM`（26191）起记，
满门槛（`two_paths_watch.READ_AT` 场）前累计只显示进度，逐期表由 `judgment final-retro` 出；
口径见 `two_paths_watch.py`。

2026-12-30（Jun「190 期」「遮住累计，逐期表照常给」「看 D0 自己，按价票并排」）：
`d0hit.*`（前瞻实验 F34：任九初稿 D0 中 / 期为主读数，带按价该中），
`d0_hits_watch.FROM`（27001）起记，满门槛（`d0_hits_watch.READ_AT` 期）前累计只显示期数；
口径见 `d0_hits_watch.py`。`shape.d0` 常是同一张票，27001 起它的累计也遮到同一个门槛
（`SEALED`），账照记。

2026-12-30：`vsjun.*`（「系统对 Jun」同格配对账：裁决前的系统定稿、Jun 实票、按价形两两比，
净多盖中 / 场，带市场预期，胜负彩与任九分开），`system_final.FROM`（27001）起记；
**只记分，不是 RSI 实验**，口径见 `system_final.py`。带按价的两项跟 F33 一起遮（`SEALED`）。

2026-12-30（Jun「登记，294 场」）：`story.*`（前瞻实验 F37：故事响、价不跟的场，被看衰的队赢 / 场为
主读数，带市场预期；`story.close` / `story.open` 的 hits 是胜率涨的点数之和，可为负），
`story_price.FROM`（27001）起记，满门槛（`story_price.READ_AT` 场）前累计只显示场数；
口径见 `story_price.py`。

2026-12-31（Jun「登记，只记分」「396 格」）：`favmiss.*`（前瞻实验 F38：热门不胜三档；
`favmiss.judged` 是判断排序版对按价版大奖形的净多盖中，可为负），`fav_miss.FROM`（27001）起记；
门槛除了两档合计 `fav_miss.READ_AT` 场，还要两档各占三分之一（`GATE_COUNT`），满之前累计只显示场数；
口径见 `fav_miss.py`。

2027-01-02（Jun「480 场」）：`lean.*`（前瞻实验 F39：相似案例卡每场指一面，
开出 / 场为主读数，带市场预期；`lean.close` 的 hits 是点数之和，可为负；`lean.gap` 是缺的场），
`case_lean.FROM`（27003）起记，满 `case_lean.READ_AT` 场前累计只显示场数；口径见 `case_lean.py`。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from nutmeg.decision import (
    case_lean,
    collapse_team,
    d0_hits_watch,
    dissent,
    dissent_b,
    double_basis,
    draft_d0,
    fav_miss,
    flip_form,
    hole_catch,
    match_shape,
    recommended,
    story_price,
    system_final,
    two_paths_watch,
    undiscussed,
    upset_shape,
    win_path,
)
from nutmeg.decision.files import locked, read_json, write_text_atomic
from nutmeg.decision.packet_doc import (  # noqa: F401 - parse_marks 给复盘脚本从这里取
    LICENCE_CONDITIONS,
    licence,
    parse_marks,
    passed_of_five,
    row_marks,
)
from nutmeg.decision.zucai_official import VOID

LEDGER = Path("experiments/issue-tallies.jsonl")
BASELINE = "≤26161"                      # RULEBOOK 旧账迁移来的累计（逐期明细在 RULEBOOK-archive）
BASELINE_END = BASELINE.removeprefix("≤")
_FACE = {"home": "3", "draw": "1", "away": "0"}
_KEY_OF = {v: k for k, v in _FACE.items()}
_DRAFT_SHAPES = {"shape.d0": "初稿", "shape.white_line": "参考·白防线形"}
RETIRED_KEYS = ("shape.drop_c",)
"""不再新记、历史保留的计数项（2026-12-14 Jun 淘汰丢光 C 档形）：重算时不清这些行。"""

WATCH_TYPE_NAMES = ("xg_suppressed", "xg_overperform", "short_rest_late_concede", "fav_failed",
                    "scoreless", "red_card")
"""观察项类型（与 `postmatch.WATCH_TYPES` 同序，有测试守着）。`watch.*` 计数由赛后记录在结案时写，
期＝足彩期号或 `jczq-<板面日>`；不在 `MECHANICAL_PREFIXES` 里，`tally auto` 不清、
也不算「已计数」。"""

# 封闭词表：键 → 这一格数的是什么（hits/total 的含义）
COUNTERS = {
    "shape.d0": "机器初稿 9/9（中的期 / 期）",
    "shape.main": "分析包主形 9/9（中的期 / 期）",
    "shape.drop_c": "丢光 C 档形 9/9（中的期 / 期；2026-12-14 起不再记，历史保留）",
    "shape.white_line": "白防线形 9/9（中的期 / 期）",
    "shape.pick": "Nutmeg 当日推荐票 9/9（中的期 / 期；旁车 pick，2026-12-14 起）",
    "view.single": "14 场看法稿的单：开中 / 场（带市场预期；draft.json 研究处方，2026-12-14 起）",
    "view.double": "14 场看法稿的双：盖住 / 场（带市场预期）",
    "view.full": "14 场看法稿的包：包的场 / 有效场",
    "view.full_lean": "14 场看法稿包的倾向面：开中 / 写了倾向的包（带市场预期；没写记「缺」）",
    **{f"licence.k{k}": f"B/b 档六条件 {k}/6 格：热门开出 / 场" for k in range(0, 7)},
    **{f"licence5.k{k}": f"B/b 档许可条件 {k}/5 格（26169 起，去掉 ⑥）：热门开出 / 场"
       for k in range(0, 6)},
    "licence.bottom": "B/b 档 ①–⑤ 全不成立的格（底部警告，F21）：热门开出 / 场",
    "licence.rest": "B/b 档 ①–⑤ 至少成立一条的格：热门开出 / 场",
    **{f"cond.b{i}.{g}": f"B/b 档条件 {'①②③④⑤'[i - 1]} {'成立' if g == 'pass' else '不成立'}"
                         "的场：热门开出 / 场"
       for i in range(1, LICENCE_CONDITIONS + 1) for g in ("pass", "fail")},
    **{f"cond.c{i}.{g}": f"C 档五条件 {'①②③④⑤'[i - 1]} {'成立' if g == 'pass' else '不成立'}"
                         "的场：热门开出 / 场"
       for i in range(1, 6) for g in ("pass", "fail")},
    "licence.single": "许可单（当期许可口径可单、默认面是单）：单面开出 / 条（带市场预期；"
                      "26185 起，接手记的 licensed_dan_open，两键不相加）",
    "licence.single_draw": "许可单开平 / 条（带市场平局预期；26185 起）",
    "licence.single_draw_flip1": "其中研究写的翻车面是平的许可单：开平 / 条（带市场平局预期；"
                                 "翻车面读不到的记在备注；26185 起）",
    "veto.none": "B/b 档没有否决项的场（底部格、锚方 fail、预警 ≥2 都不中）：热门开出 / 场",
    "veto.any": "B/b 档有否决项的场：热门开出 / 场",
    "gates2.yes": "B/b 档两道门成立（洞在热门 × 弱方能进球）：热门开出 / 场",
    "gates2.no": "B/b 档两道门不成立：热门开出 / 场",
    "draw.c": "C 档平局：开平 / 场（备注带市场平局 P 合计）",
    "fatigue2.yes": "≥57% 热门翻车两步成立（热门疲劳高 × 对手能抓 ≥中）：热门开出 / 场"
                    "（带市场预期；26185 起）",
    "fatigue2.hh": "其中热门疲劳高 × 对手能抓高：热门开出 / 场（备注带市场预期；26185 起）",
    "fatigue2.partial": "≥57% 热门只成立一步（疲劳不到高或对手抓不住，不加分）：热门开出 / 场"
                        "（26185 起）",
    "fatigue2.no": "≥57% 热门不疲劳：热门开出 / 场（26185 起）",
    "flip_form.cover": "有热门的场里两法不同的格（研究翻车面不是价格次面）：按翻车形式盖"
                       "（留热门＋翻车面）活 / 格（带市场预期，备注带价格法活；26187 起）",
    "flip_form.price": "同一批格的对照：按价格排最小面（现行规则）活 / 格（带市场预期；26187 起）",
    "flip_form.same": "有热门的场里两法相同的格：活 / 格（带市场预期；26187 起）",
    "final.jun_single": "终审 Jun 胆表读法读成单的 A/a/B/b 档场：单面开出 / 条"
                        "（带市场预期；26187 起）",
    "final.machine_single": "同期机器许可（否决项口径）可单的 A/a/B/b 档场：热门开出 / 条"
                            "（带市场预期；26187 起）",
    "final.double": "终审胜负彩定稿里的双：活 / 格（带市场预期；26187 起）",
    "final.guide_model": "终审 T3 选双的场：按本地决策模型信号最强的组合活 / 格"
                         "（带市场预期；26187 起）",
    "final.guide_final": "同一批格：终审选的组合活 / 格（带市场预期；26187 起）",
    "final.guide_price": "同一批格：价格法（排价格最小面）活 / 格（带市场预期；26187 起）",
    "final.lean": "人裁清单里写了两面的条目：「我的倾向」那一面活 / 条（26187 起）",
    "final.ruling": "人裁清单里 Jun 亲裁的条目：裁决那一面活 / 条（26187 起；代裁不算）",
    "final.ruling_delegated": "人裁清单里 Jun 委托代裁的条目（by=nutmeg-delegated）："
                              "裁决那一面活 / 条（26187 起；与 final.ruling 并排，各算各的）",
    "flip_rule.orig": "翻车场（热门没赢）里研究原写的翻车面：写对 / 场（26187 起）",
    "flip_rule.rule": "同一批翻车场里按新规则（对手抓不住→平）落的翻车面：写对 / 场（26187 起）",
    "hole_fav.out": "前瞻实验：洞不在热门的场：热门开出 / 场（带市场预期；26188 起）",
    "hole_fav.in": "前瞻实验对照：洞在热门的场：热门开出 / 场（带市场预期；26188 起）",
    "hole_fav.gap": "前瞻实验：洞位认不出、没价或平局最大的场：缺 / 场（26188 起）",
    "catch_draw.no": "前瞻实验：对手抓不住组（洞不在热门或翻车面标弱）热门没赢的场：开平 / 场"
                     "（带市场条件预期 平 /（平＋冷）；26188 起）",
    "catch_draw.yes": "前瞻实验对照：另一组热门没赢的场：开平 / 场（带市场条件预期；26188 起）",
    "catch_draw.gap": "前瞻实验：热门没赢、洞位与翻车面标签都缺的场：缺 / 场（26188 起）",
    **{c: dissent.COUNTER_NOTES[c] for c in dissent.COUNTERS},
    **{c: dissent_b.COUNTER_NOTES[c] for c in dissent_b.COUNTERS},
    **{c: collapse_team.COUNTER_NOTES[c] for c in collapse_team.COUNTERS},
    **{c: win_path.COUNTER_NOTES[c] for c in win_path.COUNTERS},
    **{c: two_paths_watch.COUNTER_NOTES[c] for c in two_paths_watch.COUNTERS},
    **{c: d0_hits_watch.COUNTER_NOTES[c] for c in d0_hits_watch.COUNTERS},
    **system_final.COUNTER_NOTES,
    **recommended.COUNTER_NOTES,
    **story_price.COUNTER_NOTES,
    **fav_miss.COUNTER_NOTES,
    **case_lean.COUNTER_NOTES,
    **{c: double_basis.COUNTER_NOTES[c] for c in double_basis.COUNTERS},
    **{c: match_shape.COUNTER_NOTES[c] for c in match_shape.COUNTERS},
    "shape.final_sfc": "终审胜负彩定稿 14/14（中的期 / 期；26187 起）",
    "shape.final_rj": "终审任九定稿（1–2 张）：中的张 / 张（26187 起）",
    **{f"undiscussed.{fam}.{kind}":
       f"实购票对{base}改过的格：{zh} / 改过的格（26186 起；只记数）"
       for fam, base in (("draft", "停售前最后一版初稿"),
                         ("talk", "登记时标的讨论版（未讨论的格）"))
       for kind, zh in (("wrong", "改错"), ("right", "改对"), ("neutral", "无影响"))},
    "c_excluded_open": "C 档排除面开出 / 格",
    "unlicensed_single_open": "不许可单开出 / 条",
    "licensed_dan_open": "许可胆开出 / 条（手记，记到 26184；26185 起由 licence.single 机械记）",
    "edge_licence_single": "边线许可单开出 / 条",
    "upset_weak_flip": "翻车面标弱的场：翻了 / 场",
    "upset_real_face_right": "标真实的翻车面：面写对 / 场",
    "upset_shape.all": "翻车场（市场模态没开）：开平 / 场，其余开负"
                       "（26161 起机器记，之前手记迁入）",
    "upset_shape.weak": "翻车面标弱的翻车场：开平 / 场，其余开负",
    "upset_shape.real": "翻车面标真实的翻车场：开平 / 场，其余开负",
    "d1_flag_direction": "§1d |差|≥10pp 的格：方向对 / 格",
    "e1_coin": "§1e 硬币与分家格：死门对 / 格（其余为研究对）",
    "e1_fail_cell": "§1e 锚方 fail 格：热门开出 / 场",
    "research_full_min_face": "研究包场：最小面开出 / 场",
    "fulham_type": "富勒姆型（三判据全中）：钱押的面开出 / 场",
    "sale_day_move": "售日位移 ≥2pp：方向对 / 条",
    "sale_day_recheck": "售日复核：方向写反 / 条",
    "draw_rank_top7": "§1g 平局排序前 7 位：开平 / 7",
    "draw_read_top2": "§1g 平局判读前两档（最像平、有明确平局理由）：开平 / 场（2026-12-14 起）",
    "overpriced_fav_open": "研究读高估或锚方 fail 的场：热门开出 / 场",
    "white_line_warn": "白防线以上带预警的场：热门开出 / 场",
    "c_fail_pack": "包放 C 档锚方 fail 格：活 / 次",
    "contra_modal_ticket": "逆模态单 ≥2 条的票：中 / 张",
    "reresearch_rewrite": "售日重研改写：新增错 / 改写格",
    "no_bridge_issue": "未走桥实票期（hits＝本期是否）/ 有实票的期",
    "bridge_change": "桥后改动：改了的格活 / 改了的格",
    "v2_halves": "V2 两半：共享裸单全开 / 共享裸单",
    "factcheck_counter": "事实反证：事后看反证成立 / 反证场",
    "rotation_worry": "「欧战前轮换」的 ④ 担心：真轮换 / 场",
    "tickets.shared_excluded_open": "同期 ≥2 张实票在同一场一起排掉、市场 ≥30% 的面：开出 / 场",
    "tickets.d_in_nine": "D 档场放进实购任九九场：票盖住赛果 / 放进次数（票×场）",
    **{f"watch.{t}.{v}": f"观察项「{t}」结案{vz}：开项后第一场热门打出 / 结案数（2026-12-15 起，"
                         "`decision-profile-postmatch` 写）"
       for t in WATCH_TYPE_NAMES
       for v, vz in (("held", "成立"), ("not_held", "不成立"), ("insufficient", "数据不足"))},
    "other": "本期其余计数原文（只存文字）",
}


def record(issue: str, counter: str, *, hits: int | None = None, total: int | None = None,
           note: str = "", source: str = "", expected: float | None = None,
           variance: float | None = None) -> dict:
    if counter not in COUNTERS:
        raise ValueError(f"没有这个计数项：{counter}（词表在 issue_tallies.COUNTERS，"
                         "新增计数项先改词表）")
    if (hits is None) != (total is None):
        raise ValueError("hits 与 total 要成对给，或都不给（只存文字）")
    out = {"issue": str(issue), "counter": counter, "hits": hits, "total": total,
           "note": note, "source": source}
    if expected is not None:          # 市场预期命中（同一批场按去水价求和）；没有的计数项不带这个键
        out["expected"] = round(float(expected), 4)
    if variance is not None:          # 各场 p(1−p) 之和（F23/F24 结账算区间用；2026-12-19）
        out["variance"] = round(float(variance), 4)
    return out


def _order(row: dict) -> tuple:
    return (row["issue"] != BASELINE, row["issue"], row["counter"])


def load(path: Path = LEDGER) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    return sorted(rows, key=_order)


def _write(path: Path, rows: list[dict]) -> None:
    write_text_atomic(path, "".join(json.dumps(r, ensure_ascii=False) + "\n"
                                    for r in sorted(rows, key=_order)))


def upsert(path: Path, *records: dict) -> None:
    """同一期同一计数项只留最新一条。"""
    path = Path(path)
    with locked(path):
        rows = {(r["issue"], r["counter"]): r for r in load(path)}
        for rec in records:
            rows[(rec["issue"], rec["counter"])] = rec
        _write(path, list(rows.values()))


MECHANICAL_PREFIXES = ("shape.", "licence.", "licence5.", "cond.", "tickets.", "veto.", "gates2.",
                       "draw.", "view.", "fatigue2.", "flip_form.", "final.", "flip_rule.",
                       "hole_fav.", "catch_draw.", "undiscussed.", dissent.PREFIX,
                       dissent_b.PREFIX, collapse_team.PREFIX, win_path.PREFIX,
                       two_paths_watch.PREFIX, d0_hits_watch.PREFIX, system_final.PREFIX,
                       story_price.PREFIX, recommended.PREFIX, fav_miss.PREFIX,
                       case_lean.PREFIX,
                       *dict.fromkeys(f"{k.split('.')[0]}." for k in (*double_basis.COUNTERS,
                                                                      *match_shape.COUNTERS)))
AUTO_KEYS = ("draw_rank_top7", "draw_read_top2", "upset_shape.all", "upset_shape.weak",
             "upset_shape.real")
"""机械算、但也可能手记过的计数项：`source` 以 AUTO_SOURCE 开头的是机械记录，重算时替换；
手记的保留。"""
AUTO_SOURCE = "auto："
READ_AT_N = {"upset_shape.": 40, "flip_form.": flip_form.READ_AT_CELLS,
             **{hole_catch.PREFIX[k]: n for k, n in hole_catch.READ_AT.items()},
             dissent.PREFIX: dissent.READ_AT, dissent_b.PREFIX: dissent_b.READ_AT,
             collapse_team.PREFIX: collapse_team.READ_AT, win_path.PREFIX: win_path.READ_AT,
             two_paths_watch.PREFIX: two_paths_watch.READ_AT,
             d0_hits_watch.PREFIX: d0_hits_watch.READ_AT,
             story_price.PREFIX: story_price.READ_AT, fav_miss.PREFIX: fav_miss.READ_AT,
             case_lean.PREFIX: case_lean.READ_AT}
"""按累计场数而不是期数读的计数项（键前缀 → 场数门槛，照各自原文）：翻车形状「n=40 前只记不用」；
按翻车形式盖「攒满 100 个两法不同格」（Jun 2026-12-18）；两条前瞻实验按主组场数
（`hole_catch.READ_AT`）。"""
READ_GATE_BY = {"flip_form.": "flip_form.cover",
                **{hole_catch.PREFIX[k]: v for k, v in hole_catch.MAIN.items()},
                dissent.PREFIX: dissent.MAIN, dissent_b.PREFIX: dissent_b.MAIN,
                collapse_team.PREFIX: collapse_team.MAIN, win_path.PREFIX: win_path.MAIN,
                two_paths_watch.PREFIX: two_paths_watch.MAIN,
                d0_hits_watch.PREFIX: d0_hits_watch.MAIN,
                story_price.PREFIX: story_price.MAIN, fav_miss.PREFIX: fav_miss.MAIN,
                case_lean.PREFIX: case_lean.MAIN}
GATE_COUNT = {fav_miss.PREFIX: fav_miss.gate_count}
"""门槛不只看合计的计数族（键前缀 → 从整本账算进度的函数；没满时最多报到门槛减 1）。"""
"""门槛按哪一项的累计格数算（键前缀 → 计数项）：flip_form 三项都看两法不同格；前瞻实验看主组。
没列的按自己。"""
GATE_UNIT = {"flip_form.": "个两法不同格",
             **{hole_catch.PREFIX[k]: reg["unit"] for k, reg in hole_catch.REGISTRATION.items()},
             dissent.PREFIX: dissent.REGISTRATION["unit"],
             dissent_b.PREFIX: dissent_b.REGISTRATION["unit"],
             collapse_team.PREFIX: collapse_team.REGISTRATION["unit"], win_path.PREFIX: "场",
             two_paths_watch.PREFIX: "场", d0_hits_watch.PREFIX: "期",
             story_price.PREFIX: "场", fav_miss.PREFIX: "场",
             case_lean.PREFIX: "场"}
"""进度行里门槛的单位（键前缀 → 文字）。"""
BLIND_PREFIXES = ("flip_form.", *hole_catch.PREFIX.values(), dissent.PREFIX, dissent_b.PREFIX,
                  collapse_team.PREFIX, win_path.PREFIX, two_paths_watch.PREFIX,
                  d0_hits_watch.PREFIX, story_price.PREFIX, fav_miss.PREFIX, case_lean.PREFIX)
"""到门槛前只显示进度、不出胜负的计数项（`render` 与 `retro loop`；账里照记）。"""
SEALED = {"shape.d0": (d0_hits_watch.FROM, d0_hits_watch.MAIN),
          recommended.RJ: (recommended.FROM, d0_hits_watch.MAIN),
          **{c: (system_final.FROM, two_paths_watch.MAIN) for c in system_final.SEALED}}
"""从某一期起跟着一条前瞻实验一起遮的旧计数项 → (起点, 看哪一项的门槛)。起点以前的照常显示
（Jun 2026-12-30「遮住累计，逐期表照常给」：初稿 9/9 常和 D0 是同一张票；`vsjun` 带按价的两项
和 F33 几乎是同一批格）；推荐位的任九高命中形同理，和 F34 的按价票常是同一张。"""
SEALED_BY = {d0_hits_watch.MAIN: (d0_hits_watch.EXP_ID, f"{d0_hits_watch.READ_AT} 期"),
             two_paths_watch.MAIN: (two_paths_watch.EXP_ID, f"{two_paths_watch.READ_AT} 场")}
NET_PREFIXES = (system_final.PREFIX, *story_price.MOVES, fav_miss.JUDGED, case_lean.CLOSE)
"""hits 是两边之差或点数之和（可为负、可有小数）的计数项：累计各写各的读法，不当命中率读。"""


def sealed(row: dict, gate_rows: list[dict]) -> bool:
    """这一行现在要不要遮（`SEALED`）：起点以后的期，且那条实验还没满门槛。"""
    rule = SEALED.get(row["counter"])
    if rule is None or not row["issue"].isdigit() or int(row["issue"]) < rule[0]:
        return False
    return blinded(rule[1], gate_rows) is not None


def read_at_n(counter: str) -> int | None:
    return next((n for prefix, n in READ_AT_N.items() if counter.startswith(prefix)), None)


def gate_progress(counter: str, rows: list[dict]) -> tuple[int, int] | None:
    """→ (门槛那一项的累计格数, 门槛)；不按场数定门槛的计数项 → None。累计口径同 `summary`。"""
    n = read_at_n(counter)
    if n is None:
        return None
    prefix = next(p for p in READ_AT_N if counter.startswith(p))
    if prefix in GATE_COUNT:
        return GATE_COUNT[prefix](rows), n
    key = READ_GATE_BY.get(prefix, counter)
    got = summary([r for r in rows if r["counter"] == key]).get(key) or {}
    return int(got.get("total") or 0), n


def blinded(counter: str, rows: list[dict]) -> tuple[int, int] | None:
    """还在门槛前、要遮住胜负的计数项 → (进度, 门槛)；否则 None。"""
    if not counter.startswith(BLIND_PREFIXES):
        return None
    got = gate_progress(counter, rows)
    return got if got and got[0] < got[1] else None


def replace_mechanical(path: Path, issue: str, records: list[dict], *,
                       prefixes: tuple[str, ...] = MECHANICAL_PREFIXES) -> None:
    """重算一期：先清掉这一期全部机械计数项（`mechanical` 出的那几族），再写新的。
    只 upsert 的话，定义改了以后不再出现的格会留着旧记录（2026-11-23：底部格读成 8/13）。
    清与写是同一次原子写（此前分两次写，中途被打断会丢掉这一期的机械计数）。
    `prefixes` 收窄到某几族时只清、只写那几族（回填用，如 `("view.",)`）；`RETIRED_KEYS` 从不清。"""
    path = Path(path)
    full = tuple(prefixes) == MECHANICAL_PREFIXES        # 整期重算：连同 AUTO_KEYS 一起
    records = [r for r in records if full or r["counter"].startswith(prefixes)]

    def cleared(r: dict) -> bool:
        if r["issue"] != str(issue) or r["counter"] in RETIRED_KEYS:
            return False
        if r["counter"] in AUTO_KEYS:              # 只清机械记的；手记的留着
            return ((full or r["counter"].startswith(prefixes))
                    and str(r.get("source") or "").startswith(AUTO_SOURCE))
        return r["counter"].startswith(prefixes)

    with locked(path):
        rows = {(r["issue"], r["counter"]): r for r in load(path) if not cleared(r)}
        for rec in records:
            if rec["counter"] in AUTO_KEYS and (rec["issue"], rec["counter"]) in rows:
                continue                              # 手记过的期以手记为准
            rows[(rec["issue"], rec["counter"])] = rec
        _write(path, list(rows.values()))


def summary(rows: list[dict]) -> dict[str, dict]:
    """每个计数项：累计 hits/total、计入的期数（不含迁移来的基线）、只有文字的记录数。

    基线行（`≤26161`）带数的计数项，期号不晚于基线末期的逐期行已经在基线里，只留作明细
    （`in_baseline`），不进累计——2026-11-23 回跑 `tally auto` 给 26152–26161 补了逐期的并排形行，
    `shape.d0` 因此读成 10/30（应为 6/20）。"""
    has_baseline = {r["counter"] for r in rows if r["issue"] == BASELINE and r["hits"] is not None}
    out: dict[str, dict] = {}
    for r in rows:
        s = out.setdefault(r["counter"], {"hits": 0, "total": 0, "issues": 0, "text_only": 0,
                                          "rows": [], "in_baseline": [], "expected": None})
        s["rows"].append(r)
        if r["hits"] is None:
            s["text_only"] += 1
            continue
        if r["counter"] in has_baseline and r["issue"] != BASELINE and r["issue"] <= BASELINE_END:
            s["in_baseline"].append(r)
            continue
        s["hits"] += r["hits"]
        s["total"] += r["total"]
        s["issues"] += r["issue"] != BASELINE
        if isinstance(r.get("expected"), (int, float)):
            s["expected"] = (s["expected"] or 0) + r["expected"]
        else:
            s["expected_gaps"] = s.get("expected_gaps", 0) + 1
    return out


def _alive(faces: dict, results: list[str]) -> tuple[int, list[str]]:
    dead = [f"{no}·{face}" for no, face in sorted(faces.items(), key=lambda kv: int(kv[0]))
            if results[int(no) - 1] != VOID and results[int(no) - 1] not in str(face)]
    return len(faces) - len(dead), dead


def _shape(issue: str, counter: str, faces: dict, results: list[str], source: str) -> dict:
    alive, dead = _alive(faces, results)
    hit = alive == len(faces)
    note = f"{alive}/{len(faces)}" + ("" if hit else "，死 " + "、".join(
        f"{d} 开 {results[int(d.split('·')[0]) - 1]}" for d in dead))
    return record(issue, counter, hits=int(hit), total=1, note=note, source=source)


def two_gates(leg: dict | None, fav: str) -> bool | None:
    """Jun 的「两道门」：研究的洞在热门一方 × 弱方能进球（`q3a_opponent_scores=true`）。
    `fav` 是 legs-base fair 的键（home/away）；字段缺 → None（不进账）。"""
    hole = (leg or {}).get("_hole") or {}
    q3a = ((leg or {}).get("license_questions") or {}).get("q3a_opponent_scores")
    if fav not in ("home", "away") or not hole.get("side") or not isinstance(q3a, bool):
        return None
    return hole.get("side") == fav and q3a


def mechanical(zucai_dir: Path, issue: str) -> list[dict]:
    """能机械重算的两类：并排形 9/9（初稿、丢光 C、白防线取自 `<期>-draft.json`，主形取自
    `<期>-packet.json`）、B/b 档条件分档（新包 k/5、旧包 k/6）、条件逐条的 ✓ 组 / ✗ 组与底部
    警告格的热门开出。官方开奖串没出 → []。"""
    zdir = Path(zucai_dir)
    draw = (read_json(zdir / "official-results.json", {}) or {}).get(str(issue))
    results = str(draw or "").split()
    if len(results) != 14:
        return []
    out: list[dict] = []
    draft = read_json(zdir / f"{issue}-draft.json", {}) or {}
    by_label = {c.get("label"): c for c in draft.get("candidates") or []
                if c.get("channel") == "renjiu" and isinstance(c.get("faces"), dict)}
    for counter, label in _DRAFT_SHAPES.items():
        if label in by_label:
            out.append(_shape(issue, counter, by_label[label]["faces"], results,
                              f"{issue}-draft.json「{label}」"))
    packet = read_json(zdir / f"{issue}-packet.json", {}) or {}
    main = (packet.get("main_shape") or {}).get("faces")
    if isinstance(main, dict) and main:
        out.append(_shape(issue, "shape.main", main, results, f"{issue}-packet.json main_shape"))
    pick = (packet.get("pick") or {}).get("faces") if isinstance(packet.get("pick"), dict) else None
    if isinstance(pick, dict) and pick:
        out.append(_shape(issue, "shape.pick", pick, results, f"{issue}-packet.json pick"))
    legs = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
    out += draw_tallies(issue, packet, legs, results)
    out += [record(issue, **rec) for rec in upset_shape.tallies(
        issue, packet, legs, results,
        source=f"{AUTO_SOURCE}{issue}-packet.json flip＋legs-base fair＋官方开奖")]
    out += view_tallies(issue, zdir, packet, results)
    out += [record(issue, **rec) for rec in flip_form.tallies(
        issue, packet, legs, results,
        source=f"{AUTO_SOURCE}{issue}-packet.json default＋flip＋legs-base fair＋官方开奖")]
    out += [record(issue, **rec) for rec in hole_catch.tallies(
        issue, packet, legs, results,
        source=f"{AUTO_SOURCE}{issue}-packet.json hole＋flip＋market＋legs-base fair＋官方开奖",
        sale_deadline=(read_json(zdir / f"{issue}-issue.json", {}) or {}).get("sale_deadline"))]
    # F25 停在 26188（Jun 2026-12-21），26189 起记 F25b；两条都只认停售前落盘的包与终审
    sale_deadline = (read_json(zdir / f"{issue}-issue.json", {}) or {}).get("sale_deadline")
    dissent_src = (f"{AUTO_SOURCE}{issue}-packet.json final.conflicts＋rulings＋market"
                   "＋legs-base fair＋官方开奖")
    if str(issue).isdigit() and int(issue) <= dissent_b.F25_LAST:
        out += [record(issue, **rec) for rec in dissent.tallies(
            issue, packet, legs, results, source=dissent_src, sale_deadline=sale_deadline)]
    out += [record(issue, **rec) for rec in dissent_b.tallies(
        issue, packet, legs, results,
        source=dissent_src.replace("final.conflicts", "final.conflicts（adv_face）"),
        sale_deadline=sale_deadline)]
    # F26 被说崩塌的队（Jun 2026-12-21）：终审 t4.collapse_teams，只认停售前落盘的包与终审
    out += [record(issue, **rec) for rec in collapse_team.tallies(
        issue, packet, legs, results,
        source=(f"{AUTO_SOURCE}{issue}-packet.json final.t4（collapse_teams）"
                "＋market＋legs-base fair＋官方开奖"),
        sale_deadline=sale_deadline)]
    # F31 弱方赢球路径（Jun 2026-12-29）：终审 t1.win_path，只认停售前落盘的包与终审
    out += [record(issue, **rec) for rec in win_path.tallies(
        issue, packet, legs, results,
        source=(f"{AUTO_SOURCE}{issue}-packet.json final.t1（win_path）"
                "＋market＋legs-base fair＋官方开奖"),
        sale_deadline=sale_deadline)]
    # F33 两条路写法不同的场（Jun 2026-12-30）：旁车 two_paths，只认停售前落盘的包、终审与 two_paths
    out += [record(issue, **rec) for rec in two_paths_watch.tallies(
        issue, packet, packet.get("two_paths"), results,
        source=f"{AUTO_SOURCE}{issue}-packet.json two_paths（含冻住的 fair）＋final＋官方开奖",
        sale_deadline=sale_deadline)]
    # F34 初稿 D0 中的次数对按价该中（Jun 2026-12-30）：只读只写一次的 D0 文件，没有就记缺
    out += [record(issue, **rec) for rec in d0_hits_watch.tallies(
        issue, draft_d0.d0_doc(zdir, issue), packet.get("two_paths"), results,
        source=f"{AUTO_SOURCE}{issue}-draft-d0.json 初稿＋legs.belief＋官方开奖",
        sale_deadline=sale_deadline)]
    # 系统对 Jun 同格配对账（2026-12-30，27001 起；只记分，不是 RSI 实验）
    if system_final.required(issue):
        out += [record(issue, **rec) for rec in system_final.tallies(
            issue, system_final.load(zdir, issue), system_final.jun_slips(zdir.parent, issue),
            results, source=(f"{AUTO_SOURCE}{issue}-system-final.json（含冻住的 fair 与按价形）"
                             "＋betslips 实购＋官方开奖"))]
    # 推荐位两种票（Jun 2026-12-31，27001 起；只记分，不是 RSI 实验）
    out += [record(issue, **rec) for rec in recommended.tallies(
        issue, packet.get(recommended.FIELD), results,
        source=f"{AUTO_SOURCE}{issue}-packet.json recommended＋官方开奖",
        sale_deadline=sale_deadline)]
    # F37 故事响、价不跟（Jun 2026-12-30）：终审 t4.story_against，价用 system-final 冻住的
    out += [record(issue, **rec) for rec in story_price.tallies(
        issue, packet, system_final.load(zdir, issue),
        read_json(zdir / f"{issue}-closing-odds.json", {}) or {}, results,
        source=(f"{AUTO_SOURCE}{issue}-packet.json final.t4（story_against）＋system-final 冻住的价"
                "＋closing-odds＋官方开奖"),
        sale_deadline=sale_deadline)]
    # F38 热门不胜三档（Jun 2026-12-31）：终审 t1.fav_miss，价用 system-final 冻住的
    out += [record(issue, **rec) for rec in fav_miss.tallies(
        issue, packet, system_final.load(zdir, issue),
        read_json(zdir / f"{issue}-jackpot-watch.json", None), results,
        source=(f"{AUTO_SOURCE}{issue}-packet.json final.t1（fav_miss）＋system-final 冻住的价"
                "＋jackpot-watch＋官方开奖"),
        sale_deadline=sale_deadline)]
    # F39 相似案例卡每场指一面（Jun 2027-01-02）：只读 case-cards/<期>/ 封存的卡与冻住的价
    out += [record(issue, **rec) for rec in case_lean.tallies(
        zdir.parent, issue, read_json(zdir / f"{issue}-closing-odds.json", {}) or {}, results,
        source=f"{AUTO_SOURCE}case-cards/{issue} 封存的卡＋closing-odds＋官方开奖",
        sale_deadline=sale_deadline)]
    from nutmeg.decision import final_review

    out += [record(issue, **rec) for rec in final_review.tallies(
        issue, packet, legs, results,
        source=f"{AUTO_SOURCE}{issue}-packet.json final＋rows＋legs-base＋situ＋官方开奖",
        zucai_dir=zdir)]
    # 双选排掉的面与收单顺序（Jun 2026-12-22，26189 起；机械计数，不是 RSI 实验）
    out += [record(issue, **rec) for rec in double_basis.tallies(
        issue, packet, legs, results,
        source=(f"{AUTO_SOURCE}{issue}-packet.json final.doubles＋cut_order"
                "＋legs-base fair＋官方开奖"))]
    # 象限被当依据的格（Jun 2026-12-22，26189 起；机械计数，不是 RSI 实验）
    out += [record(issue, **rec) for rec in match_shape.tallies(
        issue, packet, legs, results,
        source=f"{AUTO_SOURCE}{issue}-packet.json final.shape_basis＋legs-base fair＋官方开奖")]
    cells: dict[str, list[tuple[str, bool]]] = {}
    c_draw_p: list[float] = []
    for row in packet.get("rows") or []:
        no, k, tier = str(row.get("no")), row.get("k"), row.get("tier")
        leg = legs.get(no) if isinstance(legs, dict) else None
        fair = (leg or {}).get("fair") or (leg or {}).get("prior")
        if tier not in ("B", "b", "C") or k is None or not fair:
            continue
        opened = results[int(no) - 1]
        if opened == VOID:
            continue
        fav = max(fair, key=fair.get)
        cell = (no, opened == _FACE.get(fav, fav))
        marks = row_marks(row)
        letter = "c" if tier == "C" else "b"
        for i in range(1, LICENCE_CONDITIONS + 1):
            if str(i) in marks:
                group = "pass" if marks[str(i)] == "✓" else "fail"
                cells.setdefault(f"cond.{letter}{i}.{group}", []).append(cell)
        if tier == "C":
            cells.setdefault("draw.c", []).append((no, opened == "1"))
            c_draw_p.append(float(fair.get("draw") or 0))
            continue
        lic = licence(row, leg, rule="veto")
        real = [v for v in lic["vetoes"] if not v.startswith(("条件缺", "研究缺"))]
        if real or not lic["vetoes"]:
            cells.setdefault("veto.any" if real else "veto.none", []).append(cell)
        gates = two_gates(leg, fav)
        if gates is not None:
            cells.setdefault("gates2.yes" if gates else "gates2.no", []).append(cell)
        tier_key = f"licence5.k{k}" if row.get("n") == 5 else f"licence.k{k}"
        if tier_key in COUNTERS:      # k 写坏的行不进分档账，也不带掉整期的重算
            cells.setdefault(tier_key, []).append(cell)
        if (passed := passed_of_five(row)) is not None:
            cells.setdefault("licence.bottom" if passed == 0 else "licence.rest", []).append(cell)
    for counter, got in sorted(cells.items()):
        note = "、".join(f"{no}{'✓' if ok else '✗'}" for no, ok in got)
        if counter == "draw.c":
            note += f"；市场平局 P 合计 {sum(c_draw_p):.2f}"
        out.append(record(issue, counter, hits=sum(ok for _, ok in got), total=len(got),
                          note=note, source=f"{issue}-packet.json rows＋legs-base＋官方开奖"))
    out += fatigue_tallies(zdir.parent, issue, packet, legs, results)
    out += licence_single_tallies(issue, packet, legs, results)
    out += [record(issue, **rec) for rec in undiscussed.tallies(zdir.parent, issue, results)]
    return out + ticket_tallies(zdir.parent, issue, results, packet, legs)


def fatigue_tallies(data_dir: Path, issue: str, packet: dict, legs: dict,
                    results: list[str]) -> list[dict]:
    """翻车两步的独立一族（2026-12-15）：≥57% 热门按两步读数分组记热门开出，备注带市场预期。
    `FATIGUE_FROM` 以前的期不记；研究 / 台账读不了的场按 unknown 不进账。"""
    from nutmeg.decision import fatigue_upset as fu
    from nutmeg.decision.packet_merged import fav_face, price_of, raw_tier

    if not str(issue).isdigit() or int(issue) < fu.FATIGUE_FROM:
        return []
    rows = [r for r in packet.get("rows") or [] if isinstance(r, dict) and r.get("no")]
    nos = [str(r["no"]) for r in rows]
    try:
        load_rows, studies = fu.load_inputs(data_dir, str(issue), nos)
    except (OSError, ValueError):
        return []
    cells: dict[str, list[tuple[str, bool, float]]] = {}
    for row in rows:
        no = str(row["no"])
        leg = legs.get(no) if isinstance(legs, dict) else None
        price = price_of(leg, None)
        fav = fav_face(price)
        opened = results[int(no) - 1] if no.isdigit() and int(no) <= len(results) else VOID
        if fav is None or raw_tier(price) not in ("A", "B", "b") or opened == VOID:
            continue
        got = fu.two_step(row, leg, load_row=load_rows.get(no), research=studies.get(no), fav=fav)
        cell = (no, opened == fav, max(price) / 100)
        if got["state"] in ("yes", "partial", "no"):
            cells.setdefault(f"fatigue2.{got['state']}", []).append(cell)
        if got["state"] == "yes" and got["exploit"]["level"] == "高":
            cells.setdefault("fatigue2.hh", []).append(cell)
    return [record(issue, counter, hits=sum(ok for _, ok, _ in got), total=len(got),
                   note="、".join(f"{no}{'✓' if ok else '✗'}" for no, ok, _ in got)
                   + f"；市场预期 {sum(p for _, _, p in got):.2f}",
                   expected=sum(p for _, _, p in got),
                   source=f"{issue}-packet.json rows＋legs-base＋台账＋研究原件＋官方开奖")
            for counter, got in sorted(cells.items())]


LICENCE_SINGLE_FROM = 26185
"""许可单三项从这一期起记（2026-12-15 Jun「从 26185 起单独计数」）；更早的期不回填。"""


def _flip_face(row: dict) -> str | None:
    """研究写的翻车面（「弱方·标签·价态 → 1(18)」取第一个箭头后的面）：旁车 `flip`，没有读
    `c1.path`；都读不到 → None（记缺，不猜）。"""
    from nutmeg.decision.draw_read import _FLIP_FACE

    c1 = row.get("c1") if isinstance(row.get("c1"), dict) else {}
    for text in (row.get("flip"), c1.get("path")):
        if hit := _FLIP_FACE.search(str(text or "")):
            return hit.group(1)
    return None


def licence_single_tallies(issue: str, packet: dict, legs: dict,
                           results: list[str]) -> list[dict]:
    """许可单三项（2026-12-15）：当期许可口径读成可单（`licence_of`，B/b 档 26185 起看否决项、A 档
    按条数）且默认面是单的场；价取 legs-base `fair`（缺则 `prior`），作废场与没有价的场不计。
    `licence.single` 单面开出（与手记 `licensed_dan_open` 同口径；单面不是市场热门的在备注标
    「非热门」）、`licence.single_draw` 开平、`licence.single_draw_flip1` 其中研究翻车面写平的开平，
    都带市场预期（单面 / 平局概率之和）。翻车面读不到的场写进备注，
    一条翻车面是平的都没有、又有读不到的 → 只有文字的记录。`LICENCE_SINGLE_FROM` 以前 → []。"""
    from nutmeg.decision.packet_doc import licence_of

    if not str(issue).isdigit() or int(issue) < LICENCE_SINGLE_FROM:
        return []
    legs = legs if isinstance(legs, dict) else {}
    cells: list[tuple[str, str, str, dict, str | None]] = []
    for row in packet.get("rows") or []:
        if not isinstance(row, dict) or not str(row.get("no", "")).strip().isdigit():
            continue
        no = str(int(str(row["no"]).strip()))
        default = str(row.get("default") or "")
        leg = legs.get(no) or legs.get(str(row["no"]))
        fair = (leg or {}).get("fair") or (leg or {}).get("prior")
        if len(default) != 1 or default not in "310" or not fair or int(no) > len(results):
            continue
        if results[int(no) - 1] == VOID or not licence_of(row, leg, issue=issue)["licensed"]:
            continue
        cells.append((no, default, _FACE.get(max(fair, key=fair.get)), fair, _flip_face(row)))
    if not cells:
        return []
    source = f"{AUTO_SOURCE}{issue}-packet.json rows（许可＋默认面＋flip）＋legs-base＋官方开奖"

    def opened(no):
        return results[int(no) - 1]

    def tag(no, default):
        return f"{no}单{default} 开{opened(no)}"

    face_exp = sum(float(f[_KEY_OF[d]]) for _, d, _, f, _ in cells)
    draw_exp = sum(float(f.get("draw") or 0) for *_, f, _ in cells)
    out = [
        record(issue, "licence.single", hits=sum(opened(no) == d for no, d, *_ in cells),
               total=len(cells), expected=face_exp, source=source,
               note="、".join(f"{tag(no, d)}{'✓' if opened(no) == d else '✗'}"
                             + ("（非热门）" if d != fav else "")
                             for no, d, fav, _, _ in cells) + f"；市场预期 {face_exp:.2f}"),
        record(issue, "licence.single_draw", hits=sum(opened(no) == "1" for no, *_ in cells),
               total=len(cells), expected=draw_exp, source=source,
               note="、".join(f"{tag(no, d)}{'·平' if opened(no) == '1' else ''}"
                             for no, d, *_ in cells) + f"；市场平局预期 {draw_exp:.2f}"),
    ]
    flip1 = [c for c in cells if c[4] == "1"]
    missing = [no for no, *_, flip in cells if flip is None]
    gap = f"；翻车面读不到 {'、'.join(missing)}" if missing else ""
    if flip1:
        exp = sum(float(f.get("draw") or 0) for *_, f, _ in flip1)
        out.append(record(issue, "licence.single_draw_flip1",
                          hits=sum(opened(no) == "1" for no, *_ in flip1), total=len(flip1),
                          expected=exp, source=source,
                          note="、".join(f"{tag(no, d)}{'·平' if opened(no) == '1' else ''}"
                                        for no, d, *_ in flip1)
                          + f"；市场平局预期 {exp:.2f}{gap}"))
    elif missing:
        out.append(record(issue, "licence.single_draw_flip1", source=source,
                          note=f"没有翻车面写平的许可单{gap}（缺，不猜）"))
    return out


def view_tallies(issue: str, zucai_dir: Path, packet: dict, results: list[str]) -> list[dict]:
    """14 场看法稿的四项（2026-12-14）：面取 `<期>-draft.json` 的研究处方，市场预期按同一文件每场的
    legs-base 去水价求和，倾向面取旁车 `full_lean`。作废场不计。没有处方 → []。
    - `view.single` / `view.double`：开中（盖住）/ 场，`expected`＝盖住面的市场概率之和；
    - `view.full`：包的场 / 有效场；
    - `view.full_lean`：倾向面开中 / 写了倾向的包；一场都没写 → 只有文字的记录「倾向面缺」，
      不编。"""
    from nutmeg.decision import view_draft

    doc = view_draft.load(zucai_dir, issue)
    if doc is None:
        return []
    rows = {str(r.get("no")).strip(): r for r in packet.get("rows") or [] if isinstance(r, dict)}
    rows = {str(int(no)): r for no, r in rows.items() if no.isdigit()}
    source = f"{AUTO_SOURCE}{issue}-draft.json prescription＋官方开奖"
    groups: dict[str, list[tuple[str, str, str]]] = {"single": [], "double": [], "full": []}
    for no, face in doc["faces"].items():
        opened = results[int(no) - 1]
        if opened != VOID:
            groups[view_draft.kind(face)].append((no, face, opened))
    market = doc["market"]

    def exp_of(cells, face_of) -> float | None:
        if not cells or any(no not in market for no, *_ in cells):
            return None
        return sum(sum(market[no][c] for c in face_of(no, face)) for no, face, _ in cells)

    out = []
    for key, counter in (("single", "view.single"), ("double", "view.double")):
        cells = groups[key]
        if not cells:
            continue
        exp = exp_of(cells, lambda no, face: face)
        note = "、".join(f"{no}·{face} 开{o}{'✓' if o in face else '✗'}" for no, face, o in cells)
        note += f"；市场预期 {exp:.2f}" if exp is not None else "；市场预期缺"
        out.append(record(issue, counter, hits=sum(o in face for _, face, o in cells),
                          total=len(cells), note=note, source=source, expected=exp))
    fulls = groups["full"]
    valid = sum(len(v) for v in groups.values())
    out.append(record(issue, "view.full", hits=len(fulls), total=valid,
                      note=("包 " + "、".join(no for no, *_ in fulls)) if fulls else "无包",
                      source=source))
    if fulls:
        leaned = [(no, lean, o) for no, _, o in fulls if (lean := view_draft.lean_of(rows.get(no)))]
        missing = [no for no, *_ in fulls if not view_draft.lean_of(rows.get(no))]
        if leaned:
            exp = exp_of(leaned, lambda no, lean: lean)
            note = "、".join(f"{no} 倾{lean} 开{o}{'✓' if o == lean else '✗'}"
                            for no, lean, o in leaned)
            note += f"；市场预期 {exp:.2f}" if exp is not None else "；市场预期缺"
            note += f"；倾向缺 {'、'.join(missing)}" if missing else ""
            out.append(record(issue, "view.full_lean", hits=sum(o == lean for _, lean, o in leaned),
                              total=len(leaned), note=note, source=source, expected=exp))
        else:
            why = "旧期没写，不编" if not view_draft.required(issue) else "旁车没写"
            out.append(record(issue, "view.full_lean",
                              note=f"包 {'、'.join(missing)}：倾向面缺（{why}）", source=source))
    return out


_RANK = re.compile(r"第\s*(\d+)\s*/\s*\d+")


def draw_tallies(issue: str, packet: dict, legs: dict, results: list[str]) -> list[dict]:
    """平局的两项并排计数（2026-12-14）：
    - `draw_read_top2`：旁车 `draw_read` 落在前两档（最像平、有明确平局理由）的场开平几场；
      没有一行写 `draw_read` 不记。
    - `draw_rank_top7`：旧 §1g 排序前 7 位开平几场。名次取旁车 `draw_rank` 的「第 N/14」；有一行
      读不出就整期改按市场平局概率排（旁车 `market`，再退 legs-base `fair`）。只从 `FRONT_FROM`
      （26185）起机械记——更早的期是手记的，重跑 `tally auto` 不回填。
    作废场不计。"""
    from nutmeg.decision.draw_read import TOP2, market_rank
    from nutmeg.decision.draw_read import validate as valid_read
    from nutmeg.decision.packet_doc import FRONT_FROM
    from nutmeg.decision.packet_pick import market_p

    rows = [{**r, "no": str(int(r["no"]))} for r in packet.get("rows") or []
            if isinstance(r, dict) and str(r.get("no", "")).isdigit()]
    legs = legs if isinstance(legs, dict) else {}
    out = []

    def cells(nos):
        got = [(no, results[int(no) - 1] == "1") for no in nos if results[int(no) - 1] != VOID]
        return got, "、".join(f"{no}{'✓' if hit else '✗'}" for no, hit in got) or "无"

    reads = {r["no"]: r["draw_read"] for r in rows if valid_read(r.get("draw_read")) is None}
    if reads:
        top = sorted((no for no, v in reads.items() if v["tier"] in TOP2), key=int)
        got, note = cells(top)
        out.append(record(issue, "draw_read_top2", hits=sum(h for _, h in got), total=len(got),
                          note=f"前两档 {note}（定稿 {len(reads)}/{len(rows)} 场）",
                          source=f"{AUTO_SOURCE}{issue}-packet.json rows.draw_read＋官方开奖"))
    ranks = {r["no"]: int(m.group(1)) for r in rows
             if (m := _RANK.search(str(r.get("draw_rank") or "")))}
    basis = "旁车 draw_rank 名次"
    if len(ranks) != len(rows) or not rows:
        ranks = market_rank(rows, lambda r: market_p(r, legs.get(r["no"])))
        basis = "按市场平局概率排"
    if len(ranks) >= 7 and str(issue).isdigit() and int(issue) >= FRONT_FROM:
        top7 = sorted((no for no, k in ranks.items() if k <= 7), key=lambda no: ranks[no])
        got, note = cells(top7)
        out.append(record(issue, "draw_rank_top7", hits=sum(h for _, h in got), total=len(got),
                          note=f"前 7 位 {note}（{basis}）",
                          source=f"{AUTO_SOURCE}{issue}-packet.json＋官方开奖"))
    return out


def _tier_of_match(no: str, packet: dict, legs: dict) -> tuple[str | None, str]:
    """→ (档, 出处)。有机读包取包里的档（含边线按低一档）；没有就按 legs-base 的市场价
    （`prior`，缺则 `fair`）用档位线重算；都没有 → (None, 原因)。"""
    from nutmeg.decision.tier_edge import tier_of

    for row in packet.get("rows") or []:
        if str(row.get("no")) == no and row.get("tier"):
            return str(row["tier"]), "packet"
    leg = legs.get(no) if isinstance(legs, dict) else None
    price = (leg or {}).get("prior") or (leg or {}).get("fair")
    if price:
        return tier_of(max(price.values())), "legs-base"
    return None, "packet 与 legs-base 都没有这场"


def ticket_tallies(data_dir: Path, issue: str, results: list[str], packet: dict,
                   legs: dict) -> list[dict]:
    """实票的两项计数（26177 复盘提议 3，Jun 2026-12-08 选「加」），读登记簿的实购足彩票：

    - `tickets.shared_excluded_open`：同期 ≥2 张实票在同一场一起排掉、市场 ≥30% 的面（与预审
      「同场共排」承诺 P-5ca6bdc7、V2 共享排除面同一算术，fair＝登记时票上的 fair），一场一格，
      几对票排掉的面取并集；开出＝赛果落在这个并集里。本期实票不到两张不记。
    - `tickets.d_in_nine`：D 档场（有机读包取包里的档，没有按 legs-base 市场价用档位线重算）
      放进实购任九九场，每张票每场一格；盖住＝赛果在票面里。本期没有实购任九不记。
    作废场不计。缺数的格不猜：整项记成只有文字的 unknown，写明原因。"""
    from nutmeg.decision.betslip import ZUCAI_CHANNELS, load_slips
    from nutmeg.decision.betslip_diagnosis import shared_excluded_faces
    from nutmeg.decision.faces import FACE_OF
    from nutmeg.decision.slip_group import PACT_EXCLUDED_MIN

    slips = [s for s in load_slips(data_dir, issue=str(issue))
             if s.purchased and s.channel in ZUCAI_CHANNELS and s.faces]
    source = f"betslips 实购＋{issue}-packet/legs-base＋官方开奖"
    out: list[dict] = []
    if len(slips) >= 2:
        unpriced = sorted({no for s in slips for no in s.faces
                           if any(no in o.faces for o in slips if o is not s)
                           and not next((leg.fair for leg in s.legs if leg.key == no), None)},
                          key=int)
        merged: dict[str, set[str]] = {}
        fair: dict[str, dict] = {}
        for s in slips:
            for row in shared_excluded_faces(s, [o for o in slips if o is not s],
                                             PACT_EXCLUDED_MIN):
                merged.setdefault(row["key"], set()).update(row["face"])
                fair.setdefault(row["key"], next(leg.fair for leg in s.legs
                                                 if leg.key == row["key"]))
        if unpriced:
            out.append(record(issue, "tickets.shared_excluded_open", note=(
                f"unknown：场 {'、'.join(unpriced)} 的票上没有 fair，算不出排掉面的市场概率"),
                source=source))
        else:
            got = []
            for no in sorted(merged, key=int):
                if results[int(no) - 1] == VOID:
                    continue
                faces = "".join(c for c in "310" if c in merged[no])
                mass = sum(fair[no][FACE_OF[c]] for c in faces)
                got.append((no, faces, mass, results[int(no) - 1] in faces))
            note = "、".join(f"{no}排{f} {m * 100:.0f}% 开{results[int(no) - 1]}"
                            f"{'✓' if hit else '✗'}" for no, f, m, hit in got) or "无"
            if got:
                note += f"（按价期望开出 {sum(m for _, _, m, _ in got):.2f}）"
            out.append(record(issue, "tickets.shared_excluded_open",
                              hits=sum(hit for *_, hit in got), total=len(got),
                              note=f"{len(slips)} 张实票：{note}", source=source))
    renjiu = [s for s in slips if s.channel == "renjiu"]
    if renjiu:
        cells, missing = [], []
        for s in renjiu:
            for no, faces in sorted(s.faces.items(), key=lambda kv: int(kv[0])):
                tier, why = _tier_of_match(no, packet, legs)
                if tier is None:
                    missing.append(f"{s.slip_id}·{no}（{why}）")
                elif tier == "D" and results[int(no) - 1] != VOID:
                    cells.append((s.slip_id.removeprefix(f"{issue}-"), no, faces,
                                  results[int(no) - 1] in faces, why))
        if missing:
            out.append(record(issue, "tickets.d_in_nine",
                              note="unknown：档位读不到 " + "、".join(missing), source=source))
        else:
            basis = ("packet 档" if all(c[4] == "packet" for c in cells)
                     else "含按 legs-base 重算的档")
            note = "、".join(f"{t}·{no}({f}) 开{results[int(no) - 1]}{'✓' if hit else '✗'}"
                            for t, no, f, hit, _ in cells) or "无 D 档场"
            out.append(record(issue, "tickets.d_in_nine", hits=sum(c[3] for c in cells),
                              total=len(cells),
                              note=f"{len(renjiu)} 张实购任九：{note}"
                                   + (f"（{basis}）" if cells else ""), source=source))
    return out


def render(rows: list[dict], *, counter: str | None = None, issue: str | None = None,
           gate_rows: list[dict] | None = None) -> str:
    """累计一览。`BLIND_PREFIXES` 的计数项到门槛前只写进度 n/门槛与逐期格数，不写活几格与备注；
    门槛按 `gate_rows`（默认就是 `rows`，`tally auto` 传整本账）的累计格数算。"""
    picked = [r for r in rows if (counter is None or r["counter"] == counter)
              and (issue is None or r["issue"] == str(issue))]
    gate_rows = rows if gate_rows is None else gate_rows
    lines: list[str] = []
    held = [r for r in picked if sealed(r, gate_rows)]
    picked = [r for r in picked if not sealed(r, gate_rows)]
    for key in dict.fromkeys(r["counter"] for r in held):
        mine = [r for r in held if r["counter"] == key and r["total"] is not None]
        lines.append(f"{key}｜{COUNTERS.get(key, '?')}：{SEALED[key][0]} 起已记 {len(mine)} 期，"
                     f"不出{'盖中数' if key.startswith(NET_PREFIXES) else '中的次数'}"
                     "（跟 {} 一起遮，满 {}再看）".format(*SEALED_BY[SEALED[key][1]]))
        if counter is not None or issue is not None:
            lines += [f"  {r['issue']} {r['total']} 期" for r in mine]
    for key, s in summary(picked).items():
        if (hold := blinded(key, gate_rows)) is not None:
            got, n = hold
            unit = next((u for p, u in GATE_UNIT.items() if key.startswith(p)), "")
            lines.append(f"{key}｜{COUNTERS.get(key, '?')}：进度 {got}/{n} {unit}"
                         f"（本项 {s['total']} 格，{s['issues']} 期；满 {n} 前不出胜负）")
            if counter is not None or issue is not None:
                lines += [f"  {r['issue']} {r['total']} 格" for r in s["rows"]
                          if r["total"] is not None]
            continue
        head = f"{key}｜{COUNTERS.get(key, '?')}"
        if key.startswith(NET_PREFIXES):
            text = (story_price.moves_text if key in (*story_price.MOVES, case_lean.CLOSE)
                    else system_final.total_text)
            head += f"：{text(s['rows'])}"
        elif s["total"]:
            head += f"：累计 {s['hits']}/{s['total']}（{s['issues']} 期"
            head += "＋迁移基线）" if any(r["issue"] == BASELINE for r in s["rows"]) else "）"
        if (s["total"] and s["expected"] is not None and not s.get("expected_gaps")
                and not key.startswith(NET_PREFIXES)):
            head += (f"；命中 {s['hits'] / s['total'] * 100:.0f}%，市场预期 {s['expected']:.1f}"
                     f"（{s['expected'] / s['total'] * 100:.0f}%）")
        if s["text_only"]:
            head += f"；只有文字 {s['text_only']} 条"
        lines.append(head)
        if counter is not None or issue is not None:
            covered = {id(r) for r in s["in_baseline"]}
            for r in s["rows"]:
                num = "" if r["hits"] is None else f" {r['hits']}/{r['total']}"
                tail = "（已在基线内，不重复计）" if id(r) in covered else ""
                lines.append(f"  {r['issue']}{num}  {r['note']}{tail}")
    return "\n".join(lines) if lines else "没有记录"
