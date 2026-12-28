/* GAMACODE service worker: offline shell cache + network passthrough + Web Push display + PWA share target intake. */
var SHELL_CACHE = "gamacode-shell-v3";
var SHELL_ASSETS = ["/ui", "/ui/app.js", "/ui/theme-boot.js", "/ui/style.css", "/ui/opencode.css",
  "/ui/mobile.css", "/ui/clean.css", "/ui/polish.css", "/ui/pwa.css", "/ui/live-panels.js",
  "/ui/pwa.js", "/ui/i18n.js", "/ui/feedback.js", "/ui/vendor/xterm.css",
  "/ui/vendor/xterm.min.js", "/ui/vendor/addon-fit.min.js", "/manifest.json",
  "/icon-192.png", "/icon-512.png"];
self.addEventListener("install", function (event) {
  try { event.waitUntil(caches.open(SHELL_CACHE).then(function (c) { return c.addAll(SHELL_ASSETS).catch(function () {}); }).catch(function () {})); } catch (e) {}
  self.skipWaiting();
});
self.addEventListener("activate", function (event) {
  try { event.waitUntil(caches.keys().then(function (ks) { return Promise.all(ks.map(function (k) { if (k.indexOf("gamacode-shell-") === 0 && k !== SHELL_CACHE) return caches.delete(k); })); }).catch(function () {})); } catch (e) {}
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", function (event) {
  try {
    var req = event.request;
    if (req.method === "GET") {
      try {
        var u0 = new URL(req.url);
        var same = u0.origin === self.location.origin;
        var p0 = u0.pathname || "";
        var din = p0 === "/stream" || p0 === "/sse" || p0 === "/chat" || p0 === "/chat_stream" ||
                  p0 === "/health" || p0 === "/models" || p0.indexOf("/session") === 0 ||
                  p0.indexOf("/api") === 0 || p0.indexOf("/mcp") === 0 || p0.indexOf("/term") === 0;
        if (same && !din && (req.mode === "navigate" || p0.indexOf("/ui/") === 0 || p0 === "/ui" ||
            p0 === "/manifest.json" || p0 === "/sw.js" || /\.(?:png|ico|svg|css|js)$/.test(p0))) {
          /* CACHE_NORM_V1: cache by origin+pathname (ignore ?v=... and never cache ?token=... URL) */
          var cacheKey = u0.origin + p0;
          event.respondWith(fetch(req).then(function (r) {
            try { if (r && r.ok && p0 !== "/sw.js") { var cl = r.clone(); caches.open(SHELL_CACHE).then(function (c) { c.put(cacheKey, cl).catch(function () {}); }).catch(function () {}); } } catch (eC) {}
            return r;
          }).catch(function () {
            return caches.match(cacheKey).then(function (hit) {
              if (hit) return hit;
              if (req.mode === "navigate") return caches.match("/ui").then(function (h2) { return h2 || caches.match("/") || new Response("GAMACODE offline", { status: 503, headers: { "Content-Type": "text/plain" } }); });
              return new Response("", { status: 504 });
            });
          }));
          return;
        }
      } catch (eF) {}
    }
    if (req.method !== "POST") return;
    var u = new URL(req.url);
    if (u.pathname !== "/ui/share-target") return;
    event.respondWith((async function () {
      try {
        var form = await req.formData();
        var cache = await caches.open("gamacode-share-v1");
        var keys = [];
        for (const k of (await cache.keys())) keys.push(k);
        for (const k of keys) { try { await cache.delete(k); } catch (e) {} }
        var files = [];
        try { files = (form.getAll("files") || []).filter(function (f) { return f && (f.size || f.name); }); } catch (eF) { files = []; }
        var meta = { title: String(form.get("title") || ""), text: String(form.get("text") || ""), url: String(form.get("url") || ""),
                     files: files.map(function (f) { return { name: f.name || "shared.bin", type: f.type || "application/octet-stream" }; }) };
        await cache.put("/__meta", new Response(JSON.stringify(meta), { headers: { "Content-Type": "application/json" } }));
        for (var i = 0; i < files.length; i++) {
          await cache.put("/file/" + i, new Response(files[i], { headers: { "Content-Type": files[i].type || "application/octet-stream" } }));
        }
        return Response.redirect("/ui?shared=1", 303);
      } catch (e) {
        return Response.redirect("/ui", 303);
      }
    })());
  } catch (e) {}
});

self.addEventListener("push", function (event) {
  var data = {};
  try { data = event.data ? event.data.json() : {}; } catch (e) { try { data = { body: event.data ? event.data.text() : "" }; } catch (e2) { data = {}; } }
  event.waitUntil((async function () {
    try {
      var cs = await clients.matchAll({ type: "window", includeUncontrolled: true });
      /* suppress push notification while any GAMACODE window is visible/focused */
      if (cs.some(function (c) { return c.visibilityState === "visible"; })) return;
    } catch (e) {}
    try {
      await self.registration.showNotification(String(data.title || "GAMACODE"), {
        body: String(data.body || ""), tag: String(data.tag || "gamacode"),
        data: { url: String(data.url || "/ui") }, icon: "/icon-192.png", badge: "/icon-192.png"
      });
    } catch (e) {}
  })());
});

self.addEventListener("notificationclick", function (event) {
  event.notification.close();
  var url = "/ui";
  try { url = (event.notification.data && event.notification.data.url) || "/ui"; } catch (e) {}
  event.waitUntil((async function () {
    try {
      var cs = await clients.matchAll({ type: "window", includeUncontrolled: true });
      for (const c of cs) {
        try { if (c.url && c.url.indexOf("/ui") !== -1) { if (c.navigate) await c.navigate(url); return c.focus(); } } catch (e) {}
      }
      return clients.openWindow(url);
    } catch (e) { return clients.openWindow(url); }
  })());
});
