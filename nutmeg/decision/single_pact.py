"""同一条未许可的单不出现在本期所有票上（P-6b6f1c73，Jun 2026-12-11 签「都可以」）。

提案原文：一期里只要买两张以上足彩票，任何一条许可条件不到 4/5 的单，至少有一张票给它第二面。
机器只在预审与登记时报「本期承诺：破 / 守」，**不拦登记、不是否决项、不改退出码**。
两条追记的读法：
- 11-30（26174）：竞彩票里与足彩同场的腿也算「所有票」——竞彩胜平负腿按对号表换成足彩场号，
  和足彩票放在一起看；别的玩法（让球、总进球、比分、半全场）不是同一个面，不算单也不算第二面。
- 12-01（26175）：同一场只要有一张票放了双就算守住（T1 在场 8 放了 10，场 8 守住）；T1、T2 同单
  6、10、12、都不到线、没有一张给第二面，三条破。同一追记里 T2 单 4、9 而 T1 没选这两场，没有
  记破——只在一张票上的单不是「同一条单出现在几张票上」。
- 12-10（26180）：含场 4 的四张实票全部单 3 记作同一死法（T3 没选场 4）——没选这一场的任九票
  不算给了第二面，只看带着这一场的票。

判定：本期足彩票（任九、胜负彩）≥2 张时，逐场看带着这一场的票（足彩票＋同场的竞彩胜平负腿）：
≥2 张带着、合起来只有一个面、且这一场按该期的许可口径不许可（`load_packet` 挂在行上的
`row["licence"]`：26184 及以前按条数 ≥4/5、26185 起 B/b 档看否决项，A 档按条数，C/D 档不许可单）
→ 破。读不到许可的场（缺分析包或包里没有这一场）不猜，单列「没核」。
"""
from __future__ import annotations

from pathlib import Path

from nutmeg.decision.betslip import ZUCAI_CHANNELS, BetSlip, load_slips

PROPOSAL = "P-6b6f1c73"
RULE = "一期两张以上足彩票时，未许可的单至少一张票给第二面"


def _short(slip_id: str, issue: str) -> str:
    if slip_id == "preview":                       # `betslip preview` 的票还没有票号
        return "这张"
    return str(slip_id).removeprefix("plan:").removeprefix(f"{issue}-")


def _jczq_faces(slips: list[BetSlip], data_dir: Path, issue: str) -> dict[str, list[tuple]]:
    """竞彩票在本期足彩场上的胜平负腿 → {足彩场号: [(票号·编号, 面串)]}。对号只靠 channel-map
    显式映射（与 `betslip_diagnosis.cross_translators` 同一张表），映射不到的腿不比。"""
    from nutmeg.decision.betslip_diagnosis import _channel_map, _code_of_match, _faces

    cmap = _channel_map(data_dir, issue)
    if not cmap:
        return {}
    days: dict[str, dict[str, str]] = {}
    out: dict[str, list[tuple]] = {}
    for slip in slips:
        day = str(slip.placed_at)[:10]
        if day not in days:
            days[day] = {code: mid for mid, code in _code_of_match(data_dir, day).items()}
        for leg in slip.legs:
            mid = days[day].get(leg.key)
            if leg.market != "had" or mid is None or mid not in cmap:
                continue
            faces = _faces(leg)
            if faces:
                out.setdefault(cmap[mid], []).append((f"{_short(slip.slip_id, issue)}·{leg.key}",
                                                      faces))
    return out


NEAR_DAYS = 10
"""只读下单日离本期足彩票 ±10 天内的竞彩票（只为少读文件；对号本身靠 match_id，不靠日期）。"""


def _near(slip: BetSlip, zucai: list[BetSlip]) -> bool:
    from datetime import date

    try:
        day = date.fromisoformat(str(slip.placed_at)[:10])
        return any(abs((day - date.fromisoformat(str(z.placed_at)[:10])).days) <= NEAR_DAYS
                   for z in zucai)
    except ValueError:
        return True


