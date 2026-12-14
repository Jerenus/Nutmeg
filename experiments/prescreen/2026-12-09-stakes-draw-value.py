# ruff: noqa —— 一次性预筛脚本，按当时原样归档
"""欧战联赛阶段战意指标（平局价值、摆幅）预筛（2026-12-09，Jun 同意量一次；探索性，不登记、不改规则）。

问题：12-08 给 26180 期加的「战意层」（晋级模拟得出的平局价值与摆幅）在收盘价之外有没有剩余信息？
      量出来有 → 升成展示项；没有 → 砍掉。只量，不改规则、不进决策层。

定义（照 `.nutmeg-data/zucai/26180-stakes-tools/` 的 sim.py 与 stakes.py，不另起定义）：
  强度模型＝Davidson 三项式，P(主)∝e^{s_h+h}、P(客)∝e^{s_a}、P(平)∝ν·e^{(s_h+h+s_a)/2}；
    用该赛季此前各轮赛果（每场权重 0.15）、此前各轮市场去水概率（每场权重 1）、当轮市场去水概率（每场权重 1）拟合，
    s 带岭惩罚 0.02。当轮有市场价的场用市场价，其余场与后续各轮用模型概率。
  模拟＝以当轮开赛前的积分榜（用此前各轮赛果自己复算）为起点，把当轮与后续各轮踢 400,000 次；
    同分按净胜球（胜场净胜 1/2/3/4 球＝0.50/0.29/0.13/0.08）、再按随机数与此前进球数排。
  目标 target＝该队进前 24 的概率 <97% 时看「前 24」，否则看「前 8」。
  摆幅 swing＝P(目标|本场胜) − P(目标|本场负)，百分点，取一位小数。
  平局价值 draw_value＝(P(目标|平) − P(目标|负)) / (P(目标|胜) − P(目标|负))，取两位小数；摆幅 ≤2 个百分点时不定义。

池：36 队联赛阶段赛制的欧冠与欧联，每季第 5–8 轮。2024-25、2025-26 全部；2026-27 只收 2026-12-09 12:00 UTC 之前踢完的
    （欧冠第 5 轮、12-08 的第 6 轮 9 场；欧联第 5 轮）。欧协联不进池。
    每场要有 90 分钟赛果与真实市场的三项去水概率（按比例归一）；拿不到真实市场价的场不进池，不用模型概率顶替。
    两个历史赛季第 5–8 轮有真实赔率的场不足八成 → 停，报「数据拿不到」，只给 2026-27 的样本不足读数。

市场价来源（跑数之前写定的先后顺序）：
  2024-25、2025-26：公开赛事接口单场摘要里的 Bet 365 赛前胜平负（preMatchFullTimeResult*，分数赔率，赛前最后一档）；
    没有时退到同一摘要里非滚球书商的胜平负（moneyLine）。
  2026-27：12-08 那一轮用 26180-packet.json 的 rows[].market（足彩 14 场）与 12-08 竞彩板 legs-base 的 fair（另 2 场）；
    其余用样本表 decision-samples-v1 的 belief.market（系统冻结时的市场价，早于收盘数小时）；都没有时退到上面的摘要赔率。

格子（五个，2026-12-09 跑数之前写定，跑完不增删、不改阈值）：
  A 双方平值都 ≥0.50                              → 实际平局率 − 市场平局概率均值
  B 至少一方平值 ≥0.50（含 A）                     → 同上
  C 双方平值都 <0.35                              → 同上（预期方向为负）
  D 摆幅不对称：大的一方 ≥ 小的一方的 2 倍且两者差 ≥20 个百分点 → 摆幅大的一方的实际胜率 − 市场给它的胜率
  E 一方摆幅 <10 个百分点而对手摆幅 ≥20           → 无所求一方的实际胜率 − 市场给它的胜率（预期方向为负）
  口径细节（同样跑前写定）：阈值比的是展示值（平值两位小数、摆幅一位小数）；平值不定义的一方既不算 ≥0.50 也不算 <0.35；
    D、E 里两队摆幅相等时不入格。

推断：按「赛季×赛事×轮次」整簇自助 2000 次（固定种子），取 95% 百分位区间与双侧 p；
      五格作为一族做 Benjamini–Hochberg（m 恒为 5），q<0.10 记「过族」；格内 ≥30 场才算数，不足的照报 n 并标「样本不足」。
      另报每格在各赛季的符号（该赛季格内 ≥5 场才算一个符号；至少两个赛季有符号且全部同号才记「各季同号」）。
判定（跑前写定）：某格 n≥30、过族、各季同号 → 「值得升成展示项」；否则 → 「没过」。
整体对照：全池市场平局概率的校准（实际平局率 − 市场均值），连同主胜、客胜一起报，以免把联赛阶段整体的偏差记到格子头上。
附读（不进判定，跑前写定）：(a) 平局格 A/B/C 的「格内平局残差 − 格外平局残差」及其自助区间；
      (b) 2026-27 的场把比较用的市场价换成样本表 price_closing.fair（终盘）时各格的点估计。
跑后追加（2026-12-09 看到第一遍结果之后加的，写在输出的 posthoc 段；不进判定、不进族、五格与阈值一个没动）：
      (1) 同一价格来源在第 1–4 轮的校准，用来分辨「价格来源本身偏」与「后四轮平局少」；
      (2) B 格「格内 − 格外」逐赛季，以及剔掉提出假说的那一簇（12-08 的 9 场）之后的读数。

用法：uv run --with scipy python experiments/prescreen/2026-12-09-stakes-draw-value.py [--stage data|sim|full]
      原始下载默认放会话草稿目录，可用环境变量 STAKES_RAW 改；目录里已有的文件不重取。
"""
import collections
import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
RAW = Path(os.environ.get(
    "STAKES_RAW",
    "/private/tmp/claude-501/-Users-jz71-Projects-Nutmeg/87c1fb0f-47b1-4e49-a804-26f8e830b3ce/scratchpad/stakes_prescreen/raw"))
OUT = Path(__file__).with_suffix(".json")
STAGE = sys.argv[sys.argv.index("--stage") + 1] if "--stage" in sys.argv else "full"

BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
LEAGUES = {"欧冠": "uefa.champions", "欧联": "uefa.europa"}
SEASONS = (2024, 2025, 2026)
SEASON_NAME = {2024: "2024-25", 2025: "2025-26", 2026: "2026-27"}
CUTOFF = "2026-12-09T12:00"          # 此后开球的场一律当未踢
N_SIMS = 400_000
RES_W, LAM = 0.15, 0.02
MARGIN_P = np.array([0.50, 0.29, 0.13, 0.08])
BOOT_B, BOOT_SEED = 2000, 20261209
MIN_N, MIN_SEASON_N, Q_PASS = 30, 5, 0.10

# ---------------------------------------------------------------- 格子（跑前写定）


def _dv_ge(x, thr):
    return x is not None and x >= thr


def _dv_lt(x, thr):
    return x is not None and x < thr


def cell_a(r):
    return ("draw", None) if _dv_ge(r["h"]["dv"], 0.50) and _dv_ge(r["a"]["dv"], 0.50) else None


def cell_b(r):
    return ("draw", None) if _dv_ge(r["h"]["dv"], 0.50) or _dv_ge(r["a"]["dv"], 0.50) else None


def cell_c(r):
    return ("draw", None) if _dv_lt(r["h"]["dv"], 0.35) and _dv_lt(r["a"]["dv"], 0.35) else None


def cell_d(r):
    sh, sa = r["h"]["swing"], r["a"]["swing"]
    if sh == sa:
        return None
    big, small, side = (sh, sa, "h") if sh > sa else (sa, sh, "a")
    return ("win", side) if big >= 2 * small and big - small >= 20 else None


def cell_e(r):
    sh, sa = r["h"]["swing"], r["a"]["swing"]
    if sh < 10 and sa >= 20:
        return ("win", "h")
    if sa < 10 and sh >= 20:
        return ("win", "a")
    return None


CELLS = [
    ("A 双方平值都≥0.50", cell_a, "实际平局率 − 市场平局概率", None),
    ("B 至少一方平值≥0.50", cell_b, "实际平局率 − 市场平局概率", None),
    ("C 双方平值都<0.35", cell_c, "实际平局率 − 市场平局概率", "负"),
    ("D 摆幅不对称（≥2 倍且差≥20）", cell_d, "摆幅大一方实际胜率 − 市场胜率", None),
    ("E 一方摆幅<10、对手≥20", cell_e, "无所求一方实际胜率 − 市场胜率", "负"),
]

# ---------------------------------------------------------------- 取数（已有文件不重取）
_client = None


def _get(url):
    global _client
    import httpx
    if _client is None:
        _client = httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r = _client.get(url)
    if r.status_code == 403:
        raise SystemExit(f"403，停止，不连续重试：{url}")
    r.raise_for_status()
    time.sleep(0.25)
    return r.json()


def scoreboard(lg, day):
    p = RAW / f"sb_{lg}_{day.isoformat()}.json"
    if p.exists():
        return json.loads(p.read_text())
    d = _get(f"{BASE}/{lg}/scoreboard?dates={day.strftime('%Y%m%d')}&limit=100")
    p.write_text(json.dumps(d))
    return d


def summary(lg, eid):
    p = RAW / f"sum_{lg}_{eid}.json"
    if p.exists():
        return json.loads(p.read_text())
    s = _get(f"{BASE}/{lg}/summary?event={eid}")
    s = {"header": s.get("header"), "odds": s.get("odds"), "pickcenter": s.get("pickcenter"), "hasOdds": s.get("hasOdds")}
    p.write_text(json.dumps(s))
    return s


def api_standings(lg, season):
    """接口积分榜（历史赛季为终榜，本季为当前榜）→ {队名: (场次, 积分, 净胜球)}；只用来和自己复算的积分对账。"""
    p = RAW / f"standings_{lg}_{season}.json"
    if p.exists():
        doc = json.loads(p.read_text())
    else:
        doc = _get(f"https://site.api.espn.com/apis/v2/sports/soccer/{lg}/standings?season={season}")
        p.write_text(json.dumps(doc))
    out = {}
    for child in doc.get("children") or [doc]:
        for e in (child.get("standings") or {}).get("entries", []):
            st = {s["name"]: s.get("value") for s in e["stats"]}
            out[e["team"]["displayName"]] = (int(st["gamesPlayed"]), int(st["points"]), int(st["pointDifferential"]))
    return out


def league_phase_events(lg, season):
    days = [date(season, 9, 1) + timedelta(days=i) for i in range((date(season + 1, 2, 1) - date(season, 9, 1)).days)]
    evs = {}
    for d in (x for x in days if x.weekday() in (1, 2, 3)):
        for e in scoreboard(lg, d).get("events", []):
            if (e.get("season") or {}).get("slug") == "league-phase":
                evs[e["id"]] = e
    if len(evs) != 144:                       # 周二到周四没取齐才补其余日子
        for d in (x for x in days if x.weekday() not in (1, 2, 3)):
            for e in scoreboard(lg, d).get("events", []):
                if (e.get("season") or {}).get("slug") == "league-phase":
                    evs[e["id"]] = e
    out = []
    for e in evs.values():
        c = e["competitions"][0]
        h = next(x for x in c["competitors"] if x["homeAway"] == "home")
        a = next(x for x in c["competitors"] if x["homeAway"] == "away")
        st = c["status"]["type"]
        out.append(dict(id=e["id"], date=e["date"], home=h["team"]["displayName"], away=a["team"]["displayName"],
                        hs=int(h.get("score") or 0), as_=int(a.get("score") or 0), status=st.get("name"),
                        done=bool(st.get("completed")) and e["date"] < CUTOFF))
    return sorted(out, key=lambda x: (x["date"], x["id"]))


def assign_rounds(evs, tag):
    """同一比赛周＝同一轮；每轮应为 18 场、36 队各一场。"""
    weeks = collections.defaultdict(list)
    for e in evs:
        weeks[date.fromisoformat(e["date"][:10]).isocalendar()[:2]].append(e)
    assert len(weeks) == 8, (tag, {k: len(v) for k, v in weeks.items()})
    for rnd, wk in enumerate(sorted(weeks), 1):
        ms = weeks[wk]
        assert len(ms) == 18 and len({t for m in ms for t in (m["home"], m["away"])}) == 36, (tag, rnd, len(ms))
        for m in ms:
            m["round"] = rnd


# ---------------------------------------------------------------- 市场价
def _frac(s):
    s = str(s).strip().upper()
    if s in ("EVS", "EVEN", "EVENS"):
        return 2.0
    a, b = s.split("/")
    return float(a) / float(b) + 1.0


