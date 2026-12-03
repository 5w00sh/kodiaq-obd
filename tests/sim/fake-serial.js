// Browser-side fake navigator.serial for the KODIAQ simulator (SYNTHETIC). Load AFTER tests/mock-adapter.js and sim/adapter-sim.js.
// Options in window.__SIM_SERIAL: {granted: bool (a port is already granted), persistGrant: bool (grant survives reload, like Chrome's per-origin permission),
//   events: bool (fire serial connect/disconnect events; Chrome Android may not), getPorts: bool (false removes getPorts), second: bool (two granted ports)}.
(function () {
  'use strict';
  const o = Object.assign({ignition: true, granted: false, persistGrant: true, events: false, getPorts: true, second: false}, window.__SIM_SERIAL === true ? {} : window.__SIM_SERIAL);
  const mock = window.__mock, sim = window.__sim = KobdSimCore.create({mock, answer: mock.answer}); sim.ignition = o.ignition !== false; if (o.ignition === false) mock.engine = false;
  const st = window.__simSerial = {requestPort: 0, getPorts: 0, opens: 0, openFails: 0, readers: 0, maxReaders: 0, drops: 0, writes: [], chooserShown: 0};
  const SK = '__simGrant'; let granted = o.granted || (o.persistGrant && sessionStorage.getItem(SK) === '1');
  const enc = new TextEncoder(), live = new Set(); const ev = {};
  const emit = (n) => { if (o.events) for (const f of ev[n] || []) f({type: n}); };
  class Port {
    constructor(id) { this.id = id; this._open = false; this._q = []; this._wait = null; this._err = null; this._hang = false; }
    getInfo() { return {bluetoothServiceClassId: '00001101-0000-1000-8000-00805f9b34fb'}; }
    async open() {
      if (!sim.up) { st.openFails++; throw new DOMException('Failed to open serial port.', 'NetworkError'); }
      if (mock.asleep) { st.openFails++; throw new DOMException('Failed to open serial port.', 'NetworkError'); }
      await new Promise(r => setTimeout(r, 30)); st.opens++; this._open = true; this._err = null; this._hang = false; this._closedClean = false; this._q = []; live.add(this);
      const self = this;
      this.readable = {getReader() { st.readers++; st.maxReaders = Math.max(st.maxReaders, st.readers); let released = false; return {
        read() { if (self._err) return Promise.reject(self._err); if (self._closedClean) return Promise.resolve({done: true});
          return new Promise((res, rej) => { if (self._q.length) res({value: self._q.shift(), done: false}); else self._wait = {res, rej}; }); },
        releaseLock() { if (!released) { released = true; st.readers--; } } }; }};
      this.writable = {getWriter() { return {
        async write(bytes) { if (self._err || !self._open) throw (self._err || new DOMException('The port is closed.', 'InvalidStateError'));
          for (const c of new TextDecoder().decode(bytes).split('\r').filter(Boolean)) { st.writes.push(c); const r = sim.handle(c); if (r.silence || self._hang) continue;
            setTimeout(() => { if (self._open && !self._err) self._push(c + '\r' + r.lines.join('\r') + '\r\r>'); }, r.delay || 15); } },
        releaseLock() {} }; }};
    }
    _push(s) { const v = enc.encode(s); if (this._wait) { const w = this._wait; this._wait = null; w.res({value: v, done: false}); } else this._q.push(v); }
    _kill(how) { st.drops++; if (how === 'hang') { this._hang = true; return; }
      if (how === 'close') { this._closedClean = true; if (this._wait) { const w = this._wait; this._wait = null; w.res({done: true}); } return; }
      this._err = new DOMException('The device has been lost.', 'NetworkError'); this._open = false; live.delete(this);
      if (this._wait) { const w = this._wait; this._wait = null; w.rej(this._err); } }
    async close() { this._open = false; live.delete(this); }
  }
  const ports = [new Port(1), new Port(2)];
  sim.onDrop = (how) => { for (const p of [...live]) p._kill(how); if (how !== 'hang') emit('disconnect'); };
  const serial = {
    async requestPort() { st.requestPort++; st.chooserShown++; granted = true; if (o.persistGrant) sessionStorage.setItem(SK, '1'); return ports[0]; },
    addEventListener(n, f) { (ev[n] = ev[n] || []).push(f); }, removeEventListener(n, f) { ev[n] = (ev[n] || []).filter(x => x !== f); },
  };
  if (o.getPorts) serial.getPorts = async () => { st.getPorts++; return granted ? (o.second ? [ports[0], ports[1]] : [ports[0]]) : []; };
  Object.defineProperty(navigator, 'serial', {value: serial, configurable: true});
  Object.defineProperty(sim, 'announce', {value: () => emit('connect')});
})();
