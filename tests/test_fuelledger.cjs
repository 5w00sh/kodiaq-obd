// Standalone fuel-ledger tests (synthetic numbers only: no real purchase, place or journey).
const assert = require('node:assert/strict');
const L = require('../road/fuelledger.js');
let n = 0; const check = (name, fn) => { fn(); n++; console.log('PASS ' + name); };
const near = (a, b, tol, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg || ''} ${a} vs ${b} (tol ${tol})`);
const freeze = o => { if (o && typeof o === 'object') { Object.values(o).forEach(freeze); Object.freeze(o); } return o; };
const NOW = Date.parse('2026-12-20T12:00:00Z');
const fill = (id, t, litres, o = {}) => ({v: 1, id, t, litres, full: true, confirmed: true, price: null, discPpl: null, discFixed: null, total: null, odoKm: null, obd: null, ...o});
const obd = (km, l) => ({cumKm: km, cumL: l});

check('parseDecimal: dot and comma keyboards, trailing dot, junk rejected', () => {
  assert.equal(L.parseDecimal('41.37'), 41.37); assert.equal(L.parseDecimal('41,37'), 41.37); assert.equal(L.parseDecimal('41.'), 41);
  assert.equal(L.parseDecimal('1.659', 3), 1.659); assert.equal(L.parseDecimal(' 7 '), 7); assert.equal(L.parseDecimal('.5'), 0.5);
  for (const bad of ['', 'abc', '1.2.3', '1e3', '-4', '12,34,5']) assert.ok(Number.isNaN(L.parseDecimal(bad)), bad);
});
check('money: advertised price, discount, paid and effective price stay separate (2 dp litres, 3 dp price)', () => {
  const d = L.derive({litres: 41.37, price: 1.659, discPpl: 6});
  assert.equal(d.gross, 68.63); assert.equal(d.discount, 2.48); assert.equal(d.calcTotal, 66.15); assert.equal(d.paid, 66.15);
  near(d.effective, 1.599, 0.0006); assert.equal(d.advertised, 1.659); assert.equal(d.overridden, false);
});
check('money: the receipt total overrides the calculation (rounding), effective price follows it', () => {
  const d = L.derive({litres: 41.37, price: 1.659, discPpl: 6, total: 66.14});
  assert.equal(d.paid, 66.14); assert.equal(d.overridden, true); assert.equal(d.roundingDiff, -0.01); near(d.effective, 66.14 / 41.37, 1e-9); assert.equal(d.discount, 2.49);
  assert.equal(d.warn.length, 0, 'a penny of rounding is not worth a warning');
});
check('money: a discount is never applied twice (receipt total already includes it)', () => {
  const d = L.derive({litres: 41.37, price: 1.659, discPpl: 6, total: 66.15});
  assert.equal(d.paid, 66.15); assert.equal(d.discount, 2.48); near(d.effective, 66.15 / 41.37, 1e-9);
  const big = L.derive({litres: 40, price: 1.5, discPpl: 10, total: 50});
  assert.equal(big.paid, 50); assert.equal(big.discount, 10); assert.ok(big.warn.length === 1, 'a total far from price minus discount is flagged, receipt still wins');
});
check('money: fixed discount, both discounts, no price, tiny/zero litres', () => {
  assert.equal(L.derive({litres: 40, price: 1.5, discFixed: 5}).calcTotal, 55);
  assert.equal(L.derive({litres: 40, price: 1.5, discFixed: 5, discPpl: 5}).calcTotal, 53);
  const np = L.derive({litres: 40, total: 61.2}); assert.equal(np.advertised, null); near(np.effective, 1.53, 1e-9); assert.equal(np.discount, 0);
  assert.equal(L.derive({litres: 0, price: 1.5}).paid, null); assert.equal(L.derive({litres: 40, price: 1.5, discFixed: 500}).calcTotal, 0);
});
check('build: validation, rounding, total kept only when it differs, date editable, no future dates', () => {
  const ok = L.build({t: '2026-12-01T10:00:00Z', litres: 41.374, price: 1.6594, discPpl: 6, total: 66.15, full: true}, {now: NOW});
  assert.ok(ok.ok); assert.equal(ok.entry.litres, 41.37); assert.equal(ok.entry.price, 1.659); assert.equal(ok.entry.total, null, 'equals the calculation: not stored');
  const ov = L.build({t: '2026-12-01T10:00:00Z', litres: 41.37, price: 1.659, discPpl: 6, total: 66.14}, {now: NOW}); assert.equal(ov.entry.total, 66.14);
  for (const bad of [{litres: null}, {litres: 900}, {litres: 0.2}, {price: 40}, {t: 'nope'}, {t: '2027-06-01T00:00:00Z'}, {total: 99999}]) {
    const r = L.build({t: '2026-12-01T10:00:00Z', litres: 40, ...bad}, {now: NOW}); assert.ok(!r.ok && r.errors.length, JSON.stringify(bad));
  }
  const ed = L.build({t: '2026-12-01T10:00:00Z', litres: 40}, {id: 'x', created: '2026-12-01T10:05:00Z', now: NOW}); assert.equal(ed.entry.id, 'x'); assert.equal(ed.entry.created, '2026-12-01T10:05:00Z'); assert.ok(ed.entry.edited);
});
check('no duplicate for a detected fill-up: one ledger record per detection, upsert replaces', () => {
  const det = {date: '2026-12-01T10:00:00.000Z', before: 20, after: 97, estL: 40};
  let es = []; assert.equal(L.pendingDetections([det], es).length, 1);
  es = L.upsert(es, fill('a', det.date, 40, {detectedId: det.date})); assert.equal(L.pendingDetections([det], es).length, 0);
  es = L.upsert(es, fill('a', det.date, 41, {detectedId: det.date})); assert.equal(es.length, 1); assert.equal(L.forDetection(es, det.date).litres, 41);
  assert.equal(L.remove(es, 'a').length, 0); assert.equal(L.pendingDetections([det], L.remove(es, 'a')).length, 1, 'deleting the receipt brings the detection back');
});

// ---- full-to-full periods and calibration ----
const A = fill('A', '2026-11-01T10:00:00Z', 50, {obd: obd(0, 0), odoKm: 10000});
const P1 = fill('P1', '2026-11-05T10:00:00Z', 20, {full: false}), P2 = fill('P2', '2026-11-08T10:00:00Z', 15, {full: false});
const F = fill('F', '2026-11-12T10:00:00Z', 30, {obd: obd(800, 60), odoKm: 10800});
check('partial fills between full tanks: ALL of them count as the fuel used (20+15+30), not just the last', () => {
  const ps = L.periods([A, P1, P2, F]); assert.equal(ps.length, 1);
  assert.equal(ps[0].fuelL, 65); assert.equal(ps[0].fills, 3); assert.ok(ps[0].calOk && ps[0].mpgOk); near(ps[0].ratio, 65 / 60, 1e-9);
  near(ps[0].lPer100, 65 / 800 * 100, 1e-9); near(ps[0].miles, 800 / 1.609344, 1e-6); assert.equal(ps[0].kmSrc, 'odometer'); near(ps[0].mpg, (800 / 1.609344) / (65 / 4.54609), 1e-6);
  const c = L.calibrate(ps, 1.0); near(c.cal, 0.5 + 0.5 * 65 / 60, 1e-9); assert.equal(c.base, 1.0); assert.equal(c.n, 1);
});
check('calibration is recomputed from the base, so editing or deleting a receipt never compounds or duplicates', () => {
  const cal = es => L.calibrate(L.periods(es), 1.0).cal;
  const c0 = cal([A, P1, P2, F]); assert.equal(cal([A, P1, P2, F]), c0, 'same ledger, same answer');
  const edited = cal([A, P1, P2, {...F, litres: 32}]); near(edited, 0.5 + 0.5 * 67 / 60, 1e-9);
  assert.equal(cal([A, P1, P2, {...F, litres: 30}]), c0, 'edit back = original, exactly');
  assert.equal(cal([A, P1, P2, {...F, litres: 32}, {...F, litres: 32}].filter((x, i, a) => a.findIndex(y => y.id === x.id) === i)), edited);
  assert.equal(cal([A, P1, P2]), 1.0, 'deleting the full fill: base calibration restored, nothing left behind');
});
check('a gauge estimate (detected, no receipt) is never a measurement: it blocks the period and changes nothing', () => {
  const det = {date: '2026-11-09T10:00:00.000Z', before: 40, after: 60, estL: 12};
  const ps = L.periods([A, P1, P2, F], [det]); assert.equal(ps.length, 1); assert.ok(!ps[0].calOk && !ps[0].mpgOk); assert.match(ps[0].why, /no receipt/);
  assert.equal(L.calibrate(ps, 1.1).cal, 1.1);
  const full = {date: '2026-11-09T10:00:00.000Z', before: 10, after: 97, estL: 45};                    // an unreceipted FULL fill splits the tank in two, neither half is trusted
  const p2 = L.periods([A, P1, P2, F], [full]); assert.equal(p2.length, 2); assert.ok(p2.every(p => !p.calOk));
  assert.equal(L.calibrate(p2, 1.1).cal, 1.1);
});
check('too little or implausible evidence leaves the existing calibration alone', () => {
  const short = fill('S', '2026-11-03T10:00:00Z', 5, {obd: obd(60, 4)});
  assert.equal(L.calibrate(L.periods([A, short]), 1.12).cal, 1.12); assert.match(L.periods([A, short])[0].why, /under 50 miles/);
  const wild = fill('W', '2026-11-12T10:00:00Z', 300, {obd: obd(800, 60)});
  const p = L.periods([A, wild]); assert.ok(!p[0].calOk); assert.match(p[0].why, /disagree/); assert.equal(L.calibrate(p, 1.12).cal, 1.12);
  const noObd = fill('N', '2026-11-12T10:00:00Z', 60, {odoKm: 10800}); const q = L.periods([A, noObd]); assert.ok(q[0].mpgOk && !q[0].calOk); assert.equal(L.calibrate(q, 1.12).cal, 1.12);
  assert.equal(L.periods([P1, P2]).length, 0, 'partials with no full tank before them prove nothing');
});
check('confidence: none / low / medium / high from the number and agreement of tanks', () => {
  const chain = ratios => { const es = [fill('a0', '2026-01-01T00:00:00Z', 40, {obd: obd(0, 0)})]; ratios.forEach((r, i) => es.push(fill('a' + (i + 1), `2026-0${i + 2}-01T00:00:00Z`, 50 * r, {obd: obd(800 * (i + 1), 50 * (i + 1))}))); return L.calibrate(L.periods(es), 1.0); };
  assert.equal(chain([]).level, 'none'); assert.equal(chain([1.05]).level, 'low'); assert.equal(chain([1.05, 1.06]).level, 'medium');
  assert.equal(chain([1.05, 1.06, 1.05]).level, 'high'); assert.equal(chain([1.0, 1.3, 1.05]).level, 'low');
  const c = chain([1.05, 1.06, 1.05]); assert.equal(c.n, 3); near(c.miles, 3 * 800 / 1.609344, 1e-6); assert.ok(c.calibratedError < c.rawError, 'calibrated litres are closer to the receipts than raw OBD');
});

// ---- costs, history, statistics ----
check('journeys keep the price of their day: today\'s price never rewrites history; unknown stays unknown', () => {
  const a = fill('a', '2026-10-01T10:00:00Z', 40, {price: 1.5, total: null}), b = fill('b', '2026-11-20T10:00:00Z', 40, {price: 1.8, discPpl: 8});
  const es = [a, b];
  near(L.tripPrice({date: '2026-10-15T08:00:00Z'}, es).ppl, 1.5, 1e-9); near(L.tripPrice({date: '2026-11-25T08:00:00Z'}, es).ppl, 1.72, 1e-9);
  assert.equal(L.tripPrice({date: '2026-09-01T08:00:00Z'}, es), null, 'before any purchase: unknown, not guessed');
  const saved = L.tripPrice({date: '2026-11-25T08:00:00Z', ppl: 1.4, pplSrc: 'setting'}, es); assert.equal(saved.ppl, 1.4); assert.equal(saved.src, 'setting'); assert.ok(saved.estimated);
  assert.deepEqual(L.stampPrice(es, 1.45, Date.parse('2026-11-25T00:00:00Z')), {ppl: 1.72, pplSrc: 'fill'}); assert.deepEqual(L.stampPrice([], 1.459, NOW), {ppl: 1.459, pplSrc: 'setting'}); assert.equal(L.stampPrice([], null, NOW).ppl, null);
});
check('statistics: totals, discounts, average effective price, monthly spend, price history, full-to-full economy, cost per mile', () => {
  const es = [fill('a', '2026-10-01T10:00:00Z', 40, {price: 1.5, obd: obd(0, 0), odoKm: 1000}), fill('b', '2026-10-20T10:00:00Z', 40, {price: 1.6, discPpl: 10, obd: obd(700, 36), odoKm: 1700}),
    fill('c', '2026-11-05T10:00:00Z', 20, {full: false, price: 1.7}), fill('d', '2026-11-20T10:00:00Z', 30, {price: 1.65, total: 49.4, obd: obd(1500, 70), odoKm: 2500}), fill('e', '2026-11-25T10:00:00Z', 10, {})];
  const s = L.stats(es, [], 1.0);
  assert.equal(s.count, 5); assert.equal(s.litres, 140); assert.equal(s.unpricedCount, 1); assert.equal(s.pricedCount, 4);
  assert.equal(s.paid, L.r2(60 + 60 + 34 + 49.4)); assert.equal(s.discount, 4.1, "10p/L on fill b (4.00) + the 0.10 a receipt total implies on fill d"); near(s.avgEffective, (60 + 60 + 34 + 49.4) / 130, 1e-9);
  assert.deepEqual(s.monthly.map(m => [m.month, m.paid]), [['2026-10', 120], ['2026-11', 83.4]]); assert.equal(s.lastAdvertised, 1.65);
  assert.equal(s.priceHistory.length, 4); assert.ok(s.fullToFull && s.fullToFull.n === 2);
  const miles = (700 + 800) / 1.609344, lit = 40 + 20 + 30; near(s.fullToFull.mpg, miles / (lit / 4.54609), 1e-6);
  near(s.costPerMile, (60 + 34 + 49.4 - 0) / miles, 1e-6); assert.equal(s.calibration.n, 2);
  assert.equal(L.stats([], [], 1.1).fullToFull, null); assert.equal(L.stats([], [], 1.1).costPerMile, null);
  const missing = L.stats([es[0], es[1], {...es[3], price: null, total: null}], [], 1.0); assert.equal(missing.costPerMile, null, 'a tank with an unpriced fill: no cost per mile claimed');
});

// ---- migration: copy, never alter ----
check('migration: legacy brim history and receipts become ledger entries once, linked, the originals untouched', () => {
  const fills = freeze([{date: '2026-09-10', miles: 400, litres: 45, mpg: 40, km: 640}, {date: '2026-10-15', miles: 380, litres: 42, mpg: 41, km: 611}]);
  const auto = freeze([{date: '2026-10-15T09:30:00.000Z', before: 20, after: 97, estL: 44, receipt: 42}, {date: '2026-11-02T10:00:00.000Z', before: 40, after: 70, estL: 17, receipt: 16.5}, {date: '2026-12-01T10:00:00.000Z', before: 30, after: 97, estL: 38.9, receipt: null}]);
  const es = L.migrate({fills, autoFills: auto, fillStarted: true, sinceFill: {km: 100, L: 7}, nowMs: NOW});
  assert.equal(es.length, 3, 'two legacy brims + the 70% partial; the matched receipt is NOT a second entry'); assert.equal(es.filter(e => e.detectedId === auto[0].date).length, 1);
  const last = es.filter(e => e.full).at(-1); assert.deepEqual(last.obd, {cumKm: 0, cumL: 0, approx: false}); assert.equal(es.filter(e => e.obd).length, 1);
  assert.ok(es.every(e => e.confirmed && e.litres > 0)); assert.equal(L.pendingDetections(auto, es).length, 1, 'the unreceipted 1 Dec fill-up is still waiting');
  const none = L.migrate({fills: [], autoFills: [], fillStarted: true, sinceFill: {km: 5, L: 1}, earliestMs: Date.parse('2026-11-01T00:00:00Z'), nowMs: NOW});
  assert.equal(none.length, 1); assert.equal(none[0].source, 'start'); assert.ok(Date.parse(none[0].t) < Date.parse('2026-11-01T00:00:00Z'));
  assert.equal(L.migrate({fills: [], autoFills: [], fillStarted: false, nowMs: NOW}).length, 0);
  const st = L.stats(none, [], 1.0); assert.equal(st.count, 0); assert.equal(st.litres, 0); assert.equal(st.paid, null, 'the start anchor is never counted as a fill-up');
});
console.log(`test_fuelledger: ${n} checks passed`);
