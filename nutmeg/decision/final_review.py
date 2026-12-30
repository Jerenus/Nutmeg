# ruff: noqa: E501  （说明与提示一行一句，不折行）
"""终审（Jun 2026-12-19 要求；A 三屏之后、B 桥之前；26187 起 `packet-check` 必查）。

Jun 读包后人工做的事，放进 SOP 最后一段，由单独的终审会话（高级别推理模型）按固定清单做完（清单在
`.claude/commands/zucai-packet.md`「终审」）。出包会话另写一份独立第二读，不写旁车 `final`；
终审写完自己的 T1–T4 才打开第二读，两读不同的格进人裁清单。结果写进旁车顶层 `final`，页面首页排出来，过程写进
`<期>-final-review.md` 留痕。本模块只管**契约、机械核对、机械冲突扫描、翻车面新规则与计数**——
判断由终审模型写，代码不替它判；票面的注数与金额由代码按票面现算，不信手写的数。

旁车 `final` 的块（键名固定，见 `validate`）：

- `t1`（14 行）逐场标记：`no`、`hole_side`（主/客/两边/无）、`hole_type`（沿用洞位与单位的写法）、
  `catch`（能/不能/不明；对手能不能抓热门的弱点）、`catch_why`（一句依据）、`dog_big_hole`、`quit`、
  `quit_basis`（放弃的独立依据列表；≥2 条才算，`QUIT_MIN_BASIS`）、`direct`（直接定单的面，没有写 null）。
  `catch` 与 `fatigue_upset.exploit` 的机械读法（高/中＝能、无＝不能、缺＝不明）不同 → 进冲突清单。
  26191 起每行必写 `win_path`（弱方赢球路径，只许 有 / 薄 / 无）与 `win_path_why`（一句依据，带条件的话写这里）：
  前瞻实验 F31 计数用，`win_path.check_lines` 没写或写了别的只报不拦（不进 `validate`）。
- `t2`（A/a/B/b 档每场一行）胆表读法：`no`、`jun_read`（单/补平/规避/补翻/反门双）、`face`、
  `override_basis`（推翻 ≥2/5 的单要 ≥2 条独立依据，`OVERRIDE_MIN_BASIS`）。机器许可（否决项口径）
  由代码从行上读、并排展示；两种读法不同进冲突清单。**现行许可代码与阈值不动。**
- `t3`（C/D 档每场一行）补面：`no`、`hole`、`collapse`（有没有崩塌故事）、`collapse_buy`（被说崩塌的
  那一面，买入候选；没有写 null）、`d1_note`（§1d |差| ≥10pp 时必写「是不是档分错了」）、`combos`
  （`正平` / `正反` / `平反` 各 {`strength`: 强/中/弱/缺, `sources`: [...]}，面以热门为「正」）、`choice`
  （终审选的面：单 / 双 / 包）。三组合的依据强度照旧由终审模型写；**本地决策模型这一行**（`model_combos`：
  局面模型的热门胜与平 → 正平＝热门胜＋平、正反＝1−平、平反＝1−热门胜，并排市场同三个数、差、最像 k 场与
  §1d 同格各盖住几场，另有新目标「热门不胜时开平」）是它的输入之一，由代码现算、页面展示（Jun 2026-12-19
  「用现在本地的决策模型方式来完成」，取代原设计里由终审模型答的三道类型化问题）。
- `fav_combos`（26189 起，热门 ≥45% 的场各档都写，A/a/B/b 档也写；Jun 2026-12-21「所有 ≥45% 的场都写」）：每场一行
  {`no`, `正平` / `正反` / `平反` 各 {`strength`, `sources`}}，写法同 `t3.combos`；C/D 档已在 `t3.combos` 写了的可不重写。
  胆分析表先读它、再读 `t3.combos`（`packet_banker.combos_of`）；`packet_banker.combos_check_lines` 缺了或格式不对
  只报不拦（不进 `validate`）。只展示，不改默认动作、许可与票面。
- `t4`（14 行）叙事与一致性：`no`、`crowd`（一边倒/分散/缺）、`sources_n`、`same_dir`、`price`（跟/未跟/
  逆/缺）、`story`（有无崩塌故事）、`verdict`（故事已进价/故事未进价/价格逆着故事走/无故事）。只展示。
  26189 起每行另写 `collapse_teams`（Jun 2026-12-21「加」）：这场被说崩塌的队，列表，每条 {`team` 队名,
  `side` 主/客, `verdict` 故事已进价/故事未进价/价格逆着故事走}；没有写 `[]`，两队都被说崩塌写两条；
  A/a/B/b/C/D 各档都写（`t3.collapse` 只收 C/D 档）。前瞻实验 F26 计数用，`collapse_team.check_lines`
  缺了或格式不对只报不拦（不进 `validate`）。
  27001 起每行另写 `story_against`（主/客/缺）：故事看衰哪一方。前瞻实验 F37 计数用，`story_price.check_lines`
  缺了只报不拦（不进 `validate`）；不改 `verdict` 怎么判。
  27001 起 t1 热门在 40%（含）到 60%（不含）的场另写 `fav_miss`（更可能不胜/和价一样/比价更可能赢）与 `fav_miss_basis`（一句具体依据），
  三档写完的时刻写 `final.fav_miss_at`：前瞻实验 F38 计数用，看大奖形之前写完、写完不改，`fav_miss.check_lines` 只报不拦。
- `conflicts`（人裁清单）：每条 {`key`, `kind`, `no`, `a`, `a_basis`, `b`, `b_basis`, `lean`（a/b）,
  `impact`, `source`（机械/模型/反方）}；可选 `a_face` / `b_face`（这场按两种读法各写的面，计数用）；
  26189 起反方条目另写 `adv_face`（反方原件结论行：一组面 / 同意 / 不表态；前瞻实验 F25b 计数用，
  `dissent_b.check_lines` 缺了只报不拦）。
  26189 起 `source`＝「排面无据」的条目（双选排掉的面没有具体依据，Jun 2026-12-22「给出我理由和洞面后人裁」）
  另写 `reason`（理由）与 `hole`（洞面），`key`＝`nb:<票>:<场>`，不许代裁（`double_basis.check_lines` 只报不拦）。
  机械扫描出的每条（`mechanical_conflicts` 的 `key`）都要在这里有一条。
- `rulings`：{冲突 key: {`pick`: a/b, `note`, `at`, `by`}}，Jun 的裁决；没裁的按 `lean` 出票、页面标「未裁」。
  `by` 可缺（＝Jun）；`jun`＝Jun 亲裁；`nutmeg-delegated`＝Jun 委托代裁（26187 起：Jun 12-19 15:55 委托替他裁剩下的
  条目）——页面标「代裁」，不进 `final.ruling` 与复盘「Jun 裁决对」，另记 `final.ruling_delegated`、复盘并排一行。
- `pending`（可选，26188 起）：停售前还要看的 {`at`, `rule`, `rows`: [{`no`, `what`, `when`, `before_close`
  （true/false/"部分"）, `veto`, `found`}]}；页首排在人裁清单之后、洞卡之前（`pending_errors` 核结构）。
- `swaps`、`hole_compare`（可选，26189 起，Jun 2026-12-25）：首发变动时的换法表、洞卡和终审对照；契约、核结构与排版在
  `packet_swaps.py`。
- `gates`（可选，2026-12-20 Jun「预审四道门缩成一行」）：两张一起过预审的结果 {`at`, `brake`（刹车帽生效没有，
  布尔）, `source`（preview-set 的输出文件，相对 `<期>-tools/`）, `rows`: [{`gate`（`GATES` 四个各一行）, `pass`
  （布尔）, `where`（不过时破在哪一格，一句短话）}]}；照会话当时跑的 preview-set 抄，页面只照它渲染
  （`gates_errors` 核结构）。
- `doubles` / `cut_order`（26189 起，Jun 2026-12-22）：票面上每条双选排掉的面与依据类别（有 / 没有具体依据）、
  第二面活不活，与预算放不下时的收单顺序（第二面最不活的先收）；契约、核对（只报不拦）、机器对照序与计数都在
  `double_basis.py`。
- `shape_basis`（26189 起，Jun 2026-12-22）：终审仍把「比赛形状」象限写成依据的格 [{`no`, `where`, `face`, `basis`, `other`}]，
  象限只作参考，应当是 `[]`；契约、核对（只报不拦）与计数在 `match_shape.py`。
- `adversary`：独立反方复核 {`by`, `at`, `items`}（另起子 agent，只给分析包与终审，只找冲突与叙事陷阱）。
- `sfc`：胜负彩定稿 {`faces`（14 场）, `p`, `why`}；`renjiu`：{`skeleton`（D0/字典）, `tickets`:
  [{`label`, `faces`（≥9 场）, `p`}]（1–2 张）, `why`}；金额由代码按面算，帽见 `SFC_CAP_YUAN` 等。
- `jqc`：进球彩节（**只出分析、不出票**，Jun 2026-12-19）{`issue`, `matches`: [{`no`, `home`, `away`, `read`,
  26188 起另写 `script`、`home_lean` / `away_lean`、`home_basis` / `away_basis`（`jqc_team_errors`）}],
  `why`}；或 {`missing`: 原因}。市场隐含分布由页面从 JQ1 当期纸面票的比分表现算；JQ1 只并排展示，规则、
  出票、结算代码不动。

翻车面新规则（Jun 2026-12-19：「研究写翻车面时，先判断对手能不能抓住热门的弱点；抓不住，翻车面写平」）：
放在**写包阶段**机械落（`flip_rule`），不改研究提示词、研究原件与旁车 `flip`，样本口径不动；原面与规则面
并排展示，计数 `flip_rule.orig|rule`（26187 起）。对手能不能抓：终审 `t1.catch` 优先，没有读机械读法。
"""
from __future__ import annotations

