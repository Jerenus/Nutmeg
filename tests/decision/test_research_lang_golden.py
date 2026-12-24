"""第 ② 块（深研改用英文写）的护栏：默认语言（中文）路径一个字节都不许变。

金值取自 2026-11-25 加语言参数之前的代码；改中文提示词、契约、简报或问题表是另一件事，
要改就连同这里的金值一起改，并说明为什么。"""
import hashlib

from nutmeg.decision.research_prompt import (
    CONTRACT_BASE,
    RESEARCH_JSON_CONTRACT,
    render_brief,
    rubric_contract,
    system_prompt,
)
from nutmeg.decision.research_prompt_en import CONTRACT_BASE_EN, RESEARCH_JSON_CONTRACT_EN
from nutmeg.decision.research_runner import RETRY_NOTE
from nutmeg.decision.rubric_items import items_markdown, question_table
from nutmeg.decision.situ_fields import CONTRACT_EN, CONTRACT_ZH

# 2026-12-15 改过一次（Jun「让研究每场必答轮换和上一场」）：契约 `schedule` 写出四个固定键
# home_prev / away_prev / home_rotation / away_rotation 并加「赛程必答两项」一段，
# 分析员定义的赛程一行加同一句；rubric、问题表、brief、重试提示没动。
# 同日再改一次（Jun「只算欧战和杯赛」）：轮换窗口去掉「强强对话」，与许可 q5 同一口径。
# 同日第三次（Jun「研究纠正画像时写明推翻了哪条旧笔记」）：premise_corrections 加选填
# supersedes / confirms_coach 两个字段与三行说明；rubric、问题表、brief、重试提示没动。
# 2026-12-19（分支提案，待 Jun 定）：premise_corrections 的可纠正项加「本季实际中轴与防线」，并写明
# 用同族带日期新 key 加 supersedes、不改写成会过期的名单 key（季前种子中轴条四个月没换掉）；
# rubric、问题表、brief、重试提示没动。
# 2026-12-22：契约加 `flag_sides`（更衣室动荡 / 两头不稳两面旗说的是哪一队、一句依据；只加记录，
# 不改挂旗标准）；rubric、问题表、brief、重试提示没动。
# 2026-12-24（Jun「研究加三样新提问，等 26189 停售后再上」）：契约末尾接一段 `situation_notes`；
# 旧契约原文搬进 CONTRACT_BASE，一个字节没变（CONTRACT_SHA 还是 12-22 的值），英文同样锁住。
SYSTEM_PROMPT_SHA = "ee778ad7481c631d9d928c65ddec27a143f798c82d6ef49809b8f7c212cdfe9a"
RUBRIC_CONTRACT_SHA = "8e43863efdaed81853ed034f5f82bc9efee7fbfdccff3ebc28bdbbd62b91eab3"
CONTRACT_BASE_EN_SHA = "e043d928bee08ae9765087fb8e4298165389b21ed2ed6f95939a021ef7995c85"
CONTRACT_SHA = "707baf63b351356b9c62227fea35b109aa018c55955918c03ec65dbc0325fb3e"
QUESTION_TABLE_SHA = "41d91d14f2cac1a6a9f776d9c243bc09ca8acb19324c6ac05a693e857ab5dc47"
ITEMS_MARKDOWN_SHA = "a88a53cda30381a2d57f7ab0ff1898538a5c8eb9cf18dc8f42b2734ba125d4cd"
RETRY_NOTE_GOLDEN = (
    "\n\n⚠️RETRY-AFTER-MAX-TURNS：上一次在 24 轮内没有产出 JSON。这次：最多 4 次检索，"
    "然后必须输出契约 JSON；查不到的字段写「未证实」，不要继续搜。"
)
_TAIL = (
    "必须独立核实（画像未提供或与你查到的事实相悖时以你查到的为准）：现任主帅、本窗实际名单与"
    "官宣缺阵、联赛级别与位次、欧战/杯赛路径；不要按球队名气默认主力齐整。画像里被你证伪的前提，"
    "在 summary 首句写「前提纠正：…」，持久事实同时写进 premise_corrections"
    "（subject 用上面的 store id）。\n只研究这一场；按输出契约只回 JSON。"
)
JCZQ_LEG = {"name": "科莫-雅典AEK", "competition": "欧冠",
            "kickoff_bj": "2026-11-25T04:00:00+08:00",
            "fair": {"home": 0.743, "draw": 0.154, "away": 0.103}, "hhad_line": -1}