def _american(x):
    x = float(x)
    if x == 0:
        raise ValueError
    return 1 + x / 100 if x > 0 else 1 + 100 / (-x)


def _devig(dec):
    inv = np.array([1 / d for d in dec])
    over = inv.sum()
    if not (1.0 <= over <= 1.30) or min(dec) <= 1.0:
        return None
    return inv / over


def summary_price(s):
    """→ (去水概率[主,平,客], 来源名) 或 None。先 Bet 365 赛前档，再非滚球书商 moneyLine。"""
    odds = s.get("odds") or []
    for o in odds:
        name = (o.get("provider") or {}).get("name") or ""
        to = (o.get("bettingOdds") or {}).get("teamOdds") or {}
        try:
            dec = [_frac(to[k]["value"]) for k in
                   ("preMatchFullTimeResultHome", "preMatchFullTimeResultDraw", "preMatchFullTimeResultAway")]
        except (KeyError, ValueError, ZeroDivisionError, TypeError):
            continue
        q = _devig(dec)
        if q is not None:
            return q, f"{name} 赛前档"
    for o in odds:
        name = (o.get("provider") or {}).get("name") or ""
        if "live" in name.lower():
            continue
        try:
            dec = [_american((o.get("homeTeamOdds") or {})["moneyLine"]), _american((o.get("drawOdds") or {})["moneyLine"]),
                   _american((o.get("awayTeamOdds") or {})["moneyLine"])]
        except (KeyError, ValueError, TypeError):
            continue
        q = _devig(dec)
        if q is not None:
            return q, f"{name} moneyLine"
    return None


# 2026-27 中文队名 → 接口队名（欧冠部分抄 sim.py 的 ZH 字典；欧联部分补全）
ZH = {"LASK林茨": "LASK Linz", "林茨": "LASK Linz", "利物浦": "Liverpool", "加拉塔": "Galatasaray", "加拉塔萨": "Galatasaray",
      "博德": "Bodo/Glimt", "博德闪耀": "Bodo/Glimt", "国际米兰": "Internazionale", "国米": "Internazionale",
      "埃因霍温": "PSV Eindhoven", "埃因霍": "PSV Eindhoven", "多特蒙德": "Borussia Dortmund", "多特": "Borussia Dortmund",
      "巴萨": "Barcelona", "巴黎圣曼": "Paris Saint-Germain", "日尔曼": "Paris Saint-Germain",
      "布拉迪": "Slovan Bratislava", "布拉迪斯": "Slovan Bratislava", "布鲁日": "Club Brugge", "拜仁": "Bayern Munich",
      "斯图加": "VfB Stuttgart", "斯图加特": "VfB Stuttgart", "斯拉维": "Slavia Prague", "斯拉维亚": "Slavia Prague",
      "曼城": "Manchester City", "曼彻斯特城": "Manchester City", "曼联": "Manchester United", "朗斯": "Lens",
      "比利亚雷": "Villarreal", "波尔图": "FC Porto", "皇马": "Real Madrid", "科莫": "Como", "维京": "Viking FK",
      "维拉": "Aston Villa", "罗马": "AS Roma", "莱比锡红牛": "RB Leipzig", "莱红牛": "RB Leipzig", "萨巴赫": "Sabah FK",
      "贝蒂斯": "Real Betis", "费内巴": "Fenerbahce", "费内巴切": "Fenerbahce", "费耶诺": "Feyenoord Rotterdam",
      "费耶诺德": "Feyenoord Rotterdam", "那不勒": "Napoli", "那不勒斯": "Napoli", "里尔": "Lille", "里斯本": "Sporting CP",
      "阿森纳": "Arsenal", "雅典AEK": "AEK Athens", "马竞": "Atlético Madrid", "马竞技": "Atlético Madrid",
      "矿工": "Shakhtar Donetsk", "顿涅茨克矿工": "Shakhtar Donetsk"}
ZH_UEL = {"AC米兰": "AC Milan", "Ferencvarosi TC": "Ferencvaros", "费伦茨": "Ferencvaros", "亚拉腊": "Ararat-Armenia",
          "伯恩茅斯": "AFC Bournemouth", "克里特": "OFI Crete", "凯尔特": "Celtic", "凯尔特人": "Celtic",
          "利勒斯": "Lillestrom", "利勒斯特": "Lillestrom", "勒沃库森": "Bayer Leverkusen",
          "圣吉尔联合": "Union St.-Gilloise", "圣吉联合": "Union St.-Gilloise", "塞尔塔": "Celta Vigo",
          "奈梅亨": "NEC Nijmegen", "奥林匹": "Olympiacos", "奥林匹亚": "Olympiacos", "奥莫尼": "Omonia Nicosia",
          "奥莫尼亚": "Omonia Nicosia", "安德莱": "Anderlecht", "尤文": "Juventus", "尤文图斯": "Juventus",
          "布拉格": "Sparta Prague", "布斯巴达": "Sparta Prague", "托林斯": "Torreense", "本菲卡": "Benfica",
          "格风暴": "SK Sturm Graz", "桑德兰": "Sunderland", "比亚韦": "Jagiellonia Bialystok", "比尔森": "Viktoria Plzen",
          "水晶宫": "Crystal Palace", "波兹南": "Lech Poznan", "皇家社会": "Real Sociedad", "索斯基": "Levski Sofia",
          "萨尔茨堡": "RB Salzburg", "萨茨堡": "RB Salzburg", "萨格勒": "Dinamo Zagreb", "萨迪纳摩": "Dinamo Zagreb",
          "贝西克": "Besiktas", "贝西克塔": "Besiktas", "采列": "NK Celje", "里昂": "Lyon", "阿尔克": "AZ Alkmaar",
          "阿尔克马": "AZ Alkmaar", "雷恩": "Stade Rennais", "霍芬海姆": "TSG Hoffenheim", "马赛": "Marseille"}
ZNO = {"Viking FK": 1, "Aston Villa": 2, "Barcelona": 3, "Bayern Munich": 4, "Manchester United": 5, "Napoli": 6,
       "AS Roma": 7, "Real Betis": 8, "Borussia Dortmund": 9, "Lens": 10, "Liverpool": 11, "LASK Linz": 12,
       "PSV Eindhoven": 13, "VfB Stuttgart": 14}
JC_1208 = {"Villarreal": "比利亚雷", "AEK Athens": "雅典AEK"}


