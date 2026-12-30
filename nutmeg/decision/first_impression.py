"""系统一「盲看第一印象」（2026-12-22 Jun「可以，做」：登记成前瞻实验 F30，分析包里并排显示、标「未验证」）。

背景：证据 §27（两段式试训）——本地 GLiNER 盲看读不出东西；Haiku 读删价文字能读出强弱（A 题意见不同
347 场、同向偏差 +2.99 [−3.28, +9.14] 点，方向对、样本不够）。Jun 要系统一是「第一印象」而不是市场价，
所以往后逐场记、攒样本。设计与冻结的系数见证据 §28。

每份深研写完之后、开球之前（开球后一律不写）：
1. 删价（`strip_block`）：一句里出现价格、赔率、盘口、水位、机构、市场、投注层用语就整句删（宁可多删）；
   中文一套词 + §27 的英文一套词并用（训练段原件里有几份英文研究，生产与训练段同一套工具）。
2. 交给 Haiku（`MODEL` 写全名）：只给「主队 vs 客队」一行、「热门在哪边」一行和删价后的六节文字，
   答 A「热门 90 分钟赢的概率」；B「热门不赢时是平局的概率」与五类形态只作描述。
3. 落侧车 `fi-<场次>.json` / `<期>-fi-m<N>.json`：模型全名、提示词指纹、删价规则版本、写入时刻、开球
   时刻、当时的市场价（研究落盘时系统交给分析员的那份）与 Haiku 原始输出。

计数版本：每场第一份完整研究那一次写下的（`counted`）。研究重写了另记进 `later`，不改计数版本。
失败（额度、认证、超时、解析不出）记进 `missing`、不计数；开球前下一次刷新再补。

展示与读数都只经这里：`row_for`（分析包一行）、`f30_reading`（结账）。**盲显示**（照 F27）：读数前任何
页面、周报、复盘里都不出现这条实验的累计赛果，只显示进度（已攒多少场）。只展示、不进档位、票面、
胆表规则、人裁清单的计算。冻结项（模型全名、提示词、删价规则、两份再校准的系数）任何一项要改都算新实验。
"""
# ruff: noqa: E501  （提示词与词表一行一句）
from __future__ import annotations

import fcntl
import hashlib
import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from nutmeg.decision.bj_time import BJ, parse_bj
from nutmeg.decision.files import read_json, write_text_atomic

EXP_ID = "F30"
VERSION = "fi1"
MODEL = "claude-haiku-5-5"
"""冻结：模型全名（不用别名，免得别名换了底下的模型）。"""
STRIP_VERSION = "zh1"
"""冻结：删价规则版本（中文词表 `PRICE_ZH` + §27 英文词表 `PRICE_EN` + 数字规则）。"""
SCOPE_MIN = 0.45
"""范围：比例去水的热门（主、客较大的一方）≥45% 且高于平局（§24 / §27 的 A 同口径）。"""
D_GAP = 0.05
"""意见不同：冻结再校准后的 Haiku 与市场再校准相差 ≥5 个点。"""
TOL = 1e-9
"""判「≥5 个点」时的浮点容差（0.71 − 0.66 在浮点里是 0.0499…）。"""
TIMEOUT = 180
WORKERS = 6
F30 = {"exp_id": EXP_ID, "date_from": "2026-12-23", "date_to": "2028-06-30", "n_min": 1500,
       "looks": 1, "unit": "场（意见不同、有赛果）"}
"""F30 窗口（与登记原件同一份数）：计数起点是登记之后开球前写下的计数版本——原件写 2026-12-23
（登记日次日零点，北京时间）；门槛意见不同 1,500 场、只读一次；约每周 23 场，2028-06-30 到期。"""

# 冻结的两份再校准：sigmoid(a + b·logit(p))。训练段（开球 ≤ 2026-11-30 的深研场，§27 同一批 641 场，
# 用这套生产工具重跑 Haiku）上全部场拟合，L2＝1、截距不罚（§27 `fit_logistic` 同法）。证据 §28.3。
HAIKU_CAL: dict[str, float] | None = {"a": 0.4629, "b": 1.0028}
MARKET_CAL: dict[str, float] | None = {"a": 0.1366, "b": 1.0901}
CAL_SOURCE = "experiments/prescreen/2026-12-22-f30-first-impression/fit.json"

SHAPES = ("upset", "dull_draw", "cagey", "open", "one_sided")
SHAPE_ZH = {"upset": "翻车", "dull_draw": "闷局平", "cagey": "互相保守", "open": "对攻",
            "one_sided": "一边倒"}

PROMPT = """You are a football pre-match first-impression rater. Answer only from the pre-match material the user gives you: no search, no tools, no knowledge of how the match actually ended. The material has had all betting prices removed on purpose; do not try to reconstruct them. The material is written in Chinese (occasionally English); read it as it is.
Output a single JSON object and nothing else (no explanation, no code fences).

Fields:
- "favourite_wins": probability (0 to 1) that the named favourite wins the match in 90 minutes.
- "draw_if_not": if the favourite does NOT win, probability (0 to 1) that the match is a draw rather than an underdog win.
- "shape": one word for the most likely shape of the match: upset (favourite fails to win), dull_draw (draw with at most 2 goals), cagey (at most 1 goal in total), open (both teams score and 4+ goals), one_sided (one side wins by 3+).

Format:
{"favourite_wins":0.00,"draw_if_not":0.00,"shape":"cagey"}"""
PROMPT_FP = hashlib.sha256(PROMPT.encode("utf-8")).hexdigest()[:16]
"""冻结：提示词指纹（sha256 前 16 位）；提示词改一个字都算新实验。"""

