"""研究引用制（2026-10-27 探照灯 P1/P2）：来源可复核 + 覆盖门。

P1 来源可复核：研究 JSON 里每条事实的 `source` 要能点开。这里只做三件事——
从自由文本里**抽 URL**（一处实现，入库桥 / 遥测 / 反证矩阵都从这里取）、
按研究汇总 `evidence_sources`、可选地**回抓**一次看页面还在不在。回抓失败只记录，
不拒收、不弃权（10-26 Tier 1 口径：形式类问题只警告）。

P2 覆盖门：研究员何时该停止检索，由三条可核的条件定（事实层 7 题全部作答 ·
反例检索过 · 来源可复核），不再只靠轮数上限。`research_coverage` 只**算**这三条，
不改任何判断；未收敛的场在分析包 §1 标 ◇，只展示（20 期后看未收敛场许可胆命中率，
再议是否升为门）。
"""
from __future__ import annotations

import html
import re
import unicodedata
from collections.abc import Callable, Iterable
from urllib.parse import urlsplit

from nutmeg.decision.rubric_items import FACT_ITEMS, ITEMS

# 完整 URL，或研究员惯写的「站点/路径」裸形（搜狐 sohu.com/a/1090953957）；
# 纯域名（spotvnews.co.kr）不算——点不开具体页
# URL 字符：RFC 3986 的保留与非保留字符（含逗号、分号、圆括号——hessenschau 的
# `…-v1,eintracht-leverkusen-vorschau-100.html`、维基的 `…_(mannen)`），加非 ASCII 的拉丁字母
# （`2026_Tromsø_IL_season`）；中日韩文字、全角标点（｜，。（）「」）与空白当分隔——研究员常把
# 中文紧贴在网址后面（「…/2026_Allsvenskan积分榜」），中文路径的网址实测都写成了百分号编码。
# 2026-12-19：此前逗号、分号、括号都算分隔，带逗号的网址在逗号处截断，回抓 404，26187 场 7 报
# 「9 条引文 6 条打不开」，完整地址全能打开。
_CJK = "\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef"
_URL_BODY = rf"(?:[A-Za-z0-9\-._~:/?#@!$&'*+=%,;()]|[^\x00-\x7F\W{_CJK}])+"
_TRAIL = ".。、:：,;!?'("          # 句末标点、紧贴中文前的左括号贴在网址后面时去掉
_URL_RE = re.compile(
    rf"https?://{_URL_BODY}"
    rf"|(?<![\w/.])(?:[A-Za-z0-9-]+\.)+[A-Za-z]{{2,}}/{_URL_BODY}"
)
MIN_URLS = 3
MIN_SITES = 2
STOP_REASONS = ("coverage", "budget", "dead_end")
UNDECLARED = "undeclared"
# 荐彩 / 赔率评论页（2026-11-16，只展示）：LLM 的理由若主要来自这类页面，多半是在复述市场。
# 封闭域名表 + 路径词；队报、联赛官网、综合体育媒体不在此列。
TIPSTER_SITES = frozenset({
    "forebet.com", "predictz.com", "windrawwin.com", "sportsgambler.com", "freesupertips.com",
    "sportytrader.com", "footballpredictions.com", "footballpredictions.net", "bettingexpert.com",
    "oddschecker.com", "oddsportal.com", "betexplorer.com", "soccervista.com", "statarea.com",
    "500.com", "okooo.com", "zgzcw.com", "titan007.com", "win007.com", "vipc.cn", "310win.com",
})
_TIPSTER_PATH = re.compile(r"predict|betting|/tips|/odds|赔率|推荐|竞彩|足彩", re.IGNORECASE)
_QUOTE_SEP = re.compile(r"\s*[｜|]\s*")
_ELLIPSIS = re.compile(r"…+|\.{3,}")
_MARKUP = re.compile(r"(?is)<(script|style)\b.*?</\1>|<[^>]+>")
MIN_PAGE_KEY = 200        # 去标签去标点后不足这么多字符：多半是脚本渲染的空壳，算读不出
MIN_FRAGMENT = 4


def extract_urls(text: object) -> list[str]:
    """文本里的 URL（去重、保序、补 https://）。非字符串 → []。"""
    if not isinstance(text, str) or not text:
        return []
    out: list[str] = []
    for raw in _URL_RE.findall(text):
        url = _trim(raw)
        if "://" not in url:
            url = "https://" + url
        if url not in out:
            out.append(url)
    return out


def _trim(raw: str) -> str:
    """去掉贴在网址后的句末标点，和没配对的右括号（「（见 https://a.com/x）」写成半角时）。"""
    url = raw
    while url:
        if url[-1] in _TRAIL:
            url = url[:-1]
        elif url[-1] == ")" and url.count(")") > url.count("("):
            url = url[:-1]
        else:
            break
    return url


