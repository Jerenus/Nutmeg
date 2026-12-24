"""研究 JSON → 判断层的入库桥 —— 把「转录 + 手工清洗」从每期的人工活里拿掉。

**Why.** `read_builder` 吃的是我手敲的 `judgment-v1`；而深研 agent 产出的
`<issue>-research-m<N>.json` 走的是另一条路——每期我在 `/tmp` 写一个 merge 脚本
把它搬进 legs-base，**零校验**。四期下来踩到的坑：

- agent 把叙述写进 `crash_markers`/`nondirectional_flags`（list-in-list），
  污染封闭词典，我每期手工挑出来塞进 note；
- 死亡三证的键名两套并存（`a_no_scoring_mechanism…` vs 裸 `a/b/c`），
  下游读不到就静默当 None；
- 三证 (c) 的**定义**在 agent 之间漂移：宪法口径是「正路完整度 PASS」（一条腿一个值），
  有的 agent 写成「价格证 fair<15%」（一个面一个值）→ 26128 场2 出现
  home/draw 为 true 而 away 为 false 的自相矛盾；
- 编码与正文相反：26128 场7 `q3b=false` 而同一份 summary 写「③b 的答案是『在』」；
- `information_asymmetry` 不在 `NONDIRECTIONAL_LEXICON` 里，agent 照写，
  下游只报一条淹没在 20 条 WARN 里的提示。

**本模块只做转录与一致性校验，绝不产生判断**（同 `read_builder`）：
它不改任何一场的面、不推断动作、不替 agent 改结论。它只回答两个问题——
「这份研究能不能被机器读」和「它有没有自相矛盾」。

**2026-10-26 起只有「缺核心」才拒收**（码表 `INTAKE_CODES`，一处定级）：q4 与旗行矛盾、
先例记法、confidence 缺失这类**形式矛盾**全部入库并打 `intake_warn` 标——26143/26147/26148
三期因 q4 形式矛盾被拒后手工绕行，Jun 定「更多样本是每期的财富」。原件照落、R1 照登记。

⛔**词典外的旗一律不阻断出票**，只被剥离进 note：agent 现场自命名一个旗如果能堵死
单选，那不是纪律是瘫痪（26103 一次冒出三个自造旗）。但**剥离必须留痕**，
否则等于静默丢证据。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from nutmeg.decision.legs_audit import (
    CRASH_MARKER_LEXICON,
    DIRECTIONAL_LEXICON,
    PRECEDENT_STATUSES,
    TEAM_TAG_LEXICON,
    TRACKING_TAG_LEXICON,
)
from nutmeg.decision.read_builder import NONDIRECTIONAL_LEXICON
from nutmeg.decision.research_lang import lang_of
from nutmeg.decision.situ_fields import read as read_situation_notes

FACE_KEYS = ("home", "draw", "away")
LICENSE_KEYS = (
    "q1_spine",
    "q2_route",
    "q3a_opponent_scores",
    "q3b_opponent_takes_points",
    "q4_no_context_flag",
    "q5_no_rotation_window",   # 2026-10-24 选填：欧战/杯赛后 ≤4 天且停售前无名单 → false
)
PROOF_KEYS = ("a", "b", "c")
HOLE_LOCATION_UNITS = frozenset(
    {"attack", "creation", "spine", "defense", "goalkeeper", "both", "none"}
)
HOLE_LOCATION_SIDES = frozenset({"home", "away", "both", "none"})
UNDERDOG_PATH_SIDES = frozenset({"home", "away"})
UNDERDOG_PATH_STRENGTHS = frozenset({"none", "weak", "real", "strong"})
MAX_TAG_LEN = 48
"""词典项都是短 snake_case 名；超过这个长度的几乎一定是叙述被写进了标签位。"""

_PROSE_MARKERS = {
    "q3a_opponent_scores": ("③a", "3a", "q3a"),
    "q3b_opponent_takes_points": ("③b", "3b", "q3b"),
    "q1_spine": ("①脊柱", "q1"),
    "q2_route": ("②正路", "q2"),
}
_AFFIRM = ("成立", "为真", "＝true", "=true", "答案是『在』", "答案是「在」", "判是", "true")
_DENY = ("不成立", "为假", "＝false", "=false", "判否", "判不成立", "false")



def _without_denials(window: str) -> str:
    """否定先认，认完从窗口里拿掉再找肯定：「不成立」里含「成立」，不拿掉的话每句否定都会
    同时算成肯定，「正文否定、编码肯定」这一面就永远标不出来（2026-11-25 修）。"""
    for word in sorted(_DENY, key=len, reverse=True):
        window = window.replace(word, " ")
    return window


# 英文研究（`lang: "en"`，2026-11-25 第 ② 块）：标记按整词、不分大小写；窗口按词数，到句末为止。
# 否定先认——「does not hold」里有 hold，认完否定把它从窗口里拿掉再找肯定。
_PROSE_MARKERS_EN = {
    "q3a_opponent_scores": ("q3a", "3a"),
    "q3b_opponent_takes_points": ("q3b", "3b"),
    "q1_spine": ("q1", "spine"),
    "q2_route": ("q2", "main line", "main route"),
}
PROSE_WINDOW_WORDS_EN = 8
_SENTENCE_END_EN = re.compile(r"[.;!?\n]")
_DENY_EN = re.compile(
    r"\b(?:does\s+not|doesn['’]t|do\s+not|don['’]t|did\s+not|didn['’]t|no\s+longer|cannot"
    r"|can['’]t|will\s+not|won['’]t|not|never)\s+holds?\b"
    r"|\bnot\s+intact\b|\bbroken\b|\bfails\b|=\s*false\b|\bfalse\b",
    re.IGNORECASE,
)
_AFFIRM_EN = re.compile(r"\bholds?\b|\bintact\b|=\s*true\b|\btrue\b", re.IGNORECASE)


INTAKE_CODES: dict[str, str] = {
    # ERROR ＝ 缺核心：机器读不了这份研究（整份不写入）。2026-10-26 Jun「更多样本是每期的财富」
    # 起，拒收只剩这一类；其余全是「形式类」→ 入库并打 `intake_warn` 标，原件照落、R1 照登记。
    "research_not_object": "ERROR",
    "missing_core": "ERROR",            # stance.face 不是 3/1/0（与 runner validate_stance 同口径）
    # WARN ＝ 形式类（曾经是 ERROR 的在注释里标 ↓）
    "anchor_integrity_enum": "WARN",    # ↓ 10-26
    "confidence_missing": "WARN",       # ↓ 10-26
    "confidence_range": "WARN",         # ↓ 10-26
    "tag_slot_not_array": "WARN",       # ↓ 10-26
    "tag_slot_nested": "WARN",          # ↓ 10-26
    "tag_slot_prose": "WARN",
    "tag_off_lexicon": "WARN",
    "directional_pair_shape": "WARN",   # ↓ 10-26
    "directional_face_bogus": "WARN",   # ↓ 10-26（该旗剥离进 note）
    "license_questions_type": "WARN",   # ↓ 10-26
    "q4_context_conflict": "WARN",      # ↓ 10-26：26143/26147/26148 三期手工绕行的那条
    "q4_false_no_flag": "WARN",
    "license_prose_mismatch": "WARN",
    "proof_c_inconsistent": "WARN",
    "proof_c_drift": "WARN",
    "dead_face_proofs_short": "WARN",   # ↓ 10-26（runner 自己仍会拒：见 research_runner 死面三证）
    "precedents_not_array": "WARN",     # ↓ 10-26
    "precedents_shape": "WARN",         # ↓ 10-26
    "precedents_status": "WARN",        # ↓ 10-26
    "precedents_absent_as_dead": "WARN",  # ↓ 10-26（C14 审计门 10-13 已删，豁免风险已不存在）
    "hole_location_enum": "WARN",
    "core_verdict_missing": "WARN",     # strength_balance.verdict 缺（09-26 前旧研究不追溯）
    "core_proofs_incomplete": "WARN",   # 三证不满三面（10-13→26 现役文件 86/215 如此）
    "underdog_path_missing": "WARN",
    "underdog_path_enum": "WARN",
    "market_read_normalized": "WARN",   # 10-26：stance.market_read 枚举外值已由 stance.py 归一
    "dead_face_downgraded": "WARN",     # 10-26：判死面三证 <3 → runner 改 alive，verdict_raw 留原值
    # 研究引用制（2026-10-27 探照灯 P1）：来源要能点开；只警告，分析包按「不可复核」读
    "source_url_missing": "WARN",       # 事实项答「是/有效选项」而 source 里没有 URL
    "event_source_no_url": "WARN",      # strength_balance.events[].source 没有 URL
    "sources_consulted_missing": "WARN",  # 研究员没列实际打开过的页面
    # 赛程必答两项（2026-12-15 Jun「让研究每场必答轮换和上一场」）：只标不拦，原件不动；
    # 「查不到」是明说了，不标；2026-12-15 前的旧写法上一场不标、轮换窗口没有这一键照标
    "schedule_prev_unanswered": "WARN",      # schedule.home_prev / away_prev 没答
    "schedule_rotation_unanswered": "WARN",  # schedule.home_rotation / away_rotation 没答
}
"""拒收/警告码表，**只在这一处**定级。`intake_warn` 就是一场里命中的 WARN 码集合。"""


@dataclass
class IntakeIssue:
    level: str          # ERROR | WARN
    match_no: int
    field: str
    message: str
    code: str = ""

    def __str__(self) -> str:
        icon = "❌" if self.level == "ERROR" else "⚠️"
        return f"{icon} 场{self.match_no} [{self.field}] {self.message}"


@dataclass
class IntakeResult:
    match_no: int
    leg: dict
    issues: list[IntakeIssue] = field(default_factory=list)
    stripped: list[str] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        return any(issue.level == "ERROR" for issue in self.issues)

    @property
    def intake_warn(self) -> list[str]:
        return sorted({issue.code or issue.field for issue in self.issues if issue.level == "WARN"})


def _issue(code: str, match_no: int, field: str, message: str) -> IntakeIssue:
    return IntakeIssue(INTAKE_CODES[code], match_no, field, message, code)


def normalize_proofs(raw: object) -> dict[str, dict[str, object]]:
    """死亡三证键名归一：`a_no_scoring_mechanism` / 裸 `a` 都规约成 `a`。

    两套键名并存是 agent 各写各的结果；下游按裸键读就把带后缀的那套静默读成 None，
    于是「三证 0/3」与「三证没填」长得一模一样。
    """
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict[str, object]] = {}
    for face, proofs in raw.items():
        if face not in FACE_KEYS or not isinstance(proofs, dict):
            continue
        normalized: dict[str, object] = {}
        for key, value in proofs.items():
            if key == "detail":
                normalized["detail"] = value
                continue
            head = str(key)[:1].lower()
            if head in PROOF_KEYS and head not in normalized:
                normalized[head] = value
        out[face] = normalized
    return out


def proof_count(proofs: dict[str, object]) -> int:
    return sum(1 for key in PROOF_KEYS if proofs.get(key) is True)


def _check_core(research: dict, *, match_no: int, issues: list[IntakeIssue]) -> None:
    """核心字段：只有 `stance.face` 缺/非法才拒（runner 的 validate_stance 本来就拒，这里不扩）；
    天平 verdict 与三证三面只打 WARN 码——现役文件四成三证不满三面，拒了等于砍样本。"""
    stance = research.get("stance")
    face = str((stance or {}).get("face", "")) if isinstance(stance, dict) else ""
    if face not in ("3", "1", "0"):
        issues.append(_issue(
            "missing_core", match_no, "stance",
            f"stance.face `{face or '缺'}` 不是 3/1/0 —— 没有表态面的研究机器读不了",
        ))
    balance = research.get("strength_balance")
    if not (isinstance(balance, dict) and balance.get("verdict")):
        issues.append(_issue(
            "core_verdict_missing", match_no, "strength_balance", "缺 strength_balance.verdict",
        ))
    proofs = research.get("death_three_proofs")
    if not (isinstance(proofs, dict) and all(f in proofs for f in FACE_KEYS)):
        issues.append(_issue(
            "core_proofs_incomplete", match_no, "death_three_proofs", "死亡三证不满三面",
        ))
    # runner validate_stance / 三证归一留下的痕（stance.py / research_runner._validate，10-26）
    if isinstance(stance, dict) and stance.get("market_read_raw") is not None:
        issues.append(_issue(
            "market_read_normalized", match_no, "stance",
            f"market_read `{stance['market_read_raw']}` 归一为 `{stance.get('market_read')}`",
        ))
    if isinstance(proofs, dict) and any(
        isinstance(v, dict) and v.get("verdict_raw") == "dead" for v in proofs.values()
    ):
        issues.append(_issue(
            "dead_face_downgraded", match_no, "death_three_proofs",
            "判死面三证不满 3 → 按 alive 入库（verdict_raw 留原值）",
        ))


def _check_hole_location(
    raw: object,
    *,
    match_no: int,
    issues: list[IntakeIssue],
) -> None:
    hole = raw if isinstance(raw, dict) else {}
    for key, allowed in (
        ("unit", HOLE_LOCATION_UNITS),
        ("side", HOLE_LOCATION_SIDES),
    ):
        value = hole.get(key)
        if value not in allowed:
            issues.append(
                _issue("hole_location_enum", match_no, "hole_location_uncontrolled",
                    f"hole_location.{key} `{value}` 不在闭合值域 {sorted(allowed)}",
                )
            )


def _check_underdog_path(
    balance: object,
    *,
    match_no: int,
    issues: list[IntakeIssue],
) -> None:
    """`strength_balance.underdog_path.{side,strength}` 必填（2026-10-19 Jun 定：翻车面标签
    进决策树样本）。只 WARN 不拒收；09-26 前没有 strength_balance 的旧研究不追溯。"""
    if not isinstance(balance, dict):
        return
    path = balance.get("underdog_path")
    if not isinstance(path, dict):
        issues.append(_issue(
            "underdog_path_missing", match_no, "underdog_path", "缺 strength_balance.underdog_path",
        ))
        return
    for key, allowed in (("side", UNDERDOG_PATH_SIDES), ("strength", UNDERDOG_PATH_STRENGTHS)):
        if path.get(key) not in allowed:
            issues.append(_issue("underdog_path_enum", match_no, "underdog_path",
                f"underdog_path.{key} `{path.get(key)}` 不在闭合值域 {sorted(allowed)}",
            ))


def _sanitize_tags(
    values: object,
    lexicon: frozenset[str],
    *,
    match_no: int,
    label: str,
    issues: list[IntakeIssue],
    stripped: list[str],
) -> list[str]:
    """留在词典里的原样保留；词典外的**剥离进 note 并留痕**，绝不静默丢。"""
    if values in (None, ""):
        return []
    if not isinstance(values, list):
        issues.append(_issue("tag_slot_not_array", match_no, label, "必须是数组"))
        return []
    kept: list[str] = []
    for item in values:
        if isinstance(item, list | dict):
            issues.append(
                _issue("tag_slot_nested", match_no, label,
                    f"标签位写进了嵌套结构 {str(item)[:40]}… —— "
                    "封闭词典只收短名，叙述请写 note",
                )
            )
            stripped.append(f"{label}: {str(item)[:120]}")
            continue
        text = str(item).strip()
        if len(text) > MAX_TAG_LEN:
            # 叙述已原样剥离进 note，不再整份驳回（strength-v2，2026-09-26 周六006/013）
            issues.append(
                _issue("tag_slot_prose", match_no, label,
                    f"标签位写进了叙述（{len(text)} 字）→ 已剥离进 note：{text[:40]}…",
                )
            )
            stripped.append(f"{label}: {text[:200]}")
            continue
        if text in lexicon:
            kept.append(text)
        else:
            issues.append(
                _issue("tag_off_lexicon", match_no, label,
                    f"`{text}` 不在封闭词典 → 已剥离进 note（不阻断出票）",
                )
            )
            stripped.append(f"{label}: {text}")
    return kept


def _sanitize_directional(
    values: object,
    *,
    match_no: int,
    issues: list[IntakeIssue],
    stripped: list[str],
) -> list[list[str]]:
    if values in (None, ""):
        return []
    if not isinstance(values, list):
        issues.append(_issue("directional_pair_shape", match_no, "directional_flags", "必须是数组"))
        return []
    kept: list[list[str]] = []
    for item in values:
        pair = item if isinstance(item, list | tuple) else (item, "1")
        if len(pair) != 2:
            issues.append(
                _issue("directional_pair_shape", match_no, "directional_flags",
                    f"方向性旗必须是 [旗名, 面] 二元组，实得 {str(item)[:40]}",
                )
            )
            continue
        name, face = str(pair[0]).strip(), str(pair[1]).strip()
        if name not in DIRECTIONAL_LEXICON:
            issues.append(
                _issue("tag_off_lexicon", match_no, "directional_flags",
                    f"`{name}` 不在封闭词典 → 已剥离进 note（C0 会再报一次）",
                )
            )
            stripped.append(f"directional_flags: {name}→{face}")
            continue
        if face not in ("3", "1", "0"):
            issues.append(
                _issue("directional_face_bogus", match_no, "directional_flags",
                    f"`{name}` 指向的面 `{face}` 不是 3/1/0 → 已剥离进 note",
                )
            )
            stripped.append(f"directional_flags: {name}→{face}")
            continue
        kept.append([name, face])
    return kept


def _check_license(
    license_questions: dict,
    dflags: list,
    ndflags: list,
    prose: str,
    *,
    match_no: int,
    issues: list[IntakeIssue],
    crash: list | None = None,
    lang: str = "zh",
) -> None:
    """④ 只数**情境旗**。

    出生事故 2026-09-18（26129）：本检查原来是 `bool(dflags) or bool(ndflags)`，
    把**方向性旗**也算进 ④，于是场5（只挂 anchor_shield_out）与场9（只挂
    league_draw_regime）两份完全合规的研究被判 ERROR 拒绝写入。RULEBOOK m-四问 的
    条文是：「情境旗（轮换/场地/次回合等**无方向旗**）与 **crash_markers**
    （C9 开季升班马/换帅刀）同样封牌照」——方向性旗归 C1/C2/C10 管，不进 ④。
    按错的口径，场6 的真矛盾（挂着 `opening_promoted_vs_paper` 却判 ④=true）
    反而和两条误报混在一起，人就会开始整批无视这条 ERROR。
    """
    has_context = bool(ndflags) or bool(crash or [])
    q4 = license_questions.get("q4_no_context_flag")
    if q4 is True and has_context:
        issues.append(
            _issue("q4_context_conflict", match_no, "license_questions",
                "④『无情境旗』判 true，但本场挂着情境旗/崩盘标记 —— 四问④与旗行直接矛盾",
            )
        )
    if q4 is False and not has_context:
        issues.append(
            _issue("q4_false_no_flag", match_no, "license_questions",
                "④判 false 却零旗；若依据是 C9 机理请写进 note，否则四问会被低估",
            )
        )
    if lang == "en":
        _check_license_prose_en(license_questions, prose, match_no=match_no, issues=issues)
        return
    for key, markers in _PROSE_MARKERS.items():
        coded = license_questions.get(key)
        if coded is None:
            continue
        for marker in markers:
            for hit in re.finditer(re.escape(marker), prose):
                window = prose[hit.end(): hit.end() + 24]
                denied = any(word in window for word in _DENY)
                affirmed = any(word in _without_denials(window) for word in _AFFIRM)
                if affirmed and not denied and coded is False:
                    issues.append(
                        _issue("license_prose_mismatch", match_no, "license_questions",
                            f"{key} 编码 false，正文却写「{marker}{window.strip()[:16]}」"
                            " —— 编码与正文可能相反，人工复核",
                        )
                    )
                    return
                if denied and not affirmed and coded is True:
                    issues.append(
                        _issue("license_prose_mismatch", match_no, "license_questions",
                            f"{key} 编码 true，正文却写「{marker}{window.strip()[:16]}」"
                            " —— 编码与正文可能相反，人工复核",
                        )
                    )
                    return


def _prose_window_en(prose: str, start: int) -> str:
    """标记之后、到句末为止的前 `PROSE_WINDOW_WORDS_EN` 个词。"""
    rest = prose[start:]
    end = _SENTENCE_END_EN.search(rest)
    words = (rest[: end.start()] if end else rest).split()
    return " ".join(words[:PROSE_WINDOW_WORDS_EN])


def _check_license_prose_en(
    license_questions: dict,
    prose: str,
    *,
    match_no: int,
    issues: list[IntakeIssue],
) -> None:
    """英文研究的「编码与正文相反」嗅探；与中文版一样只报第一处、只警告。"""
    for key, markers in _PROSE_MARKERS_EN.items():
        coded = license_questions.get(key)
        if coded is None:
            continue
        for marker in markers:
            pattern = rf"\b{re.escape(marker)}\b"
            for hit in re.finditer(pattern, prose, flags=re.IGNORECASE):
                window = _prose_window_en(prose, hit.end())
                denied = bool(_DENY_EN.search(window))
                affirmed = bool(_AFFIRM_EN.search(_DENY_EN.sub(" ", window)))
                if (affirmed and not denied and coded is False) or (
                    denied and not affirmed and coded is True
                ):
                    issues.append(
                        _issue("license_prose_mismatch", match_no, "license_questions",
                            f"{key} 编码 {str(coded).lower()}，正文却写「{marker} {window[:40]}」"
                            " —— 编码与正文可能相反，人工复核",
                        )
                    )
                    return


def _check_proofs(
    proofs: dict[str, dict[str, object]],
    anchor_integrity: str,
    dead_face: str | None,
    *,
    match_no: int,
    issues: list[IntakeIssue],
) -> None:
    c_values = {face: p.get("c") for face, p in proofs.items() if "c" in p}
    distinct = {value for value in c_values.values() if value is not None}
    if len(distinct) > 1:
        issues.append(
            _issue("proof_c_inconsistent", match_no, "death_three_proofs",
                f"三证(c) 在各面之间不一致 {c_values} —— (c) 的宪法口径是"
                "「正路完整度 PASS」，一条腿只有一个值；逐面不同说明用的是别的定义",
            )
        )
    canonical = anchor_integrity == "pass"
    for face, value in c_values.items():
        if value is not None and value is not canonical:
            issues.append(
                _issue("proof_c_drift", match_no, "death_three_proofs",
                    f"{face} 的 (c)={value} 与完整度 `{anchor_integrity}` 不符"
                    f"（应为 {canonical}）—— (c) 定义漂移，按完整度重读",
                )
            )
            break
    if dead_face and dead_face not in ("none", "—", ""):
        face = {"3": "home", "1": "draw", "0": "away"}.get(dead_face, dead_face)
        count = proof_count(proofs.get(face, {}))
        if count < 3:
            issues.append(
                _issue("dead_face_proofs_short", match_no, "structurally_dead_face",
                    f"宣告 `{dead_face}` 结构性死亡，但三证只成立 {count}/3 —— "
                    "死面必须三证齐；不齐只能叫「被削弱」",
                )
            )


_NO_PRECEDENT_PROSE = (
    "无——", "无先例", "不存在", "查无", "没有先例", "无任何",
    "未查到", "未找到", "无可用", "无同型", "零先例", "无法核实",
)
"""「查无先例」的措辞表。真正的 dead 先例描述的是一场**发生过的**比赛
（"2021 欧联,格拉茨风暴 1-1 平摩纳哥"），不会命中这些词。"""


_NO_PRECEDENT_PROSE_EN = ("no precedent", "none found", "not found", "no comparable")
"""英文研究的「查无先例」措辞（契约固定句式是 `No precedent found`）；比对前转小写。"""

_MATCH_EVIDENCE = re.compile(r"\d{4}[-年./]\d{1,2}")
"""一场**发生过的**比赛至少带得出年月。"""

_SCORE_EVIDENCE = re.compile(r"\d+\s*[-:：]\s*\d+")

_MONTH_EN = re.compile(
    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", re.IGNORECASE)
_YEAR_EN = re.compile(r"\b(?:19|20)\d{2}\b")
"""英文日期常写成「30 August 2022」：月份名 + 年份也算带得出年月。"""


def _reads_as_absent_en(desc: str) -> bool:
    """`_reads_as_absent` 的英文版：同一条判据（先看有没有一场真发生过的比赛），英文措辞表。"""
    dated = _MATCH_EVIDENCE.search(desc) or (_MONTH_EN.search(desc) and _YEAR_EN.search(desc))
    if dated and _SCORE_EVIDENCE.search(desc):
        return False
    low = desc.lower()
    return any(k in low for k in _NO_PRECEDENT_PROSE_EN)


def _reads_as_absent(desc: str) -> bool:
    """这条先例描述的是「查无先例」还是「有先例但载体已不在」？

    出生事故 2026-09-18（26129 场9）：原判据是「描述里出现过任一『查无』措辞」，
    于是这条**真先例**被误判——
    `["3", "2022-08-30 法乙 第戎 0-2 阿纳西（第戎主场）。载体判定：…前提卡明确
    「跨季同口径名单不可得/无可用跨季球员统计」，承载该结果的第戎球员已全部不在", "dead"]`
    ——命中的是**载体死亡理由**里的「不可得/无可用」，不是先例本身。
    误报会连累真错（同一期场6 的 ④ 矛盾）一起被整批无视。

    改判据：先看这条描述里有没有**一场真发生过的比赛**（年月 + 比分）。
    有 → 它就是先例，`dead` 合法；没有 → 再看措辞是否属于「查无」。
    """
    if _MATCH_EVIDENCE.search(desc) and _SCORE_EVIDENCE.search(desc):
        return False
    return any(k in desc for k in _NO_PRECEDENT_PROSE)


def _check_precedents(
    raw: object,
    *,
    match_no: int,
    issues: list[IntakeIssue],
    lang: str = "zh",
) -> list[list]:
    """先例三元组 (面, 描述, 状态)。**「查无先例」必须记 `none`，不是 `dead`。**

    出生事故 2026-09-17：agent 把"这个面根本没有同型先例"记成 `dead`
    （26128 场14：`["1","无——马拉卡纳同型对独立谷不存在 90' 平局先例","dead"]`），
    而 C14 的豁免看的正是 `dead` —— 于是**证据的缺席被当成了积极证据**。
    嗅探散文这件事只能发生在这座桥上，绝不能进审计门（门不听论证、也不读散文）。
    """
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        issues.append(_issue("precedents_not_array", match_no, "precedents", "必须是数组"))
        return []
    out: list[list] = []
    for item in raw:
        if not isinstance(item, list | tuple) or len(item) != 3:
            issues.append(_issue("precedents_shape", match_no, "precedents",
                f"先例必须是 [面, 描述, 状态] 三元组，实得 {str(item)[:40]}",
            ))
            continue
        face, desc, status = (str(x) for x in item)
        if status not in PRECEDENT_STATUSES:
            issues.append(_issue("precedents_status", match_no, "precedents",
                f"状态 `{status}` 不在词典（alive/dead/none）",
            ))
            continue
        if status == "dead" and (_reads_as_absent_en(desc) if lang == "en"
                                 else _reads_as_absent(desc)):
            issues.append(_issue("precedents_absent_as_dead", match_no, "precedents",
                f"「{desc[:28]}…」读起来是**查无先例**却记成 `dead`。"
                "死亡三证(b) 要的是「载体已不在阵」这个积极证据；"
                "「没查到」是证据的缺席，请记 `none`——"
                "记错会让 C14 的昂贵排除豁免凭空成立（26127 场3/场7）",
            ))
            continue
        out.append([face, desc, status])
    return out


def _research_stance(stance: object) -> dict | None:
    if not isinstance(stance, dict):
        return None
    return {key: stance.get(key) for key in ("face", "structure", "cover", "confidence")}


def _check_sources(research: dict, *, match_no: int, issues: list[IntakeIssue]) -> dict:
    """研究引用制（2026-10-27 P1）：来源账 + 三个只警告的码。10-27 抽查 112 份里 6 份带链接。"""
    from nutmeg.decision.research_sources import evidence_sources

    sources = evidence_sources(research)
    gap = sources["items_active"] - sources["items_with_url"]
    if gap > 0:
        issues.append(_issue("source_url_missing", match_no, "rubric.source",
                             f"事实项 {gap}/{sources['items_active']} 条来源无 URL（站点名不算）"))
    gap = sources["events"] - sources["events_with_url"]
    if gap > 0:
        issues.append(_issue("event_source_no_url", match_no, "strength_balance.events",
                             f"events {gap}/{sources['events']} 条来源无 URL"))
    if not sources["declared"]:
        issues.append(_issue("sources_consulted_missing", match_no, "sources_consulted",
                             "未列实际打开过的页面 sources_consulted"))
    return sources


def _check_schedule_answers(research: dict, *, match_no: int, issues: list[IntakeIssue]) -> dict:
    """赛程必答两项的作答情况（`fatigue_upset.schedule_answers`），没答的打 WARN。"""
    from nutmeg.decision.fatigue_upset import schedule_answers

    got = schedule_answers(research)
    for item, code, label in (("prev", "schedule_prev_unanswered", "上一场"),
                              ("rotation", "schedule_rotation_unanswered", "轮换窗口")):
        sides = [_SIDE_LABEL[side] for side in ("home", "away") if got[f"{side}_{item}"] == "没答"]
        if sides:
            issues.append(_issue(code, match_no, f"schedule.<side>_{item}",
                                 f"{'、'.join(sides)}没答{label}（查不到要写 not_found）"))
    return got


_SIDE_LABEL = {"home": "主队", "away": "客队"}


def intake(research: dict, leg: dict, *, match_no: int | None = None) -> IntakeResult:
    """一场研究 JSON → 可入库的 leg 字段 + 问题清单。**不改 faces、不产生判断。**

    `match_no` 是调用方从文件名 `-m<N>` 得到的场次：并集池 headless 研究不写 match_no
    （2026-09-28 全记成场0、写回互相覆盖），此时用它兜底。"""
    if not isinstance(research, dict):
        no = int(leg.get("match_no") or match_no or 0)
        return IntakeResult(
            match_no=no, leg=dict(leg),
            issues=[_issue("research_not_object", no, "research", "研究不是 JSON 对象")],
        )
    match_no = int(research.get("match_no") or leg.get("match_no") or match_no or 0)
    lang = lang_of(research)      # 散文嗅探按研究的语言分支；没有 `lang` 的旧文件按中文
    issues: list[IntakeIssue] = []
    stripped: list[str] = []
    _check_core(research, match_no=match_no, issues=issues)

    anchor_integrity = str(
        research.get("anchor_integrity")
        or research.get("favourite_integrity")
        or "unknown"
    )
    if anchor_integrity not in ("pass", "fail", "symmetric_damage", "unknown"):
        issues.append(
            _issue("anchor_integrity_enum", match_no, "anchor_integrity",
                f"`{anchor_integrity}` 不是 pass/fail/symmetric_damage/unknown",
            )
        )
        anchor_integrity = "unknown"

    confidence = research.get("confidence")
    try:
        confidence = int(confidence)
    except (TypeError, ValueError):
        issues.append(
            _issue("confidence_missing", match_no, "confidence", "缺 confidence（1-5）")
        )
        confidence = 3
    if not 1 <= confidence <= 5:
        issues.append(
            _issue("confidence_range", match_no, "confidence", f"confidence {confidence} 不在 1-5"
            )
        )
        confidence = 3

    dflags = _sanitize_directional(
        research.get("directional_flags"),
        match_no=match_no, issues=issues, stripped=stripped,
    )
    ndflags = _sanitize_tags(
        research.get("nondirectional_flags"), NONDIRECTIONAL_LEXICON,
        match_no=match_no, label="nondirectional_flags",
        issues=issues, stripped=stripped,
    )
    crash = _sanitize_tags(
        research.get("crash_markers"), CRASH_MARKER_LEXICON,
        match_no=match_no, label="crash_markers", issues=issues, stripped=stripped,
    )
    tracking = _sanitize_tags(
        research.get("tracking_tags"), TRACKING_TAG_LEXICON,
        match_no=match_no, label="tracking_tags", issues=issues, stripped=stripped,
    )
    team_tags = {}
    for side in ("home", "away"):
        team_tags[side] = _sanitize_tags(
            (research.get("team_tags") or {}).get(side), TEAM_TAG_LEXICON,
            match_no=match_no, label=f"team_tags.{side}",
            issues=issues, stripped=stripped,
        )

    license_questions = research.get("license_questions") or {}
    if not isinstance(license_questions, dict):
        issues.append(
            _issue("license_questions_type", match_no, "license_questions", "必须是对象")
        )
        license_questions = {}
    prose = " ".join(
        str(research.get(key, "") or "")
        for key in ("summary", "note", "weakest_face_note")
    ) + " " + str(license_questions.get("notes", "") or "")
    _check_license(
        license_questions, dflags, ndflags, prose,
        match_no=match_no, issues=issues, crash=crash, lang=lang,
    )

    proofs = normalize_proofs(research.get("death_three_proofs"))
    _check_proofs(
        proofs, anchor_integrity, research.get("structurally_dead_face"),
        match_no=match_no, issues=issues,
    )
    _check_hole_location(
        research.get("hole_location"), match_no=match_no, issues=issues
    )
    _check_underdog_path(
        research.get("strength_balance"), match_no=match_no, issues=issues
    )
    sources = _check_sources(research, match_no=match_no, issues=issues)
    schedule_answers = _check_schedule_answers(research, match_no=match_no, issues=issues)

    note =str(research.get("summary", "") or "")[:400]
    if stripped:
        note = (note + "｜【入库剥离】" + "；".join(stripped))[:900]

    merged = {
        **leg,
        "anchor_integrity": anchor_integrity,
        "confidence": confidence,
        "directional_flags": dflags,
        "nondirectional_flags": ndflags,
        # 两面分队的无方向旗说的是哪一队、依据哪一句（2026-12-22，只记录；旧研究是 None）
        "flag_sides": research.get("flag_sides"),
        # 三样新提问（2026-12-24，只给局面卡显示）：没填的格子记「缺」，不标、不拦
        "situation_notes": read_situation_notes(research),
        "crash_markers": crash,
        "tracking_tags": tracking,
        "team_tags": team_tags,
        "precedents": _check_precedents(
            research.get("precedents"), match_no=match_no, issues=issues, lang=lang
        ),
        "license_questions": {key: license_questions.get(key) for key in LICENSE_KEYS},
        "note": note,
        "_nominal": research.get("nominal_favourite") or research.get("anchor_side"),
        "_dead_face": research.get("structurally_dead_face"),
        "_hole": research.get("hole_location"),
        "_d3": proofs,
        # strength-v2：深研表态（C19 用）与强弱天平（原样转录，判断在主循环）
        "research_stance": _research_stance(research.get("stance")),
        "strength_balance": research.get("strength_balance"),
        # 判断 rubric r1（2026-10-02）：逐项答案原样转录，Read/语料/面板都从这里取
        "rubric": research.get("rubric"),
        # 研究引用制 / 覆盖门（2026-10-27）：原件带回抓结果就用原件的，否则现算；
        # coverage 只有 runner 算（要归一前的 rubric 项）
        "evidence_sources": research.get("evidence_sources") or sources,
        "coverage": research.get("coverage"),
        # 赛程必答两项的作答情况（2026-12-15）：答了 / 查不到 / 旧写法 / 没答
        "schedule_answers": schedule_answers,
    }
    result = IntakeResult(match_no=match_no, leg=merged, issues=issues, stripped=stripped)
    merged["intake_warn"] = result.intake_warn   # 形式类问题随腿入库，样本表/复盘按码筛
    return result


def format_report(results: list[IntakeResult]) -> str:
    """人读回执。**问题清单不折叠**——静默降级正是这条桥要消灭的东西。"""
    errors = sum(1 for r in results for i in r.issues if i.level == "ERROR")
    warns = sum(1 for r in results for i in r.issues if i.level == "WARN")
    lines = [
        f"研究入库：{len(results)} 场 ｜ {errors} ERROR ／ {warns} WARN"
        + ("  ⛔有 ERROR 的场次未写入" if errors else ""),
        "",
    ]
    for result in sorted(results, key=lambda r: r.match_no):
        leg = result.leg
        flags = "/".join(f"{n}→{f}" for n, f in leg["directional_flags"]) or "—"
        q3b = leg["license_questions"].get("q3b_opponent_takes_points")
        lines.append(
            f"  场{result.match_no:<3}{str(leg.get('name', ''))[:14]:16}"
            f"完整度={leg['anchor_integrity']:16}旗={flags:26}"
            f"③b={q3b}  conf={leg['confidence']}"
            + ("  ⛔未写入" if result.blocked else "")
        )
        for issue in result.issues:
            lines.append(f"      {issue}" + (f"  [{issue.code}]" if issue.code else ""))
    return "\n".join(lines)
