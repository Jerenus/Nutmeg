# ruff: noqa —— 一次性预筛脚本，按当时原样归档
"""盘口走向门（CLV 门）预筛（2026-11-30，Jun 同意跑全量；探索性，不登记、不改规则）。

问题：深研里的哪些字段含有「市场在读判时还没反映、到终盘才反映」的信息？
度量：Δ = 终盘去水概率 − 读判时去水概率（读判时模态面＝热门；另算平局面）。
      单元格效应 = 格内平均 Δ − 格外平均 Δ（两者同一价格源，格内外相减抵掉书商构成差）。
池：decision-samples-v1 里 research.prospective=True、有读判时价、终盘价来源为 closing_odds.* 的行。
推断：按比赛日整簇自助 2000 次，双侧 p；全部格 × 两个目标作为一族做 Benjamini–Hochberg，q<0.10 记「过族」。
      另看开发段（<2026-11-01）与确认段（≥2026-11-01）是否同号。格内外各 ≥30 行才算。
字段与切法在跑之前写定（下面 CELLS），跑完不增删。
用法：uv run python experiments/prescreen/2026-11-30-clv-gate.py
"""
import collections
import json
import random
from pathlib import Path

ROWS = [json.loads(l) for l in open("experiments/decision-samples-v1.jsonl")]
SPLIT = "2026-11-01"


def side_of(face):
    return {"3": "home", "0": "away"}.get(face)


def pool():
    out = []
    for r in ROWS:
        rs = r.get("research") or {}
        rt = (r.get("price_read_time") or {}).get("fair")
        cl = r.get("price_closing") or {}
        if not (rs.get("prospective") and rt and cl.get("fair") and str(cl.get("src", "")).startswith("closing_odds")):
            continue
        fav = max(rt, key=rt.get)
        if fav == "1":
            continue
        out.append(dict(r=r, rs=rs, fav=fav, fs=side_of(fav), ds=side_of("0" if fav == "3" else "3"),
                        d_fav=cl["fair"][fav] - rt[fav], d_draw=cl["fair"]["1"] - rt["1"]))
    return out


def rb(x, k):
    return ((x["rs"].get("rubric") or {}).get(k) or {}).get("answer")


def lq(x, k):
    return (x["rs"].get("license_questions") or {}).get(k)


def side_hit(ans, side):
    return ans in (side, "both")


def fav_absence(x):
    return rb(x, f"F_absence_{x['fs']}") == "yes"


def dog_absence(x):
    return rb(x, f"F_absence_{x['ds']}") == "yes"


def death_fav(x):
    v = (x["rs"].get("death_proofs") or {}).get(x["fav"])
    return isinstance(v, str) and not v.startswith("0/")


def verdict_dog(x):
    v = x["rs"].get("verdict") or ""
    return v.startswith(x["ds"]) if x["ds"] else False


def load_fav_rest(x):
    ld = x["r"].get("load") or {}
    return ((ld.get(x["fs"]) or {}).get("rest_days"))


def rest_diff_fav(x):
    ld = x["r"].get("load") or {}
    a, b = (ld.get(x["fs"]) or {}).get("rest_days"), (ld.get(x["ds"]) or {}).get("rest_days")
    return None if a is None or b is None else a - b


def kappa(x):
    return (((x["r"].get("reader_b") or {}).get("kappa")) or {}).get("kappa")


