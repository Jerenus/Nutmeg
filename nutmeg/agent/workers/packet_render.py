"""起草员的 packet.md 渲染（S5.1）：只排版，不算任何数——数全在 packet.json 里。"""
from __future__ import annotations

import re

_FACE = {"home": "3", "draw": "1", "away": "0"}
_S0 = (("rsi-columns", "列实证（rsi columns）"), ("crowd-pool", "胜负彩奖池（crowd pool）"),
       ("fact-flags", "事实反证（research fact-flags）"),
       ("tier-edges", "边线场（judgment tier-edges）"),
       ("account-month", "本月账（account month 第二行）"))


def d1_line(md: str, no: str) -> dict | None:
    """§1d 结构对准表里这一场的那一行。实际行形如 `| 1 中国-巴林·30 | …`（Task 8 核实），
    也接受 `| 1 |` 与 `| 场 1 |`；场号后必须跟空白或竖线（`1` 不匹配 `13`）。"""
    pattern = re.compile(rf"^\|\s*(?:场\s*)?{re.escape(str(no))}(?=[\s|])")
    line = next((x for x in (md or "").splitlines() if pattern.match(x)), None)
    return {"source": "structure-align.md", "line": line} if line else None


def _market(row: dict) -> str:
    fair = row.get("fair") or {}
    if not fair:
        return "—"
    face = max(fair, key=fair.get)
    return f"{_FACE[face]} {round(fair[face] * 100)}%"


def _shape_line(shape: dict) -> str:
    faces = " ".join(f"{no}:{f}" for no, f in (shape.get("faces") or {}).items())
    return f"- **{shape['label']}** ¥{shape.get('price')} · P(全对) {shape.get('p')} · {faces}"


def render_md(doc: dict, sections: dict[str, str], prose: dict, manifest: dict) -> str:
    issue = doc["issue"]
    out = [f"# 足彩 {issue} 分析包（起草员草稿，未经人工验收）", "",
           f"> 出处：packet-drafter · run {manifest['run_id']} · 档位 {manifest['mode']} · prompt "
           f"{manifest['prompt_sha']} · 输入 {manifest['input_hash']} · "
           f"起草于 {manifest['ready_at']}"
           f"；各节命令输出采集于 {manifest['captured_at']}（售日复核前请重跑 §0 命令）", "",
           '<a id="s0"></a>', "## §0 头部", "",
           f"机器默认：**{doc['default']['action']}**——{doc['default']['reason']}", ""]
    for key, title in _S0:
        out += [f"**{title}**", "", "```", sections.get(key, "（未采）"), "```", ""]
    out += ['<a id="s1"></a>', "## §1 决策表", "",
            "| 场 | 市场/系统 | 档 | 条件 k/n | 默认动作 | 死门 P |", "|---|---|---|---|---|---|"]
    for r in doc["rows"]:
        kn = "—" if r.get("k") is None else f"{r['k']}/{r['n']}"
        tier = r["tier"] + ("↓边线" if r.get("edge_down") else "")
        note = f"（{r['default_note']}）" if r.get("default_note") else ""
        out.append(f"| {r['no']} | {_market(r)} | {tier} | {kn} | {r['default']}{note} "
                   f"| {r['dead']} |")
    out += ["", "<details><summary>§1 附表·取证</summary>", "",
            "| 场 | 锚方中轴 | 洞在谁·单位 | 翻车面·标签 | 一致性 | 人群 | 赛前看谁 |",
            "|---|---|---|---|---|---|---|"]
    out += [f"| {r['no']} | {r.get('anchor') or '—'} | {r.get('hole') or '—'} | "
            f"{r.get('flip') or '—'} | {r.get('consistency') or '—'} | {r.get('crowd') or '—'} | "
            f"{r.get('watch') or '—'} |" for r in doc["rows"]]
    out += ["", "</details>", "", "## §1c 反证矩阵", "", sections.get("counter-matrix", "（未采）"),
            "", "## §1d 结构对准（样本表未重建：起草员不写仓库文件）", "",
            sections.get("structure-align", "（未采）"), "", "## §1e 死亡场同构对位", "",
            sections.get("dead-align", "（未采）"), "", '<a id="s2"></a>', "## §2 胆与票", ""]
    if doc["default"]["action"] == "空仓":
        out.append("**机器默认空仓**（字典主形照旧并排、标未许可）")
    if doc.get("main_shape"):
        out.append(_shape_line(doc["main_shape"]))
    out += [_shape_line(s) + f"（{s.get('role')}）" for s in doc.get("alternatives") or []]
    out += ["", "**组合逻辑**", ""] + [f"{i}. {line}" for i, line in
                                       enumerate(prose.get("logic") or [], 1)]
    if prose.get("notes"):
        out += ["", prose["notes"]]
    out += ["", "## 逐场取证", ""]
    for r in doc["rows"]:
        out += [f'<a id="m{r["no"]}"></a>', f"### 场 {r['no']}", "", r.get("evidence_md") or "—",
                ""]
    return "\n".join(out) + "\n"
