// JourneyRecorder (v6.7.5b): deterministic core tests, virtual clock, fault-injecting store. Evidence class: SYNTHETIC.
const J = require('../road/journey.js'); let fail = 0, checks = 0;
const ok = (c, m) => { checks++; console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) fail++; };
const near = (a, b, tol) => Math.abs(a - b) <= tol;
const T0 = Date.UTC(2026, 5, 1, 8, 0, 0), M_PER_DEG = 111195;
function car(opts = {}) {
  let t = T0; const store = opts.store || J.memoryStore(), events = [];
  const rec = J.create({now: () => t, store, config: opts.config, onEvent: e => events.push(e), phoneStart: opts.phoneStart});
  let lat = 51.5, lon = -2.5, m = 0;
  const w = {rec, store, events, get t() { return t; }, set t(v) { t = v; }, km: () => m / 1000,
    // drive `secs` seconds at kmh; gps: send fixes; obd: send OBD samples (lph L/h or null; speed from the OBD); both at 1 Hz
    async drive(secs, kmh, o = {}) {
      for (let i = 0; i < secs; i++) {
        t += 1000; const v = kmh / 3.6; lat += v / M_PER_DEG; m += v;
        if (o.gps !== false) rec.fix({t, lat, lon, acc: 8, speed: v});
        if (o.obd) rec.obd({t, speedKmh: o.obdKmh != null ? o.obdKmh : kmh, rpm: o.rpm != null ? o.rpm : (kmh > 0 ? 1800 : 800), lph: o.lph === undefined ? 3 : o.lph, valid: true});
        rec.tick(t); await new Promise(r => setImmediate(r));      // one event-loop turn per second, as in the browser: queued writes complete between ticks
      }
    },
    idle(secs, o = {}) { return w.drive(secs, 0, o); }, gone(secs) { t += secs * 1000; }};
  return w;
}
(async () => {
  // 1. A journey starts from the phone alone; no adapter at any point
  { const c = car(); await c.drive(300, 54); await c.rec.flush(true);
    const s = c.rec.live();
    ok(c.rec.active && s.phoneOnly && s.obdSeconds === 0, '1 journey starts without an adapter and is recorded phone-only');
    ok(near(s.distKm, c.km(), c.km() * 0.03), `1 phone-only distance matches the truth (${s.distKm} vs ${c.km().toFixed(3)} km)`);
    ok(s.fuel.litres === 0 && s.fuel.lPer100 === null && s.fuel.source === null, '1 no fuel is invented without OBD');
    ok(c.events[0].type === 'start' && c.events[0].why === 'movement', '1 the start is attributed to movement'); }
  // 2. recording begins within seconds of movement (nothing waits five minutes); the first fixes are not lost
  { const c = car(); await c.drive(12, 54);
    ok(c.rec.active && c.rec.live().distKm > 0.1, `2 recording began within 12 s of movement (distance so far ${c.rec.live().distKm} km)`); }
  // 3. a parked phone with a jittering GPS never starts a journey
  { const c = car(); for (let i = 0; i < 600; i++) { c.t += 1000; c.rec.fix({t: c.t, lat: 51.5 + (i % 2) * 2e-6, lon: -2.5, acc: 12, speed: 0.2}); c.rec.tick(c.t); }
    ok(!c.rec.active, '3 GPS jitter while parked starts no journey'); }
  // 4. adapter joins ten minutes in; one id; the earlier part is NOT invented; fuel economy uses compatible coverage only
  { const c = car(); await c.drive(600, 72); const id = c.rec.jid;
    c.rec.adapter('connected', c.t); await c.drive(600, 72, {obd: true, lph: 6});
    const s = c.rec.live();
    ok(c.rec.jid === id && s.adapter.length === 1, '4 the adapter joining late keeps the same journey id');
    ok(s.firstObdAt === T0 + 601000 || near(s.firstObdAt, T0 + 601000, 2000), '4 first OBD measurement is at ten minutes, not backdated');
    ok(near(s.obdSeconds, 600, 8), `4 OBD coverage is about 600 s, not the whole journey (${s.obdSeconds} s)`);
    ok(near(s.distKm, c.km(), c.km() * 0.03), `4 total distance not double counted (${s.distKm} vs ${c.km().toFixed(2)})`);
    ok(near(s.distBySource.obdKm + s.distBySource.gpsKm, s.distKm, 0.002) && s.distBySource.obdKm > 0 && s.distBySource.gpsKm > 0, '4 distance is split by source with no overlap');
    const km2 = 72 * 600 / 3600; ok(near(s.fuel.coveredKm, km2, km2 * 0.04), `4 fuel-covered distance is only the OBD half (${s.fuel.coveredKm} km)`);
    ok(near(s.fuel.litres, 6 * 600 / 3600, 0.05), `4 litres are what was measured (${s.fuel.litres} L)`);
    ok(near(s.fuel.lPer100, 6 / 72 * 100, 0.4), `4 economy = measured litres over the SAME distance (${s.fuel.lPer100} L/100km, truth ${(6 / 72 * 100).toFixed(2)})`);
    const naive = s.fuel.litres / s.distKm * 100; ok(Math.abs(naive - s.fuel.lPer100) > 2, `4 the naive whole-journey figure (${naive.toFixed(2)}) is NOT used`);
    ok(s.fuel.coveragePct >= 45 && s.fuel.coveragePct <= 55, `4 fuel coverage is reported (${s.fuel.coveragePct}%)`); }
  // 5. repeated adapter drops and reconnects: one journey, sessions listed, no double counted distance or fuel
  { const c = car(); await c.drive(60, 60, {obd: true}); const id = c.rec.jid; c.rec.adapter('connected', c.t - 60000);
    for (let n = 0; n < 4; n++) { c.rec.adapter('lost', c.t); await c.drive(60, 60); c.rec.adapter('connected', c.t); await c.drive(60, 60, {obd: true}); }
    const s = c.rec.live();
    ok(c.rec.jid === id && s.adapter.length === 5, `5 four drops and reconnects, one journey, five adapter sessions (${s.adapter.length})`);
    ok(near(s.distKm, c.km(), c.km() * 0.03), '5 distance is the journey distance, not the sum of the sessions');
    ok(near(s.fuel.litres, 3 * 300 / 3600, 0.04), `5 litres cover only the measured seconds (${s.fuel.litres} L)`);
    ok(s.fuel.coveragePct >= 55 && s.fuel.coveragePct <= 62, `5 coverage ${s.fuel.coveragePct}% (OBD for 300 of 540 s)`); }
  // 6. silent ECU: adapter up, no valid samples: coverage stays at what was measured; stale measurements are never extended
  { const c = car(); await c.drive(120, 60, {obd: true}); c.rec.adapter('connected', c.t); c.rec.ecu('silent', c.t);
    await c.drive(120, 60); const s1 = c.rec.live();
    ok(near(s1.obdSeconds, 120, 6) && s1.gaps.length === 0 || s1.obdSeconds <= 126, '6 silent ECU adds no OBD seconds');
    c.rec.obd({t: c.t + 1000, speedKmh: 60, rpm: 1800, lph: 3, valid: true}); c.t += 1000;
    ok(c.rec.live().obdSeconds <= s1.obdSeconds + 2, '6 a reading after a long silence covers one second, not the silence'); }
  { const c = car(); await c.drive(60, 60, {obd: true}); c.t += 60000; c.rec.obd({t: c.t, speedKmh: 60, rpm: 1800, lph: 3, valid: true}); const s = c.rec.live();
    ok(s.obdSeconds <= 80, `6b a 60 s silence is not back-filled (${s.obdSeconds} s)`); }
  // 7. a stop is not the end: a 25 minute break continues the journey; 31 minutes ends it at the last real activity
  { const c = car(); await c.drive(300, 60); const id = c.rec.jid; await c.idle(25 * 60); await c.drive(300, 60);
    ok(c.rec.jid === id && c.rec.active, '7 a 25 minute stop does not end the journey');
    const s = c.rec.live(); ok(s.stops.length === 1 && s.stops[0].s >= 1400, `7 the break is listed as a stop (${s.stops.length}, ${s.stops[0] && s.stops[0].s} s)`);
    const lastMove = c.t; await c.idle(31 * 60); await c.rec.writing();
    const end = c.events.find(e => e.type === 'end'); ok(end && end.summary.endReason === 'idle', '7 31 minutes without movement or engine ends it');
    ok(end && end.summary.end <= lastMove + 5000, '7 the end time is the last real activity, not the timeout'); }
  // 8. explicit completion
  { const c = car(); await c.drive(300, 60); const r = c.rec.end('user'); ok(!c.rec.active && r.keep && r.summary.endReason === 'user' && !r.summary.open, '8 explicit completion closes and keeps the journey');
    const c2 = car(); await c2.drive(20, 5); const r2 = c2.rec.end('user'); ok(!r2 || !r2.keep, '8 a 20 second shuffle is not kept as a journey'); }
  // 9. temporary GPS loss: no bridging, gap reported, coverage honest
  { const c = car(); await c.drive(120, 60); c.gone(40); await c.drive(120, 60); const s = c.rec.live();
    ok(s.distKm < c.km() && s.gaps.length >= 1, `9 GPS gap is not bridged (${s.distKm} of ${c.km().toFixed(2)} km), gap listed (${s.gaps.length})`);
    ok(s.gaps[0] && s.gaps[0].s >= 30, '9 gap length is reported'); }
  // 10. coarse (network) fixes never add distance
  { const c = car(); await c.drive(30, 60); const d0 = c.rec.live().distKm; for (let i = 0; i < 60; i++) { c.t += 1000; c.rec.fix({t: c.t, lat: 51.6 + i * 1e-3, lon: -2.5, acc: 800, speed: null}); c.rec.tick(c.t); }
    ok(near(c.rec.live().distKm, d0, 0.005), '10 coarse fixes add no distance'); }
  // 11. durable incremental persistence; reload during recording resumes the same journey; bounded loss
  { const c = car(); await c.drive(200, 60, {obd: true}); const id = c.rec.jid, writesBefore = c.store.commits; await c.drive(300, 60, {obd: true}); await c.rec.writing();
    ok(c.store.commits > writesBefore, '11 journey is written incrementally while recording');
    const sizes = [...c.store.rec.values()].map(r => JSON.stringify(r).length), max = Math.max(...sizes);
    ok(max < 2500 && c.store.rec.size >= 10, `11 each write is a small increment (${c.store.rec.size} records, largest ${max} bytes), not the whole journey`);
    const truth = c.rec.live();
    c.t += 20000;                                                                // "browser killed": a new recorder over the same durable store
    const c2 = J.create({now: () => c.t, store: c.store}); const out = await c2.recover();
    ok(out.length === 1 && out[0].action === 'resumed' && c2.jid === id, '11 after a reload the SAME journey resumes (one id)');
    const lost = truth.distKm - out[0].summary.distKm, lostS = truth.durationS - out[0].summary.durationS;
    ok(lost >= 0 && lost <= 60 * (J.DEFAULTS.flushMs + 2 * J.DEFAULTS.bucketMs) / 3600000 + 0.001, `11 loss from an abrupt kill is bounded (${(lost * 1000).toFixed(0)} m, flush ${J.DEFAULTS.flushMs / 1000} s + bucket ${J.DEFAULTS.bucketMs / 1000} s)`);
    c2.fix({t: c.t + 1000, lat: 51.6, lon: -2.5, acc: 8, speed: 16}); ok(c2.jid === id, '11 recording continues in the resumed journey');
    const again = J.create({now: () => c.t, store: c.store}); const out2 = await again.recover(); ok(out2.length === 1 && out2[0].summary.distKm === out[0].summary.distKm, '11 recovering twice gives the same journey (no duplicate)'); }
  // 12. an old open journey is closed at its last durable time, never extended
  { const c = car(); await c.drive(300, 60); await c.rec.flush(true); const lastT = c.t; c.t += 3 * 3600 * 1000;
    const c2 = J.create({now: () => c.t, store: c.store}); const out = await c2.recover();
    ok(out.length === 1 && out[0].action === 'closed' && out[0].summary.endReason === 'recovered' && !c2.active, '12 a journey abandoned for hours is closed, not resumed');
    ok(out[0].summary.end <= lastT + 1000, '12 it is closed at the last durable time, not at the recovery time'); }
  // 13. interrupted transaction: nothing half written; retried; no duplicate buckets
  { const c = car(); await c.drive(100, 60, {obd: true}); await c.rec.writing(); c.store.failNext('abort', 500); await c.drive(25, 60, {obd: true}); await c.rec.writing(); const e1 = c.rec.health.errors;
    ok(e1 >= 1 && c.rec.pendingCount > 0 && c.rec.health.persist === 'retrying', `13 a failed write keeps the data in memory and reports it (${e1} errors, ${c.rec.pendingCount} buckets held)`);
    c.store.faults.length = 0; await c.drive(30, 60, {obd: true}); await c.rec.flush(true); await c.rec.writing();
    ok(c.rec.pendingCount === 0 && c.rec.health.persist === 'ok', '13 later flushes succeed and the held data is written');
    const c2 = J.create({now: () => c.t + 5000, store: c.store}); const out = await c2.recover(); const truth = c.rec.live();
    ok(near(out[0].summary.distKm, truth.distKm, 0.06) && out[0].summary.obdSeconds >= truth.obdSeconds - 6, `13 the recovered journey equals the live one after retries (${out[0].summary.distKm} vs ${truth.distKm})`); }
  { const c = car(); await c.drive(60, 60); await c.rec.flush(true); c.store.failNext('torn-rec'); await c.drive(60, 60); await c.rec.flush(true);
    const c2 = J.create({now: () => c.t + 5000, store: c.store}); const out = await c2.recover(); const n = [...out[0].summary.distBySource ? [1] : []];
    ok(out.length === 1 && out[0].summary.distKm <= c.rec.live().distKm + 0.01, '13 a record written without its meta is ignored on recovery (no phantom data)');
    await c.rec.flush(true); await c.rec.writing();
    const c3 = J.create({now: () => c.t + 5000, store: c.store}); const o3 = await c3.recover();
    ok(o3[0].summary.distKm >= out[0].summary.distKm && near(o3[0].summary.distKm, c.rec.live().distKm, 0.06), '13 the retry replaces the torn record cleanly (same sequence number, no double count)'); }
  // 14. storage exhaustion: memory bounded, the loss is counted and reported, recovers when space returns
  { const c = car({config: {maxPending: 20}}); c.store.quota = true; await c.drive(400, 60, {obd: true}); await c.rec.writing();
    ok(c.rec.health.persist === 'full' && c.rec.pendingCount <= 20, `14 exhausted storage is reported and memory stays bounded (${c.rec.pendingCount} buckets held)`);
    const s = c.rec.live(); ok(s.lostBuckets > 0 && s.distKm > 0, `14 shed data is counted, never silently dropped (${s.lostBuckets} buckets) and the live journey keeps going`);
    c.store.quota = false; await c.drive(30, 60, {obd: true}); await c.rec.flush(true); await c.rec.writing();
    ok(c.rec.health.persist === 'ok' && c.rec.pendingCount === 0, '14 persistence resumes when space returns'); }
  // 15. ending: the done record carries the summary; settling removes the journal; settling twice is harmless
  { const c = car(); await c.drive(300, 60, {obd: true}); const r = c.rec.end('user'); await c.rec.writing();
    const open = await c.store.openJourneys(); const done = await c.store.doneJourneys();
    ok(open.length === 0 && done.length === 1 && done[0].summary.jid === r.summary.jid, '15 a finished journey is no longer open and keeps its summary until settled');
    await c.store.settle(r.summary.jid); await c.store.settle(r.summary.jid); ok((await c.store.doneJourneys()).length === 0 && c.store.rec.size === 0, '15 settling removes the records (idempotent)'); }
  // 16. an engine start with the adapter begins a journey at once; the engine, not the clock, is the evidence
  { const c = car({phoneStart: true}); c.t += 1000; c.rec.obd({t: c.t, speedKmh: 0, rpm: 850, lph: 0.9, valid: true}); const ev0 = c.events[0];
    ok(c.rec.active && ev0.why === 'engine', '16 engine running begins a journey at once'); }
  // 17. determinism
  { const run = async () => { const c = car(); await c.drive(200, 50); c.rec.adapter('connected', c.t); await c.drive(200, 50, {obd: true}); return JSON.stringify(c.rec.live()); }; ok(await run() === await run(), '17 identical input gives an identical summary'); }

  // 18. partial intervals: any start offset inside a bucket, partial OBD coverage, no double counting, economy over the shared seconds only
  { let worst = 0; for (const off of [0, 700, 1400, 2100, 2800, 3500, 4200, 4900]) { const c = car(); c.t = T0 + off; await c.drive(100, 72); const s = c.rec.live(); worst = Math.max(worst, Math.abs(s.distKm - c.km()) / c.km()); }
    ok(worst < 0.03, `18 distance is right at every start offset inside a bucket (worst error ${(worst * 100).toFixed(2)}%)`); }
  for (const [onS, label] of [[2, '2 s of every 30 s']
, [3, '3 s of every 30 s (a partial bucket)'], [13, '13 s of every 30 s (two whole buckets and a partial one)'], [30, 'all the time']]) {
    const c = car(); c.rec.adapter('connected', c.t);
    for (let blk = 0; blk < 20; blk++) for (let i = 0; i < 30; i++) { c.t += 1000; const v = 60 / 3.6; c.rec.fix({t: c.t, lat: 51.5 + (blk * 30 + i) * v / M_PER_DEG, lon: -2.5, acc: 8, speed: v}); if (i < onS) c.rec.obd({t: c.t, speedKmh: 60, rpm: 1800, lph: 6, valid: true}); c.rec.tick(c.t); }
    const s = c.rec.live(), truthKm = 60 * 599 / 3600;
    ok(near(s.distKm, truthKm, truthKm * 0.04), `18 OBD ${label}: distance neither dropped nor doubled (${s.distKm} vs ${truthKm.toFixed(2)} km)`);
    ok(near(s.fuel.measuredLitres, 6 / 3600 * onS * 20, 0.02), `18 OBD ${label}: every litre the adapter reported is kept (${s.fuel.measuredLitres} L)`);
    if (onS >= 3) ok(near(s.fuel.lPer100, 10, 0.5), `18 OBD ${label}: economy over the shared seconds is right (${s.fuel.lPer100} L/100km, truth 10)`);
    else ok(s.fuel.lPer100 === null && s.fuel.litres === 0, `18 OBD ${label}: under half a bucket of overlap: no economy is claimed`); }
  // 19. finishing while the journal cannot write: the summary still reaches the app, recovery later closes the same journey (no loss, no duplicate id)
  { const c = car(); await c.drive(120, 60, {obd: true}); await c.rec.writing(); c.store.quota = true; const r = c.rec.end('user'); await c.rec.writing();
    ok(r && r.keep && r.summary.endReason === 'user', '19 explicit completion works even when storage is full (the summary reaches the app)');
    c.store.quota = false; const c2 = J.create({now: () => c.t + 60000, store: c.store}); const out = await c2.recover();
    ok(out.length === 1 && out[0].summary.jid === r.summary.jid, '19 the journal still holds the journey, with the SAME id (the app de-duplicates by id)'); }
  // 21. a journey the app already saved is never resumed, even if its journal never recorded the end
  { const c = car(); await c.drive(120, 60, {obd: true}); await c.rec.writing(); c.store.quota = true; const r = c.rec.end('user'); await c.rec.writing(); c.store.quota = false;
    const c2 = J.create({now: () => c.t + 5000, store: c.store}); const out = await c2.recover({alreadySaved: jid => jid === r.summary.jid});
    ok(out.length === 1 && out[0].action === 'settled' && !c2.active, '21 an open journal for a journey the history already holds is settled, not resumed'); }
  // 20. measured loss from an abrupt kill: EVERY quantity, moving and stationary, at every second of a 3 minute journey (flush cadence as in the app)
  const scen = [
    ['moving 60 km/h, adapter on', 60, {obd: true, lph: 6}, 60 / 3.6, 6],
    ['stationary idling, adapter on', 0, {obd: true, lph: 1.2, rpm: 800}, 0, 1.2],
    ['moving 60 km/h, phone only', 60, {}, 60 / 3.6, 0],
  ];
  for (const [label, kmh, o, v, lph] of scen) {
    const worst = {s: 0, m: 0, mL: 0, obd: 0, gps: 0, eng: 0}, mean = {s: 0}; let kills = 0, sumS = 0;
    for (let kill = 20; kill <= 180; kill++) {
      const c = car(); if (o.obd) c.rec.adapter('connected', c.t);
      if (kmh === 0) { for (let i = 0; i < kill; i++) { c.t += 1000; c.rec.fix({t: c.t, lat: 51.5, lon: -2.5, acc: 8, speed: 0}); if (o.obd) c.rec.obd({t: c.t, speedKmh: 0, rpm: 800, lph, valid: true}); c.rec.tick(c.t); await new Promise(r => setImmediate(r)); } }
      else await c.drive(kill, kmh, o);
      const truth = c.rec.live(); const c2 = J.create({now: () => c.t + 1000, store: c.store}); const out = await c2.recover(); kills++;
      const r = out.length ? out[0].summary : {end: truth.start, distKm: 0, fuel: {measuredLitres: 0}, obdSeconds: 0, gpsSeconds: 0, engineSeconds: 0};
      const d = {s: (truth.end - r.end) / 1000, m: (truth.distKm - r.distKm) * 1000, mL: (truth.fuel.measuredLitres - r.fuel.measuredLitres) * 1000, obd: truth.obdSeconds - r.obdSeconds, gps: truth.gpsSeconds - r.gpsSeconds, eng: truth.engineSeconds - r.engineSeconds};
      for (const k of Object.keys(worst)) worst[k] = Math.max(worst[k], d[k]); sumS += d.s; }
    console.log(`MEASURED abrupt-kill loss, ${label}, ${kills} kill points: worst ${worst.s.toFixed(0)} s elapsed, ${worst.m.toFixed(0)} m, ${worst.mL.toFixed(1)} mL fuel, ${worst.obd.toFixed(0)} OBD-speed s, ${worst.gps.toFixed(0)} GPS s, ${worst.eng.toFixed(0)} engine s; mean elapsed ${(sumS / kills).toFixed(1)} s`);
    const bound = J.DEFAULTS.flushMs / 1000 + 2;
    ok(worst.s <= bound && worst.s >= 0, `20 ${label}: elapsed recording lost ${worst.s.toFixed(0)} s <= flush ${J.DEFAULTS.flushMs / 1000} s + 2`);
    ok(worst.m <= v * bound + 1 && worst.m >= 0, `20 ${label}: distance lost ${worst.m.toFixed(0)} m <= ${(v * bound).toFixed(0)} m`);
    ok(worst.mL <= lph / 3.6 * bound + 0.5, `20 ${label}: fuel lost ${worst.mL.toFixed(1)} mL <= ${(lph / 3.6 * bound).toFixed(1)} mL`);
    ok(worst.obd <= (o.obd ? bound : 0) + 0.5 && worst.gps <= bound + 0.5 && worst.eng <= (o.obd && kmh >= 0 ? bound : 0) + 0.5, `20 ${label}: measurement samples lost: OBD ${worst.obd.toFixed(0)} s, GPS ${worst.gps.toFixed(0)} s, engine ${worst.eng.toFixed(0)} s`);
    ok(worst.s > 0 || worst.gps > 0 || worst.obd > 0, `20 ${label}: the measurement is real (not all zero)`);
  }
  console.log(`\n${checks - fail} of ${checks} checks passed`); process.exit(fail ? 1 : 0);
})();