# (名称, 适用判定 → None 表示该行此字段缺失, 格内判定)
CELLS = [
    ("锚方 fail", lambda x: x["rs"].get("anchor_integrity"), lambda x: x["rs"]["anchor_integrity"] == "fail"),
    ("锚方 双方都伤", lambda x: x["rs"].get("anchor_integrity"), lambda x: x["rs"]["anchor_integrity"] == "symmetric_damage"),
    ("锚方在热门一侧", lambda x: x["rs"].get("anchor_side"), lambda x: x["rs"]["anchor_side"] == x["fs"]),
    ("洞在热门", lambda x: (x["rs"].get("hole") or {}).get("rel"), lambda x: x["rs"]["hole"]["rel"] == "fav"),
    ("洞在热门且研究说未定价", lambda x: (x["rs"].get("hole") or {}).get("rel"), lambda x: x["rs"]["hole"]["rel"] == "fav" and x["rs"]["hole"].get("priced_in") is False),
    ("洞在弱方", lambda x: (x["rs"].get("hole") or {}).get("rel"), lambda x: x["rs"]["hole"]["rel"] == "dog"),
    ("强弱天平：明显（clear）", lambda x: x["rs"].get("verdict"), lambda x: x["rs"]["verdict"].endswith("clear")),
    ("强弱天平：偏向弱方", lambda x: x["rs"].get("verdict"), verdict_dog),
    ("研究表态逆市场", lambda x: x["rs"].get("stance_face"), lambda x: x["rs"]["stance_face"] != x["fav"]),
    ("研究给单", lambda x: x["rs"].get("stance_structure"), lambda x: x["rs"]["stance_structure"] == "single"),
    ("研究给全包", lambda x: x["rs"].get("stance_structure"), lambda x: x["rs"]["stance_structure"] == "full"),
    ("研究第二面是平", lambda x: x["rs"].get("stance_alt"), lambda x: x["rs"]["stance_alt"] == "1"),
    ("市场读法：热门高估", lambda x: x["rs"].get("market_read"), lambda x: x["rs"]["market_read"] == "overpriced"),
    ("信心 ≥3", lambda x: x["rs"].get("confidence"), lambda x: x["rs"]["confidence"] >= 3),
    ("许可问 q1 中轴不齐", lambda x: lq(x, "q1_spine"), lambda x: lq(x, "q1_spine") is False),
    ("许可问 q2 弱方无路线", lambda x: lq(x, "q2_route"), lambda x: lq(x, "q2_route") is False),
    ("许可问 q3a 对手能进球", lambda x: lq(x, "q3a_opponent_scores"), lambda x: lq(x, "q3a_opponent_scores") is True),
    ("许可问 q3b 对手能拿分", lambda x: lq(x, "q3b_opponent_takes_points"), lambda x: lq(x, "q3b_opponent_takes_points") is True),
    ("许可问 q4 有情境旗", lambda x: lq(x, "q4_no_context_flag"), lambda x: lq(x, "q4_no_context_flag") is False),
    ("热门面有死亡证据", lambda x: x["rs"].get("death_proofs"), death_fav),
    ("有方向旗", lambda x: x["rs"].get("directional_flags") is not None or None, lambda x: bool(x["rs"].get("directional_flags"))),
    ("方向旗：锚方护盾缺失", lambda x: x["rs"].get("directional_flags") is not None or None, lambda x: any(f and f[0] == "anchor_shield_out" for f in x["rs"].get("directional_flags") or [])),
    ("有无方向旗", lambda x: x["rs"].get("nondirectional_flags") is not None or None, lambda x: bool(x["rs"].get("nondirectional_flags"))),
    ("更衣室动荡旗", lambda x: x["rs"].get("nondirectional_flags") is not None or None, lambda x: "dressing_room_turmoil" in (x["rs"].get("nondirectional_flags") or [])),
    ("两头不稳旗", lambda x: x["rs"].get("nondirectional_flags") is not None or None, lambda x: "two_way_instability" in (x["rs"].get("nondirectional_flags") or [])),
    ("翻车标签 弱", lambda x: x["rs"].get("upset_label"), lambda x: x["rs"]["upset_label"] == "weak"),
    ("翻车标签 强", lambda x: x["rs"].get("upset_label"), lambda x: x["rs"]["upset_label"] == "strong"),
    ("弱方路线 ≥2 条", lambda x: x["rs"].get("underdog_routes") is not None or None, lambda x: len(x["rs"].get("underdog_routes") or []) >= 2),
    ("rubric 热门有缺阵", lambda x: rb(x, f"F_absence_{x['fs']}"), fav_absence),
    ("rubric 弱方有缺阵", lambda x: rb(x, f"F_absence_{x['ds']}"), dog_absence),
    ("rubric 热门有停赛", lambda x: rb(x, "F_suspension"), lambda x: side_hit(rb(x, "F_suspension"), x["fs"])),
    ("rubric 热门轮换", lambda x: rb(x, "F_rotation"), lambda x: side_hit(rb(x, "F_rotation"), x["fs"])),
    ("rubric 热门换门将", lambda x: rb(x, "F_goalkeeper"), lambda x: side_hit(rb(x, "F_goalkeeper"), x["fs"])),
    ("rubric 热门有其他事件", lambda x: rb(x, "O_other_event"), lambda x: side_hit(rb(x, "O_other_event"), x["fs"])),
    ("rubric 弱方有其他事件", lambda x: rb(x, "O_other_event"), lambda x: side_hit(rb(x, "O_other_event"), x["ds"])),
    ("rubric 中轴不完整", lambda x: rb(x, "S_spine_intact"), lambda x: rb(x, "S_spine_intact") == "no"),
    ("rubric 弱方有路线", lambda x: rb(x, "S_underdog_path"), lambda x: rb(x, "S_underdog_path") == "yes"),
    ("rubric 崩塌候选", lambda x: rb(x, "S_crash_candidate"), lambda x: rb(x, "S_crash_candidate") == "yes"),
    ("rubric 市场高估热门", lambda x: rb(x, "M_market_read"), lambda x: rb(x, "M_market_read") == "overpriced_fav"),
    ("rubric 弃权 ≥2 题", lambda x: x["rs"].get("rubric_abstain_n"), lambda x: x["rs"]["rubric_abstain_n"] >= 2),
    ("前提纠正 ≥2 条", lambda x: x["rs"].get("premise_corrections_n"), lambda x: x["rs"]["premise_corrections_n"] >= 2),
    ("读者 B 一致性 κ<0.8", kappa, lambda x: kappa(x) < 0.8),
    ("热门休息 ≤3 天", load_fav_rest, lambda x: load_fav_rest(x) <= 3),
    ("热门比弱方少休 ≥2 天", rest_diff_fav, lambda x: rest_diff_fav(x) <= -2),
    ("rubric 平局模式", lambda x: rb(x, "S_draw_mode"), lambda x: rb(x, "S_draw_mode") == "yes"),
]


