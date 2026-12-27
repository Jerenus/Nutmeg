"""分析包旁车 `zucai/<期>-packet.json` 的读取（2026-10-27 产品形态第 1 阶段）。

§1 决策表的档 / 六条件 k/n / 默认 / 死门 / 停售前拿不到 / §1c / §1d 和 §2 主形只由
`/zucai-packet` 产出（六条件计数在代码里没有实现，页面绝不自算）；旁车是同一张表的结构化
副本。缺文件或缺字段写进 `errors` 让页面显示，从不抛——缺旁车不该让期页打不开。

## 旁车契约（`/zucai-packet` 出 A 三屏时用 Write 同写；改 §1 表必须同改旁车）

散文格怎么填以 `.claude/commands/zucai-packet.md` 为准，这里只定结构。文字格照抄 packet.md
那一格（可去掉加粗）；没有就给 `null`，不补算、不编。

**面的写法**：一律是 3/1/0 的不重复组合、按 `310` 顺序（`"3"` `"31"` `"30"` `"10"` `"310"`；
平负写 `"10"` 不写 `"01"`）。读取器逐个核对，不合规的写进 `errors`。

顶层：

- `issue` str 期号；`built_at` str ISO 时间带 +08:00（A 三屏出齐的时刻）。
- `default` {`action`: `"空仓"` | `"出票"`, `reason`: str}——§0/§2 的机器默认（如
  「许可证层：许可胆 0；账房越线 ¥690；刹车档」）。
- `rows` list，14 行（一场一行，见下）。
- `main_shape` {`label`, `faces`, `price`?, `p`?, `note`?}——§2 主形。**机器默认空仓时仍给字典
  主形**（§3b 差异格的对照对象）。`label` 如 `"W4 4单5双"`；`faces` {场号 str: 面}，丢的场不写
  （任九 9 个键，胜负彩 14 个）；`price` 元（int），`p` P(全对) 小数（0.0784），都是出包时
  `betslip preview` 的数，页面审票以 `/api/precheck` 重算为准。
- `alternatives` list，元素同 `main_shape` 再加 `role`：`"替代"`（命中/奖金装置，§2 那一张）|
  `"丢光C档"`（固定并排的对照形）| `"参考"`（并排表里其余形，可不写）。替代排第一个。
  **26185 起（2026-12-14 Jun 淘汰票形）**只列 `"初稿"`（初稿 D0：默认原价，刹车生效换刹车档）、
  胜负彩初稿（`channel: "shengfucai"`，标签带「初稿」）、白防线形（标签带「白防线」）；不再要
  `"替代"`，3单6双、按研究盖平的变体、4单5双、1单8双、帽内 max-P、丢光 C 档形都不列（旧包写了
  页面票形对照也不显示）。「14 场看法稿」不写进旁车，页面从 `<期>-draft.json` 的处方读。
- `signed_bold` list of {`no`, `face`, `note`?}——§2 胆表里 Jun 签过的博胆；A 三屏出齐时恒为 `[]`。
- `decisions` list of {`q`, `why`?, `options`: [{`label`, `effect`}], `view`, `matches`: [场号 str]}
  ——页面最上面的「要你定的事」（决策卡，2026-12-03；26177 起必填，没有就给 `[]`）。`view` 是
  我的看法，必填。写法见命令文件「决策卡」一节。
- `pick` {`label`?, `channel`?, `faces` {场号: 面}, `price` int, `p` 小数, `summary` str,
  `deviations` [{`no`, `face`, `reason`, `prediction`}]}——首页「Nutmeg 当日推荐票」（2026-12-14；
  26185 起必填）：出包的 agent 在洞卡骨架上出一张（单写价格最大面、双排价格最小面），偏离骨架的格
  逐条带理由与可核预测；不许可的单最多一条，研究预警 ≥2 条的场不当单。核对在 `packet_pick.audit`。
- `banker` {`at`, `rows`}（可选，26189 起）——胆分析表（热门价 ≥45% 的场每场一行）的机器副本，由
  `judgment banker --issue <期> --write` 写，出包的 agent 不手写；页面不读它，照
  `packet_banker.rows_of` 现算。

每行（`rows[i]`）：

- 必填：`no` str 场号；`tier` `"A"|"B"|"b"|"C"|"D"`（按系统最大面切；锚方是客队也只写档）；
  `default` 任九默认面（单 `"3"`、双 `"31"`、全包 `"310"`、丢 `"丢"`）；`k` / `n` int——B/b 档
  许可条件（**26169 起五条 n=5**：①–⑤，原六条件的 ⑥「不与其他票共享」移出计数、由审票 V2 管，
  2026-11-23 Jun 批；26168 及以前 n=6），C 档五条件（n=5），A 档七项（n=7）。**D 档 `k`/`n` 为
  `null`**（表里是「—」），只有 D 档可缺。
- `match` `"主-客"`（可选，2026-12-27；26190 起请写）——这一行是哪两队，照当期名单抄；写了
  `packet-check` 就核它与场号对不对得上（`packet_crosscheck`），不写就没核。
- `marks` {条件号 str: `"✓"|"✗"|"?"`}——条件逐条的机读标记（26169 起 B/b/C 档必填，
  `check_delivery` 查）：键要写满 `"1"`…`"n"`，✓ 的条数要等于 `k`；「?」在许可里算不成立。
  复盘的逐条账（`retro tally auto`）与 F21 监测只读这个字段，旧包才退到解析 `cond` 文字。
- `cond` str 条件格逐条明细（「① ✗ 近 2 场失 7 ② ✓ …」）；`sfc_default` 胜负彩默认面，D 档
  「丢（任九）／胜负彩 31」写 `default: "丢", sfc_default: "31"`，与任九相同或未写给 `null`；
  `default_note` 默认动作格面以外的话（「盖平（研究 cover 1）」「标缺 ①④」「规则 b 不触发」）。
- `anchor` 锚方中轴；`hole` 洞在谁·单位（「锚方·门将·价内」）；`flip` 翻车面·标签（「卡利亚里·
  弱·价内·低位+定位球 → 1(19)」）；`consistency` 一致性（同向/中性/打架，可带括号说明）；
  `crowd` 人群格（无写 `null`）；`dead` 死门 P（「排 0 10」）；`converged` bool，
  `false`＝◇研究未收敛（10-27 覆盖门，只展示；没核给 `null`）。
- `card` {`power`, `gaps`, `flip`, `later`}——决策卡上这一场的四行（谁强 / 谁缺人 / 冷门从哪来 /
  停售前还能等到什么），每行一句、不超过 90 字（2026-12-03；26177 起必填）。
- `watch` 赛前看谁；`lineup_at` 首发大约几点出（"HH:MM"，北京时间）；`lineup_before_close` bool
  首发是否停售前可见；`unknowable` 停售前拿不到的信息（§2 胆表那一格；不在胆表的行可 `null`）。
- `c1` §1c 翻车面解读那一行 {`path` 弱方·标签·价态 → 面(P)，`move` 弱方固定招，`q3a` 弱方能进球，
  `fav` 热门零封/失球，`weak_check` 标弱三项加查（标真实给 `null`）}；**D 档 `c1` 为 `null`**。
- `d1` §1d 结构对准那一行 {`cell` 格（档·洞位·价态·标签·单位），`layer` 落到哪层（照抄，如
  「档×洞位×价态」「五维全格」），`n` int，`open` 热/平/冷 「16/2/2」，`hot_pct` 热门开出 int，
  `p1` 市场 p1 int，`diff` 差 int（pp，可负）}；D 档也写。
- `draw_read` {`tier`, `reason`}——§1g 平局判读（2026-12-14 取代平局排序；26185 起必填）：`tier` 是
  最像平 / 有明确平局理由 / 热门失手多半是平 / 判断低于价格 / 不像平 之一，`reason` 一句。机器草稿
  `uv run nutmeg judgment draw-read --issue <期>`，出包的 agent 按判断改定。
- `full_lean` `"3"|"1"|"0"` 与 `full_why` str——14 场看法稿里这场是包时的倾向面与「为什么看不透」
  一句（2026-12-14 Jun：包等于这场样本作废，所以包也必须留下一个判断；26185 起看法为包的行必填，
  `view_draft.errors`）。看法不是包的行不写。

页面只读这个文件，从不从 packet.md 散文反解析。许可由 `load_packet` 按期号算一次挂在行上
（`row["licence"]`，26185 起 B/b 档看否决项：底部格、锚方 fail、预警 ≥2；预警取 legs-base），
页面、桥与推荐票核对都读这一份；旁车里不写这个字段。
"""
from __future__ import annotations

