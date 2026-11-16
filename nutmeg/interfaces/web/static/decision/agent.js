// static/decision/agent.js —— 线程页（类 Super-agent S3，2026-11-17）。卡全来自 /api/agent（与
// `nutmeg agent brief` 同一份）；页面不判、不算，只排版。时间线点开才读 /api/agent/timeline/<线程>。
// 文本一律 textContent / createElement，不用 innerHTML。
(function () {
  "use strict";

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); return node; }
  function mdhm(at) { return String(at || "").slice(5, 16).replace("T", " "); }

  var root = document.getElementById("cards");
  if (!root) return;
  var errBox = document.getElementById("errors");
  var wait = document.getElementById("agent-wait");

  function showErrors(list) {
    clear(errBox);
    list.forEach(function (msg) { errBox.appendChild(el("span", null, msg)); });
    errBox.hidden = list.length === 0;
  }

  function loadTimeline(card, holder, button) {
    button.disabled = true;
    holder.hidden = false;
    clear(holder).appendChild(el("p", "agent-muted", "读取中…"));
    fetch("/api/agent/timeline/" + encodeURIComponent(card.thread))
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (body) {
        clear(holder);
        (body.errors || []).forEach(function (e) { holder.appendChild(el("p", "agent-error", e)); });
        if (!body.events.length) {
          holder.appendChild(el("p", "agent-muted", "事件账里还没有这条线程的事件"));
          return;
        }
        var list = el("ol", "agent-events");
        body.events.slice().reverse().forEach(function (e) {   // 新的在上
          var li = el("li");
          var when = el("time", "mono", mdhm(e.at));
          when.dateTime = String(e.at || "");
          li.appendChild(when);
          li.appendChild(el("span", "agent-topic mono", e.topic));
          li.appendChild(el("span", "agent-muted", JSON.stringify(e.payload || {}).slice(0, 160)));
          list.appendChild(li);
        });
        holder.appendChild(list);
      })
      .catch(function (err) {
        clear(holder).appendChild(el("p", "agent-error", "时间线读不出：" + err.message));
      })
      .then(function () {
        button.disabled = false;
        button.textContent = "刷新时间线";
      });
  }

  function render(card) {
    var waiting = card.waiting || [];
    var box = el("article", "agent-card" + (waiting.length ? " agent-card-waiting" : ""));
    var head = el("header", "agent-card-head");
    head.appendChild(el("h2", null, card.title));
    head.appendChild(el("span", "agent-stage", "卡在：" + card.stage));
    if (card.deadline) head.appendChild(el("span", "agent-muted mono", "截止 " + card.deadline));
    box.appendChild(head);
    box.appendChild(el("p", "agent-thread mono", card.thread));
    var steps = el("ul", "agent-steps");
    (card.steps || []).forEach(function (s) {
      var li = el("li", s.done ? "done" : "todo");
      li.appendChild(el("span", "agent-mark", s.done ? "✓" : "·"));
      li.appendChild(el("b", null, s.name));
      li.appendChild(el("span", "agent-note", s.note));
      steps.appendChild(li);
    });
    box.appendChild(steps);
    if (waiting.length) {
      var wl = el("ul", "agent-waiting");
      waiting.forEach(function (w) { wl.appendChild(el("li", null, "⏳ " + w)); });
      box.appendChild(wl);
    }
    (card.refs || []).forEach(function (ref) { box.appendChild(el("p", "agent-ref mono", ref)); });
    var holder = el("div", "agent-timeline");
    holder.hidden = true;
    var button = el("button", "agent-more", "时间线");
    button.type = "button";
    button.addEventListener("click", function () { loadTimeline(card, holder, button); });
    box.appendChild(button);
    box.appendChild(holder);
    return box;
  }

  fetch("/api/agent")
    .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .then(function (body) {
      wait.hidden = true;
      showErrors(body.errors || []);
      if (!body.cards.length) {
        root.appendChild(el("p", "agent-muted", "没有在跑的线程"));
        return;
      }
      body.cards.forEach(function (card) { root.appendChild(render(card)); });
    })
    .catch(function (err) {
      wait.hidden = true;
      showErrors(["线程卡读不出：" + err.message]);
    });
})();
