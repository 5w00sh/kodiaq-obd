// External report allowlist (v6.7.4, REPORT_SAFE 2). Pure, no DOM, no storage: loads in the browser and in Node tests.
// An external report (council evidence, PDF, CSV, JSON, GeoJSON, text, clipboard, link) is BUILT FROM AN EMPTY STRUCTURE: every field below is
// added by name, from a private saved snapshot, and nothing is ever removed from a complete record. validate() then proves the result is closed.
// What an external report may carry (owner decision, 2 Dec 2026): road name and section; defect location and the coordinates needed to find it;
// observation DAYS (never times); a qualified condition band and a qualified impact band; counts, recurrence and trend; confidence, method and
// limits; photographs the user chose (re-encoded, metadata stripped); a random reference and an integrity hash of the report itself.
// It NEVER carries speed, any driving score or behaviour, exact times, journey traces, raw sensor values, vehicle or personal identifiers.
const ReportSafe = (() => {
  const SCHEMA = 'KI-EXTERNAL-REPORT', VERSION = 2;

  // ---- banding (thresholds are justified in docs and tests) ---------------------------------------------------------------------------
  // Counts of passes or days: exact only where small. 1 and 2 are weak evidence and cannot reveal a routine; from 3 upward exact counts would
  // start to describe the owner's habits (for example 14 separate days on one road means a commute), so they are widened.
  const countBand = n => !(n >= 1) ? 'none recorded' : n === 1 ? '1' : n === 2 ? '2' : n <= 4 ? '3 to 4' : n <= 9 ? '5 to 9' : '10 or more';
  const conditionBand = s => s == null || !Number.isFinite(s) ? 'Not scored' : s >= 100 ? '100 of 100' : (Math.floor(s / 10) * 10) + ' to ' + (Math.floor(s / 10) * 10 + 9) + ' of 100';
  // Impact strength from the peak-to-peak vertical acceleration of ONE recorded second. It depends on the vehicle and on how fast it was
  // travelling, so it is only ever reported as a coarse band; thresholds follow the app's own event rule (4 = impact candidate, 7 = high amplitude).
  const impactBand = v => !Number.isFinite(v) ? null : v < 4 ? 'small' : v < 7 ? 'noticeable' : 'strong';
  // Location precision follows what the phone could actually know: 5 decimals (about 1 m) only when GPS was good to 5 m, 4 (about 11 m) to 50 m, else 3 (about 111 m).
  const decimalsFor = acc => !Number.isFinite(acc) ? 3 : acc <= 5 ? 5 : acc <= 50 ? 4 : 3;
  const accuracyBand = acc => !Number.isFinite(acc) ? 'unknown' : acc <= 5 ? 'within 5 m' : acc <= 15 ? 'within 15 m' : acc <= 50 ? 'within 50 m' : 'worse than 50 m';
  const round = (v, d) => +(+v).toFixed(d);
  const dayOf = t => { const d = new Date(t); return isNaN(d) ? null : d.toISOString().slice(0, 10); };
  const DAY = /^\d{4}-\d{2}-\d{2}$/, MONTH = /^\d{4}-\d{2}$/;
  const LABELS = ['Recurring impact candidate', 'Recurring high-amplitude impact', 'Emerging impact candidate', 'New impact candidate', 'Possible resurfacing', 'Impact', 'Impact · pothole or drain cover uncertain', 'Possible speed bump', 'Uneven surface candidate'];
  const TRENDS = ['Stable', 'Improving', 'Deteriorating', 'Insufficient evidence'], CONF = ['High', 'Moderate', 'Low'], DIRS = ['northbound', 'southbound', 'eastbound', 'westbound'];
  const MAX_SECTIONS = 100, MAX_POINTS = 12, MAX_STATEMENT = 600, MAX_PHOTOS = 4;
  const LIMITS = ['Experimental survey from a phone in one vehicle; it is not a certified roughness or structural measurement.', 'GPS and motion sensing are approximate and the section ends are approximate.', 'Condition bands compare this road with the surveys of the same vehicle only, and say nothing about safety or liability.', 'Road responsibility is a geographical suggestion: confirm adoption and strategic road responsibility.'];
  const WITHHELD = 'Not included: vehicle speed, exact times, journey routes, driving behaviour or scores, raw sensor data, vehicle or personal identifiers.';

  // ---- photographs: re-encoded images only, and every metadata segment is removed again here as a second line of defence ---------------
  function stripJpeg(dataUrl) {
    const m = /^data:image\/jpeg;base64,([A-Za-z0-9+/=]+)$/.exec(dataUrl || ''); if (!m) return null;
    const bin = (typeof atob === 'function' ? atob(m[1]) : Buffer.from(m[1], 'base64').toString('binary'));
    const b = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) b[i] = bin.charCodeAt(i);
    if (b[0] !== 0xFF || b[1] !== 0xD8) return null;
    const out = [0xFF, 0xD8]; let i = 2;
    while (i + 3 < b.length) {
      if (b[i] !== 0xFF) return null;
      const mk = b[i + 1]; if (mk === 0xFF) { i++; continue; }
      if (mk === 0xDA) { for (let k = i; k < b.length; k++) out.push(b[k]); break; }           // start of scan: the rest is image data
      const len = (b[i + 2] << 8) | b[i + 3]; if (len < 2 || i + 2 + len > b.length) return null;
      const drop = (mk >= 0xE1 && mk <= 0xEF) || mk === 0xFE;                                    // APP1..APP15 (Exif, XMP, ICC...) and comments
      if (!drop) for (let k = i; k < i + 2 + len; k++) out.push(b[k]);
      i += 2 + len;
    }
    if (out.length < 100) return null;
    let s = ''; for (let k = 0; k < out.length; k += 8192) s += String.fromCharCode.apply(null, out.slice(k, k + 8192));
    return 'data:image/jpeg;base64,' + (typeof btoa === 'function' ? btoa(s) : Buffer.from(s, 'binary').toString('base64'));
  }

  // ---- the builder: EMPTY STRUCTURE, fields added explicitly ----------------------------------------------------------------------------
  function build(p, o = {}) {
    if (!p || typeof p !== 'object') throw Error('No report to build from.');
    const dec = decimalsFor(p.accuracy), at = (pt, d) => [round(pt[0], d), round(pt[1], d)];
    const feats = (p.features || []).slice(0, MAX_SECTIONS);
    const days = [...new Set(feats.flatMap(f => f.dates || []).filter(d => DAY.test(d)))].sort();
    const impact = (p.measurements || []).length === 1 ? impactBand(p.measurements[0].vPp) : null;
    const safe = {};                                                                                     // <- empty
    safe.schema = SCHEMA; safe.version = VERSION;
    safe.ref = String(p.id || '');
    safe.type = String(p.type || '');
    safe.day = dayOf(p.generated);
    safe.period = MONTH.test(p.period || '') ? p.period : null;
    safe.authority = {name: String(p.authority || ''), code: String(p.authorityCode || ''), caution: String(p.authorityCaution || '')};
    safe.location = at(p.location, dec); safe.locationPrecisionM = dec >= 5 ? 1 : dec === 4 ? 11 : 111;
    safe.accuracyBand = accuracyBand(p.accuracy);
    safe.observed = {firstDay: days[0] || null, lastDay: days[days.length - 1] || null, passes: countBand(Math.max(0, ...feats.map(f => +f.journeys || 0))), days: countBand(days.length)};
    safe.sections = feats.map(f => ({
      name: String(f.name || 'Road name withheld'), direction: DIRS.includes(f.direction) ? f.direction : 'unknown',
      lengthM: Math.round((+f.metres || 0) / 10) * 10, geometry: (f.coords || []).slice(0, MAX_POINTS).map(c => at(c, Math.min(dec, 4))),
      condition: conditionBand(f.score), confidence: CONF.includes(f.confidence) ? f.confidence : 'Low', trend: TRENDS.includes(f.trend) ? f.trend : 'Insufficient evidence',
      passes: countBand(+f.journeys || 0), days: countBand(new Set((f.dates || []).filter(d => DAY.test(d))).size),
      labels: [...new Set((f.defects || []).filter(x => LABELS.includes(x)))]
    })).sort((a, b) => a.name.localeCompare(b.name) || a.direction.localeCompare(b.direction) || ((a.geometry[0] || [0])[0]) - ((b.geometry[0] || [0])[0]));   // never in journey order
    safe.impact = impact ? {band: impact, note: 'Relative to this vehicle; not a measure of defect size.'} : null;
    safe.statement = String(p.statement || '').replace(/[\u0000-\u001f\u007f]+/g, ' ').trim().slice(0, MAX_STATEMENT);
    safe.photos = (p.attachments || []).map(a => stripJpeg(a && a.preview)).filter(Boolean).slice(0, MAX_PHOTOS).map(d => ({mime: 'image/jpeg', data: d}));
    safe.method = {model: 1, text: String(p.methodology || '')};
    safe.limitations = LIMITS.slice();
    safe.withheld = WITHHELD;
    safe.integrity = null;
    validate(safe);
    return safe;
  }

  // ---- the closed schema: unknown keys, prohibited key names and time-like or speed-like values all fail ------------------------------------
  const KEYS = {
    root: ['schema', 'version', 'ref', 'type', 'day', 'period', 'authority', 'location', 'locationPrecisionM', 'accuracyBand', 'observed', 'sections', 'impact', 'statement', 'photos', 'method', 'limitations', 'withheld', 'integrity'],
    authority: ['name', 'code', 'caution'], observed: ['firstDay', 'lastDay', 'passes', 'days'],
    section: ['name', 'direction', 'lengthM', 'geometry', 'condition', 'confidence', 'trend', 'passes', 'days', 'labels'],
    impact: ['band', 'note'], photo: ['mime', 'data'], method: ['model', 'text'], integrity: ['algorithm', 'sha256']
  };
  const BAD_KEY = /speed|score|timestamp|time\b|vin\b|registration|plate|rpm|accel|jerk|vrms|vpp|waveform|trace|route|device|agent|driver|behaviou?r|journeyid|defectid|digest/i;
  const TIMEY = /\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}|\b\d{1,2}:\d{2}(:\d{2})?\s?(am|pm)?\b/i, EPOCH = /\b1[0-9]{12}\b/;
  function keysOk(o, allowed, path) {
    if (!o || typeof o !== 'object' || Array.isArray(o)) throw Error('Report field ' + path + ' is not an object.');
    for (const k of Object.keys(o)) { if (!allowed.includes(k)) throw Error('Report field not allowed: ' + path + '.' + k); if (BAD_KEY.test(k)) throw Error('Prohibited field name: ' + k); }
  }
  function validate(s) {
    keysOk(s, KEYS.root, 'report');
    if (s.schema !== SCHEMA || s.version !== VERSION) throw Error('Wrong report schema.');
    keysOk(s.authority, KEYS.authority, 'authority'); keysOk(s.observed, KEYS.observed, 'observed'); keysOk(s.method, KEYS.method, 'method');
    if (s.impact) keysOk(s.impact, KEYS.impact, 'impact');
    if (s.integrity) keysOk(s.integrity, KEYS.integrity, 'integrity');
    if (!Array.isArray(s.sections) || s.sections.length > MAX_SECTIONS) throw Error('Too many sections.');
    for (const x of s.sections) { keysOk(x, KEYS.section, 'section'); if (x.geometry.length > MAX_POINTS) throw Error('Section geometry too detailed.'); }
    if (!Array.isArray(s.photos) || s.photos.length > MAX_PHOTOS) throw Error('Too many photos.');
    for (const x of s.photos) { keysOk(x, KEYS.photo, 'photo'); if (x.mime !== 'image/jpeg' || !/^data:image\/jpeg;base64,/.test(x.data)) throw Error('Only re-encoded JPEG photos are allowed.'); }
    if (s.day != null && !DAY.test(s.day)) throw Error('Report date must be a day.');
    for (const d of [s.observed.firstDay, s.observed.lastDay]) if (d != null && !DAY.test(d)) throw Error('Observation dates must be days.');
    if (!Array.isArray(s.location) || s.location.length !== 2 || !s.location.every(Number.isFinite)) throw Error('Location is not a coordinate pair.');
    // value scan over everything except the user's own account and photographs: nothing time-like, no epoch milliseconds
    const scan = (v, where) => {
      if (typeof v === 'string') { if (TIMEY.test(v) || EPOCH.test(v)) throw Error('Time-like value in ' + where); }
      else if (typeof v === 'number') { if (Math.abs(v) >= 1e11) throw Error('Large numeric value in ' + where); }
      else if (Array.isArray(v)) v.forEach((x, i) => scan(x, where + '[' + i + ']'));
      else if (v && typeof v === 'object') for (const k of Object.keys(v)) { if (k === 'statement' || k === 'photos') continue; scan(v[k], where + '.' + k); }
    };
    scan(s, 'report');
    return true;
  }

  // ---- canonical form and sealing (the digest covers the report itself, never the private data) -----------------------------------------
  const canon = o => Array.isArray(o) ? '[' + o.map(canon).join(',') + ']' : o && typeof o === 'object' ? '{' + Object.keys(o).sort().map(k => JSON.stringify(k) + ':' + canon(o[k])).join(',') + '}' : JSON.stringify(o);
  const canonical = s => canon({...s, integrity: null});
  const seal = (s, sha256) => { const r = {...s, integrity: {algorithm: 'SHA-256', sha256}}; validate(r); return r; };

  // ---- formats: all generated from the SAME closed object ---------------------------------------------------------------------------------
  const cell = v => { if (typeof v === 'number') return String(v); let t = String(v == null ? '' : v); if (/^[=+\-@\t\r]/.test(t)) t = "'" + t; return '"' + t.replace(/"/g, '""') + '"'; };   // spreadsheet formulas are neutralised, numbers are not touched
  function toCsv(s) {
    const head = ['reference', 'type', 'report_day', 'authority', 'road', 'direction', 'length_m', 'latitude', 'longitude', 'condition', 'confidence', 'trend', 'passes', 'days', 'first_day', 'last_day', 'impact'];
    const rows = s.sections.map(x => [s.ref, s.type, s.day, s.authority.name, x.name, x.direction, x.lengthM, x.geometry[0] ? x.geometry[0][0] : '', x.geometry[0] ? x.geometry[0][1] : '', x.condition, x.confidence, x.trend, x.passes, x.days, s.observed.firstDay, s.observed.lastDay, s.impact ? s.impact.band : '']);
    return [head, ...rows].map(r => r.map(cell).join(',')).join('\r\n');
  }
  function toGeoJson(s) {
    return JSON.stringify({type: 'FeatureCollection', reportRef: s.ref, reportDay: s.day, features: s.sections.map(x => ({type: 'Feature',
      properties: {road: x.name, direction: x.direction, lengthM: x.lengthM, condition: x.condition, confidence: x.confidence, trend: x.trend, passes: x.passes, days: x.days, labels: x.labels},
      geometry: x.geometry.length > 1 ? {type: 'LineString', coordinates: x.geometry.map(c => [c[1], c[0]])} : {type: 'Point', coordinates: x.geometry[0] ? [x.geometry[0][1], x.geometry[0][0]] : []}}))}, null, 2);
  }
  function toText(s, fmtLen) {                                  // fmtLen: optional metres -> text in the owner's display units; data formats (CSV, GeoJSON, JSON) stay metric
    const L = fmtLen || (m => m + ' m'), f = s.sections[0] || {};
    return [s.type + '. ' + (f.name || 'Road') + (f.direction ? ' (' + f.direction + ')' : '') + ', ' + s.location.join(', ') + ' (location good to about ' + L(s.locationPrecisionM) + ').',
      'Observed on ' + (s.observed.firstDay === s.observed.lastDay ? s.observed.firstDay : (s.observed.firstDay + ' to ' + s.observed.lastDay)) + '; passes: ' + s.observed.passes + '; separate days: ' + s.observed.days + '.',
      f.condition ? 'Condition at the first section: ' + f.condition + ', ' + f.confidence.toLowerCase() + ' confidence; trend: ' + f.trend.toLowerCase() + '.' : '',
      s.impact ? 'Strongest recorded impact: ' + s.impact.band + ' (' + s.impact.note + ')' : '', 'Reference ' + s.ref + '.'].filter(Boolean).join(' ');
  }
  // The disclosure preview is a flat list of every value that will leave the phone, produced from the same object as the exports.
  function previewRows(s) {
    const rows = [];
    const walk = (v, k) => { if (k === 'photos') { rows.push(['photos', v.length + ' re-encoded photograph(s), metadata removed']); return; }
      if (Array.isArray(v) && v.every(x => typeof x !== 'object' || x === null)) rows.push([k, v.join(', ')]);
      else if (Array.isArray(v)) v.forEach((x, i) => walk(x, k + ' ' + (i + 1)));
      else if (v && typeof v === 'object') for (const kk of Object.keys(v)) walk(v[kk], k ? k + ' / ' + kk : kk);
      else rows.push([k, v == null ? '(none)' : String(v)]); };
    walk(s, ''); return rows;
  }
  const api = {SCHEMA, VERSION, build, validate, canonical, seal, toCsv, toGeoJson, toText, previewRows, stripJpeg, countBand, conditionBand, impactBand, decimalsFor, accuracyBand, cell, MAX_SECTIONS, WITHHELD, LIMITS};
  return api;
})();
if (typeof module !== 'undefined' && module.exports) module.exports = ReportSafe;
