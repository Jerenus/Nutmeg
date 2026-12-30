"""判断唯一事实 P0（2026-10-01）：`nutmeg judgment project` 从内核投影一块板的 Read 并比对。"""
from __future__ import annotations

from pathlib import Path

import nutmeg.interfaces.cli as _cli

judgment_app = _cli.typer.Typer(help="判断唯一事实：内核 revision → Read 投影与比对")
_cli.app.add_typer(judgment_app, name="judgment")

_DAY = _cli.typer.Option(None, "--day", help="竞彩板面日 YYYY-MM-DD")
_ISSUE = _cli.typer.Option(None, "--issue", help="足彩期号 如 26135")
_DATA_DIR = _cli.typer.Option(Path(".nutmeg-data"), "--data-dir")
_WRITE = _cli.typer.Option(True, "--write/--no-write",
                           help="落 judgment-projection.json（内核投影 vs 文件比对）")


@judgment_app.command("project")
def judgment_project(
    day: str | None = _DAY,
    issue: str | None = _ISSUE,
    data_dir: Path = _DATA_DIR,
    write: bool = _WRITE,
) -> None:
    """从内核投影一块板的 Read（每序列最高 revision），与 reads.json 逐场比对。"""
    from nutmeg.decision.judgment_projection import run_projection

    try:
        out = run_projection(data_dir, day=day, issue=issue, write=write)
    except ValueError as exc:
        _cli.typer.echo(f"judgment error: {exc}")
        raise _cli.typer.Exit(code=2) from exc
    result = out["result"]
    _cli.typer.echo(f"{out['board_key']}：{out['line']}")
    for row in result["mismatch"]:
        _cli.typer.echo(f"   分歧 {row['code']}：内核 belief {row['kernel']['belief']}"
                        f" ／ 文件 belief {row['file']['belief']}")
    for row in result["same_judgment_new_version"]:
        _cli.typer.echo(f"   同判断新版本 {row['code']}：内核 {row['kernel']}"
                        f" ／ 文件 {row['file']}")
    if result["only_in_file"]:
        _cli.typer.echo(f"   仅文件（未交本体或已开球）：{len(result['only_in_file'])} 场")
    if result["only_in_kernel"]:
        _cli.typer.echo(f"   仅内核（文件已删或重建）：{len(result['only_in_kernel'])} 场")
    if out["report"]:
        _cli.typer.echo(f"→ {out['report']}")


_BRIEF_WRITE = _cli.typer.Option(False, "--write", help="同时写 judgment-brief.md 到板面目录")


@judgment_app.command("brief")
def judgment_brief(
    day: str | None = _DAY,
    issue: str | None = _ISSUE,
    data_dir: Path = _DATA_DIR,
    write: bool = _BRIEF_WRITE,
    cap: int | None = _cli.typer.Option(
        None, "--cap", help="足彩初稿注金帽（元）；不给按期号取（26190 起 512）"),
) -> None:
    """初判与解读（2026-10-01 定位）：每场一行，市场/判断/表态/种类/大热/旗。竞彩不出票；
    足彩附机器初稿（Jun：传统足彩的初稿不能省略），`--write` 同时落 draft 文件。"""
    from nutmeg.decision.judgment_brief import jczq_brief, render_jczq, render_zucai, zucai_brief

    if bool(day) == bool(issue):
        _cli.typer.echo("judgment error: --day 与 --issue 二选一")
        raise _cli.typer.Exit(code=2)
    if day:
        from nutmeg.decision.match_shape_chart import day_lines

        text = render_jczq(jczq_brief(data_dir, day), day_lines(data_dir, day))
        target = Path(data_dir) / "jczq" / "daily" / day / "judgment-brief.md"
    else:
        text = render_zucai(zucai_brief(data_dir, str(issue))) + "\n" + _draft_text(
            data_dir, str(issue), cap, write)
        target = Path(data_dir) / "zucai" / f"{issue}-judgment-brief.md"
    _cli.typer.echo(text)
    if write:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        _cli.typer.echo(f"→ {target}")


_CAP = _cli.typer.Option(
    None, "--cap", help="初稿注金帽（元）；不给按期号取（26190 起 512，以前 800）；"
    "刹车档 ¥400，帽更低就取帽")


@judgment_app.command("tier-edges")
def tier_edges(issue: str = _cli.typer.Option(..., "--issue"),
               data_dir: Path = _DATA_DIR) -> None:
    """边线场：系统 P 离档位线 ≤2pp，或换成偏差修正去水会换档的场。只展示，分析包 §0 抄。"""
    import json

    from nutmeg.decision.tier_edge import edge_lines

    path = Path(data_dir) / "zucai" / f"{issue}-legs-base.json"
    if not path.exists():
        _cli.typer.echo(f"{issue}：没有 legs-base，先跑 research refresh")
        raise _cli.typer.Exit(1)
    lines = edge_lines(json.loads(path.read_text(encoding="utf-8")).get("legs") or {})
    _cli.typer.echo(f"边线场 {issue}：{len(lines)} 场（比例去水有 2–4pp 误差带，只展示）")
    for line in lines:
        _cli.typer.echo("  " + line)


_PACKET_DRAFT = _cli.typer.Option(
    None, "--draft", help="起草员草稿目录（zucai/drafts/<期>/<run>）：起草产物只在这里找")


@judgment_app.command("packet-check")
def packet_check(issue: str = _cli.typer.Option(..., "--issue"),
                 draft: Path | None = _PACKET_DRAFT,
                 data_dir: Path = _DATA_DIR) -> None:
    """只读检查 A 三屏核心交付缺项；不替代判断或审票。`--draft` 查起草员草稿（S5.1）。"""
    from nutmeg.decision.packet_doc import check_delivery

    out = check_delivery(data_dir, issue, overlay=draft)
    _cli.typer.echo(f"{issue}：{'核心结构齐全' if out['ready'] else '未齐全'}"
                    + (f"（草稿 {draft}）" if draft else ""))
    _cli.typer.echo(out["scope"])
    for error in out["errors"]:
        _cli.typer.echo(f"- {error}")
    if draft is None:
        _s1_warning(data_dir, issue)
    _adv_face_warning(data_dir, issue, draft)
    _collapse_teams_warning(data_dir, issue, draft)
    _win_path_warning(data_dir, issue, draft)
    _story_against_warning(data_dir, issue, draft)
    _fav_miss_warning(data_dir, issue, draft)
    _fav_combos_warning(data_dir, issue, draft)
    _double_basis_warning(data_dir, issue, draft)
    _zero_cut_line(data_dir, issue, draft)
    if draft is None:
        _upset_tier_line(data_dir, issue)
    _jun_intent_warning(data_dir, issue, draft)
    _two_paths_warning(data_dir, issue, draft)
    _recommended_warning(data_dir, issue, draft)
    _two_faces_warning(data_dir, issue, draft)
    _shape_basis_warning(data_dir, issue, draft)
    _final_reconcile_warning(data_dir, issue, draft)
    _crosscheck_warning(data_dir, issue, draft)
    if not out["ready"]:
        raise _cli.typer.Exit(code=1)