import re
from pathlib import Path

from nutmeg.decision.betslip import BetslipError, parse_faces
from nutmeg.decision.files import read_json

REQUIRED = ("tier", "k", "n", "default")
NOT_SCORED = ("k", "n")
MARK_VALUES = ("✓", "✗", "?")
MARKS_REQUIRED_FROM = 26169          # 这一期起 B/b/C 档的 marks 必填
DECISION_CARD_FROM = 26177           # 这一期起「要你定的事」与每场四行必填（决策卡，2026-12-03）
FRONT_FROM = 26185                   # 这一期起 pick 与每行 draw_read 必填（2026-12-14）
CIRCLED = "①②③④⑤⑥⑦"
LICENCE_TIERS = ("A", "B", "b")
LICENCE_MIN = {5: 4, 6: 5}           # 条件数 → 许可单要成立几条（6＝26168 及以前的六条件）
LICENCE_CONDITIONS = 5               # ①–⑤：逐条的账与底部警告格只看这五条
_MARK_IN_TEXT = re.compile(r"([①-⑦])\s*([✓✗?？])")
# S5.1（2026-11-17）：起草员负责的产物——带 overlay 时只在草稿目录找，不回落 zdir 的旧文件
DRAFTER_ARTIFACTS = ("packet.md", "counter-matrix.md", "structure-align.md", "dead-align.md")
INPUT_ARTIFACTS = ("judgment-brief.md", "draft.json", "team-load.json", "polymarket.json")
PROVENANCE_KEYS = ("drafted_by", "run_id", "prompt_sha", "input_hash", "promoted_at")
"""D 档不数条件：这两项可为 null。"""


