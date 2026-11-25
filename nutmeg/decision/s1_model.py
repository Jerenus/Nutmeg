"""系统一本地模型（2026-11-24；Jun 定「本地小决策模型 + 深研对照」）。

训练（`experiments/s1_round3.py`）与每日打分（`nutmeg research types --model`）共用这里的三样东西，
两边不会各写一套：
  · `text_block` / `text_of`：从一份深研里取哪些文字、按什么顺序、怎么截断；
  · `stack`：文本模型的概率怎么和市场隐含概率合成（对数几率上的线性组合，系数由训练段的
    轮换验证拟合，存在清单里）；
  · `load` / `load_scorer`：读模型目录的清单与适配器。

模型目录（`.nutmeg-data/models/<版本>/`）：`manifest.json`（版本、状态、类型表版本、底座与修订号、
文本截断长度、每类的任务名与合成系数、冻结时的指纹）＋ `adapter/`（少量参数微调的权重）。
状态只有 `shadow`：类型卡里并排记录模型概率，**不改「点到」、不进 belief、不拦票**；要让模型
接管「点到」，先过测试月、再由 Jun 签字，代码另改。

底座要 torch 与 gliner2，不在项目默认依赖里：缺库时 `load_scorer` 抛 `S1ModelUnavailable`，
带上要跑的命令（`uv run --with "gliner2[train]==2.2.0" …`，uv 会缓存这层环境）。
"""
from __future__ import annotations

import importlib
import json
import math
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from nutmeg.decision import match_types as mt

MANIFEST = "manifest.json"
ADAPTER = "adapter"
LIB = "gliner2[train]==2.2.0"
RUN_HINT = f'uv run --with "{LIB}" nutmeg research types --issue <期> --model <模型目录>'
TEXT_CAP = 400
"""送进模型的字数上限：400 字约 280–350 词元（底座训练长度 512）。原定 600 字，在本机实测
注意力内存随长度平方涨、训练放不下，2026-11-24 看任何结果之前改为 400。"""
LABELS = ("yes", "no")
TASKS = {
    "upset": "favourite_fails_to_win",
    "stalemate": "draw_with_two_goals_or_fewer",
    "cagey": "one_goal_or_fewer_in_total",
    "shootout": "both_score_and_four_plus_goals",
    "rout": "won_by_three_or_more",
}
"""类型表 t0 里带追问的五类 → 模型里的任务名（任务名会作为提示进入模型的输入）。"""
HOT_ONLY = frozenset({"upset"})
"""只在有热门（≥57%）的场上训练与打分的类型。"""
EPS = 1e-4
TEXT_FIELDS = (
    ("处境", ("home_context", "away_context", "congestion")),
    ("风格", ("style_matchup",)),
    ("剧本", ("tactical_scenarios",)),
    ("主队", ("home_state",)),
    ("客队", ("away_state",)),
    ("摘要", ("summary",)),
)
STRENGTH_KEYS = ("home_state", "away_state", "style_matchup", "tactical_scenarios")
SCHEDULE_KEYS = ("home_context", "away_context", "congestion")


class S1ModelUnavailable(RuntimeError):
    """本地模型要的库不在当前环境里。"""


def _filled(value) -> bool:
    return value not in (None, "", [], {})


def text_block(research: dict) -> dict:
    """一份深研原件里给模型读的文字：摘要、双方状态、风格对位、战术剧本、处境。
    表态、信心、问题表与任何结论都不取。"""
    block: dict = {}
    if _filled(research.get("summary")):
        block["summary"] = research["summary"]
    schedule = research.get("schedule")
    if isinstance(schedule, dict):
        block.update({k: schedule[k] for k in SCHEDULE_KEYS if _filled(schedule.get(k))})
    strength = research.get("strength_balance")
    if isinstance(strength, dict):
        block.update({k: strength[k] for k in STRENGTH_KEYS if _filled(strength.get(k))})
    return block