def _adv_face_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """26189 起反方条目要带 `adv_face`（反方原件结论行；前瞻实验 F25b 计数用，Jun 2026-12-21）：
    缺的、写得不合格式的，和反方、第二读其余会被 F25b 记缺的各报一行。
    只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import dissent_b
    from nutmeg.decision.files import read_json
    from nutmeg.decision.packet_doc import load_packet

    try:
        base = read_json(Path(data_dir) / "zucai" / f"{issue}-legs-base.json", {}) or {}
        lines = dissent_b.check_lines(load_packet(Path(data_dir), issue, overlay=draft), issue,
                                      legs=base.get("legs") or {})
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 反方结论（adv_face）没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _collapse_teams_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """26189 起终审 t4 每行要带 `collapse_teams`（被说崩塌的队：队名、主客、判读；
    前瞻实验 F26 计数用，Jun 2026-12-21「加」）：缺的、写得不合格式的各报一行。
    只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import collapse_team
    from nutmeg.decision.files import read_json
    from nutmeg.decision.packet_doc import load_packet

    try:
        teams = collapse_team.fixtures(
            read_json(Path(data_dir) / "zucai" / f"{issue}-issue.json", {}))
        lines = collapse_team.check_lines(load_packet(Path(data_dir), issue, overlay=draft), issue,
                                          teams=teams)
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 被说崩塌的队（collapse_teams）没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _win_path_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """26191 起终审 t1 每行的 `win_path` 只许写 有 / 薄 / 无（前瞻实验 F31 计数用，
    Jun 2026-12-29）：没写或写了别的各报一行。只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import win_path
    from nutmeg.decision.packet_doc import load_packet

    try:
        lines = win_path.check_lines(load_packet(Path(data_dir), issue, overlay=draft), issue)
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 弱方赢球路径（win_path）没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _story_against_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """27001 起终审 t4 每行要写 `story_against`（故事看衰哪一方：主 / 客 / 缺；前瞻实验 F37 计数用，
    Jun 2026-12-30）：缺的、写坏的报一行。只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import story_price
    from nutmeg.decision.packet_doc import load_packet

    try:
        lines = story_price.check_lines(load_packet(Path(data_dir), issue, overlay=draft), issue)
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 故事看衰哪一方（story_against）没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _fav_miss_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """27001 起终审 t1 里热门 40%–60% 的场要写热门不胜三档与依据、`final.fav_miss_at` 要写时刻
    （前瞻实验 F38 计数用，Jun 2026-12-31）：缺的报一行。只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import fav_miss
    from nutmeg.decision.files import read_json
    from nutmeg.decision.packet_doc import load_packet

    try:
        legs = read_json(Path(data_dir) / "zucai" / f"{issue}-legs-base.json", {}) or {}
        lines = fav_miss.check_lines(load_packet(Path(data_dir), issue, overlay=draft),
                                     legs.get("legs") or {}, issue)
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 热门不胜三档（fav_miss）没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _fav_combos_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """26189 起热门 ≥45% 的场都要有正平 / 正反 / 平反三格强弱（终审 `fav_combos`，C/D 档写在
    t3.combos 也算；Jun 2026-12-21「所有 ≥45% 的场都写」）：缺的、写得不合格式的各报一行。
    只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision.files import read_json
    from nutmeg.decision.packet_banker import combos_check_lines
    from nutmeg.decision.packet_doc import load_packet

    try:
        base = read_json(Path(data_dir) / "zucai" / f"{issue}-legs-base.json", {}) or {}
        packet = load_packet(Path(data_dir), issue, overlay=draft)
        lines = combos_check_lines(packet, base.get("legs") or {}, issue)
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 三格强弱（fav_combos）没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _double_basis_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """26189 起终审对票面每条双选写排掉的面依据与第二面活不活
    （`final.doubles` / `final.cut_order`），「没有具体依据」的格进人裁清单、不许代裁
    （Jun 2026-12-22）：缺的、写得不合格式的各报一行。
    只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import double_basis
    from nutmeg.decision.packet_doc import load_packet

    try:
        lines = double_basis.check_lines(load_packet(Path(data_dir), issue, overlay=draft), issue)
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 双选排面依据（final.doubles）没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _zero_cut_line(data_dir: Path, issue: str, draft: Path | None) -> None:
    """26190 起一行：机器得出的「五条全不成立的帽逼单」和页面、旁车手写的标记对不对得上
    （Jun 2026-12-28「页面上标出来」）。只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import double_basis
    from nutmeg.decision.packet_doc import load_packet

    path = Path(draft or Path(data_dir) / "zucai") / f"{issue}-packet.html"
    try:
        page = path.read_text(encoding="utf-8") if path.exists() else None
        line = double_basis.zero_check(load_packet(Path(data_dir), issue, overlay=draft), issue,
                                       page)
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        line = f"⚠ 五条全不成立的帽逼单没查出来：{exc!r}"[:300]
    if line:
        _cli.typer.echo(line)


