"""今日状态页 —— 定时链路的单一视图。

**出生事故 2026-09-17（我自己踩的）。** 我要判断当天的链路是否健康，于是
`tail` 了 `decision.am.err.log`，看见一条 `NUTMEG_FAILED am degraded:
Sporttery returned no matchInfoList (degraded/WAF response)`，就当场向用户报告
「今天 08:00 跑成功、17:15 又跑出 WAF 降级」。**两句都错**：那条错误是 **9/15** 的
（该文件 mtime 就是 9/15 08:00），17:15 只是当日数据文件的 mtime。

错的根因不是我马虎，是**结构**：`NUTMEG_OK` / `NUTMEG_FAILED` 这两行**不带时间戳**，
out 与 err 是两个文件各自追加，launchd 与 OpenClaw 又各管一半链路——
「今天到底跑了什么、成没成」没有任何一个地方能一眼看全。

所以本模块的第一纪律：**任何一条结论都必须与它的时间证据一起打印**。
日志尾行永远和该文件的 mtime 并排显示；拿不到 mtime 就显示「无时间证据」，
而不是让读的人（包括我）默认它是今天的。

⛔只读。不启停任何任务、不改任何配置、不推送。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from nutmeg.decision.ops_run import FAILED_MARK, OK_MARK  # 标记由 ops-run 打，这里只认

STALE_AFTER_DAYS = 2
"""日更任务超过这么久没有新日志就标记为「久未更新」。"""
WEEKDAY_ZH = {0: "日", 1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "日"}


def stale_after_days(interval: object) -> int:
    """按排程算「多久没新日志才算久未更新」：月度 32 天、周度 8 天、其余（日更/分钟级）2 天。

    出生事故 2026-10-02：加月初账房定时器时发现状态页对所有任务一律按 2 天判，
    月度任务会在每月 3 号之后天天报「久未更新」。"""
    items = interval if isinstance(interval, list) else [interval]
    days = STALE_AFTER_DAYS
    for item in items:
        if isinstance(item, dict) and "Day" in item:
            days = max(days, 32)
        elif isinstance(item, dict) and "Weekday" in item:
            days = max(days, 8)
    return days


@dataclass(frozen=True)
class AgentStatus:
    label: str
    schedule: str
    loaded: bool
    last_exit: str
    out_tail: str
    out_at: datetime | None
    err_tail: str
    err_at: datetime | None
    stale_after: int = STALE_AFTER_DAYS
    running: bool = False      # launchctl 列出了 PID：常驻服务正在跑

    @property
    def outcome(self) -> str:
        """最近一次可辨认的结局。**只认带时间证据的那一条。**

        备料链（`zucai-prep`）不发 `NUTMEG_OK` 标记，只打摘要行——此时退回
        launchd 记录的退出码，并如实标成「无标记」而不是假装成功。
        常驻服务（KeepAlive）有 PID 就是「运行中」：launchd 记的 last_exit 是上一个
        实例的退出码（重启一次就是 143），不代表现在。
        """
        if self.running:
            return "运行中"
        candidates = [
            (self.out_at, self.out_tail),
            (self.err_at, self.err_tail),
        ]
        dated = [(at, text) for at, text in candidates if at is not None and text]
        if not dated:
            return "无时间证据"
        _at, text = max(dated, key=lambda pair: pair[0])
        if FAILED_MARK in text:
            return "失败"
        if OK_MARK in text:
            return "成功"
        if self.last_exit == "0":
            return "无标记"
        if self.last_exit not in ("", "0"):
            return "失败"
        return "未知"

    @property
    def latest_tail(self) -> str:
        """最新一份带时间证据的日志的尾行；都没有时间证据才退回 err/out。

        2026-10-06：out 写着今天的「探测失败」，err 还停在昨天的 traceback，
        旧版一律先取 err，把昨天的原因配给了今天的失败。
        """
        dated = [(at, text) for at, text in ((self.out_at, self.out_tail),
                                             (self.err_at, self.err_tail))
                 if at is not None and text]
        if dated:
            return max(dated, key=lambda pair: pair[0])[1]
        return self.err_tail or self.out_tail

    @property
    def last_at(self) -> datetime | None:
        stamps = [at for at in (self.out_at, self.err_at) if at is not None]
        return max(stamps) if stamps else None

    def stale_days(self, today: date) -> int | None:
        if self.last_at is None:
            return None
        return (today - self.last_at.date()).days


@dataclass(frozen=True)
class CronStatus:
    name: str
    enabled: bool
    schedule: str
    last_status: str
    consecutive_errors: int
    last_error: str

    @property
    def alarming(self) -> bool:
        return self.enabled and (
            self.consecutive_errors > 0 or self.last_status == "error"
        )


@dataclass(frozen=True)
class PendingItem:
    kind: str
    subject: str
    detail: str


def _tail_marker(text: str) -> str:
    """取日志里最后一条 NUTMEG_OK / NUTMEG_FAILED 行；没有就取最后一行非空。"""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    for line in reversed(lines):
        if line.startswith(OK_MARK) or line.startswith(FAILED_MARK):
            return line
    return lines[-1] if lines else ""


def agent_status(
    label: str,
    schedule: str,
    *,
    loaded: bool,
    last_exit: str,
    out_text: str = "",
    out_at: datetime | None = None,
    err_text: str = "",
    err_at: datetime | None = None,
    stale_after: int = STALE_AFTER_DAYS,
    running: bool = False,
) -> AgentStatus:
    return AgentStatus(
        label=label,
        schedule=schedule,
        loaded=loaded,
        last_exit=last_exit,
        out_tail=_tail_marker(out_text),
        out_at=out_at,
        err_tail=_tail_marker(err_text),
        err_at=err_at,
        stale_after=stale_after,
        running=running,
    )


def launchctl_running(text: str) -> set[str]:
    """`launchctl list` 文本 → 此刻有 PID 的 com.nutmeg.* 标签（常驻服务用）。"""
    out: set[str] = set()
    for line in (text or "").splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[2].startswith("com.nutmeg.") and parts[0].strip().isdigit():
            out.add(parts[2].strip())
    return out


def parse_launchctl(text: str) -> dict[str, str]:
    """`launchctl list` 文本 → {label: last_exit}（只留 com.nutmeg.*）。

    ops-status、当日页（`day_ops`）共用的唯一解析（2026-10-08 B8，此前两份）。"""
    out: dict[str, str] = {}
    for line in (text or "").splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[2].startswith("com.nutmeg."):
            out[parts[2].strip()] = parts[1].strip()
    return out


def launchctl_list() -> str:
    """跑一次 `launchctl list`；拿不到（非 macOS / 超时）→ 空串，各页面照常显示「未加载」。"""
    import subprocess

    try:
        return subprocess.run(["launchctl", "list"], capture_output=True, text=True,
                              timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def iter_plists(plists_dir: Path):
    """`com.nutmeg.*.plist` 按文件名排序 → (路径, 内容 dict 或 None, 解析错误或 None)。

    ops-status（已安装的 ~/Library/LaunchAgents）、当日页与 `/runs`（仓里的 ops/launchd）共用。"""
    import plistlib

    for path in sorted(Path(plists_dir).glob("com.nutmeg.*.plist")):
        try:
            yield path, plistlib.loads(path.read_bytes()), None
        except Exception as exc:  # noqa: BLE001 —— 坏 plist 由调用方决定怎么露面
            yield path, None, exc


def uninstalled_definitions(
    repo_dir: Path, installed_dir: Path, *, loaded: set[str] | dict[str, str],
) -> list[tuple[str, bool]]:
    """仓里 `ops/launchd` 有、已安装目录里没有的作业 → [(label, 此刻是否已装载)]。

    状态页只遍历已安装目录：从仓库路径直接 `launchctl load` 的作业（重启后不会自己回来）
    和压根没装的定义，在页面上都是静默缺一行（2026-11-13：zucai.lineups / decision.lanip）。"""
    installed = {p.stem for p in Path(installed_dir).glob("com.nutmeg.*.plist")}
    return [(p.stem, p.stem in loaded)
            for p in sorted(Path(repo_dir).glob("com.nutmeg.*.plist")) if p.stem not in installed]


def describe_schedule(doc: dict, *, minute_word: str = "分") -> str:
    """plist 的排程一格：日历排程走 `describe_calendar`，`StartInterval`（秒）写成「每 N 分」。

    ops-status 历来写「每 N 分钟」，当日页写「每 N 分」——各自传 `minute_word`，显示不变。"""
    calendar = doc.get("StartCalendarInterval")
    interval = doc.get("StartInterval")
    if not calendar and isinstance(interval, int) and not isinstance(interval, bool) and interval:
        return f"每 {interval // 60} {minute_word}"
    if not calendar and doc.get("KeepAlive"):
        return "常驻"          # decision.web（2026-10-13）：没有排程，launchd 保活
    return describe_calendar(calendar)


def _minutes(entry: dict) -> int | None:
    hour, minute = entry.get("Hour"), entry.get("Minute", 0)
    if hour is None:
        return None
    return int(hour) * 60 + int(minute)


def describe_calendar(interval: object) -> str:
    """StartCalendarInterval → 人读的时刻。

    等间隔的长数组压成「每 N 分钟 起-止」——f2 观察仪一天 96 个时刻，
    逐条打印会把状态页冲垮（首版实测就是这样）。
    """
    if isinstance(interval, str):
        return interval
    if isinstance(interval, list):
        if len(interval) <= 3:
            return "、".join(describe_calendar(item) for item in interval)
        stamps = sorted(
            m for m in (_minutes(i) for i in interval if isinstance(i, dict))
            if m is not None
        )
        gaps = {b - a for a, b in zip(stamps, stamps[1:], strict=False)}
        span = f"{stamps[0] // 60:02d}:{stamps[0] % 60:02d}-" \
               f"{stamps[-1] // 60:02d}:{stamps[-1] % 60:02d}" if stamps else ""
        if len(gaps) == 1:
            return f"每 {gaps.pop()} 分 {span}"
        return f"{len(interval)} 个时刻 {span}"
    if not isinstance(interval, dict):
        return "未声明"
    hour = interval.get("Hour")
    minute = interval.get("Minute", 0)
    if hour is None:
        return f"每小时 {int(minute):02d} 分"
    clock = f"{int(hour):02d}:{int(minute):02d}"
    if "Day" in interval:
        return f"每月 {int(interval['Day'])} 日 {clock}"
    if "Weekday" in interval:
        return f"每周{WEEKDAY_ZH.get(int(interval['Weekday']), interval['Weekday'])} {clock}"
    return clock


def format_status(
    agents: list[AgentStatus],
    jobs: list[CronStatus],
    pending: list[PendingItem],
    *,
    today: date,
    segments: dict[str, list[str]] | None = None,
    uninstalled: list[tuple[str, bool]] | None = None,
) -> str:
    """`segments`：{作业名: [当天失败的段…]}，来自 `ops_run.failed_segments`——
    经 `ops-run` 包装的作业，哪一段、几点、什么退出码、尾行，都印在该行下面。"""
    segments = segments or {}
    lines = [f"# Nutmeg 今日状态（{today.isoformat()}）", "", "## launchd 定时任务"]
    if not agents:
        lines.append("  （没有已安装的 com.nutmeg.* agent）")
    for agent in agents:
        stale = agent.stale_days(today)
        when = (
            agent.last_at.strftime("%m-%d %H:%M")
            if agent.last_at
            else "无时间证据"
        )
        marks = []
        if not agent.loaded:
            marks.append("未加载")
        if agent.outcome == "失败":
            marks.append("⚠️最近一次失败")
        if stale is not None and stale > agent.stale_after:
            marks.append(f"⚠️久未更新（{stale} 天）")
        lines.append(
            f"  {agent.label:34}{agent.schedule:14}"
            f"{agent.outcome:6}@{when:12}exit={agent.last_exit or '-':4}"
            + ("  " + "／".join(marks) if marks else "")
        )
        if agent.outcome == "失败":
            tail = agent.latest_tail
            lines.append(f"      {tail[:150]}")
        for text in segments.get(agent.label.removeprefix("com.nutmeg."), []):
            lines.append(f"      ✗ {text}")
    if uninstalled:
        lines += ["", "## 仓里有定义、未安装（~/Library/LaunchAgents 里没有）"]
        for label, is_loaded in uninstalled:
            state = ("已装载（从仓库路径）：重启后不会自己回来" if is_loaded
                     else "未装载：现在不会跑")
            lines.append(f"  {label:34}{state}")
    lines += ["", "## OpenClaw 定时任务"]
    if not jobs:
        lines.append("  （没有 Nutmeg 相关 cron job）")
    for job in jobs:
        state = "启用" if job.enabled else "停用"
        mark = "  ⚠️" if job.alarming else ""
        lines.append(
            f"  {job.name:28}{state:6}{job.schedule:16}"
            f"{job.last_status or '-':8}连败={job.consecutive_errors}{mark}"
        )
        if job.alarming and job.last_error:
            lines.append(f"      {job.last_error[:150]}")
    lines += ["", "## 待办（不会自己消失的）"]
    if not pending:
        lines.append("  （无）")
    for item in pending:
        lines.append(f"  [{item.kind}] {item.subject} — {item.detail}")
    lines += [
        "",
        "> 每条结局都与它的**时间证据**并排打印。经 `ops-run` 包装的作业，NUTMEG_OK/FAILED 行",
        "> 自带时间戳且每段单独记账（logs/runs.jsonl）；未包装的作业只看日志尾行，会把几天前的",
        "> 失败读成今天的（2026-09-17 我就这么读错过）。",
    ]
    return "\n".join(lines)