# ---------------- 删价（STRIP_VERSION＝zh1）----------------

SECTIONS = (("处境", ("home_context", "away_context", "congestion")),
            ("风格", ("style_matchup",)), ("剧本", ("tactical_scenarios",)),
            ("主队", ("home_state",)), ("客队", ("away_state",)), ("摘要", ("summary",)))
"""读的六节：与系统一底座同一份（`s1_model.TEXT_FIELDS`，表态、信心、问题表、市场快照都不取）。"""

_SPLIT = re.compile(r"(?<=[。！？；!?;])|(?<=\.)\s+(?=[A-Z\"'(\[0-9■①-⑩*\u4e00-\u9fff])|\n+|\s*｜\s*")

PRICE_ZH = re.compile("|".join([
    # 价格、赔率、盘口、水位、走向
    r"赔", r"盘", r"让球", r"让步", r"受让", r"让[胜平负一二两半0-9]", r"平手", r"平半", r"半球", r"球半",
    r"水位", r"[高低中升降]水", r"抽水", r"去水", r"隐含", r"欧指", r"亚指", r"指数", r"凯利", r"返还", r"返奖",
    # 机构、市场、平台
    r"机构", r"庄", r"博彩", r"菠菜", r"公司", r"市场", r"体彩", r"竞彩", r"足彩", r"胜负彩", r"任九", r"单场",
    r"澳门", r"威廉", r"立博", r"平博", r"必发", r"球探", r"皇冠", r"韦德", r"易胜博", r"利记", r"[Bb]et\s?365",
    # 投注层用语
    r"投注", r"下注", r"押注", r"注码", r"筹码", r"资金", r"热度", r"人气", r"冷热", r"热门", r"大热", r"冷门",
    r"爆冷", r"诱[盘上下]", r"阻[上下]", r"价", r"高估", r"低估", r"期望值", r"回报", r"奖金", r"胆", r"双选",
    r"单选", r"串关", r"[几二三四五六七八九十0-9]串[一1]", r"大小球", r"大球(?!场)", r"小球", r"总进球",
    r"方向轴", r"进球轴", r"首选", r"表态", r"信心\s*[0-9一二三四五]", r"信心[度值]", r"防平", r"防冷", r"博冷",
    r"死门", r"概率", r"胜算", r"半全场",
    r"(?:约|大约|大概|估计|或许)\s*\d+(?:\.\d+)?\s*[%％]", r"[（(]\s*(?:约|~|≈)?\s*\d+(?:\.\d+)?\s*[%％]\s*[）)]",
]))
"""中文：一句里有这些就整句删（「价」覆盖价格、价位、定价、标价、错价、价值、对价；「盘」覆盖盘口、
初盘、终盘、升降盘、退盘、盘面）。宁可多删。"""

PRICE_EN = re.compile("|".join([
    r"\bodds\b", r"odds-on", r"vig", r"\bimplied\b", r"\bpric", r"\bmarkets?\b", r"\bbook(ie|maker)",
    r"\bfirms\b", r"\bfair\b", r"\d\s?pp\b", r"\bhandicap", r"\basian\b", r"\bAH\b", r"\bwater\b",
    r"\bdrift", r"\bshorten", r"\blengthen", r"\bsteam", r"\bmoney\b", r"\bpunter", r"\bstake",
    r"\bbet(s|ting|tor)?\b", r"\bwager", r"\bpayout", r"\breturn rate", r"\bvalue\b", r"\boverpriced",
    r"\bunderpriced", r"\bEV\b", r"\bedge\b",
    r"\bopening(?:[- ](?:price|line|odds|number|quote|to)|\s+(?:and|vs\.?|to)\s+(?:current|closing))",
    r"\bsince (?:the )?open", r"\bopened at\b", r"\bclosing (?:price|line|odds|number)",
    r"\b(?:handicap|asian|goal|goals|stale|the) line\b", r"\blines?\s+(?:moved|move|movement)",
    r"\b1x2\b", r"\baxis\b", r"\bcoin[- ]?(?:flip|toss)", r"\bbanker", r"\bexpression\b",
    r"\b(?:over|under)\s?[0-9]\.5\b", r"\bbtts\b", r"both teams to score", r"\bconf(?:idence)? \d",
    r"\bfade", r"anti-bias", r"source_disagreement", r"stale-line", r"\bjingcai\b", r"sporttery",
    r"500\.com", r"pinnacle", r"bet365", r"william hill", r"polymarket", r"draftkings", r"betano",
    r"titan", r"\bmacau", r"\bcrown\b", r"\bpriced[_ ]in", r"\bdead[_ ]face", r"\bfaces?\b",
    r"\b(?:heavy|strong|slight|clear|big|huge|overwhelming|narrow|nominal|moderate|marginal|"
    r"short|odds-on|hot|firm) favou?rites?\b", r"\bfavou?rites? (?:at|of|priced)\b", r"\boutsiders?\b",
    r"\d\s*(?:→|->)\s*\d", r"@\s?\d",
    r"\b(?:about|around|roughly|approx(?:imately)?|~|≈|约)\s?\d+(?:\.\d+)?\s?%", r"[(（]\s*~?\d+(?:\.\d+)?\s?%\s*[)）]",
    r"\d+(?:\.\d+)?\s?%\s*(?:probability|chance|likelihood)", r"\b\d\.\d{2,3}\s*/\s*\d",
    r"\d{1,2}(?:\.\d+)?\s*/\s*\d{1,2}(?:\.\d+)?\s*/\s*\d{1,2}(?:\.\d+)?",
]), re.I | re.A)
"""英文：§27 删价规则原样（`experiments/s1_two_stage.PRICE`），按 ASCII 认词边界——中文紧贴英文词
（「的fair根本」）时也认得出；另加中文括号与「约」。"""

