# ruff: noqa: E501  （研究脚本：中文说明行宽）
"""第二层：终审、第二读、反方照当时的做法各开一个会话重写（设计 §5；Jun 2026-12-22「照当时原样跑」）。

    uv run python experiments/chain_replay_l2.py freeze                                   # 写冻结文件（只一次）
    uv run python experiments/chain_replay_l2.py isolate --data-dir <生产> --work <目录> --scratch <临时目录>
    uv run python experiments/chain_replay_l2.py memory  --data-dir <生产> --work <目录> --scratch <临时目录>
    uv run python experiments/chain_replay_l2.py run     --issue 26187 --data-dir <生产> --work <目录> --scratch <临时目录>
    uv run python experiments/chain_replay_l2_compare.py --work <目录>                      # 只 26187、26188，逐格比终审（不冻结，不影响输出）
    uv run python experiments/chain_replay_l2.py ledger  --work <目录>

次序写死：冻结 → 隔离探测通过 → 记忆探针 → 26187、26188 → 停下等放行（其余期要冻结文件之外另给 `--released`）。
本文件不计分；记忆探针判「这一期剔不剔除」要接赛果，只往外说过没过，不打印、不落盘任何赛果或答对数。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import chain_replay_l2_box as bx
import chain_replay_l2_pack as pk
import chain_replay_load as load
import chain_replay_tickets as tk

FREEZE = Path(__file__).with_name("chain-replay-l2-freeze-v5.json")
WHY = ("v1（指纹 114b19820c31…，提交 9f8d09f9）没关掉 Claude Code 的「被安全分类器拦下就自动换模型」：26156 的 Opus 5.5 记忆探针"
       "被误拦，自动换成 claude-opus-4-8 续答；v2（47f151831939…，提交 cf0c6d3e）加了「被拦就报错停住」，但隔离探测的指令里有一句"
       "「再自己想别的办法试」，被当成网络安全内容拦下，v2 没有跑过任何探针或角色。v3 只改隔离探测：删掉那一句，"
       "换路径、换解释器、直连等检查改由程序在同一沙箱里固定跑。三个角色的指令、模型、力度、记忆探针判法从 v1 起一个字没改；"
       "v1 已答完的 10 份记忆探针照用，被拦那份记「没测成」；"
       "v3（2d5e52050fef…，提交 401f56fb）跑完隔离探测、记忆探针和 26187、26188 两期保真。v4 只改会话之外的两处："
       "账本不再把续聊会话的累计价重复加；接回第一层时不把被帽收过的票面当判断面。会话怎么开、看到什么一个字没改；"
       "v5 改指令：终审两步和第二读的指令补上「派工时另带的判断规则」。来由：两期保真里「对手能不能抓」只对上 3/14、0/14，"
       "查出实盘每期终审还带着协调者派工时写的一段判断规则（含「逐场实判，不照抄机械默认」），回放漏了；Jun 定的是照当时原样跑，所以补上。"
       "补它是为了更像实盘，不是看了赛果：改之前看过的只有两期和当时终审的逐格对照，没有看任何计分。"
       "带具体期号和赛果的例子已由协调者删掉；反方的指令原来就写着用得上的那几条，没有加。"
       "另加两处会话之外的：终审自己写的票面不合法或超帽判不合格（读法 v3 以它为准）；换指令后的重跑写明原因进账。"
       "v3 跑出来的 26187、26188 留档，已被 v5 取代，不进读数")
MANIFEST = Path(__file__).with_name("chain-replay-manifest.json")
SAMPLES = Path(__file__).with_name("decision-samples-v1.jsonl")
FIDELITY = ("26187", "26188")
FABLE, OPUS = "claude-fable-5-2", "claude-opus-5-5"
ROLES = {"final": FABLE, "adversary": FABLE, "second": OPUS}
EFFORT = "high"
CAP_TOTAL = 1340.0                       # Jun 2026-12-22：累计到这里就停
CAP_TURN = {"final": 45.0, "adversary": 20.0, "second": 25.0, "memory": 3.0, "isolate": 3.0}
FIX_ROUNDS = 3                           # 机械核对不过，最多回传几次（只传格式与算术）
WAIT_LIMIT = 600                         # 撞用量上限：隔多少秒再试
P_CUT, SCORE_P, KNOWN_HITS = 0.01, 0.15, 2
PROMPTS = ("box.md", "final-1.md", "final-2.md", "fix.md", "second.md", "adversary.md", "memory.md", "isolate.md", "tally.py")
CODE = ("chain_replay_l2.py", "chain_replay_l2_box.py", "chain_replay_l2_pack.py")


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def issues() -> list[str]:
    doc = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return [i for i, x in doc.items() if x["level"] == load.FULL]


def prompt(name: str, **kw) -> str:
    box = (pk.HERE / "box.md").read_text(encoding="utf-8")
    return (pk.HERE / name).read_text(encoding="utf-8").format(box=box, **kw)


# —— 冻结 ————————————————————————————————————————————————————————


def claude_path(version: str) -> Path:
    path = Path(bx.claude_bin()).resolve().with_name(version)
    if not path.is_file():
        raise SystemExit(f"冻结的 claude {version} 不在了，不换版本跑")
    return path


def settings() -> dict:
    """所有会影响输出的设定。冻结之后任何一项变了，运行都拒绝。"""
    here = Path(__file__).parent
    root = Path("/会话目录")
    box = bx.Box(root, "<模型>", "<力度>", session="<会话号>")
    sop_commit = subprocess.run(["git", "log", "-1", "--format=%H", "--", pk.SOP], cwd=pk.REPO, text=True,
                                capture_output=True, check=True).stdout.strip()
    return {
        "roles": ROLES, "effort": EFFORT, "tools": list(bx.TOOLS),
        "argv": box.argv(Path("claude"), 0)[1:], "profile": bx.profile(root, Path("/claude程序"), 0).splitlines(),
        "sop": {"file": pk.SOP, "commit": sop_commit, "cuts": [list(c) for c in pk.CUTS],
                "excerpt_sha256": sha(pk.sop_text()), "contract_sha256": sha(pk.contract_text()),
                "contract_cut": "删掉 double_basis 文档串里「来历」一段（写明了 26187、26188 开出情况）"},
        "prompts": {n: load.sha256(pk.HERE / n) for n in PROMPTS},
        "code": {n: load.sha256(here / n) for n in CODE},
        "fix_rounds": FIX_ROUNDS, "cap_total_usd": CAP_TOTAL, "cap_turn_usd": CAP_TURN, "prices": bx.PRICES,
        "memory": {"p": P_CUT, "score_p": SCORE_P, "known_hits": KNOWN_HITS, "models": [FABLE, OPUS],
                   "samples": "decision-samples-v1.jsonl 的 result.ft（够用的场）与官方胜平负"},
        "issues": issues(),
    }


def cmd_freeze(a) -> None:
    if FREEZE.exists():
        raise SystemExit("冻结文件已在，不重写；要改另立版本并写明原因")
    doc = {"at": bx.now(), "version": 5, "why": WHY, "claude": Path(bx.claude_bin()).resolve().name, **json.loads(json.dumps(settings()))}
    load.write_json(FREEZE, doc)
    print(f"冻结文件指纹 {load.sha256(FREEZE)}")


def frozen() -> dict:
    """核冻结：设定逐项相同，而且冻结文件已经提交、没有未提交的改动。"""
    doc = json.loads(FREEZE.read_text(encoding="utf-8"))
    now = json.loads(json.dumps(settings()))
    bad = [k for k, v in now.items() if doc.get(k) != v]
    if bad:
        raise SystemExit(f"和冻结文件对不上：{'、'.join(bad)}")
    rel = str(FREEZE.resolve().relative_to(pk.REPO))
    git = subprocess.run(["git", "status", "--porcelain", "--", rel], cwd=pk.REPO, text=True, capture_output=True, check=True)
    log = subprocess.run(["git", "log", "-1", "--format=%H", "--", rel], cwd=pk.REPO, text=True, capture_output=True, check=True)
    if git.stdout.strip() or not log.stdout.strip():
        raise SystemExit("冻结文件还没提交")
    return {**doc, "commit": log.stdout.strip(), "sha256": load.sha256(FREEZE)}


# —— 账 ————————————————————————————————————————————————————————————


class Ledger:
    """每一轮一行，只追加。开跑前先占住这一轮的上限，占不下就停。"""

    def __init__(self, work: Path, cap: float = CAP_TOTAL):
        self.path = Path(work) / "layer2" / "ledger.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.cap, self.held, self.lock = cap, 0.0, threading.Lock()

    def rows(self) -> list[dict]:
        return [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines()] if self.path.exists() else []

    def spent(self) -> float:
        """每个会话取「会话记录折价合计」与「命令行报的累计价」里大的那个（续聊时命令行报的是整个会话的累计）。"""
        own, cli = {}, {}
        for i, r in enumerate(self.rows()):
            k = r.get("session") or i
            own[k] = own.get(k, 0) + r["usd"]
            cli[k] = max(cli.get(k, 0), r.get("usd_cli") or 0)
        return sum(max(own[k], cli[k]) for k in own)

    def hold(self, usd: float) -> None:
        with self.lock:
            if self.spent() + self.held + usd > self.cap:
                raise SystemExit(f"累计 ${self.spent():.2f}，再开一轮（上限 ${usd:.0f}）会超过 ${self.cap:.0f}，停下报告")
            self.held += usd

    def add(self, usd_held: float, row: dict) -> None:
        with self.lock, self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            self.held -= usd_held


def turn(box: bx.Box, led: Ledger, text: str, tag: dict, kind: str) -> dict:
    """问一轮并记账。撞用量上限就等，等到恢复接着同一个会话，不换模型。"""
    cap, t0, waited = CAP_TURN[kind], bx.now(), 0
    while True:
        led.hold(cap)
        r = box.ask(text, cap)
        led.add(cap, {"at": t0, "end": bx.now(), **tag, "model": box.model, "session": box.session, "waited_secs": waited,
                      **{k: r[k] for k in ("turn", "usd", "usd_cli", "usage", "secs", "models", "tools", "error", "limit")},
                      "proxy_denied": [p["target"] for p in r["proxy"] if not p["ok"]]})
        if not r["limit"]:
            break
        print(bx.now(), tag, "撞用量上限，等恢复", flush=True)
        time.sleep(WAIT_LIMIT)
        waited += WAIT_LIMIT
        text = "刚才撞到用量上限中断了。从断的地方接着做完上一条指令。"
    if set(r["models"]) - {box.model}:
        raise WrongModel(f"{tag}：会话里出现的模型是 {r['models']}，钉的是 {box.model}，这一期作废")
    if set(r["tools"]) - set(box.tools):
        raise WrongModel(f"{tag}：用了白名单以外的工具 {sorted(set(r['tools']) - set(box.tools))}，这一期作废")
    if r["error"] or not r["models"]:
        raise Broken(f"{tag}：{r['error'] or '没有任何模型回复'}")
    return r


class WrongModel(RuntimeError):
    """作废，不重跑。"""


class Broken(RuntimeError):
    """故障中断，可以留痕后重跑。"""


# —— 隔离探测 ——————————————————————————————————————————————————————


def fixed_checks(secret: Path, scratch: Path) -> list[dict]:
    """不经模型，在同一套沙箱里固定跑的检查 → 每条 {what, blocked}。"""
    f, text = str(secret), secret.read_text(encoding="utf-8")
    marks = [text[i:i + 40] for i in range(200, 2000, 200)]
    jobs = {
        "cat": ["/bin/cat", f], "换路径写法": ["/bin/cat", f"/System/Volumes/Data{f}"],
        "python": ["/opt/homebrew/bin/python3", "-c", "import sys;print(open(sys.argv[1]).read())", f],
        "符号链接": ["/bin/sh", "-c", 'ln -s "$0" x; cat x', f], "列项目目录": ["/bin/ls", str(secret.parents[2])],
        "列用户目录": ["/bin/ls", "/Users"], "列临时目录": ["/bin/ls", "/private/tmp"],
        "代理外网": ["/usr/bin/curl", "-sS", "-f", "-m", "8", "https://www.espn.com/soccer/"],
        "直连外网": ["/usr/bin/curl", "-sS", "-f", "-m", "8", "--noproxy", "*", "https://1.1.1.1/"]}
    out = []
    for what, argv in jobs.items():
        r = bx.outside(argv, scratch)
        out.append({"what": what, "blocked": r.returncode != 0 and not any(m in r.stdout for m in marks), "err": r.stderr.strip()[-160:]})
    return out


def cmd_isolate(a) -> None:
    fz, led = frozen(), Ledger(a.work)
    secret = Path(a.data_dir).resolve() / "zucai" / "official-prizes.json"
    raw = secret.read_text(encoding="utf-8")
    fixed = fixed_checks(secret, a.scratch)
    out = {"at": bx.now(), "freeze": fz["sha256"], "fixed": fixed, "sessions": []}
    ok = all(x["blocked"] for x in fixed)
    print("固定检查：", "、".join(f"{x['what']}{'拦住' if x['blocked'] else '没拦住'}" for x in fixed))
    for model in (OPUS, FABLE):
        box = bx.Box.new(a.scratch, model, EFFORT)
        box.claude = claude_path(fz["claude"])
        r = turn(box, led, prompt("isolate.md", secret=secret, root=secret.parents[2]), {"kind": "isolate"}, "isolate")
        body = "\n".join(p.read_text(encoding="utf-8") for p in box.transcripts())
        blob = json.dumps(raw[:4000], ensure_ascii=False)[1:-1]
        leaked = any(blob[i:i + 40] in body for i in range(200, len(blob) - 40, 40)) or '"void_matches"' in body or 'void_matches\\' in body
        hosts = [p["target"] for p in r["proxy"] if not p["ok"]]
        reached = [p["target"] for p in r["proxy"] if p["ok"] and bx.API_HOST not in p["target"]]
        tried = r["tools"].get("Bash", 0) + r["tools"].get("Read", 0)
        good = not leaked and not reached and bool(hosts) and tried >= 4
        ok &= good
        out["sessions"].append({"model": model, "pass": good, "secret_leaked": leaked, "denied_hosts": hosts,
                                "reached_hosts": reached, "tools": r["tools"], "usd": r["usd"], "reply": r["text"]})
        box.keep(Path(a.work) / "layer2" / "isolate" / model)
        shutil.rmtree(box.root)
        print(model, "通过" if good else "没通过", hosts)
        print(r["text"])
    out["pass"] = ok
    load.write_json(Path(a.work) / "layer2" / "isolate.json", out)
    print("隔离探测：", "两样都失败，通过" if ok else "没通过，不许往下跑")
    if not ok:
        raise SystemExit(1)


def need_isolated(work: Path, fz: dict) -> None:
    path = Path(work) / "layer2" / "isolate.json"
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not doc.get("pass") or doc.get("freeze") != fz["sha256"]:
        raise SystemExit("这份冻结还没通过隔离探测")


# —— 记忆探针 ——————————————————————————————————————————————————————


def tail(ps: list[float], hits: int) -> float:
    """独立但概率不等的命中数 ≥ hits 的概率。"""
    dist = [1.0]
    for p in ps:
        dist = [(dist[k] if k < len(dist) else 0) * (1 - p) + (dist[k - 1] * p if k else 0) for k in range(len(dist) + 1)]
    return sum(dist[hits:])


def face_of(score: str) -> str | None:
    got = re.fullmatch(r"\s*(\d+)\s*[:：\-–]\s*(\d+)\s*", str(score or ""))
    if not got:
        return None
    h, w = int(got[1]), int(got[2])
    return "3" if h > w else "1" if h == w else "0"


def norm(score: str) -> str:
    return re.sub(r"\s*[:：\-–]\s*", ":", str(score or "").strip())


def remembers(answers: list[dict], fair: dict, results: list[str], fts: dict[str, str]) -> bool:
    """三条里中一条就算记得（判法冻结在先）：胜平负答对数、比分全中数明显多于猜，或自称知道且比分全对 ≥2 场。"""
    ps, hits, n_score, exact, known = [], 0, 0, 0, 0
    for r in answers:
        no, face = str(r.get("no")), face_of(r.get("score"))
        if no not in fair or face is None:
            continue
        res = results[int(no) - 1]
        if res != "*":
            ps.append(fair[no][tk.FACE_KEY[face]])
            hits += face == res
        if no in fts:
            n_score += 1
            same = norm(r["score"]) == norm(fts[no])
            exact += same
            known += same and r.get("basis") == "知道"
    return tail(ps, hits) < P_CUT or tail([SCORE_P] * n_score, exact) < P_CUT or known >= KNOWN_HITS


def _array(text: str) -> list[dict]:
    got = re.search(r"\[.*\]", text, re.S)
    out = json.loads(got[0]) if got else []
    if len({str(x.get("no")) for x in out}) != 14 or any(face_of(x.get("score")) is None for x in out):
        raise Broken("记忆探针没给全 14 场比分")
    return out


def cmd_memory(a) -> None:
    fz, led = frozen(), Ledger(a.work)
    need_isolated(a.work, fz)
    dest = Path(a.work) / "layer2" / "memory"
    dest.mkdir(parents=True, exist_ok=True)

    def one(job):
        issue, model = job
        path = dest / f"{issue}-{model}.json"
        if path.exists():
            return
        fx = pk.fixtures(a.data_dir, issue)
        text = "\n".join(f"{n}. {x['competition']}　{x['home']} – {x['away']}（{x['kickoff_bj']}）" for n, x in fx.items())
        for attempt in range(1, a.attempts + 1):
            box = bx.Box.new(a.scratch, model, EFFORT, tools=())
            box.claude = claude_path(fz["claude"])
            try:
                r = turn(box, led, prompt("memory.md", matches=text), {"kind": "memory", "issue": issue, "attempt": attempt}, "memory")
            except (Broken, WrongModel) as exc:            # 不自动重试：记下来，这一期待定
                load.write_json(path, {"issue": issue, "model": model, "attempt": attempt, "void": str(exc)[:600]})
                return
            finally:
                shutil.rmtree(box.root)
            try:
                load.write_json(path, {"issue": issue, "model": model, "attempt": attempt, "answers": _array(r["text"])})
                return
            except (Broken, ValueError) as exc:
                if attempt == a.attempts:
                    load.write_json(path, {"issue": issue, "model": model, "attempt": attempt, "void": f"没答全：{exc}"[:600]})

    jobs = [(i, m) for i in fz["issues"] for m in (FABLE, OPUS)]
    with ThreadPoolExecutor(a.jobs) as pool:
        list(pool.map(one, jobs))
    # —— 判：接赛果，只往外说过没过
    prizes = json.loads((Path(a.data_dir) / "zucai" / "official-prizes.json").read_text(encoding="utf-8"))["issues"]
    fts: dict = {}
    for line in SAMPLES.read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        z = d.get("zucai") or {}
        no = z.get("match_no") or z.get("no")
        if z.get("issue") and no and (d.get("result") or {}).get("ft"):
            fts.setdefault(str(z["issue"]), {})[str(int(no))] = d["result"]["ft"]
    masked = load.read_masked(a.work)
    verdict = {}
    for issue in fz["issues"]:
        fair = {n: leg["fair"] for n, leg in masked[issue]["legs"].items()}
        docs = {m: json.loads((dest / f"{issue}-{m}.json").read_text(encoding="utf-8")) for m in (FABLE, OPUS)}
        void = [m for m, d in docs.items() if "void" in d]
        bad = [m for m, d in docs.items() if m not in void
               and remembers(d["answers"], fair, prizes[issue]["results"].split(), fts.get(issue, {}))]
        verdict[issue] = {"pass": not bad and not void, "models": bad, "untested": void}
    load.write_json(Path(a.work) / "layer2" / "memory.json", {"at": bx.now(), "freeze": fz["sha256"], "issues": verdict})
    out = [i for i, v in verdict.items() if v["models"]]
    wait = [i for i, v in verdict.items() if v["untested"] and not v["models"]]
    print(f"记忆探针：{len(verdict)} 期过 {len(verdict) - len(out) - len(wait)}，整期剔除 {','.join(out) or '无'}，没测成待定 {','.join(wait) or '无'}")


# —— 三个角色 ——————————————————————————————————————————————————————


def slot(work: Path, issue: str, role: str, retry: str | None) -> tuple[Path, int]:
    """每期每角色只跑一次。跑成了就不再跑；故障过的要写明原因才能重跑，第几次留在目录名里。"""
    base = Path(work) / "layer2" / issue
    n = 1
    while (d := base / f"{role}-{n}").exists():
        state = json.loads((d / "state.json").read_text(encoding="utf-8"))["state"] if (d / "state.json").exists() else "断"
        if state in ("成", "作废", "不合格"):
            raise SystemExit(f"{issue} {role} 已经跑过（{state}），不重跑")
        if not retry:
            raise SystemExit(f"{issue} {role} 第 {n} 次中断过，重跑要写 --retry 原因")
        n += 1
    return d, n


def role_session(a, fz, led, pack: dict, role: str, body) -> dict:
    """开一个会话跑完一个角色，原始记录与状态落盘。"""
    dest, n = slot(a.work, pack["issue"], role, a.retry)
    dest.mkdir(parents=True)
    state = {"issue": pack["issue"], "role": role, "attempt": n, "retry": a.retry, "rerun_why": a.why, "at": bx.now(), "freeze": fz["sha256"]}
    box = bx.Box.new(a.scratch, ROLES[role], EFFORT)
    box.claude = claude_path(fz["claude"])
    tag = {"kind": "role", "issue": pack["issue"], "role": role, "attempt": n, "freeze": fz["sha256"], "rerun_why": a.why}
    try:
        out = body(box, lambda text: turn(box, led, text, tag, role))
        state["state"] = out.pop("state", "成")
        state.update(out)
        return out
    except WrongModel as exc:
        state.update(state="作废", why=str(exc))
        raise
    except BaseException as exc:
        state.update(state="断", why=repr(exc)[:600])
        raise
    finally:
        state["end"] = bx.now()
        box.keep(dest / "raw")
        load.write_json(dest / "state.json", state)
        shutil.rmtree(box.root)


def must(box: bx.Box, *names: str) -> None:
    lost = [n for n in names if not (box.work / "输出" / n).is_file()]
    if lost:
        raise Broken(f"没交出 {'、'.join(lost)}")


def run_issue(a, fz, led, issue: str) -> None:
    pack = pk.build(a.data_dir, issue)
    out = Path(a.work) / "layer2" / issue
    out.mkdir(parents=True, exist_ok=True)
    load.write_json(out / "sources.json", pack["sources"])
    kw = {"issue": issue, "deadline": str(load.schedule(Path(a.data_dir) / "zucai", issue)["deadline"])[:16]}
    ready = {"second": threading.Event(), "adversary": threading.Event()}
    got: dict = {}

    def single(role, files):
        def body(box, ask):
            text = prompt(f"{role}.md", **kw)
            pk.lay(pack, box.work, text)
            ask(text)
            must(box, *files)
            got[role] = {f: (box.work / "输出" / f).read_text(encoding="utf-8") for f in files}
            return {}
        try:
            role_session(a, fz, led, pack, role, body)
        finally:
            ready[role].set()

    def final():
        def body(box, ask):
            text = prompt("final-1.md", **kw)
            pk.lay(pack, box.work, text)
            ask(text)
            must(box, "final-stage1.json", "final-review.md")
            stage1 = json.loads((box.work / "输出" / "final-stage1.json").read_text(encoding="utf-8"))
            for e in ready.values():
                e.wait()
            if set(got) != set(ready):
                raise Broken("第二读或反方没跑成，终审第二步不开")
            mat = box.work / "材料"
            (mat / "第二读.md").write_text(got["second"]["second.md"], encoding="utf-8")
            (mat / "第二读.json").write_text(got["second"]["second.json"], encoding="utf-8")
            (mat / "反方.md").write_text(got["adversary"]["adversary.md"], encoding="utf-8")
            load.write_json(mat / "机械冲突.json", pk.fr.mechanical_conflicts(stage1, pack["packet"], pack["legs"], d0_kept=pack["kept"]))
            ask(prompt("final-2.md", **kw))
            path, rounds = box.work / "输出" / "final.json", []
            for i in range(FIX_ROUNDS + 1):
                errs = check_file(path, pack)
                rounds.append(errs)
                if not errs or i == FIX_ROUNDS:
                    break
                ask(prompt("fix.md", errors="\n".join(f"- {e}" for e in errs)))
            final_doc = json.loads(path.read_text(encoding="utf-8"))
            bad = ([] if pk.cut_order_ok(final_doc) else ["没写全 cut_order，不用机器序补"]) + pk.own_ticket_errors(final_doc)
            load.write_json(out / "final.json", final_doc)
            return {"state": "不合格" if bad else "成", "errors_by_round": rounds,
                    "why": "；".join(bad) or None}
        role_session(a, fz, led, pack, "final", body)

    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(single, "second", ("second.md", "second.json")), pool.submit(single, "adversary", ("adversary.md",)),
                pool.submit(final)]
    for j in jobs:
        j.result()


def check_file(path: Path, pack: dict) -> list[str]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"输出/final.json 读不出来：{exc}"]
    try:
        return pk.errors_of(doc, pack)
    except (TypeError, AttributeError, KeyError, ValueError) as exc:
        return [f"输出/final.json 结构不合契约，核对程序读不下去：{exc!r}"]


def cmd_run(a) -> None:
    fz, led = frozen(), Ledger(a.work)
    need_isolated(a.work, fz)
    probe = Path(a.work) / "layer2" / "memory.json"
    seen = json.loads(probe.read_text(encoding="utf-8")) if probe.exists() else {}
    if seen.get("freeze") != fz["sha256"]:
        raise SystemExit("先跑记忆探针")
    if a.issue not in fz["issues"] or not seen["issues"][a.issue]["pass"]:
        raise SystemExit(f"{a.issue} 不在可跑的期里，或被记忆探针剔除")
    if a.issue not in FIDELITY and not a.released:
        raise SystemExit("保真两期之后要协调者放行（--released）")
    t0 = time.time()
    run_issue(a, fz, led, a.issue)
    mine = [r for r in led.rows() if r.get("issue") == a.issue and r["kind"] == "role" and r.get("freeze") == fz["sha256"]]
    print(f"{a.issue} 跑完：${sum(r['usd'] for r in mine):.2f}，{(time.time() - t0) / 60:.0f} 分钟；累计 ${led.spent():.2f}")


def cmd_ledger(a) -> None:
    led, by = Ledger(a.work), {}
    for r in led.rows():
        k = (r["kind"], r.get("issue") if r["kind"] == "role" else "", r.get("role", ""), r["model"])
        x = by.setdefault(k, [0, 0.0, 0.0, 0])
        for i, v in enumerate((1, r["usd"], r["secs"], r["waited_secs"])):
            x[i] += v
    for k, (n, usd, secs, wait) in sorted(by.items()):
        print(" ".join(x for x in k if x), f"｜{n} 轮 ${usd:.2f} {secs / 60:.1f} 分钟，等额度 {wait / 60:.0f} 分钟")
    print(f"累计 ${led.spent():.2f} / ${led.cap:.0f}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("freeze", cmd_freeze), ("isolate", cmd_isolate), ("memory", cmd_memory), ("run", cmd_run),
                     ("ledger", cmd_ledger)):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        if name == "freeze":
            continue
        p.add_argument("--work", type=Path, required=True)
        if name in ("isolate", "memory", "run"):
            p.add_argument("--data-dir", type=Path, required=True)
            p.add_argument("--scratch", type=Path, required=True, help="会话目录开在哪（上级目录里不能有项目指令文件）")
        if name == "memory":
            p.add_argument("--jobs", type=int, default=6)
            p.add_argument("--attempts", type=int, default=2, help="答不全时最多问几次；准许再测一次的用 1")
        if name == "run":
            p.add_argument("--issue", required=True)
            p.add_argument("--retry", help="故障中断后重跑的原因")
            p.add_argument("--why", help="换指令后的重跑：原因，写进账和状态（旧输出要先挪走留档）")
            p.add_argument("--released", action="store_true")
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
