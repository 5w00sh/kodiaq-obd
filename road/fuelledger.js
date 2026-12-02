// Fuel ledger (V1-first, pure, no DOM/storage). Plain JS so Node tests and Workers can load it. FUEL_LEDGER model 1.
// A fill-up record describes a REFUEL EVENT, not a car: when, how much (quantity + unit), what it cost, whether the tank was filled, the odometer, and OPTIONALLY the
// evidence a particular data source (here an OBD adapter) had at that moment (record.obd). Nothing here knows about a make, a model, OBD or a powertrain, so the same
// ledger can later serve phone-only logging, several vehicles (vehicleId), petrol, hybrids or other fuels (fuelType, unit).
// Honesty rules: a gauge estimate is never an exact measurement and never calibrates anything; calibration is always RECOMPUTED from the ledger (never incremented), so
// editing or deleting an entry cannot double-count it; with too little valid evidence the existing calibration is returned unchanged.
const FuelLedger = (() => {
  const SCHEMA = 1, MILE_KM = 1.609344, GAL_L = 4.54609;
  const MIN_CAL_MILES = 50, MIN_CAL_OBD_L = 2, RATIO_MIN = 0.5, RATIO_MAX = 2.0, FULL_GAUGE_PCT = 92;
  const fin = x => typeof x === 'number' && Number.isFinite(x);
  const r2 = x => Math.round(x * 100 + 1e-7) / 100, r3 = x => Math.round(x * 1000 + 1e-7) / 1000;

  // "54.26", "54,26" (comma keyboards), "54." -> number rounded to dp; anything else -> NaN. Empty -> NaN (callers decide whether empty is allowed).
  function parseDecimal(text, dp = 2) {
    const t = String(text == null ? '' : text).trim().replace(',', '.');
    if (!/^(\d{1,5}(\.\d*)?|\.\d+)$/.test(t)) return NaN;
    const f = Math.pow(10, dp); return Math.round(parseFloat(t) * f + 1e-7) / f;
  }

  // ---- money: advertised price, discount received, amount paid, effective price are four different things ----
  // inp: {litres, price (advertised £/L), discPpl (pence off per litre), discFixed (£ off the whole fill), total (the receipt total, or null = calculate)}
  // The discount is applied exactly once: either it produces the calculated total, or (when the receipt total is given) the receipt total simply wins and the discount shown is
  // what the receipt implies (gross - paid). Entering both can never take the discount off twice.
  function derive(inp) {
    const L = fin(inp.litres) && inp.litres > 0 ? r2(inp.litres) : null, price = fin(inp.price) && inp.price > 0 ? r3(inp.price) : null;
    const dP = fin(inp.discPpl) && inp.discPpl > 0 ? inp.discPpl : 0, dF = fin(inp.discFixed) && inp.discFixed > 0 ? r2(inp.discFixed) : 0;
    const out = {litres: L, advertised: price, gross: null, discPplAmt: 0, discFixedAmt: dF, calcTotal: null, paid: null, overridden: false, roundingDiff: 0,
      discount: 0, effective: null, warn: []};
    if (L == null) return out;
    out.discPplAmt = dP ? r2(L * dP / 100) : 0;
    if (price != null) {
      out.gross = r2(L * price);
      out.calcTotal = Math.max(0, r2(out.gross - out.discPplAmt - dF));
    }
    const given = fin(inp.total) && inp.total >= 0 ? r2(inp.total) : null;
    if (given != null) {
      out.paid = given; out.overridden = out.calcTotal != null && given !== out.calcTotal;
      out.roundingDiff = out.calcTotal != null ? r2(given - out.calcTotal) : 0;
      if (out.overridden && Math.abs(out.roundingDiff) > 0.05 && (dP || dF)) out.warn.push('Receipt total differs from price minus discount by £' + Math.abs(out.roundingDiff).toFixed(2) + ' (the receipt total is used)');
    } else out.paid = out.calcTotal;
    if (out.paid != null) {
      out.effective = out.paid / L;                                              // full precision; shown to 3 dp
      out.discount = out.gross != null ? Math.max(0, r2(out.gross - out.paid)) : 0;
    } else out.discount = r2(out.discPplAmt + dF);
    return out;
  }

  // ---- records ----
  const uid = () => 'f' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  // f: raw form values (numbers or null; t = ISO string). ctx: {id, source, detectedId, obd, tKnown, now}. -> {ok, errors, entry}
  function build(f, ctx = {}) {
    const errors = [], e = {v: SCHEMA, id: ctx.id || uid(), vehicleId: ctx.vehicleId || 'default', fuelType: f.fuelType || ctx.fuelType || 'diesel', unit: 'L',
      source: ctx.source || 'manual', detectedId: ctx.detectedId || null};
    const t = Date.parse(f.t); if (isNaN(t)) errors.push('Date and time'); else if (t > (ctx.now || Date.now()) + 3600000) errors.push('Date and time (in the future)');
    e.t = isNaN(t) ? null : new Date(t).toISOString(); e.tKnown = ctx.tKnown !== false;
    if (!(fin(f.litres) && f.litres >= 1 && f.litres <= 500)) errors.push('Litres (1 to 500)'); e.litres = fin(f.litres) ? r2(f.litres) : null; e.confirmed = true;
    e.price = fin(f.price) ? r3(f.price) : null; if (e.price != null && !(e.price >= 0.2 && e.price <= 10)) errors.push('Price per litre (£0.20 to £10)');
    e.discPpl = fin(f.discPpl) && f.discPpl > 0 ? Math.round(f.discPpl * 100) / 100 : null; if (e.discPpl != null && e.discPpl >= 1000) errors.push('Discount (pence per litre)');
    e.discFixed = fin(f.discFixed) && f.discFixed > 0 ? r2(f.discFixed) : null;
    const d = derive({litres: e.litres, price: e.price, discPpl: e.discPpl, discFixed: e.discFixed, total: f.total});
    e.total = fin(f.total) && (d.calcTotal == null || r2(f.total) !== d.calcTotal) ? r2(f.total) : null;   // stored only when the receipt differs from (or replaces) the calculation
    if (fin(f.total) && !(f.total >= 0 && f.total <= 5000)) errors.push('Total paid');
    e.full = f.full !== false; e.odoKm = fin(f.odoKm) && f.odoKm >= 0 ? Math.round(f.odoKm * 10) / 10 : null;
    e.station = String(f.station || '').trim().slice(0, 80); e.notes = String(f.notes || '').trim().slice(0, 300);
    e.obd = ctx.obd || null;                                                        // evidence from a data source, optional: {cumKm, cumL, approx}
    e.created = ctx.created || new Date(ctx.now || Date.now()).toISOString(); e.edited = ctx.created ? new Date(ctx.now || Date.now()).toISOString() : null;
    return {ok: errors.length === 0, errors, entry: e};
  }
  const money = e => derive({litres: e.litres, price: e.price, discPpl: e.discPpl, discFixed: e.discFixed, total: e.total});
  const byTime = (a, b) => (Date.parse(a.t) - Date.parse(b.t)) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  const sorted = entries => entries.slice().sort(byTime);
  const upsert = (entries, entry) => { const i = entries.findIndex(x => x.id === entry.id); const out = entries.slice(); if (i >= 0) out[i] = entry; else out.push(entry); return out; };
  const remove = (entries, id) => entries.filter(x => x.id !== id);
  const forDetection = (entries, did) => entries.find(x => x.detectedId === did) || null;      // one detected fill-up = at most ONE ledger record (no duplicates)
  const pendingDetections = (auto, entries) => (auto || []).filter(a => !a.dismissed && !forDetection(entries, a.date));
  const isFullGauge = d => d.after >= FULL_GAUGE_PCT;

  // ---- full-to-full periods ----
  // entries: confirmed receipts. detections: detected fill-ups with NO receipt yet (a gauge estimate: never a measurement, but it breaks a period it falls inside).
  // A period runs from one FULL tank to the next FULL tank; every fill between them (partials) adds to the litres used. Any unreceipted fill inside invalidates it.
  function periods(entries, detections = []) {
    const items = [];
    for (const e of entries) items.push({id: e.id, t: Date.parse(e.t), litres: e.litres, full: !!e.full, obd: e.obd || null, odo: fin(e.odoKm) ? e.odoKm : null, unknown: false, e});
    for (const d of detections) items.push({id: 'det:' + d.date, t: Date.parse(d.date), litres: null, full: isFullGauge(d), obd: d.obd || null, odo: null, unknown: true});
    items.sort((a, b) => (a.t - b.t) || (a.id < b.id ? -1 : 1));
    const out = []; let A = null, sum = 0, bad = null, n = 0;
    for (const it of items) {
      if (!A) { if (it.full) { A = it; sum = 0; bad = null; n = 0; } continue; }
      if (!it.full) { if (it.unknown || it.litres == null) bad = bad || 'a fill-up in between has no receipt yet'; else { sum += it.litres; n++; } continue; }
      const p = {fromId: A.id, toId: it.id, fromT: A.t, toT: it.t, fills: n + 1, fuelL: null, km: null, kmSrc: null, miles: null, obdKm: null, obdL: null, ratio: null, mpg: null, mpgOk: false, calOk: false, why: null};
      let why = bad; if (!why && (it.unknown || it.litres == null)) why = 'this fill-up has no receipt yet';
      if (!why) {
        p.fuelL = r2(sum + it.litres);
        if (A.obd && it.obd && fin(A.obd.cumKm) && fin(it.obd.cumKm)) { p.obdKm = it.obd.cumKm - A.obd.cumKm; if (fin(A.obd.cumL) && fin(it.obd.cumL)) p.obdL = it.obd.cumL - A.obd.cumL; }
        if (A.odo != null && it.odo != null && it.odo > A.odo) { p.km = it.odo - A.odo; p.kmSrc = 'odometer'; }
        else if (p.obdKm != null && p.obdKm > 0) { p.km = p.obdKm; p.kmSrc = 'obd'; }
        if (p.km == null) why = 'no distance recorded between these two fills';
      }
      if (!why) {
        p.miles = p.km / MILE_KM; p.lPer100 = p.km > 0.05 ? p.fuelL / p.km * 100 : null;      // canonical figures: km and litres per 100 km (miles and mpg are derived for display)
        if (p.miles < MIN_CAL_MILES) why = 'under ' + MIN_CAL_MILES + ' miles';
        else { p.mpgOk = true; p.mpg = p.miles / (p.fuelL / GAL_L); }
      }
      if (why && !p.mpgOk) p.why = why;
      if (p.mpgOk && p.obdL != null && p.obdKm != null) {
        if (!(p.obdL > MIN_CAL_OBD_L && p.obdKm / MILE_KM >= MIN_CAL_MILES)) p.why = 'not enough OBD data over this tank';
        else { p.ratio = p.fuelL / p.obdL; if (p.ratio < RATIO_MIN || p.ratio > RATIO_MAX) p.why = 'receipt and OBD disagree too much to trust'; else p.calOk = true; }
      } else if (p.mpgOk) p.why = 'no OBD data over this tank (economy only)';
      out.push(p); A = it; sum = 0; bad = null; n = 0;
    }
    return out;
  }

  // ---- calibration: a chain over the valid periods, recomputed from calBase every time ----
  function calibrate(ps, calBase) {
    let cal = calBase; const used = [];
    for (const p of ps) if (p.calOk) { const before = cal; cal = Math.abs(p.ratio - cal) > 0.5 ? p.ratio : (cal * 0.5 + p.ratio * 0.5); used.push({...p, calBefore: before, calAfter: cal}); }
    const n = used.length, ratios = used.map(u => u.ratio), mean = n ? ratios.reduce((a, b) => a + b, 0) / n : null;
    const spread = n >= 2 ? Math.sqrt(ratios.reduce((a, r) => a + (r - mean) * (r - mean), 0) / n) / mean : null;
    const level = n === 0 ? 'none' : n === 1 ? 'low' : n === 2 ? (spread < 0.08 ? 'medium' : 'low') : (spread < 0.05 ? 'high' : spread < 0.1 ? 'medium' : 'low');
    const errs = used.map(u => (u.obdL * cal - u.fuelL) / u.fuelL), rawErrs = used.map(u => (u.obdL - u.fuelL) / u.fuelL);
    const mae = a => a.length ? a.reduce((s, x) => s + Math.abs(x), 0) / a.length : null;
    return {cal, base: calBase, used, n, spread, level, miles: used.reduce((a, u) => a + u.miles, 0), calibratedError: mae(errs), rawError: mae(rawErrs)};
  }

  // ---- history, costs and statistics ----
  // Price a journey at the time it happened. Never today's price: a saved ppl wins, else the latest purchase before it, else unknown (null).
  function priceAt(entries, tMs) {
    let best = null;
    for (const e of entries) { const t = Date.parse(e.t); if (!(t <= tMs)) continue; const m = money(e); if (m.effective == null) continue; if (!best || t >= best.t) best = {t, effective: m.effective, advertised: m.advertised}; }
    return best;
  }
  function tripPrice(trip, entries) {
    if (trip && fin(trip.ppl) && trip.ppl > 0) return {ppl: trip.ppl, src: trip.pplSrc || 'saved', estimated: true};
    const p = trip ? priceAt(entries, Date.parse(trip.date)) : null;
    return p ? {ppl: p.effective, src: 'fill', estimated: true} : null;
  }
  // the price to stamp on a journey when it is saved: the effective price of the newest purchase, else the advertised price setting
  function stampPrice(entries, settingPrice, nowMs) {
    const p = priceAt(entries, nowMs);
    return p ? {ppl: r3(p.effective), pplSrc: 'fill'} : fin(settingPrice) && settingPrice > 0 ? {ppl: r3(settingPrice), pplSrc: 'setting'} : {ppl: null, pplSrc: null};
  }
  function stats(entries, detections, calBase) {
    const all = sorted(entries), es = all.filter(e => fin(e.litres)), ms = es.map(e => ({e, m: money(e)}));      // anchors (no litres) only mark a full tank; they are never counted as fill-ups
    const litres = es.reduce((a, e) => a + (e.litres || 0), 0), priced = ms.filter(x => x.m.paid != null);
    const paid = priced.reduce((a, x) => a + x.m.paid, 0), pricedL = priced.reduce((a, x) => a + x.e.litres, 0);
    const monthly = {}; for (const x of priced) { const k = x.e.t.slice(0, 7); const o = monthly[k] || (monthly[k] = {month: k, paid: 0, litres: 0, n: 0}); o.paid += x.m.paid; o.litres += x.e.litres; o.n++; }
    const ps = periods(all, pendingDetections(detections, all)), cal = calibrate(ps, calBase), ok = ps.filter(p => p.mpgOk);
    const okMiles = ok.reduce((a, p) => a + p.miles, 0), okL = ok.reduce((a, p) => a + p.fuelL, 0);
    const okCost = ok.map(p => { const seg = es.filter(e => Date.parse(e.t) > p.fromT && Date.parse(e.t) <= p.toT); const mm = seg.map(money); return mm.every(m => m.paid != null) ? mm.reduce((a, m) => a + m.paid, 0) : null; });
    const costKnown = ok.length && okCost.every(c => c != null);
    return {count: es.length, litres, paid: priced.length ? r2(paid) : null, pricedCount: priced.length, unpricedCount: es.length - priced.length,
      discount: r2(ms.reduce((a, x) => a + x.m.discount, 0)), avgEffective: pricedL > 0 ? paid / pricedL : null,
      monthly: Object.values(monthly).sort((a, b) => a.month < b.month ? -1 : 1).map(o => ({...o, paid: r2(o.paid)})),
      priceHistory: ms.filter(x => x.m.advertised != null || x.m.effective != null).map(x => ({t: x.e.t, advertised: x.m.advertised, effective: x.m.effective})),
      lastAdvertised: (ms.filter(x => x.m.advertised != null).pop() || {m: {}}).m.advertised || null,
      periods: ps, fullToFull: ok.length ? {n: ok.length, miles: okMiles, litres: okL, mpg: okMiles / (okL / GAL_L), kmSrc: ok.every(p => p.kmSrc === 'odometer') ? 'odometer' : 'mixed'} : null,
      costPerMile: costKnown && okMiles > 0 ? okCost.reduce((a, c) => a + c, 0) / okMiles : null, calibration: cal};
  }

  // ---- migration: existing records are copied, never altered. fills = legacy brim history, autoFills = detected fill-ups, sinceFill = raw OBD since the last brim ----
  function migrate({fills = [], autoFills = [], fillStarted = false, sinceFill = null, earliestMs = null, nowMs = Date.now()}) {
    const out = [];
    fills.forEach((f, i) => {
      if (!(fin(f.litres) && f.litres > 0)) return;
      const day = String(f.date || '').slice(0, 10);
      out.push({v: SCHEMA, id: 'legacy-' + i + '-' + day, vehicleId: 'default', fuelType: 'diesel', unit: 'L', source: 'legacy', detectedId: null,
        t: day ? day + 'T12:00:00.000Z' : new Date(nowMs).toISOString(), tKnown: false, litres: r2(f.litres), confirmed: true, price: null, discPpl: null, discFixed: null, total: null,
        full: true, odoKm: null, station: '', notes: '', obd: null, created: new Date(nowMs).toISOString(), edited: null, legacy: {miles: f.miles, mpg: f.mpg, km: f.km}});
    });
    for (const a of autoFills) {
      if (!(fin(a.receipt) && a.receipt > 0)) continue;
      const day = String(a.date).slice(0, 10), m = out.find(x => x.source === 'legacy' && !x.detectedId && x.t.slice(0, 10) === day && Math.abs(x.litres - a.receipt) < 0.011);
      if (m) { m.detectedId = a.date; m.t = new Date(a.date).toISOString(); m.tKnown = true; if (a.cum) m.obd = a.cum; continue; }
      out.push({v: SCHEMA, id: 'det-' + a.date, vehicleId: 'default', fuelType: 'diesel', unit: 'L', source: 'detected', detectedId: a.date, t: new Date(a.date).toISOString(), tKnown: true,
        litres: r2(a.receipt), confirmed: true, price: null, discPpl: null, discFixed: null, total: null, full: isFullGauge(a), odoKm: null, station: '', notes: '', obd: a.cum || null,
        created: new Date(nowMs).toISOString(), edited: null});
    }
    out.sort(byTime);
    // the distance counter is a running total of raw OBD km/litres: the last full fill so far is where it was zero (sinceFill was reset there)
    const lastFull = [...out].reverse().find(x => x.full);
    if (lastFull && fillStarted && sinceFill) lastFull.obd = {cumKm: 0, cumL: 0, approx: false};
    else if (fillStarted && !lastFull) {
      const t0 = Math.min(earliestMs == null ? nowMs : earliestMs, out.length ? Date.parse(out[0].t) : nowMs) - 1000;
      out.unshift({v: SCHEMA, id: 'start-anchor', vehicleId: 'default', fuelType: 'diesel', unit: 'L', source: 'start', detectedId: null, t: new Date(t0).toISOString(), tKnown: false,
        litres: null, confirmed: false, price: null, discPpl: null, discFixed: null, total: null, full: true, odoKm: null, station: '', notes: '', obd: {cumKm: 0, cumL: 0, approx: false},
        created: new Date(nowMs).toISOString(), edited: null});
    }
    return out;
  }

  return {SCHEMA, MILE_KM, GAL_L, FULL_GAUGE_PCT, parseDecimal, derive, build, money, sorted, upsert, remove, forDetection, pendingDetections, isFullGauge,
    periods, calibrate, priceAt, tripPrice, stampPrice, stats, migrate, r2, r3};
})();
if (typeof module !== 'undefined' && module.exports) module.exports = FuelLedger;
