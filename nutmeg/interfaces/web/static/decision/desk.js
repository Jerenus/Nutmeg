// static/decision/desk.js —— 总台（类 Super-agent 完整改造 W3，2026-11-19）。
// 卡与「等你」全来自 /api/agent（与 `nutmeg agent brief` 同一份），说过的话来自 /api/agent/say；
// 页面不判、不算，只排版。线程种类不写死：卡按通用结构画，没有跳转的就不画跳转。
// 文本一律 textContent / createElement，不拼 HTML。
// 自动刷新（2026-11-20）：页面开着时每 REFRESH_MS 重取一次并原地更新——没变的卡不动，变了的卡只重画
// 卡面，展开着的派发预览与时间线、输入框里的字都留着；页面不可见时停，回到前台立即取一次；
// 取失败不清空已有内容，只在「更新于」那一行照实说。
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
  function getJSON(url) {
    return fetch(url).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (body) {
        if (r.status === 401) throw new Error("登录过期了，刷新页面重新登录");
        return { ok: r.ok, status: r.status, body: body };
      });
    });
  }
  function postJSON(url, payload) {
    return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" },
                        body: JSON.stringify(payload) }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (body) {
        if (r.status === 401) throw new Error("登录过期了，刷新页面重新登录");
        return { ok: r.ok, status: r.status, body: body };
      });
    });
  }

  var root = document.getElementById("cards");
  if (!root) return;
  var errBox = document.getElementById("errors");
  var wait = document.getElementById("agent-wait");
  var waitingBox = document.getElementById("waiting");
  var sayForm = document.getElementById("say-form");
  var sayText = document.getElementById("say-text");
  var saySend = document.getElementById("say-send");
  var sayStatus = document.getElementById("say-status");
  var sayLog = document.getElementById("say-log");
  var freshBox = document.getElementById("desk-fresh");
  var routerBox = document.getElementById("desk-router");
  var CHANNELS = { web: "总台", telegram: "Telegram", claude: "Claude", codex: "Codex" };
  var REFRESH_MS = 45000;
  var boxes = {};          // 线程键 → { box, panel, holder, sig }
  var waitingSig = null;
  var lastOk = "";         // 上一次读成功时服务器的钟（hh:mm）；空＝还没读成过
  var loading = false;
  var timer = null;

  function showErrors(list) {
    clear(errBox);
    list.forEach(function (msg) { errBox.appendChild(el("span", null, msg)); });
    errBox.hidden = list.length === 0;
  }

  // ---- 说一句 ----------------------------------------------------------
  function renderLog(body) {
    clear(sayLog);
    (body.messages || []).forEach(function (m) {
      var li = el("li");
      var head = el("p", "desk-log-head");
      var when = el("time", "mono", mdhm(m.at));
      when.dateTime = String(m.at || "");
      head.appendChild(when);
      head.appendChild(el("span", "desk-tag", CHANNELS[m.channel] || m.channel || "?"));
      li.appendChild(head);
      li.appendChild(el("p", "desk-log-text", m.text));
      var o = m.outcome;
      if (o) {
        li.appendChild(el("p", "desk-log-reply", "↳ " + (o.reply || o.reason || o.kind || "已分诊")));
      } else {
        li.appendChild(el("p", "agent-muted", body.auto ? "↳ 等分诊…" : "↳ 已记下，没有自动回复"));
      }
      sayLog.appendChild(li);
    });
  }
  function loadSay(keepStatus) {
    return getJSON("/api/agent/say").then(function (res) {
      var body = res.body || {};
      renderLog(body);
      if (!keepStatus) {
        sayStatus.className = "desk-status";
        sayStatus.textContent = (body.auto ? "分诊开着：说完约 1 分钟后回到这里看。"
                                           : "自动分诊还没开：说的话只记下，不会自动回复。")
          + " 今天 " + (body.used || 0) + "/" + (body.cap || "?") + " 条。";
      }
      if ((body.errors || []).length) {
        sayStatus.className = "desk-status agent-error";
        sayStatus.textContent = body.errors.join("；");
      }
      return body;
    }).catch(function (err) {
      sayStatus.className = "desk-status agent-error";
      sayStatus.textContent = "说过的话读不出：" + err.message;
    });
  }
  function pollReplies(times) {
    if (times <= 0) return;
    setTimeout(function () { loadSay(true).then(function () { pollReplies(times - 1); }); }, 15000);
  }
  sayForm.addEventListener("submit", function (e) {
    e.preventDefault();
    var text = sayText.value.trim();
    if (!text) { sayText.focus(); return; }
    saySend.disabled = true;
    sayStatus.className = "desk-status";
    sayStatus.textContent = "发送中…";
    postJSON("/action/say", { text: text }).then(function (res) {
      var body = res.body || {};
      if (!res.ok || !body.ok) {
        sayStatus.className = "desk-status agent-error";
        sayStatus.textContent = body.error || body.detail || ("没记上（HTTP " + res.status + "）");
        return;
      }
      sayText.value = "";
      sayStatus.className = "desk-status desk-ok";
      sayStatus.textContent = "#" + body.seq + " " + body.note;
      loadSay(true);
      if (body.auto) pollReplies(8);
    }).catch(function (err) {
      sayStatus.className = "desk-status agent-error";
      sayStatus.textContent = "没发出去：" + err.message;
    }).then(function () { saySend.disabled = false; });
  });

  // ---- 等你 ------------------------------------------------------------
  function renderWaiting(list) {
    var sig = JSON.stringify(list);
    if (sig === waitingSig) return;
    waitingSig = sig;
    clear(waitingBox);
    if (!list.length) {
      waitingBox.appendChild(el("li", "desk-none", "现在没有等你的事"));
      return;
    }
    list.forEach(function (w) {
      var li = el("li", "desk-wait");
      var body = el("div", "desk-wait-body");
      body.appendChild(el("p", "desk-wait-text", "⏳ " + w.text));
      var meta = el("p", "desk-wait-meta");
      meta.appendChild(el("span", null, w.title));
      if (w.deadline) meta.appendChild(el("span", "mono", "截止 " + w.deadline));
      if (w.left) meta.appendChild(el("b", "desk-left", w.left));
      body.appendChild(meta);
      li.appendChild(body);
      if (w.href) {
        var go = el("a", "desk-go", w.href_label || "打开");
        go.href = w.href;
        li.appendChild(go);
      }
      waitingBox.appendChild(li);
    });
  }

  // ---- 白名单派发：先预览，开关开着才给确认 --------------------------------
  function copyText(text) {
    var area = document.createElement("textarea");
    area.value = text;
    area.style.cssText = "position:fixed;left:-9999px;top:0;width:1px;height:1px;opacity:0;font-size:16px";
    var ok = false;
    try {
      document.body.appendChild(area);
      area.select();
      area.setSelectionRange(0, text.length);
      ok = document.execCommand("copy");
    } catch (_) { /* 再试异步接口 */ } finally { area.remove(); }
    if (ok) return Promise.resolve();
    if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(text);
    return Promise.reject(new Error("复制不了"));
  }
  function showPreview(card, action, panel, button) {
    button.disabled = true;
    panel.hidden = false;
    clear(panel).appendChild(el("p", "agent-muted", "预览中…"));
    getJSON("/api/agent/dispatch?verb=" + encodeURIComponent(action.verb) +
            "&thread=" + encodeURIComponent(card.thread)).then(function (res) {
      var body = res.body || {};
      clear(panel);
      if (!res.ok || !body.ok) {
        panel.appendChild(el("p", "agent-error", "不能派：" + (body.error || body.detail || ("HTTP " + res.status))));
        return;
      }
      panel.appendChild(el("p", "desk-panel-title", action.label + "：" + (body.desc || "")));
      panel.appendChild(el("p", "agent-muted", "会跑这些命令（作业键 " + body.key + "）"));
      var list = el("ul", "desk-cmds");
      (body.commands || []).forEach(function (c) { list.appendChild(el("li", "mono", c)); });
      panel.appendChild(list);
      if (body.can_confirm) {
        var router = body.router || {};
        panel.appendChild(el("p", router.state === "running" ? "agent-muted" : "agent-error",
                             router.text || "路由状态读不到（接口没给）。"));
        var yes = el("button", "desk-confirm", "确认派发");
        yes.type = "button";
        var out = el("p", "desk-status");
        yes.addEventListener("click", function () {
          yes.disabled = true;
          postJSON("/action/dispatch", { verb: action.verb, thread: card.thread }).then(function (r) {
            var b = r.body || {};
            out.className = "desk-status " + (r.ok && b.ok ? "desk-ok" : "agent-error");
            out.textContent = r.ok && b.ok ? b.note : ("没派成：" + (b.error || b.detail || ("HTTP " + r.status)));
            if (!(r.ok && b.ok)) yes.disabled = false;
          }).catch(function (err) {
            out.className = "desk-status agent-error";
            out.textContent = "没派成：" + err.message;
            yes.disabled = false;
          });
        });
        panel.appendChild(yes);
        panel.appendChild(out);
      } else {
        panel.appendChild(el("p", "agent-muted", "派发开关没开，这里只给命令，要跑就自己在终端跑："));
        var row = el("div", "desk-copy");
        row.appendChild(el("code", "mono", body.cli));
        var copy = el("button", "desk-copy-btn", "复制");
        copy.type = "button";
        copy.addEventListener("click", function () {
          copyText(body.cli).then(function () { copy.textContent = "已复制 ✓"; },
                                  function () { copy.textContent = "复制不了，长按选中"; });
        });
        row.appendChild(copy);
        panel.appendChild(row);
      }
    }).catch(function (err) {
      clear(panel).appendChild(el("p", "agent-error", "预览读不出：" + err.message));
    }).then(function () { button.disabled = false; });
  }

  // ---- 时间线（点开才读）--------------------------------------------------
  function loadTimeline(card, holder, button) {
    button.disabled = true;
    holder.hidden = false;
    clear(holder).appendChild(el("p", "agent-muted", "读取中…"));
    getJSON("/api/agent/timeline/" + encodeURIComponent(card.thread)).then(function (res) {
      var body = res.body || {};
      clear(holder);
      (body.errors || []).forEach(function (e) { holder.appendChild(el("p", "agent-error", e)); });
      if (!(body.events || []).length) {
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
    }).catch(function (err) {
      clear(holder).appendChild(el("p", "agent-error", "时间线读不出：" + err.message));
    }).then(function () {
      button.disabled = false;
      button.textContent = "刷新时间线";
    });
  }

  // ---- 卡片：壳（预览面板、时间线）只建一次，卡面随数据重画 ---------------------
  function makeCard() {
    var entry = { box: el("article", "agent-card"), panel: el("div", "desk-panel"),
                  holder: el("div", "agent-timeline"), sig: null };
    entry.panel.hidden = true;
    entry.holder.hidden = true;
    entry.box.appendChild(entry.panel);
    entry.box.appendChild(entry.holder);
    return entry;
  }
  function fill(entry, card) {
    var box = entry.box, panel = entry.panel, holder = entry.holder;
    var waiting = card.waiting || [];
    while (box.firstChild && box.firstChild !== panel) box.removeChild(box.firstChild);
    box.className = "agent-card" + (waiting.length ? " agent-card-waiting" : "");
    function put(node) { box.insertBefore(node, panel); return node; }
    var head = el("header", "agent-card-head");
    head.appendChild(el("h3", "desk-card-title", card.title));
    head.appendChild(el("span", "agent-stage", "卡在：" + card.stage));
    if (card.deadline) head.appendChild(el("span", "agent-muted mono", "截止 " + card.deadline));
    put(head);
    put(el("p", "agent-thread mono", card.thread));
    var steps = el("ul", "agent-steps");
    (card.steps || []).forEach(function (s) {
      var li = el("li", s.done ? "done" : "todo");
      li.appendChild(el("span", "agent-mark", s.done ? "✓" : "·"));
      li.appendChild(el("b", null, s.name));
      li.appendChild(el("span", "agent-note", s.note));
      steps.appendChild(li);
    });
    put(steps);
    if (waiting.length) {
      var wl = el("ul", "agent-waiting");
      waiting.forEach(function (w) { wl.appendChild(el("li", null, "⏳ " + w)); });
      put(wl);
    }
    (card.refs || []).forEach(function (ref) { put(el("p", "agent-ref mono", ref)); });

    var next = el("div", "desk-next");
    if (card.href) {
      var go = el("a", "desk-go", card.href_label || "打开");
      go.href = card.href;
      next.appendChild(go);
    }
    (card.actions || []).forEach(function (action) {
      var b = el("button", "agent-more", action.label);
      b.type = "button";
      b.title = action.desc || "";
      b.addEventListener("click", function () { showPreview(card, action, panel, b); });
      next.appendChild(b);
    });
    var button = el("button", "agent-more", holder.hidden ? "时间线" : "刷新时间线");
    button.type = "button";
    button.addEventListener("click", function () { loadTimeline(card, holder, button); });
    next.appendChild(button);
    put(next);
  }
  function renderCards(list, broken) {
    var seen = {}, order = [];
    list.forEach(function (card) {
      var key = String(card.thread), sig = JSON.stringify(card);
      var entry = boxes[key] || (boxes[key] = makeCard());
      if (entry.sig !== sig) { fill(entry, card); entry.sig = sig; }
      if (!seen[key]) order.push(entry.box);
      seen[key] = true;
    });
    Object.keys(boxes).forEach(function (key) { if (!seen[key]) delete boxes[key]; });
    var same = root.childNodes.length === order.length &&
      order.every(function (box, i) { return root.childNodes[i] === box; });
    if (same && order.length) return;
    clear(root);                         // 挪动的是原来的节点：卡里展开着的东西跟着走
    order.forEach(function (box) { root.appendChild(box); });
    if (!order.length && !broken) root.appendChild(el("p", "agent-muted", "没有在跑的线程"));
  }
  function renderRouter(router, dispatchOn) {
    if (!routerBox) return;
    var state = router && router.state;
    routerBox.className = "desk-status" +
      (state === "running" || (state === "down" && !dispatchOn) ? "" : " agent-error");
    routerBox.textContent = router && router.text ? router.text : "路由状态读不到（接口没给）。";
  }
  function showFresh(text, failed) {
    if (!freshBox) return;
    freshBox.className = "desk-status desk-fresh" + (failed ? " agent-error" : "");
    freshBox.textContent = text;
  }

  function loadCards() {
    if (loading) return Promise.resolve();
    loading = true;
    return getJSON("/api/agent").then(function (res) {
      var body = res.body || {};
      if (!res.ok) throw new Error("HTTP " + res.status);
      var errors = body.errors || [], cards = body.cards || [];
      var broken = errors.length > 0 && cards.length === 0;   // 卡读不出 ≠ 没有线程
      wait.hidden = true;
      showErrors(errors);
      renderRouter(body.router, body.dispatch_on);
      if (broken && lastOk) throw new Error("线程卡读不出，见上面的错误");
      renderWaiting(body.waiting || []);
      renderCards(cards, broken);
      if (broken) { showFresh("线程卡读不出，见上面的错误", true); return; }
      lastOk = String(body.now || "").slice(11, 16);
      showFresh("更新于 " + lastOk + "，每 " + Math.round(REFRESH_MS / 1000) + " 秒自动刷新", false);
    }).catch(function (err) {
      wait.hidden = true;
      if (lastOk) {                      // 读成过：已有内容留着，只说这一次没读到
        showFresh("上次更新 " + lastOk + "，刷新失败：" + err.message, true);
        return;
      }
      clear(waitingBox).appendChild(el("li", "agent-error", "读不出，见上面的错误"));
      waitingSig = null;
      showErrors(["线程卡读不出：" + err.message]);
      showFresh("还没读到，" + Math.round(REFRESH_MS / 1000) + " 秒后再试", true);
    }).then(function () {
      loading = false;
      schedule();
    });
  }

  // ---- 自动刷新：开着才取，不可见就停 ------------------------------------------
  function schedule() {
    if (timer !== null) { clearTimeout(timer); timer = null; }
    if (document.visibilityState === "hidden") return;
    timer = setTimeout(refresh, REFRESH_MS);
  }
  function refresh() {
    if (timer !== null) { clearTimeout(timer); timer = null; }
    loadCards();
    loadSay(true);
  }
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "hidden") {
      if (timer !== null) { clearTimeout(timer); timer = null; }
    } else {
      refresh();
    }
  });
  window.addEventListener("pageshow", function (e) { if (e && e.persisted) refresh(); });

  loadCards();
  loadSay(false);
})();