JCZQ_NOTES = {"home": "高位逼抢；主帅法布雷加斯", "away": "", "home_id": "ita-como"}
JCZQ_BRIEF_GOLDEN = (
    "# 竞彩 周二006 · 科莫-雅典AEK（欧冠）\n开球（北京）2026-11-25T04:00:00+08:00\n"
    "去水 fair 主/平/客 = 74.3% / 15.4% / 10.3%\n让球线 -1\n"
    "主队画像：高位逼抢；主帅法布雷加斯\n客队画像：（无）\n"
    "主队 store id：ita-como｜客队 store id：（store 无此队）\n" + _TAIL
)
ZUCAI_LEG = {"name": "朗斯-里尔", "competition": "法甲",
             "kickoff_bj": "2026-10-10T02:45:00+08:00",
             "fair": {"home": 0.39, "draw": 0.26, "away": 0.35}}
ZUCAI_BRIEF_GOLDEN = (
    "# 足彩26136-06 · 朗斯-里尔（法甲）\n开球（北京）2026-10-10T02:45:00+08:00\n"
    "去水 fair 主/平/客 = 39.0% / 26.0% / 35.0%\n让球线 无\n"
    "主队画像：（无）\n客队画像：（无）\n"
    "主队 store id：（store 无此队）｜客队 store id：（store 无此队）\n" + _TAIL
)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_default_system_prompt_is_byte_identical_to_the_chinese_golden():
    assert _sha(system_prompt()) == SYSTEM_PROMPT_SHA
    assert _sha(CONTRACT_BASE) == CONTRACT_SHA


def test_situation_notes_are_appended_and_the_old_wording_is_untouched_in_both_languages():
    """旧字段的定义改一个字都会悄悄改掉 F20、F27、F21/F22 的分组；新提问只许接在后面。"""
    assert _sha(CONTRACT_BASE) == CONTRACT_SHA
    assert _sha(CONTRACT_BASE_EN) == CONTRACT_BASE_EN_SHA
    assert RESEARCH_JSON_CONTRACT == f"{CONTRACT_BASE}\n{CONTRACT_ZH}"
    assert RESEARCH_JSON_CONTRACT_EN == f"{CONTRACT_BASE_EN}\n{CONTRACT_EN}"


def test_default_rubric_contract_and_question_table_are_byte_identical_to_the_golden():
    assert _sha(rubric_contract()) == RUBRIC_CONTRACT_SHA
    assert _sha(question_table()) == QUESTION_TABLE_SHA
    assert _sha(items_markdown()) == ITEMS_MARKDOWN_SHA


def test_default_brief_is_byte_identical_to_the_chinese_golden_for_both_channels():
    assert render_brief(code="周二006", leg=JCZQ_LEG, profile_notes=JCZQ_NOTES) \
        == JCZQ_BRIEF_GOLDEN
    assert render_brief(code="足彩26136-06", leg=ZUCAI_LEG, profile_notes={}) \
        == ZUCAI_BRIEF_GOLDEN


def test_retry_note_is_byte_identical_to_the_chinese_golden():
    assert RETRY_NOTE == RETRY_NOTE_GOLDEN


def test_explicit_zh_gives_the_same_bytes_as_the_default():
    assert _sha(system_prompt(lang="zh")) == SYSTEM_PROMPT_SHA
    assert _sha(rubric_contract(lang="zh")) == RUBRIC_CONTRACT_SHA
    assert _sha(question_table(lang="zh")) == QUESTION_TABLE_SHA
    assert render_brief(code="周二006", leg=JCZQ_LEG, profile_notes=JCZQ_NOTES, lang="zh") \
        == JCZQ_BRIEF_GOLDEN