_DEC = re.compile(r"\b\d{1,2}\.\d{2,3}\b", re.A)
_STATS = re.compile(r"\bx(?:g|ga|gd|pts)\b|per (?:game|match|90)|ppg|rating|points per|场均|每场|每90|评分|预期进球|积分", re.I | re.A)
_PCT = re.compile(r"\d+(?:\.\d+)?\s?[%％]")
_PCT_PRICE = re.compile(r"\bwin|\bdraw|victor|favou?r|chance|probab|likel|direction|\bhome\b|\baway\b|"
                        r"true figure|\bband\b|\bsides?\b|\bresult|胜|平|负|赢|输|主|客|方向|可能|机会|把握", re.I | re.A)
_PCT_STAT = re.compile(r"possession|conversion|\bsaves?\b|pass(?:es|ing)?\b|duels?|aerial|shots?|accuracy|"
                       r"clean sheets?|minutes|控球|射门|射正|转化|扑救|传球|对抗|争顶|成功率|命中|零封|上座|出勤|"
                       r"得分率|进球率|失球率|定位球", re.I | re.A)


def price_sentence(s: str) -> bool:
    """这一句要不要删。"""
    if PRICE_ZH.search(s) or PRICE_EN.search(s):
        return True
    if _DEC.search(s) and not _STATS.search(s):
        return True
    return bool(_PCT.search(s) and _PCT_PRICE.search(s) and not _PCT_STAT.search(s))


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SPLIT.split(str(text)) if s and s.strip()]


def strip_text(text: str) -> tuple[str, int, int]:
    """→ (删价后的文字, 原句数, 删掉的句数)。"""
    sents = sentences(text)
    keep = [s for s in sents if not price_sentence(s)]
    return " ".join(keep), len(sents), len(sents) - len(keep)


def _filled(value) -> bool:
    return value not in (None, "", [], {})


def strip_block(block: dict | None) -> tuple[dict, int, int]:
    """六节文字（`s1_model.text_block` 的口径）逐句删价 → (删价后的块, 原句数, 删掉的句数)。"""
    out, n, cut = {}, 0, 0
    for _, keys in SECTIONS:
        for key in keys:
            value = (block or {}).get(key)
            if not _filled(value):
                continue
            items = value if isinstance(value, list) else [value]
            kept = []
            for item in items:
                text, a, b = strip_text(item)
                n, cut = n + a, cut + b
                if text:
                    kept.append(text)
            if kept:
                out[key] = kept if isinstance(value, list) else " ".join(kept)
    return out, n, cut


def body_of(block: dict | None) -> str:
    """删价后的块 → 交给模型的正文：六节各一行「节名：文字」，去网址。"""
    from nutmeg.decision.s1_model import _no_urls

    lines = []
    for name, keys in SECTIONS:
        values = []
        for key in keys:
            value = (block or {}).get(key)
            if isinstance(value, list):
                value = " ".join(str(v) for v in value)
            if _filled(value):
                values.append(str(value))
        if values:
            lines.append(_no_urls(f"{name}：" + " ".join(values)))
    return "\n".join(line for line in lines if line.split("：", 1)[-1].strip())


# 删价之后的残留检查（防泄露）：严格价格词必须 0 句；更宽的一组词报比例、抽样看
AUDIT = {
    "strict_price_words": re.compile(
        r"赔率|盘口|让球|水位|隐含|去水|机构|市场|欧赔|亚盘|投注|\bodds\b|\bpric|\bmarket|\bbookm|\bbookie|"
        r"\bimplied\b|de-?vig|handicap|\bfair\b|\d\s?pp\b|\bdrift|shorten|\bmoney\b|asian", re.I | re.A),
    "odds_numbers_non_stats": re.compile(r"^(?!.*(?:\bx(?:g|ga|gd)\b|per (?:game|match)|场均|每场|预期进球|评分|积分)).*"
                                         r"\b[1-9]\.\d{2}\b", re.I | re.A),
    "broad_words": re.compile(r"热|冷|水|让|line\b|favou?rite|看好|看衰|最可能|大概率|倾向", re.I | re.A),
    "two_decimals": re.compile(r"\b[1-9]\.\d{2}\b", re.A),
    "result_pct": re.compile(r"\d+(?:\.\d+)?\s?[%％][^。；.;]{0,20}(?:胜|平|负|赢|输|win|draw|loss|chance)|"
                             r"(?:胜|平|负|赢|输|win|draw|loss|chance)[^。；.;]{0,20}\d+(?:\.\d+)?\s?[%％]", re.I | re.A),
}


# ---------------- 热门与市场 ----------------

def favourite(fair: dict | None) -> str | None:
    """比例去水主、客较大的一方，≥45% 且高于平局 → '3' / '0'；不在范围 → None。"""
    if not fair:
        return None
    try:
        home, draw, away = float(fair["3"]), float(fair["1"]), float(fair["0"])
    except (KeyError, TypeError, ValueError):
        return None
    fav, p = ("3", home) if home >= away else ("0", away)
    return fav if p >= SCOPE_MIN and p > draw else None


def market_fav(fair: dict, fav: str) -> float:
    """修正去水（`s1_situations.corrected`，平局不动、主客带指数）的热门价。"""
    from nutmeg.decision.s1_situations import corrected

    return float(corrected({f: float(fair[f]) for f in ("3", "1", "0")})[fav])


