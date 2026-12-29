"""分析包报告页的样式与页内脚本（`packet_page` 用）。只有外观，没有任何数。"""
# ruff: noqa: E501  （样式表一条规则一行，不折行）

# 两队坐标图（`match_shape_chart`）：分析包与竞彩判决页共用。用到的变量：bg ink muted line drop accent hit
SHAPE_CSS = """/* 两队坐标图（2026-12-22）：颜色只用页面变量，亮暗两色自动跟 */
.ms-fig{margin:4px 0 14px;max-width:620px}
.ms-fig figcaption{font-size:13px;line-height:1.5;margin-top:4px}
.ms-fig figcaption small{display:block}
.ms-chart{display:block;width:100%;height:auto;font-family:var(--body)}
.ms-grid{stroke:var(--line);stroke-width:1}
.ms-ref{stroke:var(--muted);stroke-width:1.2;stroke-dasharray:5 4}
.ms-ax{fill:var(--muted);font-size:11px}
.ms-q{fill:var(--muted);font-size:11px;paint-order:stroke;stroke:var(--bg);stroke-width:3px;stroke-linejoin:round}
.ms-ctx{fill:none;stroke:var(--drop);stroke-width:6;stroke-linecap:round;opacity:.32}
.ms-link{stroke:var(--ink);stroke-width:1.3;opacity:.55}
.ms-home{fill:var(--accent);stroke:var(--bg);stroke-width:1.5}
.ms-away{fill:var(--hit);stroke:var(--bg);stroke-width:1.5}
.ms-lab{fill:var(--ink);font-size:13px;font-weight:600;paint-order:stroke;stroke:var(--bg);stroke-width:4px;stroke-linejoin:round}
"""

