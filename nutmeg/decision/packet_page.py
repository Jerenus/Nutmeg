"""足彩分析包的报告页（2026-11-28；Jun：「内容太多、决策表展示不友好、系统一的结论要体现出来」）。

输入三样，都已在盘上：正文 `<期>-packet.md`、旁车 `<期>-packet.json`（决策表的结构化副本）、
每场的系统一类型卡 `s1-*.json`。本模块只排版：不算许可、不算概率、不改任何一格。正文里的每一段
都还在页面上，只是换了摆法——结论卡、按处理方式分组的 14 场一览、系统一 28 类形态表、一张票、
逐场卡（默认全部展开）。缺哪样就在页上写出来，不抛。

2026-11-29 正文瘦身：逐场卡里凡是旁车或机器文件里本来就有的格（读法、中轴与洞、翻车面、条件、
反证矩阵、同格历史、取证、系统一），出包的人不用再抄进正文——卡里没写的格由本模块从出处组装；
卡里写了的以写的为准。跨场底稿（结构对准、死亡同构）正文没贴就从机器文件补在页尾。页首有 14 格
赛果条。

2026-12-12 Jun 拍板：页首固定放「洞卡」（`packet_hole_card`，锚点 `hole`）——每场只写谁有洞、洞在哪、
价进去没有、冷门路径指向哪面、所以怎么排，顶上几条归纳；原来的整页从锚点 `base` 起原样留作底稿。

2026-12-14 Jun 拍板：首页四块依次是 今日盘面难度（`packet_front`，锚点 `difficulty`）→ Nutmeg 当日推荐票
（`packet_pick`，`pick`）→ 洞卡（`hole`）→ 票形对照（`shapes`），然后才是底稿。不再用「空仓」作结论词。
§1g 平局排序换成「平局判读」（`draw_read`，锚点 `draw`，逐场卡第 8 格同源）。

2026-12-14 Jun 定「按建议合并展示」（`packet_merged`）：同向同事件的决策项在逐场卡顶上与 14 场一览里
并成三行——洞在热门 0–3 级、否决项、研究与市场（⑤ / 打架），弱方能进球（q3a / ② / ③ / 翻车面）
当日降为洞在热门行下的小字、不带历史；每行带同档（原始档）历史读数，一览顶上加「本期各档决策项分布」小表。历史取
`reports/tier-history/<期>.json`（`experiments/tier_decision_stats.py --last <期-1> --merged-json`，不含本期），
也可用 `--history` 指定；没有就写「缺」。只展示，逐条记账、许可、默认动作都不动。

2026-12-14 Jun 拍板加回「14 场看法稿」（`view_draft`，取 `<期>-draft.json` 的研究处方）：票形对照只留五形
（看法稿、初稿 D0、胜负彩初稿、字典主形、白防线形，旁车里旧包列的其余形不显示）；§2 票一节多一张 14 格的
看法稿；14 场一览与决策卡每场带「看法 单 X / 双 XY / 包（倾向 X）」小标记，包没写倾向写「包（倾向 缺）」。

2026-12-19 页内跳转条挪到页头下面、「今日盘面难度」前面（仍吸顶，锚点与文字不变）：26187 起终审定稿与
人裁清单排在洞卡前，跳转条原在票形对照之后，被推得太靠下。

2026-12-29 翻车面三档（`upset_tier`，试行，26191 起；Jun「试行，标『试行，只排阅读顺序』」）：14 场一览顶上一个区块，
每场只出「警报」或「放心」一个标签（缺数据的写「判不了」），逐场卡卡头先写档位与触发的几条；几乎每场都亮的标记
（洞标价内、对手能抓、弱方说得出打法）与「局面 N」「洞在热门 N 级」「疲劳两步」撤出一览，收进逐场卡。旧期页面不变。

2026-12-30 七步版式（`packet_steps`，26191 起）：页面按 Jun 的阅读顺序重排，素材默认收起；本模块的 `render` 只管
26190 及以前的版式，各块的函数两版共用。

页内锚点沿用 `s0…s5` 与 `m1…m14`。命令：`nutmeg judgment packet-page --issue <期>`。
"""
# ruff: noqa: E501  （HTML 模板一行一个元素，不折行）
from __future__ import annotations

import html
import re
from pathlib import Path

from nutmeg.decision import (
    double_basis,
    draft_d0,
    draw_read,
    fatigue_upset,
    final_reconcile,
    final_review,
    flip_form,
    jun_intent,
    match_shape,
    match_shape_chart,
    packet_banker,
    packet_decisions,
    packet_final,
    packet_front,
    packet_merged,
    packet_pick,
    packet_situ,
    packet_swaps,
    recommended,
    two_paths,
    upset_calm,
    upset_tier,
    view_draft,
)
from nutmeg.decision.board_difficulty import reference as difficulty_reference
from nutmeg.decision.files import read_json
from nutmeg.decision.hole_catch import ledger_rows
from nutmeg.decision.hole_catch import page_html as lab_html
from nutmeg.decision.lab import kept_column_note
from nutmeg.decision.packet_hole_card import render_card
from nutmeg.decision.packet_page_style import CSS, JS

_FACE_AT = {"3": 0, "1": 1, "0": 2}
_CIRC = "①②③④⑤⑥⑦"
_TIERS = "ABbCD"
_FLAG5 = ("upset", "stalemate", "cagey", "shootout", "rout")
_SHAPE_CLS = ("d1", "d2", "d3", "w1", "w2", "w3", "w4")
_CARD = re.compile(r'<details id="m(\d+)"[^>]*>\s*<summary>(.*?)</summary>(.*?)</details>', re.S)
_ITEM = re.compile(r"^\*\*(\d+) ([^*\n]+)\*\*", re.M)
_MARKET = re.compile(r"市场 ([\d.]+)/([\d.]+)/([\d.]+)")
_DEATH = re.compile(r"(\d+)开(\d+) (\d+(?:\.\d+)?)%")
e = html.escape


# ---------- 读入 ----------

def split_packet(md: str) -> dict:
    """正文切成标题、标题下的状态段、各 `## ` 节。"""
    title, lead, sections = "", [], []
    for line in (md or "").splitlines():
        if line.startswith("## "):
            sections.append({"heading": line[3:].strip(), "lines": []})
        elif sections:
            sections[-1]["lines"].append(line)
        elif line.startswith("# ") and not title:
            title = line[2:].strip()
        else:
            lead.append(line)
    return {"title": title, "lead": "\n".join(lead).strip(),
            "sections": [{"heading": s["heading"], "body": "\n".join(s["lines"]).strip()}
                         for s in sections]}


def split_cards(body: str) -> tuple[str, dict[int, dict]]:
    """逐场卡一节 →（卡前的说明，{场号: {summary, pre, items}}）。`items` 是（编号, 标题, 正文）。"""
    cards: dict[int, dict] = {}
    first = None
    for hit in _CARD.finditer(body or ""):
        first = hit.start() if first is None else first
        text = hit.group(3)
        marks = list(_ITEM.finditer(text))
        items = [(int(m.group(1)), m.group(2).strip(),
                  text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip())
                 for i, m in enumerate(marks)]
        cards[int(hit.group(1))] = {"summary": re.sub(r"<[^>]+>", "", hit.group(2)).strip(),
                                    "pre": text[:marks[0].start()].strip() if marks else text.strip(),
                                    "items": items}
    return ((body or "")[:first].strip() if first is not None else (body or "").strip()), cards


def _per_match(data_dir: Path, issue: str, nos: list[str],
               issue_doc: dict) -> tuple[dict[str, dict], dict[str, dict]]:
    """每场的系统一类型卡与研究原件：研究文件的定位与 `fact_check.issue_research` 相同，卡在研究旁边。
    顺手带上这一场体彩总进球盘的大 2.5 球去水概率（`over25`，只有对到竞彩的场才有）——它是
    市场价本身，不进类型概率（2026-11-28 量过：接进去在 805 场上看不出更准，证据第 21 节）。"""
    from nutmeg.decision import s1_market
    from nutmeg.decision.research_supplement import card_path, sidecar_path
    from nutmeg.decision.zucai_auto_judgment import _jczq_research_by_match_id, _research_path
    from nutmeg.decision.zucai_identity import load_channel_map

    zdir = Path(data_dir) / "zucai"
    day = str(issue_doc.get("sale_deadline") or "")[:10]
    try:
        mapped = {no: mid for mid, no in load_channel_map(zdir, issue).items()}
        jczq = _jczq_research_by_match_id(Path(data_dir), day) if day else {}
    except (OSError, ValueError):
        mapped, jczq = {}, {}
    out, studies = {}, {}
    for no in nos:
        research = _research_path(zdir, issue, no, mapped, jczq)
        doc = read_json(research, None) if research is not None else None
        if isinstance(doc, dict):
            studies[no] = {"doc": doc, "file": research.name, "path": research,
                           "supplement": sidecar_path(research).exists()}
        card = read_json(card_path(research), None) if research is not None else None
        if isinstance(card, dict) and isinstance(card.get("probs"), dict):
            try:
                over25 = s1_market.card_over25(research)
            except (OSError, ValueError):
                over25 = None
            out[no] = {**card, "over25": over25}
    return out, studies


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _results(zdir: Path, issue: str, nos: list[str], sidecar: dict) -> dict:
    """赛果：官方开奖（`official-results.json`，按场次顺序的一串面）优先；没有就用旁车 `results`
    （出包的人按媒体赛报填的 {场号: 面}）；都没有就是未开奖。"""
    official = (read_json(zdir / "official-results.json", {}) or {}).get(str(issue))
    if isinstance(official, str) and official.split():
        return {"label": "赛果（官方开奖）", "faces": dict(zip(nos, official.split(), strict=False))}
    media = sidecar.get("results")
    if isinstance(media, dict) and media:
        return {"label": "赛果（媒体赛报，官方未开奖）",
                "faces": {str(k): str(v) for k, v in media.items()}}
    return {"label": "赛果：未开奖", "faces": {}}


