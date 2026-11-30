// Privacy module: automatic private-place detection, scrubbing without altering originals, persistence, registry sanity. Fully synthetic.
const assert = require('node:assert/strict'), P = require('../road/privacy.js');
let n = 0; const check = (name, fn) => { fn(); n++; console.log('PASS ' + name); };
const M = 111320, A = {lat: 54.0, lon: -2.0};                      // fictional anchor
const at = (north, east) => ({lat: A.lat + north / M, lon: A.lon + east / (M * Math.cos(A.lat * Math.PI / 180))});
const day = d => '2026-02-' + String(d).padStart(2, '0');
check('a place many journeys start/end at, on 3+ different days, becomes a private place; one-off stops do not', () => {
  const ep = []; for (let d = 1; d <= 5; d++) { ep.push({...at(3 * d, 2 * d), day: day(d)}, {...at(1000 + 40 * d, 500), day: day(d)}); }        // "home" (5 days) + "work" (5 days, 40 m spread)
  ep.push({...at(5000, 5000), day: day(2)}, {...at(7000, -3000), day: day(3)});                                                                    // one-off places
  const z = P.suggest(ep); assert.equal(z.length, 2); assert.ok(z.every(x => x.radius === 250 && x.days >= 3 && x.auto));
  assert.ok(z.some(x => Math.hypot((x.lat - A.lat) * M, (x.lon - A.lon) * M * Math.cos(A.lat * Math.PI / 180)) < 30), 'home found within 30 m');
});
check('two days of the same place is not enough (needs repeated use)', () => assert.equal(P.suggest([1, 2].flatMap(d => [{...at(0, 0), day: day(d)}, {...at(2, 2), day: day(d)}])).length, 0));
check('scrubRows removes rows inside a zone (with the GPS error margin) and keeps the rest; rows without GPS are kept; the input is not modified', () => {
  const zone = {id: 'z', lat: A.lat, lon: A.lon, radius: 250}, rows = [{t: 1, ...at(10, 0), acc: 5}, {t: 2, ...at(249, 0), acc: 5}, {t: 3, ...at(280, 0), acc: 5}, {t: 4, ...at(280, 0), acc: 40}, {t: 5, ...at(600, 0), acc: 5}, {t: 6, lat: null, lon: null}], copy = JSON.parse(JSON.stringify(rows));
  const out = P.scrubRows(rows, [zone]); assert.deepEqual(out.map(r => r.t), [3, 5, 6]);      // t=4 (280 m but 40 m GPS error) is inside 250 m + margin; t=3 (280 m, 5 m error) is not assert.deepEqual(rows, copy, 'original recording untouched'); assert.equal(P.scrubRows(rows, []).length, rows.length); assert.notEqual(P.scrubRows(rows, []), rows, 'a new array');
});
check('state: default on, persisted through the adapter, auto places can be dismissed, manual places added/removed, switch off applies nothing', () => {
  let stored; const ad = {get: () => stored, set: v => { stored = JSON.parse(JSON.stringify(v)); }};
  P.init(ad); assert.equal(P.info().enabled, true); const ep = [1, 2, 3].flatMap(d => [{...at(0, 0), day: day(d)}, {...at(5, 5), day: day(d)}]);
  assert.equal(P.refreshAuto(ep).length, 1); const id = P.zones()[0].id; P.remove(id); assert.equal(P.zones().length, 0, 'dismissed'); P.refreshAuto(ep); assert.equal(P.zones().length, 0, 'stays dismissed after re-detection');
  const m = P.addManual(A.lat + 0.01, A.lon, 300); assert.equal(P.zones().length, 1); P.init(ad); assert.equal(P.zones().length, 1, 'survives a restart'); P.setEnabled(false); assert.equal(P.zones().length, 0); P.setEnabled(true); P.remove(m.id); assert.equal(P.zones().length, 0);
  assert.equal(P.addManual(NaN, 1), null); assert.equal(P.addManual(A.lat, A.lon, 5).radius, 50, 'radius floor');
});
check('registry: every service names a host, what it receives and when; automatic ones are minimal-precision statements; no analytics host exists', () => {
  assert.ok(P.SERVICES.length >= 5); for (const s of P.SERVICES) { assert.match(s.host, /^[a-z0-9.-]+\.[a-z]{2,}$/); assert.ok(s.name && s.receives && s.when && ['automatic', 'you-open'].includes(s.kind)); }
  assert.equal(new Set(P.SERVICES.map(s => s.host)).size, P.SERVICES.length, 'no duplicate hosts'); assert.ok(!P.SERVICES.some(s => /analytics|telemetry|track|sentry|segment|mixpanel/i.test(s.host + s.name)));
  assert.ok(P.SERVICES.filter(s => s.kind === 'automatic').every(s => /rounded|about|tiles|never/i.test(s.receives)), 'automatic services state their precision'); assert.match(P.NOTE, /no analytics/i);
});
console.log(n + ' privacy core checks passed');
