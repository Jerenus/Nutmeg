// 总台 desk.js 的行为演练（node，无浏览器）：最小的假 DOM、假 fetch、假定时器。
// 用法：node desk_harness.js <desk.js 的路径>；把每一步看到的东西打成一行 JSON，断言在 pytest 里。
"use strict";

function FakeNode(tag) {
  this.tagName = tag; this.childNodes = []; this.parentNode = null; this.listeners = {};
  this.hidden = false; this.className = ""; this.own = ""; this.style = {}; this.value = "";
  this.disabled = false;
}
FakeNode.prototype = {
  get firstChild() { return this.childNodes[0] || null; },
  get textContent() {
    return this.own + this.childNodes.map(function (c) { return c.textContent; }).join("");
  },
  set textContent(v) {
    this.childNodes.forEach(function (c) { c.parentNode = null; });
    this.childNodes = []; this.own = String(v);
  },
  appendChild: function (n) { return this.insertBefore(n, null); },
  insertBefore: function (n, ref) {
    if (n.parentNode) n.parentNode.removeChild(n);
    var at = ref ? this.childNodes.indexOf(ref) : this.childNodes.length;
    if (at < 0) throw new Error("insertBefore: 参照节点不在这里");
    this.childNodes.splice(at, 0, n); n.parentNode = this; return n;
  },
  removeChild: function (n) {
    var at = this.childNodes.indexOf(n);
    if (at < 0) throw new Error("removeChild: 不是子节点");
    this.childNodes.splice(at, 1); n.parentNode = null; return n;
  },
  remove: function () { if (this.parentNode) this.parentNode.removeChild(this); },
  addEventListener: function (type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); },
  fire: function (type, event) {
    (this.listeners[type] || []).forEach(function (fn) { fn(event || { preventDefault: function () {} }); });
  },
  focus: function () {}, select: function () {}, setSelectionRange: function () {},
};
function find(node, pred) {
  if (pred(node)) return node;
  for (var i = 0; i < node.childNodes.length; i++) {
    var hit = find(node.childNodes[i], pred);
    if (hit) return hit;
  }
  return null;
}

var ids = {};
["cards", "errors", "agent-wait", "waiting", "say-form", "say-text", "say-send", "say-status",
 "say-log", "desk-fresh", "desk-router"].forEach(function (id) { ids[id] = new FakeNode("div"); });
var doc = new FakeNode("#document");
doc.visibilityState = "visible";
doc.body = new FakeNode("body");
doc.getElementById = function (id) { return ids[id] || null; };
doc.createElement = function (tag) { return new FakeNode(tag); };
var win = new FakeNode("#window");

var timers = [];
var fetched = [];
var api = null;            // /api/agent 下一次的回答：对象 → 200；null → 网络断了
var realSetImmediate = setImmediate;