def text_of(block: dict | None) -> str:
    """深研块 → 模型读的一段文字：按固定顺序拼接，全角标点转半角（底座不认全角标点），截到
    `TEXT_CAP` 字。没有可读的文字返回空串。"""
    parts = []
    for name, keys in TEXT_FIELDS:
        values = []
        for key in keys:
            value = (block or {}).get(key)
            if isinstance(value, list):
                value = " ".join(str(v) for v in value)
            if _filled(value):
                values.append(str(value))
        if values:
            parts.append(f"{name}：" + " ".join(values))
    return unicodedata.normalize("NFKC", "\n".join(parts))[:TEXT_CAP]


def market_line(fair: dict, over25: float | None = None) -> str:
    """一行英文的市场摘要，放在模型输入最前面：谁是热门、多热，以及价格本身。
    外部场没有深研，模型读到的就只有这一行。"""
    home, draw, away = (float(fair[f]) for f in ("3", "1", "0"))
    top = max(home, away)
    side = "home" if home >= away else "away"
    strength = "strong" if top >= mt.HOT else "moderate" if top >= mt.MILD else None
    head = f"{side} {strength} favourite" if strength else "no clear favourite"
    line = f"Market: {head} (home {home:.0%}, draw {draw:.0%}, away {away:.0%})"
    if over25 is not None:
        line += f"; over 2.5 goals {float(over25):.0%}"
    return line + "."


EN_FIELDS = (("Context", ("home_context", "away_context", "congestion")),
             ("Style", ("style_matchup",)), ("Scenarios", ("tactical_scenarios",)),
             ("Home", ("home_state",)), ("Away", ("away_state",)), ("Summary", ("summary",)))
"""英文底座读的六节，与 `TEXT_FIELDS` 一一对应，小节标签用英文。"""
READINGS = ("head", "summary_first", "chunks")
EN_WORDS = 180
"""一段最多多少个英文词（约 290 词元，最长约 390）。连同市场行（约 30）与 10 道题（约 200），
一段进模型约 520 词元。看任何结果之前定：先是 260，量过长度改 220；题目从 5 道变 10 道后再改
到 180。"""
EN_MAX_CHUNKS = 4
_CJK = re.compile(r"[\u4e00-\u9fff]")
_WORD = re.compile(r"\S+\s*")


_URL = re.compile(r"\s*\(?https?://[^\s)]+\)?")


def _no_urls(text: str) -> str:
    """去掉网址（连同包着它的括号）：出处链接对判断类型没有信息，却很占词元。"""
    return re.sub(r"[ \t]{2,}", " ", _URL.sub("", text)).strip()


def _sections_en(block: dict | None) -> list[tuple[str, str]]:
    out = []
    for name, keys in EN_FIELDS:
        values = []
        for key in keys:
            value = (block or {}).get(key)
            if isinstance(value, list):
                value = " ".join(str(v) for v in value)
            if _filled(value):
                values.append(str(value))
        if values:
            out.append((name, f"{name}: " + " ".join(values)))
    return out


def texts_en(line: str, block: dict | None, *, reading: str, words: int = EN_WORDS,
             max_chunks: int = EN_MAX_CHUNKS) -> list[str]:
    """英文底座读的文字：每一段都以市场行开头。`head` 只读开头一段，`summary_first` 把摘要挪到
    最前再读一段，`chunks` 把全文按词数切成几段（各段的概率事后用 `combine` 合并）。没有研究、
    或研究还是中文（过渡期）时只有市场行。"""
    if reading not in READINGS:
        raise ValueError(f"未知的读法 {reading!r}（可选 {READINGS}）")
    sections = [(name, _no_urls(text)) for name, text in _sections_en(block)]
    body = "\n".join(text for _, text in sections)
    letters = re.findall(r"[A-Za-z\u4e00-\u9fff]", body)
    if not letters or len(_CJK.findall(body)) / len(letters) > 0.3:
        return [line]
    if reading == "summary_first":
        sections.sort(key=lambda item: item[0] != "Summary")
        body = "\n".join(text for _, text in sections)
    pieces = _WORD.findall(body)
    count = max_chunks if reading == "chunks" else 1
    chunks = ["".join(pieces[i:i + words]).strip() for i in range(0, len(pieces), words)][:count]
    return [f"{line}\n{chunk}" for chunk in chunks]


def combine(probs: list[float]) -> float | None:
    """几段文字各自的概率 → 一个概率：在对数几率上取平均。"""
    if not probs:
        return None
    z = sum(_logit(p) for p in probs) / len(probs)
    return 1 / (1 + math.exp(-z))


