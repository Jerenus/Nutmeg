"""分析包逐场卡的「局面卡与最像的历史场」（系统一工作版，影子；2026-12-15 Jun「四块都做」④）。

P-8b642a9f 的「展示」一半 Jun 2026-12-15 已同意（原话「四块都做」）；「预期盘口走向登记成 RSI 实验」
那一半没签，这里只展示、不登记、不结账。

每场一格（默认折叠）：亮了哪些局面、合起来对市场的修正建议（每个目标的模式、n、折外区间）、预期盘口走向、
以及 `s1_library` 的「最像的 k 场」。14 场一览只加一个小标签（亮了几条信号 / 有没有非照市场的修正）。
**影子 / 只展示，不当第二个证据**：不改 belief、档位、许可、否决项、默认动作、初稿与票形。

卡的来源：研究旁的局面卡侧车 `situ-*.json`（开赛前写的，`research situations`）且口径与现行标签表同版时
照用；没有侧车或侧车是旧口径时现算一张（不写盘；用截止日当天及以前的最新模型；往后攒的两条信号此时记缺，
因为画像只能读到今天的状态）。最像的 k 场只用售卖截止日之前开球、有赛果的样本。

分队的标记带队名与一句依据（`situ_basis`，2026-12-22）：侧车里有 `tag_basis` 就用；旧侧车没有时按同一份研究
现读（不写盘），取不到写「缺」。

2026-12-24 起显示哪几条、叫什么由 `situ_show` 定（新名带旧名，五条按收紧后的条件），侧车多记一格 `show`；
`situations` 仍是 v4 旧条件。表里「各自贡献」按模型用的旧条件写，名字带「（旧条件）」。
"""
# ruff: noqa: E501  （HTML 模板一行一个元素）
from __future__ import annotations

import html
from pathlib import Path

from nutmeg.decision.files import read_json

e = html.escape

SAMPLES = Path("experiments/decision-samples-v1.jsonl")
SCORES = Path("experiments/s1-scores.json")
_PROB = ("fav_win", "draw")
_SHAPES = ("rout", "stalemate", "cagey", "shootout")
_MODE = {"market": "照市场", "intercept": "只校准常数", "situations": "局面修正"}
_OUT = {"fav": "热门胜", "draw": "平", "dog": "冷"}


def _card_for(research_path: Path, data_dir: Path, deadline_day: str) -> dict | None:
    from nutmeg.decision import s1_monthly as sm
    from nutmeg.decision.research_supplement import situ_path
    from nutmeg.decision.s1_calib import GATE
    from nutmeg.decision.s1_situations import VIEW_VERSION

    side = read_json(situ_path(research_path), None)
    same_gate = isinstance(side, dict) and ((side.get("model") or {}).get("gate") == GATE
                                            or not side.get("predictions"))
    if (isinstance(side, dict) and side.get("view_version") == VIEW_VERSION and side.get("fair")
            and same_gate):
        return {**side, "_source": "侧车（开赛前写下）"}
    model = sm.latest_model(data_dir, deadline_day) if deadline_day else None
    try:
        doc = sm.build_card(research_path, data_dir=data_dir, model_dir=model,
                            now=f"{deadline_day}T00:00:00+08:00", forward=False)
    except (OSError, ValueError, KeyError):
        return None
    why = ("旧门侧车" if isinstance(side, dict) and side.get("view_version") == VIEW_VERSION
           else "旧口径侧车" if isinstance(side, dict) else "没有侧车")
    return {**doc, "_source": f"现算（{why}；往后攒的两条信号记缺）"}