def project_prices_2026():
    """→ {(赛事, 主, 客): {"q": 去水概率, "src": 来源, "alt": 终盘去水概率或 None}}，队名为接口队名。"""
    out, unmapped = {}, collections.Counter()
    for line in open(REPO / "experiments/decision-samples-v1.jsonl"):
        r = json.loads(line)
        comp = {"欧冠": "欧冠", "欧罗巴": "欧联"}.get(r.get("competition"))
        if not comp or not ("2026-09-01" <= r["date"] <= "2026-12-31"):
            continue
        zh = ZH if comp == "欧冠" else ZH_UEL
        h, a = zh.get(r["home"]), zh.get(r["away"])
        mk = (r.get("belief") or {}).get("market")
        if not h or not a:
            unmapped[(comp, r["home"] if not h else r["away"])] += 1
            continue
        if not mk:
            continue
        q = np.array([mk["3"], mk["1"], mk["0"]], float)
        cl = (r.get("price_closing") or {}).get("fair")
        alt = None if not cl else np.array([cl["3"], cl["1"], cl["0"]], float)
        prev = out.get((comp, h, a))
        out[(comp, h, a)] = {"q": q / q.sum(), "src": "样本表 belief.market",
                             "alt": alt / alt.sum() if alt is not None else (prev or {}).get("alt")}
    packet = json.loads((REPO / ".nutmeg-data/zucai/26180-packet.json").read_text())["rows"]
    legs = json.loads((REPO / ".nutmeg-data/zucai/26180-legs-base.json").read_text())["legs"]
    pk = {int(r["no"]): r["market"] for r in packet}
    jc = json.loads((REPO / ".nutmeg-data/jczq/daily/2026-12-08/jczq-legs-base.json").read_text())["legs"]
    jc_by_home = {leg["home_team"]: leg["fair"] for leg in jc.values()}
    r6 = {}
    for home, no in ZNO.items():
        assert ZH[legs[str(no)]["name"].split("-")[0]] == home, (no, legs[str(no)]["name"])
        q = np.array([pk[no]["3"], pk[no]["1"], pk[no]["0"]], float)
        r6[home] = {"q": q / q.sum(), "src": "26180-packet rows[].market"}
    for home, zh_home in JC_1208.items():
        f = jc_by_home[zh_home]
        q = np.array([f["home"], f["draw"], f["away"]], float)
        r6[home] = {"q": q / q.sum(), "src": "12-08 竞彩板 legs-base fair"}
    return out, r6, unmapped


# ---------------------------------------------------------------- 强度模型与模拟（照 sim.py）
def probs(s, hfa, lognu, h, a):
    sh, sa = s[h] + hfa, s[a]
    eh, ea, ed = np.exp(sh), np.exp(sa), np.exp(lognu + (sh + sa) / 2)
    z = eh + ea + ed
    return np.stack([eh / z, ed / z, ea / z], axis=-1)


def fit_strength(T, results, priced):
    """results: [(h, a, 赛果 0/1/2)]；priced: [(h, a, 去水概率)]。"""
    from scipy.optimize import minimize
    ph = np.array([m[0] for m in results], int); pa = np.array([m[1] for m in results], int)
    po = np.array([m[2] for m in results], int)
    mh = np.array([m[0] for m in priced], int); ma = np.array([m[1] for m in priced], int)
    mq = np.stack([m[2] for m in priced]) if priced else np.zeros((0, 3))

    def loss(x):
        s, hfa, lognu = x[:T], x[T], x[T + 1]
        val = 0.0
        if len(po):
            val += RES_W * np.log(probs(s, hfa, lognu, ph, pa)[np.arange(len(po)), po]).sum()
        if len(mq):
            val += (mq * np.log(probs(s, hfa, lognu, mh, ma))).sum()
        return -val + LAM * (s ** 2).sum()

    res = minimize(loss, np.zeros(T + 2), method="L-BFGS-B")
    s, hfa, lognu = res.x[:T], res.x[T], res.x[T + 1]
    err = np.abs(probs(s, hfa, lognu, mh, ma) - mq) if len(mq) else np.zeros((1, 3))
    return s, hfa, lognu, float(100 * err.mean()), float(100 * err.max())


def simulate(T, pts0, gd0, gf0, matches, cur_round, seed):
    """matches: [{"round", "h", "a", "p"}]（当轮与后续各轮）。→ 每队的前 8 / 前 24 概率与按当轮 胜/平/负 的条件概率。"""
    rng = np.random.default_rng(seed)
    N = N_SIMS
    pts = np.tile(np.array(pts0), (N, 1)).astype(np.int32)
    gd = np.tile(np.array(gd0), (N, 1)).astype(np.int32)
    outcomes = {}
    for m in matches:
        u = rng.random(N)
        o = np.where(u < m["p"][0], 0, np.where(u < m["p"][0] + m["p"][1], 1, 2)).astype(np.int8)
        mg = rng.choice(np.array([1, 2, 3, 4]), size=N, p=MARGIN_P)
        pts[:, m["h"]] += np.where(o == 0, 3, np.where(o == 1, 1, 0))
        pts[:, m["a"]] += np.where(o == 2, 3, np.where(o == 1, 1, 0))
        d = np.where(o == 0, mg, np.where(o == 2, -mg, 0))
        gd[:, m["h"]] += d
        gd[:, m["a"]] -= d
        if m["round"] == cur_round:
            outcomes[m["h"]] = o
            outcomes[m["a"]] = 2 - o
    score = pts * 1000.0 + gd + rng.random((N, T)) * 0.5 + np.array(gf0) * 0.001
    order = np.argsort(-score, axis=1)
    rank = np.empty_like(order)
    rank[np.arange(N)[:, None], order] = np.arange(1, T + 1)
    rows = []
    for i in range(T):
        r = rank[:, i]
        row = {"top8": float((r <= 8).mean()), "top24": float((r <= 24).mean())}
        o = outcomes[i]
        for k, name in ((0, "W"), (1, "D"), (2, "L")):
            sel = o == k
            n = int(sel.sum())
            row[f"n_{name}"] = n
            row[f"top8_{name}"] = float((r[sel] <= 8).mean()) if n else float("nan")
            row[f"top24_{name}"] = float((r[sel] <= 24).mean()) if n else float("nan")
        rows.append(row)
    return rows


