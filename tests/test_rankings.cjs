// Hierarchical road rankings. Synthetic structure tests + (optional, local-only) real export. The real file is read ONLY if $KODIAQ_REAL_CSV is set (never a default path),
// is NEVER copied into the repo, and only aggregates are printed (no coordinates).
const assert = require('node:assert/strict'), fs = require('node:fs'), os = require('node:os'), path = require('node:path');
const model = require('../road/analytics.js'), R = require('../road/rankings.js'), {readRoadCsv} = require('../road/csv.js'), {surveyRows} = require('./shared/fixtures.js');
let n = 0; const check = (name, fn) => { fn(); n++; console.log('PASS ' + name); };
const M = 111320, LAT0 = 51, LON0 = -1, kx = M * Math.cos(LAT0 * Math.PI / 180);
let K = 0;
// hand-made 80 m section: from (north,east) metres offset to (north2,east2); coords are [lat,lon] in travel direction
const seg = (n1, e1, n2, e2, o = {}) => ({key: o.key ?? ++K, dir: o.dir ?? 1, coords: [[LAT0 + n1 / M, LON0 + e1 / kx], [LAT0 + n2 / M, LON0 + e2 / kx]], metres: Math.hypot(n2 - n1, e2 - e1), score: o.score === undefined ? 70 : o.score,
  confidence: o.conf || 'Moderate', count: o.count ?? 3, last: 0, impacts: o.impacts || [], defects: o.defects || [], trend: o.trend || 'Stable', delta: 0, name: o.name || 'Unnamed segment', lo: 0, hi: 80});
const line = (n0, e0, dn, de, count, o = {}) => Array.from({length: count}, (_, i) => seg(n0 + dn * i, e0 + de * i, n0 + dn * (i + 1), e0 + de * (i + 1), {...o, score: typeof o.score === 'function' ? o.score(i) : o.score}));
const all = r => [...r.roads, ...r.unranked];

