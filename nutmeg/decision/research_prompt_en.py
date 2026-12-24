"""深研提示词的英文版（第 ② 块，设计 2026-11-25-research-english-design 4.1–4.2）。

与 `research_prompt.RESEARCH_JSON_CONTRACT` 逐段对应：结构、必填键、枚举、数值字段一个不改，只有
说明文字是英文；另加语言这一段（`lang` / `names_en`、自由文字用英文、引文保留原文、固定句式、
检索不限语言、固定词表）。改中文契约就同步改这里——`tests/decision/test_research_prompt_en.py`
逐个核对中文契约里的键与枚举在这边都在。

只在研究语言是 `en` 时用：开关 `NUTMEG_RESEARCH_LANG`，或试跑通道 `research run --lang en --trial`。
"""
from __future__ import annotations

from nutmeg.decision.research_runner import FIRST_MAX_TURNS, RETRY_MARKER
from nutmeg.decision.situ_fields import CONTRACT_EN

# 与 nutmeg.decision.glossary.TERMS 是同一批英文词（那边管回译，这边管分析员怎么写）；
# 两边不一致时 test_research_prompt_en 的词表守卫会红。这里多的是分组与给分析员的解释。
# 英文词取自 experiments/s1-translate-instructions.md 的「Fixed vocabulary」（与历史译文同一张表）；
# 第二栏是行话的一句解释，普通足球用语留空。
FIXED_VOCABULARY: tuple[tuple[str, str], ...] = (
    ("the home side / the away side", ""),
    ("favourite", ""),
    ("underdog", ""),
    ("upset", "the favourite fails to win"),
    ("anchor side", "the clearly stronger side, the one the judgement is anchored on"),
    ("spine", "a side's central axis: goalkeeper, centre-backs, main playmaker"),
    ("hole", "a weakness in a unit"),
    ("priced in / not priced in", "whether the market price already reflects it"),
    ("strength balance", "the comparison of the two sides' final strength for this match"),
    ("stance", "the one outcome you back, with its structure and falsifier"),
    ("collapse story", "the narrative that a side is falling apart"),
    ("1X2", ""),
    ("handicap", ""),
    ("handicap win / handicap draw / handicap loss", "the three outcomes of Sporttery's handicap"),
    ("over / under", ""),
    ("clean sheet", ""),
    ("rotation", ""),
    ("injuries and suspensions", ""),
    ("Sporttery (China Sports Lottery)", ""),
    ("Jingcai", "Sporttery's fixed-odds game on single matches"),
    ("Zucai (14-match pool)", ""),
    ("Renjiu", "pick any 9 of the 14 Zucai matches"),
    ("international odds", ""),
    ("de-vigged", "with the bookmaker's margin removed"),
    ("implied probability", ""),
    ("unconfirmed", ""),
    ("to be confirmed", ""),
)


def vocabulary_lines() -> str:
    return "\n".join(f"  - {term}" + (f" — {gloss}" if gloss else "")
                     for term, gloss in FIXED_VOCABULARY)


