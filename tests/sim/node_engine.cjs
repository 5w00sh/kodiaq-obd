// Node line-protocol wrapper around the KODIAQ simulator core (used by tools/simbt for the real-Bluetooth Tier B simulator). SYNTHETIC.
// stdin: one JSON per line: {"cmd":"010C"} -> stdout {"lines":[...],"delay":15} | {"silence":true};  {"op":{...}} -> {"ok":true}; {"get":"state"} -> {...}
// It loads tests/mock-adapter.js (the vehicle model) inside a sandbox, so no browser is needed.
const fs = require('fs'), vm = require('vm'), path = require('path'), readline = require('readline');
const sandbox = {Date, Math, console, setTimeout, clearTimeout, setInterval, clearInterval, TextEncoder, TextDecoder, DOMException: class extends Error {}, Event: class {}};
sandbox.window = sandbox; sandbox.navigator = {}; vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'mock-adapter.js'), 'utf8'), sandbox);
const Core = require('./adapter-sim.js'); const mock = sandbox.__mock;
const sim = Core.create({mock, answer: mock.answer});
const rl = readline.createInterface({input: process.stdin});
const out = o => process.stdout.write(JSON.stringify(o) + '\n');
rl.on('line', line => {
  let m; try { m = JSON.parse(line); } catch { return out({error: 'bad json'}); }
  try {
    if (m.cmd != null) return out(sim.handle(m.cmd));
    if (m.op) { sim.op(m.op); return out({ok: true}); }
    if (m.get === 'state') return out({up: sim.up, ignition: sim.ignition, ecu: sim.ecu, faults: sim.faults, engine: mock.engine, log: sim.log.length});
  } catch (e) { out({error: String(e.message)}); }
});