def _reread(card: dict, research_path: Path, data_dir: Path) -> dict:
    """卡上分队标记的队与依据（`tag_basis`）、要显示哪几条（`show`）。侧车没记（分别是 2026-12-22、
    12-24 以前写的）→ 按同一版研究现读，只读不写；研究在写卡之后改过版、或读不出来 → 依据空
    （页面写「缺」）、按旧条件显示并注明。"""
    got = {k: card[k] for k in ("tag_basis", "show") if isinstance(card.get(k), dict)}
    if len(got) == 2:
        return got
    import dataclasses

    from nutmeg.decision import s1_monthly as sm
    from nutmeg.decision.s1_situations import view_from_live
    from nutmeg.decision.situ_basis import basis_of
    from nutmeg.decision.situ_show import show

    miss = {"tag_basis": {}, "show": show(None, None, card.get("situations")), **got}
    try:
        research = read_json(research_path, {}) or {}
        if research.get("captured_at") != card.get("research_captured_at"):
            return miss
        ctx = sm.live_context(research_path, data_dir)
        v = view_from_live(key=str(card.get("key")), kickoff=card.get("kickoff"), fair=card.get("fair"),
                           price_src=str(card.get("price_src")), competition=card.get("competition"),
                           research_raw=research, load_row=ctx["load_row"])
        if v is None:
            return miss
        v = dataclasses.replace(v, extra=card.get("forward"))
        return {"tag_basis": basis_of(v, research, card.get("situations")),
                "show": show(v, research, card.get("situations")), **got}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return miss    # 形状不合的旧研究：标记照旧条件显示，队与依据写「缺」


def load(data_dir: Path | str, studies: dict[str, dict], deadline_day: str, *,
         samples: Path = SAMPLES, scores: Path = SCORES, library=...,
         teams: dict[str, tuple] | None = None) -> dict[str, dict]:
    """{场号: {card, near, model_reads}}；某一场算不出就没有这一键（页上写缺）。
    `teams`：{场号: (主队, 客队)}，分队标记写队名用；不给就写「主队 / 客队」。
    `library`：已建好的样本库（自检一次建好传进来）；不给就按 `samples` / `scores` 现建。
    侧车里有开球前留存的「最像的 k 场」（2026-12-15 起 `score_research` 记）就用那一份。"""
    from nutmeg.decision import s1_library as sl
    from nutmeg.decision import s1_monthly as sm
    from nutmeg.decision.s1_calib import regate

    data_dir = Path(data_dir)
    out: dict[str, dict] = {}
    if library is ... and Path(samples).exists():
        try:
            library = sl.build(Path(samples), Path(scores) if Path(scores).exists() else None,
                               data_dir=data_dir, forward=sm.forward_from_sidecars(data_dir))
        except (OSError, ValueError):
            library = None
    if library is ...:
        library = None
    for no, study in studies.items():
        path = study.get("path")
        if path is None:
            continue
        card = _card_for(Path(path), data_dir, deadline_day)
        if not card or not card.get("fair"):
            continue
        reads = {}
        if card.get("model"):
            model = read_json(data_dir / "models" / card["model"]["dir"] / "model.json", {}) or {}
            reads = {t: regate(m) for t, m in (model.get("targets") or {}).items()}
        near = card.get("near") if card.get("_source", "").startswith("侧车") else None
        if near is None and library is not None and card.get("situations") is not None:
            q = case_from_card(card, key=str(card.get("match_id") or card.get("key")))
            if q is not None:
                before = min(q.day, deadline_day) if deadline_day else q.day
                near = sl.nearest(q, [c for c in library if c.day < before])
        out[no] = {"card": {**card, **_reread(card, Path(path), data_dir)}, "near": near,
                   "reads": reads, "teams": (teams or {}).get(no)}
    return out


def case_from_card(card: dict, *, key: str):
    """局面卡 → 样本库查询用的 Case（亮着的标签取卡里记下的）。"""
    from nutmeg.decision import s1_library as sl
    from nutmeg.decision import tier_edge
    from nutmeg.decision.s1_situations import competition_kind

    fair_c, fav = card.get("fair_c"), card.get("fav")
    if not fair_c or fav not in fair_c or not card.get("kickoff"):
        return None
    on = frozenset(k for k, x in (card.get("situations") or {}).items() if x)
    return sl.Case(key=key, day=str(card["kickoff"])[:10], name="", competition=card.get("competition"),
                   kind=competition_kind(card.get("competition")),
                   band=tier_edge.tier_of(float(fair_c[fav])), fav=fav, p_fav=float(fair_c[fav]),
                   fair_c=dict(fair_c), on=on)


