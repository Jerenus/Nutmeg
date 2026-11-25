"""展现层译回中文（第 ③ 块 ③-1，2026-11-25）。

设计：`docs/superpowers/specs/2026-11-25-presentation-zh-design.md`。

英文是记录，中文只是它的一种显示：研究文件（`lang: "en"`）里给人看的自由文字译一次，存进旁车
`zh-<场次>.json` / `<期>-zh-m<N>.json`；显示时按**英文整串的指纹**查中文，查不到就显示英文原文
并标「未译」。研究原件一个字不动；译文不进任何判断、校验、样本或模型输入。

本模块只有：挑出要译的串、译一份研究并做机械核对、查表、截断。接到各出口是 ③-4 的事；
开关 `NUTMEG_PRESENT_TRANSLATE` 默认关，关着时没有任何地方会调这里的翻译。
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from nutmeg.decision import glossary
from nutmeg.decision.bj_time import BJ
from nutmeg.decision.claude_models import model_label, reader_model, run_claude

# ── 哪些串要译 ──────────────────────────────────────────────────────────────

SKIP_SUBTREES = frozenset({
    "evidence_sources", "sources_consulted", "coverage",              # 取证与覆盖的台账
    "rubric_missing", "rubric_notes", "stance_notes",                 # 系统自己写的备注
    "names_en",                                                       # 名字走名字表，不走译者
    "raw_output", "error", "attempt_errors",                          # 失败件里的运行记录
})
"""这些键下面整块不看。"""
SKIP_KEYS = frozenset({"name", "lang", "model", "captured_at", "version", "source", "sources",
                       "evidence", "url", "site", "fetched_at", "kickoff_local", "proof_count"})
"""这些键的值不是正文（标识、时间、出处）。"""
MIN_ZH_SHARE = 0.6
"""「已经是中文」的线：汉字数 ÷（汉字数 + 英文小写词的字母数）。人名、队名、代号（Kean、AEK、
q2）不算英文——中文研究里本来就夹着它们；算的是 the、spine、intact 这种没译的词。"""
_CODE_WORDS = frozenset({"had", "hhad", "pp", "vs"})
"""小写的代号，不算没译的英文词。"""
_URL = re.compile(r"https?://[^\s｜，。；、）》」]+")
_CITATION = re.compile(r"https?://[^\s｜]+\s*｜\s*.*?(?=[；;。\n)）]|\.\s|$)", re.DOTALL)
"""正文里夹的引文「网址 ｜ 原句」：原句取到第一个分号、句号、右括号或换行为止（宁短勿长——取短了
只是少要求几个字原样保留，取长了会把后面的正文也当成不许译的引文）。"""
_SITE = re.compile(r"[A-Za-z0-9\-]+(?:\.[A-Za-z]{2,})+")
_QUOTED = re.compile(r"「[^」]*」|『[^』]*』|“[^”]*”|‘[^’]*’|\"[^\"]*\""
                     r"|(?<![A-Za-z])'[^']{3,}'(?![A-Za-z])")
"""引号里的话（多是照录的外文原话）：算「是不是中文」和长度比时不计。"""
_ENUM = re.compile(r"[A-Za-z0-9_\-./:%+]+")
_CJK = re.compile(r"[\u4e00-\u9fff]")
_LETTER = "A-Za-z\u00c0-\u024f"
_LATIN_RUN = re.compile(rf"[{_LETTER}]{{2,}}")
_WORDISH = re.compile(rf"[{_LETTER}0-9_]+")


def citations(text: str) -> list[str]:
    """串里的引文段（「网址 ｜ 原句」），按出现顺序。"""
    return [found.group(0).rstrip() for found in _CITATION.finditer(text)]


def _prose_part(text: str) -> str:
    """去掉引文段、网址、站名（golazo.ro）之后剩下的正文——出处是证据，不参加「是不是英文」
    「数字在不在」这些判断。"""
    return _SITE.sub(" ", _URL.sub(" ", _CITATION.sub(" ", text)))


def _lower_words(text: str) -> list[str]:
    """英文小写词（两个字母以上）。带下划线或数字的记号（`coach_debut`、`q2`、29th）是代号，不算。"""
    return [w for w in _WORDISH.findall(text)
            if len(w) > 1 and w.isalpha() and w.islower() and w not in _CODE_WORDS]


def zh_share(text: str) -> float:
    """汉字占「汉字 + 英文小写词」的比例；两样都没有记 0。"""
    cjk = len(_CJK.findall(text))
    latin = sum(len(w) for w in _lower_words(text))
    return cjk / (cjk + latin) if cjk + latin else 0.0


def needs_translation(text: str) -> bool:
    """这个串是不是一段要译的英文：不是整串引文（以网址开头的「网址 ｜ 原句」是证据，保持原样）、
    不是枚举或代号那样的单个记号、引文之外确有英文小写词（只有名字、数字、代号的串没有可译的）、
    还不是中文。正文后面带引文尾巴的（`home_state` 的「…。来源：网址 ｜ 原句」）算正文。"""
    body = text.strip()
    if not body or body.startswith("http") or _ENUM.fullmatch(body):
        return False
    prose = _prose_part(body)
    return bool(_lower_words(prose)) and zh_share(prose) < MIN_ZH_SHARE


def _strings(node, key: str = ""):
    """按键名排序走字典、按原顺序走列表，给出每个可能是正文的字符串。"""
    if isinstance(node, dict):
        for name in sorted(node):
            if name not in SKIP_SUBTREES:
                yield from _strings(node[name], name)
    elif isinstance(node, list):
        for item in node:
            yield from _strings(item, key)
    elif isinstance(node, str) and key not in SKIP_KEYS:
        yield node


def prose_strings(research: dict) -> list[str]:
    """一份研究里给人看的英文自由文字：顺序稳定（不随键的书写顺序变），同一句只出现一次。"""
    out: dict[str, str] = {}
    for text in _strings(research):
        if needs_translation(text):
            out.setdefault(fingerprint(text), text.strip())
    return list(out.values())


# ── 指纹与旁车 ──────────────────────────────────────────────────────────────

def fingerprint(text: str) -> str:
    """英文整串的指纹：一句话被抄到哪里（Read、内核、反证矩阵）都查得到同一句中文。"""
    body = unicodedata.normalize("NFC", text).strip()
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]


def src_sha(strings: list[str]) -> str:
    """一份研究全部待译串的指纹（有序）：研究改了它就变，旁车据此判断要不要重译。"""
    return hashlib.sha256("\n".join(fingerprint(s) for s in strings).encode()).hexdigest()


def sidecar_path(research_path: Path) -> Path:
    """`research-<场次>.json` → `zh-<场次>.json`；`<期>-research-m<N>.json` → `<期>-zh-m<N>.json`
    （与 rubric- / s1- / supplement- / factcheck- 旁车同一套命名，不会被当成研究文件）。"""
    name = research_path.name
    if name.startswith("research-"):
        return research_path.with_name("zh-" + name[len("research-"):])
    return research_path.with_name(name.replace("-research-m", "-zh-m", 1))


# ── 机械核对（设计稿 3.4）────────────────────────────────────────────────────

LENGTH_RATIO = (0.4, 6.0)
"""译文汉字数 ÷ 英文小写词数的合理范围。忠实的译文多在 1–3 之间（一个英文词约合一到两个汉字，
人名、数字两边都不计）；界放得很宽，只抓「大半没译」和「凭空多写了几倍」。"""
LENGTH_MIN_WORDS = 6
"""英文小写词不到这个数的短串不查长度比（"Kean is out" → 「Kean 缺阵」，比值没有意义）。"""
_ORDINARY_CAPITALISED = frozenset(
    "January February March April May June July August September October November December "
    "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split())
"""句中也大写、但本来就该译成中文的普通词（月份、星期）。"""
_NUMBER = re.compile(r"\d+(?:[.:/\-]\d+)*%?")
_LABELLED = re.compile(r"[A-Za-z]\d+")
"""字母紧跟数字的标签（J2、R32、U21、q2、F14）：里面的数字不是数量，不查。"""
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
_WIDE = str.maketrans("０１２３４５６７８９％．–—−－", "0123456789%.----")
_ZH_DIGITS = {"0": "零〇", "1": "一首", "2": "二两", "3": "三", "4": "四", "5": "五", "6": "六",
              "7": "七", "8": "八", "9": "九", "10": "十"}


def _plain_numbers(text: str) -> str:
    """全角数字与各种横线写回半角、去掉千位逗号，再比数字。"""
    return _THOUSANDS.sub("", text.translate(_WIDE))


def _bare(part: str) -> str:
    """整数去掉前导零（03 与 3 是同一个数）；小数原样。"""
    return part if "." in part else part.lstrip("0") or "0"


def _number_kept(token: str, chinese: str, zh_tokens: set[str]) -> bool:
    """英文里的一个数字记号在中文里还在不在。原样出现最好；另认几种中文里常见的写法：
    日期与比分换了分隔符、去了前导零（2026-03-01 → 2026年3月1日、2-1 → 2:1 / 2比1）；单个的数
    并进了分数或区间（15 in 6 → 15/6、17th-18th → 第 17-18）；十以内的整数写成汉字。"""
    if token in zh_tokens:
        return True
    if token.endswith("%"):
        return False
    parts = [_bare(part) for part in re.split(r"[:/\-]", token)]
    if len(parts) > 1:
        loose = (r"(?<![\d.])" + r"\D{1,2}".join("0*" + re.escape(part) for part in parts)
                 + r"(?!\d|\.\d)")
        return re.search(loose, chinese) is not None
    folded = {_bare(part) for found in zh_tokens
              for part in re.split(r"[:/\-]", found.rstrip("%"))}
    return parts[0] in folded or any(ch in chinese for ch in _ZH_DIGITS.get(parts[0], ""))


def _starts_sentence(text: str, start: int) -> bool:
    before = text[:start].rstrip(" \t\"'“‘(（[「")
    return not before or before[-1] in ".!?;:。！？；：\n)）"


def _latin_names(english: str, names: dict[str, str]) -> list[str]:
    """英文里按人名看待的词：句中首字母大写的词（不是全大写缩写），去掉名字表里的、词表专名、
    月份星期。保守起见句首的词一律不算——它可能只是个普通词。"""
    known = {token for en in names for token in _LATIN_RUN.findall(en)}
    out: list[str] = []
    for found in _LATIN_RUN.finditer(english):
        token = found.group(0)
        if (token[0].isupper() and not token.isupper() and token not in known
                and token not in _ORDINARY_CAPITALISED and token not in out
                and not _starts_sentence(english, found.start())):
            out.append(token)
    return out


def check(english: str, chinese: object, *, names: dict[str, str] | None = None) -> list[str]:
    """一个英文串和它的中文译文的机械核对 → 问题代码表（空表＝通过）。五项：
    ①有译文且是中文（`empty` / `not_chinese`）；②数字、比分、日期、百分数（`number_missing:<数>`）、
    网址（`url_missing`）、引文原句（`quote_changed`）都还在；③名字表里的队名换成了中文
    （`name_not_replaced:<英文名>`）、拉丁字母的人名没丢（`latin_name_lost:<词>`）；
    ④词表里的词按词表译（`term:<英文>→<中文>`）；⑤长度比在 `LENGTH_RATIO` 内（`length_ratio`）。
    引文段（「网址 ｜ 原句」）只查原样保留，里面的数字、英文、术语不参加其余各项。
    第 ③ 项要有名字表才查：没有表就分不清句中大写的词是队名（该换）还是人名（该留）。"""
    if not isinstance(chinese, str) or not chinese.strip():
        return ["empty"]
    names = names or {}
    quotes = citations(english)
    zh_rest = chinese
    for quote in quotes:
        zh_rest = zh_rest.replace(quote, " ")
    en_prose, zh_prose = _prose_part(english), _prose_part(zh_rest)
    problems: list[str] = []

    zh_own = _QUOTED.sub(" ", zh_prose)                   # 引号里照录的外文不算「没译」
    if not _CJK.search(zh_prose) or zh_share(zh_own) < MIN_ZH_SHARE:
        problems.append("not_chinese")

    en_plain = en_prose                                   # 词表词占的位置涂掉：1X2 不是数字
    for start, end, _, _ in glossary.term_spans(en_prose):
        en_plain = en_plain[:start] + " " * (end - start) + en_plain[end:]
    zh_plain = _plain_numbers(zh_prose)
    zh_tokens = set(_NUMBER.findall(zh_plain))
    for token in dict.fromkeys(_NUMBER.findall(_LABELLED.sub(" ", _plain_numbers(en_plain)))):
        if not _number_kept(token, zh_plain, zh_tokens):
            problems.append(f"number_missing:{token}")
    if any(quote not in chinese for quote in quotes):
        problems.append("quote_changed")
    urls = [u.rstrip(".,;:!?)]}'\"") for u in _URL.findall(_CITATION.sub(" ", english))]
    if any(url not in chinese for url in urls):
        problems.append("url_missing")

    for en, zh in names.items():
        if en and zh and zh not in chinese and re.search(
                rf"(?<![{_LETTER}]){re.escape(en)}(?![{_LETTER}])", en_prose):
            problems.append(f"name_not_replaced:{en}")
    if names:                                             # 没有名字表就分不清队名与人名，不查
        problems += [f"latin_name_lost:{token}" for token in _latin_names(en_plain, names)
                     if token not in chinese]

    problems += [f"term:{en}→{zh}" for en, zh in glossary.expected_zh(en_prose)
                 if zh not in zh_prose]

    words = len(_lower_words(_QUOTED.sub(" ", en_prose)))
    if words >= LENGTH_MIN_WORDS:
        low, high = LENGTH_RATIO
        if not low <= len(_CJK.findall(zh_own)) / words <= high:
            problems.append("length_ratio")
    return problems


SOFT_CODES = ("name_not_replaced", "latin_name_lost")
"""只作提醒、不拦译文的两项。892 份历史研究反向核对（中文原文当作英文译文的译文）时，这两项分别
标出 15.5% 与 36.2% 的串：现有中文研究里队名、赛事名有多种写法，俱乐部与地名也常写成中文，
名字表列不全。数字、引文、网址、术语、漏译、长度仍然拦（合计 6.9%）。"""


def blocking(problems: list[str]) -> list[str]:
    """会让译文不入旁车的问题（去掉只作提醒的）。"""
    return [p for p in problems if p.split(":", 1)[0] not in SOFT_CODES]


# ── 译一份研究 ──────────────────────────────────────────────────────────────

Claude = Callable[[str, str], tuple[int, str]]
_PROMPT = """You translate pre-match football research notes from English into Simplified Chinese.
The English text is the record; your Chinese is only how it is shown to one reader. Faithfulness
and consistent terms matter more than style.