def history_path(data_dir: Path | str, issue: str) -> Path:
    """合并读数的同档历史默认放这里（`tier_decision_stats --last <期-1> --merged-json`）。"""
    return Path(data_dir) / "reports" / "tier-history" / f"{issue}.json"


def load(data_dir: Path | str, issue: str, *, history: Path | None = None) -> dict:
    from nutmeg.decision import match_types as mt
    from nutmeg.decision.packet_doc import load_packet

    zdir = Path(data_dir) / "zucai"
    try:
        md = (zdir / f"{issue}-packet.md").read_text(encoding="utf-8")
    except OSError:
        md = ""
    packet = load_packet(Path(data_dir), issue)
    issue_doc = read_json(zdir / f"{issue}-issue.json", {}) or {}
    legs_doc = read_json(zdir / f"{issue}-legs-base.json", {}) or {}
    legs = legs_doc.get("legs") or {}
    nos = [r["no"] for r in packet["rows"]]
    sidecar = read_json(zdir / f"{issue}-packet.json", {}) or {}
    s1, research = _per_match(Path(data_dir), issue, nos, issue_doc)
    library = _s1_library(data_dir)
    draft_doc = read_json(zdir / f"{issue}-draft.json", {}) or {}
    raw_load = (read_json(zdir / f"{issue}-team-load.json", {}) or {}).get("rows") or {}
    # 台账 `rows` 是 {场号: 行}（`team_load._write`）；旧写法按列表迭代只拿到键，§1f 回落一直是空的
    load_rows = {str(r.get("key", "")).rpartition("-")[2]: r for r in
                 (raw_load.values() if isinstance(raw_load, dict) else raw_load)
                 if isinstance(r, dict)}
    situ = _situ(data_dir, research, str(issue_doc.get("sale_deadline") or "")[:10], library, _teams(issue_doc))
    return {"issue": issue, "md": md, "packet": packet, "status": sidecar.get("workflow_status"),
            "issue_doc": issue_doc, "legs": legs, "s1": s1, "research": research,
            "matrix": _text(zdir / f"{issue}-counter-matrix.md"),
            "align": _text(zdir / f"{issue}-structure-align.md"),
            "dead": _text(zdir / f"{issue}-dead-align.md"), "load_rows": load_rows,
            "results": _results(zdir, issue, nos, sidecar),
            "draft": draft_doc, "view_draft": view_draft.of_draft(draft_doc),
            "brake": _brake(data_dir, issue),
            "money": _money(data_dir, issue),
            # 终审定稿按本期实际的帽核（刹车与常设定额取更严；26189 起，以前的期照旧）
            "caps": final_reconcile.caps(data_dir, issue) if final_reconcile.required(issue) else None,
            two_paths.FIELD: sidecar.get(two_paths.FIELD), jun_intent.FIELD: sidecar.get(jun_intent.FIELD), recommended.FIELD: sidecar.get(recommended.FIELD), "price_built_at": legs_doc.get("built_at"),
            "jq1": packet_final.jq1_ticket(data_dir, packet.get("final")),
            "shapes": _shapes(data_dir, issue, issue_doc, packet.get("final")),
            # 初稿 D0 读只写一次的 `<期>-draft-d0.json`（没有退回 draft.json）；两版不同时页面并排给最新版
            "draft_d0": draft_d0.d0_or_latest(zdir, issue)[0],
            "draft_versions": draft_d0.versions(zdir, issue),
            "d0_kept": draft_d0.d0_kept(zdir, issue),
            "latest_kept": draft_d0.latest_kept(zdir, issue),
            "prescription": legs_doc.get("prescription") if isinstance(legs_doc.get("prescription"), dict) else {},
            "board": packet_front.board_of(data_dir, issue, packet["rows"], legs),
            "history": packet_merged.load_history(history if history is not None
                                                  else history_path(data_dir, issue)),
            "difficulty_ref": difficulty_reference(data_dir),
            "situ": situ,
            "upset_tiers": upset_tier.for_page(issue, sidecar, nos, situ, research, issue_doc.get("sale_deadline")),
            "s1_status": _s1_status(data_dir, issue, library),
            "fi": _first_impression(data_dir, research),
            "tallies": ledger_rows(),
            "calm": upset_calm.page_progress(issue, issue_doc.get("sale_deadline")),
            "types": [{"id": t.id, "name": t.name, "axis": t.axis, "flag_at": t.flag_at}
                      for t in mt.TYPES]}


def _shapes(data_dir: Path | str, issue: str, issue_doc: dict, final) -> dict:
    """两队象限（`match_shape`，26189 起）；读不出来只让这一行写缺，不拦整页。"""
    try:
        return match_shape.for_issue(data_dir, issue, issue_doc, final)
    except Exception:          # noqa: BLE001  只展示
        return {"rows": {}, "jqc": []}


def _s1_library(data_dir: Path | str):
    """样本库建一次，局面格与自检共用；建不出来就是 None（两处都写缺）。"""
    from nutmeg.decision import s1_check

    try:
        return s1_check.load_library(Path(data_dir), packet_situ.SAMPLES, packet_situ.SCORES)
    except Exception:          # noqa: BLE001  影子格
        return None


def _teams(issue_doc: dict) -> dict[str, tuple]:
    """{场号: (主队, 客队)}，局面标记写队名用。"""
    return {str(m.get("match_no")): (m.get("home_team"), m.get("away_team"))
            for m in issue_doc.get("matches") or [] if isinstance(m, dict)}


def _situ(data_dir: Path | str, research: dict, deadline_day: str, library=None,
          teams: dict | None = None) -> dict:
    """系统一工作版的局面卡与最像的 k 场（`packet_situ`，影子）；出错只让这一格写缺，不拦整页。"""
    try:
        return packet_situ.load(data_dir, research, deadline_day, library=library, teams=teams)
    except Exception:          # noqa: BLE001  影子格：任何读数出错都不影响分析包其余部分
        return {}


def _first_impression(data_dir: Path | str, research: dict) -> dict:
    """系统一盲看第一印象（F30，2026-12-22；只展示）：每场研究旁的 `fi-` 侧车一行 + 实验进度（只报场数）。
    出错只让这一节写缺，不拦整页。"""
    from nutmeg.decision import first_impression as fi

    try:
        rows = {no: fi.row_for(r["path"]) for no, r in research.items() if r.get("path") is not None}
        return {"rows": rows, "progress": fi.progress(Path(data_dir))}
    except Exception:          # noqa: BLE001  影子格
        return {}


def _s1_status(data_dir: Path | str, issue: str, library=None) -> dict | None:
    """系统一本期自检（`s1_check.check_issue`，影子）：页首一行「系统一本期工作状态 N/14」。"""
    from nutmeg.decision import s1_check

    try:
        return s1_check.check_issue(data_dir, issue, library=library)
    except Exception:          # noqa: BLE001  影子：自检出错不拦整页
        return None


def _s1_status_html(view: dict) -> str:
    rep = view.get("s1_status")
    if not rep:
        return '<p class="sub s1-status">系统一本期工作状态：自检没跑出来（影子，不影响本页其余部分）。</p>'
    head = (f"系统一本期工作状态 {rep['ok']}/{rep['total']}（开球前有局面卡 {rep['pre_kickoff']}/"
            f"{rep['total']}，现行口径 {rep['current']}/{rep['total']}；影子，只展示、不拦票）")
    if not rep["missing"]:
        return f'<p class="sub s1-status">{e(head)}</p>'
    items = "".join(f"<li>{e(x)}</li>" for x in rep["missing"])
    return (f'<div class="notice s1-status"><b>{e(head)}</b>'
            f"<ul>{items}</ul></div>")


def _brake(data_dir: Path | str, issue: str) -> dict | None:
    """这一期的刹车 / 期前定额（`bankroll.issue_brake`）；读不了 → None（票形对照按原价初稿）。"""
    from nutmeg.decision.bankroll import issue_brake

    try:
        return issue_brake(Path(data_dir), issue)
    except (OSError, ValueError, TypeError, KeyError):
        return None


def _money(data_dir: Path | str, issue: str) -> dict | None:
    """「钱的状态」（27001 起，`free_allowance.money_view`）；更早的期 None；算不出 → {"error": …}。"""
    from nutmeg.decision.free_allowance import money_view

    try:
        return money_view(data_dir, issue)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return {"error": repr(exc)[:160]}


# ---------- 小件 ----------

def _view_label(view: dict, no: str) -> str | None:
    """这一场在 14 场看法稿里的标记：单 X / 双 XY / 包（倾向 X）。没有看法稿 → None。"""
    doc = view.get("view_draft")
    if not doc or no not in doc["faces"]:
        return None
    return view_draft.label(doc["faces"][no], view["packet"]["by_no"].get(no))


def _markdown(html: bool = True):
    from markdown_it import MarkdownIt

    return MarkdownIt("commonmark", {"html": html}).enable("table")


def inline_md(text) -> str:
    """旁车里的短文字 → 行内 HTML：与底稿正文同一套 markdown 行内转换（反引号→等宽、两个星号→加粗），
    但不放行原始 HTML——尖括号照样转义，旁车文字变不成可执行的标签。"""
    return _markdown(html=False).renderInline(str(text or ""))


