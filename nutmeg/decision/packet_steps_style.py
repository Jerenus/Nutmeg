"""七步版式（`packet_steps`）的样式与页内脚本。颜色只用 `packet_page_style` 的变量，亮暗两色自动跟。"""
# ruff: noqa: E501  （样式表一条规则一行，不折行）

CSS = """
nav.steps{flex-wrap:nowrap;overflow-x:auto;gap:2px;padding:4px 0;font-size:15px}
nav.steps a{white-space:nowrap;padding:9px 8px;color:var(--ink)}
nav.steps button{flex:none;position:sticky;right:0;background:var(--bg);font-size:14px;padding:8px 10px}
nav.steps button[hidden]{display:none}
main>section{padding:0 0 10px;scroll-margin-top:56px}
main>section>h2{margin-top:30px;padding-top:14px}
main>section>h2 .n{font:700 24px/1 var(--num);color:var(--accent);margin-right:10px}
.ps-c{font-weight:600;margin:8px 0;max-width:78ch}
.ps-at{font-size:13px;color:var(--muted);margin:0 0 8px}
.ps-at.off,.ps-warn{color:var(--hit)}
.ps-warn{font-weight:600;margin:8px 0;max-width:78ch}
.ps-line{font-size:14.5px;margin:6px 0;max-width:78ch}
.ps-state{display:flex;flex-wrap:wrap;gap:2px 10px;align-items:baseline;margin:6px 0}
.ps-state b{color:var(--hit)}
.ps-tk{margin:0 0 12px;max-width:760px;font-size:14.5px}
.ps-tk p{margin:2px 0}
.st14{display:grid;grid-template-columns:repeat(14,minmax(0,1fr));gap:2px;margin:4px 0}
.st14 .cell{padding:3px 0;gap:1px}
.st14 .cn{font-size:11px}
.st14 .cf{font-size:14px}
table.ps{width:100%;border-collapse:collapse;font-size:14.5px;margin:6px 0 12px}
table.ps th{text-align:left;white-space:normal;font-size:12.5px;color:var(--muted);font-weight:600;border-bottom:2px solid var(--ink);padding:6px 5px}
table.ps td{border-bottom:1px solid var(--line);padding:7px 5px;vertical-align:top}
table.ps td.nw{white-space:nowrap}
table.ps a{text-decoration:none}
table.ps a b{font:700 16px/1 var(--num);color:var(--muted);margin-right:4px}
table.ps.side{table-layout:fixed} table.ps.side th:nth-child(2){width:24%}
.ps-bar{display:flex;gap:1px;min-width:118px;font:600 13px/1 var(--num)}
.ps-bar span{padding:5px 0;min-width:22px;text-align:center;background:var(--accent-soft)}
.ps-bar span.max{background:var(--accent);color:var(--on-accent)}
details.pf{border-top:1px solid var(--line);margin:0}
details.pf>summary{cursor:pointer;color:var(--accent);font-size:15px;padding:11px 0}
details.pf>section,details.pf>div,details.pf>ul{margin-bottom:16px}
details.pf section>h2{font-size:17px;margin-top:4px;padding-top:0;border-top:0}
.ps-nos{display:flex;flex-wrap:wrap;gap:4px;margin:6px 0 10px}
.ps-nos a{font:600 16px/1 var(--num);min-width:34px;text-align:center;padding:9px 6px;text-decoration:none;box-shadow:inset 0 0 0 1px var(--line)}
main details.card{border-top:1px solid var(--line);margin-top:0}
main details.card>summary{display:block;padding:10px 0}
main details.card[open]>summary{border-bottom:1px solid var(--line);margin-bottom:10px}
.ps-ch{display:flex;flex-wrap:wrap;gap:2px 10px;align-items:baseline}
.ps-ch .no{font-size:20px}
main details.card>summary .vs{font-size:16.5px}
.ps-four{display:grid;grid-template-columns:4.8em minmax(0,1fr);gap:5px 8px;margin:0 0 12px}
.ps-four dt{color:var(--muted);font-size:14px}
.ps-four dd{margin:0;max-width:72ch}
.ps-px{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin:0 0 10px}
.ps-px .faces{flex:1 1 220px}
@media (max-width:640px){.st14 .cf{font-size:13px}.st14{gap:1px}}
"""

# 「全部展开」记住上次的选择（只存在这台浏览器里）；点到折叠里的内容，先把外面几层打开再跳。
JS = """
(function(){
  var KEY="nutmeg.packet.open", btn=document.getElementById("foldall");
  function read(){ try{ return localStorage.getItem(KEY)==="1"; }catch(x){ return false; } }
  function save(v){ try{ localStorage.setItem(KEY,v?"1":"0"); }catch(x){} }
  var open=read();
  function label(){ if(btn){ btn.hidden=false; btn.textContent=open?"全部收起":"全部展开"; btn.setAttribute("aria-pressed",open?"true":"false"); } }
  function all(){ document.querySelectorAll("main details").forEach(function(d){ d.open=open; }); }
  function reveal(hash){
    var id=""; try{ id=decodeURIComponent((hash||"").slice(1)); }catch(x){ return null; }
    var hit=id&&document.getElementById(id);
    for(var d=hit;d;d=d.parentElement){ if(d.tagName==="DETAILS") d.open=true; }
    return hit;
  }
  if(open) all();
  label();
  if(btn) btn.addEventListener("click",function(){ open=!open; save(open); all(); label(); });
  document.addEventListener("click",function(ev){
    var a=ev.target.closest&&ev.target.closest('a[href^="#"]'); if(a) reveal(a.getAttribute("href")); });
  window.addEventListener("hashchange",function(){ var t=reveal(location.hash); if(t) t.scrollIntoView(); });
  var first=reveal(location.hash); if(first) first.scrollIntoView();
})();
"""
