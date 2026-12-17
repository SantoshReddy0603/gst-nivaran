// Keeps the app shell available offline. The six sample notices and their recorded results are part of
// the app's own scripts, so cached pages can still open them without a network.
// The page registers /sw.js?v=<build id>, so each build has its own cache.
const CACHE = `gstn-shell-${new URL(self.location.href).searchParams.get("v") || "dev"}`;
const SHELL = ["/", "/login", "/read", "/inbox", "/match", "/draft", "/early", "/suppliers", "/clients", "/how-it-works", "/outward", "/adaption", "/manifest.webmanifest", "/icon-192.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      // the build before this one stays: a page that is still open uses its files
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).slice(0, -1).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

async function remember(req, res) {
  if (res.ok) (await caches.open(CACHE)).put(req, res.clone());
  return res;
}

async function saved(req) {
  return (await (await caches.open(CACHE)).match(req)) || caches.match(req);
}

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin) return;
  if (req.mode === "navigate") {
    // pages: the network first, the last good copy when offline
    e.respondWith(fetch(req).then((res) => remember(req, res)).catch(() => saved(req).then((r) => r || saved("/"))));
  } else if (url.pathname.startsWith("/_next/static/") || SHELL.includes(url.pathname)) {
    // built files never change under the same name
    e.respondWith(saved(req).then((r) => r || fetch(req).then((res) => remember(req, res))));
  }
});