def _upset_tier_line(data_dir: Path, issue: str) -> None:
    """26191 起一行：翻车面三档（试行，Jun 2026-12-29）的档位在旁车里缺没缺、和页面一不一致；
    `final` 里提到三档的另报一行。只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import upset_tier
    from nutmeg.decision.files import read_json

    zdir = Path(data_dir) / "zucai"
    path = zdir / f"{issue}-packet.html"
    try:
        page = path.read_text(encoding="utf-8") if path.exists() else None
        lines = upset_tier.check(read_json(zdir / f"{issue}-packet.json", None), issue, page)
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        lines = [f"⚠ 翻车面三档没查出来：{exc!r}"[:300]]
    for line in lines:
        _cli.typer.echo(line)


def _jun_intent_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """旁车写了 `jun_intent`（Jun 亲定的票，Jun 2026-12-30）才查：缺时刻、状态，票面
    写坏，注数、金额和票面对不上，各报一行；没写不提。只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import jun_intent
    from nutmeg.decision.files import read_json

    try:
        path = Path(draft or Path(data_dir) / "zucai") / f"{issue}-packet.json"
        lines = jun_intent.check_lines(read_json(path, None))
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 亲定票（jun_intent）没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _two_paths_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """26191 起旁车要有 `two_paths`（按价对照形与交叉格，Jun 2026-12-30）：缺、张数或帽和主形
    不一致、主形或价改过没重算，各报一行。只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import two_paths
    from nutmeg.decision.files import read_json
    from nutmeg.decision.packet_doc import load_packet

    try:
        zdir = Path(data_dir) / "zucai"
        side = read_json(Path(draft or zdir) / f"{issue}-packet.json", {}) or {}
        base = read_json(zdir / f"{issue}-legs-base.json", {}) or {}
        lines = two_paths.check_lines(load_packet(Path(data_dir), issue, overlay=draft),
                                      side.get(two_paths.FIELD), issue,
                                      price_built_at=base.get("built_at"))
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 两条路并排（two_paths）没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _recommended_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """27001 起旁车要有推荐位两种票（Jun 2026-12-31）：任九高命中形、胜负彩大奖形各查一项——
    缺、价过期、超配额、两张有重复、估计奖金不到 ¥10 万。只报不拦，不改退出码。"""
    from nutmeg.decision import recommended
    from nutmeg.decision.files import read_json
    from nutmeg.gym.prizes import load_prizes

    if not recommended.required(issue):
        return
    try:
        zdir = Path(data_dir) / "zucai"
        side = read_json(Path(draft or zdir) / f"{issue}-packet.json", {}) or {}
        lines = recommended.check_lines(side.get(recommended.FIELD), issue,
                                        read_json(zdir / f"{issue}-legs-base.json", {}) or {},
                                        load_prizes(zdir))
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 推荐位（recommended）没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _two_faces_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """27001 起人裁清单每条写 Jun 开口前的系统倾向，落到一场的写全两面（「系统对 Jun」同格配对账，
    2026-12-30）：缺的各报一行。只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import system_final
    from nutmeg.decision.packet_doc import load_packet

    try:
        lines = system_final.check_lines(load_packet(Path(data_dir), issue, overlay=draft), issue)
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 人裁清单的两面与系统倾向没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _shape_basis_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """26189 起终审仍把「比赛形状」象限写成依据的格（`final.shape_basis`）：象限只作参考，
    应当是 []，登记了的、提到却没登记的都报（Jun 2026-12-22 晚「四象限就作为参考吧」）。
    只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import match_shape
    from nutmeg.decision.packet_doc import load_packet

    try:
        lines = match_shape.check_lines(load_packet(Path(data_dir), issue, overlay=draft), issue)
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 象限依据（final.shape_basis）没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _final_reconcile_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """26189 起终审定稿的对账（Jun 2026-12-24）：超过本期实际的帽、全对概率与票面对不上、
    票面与 T3 / 裁决不同又没有收成单的行，各报一行。只报不拦，不改 packet-check 的退出码。"""
    from nutmeg.decision import final_reconcile
    from nutmeg.decision.files import read_json
    from nutmeg.decision.packet_doc import load_packet

    try:
        base = read_json(Path(data_dir) / "zucai" / f"{issue}-legs-base.json", {}) or {}
        lines = final_reconcile.check_lines(
            load_packet(Path(data_dir), issue, overlay=draft), issue,
            data_dir=data_dir, legs=base.get("legs") or {})
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 终审定稿对账没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


def _crosscheck_warning(data_dir: Path, issue: str, draft: Path | None) -> None:
    """26190 起对两样（Jun 2026-12-24）：研究文件、旁车各行、正文卡标题的队名是不是这一场；
    旁车与 legs-base 两份价的热门是否不同、同一面是否差 ≥5 个百分点。只报不拦，不改退出码。"""
    from nutmeg.decision import packet_crosscheck
    from nutmeg.decision.files import read_json
    from nutmeg.decision.packet_doc import load_packet

    try:
        base = read_json(Path(data_dir) / "zucai" / f"{issue}-legs-base.json", {}) or {}
        lines = packet_crosscheck.check_lines(
            Path(data_dir), load_packet(Path(data_dir), issue, overlay=draft), issue,
            base.get("legs") or {})
    except Exception as exc:  # noqa: BLE001 — 只报不拦
        _cli.typer.echo(f"⚠ 队名与两份价没查出来：{exc!r}"[:300])
        return
    for line in lines:
        _cli.typer.echo(f"⚠ {line}（只报不拦）")


@judgment_app.command("final-scan")
def final_scan(issue: str = _cli.typer.Option(..., "--issue"),
               as_json: bool = _cli.typer.Option(False, "--json",
                                                 help="输出终审骨架 JSON（只含机械读数）"),
               data_dir: Path = _DATA_DIR) -> None:
    """终审的机械底稿（2026-12-19）：逐场档、条件、Jun 读法默认、机器许可、对手能抓（机械）、
    翻车面原→规则、§1d 差、初稿 D0 留丢，加机械冲突清单与票面金额核算。只读，不写旁车。"""
    import json

    from nutmeg.decision import draft_d0, final_reconcile, match_shape
    from nutmeg.decision import final_review as fr
    from nutmeg.decision.files import read_json
    from nutmeg.decision.packet_doc import load_packet

    zdir = Path(data_dir) / "zucai"
    packet = load_packet(Path(data_dir), issue)
    legs = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
    # 初稿 D0 读只写一次的 `<期>-draft-d0.json`（没有退回 draft.json）；滚动最新版与它不同时两版都给
    kept = draft_d0.d0_kept(zdir, issue)
    two = draft_d0.versions(zdir, issue)
    latest = draft_d0.latest_kept(zdir, issue) if two else {}
    final = packet.get("final") if isinstance(packet.get("final"), dict) else None
    # 两队象限（26189 起，只展示）；以前的期是空的
    shapes = match_shape.for_issue(
        data_dir, issue, read_json(zdir / f"{issue}-issue.json", {}) or {}, final)
    rows = []
    for r in packet["rows"]:
        no, leg = r["no"], legs.get(r["no"])
        rule = fr.flip_rule(r, leg, fr._by_no((final or {}).get("t1")).get(no))
        d1 = r.get("d1") if isinstance(r.get("d1"), dict) else {}
        rows.append({"no": no, "tier": r.get("tier"), "default": r.get("default"),
                     "passed": fr.passed(r), "jun_default": fr.jun_default(r),
                     "machine_single": fr.machine_single(r, leg),
                     "licence": (r.get("licence") or {}).get("label"),
                     "catch_mech": fr.catch_mech(r, leg)["catch"], "fav": rule["fav"],
                     "catch_criteria": fr.catch_criteria(r, leg),
                     "flip_orig": rule["orig"], "flip_rule": rule["rule"],
                     "d1_diff": d1.get("diff"), "d0_kept": kept.get(int(no)),
                     **({"latest_kept": latest.get(int(no))} if two else {}),
                     **({"shape": shapes["rows"].get(str(no))} if shapes else {}),
                     "draw_read": (r.get("draw_read") or {}).get("tier")
                     if isinstance(r.get("draw_read"), dict) else None})
    conflicts = fr.mechanical_conflicts(final, packet, legs, d0_kept=kept,
                                        latest_kept=latest or None)
    if as_json:
        doc = {"issue": issue, "rows": rows, "mechanical_conflicts": conflicts}
        if two:
            doc["draft_versions"] = {"d0_hash": two["d0_hash"], "latest_hash": two["latest_hash"],
                                     "diff": two["diff"], "text": draft_d0.diff_text(two)}
        _cli.typer.echo(json.dumps(doc, ensure_ascii=False, indent=1))
        return
    _cli.typer.echo(f"终审机械底稿 {issue}（只读；判断由终审模型写进旁车 final）")
    if two:
        d0_file = draft_d0.d0_path(zdir, issue).name
        _cli.typer.echo(f"初稿两版不同：D0 {two['d0_hash']}（{d0_file}）、最新版 "
                        f"{two['latest_hash']}（{issue}-draft.json）；{draft_d0.diff_text(two)}")

    def _kept_cn(v: bool | None) -> str:
        return "留" if v else "丢" if v is False else "缺"

    for x in rows:
        k = x["passed"] if x["passed"] is not None else "?"
        d0 = _kept_cn(x["d0_kept"])
        if two:
            d0 += f"·最新 {_kept_cn(x.get('latest_kept'))}"
        single = "可单" if x["machine_single"] else "不可单"
        _cli.typer.echo(
            f"  场{x['no']:>2} {x['tier'] or '?'} 默认 {x['default'] or '缺'} 条件 {k}/5 "
            f"Jun读法 {x['jun_default'] or '-'} 机器 {single} 对手能抓(机械) {x['catch_mech']} "
            f"翻车面 {x['flip_orig'] or '缺'}→{x['flip_rule'] or '缺'} "
            f"§1d差 {x['d1_diff']} D0 {d0}")
        _cli.typer.echo("        能不能抓·逐条：" + " · ".join(
            f"{c['name']} {c['read']}" for c in x["catch_criteria"]))
        if shapes:
            _cli.typer.echo(f"        象限：{match_shape.line(x['shape'])}"
                            f"（{match_shape.REFERENCE}）")
    for i, pair in enumerate(shapes.get("jqc") or [], 1):
        _cli.typer.echo(f"  进球彩第 {i} 场 象限（只列，只作参考）：{match_shape.line(pair)}")
    _cli.typer.echo(f"机械冲突 {len(conflicts)} 条"
                    "（每条要在 final.conflicts 里写两种读法与倾向）：")
    for c in conflicts:
        _cli.typer.echo(f"  {c['key']}：{c['text']}")
    if final:
        sfc = fr.sfc_cost((final.get("sfc") or {}).get("faces"))
        _cli.typer.echo(f"胜负彩定稿：{sfc or '面写坏/缺'}（帽 ¥{fr.SFC_CAP_YUAN}）")
        for i, t in enumerate((final.get("renjiu") or {}).get("tickets") or [], 1):
            cost = fr.renjiu_cost((t or {}).get("faces"))
            _cli.typer.echo(f"任九第 {i} 张：{cost or '面写坏/缺'}")
        _cli.typer.echo(f"任九合计帽 ¥{fr.RENJIU_CAP_YUAN}；进球彩只出分析、不出票")
        if final_reconcile.required(issue):
            cap = final_reconcile.caps(data_dir, issue)
            _cli.typer.echo(f"本期实际的帽：{final_reconcile.caps_text(cap)}")
            for line in final_reconcile.cap_lines(final, cap):
                _cli.typer.echo(f"⚠ {line}（只报不拦）")


@judgment_app.command("final-retro")
def final_retro_cmd(issue: str = _cli.typer.Option(..., "--issue"),
                    data_dir: Path = _DATA_DIR) -> None:
    """复盘 §5「终审逐步」表（2026-12-19，26187 起）：T1 直接单与翻车面、T2 两种读法、
    T3 终审 / 本地模型 / 价格法、T4 叙事判读、T5 倾向与裁决、T6/T7 定稿票对初稿 D0 与字典主形。
    只读；官方开奖后跑，原样贴进 §5。"""
    from nutmeg.decision import final_retro

    for line in final_retro.steps(Path(data_dir) / "zucai", issue):
        _cli.typer.echo(line)


_D0_FROM_FILE = _cli.typer.Option(
    None, "--from-file", help="从一份存档的 <期>-draft.json 回填（同目录的 .md 一并抄）")
_D0_FROM_WB = _cli.typer.Option(False, "--from-workbench",
                                help="从工作台的机器初稿事件回填（只有候选）")
_D0_HASH = _cli.typer.Option(None, "--hash", help="工作台回填取哪一版；不给就列出各版、不写")
_D0_WRITE = _cli.typer.Option(False, "--write", help="真写；不给只报会写什么")


@judgment_app.command("draft-d0")
def draft_d0_cmd(issue: str = _cli.typer.Option(..., "--issue"),
                 from_file: Path | None = _D0_FROM_FILE,
                 from_workbench: bool = _D0_FROM_WB,
                 digest: str | None = _D0_HASH,
                 write: bool = _D0_WRITE,
                 data_dir: Path = _DATA_DIR) -> None:
    """初稿 D0（2026-12-19）：看本期 D0 与滚动最新版；或给没有 D0 文件的期回填一份（只写一次，
    D0 文件已在就不动）。默认只读。"""
    import json

    from nutmeg.decision import draft_d0

    zdir = Path(data_dir) / "zucai"
    echo = _cli.typer.echo
    if from_file is None and not from_workbench:
        d0 = draft_d0.d0_doc(zdir, issue)
        name = draft_d0.d0_path(zdir, issue).name
        echo(f"{issue} 初稿 D0：" + (f"{d0.get('hash')}（{name}，落盘 {d0.get('built_at')}）"
                                    if d0 else "没有 D0 文件（读者退回 draft.json）"))
        latest = draft_d0.latest_doc(zdir, issue)
        echo(f"滚动最新版：{latest.get('hash') or '缺'}（落盘 {latest.get('built_at') or '缺'}）")
        two = draft_d0.versions(zdir, issue)
        if two:
            echo(f"两版任九初稿不同：{draft_d0.diff_text(two)}")
        return
    if from_file is not None:
        doc = json.loads(from_file.read_text(encoding="utf-8"))
        md = from_file.with_suffix(".md")
        out = draft_d0.backfill(zdir, issue, doc, source=str(from_file), write=write,
                                md_text=md.read_text(encoding="utf-8") if md.exists() else None)
    else:
        versions = draft_d0.workbench_versions(Path(data_dir), issue)
        pick = next((v for v in versions if v["hash"] == digest), None)
        if pick is None:
            echo(f"{issue} 工作台里的机器初稿各版（用 --hash 选一版）：")
            for v in versions:
                rj = draft_d0.initial({"candidates": v["candidates"]})
                nine = ",".join(sorted((rj or {}).get("faces") or {}, key=int))
                echo(f"  {v['hash']}  {v['at']}  任九初稿留 {nine or '缺'}")
            if digest:
                raise _cli.typer.Exit(1)
            return
        out = draft_d0.backfill(zdir, issue, draft_d0.doc_from_workbench(issue, pick),
                                source=f"工作台 draft@{digest}", write=write)
    echo(f"{issue} 初稿 D0 回填：{json.dumps(out, ensure_ascii=False)}")
    if out["status"] == "bad_source":
        raise _cli.typer.Exit(1)


def _s1_warning(data_dir: Path, issue: str) -> None:
    """系统一本期自检（2026-12-15）：缺的场醒目列出，分析包页首自动写明哪几场、为什么。
    系统一是影子：只警告，不改 packet-check 的退出码。"""
    from nutmeg.decision import s1_check

    try:
        rep = s1_check.check_issue(data_dir, issue)
    except Exception as exc:  # noqa: BLE001 — 影子环节，不挡验收
        _cli.typer.echo(f"⚠ 系统一自检没跑出来：{exc!r}"[:300])
        return
    if not rep["total"]:
        _cli.typer.echo(f"⚠ {rep['line']}")
        return
    mark = "⚠ " if rep["missing"] else ""
    line = rep["line"].replace("系统一本期", "系统一本期工作状态", 1)
    _cli.typer.echo(f"{mark}{line}（影子，不拦交付）")
    for line in s1_check.all_missing_line(rep):
        _cli.typer.echo(f"  {line}")
    for line in rep["missing"]:
        _cli.typer.echo(f"  ⚠ {line}")
    if rep["missing"]:
        _cli.typer.echo("  分析包页首已自动写明这几场与原因（`judgment packet-page` 重出即可）。")


def _draft_text(data_dir: Path, issue: str, cap: int | None, write: bool) -> str:
    from nutmeg.decision.zucai_draft import (
        build_draft,
        render_draft,
        with_crowd_section,
        write_crowd_section,
    )

    try:
        text = render_draft(build_draft(data_dir, issue, cap_yuan=cap, write=write))
    except (FileNotFoundError, ValueError) as exc:
        return f"# 足彩初稿 · {issue}：未出——{exc}\n"
    section = _crowd_section(data_dir, issue)
    if write:
        write_crowd_section(data_dir, issue, section)
    return with_crowd_section(text, section)


def _crowd_section(data_dir: Path, issue: str) -> str:
    """人群地图（2026-10-07）；人群层是初稿的旁支，出错只写一行不挡初稿。"""
    try:
        from nutmeg.interfaces.cli.crowd import crowd_map_text

        return crowd_map_text(data_dir, issue, Path("experiments/registry"))
    except Exception as exc:  # noqa: BLE001
        return f"## 人群地图\n\n（未出：{exc!r}）\n"


_PAGE_OUT = _cli.typer.Option(None, "--out", help="写到哪里；默认 zucai/<期>-packet.html")
_PAGE_HISTORY = _cli.typer.Option(
    None, "--history", help="合并读数的同档历史 JSON；默认 reports/tier-history/<期>.json")


@judgment_app.command("packet-page")
def packet_page_cmd(issue: str = _cli.typer.Option(..., "--issue"),
                    out: Path | None = _PAGE_OUT,
                    history: Path | None = _PAGE_HISTORY,
                    data_dir: Path = _DATA_DIR) -> None:
    """分析包的报告页：从正文、旁车与系统一类型卡生成一页 HTML。只排版，不算数、不改判断与票面。
    26191 起出正式页（不带 --out）且停售前，把翻车面三档写进旁车 `upset_tiers`（只加这一格）。"""
    from datetime import datetime

    from nutmeg.decision import upset_tier
    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.packet_page import load, render

    view = load(data_dir, issue, history=history)
    if not view["md"] and not view["packet"]["rows"]:
        _cli.typer.echo(f"{issue}：正文与旁车都没有，不出页")
        raise _cli.typer.Exit(code=1)
    path = out if out is not None else Path(data_dir) / "zucai" / f"{issue}-packet.html"
    if out is None and upset_tier.save(path.with_name(f"{issue}-packet.json"),
                                       view["upset_tiers"]):
        _cli.typer.echo(f"{issue}：翻车面三档（试行）已写进旁车 {upset_tier.FIELD}")
    path.write_text(render(view, now=datetime.now(BJ).strftime("%m-%d %H:%M")), encoding="utf-8")
    hist = view.get("history")
    window = f"{hist['first']}–{hist['last']}" if hist else "缺"
    _cli.typer.echo(f"{issue} 报告页 → {path}（决策表 {len(view['packet']['rows'])} 行，"
                    f"类型卡 {len(view['s1'])} 张，同档历史 {window}）")
    for error in view["packet"]["errors"]:
        _cli.typer.echo(f"- {error}")


_SFC_CAP = _cli.typer.Option(None, "--sfc-cap", min=2, help="胜负彩帽（元）；默认主形的金额")
_RJ_TICKETS = _cli.typer.Option(None, "--renjiu-tickets", min=0, help="任九张数；默认同主形")
_RJ_CAP = _cli.typer.Option(None, "--renjiu-cap", min=2, help="任九合计帽（元）；默认主形合计")
_RJ_SLIP_CAP = _cli.typer.Option(
    None, "--renjiu-slip-cap", min=2,
    help="任九单张帽（元）；默认主形最贵的一张，改了张数或合计时默认只受合计管")
_SEED = _cli.typer.Option(None, "--seed", help="搜索的随机种子；默认固定值")
_SHAPE_OUT = _cli.typer.Option(
    None, "--out", help="把加了 two_paths 的旁车写到这个文件，原旁车不动（停售后只能这样写）")


@judgment_app.command("price-shape")
def price_shape_cmd(issue: str = _cli.typer.Option(..., "--issue"),
                    sfc_cap: int | None = _SFC_CAP,
                    renjiu_tickets: int | None = _RJ_TICKETS,
                    renjiu_cap: int | None = _RJ_CAP,
                    renjiu_slip_cap: int | None = _RJ_SLIP_CAP,
                    seed: int | None = _SEED,
                    as_json: bool = _cli.typer.Option(False, "--json", help="打印结构化内容"),
                    write: bool = _cli.typer.Option(False, "--write", help="写进旁车 two_paths"),
                    out: Path | None = _SHAPE_OUT,
                    data_dir: Path = _DATA_DIR) -> None:
    """按价对照形（2026-12-30）：和主形同一预算、同一份价，全对概率最高的写法，加交叉格。
    只对照，不是推荐；不判断、不拦票。每次定稿按新价重跑一遍。"""
    import json
    from datetime import datetime

    from nutmeg.decision import two_paths
    from nutmeg.decision.bj_time import BJ, parse_bj
    from nutmeg.decision.files import read_json, write_text_atomic
    from nutmeg.decision.packet_doc import load_packet

    zdir, now = Path(data_dir) / "zucai", datetime.now(BJ)
    side = zdir / f"{issue}-packet.json"
    if write:
        issue_doc = read_json(zdir / f"{issue}-issue.json", {}) or {}
        deadline = parse_bj(issue_doc.get("sale_deadline"))
        if deadline is not None and now >= deadline:
            _cli.typer.echo(f"{issue} 已停售，旁车冻结，不写；要看样子用 --out 写到别的文件")
            raise _cli.typer.Exit(code=1)
    if out is not None and out.resolve() == side.resolve():
        _cli.typer.echo("--out 不能指向原旁车；要写进旁车用 --write")
        raise _cli.typer.Exit(code=1)
    try:
        doc = two_paths.build(
            load_packet(Path(data_dir), issue),
            read_json(zdir / f"{issue}-legs-base.json", {}) or {},
            sfc_cap=sfc_cap, renjiu_tickets=renjiu_tickets, renjiu_cap=renjiu_cap,
            renjiu_slip_cap=renjiu_slip_cap,
            seed=two_paths.SEED if seed is None else seed, at=now.isoformat(timespec="seconds"))
    except two_paths.TwoPathsError as exc:
        _cli.typer.echo(f"{issue}：按价对照形没算——{exc}")
        raise _cli.typer.Exit(code=1) from exc
    _cli.typer.echo(json.dumps(doc, ensure_ascii=False, indent=1) if as_json
                    else "\n".join(two_paths.lines(doc)))
    for path in ([side] if write else []) + ([out] if out is not None else []):
        # 重读一遍再写：算的这十几秒里别的会话可能改过旁车
        text = json.dumps({**read_json(side, {}), two_paths.FIELD: doc},
                          ensure_ascii=False, indent=2) + "\n"
        write_text_atomic(path, text)
        _cli.typer.echo(f"已写：{path.name} 的 {two_paths.FIELD}", err=as_json)


_MUST = _cli.typer.Option([], "--must", help="必须押热门的场号，可重复")
_MUST_NOT = _cli.typer.Option([], "--must-not", help="必须不押热门的场号，可重复")


@judgment_app.command("jackpot-ticket")
def jackpot_ticket_cmd(
    issue: str = _cli.typer.Option(..., "--issue"),
    sfc_tickets: int = _cli.typer.Option(2, "--sfc-tickets", min=1, max=2, help="大奖形几张"),
    sfc_total: int | None = _cli.typer.Option(
        None, "--sfc-total", min=2, help="大奖形合计帽（元）；默认 768，月池用完后 512"),
    sfc_slip: int = _cli.typer.Option(512, "--sfc-slip", min=2, help="大奖形单张帽（元）"),
    renjiu_cap: int = _cli.typer.Option(256, "--renjiu-cap", min=2, help="任九帽（元）"),
    write: bool = _cli.typer.Option(False, "--write", help="写进旁车 recommended；停售后不写"),
    must: list[str] = _MUST,
    must_not: list[str] = _MUST_NOT,
    swaps: bool = _cli.typer.Option(False, "--swaps",
                                    help="换格清单：每场必须押 / 必须不押各掉多少（几秒）"),
    judged: bool = _cli.typer.Option(False, "--judged",
                                     help="判断排序版：照终审的热门不胜三档重排（纸面）"),
    save: bool = _cli.typer.Option(False, "--save",
                                   help="停售前把两版存成 <期>-jackpot-watch.json，只写一次；"
                                        "价用 system-final 冻住的"),
    data_dir: Path = _DATA_DIR,
) -> None:
    """推荐位（27001 起）：胜负彩大奖形、任九高命中形，和按价形、主形不同的格。
    用 legs-base 里停售前的价；不登记。每次换价带 `--write` 重跑一遍。
    指定场次、换格清单、判断排序版、单选否决都只是并排看的：不改推荐位，也不写进旁车；
    约束只加在第一张上。`--save` 只存 <期>-jackpot-watch.json。"""
    if save:
        if write or must or must_not or swaps or judged:
            _cli.typer.echo("--save 单独用：存的是两版对照，不带临时指定的场，也不写旁车")
            raise _cli.typer.Exit(code=1)
        _jackpot_watch_save(data_dir, issue)
        return
    import json
    from datetime import datetime

    from nutmeg.decision import jackpot_ticket, recommended
    from nutmeg.decision.bj_time import BJ, parse_bj
    from nutmeg.decision.files import read_json, write_text_atomic
    from nutmeg.decision.two_paths import TwoPathsError
    from nutmeg.gym.prizes import load_prizes

    zdir = Path(data_dir) / "zucai"
    legs, issue_doc, packet = (read_json(zdir / f"{issue}-{name}.json", {}) or {}
                               for name in ("legs-base", "issue", "packet"))
    now = datetime.now(BJ)
    if write:
        deadline = parse_bj(issue_doc.get("sale_deadline"))
        if deadline is not None and now >= deadline:
            _cli.typer.echo(f"{issue} 已停售，旁车冻结，不写")
            raise _cli.typer.Exit(code=1)
        if not packet:
            _cli.typer.echo(f"{issue} 还没有旁车 {issue}-packet.json，不写")
            raise _cli.typer.Exit(code=1)
    spent = recommended.pool_spent(data_dir, now.date().isoformat())
    if sfc_total is None:
        sfc_total = recommended.SPENT_SFC_YUAN if spent else jackpot_ticket.SFC_TOTAL_YUAN
    try:
        doc = jackpot_ticket.build(legs, issue_doc, packet, load_prizes(zdir), issue,
                                   sfc_tickets=sfc_tickets, sfc_total=sfc_total,
                                   sfc_slip=sfc_slip, renjiu_yuan=renjiu_cap)
    except (jackpot_ticket.JackpotError, TwoPathsError) as exc:
        _cli.typer.echo(f"{issue}：没算——{exc}")
        raise _cli.typer.Exit(code=1) from exc
    _cli.typer.echo("\n".join(jackpot_ticket.lines(doc)))
    if spent:
        _cli.typer.echo(f"月池已用完：大奖形按合计 ≤¥{sfc_total} 算")
    if write:
        rec = recommended.field(doc, at=now.isoformat(timespec="seconds"), spent=spent, caps={
            "renjiu": renjiu_cap, "sfc_total": sfc_total, "sfc_slip": sfc_slip})
        side = zdir / f"{issue}-packet.json"
        # 重读一遍再写：算的这几秒里别的会话可能改过旁车
        write_text_atomic(side, json.dumps({**read_json(side, {}), recommended.FIELD: rec},
                                           ensure_ascii=False, indent=2) + "\n")
        _cli.typer.echo(f"已写：{side.name} 的 {recommended.FIELD}")
    if not doc["sfc"]:
        return
    try:
        extra = _jackpot_extra(Path(data_dir), issue, legs, issue_doc, packet, doc, must=must,
                               must_not=must_not, swaps=swaps, judged=judged,
                               caps={"total_yuan": sfc_total, "slip_yuan": sfc_slip})
    except jackpot_ticket.JackpotError as exc:
        _cli.typer.echo(f"{issue}：指定的场没算——{exc}")
        raise _cli.typer.Exit(code=1) from exc
    _cli.typer.echo("\n".join(extra))


def _jackpot_watch_save(data_dir: Path, issue: str) -> None:
    from datetime import datetime

    from nutmeg.decision import jackpot_watch
    from nutmeg.decision.bj_time import BJ

    try:
        doc = jackpot_watch.save(Path(data_dir), issue, now=datetime.now(BJ), by="session")
    except jackpot_watch.WatchError as exc:
        _cli.typer.echo(f"{issue}：没存——{exc}")
        raise _cli.typer.Exit(code=1) from exc
    _cli.typer.echo(f"{issue} {jackpot_watch.summary(doc)}")
    _cli.typer.echo("\n".join([*jackpot_watch.step_lines(doc["steps"]),
                               jackpot_watch.veto_line(doc["veto"]),
                               f"已存：{issue}-jackpot-watch.json"]))


def _jackpot_extra(data_dir: Path, issue: str, legs: dict, issue_doc: dict, packet: dict, doc: dict,
                   *, must: list[str], must_not: list[str], swaps: bool, judged: bool,
                   caps: dict) -> list[str]:
    """`jackpot-ticket` 按价版之后的并排项：指定场次、换格清单、判断排序版、单选否决。"""
    from nutmeg.decision import double_basis, fav_miss, jackpot_ticket, jackpot_watch, two_paths

    fair, pool = double_basis.fair_of(legs.get("legs")), doc["pool"]
    base = [t["faces"] for t in doc["sfc"]]

    def show(tickets: list[dict]) -> list[str]:
        full = [two_paths.ticket(t, fair, sfc=True) for t in tickets]
        first, both = (jackpot_watch.cost(tickets, base, fair, both=b) for b in (False, True))
        head = (f"  全对机会比按价版：第一张掉 {first:.1%}，合计掉 {both:.1%}"
                f"（合计 {sum(t['p'] for t in full):.3%}）")
        return [head, *(f"  第 {i} 张 ¥{t['price']:,}　{two_paths._faces_text(t['faces'])}"
                        for i, t in enumerate(full, 1))]

    out = []
    if must or must_not:
        hot = {n: f for n, (f, _) in jackpot_watch.favourites(fair).items()}
        got = jackpot_ticket.around(fair, pool, base,
                                    jackpot_ticket.forced(hot, must, must_not), **caps)
        said = "，".join(f"{k} 场 {'、'.join(v)}" for k, v in
                        (("必须押热门", must), ("必须不押热门", must_not)) if v)
        out += [f"【指定】{said}（只约束第一张；纸面，不是推荐位）",
                *(show(got) if got else ["  做不到：凑不出每个组合估计都过门槛的票"])]
    if judged:
        late = fav_miss.written_late(packet, issue_doc.get("sale_deadline"))
        tiers = {} if late else fav_miss.tiers(packet)
        tickets, steps = jackpot_watch.judged(fair, pool, base, tiers, **caps)
        out += ["【判断排序版】照终审热门不胜三档重排（纸面，不是推荐位）",
                *([f"  没用三档：{late}"] if late else []), *jackpot_watch.step_lines(steps),
                *show(tickets)]
    if swaps:
        out += jackpot_watch.swap_lines(jackpot_watch.swaps(fair, pool, base, **caps), len(base))
    core = jackpot_watch.core_counts(data_dir / "zucai", issue)
    return [*out, jackpot_watch.veto_line(jackpot_watch.veto(base, fair, core))]


@judgment_app.command("system-final")
def system_final_cmd(issue: str = _cli.typer.Option(..., "--issue"),
                     write: bool = _cli.typer.Option(False, "--write",
                                                     help="真存；只写一次，存过就拒绝"),
                     data_dir: Path = _DATA_DIR) -> None:
    """存一份 Jun 裁决前的系统定稿 `<期>-system-final.json`（27001 起）：17:15 那档价以后、停售以前
    定稿交出去时跑一次；没跑的由巡检在 18:00 起代存。只给「系统对 Jun」记分用，不改旁车、不进票。"""
    from datetime import datetime

    from nutmeg.decision import system_final
    from nutmeg.decision.bj_time import BJ

    try:
        doc, wrote = system_final.save(data_dir, issue, now=datetime.now(BJ), by="session",
                                       write=write)
    except system_final.SystemFinalError as exc:
        _cli.typer.echo(f"{issue}：没存——{exc}")
        raise _cli.typer.Exit(code=1) from exc
    _cli.typer.echo(f"{issue} {system_final.summary(doc)}")
    for r in doc["restored"]:
        _cli.typer.echo(f"  还原 {r['ticket']} 场 {r['no']}：{r['from']} → {r['to']}（{r['key']}）")
    for r in doc["unclear"]:
        _cli.typer.echo(f"  分不清 {r['ticket']} 场 {r['no']}：{r['why']}（{r['key']}）")
    _cli.typer.echo(f"已存：{issue}-system-final.json" if wrote else "没写；要存加 --write")


@judgment_app.command("banker")
def banker_cmd(issue: str = _cli.typer.Option(..., "--issue"),
               as_json: bool = _cli.typer.Option(False, "--json", help="打印结构化行，不打印 md"),
               write: bool = _cli.typer.Option(
                   False, "--write", help="同写旁车 banker 字段与 packet.md 标记块"),
               data_dir: Path = _DATA_DIR) -> None:
    """胆分析表（2026-12-21，热门价 ≥45% 的场每场一行）：只展示，不改判断、许可、
    默认动作与票面。页面现算同一份；`--write` 让旁车与 packet.md 也有一份（重跑原位替换）。"""
    import json
    from datetime import datetime

    from nutmeg.decision.bj_time import BJ
    from nutmeg.decision.files import read_json, write_text_atomic
    from nutmeg.decision.packet_banker import SHOW_FROM, load, md_with_block, render_md, shown

    if write and not shown(issue):
        _cli.typer.echo(f"{issue}：胆分析表 {SHOW_FROM} 起才写进旁车与正文，旧期不写"
                        "（不带 --write 可看）")
        raise _cli.typer.Exit(code=1)
    rows = load(data_dir, issue)
    if as_json:
        _cli.typer.echo(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        _cli.typer.echo(render_md(rows))
    if not write:
        return
    zdir = Path(data_dir) / "zucai"
    side, md_path = zdir / f"{issue}-packet.json", zdir / f"{issue}-packet.md"
    doc = read_json(side, None)
    if not isinstance(doc, dict):
        _cli.typer.echo(f"{issue}：没有旁车，不写")
        raise _cli.typer.Exit(code=1)
    doc["banker"] = {"at": datetime.now(BJ).isoformat(timespec="seconds"), "rows": rows}
    write_text_atomic(side, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    written = [side.name]
    if md_path.exists():
        md = md_path.read_text(encoding="utf-8")
        got = md_with_block(md, rows)
        if got != md:
            write_text_atomic(md_path, got)
            written.append(md_path.name)
    _cli.typer.echo(f"已写：{'、'.join(written)}（{len(rows)} 行）")


@judgment_app.command("draw-read")
def draw_read_cmd(issue: str = _cli.typer.Option(..., "--issue"),
                  data_dir: Path = _DATA_DIR) -> None:
    """§1g 平局判读的机器草稿：每场一档一句（JSON 一行一场），出包的 agent 按判断改定后写进旁车
    每行 `draw_read`。只读，不改包。"""
    import json

    from nutmeg.decision.draw_read import draft, market_rank
    from nutmeg.decision.packet_page import _match, load

    view = load(data_dir, issue)
    rows = view["packet"]["rows"]
    if not rows:
        _cli.typer.echo(f"{issue}：旁车没有决策表的行，出不了草稿")
        raise _cli.typer.Exit(code=1)
    view = {**view, "cards": {}}
    prices = {r["no"]: _match(view, r["no"])["p"] for r in rows}
    rank = market_rank(rows, lambda r: prices[r["no"]])
    for r in rows:
        p = prices[r["no"]]
        got = draft(r, view["legs"].get(r["no"]), p, draw_rank=rank.get(r["no"]),
                    prescription=view["prescription"].get(r["no"]), s1_card=view["s1"].get(r["no"]))
        _cli.typer.echo(json.dumps({"no": r["no"], "draft": {"tier": got["tier"],
                                    "reason": got["reason"]},
                                    "market_draw": round(p[1], 1) if p else None,
                                    "market_rank": rank.get(r["no"]),
                                    "final": r.get("draw_read")}, ensure_ascii=False))


@judgment_app.command("licence")
def licence_cmd(issue: str = _cli.typer.Option(..., "--issue"),
                data_dir: Path = _DATA_DIR) -> None:
    """每场的许可：现行否决项口径（26185 起；B/b 档底部格 / 锚方 fail / 预警 ≥2）与历史条数口径
    （≥4/5）并排，C 档另给 ①② 的机械判（2026-12-14 重写）。JSON 一行一场，只读，不改包。"""
    import json

    from nutmeg.decision.files import read_json
    from nutmeg.decision.packet_doc import (
        c_marks_12,
        licence,
        licence_rule,
        load_packet,
        pm_rows,
    )

    packet = load_packet(data_dir, issue)
    rows = packet["rows"]
    if not rows:
        _cli.typer.echo(f"{issue}：旁车没有决策表的行")
        raise _cli.typer.Exit(code=1)
    zdir = Path(data_dir) / "zucai"
    legs = (read_json(zdir / f"{issue}-legs-base.json", {}) or {}).get("legs") or {}
    pms = pm_rows(zdir, issue)
    _cli.typer.echo(f"# {issue} 本期口径：{licence_rule(issue)}")
    for r in rows:
        leg = legs.get(r["no"])
        new, old = licence(r, leg, rule="veto"), licence(r, leg, rule="k")
        out = {"no": r["no"], "tier": r.get("tier"), "k": r.get("k"), "n": r.get("n"),
               "default": r.get("default"),
               "veto": {"licensed": new["licensed"], "strong": new["strong"],
                        "vetoes": new["vetoes"], "warnings": new["warnings"]},
               "k_rule": {"licensed": old["licensed"]}}
        if r.get("tier") == "C":
            got = c_marks_12(leg, pms.get(r["no"]))
            out["c12"] = {i: {"mark": m, "why": w} for i, (m, w) in got.items()}
            out["c12_written"] = {i: (r.get("marks") or {}).get(i) for i in ("1", "2")}
        _cli.typer.echo(json.dumps(out, ensure_ascii=False))


@judgment_app.command("recheck")
def recheck_cmd(issue: str = _cli.typer.Option(..., "--issue"),
                notify: bool = _cli.typer.Option(False, "--notify",
                                                 help="有变化时推送一次（同一组变化不重复推）"),
                data_dir: Path = _DATA_DIR) -> None:
    """售日复核三件算术事：档位、九场成员、每条双是否仍排最小面。只读，不重判、不改包。"""
    from nutmeg.decision.packet_recheck import push_changes, recheck_issue, render

    result = recheck_issue(data_dir, issue)
    if result is None:
        _cli.typer.echo(f"售日复核 {issue}：未出包或没有当前报价，不核")
        return
    _cli.typer.echo(render(issue, result))
    if notify:
        push_changes(data_dir, issue, result)


@judgment_app.command("counter-matrix")
def judgment_counter_matrix(
    issue: str = _cli.typer.Option(..., "--issue", help="足彩期号 如 26151"),
    data_dir: Path = _DATA_DIR,
    write: bool = _cli.typer.Option(False, "--write/--no-write",
                                    help="同时落 zucai/<期>-counter-matrix.md"),
) -> None:
    """§1c 反证矩阵（ACH-lite，2026-10-27）：每场 H1 锚方面 vs H2 翻车面，研究证据逐行打 +/−，
    同号证据不显示；只由研究 JSON 派生，不出概率、不进否决。"""
    from nutmeg.decision.counter_matrix import issue_matrices, render_issue

    text = render_issue(issue, issue_matrices(data_dir, issue))
    if write:
        (Path(data_dir) / "zucai" / f"{issue}-counter-matrix.md").write_text(text, encoding="utf-8")
    _cli.typer.echo(text)


@judgment_app.command("bridge")
def judgment_bridge(
    issue: str = _cli.typer.Option(..., "--issue", help="足彩期号 如 26151"),
    data_dir: Path = _DATA_DIR,
) -> None:
    """§5⑪ 桥后改动账（2026-10-28）：本期桥的走过时刻、差异格与理由、引用读数、实票与 B1 差异格。"""
    from nutmeg.decision.bridge import bridge_ledger, bridge_record

    ledger = bridge_ledger(data_dir, issue)
    if not ledger["walked"]:
        _cli.typer.echo(f"## 桥后改动账 · 足彩 {issue}\n\n本期没走桥")
        return
    record = bridge_record(data_dir, issue) or {}
    lines = [f"## 桥后改动账 · 足彩 {issue}", "",
             f"走桥 {str(ledger['at'])[:16].replace('T', ' ')}"
             + (f" · 对照主形 {record['main_label']}" if record.get("main_label") else ""), ""]
    diffs = record.get("diffs") or []
    if diffs:
        lines += ["| 格 | 我的 | 主形 | 理由 |", "|---|---|---|---|"]
        for d in diffs:
            why = d.get("reason") or {}
            text = (f"矩阵行 {why['row']}：{why.get('evidence') or '（行不存在）'}"
                    if why.get("kind") == "matrix"
                    else f"矩阵外：{why['text']}" if why.get("kind") == "out" else "未写")
            lines.append(f"| {d['no']} | {d['mine'] or '丢'} | {d['main'] or '丢'} | {text} |")
    else:
        lines.append("与主形无差异格")
    r = ledger["readout"]
    lines += ["", f"读数：差异格 {r['diffs']} · 指到矩阵行 {r['matrix']} · "
                  f"矩阵外 {r['outside']} · 未写 {r['blank']}", ""]
    if not ledger["real"]:
        lines.append("实票：本期无实购票")
    for row in ledger["real"]:
        changed = "、".join(row["changed"])
        lines.append(f"实票 {row['slip_id']} vs B1：改 {len(row['changed'])} 格"
                     + (f"（{changed}）" if changed else "") + "；活/死按开奖串手填")
    _cli.typer.echo("\n".join(lines))


@judgment_app.command("draft")
def judgment_draft(
    issue: str = _cli.typer.Option(..., "--issue", help="足彩期号 如 26135"),
    cap: int | None = _CAP,
    data_dir: Path = _DATA_DIR,
    write: bool = _WRITE,
) -> None:
    """足彩初稿（处方忠实：只丢场不降档；附刹车档与帽内 max-P 对照；初稿自己过审票）。

    落 `<期>-draft.json/.md` 与 `<期>-legs-draft-<channel>.json`，候选进工作台时间线。
    """
    _cli.typer.echo(_draft_text(data_dir, issue, cap, write))