def _pp(x) -> str:
    return "—" if not isinstance(x, (int, float)) else f"{x * 100:+.1f}pp"


def _pct(x) -> str:
    return "—" if not isinstance(x, (int, float)) else f"{x * 100:.1f}%"


def _mode(p: dict) -> str:
    """模式；旧门拟合的模型按现行门改判过的，括号里注明模型文件里原来的模式。"""
    got = _MODE.get(p.get("mode"), "—")
    if p.get("mode_fit") and p.get("mode_fit") != p.get("mode"):
        got += f"（模型原为{_MODE.get(p['mode_fit'], p['mode_fit'])}，没过现行门）"
    return got


GATE_NOTE = ("门：折外对市场的差，95% 区间整体好于市场（上界 &lt; 0）才启用「局面修正」或「只校准常数」，"
             "否则照市场（Jun 2026-12-15 定）。")


def _oof(read: dict) -> str:
    d = read.get("oof_vs_market") or {}
    if "rel_pct" not in d:
        return ""
    return f"折外对市场 {d['rel_pct']:+.2f}% [{d['rel_ci'][0]:+.2f}, {d['rel_ci'][1]:+.2f}]"


def _warn_on(card: dict) -> list[str]:
    from nutmeg.decision.s1_library import WARN
    from nutmeg.decision.situ_show import NEW_SIGNAL

    on = _lit(card)
    return [k for k in (*WARN, *NEW_SIGNAL) if k in on]


def adjusted(entry: dict) -> list[str]:
    """局面本身带来修正（亮着的局面贡献合计 ≥0.5pp）的概率目标；整体校准常数不算——它对每场都一样，
    不是「这一场像什么」的信息。"""
    preds = (entry["card"].get("predictions") or {})
    return [tid for tid in (*_PROB, *_SHAPES)
            if (preds.get(tid) or {}).get("mode") == "situations"
            and abs((preds.get(tid) or {}).get("situ") or 0) >= 0.005]


def _lit(card: dict) -> list[str]:
    """要显示的局面，按标签表顺序：旧条件亮着的里面，过了收紧后条件的（`situ_show`）。"""
    return list(_show(card)["on"])


def _show(card: dict) -> dict:
    from nutmeg.decision.situ_show import show

    got = card.get("show")
    return got if isinstance(got, dict) else show(None, None, card.get("situations"))


def _shared(ids: list[str]) -> str:
    from nutmeg.decision.s1_library import WARN
    from nutmeg.decision.s1_situations import NAMES

    # 表格列窄：「（旧记录没分…）」上面的清单已写，这里只留短名
    strong = [NAMES.get(k, k).partition("（")[0] for k in WARN if k in ids]
    rest = len(ids) - len(strong)
    return ("、".join(strong) or "无") + (f"（+{rest}）" if rest else "")


def board_tag(entry: dict | None, *, count: bool = True) -> str:
    """14 场一览的小标签：亮了几条信号；有非照市场的修正就加「修正」。`count=False`（26191 起，由 `upset_tier`
    的三档标签接替）：不写「局面 N」，只在有修正时写「局面修正」。"""
    if not entry:
        return ""
    from nutmeg.decision.situ_show import with_team

    warn = _warn_on(entry["card"])
    adj = adjusted(entry)
    if not adj and not (warn and count):
        return ""
    title = "系统一局面（影子）：" + ("、".join(with_team(k, _show(entry["card"]), entry["card"].get("tag_basis"), entry.get("teams")) for k in warn) or "无信号")
    text = " · ".join([f"局面 {len(warn)}"] * count + ["局面修正"] * bool(adj))
    return f'<span class="tag" title="{e(title)}">{e(text)}</span>'


