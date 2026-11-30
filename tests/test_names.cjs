// Automatic street names: matcher + runner with injected fakes (no network). The real export is only used to COUNT the tiles a lookup would need (offline, aggregates only).
const assert = require('node:assert/strict'), fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const N = require('../road/names.js'), model = require('../road/analytics.js'), {readRoadCsv} = require('../road/csv.js');
let n = 0; const check = async (name, fn) => { await fn(); n++; console.log('PASS ' + name); };
const M = 111320, LAT0 = 54.00, LON0 = -2.00, kx = M * Math.cos(LAT0 * Math.PI / 180);
const pt = (north, east) => [LAT0 + north / M, LON0 + east / kx];
const sec = (key, n1, e1, n2, e2, name) => ({key, coords: [pt(n1, e1), pt(n2, e2)], name: name || N.UNNAMED});
const way = (name, pts, tags = {}) => ({type: 'way', tags: {highway: 'residential', ...(name ? {name} : {}), ...tags}, geometry: pts.map(([a, b]) => { const [la, lo] = pt(a, b); return {lat: la, lon: lo}; })});
const names = (sections, ways, o) => N.match(sections, N.parseWays({elements: ways}), o);
(async () => {
  await check('a section on a named road gets that name, with evidence and confidence', () => {
    const r = names([sec(1, 0, 2, 80, 2)], [way('Alpha Street', [[-50, 0], [200, 0]])]); const x = r.get(1); assert.equal(x.name, 'Alpha Street'); assert.equal(x.confidence, 'High'); assert.ok(x.share >= 0.9 && x.meanM < 3);
  });
  await check('a parallel service road 15 m away does not steal the name: the road the section actually lies on wins', () => {
    const r = names([sec(1, 0, 1, 80, 1)], [way('Alpha Street', [[-50, 0], [200, 0]]), way('Service Lane', [[-50, 15], [200, 15]], {highway: 'service'})]); assert.equal(r.get(1).name, 'Alpha Street');
  });
  await check('at a junction the crossing road is ignored by bearing; the section along the cross road gets the cross road name', () => {
    const ways = [way('Alpha Street', [[-100, 0], [200, 0]]), way('Cross Road', [[100, -200], [100, 200]])], r = names([sec(1, 60, 1, 140, 1), sec(2, 99, -80, 101, 0)], ways);
    assert.equal(r.get(1).name, 'Alpha Street', 'section running through the junction stays on its own road'); assert.equal(r.get(2).name, 'Cross Road');
  });
  await check('two different names equally close (shared geometry) is AMBIGUOUS: left unnamed, not guessed', () => {
    const r = names([sec(1, 0, 0, 80, 0)], [way('Bridge Street', [[-50, 0.5], [200, 0.5]]), way('Old Turnpike', [[-50, -0.5], [200, -0.5]])]); assert.equal(r.size, 0);
  });
  await check('a section far from any road (> 12 m) stays unnamed: never a nearest-guess', () => {
    assert.equal(names([sec(1, 0, 30, 80, 30)], [way('Alpha Street', [[-50, 0], [200, 0]])]).size, 0); assert.equal(names([sec(1, 0, 11, 80, 11)], [way('Alpha Street', [[-50, 0], [200, 0]])]).size, 1, '11 m is within tolerance');
  });
  await check('roads for cars only: footways/paths/cycleways are never used; ref is the fallback when there is no name', () => {
    assert.equal(names([sec(1, 0, 0, 80, 0)], [way('Park Footpath', [[-50, 0], [200, 0]], {highway: 'footway'})]).size, 0);
    const r = names([sec(1, 0, 0, 80, 0)], [way(null, [[-50, 0], [200, 0]], {highway: 'primary', ref: 'A4174'})]); assert.equal(r.get(1).name, 'A4174'); assert.equal(r.get(1).viaRef, true);
  });
  await check('names the data already has are never overwritten (recorded or user-given)', () => {
    const r = names([sec(1, 0, 0, 80, 0, 'My Own Name'), sec(2, 100, 0, 180, 0)], [way('Alpha Street', [[-50, 0], [300, 0]])]); assert.ok(!r.has(1)); assert.equal(r.get(2).name, 'Alpha Street');
  });
  await check('a section that partly leaves the road is named only when most of it agrees (share >= 60%) and no rival dominates', () => {
    const half = names([sec(1, 0, 0, 80, 0)], [way('Alpha Street', [[-50, 0], [25, 0]])]); assert.equal(half.size, 0, 'only 4 of 9 samples (44%) lie on a named road');
    const most = names([sec(1, 0, 0, 80, 0)], [way('Alpha Street', [[-50, 0], [64, 0]])]); assert.equal(most.size, 1);
  });
  await check('tiles are the existing 0.02 x 0.03 degree grid and the request contains ONLY rounded tile bounds', () => {
    const [a, b] = N.tileOf(54.005, -2.005), q = N.query(a, b); assert.deepEqual([a, b], [2700, -67]); assert.deepEqual(N.tileBounds(a, b).map(v => +v.toFixed(2)), [54, -2.01, 54.02, -1.98]);
    assert.ok(q.includes('(54.00,-2.01,54.02,-1.98)')); assert.ok(!/54\.005|-2\.005/.test(q), 'no exact position leaks into the request'); assert.ok(/footway/.test(q) && /name\|ref/.test(q));
  });
  const secs = [sec(1, 0, 0, 80, 0), sec(2, 80, 0, 160, 0), sec(3, 5000, 5000, 5080, 5000)];       // second tile far away
  const mkDeps = o => { const calls = [], done = new Set(o.done || []), applied = []; return {calls, done, applied, fetchTile: async (a, b, q) => { calls.push([a, b, q]); if (o.fail) throw Error('offline'); return {elements: [way('Alpha Street', [[-50, 0], [300, 0]])]}; },
    isDone: k => done.has(k), markDone: k => done.add(k), apply: async m => { applied.push(m); }, sleep: async () => {}, online: () => o.online !== false, progress: p => calls.push(['progress', p.done, p.total]), ...o.extra}; };
  await check('runner: one request per tile with unnamed sections, results applied per tile, tiles marked done only after success', async () => {
    const d = mkDeps({}), r = await N.run(secs, d); assert.equal(r.tiles, 2); assert.equal(r.fetched, 2); assert.equal(d.calls.filter(c => typeof c[2] === 'string').length, 2); assert.equal(d.applied.length, 2); assert.equal(d.done.size, 2); assert.equal(r.named, 2); assert.equal(r.failed, false);
  });
  await check('runner: idempotent (finished tiles are never asked again) and skips tiles whose sections are all named', async () => {
    const d = mkDeps({done: [N.tileKey(...N.tileOf(...pt(40, 0)))]}), r = await N.run(secs, d); assert.equal(r.fetched, 1); const d2 = mkDeps({}); await N.run(secs.map(s => ({...s, name: 'X'})), d2); assert.equal(d2.calls.length, 0);
  });
  await check('runner: a failed or offline lookup stops cleanly, marks nothing done, applies nothing, and can be retried', async () => {
    const d = mkDeps({fail: true}), r = await N.run(secs, d); assert.equal(r.failed, true); assert.equal(d.done.size, 0); assert.equal(d.applied.length, 0); const off = mkDeps({online: false}); assert.equal((await N.run(secs, off)).failed, true); assert.equal(off.calls.length, 0, 'offline: no request at all');
  });
  await check('runner: waits between requests (fair use) and reports progress', async () => {
    let slept = 0; const d = mkDeps({extra: {sleep: async ms => { slept += ms; }}}); await N.run(secs, d); assert.equal(slept, N.DEFAULTS.minGapMs, 'one pause between two requests'); assert.ok(d.calls.some(c => c[0] === 'progress' && c[1] === 2 && c[2] === 2));
  });
  const real = process.env.KODIAQ_REAL_CSV || '';
  if (!fs.existsSync(real)) console.log('SKIP real-export tile count: ' + real + ' not found');
  else await check('REAL export (offline count only): how many map tiles a retrospective name lookup would need', () => {
    const groups = readRoadCsv(fs.readFileSync(real, 'utf8')), segs = model.combine(groups.map(g => model.profile(String(g.id), g.rows))), need = N.tilesNeeded(segs);
    assert.ok(need.size >= 1 && need.size <= 200); const bySize = [...need.values()].map(t => t.sections.length).sort((a, b) => b - a);
    console.log(`  real export: ${segs.length} unnamed sections fall in ${need.size} map tiles (~2 km squares); busiest tile ${bySize[0]} sections; one request per tile, ~${((need.size - 1) * N.DEFAULTS.minGapMs / 1000).toFixed(0)} s of polite spacing`);
  });
  console.log(n + ' name checks passed');
})().catch(e => { console.error('FAIL', e.message); console.error(e.stack.split('\n').slice(1, 4).join('\n')); process.exit(1); });