import re
from pathlib import Path

from nutmeg.decision import packet_swaps
from nutmeg.decision.betslip import BetslipError, parse_faces, zucai_note_count

FINAL_FROM = 26187
"""这一期起 `packet-check` 查终审各块、计数项 `final.*` / `flip_rule.*` 开始记（旧期不回填）。"""
SFC_CAP_YUAN = 512                     # Jun 2026-12-19：胜负彩每期 ≤¥512
RENJIU_CAP_YUAN = 512                  # 任九 1–2 张合计 ≤¥512
RENJIU_MAX_TICKETS = 2
NOTE_YUAN = 2
QUIT_MIN_BASIS = 2                     # Jun 12-11：战意、轮换、天气不单独当改票理由——「会放弃」至少两条独立依据
OVERRIDE_MIN_BASIS = 2                 # 推翻一条 ≥2/5 的单要至少两条独立依据
D1_FLAG_PP = 10                        # §1d |差| ≥10pp 要写「是不是档分错了」
JUN_SINGLE_MIN = 2                     # Jun 读法：条件 ≥2/5 单

HOLE_SIDES = ("主", "客", "两边", "无")
CATCH = ("能", "不能", "不明")
JUN_READS = ("单", "补平", "规避", "补翻", "反门双")
STRENGTH = ("强", "中", "弱", "缺")
COMBOS = ("正平", "正反", "平反")
CROWD = ("一边倒", "分散", "缺")
PRICE_MOVE = ("跟", "未跟", "逆", "缺")
VERDICTS = ("故事已进价", "故事未进价", "价格逆着故事走", "无故事")
LEANS = ("a", "b")
RULING_BY_JUN = ("jun",)                 # `by` 缺省也算 Jun 亲裁
RULING_BY_DELEGATED = "nutmeg-delegated"  # Jun 委托代裁（26187 起）
RULING_BY = RULING_BY_JUN + (RULING_BY_DELEGATED,)
SOURCES = ("机械", "模型", "反方", "排面无据")   # 排面无据：双选排掉的面没有具体依据（2026-12-22，`double_basis`）
T2_TIERS = ("A", "a", "B", "b")
FACES = "310"
FACE_CN = {"3": "主", "1": "平", "0": "客"}
_SIDE_OF = {"3": "home", "0": "away"}
_DOG_OF = {"3": "0", "0": "3"}


def required(issue) -> bool:
    s = str(issue or "").strip()
    return s.isdigit() and int(s) >= FINAL_FROM


def log_path(zucai_dir: Path | str, issue: str) -> Path:
    """终审留痕：每步用了哪些输入、得出什么、改了哪一格、为什么。"""
    return Path(zucai_dir) / f"{issue}-final-review.md"


# —— 市场与热门 ———————————————————————————————————————————————

def price(row: dict, leg: dict | None) -> dict[str, float] | None:
    """{面: 百分}：旁车 `market` 优先，再退 legs-base `fair`（与推荐票骨架同一份）。"""
    from nutmeg.decision.packet_pick import market_p

    p = market_p(row, leg)
    return dict(zip(FACES, p, strict=True)) if p else None


def fav_of(row: dict, leg: dict | None) -> str | None:
    from nutmeg.decision.packet_merged import fav_face

    p = price(row, leg)
    return fav_face([p[f] for f in FACES]) if p else None


def combo_faces(name: str, fav: str | None) -> str | None:
    """正平 / 正反 / 平反 → 310 顺序的两面（以热门为「正」）；没有热门 → None。"""
    if fav not in _DOG_OF:
        return None
    dog = _DOG_OF[fav]
    keep = {"正平": fav + "1", "正反": fav + dog, "平反": "1" + dog}[name]
    return "".join(f for f in FACES if f in keep)


# —— 对手能不能抓与翻车面新规则 ———————————————————————————————————————

def catch_mech(row: dict, leg: dict | None) -> dict:
    """机械读法（复用 `fatigue_upset.exploit`）：高/中 → 能，无 → 不能，缺 → 不明。"""
    from nutmeg.decision.fatigue_upset import UNKNOWN, exploit

    fav = fav_of(row, leg)
    if fav not in _SIDE_OF:
        return {"catch": "不明", "text": "没有热门面", "level": None}
    dog = "away" if fav == "3" else "home"
    ex = exploit(dog, row=row, leg=leg)
    level = ex["level"]
    catch = "不明" if level == UNKNOWN else ("不能" if level == "无" else "能")
    return {"catch": catch, "text": ex["text"], "level": level}


CATCH_BACKTEST = ".nutmeg-data/reports/2026-12-19-final-review-backtest.md"
"""「对手能不能抓」候选尺子的回测（26152–26185，474 场）：11 把尺子没有一把在统计上分得开（最好的
「洞不在热门 或 翻车面标签弱」抓不住组翻车时平占 59% 对市场 51%，能组 49% 对 49%，Fisher p=0.15，样本内、
未校正）。按 Jun 的规矩「分不开就不换」：机械读法仍是 `fatigue_upset.exploit`，下面各条判据只逐场展示。"""
_SOFT_Q3A = re.compile(r"弱|但|低产|窄|几乎不|有限|乏力|哑火")


def hole_in_fav(row: dict, fav: str | None) -> str | None:
    """洞在不在热门（旁车 `hole` 第一段）：锚方 / 两边 → 在；弱方 / 无 → 不在；主队 / 客队按热门在哪边；
    认不出 → None。"""
    head = str(row.get("hole") or "").split("·")[0].strip()
    if head.startswith(("锚方", "两边")):
        return "在"
    if head.startswith(("弱方", "无")):
        return "不在"
    if head.startswith("主队") and fav in _SIDE_OF:
        return "在" if fav == "3" else "不在"
    if head.startswith("客队") and fav in _SIDE_OF:
        return "在" if fav == "0" else "不在"
    return None