def md_html(text: str) -> str:
    """一段正文 → HTML：表格包进横向滚动的盒子，折叠块默认展开（Jun：折叠的内容每期都要看）。"""
    out = _markdown().render(text or "")
    out = out.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    return re.sub(r"<details(?![^>]*\bopen\b)", "<details open", out)


def _prose(text: str) -> str:
    return f'<div class="prose">{md_html(text)}</div>' if (text or "").strip() else ""


def _pct(v: float) -> str:
    return f"{v * 100:.0f}"


def _faces(p: list[float] | None, kept: str | None) -> str:
    """3/1/0 三段条：留的面实色，排掉的面斜纹，丢的场全灰。没有价就写缺。"""
    if not p:
        return '<span class="sub">市场价：缺</span>'
    off = not kept or not set(kept) <= set("310")
    segs = "".join(
        f'<span class="seg {"off" if off else ("keep" if f in kept else "cut")}" '
        f'style="flex:{p[_FACE_AT[f]]:.1f}"><b>{f}</b> {p[_FACE_AT[f]]:.0f}</span>' for f in "310")
    return (f'<div class="faces" role="img" aria-label="主胜 {p[0]:.0f}，平 {p[1]:.0f}，'
            f'客胜 {p[2]:.0f}">{segs}</div>')


def _dots(r: dict) -> str:
    marks = r.get("marks") or {}
    if r.get("k") is None or not marks:
        return '<span class="nodots">不数条件</span>'
    spans = []
    for i in range(1, int(r["n"]) + 1):
        mark = marks.get(str(i))
        cls = "on" if mark == "✓" else ("ask" if mark == "?" else "")
        spans.append(f'<span class="dot {cls}">{_CIRC[i - 1]}</span>')
    return (f'<span class="dots" aria-label="条件成立 {r["k"]} 条，共 {r["n"]} 条">{"".join(spans)}'
            f'</span><span class="kn">{r["k"]}/{r["n"]}</span>')


def _reading_of(r: dict) -> dict | None:
    """B/b 档许可的读法（26185 起否决项：强·可单 / 可单 / 否决 / 底部格；更早的包按条数口径）。
    边线场按低一档读（b 档线上方降成 C 就不读）。许可本身由 `load_packet` 挂在行上，这里只排版。"""
    from nutmeg.decision.packet_doc import licence_reading

    if r.get("edge_down") and r.get("tier") == "b":
        return None
    return licence_reading(r)


def _reading(r: dict) -> str:
    rd = _reading_of(r)
    if rd is None:
        return ""
    return f'<span class="rd rd-{rd["key"]}" title="{e(rd["note"])}">{e(rd["label"])}</span>'


def _action(default: str | None) -> str:
    if not default:
        return '<span class="act drop">缺</span>'
    if default == "丢":
        return '<span class="act drop">丢</span>'
    if set(default) <= set("310"):
        word = {1: "单", 2: "双", 3: "包"}[len(default)]
        return f'<span class="act {"one" if len(default) == 1 else "dbl"}">{word} {default}</span>'
    return f'<span class="act dbl">{e(default)}</span>'


def _lineup(r: dict) -> str:
    if not r.get("lineup_at"):
        return ""
    seen = r.get("lineup_before_close")
    word = "停售前可见" if seen else "停售后才出"
    return f'<span class="lu {"ok" if seen else "late"}">首发 {e(str(r["lineup_at"]))} · {word}</span>'


def _top(card: dict, group: list[dict]) -> tuple[float, str] | None:
    probs = card["probs"]
    best = sorted(((probs.get(t["id"]) or 0, t["name"]) for t in group), reverse=True)
    return best[0] if best and best[0][0] > 0 else None


def _s1_line(card: dict | None, types: list[dict], *, implied: bool = False) -> str:
    """一览的系统一画像。`implied`（26191 起）：点到的「翻车」写明是市场价反推，不标红。"""
    if card is None:
        return '<span class="sub">系统一：缺</span>'
    names = {t["id"]: t["name"] for t in types}
    parts = [f"{name} {_pct(v)}" for axis in ("result", "shape")
             if (hit := _top(card, [t for t in types if t["axis"] == axis])) for v, name in [hit]]
    chips = "".join(f'<span class="tag">{e(names.get(i, i))} {_pct(card["probs"][i])}（市场价反推）</span>'
                    if implied and i == "upset" else
                    f'<span class="hit">{e(names.get(i, i))} {_pct(card["probs"][i])}</span>'
                    for i in card.get("flagged") or [] if card["probs"].get(i) is not None)
    return f'<span>{" · ".join(parts) or "没有可用的价"}</span>{chips}'


def _fav_band(card: dict) -> str | None:
    """这一场热门在哪一档：hot（≥57%）/ mild（45%–57%）/ even（没有 ≥45% 的面）；没价是 None。
    看卡里结果轴哪一组有概率（类型表 t0 的 HOT / MILD 线），这里不重算价、不动线。"""
    probs = card["probs"]
    if probs.get("upset") is None:
        return None
    for band, ids in (("hot", ("hot_win", "hot_held", "hot_lost")),
                      ("mild", ("mild_win", "mild_miss")), ("even", ("even_split", "even_draw"))):
        if any((probs.get(i) or 0) > 0 for i in ids):
            return band
    return None


def _upset_meter(card: dict, label: str, cell: str) -> str | None:
    """翻车一格在热门不到 57% 时的读数（2026-12-17 Jun「只改展示，不动热门线」）：45%–57% 写
    小热门不胜（卡里的 `mild_miss`，斜纹条、没有门槛竖线、不算点到），以下写「无 ≥45% 热门」。
    热门 ≥57% 或没价 → None，照原来的翻车条 / 缺。"""
    band = _fav_band(card)
    if band == "even":
        return f'<{cell} class="mt na">{label}<span class="mv">无 ≥45% 热门</span></{cell}>'
    v = card["probs"].get("mild_miss")
    if band != "mild" or v is None:
        return None
    return (f'<{cell} class="mt mild" title="小热门（45%–57%）不胜的概率＝1−热门价；不设门槛，不算点到">'
            f'{label}<span class="meter"><span class="fill" style="width:{min(v / 0.6, 1) * 100:.0f}%">'
            f'</span></span><span class="mv">{_pct(v)}</span><small class="mk">小热门不胜</small></{cell}>')


def _dog_meter(card: dict, label: str, cell: str) -> str:
    """弱方取胜一格（2026-12-17 Jun「放出来，和翻车格并排」）：读卡里的 `dog_win`，不重算。
    没有门槛、不算点到；卡里没有这个数写「缺」，是 0（没有一方赛前价不到 30%）写「无 <30% 的一方」。"""
    v = card["probs"].get("dog_win")
    if v is None:
        return f'<{cell} class="mt dog">{label}<span class="mv">缺</span></{cell}>'
    if v <= 0:
        return f'<{cell} class="mt dog na">{label}<span class="mv">无 &lt;30% 的一方</span></{cell}>'
    return (f'<{cell} class="mt dog" title="赢球一方赛前价不到 30% 的概率；只算输球那一半，不含平；'
            f'不设门槛，不算点到">{label}<span class="meter"><span class="fill" '
            f'style="width:{min(v / 0.6, 1) * 100:.0f}%"></span></span>'
            f'<span class="mv">{_pct(v)}</span></{cell}>')


def _meters(card: dict, types: list[dict], *, cell: str = "span") -> str:
    """五个带追问的类：条长是概率，竖线是门槛，过门槛的标色。翻车一格在热门不到 57% 的场改读
    小热门不胜 / 无 ≥45% 热门（`_upset_meter`）；紧挨翻车的是弱方取胜（`_dog_meter`，无门槛）。"""
    at = {t["id"]: t["flag_at"] for t in types}
    names = {t["id"]: t["name"] for t in types}
    out = []
    for i in _FLAG5:
        v, line = card["probs"].get(i), at.get(i)
        if i == "upset" and (other := _upset_meter(
                card, "" if cell == "td" else f"{e(names[i])} ", cell)) is not None:
            out.append(other)
        elif v is None or not line:
            out.append(f'<{cell} class="mt"><span class="mv">缺</span></{cell}>')
        else:
            label = "" if cell == "td" else f"{e(names[i])} "
            out.append(
                f'<{cell} class="mt {"on" if i in (card.get("flagged") or []) else ""}">{label}'
                f'<span class="meter"><span class="fill" style="width:{min(v / 0.6, 1) * 100:.0f}%"></span>'
                f'<span class="tick" style="left:{min(line / 0.6, 1) * 100:.0f}%"></span></span>'
                f'<span class="mv">{_pct(v) if v > 0 else "—"}</span></{cell}>')
        if i == "upset":
            out.append(_dog_meter(card, "" if cell == "td" else f"{e(names.get('dog_win', '弱方取胜'))} ",
                                  cell))
    return "".join(out)


def _shape_bar(card: dict, types: list[dict]) -> str:
    shape = [t for t in types if t["axis"] == "shape"]
    probs = card["probs"]
    segs = "".join(
        f'<span class="sh {cls}" style="flex:{(probs.get(t["id"]) or 0) * 100:.1f}" '
        f'title="{e(t["name"])} {_pct(probs.get(t["id"]) or 0)}">'
        f'{_pct(probs[t["id"]]) if (probs.get(t["id"]) or 0) >= 0.13 else ""}</span>'
        for t, cls in zip(shape, _SHAPE_CLS, strict=False))
    best = _top(card, shape)
    label = f"{best[1]} {_pct(best[0])}" if best else "缺"
    return (f'<div class="shape" role="img" aria-label="比分形态最可能：{e(label)}">{segs}</div>'
            f'<div class="sub">最可能：{e(label)}</div>')


