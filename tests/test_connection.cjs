// ConnectionManager (v6.7.5a): deterministic Node tests with a fake serial API and a virtual clock. Evidence class: SYNTHETIC.
const CM = require('../road/connection.js'); let fail = 0, checks = 0;
const ok = (c, m) => { checks++; console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) fail++; };
function world(opts = {}) {
  let t = 1e6, id = 1; const timers = new Map(), store = {};
  const clock = {now: () => t, set: (f, ms) => { const i = id++; timers.set(i, {at: t + ms, f}); return i; }, clr: i => timers.delete(i),
    async advance(ms) { const end = t + ms; for (;;) { await flush(); let n = null, ni = null; for (const [i, x] of timers) if (x.at <= end && (!n || x.at < n.at)) { n = x; ni = i; } if (!n) break; timers.delete(ni); t = Math.max(t, n.at); n.f(); } t = end; await flush(); }, pending: () => timers.size};
  const flush = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };
  const ev = {};
  const serial = {granted: opts.granted || [], opens: 0, requestPorts: 0, getPortsCalls: 0, chooserPort: null, listeners: ev,
    async getPorts() { serial.getPortsCalls++; if (opts.getPortsThrows) throw new Error('x'); return serial.granted.slice(); },
    async requestPort() { serial.requestPorts++; if (!serial.chooserPort) { const e = new Error('none'); e.name = 'NotFoundError'; throw e; } serial.granted.push(serial.chooserPort); return serial.chooserPort; },
    addEventListener(n, f) { (ev[n] = ev[n] || []).push(f); }, emit(n, x) { for (const f of ev[n] || []) f(x); }};
  if (opts.noGetPorts) delete serial.getPorts;
  const mkPort = (failOpens = 0) => { const p = {isOpen: false, openCalls: 0, failOpens, async open() { p.openCalls++; serial.opens++; await Promise.resolve(); if (p.failOpens > 0) { p.failOpens--; throw new DOMException('Failed to open serial port.', 'NetworkError'); } p.isOpen = true; }, async close() { p.isOpen = false; }}; return p; };
  let want = true; const opened = [];
  const m = CM.create({serial: opts.noSerial ? null : serial, now: clock.now, setTimer: clock.set, clearTimer: clock.clr, wantAuto: () => want,
    storage: {get: k => store[k] || null, set: (k, v) => { store[k] = v; }}, config: opts.config, onAutoOpen: async p => { opened.push(p); }});
  return {m, clock, serial, mkPort, store, setWant: v => { want = v; }, opened};
}
(async () => {
  // 1. auto reconnect uses getPorts only, never the chooser
  { const w = world(); const p = w.mkPort(); w.serial.granted = [p]; w.m.setEnabled(true); w.store.autoconn = JSON.stringify({enabled: true, manualOff: false, granted: true});
    const w2 = world(); const p2 = w2.mkPort(); w2.serial.granted = [p2]; w2.store.autoconn = JSON.stringify({enabled: true, granted: true});
    const m2 = CM.create({serial: w2.serial, now: w2.clock.now, setTimer: w2.clock.set, clearTimer: w2.clock.clr, storage: {get: k => w2.store[k] || null, set: (k, v) => { w2.store[k] = v; }}, onAutoOpen: async p => { w2.opened.push(p); }});
    m2.startAuto(); await w2.clock.advance(10);
    ok(m2.state === 'connected' && p2.isOpen && w2.opened.length === 1, 'remembered adapter reconnects automatically with no chooser');
    ok(w2.serial.requestPorts === 0 && m2.counts.requestPort === 0, 'the chooser (requestPort) was never opened automatically'); }
  // 2. nothing granted / several granted / no getPorts => needs a tap, never guesses, no retry storm
  for (const [label, granted, extra] of [['no granted port', [], {}], ['two granted ports (never guess)', 2, {}]]) {
    const w = world(); w.store.autoconn = JSON.stringify({enabled: true, granted: true}); w.serial.granted = granted === 2 ? [w.mkPort(), w.mkPort()] : [];
    const m = CM.create({serial: w.serial, now: w.clock.now, setTimer: w.clock.set, clearTimer: w.clock.clr, storage: {get: k => w.store[k] || null, set: (k, v) => { w.store[k] = v; }}});
    m.startAuto(); await w.clock.advance(120000);
    ok(m.state === 'needsTap' && w.serial.opens === 0 && w.serial.requestPorts === 0 && w.clock.pending() === 0, `${label}: needs a tap, opens nothing, no chooser, no timer left running`);
    ok(m.text() === 'Tap Connect to choose your adapter', `${label}: plain-English status`); }
  { const w = world({noGetPorts: true}); w.store.autoconn = JSON.stringify({enabled: true, granted: true});
    const m = CM.create({serial: w.serial, now: w.clock.now, setTimer: w.clock.set, clearTimer: w.clock.clr, storage: {get: k => w.store[k] || null, set: (k, v) => { w.store[k] = v; }}});
    ok(m.startAuto() === false && w.serial.requestPorts === 0, 'browser without getPorts: automatic path declines, one-tap fallback only'); }
  // 3. a first manual connect remembers the adapter; chooser used exactly once
  { const w = world(); const p = w.mkPort(); w.serial.chooserPort = p; await w.m.connectManual(); ok(w.m.state === 'connected' && w.m.prefs.granted && w.serial.requestPorts === 1, 'manual connect: chooser once, adapter remembered');
    ok(JSON.parse(w.store.autoconn).granted === true, 'the grant flag is persisted'); }
  // 4. concurrency: a second connect while one is running is refused; no double open
  { const w = world(); const p = w.mkPort(); w.serial.chooserPort = p; const a = w.m.connectManual(); let code = null; try { await w.m.connectManual(); } catch (e) { code = e.code; } await a;
    ok(code === 'BUSY' && p.openCalls === 1, 'concurrent connect refused (BUSY); the port was opened exactly once'); }
  // 5. asleep adapter: three attempts then a clear failure flag
  { const w = world(); const p = w.mkPort(5); w.serial.chooserPort = p; let err = null, retries = 0; const pr = w.m.connectManual(() => retries++).catch(e => { err = e; }); await w.clock.advance(10000); await pr;
    ok(err && err.openFailed === true && p.openCalls === 3 && retries === 2, 'asleep adapter: 3 open attempts, openFailed flagged'); ok(w.m.state === 'idle' && !w.m.busy, 'manager left idle and not busy after the failure'); }
  // 6. backoff is bounded and monotone; switches to slow after five minutes; stops when parked
  { const w = world(); const p = w.mkPort(1e9); w.serial.granted = [p]; w.store.autoconn = JSON.stringify({enabled: true, granted: true});
    const m = CM.create({serial: w.serial, now: w.clock.now, setTimer: w.clock.set, clearTimer: w.clock.clr, storage: {get: k => w.store[k] || null, set: (k, v) => { w.store[k] = v; }}});
    const times = []; const orig = p.open; p.open = async () => { times.push(w.clock.now()); return orig.call(p); };
    m.startAuto(); await w.clock.advance(15 * 60 * 1000);
    const gaps = times.slice(1).map((x, i) => x - times[i]);
    ok(gaps.every((g, i) => i === 0 || g >= gaps[i - 1]), `backoff gaps never shrink: ${gaps.slice(0, 8).map(g => g / 1000).join(',')}…`);
    ok(Math.max(...gaps) <= 120000 && gaps[0] >= 5000, 'every gap between 5 s and 120 s');
    const fastCount = times.filter(x => x - times[0] < 5 * 60 * 1000).length, slowCount = times.length - fastCount;
    ok(times.length < 40 && fastCount <= 14 && slowCount <= 6, `bounded attempts over 15 min (${times.length} total: ${fastCount} fast + ${slowCount} slow)`);
    ok(w.serial.requestPorts === 0, 'no chooser during the retries'); }
  // 7. parked (wantAuto false): no attempts at all; resumes on poke
  { const w = world(); const p = w.mkPort(); w.serial.granted = [p]; w.store.autoconn = JSON.stringify({enabled: true, granted: true}); w.setWant(false);
    const m = CM.create({serial: w.serial, now: w.clock.now, setTimer: w.clock.set, clearTimer: w.clock.clr, wantAuto: () => false, storage: {get: k => w.store[k] || null, set: (k, v) => { w.store[k] = v; }}});
    m.startAuto(); await w.clock.advance(600000); ok(w.serial.opens === 0 && w.serial.getPortsCalls === 0, 'parked: the adapter is never touched'); }
  // 8. manual disconnect is respected and persisted until the user reconnects
  { const w = world(); const p = w.mkPort(); w.serial.chooserPort = p; await w.m.connectManual(); w.m.manualDisconnect();
    ok(w.m.state === 'manualOff' && w.m.text() === 'Automatic connection is off', 'manual disconnect: auto is off');
    w.m.startAuto(); w.m.poke(); w.serial.emit('connect', {}); await w.clock.advance(600000); ok(w.serial.getPortsCalls === 0 && w.serial.opens === 1, 'auto, poke and connect events do nothing after a manual disconnect');
    const m2 = CM.create({serial: w.serial, now: w.clock.now, setTimer: w.clock.set, clearTimer: w.clock.clr, storage: {get: k => w.store[k] || null, set: (k, v) => { w.store[k] = v; }}});
    ok(m2.prefs.manualOff === true && m2.startAuto() === false, 'the manual-off choice survives an app restart');
    await m2.connectManual().catch(() => {}); ok(m2.prefs.manualOff === false, 'tapping Connect re-enables automatic connection'); }
  // 9. loss -> automatic reconnection; reconnect succeeds; opened exactly once per loss
  { const w = world(); const p = w.mkPort(); w.serial.chooserPort = p; await w.m.connectManual(); const opensBefore = w.serial.opens;
    p.isOpen = false; w.m.lost('read failed'); ok(w.m.state === 'lost' && w.m.text() === 'Connection lost — reconnecting', 'loss is reported in plain English and reconnection starts');
    await w.clock.advance(6000); ok(w.m.state === 'connected' && w.serial.opens === opensBefore + 1 && w.opened.length === 1, 'reconnected once, one open, via getPorts (no chooser)'); ok(w.serial.requestPorts === 1, 'still only the original chooser use'); }
  // 10. adapter disappears for a long time then returns: reconnects in the slow phase
  { const w = world(); const p = w.mkPort(); w.serial.chooserPort = p; await w.m.connectManual(); p.failOpens = 1e9; p.isOpen = false; w.m.lost('gone'); await w.clock.advance(20 * 60 * 1000);
    ok(w.m.state !== 'connected', 'still searching after 20 minutes'); p.failOpens = 0; await w.clock.advance(130000); ok(w.m.state === 'connected', 'adapter returns after 20+ minutes: reconnected'); }
  // 11. a serial 'connect' event triggers an immediate attempt; 'disconnect' for another port is ignored by the caller (manager has no port handle)
  { const w = world(); const p = w.mkPort(); w.serial.chooserPort = p; await w.m.connectManual(); p.isOpen = false; w.m.lost('x'); p.failOpens = 1e9; await w.clock.advance(60000); p.failOpens = 0; w.m.poke(); await w.clock.advance(10); ok(w.m.state === 'connected', 'poke (app visible / connect event) reconnects immediately'); }
  // 12. switching automatic off cancels any pending attempt
  { const w = world(); const p = w.mkPort(); w.serial.chooserPort = p; await w.m.connectManual(); p.isOpen = false; p.failOpens = 1e9; w.m.lost('x'); w.m.setEnabled(false); const o0 = w.serial.opens; await w.clock.advance(600000);
    ok(w.serial.opens === o0 && w.clock.pending() === 0, 'automatic connection off: no further attempts, no timers'); }
  // 13. getPorts throwing is retried with backoff, not fatal
  { const w = world({getPortsThrows: true}); w.store.autoconn = JSON.stringify({enabled: true, granted: true});
    const m = CM.create({serial: w.serial, now: w.clock.now, setTimer: w.clock.set, clearTimer: w.clock.clr, storage: {get: k => w.store[k] || null, set: (k, v) => { w.store[k] = v; }}});
    m.startAuto(); await w.clock.advance(300000); ok(m.state === 'searching' && w.serial.getPortsCalls >= 5 && w.serial.getPortsCalls <= 14, `getPorts failing: bounded retries (${w.serial.getPortsCalls})`); }
  // 14. three independent facts: adapter, ECU, measurement
  { const w = world(); const p = w.mkPort(); w.serial.chooserPort = p; await w.m.connectManual();
    ok(w.m.ecuState() === 'unknown' && w.m.text() === 'Connected', 'adapter connected, ECU not yet heard from: not claimed as responding');
    w.m.ecuReply(false); ok(w.m.ecuState() === 'silent' && w.m.text() === 'Adapter connected — waiting for vehicle data', 'adapter connected + ECU silent => waiting for vehicle data');
    w.m.ecuReply(true); ok(w.m.ecuState() === 'responding', 'a valid reply => ECU responding');
    w.m.measured('rpm'); ok(w.m.isFresh('rpm', 10000) && !w.m.isFresh('coolant', 10000), 'a measurement is fresh only if it was actually received'); await w.clock.advance(11000);
    ok(!w.m.isFresh('rpm', 10000), 'a measurement older than its limit is stale'); await w.clock.advance(10000); ok(w.m.ecuState() === 'silent', 'ECU with no valid reply for 20 s is reported silent, not responding');
    w.m.resetMeasurements(); ok(!w.m.isFresh('rpm', 1e12), 'measurements are cleared when the link is dropped'); }
  // 15. no serial support
  { const w = world({noSerial: true}); ok(w.m.state === 'unsupported' && w.m.startAuto() === false, 'no Web Serial: unsupported, never throws'); }
  // 16. corrupt stored preferences are tolerated (SI-2)
  { const w = world(); w.store.autoconn = '{"enabled":"yes","manualOff":{"x":1},"granted":"1"'; const m = CM.create({serial: w.serial, now: w.clock.now, setTimer: w.clock.set, clearTimer: w.clock.clr, storage: {get: k => w.store[k] || null, set() {}}});
    ok(m.prefs.enabled === true && m.prefs.manualOff === false && m.prefs.granted === false, 'corrupt preference record falls back to safe defaults (never auto-connects)'); }
  console.log(`${checks} checks, ${fail ? fail + ' FAILED' : 'ALL OK'}`); process.exit(fail ? 1 : 0);
})();
