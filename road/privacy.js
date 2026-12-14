// Privacy by design (shared V1/V2, pure, no DOM). PRIVACY MODULE 1. See MASTER_SPEC s13.
// 1. SERVICES: the ONE registry of every external host the app can contact and what each can learn. It drives the in-app Privacy disclosure AND the release gate
//    (tools/privacy_audit.py fails if the source contacts a host that is not listed here).
// 2. Private places: frequent start/end places (home, work) are detected on the device and applied ONLY to data that leaves the app (exports, reports). Original recordings are never altered.
const RoadPrivacy = (() => {
  const RAD = Math.PI / 180;
  const SERVICES = [
    {host: 'tile.openstreetmap.org', name: 'OpenStreetMap map tiles', receives: 'The map tiles you look at (their numbers reveal the area on screen, roughly 1 km at city zoom, finer when zoomed in) plus your IP address.', when: 'Trip map when online; the Roads street map only after you agree once (Roads > More switches it off). Off-line or declined: nothing is sent.', kind: 'automatic'},
    {host: 'overpass-api.de', name: 'OpenStreetMap data (Overpass): speed limits and street names', receives: 'Rounded map-area bounds of about 2 km squares (never your route or exact position) plus your IP address.', when: 'Speed limits while GPS is on during a drive; street names once per area after you agree.', kind: 'automatic'},
    {host: 'api.open-meteo.com', name: 'Open-Meteo weather', receives: 'Your position rounded to about 1 km, once at the start of a trip, plus your IP address.', when: 'Once per trip while online.', kind: 'automatic'},
    {host: 'www.fixmystreet.com', name: 'FixMyStreet / council report links', receives: 'The coordinates of the defect you chose to report (at the precision you set), when you open the link.', when: 'Only when you tap a report link. Nothing is submitted for you.', kind: 'you-open'},
    {host: 'www.bristol.gov.uk', name: 'Council reporting page', receives: 'Whatever you type into their form; the page you opened.', when: 'Only when you open it.', kind: 'you-open'},
    {host: 'beta.southglos.gov.uk', name: 'Council reporting page', receives: 'Whatever you type into their form; the page you opened.', when: 'Only when you open it.', kind: 'you-open'},
    {host: 'www.gov.uk', name: 'GOV.UK "report a pothole" authority finder', receives: 'The page you opened.', when: 'Only when you open it.', kind: 'you-open'},
    {host: 'www.google.com', name: 'Fault-code look-up (web search)', receives: 'The fault code and vehicle model text in the search you open.', when: 'Only when you tap "look up" beside a fault code.', kind: 'you-open'},
    {host: 'www.openstreetmap.org', name: 'OpenStreetMap copyright link', receives: 'The page you opened.', when: 'Only when you tap the map attribution.', kind: 'you-open'},
  ];
  const NOTE = 'Your journeys, calibration, vehicle details and learned data stay on this device. There is no analytics, tracking or automatic upload of journeys. The site that hosts the app can see ordinary web-request details (such as your IP address) when the app loads or updates.';
  // ---- private places ----
  const DEFAULTS = {cellM: 150, minDays: 3, radiusM: 250, maxZones: 4, mergeM: 300};
  const metres = (a, b) => Math.hypot((a.lat - b.lat) * 111320, (a.lon - b.lon) * 111320 * Math.cos((a.lat + b.lat) / 2 * RAD));
  // endpoints: [{lat, lon, day}] = the first and last GPS fix of each journey. A place that many journeys start or end at, on at least minDays different days, is private.
  // fix-up 4: ONE deterministic selector for Roads and for export. The result does not depend on the order the endpoints arrive in (the endpoints are put in a canonical order first), and ties at
  // the maxZones cap are broken the same way everywhere: more days, then the most recent day, then more endpoints, then position.
  function suggest(endpoints, opts = {}) {
    const o = {...DEFAULTS, ...opts}, pts = endpoints.filter(e => Number.isFinite(e.lat) && Number.isFinite(e.lon)); if (!pts.length) return [];
    const cmp = (a, b) => a < b ? -1 : a > b ? 1 : 0, day = e => String(e.day == null ? '' : e.day);
    pts.sort((a, b) => cmp(day(a), day(b)) || cmp(a.lat, b.lat) || cmp(a.lon, b.lon));
    const cell = o.cellM / 111320, key = e => Math.floor(e.lat / cell) + ',' + Math.floor(e.lon / (cell / Math.cos(e.lat * RAD))), cells = new Map();
    for (const e of pts) { const k = key(e); if (!cells.has(k)) cells.set(k, []); cells.get(k).push(e); }
    const groups = [...cells.values()].map(es => ({es, lat: es.reduce((a, e) => a + e.lat, 0) / es.length, lon: es.reduce((a, e) => a + e.lon, 0) / es.length}));
    const merged = []; for (const g of groups.sort((a, b) => b.es.length - a.es.length || cmp(a.lat, b.lat) || cmp(a.lon, b.lon))) { const m = merged.find(x => metres(x, g) <= o.mergeM); if (m) { m.es.push(...g.es); m.lat = m.es.reduce((a, e) => a + e.lat, 0) / m.es.length; m.lon = m.es.reduce((a, e) => a + e.lon, 0) / m.es.length; } else merged.push({es: [...g.es], lat: g.lat, lon: g.lon}); }
    return merged.map(g => ({g, days: new Set(g.es.map(day)).size, latest: g.es.map(day).reduce((a, b) => b > a ? b : a, '')})).filter(x => x.days >= o.minDays)
      .sort((a, b) => b.days - a.days || cmp(b.latest, a.latest) || b.g.es.length - a.g.es.length || cmp(a.g.lat, b.g.lat) || cmp(a.g.lon, b.g.lon)).slice(0, o.maxZones)
      .map((x, i) => ({id: 'auto:' + x.g.lat.toFixed(3) + ',' + x.g.lon.toFixed(3), lat: +x.g.lat.toFixed(5), lon: +x.g.lon.toFixed(5), radius: o.radiusM, days: x.days, auto: true}));
  }
  const inside = (z, p) => metres(z, p) <= z.radius + (Number.isFinite(p.acc) ? Math.min(p.acc, 50) : 0);
  // rows that may leave the device: anything inside a private place (plus the GPS error margin) is dropped. Returns a NEW array; the input is never modified.
  function scrubRows(rows, zones) { if (!zones || !zones.length) return rows.slice(); return rows.filter(r => !(Number.isFinite(r.lat) && Number.isFinite(r.lon)) || !zones.some(z => inside(z, {lat: r.lat, lon: r.lon, acc: r.acc}))); }
  // ---- persisted state (adapter = {get, set}), default ON ----
  let adapter = null, state = {enabled: true, auto: [], manual: [], dismissed: []};
  function init(a) { adapter = a || null; let s = null; try { s = adapter && adapter.get ? adapter.get() : null; } catch {} state = {enabled: true, auto: [], manual: [], dismissed: [], ...(s && typeof s === 'object' ? s : {})}; return state; }
  const save = () => { try { adapter && adapter.set && adapter.set(state); } catch {} };
  const zones = () => state.enabled ? [...state.auto.filter(z => !state.dismissed.includes(z.id)), ...state.manual] : [];
  function refreshAuto(endpoints, opts) { state.auto = suggest(endpoints, opts); save(); return zones(); }
  function setEnabled(on) { state.enabled = !!on; save(); }
  function addManual(lat, lon, radius = DEFAULTS.radiusM) { if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null; const z = {id: 'manual:' + Date.now().toString(36), lat: +lat.toFixed(5), lon: +lon.toFixed(5), radius: Math.max(50, Math.min(2000, radius)), auto: false}; state.manual.push(z); save(); return z; }
  function remove(id) { if (id.startsWith('manual:')) state.manual = state.manual.filter(z => z.id !== id); else if (!state.dismissed.includes(id)) state.dismissed.push(id); save(); }
  const info = () => ({enabled: state.enabled, zones: zones(), detected: state.auto.length});
  return {SERVICES, NOTE, DEFAULTS, suggest, inside, scrubRows, init, zones, refreshAuto, setEnabled, addManual, remove, info};
})();
if (typeof module !== 'undefined') module.exports = RoadPrivacy;
