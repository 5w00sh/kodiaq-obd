// Route ranking core. Real RoadModel segments from the SHARED fixtures; synthetic polylines. `--write` regenerates tests/shared/routing-golden.json (both repos).
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const model = require('../road/analytics.js'), RR = require('../road/routing.js'), {surveyRows} = require('./shared/fixtures.js');
const golden = path.join(__dirname, 'shared', 'routing-golden.json'), M = 111320, COS = Math.cos(51 * Math.PI / 180);
let n = 0; const check = (name, fn) => { fn(); n++; console.log('PASS ' + name); };
// road1 (smooth, score 71.4) at offset 0 m; road2 (rough, score ~45.5) at +200 m east; four independent days each
const profiles = [0, 1, 2, 3].flatMap(i => [model.profile('a' + i, surveyRows(i, {rms: 0.4})), model.profile('b' + i, surveyRows(i, {rms: 1.2, offset: 200}))]);
const segments = model.combine(profiles);
const line = (offsetM, from = 0, to = 600) => [[51 + from / M, -1 + offsetM / (M * COS)], [51 + to / M, -1 + offsetM / (M * COS)]];
const smooth = {id: 'smooth', km: 10, timeS: 900, polyline: line(0), fuel: {litres: 0.8, lo: 0.75, hi: 0.85}};
const rough = {id: 'rough', km: 9, timeS: 800, polyline: line(200), fuel: {litres: 1.0, lo: 0.95, hi: 1.05}};
const unknown = {id: 'unknown', km: 9.5, timeS: 850, polyline: line(100), fuel: null};
const ids = r => r.ranked.map(c => c.id);

check('quality: surveyed smooth road scores ~71, rough ~45 and is flagged low; unsurveyed road is UNKNOWN (null, not 0)', () => {
  const a = RR.quality(smooth.polyline, segments), b = RR.quality(rough.polyline, segments), c = RR.quality(unknown.polyline, segments);
  assert.ok(a.surveyedFrac > 0.9 && Math.abs(a.meanScore - 71.4) < 0.5 && a.lowFrac === 0, JSON.stringify(a));
  assert.ok(b.surveyedFrac > 0.9 && Math.abs(b.meanScore - 45.5) < 0.6 && b.lowFrac > 0.9, JSON.stringify(b));
  assert.equal(c.surveyedFrac, 0); assert.equal(c.meanScore, null);
});
check('quality is direction-aware and uses the 7 m rule: opposite direction, 22 m parallel and 3 m offset', () => {
  const rev = line(0).slice().reverse();
  assert.equal(RR.quality(rev, segments).surveyedFrac, 0, 'southbound was never surveyed');
  assert.equal(RR.quality(line(22), segments).surveyedFrac, 0, '22 m away is a different road');
  assert.ok(RR.quality(line(3), segments).surveyedFrac > 0.9, '3 m GPS-scale offset still matches');
});
check('fastest / shortest', () => {
  assert.deepEqual(ids(RR.rank([smooth, rough, unknown], segments, 'fastest')), ['rough', 'unknown', 'smooth']);
  assert.deepEqual(ids(RR.rank([smooth, rough, unknown], segments, 'shortest')), ['rough', 'unknown', 'smooth']);
});
check('smoothest ranks surveyed roads by score; an unsurveyed route is listed last as NOT RANKABLE, not judged worse', () => {
  const r = RR.rank([unknown, rough, smooth], segments, 'smoothest');
  assert.deepEqual(ids(r), ['smooth', 'rough', 'unknown']); assert.equal(r.ranked[2].rankable, false); assert.ok(r.ranked[2].flags.some(f => /NOT judged worse/.test(f)));
});
check('smoothest with no surveyed candidate falls back to fastest and says why', () => {
  const r = RR.rank([unknown, {...unknown, id: 'u2', timeS: 700}], segments, 'smoothest'); assert.match(r.basis, /not enough survey coverage/); assert.deepEqual(ids(r), ['u2', 'unknown']);
});
check('cheapest: a LONGER but smoother route is predicted cheaper and the intervals separate; a missing prediction forces an honest fallback', () => {
  const r = RR.rank([rough, smooth], segments, 'cheapest'); assert.deepEqual(ids(r), ['smooth', 'rough']); assert.equal(r.notes.length, 0); assert.ok(smooth.km > rough.km);
  const f = RR.rank([rough, smooth, unknown], segments, 'cheapest'); assert.match(f.basis, /fastest \(fuel cost cannot be compared/); assert.ok(f.notes.length);
});
check('cheapest: overlapping uncertainty is reported as no clear difference', () => {
  const r = RR.rank([{...smooth, fuel: {litres: 0.95, lo: 0.9, hi: 1.0}}, rough], segments, 'cheapest'); assert.ok(r.notes.some(x => /within the prediction uncertainty/.test(x)));
});
check('balanced combines time, cost and quality; criteria without evidence are skipped and named', () => {
  assert.deepEqual(ids(RR.rank([rough, smooth], segments, 'balanced')), ['smooth', 'rough']);
  assert.deepEqual(ids(RR.rank([rough, smooth], segments, 'balanced', {weights: {time: 1, cost: 0, quality: 0}})), ['rough', 'smooth']);
  const r = RR.rank([rough, smooth, unknown], segments, 'balanced'); assert.ok(r.notes.some(x => /skipped: cost, quality/.test(x)), r.notes.join('|')); assert.equal(ids(r)[0], 'rough');
});
check('configurable detour and time limits exclude candidates with a reason', () => {
  const far = {id: 'far', km: 14, timeS: 800, polyline: line(0)}, slow = {id: 'slow', km: 9.2, timeS: 1200, polyline: line(0)};
  const r = RR.rank([rough, smooth, far, slow], segments, 'fastest'); assert.deepEqual(r.excluded.map(e => e.id).sort(), ['far', 'slow']);
  assert.ok(/detour/.test(r.excluded.find(e => e.id === 'far').reason) && /slower/.test(r.excluded.find(e => e.id === 'slow').reason));
  assert.deepEqual(ids(RR.rank([rough, smooth, far], segments, 'fastest', {maxDetourPct: 100})), ['rough', 'far', 'smooth'].filter(x => x !== 'far' || true).sort((a, b) => ({rough: 800, far: 800, smooth: 900}[a] - {rough: 800, far: 800, smooth: 900}[b])));
});
check('every result carries the honesty label; empty input is handled', () => {
  assert.match(RR.rank([smooth], segments, 'fastest').label, /not a globally optimal route/); assert.equal(RR.rank([], segments, 'fastest').ranked.length, 0);
});
check('golden decisions identical to tests/shared/routing-golden.json (shared with V2)', () => {
  const out = {}; for (const mode of ['fastest', 'shortest', 'smoothest', 'cheapest', 'balanced']) { const r = RR.rank([smooth, rough, unknown], segments, mode); out[mode] = {order: ids(r), basis: r.basis, notes: r.notes}; }
  out.quality = Object.fromEntries([smooth, rough, unknown].map(c => { const q = RR.quality(c.polyline, segments); return [c.id, {surveyed: Math.round(q.surveyedFrac * 100), score: q.meanScore == null ? null : Math.round(q.meanScore * 10) / 10, low: Math.round(q.lowFrac * 100)}]; }));
  if (process.argv.includes('--write')) { fs.writeFileSync(golden, JSON.stringify(out, null, 1) + '\n'); console.log('wrote ' + golden); return; }
  assert.deepEqual(out, JSON.parse(fs.readFileSync(golden, 'utf8')));
});
console.log(n + ' routing checks passed');
