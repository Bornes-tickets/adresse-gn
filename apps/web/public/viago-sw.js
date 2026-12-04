/* Viago : cache des ressources de CARTE uniquement (tuiles, style, polices, icones).
   Ne met jamais en cache les pages, l'API, les itineraires ni les signalements. */
const CACHE = "viago-map-v1";
const MAX_ENTRIES = 1500;
const MAP_HOSTS = ["tiles.openfreemap.org"];
const SAME_ORIGIN_PREFIXES = ["/viago-map/", "/viago-tiles/", "/viago-maplibre-worker/"];

function isMapRequest(request) {
  if (request.method !== "GET" || request.headers.has("range")) return false;
  const url = new URL(request.url);
  if (MAP_HOSTS.includes(url.hostname)) return true;
  return url.origin === self.location.origin && SAME_ORIGIN_PREFIXES.some((p) => url.pathname.startsWith(p));
}

async function trim(cache) {
  const keys = await cache.keys();
  if (keys.length <= MAX_ENTRIES) return;
  await Promise.all(keys.slice(0, keys.length - MAX_ENTRIES + 200).map((k) => cache.delete(k)));
}

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter((n) => n.startsWith("viago-map-") && n !== CACHE).map((n) => caches.delete(n)));
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (!isMapRequest(request)) return;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const cached = await cache.match(request);
    const network = fetch(request).then((response) => {
      if (response && response.ok) {
        cache.put(request, response.clone()).then(() => trim(cache)).catch(() => undefined);
      }
      return response;
    });
    if (cached) {
      network.catch(() => undefined); // rafraichit en arriere-plan, sans bloquer
      return cached;
    }
    try { return await network; } catch (error) {
      return new Response("", { status: 504, statusText: "Hors ligne" });
    }
  })());
});