# 布局：一屏一个决定——结论卡 → 按处理方式分组的一览 → 系统一形态表 → 票 → 桥 → 逐场卡 → 页尾底稿。
# 数字用窄体等宽，像记分牌；正文走系统中文字体。
CSS = """
:root{
  --bg:#ffffff; --panel:#f4f6f8; --ink:#17212b; --muted:#5d6975; --line:#dfe4e9;
  --accent:#0e5a8a; --accent-soft:#d9e9f4; --on-accent:#ffffff;
  --ok:#0f7a55; --warn:#a86200; --drop:#8b95a0; --hit:#c2410c; --hit-soft:#fde6d8;
  --num:"Barlow Condensed","DIN Alternate","Helvetica Neue",Arial,sans-serif;
  --body:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Noto Sans SC","Microsoft YaHei",sans-serif;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    --bg:#0f1418; --panel:#171e25; --ink:#e7ecf0; --muted:#9aa7b3; --line:#28333d;
    --accent:#62b2e2; --accent-soft:#173447; --on-accent:#06141d;
    --ok:#44c493; --warn:#e3a646; --drop:#6d7883; --hit:#f58f62; --hit-soft:#47261a;
    color-scheme:dark;
  }
}
:root[data-theme="dark"]{
  --bg:#0f1418; --panel:#171e25; --ink:#e7ecf0; --muted:#9aa7b3; --line:#28333d;
  --accent:#62b2e2; --accent-soft:#173447; --on-accent:#06141d;
  --ok:#44c493; --warn:#e3a646; --drop:#6d7883; --hit:#f58f62; --hit-soft:#47261a;
  color-scheme:dark;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-padding-top:56px}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 var(--body);padding:20px 16px 64px;overflow-wrap:anywhere}
body>*{max-width:1120px;margin-left:auto;margin-right:auto}
h1,h2,h3,h4{text-wrap:balance;margin:0}
h1{font:700 40px/1 var(--num);letter-spacing:.01em}
h2{font-size:21px;margin-top:48px;padding-top:18px;border-top:2px solid var(--ink)}
h3{font-size:16px;margin-top:22px;display:flex;align-items:baseline;gap:10px}
h4{font-size:15px;margin-top:22px}
small{color:var(--muted);font-size:12px}
.sub{color:var(--muted);font-size:13px;line-height:1.45}
.lead{color:var(--muted);max-width:66ch;margin:6px 0 16px}
.eyebrow{font-size:12.5px;color:var(--warn);margin-bottom:6px;max-width:80ch}
a{color:inherit;text-decoration-color:var(--drop);text-underline-offset:3px}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
code{font-size:.86em;background:var(--panel);padding:1px 5px}

.top{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}
.deadline{display:flex;align-items:baseline;gap:8px;font-variant-numeric:tabular-nums}
.deadline b{font:600 24px/1 var(--num)}
.deadline span{color:var(--hit);font-size:14px;font-weight:600}
.results{margin-top:14px;display:grid;gap:5px}
.rstrip{display:grid;grid-template-columns:repeat(14,minmax(0,1fr));gap:3px;max-width:760px}
.rc{display:grid;justify-items:center;gap:2px;padding:5px 0;font-family:var(--num);box-shadow:inset 0 0 0 1px var(--line)}
.rc span{font-size:12px;color:var(--muted)} .rc b{font-size:17px}
.rc.ok{background:var(--ok);box-shadow:none} .rc.ok span,.rc.ok b{color:var(--on-accent)}
.rc.miss{background:var(--hit-soft);box-shadow:inset 0 0 0 1px var(--hit)} .rc.miss b{color:var(--hit)}
.rc.skip b,.rc.wait b,.rc.void b{color:var(--drop)}
nav.jump{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line);margin-top:14px;
  padding:8px 0;display:flex;gap:4px 12px;flex-wrap:wrap;align-items:center;font-size:13.5px}
nav.jump a{text-decoration:none;color:var(--muted);padding:2px 0}
nav.jump a:hover{color:var(--ink)}
nav.jump .nos{display:flex;gap:2px;flex-wrap:wrap}
nav.jump .nos a{font:600 14px/1 var(--num);min-width:24px;text-align:center;padding:5px 4px;box-shadow:inset 0 0 0 1px var(--line)}
nav.jump button{margin-left:auto;font:inherit;font-size:13px;color:var(--accent);background:none;border:1px solid var(--line);padding:3px 10px;cursor:pointer}

.verdict{margin-top:18px;background:var(--panel);border-left:5px solid var(--ink);padding:18px 20px;display:grid;gap:12px}
.verdict.df>*{min-width:0}  /* 细档表比手机宽：让这一栏能收窄，表在自己的 .scroll 里横滑，文字照常换行 */
.vmain{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
.vmain strong{font-size:30px;line-height:1.1}
.vmain p{margin:0;max-width:70ch}
.tierbar{display:flex;gap:3px;max-width:520px;font:600 15px/1 var(--num)}
.tbar{padding:7px 8px;color:#fff;white-space:nowrap}
.tbar.kA,.tbar.kB{background:var(--ok)} .tbar.kb{background:color-mix(in srgb,var(--ok) 62%,var(--panel))}
.tbar.kC{background:var(--warn)} .tbar.kD{background:var(--drop)}
.df-ladder td,.df-ladder th{font-size:13px}.df-ladder tr.on td{font-weight:700;background:var(--hit-soft)}
.df-adv ul{margin:6px 0 8px 18px;padding:0}.df-adv li{margin:2px 0}.df-fine{margin:10px 0 4px}
.pk-why{margin:6px 0}.pk-missing{border:2px solid var(--hit);color:var(--hit);padding:12px 14px;font-size:16px;font-weight:700;margin-top:12px}
.notice{border:1px solid var(--hit);color:var(--hit);padding:8px 12px;font-size:14px;margin-top:12px}

/* 正文：开头的粗体当小标题，段落不超过 78 字宽 */
.prose p,.prose li{max-width:78ch}
.prose p{margin:0 0 12px}
.prose>p>strong:first-child,.prose li>strong:first-child,.prose li>p>strong:first-child{display:block;margin-bottom:2px}
.prose ol,.prose ul{padding-left:1.3em;margin:0 0 12px}
.prose li{margin-bottom:8px}
.status,.rest{font-size:14px;line-height:1.6;color:var(--muted)}
.status{margin-top:10px}
.rest{margin-top:14px;border-top:1px solid var(--line);padding-top:12px}
.rest strong{color:var(--ink)}
details.sec{margin:10px 0}
details.sec>summary,details.raw>summary{cursor:pointer;color:var(--accent);font-size:14.5px;padding:6px 0}
.prose details{border-top:1px solid var(--line);padding:8px 0;margin:6px 0}
.prose details>summary{cursor:pointer;padding:4px 0}

.grp{margin-top:22px}
.grp .note{margin:2px 0 8px;color:var(--muted);font-size:13.5px}
.count{font:600 14px var(--num);color:var(--muted)}
.hdr,.row{display:grid;grid-template-columns:minmax(150px,1.5fr) minmax(170px,1.5fr) 132px 74px minmax(150px,1.4fr) minmax(150px,1.5fr);gap:6px 14px;align-items:center}
.hdr{font-size:12px;color:var(--muted);padding:0 10px 6px;border-bottom:1px solid var(--line)}
.row{padding:11px 10px;border-bottom:1px solid var(--line);text-decoration:none;color:inherit}
a.row:hover{background:var(--panel)}
.row>*{min-width:0}
.c-name{display:flex;gap:10px;align-items:center}
.no{font:700 24px/1 var(--num);min-width:1.3em;text-align:right;color:var(--muted)}
.vs{font-weight:600;line-height:1.3}
.vs i{font-style:normal;color:var(--muted);font-weight:400;font-size:12px;margin:0 1px}
.faces{max-width:100%;display:flex;gap:2px;font:600 14px/1 var(--num);font-variant-numeric:tabular-nums}
.seg{padding:6px 4px;min-width:38px;text-align:center;white-space:nowrap;overflow:hidden}
.seg b{font-weight:700;opacity:.65;margin-right:2px}
.seg.keep{background:var(--accent);color:var(--on-accent)}
.seg.cut{background:repeating-linear-gradient(135deg,var(--line) 0 4px,transparent 4px 8px);color:var(--muted);box-shadow:inset 0 0 0 1px var(--line)}
.seg.off{background:var(--panel);color:var(--muted);box-shadow:inset 0 0 0 1px var(--line)}
.c-faces .sub{margin-top:3px}
.c-tier{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.tier{font:700 15px/1 var(--num);padding:4px 7px;color:#fff;min-width:24px;text-align:center}
.tier.tA,.tier.tB{background:var(--ok)} .tier.tb{background:color-mix(in srgb,var(--ok) 62%,var(--panel))}
.tier.tC{background:var(--warn)} .tier.tD{background:var(--drop)}
.dots{display:inline-flex;gap:1px}
.dot{font-size:14px;line-height:1;color:var(--drop);opacity:.55}
.dot.on{color:var(--ok);opacity:1}
.dot.ask{color:var(--warn);opacity:1}
.kn{font:600 14px var(--num);color:var(--muted)}
.nodots{font-size:12px;color:var(--muted)}
.rd{font-size:12px;font-weight:600;padding:2px 6px;white-space:nowrap;box-shadow:inset 0 0 0 1px var(--line);color:var(--muted)}
.rd-strong{background:var(--ok);color:var(--bg);box-shadow:none} .rd-current{color:var(--ok);box-shadow:inset 0 0 0 1px var(--ok)}
.rd-trial{color:var(--accent);background:var(--accent-soft);box-shadow:none} .rd-bottom{background:var(--hit-soft);color:var(--hit);box-shadow:none}
.rd-licensed{color:var(--ok);box-shadow:inset 0 0 0 1px var(--ok)} .rd-veto{color:var(--hit);box-shadow:inset 0 0 0 1px var(--hit)}
.act{font:700 15px/1 var(--num);padding:6px 8px;white-space:nowrap;display:inline-block}
.act.one{background:var(--accent);color:var(--on-accent)}
.act.dbl{box-shadow:inset 0 0 0 2px var(--accent);color:var(--accent)}
.act.drop{color:var(--muted);box-shadow:inset 0 0 0 1px var(--line)}
.ff{font-size:12px;line-height:1.35;color:var(--muted);margin-top:4px;max-width:22em;white-space:normal}
.c-s1{font-size:13.5px;line-height:1.5;display:flex;flex-wrap:wrap;gap:4px 6px;align-items:center}
.hit{background:var(--hit-soft);color:var(--hit);font-weight:600;padding:1px 6px;font-size:12.5px;white-space:nowrap}
.c-watch{font-size:13.5px;line-height:1.4}
.lu{font-size:12px}
.lu.ok{color:var(--ok)} .lu.late{color:var(--muted)}
.c-flip{grid-column:2 / -1;font-size:13px;color:var(--muted);line-height:1.45}
.lab{font-size:12px;border:1px solid var(--line);padding:0 5px;margin-right:8px;white-space:nowrap;color:var(--muted)}
.tag{display:inline-block;font-size:12px;border:1px solid var(--line);padding:0 6px;margin:0 6px 0 0;color:var(--muted);white-space:nowrap}
/* 合并读数（2026-12-14）：一览里的合并标签、逐场卡顶上的四行、本期各档分布小表 */
.c-merged{grid-column:2 / -1;display:flex;flex-wrap:wrap;gap:4px 6px}
.mchip{display:inline-block;font-size:12px;padding:0 6px;background:var(--panel);color:var(--ink);white-space:nowrap}
.mchip.hot{background:var(--hit-soft);color:var(--hit)}
.mchip.conf{box-shadow:inset 0 0 0 1px var(--warn);color:var(--warn);background:transparent}
.merged{margin:4px 0 12px;padding:10px 12px;background:var(--panel);display:grid;gap:6px}
.mg-head{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline;font-size:13px}
.mg-head span{color:var(--muted);font-size:12px}
.mg-row{display:grid;grid-template-columns:6.5em minmax(0,1.1fr) minmax(0,1.6fr);gap:4px 12px;align-items:baseline;border-top:1px solid var(--line);padding-top:6px}
.mg-k{font-size:13px;color:var(--muted)}
.mg-v{font-size:14.5px;font-weight:600}
.mg-v.y{color:var(--hit)} .mg-v.n{color:var(--ok)} .mg-v.q{color:var(--muted)} .mg-v.conf{color:var(--warn)}
.mg-h{font-size:12.5px;color:var(--muted);line-height:1.5}
.mg-h b{color:var(--ink);font-weight:600}
.mg-win{border-top:1px solid var(--line);padding-top:6px}
.mg-sub{font-size:12px;color:var(--muted);padding-left:calc(6.5em + 12px);margin-top:-2px;line-height:1.5}
.mg-sub.conf{color:var(--warn)}
.msub{font-size:11.5px;color:var(--muted);white-space:nowrap;align-self:center}
.msub.conf{color:var(--warn)}
.tiertab table{border-collapse:collapse;font-size:13.5px;min-width:640px}
.tiertab th,.tiertab td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
.tiertab thead th{font-weight:600;font-size:12.5px;color:var(--muted)}
.tiertab td small{color:var(--muted)}

.scroll{overflow-x:auto;margin:8px 0 14px}
table{border-collapse:collapse;width:100%;font-size:14px;line-height:1.5}
th,td{padding:7px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
thead th{font-size:12px;color:var(--muted);font-weight:500;white-space:nowrap}
td{font-variant-numeric:tabular-nums}
.s1 th[scope=row]{font-weight:600;white-space:nowrap}
.s1 th[scope=row] a{text-decoration:none}
.s1 td{vertical-align:middle}
.s1 .res{font-size:13px;color:var(--muted);min-width:190px}
.s1 .shp{min-width:230px}
.shape{display:flex;height:22px;font:600 12.5px/22px var(--num);color:#fff;text-align:center}
.sh{overflow:hidden;min-width:0}
.d1{background:#9aa5b1}.d2{background:#7c8a98}.d3{background:#5f6f80}
.w1{background:#9cc7e3;color:#0b2a3d}.w2{background:#5fa5d2;color:#06202f}.w3{background:#1f77b0}.w4{background:#0b4a75}
.legend{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12.5px;color:var(--muted);margin:0 0 8px}
.sw{display:inline-block;width:11px;height:11px;margin-right:5px;vertical-align:-1px}
.mh small{display:block;font-weight:400}
.mt{white-space:nowrap;min-width:92px}
.meter{position:relative;display:inline-block;width:56px;height:8px;background:var(--panel);box-shadow:inset 0 0 0 1px var(--line);vertical-align:middle}
.meter .fill{position:absolute;inset:0 auto 0 0;background:var(--drop)}
.meter .tick{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--ink)}
.mv{font:600 14px var(--num);margin-left:7px;color:var(--muted);font-variant-numeric:tabular-nums}
.mt.on .fill{background:var(--hit)} .mt.on .mv{color:var(--hit);font-weight:700}
.mt.mild .fill{background:repeating-linear-gradient(135deg,var(--drop) 0 3px,transparent 3px 6px)}
.mt .mk{font-size:11.5px;color:var(--muted);margin-left:4px}
.meters{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13px}
.meters .mt{display:inline-flex;align-items:center;gap:6px}

.tk{border:2px solid var(--ink);padding:16px 18px;display:grid;gap:14px;max-width:760px;margin:10px 0 18px}
.tkh{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.warnchip{background:var(--hit-soft);color:var(--hit);font-size:12.5px;font-weight:600;padding:2px 8px}
.strip{display:grid;grid-template-columns:repeat(14,minmax(0,1fr));gap:3px}
.cell{display:grid;justify-items:center;gap:3px;padding:6px 0;font-family:var(--num)}
.cn{font-size:12px;color:var(--muted)} .cf{font-size:17px;font-weight:700}
.cell.single{background:var(--accent);color:var(--on-accent)}.cell.single .cn{color:var(--on-accent);opacity:.75}
.cell.double{background:var(--accent-soft)}
.cell.none{box-shadow:inset 0 0 0 1px var(--line);color:var(--drop)}
.cell.full{background:repeating-linear-gradient(135deg,var(--accent-soft) 0 4px,transparent 4px 8px);box-shadow:inset 0 0 0 1px var(--accent-soft)}
.tk.look{border-style:dashed}
.tkn{flex-wrap:wrap}
.lookwhy{margin:0;padding-left:1.2em;font-size:14px;display:grid;gap:3px}
.tag.look{border-color:var(--ink);color:var(--ink);font-weight:600}
table.sh tr.view td{background:var(--panel)}
.tkn{display:flex;gap:32px;font:600 26px/1.1 var(--num)}
.tkn small{display:block;font:400 12px var(--body);margin-bottom:3px}
.dead ol{list-style:none;margin:8px 0 0;padding:0;display:grid;gap:5px;max-width:420px}
.dead li{display:grid;grid-template-columns:86px 1fr 40px;gap:10px;align-items:center;font:600 15px var(--num)}
.db{height:8px;background:var(--panel)} .db span{display:block;height:100%;background:var(--hit)}
.dv{text-align:right;font-variant-numeric:tabular-nums}

/* 逐场卡 */
details.card{border-top:2px solid var(--ink);margin-top:26px}
details.card>summary{cursor:pointer;list-style:none;padding:12px 0 10px;display:grid;grid-template-columns:minmax(200px,1.6fr) minmax(190px,1.4fr) auto auto;gap:8px 16px;align-items:center}
details.card>summary::-webkit-details-marker{display:none}
details.card>summary .vs{font-size:18px}
.items{display:grid;grid-template-columns:8.2em minmax(0,1fr);gap:0}
.items>dt,.items>dd{border-top:1px solid var(--line);padding:10px 0;margin:0}
.items>dt{font-size:13px;color:var(--muted);padding-right:14px;line-height:1.5}
.items>dt b{display:block;font:700 15px/1.2 var(--num);color:var(--drop)}
.items>dd>.prose>p:last-child,.items>dd>.prose>ul:last-child{margin-bottom:0}
.items>dd .prose li{margin-bottom:4px;font-size:14.5px}
.items>dd .prose li>strong:first-child{display:inline}
.marks{list-style:none;margin:0;padding:0;display:grid;gap:4px}
.marks li{display:grid;grid-template-columns:1.6em 1fr;gap:4px}
.marks .y{color:var(--ok);font-weight:700}.marks .n{color:var(--drop)}.marks .q{color:var(--warn);font-weight:700}
""" + SHAPE_CSS + """footer{margin-top:48px;border-top:1px solid var(--line);padding-top:14px;color:var(--muted);font-size:13px}

@media (max-width:820px){
  h1{font-size:34px}
  .hdr{display:none}
  .row{grid-template-columns:1fr auto;gap:8px 12px;padding:12px 4px}
  .c-name{grid-column:1} .c-act{grid-column:2;grid-row:1;justify-self:end}
  .c-faces,.c-tier,.c-s1,.c-watch,.c-flip,.c-merged{grid-column:1 / -1}
  .mg-row{grid-template-columns:6.5em minmax(0,1fr)}
  .mg-h{grid-column:1 / -1}
  .mg-sub{padding-left:0}
  details.card>summary{grid-template-columns:1fr auto}
  details.card>summary .c-faces{grid-column:1 / -1;grid-row:2}
  details.card>summary .ff{max-width:13em;text-align:right}
  .items{grid-template-columns:minmax(0,1fr)}  /* 1fr 收不窄：里面的宽表会把整张卡撑出屏幕 */
  .mchip{white-space:normal}
  .items>dt{border-top:1px solid var(--line);padding-bottom:0}
  .items>dd{border-top:0;padding-top:4px}
  .strip,.rstrip{grid-template-columns:repeat(7,minmax(0,1fr))}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
"""

