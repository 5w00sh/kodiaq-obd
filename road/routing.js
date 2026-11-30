// Route ranking core (pure; no network, no engine). It RERANKS candidate routes supplied by an OSM routing engine; it does not find routes and never
// claims a globally optimal route. Inputs: candidates [{id, km, timeS, polyline:[[lat,lon],...], fuel:{litres,lo,hi}|null}] and RoadModel.combine() segments.
// Honesty: roads without survey data are UNKNOWN (neither good nor bad); quality claims need coverage; cost claims need a fuel prediction; ties inside uncertainty are reported.
const RouteRank = (() => {
  const RAD = Math.PI / 180, R = 6371000, LABEL = 'Reranked alternatives from the routing engine; not a globally optimal route.';
  const DEFAULTS = {tolM: 7, headingDeg: 35, stepM: 10, minCoverage: 0.5, maxDetourPct: 30, maxExtraTimePct: 25, lowScore: 55, weights: {time: 0.4, cost: 0.4, quality: 0.2}};
  function makeProjector(lat0) { const k = Math.cos(lat0 * RAD); return (lat, lon) => [lon * RAD * R * k, lat * RAD * R]; }
  function index(segments, proj, cell = 50, tol = 7) {
    const grid = new Map();
    for (const s of segments) {
      const a = proj(...s.coords[0]), b = proj(...s.coords[1]), len = Math.hypot(b[0] - a[0], b[1] - a[1]); if (len < 0.5) continue;
      const seg = {s, a, b, ux: (b[0] - a[0]) / len, uy: (b[1] - a[1]) / len, len};
      for (let x = Math.floor((Math.min(a[0], b[0]) - tol) / cell); x <= Math.floor((Math.max(a[0], b[0]) + tol) / cell); x++)
        for (let y = Math.floor((Math.min(a[1], b[1]) - tol) / cell); y <= Math.floor((Math.max(a[1], b[1]) + tol) / cell); y++) { const k = x + ',' + y; if (!grid.has(k)) grid.set(k, []); grid.get(k).push(seg); }
    }
    return {grid, cell};
  }
  function nearest(ix, p, ux, uy, o) {
    let best = null, bd = o.tolM + 1e-9; const cosMin = Math.cos(o.headingDeg * RAD);
    for (const g of ix.grid.get(Math.floor(p[0] / ix.cell) + ',' + Math.floor(p[1] / ix.cell)) || []) {
      if (g.ux * ux + g.uy * uy < cosMin) continue;                       // direction-aware: the opposite carriageway/direction is a different segment
      const t = Math.max(0, Math.min(g.len, (p[0] - g.a[0]) * g.ux + (p[1] - g.a[1]) * g.uy)), d = Math.hypot(g.a[0] + g.ux * t - p[0], g.a[1] + g.uy * t - p[1]);
      if (d < bd) { bd = d; best = g.s; }
    }
    return best;
  }
  // Project one route polyline onto the surveyed segments.
  function quality(polyline, segments, opts = {}) {
    const o = {...DEFAULTS, ...opts}, out = {metres: 0, surveyedFrac: 0, scoredFrac: 0, meanScore: null, lowFrac: 0, recurringImpacts: 0};
    if (!polyline || polyline.length < 2) return out;
    const proj = makeProjector(polyline[0][0]), ix = index(segments, proj, 50, o.tolM), pts = polyline.map(p => proj(p[0], p[1]));
    let surveyed = 0, scored = 0, sum = 0, low = 0; const recurring = new Set();
    for (let i = 1; i < pts.length; i++) {
      const a = pts[i - 1], b = pts[i], len = Math.hypot(b[0] - a[0], b[1] - a[1]); if (len < 0.01) continue;
      const ux = (b[0] - a[0]) / len, uy = (b[1] - a[1]) / len, n = Math.max(1, Math.round(len / o.stepM)), w = len / n;
      for (let k = 0; k < n; k++) {
        const p = [a[0] + ux * w * (k + 0.5), a[1] + uy * w * (k + 0.5)], s = nearest(ix, p, ux, uy, o); out.metres += w;
        if (!s) continue; surveyed += w;
        if (s.score != null) { scored += w; sum += s.score * w; if (s.score < o.lowScore) low += w; }
        if (s.defects && s.defects.some(d => d.startsWith('Recurring'))) recurring.add(s.key + '|' + s.dir);
      }
    }
    out.surveyedFrac = out.metres ? surveyed / out.metres : 0; out.scoredFrac = out.metres ? scored / out.metres : 0;
    out.meanScore = scored ? sum / scored : null; out.lowFrac = scored ? low / scored : 0; out.recurringImpacts = recurring.size;
    return out;
  }
  const norm = (v, lo, hi) => hi > lo ? (v - lo) / (hi - lo) : 0;
  function rank(candidates, segments, mode, opts = {}) {
    const o = {...DEFAULTS, ...opts, weights: {...DEFAULTS.weights, ...(opts.weights || {})}};
    const notes = [], excluded = [];
    const all = candidates.map(c => ({...c, quality: quality(c.polyline, segments, o), flags: []}));
    if (!all.length) return {mode, label: LABEL, basis: 'no candidates', ranked: [], excluded, notes: ['No routes supplied.']};
    const minKm = Math.min(...all.map(c => c.km)), minT = Math.min(...all.map(c => c.timeS));
    const kept = all.filter(c => {
      const why = c.km > minKm * (1 + o.maxDetourPct / 100) ? `detour over ${o.maxDetourPct}% longer than the shortest` : c.timeS > minT * (1 + o.maxExtraTimePct / 100) ? `over ${o.maxExtraTimePct}% slower than the fastest` : null;
      if (why) excluded.push({id: c.id, reason: why}); return !why;
    });
    for (const c of kept) {
      if (c.quality.surveyedFrac < o.minCoverage) c.flags.push(`quality evidence limited: ${Math.round(c.quality.surveyedFrac * 100)}% of the route is surveyed (unknown roads are not assumed good or bad)`);
      if (!c.fuel || c.fuel.litres == null) c.flags.push('fuel not predicted (model abstained or no data)');
    }
    let basis = mode, order;
    const byTime = (a, b) => a.timeS - b.timeS, enough = c => c.quality.surveyedFrac >= o.minCoverage && c.quality.meanScore != null, hasFuel = c => c.fuel && c.fuel.litres != null;
    if (mode === 'shortest') order = kept.slice().sort((a, b) => a.km - b.km || byTime(a, b));
    else if (mode === 'smoothest') {
      if (!kept.some(enough)) { basis = 'fastest (not enough survey coverage to rank by smoothness)'; notes.push('No candidate has enough surveyed road to claim it is smoother.'); order = kept.slice().sort(byTime); }
      else { for (const c of kept) { c.rankable = enough(c); if (!c.rankable) c.flags.push('not rankable on smoothness: too little surveyed road (listed last, NOT judged worse)'); }
        order = kept.slice().sort((a, b) => (b.rankable - a.rankable) || ((b.quality.meanScore ?? -1) - (a.quality.meanScore ?? -1)) || byTime(a, b)); }
    } else if (mode === 'cheapest') {
      if (!kept.every(hasFuel)) { basis = 'fastest (fuel cost cannot be compared: a prediction is missing)'; notes.push('Cost ranking needs a validated fuel prediction for every route.'); order = kept.slice().sort(byTime); }
      else { order = kept.slice().sort((a, b) => a.fuel.litres - b.fuel.litres); if (order.length > 1 && order[0].fuel.hi >= order[1].fuel.lo) notes.push('Difference in predicted fuel is within the prediction uncertainty: no clear cheaper route.'); }
    } else if (mode === 'balanced') {
      const crit = [['time', c => c.timeS, true], ['cost', c => c.fuel && c.fuel.litres, kept.every(hasFuel)], ['quality', c => c.quality.meanScore == null ? null : 100 - c.quality.meanScore, kept.every(enough)]].filter(x => x[2]);
      const skipped = ['time', 'cost', 'quality'].filter(k => !crit.some(x => x[0] === k)); if (skipped.length) notes.push('Balanced ranking skipped: ' + skipped.join(', ') + ' (insufficient evidence).');
      const wsum = crit.reduce((s, x) => s + o.weights[x[0]], 0) || 1;
      for (const c of kept) c.balanced = crit.reduce((s, [k, f]) => { const v = kept.map(f); return s + o.weights[k] / wsum * norm(f(c), Math.min(...v), Math.max(...v)); }, 0);
      order = kept.slice().sort((a, b) => a.balanced - b.balanced || byTime(a, b));
    } else { basis = 'fastest'; order = kept.slice().sort(byTime); }
    return {mode, label: LABEL, basis, ranked: order, excluded, notes};
  }
  return {quality, rank, DEFAULTS, LABEL};
})();
if (typeof module !== 'undefined') module.exports = RouteRank;
