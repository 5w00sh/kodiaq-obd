// Standalone fuel-core tests (synthetic only). `--write` regenerates tests/shared/fuel-golden.json (do that only for a deliberate model change, in BOTH repos).
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const F = require('../road/fuel.js'), fx = require('./shared/fuel-fixtures.js');
const golden = path.join(__dirname, 'shared', 'fuel-golden.json');
let n = 0; const check = (name, fn) => { fn(); n++; console.log('PASS ' + name); };
const near = (a, b, tol, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg || ''} ${a} vs ${b} (tol ${tol})`);
const truthRoute = r => r.reduce((s, l) => s + fx.truth(l) * l.km / 100, 0);
const rnd = (x, d = 3) => x == null ? null : Math.round(x * 10 ** d) / 10 ** d;

check('UK gallon conversions: 5 L/100 km = 56.5 mpg(UK); both routes agree; cost in pounds', () => {
  near(F.mpgUk(100, 5), 56.49, 0.02); near(F.mpgFromLPer100(5), 56.49, 0.02); near(F.lPer100(100, 5), 5, 1e-9);
  assert.equal(F.UK_GALLON_L, 4.54609); near(F.cost(40, 150), 60, 1e-9); assert.equal(F.mpgUk(0, 5), null); assert.equal(F.cost(NaN, 150), null);
});
check('CO2 needs a caller-supplied factor WITH a source; otherwise null (nothing invented)', () => {
  assert.equal(F.co2Kg(10), null); assert.equal(F.co2Kg(10, {kgPerLitre: 2.5}), null);
  assert.deepEqual(F.co2Kg(10, {kgPerLitre: 2.5, source: 'test fixture'}), {kg: 25, source: 'test fixture'});
});
check('integrate: moving 10 km / 1 L, idle fuel reported separately and excluded from L/100 km', () => {
  const s = []; for (let t = 0; t <= 600; t++) s.push({t: t * 1000, lph: 6, speed: 60, src: 'obd'});
  for (let t = 601; t <= 720; t++) s.push({t: t * 1000, lph: 0.75, speed: 0, src: 'obd'});
  const r = F.integrate(s);
  near(r.movingKm, 10, 0.02); near(r.movingLitres, 1, 0.01); near(r.lPer100Moving, 10, 0.1); near(r.stationaryLitres, 0.025, 0.002); assert.equal(r.estimated, false); near(r.coverage, 1, 0.01);
});
check('integrate: missing readings and long gaps are skipped and counted, never filled in', () => {
  const s = []; for (let t = 0; t <= 100; t++) s.push({t: t * 1000, lph: t >= 40 && t < 60 ? null : 6, speed: 60, src: 'obd'});
  s.push({t: 200000, lph: 6, speed: 60, src: 'obd'});       // 100 s hole
  const r = F.integrate(s); assert.ok(r.skippedS >= 120 && r.coverage < 0.6, JSON.stringify(r)); near(r.litres, 6 * 80 / 3600, 0.01);
});
check('integrate: an estimate-sourced sample marks the whole result as estimated', () => {
  assert.equal(F.integrate([{t: 0, lph: 5, speed: 50, src: 'obd'}, {t: 1000, lph: 5, speed: 50, src: 'estimate'}]).estimated, true);
});
check('fit recovers a known vehicle and predicts held-out-style routes inside its interval', () => {
  const m = F.fit(fx.windows());
  assert.equal(m.abstain, null, m.abstain); assert.ok(m.n >= 200 && m.days === 8 && m.cv.mape < 0.06, JSON.stringify({n: m.n, cv: m.cv}));
  for (const [name, route] of Object.entries(fx.ROUTES)) {
    const p = F.predict(m, route), t = truthRoute(route);
    near(p.litres, t, t * 0.05, name); assert.ok(t >= p.lo && t <= p.hi, name + ' truth inside the ' + p.interval * 100 + '% interval');
  }
});
check('a LONGER free-flowing route is predicted cheaper than a SHORTER stop-start one, matching the known truth (correlation only, no causal claim)', () => {
  const m = F.fit(fx.windows()), shortCongested = [{km: 8, kmh: 25, grade: 0.01, aPos: 0.5}], longFlowing = [{km: 11, kmh: 70, grade: 0, aPos: 0.1}];
  const a = F.predict(m, shortCongested), b = F.predict(m, longFlowing);
  assert.ok(truthRoute(longFlowing) < truthRoute(shortCongested), 'fixture truth: longer route uses less');
  assert.ok(b.litres < a.litres, `predicted ${b.litres} (longer) < ${a.litres} (shorter)`);
  assert.ok(b.hi < a.lo, 'the 80% intervals do not overlap, so the ordering is supported (otherwise the app must say "no clear difference")');
  assert.match(a.note, /not a causal/);
});
check('abstains: too few days, too few windows, noise too high', () => {
  assert.match(F.fit(fx.windows({days: 3, perDay: 100})).abstain, /independent days/);
  assert.match(F.fit(fx.windows({days: 8, perDay: 10})).abstain, /usable windows/);
  assert.match(F.fit(fx.windows({noise: 2.0, seed: 11})).abstain || '', /held-out error too high/);
  const none = F.fit(fx.windows({days: 2})); assert.equal(F.predict(none, fx.ROUTES.short_fast).litres, null); assert.ok(F.predict(none, fx.ROUTES.short_fast).abstain);
});
check('cold-start and DPF-regen windows are excluded and counted; including them would bias predictions upward >10%', () => {
  const w = fx.windows({coldFrac: 0.3, regenFrac: 0.2, days: 10, perDay: 80}), m = F.fit(w);
  assert.equal(m.abstain, null); assert.ok(m.excluded.coldStart > 100 && m.excluded.regen > 30, JSON.stringify(m.excluded));
  const route = fx.ROUTES.short_fast, t = truthRoute(route); near(F.predict(m, route).litres, t, t * 0.06, 'confounder-aware');
  const naive = F.fit(w.map(x => ({...x, coldStart: false, regen: false})), {maxMape: 1});
  assert.ok(F.predict(naive, route).litres > t * 1.10, 'naive fit is biased by the confounders');
});
check('no leakage: per-day bias that a random split would hide is caught by leave-one-day-out', () => {
  const w = fx.windows({days: 8, perDay: 60, noise: 0.05}).map(x => ({...x, lPer100: x.lPer100 * (x.day.endsWith('1') || x.day.endsWith('3') || x.day.endsWith('5') || x.day.endsWith('7') ? 0.7 : 1.3)}));
  const m = F.fit(w); assert.match(m.abstain || '', /held-out error too high/, JSON.stringify(m.cv));
});
check('compare: signed error and interval coverage', () => {
  const p = {litres: 1, lo: 0.9, hi: 1.1}; assert.deepEqual(F.compare(p, 1.05).inside, true); assert.equal(F.compare(p, 1.5).inside, false); near(F.compare(p, 1.25).errPct, 20, 1e-9); assert.equal(F.compare({litres: null}, 1), null);
});
const rowsFor = (t0, kmh, grade, lPer100, extra = {}) => Array.from({length: 31}, (_, k) => ({t: t0 + k * 1000, speed: kmh, lph: lPer100 * kmh / 100, fcal: 1, fsrc: 'obd-pid5E', coolant: 85, alt: 50 + grade * (kmh / 3.6) * k, regen: false, ...extra}));
check('rows -> windows: 1 Hz rows with raw lph recover speed, gradient and L/100 km; the pump calibration factor is applied from the stored fcal', () => {
  const {windows, skipped} = F.windowsFromRows(rowsFor(Date.UTC(2026, 2, 1), 72, 0.03, 8));
  assert.equal(windows.length, 1, JSON.stringify(skipped)); const w = windows[0];
  near(w.kmh, 72, 0.5); near(w.grade, 0.03, 0.002); near(w.lPer100, 8, 0.1); assert.equal(w.coldStart, false); assert.equal(w.day, '2026-03-01');
  near(F.windowsFromRows(rowsFor(Date.UTC(2026, 2, 1), 72, 0.03, 8, {fcal: 1.05})).windows[0].lPer100, 8.4, 0.1);
});
check('rows -> windows: missing fuel / altitude / coolant, gaps, estimates and cold or regen windows are skipped or flagged, never filled in', () => {
  const t0 = Date.UTC(2026, 2, 1), base = () => rowsFor(t0, 60, 0.01, 7);
  const noFuel = base(); noFuel[10].lph = null; assert.equal(F.windowsFromRows(noFuel).skipped.noFuel, 1);
  const noAlt = base().map(x => ({...x, alt: undefined})); assert.equal(F.windowsFromRows(noAlt).skipped.noGrade, 1);
  const noCool = base().map(x => ({...x, coolant: null})); assert.equal(F.windowsFromRows(noCool).skipped.noCoolant, 1);
  const est = base().map(x => ({...x, fsrc: 'estimate'})); assert.equal(F.windowsFromRows(est).skipped.estimated, 1);
  assert.equal(F.windowsFromRows(base().map(x => ({...x, fsrc: undefined}))).skipped.estimated, 1, 'an unlabelled value is not trusted');
  assert.equal(F.windowsFromRows(base().map(x => ({...x, fsrc: 'obd-pid9D'}))).windows.length, 1, 'PID 9D is also measured');
  const gap = base(); gap.splice(12, 6); assert.equal(F.windowsFromRows(gap).windows.length, 0);
  assert.equal(F.windowsFromRows(base().map(x => ({...x, coolant: 40}))).windows[0].coldStart, true);
  assert.equal(F.windowsFromRows(base().map((x, k) => ({...x, regen: k === 5}))).windows[0].regen, true);
});
check('end to end: recorded rows over 8 days -> windows -> validated model -> prediction within 5% of the known vehicle (and abstains on 2 days)', () => {
  const lcg = fx.lcg(3), rows = [];
  for (let d = 0; d < 8; d++) for (let i = 0; i < 40; i++) {
    const kmh = 25 + lcg() * 90, grade = (lcg() - 0.5) * 0.06, cold = lcg() < 0.1, L = fx.truth({kmh, grade, aPos: 0}) * (cold ? 1.4 : 1) * (1 + (lcg() - 0.5) * 0.04);
    rows.push(...rowsFor(Date.UTC(2026, 3, 1 + d) + i * 60000, kmh, grade, L, {coolant: cold ? 45 : 85}));
  }
  const {windows} = F.windowsFromRows(rows), m = F.fit(windows); assert.equal(m.abstain, null, m.abstain);
  const route = [{km: 12, kmh: 80, grade: 0.01, aPos: 0}], t = truthRoute(route); near(F.predict(m, route).litres, t, t * 0.05);
  assert.ok(m.excluded.coldStart > 10, 'cold-start windows were detected from coolant');
  assert.match(F.fit(F.windowsFromRows(rows.filter(x => x.t < Date.UTC(2026, 3, 3))).windows).abstain, /independent days|usable windows/);
});
check('golden: deterministic predictions identical to tests/shared/fuel-golden.json (shared with V2)', () => {
  const m = F.fit(fx.windows()), out = {model: 1, n: m.n, days: m.days, mape: rnd(m.cv.mape, 4), routes: {}};
  for (const [k, r] of Object.entries(fx.ROUTES)) { const p = F.predict(m, r); out.routes[k] = {litres: rnd(p.litres), lo: rnd(p.lo), hi: rnd(p.hi)}; }
  if (process.argv.includes('--write')) { fs.writeFileSync(golden, JSON.stringify(out, null, 1) + '\n'); console.log('wrote ' + golden); return; }
  assert.deepEqual(out, JSON.parse(fs.readFileSync(golden, 'utf8')));
});
console.log(n + ' fuel-core checks passed');