def _axis_text(card: dict, types: list[dict], axis: str) -> str:
    probs = card["probs"]
    rows = sorted(((probs.get(t["id"]) or 0, t["name"]) for t in types if t["axis"] == axis),
                  reverse=True)
    return " · ".join(f"{e(name)} {_pct(v)}" for v, name in rows if v >= 0.005) or "缺"


# ---------- 各屏 ----------

def _match(view: dict, no: str) -> dict:
    """一场的名字、联赛、开球与市场价：名字与开球取期次文件；市场价先取卡头那一行（正文写的价），
    再取旁车这一行的 `market`（出包时的报价），都没有才退到 legs-base。"""
    doc = next((m for m in view["issue_doc"].get("matches") or []
                if str(m.get("match_no")) == no), {})
    card = view["cards"].get(int(no)) or {}
    head = [x.strip() for x in (card.get("summary") or "").split("｜")]
    name = (f'{doc["home_team"]}-{doc["away_team"]}' if doc.get("home_team")
            else re.sub(r"^\d+\s*", "", head[0]) if head and head[0] else f"场 {no}")
    hit = _MARKET.search(card.get("summary") or "")
    fair = (view["legs"].get(no) or {}).get("fair") or {}
    quoted = (view["packet"]["by_no"].get(no) or {}).get("market") or {}
    if hit:
        p = [float(x) for x in hit.groups()]
    elif all(isinstance(quoted.get(f), (int, float)) for f in "310"):
        p = [float(quoted[f]) for f in "310"]
    elif all(isinstance(fair.get(k), (int, float)) for k in ("home", "draw", "away")):
        p = [fair[k] * 100 for k in ("home", "draw", "away")]
    else:
        p = None
    when = str(doc.get("kickoff_bj") or "")[5:]
    return {"name": name, "meta": " · ".join(x for x in (doc.get("competition"), when) if x),
            "p": p}


def _merged(view: dict, r: dict) -> dict:
    """这一场的合并四行与原始档（`packet_merged`）：价取 legs-base fair，没有再用页面的 3/1/0。"""
    leg = view["legs"].get(r["no"]) or {}
    price = packet_merged.price_of(leg, _match(view, r["no"])["p"])
    fav = packet_merged.fav_face(price)
    m = packet_merged.merged(r, leg, fav)
    m["fatigue"] = fatigue_upset.of_view(view, r, fav)        # 翻车两步（2026-12-15），独立一行
    return {"tier": packet_merged.raw_tier(price), "m": m}


def _board_row(view: dict, r: dict) -> str:
    m = _match(view, r["no"])
    home, _, away = m["name"].partition("-")
    cover = r.get("cover_if_double") or {}
    cut = ""
    if cover.get("drop") and isinstance(cover.get("drop_p"), (int, float)):
        cut = f'{"若放双：" if r.get("default") == "丢" else ""}排 {e(str(cover["drop"]))}（{cover["drop_p"]:.0f}%）'
    elif r.get("dead"):
        cut = e(str(r["dead"]))
    look = _view_label(view, r["no"])
    tags = f'<span class="tag look">看法 {e(look)}</span>' if look else ""
    tags += "".join(f'<span class="tag">{e(str(f))}</span>' for f in r.get("flags") or []
                    if not packet_merged.is_merged_flag(f))
    kept = {True: "初稿留", False: "初稿丢"}.get(r.get("draft_kept"))
    # Jun 2026-12-22 定了留这一列并标明；26190 起归新一版 S2b（lab.kept_column_note）
    exp, note = kept_column_note("初稿留丢", view["issue"])
    tags += f'<span class="tag" title="{exp} {note}">{kept}（{note}）</span>' if kept else ""
    tags += '<span class="tag">◇ 研究未收敛</span>' if r.get("converged") is False else ""
    on = upset_tier.shown(view["issue"])            # 26191 起：三档标签，常亮的标记不在一览出现
    tags += packet_situ.board_tag((view.get("situ") or {}).get(r["no"]), count=not on)
    flip = upset_tier.plain_flip(r.get("flip")) if on else str(r.get("flip") or "")
    ut = upset_tier.board_html(upset_tier.by_no(view.get("upset_tiers")).get(r["no"]))
    edge = "↓" if r.get("edge_down") else ""
    return f'''<a class="row" href="#m{r["no"]}">
  <div class="c-name"><span class="no">{r["no"]}</span><div><div class="vs">{e(home)} <i>对</i> {e(away)}</div>
    <div class="sub">{e(m["meta"])}</div></div></div>
  <div class="c-faces">{_faces(m["p"], r.get("default"))}<div class="sub">{cut}</div></div>
  <div class="c-tier"><span class="tier t{e(str(r.get("tier")))}">{e(str(r.get("tier")))}{edge}</span>{_dots(r)}{_reading(r)}</div>
  <div class="c-act">{_action(r.get("default"))}</div>
  <div class="c-s1">{_s1_line(view["s1"].get(r["no"]), view["types"], implied=on)}</div>
  <div class="c-watch"><div>{e(str(r.get("watch") or ""))}</div>{_lineup(r)}</div>
  {ut}<div class="c-flip"><span class="lab">翻车面</span>{e(flip or "—")}{" " + tags if tags else ""}</div>
  <div class="c-merged">{packet_merged.board_chips(_merged(view, r)["m"], e, lit=not on)}</div>
</a>'''


def _board(view: dict) -> str:
    from nutmeg.decision.packet_doc import licensed_single

    rows = view["packet"]["rows"]
    if not rows:
        return '<p class="notice">旁车里没有决策表的行，一览出不来。</p>'
    licensed = sum(1 for r in rows if licensed_single(r))
    vetoed = [r["no"] for r in rows if r.get("tier") in ("B", "b")
              and (r.get("licence") or {}).get("rule") == "veto" and not licensed_single(r)]
    rule = ("B/b 档没有否决项（底部格、锚方 fail、预警 ≥2）就许可单，A 档仍按条件 ≥4/5；"
            if any((r.get("licence") or {}).get("rule") == "veto" for r in rows)
            else "许可条件成立 4 条以上才许可单（26184 及以前的条数口径）；")
    veto_note = f"有否决项的 B/b 场：{'、'.join(vetoed)}。" if vetoed else ""
    groups = (
        ("可单选档", f"A、B、b 档。{rule}本期许可单 {licensed} 条。{veto_note}",
         lambda r: r.get("tier") in ("A", "B", "b")),
        ("C 档", "默认放双，排掉概率最小的一面；博胆另看五条件。", lambda r: r.get("tier") == "C"),
        ("D 档", "任九默认丢；不够九场才拉进来当双。", lambda r: r.get("tier") == "D"),
    )

    def order(r):
        p = _match(view, r["no"])["p"] or [0]
        return (_TIERS.index(r["tier"]) if r.get("tier") in _TIERS else 9, -(r.get("k") or 0), -max(p))

    out = [upset_tier.block_html(view.get("upset_tiers"), view["packet"].get("final")) + packet_merged.tier_table([{"no": r["no"], **_merged(view, r)} for r in rows],
                                    view.get("history"), view["issue"], e)]
    for title, note, pick in groups:
        group = sorted((r for r in rows if pick(r)), key=order)
        if not group:
            continue
        out.append(
            f'<div class="grp"><h3>{title}<span class="count">{len(group)} 场</span></h3>'
            f'<p class="note">{note}</p><div class="hdr" aria-hidden="true"><span>场次</span>'
            "<span>市场 3 / 1 / 0</span><span>档与条件</span><span>默认</span><span>系统一画像</span>"
            "<span>赛前看谁</span></div>" + "".join(_board_row(view, r) for r in group) + "</div>")
    rest = [r for r in rows if r.get("tier") not in _TIERS]
    if rest:
        out.append('<div class="grp"><h3>档位未写</h3>' + "".join(_board_row(view, r) for r in rest)
                   + "</div>")
    return "".join(out)