def _lit_html(shown: dict, warn: list[str], basis: dict, teams: tuple | None) -> str:
    """亮着的局面：整场的一行；分队的逐条写队与依据（队、依据都相同的几条并成一行）。"""
    from nutmeg.decision.situ_basis import WHOLE, clip, team
    from nutmeg.decision.situ_show import card_name

    on, basis = shown["on"], {**basis, **(shown.get("basis") or {})}

    def name(k: str) -> str:
        text = e(card_name(k, shown.get("notes"), shown.get("titles")))
        return f"<b>{text}</b>" if k in warn else text

    rows: dict[tuple, list[str]] = {}
    for k in on:
        if k not in WHOLE:
            got = basis.get(k) or {}
            key = (got.get("side"), got.get("basis"), got.get("src"))
            rows.setdefault(key if key[1] else (key[0], None, k), []).append(k)
    items = "".join(
        f"<li>{'、'.join(name(k) for k in ks)}｜{e(team(side, teams))}｜依据"
        + (f"（{e(str(src))}）：{e(clip(text))}" if text else "：缺") + "</li>"
        for (side, text, src), ks in rows.items())
    whole = "、".join(name(k) for k in on if k in WHOLE) or "—"
    return (f"<p>亮着的局面（粗体＝信号）。整场的：{whole}</p>"
            + (f"<p>分队的：</p><ul class='situ'>{items}</ul>" if items else "")
            + (f"<p class='sub'>缺数据：{e('；'.join(shown['gaps']))}</p>" if shown.get("gaps") else ""))


