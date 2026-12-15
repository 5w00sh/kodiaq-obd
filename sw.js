// Offline cache: network-first, falls back to cache (so it opens with no signal in the car).
// OWNERSHIP: this worker may only create and delete caches named exactly kodiaq-obd-v<digits> (see OWN). The sibling app
// (Kodiaq Intelligence V2) uses kodiaq-intelligence-v2-shell-*; neither pattern can match the other, and tests/test_sw_isolation.cjs proves it.
const C = 'kodiaq-obd-v42';
const OWN = /^kodiaq-obd-v\d+$/;
const FILES = ['./', './index.html', './manifest.json', './icon.svg', './vendor/leaflet.js', './vendor/leaflet.css',   // vendored Leaflet: the map works offline (tiles are never cached)
  './road/analytics.js', './road/csv.js', './road/sensors.js', './road/storage.js', './road/worker.js',
  './road/dashboard.css', './road/dashboard.js', './road/authority.js', './road/reportsafe.js', './road/evidence.js', './road/report-ui.js', './road/authorities.json.gz', './road/BOUNDARIES.txt',
  './road/fuel.js', './road/fuelledger.js', './road/routing.js', './road/units.js', './road/rankings.js', './road/events.js', './road/names.js', './road/privacy.js'];           // Kodiaq Intelligence modules (plain JS, no build)
// fix-up 4 (G-D): a failed precache FAILS the install (the old worker and its cache stay in charge). Only a cache THIS install created is removed: if a cache of that name already existed (an earlier build
// with the same name is serving the page right now) it is left alone. cache.addAll() adds nothing unless every file was fetched, so the existing entries are untouched by a failed attempt.
// 'reload': never precache a copy the browser's HTTP cache still thinks is fresh (Pages sends max-age=600), or a new worker could store OLD scripts. No skipWaiting here: the page offers the update and sends SKIP_WAITING when the user taps.
self.addEventListener('install', e => { e.waitUntil((async () => {
  const existed = await caches.has(C);
  try { const c = await caches.open(C); await c.addAll(FILES.map(f => new Request(f, {cache: 'reload'}))); }
  catch (err) { if (!existed) await caches.delete(C); throw err; }
})()); });
self.addEventListener('message', e => { if (e.data && e.data.type === 'SKIP_WAITING') self.skipWaiting(); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => OWN.test(k) && k !== C).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET' || new URL(e.request.url).origin !== location.origin) return;   // never touch weather/map look-ups
  // 'no-cache' = always revalidate with the server, so the shell and its scripts always come from the same release (never a fresh index.html with 10-minute-old scripts)
  e.respondWith(fetch(new Request(e.request.url, {cache: 'no-cache', credentials: e.request.credentials})).then(r => r.redirected ? fetch(e.request) : r).then(r => {
    if (r.ok && r.type === 'basic') { const copy = r.clone(); caches.open(C).then(c => c.put(e.request, copy)); }
    return r;
  }).catch(() => caches.open(C).then(c => c.match(e.request)).then(m => m || caches.open(C).then(c => c.match('./index.html')))));   // only OUR cache: never serve a sibling's entries
});
