# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""保真检查：只对 26187、26188。回放票和当时真实定稿逐格比，只按价格的票和复盘写的那张比。

复盘当时的基线口径两期不同（价格时刻与帽），这里照当时的口径复现；历史回放用的统一口径另列一行。
"""

from __future__ import annotations

from pathlib import Path

import chain_replay_load as load
import chain_replay_score as sc
import chain_replay_tickets as tk

from nutmeg.gym.prizes import load_prizes

# 复盘写下的数（分析包「复盘」并排计分）：定稿与只按价格的命中，和当时基线用的价、帽、票面。
RETRO = {
    "26187": {
        "final": {"sfc": (10,), "rj": (7,)}, "base": {"sfc": 11, "rj": 8}, "cap": 800,
        "legs": "26187-tools/archive-1218/zucai/26187-legs-base.json",
        "tickets": {"sfc": "1:3 2:3 3:3 4:3 5:3 6:3 7:3 8:310 9:30 10:310 11:31 12:310 13:310 14:3",
                    "rj": "1:3 2:310 3:3 4:310 5:30 6:310 7:31 10:310 14:3"},
    },
    "26188": {
        "final": {"sfc": (11,), "rj": (7, 7)}, "base": {"sfc": 10, "rj": 8}, "cap": 400, "legs": None,
        "tickets": {"sfc": "1:31 2:30 3:3 4:3 5:0 6:30 7:3 8:30 9:31 10:30 11:0 12:3 13:310 14:0",
                    "rj": "1:310 2:310 3:3 4:310 5:0 6:310 7:31 12:3 14:0"},
    },
}
CHANNEL = {"sfc": "shengfucai", "rj": "renjiu"}


def parse(text: str) -> dict[str, str]:
    return dict(x.split(":") for x in text.split())


def diff_text(replay: dict, real: dict, judged: dict) -> str:
    """逐格差：场 回放→真实（判断面）。"""
    out = [f"场 {n} 回放 {(replay or {}).get(n, '不选')}、真实 {(real or {}).get(n, '不选')}（判断 {judged.get(n)}）"
           for n in tk.cells(replay, real)]
    return "；".join(out) or "逐格相同"


def check(bundle: dict, data_dir: Path, prize: dict) -> dict:
    issue = bundle["issue"]
    sc.check_allowed([issue])
    load.check_holdout(data_dir, issue)
    zdir, want, legs = Path(data_dir) / "zucai", RETRO[issue], bundle["legs"]
    rec = bundle["final"]["recorded"]
    real = {"sfc": rec["sfc"], "rj": rec["rj"][0]}
    out: dict = {"issue": issue, "replay": {}, "base": {}, "real": {}}
    for name, opt in (("照当时收单", tk.Options(cut="recorded")), ("机器序收单（全部自动）", tk.Options(cut="machine"))):
        t = tk.issue_tickets(bundle, opt)
        out["judged"] = t["judged"]
        for key in ("sfc", "rj"):
            out["replay"][f"{name}·{key}"] = {
                "faces": t[key], "cut": t[f"{key}_cut"], "diff": diff_text(t[key], real[key], t["judged"]),
                "same": 14 - len(tk.cells(t[key], real[key])), **sc.score(t[key], CHANNEL[key], issue, prize)}
    for key, faces in [("sfc", rec["sfc"]), *(("rj", f) for f in rec["rj"])]:
        out["real"].setdefault(key, []).append(sc.score(faces, CHANNEL[key], issue, prize))
    out["real_ok"] = all(tuple(s["alive"] for s in out["real"][k]) == want["final"][k] for k in ("sfc", "rj"))
    # 基线：当时的价与帽
    then = legs
    if want["legs"]:
        path = zdir / want["legs"]
        if load.proof_of(path, load.schedule(zdir, issue)["cutoff"]) != load.PROVEN:
            raise load.LeakError(f"{issue}：复盘基线用的那份价证明不了早于截止")
        then = load.mask_legs(load._read(path))
    for key in ("sfc", "rj"):
        for name, lg, cap in (("当时口径", then, want["cap"]), ("统一口径", legs, tk.SFC_CAP_YUAN)):
            faces = tk.baseline(lg, cap, CHANNEL[key])
            s = sc.score(faces, CHANNEL[key], issue, prize)
            out["base"][f"{name}·{key}"] = {
                "faces": faces, **s, "diff_retro": tk.cells(faces, parse(want["tickets"][key])),
                "alive_ok": s["alive"] == want["base"][key]}
    return out


def run(work: Path, data_dir: Path) -> list[dict]:
    bundles = load.read_masked(work)
    prizes = {i: p for i, p in load_prizes(Path(data_dir) / "zucai").items() if i in sc.FIDELITY}
    got = []
    for issue in sc.FIDELITY:
        r = check(bundles[issue], data_dir, prizes[issue])
        got.append(r)
        print(f"\n== {issue}  真实定稿命中对得上复盘：{'是' if r['real_ok'] else '否'} "
              + "、".join(f"{k} {[s['alive'] for s in v]}" for k, v in r["real"].items()))
        for k, v in r["replay"].items():
            print(f"  回放·{k} ¥{v['stake']} 活 {v['alive']}/{v['of']}｜和真实票相同 {v['same']}/14｜收过 {','.join(v['cut']) or '无'}\n    {v['diff']}")
        for k, v in r["base"].items():
            print(f"  只按价格·{k} ¥{v['stake']} 活 {v['alive']}/{v['of']} 命中同复盘 {'是' if v['alive_ok'] else '否'}｜与复盘票面不同的场 {','.join(v['diff_retro']) or '无'}")
    load.write_json(Path(work) / "fidelity.json", got)
    return got
