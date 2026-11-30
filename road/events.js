// Defect events (shared V1/V2, pure, no DOM). EVENT ALGORITHM 1. Replaces the per-second "impact candidate" labelling for display and reports; road/analytics.js (condition score, model 1) is unchanged.
// Why: on real phone data the old rule (vPp >= 4 m/s2) fired on ~32% of driving seconds. Median driving vPp is ~3.3, so it measured continuous roughness, not impacts. Continuous roughness belongs in the
// condition score. An IMPACT is an anomaly relative to the road's own surroundings on the same pass: robust (median/MAD) z-score >= 3.5 (the standard modified-z outlier convention, Iglewicz & Hoaglin 1993,
// not tuned to a target) AND an absolute floor of 4 m/s2 (~3x the stationary-engine noise p99). Validation on a real export: such anomalies recur at the same place on another day 3-6x more often than
// matched ordinary rows on equally rough road (non-overlapping 95% CIs for every threshold 2..6), see HANDOVER. Repeated detections are consolidated: consecutive anomalous seconds = ONE event, and events
// of several passes at one place (<= 9 m) = ONE defect SITE. Nothing here measures pothole size, cause, liability or certified roughness.
const RoadEvents = (() => {
  const RAD = Math.PI / 180, KIND = {impact: 'Impact · pothole or drain cover uncertain', bump: 'Possible speed bump', patch: 'Rough patch'};
  const DEFAULTS = {windowMs: 15000, minNeighbours: 10, madFloor: 0.25, z: 3.5, vppFloor: 4, mergeGapMs: 2000, patchSeconds: 3, maxGpsM: 18, siteM: 9, snapM: 12, highVpp: 7, version: 1};
  const median = a => { if (!a.length) return NaN; const s = a.slice().sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
  const dayOf = t => new Date(t).toISOString().slice(0, 10);
  // the same validity gate the condition model uses for scoring rows, plus the handling/orientation disturbances
  function usable(r, prev) {
    if (!r || r.touched === true || !(r.speed >= 10 && r.speed <= 130) || !(r.n >= 12 && r.n <= 400) || !Number.isFinite(r.vRms) || !(r.vRms >= 0 && r.vRms < 30) || !Number.isFinite(r.vPp) || r.vPp < 0) return false;
    if (r.rollRms > 22 || r.pitchRms > 22) return false;
    if (prev && [r.gx, r.gy, r.gz, prev.gx, prev.gy, prev.gz].every(Number.isFinite)) { const g = [r.gx, r.gy, r.gz], h = [prev.gx, prev.gy, prev.gz], a = Math.hypot(...g), b = Math.hypot(...h); if (a > 7 && b > 7 && (g[0] * h[0] + g[1] * h[1] + g[2] * h[2]) / (a * b) < 0.96) return false; }
    return true;
  }
  const hasGps = (r, o) => Number.isFinite(r.lat) && Number.isFinite(r.lon) && Math.abs(r.lat) < 85 && r.acc > 0 && r.acc <= o.maxGpsM;
  function bearing(rows, i) { const a = rows[Math.max(0, i - 1)], b = rows[Math.min(rows.length - 1, i + 1)]; if (!(Number.isFinite(a.lat) && Number.isFinite(b.lat))) return null; const dx = (b.lon - a.lon) * Math.cos(a.lat * RAD), dy = b.lat - a.lat; return dx === 0 && dy === 0 ? null : ((Math.atan2(dx, dy) / RAD) + 360) % 360; }
  // ---- one pass (journey): rows -> consolidated events ----
  function detect(journeyId, rowsIn, opts = {}) {
    const o = {...DEFAULTS, ...opts}, rows = rowsIn.filter(r => Number.isFinite(r.t)).slice().sort((a, b) => a.t - b.t), ok = rows.map((r, i) => usable(r, rows[i - 1]));
    const stats = {rows: rows.length, usable: 0, anomalous: 0, unlocated: 0, braking: 0};
    const cand = []; let lo = 0, hi = 0;
    for (let i = 0; i < rows.length; i++) {
      if (!ok[i]) continue; stats.usable++;
      while (rows[lo].t < rows[i].t - o.windowMs) lo++; while (hi < rows.length && rows[hi].t <= rows[i].t + o.windowMs) hi++;
      const nb = []; for (let k = lo; k < hi; k++) if (k !== i && ok[k]) nb.push(rows[k].vPp);
      if (nb.length < o.minNeighbours) continue;
      const m = median(nb), mad = median(nb.map(x => Math.abs(x - m))) * 1.4826, z = (rows[i].vPp - m) / Math.max(mad, o.madFloor);
      if (z < o.z || rows[i].vPp < o.vppFloor) continue;
      const prev = rows[i - 1], next = rows[i + 1], dt = prev ? Math.max(0.25, (rows[i].t - prev.t) / 1000) : 1;
      const bump = !!(prev && next && rows[i].speed < 36 && Number.isFinite(prev.speed) && Number.isFinite(next.speed) && prev.speed - rows[i].speed >= 3 && next.speed - rows[i].speed >= 3);
      const braking = !!(prev && Number.isFinite(prev.speed) && Math.abs(rows[i].speed - prev.speed) / dt > 7);
      stats.anomalous++;
      if (braking && !bump) { stats.braking++; continue; }                     // deceleration / re-acceleration, not the road
      cand.push({i, z, baseline: m, bump});
    }
    // consolidate consecutive anomalous seconds into ONE event
    const events = []; let cur = null;
    for (const c of cand) {
      const r = rows[c.i];
      if (cur && r.t - rows[cur.last].t <= o.mergeGapMs) { cur.members.push(c); cur.last = c.i; } else { cur = {members: [c], last: c.i}; events.push(cur); }
    }
    const out = [];
    for (const e of events) {
      const locM = e.members.filter(c => hasGps(rows[c.i], o)); if (!locM.length) { stats.unlocated++; continue; }       // the event is placed by its strongest row that has a trustworthy GPS fix (the model's 18 m gate)
      const peak = locM.reduce((a, c) => rows[c.i].vPp > rows[a.i].vPp ? c : a), pr = rows[peak.i], li = peak.i, lr = pr;
      const t0 = rows[e.members[0].i].t, t1 = rows[e.last].t, seconds = Math.round((t1 - t0) / 1000) + 1, anyBump = e.members.some(c => c.bump);
      out.push({journey: journeyId, day: dayOf(pr.t), t: pr.t, t0, t1, lat: lr.lat, lon: lr.lon, acc: lr.acc, speed: pr.speed, vPp: pr.vPp, jerkMax: pr.jerkMax, z: peak.z, baseline: peak.baseline,
        rows: e.members.length, seconds, bearing: bearing(rows, li), kind: anyBump ? 'bump' : seconds >= o.patchSeconds ? 'patch' : 'impact'});
    }
    return {events: out, stats};
  }
  // ---- many passes: events of several journeys at one place -> ONE defect site ----
  function dist(a, b) { const k = Math.cos((a.lat + b.lat) / 2 * RAD); return Math.hypot((a.lon - b.lon) * 111320 * k, (a.lat - b.lat) * 111320); }
  function sites(events, opts = {}) {
    const o = {...DEFAULTS, ...opts}, cell = o.siteM / 111320, cl = cell / Math.cos((events[0]?.lat || 51) * RAD), grid = new Map(), parent = events.map((_, i) => i);
    const f = x => { while (parent[x] !== x) { parent[x] = parent[parent[x]]; x = parent[x]; } return x; }, key = (a, b) => a + ',' + b;
    events.forEach((e, i) => { const cx = Math.floor(e.lat / cell), cy = Math.floor(e.lon / cl); for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (const j of grid.get(key(cx + a, cy + b)) || []) if (events[j].kind === e.kind && dist(e, events[j]) <= o.siteM) parent[f(i)] = f(j);
      const k = key(cx, cy); if (!grid.has(k)) grid.set(k, []); grid.get(k).push(i); });
    const groups = new Map(); events.forEach((e, i) => { const r = f(i); if (!groups.has(r)) groups.set(r, []); groups.get(r).push(e); });
    return [...groups.values()].map(es => {
      const peak = es.reduce((a, e) => e.vPp > a.vPp ? e : a), days = [...new Set(es.map(e => e.day))].sort(), passes = [...new Set(es.map(e => e.journey))], vs = es.map(e => e.vPp);
      const lat = es.reduce((a, e) => a + e.lat, 0) / es.length, lon = es.reduce((a, e) => a + e.lon, 0) / es.length;
      return {id: 'site:' + peak.lat.toFixed(5) + ',' + peak.lon.toFixed(5), lat, lon, kind: es[0].kind, events: es, passes: passes.length, days: days.length, dayList: days, vppMax: peak.vPp, vppMedian: median(vs), acc: Math.min(...es.map(e => e.acc)),
        first: Math.min(...es.map(e => e.t)), last: Math.max(...es.map(e => e.t)), bearing: peak.bearing, confirmed: days.length >= 2, status: days.length >= 2 ? 'Confirmed on ' + days.length + ' separate days' : 'Seen on one day only'};
    }).sort((a, b) => b.days - a.days || b.vppMax - a.vppMax);
  }
  // ---- attach sites to the model's directional sections (replacing the old per-second impact lists and impact labels) ----
  const OLD = d => d.startsWith('Impact') || d.startsWith('Recurring') || d.startsWith('Emerging impact') || d.startsWith('New impact') || d === 'Uneven surface candidate';
  function segDist(s, p) { const k = Math.cos(p.lat * RAD), [a, b] = s.coords, ax = (a[1] - p.lon) * 111320 * k, ay = (a[0] - p.lat) * 111320, bx = (b[1] - p.lon) * 111320 * k, by = (b[0] - p.lat) * 111320, dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy, t = l ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / l)) : 0; return Math.hypot(ax + t * dx, ay + t * dy); }
  function segBearing(s) { const [a, b] = s.coords, dx = (b[1] - a[1]) * Math.cos(a[0] * RAD), dy = b[0] - a[0]; return ((Math.atan2(dx, dy) / RAD) + 360) % 360; }
  function applyToSegments(segments, siteList, opts = {}) {
    const o = {...DEFAULTS, ...opts}; for (const s of segments) { s.impacts = []; s.defects = s.defects.filter(d => !OLD(d)); }
    const placed = [];
    for (const st of siteList) {
      let best = null, bd = o.snapM + 1e-9;
      for (const s of segments) { let d = segDist(s, st); if (st.bearing != null) { const da = Math.abs(((segBearing(s) - st.bearing + 540) % 360) - 180); if (da > 60) d += 1000; }          // direction of travel must agree
        if (d < bd) { bd = d; best = s; } }
      if (!best) continue;
      const label = KIND[st.kind];
      const pk = st.events.reduce((a, e) => e.vPp > a.vPp ? e : a);                                  // the reported row is a real recorded row: journey id (original type) + its exact time
      best.impacts.push({id: pk.journey, t: pk.t, lat: pk.lat, lon: pk.lon, acc: pk.acc, event: label, vPp: +pk.vPp.toFixed(2), jerkMax: pk.jerkMax || 0, site: st.id, passes: st.passes, days: st.days, status: st.status, kind: st.kind});
      placed.push([best, st]);
    }
    for (const [s, st] of placed) {
      const add = x => { if (!s.defects.includes(x)) s.defects.push(x); };
      if (st.kind === 'bump') add('Possible speed bump');
      else if (st.kind === 'patch') add(st.confirmed ? 'Recurring rough patch' : 'Rough patch (one day)');
      else if (st.confirmed) { add('Recurring impact candidate'); if (st.vppMedian >= o.highVpp) add('Recurring high-amplitude impact'); }
      else add('Impact candidate (one day)');
    }
    return segments;
  }
  return {detect, sites, applyToSegments, DEFAULTS, KIND, median};
})();
if (typeof module !== 'undefined') module.exports = RoadEvents;
