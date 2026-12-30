"""实票登记 —— 把「没入账 = 没打」从口号做成入口。

**Why.** 宪法第 4 条写着 ledger writeback 原则，但直到 2026-09-11 都没有"登记一张已经买了的票"
的入口：当时的 `express`（2026-10-08 已删）只按预算桶生成**草稿**，记不了真实票面
的四件事——**倍数、方案号、试玩/实购、混合过关**。后果是连续三期的账是空的：
26120 J864、26121 U1/U2、26122 四张任九 + 三张竞彩，全部靠 chat 里的截图与内联 python 入账，
方案号至今空着。账是空的，`user_exercise_record` 就只能靠记忆复盘，刹车条款（连续两期全灭 →
减半）也失去了可执行的输入。

**这个模块只做确定性算术，不做任何判断**：注数、票价、命中率、派奖、结算。
"该买哪面"不归它管（那是主循环判读层），"该不该买"也不归它管
（那是 `betslip preview` 审票与用户行权）。

注数公式（已用 26122 实票逐张核对）：
- 任九：从 ≥9 场里选 9 场，注数 = Σ_{9-场子集} Π(每场面数)；恰好 9 场时退化为 Π(面数)。
- 胜负彩：14 场全选，注数 = Π(面数)。
- 竞彩 N 串 1（含混合过关）：注数 = Σ_{M∈过关方式} Σ_{M-腿子集} Π(每腿选项数)。
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from functools import reduce
from itertools import combinations
from pathlib import Path

from nutmeg.decision import labels_zh
from nutmeg.decision.bj_time import BJ, aware
from nutmeg.decision.faces import FACE_OF
from nutmeg.decision.files import locked, write_text_atomic
from nutmeg.decision.reconcile import normalize_selection, settle_ticket_leg

ZUCAI_CHANNELS = ("renjiu", "shengfucai")
"""足彩两个渠道（唯一定义）。"""
JQC_CHANNEL = "jinqiucai"
"""4 场进球彩（P-08b2406b，Jun 2026-11-23 签）：只入账——登记、按官方一等奖结算、进月净值与
止损口径；没有市场价，不算 P、不做预审否决。不在 `ZUCAI_CHANNELS` 里，诊断、选择账、首发播报
都不碰它。期号与胜负彩是两套编号，登记簿与记分牌里一律写成 `jqc-<期>`（`jqc_issue_key`）。"""
JQC_SLOTS = 8                 # 4 场 × 主客两队；第 2k−1 格主队、第 2k 格客队
JQC_SYMBOLS = "0123"          # 3＝3 球及以上
BQC_CHANNEL = "banquanchang"
"""6 场半全场胜负（Jun 2026-12-30「做，先核开奖数据从哪取」）：照进球彩的做法只入账。期号又是
另一套编号，登记簿与记分牌里写成 `bqc-<期>`（`bqc_issue_key`）。"""
BQC_SLOTS = 12                # 6 场 × 半场、全场；第 2k−1 格半场、第 2k 格全场
POOL_CHANNELS = (JQC_CHANNEL, BQC_CHANNEL)
"""只入账的两种按期玩法（唯一定义）：不审票、不进回放、不进期级刹车计数。"""
CHANNELS = ("jczq", *ZUCAI_CHANNELS, *POOL_CHANNELS)
ZUCAI_CHANNEL_ZH = labels_zh.ZUCAI_CHANNEL_ZH
CHANNEL_ZH = labels_zh.CHANNEL_ZH
"""渠道中文名（定义在 `labels_zh`，这里按原名留着）。"""
PRICE_PER_NOTE = 2
RENJIU_PICK = 9
SFC_MATCHES = 14


class BetslipError(ValueError):
    """票面登记的结构性错误（面集合非法、过关方式不可能、渠道未知等）。"""


# ---------------------------------------------------------------------------
# 面集合解析（item 2：不再人肉读截图）
# ---------------------------------------------------------------------------

def parse_faces(token: str) -> str:
    """`"310"` / `"31"` / `"3"` → 规范化面集合；`*` `-` `空` → 空串（未选该场）。

    出生事故 26122：我把用户截图里的 `4·31`（排客胜）读成 `4·30`（排平），据此算了三轮
    候选比较，结论一度反向。**人眼读 31/30 是系统性错误源**，票面输入必须走解析器。
    """
    t = (token or "").strip()
    if t in ("", "*", "-", "—", "–"):
        return ""
    t = t.replace("，", "").replace(",", "").replace(" ", "")
    if not set(t) <= set(FACE_OF) or len(set(t)) != len(t):
        raise BetslipError(f"非法面集合 `{token}`：只接受 3/1/0 的不重复组合")
    return "".join(sorted(t, key="310".index))


def parse_faces_row(text: str, *, n_matches: int = SFC_MATCHES) -> dict[str, str]:
    """一行票面 → `{场次: 面集合}`。两种写法都接受，且都不需要人眼对位：

    1. **位置式**（500.com 方案页整行）：`"310 10 0 3 310 31 30 * 1 * * * 3 *"` —— 恰好
       `n_matches` 个 token，`*`/`-` 表示该场未选。
    2. **点名式**：`"2·310 3·10 4·31 13·3"` 或 `"2:310,3:10"` —— 与顺序无关，适合手敲。
    """
    raw = (text or "").replace("，", ",").replace("、", " ").replace("｜", " ")
    raw = raw.replace("|", " ").replace("\n", " ")
    if "·" in raw or ":" in raw or "：" in raw:
        out: dict[str, str] = {}
        for chunk in raw.replace(",", " ").split():
            sep = "·" if "·" in chunk else (":" if ":" in chunk else "：")
            if sep not in chunk:
                continue
            no, faces = chunk.split(sep, 1)
            faces = parse_faces(faces)
            if faces:
                out[str(int(no))] = faces
        if not out:
            raise BetslipError(f"点名式票面解析不出任何场次：{text!r}")
        return out
    tokens = [t for t in raw.replace(",", " ").split() if t]
    if len(tokens) != n_matches:
        raise BetslipError(
            f"位置式票面需要恰好 {n_matches} 个 token（`*` 表示未选），实得 {len(tokens)} 个")
    return {str(i + 1): f for i, t in enumerate(tokens) if (f := parse_faces(t))}


def format_faces_row(faces: dict[str, str], *, n_matches: int = SFC_MATCHES) -> str:
    """`{场次: 面集合}` → 位置式整行（500 方案页的写法，`*`＝未选）；`parse_faces_row` 的逆。
    500 app 照这一行逐格点，抄录不再靠人眼对位（26150 过程三失之一）。"""
    return " ".join(parse_faces(faces.get(str(i), "")) or "*" for i in range(1, n_matches + 1))


JQC_KEY_PREFIX = "jqc-"        # 登记簿 issue 与记分牌键的前缀；判与拆只走下面几个函数
BQC_KEY_PREFIX = "bqc-"


def is_jqc_key(key: object) -> bool:
    return str(key or "").startswith(JQC_KEY_PREFIX)


def jqc_issue_no(issue: object) -> str:
    """`jqc-26242` 或 `26242` → `26242`（问官方接口、起线程名用裸期号）。"""
    return str(issue or "").strip().removeprefix(JQC_KEY_PREFIX)


def jqc_issue_key(issue: object) -> str:
    """进球彩期号 → `jqc-<期>`（已带前缀的原样返回）。登记簿的 issue 与记分牌的键都用它。"""
    return f"{JQC_KEY_PREFIX}{jqc_issue_no(issue)}"


def is_bqc_key(key: object) -> bool:
    return str(key or "").startswith(BQC_KEY_PREFIX)


def bqc_issue_no(issue: object) -> str:
    """`bqc-27001` 或 `27001` → `27001`。"""
    return str(issue or "").strip().removeprefix(BQC_KEY_PREFIX)


def bqc_issue_key(issue: object) -> str:
    """半全场期号 → `bqc-<期>`（已带前缀的原样返回）。"""
    return f"{BQC_KEY_PREFIX}{bqc_issue_no(issue)}"


def is_pool_key(key: object) -> bool:
    """进球彩或半全场的键（只入账的两种）。"""
    return is_jqc_key(key) or is_bqc_key(key)


def _goal_token(token: str) -> str:
    t = (token or "").strip().replace("＋", "+").replace("+", "")
    t = t.replace("，", "").replace(",", "")
    if not t or not set(t) <= set(JQC_SYMBOLS) or len(set(t)) != len(t):
        raise BetslipError(f"非法进球数集合 `{token}`：只接受 0/1/2/3+ 的不重复组合")
    return "".join(sorted(t))


def parse_goal_faces_row(text: str) -> dict[str, str]:
    """进球彩一行票面 → `{格号: 进球数集合}`：恰好 8 格（每场主队、客队各一格，按场序），
    每格是 0/1/2/3+ 的组合，`3+` 也可写成 `3`，如 `"13 13 13 23 02 13 3 12"`。8 格都必须选。"""
    tokens = [t for t in (text or "").replace("|", " ").replace("｜", " ").split() if t]
    if len(tokens) != JQC_SLOTS:
        raise BetslipError(
            f"进球彩票面需要恰好 {JQC_SLOTS} 格（4 场 × 主客），实得 {len(tokens)} 格")
    return {str(i + 1): _goal_token(t) for i, t in enumerate(tokens)}


def parse_goal_draw(text: str) -> list[str]:
    """官方进球彩开奖串（`3＋ 0 3＋ 1 …`，8 格）→ 每格一个符号（3＝3 球及以上）。"""
    tokens = [_goal_token(t) for t in str(text or "").split()]
    if len(tokens) != JQC_SLOTS or any(len(t) != 1 for t in tokens):
        raise BetslipError(f"进球彩开奖串应是 {JQC_SLOTS} 格、每格一个数：{text!r}")
    return tokens


def parse_half_full_row(text: str) -> dict[str, str]:
    """半全场一行票面 → `{格号: 面集合}`：恰好 12 格（按场序，每场先半场、后全场），每格是
    3/1/0 的组合，如 `"10 0 | 10 0 | 13 3 | 13 31 | 10 0 | 0 0"`（`|` 只为好读）。12 格都必须选。"""
    tokens = [t for t in (text or "").replace("|", " ").replace("｜", " ").split() if t]
    if len(tokens) != BQC_SLOTS:
        raise BetslipError(
            f"半全场票面需要恰好 {BQC_SLOTS} 格（6 场 × 半场、全场），实得 {len(tokens)} 格")
    faces = {str(i + 1): parse_faces(t) for i, t in enumerate(tokens)}
    if empty := [no for no, f in faces.items() if not f]:
        raise BetslipError(f"半全场票面第 {'、'.join(empty)} 格没选：12 格都必须选")
    return faces


def parse_half_full_draw(text: str) -> list[str]:
    """官方半全场开奖串（12 格，`0 0 1 3 …`，每场先半场后全场）→ 每格 3/1/0；作废格 `*` 原样留。"""
    tokens = str(text or "").split()
    if len(tokens) != BQC_SLOTS or any(t not in ("3", "1", "0", "*") for t in tokens):
        raise BetslipError(f"半全场开奖串应是 {BQC_SLOTS} 格、每格 3/1/0 或 *：{text!r}")
    return tokens


# ---------------------------------------------------------------------------
# 注数算术
# ---------------------------------------------------------------------------

def _product(values) -> int:
    return reduce(lambda a, b: a * b, values, 1)


def zucai_note_count(faces: dict[str, str], *, channel: str) -> int:
    """任九/胜负彩注数。任九选 >9 场即复式，按 9-场子集求和（不是简单连乘）。"""
    sizes = [len(set(f)) for f in faces.values() if f]
    if channel == "shengfucai":
        if len(sizes) != SFC_MATCHES:
            raise BetslipError(f"胜负彩须覆盖 {SFC_MATCHES} 场，实得 {len(sizes)} 场")
        return _product(sizes)
    if len(sizes) < RENJIU_PICK:
        raise BetslipError(f"任九至少选 {RENJIU_PICK} 场，实得 {len(sizes)} 场")
    return sum(_product(c) for c in combinations(sizes, RENJIU_PICK))


def winning_notes(chosen: list[int], winners: list[int], *,
                  pick: int | None = None) -> tuple[int, int]:
    """足彩复式票 → (全对注数, 恰差一场注数)。唯一实现：实票结算与回放（`gym.payout`）共用。

    每场 `chosen`＝所选面数，`winners`＝其中算中的面数（作废场＝全部所选面，否则 0 或 1）。
    全对＝Π winners；差一场＝Σ_j (chosen_j − winners_j) × Π_{k≠j} winners_k。
    `pick`（任九＝9）：选的场数多于 pick 时按 pick 场子集求和，只有全对一档。"""
    if pick is not None and len(winners) > pick:
        return sum(_product(c) for c in combinations(winners, pick)), 0
    second = sum((chosen[j] - winners[j]) * _product(winners[:j] + winners[j + 1:])
                 for j in range(len(winners)))
    return _product(winners), second


def parlay_note_count(leg_options: list[int], combo_sizes: list[int]) -> int:
    """竞彩过关注数。`leg_options`=每腿选项数；`combo_sizes`=[2,3] 表示 2串1+3串1。"""
    n = len(leg_options)
    if not combo_sizes:
        raise BetslipError("竞彩票必须声明过关方式（如 [4] 表示 4串1）")
    total = 0
    for m in combo_sizes:
        if not 1 <= m <= n:
            raise BetslipError(f"{m}串1 与腿数 {n} 不匹配")
        total += sum(_product(c) for c in combinations(leg_options, m))
    return total


# ---------------------------------------------------------------------------
# 对象
# ---------------------------------------------------------------------------

@dataclass
class SlipLeg:
    """一条已买的腿。`selections` 是**已选面**列表（竞彩 had/hhad 用 home/draw/away）。"""
    key: str                      # 竞彩=周五003；足彩=场次号
    name: str = ""
    market: str = "had"           # had | hhad | ttg | crs | hafu
    line: float | None = None     # hhad 让球线（体彩 3 路口径，禁亚盘直觉）
    selections: tuple[str, ...] = ()
    odds: tuple[float, ...] = ()  # 与 selections 同序；足彩无赔率留空
    fair: dict | None = None      # 去水市场基线，用于 P 与排面分级

    @property
    def n_options(self) -> int:
        return max(1, len(self.selections))

    @property
    def coverage(self) -> float | None:
        """本腿盖住的市场概率；缺 fair 或市场未支持 → None（不伪造）。

        ⚠️hhad 的 fair 必须是**让球三路**分布（让胜/让平/让负），不是 had 分布——
        体彩让球是 3 路不是亚盘，混用会系统性高估约 28pp（7/06 教训）。
        """
        if not self.fair:
            return None
        keys = [normalize_selection(self.market, s) for s in self.selections]
        if any(k is None for k in keys):
            return None
        if self.market in ("had", "hhad"):
            return sum(self.fair.get(k, 0.0) for k in dict.fromkeys(keys))
        if self.market == "ttg":
            # 进球桶 fair 允许 `{"7":..}` 或 sporttery 的 `{"total_7":..}` 两种键。
            return sum(self.fair.get(k, self.fair.get(f"total_{k}", 0.0))
                       for k in dict.fromkeys(keys))
        return None


@dataclass
class BetSlip:
    """一张**已经买了的**票：字段来自现实票面，不来自预算。"""
    slip_id: str
    channel: str                  # jczq | renjiu | shengfucai | jinqiucai | banquanchang
    placed_at: str                # ISO 日期/时刻
    legs: list[SlipLeg]
    multiplier: int = 1
    combo_sizes: tuple[int, ...] = ()     # 竞彩过关方式；足彩留空
    issue: str = ""                       # 足彩期号
    scheme_no: str = ""                   # 方案号/实票号
    purchased: bool = True                # False = 试玩虚拟方案（不进净值）
    note: str = ""
    deviation: str = ""                   # 相对机器初稿的偏离理由（封闭枚举，2026-10-02）
    prediction: str = ""                  # 偏离附带的一句可证伪预测
    faces: dict[str, str] = field(default_factory=dict)   # 足彩票面（渲染与结算用）
    diagnosis: dict = field(default_factory=dict)         # 登记即诊断（共享裸单/对照处方，只记录）
    # 2026-10-06：理由必须先于结果。首次登记时刻、偏离理由写下的时刻、票内最早开球——
    # 开球之后才补的理由照记，但不进「人的偏离」按理由的净值（事后的理由是回看，不是判断）。
    registered_at: str = ""
    deviation_at: str = ""
    first_kickoff: str = ""
    # 2026-12-19（Jun「给没讨论过的改动单独设一个计数」）：买前讨论过的那一版票面
    # {faces, label, at, at_registration}。实票与它不同的格＝未讨论的格，复盘 `undiscussed.talk.*`
    # 按开奖记改对 / 改错 / 无影响。只记数，不拦票、不进审票。
    discussed: dict = field(default_factory=dict)
    # 2026-12-30（宪法 §4「自由额度」，27001 起）：Jun 说这张是自由票，与他说的时刻。
    # 能不能标、放不放得下只由 `free_allowance` 判。
    free: bool = False
    free_at: str = ""
    # 2026-12-30（宪法 §4「水下」）：首次登记那一刻，下单那个月是不是已到止损线。登记时定下、
    # 之后不改：后来中奖回到线上、或后来才越线，都不改已登记的票。旧行没有这一项＝False。
    underwater: bool = False

    # -- 算术 ------------------------------------------------------------
    @property
    def notes(self) -> int:
        if self.channel == "jczq":
            return parlay_note_count([lg.n_options for lg in self.legs],
                                     list(self.combo_sizes))
        if self.channel in POOL_CHANNELS:
            return _product(len(f) for f in self.faces.values())
        return zucai_note_count(self.faces, channel=self.channel)

    @property
    def stake_yuan(self) -> int:
        return self.notes * PRICE_PER_NOTE * self.multiplier

    @property
    def hit_probability(self) -> float | None:
        """P(整票全对)。任何一腿缺 fair → None（禁嘴算，缺数据不伪造）。"""
        covs = [lg.coverage for lg in self.legs]
        if not covs or any(c is None for c in covs):
            return None
        if self.channel == "jczq" and self.combo_sizes and \
                max(self.combo_sizes) < len(self.legs):
            return None      # 混合过关的"至少中一串"不是单一连乘,留给结算层算
        return round(_product(covs), 6)

    @property
    def p_any_combo(self) -> float | None:
        """混合过关：中**任意一串**的概率（枚举每腿中/不中的 2^n 个情景，精确不近似）。

        为什么不是各串概率相加：串与串共享腿、彼此高度相关，相加会系统性高估。
        J3 型（3 腿 2串1+3串1）的"至少中一串"= 至少 2 腿命中。
        """
        if self.channel != "jczq" or not self.combo_sizes:
            return None
        covs = [lg.coverage for lg in self.legs]
        if any(c is None for c in covs):
            return None
        n = len(covs)
        total = 0.0
        for mask in range(1 << n):
            hit = [bool(mask >> i & 1) for i in range(n)]
            if not any(all(hit[i] for i in combo)
                       for m in self.combo_sizes for combo in combinations(range(n), m)):
                continue
            p = 1.0
            for i in range(n):
                p *= covs[i] if hit[i] else (1 - covs[i])
            total += p
        return round(total, 6)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["notes"] = self.notes
        d["stake_yuan"] = self.stake_yuan
        d["hit_probability"] = self.hit_probability
        d["p_any_combo"] = self.p_any_combo
        return d

    @classmethod
    def from_dict(cls, payload: dict) -> BetSlip:
        legs = [SlipLeg(**{k: (tuple(v) if k in ("selections", "odds") else v)
                           for k, v in lg.items() if k in SlipLeg.__annotations__})
                for lg in payload.get("legs", [])]
        return cls(
            slip_id=payload["slip_id"], channel=payload["channel"],
            placed_at=payload.get("placed_at", ""), legs=legs,
            multiplier=int(payload.get("multiplier", 1)),
            combo_sizes=tuple(payload.get("combo_sizes", ())),
            issue=str(payload.get("issue", "")),
            scheme_no=str(payload.get("scheme_no", "")),
            purchased=bool(payload.get("purchased", True)),
            note=str(payload.get("note", "")),
            deviation=str(payload.get("deviation", "") or ""),
            prediction=str(payload.get("prediction", "") or ""),
            faces=dict(payload.get("faces", {})),
            diagnosis=dict(payload.get("diagnosis") or {}),
            registered_at=str(payload.get("registered_at", "") or ""),
            deviation_at=str(payload.get("deviation_at", "") or ""),
            first_kickoff=str(payload.get("first_kickoff", "") or ""),
            discussed=dict(payload.get("discussed") or {}),
            free=bool(payload.get("free", False)),
            free_at=str(payload.get("free_at", "") or ""),
            underwater=bool(payload.get("underwater", False)),
        )

    @property
    def deviation_after_kickoff(self) -> bool | None:
        """偏离理由是不是开球之后才写的；没理由或缺时刻 → None。"""
        if not self.deviation or not self.deviation_at or not self.first_kickoff:
            return None
        return aware(self.deviation_at) >= aware(self.first_kickoff)


# ---------------------------------------------------------------------------
# 结算（item 3：多市场 + 串关）
# ---------------------------------------------------------------------------

@dataclass
class SlipSettlement:
    slip_id: str
    settled_legs: int
    pending_legs: int
    won_legs: int
    combos_total: int
    combos_won: int
    payout_yuan: float | None     # 竞彩可算；足彩派彩式玩法须外部给单注奖金
    pnl_yuan: float | None
    detail: list[str]
    second_notes: int = 0         # 胜负彩二等奖注数（恰差一场）；其余玩法恒 0


def _leg_result(leg: SlipLeg, result: dict) -> tuple[str | None, bool | None]:
    """→ (实际结果键, 本腿是否命中)；赛果缺或 pick 不可规约 → (None, None) pending。

    `{"void": true}` = 体彩按取消处理（延期超 36 小时等）：本腿算中、赔率按 1 计。
    2026-09-26 周六019 纽约红牛-圣路易城因天气延期到 10/1，赛果源永远等不到这场。
    """
    if result.get("void"):
        return "void", True
    actual = settle_ticket_leg(
        market=leg.market,
        pick=normalize_selection(leg.market, leg.selections[0]) if leg.selections else "",
        line=leg.line,
        outcome_90=result.get("outcome_90"),
        goals_h=result.get("goals_h"),
        goals_a=result.get("goals_a"),
        ht_h=result.get("ht_h"),
        ht_a=result.get("ht_a"),
    )
    if actual is None:
        return None, None
    picks = {normalize_selection(leg.market, s) for s in leg.selections}
    return actual, actual in picks


def _winning_odds(leg: SlipLeg, actual: str | None) -> float:
    """命中那个选项自己的赔率。旧逻辑一律取 `odds[0]`：一腿双选（如 0928 J1 周一008
    平 2.87 / 负 2.45）开出第二个选项时，派奖会按第一个选项的赔率多算。"""
    if actual == "void":
        return 1.0
    picks = [normalize_selection(leg.market, s) for s in leg.selections]
    if actual in picks and len(leg.odds) == len(picks):
        return float(leg.odds[picks.index(actual)])
    return float(leg.odds[0]) if leg.odds else 0.0


def settle_slip(slip: BetSlip, results: dict[str, dict], *,
                prize_per_note: float | None = None,
                sfc_prizes: tuple[float, float] | None = None) -> SlipSettlement:
    """按 90' 三源赛果结算一张票。

    `results` = {腿 key: {"outcome_90":"home|draw|away","goals_h":int,"goals_a":int}}。
    竞彩：按中奖串的赔率连乘算派奖（确定性）。足彩：派彩式，须外部传 `prize_per_note`
    （官方 gameNo=90 单注奖金），否则 payout 留 None——**缺数据绝不伪造派奖**。
    胜负彩给 `sfc_prizes`＝(一等单注, 二等单注) 时按两档算：复式全对＝一等 1 注 + 每条多选场
    的其余面各一注二等；只错一场＝该场所选面数注二等（2026-11-18，26165-T2 14/14 是第一张
    中的胜负彩实票，此前只有 `prize_per_note` 一个数，会把任九单注派给胜负彩）。
    """
    detail: list[str] = []
    status: dict[str, bool | None] = {}
    won_odds: dict[str, float] = {}
    voided: set[str] = set()
    for lg in slip.legs:
        actual, hit = _leg_result(lg, results.get(lg.key, {}))
        status[lg.key] = hit
        if actual == "void":
            voided.add(lg.key)
        if hit:
            won_odds[lg.key] = _winning_odds(lg, actual)
        mark = "?" if hit is None else ("✓" if hit else "✗")
        detail.append(
            f"{mark} {lg.key} {lg.name} {lg.market}"
            f"{('@' + str(lg.line)) if lg.line is not None else ''} "
            f"{'/'.join(lg.selections)} → {actual or '未结'}")
    settled = sum(1 for v in status.values() if v is not None)
    won = sum(1 for v in status.values() if v is True)

    combos_total = combos_won = second_notes = 0
    payout: float | None = None
    if slip.channel == "jczq":
        idx = list(range(len(slip.legs)))
        payout = 0.0
        undecided = False
        for m in (slip.combo_sizes or (len(slip.legs),)):
            for combo in combinations(idx, m):
                combos_total += 1
                marks = [status[slip.legs[i].key] for i in combo]
                if any(v is None for v in marks):
                    undecided = True
                    continue
                if all(marks):
                    combos_won += 1
                    odds = _product([won_odds[slip.legs[i].key] for i in combo])
                    payout += odds * PRICE_PER_NOTE * slip.multiplier
        if undecided:
            payout = None
        else:
            payout = round(payout, 2)
    elif settled == len(slip.legs):
        # 足彩两渠道同一份注数算术（`winning_notes`）：复式只有与开奖串一致的注中奖
        # （2026-09-30：R9-324 曾被算成 162 注全中）；作废场任选都算中。
        two_tier = slip.channel == "shengfucai" and sfc_prizes is not None
        first_prize = sfc_prizes[0] if two_tier else prize_per_note
        if first_prize is not None:
            chosen = [len(lg.selections) for lg in slip.legs]
            winners = [n if lg.key in voided else int(bool(status[lg.key]))
                       for lg, n in zip(slip.legs, chosen, strict=True)]
            first, second = winning_notes(
                chosen, winners, pick=RENJIU_PICK if slip.channel == "renjiu" else None)
            combos_total, combos_won = slip.notes, first
            second_notes = second if two_tier else 0
            payout = round((first * first_prize
                            + (second_notes * sfc_prizes[1] if two_tier else 0.0))
                           * slip.multiplier, 2)

    pnl = None if payout is None else round(payout - slip.stake_yuan, 2)
    return SlipSettlement(
        slip_id=slip.slip_id, settled_legs=settled,
        pending_legs=len(slip.legs) - settled, won_legs=won,
        combos_total=combos_total, combos_won=combos_won,
        payout_yuan=payout, pnl_yuan=pnl, detail=detail, second_notes=second_notes)


def settle_jqc_slip(slip: BetSlip, draw: str, *,
                    prize_per_note: float | None = None) -> SlipSettlement:
    """进球彩结算：8 格全中才中，复式里只有与开奖串一致的那一注中一等奖（没有二等）。
    没中 → 派奖 0，不需要奖金数；中了而没给官方一等奖单注 → 派奖留 None（不伪造）。"""
    opened = parse_goal_draw(draw)
    detail = []
    won = 0
    for no in range(1, JQC_SLOTS + 1):
        chosen, actual = slip.faces.get(str(no), ""), opened[no - 1]
        hit = actual in chosen
        won += hit
        show = lambda sym: "3+" if sym == "3" else sym      # noqa: E731
        detail.append(f"{'✓' if hit else '✗'} {no} {'/'.join(show(c) for c in chosen)}"
                      f" → {show(actual)}")
    all_hit = won == JQC_SLOTS
    payout: float | None = 0.0
    if all_hit:
        payout = None if prize_per_note is None else round(prize_per_note * slip.multiplier, 2)
    return SlipSettlement(
        slip_id=slip.slip_id, settled_legs=JQC_SLOTS, pending_legs=0, won_legs=won,
        combos_total=slip.notes, combos_won=int(all_hit), payout_yuan=payout,
        pnl_yuan=None if payout is None else round(payout - slip.stake_yuan, 2), detail=detail)


def settle_bqc_slip(slip: BetSlip, draw: str, *,
                    prize_per_note: float | None = None) -> SlipSettlement:
    """半全场结算：12 格全中才中，只有一等奖。作废格（`*`）任选都算猜中（官方规则第十三条），
    所以那一格选了几个就有几注同时中。没中 → 派奖 0；中了而没给官方单注 → 派奖留 None。"""
    opened = parse_half_full_draw(draw)
    detail, chosen_n, winners = [], [], []
    for no, actual in enumerate(opened, 1):
        chosen = slip.faces.get(str(no), "")
        winners.append(len(chosen) if actual == "*" else int(actual in chosen))
        chosen_n.append(len(chosen))
        detail.append(f"{'✓' if winners[-1] else '✗'} {no} {'/'.join(chosen)} → {actual}")
    first, _ = winning_notes(chosen_n, winners)
    payout: float | None = 0.0
    if first:
        payout = (None if prize_per_note is None
                  else round(first * prize_per_note * slip.multiplier, 2))
    return SlipSettlement(
        slip_id=slip.slip_id, settled_legs=BQC_SLOTS, pending_legs=0,
        won_legs=sum(1 for w in winners if w), combos_total=slip.notes, combos_won=first,
        payout_yuan=payout,
        pnl_yuan=None if payout is None else round(payout - slip.stake_yuan, 2), detail=detail)


# ---------------------------------------------------------------------------
# 登记簿（单一文件，幂等按 slip_id）
# ---------------------------------------------------------------------------

def registry_path(data_dir) -> Path:
    return Path(data_dir) / "betslips.jsonl"


def first_kickoff(slip: BetSlip, data_dir) -> str:
    """票内最早开球（北京时间 ISO）：足彩按期次文件的场号，竞彩按当日 legs-base 的编号；
    查不到 → ""（不猜）。"""
    data_dir = Path(data_dir)
    kicks: list[str] = []
    try:
        if slip.channel == "jczq":
            board = json.loads((data_dir / "jczq" / "daily" / str(slip.placed_at)[:10]
                                / "jczq-legs-base.json").read_text("utf-8"))
            legs = board.get("legs") or {}
            kicks = [str((legs.get(lg.key) or {}).get("kickoff_bj") or "") for lg in slip.legs]
        elif slip.issue:
            doc = json.loads((data_dir / "zucai" / f"{slip.issue}-issue.json")
                             .read_text("utf-8"))
            by_no = {str(m.get("match_no")): str(m.get("kickoff_bj") or "")
                     for m in doc.get("matches") or []}
            kicks = [by_no.get(str(no), "") for no in slip.faces]
    except (OSError, ValueError):
        return ""
    parsed = []
    for k in kicks:
        try:
            parsed.append(aware(k))
        except ValueError:
            continue
    return min(parsed).isoformat(timespec="seconds") if parsed else ""


def load_slips(data_dir, *, issue: str | None = None,
               channel: str | None = None) -> list[BetSlip]:
    path = registry_path(data_dir)
    if not path.exists():
        return []
    rows = [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]
    slips = [BetSlip.from_dict(r) for r in rows]
    if issue:
        slips = [s for s in slips if s.issue == str(issue)]
    if channel:
        slips = [s for s in slips if s.channel == channel]
    return slips


def _next_numbered(slips: list[BetSlip], prefix: str, tag: str) -> str:
    """`<prefix>-<tag><n>`：n＝已登记同前缀同标记的最大序号 + 1（其它后缀不算）。"""
    pattern = re.compile(rf"{re.escape(prefix)}-{tag}(\d+)")
    taken = [int(m[1]) for s in slips if (m := pattern.fullmatch(s.slip_id))]
    return f"{prefix}-{tag}{max(taken, default=0) + 1}"


def next_slip_id(data_dir, issue: str) -> str:
    """本期下一张实票号 `<期>-T<n>`：n＝已登记 `-T<k>` 的最大 k + 1（`-B1` 等其它后缀不算）。
    `register_slip` 同 slip_id 覆盖，所以票号只许服务端分配（2026-10-28 第 4 阶段）。"""
    return _next_numbered(load_slips(data_dir, issue=str(issue)), str(issue), "T")


def next_jczq_slip_id(data_dir, day: str) -> str:
    """竞彩板面日 day 的下一张票号 `<YYYYMMDD>-J<n>`（登记簿现行写法，如 `20261017-J1`）。"""
    return _next_numbered(load_slips(data_dir, channel="jczq"), day.replace("-", ""), "J")


def register_slip(data_dir, slip: BetSlip, *, now: datetime | None = None) -> str:
    """幂等写入（同 slip_id 覆盖）。返回人读摘要行。

    覆盖时保留首次登记时刻；偏离理由不变就保留它当初写下的时刻，换了理由才记新时刻
    （同 slip_id 重登记补理由是常规操作，补写的时刻必须看得见）。"""
    if slip.channel not in CHANNELS:
        raise BetslipError(f"未知渠道 {slip.channel}；只接受 {CHANNELS}")
    path = registry_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    # 读-改-写整段在锁里：页面的截图登记、会话里的命令、桥后试玩票可能同时登记，
    # 没有锁时后写的会用自己读到的旧表盖掉先写的那张票
    with locked(path):
        rows = []
        if path.exists():
            rows = [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]
        stamp = (now or datetime.now(BJ)).isoformat(timespec="seconds")
        old = next((r for r in rows if r.get("slip_id") == slip.slip_id), None) or {}
        slip.registered_at = old.get("registered_at") or ("" if old else stamp)
        if not slip.discussed and old.get("discussed"):
            slip.discussed = dict(old["discussed"])   # 重登记没带讨论版：沿用登记时的标记
        if slip.deviation:
            # 同一理由：沿用当初的时刻（旧行没有时刻就保持未知，不拿现在冒充）
            same = old.get("deviation") == slip.deviation
            slip.deviation_at = str(old.get("deviation_at") or "") if same else stamp
        else:
            slip.deviation_at = ""
        rows = [r for r in rows if r.get("slip_id") != slip.slip_id]
        rows.append(slip.to_dict())
        # 整文件重写走原子写：写到一半失败，旧登记簿原样、不留半截文件
        write_text_atomic(path,
                          "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    from nutmeg.agent.emitters import slip_registered

    slip_registered(data_dir, slip)
    kind = CHANNEL_ZH[slip.channel]
    tag = "" if slip.purchased else "（试玩·不进净值）"
    p = slip.hit_probability
    return (f"登记 {slip.slip_id} {kind} {slip.notes} 注 × {slip.multiplier} 倍 = "
            f"¥{slip.stake_yuan:,}{tag}"
            + (f"｜P(全对)={p * 100:.2f}%" if p is not None else "")
            + (f"｜P(中任意一串)={q * 100:.2f}%"
               if (q := slip.p_any_combo) is not None and len(slip.combo_sizes) > 1 else "")
            + (f"｜方案 {slip.scheme_no}" if slip.scheme_no else "｜⚠️方案号待补"))


def discussed_record(faces: dict[str, str], label: str, *, at_registration: bool,
                     now: datetime | None = None) -> dict:
    """讨论版标记（2026-12-19）：票面、哪一版（label 写明出处）、写下的时刻、是不是登记时就标的。"""
    if not faces:
        raise BetslipError("讨论版票面不能为空")
    if not (label or "").strip():
        raise BetslipError("讨论版要写明是哪一版（--discussed-label），如「12-18 上午 Jun 草案」")
    return {"faces": {str(int(k)): str(v) for k, v in faces.items()}, "label": label.strip(),
            "at": (now or datetime.now(BJ)).isoformat(timespec="seconds"),
            "at_registration": bool(at_registration)}


def mark_discussed(data_dir, slip_id: str, faces: dict[str, str], label: str, *,
                   now: datetime | None = None) -> str:
    """给已登记的票补「讨论版」标记（2026-12-19）：只改这一行的 `discussed`，票面、审票记录、
    偏离理由与时刻原样不动（走 `register` 会按当下的刹车 / 止损重算审票，改写登记时的历史）。
    补标记 `at_registration=False`，时刻照实写。"""
    path = registry_path(data_dir)
    with locked(path):
        rows = ([json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]
                if path.exists() else [])
        row = next((r for r in rows if r.get("slip_id") == slip_id), None)
        if row is None:
            raise BetslipError(f"登记簿里没有 {slip_id}")
        if row.get("channel") not in ZUCAI_CHANNELS:
            raise BetslipError(f"{slip_id} 不是任九 / 胜负彩，讨论版只对足彩票记")
        row["discussed"] = discussed_record(faces, label, at_registration=False, now=now)
        write_text_atomic(path,
                          "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    base, real = row["discussed"]["faces"], row.get("faces") or {}
    diff = sorted((no for no in set(base) | set(real) if base.get(no) != real.get(no)), key=int)
    return (f"{slip_id} 讨论版：{label.strip()}；与实票不同 {len(diff)} 格"
            + (f"（{'、'.join(diff)}）" if diff else ""))


def format_slips(slips: list[BetSlip]) -> str:
    if not slips:
        return "(无已登记票面)"
    lines = []
    stake = 0
    for s in slips:
        stake += s.stake_yuan if s.purchased else 0
        p = s.hit_probability
        lines.append(
            f"  {s.slip_id:<16} {s.channel:<11} {s.notes:>5} 注 ×{s.multiplier:<3} "
            f"¥{s.stake_yuan:>6,}"
            + ("" if s.purchased else " [试玩]") + (" [自由票]" if s.free else "")
            + (f"  P={p * 100:5.2f}%" if p is not None else "  P=—")
            + (f"  方案 {s.scheme_no}" if s.scheme_no else "  ⚠️方案号待补"))
    lines.append(f"合计实购投入 ¥{stake:,}（试玩不计）")
    return "\n".join(lines)