AXIS_TASKS = {"result": "result", "shape": "score_shape", "path": "half_to_full"}
AXIS_LABELS = {
    "hot_win": "fav_wins", "hot_held": "fav_held", "hot_lost": "fav_loses",
    "mild_win": "slight_fav_wins", "mild_miss": "slight_fav_misses",
    "even_split": "even_decided", "even_draw": "even_drawn",
    "dull_draw": "goalless_draw", "low_draw": "low_draw", "open_draw": "open_draw",
    "shutout_win": "win_to_nil", "tight_win": "tight_win", "open_win": "open_win", "rout": "rout",
    "lead_extend": "lead_extended", "lead_hold": "lead_held", "deadlock_break": "late_break",
    "level_break": "level_then_won", "comeback": "comeback", "pegged_back": "pegged_back",
    "level_through": "level_throughout",
}
FLAG_TASKS = {"upset": "upset", "dog_win": "underdog_wins", "stalemate": "low_scoring_draw",
              "cagey": "one_goal_or_fewer", "shootout": "both_score_four_plus",
              "second_half_surge": "second_half_goals_3plus",
              "fav_trailing_ht": "favourite_behind_at_half"}
"""题目与选项用短的英文名：10 道题合起来约 200 个词元（用完整英文名时约 270 个）；每段文字都
要带着这些题目一起进模型，所以越短越好。"""
HOT_ONLY_28 = frozenset({"upset", "fav_trailing_ht"})
"""只在有热门（≥57%）的场上有定义的两类；没有热门的场不出这两道题。"""


SCHEMA_28 = "t0-28"


def schema28() -> dict:
    """类型表 t0 的 28 类 → 10 道题：三条互斥轴各一道七选一，七个标记各一道是非题。
    题目与选项全部是英文。"""
    task_labels: dict[str, list[str]] = {}
    type_of: dict[str, tuple[str, str]] = {}
    for t in mt.TYPES:
        if t.axis in AXIS_TASKS:
            task_labels.setdefault(AXIS_TASKS[t.axis], []).append(AXIS_LABELS[t.id])
            type_of[t.id] = (AXIS_TASKS[t.axis], AXIS_LABELS[t.id])
        else:
            task_labels[FLAG_TASKS[t.id]] = list(LABELS)
            type_of[t.id] = (FLAG_TASKS[t.id], "yes")
    return {"task_labels": task_labels, "type_of": type_of, "activation": "sigmoid"}


def answers28(labels: dict, *, hot: bool, schema: dict | None = None) -> dict:
    """赛后标签 → 每道题的正确答案。缺半场比分时不出半场相关的题；没有热门不出热门专属的题。"""
    schema = schema or schema28()
    out: dict[str, str] = {}
    for type_id, (task, label) in schema["type_of"].items():
        value = labels.get(type_id)
        if value is None or (type_id in HOT_ONLY_28 and not hot):
            continue
        if label == "yes":
            out[task] = "yes" if value else "no"
        elif value:
            out[task] = label
    return out


def type_probs(scored: dict, schema: dict | None = None) -> dict:
    """打分结果（每道题每个选项的概率）→ 28 类各自的概率。"""
    schema = schema or schema28()
    return {type_id: float(scored[task][label])
            for type_id, (task, label) in schema["type_of"].items()}


def _logit(p: float) -> float:
    p = min(max(float(p), EPS), 1 - EPS)
    return math.log(p / (1 - p))


def stack(base: float | None, text: float | None, coef: dict) -> float | None:
    """合成概率＝sigmoid(a + b·logit(市场隐含) + c·logit(文本模型))；任一输入缺就是 None。
    市场没有隐含概率的类型（半场→全场一轴）系数里 `b` 是 None，只用模型自己的概率再校准。"""
    if text is None or (base is None and coef.get("b") is not None):
        return None
    z = coef["a"] + coef["c"] * _logit(text)
    if coef.get("b") is not None:
        z += coef["b"] * _logit(base)
    return 1 / (1 + math.exp(-max(min(z, 30.0), -30.0)))