def boot_diff(items, B=2000, seed=11):
    by = collections.defaultdict(list)
    for d, inc, v in items:
        by[d].append((inc, v))
    days = list(by)

    def stat(sample_days):
        si = ci = so = co = 0.0
        for d in sample_days:
            for inc, v in by[d]:
                if inc:
                    si += v; ci += 1
                else:
                    so += v; co += 1
        return None if ci == 0 or co == 0 else si / ci - so / co

    pt = stat(days)
    rng = random.Random(seed)
    bs = [s for s in (stat([rng.choice(days) for _ in days]) for _ in range(B)) if s is not None]
    bs.sort()
    p = 2 * min(sum(1 for s in bs if s <= 0), sum(1 for s in bs if s >= 0)) / len(bs)
    return pt, bs[int(0.025 * len(bs))], bs[int(0.975 * len(bs))], min(p, 1.0)


def main():
    P = pool()
    print(f"池 {len(P)} 行，{len({x['r']['date'] for x in P})} 个比赛日")
    res = []
    for name, has, cell in CELLS:
        rows = [x for x in P if has(x) is not None]
        inc = [cell(x) for x in rows]
        n_in, n_out = sum(inc), len(inc) - sum(inc)
        if n_in < 30 or n_out < 30:
            res.append(dict(cell=name, n_in=n_in, n_out=n_out, skipped=True))
            continue
        for tgt in ("d_fav", "d_draw"):
            items = [(x["r"]["date"], c, x[tgt]) for x, c in zip(rows, inc)]
            pt, lo, hi, p = boot_diff(items)
            dev = [(d, c, v) for d, c, v in items if d < SPLIT]
            con = [(d, c, v) for d, c, v in items if d >= SPLIT]
            sd = [boot_diff(s, B=400)[0] if sum(c for _, c, _ in s) >= 10 and sum(1 - c for _, c, _ in s) >= 10 else None for s in (dev, con)]
            res.append(dict(cell=name, target="热门" if tgt == "d_fav" else "平局", n_in=n_in, n_out=n_out,
                            eff_pp=pt * 100, ci=[lo * 100, hi * 100], p=p,
                            dev_pp=None if sd[0] is None else sd[0] * 100, con_pp=None if sd[1] is None else sd[1] * 100))
    tested = [r for r in res if not r.get("skipped")]
    m = len(tested)
    for rank, r in enumerate(sorted(tested, key=lambda r: r["p"]), 1):
        r["bh"] = r["p"] * m / rank
    # 单调化
    prev = 1.0
    for r in sorted(tested, key=lambda r: -r["p"]):
        prev = min(prev, r["bh"]); r["q"] = prev
    for r in tested:
        r["same_sign"] = r["dev_pp"] is not None and r["con_pp"] is not None and (r["dev_pp"] > 0) == (r["con_pp"] > 0)
    out = Path("experiments/prescreen/2026-11-30-clv-gate.json")
    out.write_text(json.dumps(dict(pool=len(P), tests=m, rows=res), ensure_ascii=False, indent=1), "utf-8")
    print(f"检验 {m} 个（{len(CELLS)} 个字段 × 2 个目标，跳过 n<30 的格）")
    for r in sorted(tested, key=lambda r: r["p"])[:20]:
        flag = "过族" if r["q"] < 0.10 else ""
        print(f"{r['cell']:<18} {r['target']} 格内 {r['n_in']:>3}/{r['n_in'] + r['n_out']} 效应 {r['eff_pp']:+.2f}pp "
              f"[{r['ci'][0]:+.2f},{r['ci'][1]:+.2f}] p={r['p']:.3f} q={r['q']:.2f} 开发 {r['dev_pp'] if r['dev_pp'] is None else round(r['dev_pp'], 2)} "
              f"确认 {r['con_pp'] if r['con_pp'] is None else round(r['con_pp'], 2)} {'同号' if r['same_sign'] else '异号/缺'} {flag}")
    print("跳过：", [(r["cell"], r["n_in"]) for r in res if r.get("skipped")])


if __name__ == "__main__":
    main()