def licensed_single_k(tier, k, n) -> bool:
    """**历史口径**（26184 及以前的 B/b 档；A 档现行）：A/B/b 档、条件成立数过线（≥4/5；
    26168 及以前 ≥5/6）。C 档 ≥4/5 只是候选博胆，A 档七项口径未定，都不算。
    B/b 档 26185 起改看否决项（`licence`），这里只给旧包与 A 档用。"""
    need = LICENCE_MIN.get(n)
    return tier in LICENCE_TIERS and k is not None and need is not None and k >= need


# —— 许可＝否决项读法（2026-12-14 Jun 拍板「直接改成否决项规则」，26185 起）——————————————
# 证据 `.nutmeg-data/reports/2026-12-14-licence-conditions-review.md`：条数分不开热门开不开
# （2–3 条与 4–5 条一样，门槛 ≥4/5 只挑出 12 场开 8），拖后腿的是底部格与锚方 fail。
# B/b 档：没有否决项就可单；否决项三条——①–⑤ 全不成立（底部格）、锚方 fail、预警 ≥2（锚方 fail /
# 崩塌候选 / 轮换窗口任两项）。没有否决的候选按市场 P 从高到低取主形要的条数（packet_defaults）；
# ①–⑤ 全成立标「强」。①②③ 只展示、不进许可；④⑤ 保留展示（④ 的轮换与锚方另由预警管）。
VETO_FROM = 26185
VETO_TIERS = ("B", "b")
VETO_WARNINGS = ("锚方 fail", "崩塌候选", "轮换窗口")
VETO_WARN_MIN = 2


def licence_rule(issue) -> str:
    """期号 → 这一期 B/b 档用哪种许可：`veto`（26185 起）或 `k`（历史口径）。期号缺按现行。"""
    s = str(issue or "").strip()
    return "k" if s.isdigit() and int(s) < VETO_FROM else "veto"


def licence_warnings(leg: dict | None) -> list[str] | None:
    """legs-base 一场的三项预警（与 `white_line.warnings` 同读法）：
    锚方 fail（`anchor_integrity`）、崩塌候选（rubric `S_crash_candidate=yes`）、
    轮换窗口（`q5_no_rotation_window=false`）。
    没有这一场的研究转录（腿缺，或只有价格没有锚方与许可问题）→ None
    （核不了，不当成「没有预警」）。"""
    if not isinstance(leg, dict) or not ({"anchor_integrity", "license_questions"} & set(leg)):
        return None          # 只有价格、没有研究转录的腿也核不了
    rubric = leg.get("rubric") or {}
    items = rubric.get("items") if isinstance(rubric.get("items"), dict) else rubric
    out = []
    if leg.get("anchor_integrity") == "fail":
        out.append("锚方 fail")
    if ((items or {}).get("S_crash_candidate") or {}).get("answer") == "yes":
        out.append("崩塌候选")
    if (leg.get("license_questions") or {}).get("q5_no_rotation_window") is False:
        out.append("轮换窗口")
    return out


def _passed(row: dict) -> int | None:
    """①–⑤ 成立几条：逐条标记优先；没有标记时 n=5 读 k、旧包 n=6 读 k−1（⑥ 恒为 ✓）。"""
    got = passed_of_five(row)
    if got is not None:
        return got
    k, n = row.get("k"), row.get("n")
    if isinstance(k, int) and not isinstance(k, bool):
        return k if n == LICENCE_CONDITIONS else (k - 1 if n == 6 else None)
    return None