def q3a_soft(row: dict) -> bool | None:
    """旁车 c1.q3a：干脆 ✓ → True；✗ 或「✓ 但 / 弱 / 低产…」→ False；没写 → None。"""
    c1 = row.get("c1") if isinstance(row.get("c1"), dict) else {}
    text = str(c1.get("q3a") or "").strip()
    if text.startswith("✗"):
        return False
    if text.startswith("✓"):
        return not _SOFT_Q3A.search(text[:30])
    return None


def catch_criteria(row: dict, leg: dict | None) -> list[dict]:
    """「对手能不能抓」逐条判据 → [{name, read（能/不能/不明）, text}]，只展示（回测见 `CATCH_BACKTEST`）。
    第一条是现行机械读法；最后一条是回测里最好的候选尺子（未启用）。"""
    from nutmeg.decision.packet_merged import flip_label

    fav = fav_of(row, leg)
    mech = catch_mech(row, leg)
    hole = hole_in_fav(row, fav)
    label = flip_label(row.get("flip"))
    q = q3a_soft(row)
    out = [{"name": "机械（疲劳可抓，现行）", "read": mech["catch"], "text": mech["text"]},
           {"name": "洞位", "read": "不明" if hole is None else ("能" if hole == "在" else "不能"),
            "text": "洞位缺" if hole is None else f"洞{hole}热门"},
           {"name": "翻车面标签", "read": "不明" if label is None else ("不能" if label == "weak" else "能"),
            "text": {"weak": "弱", "real": "真实", "strong": "强"}.get(label, "缺")},
           {"name": "q3a 弱方能进球", "read": "不明" if q is None else ("能" if q else "不能"),
            "text": "缺" if q is None else ("✓" if q else "✗ 或带限定")}]
    if row.get("tier") == "C":
        m3 = row_marks_of(row).get("3")
        out.append({"name": "C 档条件 ③", "read": {"✓": "能", "✗": "不能"}.get(m3, "不明"),
                    "text": m3 or "缺"})
    cand = ("不明" if hole is None and label is None
            else "不能" if hole == "不在" or label == "weak" else "能")
    out.append({"name": "候选：洞不在热门或标签弱（未启用）", "read": cand,
                "text": "回测最好的一把，统计上没分开"})
    return out


def row_marks_of(row: dict) -> dict[str, str]:
    from nutmeg.decision.packet_doc import row_marks

    return row_marks(row)


def catch_line(row: dict, leg: dict | None) -> str:
    """逐条判据一行：「机械 能 · 洞位 不能（洞不在热门）· …」。"""
    return " · ".join(f"{c['name']} {c['read']}（{c['text']}）" for c in catch_criteria(row, leg))


def flip_rule(row: dict, leg: dict | None, t1: dict | None = None) -> dict:
    """翻车面新规则 → {orig, rule, catch, source, fav}。
    orig＝旁车 `flip` 写的单个面（写两面 / 没写 → None）；对手抓不住（`不能`）→ rule＝平，否则＝orig。"""
    from nutmeg.decision.upset_shape import written_faces

    fav = fav_of(row, leg)
    wf = written_faces(row.get("flip"))
    orig = wf[0] if len(wf) == 1 and wf[0] != fav else None
    given = (t1 or {}).get("catch")
    if given in CATCH:
        catch, source = given, "终审"
    else:
        catch, source = catch_mech(row, leg)["catch"], "机械"
    rule = "1" if catch == "不能" and fav in _SIDE_OF else orig
    return {"orig": orig, "rule": rule, "catch": catch, "source": source, "fav": fav}


# —— Jun 胆表读法 ————————————————————————————————————————————————

def passed(row: dict) -> int | None:
    from nutmeg.decision.packet_doc import _passed

    return _passed(row)


def jun_default(row: dict) -> str | None:
    """A/a/B/b 档才有；Jun 的胆表读法（条件 ①–⑤ 成立数）：≥2 单、1 补平、0 规避或补翻（必要时反门双）。读不到 → None。"""
    k = passed(row)
    if k is None or row.get("tier") not in T2_TIERS:
        return None
    return "单" if k >= JUN_SINGLE_MIN else "补平" if k == 1 else "规避/补翻"


def machine_single(row: dict, leg: dict | None = None) -> bool:
    from nutmeg.decision.packet_doc import licensed_single

    return licensed_single(row, leg)


def _is_single_read(read: str | None) -> bool:
    return read == "单"


# —— 票面算术 ——————————————————————————————————————————————————

def _faces(faces) -> dict[str, str] | None:
    if not isinstance(faces, dict) or not faces:
        return None
    out = {}
    for no, face in faces.items():
        try:
            canon = parse_faces(str(face))
        except BetslipError:
            return None
        if canon != str(face):
            return None
        out[str(no)] = canon
    return out


def match_no_error(faces, *, full: bool) -> str | None:
    """票面的场号：只能是 1–14（不补零）；`full`（胜负彩）要 14 场各一格。对 → None。
    「01」「15」按数量也是 14 格，算钱看不出来，页面那一格却是空的（Jun 2026-12-24 同意加这一条）。"""
    want = {str(i) for i in range(1, 15)}
    have = {str(no) for no in faces}
    bad = sorted(have - want)
    miss = sorted(want - have, key=int) if full else []
    if not bad and not miss:
        return None
    return "场号要写 1–14（" + "；".join(
        [f"认不出 {'、'.join(bad)}"] * bool(bad) + [f"缺 {'、'.join(miss)}"] * bool(miss)) + "）"


def sfc_cost(faces) -> dict | None:
    got = _faces(faces)
    if got is None or len(got) != 14:
        return None
    notes = zucai_note_count(got, channel="shengfucai")
    return {"notes": notes, "price": notes * NOTE_YUAN}


def renjiu_cost(faces) -> dict | None:
    got = _faces(faces)
    if got is None or len(got) < 9:
        return None
    notes = zucai_note_count(got, channel="renjiu")
    return {"notes": notes, "price": notes * NOTE_YUAN}


# —— 本地决策模型的三组合信号（Jun 2026-12-19；影子，只展示与计数） ——————————————————————————

UPSET_DRAW_MISSING = "缺（12-21 重训后有）"


def _situ_p(card: dict | None, tid: str) -> float | None:
    got = (((card or {}).get("predictions") or {}).get(tid) or {}).get("p")
    return float(got) if isinstance(got, (int, float)) and not isinstance(got, bool) else None


def _open_counts(d1) -> list[int] | None:
    """§1d 同格开出「热/平/冷」场数串（如 22/1/2，合计＝n）→ [热, 平, 冷]。"""
    text = str((d1 or {}).get("open") or "") if isinstance(d1, dict) else ""
    parts = text.split("/")
    try:
        got = [int(x) for x in parts]
    except ValueError:
        return None
    return got if len(got) == 3 else None