global.document = doc;
global.window = win;
global.setTimeout = function (fn, ms) { var t = { fn: fn, ms: ms }; timers.push(t); return t; };
global.clearTimeout = function (t) { var at = timers.indexOf(t); if (at >= 0) timers.splice(at, 1); };
global.fetch = function (url) {
  fetched.push(url);
  function reply(body, status) {
    return Promise.resolve({ ok: (status || 200) < 400, status: status || 200,
                             json: function () { return Promise.resolve(body); } });
  }
  if (url === "/api/agent") return api === null ? Promise.reject(new Error("网络断了")) : reply(api);
  if (url === "/api/agent/say") return reply({ auto: false, used: 0, cap: 40, messages: [], errors: [] });
  if (url.indexOf("/api/agent/dispatch") === 0) {
    return reply({ ok: true, key: "research:zucai:26166:dispatch:2026-11-17", desc: "补研究",
                   commands: ["nutmeg research run --day 2026-11-17"], can_confirm: false,
                   cli: "uv run nutmeg research run --day 2026-11-17",
                   router: { state: "down", at: null, text: "路由没装载或没在跑（没有心跳）：派发了也不会开工。" } });
  }
  return reply({}, 404);
};
function flush() {
  return new Promise(function (done) { realSetImmediate(function () { realSetImmediate(done); }); });
}
function cardsApi(stage, minute, extra) {
  var cards = [
    { thread: "zucai:26166", title: "足彩 26166", stage: stage, deadline: "2026-11-17 22:00",
      steps: [{ name: "研究", done: false, note: "3/14" }], waiting: ["Jun：出票或登记不买"], refs: [],
      href: "/issue/26166", href_label: "打开期页",
      actions: [{ verb: "research-run", label: "补研究", desc: "补研究" }] },
    { thread: "ops", title: "运维", stage: "正常", deadline: null, steps: [], waiting: [], refs: [],
      href: "/runs", href_label: "看作业进度", actions: [] },
  ].concat(extra || []);
  return { now: "2026-11-17T15:" + minute + "+08:00", cards: cards, errors: [], dispatch_on: false,
           waiting: [{ thread: "zucai:26166", title: "足彩 26166", text: "Jun：出票或登记不买",
                       deadline: "2026-11-17 22:00", left: "剩 7 小时", href: "/issue/26166",
                       href_label: "打开期页" }],
           router: { state: "down", at: null, text: "路由没装载或没在跑（没有心跳）：派发了也不会开工。" } };
}
function snapshot(label, more) {
  var out = { step: label, cards: ids.cards.childNodes.length, waiting: ids.waiting.textContent,
              fresh: ids["desk-fresh"].textContent, fresh_class: ids["desk-fresh"].className,
              router: ids["desk-router"].textContent, timers: timers.map(function (t) { return t.ms; }),
              agent_fetches: fetched.filter(function (u) { return u === "/api/agent"; }).length,
              typed: ids["say-text"].value, first_card: ids.cards.childNodes[0]
                ? ids.cards.childNodes[0].textContent : "" };
  Object.keys(more || {}).forEach(function (k) { out[k] = more[k]; });
  console.log(JSON.stringify(out));
}
function tick() {                      // 到点：跑掉挂着的那个刷新定时器
  var due = timers.filter(function (t) { return t.ms >= 30000; });
  due.forEach(function (t) { global.clearTimeout(t); t.fn(); });
  return flush();
}

(async function () {
  api = cardsApi("研究", "00");
  require(require("path").resolve(process.argv[2]));
  await flush();
  snapshot("loaded");

  ids["say-text"].value = "打到一半";
  var box = ids.cards.childNodes[0];
  var button = find(box, function (n) { return n.tagName === "button" && n.textContent === "补研究"; });
  button.fire("click");
  await flush();
  var panel = find(box, function (n) { return n.className === "desk-panel"; });
  var opened = panel.childNodes.length;
  snapshot("previewed", { panel_hidden: panel.hidden, panel_children: opened });

  api = cardsApi("核验", "01", [{ thread: "exps", title: "实验", stage: "在跑", deadline: null,
                                  steps: [], waiting: [], refs: [], href: "/lab",
                                  href_label: "看实验室", actions: [] }]);
  await tick();
  snapshot("refreshed", {
    same_box: ids.cards.childNodes[0] === box, panel_in_box: panel.parentNode === box,
    panel_hidden: panel.hidden, panel_kept: panel.childNodes.length === opened });

  api = null;
  await tick();
  snapshot("failed", { panel_in_box: panel.parentNode === box });

  doc.visibilityState = "hidden";
  doc.fire("visibilitychange");
  await flush();
  snapshot("hidden");

  api = cardsApi("核验", "09");
  doc.visibilityState = "visible";
  doc.fire("visibilitychange");
  await flush();
  snapshot("visible", { panel_in_box: panel.parentNode === ids.cards.childNodes[0] });
})().catch(function (err) { console.error(err.stack || err); process.exit(1); });