def licence(row: dict, leg: dict | None = None, *, rule: str = "veto") -> dict:
    """一行的许可 → {rule, licensed, strong, vetoes, warnings, passed, label, note}。
    `rule="veto"`：B/b 档看否决项；`rule="k"`：历史口径（≥4/5、旧包 ≥5/6）。A 档两种都按条数
    （A 档的否决项口径未定），C/D 档不许可。`leg` 是 legs-base 这一场（取预警）。"""
    tier, k, n = row.get("tier"), row.get("k"), row.get("n")
    passed = _passed(row)
    base = {"rule": rule, "strong": False, "vetoes": [], "warnings": None, "passed": passed}
    if tier not in VETO_TIERS or rule != "veto":
        ok = licensed_single_k(tier, k, n)
        kn = f"{k}/{n}" if k is not None and n is not None else "条件缺"
        return base | {"rule": "k" if tier in LICENCE_TIERS else rule, "licensed": ok,
                       "strong": ok and passed == LICENCE_CONDITIONS,
                       "label": ("许可" if ok else "不许可") + f"（{kn}）",
                       "note": "条数口径" if tier in LICENCE_TIERS else f"{tier} 档不许可单"}
    warns = licence_warnings(leg)
    vetoes = []
    if passed is None:
        vetoes.append("条件缺")
    elif passed == 0:
        vetoes.append("底部格（①–⑤ 全不成立）")
    if warns is None:
        vetoes.append("研究缺（锚方/预警核不了）")
    else:
        if "锚方 fail" in warns:
            vetoes.append("锚方 fail")
        if len(warns) >= VETO_WARN_MIN:
            vetoes.append(f"预警 {len(warns)} 项（{'、'.join(warns)}）")
    ok = not vetoes
    strong = ok and passed == LICENCE_CONDITIONS
    label = ("强·" if strong else "") + "可单" if ok else "否决：" + "；".join(vetoes)
    shown = passed if passed is not None else "?"
    return base | {"licensed": ok, "strong": strong, "vetoes": vetoes, "warnings": warns,
                   "label": label, "note": f"①–⑤ 成立 {shown} 条（只展示）"}


def licensed_single(row: dict, leg: dict | None = None, *, issue=None) -> bool:
    """这一行能不能单。`load_packet` 读出的行已挂好 `licence`（按期号选口径、legs-base 取预警），
    直接读它；裸行按 `issue` 选口径现算（没给期号按现行否决项口径，六条件的旧行按条数）。"""
    return bool(licence_of(row, leg, issue=issue)["licensed"])


def licence_of(row: dict, leg: dict | None = None, *, issue=None) -> dict:
    got = row.get("licence") if isinstance(row, dict) else None
    if isinstance(got, dict) and "licensed" in got:
        return got
    return licence(row, leg, rule=_rule_of(row, issue))


def _rule_of(row: dict, issue) -> str:
    """裸行的口径：给了期号按期号；没给期号时六条件的行（只出现在 26168 及以前）按历史口径。"""
    if issue is None and row.get("n") == 6:
        return "k"
    return licence_rule(issue)


def licence_reading(row: dict, leg: dict | None = None, *, issue=None) -> dict | None:
    """B/b 档许可的读法（展示用）→ {key, label, note, licensed_now}；别的档 → None。
    key：strong / licensed / veto / bottom（否决口径），或 current / none（历史条数口径）。"""
    if row.get("tier") not in VETO_TIERS:
        return None
    lic = licence_of(row, leg, issue=issue)
    if lic["rule"] != "veto":
        key = "current" if lic["licensed"] else "none"
        return {"key": key, "label": "可单·条数口径" if lic["licensed"] else "不许可·条数口径",
                "note": "26184 及以前按 ≥4/5（旧包 ≥5/6）", "licensed_now": lic["licensed"]}
    if lic["licensed"]:
        key = "strong" if lic["strong"] else "licensed"
        note = "没有否决项" + ("；①–⑤ 全成立" if lic["strong"] else "")
    else:
        key = "bottom" if any(v.startswith("底部格") for v in lic["vetoes"]) else "veto"
        note = "否决项：" + "；".join(lic["vetoes"])
    label = {"strong": "强·可单", "licensed": "可单", "bottom": "底部格", "veto": "否决"}[key]
    return {"key": key, "label": label, "note": note, "licensed_now": lic["licensed"]}


# —— C 档五条件 ①② 重写（2026-12-14 Jun 拍板「重写 ①②」；26185 起）——————————————————
# 旧 ①「研究面≠市场模态或系统差 ≥3pp」：r3 后系统＝市场、C 档 156 场研究表态面全等于市场模态；
# 旧 ②「人群在另一边」：要 PM 站到少买面一边 ±2pp，PM 在 C 档热门面上从没低于体彩 1pp。
# 26152–26184 的 136 场 C 档两条一次都没成立，C 档 ≥4/5 的门打不开。新定义只用出包前已有的字段：
# ① 研究排的第二面与市场不同：研究保面 `research_stance.cover` 不是市场第二面（没有保面记 ✗）；
# ② 人群压在热门：Polymarket 热门面比体彩去水高 ≥2pp，且该场 PM 成交 ≥ 展示门槛（有量）。
# 成立频率（26152–26184 C 档 156 场，只看频率、没按赛果调）：① 34 场、② 8 场。
C_PM_EDGE_PP = 2.0
_FACE_KEY = {"3": "home", "1": "draw", "0": "away"}


