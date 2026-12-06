// Tripwire service worker.
//
// What it does, and nothing more:
//  1. Caches versioned static files (/css/, /js/, /assets/ with ?v=<hash>) so repeat visits are fast.
//     Those URLs are content-addressed, so a cached copy is never stale.
//  2. Receives the Android share sheet (Web Share Target, POST /share) and opens the shared text in
//     the Check tab. The text goes into the URL fragment, which browsers never send to a server.
//
// It never caches /api/ responses, the page itself, or anything typed or shared by the user.
// The script URL carries the asset version (?v=), so every deploy installs a fresh worker that
// deletes the previous version's cache.

const VERSION = new URL(self.location.href).searchParams.get("v") || "dev";
const CACHE = `tripwire-static-${VERSION}`;
const STATIC_PATH = /^\/(css|js|assets)\//;

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const key of await caches.keys()) {
        if (key !== CACHE) await caches.delete(key);
      }
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;
  if (event.request.method === "POST" && url.pathname === "/share") {
    event.respondWith(openShared(event.request));
    return;
  }
  const cacheable =
    event.request.method === "GET" && STATIC_PATH.test(url.pathname) && url.searchParams.has("v");
  if (cacheable) event.respondWith(cacheFirst(event.request));
});

/** Serve a versioned static file from the cache, fetching and storing it on first use. */
async function cacheFirst(request) {
  const cache = await caches.open(CACHE);
  const hit = await cache.match(request);
  if (hit) return hit;
  const response = await fetch(request);
  if (response.ok && response.type === "basic") await cache.put(request, response.clone());
  return response;
}

/** Turn an Android share (POST /share) into a redirect to the Check tab. Nothing is stored. */
async function openShared(request) {
  let text;
  try {
    const form = await request.formData();
    const field = (name) => String(form.get(name) || "").trim();
    const parts = [field("text"), field("url")].filter(Boolean);
    // Apps often repeat the link inside the text; keep each piece once. The title is used only
    // when nothing else was shared, because it is usually the app's name, not the message.
    const unique = parts.filter(
      (p, i) => !parts.some((q, j) => j !== i && q.includes(p) && (q !== p || j < i)),
    );
    text = (unique.length ? unique : [field("title")]).join("\n");
  } catch {
    text = "";
  }
  const target = text ? `/#/check?share=${encodeURIComponent(text)}` : "/#/check";
  return Response.redirect(new URL(target, self.location.origin).href, 303);
}