def _s1_section(view: dict) -> str:
    types, cards, rows = view["types"], view["s1"], view["packet"]["rows"]
    names = {t["id"]: t["name"] for t in types}
    at = {t["id"]: t["flag_at"] for t in types}
    if not cards:
        return ('<section id="s1x"><h2>系统一：每场像哪种比赛</h2><p class="notice">这一期没有类型卡'
                "（`nutmeg research types --issue` 没跑，或研究还没落盘）。</p></section>")
    hits = []
    trs = []
    for r in rows:
        card = cards.get(r["no"])
        name = _match(view, r["no"])["name"]
        head = f'<th scope="row"><a href="#m{r["no"]}">{r["no"]} {e(name)}</a></th>'
        if card is None:
            trs.append(f'<tr>{head}<td colspan="9" class="sub">缺类型卡</td></tr>')
            continue
        flagged = [i for i in card.get("flagged") or [] if card["probs"].get(i) is not None]
        if flagged:
            hits.append(f"{r['no']} {name}（" + "、".join(
                f"{names.get(i, i)} {_pct(card['probs'][i])}" for i in flagged) + "）")
        over = card.get("over25")
        trs.append(f'<tr>{head}<td class="res">{_axis_text(card, types, "result")}</td>'
                   f'<td class="shp">{_shape_bar(card, types)}</td>{_meters(card, types, cell="td")}'
                   f'<td class="mv">{_pct(over) if isinstance(over, (int, float)) else "—"}</td></tr>')
    dog_head = (f'<th scope="col" class="mh">{e(names.get("dog_win", "弱方取胜"))}'
                '<small>不设门槛；只算输球，不含平</small></th>')
    heads = "".join(f'<th scope="col" class="mh">{e(names[i])}<small>门槛 {_pct(at[i])}'
                    f'{"；45–57% 的场是小热门不胜" if i == "upset" else ""}</small></th>'
                    + (dog_head if i == "upset" else "")
                    for i in _FLAG5 if at.get(i))
    legend = "".join(f'<span><i class="sw {cls}"></i>{e(t["name"])}</span>' for t, cls in
                     zip([t for t in types if t["axis"] == "shape"], _SHAPE_CLS, strict=False))
    miss = "、".join(names[i] for i in _FLAG5 if not any(i in (c.get("flagged") or [])
                                                        for c in cards.values()))
    lead = (f"本期点到 {len(hits)} 场：{'；'.join(hits)}。" if hits else "本期没有一场被点到。")
    lead += f"{miss} 没有一场过门槛。" if miss and hits else ""
    model = any(isinstance(c.get("model"), dict) and not c["model"].get("skipped")
                for c in cards.values())
    return f'''<section id="s1x"><h2>系统一：每场像哪种比赛</h2>
<p class="lead">系统一把市场价换算成 28 类比赛形态的概率。{e(lead)}</p>
<div class="legend">{legend}</div>
<div class="scroll"><table class="s1"><thead><tr><th scope="col">场次</th><th scope="col">结果轴（7 类）</th>
<th scope="col">比分轴（7 类）</th>{heads}<th scope="col" class="mh">大 2.5 球<small>体彩总进球价</small></th></tr></thead><tbody>{"".join(trs)}</tbody></table></div>
<p class="sub">读法：结果轴与比分轴各 7 类，每场恰好落在其中一类；五个标记可以叠加，过门槛（历史前一成）
记为点到，条上的竖线是门槛。
翻车一格：热门 ≥57% 的场是翻车（热门不胜）的概率，对门槛读；热门 45%–57% 的场写小热门不胜的概率
（斜纹条，不设门槛，不算点到）；没有 ≥45% 面的场写「无 ≥45% 热门」。这个数就是 1 − 热门价；57% 是档位线口径，
回测里翻车率随热门价平滑变化（外部 12,011 场：36–39 档 35.0%、39–41 档 38.4%、41–43 档 38.1%），门槛上下没有跳变，
所以两种数可以并排比。
弱方取胜一格紧挨翻车：翻车＝热门不胜（平 + 负）；弱方取胜只算输球那一半，不含平，
而且只算赛前价不到 30% 的一方赢（卡里的 dog_win，不另算）。不设门槛，不算点到；
没有一方不到 30% 的场写「无 &lt;30% 的一方」，旧卡没有这个数写「缺」。半场到全场的 7 类和两个半场标记，市场价算不出来，这里不列。
最后一列是体彩总进球盘的大 2.5 球概率（只有对到竞彩的场才有），它是市场价本身，没有进前面各类的换算。
这些数字是市场价的另一种读法，不是独立于价格的判断，不要当成第二个证据。{"本地模型一栏有数，见各场卡。" if model else "本地模型一栏没有数。"}
只展示，不改默认动作。</p></section>'''


def _fi_section(view: dict) -> str:
    """系统一盲看第一印象（F30，2026-12-22 Jun「在分析包里并排显示，标『未验证』」）：每场一行。
    只展示：不进档位、票面、胆表、人裁清单。盲显示（照 F27）：只有进度，不出现这条实验的累计开出。"""
    from nutmeg.decision import first_impression as fi

    got = view.get("fi") or {}
    rows = got.get("rows") or {}
    trs = []
    for r in view["packet"]["rows"]:
        name = _match(view, r["no"])["name"]
        head = f'<th scope="row"><a href="#m{r["no"]}">{r["no"]} {e(name)}</a></th>'
        row = rows.get(r["no"])
        if r["no"] not in rows:
            trs.append(f'<tr>{head}<td colspan="3" class="sub">没有研究</td></tr>')
            continue
        if row is None:
            trs.append(f'<tr>{head}<td colspan="3" class="sub">没有第一印象（不在范围：没有 ≥45% 的热门；'
                       "或研究落盘时已开球）</td></tr>")
            continue
        side = {"3": "主", "0": "客"}.get(row.get("fav") or "", "—")
        shape = fi.SHAPE_ZH.get(row.get("shape") or "", "—")
        later = row.get("latest")
        extra = (f'<br><small>研究重写后另记：热门胜 {later["p_fi"] * 100:.0f}% → {e(later["stance"])}'
                 "（不计数）</small>" if later and later.get("p_fi") is not None else "")
        trs.append(f'<tr>{head}<td>{e(fi.line_for(row))}{extra}</td><td>{e(side)}</td>'
                   f'<td class="sub">{e(shape)}</td></tr>')
    prog = got.get("progress")
    prog_line = fi.progress_line(prog) if prog else "F30 进度：读不出来"
    lead = ("每场深研删掉价格之后交给 Haiku，只告诉它哪边是热门，问热门 90 分钟赢的概率；"
            "和市场并排，差 ≥5 个点算意见不同（看衰 / 看好）。")
    note = ("读法：两个数都用登记时冻结的再校准（训练段 ≤ 2026-11-30 的 641 场上拟合，证据 §28）："
            "第一印象＝Haiku 原始概率再校准，市场＝修正去水的热门价再校准。这是前瞻实验 F30 的记录，"
            "未验证：只展示，不进档位、票面、胆表、人裁清单；每场以第一份研究那次为准，研究重写后另记、"
            f"不计数。{prog_line}。")
    return ('<section id="fi"><h2>系统一：第一印象（盲看，未验证）</h2>'
            f'<p class="lead">{e(lead)}</p>'
            '<div class="scroll"><table class="s1 fi"><thead><tr><th scope="col">场次</th>'
            '<th scope="col">第一印象（盲看，未验证）</th><th scope="col">热门</th>'
            f'<th scope="col">形态（只描述）</th></tr></thead><tbody>{"".join(trs)}</tbody></table></div>'
            f'<p class="sub">{e(note)}</p></section>')


def _deaths(view: dict, shape: dict, s2_body: str) -> list[tuple[str, str, float]]:
    """主形最可能死在哪：旁车有 `deaths` 就用它；没有就从 §2 并排表里这张票那一行的原文抄。"""
    given = shape.get("deaths")
    if isinstance(given, list):
        return [(str(d.get("no")), str(d.get("face")), float(d.get("p")))
                for d in given if isinstance(d, dict) and isinstance(d.get("p"), (int, float))][:5]
    want = " ".join(f"{no}·{f}" for no, f in sorted(
        (shape.get("faces") or {}).items(), key=lambda kv: int(kv[0])))
    line = next((x for x in s2_body.splitlines() if x.startswith("|") and want in x), "")
    return [(no, face, float(p)) for no, face, p in _DEATH.findall(line)][:5]


def _view_ticket(view: dict) -> str:
    """§2 的 14 场看法稿：14 格完整面，包的格下面写倾向面（缺写「缺」）。"""
    doc = view.get("view_draft")
    if not doc:
        return '<p class="notice">14 场看法稿：缺（draft.json 没有研究处方）。</p>'
    by_no = view["packet"]["by_no"]
    cells = []
    for no, face in doc["faces"].items():
        k = view_draft.kind(face)
        lean = view_draft.lean_of(by_no.get(no))
        sub = f'<span class="cn">倾 {e(lean or "缺")}</span>' if k == "full" else ""
        cells.append(f'<div class="cell {k}"><span class="cn">{no}</span><span class="cf">{e(face)}</span>{sub}</div>')
    c = doc["counts"]
    price = f"¥{doc['sfc_yuan']:,}" if isinstance(doc.get("sfc_yuan"), (int, float)) else "缺"
    p = f"{doc['p'] * 100:.4f}%" if isinstance(doc.get("p"), (int, float)) else "缺"
    whys = "".join(f'<li><b>{e(no)}</b> 包（倾向 {e(view_draft.lean_of(by_no.get(no)) or "缺")}）：'
                   f'{e(str((by_no.get(no) or {}).get("full_why") or "缺（为什么看不透没写）"))}</li>'
                   for no, face in doc["faces"].items() if view_draft.kind(face) == "full")
    return f'''<div class="tk look"><div class="tkh"><b>{e(view_draft.LABEL)}</b><span class="warnchip">不是票</span></div>
<div class="strip">{"".join(cells)}</div>
<div class="tkn"><span><small>单 / 双 / 包</small>{c["single"]} / {c["double"]} / {c["full"]}</span><span><small>胜负彩全买</small>{price}</span><span><small>全对（按市场价）</small>{p}</span></div>
{f'<ul class="lookwhy">{whys}</ul>' if whys else ""}
<p class="sub">我们对 14 场每一场的最终看法（研究处方，draft.json），不计成本。单和双判得严；包只在实在看不透时用——包等于这场样本作废，所以包也留一个倾向面和看不透的理由（26185 起必填）。</p></div>'''