def pm_rows(zucai_dir, issue: str) -> dict:
    """`<期>-polymarket.json` 最后一个快照的行（键＝场号；老格式「期-场」也认）。"""
    doc = read_json(Path(zucai_dir) / f"{issue}-polymarket.json", {}) or {}
    snaps = doc.get("snapshots") or []
    rows = (snaps[-1].get("rows") or {}) if snaps else {}
    return {str(k).rpartition("-")[2]: v for k, v in rows.items() if isinstance(v, dict)}


def c_marks_12(leg: dict | None, pm_row: dict | None) -> dict[str, tuple[str, str]]:
    """C 档 ①② 的机械判 → {"1": (标记, 依据), "2": (标记, 依据)}。研究或市场缺 → 「?」。"""
    from nutmeg.decision.crowd_polymarket import SHOW_MIN_VOLUME

    fair = (leg or {}).get("fair") or {}
    p = {f: fair.get(k) for f, k in _FACE_KEY.items()}
    if not all(isinstance(v, (int, float)) for v in p.values()):
        return {"1": ("?", "legs-base 缺 fair"), "2": ("?", "legs-base 缺 fair")}
    fav, second = sorted("310", key=lambda f: (-p[f], "310".index(f)))[:2]
    cover = str(((leg or {}).get("research_stance") or {}).get("cover") or "") or None
    if not (leg or {}).get("research_stance"):
        one = ("?", "研究缺表态")
    elif cover is None:
        one = ("✗", "研究不保面")
    elif cover in (fav, second):
        one = ("✗", f"研究保 {cover}＝市场{'热门' if cover == fav else '第二面'}")
    else:
        one = ("✓", f"研究保 {cover}，市场第二面是 {second}")
    row = pm_row or {}
    diff = (row.get("vs_market_pp") or {}).get(_FACE_KEY[fav])
    volume = float(row.get("volume") or 0)
    if not row:
        two = ("✗", "PM 无此场")
    elif not isinstance(diff, (int, float)):
        two = ("?", "PM 缺与市场的差")
    elif volume < SHOW_MIN_VOLUME:
        two = ("✗", f"PM 量小 ${volume / 1000:.1f}k")
    elif diff >= C_PM_EDGE_PP:
        two = ("✓", f"PM 热门面 +{diff:.1f}pp（${volume / 1000:.0f}k）")
    else:
        two = ("✗", f"PM 热门面 {diff:+.1f}pp，不到 +{C_PM_EDGE_PP:.0f}")
    return {"1": one, "2": two}


def parse_marks(cond, n: int) -> dict[str, str]:
    """旧包的条件格文字（「① ✗ 近 2 场失 7 ② ✓ …」）→ {条件号: 标记}；写不满 n 条 → {}（不猜）。"""
    found: dict[str, str] = {}
    for numeral, mark in _MARK_IN_TEXT.findall(str(cond or "")):
        found.setdefault(str(CIRCLED.index(numeral) + 1), "?" if mark == "？" else mark)
    want = [str(i) for i in range(1, n + 1)]
    return {i: found[i] for i in want} if all(i in found for i in want) else {}


def row_marks(row: dict) -> dict[str, str]:
    """一行的逐条标记：有 `marks` 用它，没有（26168 及以前）才解析 `cond` 文字。"""
    marks = row.get("marks")
    if isinstance(marks, dict) and marks:
        return {str(i): str(v) for i, v in marks.items()}
    n = row.get("n")
    return parse_marks(row.get("cond"), int(n)) if n else {}


def passed_of_five(row: dict) -> int | None:
    """①–⑤ 里成立几条（不数 ⑥；「?」算不成立）。逐条标记拿不到 → None。"""
    marks = row_marks(row)
    keys = [str(i) for i in range(1, LICENCE_CONDITIONS + 1)]
    if not all(i in marks for i in keys):
        return None
    return sum(marks[i] == "✓" for i in keys)