Input: a JSON list [{"k": "0", "en": "..."}, ...]. Translate every `en` completely into natural
Simplified Chinese. Do not summarise, shorten, explain or reorder; add nothing and drop nothing.
Keep every fact, every hedge and every source mention.

Keep exactly as written (same characters, same separators):
- numbers, percentages, scores (2-1), dates (2026-11-24), times and odds, as digits. Do not
  convert units or magnitudes: €17m stays €17m, 12,000 stays 12,000;
- every URL, and every citation of the form `URL ｜ quoted text`: copy the URL, the ｜ and the
  quoted text verbatim. The quote is evidence; never translate it, whatever its language;
- code-like tokens: q2, had, hhad, F14, r3, pp, xG, 3/1/0;
- names of players, coaches, referees and any other proper name that is not in the names table:
  keep the Latin spelling, do not transliterate into Chinese characters.

Names table. Wherever the English name on the left appears, write the Chinese name on the right:
{names}

Glossary. Always translate these terms this way:
{glossary}

An item may carry `problems`: what an earlier attempt at that string got wrong (a number that
went missing, a glossary term not used, a name not kept, text left in English). Fix exactly those.

Output: only one JSON object {"<k>": "<中文>", ...} holding every `k` of the input exactly once.
No commentary and no code fences. Escape double quotes and newlines inside strings."""


def _claude_cli(prompt: str, stdin: str) -> tuple[int, str]:
    return run_claude(prompt, stdin, model=reader_model())


def build_prompt(names: dict[str, str] | None) -> str:
    """译者的提示词：规则 + 名字表（研究里用的英文名 → 库里的中文名）+ 词表。"""
    table = "\n".join(f"{en} → {zh}" for en, zh in (names or {}).items()) or "(no names given)"
    return _PROMPT.replace("{names}", table).replace("{glossary}", glossary.to_zh_lines())


def build_stdin(strings: list[str], *, problems: list[list[str]] | None = None) -> str:
    """待译串 → `[{"k": "0", "en": "…"}]`；重译时每条带上一次核对出的问题。"""
    items = [{"k": str(i), "en": text} for i, text in enumerate(strings)]
    for item, found in zip(items, problems or [], strict=False):
        item["problems"] = found
    return json.dumps(items, ensure_ascii=False, indent=0)


def _ask(claude: Claude, prompt: str, strings: list[str], *,
         problems: list[list[str]] | None = None) -> list[object]:
    """一次调用 → 与 `strings` 同序的译文（缺的是 None）；调用失败或读不出 JSON 抛 ValueError。"""
    code, out = claude(prompt, build_stdin(strings, problems=problems))
    if code != 0:
        raise ValueError(f"译者退出码 {code}")
    start = out.find("{")
    if start < 0:
        raise ValueError("译者没有输出 JSON 对象")
    doc, _ = json.JSONDecoder().raw_decode(out, start)
    return [doc.get(str(i)) for i in range(len(strings))]


def _current(target: Path, sha: str) -> bool:
    """旁车在不在、是不是照现在这份研究与现在这版词表译的。"""
    try:
        doc = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return doc.get("src_sha") == sha and doc.get("glossary") == glossary.GLOSSARY_VERSION


def status(research_path: Path) -> dict:
    """一份研究的回译现状（只读、不调模型）：`{lang, strings, sidecar}`；没写 `lang` 的旧文件是 zh，
    只有英文研究才数待译串；sidecar ∈ current（照现在这份译的）｜stale｜missing。"""
    research_path = Path(research_path)
    research = json.loads(research_path.read_text(encoding="utf-8"))
    lang = research.get("lang") or "zh"
    strings = prose_strings(research) if lang == "en" else []
    target = sidecar_path(research_path)
    state = ("current" if _current(target, src_sha(strings))
             else "stale" if target.exists() else "missing")
    return {"lang": lang, "strings": len(strings), "sidecar": state}


def translate_file(research_path: Path, *, claude: Claude | None = None,
                   names: dict[str, str] | None = None, now: datetime | None = None,
                   force: bool = False) -> dict | None:
    """一份英文研究 → 旁车 `{src_sha, glossary, model, at, strings, untranslated, problems,
    checks}`。研究不是英文（`lang` 不是 "en"）、或已有照这份研究与这版词表译的旁车且非 force
    → None，什么都不写。
    全部串一次调用；逐条核对，不过的合起来再译一次；仍不过的不入 `strings`（显示时退回英文原文
    加「未译」），指纹记在 `untranslated`、原因记在 `problems`；只有名字两项提醒的照常入表，
    提醒记在 `warnings`。调用失败抛 ValueError、什么都不写。
    研究原件只读。"""
    research_path = Path(research_path)
    research = json.loads(research_path.read_text(encoding="utf-8"))
    if research.get("lang") != "en":
        return None
    strings = prose_strings(research)
    sha, target = src_sha(strings), sidecar_path(research_path)
    if not force and _current(target, sha):
        return None
    claude = claude or _claude_cli
    prompt = build_prompt(names)
    answers = _ask(claude, prompt, strings) if strings else []
    found = [check(en, zh, names=names) for en, zh in zip(strings, answers, strict=True)]
    again = [i for i, problems in enumerate(found) if blocking(problems)]
    if again:
        redo = _ask(claude, prompt, [strings[i] for i in again],
                    problems=[found[i] for i in again])
        for i, zh in zip(again, redo, strict=True):
            answers[i], found[i] = zh, check(strings[i], zh, names=names)
    failed = {fingerprint(en): problems for en, problems in zip(strings, found, strict=True)
              if blocking(problems)}
    warnings = {fingerprint(en): problems for en, problems in zip(strings, found, strict=True)
                if problems and not blocking(problems)}
    doc = {"src_sha": sha, "glossary": glossary.GLOSSARY_VERSION,
           "model": model_label(reader_model()),
           "at": (now or datetime.now(BJ)).isoformat(timespec="seconds"),
           "strings": {fingerprint(en): zh for en, zh in zip(strings, answers, strict=True)
                       if fingerprint(en) not in failed},
           "untranslated": list(failed), "problems": failed, "warnings": warnings,
           "checks": {"total": len(strings), "retried": len(again), "failed": len(failed)}}
    target.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return doc


# ── 显示时：查表、截断 ──────────────────────────────────────────────────────

def load_lookup(paths: list[Path]) -> dict[str, str]:
    """这些研究文件的旁车里已有的译文，并成一张 {英文串指纹: 中文}；没有旁车或读不出的跳过。"""
    lookup: dict[str, str] = {}
    for path in paths:
        try:
            doc = json.loads(sidecar_path(Path(path)).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        lookup.update(doc.get("strings") or {})
    return lookup


def zh(text: str, lookup: dict[str, str]) -> tuple[str, bool]:
    """给人看的一个串 →（显示的文字, 是否不用标「未译」）。查到译文显示译文；没有可译的（已是
    中文、没有拉丁字母、整串是引文）原样显示；其余原样显示并返回 False，由调用方加「未译」标记
    ——页面不等模型。枚举值不要送进来，它们走 `labels_zh`。"""
    hit = lookup.get(fingerprint(text))
    if hit is not None:
        return hit, True
    body = text.strip()
    prose = _prose_part(body)
    done = (body.startswith("http") or not re.search(rf"[{_LETTER}]", prose)
            or zh_share(prose) >= MIN_ZH_SHARE)
    return text, done


def clip(text: str, zh_chars: int, lang: str | None) -> str:
    """展示截断。中文（含没写 `lang` 的旧文件）照现在的做法切前 `zh_chars` 个字；英文给 3 倍的
    字符数，切在词与词之间，切过的末尾加「…」。存盘的永远是全文，截断只在显示时做。"""
    if lang != "en":
        return text[:zh_chars]
    limit = 3 * zh_chars
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if not text[limit].isspace():
        cut = cut[:cut.rfind(" ")] if " " in cut.strip() else cut
    return cut.rstrip() + "…"
