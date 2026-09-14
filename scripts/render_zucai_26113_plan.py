"""渲染 26113 期传统足彩「投注单 + 选比赛逻辑 + 翻车样本防御」PDF。

内容源：26113-rx.json / 26113-legs-P14.json / 26113-gate-result.json（均为已落盘裁决产物）。
脚本只做排版，不做任何判断。
输出：.nutmeg-data/zucai/26113-投注单-U1024.pdf
"""
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).parents[1]
DATA = ROOT / ".nutmeg-data/zucai"
OUT = DATA / "26113-投注单-U1024.pdf"

pdfmetrics.registerFont(TTFont("CJK", "/Library/Fonts/Arial Unicode.ttf"))
F = "CJK"

INK = colors.HexColor("#141414")
MUTED = colors.HexColor("#6d6d6d")
RULE = colors.HexColor("#dcdcdc")
BAND = colors.HexColor("#eceff3")
PICK = colors.HexColor("#f6f1e6")
WARN = colors.HexColor("#fbeeee")
GOOD = colors.HexColor("#eef4ee")
ACC = colors.HexColor("#8c2f2f")

ss = getSampleStyleSheet()


def st(n, size, lead=None, color=INK, sb=0, sa=0, align=TA_LEFT):
    return ParagraphStyle(n, parent=ss["Normal"], fontName=F, fontSize=size,
                          leading=lead or size * 1.45, textColor=color,
                          spaceBefore=sb, spaceAfter=sa, alignment=align)


H1 = st("H1", 18, 23, INK, 0, 2)
SUB = st("SUB", 8.6, 12.5, MUTED, 0, 8)
H2 = st("H2", 12, 15.5, INK, 12, 4)
H3 = st("H3", 9.6, 13, ACC, 7, 2)
BODY = st("BODY", 8.6, 12.6, INK, 0, 4)
SMALL = st("SMALL", 7.4, 10.4, MUTED, 0, 3)
CELL = st("CELL", 7.6, 10.4)
CELLC = st("CELLC", 7.6, 10.4, align=TA_CENTER)
PICKC = st("PICKC", 10.5, 12.5, INK, align=TA_CENTER)

doc = SimpleDocTemplate(str(OUT), pagesize=A4,
                        leftMargin=14 * mm, rightMargin=14 * mm,
                        topMargin=13 * mm, bottomMargin=13 * mm)
story = []

# ── 头部 ────────────────────────────────────────────────────────────────
story.append(Paragraph("传统足彩 · 任选九场 投注单 U1024", H1))
story.append(Paragraph(
    "期号 26113 ｜ 截止 2026-08-29（周六）21:00 ｜ 首场 21:30 ｜ 倍数 1 倍 ｜ 512 注 × ¥2 = ¥1,024",
    SUB))

# ── 抄单格 ──────────────────────────────────────────────────────────────
homes = ["伯恩茅", "考文垂", "热刺", "科隆", "埃沃斯", "美因茨", "莱红牛",
         "柏林联", "多特", "佛罗伦", "尤文", "莱万特", "社会", "塞维利"]
aways = ["埃弗顿", "赫尔城", "纽卡斯", "霍芬海", "勒沃", "帕德博", "门兴",
         "法兰克", "汉堡", "弗洛西", "帕尔马", "贝蒂斯", "西班人", "马竞技"]
faces = {2: "3 1", 5: "1 0", 6: "3 1", 7: "3 1", 9: "3 1",
         10: "3 1", 11: "3 1", 13: "3 1", 14: "1 0"}

head = ["场次"] + [str(i) for i in range(1, 15)]
row_h = ["主队"] + homes
row_a = ["客队"] + aways
row_f = ["选面"] + [faces.get(i, "—") for i in range(1, 15)]
grid = [[Paragraph(str(c), CELLC) for c in r] for r in (head, row_h, row_a, row_f)]
for i in range(1, 15):
    if i in faces:
        grid[3][i] = Paragraph(f"<b>{faces[i]}</b>", PICKC)