def licence_passed(zucai_dir, issue: str) -> dict[int, int]:
    """F21 的唯一读取处：这一期 B/b 档各场 ①–⑤ 成立几条 → {场号: 条数}。
    只认停售前落盘的包（`built_at` 早于该期停售；赛后重建的不算）；逐条标记拿不到的场不出现。"""
    from nutmeg.decision.bj_time import parse_bj

    zdir = Path(zucai_dir)
    doc = read_json(zdir / f"{issue}-packet.json", None)
    issue_doc = read_json(zdir / f"{issue}-issue.json", None)
    if not isinstance(doc, dict) or not isinstance(issue_doc, dict):
        return {}
    built, closes = parse_bj(doc.get("built_at")), parse_bj(issue_doc.get("sale_deadline"))
    if built is None or closes is None or built >= closes:
        return {}
    out: dict[int, int] = {}
    for row in doc.get("rows") or []:
        if not isinstance(row, dict) or row.get("tier") not in ("B", "b"):
            continue
        passed = passed_of_five(row)
        if passed is not None and str(row.get("no", "")).strip().isdigit():
            out[int(row["no"])] = passed
    return out


def _marks_error(row: dict) -> str | None:
    marks, n, k = row.get("marks"), row.get("n"), row.get("k")
    if marks is None or n is None:
        return None
    if not isinstance(marks, dict):
        return "marks 要写成 {条件号: 标记}"
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(CIRCLED):
        return f"n 要写成 1–{len(CIRCLED)} 的整数（现为「{n}」）"
    want = [str(i) for i in range(1, n + 1)]
    if sorted(map(str, marks)) != want:
        have = "、".join(sorted(map(str, marks))) or "空"
        return f"marks 要逐条写 ①–{CIRCLED[n - 1]}（现有 {have}）"
    for i in want:
        if marks[i] not in MARK_VALUES:
            return f"marks 只能写 ✓ / ✗ / ?（第 {i} 条写了「{marks[i]}」）"
    ticks = sum(v == "✓" for v in marks.values())
    if k is not None and ticks != k:
        return f"marks 里 ✓ 有 {ticks} 条，与 k={k} 不符"
    return None


def _face_error(face) -> str | None:
    """合规返回 None，否则返回该写成的规范面（不可解析时原样）。"""
    try:
        canon = parse_faces(str(face))
    except BetslipError:
        return str(face)
    return None if canon and canon == face else (canon or str(face))


def provenance(data_dir: Path, issue: str) -> dict:
    """live 包的出处：起草员转正的包带 drafted_by=packet-drafter；没写＝会话手出（session）。
    choice_ledger、复盘 ⑮ 账与 draft-stats 据此分层——不分层就不能把起草员期并进既有序列。"""
    doc = read_json(Path(data_dir) / "zucai" / f"{issue}-packet.json", None)
    doc = doc if isinstance(doc, dict) else {}
    out = {k: doc.get(k) for k in PROVENANCE_KEYS}
    out["drafted_by"] = out["drafted_by"] or "session"
    return out


def flow_gaps(zdir: Path, issue: str) -> list[str]:
    """§1b 人群地图要 `crowd polymarket --flow`：有量的场缺 flow → 列出场键。"""
    from nutmeg.decision.crowd_polymarket import SHOW_MIN_VOLUME

    doc = read_json(Path(zdir) / f"{issue}-polymarket.json", {}) or {}
    snaps = doc.get("snapshots") or []
    rows = (snaps[-1].get("rows") or {}) if snaps else {}
    return sorted(key for key, row in rows.items()
                  if float(row.get("volume") or 0) >= SHOW_MIN_VOLUME and "flow" not in row)


