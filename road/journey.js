// Kodiaq OBD v6.7.5b: JourneyRecorder. One journey, recorded from the phone, independent of the Bluetooth adapter.
//
// The adapter is an OPTIONAL measurement source. A journey starts when the phone sees the car moving (GPS) or the engine run (OBD),
// keeps ONE journey id across any number of adapter drops and reconnects, and ends only on an explicit end, a long period with no
// movement and no engine, or recovery of an abandoned journey. A stop (fuel, shop, break) is part of the journey, never its end.
//
// Everything is stored as small additive 5-second BUCKETS, so
//   * nothing is invented: a bucket holds only what a source actually measured; absence is absence (coverage seconds say how much);
//   * distance is never double counted: each bucket takes ONE distance source (OBD speed if it covers the bucket, else GPS);
//   * fuel economy uses only buckets where fuel AND distance were both measured (compatible coverage);
//   * persistence is an append-only journal: each flush writes only the NEW sealed buckets plus a tiny meta record in ONE
//     transaction (no rewriting of a growing journey), so an interrupted write leaves the previous committed state intact.
// Pure logic: clock and storage are injected, so the same code runs in Node tests and in the browser.
const Journey = (() => {
  const DEFAULTS = {
    bucketMs: 5000,            // sealing granularity
    flushMs: 5000,             // every flush also writes the OPEN bucket as an additive fragment, so the worst-case loss is about flushMs plus one tick (measured in tests/test_journey.cjs, test 20)
    fixGapMs: 10000,           // GPS fixes further apart than this contribute no distance (the gap is reported, never bridged)
    freshMs: 10000,            // an OBD sample covers at most this long (a longer silence is a gap, never filled)
    fineAcc: 35,               // metres; coarser fixes are kept as location only, never as distance
    startSpeedMs: 4,           // m/s (about 9 mph) held for startFixes consecutive fine fixes starts a journey from the phone alone
    startFixes: 3,
    startMoveM: 80,            // or this far travelled within 60 s
    engineRpm: 300,
    idleEndMs: 30 * 60 * 1000, // no movement and no engine for this long ends the journey (a break is not the end of the journey)
    resumeMs: 30 * 60 * 1000,  // a recovered journey younger than this resumes (same id); older is closed at its last durable time
    stopMinS: 120,             // a stationary period this long is reported as a stop
    maxPending: 1440,          // sealed buckets held in memory when storage refuses writes (2 h); beyond this the oldest are shed and counted
    maxEvents: 200,
    minKm: 0.05,               // shorter than this is not kept as a journey (a car shuffled on a drive)
    minS: 60,
  };
  const SCHEMA = 1;
  const R = 6371000, rad = Math.PI / 180;
  const hav = (a, b) => { const dLat = (b.lat - a.lat) * rad, dLon = (b.lon - a.lon) * rad, x = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLon / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(x)); };
  const ADD = ['g', 'gs', 'o', 'os', 'f', 'fs', 'e', 'p'];           // additive fields; mv is a max
  const blank = k => ({k, g: 0, gs: 0, o: 0, os: 0, f: 0, fs: 0, e: 0, p: 0, mv: 0});
  const merge = (a, b) => { for (const f of ADD) a[f] = +(a[f] + (b[f] || 0)).toFixed(6); a.mv = Math.max(a.mv, b.mv || 0); return a; };

  // ---- pure summary over a bucket map; the single place where distance, fuel and coverage are computed ----
  function summarise(j, cfg) {
    const bs = [...j.buckets.values()].sort((a, b) => a.k - b.k), bsec = cfg.bucketMs / 1000, half = bsec * 0.5;
    let obdKm = 0, gpsKm = 0, covS = 0, fuelL = 0, fuelAll = 0, fuelKm = 0, fuelBuckets = 0, movingS = 0, obdS = 0, gpsS = 0, engS = 0, fuelS = 0;
    const gaps = [], stops = []; let lastEnd = null, still = null;
    for (const b of bs) {
      const t0 = b.k * cfg.bucketMs, useObd = b.os > 0 && b.os >= b.gs, useGps = !useObd && b.gs > 0, known = Math.max(b.os, b.gs) >= half;   // ONE source per bucket (the better covered); measured distance is never dropped, but only well-covered buckets count as known for fuel
      const d = useObd ? b.o : useGps ? b.g : 0;
      if (useObd) obdKm += d; else if (useGps) gpsKm += d;
      if (known) covS += bsec; obdS += b.os; gpsS += b.gs; engS += b.e; fuelS += b.fs;
      fuelAll += b.f;
      const kn = Math.max(b.os, b.gs), r = Math.min(b.fs, kn);                          // seconds of the bucket where fuel AND distance are both known (at most)
      if (r >= half) { fuelL += b.f * (r / b.fs); fuelKm += d * (r / kn); fuelBuckets++; }   // compatible coverage: prorated to the shared seconds (uniform speed within one bucket assumed; only join and leave edges are partial)
      if (b.mv) movingS += bsec;
      const hasData = b.os + b.gs + b.p > 0;
      if (lastEnd != null && t0 - lastEnd > cfg.freshMs + cfg.bucketMs && hasData) gaps.push({from: lastEnd, to: t0, s: Math.round((t0 - lastEnd) / 1000)});
      if (hasData) lastEnd = t0 + cfg.bucketMs;
      if (!b.mv && hasData) { if (!still) still = {t: t0, s: 0}; still.s += bsec; } else if (b.mv) { if (still && still.s >= cfg.stopMinS) stops.push({t: still.t, s: still.s}); still = null; }
    }
    if (still && still.s >= cfg.stopMinS) stops.push({t: still.t, s: still.s});
    const distKm = +(obdKm + gpsKm).toFixed(3), r3 = x => +x.toFixed(3);
    const end = j.end != null ? j.end : j.lastT;
    return {
      schema: SCHEMA, jid: j.jid, start: j.start, end, endReason: j.endReason || null, open: j.end == null,
      durationS: Math.max(0, Math.round((end - j.start) / 1000)), movingS,
      distKm, distBySource: {obdKm: r3(obdKm), gpsKm: r3(gpsKm)},       // the two parts never overlap: one source per bucket
      coveredS: covS,
      obdSeconds: Math.round(obdS), gpsSeconds: Math.round(gpsS), engineSeconds: Math.round(engS), fuelSeconds: Math.round(fuelS),
      fuel: {litres: r3(fuelL), measuredLitres: r3(fuelAll),     // litres = the economy-compatible part; measuredLitres = everything the adapter reported (partial buckets included)
         coveredKm: r3(fuelKm), coveredBuckets: fuelBuckets, lPer100: fuelKm >= 0.5 && fuelL > 0 ? +(fuelL / fuelKm * 100).toFixed(2) : null,
        coveragePct: distKm > 0 ? Math.round(fuelKm / distKm * 100) : 0, source: fuelBuckets ? 'obd' : null},
      phoneOnly: obdS + engS + fuelS === 0, firstObdAt: j.firstObd, adapter: j.adapterSessions.map(s => ({...s})), gaps, stops,
      lostBuckets: j.lost, events: j.events.length,
    };
  }

  function create(opts) {
    const cfg = {...DEFAULTS, ...(opts.config || {})}, now = opts.now || Date.now, store = opts.store, emit = opts.onEvent || (() => {});
    let j = null, adapterUp = false, lastFlush = 0, prevFix = null, prevObd = null, pre = [], lastMove = 0, lastEngine = 0, rpmNow = null, cur = null, writing = Promise.resolve();
    const health = {persist: 'ok', errors: 0, lastError: null, flushes: 0, writes: 0};
    const ev = (type, t, extra) => { if (!j) return; if (j.events.length < cfg.maxEvents) j.events.push({t, type, ...(extra || {})}); };
    const bucket = t => {
      const k = Math.floor(t / cfg.bucketMs);
      if (cur && cur.k !== k) seal();
      if (!cur) cur = blank(k);                                                // a re-opened key is a NEW additive fragment (merged into the map when sealed)
      return cur;
    };
    function seal() {
      if (!cur) return; const b = cur; cur = null;
      const m = j.buckets.get(b.k); if (m) merge(m, b); else j.buckets.set(b.k, {...b});
      j.pending.push({...b});
      if (j.pending.length > cfg.maxPending) { const n = j.pending.length - cfg.maxPending; j.pending.splice(0, n); j.lost += n; health.persist = 'full'; ev('storage-full', now(), {shed: n}); }
    }
    const view = () => {                                                      // map including the open bucket (read-only copy)
      if (!j) return null; const keep = new Map([...j.buckets].map(([k, b]) => [k, {...b}]));
      if (cur) { const m = keep.get(cur.k); if (m) merge(m, cur); else keep.set(cur.k, {...cur}); } return {...j, buckets: keep};
    };
    function begin(t, why) {
      const jid = 'j' + t;
      j = {jid, start: t, end: null, endReason: null, lastT: t, buckets: new Map(), events: [], adapterSessions: [], firstObd: null, lost: 0, adapterUp: false, ecu: 'unknown', pending: [], seq: 0, needMeta: true};
      cur = null; lastFlush = t - cfg.flushMs; lastMove = t; lastEngine = t; health.persist = 'ok';      // lastFlush back-dated: the journey's identity is written at the next tick, not after a whole flush interval
      if (adapterUp) { j.adapterSessions.push({from: t, to: null}); j.adapterUp = true; }
      ev('start', t, {why}); emit({type: 'start', jid, why, t});
      return j;
    }
    function feedPre() { const fx = pre; pre = []; for (const f of fx) acceptFix(f, true); }
    function acceptFix(f, replay) {
      const t = f.t; if (!replay && !j) return;
      const fine = f.acc == null || f.acc <= cfg.fineAcc;
      lastT(t);
      const b = bucket(t); b.p += 0;                                           // touch
      if (!fine) { prevFix = null; return; }
      const dt = prevFix ? t - prevFix.t : null;
      if (prevFix && dt > 0 && dt <= cfg.fixGapMs) {
        const d = hav(prevFix, f), v = f.speed != null && f.speed >= 0 ? f.speed : d / (dt / 1000), sec = dt / 1000;
        b.gs += sec; if (v >= 1) { b.g += d / 1000; b.mv = 1; lastMove = t; }        // stationary jitter adds no distance
      } else if (prevFix && dt > cfg.fixGapMs) ev('gps-gap', t, {s: Math.round(dt / 1000)});
      if (f.speed != null && f.speed >= 1 && !prevFix) { b.mv = 1; lastMove = t; }
      prevFix = f;
    }
    function lastT(t) { if (j && t > j.lastT) j.lastT = t; }
    function candidate(f) {                                                    // phone-only journey detection from fine fixes
      if (f.acc != null && f.acc > cfg.fineAcc) { pre = []; return false; }
      pre.push(f); if (pre.length > 8) pre.shift();
      const fast = pre.filter(p => p.speed != null ? p.speed >= cfg.startSpeedMs : false);
      if (fast.length >= cfg.startFixes && fast.slice(-cfg.startFixes).every(p => pre.includes(p))) return true;
      const old = pre.find(p => f.t - p.t <= 60000); if (old && old !== f && hav(old, f) >= cfg.startMoveM) return true;
      return false;
    }
    // ---------------- inputs ----------------
    function fix(f) {
      const t = f.t == null ? now() : f.t;
      if (!j) { if (opts.phoneStart === false) return; if (!candidate({...f, t})) return; begin(pre[0].t, 'movement'); prevFix = null; feedPre(); return; }
      acceptFix({...f, t});
    }
    function obd(s) {
      const t = s.t == null ? now() : s.t;
      const engine = s.rpm != null && s.rpm > cfg.engineRpm; rpmNow = s.rpm == null ? rpmNow : s.rpm;
      if (!j) { if (!engine) return; begin(t, 'engine'); }
      lastT(t);
      if (j.firstObd == null) j.firstObd = t;
      const b = bucket(t), dt = prevObd && t - prevObd <= cfg.freshMs ? (t - prevObd) / 1000 : 1;   // after a silence a reading covers ONE second, never the silence
      if (prevObd && t - prevObd > cfg.freshMs) ev('obd-gap', t, {s: Math.round((t - prevObd) / 1000)});
      prevObd = t;
      if (s.valid === false) return;
      if (s.speedKmh != null) { b.os += dt; b.o += s.speedKmh / 3600 * dt; if (s.speedKmh >= 3.6) { b.mv = 1; lastMove = t; } }
      if (engine) { b.e += dt; lastEngine = t; }
      if (s.lph != null && s.lph >= 0) { b.f += s.lph / 3600 * dt; b.fs += dt; }
    }
    function adapter(state, t) {                                              // 'connected' | 'lost' | 'off' | other labels; ONE journey across all of them
      t = t == null ? now() : t; const up = state === 'connected'; adapterUp = up; if (!j) return;
      if (up && !j.adapterUp) { j.adapterSessions.push({from: t, to: null}); ev('adapter', t, {state}); }
      else if (!up && j.adapterUp) { const s = j.adapterSessions.at(-1); if (s && s.to == null) s.to = t; ev('adapter', t, {state}); prevObd = null; }
      j.adapterUp = up; lastT(t);
    }
    function ecu(state, t) { if (j && j.ecu !== state) { j.ecu = state; ev('ecu', t == null ? now() : t, {state}); } }
    function phoneSample(t) { if (j) { const b = bucket(t == null ? now() : t); b.p += 1; lastT(t == null ? now() : t); } }
    // ---------------- lifecycle ----------------
    function tick(t) {
      t = t == null ? now() : t;
      if (!j) return null;
      if (cur && cur.k !== Math.floor(t / cfg.bucketMs)) seal();
      if ((j.pending.length || j.needMeta) && t - lastFlush >= cfg.flushMs) flush();
      if (t - Math.max(lastMove, lastEngine) >= cfg.idleEndMs) return finish('idle', Math.max(lastMove, lastEngine, j.start));   // the end time is the last real activity, not the timeout
      return null;
    }
    const metaOf = g => ({jid: g.jid, schema: SCHEMA, start: g.start, lastT: g.lastT, seq: g.seq, status: 'open', events: g.events.slice(-cfg.maxEvents), adapterSessions: g.adapterSessions.map(x => ({...x})), firstObd: g.firstObd, lost: g.lost});
    // One transaction: the new sealed buckets plus the meta that points at them. Fails whole or succeeds whole. The batch and its sequence number are
    // chosen when the write RUNS (writes are serialised), so overlapping flushes can never reuse a sequence number or send a bucket twice.
    function flush(force) {
      if (!j || !store) return writing;
      seal();                                                              // the open bucket is written too, as a fragment: buckets are additive, so fragments merge on load
      lastFlush = now(); health.flushes++;
      const g = j;
      if (!g.pending.length && !force && !g.needMeta) return writing;
      const run = async () => {
        const take = g.pending.slice(), n = take.length, my = g.seq + 1, meta = metaOf(g); meta.seq = n ? my : g.seq;
        try {
          await store.commit({meta, rec: n ? {jid: g.jid, seq: my, b: take} : null});
          if (n) { g.seq = my; g.pending.splice(0, n); }                       // dropped from memory only AFTER the commit
          g.needMeta = false; health.writes++; if (health.persist !== 'ok') ev('storage-ok', now()); health.persist = 'ok';
        } catch (e) { health.errors++; health.lastError = String(e && e.name || e); health.persist = /quota/i.test(health.lastError) ? 'full' : 'retrying'; emit({type: 'persist-error', error: health.lastError}); }
      };
      writing = writing.then(run, run); return writing;
    }
    function finish(reason, t) {
      if (!j) return null; t = t == null ? now() : t;
      if (cur) seal();
      j.end = Math.max(t, j.start); j.endReason = reason; lastT(j.end);
      const s = summarise(j, cfg), keep = s.distKm >= cfg.minKm && s.durationS >= cfg.minS || s.obdSeconds >= cfg.minS;
      const done = j;
      ev('end', t, {reason}); emit({type: 'end', summary: s, keep, jid: done.jid});
      if (store) { const run = async () => { const take = done.pending.slice(), n = take.length, my = done.seq + 1;
          const meta = {jid: done.jid, schema: SCHEMA, start: done.start, lastT: done.lastT, seq: n ? my : done.seq, status: 'done', end: done.end, endReason: reason, summary: s, keep};
          try { await store.commit({meta, rec: n ? {jid: done.jid, seq: my, b: take} : null}); if (n) { done.seq = my; done.pending.splice(0, n); } } catch (e) { health.errors++; health.lastError = String(e && e.name || e); } };
        writing = writing.then(run, run); }
      j = null; prevFix = null; prevObd = null; pre = []; cur = null;
      return {summary: s, keep};
    }
    // ---------------- recovery ----------------
    // Rebuild an open journey from the durable journal. Returns a list of {action:'resumed'|'closed', summary}.
    async function recover(o) {
      const known = (o && o.alreadySaved) || (() => false);       // the app's history is authoritative: a journey it already holds is never resumed
      if (!store) return [];
      const open = await store.openJourneys(), out = [];
      for (const {meta, recs} of open) {
        if (known(meta.jid)) { out.push({action: 'settled', summary: {jid: meta.jid}}); continue; }
        const g = {jid: meta.jid, start: meta.start, end: null, endReason: null, lastT: meta.lastT, buckets: new Map(), events: meta.events || [], adapterSessions: meta.adapterSessions || [],
          firstObd: meta.firstObd == null ? null : meta.firstObd, lost: meta.lost || 0, adapterUp: false, ecu: 'unknown', pending: [], seq: meta.seq};
        const used = recs.filter(r => r.seq <= meta.seq).sort((a, b) => a.seq - b.seq);        // anything beyond the committed meta is an interrupted write: ignored
        for (const r of used) for (const b of r.b) { const m = g.buckets.get(b.k); if (m) merge(m, b); else g.buckets.set(b.k, {...b}); }
        for (const s of g.adapterSessions) if (s.to == null) s.to = meta.lastT;                 // the adapter cannot be assumed up after a restart
        const lastDurable = used.length ? Math.max(...used.flatMap(r => r.b.map(b => (b.k + 1) * cfg.bucketMs))) : meta.start;
        const age = now() - meta.lastT;
        if (!j && age <= cfg.resumeMs && !opts.noResume) {
          j = g; cur = null; if (adapterUp) { g.adapterSessions.push({from: now(), to: null}); g.adapterUp = true; } lastFlush = now(); lastMove = now(); lastEngine = now(); prevFix = null; prevObd = null; health.persist = 'ok';
          ev('recovered', now(), {lastDurable}); emit({type: 'resumed', jid: g.jid}); out.push({action: 'resumed', summary: summarise(view(), cfg)});
        } else {
          g.end = Math.min(Math.max(lastDurable, meta.start), meta.lastT); g.endReason = 'recovered';
          g.events.push({t: g.end, type: 'recovered-closed'});
          const s = summarise(g, cfg), keep = s.distKm >= cfg.minKm && s.durationS >= cfg.minS || s.obdSeconds >= cfg.minS;
          out.push({action: 'closed', summary: s, keep, meta});
        }
      }
      return out;
    }
    const live = () => j ? summarise(view(), cfg) : null;
    return {fix, obd, adapter, ecu, phoneSample, tick, flush, finish, recover, live, health, cfg,
      get active() { return !!j; }, get jid() { return j ? j.jid : null; }, get pendingCount() { return j ? j.pending.length : 0; }, get seq() { return j ? j.seq : 0; }, writing: () => writing,
      end: (reason, t) => finish(reason || 'user', t)};
  }

  // ---------------- storage backends ----------------
  // Contract: commit({meta, rec}) atomically; openJourneys() -> [{meta, recs}] for status 'open'; doneIds(); markDone/ purge; exportAll/importAll for backups.
  function memoryStore() {
    const s = {meta: new Map(), rec: new Map(), faults: [], commits: 0, quota: false};
    s.failNext = (kind, n = 1) => { for (let i = 0; i < n; i++) s.faults.push(kind); };
    s.commit = async ({meta, rec}) => {
      const f = s.faults.shift(); if (s.quota) { const e = new Error('quota'); e.name = 'QuotaExceededError'; throw e; }
      if (f === 'abort') throw new Error('transaction aborted');                        // nothing applied
      if (f === 'torn-rec') { if (rec) s.rec.set(rec.jid + ':' + rec.seq, JSON.parse(JSON.stringify(rec))); throw new Error('torn: rec written, meta not'); }   // an impossible case for one IDB transaction; proves recovery ignores it
      s.commits++;
      if (rec) s.rec.set(rec.jid + ':' + rec.seq, JSON.parse(JSON.stringify(rec)));
      s.meta.set(meta.jid, JSON.parse(JSON.stringify(meta)));
      if (meta.status === 'done' && !meta.keep) { }
    };
    s.openJourneys = async () => [...s.meta.values()].filter(m => m.status === 'open').map(meta => ({meta: JSON.parse(JSON.stringify(meta)), recs: [...s.rec.values()].filter(r => r.jid === meta.jid).map(r => JSON.parse(JSON.stringify(r)))}));
    s.doneJourneys = async () => [...s.meta.values()].filter(m => m.status === 'done').map(m => JSON.parse(JSON.stringify(m)));
    s.settle = async jid => { for (const k of [...s.rec.keys()]) if (k.startsWith(jid + ':')) s.rec.delete(k); const m = s.meta.get(jid); if (m) s.meta.set(jid, {...m, status: 'settled'}); };
    s.exportAll = async () => ({meta: [...s.meta.values()], rec: [...s.rec.values()]});
    s.importAll = async d => { s.meta.clear(); s.rec.clear(); for (const m of d.meta) s.meta.set(m.jid, m); for (const r of d.rec) s.rec.set(r.jid + ':' + r.seq, r); };
    return s;
  }
  // Own database (`<prefix>journal`, v1): the road database and the backup schema are untouched, so a rollback to an older build cannot be blocked by it.
  function idbStore(prefix) {
    const name = prefix + 'journal'; let dbp;
    const req = r => new Promise((res, rej) => { r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
    const open = () => dbp || (dbp = new Promise((res, rej) => { const r = indexedDB.open(name, 1);
      r.onupgradeneeded = () => { r.result.createObjectStore('meta', {keyPath: 'jid'}); r.result.createObjectStore('rec', {keyPath: ['jid', 'seq']}); };
      r.onsuccess = () => { r.result.onversionchange = () => { r.result.close(); dbp = null; }; res(r.result); }; r.onerror = () => { dbp = null; rej(r.error); }; }));
    const tx = async (stores, mode, fn) => { const db = await open(), t = db.transaction(stores, mode), done = new Promise((res, rej) => { t.oncomplete = res; t.onabort = t.onerror = () => rej(t.error || new Error('Storage transaction aborted')); });
      let v; try { v = await fn(n => t.objectStore(n)); await done; return v; } catch (e) { try { t.abort(); } catch {} await done.catch(() => {}); throw e; } };
    const s = {name};
    s.commit = ({meta, rec}) => tx(['meta', 'rec'], 'readwrite', st => { if (rec) st('rec').put(rec); st('meta').put(meta); });
    s.openJourneys = () => tx(['meta', 'rec'], 'readonly', async st => { const metas = (await req(st('meta').getAll())).filter(m => m.status === 'open'), out = [];
      for (const meta of metas) out.push({meta, recs: await req(st('rec').getAll(IDBKeyRange.bound([meta.jid, 0], [meta.jid, Number.MAX_SAFE_INTEGER])))}); return out; });
    s.doneJourneys = () => tx(['meta'], 'readonly', async st => (await req(st('meta').getAll())).filter(m => m.status === 'done'));
    s.settle = jid => tx(['meta', 'rec'], 'readwrite', async st => { st('rec').delete(IDBKeyRange.bound([jid, 0], [jid, Number.MAX_SAFE_INTEGER])); const m = await req(st('meta').get(jid)); if (m) st('meta').put({...m, status: 'settled'}); });
    s.exportAll = () => tx(['meta', 'rec'], 'readonly', async st => ({meta: await req(st('meta').getAll()), rec: await req(st('rec').getAll())}));
    s.importAll = d => tx(['meta', 'rec'], 'readwrite', st => { st('meta').clear(); st('rec').clear(); for (const m of d.meta) st('meta').put(m); for (const r of d.rec) st('rec').put(r); });
    s.clear = () => tx(['meta', 'rec'], 'readwrite', st => { st('meta').clear(); st('rec').clear(); });
    return s;
  }
  return {create, summarise, memoryStore, idbStore, DEFAULTS, SCHEMA};
})();
if (typeof module !== 'undefined' && module.exports) module.exports = Journey;