def _ticket(view: dict, s2_body: str) -> str:
    look = _view_ticket(view)
    shape = view["packet"].get("main_shape")
    if not isinstance(shape, dict) or not shape.get("faces"):
        return look
    faces = shape["faces"]
    cells = []
    for r in view["packet"]["rows"]:
        f = faces.get(r["no"])
        kind = "none" if not f else ("single" if len(f) == 1 else "double")
        cells.append(f'<div class="cell {kind}"><span class="cn">{r["no"]}</span>'
                     f'<span class="cf">{e(f) if f else "·"}</span></div>')
    deaths = _deaths(view, shape, s2_body)
    dead = ""
    if deaths:
        top = max(p for _, _, p in deaths) or 1
        dead = ('<div class="dead"><small>最可能死在哪（排掉的面开出的概率，照抄预审）</small><ol>' + "".join(
            f'<li><span>{e(no)} 开 {e(face)}</span><span class="db"><span style="width:{p / top * 100:.0f}%">'
            f'</span></span><span class="dv">{p:.0f}%</span></li>' for no, face, p in deaths) + "</ol></div>")
    price = f"¥{shape['price']:,}" if isinstance(shape.get("price"), (int, float)) else "缺"
    p = f"{shape['p'] * 100:.1f}%" if isinstance(shape.get("p"), (int, float)) else "缺"
    chip = "" if shape.get("licensed", True) else '<span class="warnchip">单未获许可</span>'
    empty = (view["packet"].get("default") or {}).get("action") == "空仓"
    return f'''<p class="lead">{"许可单不够规则 a 要的条数，下面这张只是字典参考形。" if empty else "机器给的字典主形。"}票面由你定。</p>
<div class="tk"><div class="tkh"><b>{e(str(shape.get("label") or "主形"))}</b>{chip}</div>
<div class="strip">{"".join(cells)}</div>
<div class="tkn"><span><small>票价</small>{price}</span><span><small>全对概率</small>{p}</span></div>{dead}</div>{look}'''


def _verdict(view: dict) -> str:
    """底稿 §0 的读数块：规则 a 的许可单条数（不再把「空仓」当结论词，2026-12-14）、理由、板型条。"""
    from nutmeg.decision.packet_doc import licensed_single

    default = view["packet"].get("default") or {}
    rows = view["packet"]["rows"]
    licensed = sum(1 for r in rows if licensed_single(r))
    word = {"空仓": "许可单不够", "出票": "许可单够"}.get(str(default.get("action")), default.get("action") or "缺")
    counts = {t: sum(1 for r in rows if r.get("tier") == t) for t in _TIERS}
    bar = "".join(f'<span class="tbar k{t}" style="flex:{n}">{t} {n}</span>'
                  for t, n in counts.items() if n)
    label = "，".join(f"{t} 档 {n} 场" for t, n in counts.items() if n)
    return f'''<div class="verdict"><div class="vmain"><small>规则 a · 许可单 {licensed} 条</small>
<strong>{e(str(word))}</strong></div>
<p style="margin:0;max-width:72ch">{e(str(default.get("reason") or ""))}</p>
{f'<div class="tierbar" role="img" aria-label="板型：{label}">{bar}</div>' if bar else ""}</div>'''


def _conditions(text: str) -> str | None:
    """许可条件那一格：「① ✗ … ② ✓ …」拆成一条一行。拆不出就返回 None，照原文排。"""
    parts = re.split(r"(?=[①②③④⑤⑥⑦] ?[✓✗?？])", text)
    if len(parts) < 3:
        return None
    rows = []
    for part in parts[1:]:
        mark = part[1:].lstrip()[:1]
        cls = {"✓": "y", "✗": "n"}.get(mark, "q")
        body = part[1:].lstrip()[1:].strip()
        rows.append(f'<li><span class="{cls}">{part[0]} {e(mark)}</span><span>{_inline(body)}</span></li>')
    return _prose(parts[0].strip().lstrip("｜").strip()) + f'<ul class="marks">{"".join(rows)}</ul>'


def _inline(text: str) -> str:
    return _markdown().renderInline(text)


def _item_body(text: str) -> str:
    """卡里一格的正文：行内的「｜」是并列的小段，拆成各自一段；表格与列表行不动。"""
    lines = []
    for line in text.splitlines():
        plain = line and not line.lstrip().startswith(("|", "-", "*", ">", "#"))
        lines.append(line.lstrip("｜").replace("｜", "\n\n") if plain else line)
    return _prose("\n".join(lines))


_TITLES = {1: "读法与默认动作", 2: "锚方中轴·洞·价态", 3: "翻车面与标签", 4: "许可条件",
           5: "反证矩阵（本场的行，机器底稿）", 6: "同格历史与死亡同构", 7: "赛程损耗（只列事实）",
           8: "平局判读", 9: "人群", 10: "停售前拿不到的信息", 11: "取证", 12: "系统一类型",
           13: "局面卡与最像的历史场（影子）"}
_SIDE = {"home": "主队", "away": "客队", "both": "两边", "none": "无"}
_STRENGTH = {"none": "无", "weak": "弱", "real": "真实", "strong": "强"}
_CITE = re.compile(r"(https?://\S+) ｜ ([^\n]+?)(?=$|[。；\n])")


def _cited(text) -> str:
    """研究引用制的「URL ｜ 原句」→ 可点的来源链接加原句。"""
    return _CITE.sub(r"[来源](\1)「\2」", str(text or ""))


def _table_row(md: str, no: str) -> str | None:
    """机器底稿的跨场表里这一场的那一行，连表头一起返回。"""
    lines = [x for x in (md or "").splitlines() if x.startswith("|")]
    row = next((x for x in lines[2:] if re.match(rf"\|\s*{re.escape(no)}(?=[\s|])", x)), None)
    return "\n".join([lines[0], lines[1], row]) if row and len(lines) >= 3 else None


def _matrix_slice(md: str, no: str) -> str | None:
    hit = re.search(rf"^### 场 {re.escape(no)} (.*?)\n(.*?)(?=^### 场 |\Z)", md or "", re.M | re.S)
    return f"场 {no} {hit.group(1).strip()}\n\n{hit.group(2).strip()}" if hit else None


def _research_md(study: dict | None) -> str:
    """取证一格：研究原件里写下的观察、事件与来源，原样列出（不摘要、不改写）。"""
    if not study:
        return "没有研究文件，取证缺。"
    doc = study["doc"]
    sb = doc.get("strength_balance") if isinstance(doc.get("strength_balance"), dict) else {}
    stance = doc.get("stance") if isinstance(doc.get("stance"), dict) else {}
    sources = [x for x in doc.get("sources_consulted") or [] if isinstance(x, dict)]
    cover = f"+保{stance['cover']}" if stance.get("cover") else ""
    lines = [f"（研究 {str(doc.get('captured_at') or '缺')[:16].replace('T', ' ')}，{study['file']}，"
             f"研究表态 {stance.get('face', '缺')}/{stance.get('structure', '缺')}{cover}，"
             f"信心 {doc.get('confidence', '缺')}，读盘 {stance.get('market_read') or '缺'}，"
             f"{len(sources)} 个来源）", ""]

    def add(label: str, value) -> None:
        if value not in (None, "", [], {}):
            lines.append(f"- **{label}**：{_cited(value)}")

    add("研究摘要", doc.get("summary"))
    add("主队状态", sb.get("home_state"))
    add("客队状态", sb.get("away_state"))
    add("风格对位", sb.get("style_matchup"))
    add("战术剧本", "；".join(str(x) for x in sb.get("tactical_scenarios") or []))
    path = sb.get("underdog_path") if isinstance(sb.get("underdog_path"), dict) else {}
    if path:
        add("弱方路径", f"{_SIDE.get(path.get('side'), path.get('side'))}·"
                        f"{_STRENGTH.get(path.get('strength'), path.get('strength'))}·"
                        + "、".join(str(x) for x in path.get("routes") or []))
    hole = doc.get("hole_location") if isinstance(doc.get("hole_location"), dict) else {}
    if hole.get("detail"):
        priced = {True: "价内", False: "未价"}.get(hole.get("priced_in"), "价态未写")
        add("洞（研究原文）", f"{hole.get('side')}/{hole.get('unit')}，研究标{priced}——{hole['detail']}")
    for ev in sb.get("events") or []:
        if isinstance(ev, dict) and ev.get("event"):
            tags = "·".join(str(x) for x in (
                {"home": "主", "away": "客"}.get(ev.get("side"), ev.get("side")), ev.get("direction"),
                ev.get("grade"), {True: "价内", False: "未价"}.get(ev.get("priced_in"))) if x)
            lines.append(f"- 事件：{ev['event']}（{tags}）{_cited(ev.get('source'))}")
    schedule = doc.get("schedule")
    add("赛程与动机（研究原文）", "；".join(str(v) for v in schedule.values() if v)
        if isinstance(schedule, dict) else schedule)
    add("证伪条件", stance.get("falsifier"))
    add("打开过的页面", " · ".join(f"[{x.get('site') or x['url']}]({x['url']})"
                                  for x in sources if x.get("url")))
    return "\n".join(lines)