def _clip(p: float, eps: float = 1e-4) -> float:
    return min(max(float(p), eps), 1 - eps)


def logit(p: float) -> float:
    p = _clip(p)
    return math.log(p / (1 - p))


def sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-max(min(z, 30.0), -30.0)))


def recal(p: float, cal: dict[str, float] | None) -> float | None:
    if cal is None or p is None:
        return None
    return sigmoid(float(cal["a"]) + float(cal["b"]) * logit(p))


def stance(p_fi: float | None, p_mkt: float | None, gap: float = D_GAP) -> str | None:
    """看衰（第一印象比市场低 ≥5 点）/ 看好 / 一致。"""
    if p_fi is None or p_mkt is None:
        return None
    d = p_fi - p_mkt
    return "看衰" if d <= -gap + TOL else "看好" if d >= gap - TOL else "一致"


# ---------------- 调用 ----------------

def stdin_for(home: str, away: str, fav: str, body: str) -> str:
    side = "home" if fav == "3" else "away"
    return f"Match: {home} vs {away} (home vs away).\nFavourite: {side} side.\n\n{body}"


def parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("没有 JSON")
    doc = json.loads(m.group(0))
    out = {}
    for k in ("favourite_wins", "draw_if_not"):
        p = float(doc[k])
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"{k} 越界")
        out[k] = p
    out["shape"] = doc.get("shape") if doc.get("shape") in SHAPES else None
    return out


Call = Callable[[str, str], tuple[dict | None, str | None, dict]]
"""(提示词, 输入) → (原始输出 | None, 失败类别 | None, 遥测)。测试一律注入。"""


def call_haiku(prompt: str, stdin: str) -> tuple[dict | None, str | None, dict]:
    """一次无工具、一轮、闭合的 `claude -p --model claude-haiku-5-5`（订阅 token；环境里有
    ANTHROPIC_API_KEY 就拒调）。解析不出重试一次；登录失效 / 额度用尽不重试。"""
    from nutmeg.decision import claude_models as cm

    failure, meta = None, {}
    for _ in range(2):
        res = cm.run_claude_checked(prompt, stdin, model=MODEL, timeout=TIMEOUT,
                                    extra_argv=cm.CLOSED_FLAGS, scrub_session=True)
        meta = {k: res.meta.get(k) for k in ("model", "cost_usd", "duration_s", "output_tokens")}
        if res.failure in ("auth", "limit"):
            return None, res.failure, meta
        if res.failure is None:
            try:
                return parse(res.text), None, meta
            except (ValueError, KeyError, TypeError, json.JSONDecodeError):
                failure = "parse"
                continue
        failure = res.failure
    return None, failure, meta


# ---------------- 侧车 ----------------

def sidecar_path(research_path: Path) -> Path:
    """`research-<场次>.json` → `fi-<场次>.json`；`<期>-research-m<N>.json` → `<期>-fi-m<N>.json`。"""
    from nutmeg.decision.research_supplement import _swap

    return _swap(Path(research_path), "fi")