CONTRACT_BASE_EN = ("""
## Output contract (hard constraint)
Output JSON only, with no text before or after it. The fields are exactly those of the Zucai
research JSON, plus "lang" and "names_en":
{"lang": "en", "names_en": {"home": str, "away": str, "league": str},
 "name": str, "summary": str, "confidence": 1-5, "anchor_side": "home|away|none",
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
                            "rest_days": int|"not_found", "source": "URL | quote"},
              "away_prev": {same as home_prev},
              "home_rotation": {"window": "yes|no|not_found", "basis": str,
                                "source": "URL | quote"},
              "away_rotation": {same as home_rotation}, ...},
 "market_snapshot": {...},
 "stance": {"face": "3|1|0", "structure": "single|double|full", "cover": "3|1|0|null",
     "confidence": 1-5,
     "falsifier": "one sentence: a condition, checkable after the match, that voids the stance",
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
 "counter_note": "counter-examples / counter-side keywords searched, what was found (one sentence)",
 "sources_verifiable": bool, "reason": "coverage|budget|dead_end"}
**Language (this is the English-output contract)**:
- "lang" must be exactly "en". "names_en" is required: the usual English names of the home side,
  the away side and the competition (transliterate when there is no usual English name), all three
  non-empty. "name" is the match name copied unchanged from the first line of the brief (it may be
  Chinese); do not translate it.
- Every free-text value (summary, detail, falsifier, home_state, away_state, style_matchup,
  tactical_scenarios, routes, events[].event, schedule, counter_note, the rubric notes, the
  "correct" of premise_corrections, …) is written in English. Keys, enum values, closed-lexicon
  tags and store ids stay exactly as specified.
- Quotes from sources stay in their original language, exactly as on the page; never translate a
  quote.
- Fixed sentences: when you have falsified a premise given in the brief, the first sentence of
  summary is `Premise correction: …`; a fact you could not confirm is written `unconfirmed`; a
  precedent search with no result is written `No precedent found`.
- Search in whatever language has the best sources (English, the local language, Chinese). Do
  not search less on topics where Chinese sources are richer (China Sports Lottery rules, the
  Chinese Super League, J-League coverage) just because you write in English.
- The team profile notes in the brief may be in Chinese: read them as they are, write in English.
- Fixed vocabulary (always use these terms):
""" + vocabulary_lines() + """
**Citation rule (2026-10-27)**: every `source` / `evidence` is written as
**the full URL (https://…) + the original sentence, ≤40 characters**, in the form
`URL | original sentence`; a site name, "reportedly" or "officially announced" is not a source
(after the match one must be able to get back to that sentence). `sources_consulted` lists the
pages you **actually opened**, and the URL of every fact must be found there; a re-fetch that
fails afterwards is only recorded, not rejected.
**Stop rule (2026-10-27)**: once all three hold, **stop searching at once and output the JSON** —
(1) all 7 fact-layer questions are answered (abstaining counts as answering)
(2) you have **actively searched once for counter-evidence** against your own stance (counter-side
keywords: an opponent's player returning / an injury on the anchor side / an upset of the same
type in the previous round), with the result written in `counter_note`
(3) the sources can be re-checked (≥3 URLs, ≥2 sites).
If the three are not met and the turns are about to run out → `reason="budget"`, and write
`unconfirmed` for what you could not find; if you have confirmed there is nothing left to find →
`dead_end`. More information does not mean more accuracy (issue 26133, WorldCup Arena 2026); do
not search more just to add volume.
**stance.tilt is not to be written (write null)**: the tilt is derived item by item from the
rubric below, and why_not_market is relabelled by code.
stance.confidence must equal the top-level confidence.
Declaring a face dead requires all three proofs, 3/3; when no precedent is found record none — it
must not be treated as dead.
Flags, crash_markers and precedent statuses take only the short names in the closed lexicon;
narrative goes in summary, not in the tag slots.
flag_sides (2026-12-22; a record only, it does not affect whether a flag is raised): when
nondirectional_flags contains two_way_instability or dressing_room_turmoil, write which side that
flag is about (both if it is both sides) and a one-sentence basis (≤30 words, taken from a fact you
already wrote in events / home_state / away_state / summary); with neither flag write {}.
license_questions.q5_no_rotation_window (2026-10-24; issue 26148, Stuttgart made six changes 3 days
after a Champions League match):
the anchor side's previous match was a **European or cup match** no more than 4 days before this
one, and the line-up for this match cannot be seen before Zucai sales close → false (the rotation
window is open);
the anchor side has had no European / cup match in the last 4 days, or the line-up is officially
announced with the first-choice players all in → true; if unsure write null. Answer the fact
only; do not infer a probability.
**Two schedule items are mandatory (2026-12-15)**: in `schedule`, answer for both sides, with these
four key names fixed --
1. previous match `home_prev` / `away_prev`: date, competition name, kind (league / cup = domestic
cup / continental = European or other continental / national = national team), and rest days to
this match (difference of the two match dates);
2. rotation window `home_rotation` / `away_rotation`: does this side have a European (continental)
or cup match within roughly 3-4 days before or after this one -- only these two kinds count, the
same scope as license question q5; league matches (big league matches included) do not count --
window is yes / no / not_found, and basis gives the grounds (what the previous and next matches
are, and how many days apart).
Write "not_found" for anything you cannot find; never leave a field blank or omit it. Other schedule
facts (motivation, travel, congestion) still go under other keys of schedule.
hole_location semantics: attack = the finishing end (centre-forward / goalscorer) is missing;
creation = the creative end (attacking midfielder / main playmaker) is missing;
spine = the holding-midfield screen is missing; defense = the centre-back pairing is missing;
goalkeeper = the goalkeeper is missing;
both = missing at the attacking and the defensive end at once (symmetric collapse);
none = no structural hole.
"premise_corrections" (optional): [{"subject": "<a store id given in the brief>",
  "subject_type": "team", "field": "<profile note key>",
  "given": "the profile's original text, verbatim (empty string if the profile is empty)",
  "correct": "the fact you found",
  "evidence": "source (site + title / URL)", "as_of": "YYYY-MM-DD",
  "supersedes": ["<key of an old note this entry overturns>"],
  "confirms_coach": "<coach name>" or false}]
Only **lasting entity facts** are accepted (current head coach, league tier and position,
European / cup path, long-term injury absences / season-ending injuries, **this season's actual
spine and defence** — who regularly starts in the league this season in goal, at centre-back, in the
holding midfield and as the core, with appearances and starts);
this match's injuries and suspensions, condition and motivation do not go here. If the profile's
spine (squad_spine_*) or defence (defence_profile_*) note is still written from last season or
pre-season (it names players who have left or rarely start this season, or misses this season's
regular starters), create a new dated key in the same family (e.g. squad_spine_2026_12_20,
defence_profile_2026_12_20), write this season's actual names with appearances / starts in
correct, and list the old note's key in supersedes — do not file it under goalkeeper_*, squad_* or
first_xi_* match-squad keys: those expire and leave the old spine / defence note in the profile.
subject may only
be a store id given in the brief (no entry for a side shown as "not in store");
to correct an existing note reuse its key as field, otherwise create a new dated key (e.g.
coach_2026_10_08); entries without evidence are not accepted.
supersedes (optional): if the new key overturns old notes in the profile, list their keys (only keys
shown in square brackets in this side's brief profile); adding to or updating a note is not
overturning it; when unsure, leave it out. confirms_coach goes only on a head-coach record
(coach_<date>): the coach in the profile is still in charge → the coach's name;
a different coach → false; unclear → leave it out.
""").strip()
# 2026-12-24 新提问单独接在最后；上面旧字段的文字一字不动
RESEARCH_JSON_CONTRACT_EN = f"{CONTRACT_BASE_EN}\n{CONTRACT_EN}"