def load_packet(data_dir: Path, issue: str, *, overlay: Path | None = None) -> dict:
    name = f"{issue}-packet.json"
    base = Path(overlay) if overlay is not None else Path(data_dir) / "zucai"
    doc = read_json(base / name, None)
    if not isinstance(doc, dict):
        return {"issue": issue, "rows": [], "by_no": {}, "main_shape": None,
                "alternatives": [], "default": None, "signed_bold": [], "decisions": None,
                "pick": None, "final": None, "errors": [f"缺 {name}（/zucai-packet 未出旁车）"]}
    errors = []
    rows = []
    for r in doc.get("rows") or []:
        if not isinstance(r, dict) or not r.get("no"):
            continue
        no = str(r["no"]).strip()
        if not no.isdigit():
            errors.append(f"场号 {no} 不是数字")
            continue
        rows.append({**r, "no": str(int(no))})       # 页面按字符串场号查 by_no
    rows.sort(key=lambda r: int(r["no"]))
    for r in rows:
        need = [k for k in REQUIRED if not (r.get("tier") == "D" and k in NOT_SCORED)]
        missing = [k for k in sorted(need) if r.get(k) is None]
        if missing:
            errors.append(f"场 {r['no']} 缺字段：{'、'.join(missing)}")
        if (bad := _marks_error(r)) is not None:
            errors.append(f"场 {r['no']} {bad}")
        for key, what in (("default", "默认面"), ("sfc_default", "胜负彩默认面")):
            d = r.get(key)
            if d is not None and d != "丢" and (want := _face_error(d)) is not None:
                errors.append(f"场 {r['no']} {what} {d} 应写 {want}")
    alternatives = []
    for i, shape in enumerate(doc.get("alternatives") or [], 1):
        if isinstance(shape, dict):
            alternatives.append(shape)
        else:
            errors.append(f"替代票第 {i} 项不是对象")
    main_shape = doc.get("main_shape")
    if main_shape is not None and not isinstance(main_shape, dict):
        errors.append("字典主形不是对象")
        main_shape = None
    for shape in [main_shape, *alternatives]:
        if shape is None:
            continue
        for no, face in (shape.get("faces") or {}).items():
            if (want := _face_error(face)) is not None:
                errors.append(f"{shape.get('label')} 场 {no} 面 {face} 应写 {want}")
    # 许可：按期号选口径（26185 起否决项），预警取 legs-base（输入产物，只在 zdir）；挂在行上，
    # 页面、桥、推荐票核对都读这一份，不各自重算。
    legs_doc = read_json(Path(data_dir) / "zucai" / f"{issue}-legs-base.json", {}) or {}
    legs = legs_doc.get("legs") or {}
    rule = licence_rule(issue)
    for r in rows:
        r["licence"] = licence(r, legs.get(r["no"]) if isinstance(legs, dict) else None, rule=rule)
    from nutmeg.decision.packet_decisions import validate as validate_decisions

    decisions, card_errors = validate_decisions({**doc, "rows": rows}, {r["no"] for r in rows})
    errors += card_errors
    return {"issue": issue, "rows": rows, "by_no": {r["no"]: r for r in rows},
            "main_shape": main_shape, "alternatives": alternatives,
            "default": doc.get("default"), "signed_bold": doc.get("signed_bold") or [],
            "decisions": decisions, "pick": doc.get("pick"), "final": doc.get("final"),
            "built_at": doc.get("built_at"), "errors": errors}


def _front_errors(packet: dict, issue: str, zdir: Path) -> list[str]:
    """首页两项（2026-12-14）：`pick` 与每行 `draw_read`。FRONT_FROM 起必填；更早的包写了也照核。"""
    from nutmeg.decision import final_review
    from nutmeg.decision.draw_read import validate as validate_draw
    from nutmeg.decision.packet_pick import audit

    required = str(issue).isdigit() and int(issue) >= FRONT_FROM
    out = []
    pick = packet.get("pick")
    # 2026-12-19：终审定稿接替推荐票的位置——26187 起写了 final 的包不再要求 pick（写了照核）
    replaced = final_review.required(issue) and packet.get("final") is not None
    if pick is None:
        if required and not replaced:
            out.append(f"缺 pick（Nutmeg 当日推荐票，{FRONT_FROM} 起必填）")
    else:
        legs = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
        out += [f"推荐票：{x}" for x in audit(pick, packet["by_no"], legs)["errors"]]
    for row in packet["rows"]:
        value = row.get("draw_read")
        if value is None:
            if required:
                out.append(f"场 {row['no']} 缺 draw_read（平局判读，{FRONT_FROM} 起必填）")
        elif (bad := validate_draw(value)) is not None:
            out.append(f"场 {row['no']} {bad}")
    return out


def _final_errors(packet: dict, issue: str, zdir: Path, base: Path) -> list[str]:
    """终审（2026-12-19）：`final_review.FINAL_FROM` 起必填各块、两类票在预算内、
    机械冲突都进了人裁清单、留痕文件在；更早的包写了 final 也照核格式（不查留痕）。"""
    from nutmeg.decision import draft_d0, final_review

    final = packet.get("final")
    if final is None and not final_review.required(issue):
        return []
    legs = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
    return [f"终审：{x}" for x in final_review.validate(
        final, packet, issue, legs=legs, d0_kept=draft_d0.d0_kept(zdir, issue),
        latest_kept=draft_d0.latest_kept(zdir, issue),
        zucai_dir=base if final_review.required(issue) else None)]