def site_of(url: str) -> str:
    host = urlsplit(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def _active_fact_items(research: dict) -> dict[str, dict]:
    items = ((research.get("rubric") or {}).get("items") or {})
    out = {}
    for item_id, raw in items.items():
        item = ITEMS.get(item_id)
        if item is None or not item.source_required or not isinstance(raw, dict):
            continue
        if raw.get("abstain"):
            continue
        answer = raw.get("answer")
        active = ((item.type == "noul" and answer == "yes")
                  or (item.type == "choice" and answer in item.effect_options))
        if active:
            out[item_id] = raw
    return out


def evidence_sources(research: dict) -> dict:
    """一场研究的来源账：哪些字段带了可点开的 URL、一共几个站点、研究员声明打开过几页。

    `urls` 合并 rubric 必带来源项 + `strength_balance.events[].source` +
    `premise_corrections[].evidence` + `sources_consulted[].url`。"""
    urls: list[str] = []

    def take(text: object) -> list[str]:
        found = extract_urls(text)
        for url in found:
            if url not in urls:
                urls.append(url)
        return found

    items = _active_fact_items(research)
    items_with_url = sum(1 for raw in items.values() if take(raw.get("source")))
    events = [e for e in ((research.get("strength_balance") or {}).get("events") or [])
              if isinstance(e, dict)]
    events_with_url = sum(1 for e in events if take(e.get("source")))
    for correction in research.get("premise_corrections") or []:
        if isinstance(correction, dict):
            take(correction.get("evidence"))
    consulted = [c for c in (research.get("sources_consulted") or []) if isinstance(c, dict)]
    consulted_urls = [u for c in consulted for u in take(c.get("url"))]
    return {
        "urls": urls,
        "sites": sorted({site_of(u) for u in urls}),
        "items_active": len(items),
        "items_with_url": items_with_url,
        "events": len(events),
        "events_with_url": events_with_url,
        "consulted": len(consulted_urls),
        "declared": "sources_consulted" in research,
        "tipster_urls": sum(1 for u in urls if is_tipster(u)),
    }


def is_tipster(url: str) -> bool:
    site = site_of(url)
    return (any(site == t or site.endswith("." + t) for t in TIPSTER_SITES)
            or bool(_TIPSTER_PATH.search(urlsplit(url).path)))


def source_quotes(research: dict) -> list[tuple[str, str]]:
    """研究里按 `URL ｜ 原句` 写的来源 → [(url, 原句)]：现役事实项与事件，写法不合的跳过。"""
    texts = [raw.get("source") for raw in _active_fact_items(research).values()]
    events = (research.get("strength_balance") or {}).get("events") or []
    texts += [e.get("source") for e in events if isinstance(e, dict)]
    out: list[tuple[str, str]] = []
    for text in texts:
        if not isinstance(text, str):
            continue
        parts = _QUOTE_SEP.split(text, maxsplit=1)
        urls = extract_urls(parts[0])
        if len(parts) == 2 and urls and parts[1].strip():
            out.append((urls[0], parts[1].strip()))
    return out


def _key(text: str) -> str:
    """比对用的归一：全半角归一、去空白与标点、不分大小写。"""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text)).casefold()


def quote_state(quote: str, page: str | None) -> str:
    """原句在不在页面里：found / missing / unreadable（没抓到或正文太短）。省略号两侧分段比对。"""
    if page is None:
        return "unreadable"
    body = _key(html.unescape(_MARKUP.sub(" ", page)))
    if len(body) < MIN_PAGE_KEY:
        return "unreadable"
    fragments = [k for k in (_key(f) for f in _ELLIPSIS.split(quote)) if len(k) >= MIN_FRAGMENT]
    if not fragments:
        return "unreadable"
    return "found" if all(f in body for f in fragments) else "missing"


def check_quotes(pairs: list[tuple[str, str]], pages: dict[str, str | None]) -> dict:
    rows = [{"url": url, "quote": quote[:80], "state": quote_state(quote, pages.get(url))}
            for url, quote in pairs]
    states = [row["state"] for row in rows]
    return {"checked": len(rows), "found": states.count("found"),
            "missing": states.count("missing"), "unreadable": states.count("unreadable"),
            "rows": rows}


def fetch_pages(urls: Iterable[str], *, timeout: float = 8.0, workers: int = 6,
                limit: int = 2_000_000) -> dict[str, str | None]:
    """原句核验用的正文抓取：每个 URL 一次 GET，读不到 → None。任何失败都只记录，不抛。"""
    from concurrent.futures import ThreadPoolExecutor

    import httpx

    from nutmeg.data.http import browser_headers

    def one(url: str) -> tuple[str, str | None]:
        try:
            with httpx.Client(headers=browser_headers(), timeout=timeout,
                              follow_redirects=True) as client:
                response = client.get(url)
                if response.status_code >= 400:
                    return url, None
                body = response.content[:limit]
                declared = re.search(rb"charset=[\"']?([\w-]+)", body[:4096])
                encoding = response.charset_encoding or (
                    declared.group(1).decode("ascii") if declared else "utf-8")
                return url, body.decode(encoding, errors="replace")
        except Exception:  # noqa: BLE001 —— 网络层、编码名不认识，都算读不出
            return url, None

    urls = list(dict.fromkeys(urls))
    if not urls:
        return {}
    with ThreadPoolExecutor(max_workers=min(workers, len(urls))) as pool:
        return dict(pool.map(one, urls))


