"""Prompt and input brief for one headless JCZQ match investigation.

语言参数 `lang`（2026-11-25 第 ② 块）：默认 `zh`，输出与加参数之前逐字相同；`en` 走
`research_prompt_en` 的英文契约与 `.claude/agents/jczq-match-analyst-en.md`。"""
from __future__ import annotations

from pathlib import Path

from nutmeg.decision.research_lang import check_lang
from nutmeg.decision.situ_fields import CONTRACT_ZH

_AGENTS_DIR = Path(__file__).resolve().parents[2] / ".claude" / "agents"
_AGENT_MD = _AGENTS_DIR / "jczq-match-analyst.md"
_AGENT_MD_EN = _AGENTS_DIR / "jczq-match-analyst-en.md"
# 英文定义文件顶上给 Jun 看的那行草稿标记：只留在文件里，不进发给模型的提示词
_DRAFT_MARK = "Draft for Jun's review"

CONTRACT_BASE = """
## 输出契约（硬约束）
只输出 JSON，不要任何前后缀文字。字段与足彩研究 JSON 完全一致：
{"name": str, "summary": str, "confidence": 1-5, "anchor_side": "home|away|none",
 "anchor_integrity": "pass|fail|symmetric_damage",
 "hole_location": {"unit": "attack|creation|spine|defense|goalkeeper|both|none",
     "side": "home|away|both|none", "priced_in": bool, "detail": str},
 "license_questions": {"q1_spine": bool, "q2_route": bool, "q3a_opponent_scores": bool,
                       "q3b_opponent_takes_points": bool, "q4_no_context_flag": bool,
                       "q5_no_rotation_window": bool|null},
 "death_three_proofs": {"home"|"draw"|"away": {"a_no_scoring_mechanism": bool,
     "b_precedent_carrier_gone": bool, "c_anchor_pass": bool, "proof_count": "n/3",
     "verdict": "alive|dead", "detail": str}},
 "directional_flags": [[flag, "3|1|0"]], "nondirectional_flags": [str],
 "flag_sides": {"two_way_instability"|"dressing_room_turmoil":
                {"side": "home|away|both", "basis": str}},
 "crash_markers": [str], "precedents": [["3|1|0", str, "alive|dead|none"]],
 "schedule": {"home_prev": {"date": "YYYY-MM-DD|not_found", "competition": str,
                            "kind": "league|cup|continental|national|not_found",
                            "rest_days": int|"not_found", "source": "URL ｜ 原句"},
              "away_prev": {同 home_prev},
              "home_rotation": {"window": "yes|no|not_found", "basis": str,
                                "source": "URL ｜ 原句"},
              "away_rotation": {同 home_rotation}, ...},
 "market_snapshot": {...},
 "stance": {"face": "3|1|0", "structure": "single|double|full", "cover": "3|1|0|null",
     "confidence": 1-5, "falsifier": "一句赛后可核验的作废条件",
     "why_not_market": "none|tilt_evidence|structure", "tilt": null,
     "alt_face": "3|1|0|null", "market_read": "agree|overpriced|underpriced|null"}}
"strength_balance": {"verdict": "home_clear|home_edge|even|away_edge|away_clear",
  "home_state": str, "away_state": str, "style_matchup": str, "tactical_scenarios": [str],
  "underdog_path": {"side": "home|away", "exists": bool, "routes": [str],
                    "strength": "none|weak|real|strong"},
  "events": [{"event": str, "side": "home|away", "direction": "up|down",
              "grade": "minor|moderate|major", "pp": int, "priced_in": bool, "source": str}]}
"sources_consulted": [{"url": "https://…", "site": str, "fetched_at": "ISO",
                       "used_for": ["F_absence_home", "events[0]", …]}],
"stop_rule": {"facts_covered": bool, "counter_searched": bool,
              "counter_note": "搜了什么反例/反方关键词、查到什么（一句）",
              "sources_verifiable": bool, "reason": "coverage|budget|dead_end"}
**研究引用制（2026-10-27）**：所有 `source` / `evidence` 一律写
**完整 URL（https://…）＋原句 ≤40 字**，格式 `URL ｜ 原句`；站点名、「据报道」、「官宣」不算来源
（赛后要能回到那一句）。`sources_consulted` 列你**实际打开过**的页面，每条事实的 URL 必须能在这里
找到；事后回抓失败只记录不拒收。
**停止规则（2026-10-27）**：三条都满足就**立即停止检索、输出 JSON**——
①事实层 7 题全部作答（弃权也是作答）
②针对你的表态**主动搜过一次反例**（反方关键词：对手复出/锚方伤情/上轮同类翻车），
结果写 `counter_note`
③来源可复核（≥3 个 URL、≥2 个站点）。
三条未满足而轮数将尽 → `reason="budget"`、查不到的写「未证实」；
确认查无可查 → `dead_end`。信息越厚不等于越准（26133、WorldCup Arena 2026），不要为凑字数多搜。
**stance.tilt 不用写（写 null）**：拨动由下面的 rubric 逐项派生，why_not_market 由代码改标。
stance.confidence 必须等于顶层 confidence。
宣告 dead 必须三证 3/3；查无先例记 none，不得当 dead。
旗、crash_markers、先例状态只写封闭词典里的短名；叙述写进 summary，不写进标签位。
flag_sides（2026-12-22，只加记录，不影响挂不挂旗）：nondirectional_flags 里有 two_way_instability 或
dressing_room_turmoil 时，写这面旗说的是哪一队（两队都有写 both）和一句依据（≤60 字，摘你已写进
events / home_state / away_state / summary 的事实）；没有这两面旗写 {}。
license_questions.q5_no_rotation_window（2026-10-24，26148 斯图加特欧冠后 3 天六换）：
锚方上一场是**欧战或杯赛**且距本场 ≤4 天、而本场名单在足彩停售前看不到 → false（轮换窗开着）；
锚方近 4 天无欧战/杯赛，或名单已官宣且主力齐 → true；拿不准写 null。只答事实，不推概率。
**赛程必答两项（2026-12-15，Jun「让研究每场必答轮换和上一场」）**：`schedule` 里主客各答，
四个键名固定——
①上一场 `home_prev` / `away_prev`：日期、赛事名、kind（league 联赛 / cup 国内杯赛 /
continental 欧战或洲际 / national 国家队）、到本场的休息天数（两场的日期相减）；
②轮换窗口 `home_rotation` / `away_rotation`：这一方在本场前后约 3–4 天内有没有欧战（洲际）或
杯赛——只算这两类，与许可 q5 同一口径，联赛（包括强强对话）不算；window 写 yes（是）/ no（否）/
not_found（查不到），basis 写依据（前一场、后一场各是什么赛事、隔几天）。
查不到的格子写 "not_found"，不留空、不省略；动机、旅行、密度等其他赛程信息照写在
schedule 的其他键里。
hole_location 语义绑定：attack = 破门端（中锋/射手）缺；creation = 组织端（前腰/组织核）缺；
spine = 后腰屏障格缺；defense = 中卫对缺；goalkeeper = 门将缺；
both = 攻防两端同时缺（对称崩塌）；none = 无结构性洞。
"premise_corrections"（选填）：[{"subject": "<brief 给的 store id>", "subject_type": "team",
  "field": "<画像笔记 key>", "given": "画像原文（画像为空写空串）", "correct": "你查到的事实",
  "evidence": "来源（站点+标题/URL）", "as_of": "YYYY-MM-DD",
  "supersedes": ["<被本条推翻的旧笔记 key>"], "confirms_coach": "<主帅名>" 或 false}]
只收**持久的实体事实**（现任主帅、联赛级别与位次、欧战/杯赛路径、长期伤缺/报销、
**本季实际中轴与防线**——谁是本季联赛常首发的门将、中卫、后腰、核心，带出场与首发数）；
本场伤停、状态、战意不写这里。画像里的中轴（squad_spine_*）、防线（defence_profile_*）条若
仍按上季或季前写（点了已离队、本季很少首发的人，或漏了本季常首发的人），新建同族带日期的 key
（如 squad_spine_2026_12_20、defence_profile_2026_12_20），correct 写本季实际名单与出场/首发数，
supersedes 写被它推翻的旧条 key——不要改写成 goalkeeper_*、squad_*、first_xi_* 这类本场名单 key，
那些会过期，旧的中轴、防线条照样留在画像里。
subject 只能用 brief 里给出的 store id（"store 无此队"的不写）；
field 纠正已有笔记就沿用它的 key，否则新建带日期的 key（如 coach_2026_10_08）；缺 evidence 的不收。
supersedes（选填）：新建的 key 推翻了画像里哪几条旧笔记，就写那几条的 key
（只能从 brief 画像里本队方括号中的键选）；只是补充或更新不算推翻，拿不准就不写。
confirms_coach 只在主帅记录（coach_<日期>）上写：仍是画像里那位主帅写主帅名，
已换人写 false，说不清就不写。
""".strip()
# 2026-12-24 新提问单独接在最后；上面旧字段的文字一字不动（F20、F27 等登记实验读它们）
RESEARCH_JSON_CONTRACT = f"{CONTRACT_BASE}\n{CONTRACT_ZH}"