def model_combos(card: dict | None, near: dict | None, row: dict | None = None) -> dict | None:
    """一场的三组合信号 → {fav, mode, combos: {正平/正反/平反: {faces, model, market, diff, near, cell}}, best,
    upset_draw}。`card` 是局面卡（`situ-*.json` / `packet_situ` 的 card），`near` 是最像的 k 场，`row` 取
    §1d。没有局面卡或热门是平 → None。正平＝热门胜＋平、正反＝1−平、平反＝1−热门胜（模型、市场各算一遍）；
    best＝模型概率最大的组合（与市场同序时就是价格法）。"""
    if not isinstance(card, dict):
        return None
    fav = card.get("fav")
    fair = card.get("fair_c") or card.get("fair") or {}
    if fav not in _DOG_OF or not all(isinstance(fair.get(f), (int, float)) for f in FACES):
        return None
    mf, md = _situ_p(card, "fav_win"), _situ_p(card, "draw")
    kf, kd = float(fair[fav]), float(fair["1"])
    model = {"正平": None if mf is None or md is None else mf + md,
             "正反": None if md is None else 1 - md, "平反": None if mf is None else 1 - mf}
    market = {"正平": kf + kd, "正反": 1 - kd, "平反": 1 - kf}
    if isinstance(near, dict):
        from nutmeg.decision.s1_library import blind

        near = blind(near)           # F27 计数场的开出不进「最像 x/k」（k 只数没遮的）
    outcomes = (near or {}).get("outcomes") if isinstance(near, dict) else None
    k = sum(int(v) for v in (outcomes or {}).values()) if isinstance(outcomes, dict) else 0
    counts = _open_counts((row or {}).get("d1"))
    parts = {"正平": ("fav", "draw"), "正反": ("fav", "dog"), "平反": ("draw", "dog")}
    at = {"fav": 0, "draw": 1, "dog": 2}
    combos = {}
    for name in COMBOS:
        m = model[name]
        cell = None
        if counts is not None and sum(counts):
            cell = {"covered": sum(counts[at[x]] for x in parts[name]), "n": sum(counts)}
        combos[name] = {"faces": combo_faces(name, fav), "model": m, "market": market[name],
                        "diff": None if m is None else m - market[name],
                        "near": ({"covered": sum(int(outcomes.get(x) or 0) for x in parts[name]), "k": k}
                                 if k else None),
                        "cell": cell}
    ranked = [x for x in COMBOS if combos[x]["model"] is not None]
    best = max(ranked, key=lambda x: (combos[x]["model"], -COMBOS.index(x))) if ranked else None
    ud = _situ_p(card, "upset_draw")
    modes = {t: ((card.get("predictions") or {}).get(t) or {}).get("mode") for t in ("fav_win", "draw")}
    return {"fav": fav, "mode": modes, "combos": combos, "best": best,
            "upset_draw": ud, "upset_draw_market": kd / (1 - kf) if kf < 1 else None}


def situ_card(zucai_dir: Path | str, issue: str, no: str) -> dict | None:
    """期计数账用：`<期>-situ-m<场>.json`（局面卡侧车，出包前写的）。没有 → None。"""
    from nutmeg.decision.files import read_json

    doc = read_json(Path(zucai_dir) / f"{issue}-situ-m{no}.json", None)
    return doc if isinstance(doc, dict) else None


# —— 进球彩逐队倾向（2026-12-19 第二段：T8 固定做法）——————————————————————————————

JQC_TEAMS_FROM = 26188
"""这一期起 `final.jqc.matches` 每场必写逐队倾向（26187 由现行代码出包，旧字段照读）。"""
JQC_LEANS = ("0", "1", "2", "3+")
JQC_SCRIPTS = ("一边倒", "对攻", "闷局")
JQC_BASIS = ("attack", "defense", "lineup")
"""依据三项：`attack` 本队进攻产出、`defense` 对手防守、`lineup` 阵容（缺的写「缺」）。"""


def jqc_team_errors(jqc: dict, issue) -> list[str]:
    """逐队倾向：每场 `script`（一边倒/对攻/闷局）、`home_lean` / `away_lean`（0/1/2/3+）、
    `home_basis` / `away_basis`（{attack, defense, lineup}）。`JQC_TEAMS_FROM` 起必写；之前写了就查格式。"""
    out: list[str] = []
    must = str(issue).isdigit() and int(issue) >= JQC_TEAMS_FROM
    for i, m in enumerate(jqc.get("matches") or [], 1):
        if not isinstance(m, dict):
            continue
        has = any(k in m for k in ("script", "home_lean", "away_lean", "home_basis", "away_basis"))
        if not must and not has:
            continue
        tag = f"final.jqc 第 {i} 场"
        if m.get("script") not in JQC_SCRIPTS:
            out.append(f"{tag} script 只能是 {'/'.join(JQC_SCRIPTS)}（这场是一边倒、对攻还是闷局）")
        for side in ("home", "away"):
            if str(m.get(f"{side}_lean")) not in JQC_LEANS:
                out.append(f"{tag} {side}_lean 只能是 {'/'.join(JQC_LEANS)}（这队倾向进几个）")
            basis = m.get(f"{side}_basis")
            if not isinstance(basis, dict) or any(not str(basis.get(k) or "").strip() for k in JQC_BASIS):
                out.append(f"{tag} {side}_basis 要写 {'/'.join(JQC_BASIS)} 三项依据（缺的写「缺」）")
    return out


def jqc_vs_market(lean, dist) -> str | None:
    """逐队倾向对市场隐含分布（0/1/2/3+ 四格，和为 1）→「倾向 2 球：市场 31%；市场最像 1 球 38%」。"""
    lean = str(lean) if lean is not None else ""
    if lean not in JQC_LEANS or not isinstance(dist, list) or len(dist) != len(JQC_LEANS):
        return None
    try:
        probs = [float(x) for x in dist]
    except (TypeError, ValueError):
        return None
    mode = max(range(len(probs)), key=lambda i: probs[i])
    at = JQC_LEANS.index(lean)
    same = "，与市场最像的一格相同" if mode == at else f"；市场最像 {JQC_LEANS[mode]} 球 {probs[mode] * 100:.0f}%"
    return f"倾向 {lean} 球：市场 {probs[at] * 100:.0f}%{same}"


# —— 终审标记进样本表（Jun 2026-12-19：只记录，不启用）——————————————————————————

def sample_marks(packet: dict, no, *, legs: dict | None = None, deadline=None) -> dict | None:
    """决策样本表一行的 `final_review` 块（`experiments/decision_samples_build.py` 读）：T1 洞在谁、对手能不能抓、
    会放弃，T3 选的组合，T4 判读。旁车没有 `final` 或这场没写 → None。`prospective`＝包在停售前落盘
    （`built_at` 早于 `deadline`；任一缺 → None）。标签候选在 `s1_situations.FINAL_CANDIDATES`，**不进训练**。"""
    from nutmeg.decision.bj_time import parse_bj

    final = packet.get("final") if isinstance(packet, dict) else None
    if not isinstance(final, dict):
        return None
    no = str(int(no)) if str(no).strip().isdigit() else str(no)
    t1, t3, t4 = (_by_no(final.get(k)).get(no) or {} for k in ("t1", "t3", "t4"))
    if not (t1 or t3 or t4):
        return None
    row = _by_no(packet.get("rows")).get(no) or {}
    fav = fav_of(row, (legs or {}).get(no)) if row else None
    side = t1.get("hole_side")
    fav_side = {"3": "主", "0": "客"}.get(fav or "")
    hole_fav = (None if side not in HOLE_SIDES or fav_side is None
                else side in (fav_side, "两边"))
    basis = basis_items(t1.get("quit_basis"))
    choice = str(t3.get("choice") or "")
    combo = next((c for c in COMBOS if fav and combo_faces(c, fav) == choice), None)
    built, closes = parse_bj(packet.get("built_at")), parse_bj(deadline)
    return {"hole_side": side if side in HOLE_SIDES else None, "hole_in_fav": hole_fav,
            "catch": t1.get("catch") if t1.get("catch") in CATCH else None,
            "quit": bool(t1.get("quit")) and len(basis) >= QUIT_MIN_BASIS if t1 else None,
            "direct": t1.get("direct") or None, "t3_choice": choice or None, "t3_combo": combo,
            "t4_verdict": t4.get("verdict") if t4.get("verdict") in VERDICTS else None,
            "t4_crowd": t4.get("crowd") if t4.get("crowd") in CROWD else None,
            "t4_price": t4.get("price") if t4.get("price") in PRICE_MOVE else None,
            "prospective": None if built is None or closes is None else built < closes}


# —— 机械冲突扫描 ———————————————————————————————————————————————

