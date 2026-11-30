// Hierarchical road rankings (shared V1/V2, pure, no DOM). Input: RoadModel.combine() segments (80 m directional stations). Output: roads, each made of its sections.
// Rules: a road is a CONNECTED run of sections. Named roads group by the recorded/OSM/user name, split where the same name occurs in separate places (joinM). Unnamed roads
// are chained purely from geometry (end-to-end, similar bearing) and are labelled "Unnamed road" + a coordinate locator: a name is NEVER invented. Direction and every defect
// location stay on the sections. All distances are canonical metres; display conversion lives in Units.
const RoadRankings = (() => {
  const RAD = Math.PI / 180, UNNAMED = 'Unnamed segment';
  const DEFAULTS = {joinM: 150, chainM: 12, chainDeg: 30, minScoredM: 160, trendShare: 0.3, trendEvidence: 0.5};
  const isNamed = s => !!s.name && s.name !== UNNAMED;
  const mid = s => [(s.coords[0][0] + s.coords[1][0]) / 2, (s.coords[0][1] + s.coords[1][1]) / 2];
  const proj = (p, lat0) => [p[1] * RAD * 6371000 * Math.cos(lat0 * RAD), p[0] * RAD * 6371000];
  function bearingLabel(s) { const [a, b] = s.coords, dx = (b[1] - a[1]) * Math.cos(a[0] * RAD), dy = b[0] - a[0]; return Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 'Eastbound' : 'Westbound') : (dy > 0 ? 'Northbound' : 'Southbound'); }
  class DSU { constructor(n) { this.p = Array.from({length: n}, (_, i) => i); } f(x) { while (this.p[x] !== x) { this.p[x] = this.p[this.p[x]]; x = this.p[x]; } return x; } u(a, b) { a = this.f(a); b = this.f(b); if (a !== b) this.p[b] = a; } }
  function grid(items, ptsOf, cellM, lat0) {                               // spatial hash over projected points
    const g = new Map(), key = (x, y) => Math.floor(x / cellM) + ',' + Math.floor(y / cellM);
    items.forEach((it, i) => { for (const p of ptsOf(it)) { const [x, y] = proj(p, lat0), k = key(x, y); if (!g.has(k)) g.set(k, []); g.get(k).push([i, x, y]); } });
    return {g, cellM, near(x, y) { const cx = Math.floor(x / cellM), cy = Math.floor(y / cellM), out = []; for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) for (const e of g.get((cx + i) + ',' + (cy + j)) || []) out.push(e); return out; }};
  }
  function components(segs, linkFn, lat0) { const d = new DSU(segs.length); linkFn(d); const m = new Map(); segs.forEach((s, i) => { const r = d.f(i); if (!m.has(r)) m.set(r, []); m.get(r).push(s); }); return [...m.values()]; }
  // named: same name AND within joinM of each other (so "High Street" in two towns stays two roads)
  function namedRoads(named, o, lat0) {
    const byName = new Map(); for (const s of named) { if (!byName.has(s.name)) byName.set(s.name, []); byName.get(s.name).push(s); }
    const out = [];
    for (const [name, segs] of byName) {
      const comps = components(segs, d => { const G = grid(segs, s => [s.coords[0], s.coords[1], mid(s)], o.joinM, lat0), r2 = o.joinM * o.joinM;
        segs.forEach((s, i) => { for (const p of [s.coords[0], s.coords[1], mid(s)]) { const [x, y] = proj(p, lat0); for (const [j, qx, qy] of G.near(x, y)) if (j !== i && (x - qx) ** 2 + (y - qy) ** 2 <= r2) d.u(i, j); } }); }, lat0);
      comps.forEach(c => out.push({name, segs: c, multi: comps.length > 1}));
    }
    return out;
  }
  // unnamed: chain whole PHYSICAL roads (a key = both directions of one station) end-to-end when ends meet and bearings agree; each end links to its single best neighbour.
  function unnamedRoads(unnamed, o, lat0) {
    const byKey = new Map(); for (const s of unnamed) { if (!byKey.has(s.key)) byKey.set(s.key, []); byKey.get(s.key).push(s); }
    const keys = [...byKey.keys()], rep = keys.map(k => byKey.get(k)[0]);
    const ends = rep.map(s => [proj(s.coords[0], lat0), proj(s.coords[1], lat0)]), brg = rep.map((s, i) => { const [a, b] = ends[i]; return ((Math.atan2(b[0] - a[0], b[1] - a[1]) / RAD) % 180 + 180) % 180; });
    const G = grid(rep, s => s.coords, o.chainM, lat0), cand = new Map();
    rep.forEach((s, i) => ends[i].forEach((e, ei) => { let best = null;
      for (const [j, qx, qy] of G.near(e[0], e[1])) { if (j === i) continue; const dist = Math.hypot(e[0] - qx, e[1] - qy); if (dist > o.chainM) continue;
        let da = Math.abs(brg[i] - brg[j]); da = Math.min(da, 180 - da); if (da > o.chainDeg) continue; const sc = da + dist; if (!best || sc < best.sc) best = {j, sc}; }
      if (best) cand.set(i + ':' + ei, best.j); }));
    const d = new DSU(keys.length), deg = new Array(keys.length).fill(0), choice = keys.map(() => new Set());
    for (const [ik, j] of cand) choice[+ik.split(':')[0]].add(j);                      // who each section's ends picked: a link needs the pick to be mutual
    for (const [ik, j] of cand) { const i = +ik.split(':')[0]; if (choice[j].has(i) && deg[i] < 2 && deg[j] < 2 && d.f(i) !== d.f(j)) { d.u(i, j); deg[i]++; deg[j]++; } }
    const m = new Map(); keys.forEach((k, i) => { const r = d.f(i); if (!m.has(r)) m.set(r, []); m.get(r).push(...byKey.get(k)); });
    return [...m.values()].map(segs => ({name: null, segs}));
  }
  const wmean = (xs, ws) => { const w = ws.reduce((a, b) => a + b, 0); return w ? xs.reduce((a, x, i) => a + x * ws[i], 0) / w : null; };
  function describe(raw, o, ctx) {
    const segs = raw.segs, scored = segs.filter(s => s.score != null), scoredM = scored.reduce((a, s) => a + s.metres, 0);
    const uniq = new Map(); for (const s of segs) uniq.set(s.key, Math.max(uniq.get(s.key) || 0, s.metres));
    const metresSurveyed = [...uniq.values()].reduce((a, b) => a + b, 0), avg = scoredM ? wmean(scored.map(s => s.score), scored.map(s => s.metres)) : null;
    const worst = scored.length ? scored.reduce((a, s) => s.score < a.score ? s : a) : null;
    const confM = {High: 0, Moderate: 0, Low: 0}; for (const s of segs) confM[s.confidence] = (confM[s.confidence] || 0) + s.metres; const totM = segs.reduce((a, s) => a + s.metres, 0) || 1;
    const confidence = confM.High / totM >= 0.5 ? 'High' : (confM.High + confM.Moderate) / totM >= 0.5 ? 'Moderate' : 'Low';
    const tm = {Deteriorating: 0, Improving: 0, Stable: 0, 'Insufficient evidence': 0}; for (const s of scored) tm[s.trend] = (tm[s.trend] || 0) + s.metres;
    const withTrend = scoredM - tm['Insufficient evidence'], det = withTrend ? tm.Deteriorating / withTrend : 0, imp = withTrend ? tm.Improving / withTrend : 0;
    const trend = !scoredM || withTrend / scoredM < o.trendEvidence ? 'Insufficient evidence' : det >= o.trendShare && det > imp ? 'Deteriorating' : imp >= o.trendShare && imp > det ? 'Improving' : 'Stable';
    let journeys = null, journeysAtMost = Math.max(...segs.map(s => s.count)); if (ctx.journeyIdsByKey) { const ids = new Set(); for (const s of segs) for (const id of ctx.journeyIdsByKey.get(s.key) || []) ids.add(id); journeys = ids.size; }
    const dirs = new Map(); for (const s of segs) { const k = bearingLabel(s); if (!dirs.has(k)) dirs.set(k, []); dirs.get(k).push(s); }
    const directions = [...dirs].map(([label, ss]) => { const sc = ss.filter(s => s.score != null); return {label, sections: ss.length, metres: ss.reduce((a, s) => a + s.metres, 0), avg: sc.length ? wmean(sc.map(s => s.score), sc.map(s => s.metres)) : null, worst: sc.length ? Math.min(...sc.map(s => s.score)) : null, journeysAtMost: Math.max(...ss.map(s => s.count))}; }).sort((a, b) => a.label.localeCompare(b.label));
    const defects = segs.flatMap(s => s.impacts.map(h => ({...h, segmentKey: s.key, dir: s.dir, direction: bearingLabel(s)}))), recurring = segs.filter(s => s.defects.some(x => x.startsWith('Recurring'))).length;
    const st = segs[0].coords[0];
    const locator = 'near ' + st[0].toFixed(4) + ', ' + st[1].toFixed(4);
    return {id: raw.name ? raw.name + '|' + segs.map(s => s.key).sort()[0] : 'unnamed|' + segs.map(s => s.key).sort()[0], name: raw.name, named: !!raw.name,
      label: raw.name ? (raw.multi ? raw.name + ' · ' + locator : raw.name) : 'Unnamed road · ' + locator, locator,
      sections: segs.slice().sort((a, b) => (a.score ?? 1e9) - (b.score ?? 1e9) || a.key - b.key), sectionCount: segs.length, scoredSections: scored.length,
      metresSurveyed, avg, worst, journeys, journeysAtMost, confidence, trend, trendShare: {deteriorating: det, improving: imp, evidence: scoredM ? withTrend / scoredM : 0}, directions,
      defects, defectCount: defects.length, recurringSections: recurring, segmentIds: new Set(segs.map(s => s.key + '|' + s.dir)), scoredMetres: scoredM};
  }
  function build(segments, opts = {}) {
    const o = {...DEFAULTS, ...opts}, segs = segments.filter(s => s && s.coords && s.metres > 0);
    if (!segs.length) return {roads: [], unranked: [], totals: {sections: 0, roads: 0}};
    const lat0 = segs[0].coords[0][0], raw = [...namedRoads(segs.filter(isNamed), o, lat0), ...unnamedRoads(segs.filter(s => !isNamed(s)), o, lat0)];
    const ctx = {journeyIdsByKey: opts.journeyIdsByKey || null}, roads = raw.map(r => describe(r, o, ctx));
    const ranked = roads.filter(r => r.scoredMetres >= o.minScoredM && r.avg != null).sort((a, b) => a.avg - b.avg || b.metresSurveyed - a.metresSurveyed || a.id.localeCompare(b.id));
    const unranked = roads.filter(r => !(r.scoredMetres >= o.minScoredM && r.avg != null)).sort((a, b) => b.metresSurveyed - a.metresSurveyed);
    ranked.forEach((r, i) => { r.rank = i + 1; });
    return {roads: ranked, unranked, totals: {sections: segs.length, roads: roads.length, named: roads.filter(r => r.named).length, unnamed: roads.filter(r => !r.named).length}};
  }
  return {build, bearingLabel, DEFAULTS};
})();
if (typeof module !== 'undefined') module.exports = RoadRankings;