def rubric_contract(lang: str = "zh") -> str:
    """判断 rubric r1（2026-10-02）：问题表从注册表生成，契约与代码不会漂移。"""
    from nutmeg.decision.rubric_items import RUBRIC_VERSION, question_table

    if check_lang(lang) == "en":
        from nutmeg.decision.research_prompt_en import rubric_contract_en

        return rubric_contract_en()

    return f"""
## ★判断 rubric（必答，version "{RUBRIC_VERSION}"）——Jev 形状：类型化问题、概率、可弃权、不解释
顶层字段 "rubric": {{"version": "{RUBRIC_VERSION}", "items": {{<id>: 答案}},
                "belief": {{"3": p, "1": p, "0": p}}}}
答案格式：noul → {{"p": 0–1 或 null, "source": "URL ｜ 原句≤40字", "captured_at": "ISO",
                 "note": str}}；
choice → {{"answer": 选项, "p": 该选项的概率, "source": "URL ｜ 原句≤40字",
           "captured_at": "ISO", "note": str}}。
规则：①一项只答一件事，不要把两件事合在一个来源里；②不知道就弃权（p=null / answer=unknown），
弃权永远合法；③标"必须带来源"的项，答是/有效选项而没有 source+captured_at 会被**强制改为弃权**，
不要把推断写成已确认；④事实层没有任何一项成立 → 拨动预算为 0（跟市场），结构层再多也不补分；
S_anchor_side=none（均势）→ 不拨动；⑤belief 是你自己对 3/1/0 的整体概率，只记账不进 belief。
问题表：
{question_table()}
""".strip()


