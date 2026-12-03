// OpStatus + Dashboard (v6.8.0 foundation): deterministic node tests. Evidence class: SYNTHETIC.
const OS = require('../road/status.js'), D = require('../road/homelayout.js'), fs = require('fs'); let fail = 0, checks = 0;
const ok = (c, m) => { checks++; console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) fail++; };
const mem = (init) => { const m = new Map(Object.entries(init || {})); return {get: (k, d) => m.has(k) ? JSON.parse(m.get(k)) : d, set: (k, v) => m.set(k, JSON.stringify(v)), raw: m}; };

// ---- status: enumerate every combination of the inputs and prove no contradiction can be displayed
const conns = ['idle', 'searching', 'connecting', 'connected', 'lost', 'needsTap', 'manualOff', 'unsupported'], ecus = ['n/a', 'responding', 'silent', 'unknown'];
const gpss = ['ok', 'coarse', 'lost', 'searching', 'off', 'denied', 'unsupported'], persists = ['ok', 'retrying', 'full'];
let n = 0, bad = [], codes = new Set(), unknownCode = [];
for (const conn of conns) for (const ecu of ecus) for (const gps of gpss) for (const persist of persists) for (const active of [false, true]) for (const demo of [false, true]) for (const serial of [true, false]) for (const phoneRec of [true, false]) for (const phone of [true, false]) {
  const s = {conn, ecu, gps, persist, serial, demo, phoneRec, canAuto: phone, journey: {active, phone}, gpsAcc: 7, attempt: 2, pending: 3, persistError: 'QuotaExceededError', connReason: 'no-adapter'};
  const m = OS.build(s); n++;
  for (const r of m.records) { codes.add(r.code); if (!OS.CAT[r.code]) unknownCode.push(r.code); }
  // a real combination cannot have ecu responding unless connected: normalise like the app does, then check contradictions
  const real = (conn === 'connected' || ecu === 'n/a' || ecu === 'unknown') || true;
  const c = OS.contradictions(m); if (c.length) bad.push(JSON.stringify(s) + ' => ' + c.join('; '));
}
ok(n === 8*4*7*3*2*2*2*2*2, `enumerated ${n} input combinations`);
ok(bad.length === 0, `no contradictory statement pair in any combination (${bad.length} found${bad[0] ? ': ' + bad[0] : ''})`);
ok(unknownCode.length === 0, 'every displayed code is in the catalogue');
ok([...codes].length >= 30, `${codes.size} distinct codes are reachable`);
const all = Object.values(OS.CAT);
ok(all.every(c => /^[A-Z]+(\.[A-Z]+)+$/.test(c.code)), 'codes are stable dotted identifiers (i18n keys)');
ok(all.every(c => OS.SEV.includes(c.sev)), 'every severity is one of ok/info/unknown/attn/fault');
const msgs = []; for (const c of all) { const f = typeof c.msg === 'function' ? c.msg({attempt: 3, pending: 2, acc: 9, error: 'X'}) : c.msg; msgs.push(f); }
ok(msgs.every(t => t && t.length > 8 && !/something went wrong|limited functionality|^error\b|\bhealthy\b/i.test(t)), 'no forbidden or empty message');
// reference wordings
const pick = s => OS.build(s).records.reduce((a, r) => (a[r.sub] = r, a), {});
let r = pick({conn: 'connected', ecu: 'silent', serial: true, gps: 'ok'});
ok(r.ecu.msg === 'Bluetooth connected: ECU not responding.' && /Cause not established/.test(r.ecu.reason), 'ECU silent: exact reference wording, cause not established');
r = pick({conn: 'idle', serial: true, gps: 'ok', journey: {active: true, phone: true}});
ok(r.journey.msg === 'Phone-only recording active: engine measurements unavailable.' && r.fuel.sev === 'unknown' && r.ecu.sev === 'unknown', 'phone-only: exact wording; fuel and ECU unknown, never ok');
r = pick({conn: 'connected', ecu: 'responding', serial: true, gps: 'lost', journey: {active: true, phone: true}});
ok(r.gps.msg === 'GPS signal lost: location recording paused.' && r.journey.code === 'JOURNEY.HYBRID', 'GPS lost: exact wording; hybrid journey stays recording');
r = pick({conn: 'connected', ecu: 'responding', serial: true, gps: 'ok', persist: 'full', pending: 9, journey: {active: true, phone: true}});
ok(r.storage.msg === 'Storage full: new measurements cannot be saved.' && r.journey.sev === 'fault', 'storage full: exact wording; journey is a fault, not ok');
r = pick({conn: 'lost', canAuto: true, attempt: 3, serial: true, gps: 'ok', journey: {active: true, phone: true}});
ok(/reconnecting automatically/.test(r.adapter.msg) && /attempt 3/.test(r.adapter.recovery) && r.journey.code === 'JOURNEY.PHONEONLY', 'connection lost: reconnect stated with attempt count; journey continues phone-only');
const dm = OS.build({demo: true, conn: 'idle', serial: true, gps: 'ok', journey: {active: true}});
ok(dm.simulated && dm.records.filter(x => x.simulated).map(x => x.sub).sort().join() === 'adapter,ecu,fuel,journey', 'demo conditions are identified as simulated');
ok(OS.build({}).unknown.some(x => x.sub === 'backup') && OS.build({}).unknownLoud.length === 0 && OS.build({}).notYetReported.length >= 8, 'unobservable subsystems are listed as not yet reported / unknown, not invented');
const ev = OS.build({conn: 'connected', ecu: 'responding', serial: true, gps: 'ok', gpsAcc: 6}).records.map(x => x.evidence).join(' ');
ok(!/([0-9A-F]{2}:){5}[0-9A-F]{2}/i.test(ev) && !/\b(lat|lon|lng)\b|\d+\.\d{4,}/i.test(ev), 'evidence carries counters only: no addresses or coordinates');
const src = fs.readFileSync(__dirname + '/../road/status.js', 'utf8');
ok(!/document\.|window\.|localStorage|Date\.now|fetch\(/.test(src), 'status.js is pure (no DOM, storage, clock or network)');

// ---- dashboard
const TILES = [{id: 'a', title: 'A', autoAdd: true}, {id: 'b', title: 'B', autoAdd: true}, {id: 'c', title: 'C'}, {id: 'e', title: 'E', essential: true, sizes: ['m', 'w']}], DEF = [{id: 'a', sz: 'm'}, {id: 'b', sz: 's'}, {id: 'e', sz: 'm'}];
let st = mem(), d = D.create({store: st, tiles: TILES, defaults: DEF});
ok(d.items().map(x => x.id).join() === 'a,b,e', 'defaults on first run');
d.move('b', -1); ok(d.items().map(x => x.id).join() === 'b,a,e', 'move earlier');
ok(d.move('b', -1) === false, 'move at the edge is a no-op');
d.resize('a'); ok(d.items().find(x => x.id === 'a').sz === 'l', 'resize cycles m → l');
d.resize('e'); ok(d.items().find(x => x.id === 'e').sz === 'w', 'resize respects the tile\'s allowed sizes');
ok(d.remove('e') === false && d.has('e'), 'an essential tile cannot be removed');
ok(d.remove('b') && !d.has('b') && d.available().map(x => x.id).includes('b'), 'remove tile; it becomes available to add back');
ok(d.add('c') && d.items().at(-1).id === 'c' && d.add('c') === false, 'add once, never twice');
d.setOrder(['e', 'c', 'a']); ok(d.items().map(x => x.id).join() === 'e,c,a', 'setOrder (drag result)');
const d2 = D.create({store: st, tiles: TILES, defaults: DEF});
ok(d2.items().map(x => x.id + x.sz).join() === 'ew,cm,al', 'layout persists across loads');
// damaged / hostile stored values
for (const [name, raw] of [['string', '"x"'], ['no items', '{"v":1}'], ['null', 'null'], ['garbage', '{{{']]) {
  const s = mem(); s.raw.set('dash', raw); const g = D.create({store: {get: (k, dd) => { try { return JSON.parse(s.raw.get(k)); } catch { return dd; } }, set() {}}, tiles: TILES, defaults: DEF});
  ok(g.items().map(x => x.id).join() === 'a,b,e', `damaged layout (${name}) falls back to defaults`);
}
const s3 = mem({dash: JSON.stringify({v: 1, items: [{id: 'zzz', sz: 'm'}, {id: 'a', sz: 'x'}, {id: 'a', sz: 'm'}, {id: 'c', sz: 'l'}], known: ['a', 'b', 'c', 'e']})});
const g3 = D.create({store: s3, tiles: TILES, defaults: DEF});
ok(g3.items().map(x => x.id + x.sz).join() === 'am,cl', 'unknown tiles dropped, duplicates dropped, invalid size → default; a tile the user removed stays removed');
const s4 = mem({dash: JSON.stringify({v: 1, items: [{id: 'a', sz: 'm'}], known: ['a']})});
ok(D.create({store: s4, tiles: TILES, defaults: DEF}).items().map(x => x.id).join() === 'a,b', 'a tile introduced later with autoAdd is offered once');
const dsrc = fs.readFileSync(__dirname + '/../road/homelayout.js', 'utf8');
ok(!/document\.|window\.|indexedDB|JStore|RoadStore/.test(dsrc.replace(/\/\/.*$/gm, '')), 'homelayout.js cannot touch the DOM, journal or road records');
d.reset(); ok(d.items().map(x => x.id).join() === 'a,b,e', 'reset restores defaults');
const hsrc = fs.readFileSync(__dirname + '/../road/home.js', 'utf8').replace(/\/\/.*$/gm, '');
ok(!/Math\.random|synthetic|demo vehicle|SYN \d|£\d|\b\d{2,}\.\d+\s*(L|mpg|km)\b/i.test(hsrc), 'home.js contains no sample figures, random values or prototype data: every number arrives through deps');
console.log(`${checks - fail}/${checks} passed`); process.exit(fail ? 1 : 0);