def stakes_cell(r):
    """照 stakes.py 的 cell()：目标、摆幅（百分点，一位小数）、平值（两位小数）。"""
    tgt = "top24" if r["top24"] < 0.97 else "top8"
    w, d, l = r[f"{tgt}_W"], r[f"{tgt}_D"], r[f"{tgt}_L"]
    swing = w - l
    dv = (d - l) / swing if swing > 0.02 else None
    pc = lambda x: round(100 * x, 1)
    return {"target": "前8" if tgt == "top8" else "前24", "top8": pc(r["top8"]), "top24": pc(r["top24"]),
            "W": pc(w), "D": pc(d), "L": pc(l), "swing": pc(swing), "dv": None if dv is None else round(dv, 2)}


# ---------------------------------------------------------------- 推断
def boot_mean(items, clusters, rng_idx):
    """items: [(簇, 残差)] → 点估计、95% 区间、双侧 p。"""
    ci = {k: i for i, k in enumerate(clusters)}
    S = np.zeros(len(clusters)); n = np.zeros(len(clusters))
    for k, v in items:
        S[ci[k]] += v; n[ci[k]] += 1
    if n.sum() == 0:
        return None
    s, m = S[rng_idx].sum(1), n[rng_idx].sum(1)
    bs = s[m > 0] / m[m > 0]
    p = min(1.0, 2 * min(float((bs <= 0).mean()), float((bs >= 0).mean())))
    return float(S.sum() / n.sum()), float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5)), p


def boot_diff(items, clusters, rng_idx):
    """items: [(簇, 是否格内, 残差)] → 格内均值 − 格外均值、95% 区间、双侧 p。"""
    ci = {k: i for i, k in enumerate(clusters)}
    Si = np.zeros(len(clusters)); ni = np.zeros(len(clusters)); So = np.zeros(len(clusters)); no = np.zeros(len(clusters))
    for k, inc, v in items:
        if inc:
            Si[ci[k]] += v; ni[ci[k]] += 1
        else:
            So[ci[k]] += v; no[ci[k]] += 1
    if ni.sum() == 0 or no.sum() == 0:
        return None
    a, b, c, d = Si[rng_idx].sum(1), ni[rng_idx].sum(1), So[rng_idx].sum(1), no[rng_idx].sum(1)
    ok = (b > 0) & (d > 0)
    bs = a[ok] / b[ok] - c[ok] / d[ok]
    p = min(1.0, 2 * min(float((bs <= 0).mean()), float((bs >= 0).mean())))
    return float(Si.sum() / ni.sum() - So.sum() / no.sum()), float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5)), p


def bh(ps):
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    q = [None] * m
    prev = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        prev = min(prev, ps[i] * m / rank)
        q[i] = prev
    return q


