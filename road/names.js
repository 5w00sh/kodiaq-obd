// Automatic street names (shared V1/V2, pure + injectable, no DOM, no direct network). NAME ALGORITHM 1.
// Matches each directional road section to the OpenStreetMap way it actually lies on, using geometry only: distance (<= 12 m), parallel bearing (<= 30 deg), and a vote over sample points along
// the section. A name is assigned only when the evidence is clear; ambiguous or far-from-any-road sections stay UNNAMED (never a nearest-guess, never an invented name). Names carry their source.
// Privacy: only the rounded tile bounds (0.02 x 0.03 deg, ~2 km) are ever sent to the lookup service, never routes or exact positions.
const RoadNames = (() => {
  const RAD = Math.PI / 180, TILE_LAT = 0.02, TILE_LON = 0.03, UNNAMED = 'Unnamed segment';
  const DEFAULTS = {maxM: 12, maxDeg: 30, stepM: 10, minShare: 0.6, rivalShare: 0.25, tieM: 2.5, minGapMs: 1200};
  const NOT_FOR_CARS = new Set(['footway', 'path', 'cycleway', 'steps', 'pedestrian', 'bridleway', 'corridor', 'elevator', 'platform', 'proposed', 'construction', 'track']);
  const tileOf = (lat, lon) => [Math.floor(lat / TILE_LAT), Math.floor(lon / TILE_LON)], tileKey = (a, b) => a + '_' + b;
  const tileBounds = (a, b) => [a * TILE_LAT, b * TILE_LON, (a + 1) * TILE_LAT, (b + 1) * TILE_LON];
  // The Overpass request for one tile. Contains ONLY the tile bounds, rounded to 2 decimals.
  const query = (a, b) => '[out:json][timeout:25];way["highway"]["highway"!~"^(' + [...NOT_FOR_CARS].join('|') + ')$"][~"^(name|ref)$"~"."](' + tileBounds(a, b).map(v => v.toFixed(2)).join(',') + ');out tags geom;';
  function parseWays(json) {
    return (json && json.elements || []).filter(w => w.type === 'way' && Array.isArray(w.geometry) && w.geometry.length > 1 && w.tags && !NOT_FOR_CARS.has(w.tags.highway) && (w.tags.name || w.tags.ref))
      .map(w => ({name: String(w.tags.name || w.tags.ref).slice(0, 120), viaRef: !w.tags.name, highway: w.tags.highway, pts: w.geometry.map(g => [g.lat, g.lon])}));
  }
  function ptSeg(px, py, ax, ay, bx, by) { const dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy, t = l ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / l)) : 0; return Math.hypot(ax + t * dx - px, ay + t * dy - py); }
  // match: sections [{key, coords:[[lat,lon],[lat,lon]], name?}] x ways -> Map(key -> {name, share, meanM, confidence, viaRef})
  function match(sections, ways, opts = {}) {
    const o = {...DEFAULTS, ...opts}, out = new Map(); if (!sections.length || !ways.length) return out;
    const lat0 = sections[0].coords[0][0], kx = 111320 * Math.cos(lat0 * RAD), ky = 111320, cell = 60;
    const P = (la, lo) => [(lo - sections[0].coords[0][1]) * kx, (la - lat0) * ky];
    const grid = new Map(), edges = [];
    for (const w of ways) for (let i = 0; i + 1 < w.pts.length; i++) { const a = P(...w.pts[i]), b = P(...w.pts[i + 1]), e = {w, a, b, brg: ((Math.atan2(b[0] - a[0], b[1] - a[1]) / RAD) % 180 + 180) % 180}, id = edges.push(e) - 1;
      for (let x = Math.floor((Math.min(a[0], b[0]) - o.maxM) / cell); x <= Math.floor((Math.max(a[0], b[0]) + o.maxM) / cell); x++) for (let y = Math.floor((Math.min(a[1], b[1]) - o.maxM) / cell); y <= Math.floor((Math.max(a[1], b[1]) + o.maxM) / cell); y++) { const k = x + ',' + y; if (!grid.has(k)) grid.set(k, []); grid.get(k).push(id); } }
    for (const s of sections) {
      if (s.name && s.name !== UNNAMED) continue;                                          // never overwrite a recorded or user-given name
      const a = P(...s.coords[0]), b = P(...s.coords[1]), len = Math.hypot(b[0] - a[0], b[1] - a[1]); if (len < 5) continue;
      const brg = ((Math.atan2(b[0] - a[0], b[1] - a[1]) / RAD) % 180 + 180) % 180, n = Math.max(3, Math.round(len / o.stepM) + 1), votes = new Map(); let counted = 0;
      for (let k = 0; k < n; k++) {
        const px = a[0] + (b[0] - a[0]) * k / (n - 1), py = a[1] + (b[1] - a[1]) * k / (n - 1), best = new Map();       // per name: nearest qualifying distance at this sample
        for (const id of grid.get(Math.floor(px / cell) + ',' + Math.floor(py / cell)) || []) { const e = edges[id]; let da = Math.abs(e.brg - brg); da = Math.min(da, 180 - da); if (da > o.maxDeg) continue;
          const d = ptSeg(px, py, e.a[0], e.a[1], e.b[0], e.b[1]); if (d <= o.maxM && (!best.has(e.w.name) || d < best.get(e.w.name).d)) best.set(e.w.name, {d, viaRef: e.w.viaRef}); }
        counted++; if (!best.size) continue;
        const ranked = [...best].sort((x, y) => x[1].d - y[1].d);
        if (ranked.length > 1 && ranked[1][1].d - ranked[0][1].d < o.tieM) continue;       // two different names equally close: this sample is ambiguous, it votes for nobody
        const [name, info] = ranked[0], v = votes.get(name) || {n: 0, dsum: 0, viaRef: info.viaRef}; v.n++; v.dsum += info.d; votes.set(name, v);
      }
      if (!votes.size) continue;
      const ranked = [...votes].sort((x, y) => y[1].n - x[1].n), [name, v] = ranked[0], share = v.n / counted, rival = ranked[1] ? ranked[1][1].n / counted : 0;
      if (share < o.minShare || rival > o.rivalShare) continue;
      out.set(s.key, {name, share, meanM: v.dsum / v.n, viaRef: v.viaRef, confidence: share >= 0.9 && v.dsum / v.n <= 6 ? 'High' : 'Moderate'});
    }
    return out;
  }
  // tiles that contain still-unnamed sections (by section midpoint)
  function tilesNeeded(sections) {
    const m = new Map(); for (const s of sections) { if (s.name && s.name !== UNNAMED) continue; const la = (s.coords[0][0] + s.coords[1][0]) / 2, lo = (s.coords[0][1] + s.coords[1][1]) / 2, [a, b] = tileOf(la, lo), k = tileKey(a, b); if (!m.has(k)) m.set(k, {a, b, sections: []}); m.get(k).sections.push(s); }
    return m;
  }
  // Runner. deps: {fetchTile(a,b,queryString)->json, isDone(k), markDone(k), apply(Map key->{name,...}, tile)->Promise, sleep(ms), progress({done,total,named}), online()->bool}
  // Stops at the first failure (retried on a later run); marks a tile done only after a successful fetch + apply.
  async function run(sections, deps, opts = {}) {
    const o = {...DEFAULTS, ...opts}, need = tilesNeeded(sections), todo = [...need].filter(([k]) => !deps.isDone(k)), res = {tiles: need.size, fetched: 0, named: 0, failed: false, remaining: todo.length};
    let first = true;
    for (const [k, t] of todo) {
      if (deps.online && !deps.online()) { res.failed = true; break; }
      if (!first) await deps.sleep(o.minGapMs); first = false;
      let json; try { json = await deps.fetchTile(t.a, t.b, query(t.a, t.b)); } catch { res.failed = true; break; }
      const names = match(t.sections, parseWays(json), o); await deps.apply(names, t); deps.markDone(k); res.fetched++; res.named += names.size; res.remaining--;
      if (deps.progress) deps.progress({done: need.size - res.remaining, total: need.size, named: res.named});
    }
    return res;
  }
  return {tileOf, tileKey, tileBounds, query, parseWays, match, tilesNeeded, run, DEFAULTS, UNNAMED};
})();
if (typeof module !== 'undefined') module.exports = RoadNames;
