/* Nur fuer die Hinweisseite ohne Verbindung. Das Spiel selbst braucht den Server. */
self.addEventListener("install", e => { self.skipWaiting(); e.waitUntil(caches.open("fcm-1").then(c => c.add("/app/offline.html"))); });
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", e => {
  if (e.request.mode === "navigate") e.respondWith(fetch(e.request).catch(() => caches.match("/app/offline.html")));
});