def _final_face(final: dict, no: str) -> str | None:
    faces = ((final.get("sfc") or {}).get("faces") or {}) if isinstance(final, dict) else {}
    face = faces.get(no) if isinstance(faces, dict) else None
    return str(face) if face else None


def _by_no(block) -> dict[str, dict]:
    return {str(r.get("no")): r for r in block or [] if isinstance(r, dict) and r.get("no") is not None}


def mechanical_conflicts(final: dict | None, packet: dict, legs: dict, *,
                         d0_kept: dict[int, bool] | None = None,
                         latest_kept: dict[int, bool] | None = None) -> list[dict]:
    """机械扫一遍 → [{key, kind, no, text}]。终审模型要对每条在 `final.conflicts` 写两种读法与倾向。

    扫的项：默认动作对研究表态（分家）、终审 t1 的「对手能抓」对机械读法、Jun 读法对机器许可、
    终审胜负彩面对默认动作、终审任九留丢对初稿 D0、平局判读前两档对排平、规则翻车面对排除面、
    §1d |差| ≥10pp、「会放弃」只有一条依据、初稿两版（D0 与滚动最新版，`draft_d0`）九场不同。
    没写终审时只扫与终审无关的几项。"""
    final = final if isinstance(final, dict) else {}
    legs = legs if isinstance(legs, dict) else {}
    t1, t2 = _by_no(final.get("t1")), _by_no(final.get("t2"))
    kept_final = _renjiu_kept(final)
    out: list[dict] = []

    def add(kind: str, no: str, text: str) -> None:
        out.append({"key": f"m:{kind}:{no}", "kind": kind, "no": no, "text": text})

    for row in packet.get("rows") or []:
        no = str(row.get("no"))
        leg = legs.get(no)
        default = str(row.get("default") or "")
        flags = " ".join(str(x) for x in row.get("flags") or [])
        if "分家" in flags or "分家" in str(row.get("consistency") or ""):
            add("split", no, f"默认动作 {default or '缺'} 与研究表态分家")
        mine = t1.get(no) or {}
        mech = catch_mech(row, leg)
        if mine.get("catch") in CATCH and mech["catch"] != "不明" and mine["catch"] != mech["catch"]:
            add("catch", no, f"终审写对手{mine['catch']}抓，机械读法是{mech['catch']}（{mech['text']}）")
        if row.get("tier") in T2_TIERS:
            j = (t2.get(no) or {}).get("jun_read")
            if j not in JUN_READS:   # 终审还没写：先按 Jun 胆表默认读法亮出来
                j = jun_default(row)
            m = machine_single(row, leg)
            if j and _is_single_read(j) != m:
                add("licence", no, f"Jun 读法「{j}」，机器许可「{'可单' if m else '不可单'}」"
                                   f"（{(row.get('licence') or {}).get('label') or '缺'}）")
        face = _final_face(final, no)
        j2 = (t2.get(no) or {}).get("jun_read")
        if face and j2 in JUN_READS and ((j2 == "单" and len(face) != 1)
                                          or (j2 == "补平" and ("1" not in face or len(face) != 2))):
            add("t2face", no, f"胆表读法「{j2}」，终审胜负彩写 {face}")
        if face and default and default != "丢" and face != default:
            add("default", no, f"终审胜负彩 {face}，默认动作 {default}")
        if kept_final is not None and d0_kept:
            d0 = d0_kept.get(int(no))
            mine_kept = no in kept_final
            if d0 is not None and d0 != mine_kept:
                add("d0", no, f"初稿 D0 {'留' if d0 else '丢'}，终审任九 {'留' if mine_kept else '丢'}")
        dr = row.get("draw_read") if isinstance(row.get("draw_read"), dict) else {}
        if face and dr.get("tier") in ("最像平", "有明确平局理由") and "1" not in face:
            add("draw", no, f"平局判读「{dr['tier']}」，终审 {face} 排了平")
        rule = flip_rule(row, leg, mine)
        if face and rule["rule"] and rule["fav"] and len(face) == 2 and rule["rule"] not in face:
            add("flip", no, f"规则翻车面 {FACE_CN[rule['rule']]}（对手{rule['catch']}抓），终审 {face} 排掉了它")
        d1 = row.get("d1") if isinstance(row.get("d1"), dict) else {}
        if isinstance(d1.get("diff"), (int, float)) and abs(d1["diff"]) >= D1_FLAG_PP:
            add("d1", no, f"§1d 同格热门开 {d1.get('hot_pct')}% 对市场 {d1.get('p1')}%，差 {d1['diff']:+}pp")
        basis = basis_items(mine.get("quit_basis"))
        if mine.get("quit") and len(basis) < QUIT_MIN_BASIS:
            add("quit", no, f"「有一方会放弃」只有 {len(basis)} 条依据（要 ≥{QUIT_MIN_BASIS} 条才直接定单）")
    if final and d0_kept and _skeleton_gap(final, d0_kept):
        out.append({"key": "m:skeleton:-", "kind": "skeleton", "no": "-",
                    "text": _skeleton_gap(final, d0_kept)})
    if d0_kept and latest_kept and _versions_gap(d0_kept, latest_kept):
        out.append({"key": "m:draft_versions:-", "kind": "draft_versions", "no": "-",
                    "text": _versions_gap(d0_kept, latest_kept)})
    return out


def _versions_gap(d0_kept: dict[int, bool], latest_kept: dict[int, bool]) -> str | None:
    """初稿 D0 与滚动最新版的任九九场不同（2026-12-19）→ 一句；相同或不是九场 → None。"""
    d0 = {n for n, k in d0_kept.items() if k}
    latest = {n for n, k in latest_kept.items() if k}
    if len(d0) != 9 or len(latest) != 9 or d0 == latest:
        return None
    only_d0 = "、".join(str(n) for n in sorted(d0 - latest))
    only_new = "、".join(str(n) for n in sorted(latest - d0))
    return (f"初稿两版九场不同：D0 留场 {only_d0}、最新版换成场 {only_new}（差 {len(d0 - latest)} 场）："
            "选场骨架用哪一版")


def _renjiu_kept(final: dict) -> set[str] | None:
    tickets = (final.get("renjiu") or {}).get("tickets") if isinstance(final.get("renjiu"), dict) else None
    if not isinstance(tickets, list) or not tickets:
        return None
    kept: set[str] = set()
    for t in tickets:
        if isinstance(t, dict) and isinstance(t.get("faces"), dict):
            kept |= {str(no) for no in t["faces"]}
    return kept


def _skeleton_gap(final: dict, d0_kept: dict[int, bool]) -> str | None:
    """终审写的字典九场（`renjiu.dict_nine`）与 D0 九场差 ≥3 场 → 一句；否则 None。"""
    rj = final.get("renjiu") if isinstance(final.get("renjiu"), dict) else {}
    dict_nine = {str(x) for x in rj.get("dict_nine") or []}
    d0 = {str(n) for n, k in d0_kept.items() if k}
    if len(dict_nine) != 9 or len(d0) != 9:
        return None
    gap = len(d0 - dict_nine)
    if gap < 3:
        return None
    return f"初稿 D0 九场与字典九场差 {gap} 场：选场骨架用哪套"


def basis_items(value) -> list:
    """依据字段里有几条：列表逐条数（空的不算）；写成一句字符串只算 1 条，不按字数。"""
    items = value if isinstance(value, list | tuple) else [value]
    return [b for b in items if b is not None and str(b).strip()]


# —— 契约核对（packet-check 26187 起） ———————————————————————————————————

def _need(row: dict, keys: tuple[str, ...]) -> list[str]:
    return [k for k in keys if row.get(k) is None or row.get(k) == ""]