# ---------------------------------------------------------------- 主流程
def main():
    RAW.mkdir(parents=True, exist_ok=True)
    proj, r6_2026, unmapped = project_prices_2026()
    if unmapped:
        print("样本表里没对上接口队名的中文名：", dict(unmapped))
    pool, coverage, clusters_meta, checks = [], [], [], []
    early = []          # 第 1–4 轮（不进池）：只给跑后追加的数据质量诊断用
    src_counter = collections.Counter()
    for season in SEASONS:
        for comp, lg in LEAGUES.items():
            tag = f"{SEASON_NAME[season]} {comp}"
            evs = league_phase_events(lg, season)
            assert len(evs) == 144, (tag, len(evs))
            assign_rounds(evs, tag)
            teams = sorted({t for e in evs for t in (e["home"], e["away"])})
            assert len(teams) == 36, (tag, len(teams))
            idx = {t: i for i, t in enumerate(teams)}
            # 市场价
            for e in evs:
                e["q"], e["src"], e["alt"] = None, None, None
                if season == 2026:
                    key = (comp, e["home"], e["away"])
                    if comp == "欧冠" and e["round"] == 6 and e["home"] in r6_2026:
                        e["q"], e["src"] = r6_2026[e["home"]]["q"], r6_2026[e["home"]]["src"]
                        e["alt"] = (proj.get(key) or {}).get("alt")
                    elif key in proj:
                        e["q"], e["src"], e["alt"] = proj[key]["q"], proj[key]["src"], proj[key]["alt"]
                if e["q"] is None and e["done"]:
                    got = summary_price(summary(lg, e["id"]))
                    if got:
                        e["q"], e["src"] = got
                e["o"] = None if not e["done"] else (0 if e["hs"] > e["as_"] else 1 if e["hs"] == e["as_"] else 2)
            if season == 2026:      # 样本表里对上队名的行应当都能落到一场联赛阶段比赛上
                fx = {(e["home"], e["away"]) for e in evs}
                stray = [k for k in proj if k[0] == comp and (k[1], k[2]) not in fx]
                checks.append(dict(tag=f"{tag} 样本表对场", matched=sum(1 for k in proj if k[0] == comp) - len(stray),
                                   stray=[f"{k[1]} v {k[2]}" for k in stray]))
            for rnd in range(1, 9):
                ms = [e for e in evs if e["round"] == rnd]
                coverage.append(dict(season=SEASON_NAME[season], comp=comp, round=rnd, matches=len(ms),
                                     played=sum(e["done"] for e in ms),
                                     priced_played=sum(1 for e in ms if e["done"] and e["q"] is not None)))
            for e in evs:
                if e["done"] and e["round"] >= 5:
                    src_counter[(SEASON_NAME[season], comp, e["src"] or "无真实市场价")] += 1
                if e["done"] and e["round"] <= 4 and e["q"] is not None:
                    early.append(dict(cluster=f"{SEASON_NAME[season]}|{comp}|R{e['round']}", season=SEASON_NAME[season],
                                      comp=comp, o=e["o"], q=[float(x) for x in e["q"]]))
            statuses = collections.Counter(e["status"] for e in evs)
            # 用全部已踢赛果复算积分，和接口积分榜对账
            mine = {t: [0, 0, 0] for t in teams}
            for e in evs:
                if e["done"]:
                    mine[e["home"]][0] += 1; mine[e["away"]][0] += 1
                    mine[e["home"]][1] += (3, 1, 0)[e["o"]]; mine[e["away"]][1] += (0, 1, 3)[e["o"]]
                    mine[e["home"]][2] += e["hs"] - e["as_"]; mine[e["away"]][2] += e["as_"] - e["hs"]
            api = api_standings(lg, season)
            bad = [t for t in teams if tuple(mine[t]) != api.get(t)]
            checks.append(dict(tag=tag, statuses=dict(statuses), standings_match=f"{36 - len(bad)}/36",
                               standings_mismatch=[(t, mine[t], api.get(t)) for t in bad][:8]))
            if STAGE == "data":
                continue
            for rnd in range(5, 9):
                cur = [e for e in evs if e["round"] == rnd]
                if not any(e["done"] for e in cur):
                    continue
                prior = [e for e in evs if e["round"] < rnd]
                assert all(e["done"] for e in prior), (tag, rnd, "此前各轮有未踢的场")
                pts0, gd0, gf0 = [0] * 36, [0] * 36, [0] * 36
                for e in prior:
                    h, a = idx[e["home"]], idx[e["away"]]
                    pts0[h] += (3, 1, 0)[e["o"]]; pts0[a] += (0, 1, 3)[e["o"]]
                    gd0[h] += e["hs"] - e["as_"]; gd0[a] += e["as_"] - e["hs"]
                    gf0[h] += e["hs"]; gf0[a] += e["as_"]
                results = [(idx[e["home"]], idx[e["away"]], e["o"]) for e in prior]
                priced = [(idx[e["home"]], idx[e["away"]], e["q"]) for e in prior + cur if e["q"] is not None]
                s, hfa, lognu, fit_mean, fit_max = fit_strength(36, results, priced)
                matches = []
                for e in (x for x in evs if x["round"] >= rnd):
                    h, a = idx[e["home"]], idx[e["away"]]
                    if e["round"] == rnd and e["q"] is not None:
                        p = e["q"]
                    else:
                        p = probs(s, hfa, lognu, np.array([h]), np.array([a]))[0]
                    matches.append({"round": e["round"], "h": h, "a": a, "p": p / p.sum()})
                sim = simulate(36, pts0, gd0, gf0, matches, rnd, seed=season * 1000 + rnd * 10 + list(LEAGUES).index(comp))
                ckey = f"{SEASON_NAME[season]}|{comp}|R{rnd}"
                n_pool = 0
                for e in cur:
                    if not (e["done"] and e["q"] is not None):
                        continue
                    h, a = idx[e["home"]], idx[e["away"]]
                    pool.append(dict(cluster=ckey, season=SEASON_NAME[season], comp=comp, round=rnd, date=e["date"],
                                     home=e["home"], away=e["away"], score=f"{e['hs']}-{e['as_']}", o=e["o"],
                                     q=[round(float(x), 4) for x in e["q"]], src=e["src"],
                                     alt=None if e["alt"] is None else [round(float(x), 4) for x in e["alt"]],
                                     pts=[pts0[h], pts0[a]], h=stakes_cell(sim[h]), a=stakes_cell(sim[a])))
                    n_pool += 1
                clusters_meta.append(dict(cluster=ckey, pool=n_pool, priced_for_fit=len(priced), hfa=round(float(hfa), 3),
                                          nu=round(float(np.exp(lognu)), 3), fit_mean_abs_pp=round(fit_mean, 2),
                                          fit_max_abs_pp=round(fit_max, 2)))
                print(f"{ckey}: 入池 {n_pool} 场，拟合用价 {len(priced)} 场，hfa={hfa:.3f} nu={np.exp(lognu):.3f} "
                      f"市场拟合平均|差| {fit_mean:.1f}pp")
                if season == 2026 and comp == "欧冠" and rnd == 6:
                    ref = json.loads((REPO / ".nutmeg-data/zucai/26180-stakes.json").read_text())["teams"]
                    diffs = []
                    for t in ref:
                        mine = sim[idx[t["team"]]]
                        assert pts0[idx[t["team"]]] == t["pts"] and gd0[idx[t["team"]]] == t["gd"], t["team"]
                        for k in ("top8", "top24", "top8_W", "top8_D", "top8_L", "top24_W", "top24_D", "top24_L"):
                            diffs.append(abs(mine[k] - t[k]))
                    checks.append(dict(tag="与 26180-stakes.json 对账（2026-27 欧冠第 6 轮，36 队 × 8 个概率）",
                                       mean_abs_pp=round(100 * float(np.mean(diffs)), 2),
                                       max_abs_pp=round(100 * float(np.max(diffs)), 2)))
                    print("  与 26180-stakes.json 对账：平均|差| %.2fpp 最大 %.2fpp" % (100 * np.mean(diffs), 100 * np.max(diffs)))

    # ---- 覆盖率 ----
    cov = collections.OrderedDict()
    for c in coverage:
        if c["round"] < 5:
            continue
        k = (c["season"], c["comp"])
        cov.setdefault(k, dict(season=c["season"], comp=c["comp"], scheduled=0, played=0, priced=0))
        cov[k]["scheduled"] += c["matches"]; cov[k]["played"] += c["played"]; cov[k]["priced"] += c["priced_played"]
    hist_played = sum(v["played"] for k, v in cov.items() if k[0] != "2026-27")
    hist_priced = sum(v["priced"] for k, v in cov.items() if k[0] != "2026-27")
    hist_cov = hist_priced / hist_played if hist_played else 0.0
    print("\n第 5–8 轮覆盖：")
    for v in cov.values():
        print(f"  {v['season']} {v['comp']}: 排定 {v['scheduled']}，已踢 {v['played']}，有真实市场价 {v['priced']}")
    print(f"  两个历史赛季有真实赔率的比例 {hist_priced}/{hist_played} = {hist_cov:.1%}")
    print("  来源计数：", {" / ".join(k): v for k, v in sorted(src_counter.items())})
    early_cov = [c for c in coverage if c["round"] < 5]
    print("  第 1–4 轮（只供拟合）有价场数：", sum(c["priced_played"] for c in early_cov), "/",
          sum(c["played"] for c in early_cov))
    for c in checks:
        print("  核对：", c)
    if STAGE == "data":
        return
    data_ok = hist_cov >= 0.80
    if not data_ok:
        print("历史两季覆盖不足八成：按事前约定，只用 2026-27 的场给样本不足读数")
        pool = [r for r in pool if r["season"] == "2026-27"]

    # ---- 格子 ----
    clusters = sorted({r["cluster"] for r in pool})
    rng_idx = np.random.default_rng(BOOT_SEED).integers(0, len(clusters), size=(BOOT_B, len(clusters)))
    print(f"\n池 {len(pool)} 场，{len(clusters)} 簇")
    if STAGE == "sim":
        for name, fn, _, _ in CELLS:
            print(f"  {name}: 格内 {sum(1 for r in pool if fn(r))} 场")
        dvs = [x["dv"] for r in pool for x in (r["h"], r["a"])]
        sws = [x["swing"] for r in pool for x in (r["h"], r["a"])]
        print("  平值不定义的队次", sum(v is None for v in dvs), "/", len(dvs), "；摆幅分位 10/50/90：",
              [round(float(v), 1) for v in np.percentile(sws, [10, 50, 90])])
        return

    def resid(r, hit, alt=False):
        q = r["alt"] if alt and r["alt"] is not None else r["q"]
        kind, side = hit
        if kind == "draw":
            return (1.0 if r["o"] == 1 else 0.0) - q[1], q[1], 1.0 if r["o"] == 1 else 0.0
        won = (r["o"] == 0) if side == "h" else (r["o"] == 2)
        p = q[0] if side == "h" else q[2]
        return (1.0 if won else 0.0) - p, p, 1.0 if won else 0.0

    results = []
    for name, fn, metric, expect in CELLS:
        hits = [(r, fn(r)) for r in pool]
        inc = [(r, h) for r, h in hits if h]
        n = len(inc)
        row = dict(cell=name, metric=metric, expected_sign=expect, n=n)
        if n:
            rs = [resid(r, h) for r, h in inc]
            pt, lo, hi, p = boot_mean([(r["cluster"], x[0]) for (r, _), x in zip(inc, rs)], clusters, rng_idx)
            row.update(actual_rate=round(float(np.mean([x[2] for x in rs])), 4),
                       market_mean=round(float(np.mean([x[1] for x in rs])), 4),
                       eff_pp=round(100 * pt, 2), ci95_pp=[round(100 * lo, 2), round(100 * hi, 2)], p=round(p, 4))
            seasons = {}
            for sn in SEASON_NAME.values():
                v = [resid(r, h)[0] for r, h in inc if r["season"] == sn]
                seasons[sn] = dict(n=len(v), eff_pp=None if not v else round(100 * float(np.mean(v)), 2),
                                   counted=len(v) >= MIN_SEASON_N)
            row["by_season"] = seasons
            signs = [np.sign(v["eff_pp"]) for v in seasons.values() if v["counted"]]
            row["seasons_same_sign"] = bool(len(signs) >= 2 and all(s == signs[0] and s != 0 for s in signs))
            row["by_comp"] = {c: dict(n=sum(1 for r, _ in inc if r["comp"] == c),
                                      eff_pp=(lambda v: None if not v else round(100 * float(np.mean(v)), 2))(
                                          [resid(r, h)[0] for r, h in inc if r["comp"] == c])) for c in LEAGUES}
            # 附读 (a)：格内 − 格外的平局残差（只对平局格 A/B/C；胜率格没有自然的格外参照）
            if inc[0][1][0] == "draw":
                items = [(r["cluster"], bool(h), resid(r, ("draw", None))[0]) for r, h in hits]
                d = boot_diff(items, clusters, rng_idx)
                outs = [resid(r, ("draw", None)) for r, h in hits if not h]
                row["supp_in_minus_out"] = None if d is None else dict(
                    n_out=len(hits) - n, out_actual_rate=round(float(np.mean([x[2] for x in outs])), 4),
                    out_market_mean=round(float(np.mean([x[1] for x in outs])), 4), eff_pp=round(100 * d[0], 2),
                    ci95_pp=[round(100 * d[1], 2), round(100 * d[2], 2)], p=round(d[3], 4))
            # 附读 (b)：2026-27 换终盘价
            n_alt = sum(1 for r, _ in inc if r["alt"] is not None)
            row["supp_closing_2026"] = dict(n_swapped=n_alt,
                                            eff_pp=round(100 * float(np.mean([resid(r, h, alt=True)[0] for r, h in inc])), 2))
        results.append(row)
    ps = [r["p"] if r["n"] else 1.0 for r in results]
    for r, q in zip(results, bh(ps)):
        r["q"] = round(q, 4)
        r["enough_n"] = r["n"] >= MIN_N
        r["pass_family"] = bool(r["n"] and q < Q_PASS)
        ok = r["enough_n"] and r["pass_family"] and r.get("seasons_same_sign", False)
        r["verdict"] = "值得升成展示项" if ok else ("没过（样本不足）" if not r["enough_n"] else "没过")
        if not data_ok:
            r["verdict"] = "没过（数据拿不到，样本不足）"

    # ---- 整体校准 ----
    def calib(rows, k):
        return boot_mean([(r["cluster"], (1.0 if r["o"] == k else 0.0) - r["q"][k]) for r in rows], clusters, rng_idx)

    overall = {}
    for k, nm in ((0, "主胜"), (1, "平"), (2, "客胜")):
        pt, lo, hi, p = calib(pool, k)
        overall[nm] = dict(n=len(pool), actual=round(float(np.mean([r["o"] == k for r in pool])), 4),
                           market_mean=round(float(np.mean([r["q"][k] for r in pool])), 4),
                           eff_pp=round(100 * pt, 2), ci95_pp=[round(100 * lo, 2), round(100 * hi, 2)], p=round(p, 4))
    draw_by = {}
    for label, key in (("season", "season"), ("comp", "comp"), ("round", "round")):
        for v in sorted({r[key] for r in pool}, key=str):
            sub = [r for r in pool if r[key] == v]
            draw_by[f"{label}={v}"] = dict(n=len(sub), actual=round(float(np.mean([r["o"] == 1 for r in sub])), 4),
                                           market_mean=round(float(np.mean([r["q"][1] for r in sub])), 4),
                                           eff_pp=round(100 * float(np.mean([(r["o"] == 1) - r["q"][1] for r in sub])), 2))

    # ---- 跑后追加的诊断（2026-12-09 看到第一遍结果之后加的；不进判定、不进族、不改上面任何一格）----
    # (1) 同一价格来源在第 1–4 轮的校准：分辨「价格来源本身偏」与「后四轮平局少」
    # (2) B 格「格内 − 格外」逐赛季，以及剔掉提出假说的那一簇（2026-27 欧冠第 6 轮，12-08 的 9 场）之后的读数
    eclusters = sorted({r["cluster"] for r in early})
    eidx = np.random.default_rng(BOOT_SEED + 1).integers(0, len(eclusters), size=(BOOT_B, len(eclusters)))
    early_cal = {}
    for k, nm in ((0, "主胜"), (1, "平"), (2, "客胜")):
        pt, lo, hi, p = boot_mean([(r["cluster"], (1.0 if r["o"] == k else 0.0) - r["q"][k]) for r in early], eclusters, eidx)
        early_cal[nm] = dict(n=len(early), actual=round(float(np.mean([r["o"] == k for r in early])), 4),
                             market_mean=round(float(np.mean([r["q"][k] for r in early])), 4),
                             eff_pp=round(100 * pt, 2), ci95_pp=[round(100 * lo, 2), round(100 * hi, 2)], p=round(p, 4))
    early_draw_by_season = {}
    for sn in SEASON_NAME.values():
        sub = [r for r in early if r["season"] == sn]
        early_draw_by_season[sn] = dict(n=len(sub), actual=round(float(np.mean([r["o"] == 1 for r in sub])), 4),
                                        market_mean=round(float(np.mean([r["q"][1] for r in sub])), 4),
                                        eff_pp=round(100 * float(np.mean([(r["o"] == 1) - r["q"][1] for r in sub])), 2))

    def b_split(rows):
        vin = [resid(r, ("draw", None))[0] for r in rows if cell_b(r)]
        vout = [resid(r, ("draw", None))[0] for r in rows if not cell_b(r)]
        m = lambda v: None if not v else round(100 * float(np.mean(v)), 2)
        return dict(n_in=len(vin), n_out=len(vout), in_pp=m(vin), out_pp=m(vout),
                    diff_pp=None if not vin or not vout else round(m(vin) - m(vout), 2))

    b_by_season = {sn: b_split([r for r in pool if r["season"] == sn]) for sn in SEASON_NAME.values()}
    HYP = "2026-27|欧冠|R6"
    pool_x = [r for r in pool if r["cluster"] != HYP]
    cl_x = [c for c in clusters if c != HYP]
    xidx = np.random.default_rng(BOOT_SEED + 2).integers(0, len(cl_x), size=(BOOT_B, len(cl_x)))
    bx = boot_mean([(r["cluster"], resid(r, ("draw", None))[0]) for r in pool_x if cell_b(r)], cl_x, xidx)
    bxd = boot_diff([(r["cluster"], bool(cell_b(r)), resid(r, ("draw", None))[0]) for r in pool_x], cl_x, xidx)
    posthoc = dict(
        note="跑后追加，不进判定：看到第一遍结果之后加的两项诊断",
        rounds_1_4_calibration=early_cal, rounds_1_4_draw_by_season=early_draw_by_season,
        cell_b_in_minus_out_by_season=b_by_season,
        cell_b_excluding_hypothesis_cluster=dict(
            excluded=HYP, n_in=sum(1 for r in pool_x if cell_b(r)),
            eff_pp=round(100 * bx[0], 2), ci95_pp=[round(100 * bx[1], 2), round(100 * bx[2], 2)], p=round(bx[3], 4),
            in_minus_out_pp=round(100 * bxd[0], 2),
            in_minus_out_ci95_pp=[round(100 * bxd[1], 2), round(100 * bxd[2], 2)], in_minus_out_p=round(bxd[3], 4)))

    doc = dict(
        title="欧战联赛阶段战意指标（平局价值、摆幅）预筛",
        prereg="格子与阈值于 2026-12-09 跑数之前写定；判定：n≥30、BH q<0.10、各季同号 → 值得升成展示项，否则没过",
        as_of=CUTOFF, n_sims=N_SIMS, boot=dict(B=BOOT_B, seed=BOOT_SEED, unit="赛季×赛事×轮次", clusters=len(clusters)),
        data_ok=data_ok,
        coverage=dict(rounds_5_8=list(cov.values()), hist_priced=hist_priced, hist_played=hist_played,
                      hist_share=round(hist_cov, 4), sources={" / ".join(k): v for k, v in sorted(src_counter.items())},
                      price_timing="2024-25、2025-26：接口单场摘要的 Bet 365 赛前最后一档（分数赔率）；"
                                   "2026-27：12-08 一轮为分析包与竞彩板的系统市场价，其余为样本表 belief.market（冻结时点，早于收盘数小时），缺的退到摘要赔率",
                      by_round=coverage),
        pool=len(pool), cells=results, overall_calibration=overall, draw_calibration_by=draw_by,
        posthoc=posthoc, clusters=clusters_meta, checks=checks, rows=pool)
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")
    print("\n整体校准：")
    for nm, v in overall.items():
        print(f"  {nm}: 实际 {v['actual']:.3f} 市场 {v['market_mean']:.3f} 差 {v['eff_pp']:+.2f}pp [{v['ci95_pp'][0]:+.2f},{v['ci95_pp'][1]:+.2f}] p={v['p']:.3f}")
    print("格子：")
    for r in results:
        if not r["n"]:
            print(f"  {r['cell']}: n=0 {r['verdict']}")
            continue
        bs = " ".join(f"{k}:{v['eff_pp']}({v['n']})" for k, v in r["by_season"].items())
        print(f"  {r['cell']}: n={r['n']} 实际 {r['actual_rate']:.3f} 市场 {r['market_mean']:.3f} 效应 {r['eff_pp']:+.2f}pp "
              f"[{r['ci95_pp'][0]:+.2f},{r['ci95_pp'][1]:+.2f}] p={r['p']:.3f} q={r['q']:.3f} | 各季 {bs} "
              f"{'同号' if r['seasons_same_sign'] else '异号/缺'} | {r['verdict']}")
    print("跑后追加的诊断（不进判定）：")
    for nm, v in early_cal.items():
        print(f"  第 1–4 轮 {nm}: n={v['n']} 实际 {v['actual']:.3f} 市场 {v['market_mean']:.3f} 差 {v['eff_pp']:+.2f}pp "
              f"[{v['ci95_pp'][0]:+.2f},{v['ci95_pp'][1]:+.2f}] p={v['p']:.3f}")
    print("  第 1–4 轮平局逐季：", early_draw_by_season)
    print("  B 格内外逐季：", b_by_season)
    print("  B 剔掉 12-08 那一簇：", posthoc["cell_b_excluding_hypothesis_cluster"])
    print("写出", OUT)


if __name__ == "__main__":
    main()
