/* ConnectionManager (v6.7.5a). Owns the ADAPTER link only: which port, when to (re)connect, and what the link is doing. It knows nothing about journeys,
   trips or tiles; the journey lifecycle is independent of this module (v6.7.5b).
   Rules (all unit-tested in Node with a fake serial API and a virtual clock):
     - remembered adapter = the one port the user explicitly granted. Automatic reconnection uses serial.getPorts() and only when EXACTLY ONE port is
       granted; zero or several => 'needsTap' (one-tap Connect). The chooser (requestPort) is never opened automatically and never repeated.
     - one connection attempt at a time; a second request while busy is refused. The caller owns the single reader/writer pair and must release it
       before telling the manager the link is lost.
     - bounded retries: fast backoff for the first five minutes of a search, then a slow fixed interval; no attempts at all while wantAuto() says no
       (parked, nothing to record), so the adapter/ECU is not woken for nothing.
     - a manual disconnect is remembered (persisted) until the user connects again or switches automatic connection back on.
   Three independent facts are kept apart: adapter link (state), vehicle ECU (ecuState) and each measurement (isFresh). No timers of its own: injected. */
const ConnectionManager = (() => {
  'use strict';
  const SPP = '00001101-0000-1000-8000-00805f9b34fb';
  const DEFAULTS = {searchWindowMs: 5 * 60 * 1000, fastMs: [5000, 10000, 20000, 30000], slowMs: 120000, ecuTtlMs: 20000, openAttempts: 3, openGapMs: 2000};
  function create(o) {
    const cfg = Object.assign({}, DEFAULTS, o.config || {});
    const serial = o.serial, now = o.now, setT = o.setTimer, clrT = o.clearTimer, log = o.log || (() => {});
    const wantAuto = o.wantAuto || (() => true), storage = o.storage || {get: () => null, set() {}};
    let prefs = Object.assign({enabled: true, manualOff: false, granted: false}, safeParse(storage.get('autoconn')));
    let state = serial ? 'idle' : 'unsupported', reason = '', busy = false, port = null, timer = null, searchStart = 0, attempt = 0, ecuAt = null, ecuSilent = false;
    const stamps = Object.create(null), subs = [], counts = {requestPort: 0, getPorts: 0, open: 0, autoAttempts: 0};
    function safeParse(v) { try { const x = typeof v === 'string' ? JSON.parse(v) : v; return x && typeof x === 'object' ? {enabled: x.enabled !== false, manualOff: x.manualOff === true, granted: x.granted === true} : {}; } catch { return {}; } }
    const save = () => { try { storage.set('autoconn', JSON.stringify(prefs)); } catch {} };
    function setState(s, why) { const ch = s !== state || (why || '') !== reason; state = s; reason = why || ''; if (ch) for (const f of subs) { try { f(s, reason); } catch {} } }
    const canAuto = () => !!serial && typeof serial.getPorts === 'function' && prefs.enabled && !prefs.manualOff && prefs.granted;
    const sleep = ms => new Promise(r => setT(r, ms));
    function delayFor(n) { return now() - searchStart < cfg.searchWindowMs ? cfg.fastMs[Math.min(n, cfg.fastMs.length - 1)] : cfg.slowMs; }
    function cancel() { if (timer != null) { clrT(timer); timer = null; } }
    function schedule(ms) { cancel(); timer = setT(() => { timer = null; tick(); }, ms); }
    async function openWithRetries(p, attempts, onRetry) {
      for (let i = 1; ; i++) {
        counts.open++;
        try { await p.open(o.openOptions || {baudRate: 38400}); return; }
        catch (e) { if (i >= attempts) { try { e.openFailed = true; } catch {} throw e; } if (onRetry) onRetry(i, e); await sleep(cfg.openGapMs); }
      }
    }
    function opened(p) { port = p; busy = false; attempt = 0; ecuAt = null; ecuSilent = false; cancel(); setState('connected'); }
    async function tick() {
      if (!canAuto() || state === 'connected' || busy) { if (busy && canAuto()) schedule(delayFor(attempt)); return; }
      if (!wantAuto()) { setState('idle', 'parked'); return; }               // nothing to record: leave the adapter and ECU alone
      busy = true; counts.autoAttempts++; setState('connecting');
      let ports;
      try { counts.getPorts++; ports = await serial.getPorts(); }
      catch (e) { busy = false; attempt++; setState('searching'); schedule(delayFor(attempt)); return; }
      if (ports.length !== 1) { busy = false; setState('needsTap', ports.length ? 'several' : 'none'); return; }   // never guess which adapter; never open the chooser
      try { await openWithRetries(ports[0], 1); }
      catch (e) { busy = false; attempt++; setState('searching'); if (canAuto()) schedule(delayFor(attempt)); return; }
      if (!canAuto()) { try { await ports[0].close(); } catch {} busy = false; return; }   // switched off while the attempt was in flight
      opened(ports[0]);
      try { if (o.onAutoOpen) await o.onAutoOpen(ports[0]); } catch (e) { log('auto-open handler: ' + (e && e.message)); }
    }
    return {
      counts, get prefs() { return Object.assign({}, prefs); }, get port() { return port; },
      get state() { return state; }, get reason() { return reason; }, get busy() { return busy; },
      on(f) { subs.push(f); },
      startAuto() {
        if (!serial) { setState('unsupported'); return false; }
        if (prefs.manualOff) { setState('manualOff'); return false; }
        if (!canAuto()) { setState('idle', prefs.granted ? 'off' : 'no-adapter'); return false; }
        if (busy || timer != null || state === 'connected') return true;
        searchStart = now(); attempt = 0; setState('searching'); schedule(0); return true;
      },
      poke() { if (canAuto() && !busy && state !== 'connected' && state !== 'needsTap') { if (state !== 'searching' && state !== 'lost') { searchStart = now(); attempt = 0; } schedule(0); } },   // app visible again / adapter announced: try now
      async connectManual(onRetry) {
        if (!serial) throw new Error('Web Serial is not available here');
        if (busy) { const e = new Error('A connection attempt is already running'); e.code = 'BUSY'; throw e; }
        busy = true; cancel(); prefs.manualOff = false; save(); setState('connecting', 'manual');
        try {
          counts.requestPort++;
          const p = await serial.requestPort(o.requestOptions || {allowedBluetoothServiceClassIds: [SPP], filters: [{bluetoothServiceClassId: SPP}]});
          await openWithRetries(p, cfg.openAttempts, onRetry);
          prefs.granted = true; save(); opened(p); return p;
        } catch (e) { busy = false; setState('idle', 'failed'); throw e; }
      },
      lost(why) {                                                              // the caller has already released its reader/writer
        port = null; ecuAt = null; busy = false; if (state === 'manualOff') return;
        setState('lost', why || '');
        if (canAuto()) { searchStart = now(); attempt = 0; schedule(delayFor(0)); }
      },
      released() { port = null; ecuAt = null; busy = false; if (state === 'connected') setState('idle'); },   // a normal end that is not a manual disconnect
      manualDisconnect() { prefs.manualOff = true; save(); cancel(); port = null; busy = false; ecuAt = null; setState('manualOff'); },
      setEnabled(b) { prefs.enabled = !!b; if (b) prefs.manualOff = false; save(); if (!b) { cancel(); if (state !== 'connected') setState('idle', 'off'); } else this.startAuto(); },
      ecuReply(ok) { if (ok) { ecuAt = now(); ecuSilent = false; } else ecuSilent = true; },
      ecuState() { if (state !== 'connected') return 'n/a'; if (ecuAt != null && now() - ecuAt <= cfg.ecuTtlMs) return 'responding'; return (ecuAt != null || ecuSilent) ? 'silent' : 'unknown'; },
      measured(name) { stamps[name] = now(); },
      isFresh(name, ttlMs) { return stamps[name] != null && now() - stamps[name] <= ttlMs; },
      forget(name) { delete stamps[name]; },
      resetMeasurements() { for (const k of Object.keys(stamps)) delete stamps[k]; },
      text() {
        if (state === 'connected') return this.ecuState() === 'silent' ? 'Adapter connected — waiting for vehicle data' : 'Connected';
        if (state === 'searching' || state === 'connecting') return 'Connecting automatically…';
        if (state === 'lost') return canAuto() ? 'Connection lost — reconnecting' : 'Connection lost';
        if (state === 'needsTap') return 'Tap Connect to choose your adapter';
        if (state === 'manualOff') return 'Automatic connection is off';
        return '';
      },
      cancelTimers: cancel,
    };
  }
  return {create, SPP, DEFAULTS};
})();
if (typeof module !== 'undefined') module.exports = ConnectionManager;
