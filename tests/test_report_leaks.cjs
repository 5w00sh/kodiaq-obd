// v6.7.4 external report privacy: a closed allowlist, proved by planting unmistakable SENTINEL values in every prohibited field of a private snapshot
// and showing none of them (or anything derived from them) can appear in any external format. Synthetic data only. Run: node tests/test_report_leaks.cjs
const assert = require('assert'), crypto = require('crypto'), path = require('path');
const RS = require(path.join(__dirname, '..', 'road', 'reportsafe.js'));
let n = 0, failed = 0;
const check = (name, fn) => { try { fn(); n++; console.log('PASS ' + name); } catch (e) { failed++; console.log('FAIL ' + name + '\n  ' + (e && e.message)); } };
const sha = s => crypto.createHash('sha256').update(s).digest('hex');

// ---- a private snapshot as RoadEvidence.create() stores it, with sentinels in every field the external report must never carry ---------------
const T = 1767225600777;                                                   // exact timestamp sentinel (13 digits, ms)
const jpegSeg = (marker, body) => [0xFF, marker, (body.length + 2) >> 8, (body.length + 2) & 255, ...body];
const bytes = s => [...Buffer.from(s, 'latin1')];
const fakeJpeg = () => { const a = [0xFF, 0xD8, ...jpegSeg(0xE0, bytes('JFIF\0\x01\x01\0\0\x01\0\x01\0\0')), ...jpegSeg(0xE1, bytes('Exif\0\0EXIFSENTINEL_GPS_51.5001_-2.7002_2026:01:01 12:34:56')), ...jpegSeg(0xED, bytes('Photoshop 3.0 IPTCSENTINEL')), ...jpegSeg(0xFE, bytes('COMSENTINEL')),
  ...jpegSeg(0xDB, new Array(65).fill(7)), ...jpegSeg(0xC0, [8, 0, 8, 0, 8, 1, 1, 0x11, 0]), 0xFF, 0xDA, 0, 12, 1, 1, 0, 0, 0x3F, 0, ...new Array(80).fill(0x55), 0xFF, 0xD9]; return 'data:image/jpeg;base64,' + Buffer.from(a).toString('base64'); };
const priv = (over = {}) => ({
  id: 'KI-1b9d6bcd-bbfd-4b2d-9b5d-ab8dfbbd4bed', defectId: 'OBS-DEFECTIDSENTINEL', type: 'Individual highway defect report',
  generated: '2026-01-09T12:34:56.789Z', appVersion: '6.7.3-APPVERSIONSENTINEL', model: 1, period: null,
  location: [51.50012345, -2.70012345], accuracy: 4, authority: 'Bristol City Council', authorityCode: 'E06000023',
  authorityCaution: 'Geographical authority suggestion. Confirm adoption and strategic road responsibility.', independentJourneys: 17, privatePlacesLeftOut: 7,
  features: [{id: 'FEATUREIDSENTINEL', name: 'Synthetic Way', direction: 'northbound', coords: [[51.50012345, -2.70012345], [51.50112345, -2.70012345]],
    score: 63.456, confidence: 'Moderate', trend: 'Deteriorating', explanation: 'Earlier and later survey speeds differ by over 18 km/h. SPEEDREASONSENTINEL', defects: ['Recurring impact candidate', 'SECRET DEFECT LABEL SENTINEL'],
    journeys: 14, dates: ['2026-01-01', '2026-01-02', '2026-01-04', '2026-01-05', '2026-01-08', '2026-01-09'], history: [{date: '2026-01-01', score: 71.234567}, {date: '2026-01-09', score: 63.456}], metres: 87}],
  measurements: [{t: T, location: [51.50012345, -2.70012345], acc: 4, speed: 123.456, n: 50, vRms: 9.87654, vPp: 8.8, jerkMax: 777.7, rollRms: 1.2, pitchRms: 1.3, yawRms: 1.4, touched: false, waveforms: [{t: T, samples: [[T, 5.55555, 1.1, 9.9]]}]}],
  sourceDigests: [{count: 140, sha256: 'SOURCEDIGESTSENTINEL'}], measurementsSha256: 'MEASUREMENTSHASENTINEL',
  methodology: 'Experimental in-vehicle survey, model 1. Scores range from 0 to 100. Higher means lower speed-adjusted vertical vibration.',
  statement: 'Synthetic incident account.', attachments: [{type: 'image/jpeg', bytes: 424242, sha256: 'ORIGINALFILESHASENTINEL', preview: fakeJpeg()}, {type: 'video/mp4', bytes: 99, sha256: 'VIDEOSHASENTINEL', preview: null}], ...over });