@contextmanager
def _locked(path: Path):
    lock = path.with_name(path.name + ".lock")
    with open(lock, "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _base_record(research_path: Path, research: dict, *, data_dir: Path, now: str) -> dict:
    from nutmeg.decision.research_supplement import card_fair
    from nutmeg.decision.s1_monthly import live_context

    ctx = live_context(research_path, data_dir)
    fair, src = card_fair(research, research_path)
    return {"version": VERSION, "research": Path(research_path).name,
            "research_captured_at": research.get("captured_at"), "written_at": now,
            "kickoff": ctx.get("kickoff"), "key": ctx.get("key"), "match_id": ctx.get("match_id"),
            "fair": fair, "fair_src": src}


def plan_file(research_path: Path, *, data_dir: Path, now: str,
              teams: tuple[str, str] | None = None) -> dict:
    """这份研究现在要不要问、问什么（零模型）→ {"todo": bool, "why": …, "record": 半成品, "stdin": …}。
    `teams`：主客队名（板面 / 期次里的，`profile_notes.day_research_targets` 同口径）；不给就拆研究的
    `name`。"""
    from nutmeg.decision.s1_model import text_block

    research = read_json(research_path, None)
    if not isinstance(research, dict):
        return {"todo": False, "why": "研究读不出"}
    rec = _base_record(research_path, research, data_dir=data_dir, now=now)
    kick, at = parse_bj(rec["kickoff"]), parse_bj(now)
    if kick is None:
        return {"todo": False, "why": "开球时刻不明，不写"}
    if at is None or at >= kick:
        return {"todo": False, "why": "已开球，不写"}
    doc = read_json(sidecar_path(research_path), None)
    doc = doc if isinstance(doc, dict) else {}
    seen = {r.get("research_captured_at") for r in [doc.get("counted") or {}, *(doc.get("later") or [])]
            if r}
    if rec["research_captured_at"] in seen:
        return {"todo": False, "why": "这一版研究已有第一印象"}
    fav = favourite(rec["fair"])
    if fav is None:
        return {"todo": False, "why": f"没有 ≥{SCOPE_MIN:.0%} 的热门（或没有价），不问"}
    blind, n, cut = strip_block(text_block(research))
    body = body_of(blind)
    if not body:
        return {"todo": False, "why": "删价后没有文字"}
    home, away = teams if teams and all(teams) else _teams(research)
    rec.update(fav=fav, market_c=round(market_fav(rec["fair"], fav), 6), home=home, away=away,
               model=MODEL, prompt_fp=PROMPT_FP, strip_version=STRIP_VERSION,
               strip={"sentences": n, "cut": cut, "chars": len(body)})
    return {"todo": True, "record": rec, "stdin": stdin_for(home, away, fav, body)}


def _teams(research: dict) -> tuple[str, str]:
    """主客队名的兜底：研究的 `name`（「A vs B（…）」「足彩26188-12 A-B（…）」）；拆不出就写主队 / 客队。"""
    name = re.sub(r"[（(].*$", "", str(research.get("name") or "")).strip()
    name = re.sub(r"^足彩\d+-\d+\s*", "", name)
    for sep in (r"\s+(?:vs\.?|VS|v)\s+", r"\s*-\s*"):
        parts = re.split(sep, name, maxsplit=1)
        if len(parts) == 2 and all(p.strip() for p in parts):
            return parts[0].strip(), parts[1].strip()
    return "主队", "客队"


def write_result(research_path: Path, record: dict, raw: dict | None, failure: str | None,
                 meta: dict, *, now: str) -> dict:
    """落侧车（加锁读改写）：成功且还没有计数版本 → `counted`；成功但已有 → 追加 `later`；
    失败 → 追加 `missing`（不计数）。开球后不写（锁内再查一次）。返回写进去的状态。"""
    path = sidecar_path(research_path)
    kick, at = parse_bj(record.get("kickoff")), parse_bj(now)
    if kick is None or at is None or at >= kick:
        return {"status": "after_kickoff"}
    with _locked(path):
        doc = read_json(path, None)
        doc = doc if isinstance(doc, dict) else {"exp": EXP_ID, "shadow": True, "counted": None,
                                                 "later": [], "missing": []}
        if raw is None:
            doc.setdefault("missing", []).append({"at": now, "failure": failure,
                                                  "research_captured_at": record.get("research_captured_at"),
                                                  "meta": meta})
            status = "missing"
        else:
            full = {**record, "raw": raw, "meta": meta, "written_at": now}
            seen = {r.get("research_captured_at") for r in [doc.get("counted") or {},
                                                            *(doc.get("later") or [])] if r}
            if full["research_captured_at"] in seen:
                return {"status": "duplicate"}
            if doc.get("counted") is None:
                doc["counted"] = full
                status = "counted"
            else:
                doc.setdefault("later", []).append(full)
                status = "later"
        write_text_atomic(path, json.dumps(doc, ensure_ascii=False, indent=1))
    return {"status": status}


def run_paths(targets: Sequence, *, data_dir: Path, now: str | datetime | None = None,
              call: Call | None = None, workers: int = WORKERS, dry_run: bool = False) -> dict:
    """一批研究：逐份 `plan_file`，要问的并发交给模型，结果落侧车。一场出错不挡其余。
    `targets`：研究路径，或 (研究路径, 主队名, 客队名)。"""
    from concurrent.futures import ThreadPoolExecutor

    if isinstance(now, datetime):
        now = now.isoformat(timespec="seconds")
    fixed = now                       # 给了就用它（测试、补跑）；不给＝规划与落盘各取当时的时刻
    now = now or datetime.now(BJ).isoformat(timespec="seconds")
    call = call or call_haiku
    report: dict = {"checked": 0, "todo": 0, "counted": 0, "later": 0, "missing": 0,
                    "skipped": {}, "failures": {}, "rows": [], "errors": []}
    todo = []
    for item in targets:
        path, teams = (item[0], (str(item[1]), str(item[2]))) if isinstance(item, tuple) else (item, None)
        report["checked"] += 1
        try:
            plan = plan_file(Path(path), data_dir=Path(data_dir), now=now, teams=teams)
        except Exception as exc:  # noqa: BLE001 — 一场出错不挡其余
            report["errors"].append(f"{Path(path).name}: {exc!r}"[:200])
            continue
        if plan["todo"]:
            todo.append((Path(path), plan))
        else:
            report["skipped"][plan["why"]] = report["skipped"].get(plan["why"], 0) + 1
    report["todo"] = len(todo)
    if dry_run or not todo:
        return report

    def one(item):
        path, plan = item
        raw, failure, meta = call(PROMPT, plan["stdin"])
        return path, plan, raw, failure, meta

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for path, plan, raw, failure, meta in pool.map(one, todo):
            try:
                got = write_result(path, plan["record"], raw, failure, meta,
                                   now=fixed or datetime.now(BJ).isoformat(timespec="seconds"))
            except Exception as exc:  # noqa: BLE001
                report["errors"].append(f"{path.name}: {exc!r}"[:200])
                continue
            st = got["status"]
            if st in ("counted", "later", "missing"):
                report[st] += 1
            if st == "missing":
                report["failures"][failure or "?"] = report["failures"].get(failure or "?", 0) + 1
            report["rows"].append({"file": path.name, "status": st,
                                   "row": row_for_record(plan["record"], raw) if raw else None})
    return report


# ---------------- 展示（只展示：不进档位、票面、胆表、人裁清单）----------------

def row_for_record(record: dict, raw: dict | None) -> dict | None:
    """一条记录 → 展示用的一行：热门胜（冻结再校准后）、市场（冻结再校准后）、立场。"""
    if not record or raw is None:
        return None
    p_fi = recal(raw.get("favourite_wins"), HAIKU_CAL)
    p_mkt = recal(record.get("market_c"), MARKET_CAL)
    return {"fav": record.get("fav"), "p_fi": p_fi, "p_mkt": p_mkt, "stance": stance(p_fi, p_mkt),
            "raw": raw.get("favourite_wins"), "draw_if_not": raw.get("draw_if_not"),
            "shape": raw.get("shape"), "written_at": record.get("written_at"),
            "research_captured_at": record.get("research_captured_at")}


def row_for(research_path: Path) -> dict | None:
    """分析包一行：这份研究旁的侧车（计数版本优先；研究重写过时附最新一版）。没有侧车 → None；
    有侧车但没有成功的记录 → {"missing": 失败次数}。"""
    doc = read_json(sidecar_path(Path(research_path)), None)
    if not isinstance(doc, dict):
        return None
    counted = doc.get("counted")
    if not counted:
        return {"missing": len(doc.get("missing") or [])}
    row = row_for_record(counted, counted.get("raw"))
    later = doc.get("later") or []
    if later and row is not None:
        last = later[-1]
        row["latest"] = row_for_record(last, last.get("raw"))
    return row


def line_for(row: dict | None) -> str:
    """「第一印象（盲看，未验证）：热门胜 X%，市场 Y% → 看衰」一行。"""
    if row is None:
        return "第一印象（盲看，未验证）：没有记录"
    if "missing" in row:
        return f"第一印象（盲看，未验证）：缺（调用失败 {row['missing']} 次，开球前下一次刷新补）"
    if row.get("p_fi") is None or row.get("p_mkt") is None:
        return "第一印象（盲看，未验证）：冻结校准未装"
    return (f"第一印象（盲看，未验证）：热门胜 {row['p_fi'] * 100:.0f}%，"
            f"市场 {row['p_mkt'] * 100:.0f}% → {row['stance']}")


# ---------------- 读数（结账只调这里）----------------

def match_ids(sidecars: Sequence[dict], *, data_dir: Path, samples: Path | None = None) -> dict[str, str]:
    """{足彩侧 match_id: 同一场的竞彩侧 match_id}（`match_twins.unify`），给 `counted_rows` 的 `ids` 用。

    依据：登记原件 stop_rule「同一场在竞彩与足彩各有研究的，按 match_id 去重、取写得最早的计数版本」。
    同一场在内核有两个 match_id（足彩、竞彩各一套），不先对成一个，这句就做不到：2026-12-30 查出计数场
    51 里 15 场是同一场的两份。Jun 2026-12-30 看过原文后答「算照原文修，修」；门槛、冻结项、去重法不变。"""
    from nutmeg.decision.match_twins import unify
    from nutmeg.decision.s1_monthly import SAMPLES

    zucai, jczq = [], []
    for doc in sidecars:
        rec = (doc or {}).get("counted") or {}
        if not rec.get("match_id"):
            continue
        m = re.fullmatch(r"(\d{5})-(\d+)", str(rec.get("key") or ""))
        if m:
            zucai.append({**rec, "issue": m[1], "no": int(m[2])})
        else:
            jczq.append(rec)
    return unify(zucai, jczq, data_dir=data_dir, samples=samples or SAMPLES)


def counted_rows(sidecars: Sequence[dict], *, date_from: str, date_to: str, ids: Mapping[str, str],
                 registered_from: str | None = None) -> list[dict]:
    """侧车 → 计数的场（按 match_id 去重，同一场多份研究取写得最早的计数版本）。
    `ids`（`match_ids`）先把同一场在足彩、竞彩两边的 match_id 对成一个；对过的行 `match_id` 是竞彩侧的。
    开球时刻统一成北京时间 ISO：两边写法不同，按字串排会排错先后。
    只认：计数版本写在开球前、写入时刻 ≥ 计数起点（`registered_from`，缺省＝date_from 零点）、开球日在窗口里、
    模型 / 提示词 / 删价规则与冻结项一致、在范围里（热门 ≥45%）。"""
    start = parse_bj(registered_from or f"{date_from}T00:00:00+08:00")
    best: dict[str, dict] = {}
    for doc in sidecars:
        rec = (doc or {}).get("counted")
        if not rec or not rec.get("match_id"):
            continue
        if (rec.get("model"), rec.get("prompt_fp"), rec.get("strip_version")) != (MODEL, PROMPT_FP, STRIP_VERSION):
            continue
        kick, at = parse_bj(rec.get("kickoff")), parse_bj(rec.get("written_at"))
        if kick is None or at is None or at >= kick or (start is not None and at < start):
            continue
        day = kick.astimezone(BJ).date().isoformat()
        if not (date_from <= day <= date_to) or rec.get("fav") not in ("3", "0"):
            continue
        mid = ids.get(rec["match_id"], rec["match_id"])
        prev = best.get(mid)
        if prev is None or at < parse_bj(prev["written_at"]):
            best[mid] = {**rec, "match_id": mid, "kickoff": kick.astimezone(BJ).isoformat(), "day": day}
    return sorted(best.values(), key=lambda r: (r["kickoff"], r["match_id"]))


def scored(rows: Sequence[dict], results: dict[str, str]) -> tuple[list[dict], int]:
    """接上赛果（match_id → 3/1/0）与冻结再校准 → (有赛果的行, 还没赛果的场数)。"""
    out, pending = [], 0
    for r in rows:
        face = results.get(r["match_id"])
        if face is None:
            pending += 1
            continue
        p_fi = recal(r["raw"]["favourite_wins"], HAIKU_CAL)
        p_mkt = recal(r["market_c"], MARKET_CAL)
        out.append({**r, "won": int(face == r["fav"]), "p_fi": p_fi, "p_mkt": p_mkt,
                    "disagree": abs(p_fi - p_mkt) >= D_GAP - TOL})
    return out, pending


def cluster_ci(values: Sequence[float], days: Sequence[str], *, boots: int = 2000,
               seed: int = 7) -> tuple[float, float, float]:
    """均值与按比赛日整簇自助的 95% 区间（`experiments/s1_round1.cluster_ci` 同法）。"""
    import numpy as np

    v = np.asarray(values, dtype=float)
    groups: dict = {}
    for i, d in enumerate(days):
        groups.setdefault(d, []).append(i)
    sums = np.array([v[idx].sum() for idx in groups.values()])
    counts = np.array([len(idx) for idx in groups.values()])
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(sums), size=(boots, len(sums)))
    means = sums[pick].sum(axis=1) / counts[pick].sum(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return float(v.mean()), float(low), float(high)


def directional(rows: Sequence[dict]) -> dict:
    """主读数：意见不同的场上 sign(Haiku − 市场) ×（实际 − 市场）的均值，单位点，日簇自助 95%。"""
    sel = [r for r in rows if r["disagree"]]
    if not sel:
        return {"n": 0}
    vals = [(1 if r["p_fi"] > r["p_mkt"] else -1) * (r["won"] - r["p_mkt"]) * 100 for r in sel]
    m, lo, hi = cluster_ci(vals, [r["day"] for r in sel])
    return {"n": len(sel), "n_lower": sum(r["p_fi"] < r["p_mkt"] for r in sel),
            "metric_pp": m, "ci_low_pp": lo, "ci_high_pp": hi}


def load_sidecars(data_dir: Path) -> list[dict]:
    root = Path(data_dir)
    paths = (sorted((root / "jczq" / "daily").glob("*/fi-*.json"))
             + sorted((root / "zucai").glob("*-fi-m*.json")))
    return [d for d in (read_json(p, None) for p in paths) if isinstance(d, dict)]


def results_of(views: Sequence | Mapping) -> dict[str, str]:
    """样本表视图 → match_id → 赛果面（与系统一周报同一份；只认有赛果的）。

    给 `load_views` 的索引（match_id → 视图）时，同场几行的每个 match_id 都查得到；只给视图列表时，
    留下的那行没有 match_id 的场会一直「待赛果」（2026-12-24 起结账改给索引）。"""
    if isinstance(views, Mapping):
        return {mid: v.face for mid, v in views.items() if v.face}
    return {v.match_id: v.face for v in views if getattr(v, "match_id", None) and v.face}


def progress(data_dir: Path, *, window: dict | None = None,
             views: Sequence | Mapping | None = None, samples: Path | None = None,
             registered_from: str | None = None) -> dict:
    """进度（盲显示：只报场数，不报开出）：计数场、其中意见不同的（不读赛果也算得出）；给了样本表
    视图再报「意见不同且有赛果」与待赛果场数。"""
    window = window or F30
    sidecars = load_sidecars(data_dir)
    rows = counted_rows(sidecars, date_from=str(window["date_from"]), date_to=str(window["date_to"]),
                        ids=match_ids(sidecars, data_dir=data_dir, samples=samples),
                        registered_from=registered_from)
    out = {"counted": len(rows), "n_min": int(window["n_min"])}
    if HAIKU_CAL is None or MARKET_CAL is None:
        return out
    out["disagree_all"] = sum(abs(recal(r["raw"]["favourite_wins"], HAIKU_CAL)
                                  - recal(r["market_c"], MARKET_CAL)) >= D_GAP - TOL for r in rows)
    if views is not None:
        got, pending = scored(rows, results_of(views))
        out.update(disagree=sum(r["disagree"] for r in got), pending=pending)
    return out


def progress_line(p: dict) -> str:
    """盲显示的一句：只有场数。"""
    if "disagree" in p:
        return (f"F30 第一印象：意见不同且有赛果 {p['disagree']}/{p['n_min']:,} 场"
                f"（计数场 {p['counted']}，待赛果 {p['pending']}）；满门槛前不显示开出")
    if "disagree_all" in p:
        return (f"F30 第一印象：计数场 {p['counted']} 场，其中意见不同 {p['disagree_all']} 场"
                f"（门槛：意见不同且有赛果 {p['n_min']:,} 场）；满门槛前不显示开出")
    return f"F30 第一印象：计数场 {p['counted']} 场（门槛：意见不同 {p['n_min']:,} 场）"


def _fit_logistic(x, y, *, l2: float = 1.0, iters: int = 60):
    """牛顿法逻辑回归，截距不罚（`experiments/s1_round1.fit_logistic` 同法）。只给副读数用。"""
    import numpy as np

    x = np.column_stack([np.ones(len(x)), np.asarray(x, dtype=float)])
    y = np.asarray(y, dtype=float)
    beta = np.zeros(x.shape[1])
    ridge = np.eye(x.shape[1]) * l2
    ridge[0, 0] = 1e-6
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(x @ beta, -30, 30)))
        step = np.clip(np.linalg.solve((x * (p * (1 - p))[:, None]).T @ x + ridge,
                                       x.T @ (p - y) + ridge @ beta), -5, 5)
        beta = beta - step
        if np.max(np.abs(step)) < 1e-8:
            break
    return beta