def validate(final, packet: dict, issue, *, legs: dict | None = None,
             zucai_dir: Path | str | None = None, d0_kept: dict[int, bool] | None = None,
             latest_kept: dict[int, bool] | None = None) -> list[str]:
    """→ 错误列表。`FINAL_FROM` 以前且没写 `final` → []（旧期不追溯；写了照核格式）。"""
    if final is None:
        return [f"缺 final（终审，{FINAL_FROM} 起必填；清单见 zucai-packet.md「终审」）"] if required(issue) else []
    if not isinstance(final, dict):
        return ["final 要写成对象"]
    legs = legs if isinstance(legs, dict) else {}
    errors: list[str] = []
    rows = {str(r["no"]): r for r in packet.get("rows") or []}
    nos = set(rows)

    t1 = _by_no(final.get("t1"))
    if set(t1) != nos:
        errors.append(f"final.t1 要 14 行逐场标记（缺 {','.join(sorted(nos - set(t1), key=int)) or '无'}）")
    for no, r in t1.items():
        miss = _need(r, ("hole_side", "hole_type", "catch", "catch_why"))
        if miss:
            errors.append(f"final.t1 场 {no} 缺 {'、'.join(miss)}")
        if r.get("hole_side") not in HOLE_SIDES + (None,):
            errors.append(f"final.t1 场 {no} hole_side 只能是 {'/'.join(HOLE_SIDES)}")
        if r.get("catch") not in CATCH + (None,):
            errors.append(f"final.t1 场 {no} catch 只能是 {'/'.join(CATCH)}")
        for key in ("dog_big_hole", "quit"):
            if not isinstance(r.get(key), bool):
                errors.append(f"final.t1 场 {no} {key} 要写 true/false")
        basis = basis_items(r.get("quit_basis"))
        if r.get("direct") and r.get("quit") and not r.get("dog_big_hole") and len(basis) < QUIT_MIN_BASIS:
            errors.append(f"final.t1 场 {no} 只凭「会放弃」直接定单要 ≥{QUIT_MIN_BASIS} 条独立依据（现 {len(basis)} 条）")

    want2 = {no for no, r in rows.items() if r.get("tier") in T2_TIERS}
    t2 = _by_no(final.get("t2"))
    if not want2 <= set(t2):
        errors.append(f"final.t2 缺 A/a/B/b 档场 {','.join(sorted(want2 - set(t2), key=int))}")
    for no, r in t2.items():
        if r.get("jun_read") not in JUN_READS:
            errors.append(f"final.t2 场 {no} jun_read 只能是 {'/'.join(JUN_READS)}")
        k = passed(rows.get(no) or {})
        basis = basis_items(r.get("override_basis"))
        if k is not None and k >= JUN_SINGLE_MIN and r.get("jun_read") != "单" and len(basis) < OVERRIDE_MIN_BASIS:
            errors.append(f"final.t2 场 {no} 条件 {k}/5 按 Jun 读法是单，推翻要 ≥{OVERRIDE_MIN_BASIS} 条独立依据（现 {len(basis)} 条）")

    want3 = {no for no, r in rows.items() if r.get("tier") in ("C", "D")}
    t3 = _by_no(final.get("t3"))
    if not want3 <= set(t3):
        errors.append(f"final.t3 缺 C/D 档场 {','.join(sorted(want3 - set(t3), key=int))}")
    for no, r in t3.items():
        miss = _need(r, ("hole", "choice"))
        if not isinstance(r.get("collapse"), bool):
            miss.append("collapse(true/false)")
        if miss:
            errors.append(f"final.t3 场 {no} 缺 {'、'.join(miss)}")
        combos = r.get("combos") if isinstance(r.get("combos"), dict) else {}
        for name in COMBOS:
            c = combos.get(name) if isinstance(combos.get(name), dict) else {}
            if c.get("strength") not in STRENGTH:
                errors.append(f"final.t3 场 {no} combos.{name}.strength 只能是 {'/'.join(STRENGTH)}")
            elif c.get("strength") != "缺" and not c.get("sources"):
                errors.append(f"final.t3 场 {no} combos.{name} 要写依据来源 sources")
        d1 = (rows.get(no) or {}).get("d1")
        if isinstance(d1, dict) and isinstance(d1.get("diff"), (int, float)) and abs(d1["diff"]) >= D1_FLAG_PP \
                and not str(r.get("d1_note") or "").strip():
            errors.append(f"final.t3 场 {no} §1d 差 {d1['diff']:+}pp，要写 d1_note（是不是档分错了）")
        if r.get("choice") and _faces({no: r.get("choice")}) is None:
            errors.append(f"final.t3 场 {no} choice 要写 310 顺序的面")

    t4 = _by_no(final.get("t4"))
    if set(t4) != nos:
        errors.append("final.t4 要 14 行叙事与一致性检查")
    for no, r in t4.items():
        for key, allowed in (("crowd", CROWD), ("price", PRICE_MOVE), ("verdict", VERDICTS)):
            if r.get(key) not in allowed:
                errors.append(f"final.t4 场 {no} {key} 只能是 {'/'.join(allowed)}")

    conflicts = final.get("conflicts")
    if not isinstance(conflicts, list):
        errors.append("final.conflicts 要写列表（人裁清单；没有冲突写 []）")
        conflicts = []
    have = set()
    for i, c in enumerate(conflicts, 1):
        if not isinstance(c, dict):
            errors.append(f"final.conflicts 第 {i} 项不是对象")
            continue
        have.add(str(c.get("key") or ""))
        miss = _need(c, ("key", "kind", "a", "a_basis", "b", "b_basis", "lean", "impact", "source"))
        if miss:
            errors.append(f"final.conflicts 第 {i} 项缺 {'、'.join(miss)}")
        if c.get("lean") not in LEANS + (None,):
            errors.append(f"final.conflicts 第 {i} 项 lean 只能是 a/b")
        if c.get("source") not in SOURCES + (None,):
            errors.append(f"final.conflicts 第 {i} 项 source 只能是 {'/'.join(SOURCES)}")
    for m in mechanical_conflicts(final, packet, legs, d0_kept=d0_kept, latest_kept=latest_kept):
        if m["key"] not in have:
            errors.append(f"人裁清单漏了机械冲突 {m['key']}（{m['text']}）")
    rulings = final.get("rulings", {})
    if not isinstance(rulings, dict):
        errors.append("final.rulings 要写对象（{冲突 key: {pick: a/b}}；没裁写 {}）")
    else:
        for key, r in rulings.items():
            if not isinstance(r, dict) or r.get("pick") not in LEANS:
                errors.append(f"final.rulings {key} 要写 {{pick: a/b}}")
            elif r.get("by") not in RULING_BY + (None, ""):
                errors.append(f"final.rulings {key} 的 by 只能是 {'/'.join(RULING_BY)} 或不写"
                              f"（不写＝Jun 亲裁），现为 {r.get('by')!r}")

    errors += pending_errors(final.get("pending"))
    errors += packet_swaps.errors(final)
    errors += gates_errors(final.get("gates"), zucai_dir=zucai_dir, issue=issue)

    adv = final.get("adversary")
    if not isinstance(adv, dict) or not adv.get("by") or not adv.get("at") or not isinstance(adv.get("items"), int):
        errors.append("final.adversary 要写独立反方复核 {by, at, items}（另起子 agent，只给分析包与终审）")
    elif adv["items"] != sum(1 for c in conflicts if isinstance(c, dict) and c.get("source") == "反方"):
        errors.append("final.adversary.items 与人裁清单里 source=反方 的条数不一致")

    sfc = final.get("sfc") if isinstance(final.get("sfc"), dict) else None
    cost = sfc_cost((sfc or {}).get("faces"))
    if cost is None:
        errors.append("final.sfc.faces 要写 14 场、310 顺序的面")
    elif cost["price"] > SFC_CAP_YUAN:
        errors.append(f"胜负彩定稿 ¥{cost['price']} 超过每期 ¥{SFC_CAP_YUAN}")
    if cost is not None and (bad := match_no_error(sfc["faces"], full=True)):
        errors.append(f"final.sfc.faces {bad}")
    if sfc is not None:
        if not isinstance(sfc.get("p"), (int, float)):
            errors.append("final.sfc.p 要写数（照抄 betslip preview-set）")
        if not str(sfc.get("why") or "").strip():
            errors.append("final.sfc.why 要写一句为什么是这张")

    rj = final.get("renjiu") if isinstance(final.get("renjiu"), dict) else None
    tickets = (rj or {}).get("tickets")
    if not isinstance(tickets, list) or not 1 <= len(tickets) <= RENJIU_MAX_TICKETS:
        errors.append(f"final.renjiu.tickets 要写 1–{RENJIU_MAX_TICKETS} 张")
        tickets = []
    total = 0
    for i, t in enumerate(tickets, 1):
        c = renjiu_cost((t or {}).get("faces") if isinstance(t, dict) else None)
        if c is None:
            errors.append(f"final.renjiu 第 {i} 张 faces 要写至少 9 场、310 顺序的面")
            continue
        total += c["price"]
        if bad := match_no_error(t["faces"], full=False):
            errors.append(f"final.renjiu 第 {i} 张 faces {bad}")
        if not isinstance(t.get("p"), (int, float)):
            errors.append(f"final.renjiu 第 {i} 张 p 要写数（照抄 betslip preview-set）")
    if total > RENJIU_CAP_YUAN:
        errors.append(f"任九定稿合计 ¥{total} 超过 ¥{RENJIU_CAP_YUAN}")
    if rj is not None:
        if rj.get("skeleton") not in ("D0", "字典"):
            errors.append("final.renjiu.skeleton 要写 D0 或 字典（选场骨架用哪套）")
        if not str(rj.get("why") or "").strip():
            errors.append("final.renjiu.why 要写一句")

    jqc = final.get("jqc")
    if not isinstance(jqc, dict):
        errors.append("final.jqc 要写进球彩节（四场进球判断；或 {missing: 原因}）")
    elif not str(jqc.get("missing") or "").strip():
        if not str(jqc.get("issue") or "").strip():
            errors.append("final.jqc.issue 要写进球彩期号（停售日是当天的那一期）")
        if len([m for m in jqc.get("matches") or [] if isinstance(m, dict) and m.get("read")]) != 4:
            errors.append("final.jqc.matches 要写四场、每场一句进球判断 read")
        if "cells" in jqc or "ticket" in jqc:
            errors.append("final.jqc 只出分析、不出票（Jun 2026-12-19），不写 cells / ticket")
        errors += jqc_team_errors(jqc, issue)

    if zucai_dir is not None:
        path = log_path(zucai_dir, str(issue))
        if not path.exists() or not path.stat().st_size:
            errors.append(f"缺终审留痕 {path.name}")
    return errors