tbl = Table(grid, colWidths=[11 * mm] + [12.15 * mm] * 14)
style = [("FONTNAME", (0, 0), (-1, -1), F),
         ("GRID", (0, 0), (-1, -1), 0.4, RULE),
         ("BACKGROUND", (0, 0), (-1, 0), BAND),
         ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
         ("TOPPADDING", (0, 0), (-1, -1), 2.5),
         ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
for i in range(1, 15):
    if i in faces:
        style.append(("BACKGROUND", (i, 3), (i, 3), PICK))
tbl.setStyle(TableStyle(style))
story.append(tbl)
story.append(Spacer(1, 3))
story.append(Paragraph(
    "口述版：选 2/5/6/7/9/10/11/13/14 九场 —— 场2 主平(31)、场5 平负(01)、场6 主平(31)、"
    "场7 主平(31)、场9 主平(31)、场10 主平(31)、场11 主平(31)、场13 主平(31)、场14 平负(01)。"
    "复式 2⁹ = <b>512 注 ¥1,024</b>。丢场 1/3/4/8/12。", BODY))

# ── 选比赛逻辑 ──────────────────────────────────────────────────────────
story.append(Paragraph("选比赛逻辑（判决表落点；14 场全部零偏移跟市场）", H2))
story.append(Paragraph(
    "本期是 schema14 时代硬币密度最高一期：<b>0 张单选牌照</b>（26112 刚发生贴线净单 60.7 首败）、"
    "处方 0 单 / 6 双 / 8 全包。深研六场（2/7/9/11/13/14）+ 主循环直判八场，无一条命名证据过 5pp 偏移门。", BODY))

sel_rows = [
    ["场", "对阵", "fair(终盘)", "买面", "一句话逻辑"],
    ["2", "考文垂-赫尔城", "53.0/26.5/20.6", "31",
     "双方向旗同指平：考文垂'控得住破不开'(0.13射/回合)+破桶支点Wright缺至年末；赫尔5-4-1掀曼联、进球100%定位球。排客=独苗9号客场零封"],
    ["5", "埃沃斯-勒沃", "18.6/21.2/60.2", "01",
     "客锚59.8<60无单选资格；勒沃换帅重装+升班马主场首秀双未知。排主=升班马揭幕冷,活而薄"],
    ["6", "美因茨-帕德博", "60.8/21.6/17.6", "31",
     "贴线主档不发牌照(26112教训)；美因茨上季主场4-5-8弱主。⚠波鸿型形状,见防御表"],
    ["7", "莱红牛-门兴", "61.0/21.1/17.9", "31",
     "净线硬FAIL：前两号得分点一伤一售(€125M)+主帅德甲首秀+双向不稳旗。31是深研底线,平面必盖"],
    ["9", "多特-汉堡", "69.8/18.0/12.3", "31",
     "p条翻车候选：防轴四洞(Can/施洛特贝克/聚勒/厄兹詹)+19岁中卫扛揭幕。方向conf4但平保险绝不裸"],
    ["10", "佛罗伦-弗洛西", "57.0/23.9/19.1", "31",
     "换帅重装+上季主场9平的锚,跟市场压双。⚠升班马客刀第二候补"],
    ["11", "尤文-帕尔马", "76.8/15.8/7.4", "31",
     "p条翻车候选：Yildiz骨折停3月+中锋被主帅点名'两年没踢球'+FFP卡死补强；对面Cuesta低位区块。方向不动,净胜轴下移,平面盖住"],
    ["13", "社会-西班人", "52.3/25.7/22.0", "31",
     "皇社'0分垫底'是赛程假象(两连客+轮换锁定本场);矩阵最肥单元是平局带。盘源分歧旗未清,压31已裁"],
    ["14", "塞维利-马竞技", "23.8/28.1/48.1", "01",
     "四旗最重场(Le Normand停赛+两中锋全缺+更衣室×2)。压01是预算折中=全票最大知情风险"],
]
drop_row = ["丢", "1/3/4/8/12", "—", "—",
            "五硬币:top1全部<45.5(h条)——伯恩茅/热刺纽卡双重装/科隆/柏林联法兰克/莱万特贝蒂斯。任九丢场免疫"]
sel_rows.append(drop_row)
sel_grid = [[Paragraph(f"<b>{r[0]}</b>" if j == 0 else str(r[j]), CELL if j == 4 else CELLC)
             for j in range(5)] for r in sel_rows]
sel_tbl = Table(sel_grid, colWidths=[8 * mm, 25 * mm, 24 * mm, 10 * mm, 115 * mm])
sel_style = [("FONTNAME", (0, 0), (-1, -1), F),
             ("GRID", (0, 0), (-1, -1), 0.4, RULE),
             ("BACKGROUND", (0, 0), (-1, 0), BAND),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 2.5),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
             ("BACKGROUND", (0, 10), (-1, 10), WARN),
             ("BACKGROUND", (0, 11), (-1, 11), BAND)]
sel_tbl.setStyle(TableStyle(sel_style))
story.append(sel_tbl)

