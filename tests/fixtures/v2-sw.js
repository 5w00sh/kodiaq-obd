// Network-first offline shell. Only V2 can own or remove these entries.
const PREFIX = 'kodiaq-intelligence-v2-shell-';
const C = PREFIX + '2.0.0-alpha.2';
const FILES = ['./', './index.html', './manifest.json', './icon.svg', './vendor/leaflet.js', './vendor/leaflet.css',
  './road/analytics.js', './road/csv.js', './road/dashboard.css', './road/dashboard.js', './road/sensors.js', './road/storage.js', './road/worker.js','./road/authority.js', './road/evidence.js', './road/report-ui.js', './road/authorities.json.gz', './road/BOUNDARIES.txt'];
const assets = new Set(FILES.map(path => new URL(path, self.registration.scope).href));

self.addEventListener('install', event => {
  event.waitUntil(caches.open(C).then(cache => cache.addAll(FILES)));
});
self.addEventListener('message', event => {
  if (event.data?.type === 'SKIP_WAITING') self.skipWaiting();
});
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter(name => name.startsWith(PREFIX) && name !== C).map(name => caches.delete(name)));
    await self.clients.claim();
  })());
});
self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET' || !assets.has(event.request.url)) return;
  event.respondWith((async () => {
    // The legacy V1 worker can delete sibling caches during its own activation.
    // Rebuild the complete shell when V2 next navigates online after that happens.
    const cache = await caches.open(C);
    const repair = event.request.mode === 'navigate' && (await cache.keys()).length < assets.size;
    try {
      const response = await fetch(event.request);
      if (response.ok) {
        if (repair) {
          try { await cache.addAll(FILES); }
          catch { /* A later online navigation will retry missing assets. */ }
        } else {
          try { await cache.put(event.request, response.clone()); } catch {}
        }
      }
      return response;
    } catch (error) {
      const cached = await cache.match(event.request);
      if (cached) return cached;
      throw error;
    }
  })());
});