def secondary(rows: Sequence[dict], results: dict[str, str]) -> dict:
    """副读数（只描述，不判）：B 题（热门不胜时开平）的同向偏差、五类形态的分布与命中、
    两段合成（sigmoid(a + b·logit(市场) + c·logit(第一印象))，在这批场上拟合）对市场再校准的对数损失差。"""
    import numpy as np

    from nutmeg.decision.s1_situations import corrected

    out: dict = {}
    b_vals, b_days = [], []
    for r in rows:
        face = results.get(r["match_id"])
        if face is None or face == r["fav"] or not r.get("fair"):
            continue
        c = corrected({f: float(r["fair"][f]) for f in ("3", "1", "0")})
        dog = "0" if r["fav"] == "3" else "3"
        mkt = c["1"] / (c["1"] + c[dog])
        p = float(r["raw"]["draw_if_not"])
        if abs(p - mkt) >= D_GAP - TOL:
            b_vals.append((1 if p > mkt else -1) * (int(face == "1") - mkt) * 100)
            b_days.append(r["day"])
    out["B_directional_raw"] = ({"n": len(b_vals), **dict(zip(("metric_pp", "ci_low_pp", "ci_high_pp"),
                                                              cluster_ci(b_vals, b_days), strict=True))}
                                if b_vals else {"n": 0})
    shapes: dict[str, int] = {}
    for r in rows:
        s = r["raw"].get("shape") or "none"
        shapes[s] = shapes.get(s, 0) + 1
    out["shapes"] = shapes
    if len(rows) >= 30:
        y = np.array([float(r["won"]) for r in rows])
        xm = np.array([logit(r["p_mkt"]) for r in rows])
        xf = np.array([logit(r["p_fi"]) for r in rows])
        beta = _fit_logistic(np.column_stack([xm, xf]), y)
        p_stack = 1 / (1 + np.exp(-(beta[0] + beta[1] * xm + beta[2] * xf)))
        pm = np.array([_clip(r["p_mkt"]) for r in rows])
        ps = np.clip(p_stack, 1e-4, 1 - 1e-4)
        diff = (-(y * np.log(ps) + (1 - y) * np.log(1 - ps))) - (-(y * np.log(pm) + (1 - y) * np.log(1 - pm)))
        m, lo, hi = cluster_ci(diff, [r["day"] for r in rows])
        out["stack_minus_market_logloss"] = {"n": len(rows), "mean": m, "ci": [lo, hi],
                                             "coef": [float(b) for b in beta], "in_sample": True}
    return out


