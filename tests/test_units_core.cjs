// Pure units tests (Node). Conversion accuracy against independently stated reference values, round trips, UK gallon (never US), persistence adapter, no mutation.
const assert = require('node:assert/strict'), U = require('../road/units.js');
let n = 0; const check = (name, fn) => { fn(); n++; console.log('PASS ' + name); };
const near = (a, b, tol, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg || ''} ${a} vs ${b}`);
check('exact constants: 1 mile = 1.609344 km, 1 ft = 0.3048 m, UK gallon = 4.54609 L (US gallon 3.78541 L is NOT used)', () => {
  assert.equal(U.KM_PER_MILE, 1.609344); assert.equal(U.M_PER_FT, 0.3048); assert.equal(U.L_PER_UK_GALLON, 4.54609); assert.notEqual(U.L_PER_UK_GALLON, 3.785411784);
  near(U.LKM_TO_MPG, 282.481, 0.001);
});
check('distance & speed reference values', () => {
  near(U.distance(160.9344, 'imperial'), 100, 1e-9); near(U.distance(10, 'metric'), 10, 0); near(U.speed(112.6541, 'imperial'), 70, 1e-4); near(U.speed(48.28032, 'imperial'), 30, 1e-9); near(U.speed(100, 'metric'), 100, 0);
});
check('fuel economy: 5 L/100 km = 56.5 UK mpg (a US-gallon conversion would give 47.0); 282.481/mpg inverts exactly; metric shows L/100 km unchanged', () => {
  near(U.economy(5, 'imperial'), 56.496, 0.001); assert.ok(Math.abs(U.economy(5, 'imperial') - 47.04) > 5, 'not the US-gallon value');
  near(U.toLPer100(U.economy(7.3, 'imperial'), 'imperial'), 7.3, 1e-9); assert.equal(U.economy(7.3, 'metric'), 7.3);
  for (const L of [3.2, 5, 7.3, 11.9]) near(U.economy(L, 'imperial'), (100 / 1.609344) / (L / 4.54609), 1e-9, 'first principles: miles per 100 km / imperial gallons per 100 km');
  assert.equal(U.economy(0, 'imperial'), null); assert.equal(U.economy(null, 'metric'), null);
});
check('cost per distance: GBP/km <-> GBP/mile', () => {
  near(U.costPerDistance(0.10, 'imperial'), 0.1609344, 1e-9); near(U.costPerDistance(0.10, 'metric'), 0.10, 0); near(U.toGbpPerKm(U.costPerDistance(0.137, 'imperial'), 'imperial'), 0.137, 1e-12);
});
check('elevation: metres <-> feet; temperature is degC in both modes', () => {
  near(U.elevation(100, 'imperial'), 328.084, 0.001); near(U.toMetres(U.elevation(18, 'imperial'), 'imperial'), 18, 1e-12); assert.equal(U.fmt.temperature(21.4, {mode: 'imperial'}), '21 °C'); assert.equal(U.fmt.temperature(21.4, {mode: 'metric'}), '21 °C');
});
check('round trips are exact to 1e-9 over a wide range, both directions', () => {
  for (const x of [0.001, 0.5, 1, 12.345, 80, 1234.5]) for (const m of U.MODES) { near(U.toKm(U.distance(x, m), m), x, 1e-9 * Math.max(1, x)); near(U.toKmh(U.speed(x, m), m), x, 1e-9 * Math.max(1, x)); near(U.toMetres(U.elevation(x, m), m), x, 1e-9 * Math.max(1, x)); }
});
check('formatters carry the right unit text in each mode', () => {
  assert.equal(U.fmt.distance(16.09344, {mode: 'imperial'}), '10.0 mi'); assert.equal(U.fmt.distance(16.09344, {mode: 'metric'}), '16.1 km');
  assert.equal(U.fmt.speed(112.65408, {mode: 'imperial'}), '70 mph'); assert.equal(U.fmt.speed(112.65408, {mode: 'metric'}), '113 km/h');
  assert.equal(U.fmt.economy(5, {mode: 'imperial'}), '56.5 mpg'); assert.equal(U.fmt.economy(5, {mode: 'metric'}), '5.0 L/100 km');
  assert.equal(U.fmt.cost(0.1, {mode: 'imperial'}), '£0.16/mile'); assert.equal(U.fmt.cost(0.1, {mode: 'metric'}), '£0.10/km');
  assert.equal(U.fmt.elevation(18, {mode: 'imperial'}), '59 ft'); assert.equal(U.fmt.elevation(18, {mode: 'metric'}), '18 m');
  assert.equal(U.fmt.shortDistance(80, {mode: 'metric'}), '80 m'); assert.equal(U.fmt.shortDistance(80, {mode: 'imperial'}), '262 ft'); assert.equal(U.fmt.shortDistance(2500, {mode: 'metric'}), '2.5 km'); assert.equal(U.fmt.shortDistance(2500, {mode: 'imperial'}), '1.55 mi');
  assert.equal(U.fmt.distance(null, {mode: 'metric'}), '– km'); assert.equal(U.fmt.speed(NaN), '– mph');
});
check('preference: default imperial; init reads the adapter; invalid/absent values fall back; setMode persists and notifies once; unknown mode throws', () => {
  let stored; const adapter = {get: () => stored, set: v => { stored = v; }};
  assert.equal(U.init(adapter), 'imperial'); stored = 'metric'; assert.equal(U.init(adapter), 'metric'); stored = 'banana'; assert.equal(U.init(adapter), 'imperial'); stored = undefined; assert.equal(U.init(adapter), 'imperial');
  const seen = []; const off = U.onChange(m => seen.push(m)); U.setMode('metric'); U.setMode('metric'); U.setMode('imperial'); off(); U.setMode('metric');
  assert.deepEqual(seen, ['metric', 'imperial']); assert.equal(stored, 'metric'); assert.throws(() => U.setMode('us'));
  assert.equal(U.fmt.distance(16.09344), '16.1 km', 'default mode follows the current preference');
});
check('conversions never mutate their inputs (canonical data stays canonical)', () => {
  const rows = Object.freeze({speed: Object.freeze([50, 80]), alt: 100}); U.speed(rows.speed[0], 'imperial'); U.elevation(rows.alt, 'imperial'); assert.deepEqual(rows.speed, [50, 80]);
});
console.log(n + ' units core checks passed');
