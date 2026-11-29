"""初稿重出换单有多常见：读 jczq/daily/*/workbench.jsonl 里的 ticket:<期> 各版，只读。"""
import collections
import glob
import json
import sys

D = ".nutmeg-data"
off = json.load(open(f"{D}/zucai/official-results.json"))
rows = []
for f in sorted(glob.glob(f"{D}/jczq/daily/*/workbench.jsonl")):
    for line in open(f):
        try:
            r = json.loads(line)
        except Exception:
            continue
        oid = r.get("obj_id") or ""
        if not oid.startswith("ticket:261"):
            continue
        p = r.get("payload") or {}
        v = p.get("version") or ""
        if not v.startswith("draft:"):
            continue
        _, ch, rest = v.split(":", 2)
        label = rest.split("@")[0]
        rows.append((oid[7:], ch, label, r["at"], p.get("faces") or {}, p.get("p_all")))


def faces_of(issue):
    s = off.get(issue)
    if not isinstance(s, str):
        return None
    return dict(zip([str(i) for i in range(1, 15)], s.split(), strict=False))


def hits(faces, res):
    h = sum(1 for k, v in faces.items() if res.get(k) in ("3", "1", "0") and res[k] in v)
    # 作废场（* 等）算白得
    void = sum(1 for k in faces if res.get(k) not in ("3", "1", "0"))
    return h + void, len(faces)


want = sys.argv[1:] or ["renjiu:初稿"]
by = collections.defaultdict(list)
for issue, ch, label, at, faces, p in rows:
    by[(issue, f"{ch}:{label}")].append((at, faces, p))

stat = collections.Counter()
detail = []
for (issue, lab), vs in sorted(by.items()):
    if lab not in want:
        continue
    vs.sort(key=lambda x: x[0])
    # 去重：同一票面连续出现只留一次
    uniq = []
    for at, f, p in vs:
        if not uniq or uniq[-1][1] != f:
            uniq.append((at, f, p))
    res = faces_of(issue)
    singles = [frozenset((k, v) for k, v in f.items() if len(v) == 1) for _, f, _ in uniq]
    stat["期"] += 1
    stat["出稿次数"] += len(vs)
    flips = sum(1 for a, b in zip(singles, singles[1:], strict=False) if a != b)
    face_changes = len(uniq) - 1
    stat["票面变过的期"] += face_changes > 0
    stat["单变过的期"] += flips > 0
    stat["单变化次数"] += flips
    first, last = uniq[0], uniq[-1]
    line = f"{issue} {lab} 出稿{len(vs)} 不同票面{len(uniq)} 单变{flips}"
    if res:
        hf, nf = hits(first[1], res)
        hl, nl = hits(last[1], res)
        line += f" | 首版 {hf}/{nf} 末版 {hl}/{nl}"
        if flips:
            stat["单变·有赛果"] += 1
            stat["首版中"] += hf == nf
            stat["末版中"] += hl == nl
            # 换掉的单 vs 换上的单
            for a, b in zip(singles, singles[1:], strict=False):
                for k, v in a - b:
                    stat["换掉的单"] += 1
                    stat["换掉的单开了"] += res.get(k) == v
                for k, v in b - a:
                    stat["换上的单"] += 1
                    stat["换上的单开了"] += res.get(k) == v
    for (at, _f, p), s in zip(uniq, singles, strict=True):
        line += f"\n    {at[5:16]} 单 {''.join(sorted(f'{k}:{v} ' for k, v in s))} P={p}"
    detail.append(line)

print("\n".join(detail))
print()
print(dict(stat))