PENDING_FIELDS = ("no", "what", "when", "veto")
PENDING_KNOWN = (True, False, "部分")


def pending_errors(pend: object) -> list[str]:
    """可选的 `final.pending`（停售前还要看的，26188 起）：{`at`, `rule`, `rows`: [{`no`, `what`, `when`,
    `before_close`（true/false/"部分"）, `veto`, `found`}]}。没写不报；写了结构不对报错。"""
    if pend is None:
        return []
    if not isinstance(pend, dict) or not isinstance(pend.get("rows"), list) or not pend["rows"]:
        return ["final.pending 要写 {at, rule, rows: [...]}，rows 至少一行（没有就别写这个字段）"]
    errors = []
    for i, r in enumerate(pend["rows"], 1):
        if not isinstance(r, dict):
            errors.append(f"final.pending 第 {i} 行要写对象")
            continue
        miss = [k for k in PENDING_FIELDS if not str(r.get(k) or "").strip()]
        if miss:
            errors.append(f"final.pending 第 {i} 行缺 {'、'.join(miss)}")
        if r.get("before_close") not in PENDING_KNOWN:
            errors.append(f"final.pending 第 {i} 行 before_close 只能是 true/false/\"部分\"")
    return errors


GATES = ("共享裸单", "同场共排", "张数上限", "承诺")
"""预审四道门（`final.gates.rows[].gate` 只认这四个名字，各一行，按这个顺序排版）。"""


def gates_errors(gates: object, *, zucai_dir: Path | str | None = None, issue: object = None) -> list[str]:
    """可选的 `final.gates`（预审四道门，2026-12-20）：没写不报；写了核结构——四个门名固定各一行、`pass` 与
    `brake` 是布尔、不过的门写 `where`；给了 `zucai_dir` 时 `source` 文件要在（相对 `<期>-tools/` 或 zucai 目录）。"""
    if gates is None:
        return []
    if not isinstance(gates, dict) or not isinstance(gates.get("rows"), list):
        return ["final.gates 要写 {at, brake, source, rows: [{gate, pass, where}]}（没有就别写这个字段）"]
    errors = []
    if not isinstance(gates.get("brake"), bool):
        errors.append("final.gates.brake 只能是 true/false（刹车帽生效没有）")
    if not str(gates.get("source") or "").strip():
        errors.append("final.gates.source 要写 preview-set 的输出文件")
    elif zucai_dir is not None:
        src = str(gates["source"]).strip()
        roots = (Path(zucai_dir) / f"{issue}-tools", Path(zucai_dir))
        if not any((r / src).is_file() for r in roots):
            errors.append(f"final.gates.source 找不到文件 {src}（相对 {issue}-tools/ 或 zucai 目录）")
    seen = []
    for i, r in enumerate(gates["rows"], 1):
        if not isinstance(r, dict):
            errors.append(f"final.gates 第 {i} 行要写对象")
            continue
        if r.get("gate") not in GATES:
            errors.append(f"final.gates 第 {i} 行 gate 只能是 {'/'.join(GATES)}")
        else:
            seen.append(r["gate"])
        if not isinstance(r.get("pass"), bool):
            errors.append(f"final.gates 第 {i} 行 pass 只能是 true/false")
        elif r["pass"] is False and not str(r.get("where") or "").strip():
            errors.append(f"final.gates 第 {i} 行不过，要写 where（破在哪一格）")
    if sorted(seen, key=GATES.index) != list(GATES):
        errors.append(f"final.gates 要四道门各一行：{'、'.join(GATES)}")
    return errors


def delegated(ruling: object) -> bool:
    """这条裁决是代裁（`by` = nutmeg-delegated）；`by` 缺或是 Jun → False。"""
    return isinstance(ruling, dict) and ruling.get("by") == RULING_BY_DELEGATED


def rulings_applied(final: dict) -> list[dict]:
    """人裁清单每条 + 裁决状态 → [{**conflict, ruled: bool, delegated: bool, pick: a/b, pick_text}]。

    `ruled` 含代裁；`delegated` 为真的是代裁（Jun 亲裁 = ruled 且非 delegated）。"""
    rulings = final.get("rulings") if isinstance(final.get("rulings"), dict) else {}
    out = []
    for c in final.get("conflicts") or []:
        if not isinstance(c, dict):
            continue
        r = rulings.get(str(c.get("key"))) if isinstance(rulings.get(str(c.get("key"))), dict) else None
        pick = (r or {}).get("pick") if (r or {}).get("pick") in LEANS else c.get("lean")
        ruled = r is not None and r.get("pick") in LEANS
        out.append({**c, "ruled": ruled, "delegated": ruled and delegated(r), "pick": pick,
                    "ruling_note": (r or {}).get("note"), "ruling_at": (r or {}).get("at")})
    return out


# —— 计数（26187 起，`retro tally auto` 机械算） ——————————————————————————————