def grade_f30(sidecars: Sequence[dict], views: Sequence | Mapping, *, window: dict, falsifier: dict,
              today: str, ids: Mapping[str, str], registered_from: str | None = None):
    """(GradeResult | None, 文字)。意见不同且有赛果的场没满门槛且没到期 → None（只报进度、不显示开出）。
    满门槛：按开球先后取意见不同的前 n_min 场读一次；到期仍没满：用已有的场写一份 grade（内核判 expired）。"""
    from nutmeg.decision.rsi_grading import GradeResult

    if HAIKU_CAL is None or MARKET_CAL is None:
        raise ValueError("F30 冻结校准没装（first_impression.HAIKU_CAL / MARKET_CAL）")
    n_min = int(falsifier["n_min"])
    results = results_of(views)
    rows = counted_rows(sidecars, date_from=str(window["date_from"]), date_to=str(window["date_to"]),
                        ids=ids, registered_from=registered_from)
    got, pending = scored(rows, results)
    dis = [r for r in got if r["disagree"]]
    if len(dis) < n_min and today <= str(window["date_to"]):
        return None, (f"F30 [prospective] 满门槛前只看进度：意见不同且有赛果 {len(dis)}/{n_min} 场"
                      f"（计数场 {len(rows)}，待赛果 {pending}），不写 grade、不显示开出；"
                      f"{window['date_to']} 到期")
    dis = sorted(dis, key=lambda r: (r["kickoff"], r["match_id"]))[:n_min]
    cut = dis[-1]["kickoff"] if dis else None
    base = [r for r in got if cut is None or r["kickoff"] <= cut]
    reading = directional(dis)
    side = secondary(base, results)
    raw = json.dumps([[r["match_id"], r["kickoff"], r["won"], round(r["p_fi"], 6), round(r["p_mkt"], 6)]
                      for r in dis], ensure_ascii=False)
    g = GradeResult(stratum="pooled", n_cum=reading["n"], metric_value_pp=reading.get("metric_pp", 0.0),
                    ci_low_pp=reading.get("ci_low_pp", 0.0), ci_high_pp=reading.get("ci_high_pp", 0.0),
                    cost_axis_pp=None,
                    as_of_policy="first_impression_before_kickoff+result(decision-samples-v1)",
                    inputs_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
                    computed_by="nutmeg.decision.first_impression.grade_f30",
                    selected_keys=tuple(r["match_id"] for r in dis))
    note = (f"F30 读数（意见不同前 {reading['n']} 场，看衰 {reading.get('n_lower', 0)}）："
            f"同向偏差 {reading.get('metric_pp', 0):+.2f} [{reading.get('ci_low_pp', 0):+.2f}, "
            f"{reading.get('ci_high_pp', 0):+.2f}] 点；副读数只描述：{json.dumps(side, ensure_ascii=False)}")
    return g, note


def frozen() -> dict:
    """冻结项（登记原件 `frozen` 一节逐字等于这里；任何一项要改都算新实验）。"""
    return {"model": MODEL, "prompt_fp": PROMPT_FP, "prompt_sha256": hashlib.sha256(PROMPT.encode("utf-8")).hexdigest(),
            "strip_version": STRIP_VERSION, "scope_min": SCOPE_MIN, "d_gap": D_GAP,
            "haiku_cal": HAIKU_CAL, "market_cal": MARKET_CAL}


def check_frozen(doc_frozen: dict) -> None:
    """原件里冻结的项与代码不一致 → ValueError（不静默换口径）。"""
    now = frozen()
    bad = [k for k, v in now.items() if doc_frozen.get(k) != v]
    if bad:
        raise ValueError(f"冻结项与代码不一致：{'、'.join(bad)}（改任何一项＝新实验，不在原件上改）")
