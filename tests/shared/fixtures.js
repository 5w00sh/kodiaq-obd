// SHARED synthetic fixtures (identical copy lives in both Kodiaq Intelligence repos; keep byte-identical).
// Deterministic, no randomness, no real locations/journeys. Same inputs must give the same scores, trends and defect labels in V1 and V2.
const DAY = 86400000, START = Date.UTC(2026, 0, 1);
const MODS = {
  none: () => {},
  impact22: (r, j) => { if (j === 22) { r.vPp = 8; r.jerkMax = 100; } },
  bump22: (r, j) => { if (j === 22) { r.vPp = 6; r.jerkMax = 60; r.speed = 23; } },
  touched: r => { r.touched = true; }, poorGps: r => { r.acc = 60; }, fewSamples: r => { r.n = 2; }, missingV: r => { r.vRms = null; },
  tilt: (r, i) => { if (i % 2) { r.gx = 9.8; r.gz = 0; } }, braking: (r, i) => { r.speed = i % 2 ? 30 : 60; },
};
function surveyRows(i, o = {}) {
  const {speed = 40, rms = .4, offset = 0, reverse = false, drift = 0, length = 600, mod = 'none'} = o, step = speed / 3.6, rows = [];
  for (let j = 0; j * step <= length; j++) {
    const r = {t: START + i * DAY + j * 1000, lat: 51 + (reverse ? length - j * step : j * step) / 111320,
      lon: -1 + (offset + drift * Math.sin(j / 10)) / (111320 * Math.cos(51 * Math.PI / 180)),
      speed, n: 50, vRms: rms * Math.sqrt(speed / 40), acc: 4, rollRms: 2, pitchRms: 2, gx: 0, gy: 0, gz: 9.8, touched: false, vPp: 1, jerkMax: 5};
    MODS[mod](r, j); rows.push(r);
  }
  return rows;
}
const S = (i, o) => ({i, o});
const SCENARIOS = {
  speeds_and_drift: [S(0), S(1, {speed: 60, drift: 2})],
  opposite_directions: [S(0), S(1, {reverse: true})],
  parallel_22m: [S(0), S(1, {offset: 22})],
  same_day_return: [S(0), 'return0'],
  deteriorating: [.2, .25, .65, .85].map((rms, i) => S(i, {rms})),
  improving: [.8, .8, .2, .2].map((rms, i) => S(i, {rms})),
  stable: [.4, .4, .4, .4].map((rms, i) => S(i, {rms})),
  one_disturbed_day: [S(0), S(1), S(2), S(3, {rms: 2})],
  dissimilar_speeds: [S(0, {speed: 30}), S(1, {speed: 30}), S(2, {speed: 70}), S(3, {speed: 70})],
  recurring_impact: [S(0, {mod: 'impact22'}), S(1, {mod: 'impact22'})],
  speed_bump: [S(0, {speed: 30, mod: 'bump22'})],
  touched_rows: [S(0, {mod: 'touched'})], poor_gps: [S(0, {mod: 'poorGps'})], few_samples: [S(0, {mod: 'fewSamples'})], missing_vrms: [S(0, {mod: 'missingV'})],
  tilted_phone: [S(0, {mod: 'tilt'})], hard_braking: [S(0, {mod: 'braking'})],
};
function run(model, name) {
  const profiles = SCENARIOS[name].map(x => x === 'return0' ? {...model.profile('0', surveyRows(0)), id: 'return'} : model.profile(String(x.i), surveyRows(x.i, x.o)));
  const segs = model.combine(profiles);
  return {segments: segs.map(s => ({dir: s.dir, count: s.count, score: s.score == null ? null : Math.round(s.score * 10) / 10, trend: s.trend, delta: s.delta, confidence: s.confidence,
      defects: [...s.defects].sort(), metres: Math.round(s.metres)})).sort((a, b) => a.dir - b.dir || b.metres - a.metres || (a.score ?? -1) - (b.score ?? -1) || a.count - b.count || a.trend.localeCompare(b.trend)),
    uniqueMetres: Math.round(model.uniqueDistance(segs))};
}
if (typeof module !== 'undefined') module.exports = {SCENARIOS, surveyRows, run};
