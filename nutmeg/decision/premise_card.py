"""前提卡 —— 派研究之前，把「我记得的」换成「store 里有的」。

**出生事故 26128（一期六条）。** 我给 14 个深研 agent 的任务提示里塞了自己的前提，
其中六条是错的：曼城主帅写成瓜迪奥拉（实为 Maresca）、伯恩茅斯写成 Iraola
（实为 Marco Rose）、贝西克塔斯写成 van Bronckhorst（实为 Italiano）、
桑德兰"刚升班"、考文垂"在英冠"、格拉茨"卫冕冠军"。agent 逐条纠正了我，
**但纠正只活在那一次对话里**——store 的 `profile_notes` 一个字都没变，
下一期我还会给出同样的错前提。

同时另一个方向也漏：我照着记忆写前提，等于给 agent 一个**带锚的起点**，
而反偏置约束要求它们独立取证。写错的前提比不给前提更贵。

本模块两件事，**都不产生判断**：

1. `build_card` —— 从 issue + store 画像生成每场的前提卡。
   ⛔**只写 store 里有的**；store 没有的字段一律写「本卡未提供」而不是让我填空。
   卡上每一条都带 `tier` 与 `as_of`，agent 的任务因此从「从零查」变成
   「**核实并纠正这张卡**」。
2. `collect_corrections` —— 把 agent 在研究 JSON 里写的 `premise_corrections`
   收上来，交给 `decision-profile --add-note` 回写 store。纠正不回写＝白纠正。
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

UNKNOWN = "本卡未提供（store 无记录）——请独立取证，不要替我补全"
"""⛔这句话是本模块的要害。上一版的等价物是我凭记忆填的一句话，六条里错了六条。"""

HABITUAL_ERRORS = ("主帅是谁", "本季在哪个级别／位次", "欧战是走哪条路进来的")
"""我 26128 那期错掉的三类前提。卡上**永远**印这份清单，与 store 有没有内容无关——
store 沉默时它是"这三样必须从零取证"的提醒，store 有内容时它是"这三样重点核实"的提醒。"""

MAX_NOTE_CHARS = 170
WHOLE_FAMILIES = frozenset({"match_shape"})
"""不截的族：比赛形状末尾是「不是强弱」「不单独当依据」两句限定，截掉就只剩象限。"""
"""卡是要贴进 agent 提示的，长笔记截断；截断处标 `…`，不静默吃掉。"""


@dataclass(frozen=True)
class PremiseLine:
    field: str
    label: str
    value: str
    tier: str
    as_of: str

    @property
    def known(self) -> bool:
        return self.value != UNKNOWN

    def render(self) -> str:
        if not self.known:
            return f"  - {self.label}：{UNKNOWN}"
        return f"  - {self.label}：{self.value}  ［{self.tier}｜{self.as_of}］"


@dataclass(frozen=True)
class PremiseCard:
    match_no: int
    name: str
    competition: str
    kickoff: str
    fair: dict[str, float]
    home_lines: list[PremiseLine]
    away_lines: list[PremiseLine]

    @property
    def unknown_count(self) -> int:
        return sum(
            1 for line in (*self.home_lines, *self.away_lines) if not line.known
        )

    def render(self) -> str:
        fair = "／".join(
            f"{k}{self.fair.get(k, 0) * 100:.1f}" for k in ("home", "draw", "away")
        )
        out = [
            f"## 场{self.match_no} {self.name}",
            f"  赛事 {self.competition or '未提供'}｜开球 {self.kickoff or '未提供'}"
            f"｜去水 {fair}",
            "  主队：",
            *[line.render() for line in self.home_lines],
            "  客队：",
            *[line.render() for line in self.away_lines],
            "  必须独立核实（我在 26128 这三类上一期错了六条）："
            + "、".join(HABITUAL_ERRORS),
        ]
        return "\n".join(out)


def _lines_from_notes(notes: list[dict] | None, today: date | None = None) -> list[PremiseLine]:
    """store 的 `profile_notes` → 前提行。只发**当前有效**的笔记，不推断、不补默认值。

    出生事故 2026-09-17：首版把笔记硬塞进我发明的五个字段（coach / league_position
    / …），而 store 的键是策展式的、按主题自由命名（`coach_system_2026_27`、
    `squad_spine_2026_27`、`availability_2026_08_20`…）。于是一支**有 15 条笔记**的
    球队在卡上显示为「本卡未提供」——把接线 bug 读成了数据缺失，我据此向用户报告
    「store 画像 0/140 覆盖」。

    出生事故 2026-12-14（26184）：上一版「有什么发什么」，勒沃库森带着 11-04 的伤停与
    七条排名笔记进了 12-13 的卡。现在按 `profile_notes.select_notes` 挑：退役的不发，
    时效笔记每族只发最新一天的、过期的不发，发出的时效行标「截至 <日>，须重核」。
    """
    from nutmeg.decision.profile_notes import render_note, select_notes

    rows = select_notes(notes, today or today_bj_date())
    if not rows:
        return [PremiseLine("", "画像", UNKNOWN, "", "")]
    lines: list[PremiseLine] = []
    for row in sorted(rows, key=lambda r: (r.timely, str(r.note.get("key") or ""))):
        key = str(row.note.get("key", "") or "")
        body = str(row.note.get("note", "") or "").strip()
        if len(body) > MAX_NOTE_CHARS and row.family not in WHOLE_FAMILIES:
            body = body[:MAX_NOTE_CHARS] + "…"
        text = render_note(replace(row, note={**row.note, "note": body})) if body else ""
        lines.append(
            PremiseLine(
                key,
                key,
                text or UNKNOWN,
                str(row.note.get("evidence", "") or "无出处"),
                str(row.note.get("at", "") or row.as_of or "无日期"),
            )
        )
    return lines


def today_bj_date() -> date:
    from nutmeg.decision.bj_time import today_bj

    return date.fromisoformat(str(today_bj())[:10])


def build_card(
    match: dict,
    *,
    match_no: int,
    fair: dict[str, float],
    profiles: dict[str, list[dict]],
    today: date | None = None,
) -> PremiseCard:
    """一场的前提卡。`profiles` = {队名: profile_notes}；`today` 判时效（缺省北京今天）。"""
    home = str(match.get("home") or match.get("home_team") or "")
    away = str(match.get("away") or match.get("away_team") or "")
    return PremiseCard(
        match_no=match_no,
        name=f"{home}-{away}",
        competition=str(match.get("competition") or match.get("league") or ""),
        kickoff=str(
            match.get("kickoff") or match.get("kickoff_bj")
            or match.get("match_time") or ""
        ),
        fair=fair,
        home_lines=_lines_from_notes(profiles.get(home), today),
        away_lines=_lines_from_notes(profiles.get(away), today),
    )


def format_cards(
    cards: list[PremiseCard],
    *,
    issue: str,
    leagues: list[dict] | None = None,
    unresolved_leagues: list[str] | None = None,
    unresolved_teams: list[str] | None = None,
    today: date | None = None,
    superseded: list[dict] | None = None,
) -> str:
    """`superseded`＝本期研究声明取代的留痕（`profile_notes.read_supersede_log` 按本期研究文件
    筛）；给了就出「本期研究推翻的旧笔记」一节，没有就写「无」。不给（None）不出这一节。"""
    known = sum(
        1
        for card in cards
        for line in (*card.home_lines, *card.away_lines)
        if line.known
    )
    blank = [
        f"场{card.match_no} {card.name}"
        for card in cards
        if card.unknown_count == len(card.home_lines) + len(card.away_lines)
    ]
    sides = sum(2 for _ in cards)
    covered = sum(
        1
        for card in cards
        for lines in (card.home_lines, card.away_lines)
        if any(line.known for line in lines)
    )
    tail: list[str] = []
    from nutmeg.decision.profile_notes import render_note, select_notes

    for league in leagues or []:
        rows = select_notes(league.get("profile_notes") or [], today or today_bj_date())
        if not rows:
            continue
        tail.append(
            f"## 联赛画像 · {league.get('name_zh') or league.get('board_name')}\n"
            + "\n".join(
                f"  - {r.note.get('key')}：{render_note(r)}  ［{r.note.get('evidence', '')}"
                f"｜{r.note.get('at', '')}］"
                for r in rows
            )
        )
    if unresolved_leagues:
        tail.append(
            "## 未解析的联赛（scope_key 无处可挂）\n  "
            + "、".join(dict.fromkeys(unresolved_leagues))
        )
    if unresolved_teams:
        tail.append(
            f"## 别名未命中（{len(unresolved_teams)} 支队，画像在 store 里也读不到）\n  "
            + "、".join(dict.fromkeys(unresolved_teams))
            + f"\n  补法：`nutmeg decision-alias-propose --issue {issue} [--apply]`"
            "（足彩截短名经 zgzcw 全名/同联赛前缀对上种子实体，零 LLM，多候选只报告不写入；"
            "写入后 `decision-entities-sync`）。仍未命中＝种子里没有这支队，需先建实体。"
            "\n  ⛔在补上之前，这些队**就是没有画像**——不许我凭印象代填。"
        )
    if blank:
        tail.append(
            f"## 整场双方都无画像（{len(blank)} 场）\n  "
            + "、".join(blank)
            + "\n  **这不是让我去补全的信号**，是这几场 agent 要从零取证的信号。"
        )
    if superseded is not None:
        from nutmeg.decision.profile_notes import render_supersede_entry

        tail.append(
            "## 本期研究推翻的旧笔记（研究声明 `supersedes`，写库前校验过）\n"
            + ("\n".join(f"  - {render_supersede_entry(row)}" for row in superseded)
               or "  无（本期研究还没回写画像，或没有声明推翻任何旧笔记）")
            + "\n  看全部：`decision-profile --supersede-log`；撤销：人审清单写 "
            "`{\"id\", \"key\", \"restore\": true, \"reason\"}` 后跑 "
            "`decision-profile-reclassify --overrides … --apply`"
        )
    return "\n\n".join([
        f"# 前提卡（{issue}） —— {len(cards)} 场；"
        f"store 覆盖 {covered}/{sides} 支队、{known} 条笔记",
        "> 派研究时把对应场次的卡原样贴进任务提示。**卡上没有的，我不许替 agent 补。**\n"
        "> agent 的任务是**核实并纠正这张卡**，纠正写进研究 JSON 的 "
        "`premise_corrections`（字段见 RUNBOOK B3b），\n"
        "> 再由 `zucai-premise-corrections --apply` 回写 store —— 纠正不回写＝白纠正。\n"
        "> 出生事故 26128：我凭记忆给的前提一期错六条（主帅错三个），"
        "agent 逐条纠正而 store 一个字没变。",
        *[card.render() for card in cards],
        *tail,
    ])


@dataclass(frozen=True)
class PremiseCorrection:
    match_no: int
    subject: str
    subject_type: str      # team | league
    field: str
    given: str
    correct: str
    evidence: str
    as_of: str
    # 选填（2026-12-15）：这条纠正推翻了哪几条画像笔记（key）。回写时先校验（同实体、现行、不晚于
    # 本条、没被人审保护），收下的那几条标「被取代」，不删
    # （`profile_notes.vet_research_supersedes`）
    supersedes: tuple[str, ...] = ()
    # 选填（2026-12-15，主帅记录才有意义）：主帅名＝同一主帅仍在任（不取代季前体系笔记）；
    # False＝已换人；None＝研究没写 / 说不清（按换帅处理并列进「需人看」）
    confirms_coach: str | bool | None = None
    # 出自哪份研究（`<目录名>/<文件名>`），留痕与前提卡按期筛用；`issue_corrections` 填
    origin: str = ""

    def render(self) -> str:
        given = f"我给的「{self.given}」→ " if self.given else ""
        return (
            f"  场{self.match_no} {self.subject}［{self.field}］"
            f"{given}实为「{self.correct}」  ［{self.evidence}｜{self.as_of}］"
        )


def collect_corrections(research: dict) -> list[PremiseCorrection]:
    """读研究 JSON 的 `premise_corrections`。缺 evidence 的纠正**不收**——
    纠正也是证据，无出处的纠正只是换一个人的记忆。"""
    raw = research.get("premise_corrections") or []
    if not isinstance(raw, list):
        return []
    match_no = int(research.get("match_no") or 0)
    out: list[PremiseCorrection] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        correct = str(item.get("correct", "") or "").strip()
        evidence = str(item.get("evidence", "") or "").strip()
        subject = str(item.get("subject", "") or "").strip()
        if not (correct and evidence and subject):
            continue
        out.append(
            PremiseCorrection(
                match_no=match_no,
                subject=subject,
                subject_type=str(item.get("subject_type", "team") or "team"),
                field=str(item.get("field", "") or "note"),
                given=str(item.get("given", "") or "").strip(),
                correct=correct,
                evidence=evidence,
                as_of=str(item.get("as_of", "") or "").strip(),
                supersedes=_keys(item.get("supersedes")),
                confirms_coach=_coach(item.get("confirms_coach")),
            )
        )
    return out


def _coach(raw) -> str | bool | None:
    """`confirms_coach`：主帅名 → 名字；false / "false" / "否" → False；
    其余（不写、null、空）→ None。"""
    if raw is False or (isinstance(raw, str) and raw.strip().lower() in ("false", "否", "no")):
        return False
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


def _keys(raw) -> tuple[str, ...]:
    if isinstance(raw, str):
        raw = raw.replace("，", ",").split(",")
    if not isinstance(raw, list | tuple):
        return ()
    return tuple(str(k).strip() for k in raw if str(k).strip())


_SIDE_SUFFIX = ("（主）", "（客）", "(主)", "(客)")


def resolve_subject(subject: str, resolve) -> str:
    """纠正的 subject → store 实体 id。``resolve(名字)`` 查不到返回 None。

    研究有时把 subject 写成队名加主客后缀（「塞浦路斯（主）」）而不是实体 id；按字面找
    实体会落空（26164：32 条里 13 条没回写）。去掉后缀再过别名表；仍查不到就原样返回，
    让回写处照常报「不在 store」。"""
    name = subject.strip()
    for suffix in _SIDE_SUFFIX:
        if name.endswith(suffix):
            name = name[: -len(suffix)].strip()
            break
    return resolve(name) or resolve(subject.strip()) or subject


def issue_corrections(data_dir, issue: str) -> list[PremiseCorrection]:
    """一期各场研究里的前提纠正。研究按 `fact_check.issue_research_by_no` 定位：足彩独有场在
    `zucai/<期>-research-m<n>.json`，与竞彩板重叠的场在竞彩目录——只扫前者会把后者的纠正静默丢掉
    （26154、26162 两期复盘都撞到过）。场号取定位时的场号，不靠文件名。"""
    import json
    from pathlib import Path

    from nutmeg.decision.fact_check import issue_research_by_no

    found: list[PremiseCorrection] = []
    for no, path in sorted(issue_research_by_no(Path(data_dir), str(issue)).items()):
        if ".rejected" in path.name:      # 拒收件：无 premise_corrections
            continue
        try:
            research = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(research, dict):
            tag = f"{path.parent.name}/{path.name}"
            found.extend(replace(c, origin=tag)
                         for c in collect_corrections({**research, "match_no": no}))
    return found