check('named roads rank by length-weighted average; each road lists its sections; worst section, surveyed distance, confidence and trend are reported', () => {
  const a = line(0, 0, 80, 0, 6, {name: 'Alpha Road', score: i => [80, 80, 80, 80, 40, 80][i], trend: 'Stable'}), b = line(0, 400, 80, 0, 5, {name: 'Beta Street', score: 60, conf: 'High', trend: 'Deteriorating'});
  const r = R.build([...a, ...b]); assert.deepEqual(r.roads.map(x => x.name), ['Beta Street', 'Alpha Road']);   // 60 < (5*80+40)/6=73.3
  const A = r.roads[1]; assert.equal(A.sectionCount, 6); assert.ok(Math.abs(A.avg - (80 * 5 + 40) / 6) < 1e-9); assert.equal(A.worst.score, 40); assert.ok(Math.abs(A.metresSurveyed - 480) < 1e-6);
  assert.equal(A.sections[0].score, 40, 'sections list worst first'); assert.equal(r.roads[0].confidence, 'High'); assert.equal(r.roads[0].trend, 'Deteriorating'); assert.equal(r.roads[0].rank, 1);
});
check('the same name in two separate places is two roads, disambiguated by a coordinate locator, never merged', () => {
  const r = R.build([...line(0, 0, 80, 0, 4, {name: 'High Street', score: 70}), ...line(0, 8000, 80, 0, 4, {name: 'High Street', score: 50})]);
  assert.equal(r.roads.length, 2); assert.ok(r.roads.every(x => x.label.startsWith('High Street · near ')) && r.roads[0].label !== r.roads[1].label); assert.deepEqual(r.roads.map(x => Math.round(x.avg)), [50, 70]);
});
check('a surveyed gap shorter than joinM keeps one named road; a longer gap splits it', () => {
  const part = (n0) => line(n0, 0, 80, 0, 3, {name: 'Gap Road', score: 70});
  assert.equal(R.build([...part(0), ...part(240 + 100)]).roads.length, 1); assert.equal(R.build([...part(0), ...part(240 + 400)]).roads.length, 2);
});
check('unnamed sections are chained into runs by geometry; perpendicular roads crossing do NOT merge; labels never contain an invented name', () => {
  const ns = line(0, 0, 80, 0, 6, {score: 60}), ew = line(240, -240, 0, 80, 6, {score: 60});
  const r = R.build([...ns, ...ew]); assert.equal(all(r).length, 2, JSON.stringify(all(r).map(x => x.sectionCount)));
  for (const x of all(r)) { assert.equal(x.name, null); assert.equal(x.named, false); assert.match(x.label, /^Unnamed road · near -?\d+\.\d{4}, -?\d+\.\d{4}$/); assert.equal(x.sectionCount, 6); }
});
check('every input section appears in exactly one road (partition), named or not', () => {
  const s = [...line(0, 0, 80, 0, 6, {name: 'N1'}), ...line(0, 300, 80, 0, 5), ...line(1000, 0, 0, 80, 4), seg(5000, 5000, 5080, 5000, {score: null})];
  const r = R.build(s), ids = all(r).flatMap(x => x.sections.map(y => y.key)); assert.equal(ids.length, s.length); assert.equal(new Set(ids).size, s.length);
});
check('direction is preserved: both directions of one road report separately and are not averaged together', () => {
  const north = line(0, 0, 80, 0, 4, {key: undefined, name: 'Two Way', score: 80}); const south = north.map(s => ({...s, dir: -1, coords: [s.coords[1], s.coords[0]], score: 40}));
  const r = R.build([...north, ...south]), x = r.roads[0]; assert.equal(x.directions.length, 2);
  const by = Object.fromEntries(x.directions.map(d => [d.label, d])); assert.equal(Math.round(by.Northbound.avg), 80); assert.equal(Math.round(by.Southbound.avg), 40); assert.equal(Math.round(x.avg), 60);
});
check('individual defect locations survive intact, with their section and direction', () => {
  const hit = {id: 'j1', t: 1, lat: 54.0003, lon: -2.0001, acc: 5, event: 'Impact · pothole or drain cover uncertain', vPp: 8, jerkMax: 100};
  const r = R.build(line(0, 0, 80, 0, 3, {name: 'Pothole Lane', impacts: [hit], defects: ['Recurring impact candidate']}));
  const x = r.roads[0]; assert.equal(x.defectCount, 3); assert.equal(x.recurringSections, 3); assert.ok(x.defects.every(d => d.lat === 54.0003 && d.lon === -2.0001 && d.direction === 'Northbound' && d.segmentKey != null));
});
check('trend: needs evidence on at least half the scored length; otherwise Insufficient evidence (not Stable)', () => {
  const few = line(0, 0, 80, 0, 6, {name: 'T', score: 50, trend: 'Insufficient evidence'}); few[0].trend = 'Deteriorating';
  assert.equal(R.build(few).roads[0].trend, 'Insufficient evidence');
  assert.equal(R.build(line(0, 0, 80, 0, 6, {name: 'T', score: 50, trend: 'Insufficient evidence'})).roads[0].trend, 'Insufficient evidence');
  assert.equal(R.build(line(0, 0, 80, 0, 6, {name: 'T', score: 50, trend: 'Stable'})).roads[0].trend, 'Stable');
  const mixed = line(0, 0, 80, 0, 6, {name: 'T', score: 50, trend: 'Stable'}); mixed[0].trend = mixed[1].trend = mixed[2].trend = 'Improving'; assert.equal(R.build(mixed).roads[0].trend, 'Improving', '50% of the scored length improving (>= 30% and more than deteriorating) -> Improving');
  mixed[3].trend = mixed[4].trend = mixed[5].trend = 'Deteriorating'; assert.equal(R.build(mixed).roads[0].trend, 'Stable', 'equal improving and deteriorating shares do not make a trend');
});
check('roads with too little scored length are listed as unranked, not hidden or ranked on a single section', () => {
  const r = R.build([...line(0, 0, 80, 0, 1, {name: 'Tiny', score: 10}), ...line(0, 500, 80, 0, 5, {name: 'Normal', score: 70})]);
  assert.deepEqual(r.roads.map(x => x.name), ['Normal']); assert.deepEqual(r.unranked.map(x => x.name), ['Tiny']);
});
check('journey count: exact distinct journeys when ids are supplied, otherwise an explicit "at most" value', () => {
  const s = line(0, 0, 80, 0, 3, {name: 'J'}), ids = new Map([[s[0].key, new Set(['a', 'b'])], [s[1].key, new Set(['b', 'c'])], [s[2].key, new Set(['c'])]]);
  assert.equal(R.build(s, {journeyIdsByKey: ids}).roads[0].journeys, 3); const x = R.build(s).roads[0]; assert.equal(x.journeys, null); assert.equal(x.journeysAtMost, 3);
});
check('integration with the real model: 4 days of two surveyed roads (smooth/rough) named in place produce two ranked roads in the right order', () => {
  const profiles = [0, 1, 2, 3].flatMap(i => [model.profile('a' + i, surveyRows(i, {rms: 0.4})), model.profile('b' + i, surveyRows(i, {rms: 1.2, offset: 600}))]), segs = model.combine(profiles);
  for (const s of segs) s.name = s.coords[0][1] > LON0 + 300 / kx ? 'Rough Lane' : 'Smooth Road';
  const r = R.build(segs); assert.deepEqual(r.roads.map(x => x.name), ['Rough Lane', 'Smooth Road']); assert.ok(r.roads[0].avg < 50 && r.roads[1].avg > 65); assert.equal(r.roads[0].confidence, 'High');
});
const real = process.env.KODIAQ_REAL_CSV || '';
if (!fs.existsSync(real)) console.log('SKIP real-export test: ' + real + ' not found');
else check('REAL multi-journey export: partition holds, nothing is named, ranking is sorted, aggregates are sane, and it is fast', () => {
  const t0 = Date.now(), groups = readRoadCsv(fs.readFileSync(real, 'utf8')), profiles = groups.map(g => model.profile(String(g.id), g.rows)), segs = model.combine(profiles);
  const r = R.build(segs), roads = all(r), t1 = Date.now() - t0;
  const keys = roads.flatMap(x => x.sections.map(s => s.key + '|' + s.dir)); assert.equal(keys.length, segs.length); assert.equal(new Set(keys).size, segs.length, 'each directional section in exactly one road');
  assert.ok(roads.every(x => x.name === null && x.label.startsWith('Unnamed road')), 'no road has a name: none was recorded, none is invented');
  assert.ok(r.roads.every((x, i, a) => !i || a[i - 1].avg <= x.avg), 'ranked ascending by average condition');
  assert.ok(r.roads.every(x => x.avg >= 0 && x.avg <= 100 && x.worst.score <= x.avg + 1e-9 && x.metresSurveyed <= x.sections.reduce((a, s) => a + s.metres, 0) + 1e-6 && x.directions.length >= 1 && Number.isFinite(x.avg)));
  assert.ok(roads.every(x => ['High', 'Moderate', 'Low'].includes(x.confidence) && ['Deteriorating', 'Improving', 'Stable', 'Insufficient evidence'].includes(x.trend)));
  const impacts = segs.reduce((a, s) => a + s.impacts.length, 0); assert.equal(roads.reduce((a, x) => a + x.defectCount, 0), impacts, 'every defect location is kept');
  assert.ok(t1 < 3000, 'build time ' + t1 + ' ms');
  const sizes = roads.map(x => x.sectionCount).sort((a, b) => b - a), trends = {}; for (const x of roads) trends[x.trend] = (trends[x.trend] || 0) + 1;
  console.log(`  real export (aggregates only): ${groups.length} journeys, ${segs.length} sections -> ${roads.length} roads (${r.roads.length} ranked, ${r.unranked.length} unranked); longest road ${sizes[0]} sections; median ${sizes[sizes.length >> 1]}; trends ${JSON.stringify(trends)}; ${t1} ms`);
});
console.log(n + ' ranking checks passed');
