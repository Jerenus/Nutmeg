"""枚举 → 中文显示标签的唯一出处（第 ③ 块 ③-0，2026-11-25）。

机器之间存的、传的是英文枚举值（`home_clear`、`real`、`renjiu` …），给人看时在这里查中文。
此前这些小字典散在 `faces`、`betslip`、`workbench_export`、`agent.cards` 与判决页模板里；
旧名字仍然可用（各模块从这里取了再按原名导出），显示一个字不变。

本模块不 import 仓库里任何别的模块——谁都可以从这里取，不会绕成环。
"""
from __future__ import annotations

SHORT_ZH = {"home": "主", "draw": "平", "away": "客"}
"""胜平负三面的短标签（信号面板、人群一行）。票面用的「主胜 / 平 / 客胜」在 `faces.RESULT_ZH`。"""

ZUCAI_CHANNEL_ZH = {"renjiu": "任九", "shengfucai": "胜负彩"}
CHANNEL_ZH = {"jczq": "竞彩", **ZUCAI_CHANNEL_ZH, "jinqiucai": "进球彩",
              "banquanchang": "半全场"}
"""渠道中文名。进球彩、半全场的键是 `betslip.JQC_CHANNEL`、`BQC_CHANNEL` 的字面量
（这里不能反过来 import betslip）；两边对不上由 `tests/decision/test_labels_zh.py` 拦。"""

WORKBENCH_VERDICT = {"rejected": "已否决", "chosen": "已选", "considered": "考虑过"}
"""工作台事件里一版票面的去向（复盘底稿）。"""

EARLY_STOP = {"efficacy": "提前成立", "futility": "提前止损"}
"""序贯三看的提前出口（状态卡）。"""

STRENGTH_VERDICT = {"home_clear": "主队明显强", "home_edge": "主队略强", "even": "均势",
                    "away_edge": "客队略强", "away_clear": "客队明显强"}
"""研究 `strength_balance.verdict`（判决页）。"""

UNDERDOG_PATH_PAGE = {"none": "不成立", "weak": "弱", "real": "成立", "strong": "强"}
"""研究 `underdog_path.strength` 在**判决页**上的写法。
分析包与 RULEBOOK 把同一个枚举写成「弱 / 真实」（`real`→真实），与这里的「成立」不一致；
但包里只有 weak、real 两个值有写法，none 与 strong 没有，所以这里不另立一张包用的表。
两种写法用哪一种由 Jun 定（设计稿 3.1，待定）——定之前不要把它们并成一张。"""
