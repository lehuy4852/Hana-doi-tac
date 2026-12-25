/* Posts page (2026-12-25): auto-posting to Facebook Pages from Google Drive links.
 *
 * The owner pastes one Drive folder link per Page; the server (server/page_autopost.py) reads it every 15 minutes and
 * posts each sub-folder at the time in its name. This page shows the three parts that work together (Zalo assistant,
 * Page assistant, auto-posting), the links, a calendar coloured by Page, and what has to be fixed on Drive. It also sets
 * the Zalo group told about complaints (server/page_alerts.py). There is no composer: posts are made on Drive.
 *
 * Render helpers are pure (tested with node); `mount` wires the API. */
(function () {
  "use strict";

  var COLORS = ["#6366f1", "#e0527a", "#0ea5a4", "#e08a1e", "#3b82f6", "#a855f7", "#65a30d", "#ef4444"];
  function tw(key, vars) { return (typeof window !== "undefined" && window.t) ? window.t(key, vars) : key; }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function ic(name) { return (typeof window !== "undefined" && window.ic) ? window.ic(name) : ""; }
  // Long explanations open from an (i) button; without info-tip.js (Node tests) the text is drawn open.
  function infoPair(html, label) {
    return (typeof window !== "undefined" && window.JavisInfo) ? window.JavisInfo.pair(html, label) : '<p class="pp-hint">' + html + "</p>";
  }
  var STATE_KEY = { waiting: "pp.st.waiting", posting: "pp.st.posting", posted: "pp.st.posted", failed: "pp.st.failed", missed: "pp.st.missed",
    held: "pp.st.held", fix: "pp.st.fix" };
  var DAY_KEYS = ["pp.dow.mon", "pp.dow.tue", "pp.dow.wed", "pp.dow.thu", "pp.dow.fri", "pp.dow.sat", "pp.dow.sun"];
  function pad(n) { return String(n).padStart(2, "0"); }
  function dayKey(d) { return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()); }

  // Wall-clock parts of a unix time in Hana's timezone: folder names are read in that zone, so the calendar must be too,
  // even when the browser sits in another country.
  function zoned(ts, tz) {
    var o = {}, opt = { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" };
    var fmt;
    try { fmt = new Intl.DateTimeFormat("en-GB", Object.assign({ timeZone: tz || undefined }, opt)); }
    catch (e) { fmt = new Intl.DateTimeFormat("en-GB", opt); }
    fmt.formatToParts(new Date(ts * 1000)).forEach(function (p) { o[p.type] = p.value; });
    return { day: o.year + "-" + o.month + "-" + o.day, time: o.hour + ":" + o.minute, dm: o.day + "/" + o.month };
  }
  function postState(p) { return p.state === "waiting" && (p.errors || []).length ? "fix" : p.state; }
  function colorOf(pages, id) {
    var i = (pages || []).findIndex(function (p) { return p.id === id; });
    return COLORS[(i < 0 ? 0 : i) % COLORS.length];
  }
  // The days drawn: Monday-first week, or six weeks around a month.
  function calendarDays(anchor, view) {
    var a = new Date(anchor.getFullYear(), anchor.getMonth(), view === "month" ? 1 : anchor.getDate());
    var start = new Date(a.getFullYear(), a.getMonth(), a.getDate() - ((a.getDay() + 6) % 7)), out = [];
    for (var i = 0; i < (view === "month" ? 42 : 7); i++) out.push(new Date(start.getFullYear(), start.getMonth(), start.getDate() + i));
    return out;
  }

  function calendarHtml(data, anchor, view, off, nowTs) {
    var byDay = {}, today = zoned(nowTs || Date.now() / 1000, data.tz).day;
    data.posts.forEach(function (p) {
      var ts = p.at || p.posted_at;
      if (!ts || off[p.page]) return;
      var z = zoned(ts, data.tz);
      (byDay[z.day] = byDay[z.day] || []).push({ p: p, time: z.time, ts: ts });
    });
    var head = DAY_KEYS.map(function (d) { return '<div class="pp-dow">' + esc(tw(d)) + "</div>"; }).join("");
    var cells = calendarDays(anchor, view).map(function (d) {
      var key = dayKey(d), list = (byDay[key] || []).sort(function (a, b) { return a.ts - b.ts; });
      var cls = "pp-day" + (key === today ? " today" : "") + (list.length ? "" : " none") + (view === "month" && d.getMonth() !== anchor.getMonth() ? " out" : "");
      return '<div class="' + cls + '"><span>' + pad(d.getDate()) + "/" + pad(d.getMonth() + 1) + "</span>" + list.map(function (e) {
        var st = postState(e.p), label = e.p.caption || e.p.folder_name;
        return '<button type="button" class="pp-ev ' + esc(st) + '" data-open="' + esc(e.p.key) + '" style="--pc:' + colorOf(data.pages, e.p.page) + '" title="'
          + esc(e.p.page_name + " · " + tw(STATE_KEY[st])) + '">' + (st === "posted" ? ic("check") + " " : st === "fix" || st === "failed" ? ic("triangle-alert") + " " : "") + e.time + " " + esc(label.slice(0, 60)) + "</button>";
      }).join("") + "</div>";
    }).join("");
    return '<div class="pp-cal ' + view + '">' + head + cells + "</div>";
  }

  function partsHtml(data, alerts) {
    var linked = data.pages.filter(function (p) { return p.link; }).length;
    var waiting = data.pages.reduce(function (n, p) { return n + p.waiting; }, 0);
    var nicks = (alerts && alerts.nicks) || [];
    function part(cls, icon, title, line, act, label) {
      return '<div class="pp-part ' + cls + '"><b>' + ic(icon) + esc(title) + '</b><span class="pp-hint">' + line + "</span>"
        + '<button type="button" class="pp-btn" data-do="' + act + '">' + esc(label) + "</button></div>";
    }
    return '<div class="pp-parts">'
      + part("pp-zalo", "message-circle", tw("pp.part.zalo"), nicks.length ? '<span class="pp-good">' + ic("check") + "</span> " + esc(nicks.map(function (n) { return n.name; }).join(", ")) : esc(tw("pp.part.zalo_none")),
        nicks.length ? "alerts" : "connect", nicks.length ? tw("pp.part.zalo_btn") : tw("pp.connect"))
      + part("pp-page", "headset", tw("pp.part.page"), data.pages.length ? '<span class="pp-good">' + ic("check") + "</span> " + esc(tw("pp.part.page_on", { n: data.pages.length })) : esc(tw("pp.part.page_none")),
        data.pages.length ? "bots" : "connect", data.pages.length ? tw("pp.part.page_btn") : tw("pp.connect"))
      + part("pp-post", "calendar", tw("pp.part.post"), linked ? '<span class="pp-good">' + ic("check") + "</span> " + esc(tw("pp.part.post_on", { n: linked, w: waiting })) : esc(tw("pp.part.post_none")),
        "links", tw("pp.part.post_btn"))
      + "</div>";
  }

  function linksHtml(data) {
    if (!data.pages.length) return '<p class="pp-hint">' + esc(tw("pp.no_pages")) + "</p>";
    return data.pages.map(function (p) {
      var msg = p.error ? '<span class="pp-err">' + esc(p.error) + "</span>"
        : p.link ? '<span class="pp-good">' + ic("check") + " " + esc(p.folder_name) + "</span> · " + esc(tw("pp.counts", { w: p.waiting, d: p.posted, f: p.to_fix })) : esc(tw("pp.link_none"));
      return '<form class="pp-link" data-link="' + esc(p.id) + '"><span class="pp-name"><span class="pp-dot" style="--pc:' + colorOf(data.pages, p.id) + '"></span>' + esc(p.name) + "</span>"
        + '<input class="pp-in" name="link" value="' + esc(p.link) + '" placeholder="' + esc(tw("pp.link_ph")) + '" aria-label="' + esc(tw("pp.link_label", { page: p.name })) + '">'
        + '<span class="pp-row"><button class="pp-btn pri">' + esc(tw("pp.save")) + "</button>"
        + (p.link ? '<button type="button" class="pp-btn del" data-unlink="' + esc(p.id) + '">' + esc(tw("pp.unlink")) + "</button>" : "") + "</span>"
        + '<span class="pp-hint pp-msg">' + msg + "</span></form>";
    }).join("");
  }

  function warningsHtml(data) {
    function row(p, text) {
      return '<li><button type="button" class="pp-open" data-open="' + esc(p.key) + '">' + esc(p.page_name + " › " + p.folder_name) + "</button>: " + esc(text) + "</li>";
    }
    var fix = data.posts.filter(function (p) { return postState(p) === "fix"; });
    var failed = data.posts.filter(function (p) { return p.state === "failed"; });
    return (failed.length ? '<div class="pp-warn bad"><b>' + esc(tw("pp.failed_n", { n: failed.length })) + "</b><ul>" + failed.map(function (p) { return row(p, p.post_error); }).join("") + "</ul></div>" : "")
      + (fix.length ? '<div class="pp-warn"><b>' + esc(tw("pp.fix_n", { n: fix.length })) + "</b><ul>" + fix.slice(0, 15).map(function (p) { return row(p, p.errors[0]); }).join("") + "</ul></div>" : "");
  }

  function detailHtml(p, data) {
    var st = postState(p), files = p.video ? [p.video] : (p.photos || []), z = p.at ? zoned(p.at, data.tz) : null;
    var can = p.state !== "posted" && p.state !== "posting";
    return '<div class="pp-card"><div class="pp-row"><span class="pp-tag ' + esc(st) + '">' + esc(tw(STATE_KEY[st])) + '</span><span class="pp-dot" style="--pc:' + colorOf(data.pages, p.page) + '"></span><b>'
      + esc(p.page_name) + '</b><span class="pp-hint">' + (z ? z.time + " · " + z.dm : esc(tw("pp.no_time"))) + '</span><span class="pp-sp"></span><button type="button" class="pp-btn" data-do="close">' + esc(tw("pp.close")) + "</button></div>"
      + '<div class="pp-thumbs">' + files.map(function (f) { return '<img loading="lazy" alt="' + esc(f.name) + '" src="/page-posts/thumb/' + encodeURIComponent(f.id) + '">'; }).join("") + "</div>"
      + (p.video ? '<div class="pp-hint">' + esc(p.video.name + " · " + tw(p.video.reel ? "pp.as_reel" : "pp.as_video")) + "</div>" : "")
      + '<div class="pp-cap">' + esc(p.caption || tw("pp.no_caption")) + "</div>"
      + (p.errors || []).map(function (e) { return '<div class="pp-err">' + ic("triangle-alert") + " " + esc(e) + "</div>"; }).join("") + (p.post_error ? '<div class="pp-err">' + ic("triangle-alert") + " " + esc(p.post_error) + "</div>" : "")
      + '<div class="pp-row" style="margin-top:10px"><a class="pp-btn" target="_blank" rel="noopener" href="https://drive.google.com/drive/folders/' + encodeURIComponent(p.folder_id) + '">' + esc(tw("pp.open_drive")) + "</a>"
      + (can ? '<button type="button" class="pp-btn pri" data-act="post_now" data-key="' + esc(p.key) + '">' + esc(tw("pp.post_now")) + "</button>" : "")
      + (p.state === "waiting" ? '<button type="button" class="pp-btn" data-act="hold" data-key="' + esc(p.key) + '">' + esc(tw("pp.hold")) + "</button>" : "")
      + (p.state === "held" ? '<button type="button" class="pp-btn" data-act="unhold" data-key="' + esc(p.key) + '">' + esc(tw("pp.unhold")) + "</button>" : "")
      + (p.state === "posted" && p.fb_id ? '<a class="pp-btn" target="_blank" rel="noopener" href="https://www.facebook.com/' + encodeURIComponent(p.fb_id) + '">' + esc(tw("pp.open_fb")) + "</a>" : "")
      + '</div><p class="pp-hint" data-say>' + esc(can ? tw("pp.edit_hint") : "") + "</p></div>";
  }

  function alertsHtml(a, tz) {
    if (!a) return "";
    var log = a.alerts.length ? "<details><summary>" + esc(tw("pp.al.recent", { n: a.alerts.length })) + "</summary>" + a.alerts.map(function (x) {
      var z = zoned(x.at, tz);
      return '<div class="pp-hint">' + z.time + " " + z.dm + " · " + esc(x.page_name) + " · <b>" + esc(x.customer) + "</b>: " + esc(x.message)
        + (x.zalo === "failed" ? ' <span class="pp-err">' + esc(tw("pp.al.not_sent") + " " + x.zalo_error) + "</span>" : "") + "</div>";
    }).join("") + "</details>" : "";
    return '<form class="pp-card" id="ppAlerts"><h3>' + esc(tw("pp.al.title")) + "</h3>" + infoPair(esc(tw("pp.al.what")), tw("pp.explain"))
      + (a.nicks.length ? '<div class="pp-form"><label>' + esc(tw("pp.al.nick")) + '<select class="pp-in" name="conn_id"><option value="">' + esc(tw("pp.al.pick")) + "</option>"
        + a.nicks.map(function (n) { return '<option value="' + esc(n.id) + '"' + (n.id === a.conn_id ? " selected" : "") + ">" + esc(n.name) + "</option>"; }).join("") + "</select></label>"
        + "<label>" + esc(tw("pp.al.group")) + '<select class="pp-in" name="group_id">' + (a.group_id ? '<option value="' + esc(a.group_id) + '">' + esc(a.group_name) + "</option>" : '<option value="">' + esc(tw("pp.al.pick_nick")) + "</option>") + "</select></label>"
        + '<label class="wide">' + esc(tw("pp.al.complaint")) + '<textarea class="pp-in" rows="2" name="complaint_reply">' + esc(a.complaint_reply) + "</textarea></label>"
        + '<label class="wide">' + esc(tw("pp.al.handoff")) + '<textarea class="pp-in" rows="2" name="handoff_reply">' + esc(a.handoff_reply) + "</textarea></label></div>"
        + '<div class="pp-row" style="margin-top:12px"><button class="pp-btn pri">' + esc(tw(a.on ? "pp.save" : "pp.al.turn_on")) + "</button>"
        + (a.on ? '<button type="button" class="pp-btn del" data-do="alerts-off">' + esc(tw("pp.al.turn_off")) + "</button>" : "") + '<span class="pp-hint" data-say>' + (a.on ? '<span class="pp-good">' + ic("check") + " " + esc(tw("pp.al.is_on", { group: a.group_name })) + "</span>" : "") + "</span></div>"
        : '<p class="pp-hint">' + esc(tw("pp.part.zalo_none")) + "</p>") + log + "</form>";
  }

  function mount(root) {
    var S = { data: null, alerts: null, view: "week", anchor: new Date(), off: {}, open: "", panel: "", busy: false };
    root.classList.add("pp-host");
    root.innerHTML = '<div class="pp-root"><div class="pp-hint">' + esc(tw("common.loading")) + "</div></div>";
    var box = root.firstElementChild;

    function api(path, body) {
      return fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}).then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (!r.ok || j.error) throw new Error(j.error || "HTTP " + r.status);
          return j;
        });
      });
    }
    function rangeLabel() {
      if (S.view === "month") return pad(S.anchor.getMonth() + 1) + "/" + S.anchor.getFullYear();
      var d = calendarDays(S.anchor, "week"), f = function (x) { return pad(x.getDate()) + "/" + pad(x.getMonth() + 1); };
      return f(d[0]) + " – " + f(d[6]);
    }
    function draw() {
      var d = S.data, openPost = d.posts.find(function (p) { return p.key === S.open; });
      var noLinks = !d.pages.some(function (p) { return p.link; });
      box.innerHTML = partsHtml(d, S.alerts)
        + (S.panel === "alerts" ? alertsHtml(S.alerts, d.tz) : "")
        + (S.panel === "links" || noLinks || !d.has_key ? '<div class="pp-card" id="ppLinks"><h3>' + esc(tw("pp.links_title")) + "</h3>"
          + '<form class="pp-row" id="ppKey" style="margin-bottom:8px"><b>' + esc(tw("pp.key")) + "</b>" + (d.has_key ? '<span class="pp-tag posted">' + esc(tw("pp.key_ok")) + "</span>" : "")
          + '<input class="pp-in" name="key" type="password" autocomplete="off" placeholder="AIza…" aria-label="' + esc(tw("pp.key")) + '" style="flex:1"><button class="pp-btn">' + esc(tw("pp.save")) + '</button><span class="pp-hint" data-say style="flex-basis:100%"></span></form>' + infoPair(esc(tw("pp.key_how")), tw("pp.key_get"))
          + linksHtml(d) + "<details" + (noLinks ? " open" : "") + "><summary>" + esc(tw("pp.how")) + '</summary><p class="pp-hint">' + esc(tw("pp.how_share")) + '</p><div class="pp-tree">' + esc(tw("pp.tree")) + '</div><p class="pp-hint">' + esc(tw("pp.how_rules")) + "</p></details></div>" : "")
        + warningsHtml(d)
        + '<div class="pp-card"><div class="pp-row"><span class="pp-seg"><button type="button" data-view="week" class="' + (S.view === "week" ? "on" : "") + '">' + esc(tw("pp.week")) + '</button><button type="button" data-view="month" class="' + (S.view === "month" ? "on" : "") + '">' + esc(tw("pp.month")) + "</button></span>"
        + '<button type="button" class="pp-btn" data-go="-1" aria-label="' + esc(tw("pp.prev")) + '">‹</button><b>' + rangeLabel() + '</b><button type="button" class="pp-btn" data-go="1" aria-label="' + esc(tw("pp.next")) + '">›</button><button type="button" class="pp-btn" data-go="0">' + esc(tw("pp.today")) + '</button><span class="pp-sp"></span>'
        + '<span class="pp-hint" id="ppWhen">' + (d.scanned_at ? esc(tw("pp.scanned", { t: zoned(d.scanned_at, d.tz).time, m: d.scan_minutes })) : "") + '</span><button type="button" class="pp-btn pri" data-do="scan">' + esc(tw("pp.scan")) + "</button></div>"
        + (d.pages.length > 1 ? '<div class="pp-row" style="margin-top:10px">' + d.pages.map(function (p) { return '<button type="button" class="pp-chip' + (S.off[p.id] ? " off" : "") + '" aria-pressed="' + !S.off[p.id] + '" data-filter="' + esc(p.id) + '"><span class="pp-dot" style="--pc:' + colorOf(d.pages, p.id) + '"></span>' + esc(p.name) + "</button>"; }).join("") + "</div>" : "")
        + calendarHtml(d, S.anchor, S.view, S.off) + "</div>"
        + '<div id="ppDetail">' + (openPost ? detailHtml(openPost, d) : "") + "</div>";
      box.querySelectorAll(".pp-thumbs img").forEach(function (img) {
        img.onerror = function () { var x = document.createElement("div"); x.className = "pp-noimg"; x.innerHTML = ic("image"); img.replaceWith(x); };
      });
    }
    function toPanel(id) { var el = box.querySelector(id); if (el) el.scrollIntoView({ behavior: "smooth", block: "nearest" }); }
    function openPost(key) { S.open = key; draw(); toPanel("#ppDetail"); }
    // Run one request: the message goes beside what was pressed, and the page redraws only when it worked.
    function run(promise, sayEl, wait) {
      if (S.busy) return;
      S.busy = true;
      if (sayEl) sayEl.textContent = wait || tw("pp.working");
      return promise().then(function (j) { S.busy = false; if (j && j.posts) S.data = j; if (j && j.nicks) S.alerts = j; draw(); }, function (e) {
        S.busy = false;
        if (sayEl) sayEl.innerHTML = '<span class="pp-err">' + esc(e.message) + "</span>";
      });
    }
    function loadGroups(conn) {
      var sel = box.querySelector('#ppAlerts [name="group_id"]');
      if (!sel || !conn) return;
      sel.innerHTML = '<option value="">' + esc(tw("pp.working")) + "</option>";
      api("/page-alerts/groups?conn_id=" + encodeURIComponent(conn)).then(function (j) {
        sel.innerHTML = '<option value="">' + esc(tw("pp.al.pick")) + "</option>" + j.groups.map(function (g) {
          return '<option value="' + esc(g.id) + '"' + (g.id === S.alerts.group_id ? " selected" : "") + ">" + esc(g.name + " (" + g.members + ")") + "</option>";
        }).join("");
      }, function (e) { sel.innerHTML = '<option value="">' + esc(e.message) + "</option>"; });
    }

    box.addEventListener("click", function (e) {
      var b = e.target.closest("button"); if (!b || !S.data) return;
      var x = b.dataset;
      if (x.open) return openPost(x.open);
      if (x.view) { S.view = x.view; return draw(); }
      if (x.filter) { S.off[x.filter] = !S.off[x.filter]; return draw(); }
      if (x.go) {
        var n = Number(x.go), a = S.anchor;
        S.anchor = !n ? new Date() : S.view === "week" ? new Date(a.getFullYear(), a.getMonth(), a.getDate() + 7 * n) : new Date(a.getFullYear(), a.getMonth() + n, 1);
        return draw();
      }
      if (x.unlink) {
        if (!confirm(tw("pp.unlink_ask"))) return;
        return run(function () { return api("/page-posts/folder", { page: x.unlink, link: "" }); }, b.closest("form").querySelector(".pp-msg"));
      }
      if (x.act) {
        var p = S.data.posts.find(function (q) { return q.key === x.key; });
        if (x.act === "post_now" && !confirm(tw("pp.post_now_ask", { page: p.page_name }))) return;
        return run(function () { return api("/page-posts/act", { key: x.key, act: x.act }); }, box.querySelector("#ppDetail [data-say]"), tw(x.act === "post_now" ? "pp.sending" : "pp.working"));
      }
      if (x.do === "close") { S.open = ""; return draw(); }
      if (x.do === "links") { S.panel = S.panel === "links" ? "" : "links"; draw(); return toPanel("#ppLinks"); }
      if (x.do === "alerts") {
        S.panel = S.panel === "alerts" ? "" : "alerts"; draw(); toPanel("#ppAlerts");
        return S.panel ? loadGroups(S.alerts && S.alerts.conn_id) : undefined;
      }
      if (x.do === "alerts-off") return run(function () { return api("/page-alerts/settings", { on: false }); }, b.parentElement.querySelector("[data-say]"));
      if (x.do === "scan") return run(function () { return api("/page-posts/scan", {}); }, box.querySelector("#ppWhen"), tw("pp.scanning"));
      if (x.do === "connect" && window.JavisNav) return window.JavisNav.go("mcp");
      if (x.do === "bots" && window.JavisNav) return window.JavisNav.go("chatbots");
    });
    box.addEventListener("change", function (e) { if (e.target.name === "conn_id") loadGroups(e.target.value); });
    box.addEventListener("submit", function (e) {
      e.preventDefault();
      var f = e.target;
      if (f.id === "ppKey") return run(function () { return api("/page-posts/key", { api_key: f.key.value }); }, f.querySelector("[data-say]"));
      if (f.dataset.link) return run(function () { return api("/page-posts/folder", { page: f.dataset.link, link: f.link.value.trim() }); }, f.querySelector(".pp-msg"), tw("pp.opening"));
      if (f.id === "ppAlerts") {
        var opt = f.group_id.selectedOptions[0];
        return run(function () {
          return api("/page-alerts/settings", { on: true, conn_id: f.conn_id.value, group_id: f.group_id.value, group_name: opt ? opt.textContent.replace(/ \(\d+\)$/, "") : "",
            complaint_reply: f.complaint_reply.value, handoff_reply: f.handoff_reply.value });
        }, f.querySelector("[data-say]"));
      }
    });
    return Promise.all([api("/page-posts"), api("/page-alerts").catch(function () { return null; })]).then(function (got) {
      S.data = got[0]; S.alerts = got[1]; draw();
    }, function (e) { box.innerHTML = '<div class="pp-err">' + esc(e.message) + "</div>"; });
  }

  var out = { mount: mount, zoned: zoned, postState: postState, calendarDays: calendarDays, calendarHtml: calendarHtml, partsHtml: partsHtml,
    linksHtml: linksHtml, warningsHtml: warningsHtml, detailHtml: detailHtml, alertsHtml: alertsHtml };
  if (typeof module !== "undefined" && module.exports) module.exports = out;
  if (typeof window !== "undefined") window.JavisPagePosts = out;
})();
