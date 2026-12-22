const scoped = (path) => new URL(path, self.registration.scope).href;
const publicFiles = new Set(assets.map(scoped));
self.addEventListener("install", (event) =>
  event.waitUntil(
    caches.open(version).then((cache) => cache.addAll([...publicFiles])),
  ),
);
self.addEventListener("activate", (event) =>
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys())
        if (name.startsWith("fp-planner-") && name !== version)
          await caches.delete(name);
      await self.clients.claim();
    })(),
  ),
);
self.addEventListener("fetch", (event) => {
  const req = event.request;
  const target =
    req.url === self.registration.scope ? scoped("index.html") : req.url;
  if (req.method === "GET" && publicFiles.has(target))
    event.respondWith(
      caches
        .open(version)
        .then((cache) => cache.match(target))
        .then((hit) => hit || Response.error()),
    );
});
