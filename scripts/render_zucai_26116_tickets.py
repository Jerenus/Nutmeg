"""渲染 26116 期三票终版投注单 PDF(任九 B486 + 进球彩 26175 + 半全场 26168)。
内容源:26116-final-tickets.json / 26116-rx.json(已落盘裁决产物)。脚本只做排版,不做判断。
输出:.nutmeg-data/zucai/26116-投注单-三票1086.pdf
"""
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = Path(__file__).parents[1]
DATA = ROOT / ".nutmeg-data/zucai"
OUT = DATA / "26116-投注单-三票1086.pdf"
pdfmetrics.registerFont(TTFont("CJK", "/Library/Fonts/Arial Unicode.ttf"))
F = "CJK"
INK=colors.HexColor("#141414"); MUTED=colors.HexColor("#6d6d6d"); RULE=colors.HexColor("#dcdcdc")
BAND=colors.HexColor("#eceff3"); PICK=colors.HexColor("#f6f1e6"); WARN=colors.HexColor("#fbeeee"); ACC=colors.HexColor("#8c2f2f")
ss=getSampleStyleSheet()
def st(n,size,lead=None,color=INK,sb=0,sa=0):
    return ParagraphStyle(n,parent=ss["Normal"],fontName=F,fontSize=size,leading=lead or size*1.45,
                          textColor=color,spaceBefore=sb,spaceAfter=sa,alignment=TA_LEFT)
H1=st("H1",17,22,INK,0,2); SUB=st("SUB",8.6,12.5,MUTED,0,8); H2=st("H2",12,15.5,INK,10,4)
H3=st("H3",9.4,13,ACC,6,2); BODY=st("BODY",8.6,12.6,INK,0,4); SMALL=st("SMALL",7.4,10.4,MUTED,0,3)
C=st("C",7.6,10.4); CB=st("CB",7.8,10.6,ACC)

TEAMS={1:("普雷斯","布里斯","英冠"),2:("谢菲联","博尔顿","英冠"),3:("斯旺西","沃特福","英冠"),
4:("西汉姆联","伍尔弗","英冠"),5:("伯明翰","南安普","英冠"),6:("斯托克","诺维奇","英冠"),
7:("西布罗","查尔顿","英冠"),8:("米尔沃","雷克斯","英冠"),9:("伯恩利","米德尔","英冠"),
10:("都灵","蒙扎","意杯"),11:("萨索洛","弗洛西","意杯"),12:("乌迪内","威尼斯","意杯"),
13:("社会","塞尔塔","西甲"),14:("图卢兹","里尔","法甲")}
R9={2:"3",3:"3",5:"310",6:"310",7:"3",8:"310",9:"310",12:"310",13:"3"}
story=[]
story.append(Paragraph("传统足彩 26116 期 · 三票终版投注单",H1))
story.append(Paragraph("出票日 2026-09-01 ｜ 销售截止 22:00 ｜ 首场 09-02 02:45 ｜ 合计 ¥1,086 ｜ 倍数均 1 倍",SUB))

story.append(Paragraph("票① 任选九场 · 期号 26116 · B486",H2))
story.append(Paragraph("243 注 × ¥2 = ¥486 ｜ P(全对)=7.18% ｜ 期望断腿 1.60",BODY))
head=["场次"]+[str(i) for i in range(1,15)]
r_home=["主队"]+[TEAMS[i][0] for i in range(1,15)]
r_away=["客队"]+[TEAMS[i][1] for i in range(1,15)]
r_pick=["选面"]+[R9.get(i,"—") for i in range(1,15)]
tbl=[head,r_home,r_away,r_pick]
t=Table([[Paragraph(str(x),C) for x in row] for row in tbl],colWidths=[11*mm]+[12.3*mm]*14)
sty=[("FONTNAME",(0,0),(-1,-1),F),("GRID",(0,0),(-1,-1),0.4,RULE),
     ("BACKGROUND",(0,0),(-1,0),BAND),("VALIGN",(0,0),(-1,-1),"MIDDLE")]
for i in range(1,15):
    if i in R9: sty.append(("BACKGROUND",(i,3),(i,3),PICK if R9[i]=="310" else WARN))
t.setStyle(TableStyle(sty)); story.append(t)
story.append(Paragraph("口述版：选 2/3/5/6/7/8/9/12/13 九场 —— 场2 单主胜(3)、场3 单主胜(3)、场5 全包(310)、场6 全包(310)、场7 单主胜(3)、场8 全包(310)、场9 全包(310)、场12 全包(310)、场13 单主胜(3)。丢场 1/4/10/11/14。",BODY))
story.append(Paragraph("结构备忘(自留)",H3))
for x in ["四单=红队复核后保留率/方向双优腿:场2(排掉全板最死客胜19.4%,O'Hare经Wilder明言出场)/场7(零方向旗,查尔顿双伤退)/场3(沃特福仅2可用中卫)/场13(方向最扎实,Remiro过检+对手中锋存疑未补锋)",
 "全包给全部硬币与旗腿(5/6/8/9/12)=永不断腿;丢场全部为C9/C11/多旗腿",
 "审计 9 ERROR(场2 C1+C4+C5;场3/7/13 各 C4+C5)——出票须 --user-override,evidence_rejected 已逐条备好入账",
 "部署门 reduce_or_empty 2.95×(滚动12期新锚 ¥2,296,受26115开¥152拖累);出票即行权已登记 ADJ",
 "刹车:视 ADJ-2(26115 若未出票,¥486 超减半线 ¥448 需一并行权;若已出票则 9/9 中¥152 刹车链断)",
 "回本线 ¥6,770 = 全国中奖 ≤1,548 注(64%返奖口径)"]:
    story.append(Paragraph("· "+x,SMALL))

