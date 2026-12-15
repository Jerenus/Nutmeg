# ruff: noqa: E501
"""进球彩专题（2026-12-15）· 把 analysis.json / calibration.json / timing.json / example-26263.json 排成报告用的 Markdown 表。
只排版，不算新数（报告里的数一律出自这里）。

    uv run python -I experiments/jqc_topic/report_tables.py --data <.nutmeg-data> > tables.md
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

NAMES = {"R1": "R1 每队按边际挑格（复式）", "R2": "R2 联合概率最优复式", "T1": "T1 概率最高 K 注（单式）",
         "E2": "E2 概率前 8K 里期望回报最高 K 注（单式，事前定）", "Z2": "Z2 概率前 8K 里 0 球格最多 K 注（事后）",
         "R2E": "R2E 期望回报最优复式（命中率≥R2 一半，事后）", "E2r": "E2 反向切分（事后）", "R2Er": "R2E 反向切分（事后）"}


def ci(x):
    return "—" if not x else f"{x[1]:.2f} [{x[0]:.2f}, {x[2]:.2f}]"


def money(x):
    return "—" if x is None else f"¥{x:,.0f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    a = ap.parse_args()
    d = a.data / "analytics" / "jqc-topic-2026-12-15"
    an = json.loads((d / "analysis.json").read_text("utf-8"))
    cal = json.loads((d / "calibration.json").read_text("utf-8"))
    tm = json.loads((d / "timing.json").read_text("utf-8"))
    ex = json.loads((d / "example-26263.json").read_text("utf-8"))
    w = print

    w("## T1 奖金与中奖频率（官方开奖历史）\n")
    for tag in ("2019起", "2024起"):
        w(f"**{tag}**\n")
        w("| 玩法 | 期数 | 单注奖金 p10 / p25 / 中位 / p75 / p90 | 空奖率 | 销量中位 | 大众每注中奖率中位（≈ 1/N） | 奖金≥10 万占比 | 奖金≤5 千占比 |")
        w("|---|---|---|---|---|---|---|---|")
        for g in an["prizes"][tag]:
            pq = g["prize_quantiles"]
            w(f"| {g['label']} | {g['n']} | {money(pq['p10'])} / {money(pq['p25'])} / **{money(pq['p50'])}** / {money(pq['p75'])} / {money(pq['p90'])} | "
              f"{g['empty_rate'] * 100:.1f}% | {money(g['sales_median'])} | 1/{g['crowd_one_in_median']:,} | {g['share_prize_ge_100k'] * 100:.0f}% | {g['share_prize_le_5k'] * 100:.0f}% |")
        sd = an["prizes"][tag + "_sameday"]
        w(f"\n同日开奖配对：进球彩单注 > 任九单注 {sd['jqc_gt_rj'][0]}/{sd['jqc_gt_rj'][1]} 期；> 胜负彩一等 {sd['jqc_gt_sfc1'][0]}/{sd['jqc_gt_sfc1'][1]} 期。\n")

    r = an["rules_in_data"]
    w("## T2 规则在数据里的样子\n")
    pr = r["payout_first_total_over_sales_no_pool_in"]
    w(f"- 一等奖总额 ÷ 销量（无滚入的期，n={pr['n']}）：p1 {pr['p1']:.4f}、中位 {pr['p50']:.4f}、p99 {pr['p99']:.4f}")
    w(f"- 单注奖金达到 500 万封顶的期：{r['notes_at_cap']}；历史最高单注 {money(r['max_amount'])}")
    w(f"- 有「一等奖派奖」奖级的期：{r['promo_issues']}（2022、2025 两轮派奖活动）")
    sw = r["sale_window_hours_last300"]
    w(f"- 近 300 期销售窗口（开售→停售）小时：p10 {sw['p10']:.0f}、中位 {sw['p50']:.0f}、p90 {sw['p90']:.0f}；停售钟点 {r['sale_end_clock_last300']}")
    g = tm["hours_first_known_kickoff_minus_sale_end"]
    w(f"- 近 {tm['issues_considered']} 期中能认出开球时间的 {tm['issues_with_some_kickoff']} 期：第一场（已认出的）开球 − 停售，小时 p5 {g['5']}、p25 {g['25']}、中位 {g['50']}、p75 {g['75']}、p95 {g['95']}；不到 1 小时的占 {tm['share_gap_lt_1h'] * 100:.0f}%")
    w("\n| 年 | 期数 | 空奖 | 有滚入 | 有作废格 | 派奖 |\n|---|---|---|---|---|---|")
    for y, c in r["by_year"].items():
        if y >= "2016":
            w(f"| {y} | {c.get('issues', 0)} | {c.get('empty', 0)} | {c.get('rollover_in', 0)} | {c.get('void_cell', 0)} | {c.get('promo', 0)} |")
    ro = an["rollover"]
    w(f"\n滚存：有滚入且有销量的期 {ro['issues_with_pool_in_and_sales']}；整期回报（0.64 + 滚入÷销量）> 1 的期 {len(ro['overall_return_gt_1'])}："
      f"{[(x['issue'], x['overall_return']) for x in ro['overall_return_gt_1']]}；最高 {ro['max_overall_return']}；2023 起有滚入的期 {ro['since_2023']}，最近三次 "
      f"{[(x['issue'], x['overall_return']) for x in ro['last_pool_in']]}。\n")

    w("## T3 校准（football-data 全部本地赛季，非收盘均价）\n")
    for tag in ("pre", "close"):
        c = cal[tag]
        w(f"- {'非收盘' if tag == 'pre' else '收盘'}：n={c['n']}（训练 {c['n_train']} / 检验 {c['n_test']}，切点 {cal['split']}）；检验段 16 格对数损失 M0 {c['test_logloss']['M0']:.5f}、M1 {c['test_logloss']['M1']:.5f}、M2 {c['test_logloss']['M2']:.5f}；"
          f"M2−M0 {c['diff_ci95']['M2-M0'][1]:+.5f} [{c['diff_ci95']['M2-M0'][0]:+.5f}, {c['diff_ci95']['M2-M0'][2]:+.5f}]，M1−M0 {c['diff_ci95']['M1-M0'][1]:+.5f} [{c['diff_ci95']['M1-M0'][0]:+.5f}, {c['diff_ci95']['M1-M0'][2]:+.5f}]")
    w(f"- 选用：**{cal['choice']}**（规则：{cal['choice_rule']}）")
    w("\n检验段每类格：M0 预测 / M2 预测 / 实际\n\n| 格 | M0 | M2 | 实际 |\n|---|---|---|---|")
    for k, v in cal["pre"]["test_per_type"].items():
        w(f"| {k} | {v['M0_pred']:.3f} | {v['M2_pred']:.3f} | {v['obs']:.3f} |")
    w("\n训练段校正表 C（行＝主队 0/1/2/3+，列＝客队；实际 ÷ 独立泊松）：")
    for row in cal["pre"]["C_train"]:
        w(f"`{'  '.join(f'{x:.3f}' for x in row)}`  ")

    j = an["join"]
    w(f"\n## T4 对上赛前概率的期\n\n{j['n']} 期（{j['by_year']}）；场的来源 {j['match_sources']}；检验段（{j['test_from']} 起）{j['n_test']} 期。"
      f"开出组合的模型概率中位 {an['realized_combo']['P_quantiles']['p50']:.1e}（p10 {an['realized_combo']['P_quantiles']['p10']:.1e}，p90 {an['realized_combo']['P_quantiles']['p90']:.1e}），"
      f"在 65,536 个组合里的名次中位 {an['realized_combo']['rank_quantiles']['p50']:,.0f}（p25 {an['realized_combo']['rank_quantiles']['p25']:,.0f}，p75 {an['realized_combo']['rank_quantiles']['p75']:,.0f}）。\n")

    c = an["crowd"]
    w("## T5 大众模型（share ∝ P^b · exp(θ·格类型个数)）\n")
    w(f"- 训练段 {c['n_train']} 期拟合：b = {c['b']}；exp(θ)（相对 0 球格）：" + "、".join(f"{k} {2.718281828 ** v:.2f}" for k, v in c["theta"].items()))
    w(f"- 反向（检验段拟合）：b = {c['reverse_fit_on_test']['b']}；θ " + "、".join(f"{k} {v}" for k, v in c["reverse_fit_on_test"]["theta"].items()))
    w(f"- 检验段 {c['n_test']} 期：log 占比 R² {c['test_r2']}（只用「大众＝模型概率」时 {c['test_r2_crowd_eq_model']}）；残差均值 {c['test_resid_mean']}、标准差 {c['test_resid_sd']}")
    lp = c["log_P_minus_log_share"]
    w(f"- 开出组合上 P ÷ 大众占比 的均值 {lp['mean_P_over_share']}（n={lp['n']}）；按模型概率把钱摊到全部组合要回本需 ≥ {lp['need_for_proportional_breakeven']}")
    rm = c["realized_return_multiple"]
    w(f"- 开出组合的「0.64×P/占比」：中位 {rm['all']['p50']:.2f}、p25 {rm['all']['p25']:.2f}、p75 {rm['all']['p75']:.2f}；≥1 的占 {rm['share_ge_1'] * 100:.0f}%")
    w("\n按开出组合里 0 球格个数：\n\n| 0 球格个数 | 期数 | 0.64×P/占比 中位 | 均值 |\n|---|---|---|---|")
    for z, v in c["by_zero_cells"].items():
        w(f"| {z} | {v['n']} | {v['median_mult']:.2f} | {v['mean_mult']:.2f} |")
    w("\n按开出组合的模型概率三分位：\n\n| 段 | 期数 | 中位 | 均值 |\n|---|---|---|---|")
    for k, v in c["by_P_tercile"].items():
        w(f"| {k} | {v['n']} | {v['median_mult']:.2f} | {v['mean_mult']:.2f} |")

    w("\n## T6 回放（每期同样注数；奖金＝官方一等奖单注；税后＝单注过万扣 20%）\n")
    for K in ("100", "192", "400"):
        w(f"**{K} 注（¥{int(K) * 2}）**\n")
        w("| 策略 | 段 | 期数 | 模型命中率 | 命中期 | 税前回报 [95%] | 税后回报 [95%] | 去掉最大一注 | 命中时单注中位 | 模型期望回报（事前） |")
        w("|---|---|---|---|---|---|---|---|---|---|")
        for key, v in an["replay"][K].items():
            name, seg = key.split("|")
            if name == "E1":
                continue
            segcn = {"all": "全部", "train": "2020–24", "test": "2025–26", "y2026": "2026"}[seg]
            evp = "—" if v["ev_pred_mean"] is None else f"{v['ev_pred_mean']:.2f}"
            w(f"| {NAMES.get(name, name)} | {segcn} | {v['issues']} | {v['model_hit_mean'] * 100:.1f}% | {v['hits']} | {ci(v['return_pretax'])} | {ci(v['return_aftertax'])} | "
              f"{v['return_drop_top1']:.2f} | {money(v['median_prize_when_hit'])} | {evp} |")
        w("")
    e1 = an["replay"]["192"]["E1|test"]
    w(f"E1（纯按期望回报挑 192 注，事前定）：检验段 {e1['issues']} 期模型命中率 {e1['model_hit_mean'] * 100:.2f}%、命中 {e1['hits']} 期——挑到的全是几乎不会开的组合，作废。\n")

    w("## T7 同预算三玩法（2026 年同期；胜负彩 / 任九用 26035–26184 的市场价）\n")
    w("| 预算上限 | 玩法 | 期数 | 平均注数 | 模型命中率 | 命中期 | 税前回报 [95%] | 税后回报 | 命中时奖金中位 |\n|---|---|---|---|---|---|---|---|---|")
    for K in ("100", "192", "400"):
        for nm in ("R2", "T1"):
            v = an["replay"][K][f"{nm}|y2026"]
            w(f"| ¥{int(K) * 2} | 进球彩 {nm} | {v['issues']} | {v['avg_notes']} | {v['model_hit_mean'] * 100:.1f}% | {v['hits']} | {ci(v['return_pretax'])} | {ci(v['return_aftertax'])} | {money(v['median_prize_when_hit'])} |")
        for g in ("任九", "胜负彩"):
            v = an["sfc_rj_same_budget"][f"{g}|{K}"]
            w(f"| ¥{int(K) * 2} | {g} | {v['issues']} | {v['avg_notes']} | {v['model_hit_mean'] * 100:.1f}% | {v['hits']} | {ci(v['return_pretax'])} | {ci(v['return_aftertax'])} | {money(v['median_won_when_hit'])} |")

    w("\n## T8 Jun 的 7 张票\n")
    w("| 期 | 金额 | 对阵（官方 90 分钟比分） | 选格 | 开奖 | 中几格 | 错在 | 模型 8 中 | 7 中 | 6 中 | 同注数 R2 命中率 | 模型期望回报 Jun / R2 / R2E |")
    w("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for t in an["jun"]:
        faces = " ".join(t["faces"][str(k)] for k in range(1, 9))
        miss = "；".join(f"{m['team']} 选{m['picked']} 开{m['actual']}" for m in t.get("missed", []))
        mo = t["model"]
        w(f"| {t['issue']} | ¥{t['stake']} | {'<br>'.join(t['matches'])} | {faces} | {' '.join(t['draw'])} | {t['correct_cells']}/8 | {miss} | {mo['p_hit8'] * 100:.2f}% | {mo['p7'] * 100:.1f}% | {mo['p6'] * 100:.1f}% | {t['alt']['R2_p'] * 100:.2f}% | {t.get('ev_model_jun')} / {t.get('ev_model_R2')} / {t['alt'].get('R2E_ev')} |")
    s = an["jun_summary"]
    w(f"\n合计 ¥{s['stake']}；7 张「8 格全中」模型概率之和 {s['sum_p_hit8']}（≈ 期望中 {s['sum_p_hit8']:.2f} 次）；「中 6 或 7 格」概率之和 {s['sum_p_6_or_7']}（≈ 期望 {s['sum_p_6_or_7']:.1f} 次），实际中格数 {s['realized_correct']}。")
    w(f"所选格在该队四格里的名次（1＝最可能）：{s['picked_cell_rank_counts']}；含 0 球格的队位 {s['team_slots_including_0']}/{s['team_slots']}。Jun 票命中率 ÷ 同注数 R2：{s['ratio_p_vs_R2']}。\n")

    w("## T9 26263 示例（192 注）\n")
    w(f"λ（主, 客）：{ex['lams']}；来源 {ex['meta']['src']}\n")
    w("| 场 | 主队 0/1/2/3+ | 客队 0/1/2/3+ | 联合最可能三格 |\n|---|---|---|---|")
    for k, (m, pm) in enumerate(zip(ex["meta"]["matches"], ex["per_match"], strict=True)):
        w(f"| {k + 1} {m} | {' / '.join(f'{x * 100:.0f}' for x in pm['home'])} | {' / '.join(f'{x * 100:.0f}' for x in pm['away'])} | {'  '.join(f'{a} {b * 100:.0f}%' for a, b in pm['joint_top3'])} |")
    w("\n| 票 | 选格（主·客，按场） | 注数 | 命中率 | 7 中 | 6 中 | 模型期望回报 | 26263 中没中 |\n|---|---|---|---|---|---|---|---|")
    for nm, t in ex["tickets"].items():
        sets = t.get("sets") or f"单式（平均每注 0 球格 {t.get('avg_zero_cells')}）"
        p7 = "—" if "p_7" not in t else f"{t['p_7'] * 100:.1f}%"
        p6 = "—" if "p_6" not in t else f"{t['p_6'] * 100:.1f}%"
        hit = "中" if t["hit"] else "没中"
        w(f"| {NAMES.get(nm, nm)} | {sets} | {t['notes']} | {t['p_hit'] * 100:.2f}% | {p7} | {p6} | {t['ev_model']} | {hit} |")
    rz = ex["realized"]
    w(f"\n开奖 {rz['cells']}：模型概率 {rz['P']:.2e}，名次 {rz['rank']:,}/65,536；大众模型预测占比 {rz['share_hat']:.2e}，实际占比 {rz['share_actual']:.2e}；"
      f"官方 {ex['meta']['count']:.0f} 注中、单注 ¥{ex['meta']['amount']:,.0f}，销量 ¥{ex['meta']['sales']:,.0f}。")
    w(f"E2 前 10 注：{ex['tickets']['E2']['first10']}")


if __name__ == "__main__":
    main()