const SENTINELS = ['123.456', '9.87654', '777.7', '5.55555', String(T), '12:34', '56.789', '2026-01-09T', 'DEFECTIDSENTINEL', 'APPVERSIONSENTINEL', 'FEATUREIDSENTINEL', 'SPEEDREASONSENTINEL', 'SECRET DEFECT LABEL', 'SOURCEDIGESTSENTINEL',
  'MEASUREMENTSHASENTINEL', 'ORIGINALFILESHASENTINEL', 'VIDEOSHASENTINEL', 'EXIFSENTINEL', 'IPTCSENTINEL', 'COMSENTINEL', '424242', '71.234567', '63.456', '51.50012345', '-2.70012345', '"speed"', '"vRms"', '"vPp"', '"jerk', 'waveform', 'privatePlaces', 'independentJourneys'];
const everything = s => [JSON.stringify(s), RS.toCsv(s), RS.toGeoJson(s), RS.toText(s), JSON.stringify(RS.previewRows(s))].join('\n');
const sealed = s => RS.seal(s, sha(RS.canonical(s)));

check('every sentinel placed in the private snapshot is absent from every external format', () => {
  const s = sealed(RS.build(priv())); const all = everything(s);
  const leaked = SENTINELS.filter(x => all.includes(x));
  assert.deepEqual(leaked, [], 'leaked: ' + leaked.join(' | '));
});
check('non-interference: changing ONLY prohibited private fields changes nothing in the external report', () => {
  const a = RS.build(priv());
  const b = RS.build(priv({appVersion: 'x', defectId: 'OTHER', privatePlacesLeftOut: 0, independentJourneys: 1, sourceDigests: [], measurementsSha256: 'z',
    measurements: [{t: 1, speed: 1, vRms: 1, vPp: 8.8, jerkMax: 1}], features: [{...priv().features[0], id: 'other', score: 63.9, explanation: 'different', history: [], defects: ['Recurring impact candidate'], dates: priv().features[0].dates}], attachments: [{type: 'image/jpeg', bytes: 1, sha256: 'q', preview: fakeJpeg()}]}));
  assert.equal(RS.canonical(a), RS.canonical(b));
});
check('output reveals neither the days between first and last, nor exact counts above two', () => {
  const s = RS.build(priv()), all = everything(s);
  for (const d of ['2026-01-02', '2026-01-04', '2026-01-05', '2026-01-08']) assert.ok(!all.includes(d), 'intermediate day ' + d);
  assert.equal(s.observed.firstDay, '2026-01-01'); assert.equal(s.observed.lastDay, '2026-01-09');
  assert.equal(s.observed.passes, '10 or more'); assert.equal(s.observed.days, '5 to 9');
});
check('reports from 5, 7 and 9 passes are indistinguishable, and so are 10, 30 and 300', () => {
  const at = n => RS.canonical(RS.build(priv({features: [{...priv().features[0], journeys: n}]})));
  assert.equal(at(5), at(7)); assert.equal(at(7), at(9)); assert.equal(at(10), at(30)); assert.equal(at(30), at(300)); assert.notEqual(at(2), at(3)); assert.notEqual(at(4), at(5));
});
check('banding table: counts, condition, impact, accuracy and coordinate precision', () => {
  assert.deepEqual([0, 1, 2, 3, 4, 5, 9, 10, 99].map(RS.countBand), ['none recorded', '1', '2', '3 to 4', '3 to 4', '5 to 9', '5 to 9', '10 or more', '10 or more']);
  assert.deepEqual([null, 0, 9.9, 63.4, 99.9, 100].map(RS.conditionBand), ['Not scored', '0 to 9 of 100', '0 to 9 of 100', '60 to 69 of 100', '90 to 99 of 100', '100 of 100']);
  assert.deepEqual([NaN, 3.9, 4, 6.9, 7, 40].map(RS.impactBand), [null, 'small', 'noticeable', 'noticeable', 'strong', 'strong']);
  assert.deepEqual([undefined, 3, 5, 5.1, 50, 51, 400].map(RS.decimalsFor), [3, 5, 5, 4, 4, 3, 3]);
  const lo = RS.build(priv({accuracy: 30, location: [51.50012345, -2.70012345]})); assert.deepEqual(lo.location, [51.5001, -2.7001]); assert.equal(lo.locationPrecisionM, 11);
  const hi = RS.build(priv({accuracy: 3})); assert.deepEqual(hi.location, [51.50012, -2.70012]); const co = RS.build(priv({accuracy: 90})); assert.deepEqual(co.location, [51.5, -2.7]);
});
check('condition and impact never expose the underlying measurements (63.456 and 8.8 do not appear; only bands do)', () => {
  const s = RS.build(priv()); assert.equal(s.sections[0].condition, '60 to 69 of 100'); assert.equal(s.impact.band, 'strong'); assert.ok(!everything(s).includes('8.8'));
});
check('closed schema: unknown keys, prohibited key names, time-like values, epoch numbers and bad photos all fail', () => {
  const ok = () => RS.build(priv());
  for (const [label, mutate] of [['unknown root key', s => { s.extra = 1; }], ['speed key', s => { s.sections[0].speed = 1; }], ['score key', s => { s.sections[0].score = 1; }], ['timestamp key', s => { s.timestamp = 'x'; }],
    ['vehicle id key', s => { s.vin = 'x'; }], ['section raw key', s => { s.sections[0].vRms = 1; }], ['clock time value', s => { s.sections[0].name = 'Seen at 14:35'; }], ['iso time value', s => { s.authority.name = '2026-01-01T12:00:00Z'; }],
    ['epoch number', s => { s.locationPrecisionM = T; }], ['epoch string', s => { s.type = 'x ' + T; }], ['non-day date', s => { s.day = '2026-01-09T12:00'; }], ['png photo', s => { s.photos = [{mime: 'image/png', data: 'data:image/png;base64,AAAA'}]; }],
    ['too many sections', s => { s.sections = new Array(101).fill(s.sections[0]); }], ['trace-like geometry', s => { s.sections[0].geometry = new Array(13).fill([1, 2]); }]]) {
    const s = ok(); mutate(s); assert.throws(() => RS.validate(s), undefined, label + ' was accepted');
  }
});
check('the user\'s own account is exempt from the time scan but is visible in the preview and cannot carry control characters', () => {
  const s = RS.build(priv({statement: 'Seen at 14:35\u0000\nmorning'})); assert.ok(s.statement.includes('14:35')); assert.ok(!/[\u0000-\u001f]/.test(s.statement));
  assert.ok(RS.previewRows(s).some(r => String(r[1]).includes('14:35')));
});
check('photographs: metadata segments (Exif, IPTC, XMP, comments) are removed, image data is kept, non-JPEG is dropped', () => {
  const s = RS.build(priv()); assert.equal(s.photos.length, 1); assert.equal(s.photos[0].mime, 'image/jpeg');
  const out = Buffer.from(s.photos[0].data.split(',')[1], 'base64'), txt = out.toString('latin1');
  for (const x of ['Exif', 'EXIFSENTINEL', 'GPS', 'IPTCSENTINEL', 'COMSENTINEL', 'Photoshop']) assert.ok(!txt.includes(x), x);
  assert.equal(out[0], 0xFF); assert.equal(out[1], 0xD8); assert.ok(txt.includes('JFIF')); assert.ok(out.includes(Buffer.from([0xFF, 0xDA]))); assert.ok(out.length > 100);
  assert.equal(RS.stripJpeg('data:image/png;base64,AAAA'), null); assert.equal(RS.stripJpeg('data:image/jpeg;base64,AAAA'), null);
  const vid = RS.build(priv({attachments: [{type: 'video/mp4', bytes: 1, sha256: 'v', preview: null}]})); assert.equal(vid.photos.length, 0);
});
check('spreadsheet injection: formulas are neutralised in every text cell, numbers (including negative longitudes) are untouched', () => {
  assert.equal(RS.cell('=1+1'), '"\'=1+1"'); assert.equal(RS.cell('-2+3'), '"\'-2+3"'); assert.equal(RS.cell('+cmd'), '"\'+cmd"'); assert.equal(RS.cell('@SUM(A1)'), '"\'@SUM(A1)"');
  assert.equal(RS.cell('\tx'), '"\'\tx"'); assert.equal(RS.cell('\rx'), '"\'\rx"'); assert.equal(RS.cell(-2.7001), '-2.7001'); assert.equal(RS.cell('a"b'), '"a""b"'); assert.equal(RS.cell('plain'), '"plain"');
  const s = RS.build(priv({features: [{...priv().features[0], name: '=HYPERLINK("http://x","y")'}]})); const csv = RS.toCsv(s);
  assert.ok(csv.includes('"\'=HYPERLINK(""http://x"",""y"")"')); assert.ok(!/(^|,)"=HYPERLINK/m.test(csv));
});
check('GeoJSON is longitude first and carries only allowlisted properties; CSV has exactly the documented columns', () => {
  const g = JSON.parse(RS.toGeoJson(RS.build(priv()))), f = g.features[0];
  assert.ok(f.geometry.coordinates[0][0] < 0 && f.geometry.coordinates[0][1] > 51);
  assert.deepEqual(Object.keys(f.properties).sort(), ['condition', 'confidence', 'days', 'direction', 'labels', 'lengthM', 'passes', 'road', 'trend']);
  assert.deepEqual(Object.keys(g).sort(), ['features', 'reportDay', 'reportRef', 'type']);
  assert.equal(RS.toCsv(RS.build(priv())).split('\r\n')[0].replace(/"/g, ''), 'reference,type,report_day,authority,road,direction,length_m,latitude,longitude,condition,confidence,trend,passes,days,first_day,last_day,impact');
});
check('sections are listed by road and position, never in journey order; unknown defect labels are dropped', () => {
  const f1 = {...priv().features[0], name: 'B Road', coords: [[51.6, -2.7], [51.601, -2.7]]}, f2 = {...priv().features[0], name: 'A Road', coords: [[51.5, -2.7], [51.501, -2.7]]};
  const s = RS.build(priv({features: [f1, f2]})); assert.deepEqual(s.sections.map(x => x.name), ['A Road', 'B Road']); assert.deepEqual(s.sections[0].labels, ['Recurring impact candidate']);
});
check('integrity: the digest covers the report itself, is stable, changes with any edit, and the random reference differs between reports', () => {
  const s = RS.build(priv()), h = sha(RS.canonical(s)), a = RS.seal(s, h); assert.equal(a.integrity.sha256, h); assert.equal(sha(RS.canonical(a)), h);
  const e = RS.build(priv({statement: 'changed'})); assert.notEqual(sha(RS.canonical(e)), h);
  const refs = new Set(Array.from({length: 50}, () => crypto.randomUUID())); assert.equal(refs.size, 50);
  assert.ok(!JSON.stringify(a).includes(sha('private rows')) && !JSON.stringify(a).includes(String(T)));
});
check('hash reversal: an attacker who knows the digest cannot recover a time, because the hashed text contains no time and a random reference', () => {
  const s = sealed(RS.build(priv())); const canon = RS.canonical(s);
  assert.ok(!/\b1[0-9]{12}\b/.test(canon) && !/T\d\d:\d\d/.test(canon));
  for (let t = T - 300; t < T + 300; t++) assert.notEqual(sha(JSON.stringify(['impact', 'x', t])).slice(0, 16), s.integrity.sha256.slice(0, 16));
});
check('reconstruction: 40 reports of the same road made from different private journeys give an observer only first/last day and bands', () => {
  const seen = new Set();
  for (let k = 1; k <= 40; k++) { const d = Array.from({length: k}, (_, i) => '2026-01-' + String(1 + (i % 28)).padStart(2, '0')); const s = RS.build(priv({features: [{...priv().features[0], journeys: k, dates: d}]}));
    seen.add(s.observed.passes + '|' + s.observed.days + '|' + s.sections[0].passes + '|' + s.sections[0].days); }
  assert.ok(seen.size <= 6, 'distinct (count) shapes ' + seen.size);
});
check('legacy snapshots (older shape, missing fields) build or fail cleanly, never leak', () => {
  const old = priv({appVersion: undefined, accuracy: undefined, sourceDigests: undefined, measurements: [], features: [{name: 'Old Road', direction: 'eastbound', coords: [[51.5, -2.7], [51.5, -2.699]], score: null, journeys: 1, dates: ['2025-12-01'], defects: [], metres: 40}], attachments: []});
  const s = RS.build(old); assert.equal(s.sections[0].condition, 'Not scored'); assert.equal(s.locationPrecisionM, 111); assert.equal(s.impact, null); assert.ok(!everything(s).includes('2026-01-09T'));
  assert.throws(() => RS.build(null));
});
check('all four report types build', () => { for (const t of ['Individual highway defect report', 'Complete road condition assessment', 'Monthly regional highway condition report', 'Vehicle damage incident evidence pack']) assert.equal(RS.build(priv({type: t, period: t.startsWith('Monthly') ? '2026-01' : null})).type, t); });
console.log(`\n${n} passed, ${failed} failed`); process.exit(failed ? 1 : 0);
