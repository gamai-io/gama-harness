/* GAMACODE service worker: network passthrough + Web Push display + PWA share target intake. */
self.addEventListener("install", function () { self.skipWaiting(); });
self.addEventListener("activate", function (event) { event.waitUntil(self.clients.claim()); });

self.addEventListener("fetch", function (event) {
  try {
    var req = event.request;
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