# 剩余时间与「全部收起 / 展开」；没有脚本时页面照样完整。
# 洞卡（2026-12-12）：页首一张 14 行表；窄屏每行折成「标签｜内容」的竖排。
CSS += """
.hole h2{margin-top:28px}
.hc-verdict p{margin:0;max-width:78ch}
.hc-h{font-size:16px;margin:26px 0 10px}
.hc-rules{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:10px}
.hc-rules li{background:var(--panel);padding:12px 14px;display:grid;gap:4px;align-content:start}
.hc-rules b{font-size:16px} .hc-rules span{font-size:14px} .hc-rules small{line-height:1.4}
table.hc{width:100%;border-collapse:collapse;font-size:14.5px}
table.hc th{text-align:left;font-size:12.5px;color:var(--muted);font-weight:600;border-bottom:2px solid var(--ink);padding:8px 6px}
table.hc td{border-bottom:1px solid var(--line);padding:9px 6px;vertical-align:top}
table.hc td.hc-no{font:700 22px/1 var(--num);color:var(--muted);width:2em}
table.hc tr.drop td{color:var(--muted)}
table.hc a{text-decoration:none}
.hc-where{font-size:13px;color:var(--muted)} .hc-where b{color:var(--ink)}
.hc-team{margin-top:3px}
.hc-at{display:inline-block;font-size:11.5px;font-weight:700;color:var(--hit);border:1px solid currentColor;padding:0 5px;margin-left:4px;line-height:1.5}
.hc-un{color:var(--hit)} b.hc-un{font-weight:700}
.basehead{margin-top:44px;padding:12px 0;border-top:6px double var(--ink);display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline}
.basehead b{font-size:18px} .basehead span{color:var(--muted);font-size:13px}
@media (max-width:700px){
  table.hc thead{display:none}
  table.hc tr{display:grid;padding:10px 0;border-bottom:1px solid var(--line)}
  table.hc td{display:block;position:relative;border:0;padding:3px 0 3px 6.5em}
  table.hc td::before{content:attr(data-l);position:absolute;left:0;width:6em;color:var(--muted);font-size:12.5px;line-height:1.5}
  table.hc td.hc-no{width:auto}
}
"""