def system_prompt(lang: str = "zh") -> str:
    if check_lang(lang) == "en":
        from nutmeg.decision.research_prompt_en import RESEARCH_JSON_CONTRACT_EN

        body = _AGENT_MD_EN.read_text(encoding="utf-8").split("---", 2)[-1]
        body = "\n".join(line for line in body.splitlines() if _DRAFT_MARK not in line)
        return f"{body.strip()}\n\n{RESEARCH_JSON_CONTRACT_EN}\n\n{rubric_contract('en')}"
    body = _AGENT_MD.read_text(encoding="utf-8").split("---", 2)[-1]
    return f"{body.strip()}\n\n{RESEARCH_JSON_CONTRACT}\n\n{rubric_contract()}"


SHAPE_RULE = (
    "画像里的「比赛形状」（象限）只作参考：量的是那支队的比赛两队合计，不是强弱。可以用它描述这场比赛怎么踢；"
    "不当选面、改面的依据，支持某一面的依据里不写它。"
)
"""Jun 2026-12-22 晚「四象限就作为参考吧」；画像里有这条笔记的场才出现。"""


def render_brief(*, code: str, leg: dict, profile_notes: dict, lang: str = "zh") -> str:
    if check_lang(lang) == "en":
        from nutmeg.decision.research_prompt_en import render_brief_en

        return render_brief_en(code=code, leg=leg, profile_notes=profile_notes)
    fair = leg["fair"]
    line = leg.get("hhad_line")
    lines = [
        (f"# {code}" if code.startswith("足彩") else f"# 竞彩 {code}")
        + f" · {leg['name']}" + (f"（{leg['competition']}）" if leg.get("competition") else ""),
        f"开球（北京）{leg['kickoff_bj']}",
        (
            "去水 fair 主/平/客 = "
            f"{fair['home'] * 100:.1f}% / {fair['draw'] * 100:.1f}% / "
            f"{fair['away'] * 100:.1f}%"
        ),
        f"让球线 {line}" if line is not None else "让球线 无",
        f"主队画像：{profile_notes.get('home') or '（无）'}",
        f"客队画像：{profile_notes.get('away') or '（无）'}",
        # 纠正要能落库（2026-10-08）：26136 十四场查出的主帅更替全留在 summary 散文里，
        # `zucai-premise-corrections` 一条都收不到——subject 必须是 store 的 team_id
        f"主队 store id：{profile_notes.get('home_id') or '（store 无此队）'}｜"
        f"客队 store id：{profile_notes.get('away_id') or '（store 无此队）'}",
        # 前提核实（2026-09-30）：09-28 研究把巴雷拉写成「可用」、伊萨克写成「齐整」，
        # 两条都能一次检索证伪——画像和名气都不是事实，主帅/名单/级别位次/欧战路径必须独立核实
        "必须独立核实（画像未提供或与你查到的事实相悖时以你查到的为准）："
        "现任主帅、本窗实际名单与官宣缺阵、联赛级别与位次、欧战/杯赛路径；"
        "不要按球队名气默认主力齐整。画像里被你证伪的前提，在 summary 首句写「前提纠正：…」，"
        "持久事实同时写进 premise_corrections（subject 用上面的 store id）。",
        *([SHAPE_RULE] if any("比赛形状" in (profile_notes.get(side) or "")
                              for side in ("home", "away")) else []),
        "只研究这一场；按输出契约只回 JSON。",
    ]
    return "\n".join(lines)