# ── 结构与部署门 ────────────────────────────────────────────────────────
story.append(Paragraph("结构与部署门", H2))
story.append(Paragraph(
    "P(9/9) = <b>16.7%</b> ｜ 票内期望断腿 1.61 ｜ audit 0 ERROR 3 WARN（场7/13/14 全包压双，全部知情行权入账）。"
    "部署门：奖金锚 = <b>滚动12期官方任九中位 ¥3,113</b>（2026-08-29 新立法，n=3 窗因 26112 十倍低估废止）；"
    "U1536 判 REDUCE_OR_EMPTY(2.23×) 被遵守，减注版 U1024 落 REVIEW(1.97×)，沿 26104 先例折中行权。"
    "回本需单注 ≥¥6,132，即全国中奖 ≤1,343 注（64% 返奖常数）。空仓永远合法；没入账=没打。", BODY))

# ── 翻车样本防御 ────────────────────────────────────────────────────────
story.append(Paragraph("翻车样本防御（近十期死法 → 今晚映射）", H2))
def_rows = [
    ["翻车形状", "样本", "今晚回声", "防御状态"],
    ["主强档双31被排客面开出", "26112场4 波鸿52.8排客→0:1奥斯纳布吕克(升班马客刀);被排面链26103-09七连后刚复发",
     "场6 美因茨60.8 vs 帕德博恩(德乙第3升班马,客场8-5-4)几乎复刻;场10 佛罗伦萨 vs 弗洛西诺内同型",
     "31已盖平,无更多票内修复。复盘第一验证行"],
    ["贴线主档主场直接输球", "26112场13 格罗宁根60.7单3→2:3(净线牌照首败)",
     "场6(60.8)/场7(61.0)贴同一条线", "已防御:本期零单选牌照,全部压双"],
    ["降格场第3面开出", "26101实证5/7;C6 WARN的出生事故",
     "场7排客17.9(门兴季前8连胜+Kleindienst回归,活而薄偏活)/场13排客22.0/场14排主23.8",
     "REVIEW折中的代价本体,三WARN知情行权。场7形状最毒"],
    ["保险分配与需求反相关", "26102:保险发给较弱的翻车候选",
     "场14四旗最重却只拿01覆盖,而旗更轻的9/11拿到完整平保险",
     "诚实认账:预算压缩下的知情重复,rx标'全票最大知情风险'"],
    ["p条强锚翻车(fair≥70∧方向旗)", "26101场6 -¥972;26104狼队2:2",
     "场9多特(69.8+防轴四洞)/场11尤文(76.8+Yildiz旗),旗指的翻车面都是平",
     "已防御:两场平面全买=p条'双选绝不裸'。未盖客面(12.3/7.4)是自觉接受的尾部"],
    ["客胜潮(相关性事件)", "26096弃客刀3把全杀;26112开奖串5客胜;英冠开幕窗'折价被客胜打脸'",
     "本票七条腿排客(2/6/7/9/10/11/13)=系统性做多'主不败'",
     "无票内对冲。若夜里两三腿同断,按客胜潮整体归因,勿逐腿找理由"],
]
def_grid = [[Paragraph(str(c), CELL) for c in r] for r in def_rows]
def_tbl = Table(def_grid, colWidths=[32 * mm, 52 * mm, 55 * mm, 43 * mm])
def_tbl.setStyle(TableStyle([
    ("FONTNAME", (0, 0), (-1, -1), F),
    ("GRID", (0, 0), (-1, -1), 0.4, RULE),
    ("BACKGROUND", (0, 0), (-1, 0), BAND),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("TOPPADDING", (0, 0), (-1, -1), 2.5),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ("BACKGROUND", (0, 4), (-1, 4), WARN),
    ("BACKGROUND", (0, 6), (-1, 6), WARN)]))
story.append(def_tbl)

# ── 预注册预测 ──────────────────────────────────────────────────────────
story.append(Paragraph("预注册可证伪预测（开奖后逐条判定入账）", H2))
preds = [
    "P1 场9 多特 90 分钟胜（强锚 conf4 + 防轴旗只授权保险不移方向的检验）",
    "P2 场11 尤文 90 分钟胜（Yildiz 缺阵不动方向只动净胜轴的检验）",
    "P3 四方向旗指平场（2/7/9/11）至少一场 90 分钟平（保险面兑现检验，26112 同型✓）",
    "P4 本期任九中位单注 ≥¥1,000（8 全包硬币密度 → 全民难度 26108 型）",
    "P5 场7 莱比锡不会净胜 2 球+（终结相掏空压净胜轴的检验）",
]
for p in preds:
    story.append(Paragraph("· " + p, BODY))
story.append(Spacer(1, 6))
story.append(Paragraph(
    "26113 · 生成 2026-08-29 ｜ 判读 reads 14/14 入库 ｜ 深研 6 场（agent 五件套）｜ "
    "裁决 ADJ-1~7 入 Adjudication 账 ｜ 唯一事实源 scoreboard.json", SMALL))

doc.build(story)
print(f"written {OUT}")
