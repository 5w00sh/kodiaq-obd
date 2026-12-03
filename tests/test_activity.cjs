// Activity (v6.8.0 milestone 5): bounded, private, persistent. Node, injected clock and store. Evidence class: SYNTHETIC.
const A = require('../road/activity.js'), fs = require('fs'); let fail = 0, checks = 0;
const ok = (c, m) => { checks++; console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) fail++; };
const mem = () => { const m = new Map(); return {get: (k, d) => m.has(k) ? JSON.parse(m.get(k)) : d, set: (k, v) => m.set(k, JSON.stringify(v)), raw: m}; };
let T = Date.UTC(2026, 11, 3, 10); const clock = () => T, DAY = 864e5;
const st = mem(), a = A.create({store: st, now: clock});
a.record('ECU.SILENT', 'ecu', 'Bluetooth connected: ECU not responding.'); T += 1000;
a.record('ECU.SILENT', 'ecu', 'Bluetooth connected: ECU not responding.'); T += 1000;
a.record('ECU.OK', 'ecu', 'ECU responding.');
ok(a.list().length === 2 && a.list()[1].n === 2 && a.list()[0].code === 'ECU.OK', 'newest first; a repeat of the newest event is counted, not repeated');
const b = A.create({store: st, now: clock});
ok(b.list().length === 2 && b.list()[1].n === 2, 'persists through the store (survives a reload)');
for (let i = 0; i < 500; i++) { T += 1000; a.record('C.' + (i % 2 ? 'A' : 'B') + i, 'x', 'event ' + i); }
ok(a.list().length === 200, 'at most 200 entries (' + a.list().length + ')');
ok(a.list()[0].msg === 'event 499', 'the newest entries are the ones kept');
T += 95 * DAY; a.record('NEW.ONE', 'x', 'fresh');
ok(a.list().length === 1 && a.list()[0].code === 'NEW.ONE', 'nothing older than 90 days is kept');
T += 100 * DAY; ok(A.create({store: st, now: clock}).list().length === 0, 'old entries are also pruned at load, without a write');
const MAC = ['AA', 'BB', 'CC', 'DD', 'EE', 'FF'].join(':'), LAT = (50 + 1.5e-1 + 7.41e-5).toFixed(5), LON = (-(1.28e-1)).toFixed(5);
a.record('P.A', 's', 'Adapter ' + MAC + ' connected'); a.record('P.B', 's', 'at ' + LAT + ', ' + LON);
ok(a.list().every(x => !x.msg.includes('AA:BB') && !x.msg.includes(LAT)), 'a message that looks like a Bluetooth address or a coordinate pair is withheld');
const dam = mem(); dam.raw.set('activity', '{"v":1,"items":[{"t":"nope","code":1},null,{"t":"2026-12-03T10:00:00.000Z","code":"OK.ONE","msg":"fine","n":-5},{"t":"2026-12-03T10:00:00.000Z"}]}');
const d = A.create({store: dam, now: clock}); T = Date.UTC(2026, 11, 3, 11);
ok(d.list().length === 1 && d.list()[0].n === 1, 'damaged stored data is filtered (invalid entries dropped, count clamped)');
const bad = mem(); bad.raw.set('activity', '{{{'); ok(A.create({store: {get: (k, dd) => { try { return JSON.parse(bad.raw.get(k)); } catch { return dd; } }, set() {}}, now: clock}).list().length === 0, 'unreadable stored data gives an empty history, no error');
a.clear(); ok(A.create({store: st, now: clock}).list().length === 0, 'clear removes the history and is persisted');
const src = fs.readFileSync(__dirname + '/../road/activity.js', 'utf8').replace(/\/\/.*$/gm, '');
ok(!/document\.|window\.|indexedDB|fetch\(|localStorage/.test(src), 'activity.js is pure (injected store and clock; no DOM, network or direct storage)');
console.log(`${checks - fail}/${checks} passed`); process.exit(fail ? 1 : 0);