def _generated(view: dict, r: dict, n: int) -> str | None:
    """卡里没写的一格，从旁车或机器文件里它的出处取；取不到是 None（页上写「缺」）。"""
    no = r["no"]

    def join(*parts) -> str | None:
        return "｜".join(str(x) for x in parts if x) or None

    if n == 1:
        return join(r.get("read"), f"默认 {r['default']}（{r['default_note']}）"
                    if r.get("default_note") and r.get("default") else r.get("default_note"))
    if n == 2:
        return join(r.get("anchor"), f"洞：{r['hole']}" if r.get("hole") else None)
    if n == 3:
        c1 = r.get("c1") if isinstance(r.get("c1"), dict) else {}
        read = "；".join(f"{label}——{c1[k]}" for k, label in (
            ("move", "弱方固定招"), ("q3a", "弱方能进球"), ("fav", "热门零封/失球"),
            ("weak_check", "标弱三项加查")) if c1.get(k))
        return join(r.get("flip"), f"崩塌故事：{r['story']}" if r.get("story") else None,
                    f"一致性：{r['consistency']}" if r.get("consistency") else None,
                    f"翻车面解读（§1c）：{read}" if read else None)
    if n == 4:
        return r.get("cond") or ("D 档不数条件。" if r.get("tier") == "D" else None)
    if n == 5:
        return _matrix_slice(view.get("matrix") or "", no)
    if n == 6:
        d1 = r.get("d1") if isinstance(r.get("d1"), dict) else {}
        text = None
        if d1.get("cell"):
            diff = f"{d1['diff']:+d}" if isinstance(d1.get("diff"), int) else str(d1.get("diff"))
            text = (f"§1d 格「{d1['cell']}」落到「{d1.get('layer')}」，n={d1.get('n')}，开 热/平/冷 "
                    f"{d1.get('open')}，热门开出 {d1.get('hot_pct')}% 对市场 {d1.get('p1')}%（差 {diff}pp；"
                    "差的大小没有延续性，只回答这场长得像哪一格）")
        row = _table_row(view.get("dead") or "", no)
        return "\n\n".join(x for x in (text, row) if x) or None
    if n == 7:
        if r.get("load"):
            return str(r["load"])
        row = (view.get("load_rows") or {}).get(no) or {}
        h, a = row.get("home_load") or {}, row.get("away_load") or {}
        if not (h or a):
            return None
        return (f"休息天数 主/客 {h.get('rest_days', '?')} / {a.get('rest_days', '?')}｜"
                f"近 14 天场次 主/客 {h.get('matches_14d', '?')} / {a.get('matches_14d', '?')}")
    if n == 8:
        read = r.get("draw_read")
        if draw_read.validate(read) is None:
            return f"**{read['tier']}**｜{read['reason']}" + (f"｜旧排序：{r['draw_rank']}" if r.get("draw_rank") else "")
        return r.get("draw_rank")
    if n == 9:
        return r.get("crowd")
    if n == 10:
        seen = {True: "停售前可见", False: "停售后才出"}.get(r.get("lineup_before_close"), "")
        lineup = f"首发约 {r['lineup_at']}" + (f"（{seen}）" if seen else "") if r.get("lineup_at") else None
        return join(r.get("unknowable"), lineup, f"赛前看：{r['watch']}" if r.get("watch") else None)
    if n == 11:
        return _research_md((view.get("research") or {}).get(no))
    return None


def _s1_note(view: dict, card: dict, study: dict) -> str:
    """系统一一格的文字（卡里没写时）：五类的概率对门槛、点到了哪几类、补充考虑跑没跑。"""
    names = {t["id"]: t["name"] for t in view["types"]}
    at = {t["id"]: t["flag_at"] for t in view["types"]}
    probs = card["probs"]
    band = _fav_band(card)

    def one(i: str) -> str:
        if i == "upset" and band == "mild" and probs.get("mild_miss") is not None:
            return f"小热门不胜 {_pct(probs['mild_miss'])}%（热门 45%–57%，不设门槛、不算点到）"
        if i == "upset" and band == "even":
            return f"{names[i]}：无 ≥45% 热门"
        return f"{names[i]} {_pct(probs[i])}%（门槛 {_pct(at[i])}）"

    five = "、".join(one(i) for i in _FLAG5 if probs.get(i) is not None and at.get(i))
    dog = probs.get("dog_win")
    dog_txt = ("弱方取胜：缺" if dog is None else "弱方取胜：无 <30% 的一方" if dog <= 0
               else f"弱方取胜 {_pct(dog)}%（只算输球那一半，不设门槛、不算点到）")
    hit = "、".join(names.get(i, i) for i in card.get("flagged") or []) or "没有"
    extra = "已答，见研究旁的 supplement 文件" if study.get("supplement") else "没有跑"
    return f"五类的市场隐含概率：{five or '缺'}；{dog_txt}；点到：{hit}。补充考虑：{extra}。"


def _item_html(view: dict, r: dict, n: int, title: str, body: str | None) -> str:
    if n == 13 and title == _TITLES[13] and not body:     # 2026-12-15：系统一工作版局面卡（影子，折叠）
        return packet_situ.render_item((view.get("situ") or {}).get(r["no"]))
    s1 = view["s1"].get(r["no"])
    if "系统一" in title:
        if s1 is None:
            return _item_body(body) if body else "缺"
        study = (view.get("research") or {}).get(r["no"]) or {}
        note = body if body is not None else _s1_note(view, s1, study)
        return (f'<div class="sub">结果轴　{_axis_text(s1, view["types"], "result")}</div>'
                f'{_shape_bar(s1, view["types"])}<div class="meters">{_meters(s1, view["types"])}</div>'
                + _item_body(note))
    if not body:
        return "缺"
    if "条件" in title and (listed := _conditions(body)) is not None:
        return listed
    return _item_body(body)


def _merged_block(view: dict, r: dict) -> str:
    got = _merged(view, r)
    return packet_merged.card_block(got["m"], r, got["tier"], view.get("history"), view["issue"], e,
                                    priced=not upset_tier.shown(view["issue"]))


def _lit_fold(view: dict, r: dict) -> str:
    """几乎每场都亮的三样标记收成一个折叠块（26191 起；`upset_tier`）：洞标价内、对手能抓、弱方说得出打法。"""
    if not upset_tier.shown(view["issue"]):
        return ""
    items = []
    if packet_merged.hole_priced(r, view["legs"].get(r["no"])) == "价内":
        items.append(("洞标价内", e(str(r.get("hole") or ""))))
    items += packet_final.catch_fold(view, r)
    if packet_merged.flip_label(r.get("flip")) in ("real", "strong"):
        items.append(("弱方说得出打法", e(str(r.get("flip")))))
    return upset_tier.fold_html(items)


def _flip_form(view: dict, r: dict) -> str:
    """默认动作下的「两种盖法」一行（2026-12-18 Jun，每场有热门的场都写；只展示，不改默认与票）。"""
    text = flip_form.card_line(r, view["legs"].get(r["no"]), view["packet"])
    return f'<div class="ff">{e(text)}</div>' if text else ""


def _card_items(view: dict, r: dict) -> list[tuple[int, str]]:
    """逐场卡的各格 →（编号, 一格的 HTML）：卡里写了的以写的为准，没写的从出处取。"""
    card = view["cards"].get(int(r["no"])) or {}
    written = {n: (title, body) for n, title, body in card.get("items") or []}
    rows = []
    for n in sorted(set(_TITLES) | set(written)):
        if n in written:
            title, body = written[n]
        else:
            title = "C 档五条件" if n == 4 and r.get("tier") == "C" else _TITLES[n]
            body = _generated(view, r, n)
        rows.append((n, f"<dt><b>{n}</b>{e(title)}</dt><dd>{_item_html(view, r, n, title, body)}</dd>"))
    return rows


def _card(view: dict, r: dict) -> str:
    no = r["no"]
    m = _match(view, no)
    card = view["cards"].get(int(no)) or {}
    home, _, away = m["name"].partition("-")
    ut = upset_tier.card_html(upset_tier.by_no(view.get("upset_tiers")).get(no), view["packet"].get("final"))
    return f'''<details class="card" id="m{no}" open><summary>{ut}
  <div class="c-name"><span class="no">{no}</span><div><div class="vs">{e(home)} <i>对</i> {e(away)}</div>
    <div class="sub">{e(m["meta"])}</div></div></div>
  <div class="c-faces">{_faces(m["p"], r.get("default"))}</div>
  <div class="c-tier"><span class="tier t{e(str(r.get("tier")))}">{e(str(r.get("tier")))}</span>{_dots(r)}{_reading(r)}</div>
  <div class="c-act">{_action(r.get("default"))}{_flip_form(view, r)}{packet_final.card_line(view, r)}</div>
</summary>{match_shape_chart.figure(view, no, home, away)}{_merged_block(view, r)}{_lit_fold(view, r)}{_prose(card.get("pre") or "")}<dl class="items">{"".join(x for _, x in _card_items(view, r))}</dl></details>'''


def _result_strip(view: dict) -> str:
    """页首 14 格赛果条：开了什么，默认动作盖住没有。只对照，不评判；丢的场不计。"""
    result = view.get("results") or {"label": "赛果：未开奖", "faces": {}}
    cells, kept, total = [], 0, 0
    for r in view["packet"]["rows"]:
        face = result["faces"].get(r["no"])
        default = r.get("default") or ""
        if not face:
            cls = "wait"
        elif face not in ("3", "1", "0"):
            cls = "void"
        elif not default or not set(default) <= set("310"):
            cls = "skip"
        else:
            total += 1
            kept += face in default
            cls = "ok" if face in default else "miss"
        cells.append(f'<div class="rc {cls}"><span>{r["no"]}</span><b>{e(face) if face else "·"}</b></div>')
    if not cells:
        return ""
    count = f"　默认动作盖住 {kept} / {total} 场（丢的场不计）" if total else ""
    return (f'<section class="results" aria-label="赛果"><small>{e(result["label"])}{count}</small>'
            f'<div class="rstrip">{"".join(cells)}</div></section>')


def _split_s0(body: str) -> tuple[str, str]:
    """§0 一节 →（三句结论，其余）：结论先读，停售行、板型、帽与刹车、列实证排在后面。
    正文里没有「三句结论」这一段就整节照原样排。"""
    blocks = re.split(r"\n\s*\n", body.strip())
    at = next((i for i, x in enumerate(blocks) if x.lstrip().startswith("**三句结论")), None)
    if at is None:
        return "", body
    end = at + 1
    while end < len(blocks) and re.match(r"\s*(\d+[.、]|[-*]) ", blocks[end]):
        end += 1
    return "\n\n".join(blocks[at:end]), "\n\n".join(blocks[:at] + blocks[end:])


def _split_table(body: str) -> tuple[str, str]:
    """§1 一节 →（表前的读法说明，表后的说明）；主表本身由一览代替。"""
    lines = body.splitlines()
    idx = [i for i, x in enumerate(lines) if x.startswith("|")]
    if not idx:
        return "", body
    return "\n".join(lines[:idx[0]]).strip(), "\n".join(lines[idx[-1] + 1:]).strip()


