"""出票方案图：给店里照着打的图，一张票一页（竖版 105mm × 232mm），涂黑的格是要打的选项。

只出图：不登记、不写账本、不碰旁车，也不审票（审票仍是 `betslip preview`）。注数与金额按
`BetSlip` 现算；计划行里写了 `notes` / `price` 就拿来对，对不上整组不出。

计划票与 `betslip preview-set --plan` 同一种 JSON 列表，用到 channel / issue / faces /
multiplier，另可带：
- `matches`：`[[主, 客], …]`（按场序），或 `matches_file`：`{"issue", "matches": [{no, home,
  away}]}`（路径相对计划文件）。都没有时读期次数据：任九 / 胜负彩 `zucai/<期>-issue.json`，
  进球彩 `jqc/issues/<期>.json`，半全场 `bqc/issues/<期>.json`。
- `notes` / `price`：下单时说定的注数、金额，用来核对。

HTML 总是出；PDF 用本机的 Chrome / Chromium 无头打印，PNG 用 `pdftoppm`；缺哪个就少哪样、照实说。
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from nutmeg.decision.betslip import (
    BQC_CHANNEL,
    JQC_CHANNEL,
    RENJIU_PICK,
    SFC_MATCHES,
    ZUCAI_CHANNELS,
    BetSlip,
    BetslipError,
    bqc_issue_no,
    jqc_issue_no,
    parse_faces_row,
    parse_goal_faces_row,
    parse_half_full_row,
)

STAGES = {"draft": "暂定版", "final": "最终版"}
_TITLE = {"renjiu": "任选九", "shengfucai": "胜负彩",
          JQC_CHANNEL: "4 场进球彩", BQC_CHANNEL: "6 场半全场"}
_N_MATCHES = {"renjiu": SFC_MATCHES, "shengfucai": SFC_MATCHES, JQC_CHANNEL: 4, BQC_CHANNEL: 6}
_ORDINAL = "一二三四五六七八九十"
_MAC_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


@dataclass
class Sheet:
    channel: str
    issue: str
    faces: dict[str, str]
    matches: list[tuple[str, str]]
    multiplier: int
    notes: int
    stake: int


# ── 读计划 ──────────────────────────────────────────────────────────────────
def _check_zucai_tokens(text: str) -> None:
    """点名式写法里认不出的词、重复或超出 1–14 的场号，`parse_faces_row` 会放过；出票图不放过。"""
    raw = text.replace("，", " ").replace(",", " ").replace("、", " ").replace("·", ":")
    raw = raw.replace("：", ":").replace("|", " ").replace("｜", " ")
    if ":" not in raw:
        return                          # 位置式由 parse_faces_row 数格
    seen: set[int] = set()
    for chunk in raw.split():
        no, sep, _ = chunk.partition(":")
        if not sep or not no.isdigit() or not 1 <= int(no) <= SFC_MATCHES or int(no) in seen:
            raise BetslipError(f"票面里这一项不认（场号 1–14、不重复）：{chunk!r}")
        seen.add(int(no))


def _parse(channel: str, text: str) -> dict[str, str]:
    if channel == JQC_CHANNEL:
        return parse_goal_faces_row(text)
    if channel == BQC_CHANNEL:
        return parse_half_full_row(text)
    _check_zucai_tokens(text)
    faces = parse_faces_row(text)
    if channel == "renjiu" and len(faces) != RENJIU_PICK:
        raise BetslipError(f"任九出图要恰好 {RENJIU_PICK} 场，实得 {len(faces)} 场")
    return faces


def _default_names_path(data_dir: Path, channel: str, issue: str) -> Path:
    if channel == JQC_CHANNEL:
        return data_dir / "jqc" / "issues" / f"{issue}.json"
    if channel == BQC_CHANNEL:
        return data_dir / "bqc" / "issues" / f"{issue}.json"
    return data_dir / "zucai" / f"{issue}-issue.json"


def _names(row: dict, channel: str, issue: str, base: Path,
           data_dir: Path) -> list[tuple[str, str]]:
    if row.get("matches"):
        pairs = [(str(m[0]), str(m[1])) for m in row["matches"]]
    else:
        path = (base / row["matches_file"] if row.get("matches_file")
                else _default_names_path(data_dir, channel, issue))
        if not path.exists():
            raise BetslipError(f"缺对阵数据 {path}（计划行里给 matches 或 matches_file）")
        doc = json.loads(path.read_text("utf-8"))
        named = str(doc.get("issue") or doc.get("issue_id") or issue)
        if named.removeprefix("jqc-").removeprefix("bqc-") != issue:
            raise BetslipError(f"对阵数据是第 {named} 期，票是第 {issue} 期：{path}")
        rows = sorted(doc.get("matches") or [], key=lambda m: int(m.get("match_no", m.get("no"))))
        if [int(m.get("match_no", m.get("no"))) for m in rows] != list(range(1, len(rows) + 1)):
            raise BetslipError(f"对阵数据的场号不是从 1 连续：{path}")
        pairs = [(str(m.get("home_team") or m.get("home") or ""),
                  str(m.get("away_team") or m.get("away") or "")) for m in rows]
    want = _N_MATCHES[channel]
    if len(pairs) != want or not all(h and a for h, a in pairs):
        raise BetslipError(f"{_TITLE[channel]}要 {want} 场对阵，实得 {len(pairs)} 场")
    return pairs


def load_sheets(plan: Path, data_dir: Path) -> list[Sheet]:
    """计划 JSON → 页。整组先校验完：任何一张不合法就一页都不出。"""
    rows = json.loads(Path(plan).read_text("utf-8"))
    if not isinstance(rows, list) or not rows:
        raise BetslipError("计划文件要是非空的 JSON 列表")
    sheets = []
    for i, row in enumerate(rows, 1):
        channel = row.get("channel")
        label = row.get("label") or f"计划{i}"
        try:
            if channel not in _TITLE:
                raise BetslipError(f"出图只管 {' / '.join(_TITLE)}，实得 {channel!r}")
            issue = str(row.get("issue") or "")
            issue = (jqc_issue_no(issue) if channel == JQC_CHANNEL
                     else bqc_issue_no(issue) if channel == BQC_CHANNEL else issue.strip())
            if not issue:
                raise BetslipError("缺 issue")
            multiplier = int(row.get("multiplier", 1))
            if multiplier < 1:
                raise BetslipError(f"倍数要 ≥1：{multiplier}")
            slip = BetSlip(slip_id=f"sheet:{label}", channel=channel, placed_at="", legs=[],
                           faces=_parse(channel, str(row.get("faces") or "")),
                           multiplier=multiplier, issue=issue)
            for field, got in (("notes", slip.notes), ("price", slip.stake_yuan)):
                if row.get(field) is not None and int(row[field]) != got:
                    raise BetslipError(f"{field} 对不上：计划写 {row[field]}，按票面算是 {got}")
            sheets.append(Sheet(channel, issue, slip.faces,
                                _names(row, channel, issue, Path(plan).parent, data_dir),
                                multiplier, slip.notes, slip.stake_yuan))
        except BetslipError as exc:
            raise BetslipError(f"【{label}】{exc}") from exc
    return sheets


# ── 排版 ────────────────────────────────────────────────────────────────────
_CSS = """@page{size:105mm 232mm;margin:0}*{box-sizing:border-box}
html,body{margin:0;background:#fff;color:#1a1a1f;font-family:"PingFang SC","Heiti SC",sans-serif;
-webkit-print-color-adjust:exact;print-color-adjust:exact}
section{width:105mm;height:232mm;padding:7mm 6mm 5mm;overflow:hidden;page-break-after:always;
display:flex;flex-direction:column;gap:3mm}section:last-child{page-break-after:auto}
.k{font-size:9pt;color:#52514a;letter-spacing:.08em}
h1{margin:1mm 0 2mm;font-size:21pt;line-height:1.15;font-weight:700}
h1 small{display:block;font-size:11pt;font-weight:500;color:#33333a;margin-top:1mm}
.meta{display:flex;gap:2mm}.meta span{flex:1;border:1px solid #1a1a1f;border-radius:4px;
text-align:center;padding:1.6mm 0;font-size:10.5pt}.meta b{font-size:14pt}
table{width:100%;border-collapse:collapse;font-size:10.5pt}
th{font-size:8.5pt;color:#52514a;font-weight:500;padding:1mm 0;border-bottom:1.5px solid #1a1a1f}
th.l{text-align:left;padding-left:1mm}
td{border-bottom:1px solid #d9d9de;padding:1.15mm 0;vertical-align:middle}
td.no{width:9mm;text-align:center;font-weight:700;font-size:12pt;font-variant-numeric:tabular-nums}
td.tm{padding-left:1mm;line-height:1.2}td.tm i{font-style:normal;color:#6b6b74;font-size:8pt;
margin:0 .6mm}
td.pk{width:11.5mm;text-align:center}td.pk b{display:inline-block;width:9mm;height:7.4mm;
line-height:7.4mm;border-radius:4px;font-size:13pt;font-variant-numeric:tabular-nums}
b.on{background:#1a1a1f;color:#fff;font-weight:700}
b.off{border:1px solid #c9c9cf;color:#c9c9cf;font-weight:400}
tr.skip td{color:#9a9aa2}tr.skip td.no{font-weight:400}
.none{display:inline-block;font-size:9.5pt;letter-spacing:.3em;color:#9a9aa2}
.short{border:1.5px solid #1a1a1f;border-radius:4px;padding:2mm 2.5mm;font-size:12pt;
font-weight:700;letter-spacing:.02em;word-break:break-all;font-variant-numeric:tabular-nums}
.short label{display:block;font-size:8pt;font-weight:500;color:#52514a;letter-spacing:.1em;
margin-bottom:.5mm}
footer{font-size:8pt;color:#52514a;margin-top:auto;line-height:1.6}
footer strong{display:block;font-size:10pt;color:#1a1a1f}
table.jq{font-size:11pt}table.jq td.tm{white-space:nowrap}table.jq td{padding:1.9mm 0}
table.jq td.pk{width:12mm}table.jq td.pk b{width:10mm;height:9.5mm;line-height:9.5mm;
font-size:15pt}table.jq td.no{font-size:16pt}
table.jq em{font-style:normal;font-size:8pt;color:#52514a;border:1px solid #9a9aa2;
border-radius:3px;padding:0 1mm;margin-right:1.5mm}
tr.g2 td{border-bottom:1.5px solid #1a1a1f}
table.bq td{padding:.6mm 0}table.bq td.no{font-size:14pt}
table.bq td.tm{line-height:1.3}
table.bq td.ph{width:13mm;text-align:center}
table.bq em{font-style:normal;font-size:8.5pt;color:#33333a;border:1px solid #9a9aa2;
border-radius:3px;padding:.3mm 1.2mm}
table.bq td.pk b{height:7mm;line-height:7mm}
table.bq tr.g1 td.pk,table.bq tr.g1 td.ph{border-bottom:1px dashed #d9d9de}
.sum{display:flex;gap:2mm}.sum div{flex:1;border:1.5px solid #1a1a1f;
border-radius:4px;text-align:center;padding:2mm 0;font-size:11pt}
.sum div:first-child{background:#1a1a1f;color:#fff;font-weight:700;font-size:13pt;display:flex;
align-items:center;justify-content:center}.sum b{font-size:18pt}
.list{font-size:10pt;line-height:1.55;color:#33333a}"""


def _box(symbol: str, on: bool) -> str:
    return f'<td class="pk"><b class="{"on" if on else "off"}">{symbol}</b></td>'


def _boxes(face: str) -> str:
    return "".join(_box(c, c in face) for c in "310")


def _team(name: str) -> str:
    return html.escape(name)


def _zucai_table(s: Sheet) -> str:
    rows = []
    for no, (home, away) in enumerate(s.matches, 1):
        face = s.faces.get(str(no), "")
        cells = (_boxes(face) if face else
                 '<td class="pk" colspan="3"><span class="none">不选</span></td>')
        rows.append(f'<tr{"" if face else " class=\"skip\""}><td class="no">{no:02d}</td>'
                    f'<td class="tm">{_team(home)} <i>vs</i> {_team(away)}</td>{cells}</tr>')
    head = "选 9 场" if s.channel == "renjiu" else "14 场"
    return ('<table><thead><tr><th>场</th>'
            f'<th class="l">对阵（{head}）</th><th>胜</th><th>平</th><th>负</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def _jqc_table(s: Sheet) -> str:
    rows = []
    for i, (home, away) in enumerate(s.matches, 1):
        for side, name, slot, cls in (("主", home, 2 * i - 1, "g1"), ("客", away, 2 * i, "g2")):
            lead = f'<td class="no" rowspan="2">{i}</td>' if side == "主" else ""
            cells = "".join(_box("3+" if c == "3" else c, c in s.faces[str(slot)]) for c in "0123")
            rows.append(f'<tr class="{cls}">{lead}<td class="tm"><em>{side}</em>{_team(name)}</td>'
                        f'{cells}</tr>')
    return ('<table class="jq"><thead><tr><th>场</th><th class="l">球队</th><th>0</th><th>1</th>'
            f'<th>2</th><th>3+</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')


def _bqc_table(s: Sheet) -> str:
    rows = []
    for i, (home, away) in enumerate(s.matches, 1):
        rows.append(f'<tr class="g1"><td class="no" rowspan="2">{i}</td>'
                    f'<td class="tm" rowspan="2">{_team(home)}<br><i>vs</i> {_team(away)}</td>'
                    f'<td class="ph"><em>半场</em></td>{_boxes(s.faces[str(2 * i - 1)])}</tr>'
                    f'<tr class="g2"><td class="ph"><em>全场</em></td>'
                    f'{_boxes(s.faces[str(2 * i)])}</tr>')
    return ('<table class="bq"><thead><tr><th>场</th><th class="l">对阵</th><th></th><th>胜</th>'
            f'<th>平</th><th>负</th></tr></thead><tbody>{"".join(rows)}</tbody></table>')


def short_form(s: Sheet) -> str:
    """一行简写：足彩 14 格（`#`＝不选）；进球彩 8 格（`3+` 前有别的数就空一格）；半全场 12 格。"""
    if s.channel == JQC_CHANNEL:
        cells = []
        for i in range(1, len(s.faces) + 1):
            low = s.faces[str(i)].replace("3", "")
            cells.append(f"{low} 3+".strip() if "3" in s.faces[str(i)] else low)
        return ",".join(cells)
    count = len(s.faces) if s.channel == BQC_CHANNEL else SFC_MATCHES
    return ",".join(s.faces.get(str(i), "#") for i in range(1, count + 1))


_SHORT_LABEL = {JQC_CHANNEL: "简写（每队一格，逗号分开）",
                BQC_CHANNEL: "简写（每场先半场后全场，共 12 格）"}


def _names_of(sheets: list[Sheet]) -> list[tuple[str, str]]:
    """每页的 (玩法名, 第几单)；同一玩法只有一张就不编号。"""
    out, seen = [], {}
    for s in sheets:
        key = (s.channel, s.issue)
        seen[key] = seen.get(key, 0) + 1
        total = sum((x.channel, x.issue) == key for x in sheets)
        n = seen[key]
        out.append((_TITLE[s.channel],
                    f"第{_ORDINAL[n - 1] if n <= len(_ORDINAL) else n}单" if total > 1 else ""))
    return out


def _summary(sheets: list[Sheet], deadline: str) -> str:
    items = [f"{title}{' ' if nth else ''}{nth} {s.stake} 元"
             for s, (title, nth) in zip(sheets, _names_of(sheets), strict=True)]
    lines = "<br>".join("　".join(items[i:i + 2]) for i in range(0, len(items), 2))
    return ('<div class="sum"><div>合计</div>'
            f'<div><b>{len(sheets)}</b> 单</div>'
            f'<div><b>{sum(s.stake for s in sheets)}</b> 元</div></div>'
            f'<div class="list">{lines}'
            f'{"<br>停售时间：" + deadline if deadline else ""}</div>')


# 页面高度固定、超出的部分会被裁掉：打开时量一遍，给放不下的页打记号，出图时读回来
_OVERFLOW_JS = ("<script>document.querySelectorAll('section').forEach(s=>{"
                "if(s.scrollHeight>s.clientHeight+1)s.setAttribute('data-overflow','yes')})</script>")
_OVERFLOW_RE = re.compile(r'<section [^>]*data-overflow="yes"')


def render_html(sheets: list[Sheet], *, stage: str = "draft", footer: str = "",
                deadline: str = "") -> str:
    """整组页面。末页带合计；末页是 14 场表时放不下，合计另起一页。"""
    note = STAGES[stage] + (f"，{footer}" if footer else "")
    stamp = f"<strong>{html.escape(note)}</strong>"
    own_page = sheets[-1].channel in ZUCAI_CHANNELS
    pages = []
    for i, (s, (title, nth)) in enumerate(zip(sheets, _names_of(sheets), strict=True), 1):
        table = {JQC_CHANNEL: _jqc_table, BQC_CHANNEL: _bqc_table}.get(s.channel, _zucai_table)
        legend = ("涂黑的格是要打的进球数 · 每队一行" if s.channel == JQC_CHANNEL
                  else "涂黑的格是要打的选项 · 3 主胜　1 平　0 主负")
        pages.append(
            f'<section data-channel="{s.channel}"><header>'
            f'<div class="k">第 {i} 单 / 共 {len(sheets)} 单</div>'
            f'<h1>{title}<small>第 {html.escape(s.issue)} 期'
            f'{" · " + nth if nth else ""}</small></h1>'
            f'<div class="meta"><span>{"单式" if s.notes == 1 else "复式"}</span>'
            f'<span><b>{s.notes}</b> 注</span><span><b>{s.stake}</b> 元</span>'
            f'<span>{s.multiplier} 倍</span></div></header>{table(s)}'
            f'<div class="short"><label>{_SHORT_LABEL.get(s.channel, "简写")}</label>'
            f'{short_form(s)}</div><footer>{stamp}{legend}</footer>'
            f'{_summary(sheets, deadline) if i == len(sheets) and not own_page else ""}</section>')
    if own_page:
        pages.append(f'<section data-channel="total"><header><h1>合计<small>共 {len(sheets)} 单'
                     f'</small></h1></header>{_summary(sheets, deadline)}<footer>{stamp}</footer>'
                     '</section>')
    return ('<!doctype html><html lang="zh"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{html.escape(sheets[0].issue)} 期下单方案（{STAGES[stage]}）</title>'
            f'<style>{_CSS}</style></head><body>{"".join(pages)}{_OVERFLOW_JS}</body></html>\n')


def deadline_of(data_dir: Path, sheets: list[Sheet]) -> str:
    """停售时刻取胜负彩 / 任九那一期的 issue.json；没有就不写。"""
    for s in sheets:
        if s.channel not in ZUCAI_CHANNELS:
            continue
        path = _default_names_path(data_dir, s.channel, s.issue)
        raw = json.loads(path.read_text("utf-8")).get("sale_deadline") if path.exists() else None
        if raw:
            t = datetime.fromisoformat(raw)
            return f"{t.month} 月 {t.day} 日 {t:%H:%M}"
    return ""


# ── 出图 ────────────────────────────────────────────────────────────────────
def find_chrome() -> str | None:
    for name in (os.environ.get("NUTMEG_CHROME"), "chromium", "google-chrome", _MAC_CHROME):
        if name and (found := shutil.which(name)):
            return found
    return None


def find_pdftoppm() -> str | None:
    return shutil.which("pdftoppm")


def _run(cmd: list[str]) -> tuple[str, str]:
    """跑一个出图工具 → (标准输出, 错误说明；空串＝正常)。"""
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "", f"{type(exc).__name__}: {exc}"
    return done.stdout, "" if done.returncode == 0 else done.stderr.strip()[-400:]


def _overflowing(dom: str) -> list[int]:
    """打开后的页面 → 放不下的是第几页（1 起）。"""
    tags = re.findall(r"<section [^>]*>", dom)
    return [i for i, tag in enumerate(tags, 1) if _OVERFLOW_RE.match(tag)]


def write_outputs(sheets: list[Sheet], out_dir: Path, *, stage: str = "draft",
                  footer: str = "", deadline: str = "",
                  tag: str = "") -> tuple[list[Path], list[str]]:
    """写 HTML，能出就出 PDF 和每页一张 PNG → (写出的文件, 没出成什么)。
    文件名带期号和 draft / final（改过票面重出时再带 `tag`，如 v2），互不覆盖；同名的旧图先删，
    免得少了一页时拿旧的去打。"""
    if tag and not re.fullmatch(r"v\d+", tag):
        raise BetslipError(f"版本后缀写成 v2、v3 这样：{tag!r}")
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{sheets[0].issue}-order-{stage}" + (f"-{tag}" if tag else "")
    for old in [*out_dir.glob(f"{stem}-p*.png"), out_dir / f"{stem}.pdf"]:
        old.unlink(missing_ok=True)
    page = out_dir / f"{stem}.html"
    page.write_text(render_html(sheets, stage=stage, footer=footer, deadline=deadline), "utf-8")
    written, problems = [page], []

    chrome = find_chrome()
    if not chrome:
        return written, ["本机没找到 Chrome / Chromium：只出了 HTML，没有 PDF 和 PNG"]
    pdf = out_dir / f"{stem}.pdf"
    with tempfile.TemporaryDirectory() as profile:
        base = [chrome, "--headless=new", "--disable-gpu", f"--user-data-dir={profile}"]
        _, error = _run([*base, "--no-pdf-header-footer", f"--print-to-pdf={pdf.resolve()}",
                         page.resolve().as_uri()])
        dom, _ = _run([*base, "--dump-dom", page.resolve().as_uri()])
    if clipped := _overflowing(dom):
        pages = "、".join(map(str, clipped))
        problems.append(f"第 {pages} 页内容放不下、下面被裁掉了，别直接拿去打")
    if not pdf.exists():
        return written, [*problems, f"无头打印没出 PDF：只出了 HTML（{error}）"]
    written.append(pdf)

    pdftoppm = find_pdftoppm()
    if not pdftoppm:
        return written, [*problems, "本机没找到 pdftoppm：没有 PNG"]
    _, error = _run([pdftoppm, "-png", "-r", "220", str(pdf), str(out_dir / f"{stem}-p")])
    images = sorted(out_dir.glob(f"{stem}-p*.png"))
    want = page.read_text("utf-8").count("<section ")
    if len(images) != want:
        problems.append(f"PNG 应有 {want} 张、实得 {len(images)} 张，别直接拿去打（{error}）")
    return written + images, problems