def render_item(entry: dict | None) -> str:
    """逐场卡里的一格（折叠）。"""
    if not entry:
        return '<p class="sub">缺（这一场没有研究文件或没有价，算不出局面卡）。</p>'
    from nutmeg.decision import s1_library as sl
    from nutmeg.decision.s1_calib import TARGET_BY_ID
    from nutmeg.decision.s1_situations import NAMES

    card, near, reads = entry["card"], sl.blind(entry["near"]), entry["reads"]
    on = _lit(card)
    warn = _warn_on(card)
    model = card.get("model") or {}
    head = (f"影子 · 只展示，不当第二个证据｜{e(str(card.get('_source', '')))}｜模型 "
            + (f"{e(str(model.get('dir')))}（截止 {e(str(model.get('cutoff')))}）" if model else "无（只记局面）"))
    lit = _lit_html(_show(card), warn, card.get("tag_basis") or {}, entry.get("teams"))
    preds = card.get("predictions") or {}
    trs = []
    for tid in (*_PROB, *_SHAPES):
        p = preds.get(tid)
        if not p:
            continue
        read = reads.get(tid) or {}
        if tid in _SHAPES and p.get("mode") == "market":
            continue
        contrib = "、".join(f"{e(NAMES.get(k, k))} {_pp(v)}" for k, v in (p.get("contrib") or {}).items()) or "—"
        trs.append(f"<tr><th scope='row'>{e(TARGET_BY_ID[tid].name)}</th><td>{_mode(p)}</td>"
                   f"<td>{_pct(p.get('base'))} → {_pct(p.get('p'))}（{_pp(p.get('adj'))}）</td>"
                   f"<td>n={read.get('n', '—')}；{e(_oof(read))}</td><td>{contrib}</td></tr>")
    shapes_market = all((preds.get(t) or {}).get("mode") == "market" for t in _SHAPES if preds.get(t))
    clv = []
    for tid, label in (("clv_fav", "热门"), ("clv_draw", "平局")):
        p = preds.get(tid)
        if p:
            read = reads.get(tid) or {}
            clv.append(f"{label} {_pp(p.get('adj'))}（{_mode(p)}，n={read.get('n', '—')}；{e(_oof(read))}）")
    table = ("<div class='scroll'><table class='situ'><thead><tr><th scope='col'>目标</th><th scope='col'>模式</th>"
             "<th scope='col'>市场（修正去水）→ 修正后</th><th scope='col'>样本与折外读数</th>"
             "<th scope='col'>亮着的局面各自贡献</th></tr></thead><tbody>" + "".join(trs) + "</tbody></table></div>"
             if trs else "<p class='sub'>没有模型，只记局面。</p>")
    near_html = "<p class='sub'>最像的 k 场：缺（样本表不在或这一场没有局面）。</p>"
    if near:
        rows = "".join(
            f"<tr><td>{e(r['day'][5:])}</td><td>{e(r['zucai'] or '')} {e(r['name'])}</td><td>{_pct(r['p_fav'])}</td>"
            + (f"<td>{e(sl.BLIND)}</td>" if r.get("blind") else f"<td>{e(_OUT.get(r['outcome'], '—'))}（{e(str(r['face']))}）</td>")
            + f"<td>{r['score']:.2f}</td><td>{e(_shared(r['shared']))}</td>"
            + ("<td>遮住</td></tr>" if r.get("blind") else f"<td>{e('、'.join(sl.TAGS[t] for t in r['tags']) or '—')}</td></tr>")
            for r in near["rows"])
        near_html = (f"<p>{e(sl.describe(near))}</p>"
                     "<div class='scroll'><table class='situ'><thead><tr><th scope='col'>日</th><th scope='col'>场</th>"
                     "<th scope='col'>热门 P</th><th scope='col'>开</th><th scope='col'>重合度</th>"
                     "<th scope='col'>共同的信号（其余共同局面只计数）</th><th scope='col'>决定成败标</th></tr></thead><tbody>"
                     + rows + "</tbody></table></div>"
                     f"<p class='sub'>相似度＝同档位里「信号集」的重合度（Jaccard）＋ 赛事类型相同加 {sl.KIND_WEIGHT:g}；"
                     f"k={sl.K}。k 与权重是 2026-12-15 定的默认值，没有回测过；这是描述，不是概率修正。</p>")
    calib = "、".join(f"{TARGET_BY_ID[t].name} {_pp((preds.get(t) or {}).get('calib'))}" for t in (*_PROB, *_SHAPES)
                      if (preds.get(t) or {}).get("mode") in ("intercept", "situations")
                      and abs((preds.get(t) or {}).get("calib") or 0) >= 0.0005)
    summary = (f"局面 {len(on)} 条（信号 {len(warn)}）"
               + (f"｜局面修正：{'、'.join(TARGET_BY_ID[t].name for t in adjusted(entry))}" if adjusted(entry) else "｜局面修正：无")
               + (f"｜整体校准：{calib}" if calib else "")
               + (f"｜最像 {near['k']} 场 热/平/冷 {near['outcomes']['fav']}/{near['outcomes']['draw']}/{near['outcomes']['dog']}"
                  + (f"（{near['masked']} 场 F27 遮住）" if near.get("masked") else "") if near else ""))
    return (f"<details class='sec situ'><summary>{e(summary)}</summary>"
            f"<p class='sub'>{head}</p>{lit}{table}"
            + (f"<p class='sub'>{GATE_NOTE}</p>" if trs else "")
            + ("<p class='sub'>四类比分形态：照市场。</p>" if shapes_market else "")
            + (f"<p>预期盘口走向（到终盘）：{'；'.join(clv)}</p>" if clv else "")
            + near_html + "</details>")


CSS = """
table.situ{border-collapse:collapse;font-size:13px;margin:6px 0;min-width:520px}
table.situ th,table.situ td{border-bottom:1px solid var(--line);padding:3px 6px;text-align:left;vertical-align:top}
ul.situ{font-size:14px;margin:4px 0;padding-left:18px}
details.situ>summary{color:var(--ink);font-size:14px}
"""