def check_delivery(data_dir: Path, issue: str, *, overlay: Path | None = None) -> dict:
    """只读核验 A 三屏核心产物结构；不判许可、不审事实、不代表 B/C/D 完成。
    `overlay`（起草员草稿目录，S5.1）：严格模式——起草产物只在草稿目录找、不回落 zdir；
    输入类产物只读 zdir；另查 §1b 缺 flow（live 包不查，行为一字不变）。"""
    from nutmeg.decision.zucai_auto_judgment import market_gaps

    zdir = Path(data_dir) / "zucai"
    packet = load_packet(data_dir, issue, overlay=overlay)
    errors = list(packet["errors"])
    expected = {str(i) for i in range(1, 15)}
    nos = [str(r["no"]) for r in packet["rows"]]
    if len(nos) != len(set(nos)):
        errors.append("决策表场号重复")
    if set(nos) != expected:
        errors.append("决策表必须覆盖 1–14 场且不重复")
    for row in packet["rows"]:
        missing = [k for k in ("anchor", "hole", "flip", "cond", "watch", "d1")
                   if not row.get(k)]
        if row.get("tier") != "D" and not row.get("c1"):
            missing.append("c1")
        if missing:
            errors.append(f"场 {row['no']} 取证/分表缺：{'、'.join(missing)}")
        if (str(issue).isdigit() and int(issue) >= MARKS_REQUIRED_FROM
                and row.get("n") is not None and row.get("tier") in ("B", "b", "C")
                and not row.get("marks")):
            errors.append(f"场 {row['no']} 缺 marks（条件逐条 ✓/✗，{MARKS_REQUIRED_FROM} 起必填）")
    from nutmeg.decision.packet_decisions import missing_for_delivery

    errors += missing_for_delivery(packet, issue)
    errors += _front_errors(packet, issue, zdir)
    errors += _final_errors(packet, issue, zdir, Path(overlay) if overlay is not None else zdir)
    from nutmeg.decision import view_draft

    errors += [f"看法稿：{x}" for x in view_draft.errors(view_draft.load(zdir, issue),
                                                       packet["by_no"], issue)]
    if not packet.get("default"):
        errors.append("缺机器默认及理由")
    shape = packet.get("main_shape")
    if not shape:
        errors.append("缺字典主形（规则 a 不出票也应展示参考）")
    for candidate in ([shape] if shape else []) + packet["alternatives"]:
        faces = candidate.get("faces") or {}
        if len(faces) not in (9, 14) or not set(faces) <= expected:
            errors.append(f"{candidate.get('label', '主形')} 票面须为任九9场或胜负彩14场")
        if candidate.get("price") is None or candidate.get("p") is None:
            errors.append(f"{candidate.get('label', '主形')} 缺价格/P核算")
    if (not any(s.get("role") == "替代" for s in packet["alternatives"])
            and not (str(issue).isdigit() and int(issue) >= FRONT_FROM)):
        errors.append("缺替代参考票")            # 26185 起票形清单不再有替代（2026-12-14）
    for suffix in DRAFTER_ARTIFACTS:
        path = (Path(overlay) if overlay is not None else zdir) / f"{issue}-{suffix}"
        if not path.exists() or not path.stat().st_size:
            errors.append(f"缺产物 {path.name}" + ("（草稿目录）" if overlay is not None else ""))
    for suffix in INPUT_ARTIFACTS:
        path = zdir / f"{issue}-{suffix}"
        if not path.exists() or not path.stat().st_size:
            errors.append(f"缺产物 {path.name}")
    if overlay is not None and (gaps_flow := flow_gaps(zdir, issue)):
        errors.append(f"§1b 缺 flow：{'、'.join(gaps_flow)}（先跑 crowd polymarket --issue {issue}"
                      " --flow）")
    # 与自动转录使用同一研究定位（含并集竞彩），不要求复制研究文件。
    from nutmeg.decision.zucai_auto_judgment import _jczq_research_by_match_id, _research_path
    from nutmeg.decision.zucai_identity import load_channel_map

    doc = read_json(zdir / f"{issue}-issue.json", {}) or {}
    day = str(doc.get("sale_deadline") or "")[:10]
    mapped = {no: mid for mid, no in load_channel_map(zdir, issue).items()}
    jczq = _jczq_research_by_match_id(Path(data_dir), day) if day else {}
    missing_research = [no for no in sorted(expected, key=int)
                        if not _research_path(zdir, issue, no, mapped, jczq)]
    if missing_research:
        errors.append("缺逐场研究：" + ",".join(missing_research))
    gaps = market_gaps(issue=issue, data_dir=data_dir)
    store = read_json(zdir / f"{issue}-store-ids.json", {}) or {}
    for no in sorted(expected - set(store), key=int):
        gaps.setdefault(no, "缺 store-ids")
    if gaps:
        errors.append("市场输入缺口：" + "; ".join(f"场{n} {r}" for n, r in gaps.items()))
    return {"issue": issue, "ready": not errors, "errors": errors,
            "scope": ("A 三屏核心产物结构；事实、统计口径与页面仍须人工核验；"
                      "不表示桥/实购/复盘已完成"),
            "overlay": str(overlay) if overlay is not None else None}
