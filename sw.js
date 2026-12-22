/* GAMACODE service worker: minimal network-passthrough worker.
   Registers for PWA installability without caching authenticated API responses. */
self.addEventListener("install", function () { self.skipWaiting(); });
self.addEventListener("activate", function (event) {
  event.waitUntil(self.clients.claim());
});