@dataclass(frozen=True)
class S1Model:
    path: Path
    version: str
    status: str
    base_model: str
    revision: str | None
    tasks: dict
    stack: dict
    extra: dict = field(default_factory=dict)
    lang: str = "zh"
    reading: str | None = None
    schema: dict | None = None

    @property
    def types(self) -> list[str]:
        return list(self.tasks)


def load(model_dir: Path) -> S1Model:
    """读模型清单。类型表版本或文字截断与当前代码不一致就拒绝——训练时和现在读的不是同一种东西。"""
    path = Path(model_dir)
    doc = json.loads((path / MANIFEST).read_text(encoding="utf-8"))
    if doc.get("types_version") != mt.VERSION:
        raise ValueError(f"模型按类型表 {doc.get('types_version')} 训练，现行是 {mt.VERSION}")
    lang = doc.get("lang", "zh")
    if lang == "en":
        if doc.get("reading") not in READINGS:
            raise ValueError(f"未知的读法 {doc.get('reading')!r}（可选 {READINGS}）")
        if (doc.get("words"), doc.get("max_chunks")) != (EN_WORDS, EN_MAX_CHUNKS):
            raise ValueError(f"模型按每段 {doc.get('words')} 个词、最多 {doc.get('max_chunks')} 段"
                             f"训练，现行是 {EN_WORDS} 个词、{EN_MAX_CHUNKS} 段")
    elif doc.get("text_cap") != TEXT_CAP:
        raise ValueError(f"模型按 {doc.get('text_cap')} 字截断训练，现行是 {TEXT_CAP}")
    if doc.get("status") != "shadow":
        raise ValueError(f"未知的模型状态 {doc.get('status')!r}（现在只支持 shadow）")
    schema = None
    if doc.get("schema") is not None:
        if doc["schema"] != SCHEMA_28:
            raise ValueError(f"模型按题目表 {doc['schema']!r} 训练，现行只有 {SCHEMA_28!r}")
        schema = schema28()
        doc["tasks"] = {t: task for t, (task, _) in schema["type_of"].items()}
    if not doc.get("stack"):
        raise ValueError("模型清单里还没有合成系数：先跑 experiments/s1_round3.py evaluate "
                         "--out <模型目录>，再加载")
    return S1Model(path=path, version=doc["version"], status=doc["status"],
                   base_model=doc["base_model"], revision=doc.get("revision"),
                   tasks=dict(doc["tasks"]), stack=dict(doc["stack"]),
                   lang=lang, reading=doc.get("reading"), schema=schema,
                   extra={k: v for k, v in doc.items() if k not in (
                       "version", "status", "base_model", "revision", "tasks", "stack")})


Scorer = Callable[[list[str]], list[dict]]


def _read(model: S1Model, research: dict, fair: dict | None, scorer: Scorer,
          over25: float | None = None) -> tuple[dict, dict]:
    """按模型的语言取文字并打分 → （每类的文字概率, 要并进这一栏的说明）。"""
    if model.lang != "en":
        text = text_of(text_block(research))
        return (scorer([text])[0] if text else {}), {}
    if not fair:
        return {}, {"lang": "en", "skipped": "no_price"}
    line = market_line(fair, over25)
    texts = texts_en(line, text_block(research), reading=model.reading)
    if texts == [line]:       # 没有研究文字，或研究还是中文写的（过渡期）
        return {}, {"lang": "en", "skipped": "research_not_english"}
    scored = scorer(texts)
    return ({t: combine([float(s[t]) for s in scored]) for t in model.types},
            {"lang": "en", "chunks": len(texts)})


