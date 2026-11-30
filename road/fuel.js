// Fuel core (V1-first, pure, no DOM/storage). Plain JS so Node tests and Workers can load it. Algorithm version: FUEL_MODEL 1.
// Honesty rules: no invented fuel readings; an estimate is labelled as such; the model ABSTAINS (returns null + reason) unless leave-one-DAY-out validation
// meets explicit gates; correlation is never reported as a causal saving; CO2 needs a caller-supplied, sourced emissions factor.
const FuelCore = (() => {
  const UK_GALLON_L = 4.54609, MILE_KM = 1.609344;
  const mpgUk = (km, litres) => litres > 0 && km > 0 ? (km / MILE_KM) / (litres / UK_GALLON_L) : null;
  const lPer100 = (km, litres) => km > 0 && litres >= 0 ? litres / km * 100 : null;
  const mpgFromLPer100 = x => x > 0 ? 100 / x / MILE_KM * UK_GALLON_L : null;
  const cost = (litres, pencePerLitre) => Number.isFinite(litres) && Number.isFinite(pencePerLitre) ? litres * pencePerLitre / 100 : null;
  // factor = {kgPerLitre, source}: the caller must state where the number comes from. No default on purpose.
  const co2Kg = (litres, factor) => factor && Number.isFinite(factor.kgPerLitre) && factor.source ? {kg: litres * factor.kgPerLitre, source: factor.source} : null;

  // samples: [{t (ms), lph (L/h or null), speed (km/h or null), src: 'obd'|'estimate'}], any order. Trapezoid over consecutive pairs closer than maxGap.
  // Intervals with a missing flow or speed are skipped and counted (never filled in).
  function integrate(samples, {maxGapMs = 5000, stillKmh = 2} = {}) {
    const s = samples.filter(x => Number.isFinite(x.t)).slice().sort((a, b) => a.t - b.t);
    const r = {litres: 0, km: 0, movingLitres: 0, movingKm: 0, stationaryLitres: 0, stationaryS: 0, usedS: 0, elapsedS: s.length > 1 ? (s.at(-1).t - s[0].t) / 1000 : 0, skippedS: 0, estimated: false, n: s.length};
    for (let i = 1; i < s.length; i++) {
      const a = s[i - 1], b = s[i], dt = (b.t - a.t) / 1000;
      if (dt <= 0 || b.t - a.t > maxGapMs || ![a.lph, b.lph, a.speed, b.speed].every(Number.isFinite)) { r.skippedS += Math.max(0, dt); continue; }
      const L = (a.lph + b.lph) / 2 * dt / 3600, km = (a.speed + b.speed) / 2 * dt / 3600, still = a.speed < stillKmh && b.speed < stillKmh;
      r.usedS += dt; r.litres += L; r.km += km;
      if (still) { r.stationaryLitres += L; r.stationaryS += dt; } else { r.movingLitres += L; r.movingKm += km; }
      if (a.src === 'estimate' || b.src === 'estimate') r.estimated = true;
    }
    r.coverage = r.elapsedS > 0 ? r.usedS / r.elapsedS : 0;
    r.lPer100Moving = lPer100(r.movingKm, r.movingLitres);        // stationary fuel is reported separately, never folded into per-distance economy
    return r;
  }

  // Windows for the model: {day, kmh, aPos (m/s2 mean positive accel), grade (fraction), lPer100, coldStart, regen}. Cold-start and regen windows are EXCLUDED from the base model and counted.
  const features = w => [1 / Math.max(w.kmh, 5), 1, w.kmh * w.kmh / 1e4, w.grade, w.aPos];
  function solve(A, y, ridge) {                                     // normal equations with a small ridge, Gauss-Jordan
    const k = A[0].length, M = Array.from({length: k}, (_, i) => Array.from({length: k + 1}, (_, j) => 0));
    for (let r = 0; r < A.length; r++) for (let i = 0; i < k; i++) { for (let j = 0; j < k; j++) M[i][j] += A[r][i] * A[r][j]; M[i][k] += A[r][i] * y[r]; }
    for (let i = 0; i < k; i++) M[i][i] += ridge;
    for (let i = 0; i < k; i++) {
      let p = i; for (let r = i + 1; r < k; r++) if (Math.abs(M[r][i]) > Math.abs(M[p][i])) p = r;
      if (Math.abs(M[p][i]) < 1e-12) return null;
      [M[i], M[p]] = [M[p], M[i]];
      for (let r = 0; r < k; r++) if (r !== i) { const f = M[r][i] / M[i][i]; for (let c = i; c <= k; c++) M[r][c] -= f * M[i][c]; }
    }
    return M.map((row, i) => row[k] / row[i]);
  }
  const dot = (a, b) => a.reduce((s, v, i) => s + v * b[i], 0);
  const quantile = (v, q) => { const a = v.slice().sort((x, y) => x - y); return a.length ? a[Math.min(a.length - 1, Math.floor(q * a.length))] : null; };
  const GATES = {minWindows: 200, minDays: 5, maxMape: 0.15, ridge: 1e-6, interval: 0.8};

  function fit(windows, gates = {}) {
    const g = {...GATES, ...gates};
    const used = windows.filter(w => !w.coldStart && !w.regen && Number.isFinite(w.lPer100) && Number.isFinite(w.kmh) && w.kmh >= 5);
    const excluded = {coldStart: windows.filter(w => w.coldStart).length, regen: windows.filter(w => w.regen && !w.coldStart).length, invalid: windows.length - used.length - windows.filter(w => w.coldStart || w.regen).length};
    const days = [...new Set(used.map(w => w.day))].sort();
    const base = {version: 1, n: used.length, days: days.length, excluded, gates: g, model: null, abstain: null, cv: null};
    if (used.length < g.minWindows) return {...base, abstain: `only ${used.length} usable windows (need ${g.minWindows})`};
    if (days.length < g.minDays) return {...base, abstain: `only ${days.length} independent days (need ${g.minDays})`};
    // leave-one-DAY-out: a whole day is held out so same-journey windows can never leak into training
    const resid = [], ape = [];
    for (const day of days) {
      const train = used.filter(w => w.day !== day), test = used.filter(w => w.day === day);
      const beta = solve(train.map(features), train.map(w => w.lPer100), g.ridge);
      if (!beta) return {...base, abstain: 'degenerate training data (cannot fit)'};
      for (const w of test) { const e = w.lPer100 - dot(features(w), beta); resid.push(e); ape.push(Math.abs(e) / w.lPer100); }
    }
    const mape = ape.reduce((a, b) => a + b, 0) / ape.length, rmse = Math.sqrt(resid.reduce((a, b) => a + b * b, 0) / resid.length);
    const lo = quantile(resid, (1 - g.interval) / 2), hi = quantile(resid, 1 - (1 - g.interval) / 2);
    const cv = {folds: days.length, mape, rmse, residLo: lo, residHi: hi, interval: g.interval};
    const beta = solve(used.map(features), used.map(w => w.lPer100), g.ridge);
    if (mape > g.maxMape) return {...base, cv, abstain: `held-out error too high (MAPE ${(mape * 100).toFixed(1)}% > ${(g.maxMape * 100).toFixed(0)}%)`};
    return {...base, cv, model: {beta}};
  }
  // Build model windows from recorded 1 Hz road rows (rows may carry optional fuel fields: lph = RAW OBD fuel rate L/h, fcal = pump-calibration factor applied here,
  // fsrc = source label, coolant C, regen flag, alt m). Non-overlapping ~windowS windows of consecutive rows. A window is SKIPPED (and counted, never filled in) when
  // any row lacks fuel or speed, a gap exceeds maxGapMs, altitude is unavailable / the window is too short for a gradient, or coolant is unknown.
  function windowsFromRows(rows, {windowS = 30, minRows = 24, maxGapMs = 2500, coldC = 70, minGradeM = 150} = {}) {
    const r = rows.filter(x => Number.isFinite(x.t)).slice().sort((a, b) => a.t - b.t), windows = [], skipped = {noFuel: 0, short: 0, noGrade: 0, noCoolant: 0, estimated: 0};
    let i = 0;
    while (i < r.length) {
      const win = [r[i]]; let j = i + 1;
      while (j < r.length && r[j].t - r[j - 1].t <= maxGapMs && r[j].t - r[i].t < windowS * 1000) { win.push(r[j]); j++; }
      i = j;
      if (win.length < minRows) { skipped.short++; continue; }
      if (!win.every(x => Number.isFinite(x.lph) && Number.isFinite(x.speed))) { skipped.noFuel++; continue; }
      if (win.some(x => !x.fsrc || !x.fsrc.startsWith('obd-'))) { skipped.estimated++; continue; }          // only OBD-measured fuel (fsrc 'obd-*') trains the model; estimates and unlabelled values are never mixed in
      const it = integrate(win.map(x => ({t: x.t, lph: x.lph * (Number.isFinite(x.fcal) ? x.fcal : 1), speed: x.speed, src: 'obd'})));
      if (!(it.movingKm > 0) || it.coverage < 0.9) { skipped.short++; continue; }
      const a0 = win.find(x => Number.isFinite(x.alt)), a1 = [...win].reverse().find(x => Number.isFinite(x.alt));
      if (!a0 || !a1 || it.km * 1000 < minGradeM) { skipped.noGrade++; continue; }
      if (!win.every(x => Number.isFinite(x.coolant))) { skipped.noCoolant++; continue; }
      let up = 0; for (let k = 1; k < win.length; k++) up += Math.max(0, (win[k].speed - win[k - 1].speed) / 3.6 / ((win[k].t - win[k - 1].t) / 1000));
      windows.push({day: new Date(win[0].t).toISOString().slice(0, 10), t0: win[0].t, n: win.length, kmh: it.km / (it.usedS / 3600), aPos: up / (win.length - 1),
        grade: (a1.alt - a0.alt) / (it.km * 1000), lPer100: lPer100(it.km, it.litres), coldStart: win.some(x => x.coolant < coldC), regen: win.some(x => x.regen)});
    }
    return {windows, skipped};
  }
  // route: [{km, kmh, grade, aPos}] legs. Returns litres with an empirical interval from held-out residuals, or null + reason. Interval is per-leg-sum (conservative: residuals fully correlated).
  function predict(fitResult, route) {
    if (!fitResult || !fitResult.model) return {litres: null, abstain: fitResult ? fitResult.abstain : 'no model'};
    const {beta} = fitResult.model, {residLo, residHi} = fitResult.cv;
    let litres = 0, lo = 0, hi = 0;
    for (const leg of route) {
      const per = Math.max(0, dot(features(leg), beta)), L = per * leg.km / 100;
      litres += L; lo += Math.max(0, per + residLo) * leg.km / 100; hi += Math.max(0, per + residHi) * leg.km / 100;
    }
    return {litres, lo, hi, interval: fitResult.cv.interval, n: fitResult.n, days: fitResult.days, mape: fitResult.cv.mape, model: 'FUEL_MODEL 1', note: 'Prediction from this vehicle\'s own measured history; not a causal estimate.'};
  }
  // Compare an actual measured journey with its prediction (continuous accuracy tracking). Returns signed error and whether the actual fell inside the interval.
  function compare(pred, actualLitres) {
    if (!pred || pred.litres == null || !Number.isFinite(actualLitres) || actualLitres <= 0) return null;
    return {errL: actualLitres - pred.litres, errPct: (actualLitres - pred.litres) / actualLitres * 100, inside: actualLitres >= pred.lo && actualLitres <= pred.hi};
  }
  return {UK_GALLON_L, MILE_KM, mpgUk, lPer100, mpgFromLPer100, cost, co2Kg, integrate, windowsFromRows, fit, predict, compare, GATES, features};
})();
if (typeof module !== 'undefined') module.exports = FuelCore;
