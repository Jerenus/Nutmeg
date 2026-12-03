"""新表试跑通道（结构字段重写第 1 阶段，2026-12-03 Jun 同意试跑）。

设计稿 `docs/superpowers/specs/2026-12-03-structure-fields-redefinition-design.md`。
现役深研的提示词一个字不改；试跑时在它后面接 `FIELDS_SUFFIX`，让同一次调用在原有 JSON 之外
多写两个顶层键：`fact_notes`（查到的事实条目）与 `fact_table`（按编码规则填的事实表）。
产物只落 `<data-dir>/trials/fields-v1/`，不进现役目录、不进内核、不进分析包；洞位、完整度、
价态、弱方标签由 `experiments/s1_fields_phase0.derive` 按写死的规则算，分析员不填。

先导（2026-12-03）试过「现役研究之后另起一次调用」：一场 613 秒、$13.64，一场超时——太重，
所以改成并进同一次调用。同日用这条通道跑了同样两场：331 秒 / $5.65 与 482 秒 / $6.32，没有超时；
但三个计数只查到六分之一，而且同一场里富勒姆替补中卫的缺阵在两种形式下一次算洞、一次不算——
所以后缀末尾加了两条「必须做到」。
"""
from __future__ import annotations

FIELDS_TRIAL = "fields-v1"

FIELDS_SUFFIX = """

## 试跑附加：事实表（只在试跑通道生效；上面的输出契约一个字不变）
在原有 JSON 之外，再多写两个顶层键 `fact_notes` 与 `fact_table`。只记能核实的事实，
查不到就填 unknown；unknown 不等于「否」。这两项不参与你的表态，也不要因为填表去改上面任何一个字段。

`fact_notes`：[{"fact": "一句事实", "url": "来源", "quote": "页面原句",
                "date": "YYYY-MM-DD 或 unknown"}]

`fact_table`：
{"absences": {"home": {"gk": {"status": "...", "players": [],
                              "first_public": "YYYY-MM-DD 或 unknown"},
                       "cb": {...}, "dm": {...}, "pm": {...}, "st": {...}},
              "away": {"gk": {...}, "cb": {...}, "dm": {...}, "pm": {...}, "st": {...}}},
 "dog_path": {"routes": ["counter"], "route_goals": 整数或 "unknown",
              "scored_last5": 整数或 "unknown", "points_vs_better_last5": 整数或 "unknown"},
 "events": {"home": {"coach_change": "...", "turmoil": "...", "venue": "...",
                     "playing_hurt": "..."},
            "away": {...}},
 "motivation_low": "yes|no|unknown"}

编码规则：
- 位置组：gk 门将｜cb 中卫｜dm 后腰｜pm 组织核心（前腰、组织型中场）｜
  st 主力射手（中锋、头号得分手）。
- 每格只看**首发级**球员：本季联赛首发场次不少于球队已赛场次的一半，或近 5 场联赛首发 ≥3 场。
  不是首发级的缺阵写进 fact_notes，但该格不记成缺。
- status：out_confirmed（官方或主帅确认不出战）｜out_likely（两家以上媒体报道缺阵、未确认）｜
  doubt（存疑、赛前检查）｜available（这个位置的主力可以出场）｜unknown（没查到）。
- first_public：这条缺阵消息最早公开的日期。
- dog_path 说的是市场概率较低的一队。routes 从 counter（反击）、set_piece（定位球）、
  high_press（高位逼抢）、individual（个人能力）、low_block（低位拖平）里选，一条都没有写 ["none"]。
  route_goals＝这些方式本季联赛打进的球数；scored_last5＝近 5 场正式比赛里进过球的场数；
  points_vs_better_last5＝近 5 场里对积分榜排名不低于本场对手的球队拿到分的场数。
- events 两队各答 yes / no / unknown：coach_change（近 14 天内换帅）｜turmoil（欠薪、罢训或更衣室
  冲突的报道）｜venue（本场不在该队惯用主场踢或空场进行；主客场照常就是 no）｜
  playing_hurt（有首发级球员确认带伤出战）。
- motivation_low：热门方本场动机不足（已提前晋级、已保级、排名无关的末轮等）。
- 两条必须做到（2026-12-03 两场先导里漏得最多的）：
  1. dog_path 的三个计数各查一次（球队赛程页或数据站），查到的数字连同来源写进 fact_notes；
     确实查不到才写 unknown，并在 fact_notes 里写一句查过哪里。
  2. 每个记成缺阵或存疑的球员，把他本季联赛的首发场次写进 fact_notes，再按首发级的口径决定
     该格记不记成缺；同一名球员不能一处按主力算、一处按替补算。
"""
