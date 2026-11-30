"""五条链路（账务 / 结算 / 审票 / 判决 / 计数）＋样本重建＋现役链路的输出快照。

改了这几条链路上的代码，用它做改前改后的比对：同一份沙盒数据，基线提交与改动后的代码各跑一遍，
两个输出目录 `diff -r`。2026-11-23 项目升级时写的；事故教训在 `docs/sop/INCIDENTS.md`
「改前改后比对」。

做法：
  1. 按 `.agents/skills/verify/SKILL.md` 第 2 节建一份生产数据的沙盒副本 <SB>（只读母本）。
  2. 基线：`git worktree add --detach <目录> <基线提交>`，在那里 `uv sync --extra dev` 后跑
     `.venv/bin/python scripts/chain_snapshot.py --sandbox <SB> --out <输出根> base`
     （基线提交里没有本脚本时，把本文件拷过去跑；它只依赖标准库与 `nutmeg` 命令）。
  3. 改动后的工作区里跑同一条命令，名字换成 new；然后 `diff -r <输出根>/base <输出根>/new`。

每次运行把 <SB> 克隆（APFS 写时复制，秒级）到 <输出根>/run-<名>/.nutmeg-data，全部命令只碰克隆。
语料与样本表的构建脚本按相对路径读 `.nutmeg-data`，所以运行期间会在工作区根放一条指向克隆的
软链，跑完删掉；**只在 git 工作区里跑，不在主树跑**（主树的 `.nutmeg-data` 是生产数据）。

预期会不同的只有时间戳：`encoded_at` / `updated_at`（记分牌）、`captured_at`（运维快照）、
`built_at`（初稿 json，所以只留了哈希）、样本表覆盖报告的构建时刻。审票命令遇到否决退出码是 1、
`rsi verdict` 对未到期或已结账的实验退出码是 1，都是正常输出。

判决那一段先重建语料（不入库的 `experiments/corpus-v2.json`）：缺它时 `rsi grade` 全部报错，
「样本账没变」就成了空转。`rsi-samples.cmp` 里单列冻结行被改写、成员被移除、旧事件前缀是否完好。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

_ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
_ap.add_argument("name", help="这次运行的名字（输出目录名）")
_ap.add_argument("sections", nargs="*",
                 help="只跑某几段：account review settle samples verdict tally live；不给＝全跑")
_ap.add_argument("--sandbox", required=True, type=Path, help="沙盒母本数据根（…/.nutmeg-data）")
_ap.add_argument("--out", required=True, type=Path, help="输出根目录（仓库之外）")
_args = _ap.parse_args()

SB = _args.sandbox.resolve()
REPO = Path.cwd()
OUT = _args.out.resolve() / _args.name
RUN = _args.out.resolve() / f"run-{_args.name}"
R = RUN / ".nutmeg-data"
ONLY = set(_args.sections)

assert (REPO / "nutmeg" / "decision").is_dir(), "在工作区根目录跑"
_git_dir = subprocess.run(["git", "rev-parse", "--git-dir"], cwd=REPO, capture_output=True,
                          text=True, check=True).stdout.strip()
assert "worktrees" in _git_dir, "只在 git 工作区里跑，不在主树（主树的 .nutmeg-data 是生产数据）"
assert REPO not in OUT.parents, "输出根放在仓库之外"

shutil.rmtree(RUN, ignore_errors=True)
RUN.mkdir(parents=True)
subprocess.run(["cp", "-cR", str(SB), str(R)], check=True)
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
TMP = RUN / "tmp"
TMP.mkdir()
# 语料与样本表的构建脚本按相对路径读 .nutmeg-data：在工作区根放一条指向本次克隆的软链
# （只指沙盒克隆，绝不指生产目录），跑完删掉
LINK = REPO / ".nutmeg-data"
assert LINK.is_symlink() or not LINK.exists(), "工作区里已有真的 .nutmeg-data，停下"
LINK.unlink(missing_ok=True)
LINK.symlink_to(R)

ENV = dict(os.environ, NUTMEG_DATA_DIR=str(R), NO_COLOR="1", COLUMNS="220", TERM="dumb")
NUTMEG = str(REPO / ".venv" / "bin" / "nutmeg")
PY = str(REPO / ".venv" / "bin" / "python")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "MISSING"


def run(name: str, *args: str, prog: str = NUTMEG) -> subprocess.CompletedProcess:
    r = subprocess.run([prog, *args], env=ENV, capture_output=True, text=True, cwd=REPO)
    body = r.stdout.replace(str(R), "<R>").replace(str(RUN), "<RUN>")
    err = r.stderr.replace(str(R), "<R>").replace(str(RUN), "<RUN>")
    shown = " ".join(a.replace(str(R), "<R>").replace(str(RUN), "<RUN>") for a in args)
    (OUT / f"{name}.txt").write_text(f"$ {shown}\nexit={r.returncode}\n{body}\n--stderr--\n{err}",
                                     encoding="utf-8")
    return r


def want(section: str) -> bool:
    return not ONLY or section in ONLY


slips = [json.loads(line) for line in (R / "betslips.jsonl").read_text("utf-8").splitlines() if line.strip()]
prizes = json.loads((R / "zucai" / "official-prizes.json").read_text("utf-8"))["issues"]
zucai_issues = sorted({s["issue"] for s in slips if s["channel"] in ("renjiu", "shengfucai")})
dd = ["--data-dir", str(R)]

# ── 账务 ──────────────────────────────────────────────────────────────
if want("account"):
    for m in ("2026-09", "2026-10", "2026-11"):
        run(f"account-month-{m}", "account", "month", "--month", m, *dd)
    run("account-choices", "account", "choices", *dd)
    run("wallet", "wallet", "status", *dd)

# ── 审票 ──────────────────────────────────────────────────────────────
def faces_row(faces: dict) -> str:
    return " ".join(faces.get(str(i), "-") or "-" for i in range(1, 15))


if want("review"):
    for issue in zucai_issues[-12:]:
        plan = []
        for s in slips:
            if s.get("issue") != issue or s["channel"] not in ("renjiu", "shengfucai"):
                continue
            row = faces_row(s["faces"])
            run(f"preview-{s['slip_id']}", "betslip", "preview", "--channel", s["channel"],
                "--placed-at", s["placed_at"][:10], "--faces", row, "--issue", issue,
                "--multiplier", str(s.get("multiplier") or 1), *dd)
            plan.append({"label": s["slip_id"], "channel": s["channel"], "placed_at": s["placed_at"][:10],
                         "faces": row, "issue": issue, "multiplier": s.get("multiplier") or 1})
        pf = TMP / f"plan-{issue}.json"
        pf.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        run(f"preview-set-{issue}", "betslip", "preview-set", "--plan", str(pf), *dd)
    for s in [x for x in slips if x["channel"] == "jczq"][-15:]:
        lf = TMP / f"legs-{s['slip_id']}.json"
        lf.write_text(json.dumps(s["legs"], ensure_ascii=False), encoding="utf-8")
        combo = ",".join(str(c) for c in s.get("combo_sizes") or [1])
        run(f"preview-{s['slip_id']}", "betslip", "preview", "--channel", "jczq",
            "--placed-at", s["placed_at"][:10], "--legs-file", str(lf), "--combo", combo,
            "--multiplier", str(s.get("multiplier") or 1), *dd)

# ── 结算 ──────────────────────────────────────────────────────────────
if want("settle"):
    run("gym-verify", "gym", "verify", *dd)
    run("gym-run-real", "gym", "run", "--policy", "real,zucai_draft", "--from", "2026-09-01",
        "--out", str(TMP / "gym-real"), *dd)
    for f in sorted((TMP / "gym-real").glob("*")) if (TMP / "gym-real").exists() else []:
        (OUT / f"gym-real-{f.name}.sha").write_text(sha(f))
    for issue in zucai_issues[-14:]:
        p = (prizes.get(issue) or {}).get("renjiu", {}).get("stake_amount")
        args = ["retro", "encode", "--issue", issue, *dd]
        if p:
            args += ["--prize-per-note", str(p)]
        run(f"retro-encode-{issue}", *args)
    days = sorted({s["placed_at"][:10] for s in slips if s["channel"] == "jczq"})[-12:]
    for day in days:
        run(f"retro-encode-{day}", "retro", "encode", "--date", day, *dd)
    sb = json.loads((R / "scoreboard.json").read_text("utf-8"))
    (OUT / "scoreboard-after.json").write_text(json.dumps(sb, ensure_ascii=False, indent=1, sort_keys=True),
                                               encoding="utf-8")
    (OUT / "betslips-after.sha").write_text(sha(R / "betslips.jsonl"))

# ── 样本：语料与决策样本表在沙盒上重建 ─────────────────────────────────
def git_show(path: str) -> bytes:
    return subprocess.run(["git", "show", f"HEAD:{path}"], cwd=REPO, capture_output=True,
                          check=True).stdout


if want("samples") or want("verdict"):
    run("corpus-build", "experiments/corpus_build.py", prog=PY)
    corpus = json.loads((REPO / "experiments" / "corpus-v2.json").read_text("utf-8"))
    corpus.pop("built_at", None)
    (OUT / "corpus-v2.sha").write_text(hashlib.sha256(
        json.dumps(corpus, ensure_ascii=False, sort_keys=True).encode()).hexdigest())
if want("samples"):
    run("samples-build", "experiments/decision_samples_build.py", "--to", "2026-11-23", prog=PY)
    built = (REPO / "experiments" / "decision-samples-v1.jsonl").read_bytes()
    committed = git_show("experiments/decision-samples-v1.jsonl")
    nl = bytes([10])
    (OUT / "decision-samples.cmp").write_text(
        "rebuilt " + hashlib.sha256(built).hexdigest() + f" lines={built.count(nl)}" + chr(10)
        + "committed " + hashlib.sha256(committed).hexdigest() + f" lines={committed.count(nl)}"
        + chr(10))
    (OUT / "decision-samples-rebuilt.sha").write_text(hashlib.sha256(built).hexdigest())
    old_rows = [json.loads(x) for x in committed.decode().splitlines() if x.strip()]
    new_rows = [json.loads(x) for x in built.decode().splitlines() if x.strip()]
    diffs: dict[str, int] = {}
    dates: dict[str, int] = {}
    for a, b in zip(old_rows, new_rows, strict=False):
        if a == b:
            continue
        dates[b.get("date", "?")] = dates.get(b.get("date", "?"), 0) + 1
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                diffs[k] = diffs.get(k, 0) + 1
    (OUT / "decision-samples.diff.json").write_text(json.dumps(
        {"rows_differing": sum(dates.values()), "by_date": dict(sorted(dates.items())),
         "by_column": dict(sorted(diffs.items()))}, ensure_ascii=False, indent=1))
    subprocess.run(["git", "checkout", "--", "experiments/decision-samples-v1.jsonl",
                    "experiments/decision-samples-v1.coverage.md"], cwd=REPO, check=True)

# ── 判决 ──────────────────────────────────────────────────────────────
if want("verdict"):
    run("rsi-status", "rsi", "status", *dd)
    samples = TMP / "rsi-samples.json"
    shutil.copy(REPO / "experiments" / "rsi-samples.json", samples)
    all_exps = sorted(p.stem for p in (REPO / "experiments" / "registry").glob("*.json")
                      if not p.stem.startswith("_"))
    # 只判每日闭环实际会判的那几个（已结账的实验生产上不再入样，判了会平白多出入样事件）
    graded = subprocess.run(
        [PY, "-c", "from nutmeg.decision.rsi_loop import GRADED_EXPERIMENTS as G;print(' '.join(G))"],
        env=ENV, capture_output=True, text=True, cwd=REPO, check=True).stdout.split()
    (OUT / "graded-experiments.txt").write_text(" ".join(graded))
    for e in graded:
        run(f"rsi-grade-{e}", "rsi", "grade", "--exp", e, "--samples", str(samples), *dd)
    for e in all_exps:
        run(f"rsi-verdict-{e}", "rsi", "verdict", "--exp", e, *dd)
    run("rsi-status-after", "rsi", "status", *dd)
    before = json.loads((REPO / "experiments" / "rsi-samples.json").read_text("utf-8"))
    after = json.loads(samples.read_text("utf-8"))
    frozen_rows_rewritten = [k for k, v in before["rows"].items() if after["rows"].get(k) != v]
    members_removed = [f"{e}:{m}" for e, d in before["experiments"].items()
                       for m in d["members"] if m not in after["experiments"][e]["members"]]
    new_events = after["events"][len(before["events"]):]
    kinds: dict[str, int] = {}
    for ev in new_events:
        tag = f"{ev.get('exp')}:{ev.get('kind')}:{','.join((ev.get('detail') or {}).get('fields') or [])}"
        kinds[tag] = kinds.get(tag, 0) + 1

    def norm(doc):
        if isinstance(doc, dict):
            return {k: norm(v) for k, v in doc.items() if k not in ("at", "admitted_at", "proof")}
        if isinstance(doc, list):
            return [norm(v) for v in doc]
        return doc

    (OUT / "rsi-samples.cmp").write_text(json.dumps({
        "repo_sha": sha(REPO / "experiments" / "rsi-samples.json"),
        "after_grade_sha_without_timestamps": hashlib.sha256(json.dumps(
            norm(after), ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
        "frozen_rows_rewritten": frozen_rows_rewritten,
        "members_removed": members_removed,
        "old_events_prefix_intact": after["events"][:len(before["events"])] == before["events"],
        "new_events_by_kind": dict(sorted(kinds.items())),
        "rows_before_after": [len(before["rows"]), len(after["rows"])],
    }, ensure_ascii=False, indent=1))
    run("rsi-loop-dry", "rsi", "loop", "--dry-run", *dd)

# ── 计数 ──────────────────────────────────────────────────────────────
if want("tally"):
    run("tally-show", "retro", "tally", "show")
    run("tally-keys", "retro", "tally", "keys")
    for k in ("shape.d0", "licence.k4", "cond.b2.pass", "licence.bottom", "other"):
        run(f"tally-show-{k}", "retro", "tally", "show", "--counter", k)
    ledger = TMP / "issue-tallies.jsonl"
    shutil.copy(REPO / "experiments" / "issue-tallies.jsonl", ledger)
    for issue in ("26162", "26163", "26164", "26165", "26166", "26167", "26168"):
        run(f"tally-auto-{issue}", "retro", "tally", "auto", "--issue", issue,
            "--ledger", str(ledger), "--zucai-dir", str(R / "zucai"))
    (OUT / "issue-tallies.cmp").write_text(
        f"repo {sha(REPO / 'experiments' / 'issue-tallies.jsonl')}\nafter-auto {sha(ledger)}\n")
    shutil.copy(ledger, OUT / "issue-tallies-after-auto.jsonl")

# ── 现役链路（verify 配方）──────────────────────────────────────────
if want("live"):
    day = sorted(p.parent.name for p in (R / "jczq" / "daily").glob("*/jczq-legs-base.json"))[-1]
    run("research-refresh", "research", "refresh", "--day", day, *dd)
    run("research-verdict", "research", "verdict", "--day", day, *dd)
    run("day-brief", "day", "run", "--job", "brief", "--date", day, *dd)
    run("decision-settle", "decision-settle", "--run-date", day, "--output-dir", str(R / "jczq"))
    run("agent-brief", "agent", "brief", *dd)
    run("ops-snapshot", "ops-snapshot", *dd)
    for issue in zucai_issues[-3:]:
        run(f"judgment-draft-{issue}", "judgment", "draft", "--issue", issue, *dd)
        run(f"packet-check-{issue}", "judgment", "packet-check", "--issue", issue, *dd)
        run(f"judgment-recheck-{issue}", "judgment", "recheck", "--issue", issue, *dd)
        for f in sorted((R / "zucai").glob(f"{issue}-draft.*")) + sorted((R / "zucai").glob(f"{issue}-legs-draft-*.json")):
            (OUT / f"{f.name}.sha").write_text(sha(f))

LINK.unlink(missing_ok=True)
print("done", OUT)
