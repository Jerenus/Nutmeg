"""线程状态卡（类 Super-agent S1，2026-11-17）：到哪一步、缺什么、谁在等、截止时刻。

卡从权威文件推出（期次文件、研究原件、核验侧车、分析包、登记簿、官方赛果与奖金、提案账、
运行账、账房），不从事件账推——事件账漏记不会让卡说错。路由、看门狗、你与任何会话读同一张卡。
读卡全程只读：待签卡不触发提案到期落账（那是 `/inbox` 与 `nutmeg inbox` 的事）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from nutmeg.decision.bj_time import parse_bj
from nutmeg.decision.files import read_json

ACTIVE_BEFORE = timedelta(days=4)
ACTIVE_AFTER = timedelta(days=3)
RETRO_MIN_LINES = 3


@dataclass
class Card:
    thread: str
    title: str
    stage: str
    steps: list[tuple[str, bool, str]] = field(default_factory=list)
    waiting: list[str] = field(default_factory=list)
    deadline: str | None = None
    refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"thread": self.thread, "title": self.title, "stage": self.stage,
                "steps": [{"name": n, "done": d, "note": t} for n, d, t in self.steps],
                "waiting": self.waiting, "deadline": self.deadline, "refs": self.refs}


def _stage(steps) -> str:
    return next((name for name, done, _ in steps if not done), "已收尾")


def render(card: Card) -> str:
    head = f"{card.thread}｜{card.title}｜卡在：{card.stage}"
    if card.deadline:
        head += f"｜截止 {card.deadline}"
    lines = [head] + [f"  {'✓' if done else '·'} {name}：{note}" for name, done, note in card.steps]
    return "\n".join(lines + [f"  ⏳ {w}" for w in card.waiting])


def _retro_written(packet_md: Path) -> bool:
    """分析包 §5 复盘下有 ≥3 行非空内容才算写了（模板只留一行占位）。"""
    try:
        text = packet_md.read_text(encoding="utf-8")
    except OSError:
        return False
    body, inside = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            if inside:
                break
            inside = line.startswith("## §5")
            continue
        if inside and line.strip():
            body.append(line)
    return len(body) >= RETRO_MIN_LINES


def research_files(zdir: Path, issue: str) -> list[Path]:
    """一期的研究原件 `<期>-research-m<n>.json`（不含 rejected、旧版本）。"""
    pattern = re.compile(rf"^{re.escape(str(issue))}-research-m\d+\.json$")
    return sorted(p for p in Path(zdir).glob(f"{issue}-research-m*.json")
                  if pattern.match(p.name))


def zucai_card(data_dir, issue: str, *, now: datetime) -> Card | None:
    from nutmeg.decision.betslip import load_slips
    from nutmeg.decision.fact_check import flags, single_candidates
    from nutmeg.decision.packet_doc import check_delivery
    from nutmeg.gym.prizes import has_prizes, load_prizes

    root = Path(data_dir)
    zdir = root / "zucai"
    doc = read_json(zdir / f"{issue}-issue.json", None)
    if not doc:
        return None
    total = len(doc.get("matches") or []) or 14
    deadline = parse_bj(doc.get("sale_deadline"))
    slots = [s for s in ("morning", "afternoon", "revision")
             if (zdir / f"{issue}-prep-{s}.json").exists()]
    research = research_files(zdir, issue)
    candidates = single_candidates(research, data_dir=root, issue=issue)
    flagged = flags(candidates or [])
    anchor = [r["match"] for r in flagged["rows"] if any(h["where"] == "锚方" for h in r["hits"])]
    packet_md = zdir / f"{issue}-packet.md"
    has_packet = (zdir / f"{issue}-packet.json").exists() or packet_md.exists()
    ready = has_packet and bool(check_delivery(root, issue).get("ready"))
    slips = [s for s in load_slips(root, issue=issue) if s.purchased]
    closed = deadline is not None and now >= deadline
    results = (read_json(zdir / "official-results.json", {}) or {}).get(str(issue))
    prizes = has_prizes(load_prizes(zdir).get(str(issue)))
    retro = _retro_written(packet_md)
    if candidates is None:
        checked, check_note = False, "没有 legs-base，还定不了可单选档"
    else:
        checked = flagged["checked"] >= len(candidates)
        check_note = (f"可单选 {len(candidates)} 场、已核 {flagged['checked']}、"
                      f"反证 {len(flagged['rows'])} 场"
                      + (f"（锚方 {'、'.join(anchor)}）" if anchor else ""))
    try:
        staked = sum(s.stake_yuan for s in slips)
    except Exception:  # noqa: BLE001 —— 旧票算不出注金不挡读卡
        staked = None
    tickets = (f"实购 {len(slips)} 张" + (f" ¥{staked:,}" if staked is not None else "")
               if slips else "未登记实票")
    steps = [
        ("备料", bool(slots), "、".join(slots) or "未备料"),
        ("研究", len(research) >= total, f"{len(research)}/{total}"),
        ("核验", checked, check_note),
        ("分析包", ready, "packet-check 通过" if ready
         else ("有包、packet-check 未过" if has_packet else "未出包")),
        ("停售", closed, f"截止 {doc.get('sale_deadline')}；{tickets}"),
        ("赛果", bool(results), results or "未开"),
        ("官方奖金", prizes, "已入库" if prizes else "未出"),
        ("复盘", retro, "§5 已写" if retro else "未写"),
    ]
    waiting = []
    if not closed:
        if anchor:
            waiting.append(f"复核锚方反证：{'、'.join(anchor)}（只降不升）")
        if ready and not slips:
            waiting.append(f"Jun：出票或空仓（截止 {doc.get('sale_deadline')}）")
    elif results and has_packet and not retro:
        waiting.append("写复盘 §5")
    refs = [str(packet_md)] if has_packet else []
    return Card(f"zucai:{issue}", f"足彩 {issue}", _stage(steps), steps, waiting,
                doc.get("sale_deadline"), refs)


def active_issues(data_dir, *, now: datetime) -> list[str]:
    """截止在「现在前 3 天 ～ 后 4 天」里的期次，按截止时刻排。"""
    out = []
    for path in Path(data_dir, "zucai").glob("*-issue.json"):
        deadline = parse_bj((read_json(path, {}) or {}).get("sale_deadline"))
        if deadline and now - ACTIVE_AFTER <= deadline <= now + ACTIVE_BEFORE:
            out.append((deadline, path.name.split("-", 1)[0]))
    return [issue for _, issue in sorted(out)]


def jczq_card(data_dir, day: str, *, now: datetime) -> Card:
    from nutmeg.decision.betslip import load_slips

    root = Path(data_dir)
    ddir = root / "jczq" / "daily" / day
    legs = (read_json(ddir / "jczq-legs-base.json", {}) or {}).get("legs") or {}
    research = [p for p in ddir.glob("research-*.json")
                if not p.name.startswith("research-run") and "rejected" not in p.name]
    verdict = (ddir / "verdict.html").exists()
    slips = [s for s in load_slips(root, channel="jczq")
             if str(s.placed_at)[:10] == day and s.purchased]
    results = (read_json(root / "jczq" / "jc-results.json", {}) or {}).get(day) or {}
    steps = [
        ("板面", bool(legs), f"{len(legs)} 场" if legs else "没有板面"),
        ("研究", bool(legs) and len(research) >= len(legs), f"{len(research)}/{len(legs)}"),
        ("判决页", verdict, "已生成" if verdict else "未生成"),
        ("实票", True, f"{len(slips)} 张" if slips else "无"),
        ("赛果", bool(legs) and len(results) >= len(legs), f"{len(results)}/{len(legs)}"),
    ]
    return Card(f"jczq:{day}", f"竞彩 {day}", _stage(steps), steps)


def _pending_proposals(data_dir, today: str) -> list[dict]:
    """待签：账 + 闭环里开着的 RSI 项（与 `proposals.inbox` 同一并集，但不触发到期落账）。"""
    from nutmeg.decision.proposals import load, rsi_items

    rows = load(data_dir, today=today)
    known = {r["id"] for r in rows}
    rows += [r for r in rsi_items(data_dir, today=today) if r["id"] not in known]
    return [r for r in rows if r.get("status") == "pending"]


def inbox_card(data_dir, *, now: datetime) -> Card:
    rows = _pending_proposals(data_dir, now.date().isoformat())
    soon_day = (now + timedelta(days=3)).date().isoformat()
    soon = [r for r in rows if r.get("deadline") and str(r["deadline"])[:10] <= soon_day]
    oldest = max((int(r.get("age_days") or 0) for r in rows), default=0)
    steps = [("待签", not rows, f"{len(rows)} 条，最老 {oldest} 天"),
             ("三天内到期", not soon, "、".join(r["id"] for r in soon[:5]) or "无")]
    waiting = [f"{r['id']} {str(r.get('title'))[:30]}（{int(r.get('age_days') or 0)} 天）"
               for r in sorted(rows, key=lambda r: -int(r.get("age_days") or 0))[:3]]
    return Card("inbox", "待签提案", "清空" if not rows else "待签", steps, waiting)


def ops_card(data_dir, *, now: datetime) -> Card:
    from nutmeg.decision.ops_run import failed_segments

    failed = failed_segments(Path(data_dir), day=now.date().isoformat())
    steps = ([(label, False, "；".join(rows[-2:])) for label, rows in sorted(failed.items())]
             or [("今天的作业", True, "没有失败段")])
    return Card("ops", "运维", "有失败段" if failed else "正常", steps)


def wallet_card(data_dir, *, now: datetime) -> Card:
    from nutmeg.decision.bankroll import status_line
    from nutmeg.decision.precheck import month_brake

    state = month_brake(Path(data_dir), now.date().isoformat())
    month = now.strftime("%Y-%m")
    steps = [("止损余量", not state["tripped"], status_line(state))]
    waiting = ["已触发月度止损：空仓到月底"] if state["tripped"] else []
    return Card(f"wallet:{month}", f"钱包 {month}", "刹车" if state["tripped"] else "正常",
                steps, waiting)


def card_for(data_dir, thread: str, *, now: datetime) -> Card | None:
    kind, _, key = thread.partition(":")
    if kind == "zucai":
        return zucai_card(data_dir, key, now=now)
    if kind == "jczq" and key:
        return jczq_card(data_dir, key, now=now)
    if thread == "inbox":
        return inbox_card(data_dir, now=now)
    if thread == "ops":
        return ops_card(data_dir, now=now)
    if kind == "wallet" and key:
        return wallet_card(data_dir, now=now)
    return None


def _safe(thread: str, title: str, build) -> Card | None:
    try:
        return build()
    except Exception as exc:  # noqa: BLE001 —— 一张卡读不出不挡其余卡
        note = f"{type(exc).__name__}: {exc}"[:160]
        return Card(thread, title, "读不出", [("读卡", False, note)])


def brief(data_dir, *, now: datetime) -> list[Card]:
    """所有在跑的线程：在跑的足彩期次、今天的竞彩、待签、钱包、运维。"""
    day = now.date().isoformat()
    built = [_safe(f"zucai:{i}", f"足彩 {i}",
                   lambda i=i: zucai_card(data_dir, i, now=now))
             for i in active_issues(data_dir, now=now)]
    built += [_safe(f"jczq:{day}", f"竞彩 {day}", lambda: jczq_card(data_dir, day, now=now)),
              _safe("inbox", "待签提案", lambda: inbox_card(data_dir, now=now)),
              _safe(f"wallet:{now:%Y-%m}", f"钱包 {now:%Y-%m}",
                    lambda: wallet_card(data_dir, now=now)),
              _safe("ops", "运维", lambda: ops_card(data_dir, now=now))]
    return [c for c in built if c is not None]