def probe_sources(urls: Iterable[str], *, timeout: float = 5.0, workers: int = 6) -> dict:
    """回抓：每个 URL 一次 HEAD（405/403 再 GET，不读正文）→ {url: {"ok", "status", "error"}}。
    体育站 WAF 多、HEAD 常被拒，所以 ok=False 只是「这次没打开」，不是「来源是假的」。"""
    from concurrent.futures import ThreadPoolExecutor

    import httpx

    from nutmeg.data.http import browser_headers

    def one(url: str) -> tuple[str, dict]:
        try:
            with httpx.Client(headers=browser_headers(), timeout=timeout,
                              follow_redirects=True) as client:
                response = client.head(url)
                if response.status_code in (403, 405, 501):
                    with client.stream("GET", url) as streamed:
                        response = streamed
                return url, {"ok": response.status_code < 400,
                             "status": response.status_code, "error": ""}
        except Exception as exc:  # noqa: BLE001 —— 网络层任何失败都只记录
            return url, {"ok": False, "status": None, "error": type(exc).__name__}

    urls = list(dict.fromkeys(urls))
    if not urls:
        return {}
    with ThreadPoolExecutor(max_workers=min(workers, len(urls))) as pool:
        return dict(pool.map(one, urls))


Probe = Callable[[list[str]], dict]
Pages = Callable[[list[str]], dict]


def attach_sources(research: dict, *, probe: Probe | None = None,
                   pages: Pages | None = None) -> dict:
    """给研究原件补 `evidence_sources`（含回抓结果 `probe_ok`/`probe`）。只加字段，不改判断。

    `pages`（2026-11-16）：给了正文抓取器就核一遍「原句在不在页面里」，结果落 `quotes`；
    不在页只记录——可能是转述、译文或页面改了，要人看 `rows` 才能定。"""
    summary = evidence_sources(research)
    if probe is not None and summary["urls"]:
        results = probe(summary["urls"])
        summary["probe"] = results
        summary["probe_ok"] = sum(1 for r in results.values() if r.get("ok"))
    pairs = source_quotes(research)
    if pages is not None and pairs:
        summary["quotes"] = check_quotes(pairs, pages(list(dict.fromkeys(url for url, _ in pairs))))
    research["evidence_sources"] = summary
    return summary


def research_coverage(research: dict, *, raw_items: Iterable[str], retried: bool = False) -> dict:
    """覆盖门三条（P2）：事实 7 题全部作答（弃权也算答）· 反例检索过（研究员声明 +
    falsifier 成句）· 来源可复核（≥3 个 URL 且 ≥2 个站点）。三条全过 = converged。

    `raw_items` 是归一前研究员真正写了的 rubric 项（归一后缺项与弃权分不开）。"""
    answered = sorted(set(raw_items) & set(FACT_ITEMS))
    stop = research.get("stop_rule") if isinstance(research.get("stop_rule"), dict) else {}
    falsifier = str((research.get("stance") or {}).get("falsifier") or "").strip()
    sources = research.get("evidence_sources") or evidence_sources(research)
    counter_note = str(stop.get("counter_note") or "").strip()
    facts_ok = len(answered) == len(FACT_ITEMS)
    counter_ok = bool(stop.get("counter_searched")) and bool(falsifier) and bool(counter_note)
    sources_ok = len(sources["urls"]) >= MIN_URLS and len(sources["sites"]) >= MIN_SITES
    declared = str(stop.get("reason") or "")
    reason = declared if declared in STOP_REASONS else UNDECLARED
    if retried and reason == "coverage":
        reason = "budget"           # 撞过轮数上限再说「按覆盖停的」不可信
    return {
        "facts_answered": f"{len(answered)}/{len(FACT_ITEMS)}",
        "facts_ok": facts_ok,
        "counter_searched": counter_ok,
        "counter_note": counter_note[:120],
        "sources_ok": sources_ok,
        "urls": len(sources["urls"]),
        "sites": len(sources["sites"]),
        "converged": facts_ok and counter_ok and sources_ok,
        "stop_reason": reason,
        "stop_reason_declared": declared or None,
        "retried": bool(retried),
    }


def coverage_mark(coverage: dict | None) -> str:
    """分析包 §1 角标：收敛 ✓、未收敛 ◇、无数据 —。"""
    if not isinstance(coverage, dict):
        return "—"
    return "✓" if coverage.get("converged") else "◇"