def model_block(model: S1Model, research: dict, base_probs: dict, *, scorer: Scorer,
                fair: dict | None = None, over25: float | None = None) -> dict:
    """类型卡里的 `model` 一栏：文本模型的概率与合成后的概率。不产生「点到」。
    英文模型读「市场行 + 英文研究文字」，所以要给研究当时的去水价 `fair`；有体彩总进球价时再给
    `over25`（`s1_market.card_over25`，与训练样本同一条取法）。"""
    raw, note = _read(model, research, fair, scorer, over25)
    # 只在有热门的场上定义、也只在这些场上训练的类：没有热门就不给数。有价时按价判断（「热门
    # 半场落后」市场没有隐含概率）；没给价时（中文模型）按翻车的市场隐含概率是不是 0 判断
    fav = mt.favourite(fair)
    if fav is not None:
        skip = set() if fav[1] >= mt.HOT else {t for t in model.types if t in HOT_ONLY_28}
    else:
        skip = {t for t in model.types if t in HOT_ONLY and not base_probs.get(t)}
    text_probs = {t: (round(float(raw[t]), 4) if raw.get(t) is not None and t not in skip
                      else None) for t in model.types}
    probs = {}
    for t in model.types:
        p = stack(base_probs.get(t), text_probs[t], model.stack[t])
        probs[t] = round(p, 4) if p is not None else None
    return {"version": model.version, "status": model.status, "text_probs": text_probs,
            "probs": probs, **note}


def model_line(probs: dict, names: dict) -> str:
    """类型卡清单里模型那一段：只列有数的类型，一个都没有就写「—」。模型给全 28 类时只列带追问
    的五类（其余在卡里）。"""
    starred = [t.id for t in mt.TYPES if t.flag_at is not None]
    keys = [t for t in starred if t in probs] if len(probs) > len(starred) else list(probs)
    shown = "、".join(f"{names[t]} {round(100 * probs[t])}%" for t in keys
                      if probs[t] is not None)
    return f"；模型 {shown or '—'}"


def _import(name: str):
    return importlib.import_module(name)


def default_device(torch) -> str:
    return "mps" if torch.backends.mps.is_available() else "cpu"


def scorer_for(extractor, tasks: dict, *, device: str, batch_size: int = 8) -> Scorer:
    """一个已加载（可能已微调）的底座 → 打分函数：每段文字给出每类「是」的概率。"""
    schema = {"task_labels": {task: list(LABELS) for task in tasks.values()},
              "type_of": {t: (task, "yes") for t, task in tasks.items()}}
    return scorer_for_schema(extractor, schema, device=device, batch_size=batch_size)


def scorer_for_schema(extractor, spec: dict, *, device: str, batch_size: int = 8) -> Scorer:
    """按题目表（`schema28()` 那样的结构）打分：每段文字给出每个类型的概率。
    七选一的题在选项之间归一，是非题取「是」的概率。"""
    schema_mod = _import("gliner2.classification")
    scoring = _import("gliner2.classification.scoring")
    schema = schema_mod.ClassificationSchema()
    # 训练时每个选项各自按「是 / 不是」计损失；读分时也各读各的（`activation`），两边才是同一个量。
    # 老的五道是非题（第三轮）沿用当时的读法，不改它已经验过的行为。
    extra = {"activation": spec["activation"]} if spec.get("activation") else {}
    for task, labels in spec["task_labels"].items():
        schema.single(task, list(labels), **extra)
    compiled = schema_mod.compile_schema(schema)
    type_of = spec["type_of"]
    # 模型与输入放在同一设备（零样本时底座还在 CPU）
    runner = scoring.ClassificationScorer(extractor, device=device).to(device=device)

    def score(texts: list[str]) -> list[dict]:
        out = runner.batch_score(list(texts), compiled, batch_size=batch_size)
        return [{t: float(s.probability(task, label)) for t, (task, label) in type_of.items()}
                for s in out]

    return score


def load_scorer(model_dir: Path, *, device: str | None = None) -> Scorer:
    """模型目录 → 打分函数。缺 torch / gliner2 → `S1ModelUnavailable`（带要跑的命令）。"""
    model = load(model_dir)
    try:
        torch = _import("torch")
        gliner2 = _import("gliner2")
        lora = _import("gliner2.training.lora")
    except ImportError as exc:
        raise S1ModelUnavailable(
            f"本地模型要在装有 gliner2 的环境里跑：{RUN_HINT}（缺 {exc}）") from exc
    kwargs = {"revision": model.revision} if model.revision else {}
    extractor = gliner2.AutoExtractor.from_pretrained(model.base_model, **kwargs)
    lora.load_lora_adapter(extractor, model.path / ADAPTER)
    device = device or default_device(torch)
    if model.schema:
        return scorer_for_schema(extractor, model.schema, device=device)
    return scorer_for(extractor, model.tasks, device=device)
