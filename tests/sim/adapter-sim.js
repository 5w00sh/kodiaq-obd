// KODIAQ SIMULATOR core (engineering test capability; every result is SYNTHETIC unless stated otherwise).
// One adapter+vehicle simulation used three ways: (A) in the browser behind a fake navigator.serial (sim/fake-serial.js), (B) in Node behind a real Bluetooth
// RFCOMM link (tools/simbt, which loads this file and tests/mock-adapter.js into a sandbox), (C) in unit tests. It layers FAULTS on the existing vehicle model
// (mock.answer), so vehicle capability and behaviour stay in one place. The banner always says SYNTHETIC so the app can refuse it outside the test origin.
(function (root) {
  'use strict';
  const BANNER = 'ELM327 v2.2 KODIAQ-SIM-ELM327 SYNTHETIC';
  function mask(base, pids) { let m = 0; for (const p of pids) { const i = p - base - 1; if (i >= 0 && i < 32) m |= (1 << (31 - i)) >>> 0; }
    return [(m >>> 24) & 255, (m >>> 16) & 255, (m >>> 8) & 255, m & 255].map(x => x.toString(16).toUpperCase().padStart(2, '0')).join(''); }
  function create({mock, answer, rand}) {
    const rnd = rand || (() => { let s = 20261202; return () => (s = (s * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff; })();   // deterministic
    const sim = {
      up: true,                 // adapter available (false: open() fails, like a switched-off or out-of-range adapter)
      ignition: true,           // false: the adapter answers, the ECU does not (UNABLE TO CONNECT / NO DATA)
      ecu: 'ok',                // 'ok' | 'silent' (NO DATA) | 'dead' (no reply at all, the adapter times out)
      replyMs: 15,              // base latency of an answer
      faults: {},               // '0C' -> {kind:'delay',ms} | {kind:'malformed',how:'truncate|garbage|control|short'} | {kind:'stale'} | {kind:'nodata'} | {kind:'dead'}
      capabilities: null,       // null = the full Kodiaq list; or an array of PID numbers for a different vehicle (bitmaps follow it)
      log: [], frozen: {},
      handle(raw) {             // -> {lines, delay} | {silence:true}
        const c = String(raw).trim().toUpperCase(); sim.log.push(c);
        if (c === 'ATZ') return {lines: [BANNER], delay: 100};
        if (c.startsWith('AT')) return {lines: answer(c), delay: sim.replyMs};
        if (sim.ecu === 'dead') return {silence: true};
        if (!sim.ignition || sim.ecu === 'silent') return {lines: c === '0100' ? ['UNABLE TO CONNECT'] : ['NO DATA'], delay: c === '0100' ? 400 : sim.replyMs};
        const m = /^01([0-9A-F]{2})$/.exec(c), key = m ? m[1] : null; let lines;
        if (m && sim.capabilities) { const pid = parseInt(m[1], 16);
          if (pid % 0x20 === 0) { const more = sim.capabilities.some(p => p > pid && p <= pid + 0x20); lines = ['41' + m[1] + mask(pid, sim.capabilities)]; if (!more) lines = ['41' + m[1] + mask(pid, sim.capabilities)]; }
          else if (!sim.capabilities.includes(pid)) lines = ['NO DATA']; }
        if (!lines) lines = answer(c);
        const f = key && sim.faults[key]; let delay = sim.replyMs;
        if (f) {
          if (f.kind === 'dead') return {silence: true};
          if (f.kind === 'nodata') lines = ['NO DATA'];
          else if (f.kind === 'delay') delay += f.ms || 3000;
          else if (f.kind === 'stale') { if (!sim.frozen[key]) sim.frozen[key] = lines.slice(); lines = sim.frozen[key]; }
          else if (f.kind === 'malformed') lines = lines.map(l => f.how === 'truncate' ? l.slice(0, Math.max(2, Math.floor(l.length / 2))) : f.how === 'control' ? l.slice(0, 4) + '\u0000\u0007' + l.slice(4) : f.how === 'short' ? l.slice(0, 4) : l.replace(/[0-9A-F]/g, () => 'GHXZ?'[Math.floor(rnd() * 5)]));
        }
        return {lines, delay};
      },
      // ---- scenario operations (all deterministic) ----
      op(o) {
        switch (o.op) {
          case 'adapter': sim.up = !!o.up; if (!o.up && sim.onDrop) sim.onDrop(o.how || 'error'); break;
          case 'drop': if (sim.onDrop) sim.onDrop(o.how || 'error'); break;      // 'error' | 'hang' | 'close'
          case 'ignition': sim.ignition = !!o.on; if (!o.on) mock.engine = false; break;
          case 'engine': mock.engine = !!o.on; if (o.on) { sim.ignition = true; mock.crankUntil = Date.now() + 1500; } break;
          case 'cruise': mock.cruise = o.kmh; break;
          case 'ecu': sim.ecu = o.mode; break;
          case 'fault': sim.faults[o.pid.toUpperCase()] = o.spec; delete sim.frozen[o.pid.toUpperCase()]; break;
          case 'clearFault': delete sim.faults[o.pid.toUpperCase()]; delete sim.frozen[o.pid.toUpperCase()]; break;
          case 'capabilities': sim.capabilities = o.pids; break;
          case 'fuel': if (o.pct != null) mock.fuelPct = o.pct; if (o.burn != null) mock.fuelBurn = o.burn; break;
          case 'dpf': if (o.regen != null) mock.dpfRegen = !!o.regen; if (o.soot != null) mock.dpfTrigPct = o.soot; break;
          case 'coolant': mock.coolantC = o.c; break;
          case 'mode03': mock.mode03 = o.lines; break;
          case 'latency': sim.replyMs = o.ms; break;
          default: throw new Error('unknown simulator op ' + o.op);
        }
      },
    };
    return sim;
  }
  const api = {create, BANNER};
  if (typeof module !== 'undefined') module.exports = api; else root.KobdSimCore = api;
})(typeof window !== 'undefined' ? window : globalThis);