def issue_state(data_dir: Path, issue: str, group: list[BetSlip]) -> dict | None:
    """一期的承诺状态 → {issue, tickets, broken, unchecked}；本期足彩票不到两张 → None。
    `group`＝本期要一起看的实购票（已登记的 + 这次预审 / 登记的），竞彩票可以混在里面。
    `broken` 每条 {no, face, licence, carriers}；`unchecked` 是只有一个面、许可读不到的场号。"""
    from nutmeg.decision.packet_doc import load_packet

    issue = str(issue)
    zucai = sorted((s for s in group if s.channel in ZUCAI_CHANNELS and s.issue == issue
                    and s.faces), key=lambda s: s.slip_id)
    if len(zucai) < 2:
        return None
    jczq = _jczq_faces([s for s in group if s.channel == "jczq" and _near(s, zucai)],
                       data_dir, issue)
    rows = load_packet(Path(data_dir), issue)["by_no"]
    broken, unchecked = [], []
    for no in sorted({no for s in zucai for no in s.faces}, key=int):
        carriers = [(_short(s.slip_id, issue), s.faces[no]) for s in zucai if no in s.faces]
        carriers += [(_short(sid, issue), f) for sid, f in jczq.get(no, [])]
        faces = {c for _, f in carriers for c in f}
        if len(carriers) < 2 or len(faces) != 1:
            continue
        row = rows.get(no)
        lic = (row or {}).get("licence")
        if not isinstance(lic, dict):
            unchecked.append(no)
            continue
        if lic.get("licensed"):
            continue
        label = (f"{row.get('tier')} 档 {lic.get('label')}" if row.get("k") is not None
                 else str(lic.get("note") or f"{row.get('tier')} 档不许可单"))
        broken.append({"no": no, "face": next(iter(faces)), "licence": label,
                       "carriers": [sid for sid, _ in carriers]})
    return {"issue": issue, "tickets": [_short(s.slip_id, issue) for s in zucai],
            "broken": broken, "unchecked": unchecked}


def render(state: dict) -> str:
    word = "破" if state["broken"] else ("没核完" if state["unchecked"] else "守")
    head = f"本期承诺：{word}（{state['issue']}，{PROPOSAL}：{RULE}）"
    if state["broken"]:
        head += "——" + "；".join(
            f"场 {b['no']} 单{b['face']}（{b['licence']}）"
            f"在 {'、'.join(b['carriers'])} 上都是这一面"
            for b in state["broken"])
    if state["unchecked"]:
        head += f"｜场 {'、'.join(state['unchecked'])} 都是单、许可读不到，没核"
    return head + "｜只报不拦"


def _issues_of(slip: BetSlip, registered: list[BetSlip], data_dir: Path) -> list[str]:
    """这张票牵涉哪几期：足彩票是自己的期；竞彩票是它有胜平负腿对上号的、已登记过足彩票的期。"""
    if slip.channel in ZUCAI_CHANNELS:
        return [slip.issue] if slip.issue else []
    if slip.channel != "jczq":
        return []
    issues = dict.fromkeys(s.issue for s in registered
                           if s.channel in ZUCAI_CHANNELS and s.issue and _near(slip, [s]))
    return [i for i in issues if _jczq_faces([slip], data_dir, i)]


def pact_lines(data_dir: Path, slips: list[BetSlip], *,
               registered: list[BetSlip] | None = None) -> list[str]:
    """预审 / 登记要报的行：`slips` 是这次看的票（单张预审、登记的那张，或整组计划），与登记簿里
    已登记的实购票合起来，按期各报一行。同 slip_id 的已登记票被这次的票替换（登记幂等覆盖）。
    不是实购的票（试玩登记）不进。"""
    data_dir = Path(data_dir)
    slips = [s for s in slips if s.purchased]
    if not slips:
        return []
    if registered is None:
        registered = [s for s in load_slips(data_dir) if s.purchased]
    mine = {s.slip_id for s in slips}
    group = [*[s for s in registered if s.slip_id not in mine], *slips]
    out = []
    for issue in dict.fromkeys(i for s in slips for i in _issues_of(s, registered, data_dir)):
        state = issue_state(data_dir, issue, group)
        if state is not None:
            out.append(render(state))
    return out