RETRY_NOTE_EN = (
    f"\n\n{RETRY_MARKER}: the previous attempt did not produce JSON within {FIRST_MAX_TURNS} "
    "turns. This time: at most 4 searches, then you must output the contract JSON; "
    "write `unconfirmed` for any field you cannot find, and do not keep searching."
)


def rubric_contract_en() -> str:
    """`research_prompt.rubric_contract` 的英文版：问题表仍从注册表生成（英文题面）。"""
    from nutmeg.decision.rubric_items import RUBRIC_VERSION, question_table

    return f"""
## ★Judgement rubric (must be answered, version "{RUBRIC_VERSION}")
Jev shape: typed questions, probabilities, abstention allowed, no explanations.
Top-level field "rubric": {{"version": "{RUBRIC_VERSION}", "items": {{<id>: answer}},
                "belief": {{"3": p, "1": p, "0": p}}}}
Answer format: noul → {{"p": 0–1 or null, "source": "URL | original sentence, ≤40 characters",
                 "captured_at": "ISO", "note": str}};
choice → {{"answer": option, "p": probability of that option,
           "source": "URL | original sentence, ≤40 characters",
           "captured_at": "ISO", "note": str}}.
Rules: (1) one item answers one thing only; do not merge two things into one source; (2) if you
do not know, abstain (p=null / answer=unknown) — abstaining is always legitimate; (3) for an item
marked as needing a source, a yes / effective-option answer without source + captured_at will be
**forcibly changed to an abstention**; do not write an inference as confirmed; (4) if no
fact-layer item holds → the tilt budget is 0 (follow the market), and no amount of structure-layer
answers makes up for it; S_anchor_side=none (level) → no tilt; (5) belief is your own overall
probability for 3/1/0; it is only recorded and does not enter belief.
Question table:
{question_table(lang="en")}
""".strip()


def render_brief_en(*, code: str, leg: dict, profile_notes: dict) -> str:
    """`research_prompt.render_brief` 的英文版：同样的事实、同样的顺序，标签与指令是英文。
    对阵名、赛事名、场次编号、画像是数据，原样给。"""
    fair = leg["fair"]
    line = leg.get("hhad_line")
    profile = "profile (may be in Chinese — read it as it is, write in English)"
    lines = [
        (f"# Zucai {code.removeprefix('足彩')}" if code.startswith("足彩")
         else f"# Jingcai {code}")
        + f" · {leg['name']}" + (f" ({leg['competition']})" if leg.get("competition") else ""),
        f"Kick-off (Beijing time) {leg['kickoff_bj']}",
        (
            "De-vigged fair home/draw/away = "
            f"{fair['home'] * 100:.1f}% / {fair['draw'] * 100:.1f}% / "
            f"{fair['away'] * 100:.1f}%"
        ),
        f"Handicap line {line}" if line is not None else "Handicap line: none",
        f"Home side {profile}: {profile_notes.get('home') or '(none)'}",
        f"Away side {profile}: {profile_notes.get('away') or '(none)'}",
        f"Home side store id: {profile_notes.get('home_id') or '(not in store)'} | "
        f"Away side store id: {profile_notes.get('away_id') or '(not in store)'}",
        "You must verify independently (where the profile gives nothing, or contradicts what you "
        "find, what you find prevails): the current head coach, the actual squad for this window "
        "and officially announced absences, the league tier and position, the European / cup "
        "path; do not assume a full-strength first team because of a team's reputation. For any "
        "premise in the profile that you have falsified, make `Premise correction: …` the first "
        "sentence of summary, and also write lasting facts into premise_corrections (subject = "
        "the store id above).",
        *(["The 比赛形状 (match shape, 象限) note in a profile is for reference only: it "
           "measures both teams combined in that club's matches, not strength. You may use it to "
           "describe how this match is likely to be played; it is not a basis for choosing or "
           "changing an outcome, so leave it out of the basis for any outcome."]
          if "比赛形状" in f"{profile_notes.get('home')}{profile_notes.get('away')}" else []),
        "Research this match only; reply with JSON only, as the output contract says.",
    ]
    return "\n".join(lines)