story.append(Paragraph("票② 4场进球彩 · 期号 26175",H2))
story.append(Paragraph("192 注 × ¥2 = ¥384 ｜ P(全对)=2.25%",BODY))
jq=[["#","对阵(赛事)","主队进球","客队进球"],
 ["1","斯旺西 vs 沃特福(英冠)","1, 2, 3+","0, 1"],
 ["2","西汉姆联 vs 伍尔弗(英冠)","1, 2","0, 1"],
 ["3","伯明翰 vs 南安普(英冠)","1","0, 1"],
 ["4","都灵 vs 蒙扎(意杯)","1, 2","0, 1"]]
t=Table([[Paragraph(x,C) for x in r] for r in jq],colWidths=[7*mm,62*mm,45*mm,45*mm])
t.setStyle(TableStyle([("FONTNAME",(0,0),(-1,-1),F),("GRID",(0,0),(-1,-1),0.4,RULE),
 ("BACKGROUND",(0,0),(-1,0),BAND),("BACKGROUND",(2,1),(3,-1),PICK),("VALIGN",(0,0),(-1,-1),"MIDDLE")]))
story.append(t)
story.append(Paragraph("· 核心面:蒙扎{0,1}(深轮换+唯一进球点Varela伤缺·9/1晨确认);沃特福/狼队压低(脊柱卖穿/9球含7球打0分队)。已知张力:伯明翰裸{1}(34.8%)而其三场进球0/2/2。",SMALL))

story.append(Paragraph("票③ 6场半全场 · 期号 26168",H2))
story.append(Paragraph("108 注 × ¥2 = ¥216 ｜ P(全对)=1.44% ｜ 记法:半场/全场,3=主胜 1=平 0=客胜",BODY))
bq=[["#","对阵(赛事)","半全场选项"],
 ["1","普雷斯 vs 布里斯(英冠)","00, 33, 11"],
 ["2","斯旺西 vs 沃特福(英冠)","33"],
 ["3","西汉姆联 vs 伍尔弗(英冠)","33, 00, 13"],
 ["4","伯明翰 vs 南安普(英冠)","33, 00, 11"],
 ["5","斯托克 vs 诺维奇(英冠)","00, 33"],
 ["6","都灵 vs 蒙扎(意杯)","33, 13"]]
t=Table([[Paragraph(x,C) for x in r] for r in bq],colWidths=[7*mm,72*mm,80*mm])
t.setStyle(TableStyle([("FONTNAME",(0,0),(-1,-1),F),("GRID",(0,0),(-1,-1),0.4,RULE),
 ("BACKGROUND",(0,0),(-1,0),BAND),("BACKGROUND",(2,1),(2,-1),PICK),("VALIGN",(0,0),(-1,-1),"MIDDLE")]))
story.append(t)
story.append(Paragraph("· 场6(都灵-蒙扎)由裸33改{33,13}=本票唯一判读干预:两agent点名'主/主为本场最该回避'(尤里奇高压开局强/都灵新门将首秀+新三中卫开局脆/意杯90'平直接点球零成本)。13=平/胜即'晚破局',为深研首推剧本。",SMALL))
story.append(Paragraph("· 半场拆分45:55独立泊松,无ρ校正,精度已打折;场2裸33与场4/5'先领先不守住'张力已具名入rx。",SMALL))

story.append(Paragraph("账目与流程",H2))
for x in ["合计 ¥486+¥384+¥216 = ¥1,086 ｜ 日总帽 ¥2,000 内 ✓ ｜ 传统足彩合计帽 ¥1,600 内 ✓",
 "18:30 位移复核:任何≥3pp异动或英线官宣(O'Hare/Cannon/Cabango/Molumby)打在四条单选上→立即报警并给替换方案",
 "22:00 截止前完成出票;任九须用户执行 --user-override(9 ERROR)并确认部署门/刹车行权",
 "赛后:B9b 夜账逐夜校准(需先补 af-map fixture 映射)→B10 okooo先行+官方gameNo=90终核→ledger/rx/scoreboard 收尾"]:
    story.append(Paragraph("· "+x,SMALL))
story.append(Spacer(1,4*mm))
story.append(Paragraph("判读同源:14场深研×2轮(初读+红队)+三线检查点(意/西/英)。本单为裁决产物的排版呈现,判断全部在rx与Read入账。",SMALL))

doc=SimpleDocTemplate(str(OUT),pagesize=A4,leftMargin=14*mm,rightMargin=14*mm,topMargin=13*mm,bottomMargin=13*mm)
doc.build(story)
print("PDF:",OUT)
