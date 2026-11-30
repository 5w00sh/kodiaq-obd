// Defect events: synthetic cases + (optional, local-only) the owner's real export. Real file is read in place, never copied; aggregates only are printed.
const assert = require('node:assert/strict'), fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const E = require('../road/events.js'), model = require('../road/analytics.js'), {readRoadCsv} = require('../road/csv.js');
let n = 0; const check = (name, fn) => { fn(); n++; console.log('PASS ' + name); };
const lcg = seed => { let s = seed >>> 0; return () => ((s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296); };
const T0 = Date.UTC(2026, 0, 1), M = 111320;
// one pass: 1 Hz, 45 km/h northbound from (51, -1). base = typical vPp of this road; mods(row, i) adjusts.
function pass(day, o = {}) {
  const {len = 200, base = 1.6, jitter = 0.2, mods = () => {}, lon = -1, seed = 1} = o, r = lcg(seed + day), rows = [];
  for (let i = 0; i < len; i++) { const row = {t: T0 + day * 86400000 + i * 1000, lat: 51 + i * 12.5 / M, lon, acc: 5, speed: 45, n: 50, vRms: base / 4.6, vPp: base + (r() - 0.5) * 2 * jitter, jerkMax: 120, rollRms: 2, pitchRms: 2, gx: 0, gy: 0, gz: 9.8, touched: false}; mods(row, i); rows.push(row); }
  return rows;
}
const spike = (idx, v) => (row, i) => { if (idx.includes(i)) row.vPp = v; };
const ev = (rows, id = 'j') => E.detect(id, rows);

check('a spike on a smooth road is ONE isolated impact at the right place', () => {
  const {events} = ev(pass(0, {mods: spike([100], 9)})); assert.equal(events.length, 1); const e = events[0];
  assert.equal(e.kind, 'impact'); assert.equal(e.rows, 1); assert.ok(Math.abs(e.lat - (51 + 100 * 12.5 / M)) < 1e-9); assert.equal(e.vPp, 9); assert.ok(e.z >= 3.5);
});
check('a uniformly rough road is NOT a series of impacts (the old rule flagged every second of it)', () => {
  const rows = pass(0, {base: 5.5, jitter: 0.4}); assert.ok(rows.every(r => r.vPp >= 4), 'old rule: every row >= 4 m/s2');
  assert.equal(ev(rows).events.length, 0);
});
check('a genuine spike on top of rough road is still found, once', () => {
  const {events} = ev(pass(0, {base: 5.5, jitter: 0.4, mods: spike([120], 12)})); assert.equal(events.length, 1); assert.equal(events[0].kind, 'impact');
});
check('consecutive anomalous seconds consolidate: 3 in a row = ONE rough patch; a one-second gap does not split it', () => {
  const a = ev(pass(0, {mods: spike([80, 81, 82], 8)})).events; assert.equal(a.length, 1); assert.equal(a[0].kind, 'patch'); assert.equal(a[0].rows, 3); assert.equal(a[0].seconds, 3);
  const b = ev(pass(0, {mods: spike([80, 82], 8)})).events; assert.equal(b.length, 1, 'one missed second inside the event'); assert.equal(b[0].rows, 2);
  assert.equal(ev(pass(0, {mods: spike([60, 130], 8)})).events.length, 2, 'well-separated spikes stay separate');
});
check('a speed bump (slow-down and recovery around the hit) is labelled a possible bump, not a pothole', () => {
  const {events} = ev(pass(0, {mods: (r, i) => { if (i === 100) { r.vPp = 8; r.speed = 25; } if (i === 99 || i === 101) r.speed = 40; }})); assert.equal(events.length, 1); assert.equal(events[0].kind, 'bump');
});
check('braking is not the road: an anomaly during hard deceleration is dropped and counted', () => {
  const {events, stats} = ev(pass(0, {mods: (r, i) => { if (i === 100) { r.vPp = 9; r.speed = 30; } if (i > 100) r.speed = 30; }})); assert.equal(events.length, 0); assert.equal(stats.braking, 1);
});
check('phone handling, poor GPS and unusable rows never create events', () => {
  assert.equal(ev(pass(0, {mods: (r, i) => { if (i === 100) { r.vPp = 9; r.touched = true; } }})).events.length, 0, 'touched');
  assert.equal(ev(pass(0, {mods: (r, i) => { if (i === 100) { r.vPp = 9; r.rollRms = 30; } }})).events.length, 0, 'handling roll');
  const g = ev(pass(0, {mods: (r, i) => { if (i === 100) { r.vPp = 9; r.acc = 60; } }})); assert.equal(g.events.length, 0); assert.equal(g.stats.unlocated, 1, 'poor GPS is counted, not placed');
  assert.equal(ev(pass(0, {mods: (r, i) => { if (i === 100) { r.vPp = 9; r.speed = 4; } }})).events.length, 0, 'too slow to score');
});
check('the absolute floor holds: a large relative jump below 4 m/s2 is not an impact', () => {
  assert.equal(ev(pass(0, {base: 1.0, jitter: 0.1, mods: spike([100], 3.9)})).events.length, 0); assert.equal(ev(pass(0, {base: 1.0, jitter: 0.1, mods: spike([100], 4.2)})).events.length, 1);
});
check('sites: the same defect on two days is ONE site "confirmed on 2 separate days"; 15 m away is a different site; one day twice is not confirmed', () => {
  const day = d => ev(pass(d, {mods: spike([100], 9)}), 'j' + d).events;
  const s2 = E.sites([...day(0), ...day(1)]); assert.equal(s2.length, 1); assert.equal(s2[0].days, 2); assert.equal(s2[0].confirmed, true); assert.match(s2[0].status, /Confirmed on 2 separate days/);
  const far = ev(pass(2, {mods: spike([101], 9)}), 'jf').events; assert.equal(E.sites([...day(0), ...far]).length, 2, '12.5 m along the road is a different site');
  const same = E.sites([...day(0), ...ev(pass(0, {mods: spike([100], 9), seed: 9}), 'again').events]); assert.equal(same.length, 1); assert.equal(same[0].days, 1); assert.equal(same[0].passes, 2); assert.equal(same[0].confirmed, false);
  const mixed = E.sites([...day(0), ...ev(pass(1, {mods: spike([99, 100, 101], 9)}), 'p').events]); assert.equal(mixed.length, 2, 'an impact and a rough patch at one place are not merged');
});
check('applied to the road model: old per-second impact lists are replaced by sites; roughness is no longer a "defect"; recurrence is labelled', () => {
  const mk = d => pass(d, {mods: spike([100], 9), base: 1.6}), profiles = [0, 1, 2].map(d => model.profile('p' + d, mk(d))), segs = model.combine(profiles);
  const oldCount = segs.reduce((a, s) => a + s.impacts.length, 0); assert.ok(oldCount >= 1);
  const evs = [0, 1, 2].flatMap(d => ev(mk(d), 'p' + d).events), st = E.sites(evs); assert.equal(st.length, 1); assert.equal(st[0].days, 3);
  E.applyToSegments(segs, st); const withImp = segs.filter(s => s.impacts.length);
  assert.equal(withImp.length, 1); assert.equal(withImp[0].impacts[0].days, 3); assert.ok(withImp[0].defects.includes('Recurring impact candidate')); assert.ok(segs.every(s => !s.defects.includes('Uneven surface candidate')));
  assert.equal(segs.filter(s => s.defects.some(d => d.startsWith('Recurring'))).length, 1);
});
check('deterministic and non-mutating', () => {
  const rows = pass(0, {mods: spike([100], 9)}), copy = JSON.parse(JSON.stringify(rows)); const a = ev(rows), b = ev(rows); assert.deepEqual(a, b); assert.deepEqual(rows, copy);
});
const real = process.env.KODIAQ_REAL_CSV || '';
if (!fs.existsSync(real)) console.log('SKIP real-export test: ' + real + ' not found');
else check('REAL export: impacts are rare anomalies, not a third of all driving; consolidation and site grouping behave', () => {
  const groups = readRoadCsv(fs.readFileSync(real, 'utf8')), profiles = groups.map(g => model.profile(String(g.id), g.rows)), segs = model.combine(profiles);
  const before = segs.filter(s => s.impacts.length).length / segs.length;
  let usable = 0, anomalous = 0, unlocated = 0, braking = 0; const evs = [];
  for (const g of groups) { const r = E.detect(g.id, g.rows); usable += r.stats.usable; anomalous += r.stats.anomalous; unlocated += r.stats.unlocated; braking += r.stats.braking; evs.push(...r.events); }
  const st = E.sites(evs); E.applyToSegments(segs, st); const after = segs.filter(s => s.impacts.length).length / segs.length;
  const kinds = {}; for (const e of evs) kinds[e.kind] = (kinds[e.kind] || 0) + 1;
  assert.ok(anomalous / usable > 0.005 && anomalous / usable < 0.08, 'anomaly share of usable seconds ' + (anomalous / usable));
  assert.ok(evs.length < anomalous, 'consolidation merges consecutive detections'); assert.ok(st.length <= evs.length);
  assert.ok(before > 0.5, 'old rule reproduces the reported ~59%: ' + before); assert.ok(after < 0.2, 'sections with an impact now: ' + after);
  console.log(`  real export (aggregates only): old rule ${(before * 100).toFixed(1)}% of sections -> ${(after * 100).toFixed(1)}%; usable seconds ${usable}, anomalous ${anomalous} (${(100 * anomalous / usable).toFixed(1)}%), braking-dropped ${braking}, unlocated ${unlocated}; events ${evs.length} ${JSON.stringify(kinds)}; sites ${st.length}, confirmed on 2+ days ${st.filter(s => s.confirmed).length}`);
});
console.log(n + ' event checks passed');
