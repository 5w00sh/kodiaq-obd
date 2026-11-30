// SHARED synthetic fuel fixtures (keep byte-identical in V1 and V2). Deterministic: a tiny LCG, no real journeys.
function lcg(seed) { let s = seed >>> 0; return () => ((s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296); }
// "True" vehicle: L/100km = 38/v + 3.2 + 0.9*(v/100)^2*... shaped U-curve, +9 per 1.0 grade (fraction), +0.8 per m/s2 positive accel. Cold start +40%, regen +60%.
const truth = w => 38 / Math.max(w.kmh, 5) * 10 + 3.0 + 2.2 * (w.kmh / 100) ** 2 + 9 * w.grade + 0.8 * w.aPos;
function windows({days = 8, perDay = 40, noise = 0.15, seed = 7, coldFrac = 0.1, regenFrac = 0.05} = {}) {
  const r = lcg(seed), out = [];
  for (let d = 0; d < days; d++) for (let i = 0; i < perDay; i++) {
    const w = {day: '2026-02-' + String(d + 1).padStart(2, '0'), kmh: 20 + r() * 100, grade: (r() - 0.5) * 0.08, aPos: r() * 0.6, coldStart: r() < coldFrac, regen: r() < regenFrac};
    let L = truth(w) * (1 + (r() - 0.5) * 2 * noise / 3);
    if (w.coldStart) L *= 1.4; else if (w.regen) L *= 1.6;
    out.push({...w, lPer100: L});
  }
  return out;
}
const ROUTES = {
  short_fast:  [{km: 10, kmh: 90, grade: 0.01, aPos: 0.1}, {km: 2, kmh: 40, grade: 0, aPos: 0.3}],
  longer_smooth: [{km: 12, kmh: 70, grade: 0, aPos: 0.1}, {km: 3, kmh: 50, grade: 0, aPos: 0.2}],
  hilly_short: [{km: 9, kmh: 60, grade: 0.04, aPos: 0.2}],
};
if (typeof module !== 'undefined') module.exports = {windows, truth, ROUTES, lcg};