def tallies(issue: str, packet: dict, legs: dict, results: list[str], *, source: str,
            zucai_dir: Path | str | None = None) -> list[dict]:
    """→ `issue_tallies.record` 的参数字典列表。

    - `final.jun_single` / `final.machine_single`：A/a/B/b 档里 Jun 读法读成单的场 / 机器许可可单的场，
      热门面（单面）开出 / 条；带市场预期。
    - `final.double`：终审胜负彩里的双，活 / 格（带市场预期）。
    - `final.lean` / `final.ruling`：人裁清单里写了两面（a_face / b_face）的条目，「我的倾向」那一面活 / 条，
      Jun 亲裁的条目按裁决那一面活 / 条（没裁的、代裁的不进 ruling）；`final.ruling_delegated`：代裁的条目按
      裁决那一面活 / 条（26187 起）。
    - `final.guide_model` / `final.guide_final` / `final.guide_price`：终审 T3 选了双的场，按本地决策模型
      信号最强的组合 / 终审选的组合 / 价格法（排价格最小面）各自活 / 格，带市场预期（局面卡读 `zucai_dir`
      下的 `situ-*.json`，读不到的场不进这三项）。
    - `flip_rule.orig` / `flip_rule.rule`：热门没赢的场（翻车场），研究原翻车面 / 规则翻车面写对 / 场。
    `FINAL_FROM` 以前或开奖串不是 14 场 → []。没有 `final` 时只记 flip_rule。"""
    from nutmeg.decision.zucai_official import VOID

    if not required(issue) or len(results) != 14:
        return []
    legs = legs if isinstance(legs, dict) else {}
    final = packet.get("final") if isinstance(packet.get("final"), dict) else None
    rows = [r for r in packet.get("rows") or [] if isinstance(r, dict) and str(r.get("no", "")).strip().isdigit()]
    t1 = _by_no((final or {}).get("t1"))
    t2 = _by_no((final or {}).get("t2"))

    def opened(no: str) -> str | None:
        got = results[int(no) - 1]
        return None if got == VOID else got

    out: list[dict] = []

    def rec(counter: str, cells: list[tuple[str, str, float | None]], empty: str, *,
            expect: bool = True) -> None:
        """cells: (场号, 留的面, 市场预期 0–1)；开奖作废的场已排除。"""
        hits = sum(opened(no) in face for no, face, _ in cells)
        exp = [x for _, _, x in cells if isinstance(x, (int, float))]
        note = "、".join(f"{no} {face} 开{opened(no)}{'✓' if opened(no) in face else '✗'}"
                         for no, face, _ in cells) or empty
        expected = sum(exp) if expect and cells and len(exp) == len(cells) else None
        if expect and cells and expected is None:
            note += "；市场预期缺"
        out.append({"counter": counter, "hits": hits, "total": len(cells), "expected": expected,
                    "note": note, "source": source})

    def p_of(row: dict, face: str) -> float | None:
        p = price(row, legs.get(str(int(row["no"]))))
        return sum(p[f] for f in face) / 100 if p else None

    if final is not None:
        jun, mach = [], []
        for row in rows:
            no = str(int(row["no"]))
            if row.get("tier") not in T2_TIERS or opened(no) is None:
                continue
            fav = fav_of(row, legs.get(no))
            if fav is None:
                continue
            j = t2.get(no) or {}
            if j.get("jun_read") == "单":
                face = str(j.get("face") or fav)
                jun.append((no, face, p_of(row, face)))
            if machine_single(row, legs.get(no)):
                mach.append((no, fav, p_of(row, fav)))
        rec("final.jun_single", jun, "本期 Jun 读法没有单")
        rec("final.machine_single", mach, "本期机器许可没有可单的场")
        faces = ((final.get("sfc") or {}).get("faces") or {}) if isinstance(final.get("sfc"), dict) else {}
        by_row = {str(int(r["no"])): r for r in rows}
        dbl = [(str(no), str(f), p_of(by_row[str(no)], str(f))) for no, f in faces.items()
               if len(str(f)) == 2 and str(no) in by_row and opened(str(no)) is not None]
        rec("final.double", sorted(dbl, key=lambda x: int(x[0])), "终审胜负彩没有双")
        lean, ruled, deleg = [], [], []
        for c in rulings_applied(final):
            no = str(c.get("no") or "")
            if not no.isdigit() or int(no) > 14 or opened(str(int(no))) is None:
                continue
            no = str(int(no))
            side = {"a": c.get("a_face"), "b": c.get("b_face")}
            if c.get("lean") in LEANS and side[c["lean"]]:
                lean.append((no, str(side[c["lean"]]), None))
            if c["ruled"] and side[c["pick"]]:
                (deleg if c["delegated"] else ruled).append((no, str(side[c["pick"]]), None))
        sfc = sfc_cost(faces)
        if sfc is not None:
            alive = sum(1 for no, f in faces.items() if opened(str(no)) is None or opened(str(no)) in str(f))
            out.append({"counter": "shape.final_sfc", "hits": int(alive == 14), "total": 1,
                        "expected": None, "note": f"{alive}/14", "source": source})
        tickets = [t for t in ((final.get("renjiu") or {}).get("tickets") or [])
                   if isinstance(t, dict) and renjiu_cost(t.get("faces")) is not None]
        if tickets:
            notes = []
            hit = 0
            for t in tickets:
                tf = {str(k): str(v) for k, v in t["faces"].items()}
                alive = sum(1 for no, f in tf.items() if opened(no) is None or opened(no) in f)
                # 任九九场复式：死的场数 ≤ 选场数−9 才中
                ok = len(tf) - alive <= len(tf) - 9
                hit += ok
                notes.append(f"{t.get('label') or '任九'} {alive}/{len(tf)}{'✓' if ok else '✗'}")
            out.append({"counter": "shape.final_rj", "hits": hit, "total": len(tickets),
                        "expected": None, "note": "；".join(notes), "source": source})
        gm, gf, gp = [], [], []
        for no, t in _by_no(final.get("t3")).items():
            choice = str(t.get("choice") or "")
            row = by_row.get(no)
            if len(choice) != 2 or row is None or not no.isdigit() or opened(no) is None or zucai_dir is None:
                continue
            sig = model_combos(situ_card(zucai_dir, issue, no), None, row)
            p = price(row, legs.get(no))
            if sig is None or sig["best"] is None or p is None:
                continue
            best = sig["combos"][sig["best"]]["faces"]
            low = min(FACES, key=lambda f: (p[f], -FACES.index(f)))
            price_keep = "".join(f for f in FACES if f != low)
            gm.append((no, best, p_of(row, best)))
            gf.append((no, choice, p_of(row, choice)))
            gp.append((no, price_keep, p_of(row, price_keep)))
        rec("final.guide_model", gm, "终审 T3 没有可核的双（或局面卡缺）")
        rec("final.guide_final", gf, "终审 T3 没有可核的双（或局面卡缺）")
        rec("final.guide_price", gp, "终审 T3 没有可核的双（或局面卡缺）")
        rec("final.lean", lean, "人裁清单没有可核的两面", expect=False)
        rec("final.ruling", ruled, "Jun 没裁或裁的条目没有可核的面", expect=False)
        rec("final.ruling_delegated", deleg, "没有代裁或代裁的条目没有可核的面", expect=False)
    orig, rule = [], []
    for row in rows:
        no = str(int(row["no"]))
        got = opened(no)
        fr = flip_rule(row, legs.get(no), t1.get(no))
        if got is None or fr["fav"] is None or got == fr["fav"]:
            continue
        if fr["orig"]:
            orig.append((no, fr["orig"], None))
        if fr["rule"]:
            rule.append((no, fr["rule"], None))
    rec("flip_rule.orig", orig, "本期没有可核的翻车场（热门都赢了或翻车面没写）", expect=False)
    rec("flip_rule.rule", rule, "本期没有可核的翻车场", expect=False)
    return out
