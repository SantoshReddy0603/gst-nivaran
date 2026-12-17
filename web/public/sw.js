// Keeps the app shell available offline. The six sample notices and their recorded results are part of
// the app's own scripts, so cached pages can still open them without a network.
const CACHE = "gstn-shell-v2";
const SHELL = ["/", "/inbox", "/how-it-works", "/outward", "/adaption", "/manifest.webmanifest", "/icon-192.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

async function remember(req, res) {
  if (res.ok) (await caches.open(CACHE)).put(req, res.clone());
  return res;
}

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin) return;
  if (req.mode === "navigate") {
    // pages: the network first, the last good copy when offline
    e.respondWith(fetch(req).then((res) => remember(req, res)).catch(() => caches.match(req).then((r) => r || caches.match("/"))));
  } else if (url.pathname.startsWith("/_next/static/") || SHELL.includes(url.pathname)) {
    // built files never change under the same name
    e.respondWith(caches.match(req).then((r) => r || fetch(req).then((res) => remember(req, res))));
  }
});