def _banker(view: dict) -> str:
    """胆分析表（`packet_banker`，热门价 ≥45% 的场每场一行；只展示；26189 起，以前的期空串）。"""
    if not packet_banker.shown(view["issue"]):
        return ""
    return packet_banker.render_html(packet_banker.rows_of(
        view["packet"], view.get("legs") or {}, view.get("issue_doc") or {}, view.get("s1") or {}))


def _cut_order(view: dict) -> str:
    """收单顺序小表（`double_basis`，Jun 2026-12-22；26189 起）：判断序与机器序并排，帽逼单标出来。"""
    return double_basis.render_html(view)


def _draw_section(view: dict) -> str:
    return draw_read.render(view, {r["no"]: _match(view, r["no"]) for r in view["packet"]["rows"]})


def _decision_card(view: dict) -> str:
    """最上面一屏：要 Jun 定的事 + 每场四行（`packet_decisions`）。名字与市场价和别处同一出处。"""
    return packet_decisions.render(view["packet"], lambda no: {**_match(view, no),
                                                                "look": _view_label(view, no)})


def render(view: dict, *, now: str = "", steps: bool | None = None) -> str:
    """整页 HTML。`view` 是 `load` 的结果；缺的输入在页上写明。26191 起是七步版式（`packet_steps`）；
    `steps` 只给测试与演示用：强制用（或不用）七步版式，命令行没有这个开关。"""
    from nutmeg.decision import packet_steps  # 它在模块级引本模块，只能晚引

    if packet_steps.shown(view["issue"]) if steps is None else steps:
        return packet_steps.render(view, now=now)
    parts = split_packet(view["md"])
    view = {**view, "cards": {}}
    issue = view["issue"]
    banker = packet_banker.shown(issue)          # 26189 起才有胆分析表
    sections, cards_intro = [], ""
    for sec in parts["sections"]:
        if sec["heading"].startswith("逐场卡"):
            cards_intro, view["cards"] = split_cards(sec["body"])
        else:
            sections.append(sec)
    blocks, nav, after, used = [], [("s0", "结论")], None, set()
    for i, sec in enumerate(sections):
        head, body = sec["heading"], sec["body"]
        hit = re.match(r"§(\d)(?=[\s（(]|$)", head)       # 「§1c 反证矩阵」不是 §1
        sid = f"s{hit.group(1)}" if hit and f"s{hit.group(1)}" not in used else f"x{i}"
        used.add(sid)
        if sid == "s0":
            verdict, rest = _split_s0(body)
            blocks.append(f'<section id="s0">{_verdict(view)}{_prose(verdict)}'
                          f'<div class="rest">{_prose(rest)}</div></section>'
                          + _decision_card(view))
            nav.append(("dc", "决策卡"))
        elif sid == "s1":
            legend, notes = _split_table(body)
            blocks.append(
                '<section id="s1"><h2>14 场一览</h2><p class="lead">按档分三组，组内按把握排序；'
                "点一行跳到那一场的卡。</p>" + _board(view)
                + (f'<details class="sec"><summary>这张表怎么读</summary>{_prose(legend)}</details>'
                   if legend else "") + _prose(notes) + "</section>" + _s1_section(view)
                + _fi_section(view) + _draw_section(view))
            nav += [("s1", "一览"), ("s1x", "系统一"), ("fi", "第一印象"), ("draw", "平局")]
        elif sid == "s2":
            # 胆分析表（2026-12-21）放在现有胆表（§2 第一张表）下面；正文里有标记块就占那个位置
            lead, rest = packet_banker.split_after_table(body) if banker else (body, "")
            blocks.append(f'<section id="s2"><h2>{e(head)}</h2>{_ticket(view, body)}{_prose(lead)}'
                          f'{_banker(view)}{_cut_order(view)}{_prose(rest)}</section>')
            nav += [("s2", "票")] + [("banker", "胆分析")] * banker
        else:
            blocks.append(f'<section id="{sid}"><h2>{e(head)}</h2>{_prose(body) or "<p class=sub>（空）</p>"}</section>')
            if sid in ("s3", "s4", "s5"):
                nav.append((sid, {"s3": "桥", "s4": "审票", "s5": "复盘"}[sid]))
                after = len(blocks)
            elif head.startswith("页尾"):
                nav.append((sid, "页尾"))
    rows = view["packet"]["rows"]
    cards = ('<section id="cards"><h2>逐场卡</h2>' + _prose(cards_intro)
             + "".join(_card(view, r) for r in rows) + "</section>") if rows or view["cards"] else ""
    blocks.insert(after if after is not None else len(blocks), cards)
    # 跨场底稿：正文没贴的从机器文件补（反证矩阵已在各场卡里，不再整份贴一遍）
    extra = [re.sub(r"^## ", "#### ", view.get(key) or "", flags=re.M)
             for key, mark in (("align", "§1d 结构对准"), ("dead", "§1e 近期死亡场"))
             if (view.get(key) or "").strip() and mark not in view["md"]]
    if extra:
        blocks.append('<section id="tail"><h2>跨场底稿（机器文件原样）</h2>'
                      + "".join(_prose(x) for x in extra) + "</section>")
        nav.append(("tail", "底稿"))
    if lab := lab_html(issue, view.get("tallies"), calm=view.get("calm")):     # 前瞻实验进度（2026-12-19；只展示，不进决策层）
        blocks.append(lab)
        nav.append(("lab", "实验"))
    if not parts["sections"]:
        blocks.insert(0, f'<section id="s0">{_verdict(view)}</section>{_decision_card(view)}'
                      f'<section id="s1"><h2>14 场一览</h2>'
                      f"{_board(view)}</section>{_s1_section(view)}{_fi_section(view)}{_draw_section(view)}"
                      f'<section id="s2">{_banker(view)}{_cut_order(view)}</section>')
        nav += [("dc", "决策卡"), ("draw", "平局")] + [("banker", "胆分析")] * banker
    title, _, tail = parts["title"].partition(" · ")
    deadline = str(view["issue_doc"].get("sale_deadline") or "")
    end = deadline.replace(" ", "T") + ":00+08:00" if re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", deadline) else ""
    notices = "".join(f'<p class="notice">{e(x)}</p>' for x in view["packet"].get("errors") or [])
    if not view["md"]:
        notices += f'<p class="notice">缺正文 {e(issue)}-packet.md，只排得出旁车里有的部分。</p>'
    if view["packet"].get("final") is None and final_review.required(issue):
        notices += f'<p class="notice">{e(packet_final.MISSING_NOTE)}</p>'
    matches = {r["no"]: _match(view, r["no"]) for r in rows}
    final_html = packet_final.render_front(view)
    if final_html is None:          # 旧包（没有终审）：推荐票照旧
        front_nav = [("difficulty", "难度"), ("pick", "推荐票"), ("hole", "洞卡"), ("shapes", "票形")]
        second = packet_pick.render(view, matches)
    else:                           # 26187 起：终审定稿 → 人裁清单接替推荐票的位置（2026-12-19）
        front_nav = [("difficulty", "难度"), ("final", "终审"),
                     *([("twopaths", "按价")] if 'id="twopaths"' in final_html else []),
                     *([("swaps", "换法")] if 'id="swaps"' in final_html else []), ("rulings", "人裁"), ("hole", "洞卡"),
                     ("shapes", "票形")]
        second = final_html
    links = "".join(f'<a href="#{sid}">{label}</a>' for sid, label in [*front_nav, *nav])
    front = (_s1_status_html(view) + packet_front.render_difficulty(view) + second
             + render_card(view, matches) + packet_front.render_shapes(view)
             + '<div class="basehead" id="base"><b>底稿 · 完整分析包</b><span>以下是原来的整页，一段不删</span></div>')
    nos = "".join(f'<a href="#m{r["no"]}">{r["no"]}</a>' for r in rows)
    built = view["packet"].get("built_at") or "缺"
    return f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>足彩 {e(issue)} 分析包</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700&display=swap" rel="stylesheet">
<style>{CSS}{packet_decisions.CSS}{packet_situ.CSS}{packet_final.CSS}{double_basis.CSS}{packet_swaps.css(view["packet"].get("final"))}{upset_tier.CSS if upset_tier.shown(issue) else ""}{two_paths.CSS if two_paths.shown(view) else ""}</style></head><body>
<header class="top"><div>{f'<div class="eyebrow">{e(tail)}</div>' if tail else ""}
<h1>{e(title or f"足彩 {issue} 分析包")}</h1></div>
<div class="deadline"><small>停售</small><b>{e(deadline[5:] or "缺")}</b><span id="left" data-end="{e(end)}"></span></div>
</header>
<nav class="jump" aria-label="页内跳转">{links}<span class="nos">{nos}</span>
<button type="button" id="fold">全部收起</button></nav>
{notices}{front}{_result_strip(view)}<div class="status">{_prose(parts["lead"])}</div>
{"".join(blocks)}
<footer><p>本页由 <code>nutmeg judgment packet-page --issue {e(issue)}</code> 生成{f"（{e(now)}）" if now else ""}，只排版：
正文取自 {e(issue)}-packet.md，决策表取自旁车（出包时刻 {e(str(built))}），系统一取自 {len(view["s1"])} 张类型卡。</p></footer>
<script>{JS}</script>
</body></html>
'''


def write_page(data_dir: Path | str, issue: str, *, out: Path | None = None, now: str = "",
               history: Path | None = None) -> Path:
    path = Path(out) if out is not None else Path(data_dir) / "zucai" / f"{issue}-packet.html"
    path.write_text(render(load(data_dir, issue, history=history), now=now), encoding="utf-8")
    return path