# 2026-12-14 首页四块：难度、推荐票、票形对照；底稿里的平局判读表
CSS += """
section.front h2{margin-top:28px}
.verdict.df{border-left-color:var(--accent)}
.df .vmain strong{font:700 34px/1.1 var(--num)}
.df-list{margin:0;padding-left:1.1em;display:grid;gap:4px;max-width:78ch}
.df-note{margin:8px 0 0;color:var(--accent)}
.pk-sum{margin:6px 0 4px;max-width:78ch;font-size:17px}
.cell.dev{outline:2px solid var(--hit);outline-offset:-2px}
.pk-chk{margin:0 0 8px;padding-left:1.1em;font-size:14px;color:var(--muted)}
.pk-chk li.bad{color:var(--hit)}
table.pk,table.sh,table.dr{width:100%;border-collapse:collapse;font-size:14.5px}
table.pk th,table.sh th,table.dr th{text-align:left;font-size:12.5px;color:var(--muted);font-weight:600;border-bottom:2px solid var(--ink);padding:8px 6px}
table.pk td,table.sh td,table.dr td{border-bottom:1px solid var(--line);padding:8px 6px;vertical-align:top}
table.sh td.num,table.dr td.num{font-family:var(--num);white-space:nowrap}
table.dr a{text-decoration:none}
"""

JS = """
(function(){
  var el=document.getElementById("left"), end=el&&el.dataset.end?new Date(el.dataset.end):null;
  function tick(){ if(!end) return; var m=Math.round((end-new Date())/60000);
    el.textContent=m>0?("还剩 "+Math.floor(m/60)+" 小时 "+(m%60)+" 分"):"已停售"; }
  tick(); setInterval(tick,30000);
  var btn=document.getElementById("fold"), open=true;
  if(btn) btn.addEventListener("click",function(){ open=!open;
    document.querySelectorAll("details.card,details.raw,.prose details").forEach(function(d){d.open=open;});
    btn.textContent=open?"全部收起":"全部展开"; });
})();
"""
