// Proves that activating either app's service worker cannot delete the other's caches (shared origin).
// Runs the real sw.js files in a vm sandbox with a fake CacheStorage. The V2 worker is read (never written) from
// ~/kodiaq-obd-v2/sw.js, else the archived copy tests/fixtures/v2-sw.js ($KODIAQ_V2_SW is an OVERRIDE and never a pass). Exit codes: 0 = every check ran and passed; 1 = a check failed;
// 3 = INCOMPLETE (V2 worker missing, an override, or not byte-identical to the archived real worker, so the V2 checks did not run on the real thing). INCOMPLETE is never a pass.
// Kept until V2's Pages deployment is taken down (V2 and V1 share one origin); the V2 sw.js is only ever read.
const assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path'), os = require('node:os');
const V1_SRC = fs.readFileSync(path.join(__dirname, '..', 'sw.js'), 'utf8');
const CURRENT = V1_SRC.match(/const C = '([^']+)'/)[1];      // the worker's own current cache name: never hard-coded here, so version bumps do not break the test
const crypto = require('node:crypto'), sha = b => crypto.createHash('sha256').update(b).digest('hex');
// Fix-up 2 (G1): the REAL V2 worker is identified by sha256 against the archived copy tests/fixtures/v2-sw.js (a pinned file, itself checked against PINNED below), never by what the source looks like.
// Source order: $KODIAQ_V2_SW (an override: always INCOMPLETE), else the sibling checkout ~/kodiaq-obd-v2/sw.js while it exists, else the archived copy (the official identity once V2's folder is gone).
// Whatever is found must be byte-identical to the archived copy to count; anything else (a look-alike, an edited worker) is INCOMPLETE, never a pass.
const ARCHIVE = path.join(__dirname, 'fixtures', 'v2-sw.js'), PINNED = '426035d0e2645226bb7b1da38f52ef7fc73a3467f33cc8651b65d63e14a83e37';
const ARCHIVE_SRC = fs.existsSync(ARCHIVE) ? fs.readFileSync(ARCHIVE) : null;
if (!ARCHIVE_SRC || sha(ARCHIVE_SRC) !== PINNED) { console.error('FAIL tests/fixtures/v2-sw.js is missing or is not the archived V2 worker (sha256 ' + PINNED.slice(0, 16) + '...)'); process.exit(1); }
const sibling = path.join(os.homedir(), 'kodiaq-obd-v2', 'sw.js'), override = !!process.env.KODIAQ_V2_SW;
const v2Path = override ? process.env.KODIAQ_V2_SW : fs.existsSync(sibling) ? sibling : ARCHIVE, source = override ? 'override' : v2Path === sibling ? 'sibling checkout' : 'archived copy';
const V2_BYTES = fs.existsSync(v2Path) ? fs.readFileSync(v2Path) : null, V2_SRC = V2_BYTES && V2_BYTES.toString('utf8');
const EXPECTED = 5, why = [];      // checks this file defines (discovered); `n` counts those that ran and passed
const real = !!V2_BYTES && sha(V2_BYTES) === PINNED;
if (!V2_SRC) why.push('V2 worker not found'); else { if (override) why.push('V2 worker taken from KODIAQ_V2_SW (an override, not the official identity)'); if (!real) why.push('the V2 file is not byte-identical to the archived worker (sha256 ' + sha(V2_BYTES).slice(0, 16) + ' vs ' + PINNED.slice(0, 16) + '): a stand-in or an edited worker'); }
console.log('INPUT V1 worker: ' + path.join(__dirname, '..', 'sw.js') + ' sha256 ' + sha(V1_SRC).slice(0, 16) + ' cache ' + CURRENT);
console.log('INPUT V2 worker: ' + v2Path + (V2_BYTES ? ' sha256 ' + sha(V2_BYTES) + ' bytes ' + V2_BYTES.length : ' (missing)') + ' source: ' + source + ' identical to the archived worker: ' + real);
// Names each app really creates (V1: kodiaq-obd-v<N>; V2: kodiaq-intelligence-v2-shell-<semver>) plus hostile look-alikes.
const V1_NAMES = ['kodiaq-obd-v2', 'kodiaq-obd-v9', 'kodiaq-obd-v20', 'kodiaq-obd-v21', 'kodiaq-obd-v22'];   // older V1 releases; CURRENT is added where needed
const V2_NAMES = ['kodiaq-intelligence-v2-shell-2.0.0-alpha.1', 'kodiaq-intelligence-v2-shell-2.0.0-alpha.2'];
// NB 'kodiaq-obd-v2' is deliberately NOT here: V1 itself shipped caches kodiaq-obd-v2..v21, so that exact name is V1's own legacy cache.
const LOOKALIKES = ['kodiaq-obd-v2-shell-1', 'kodiaq-obd-v2.0.0', 'kodiaq-obd-vnext', 'kodiaq-obd-', 'kodiaq-obd', 'xkodiaq-obd-v21', 'kodiaq-intelligence-v2-shell', 'other-app-v1', 'workbox-precache'];

async function activate(src, scope, existing) {
  const store = new Set(existing), listeners = {};
  const sandbox = {URL, Promise, Set, Array, Request: class { constructor(u) { this.url = u; } }, self: null, location: {origin: 'https://example.github.io'},
    caches: {has: async n => store.has(n), keys: async () => [...store], delete: async n => store.delete(n), open: async n => { store.add(n); return {addAll: async () => {}, put: async () => {}, match: async () => undefined, keys: async () => []}; }}};
  sandbox.self = {addEventListener: (t, f) => { listeners[t] = f; }, registration: {scope}, clients: {claim: async () => {}}, skipWaiting() {}};
  vm.runInNewContext(src, sandbox);
  for (const type of ['install', 'activate']) { let p; listeners[type]({waitUntil: x => { p = x; }}); await p; }   // the real install then activate path
  return store;
}
let n = 0; const check = async (name, fn) => { await fn(); n++; console.log('PASS ' + name); };
const sorted = s => [...s].sort();
(async () => {
  await check('V1 activation removes only its own old caches and keeps every sibling/look-alike name', async () => {
    const after = await activate(V1_SRC, 'https://example.github.io/kodiaq-obd/', [...V1_NAMES.slice(0, 4), ...V2_NAMES, ...LOOKALIKES]);
    assert.deepEqual(sorted(after), sorted([...V2_NAMES, ...LOOKALIKES, CURRENT]));
  });
  await check('V1 never deletes a cache whose name merely starts with kodiaq-obd- (OWN pattern is anchored)', async () => {
    const OWN = new vm.Script(V1_SRC.match(/const OWN = (\/.*\/);/)[1]).runInNewContext({});
    for (const l of LOOKALIKES) assert.equal(OWN.test(l), false, l);
    for (const v of V2_NAMES) assert.equal(OWN.test(v), false, v);
    for (const v of V1_NAMES) assert.equal(OWN.test(v), true, v);
  });
  if (!V2_SRC || !real) { console.log('NOT RUN: the 2 V2 checks (' + why.join('; ') + ')'); }
  else {
    await check('V2 activation (real sw.js) removes only its own old caches and keeps every V1 cache', async () => {
      const after = await activate(V2_SRC, 'https://example.github.io/kodiaq-obd-v2/', [...V1_NAMES, ...V2_NAMES.slice(0, 1), ...LOOKALIKES]);
      for (const k of [...V1_NAMES, ...LOOKALIKES]) assert.ok(after.has(k), 'V2 deleted ' + k);
      assert.ok(!after.has(V2_NAMES[0]) || V2_NAMES[0].endsWith('alpha.2'));
    });
    await check('both orders: V1 then V2 then V1 activations leave each app exactly its own current cache', async () => {
      let names = [...V1_NAMES.slice(0, 4), ...V2_NAMES.slice(0, 1)];
      names = [...await activate(V1_SRC, 'https://example.github.io/kodiaq-obd/', names)];
      names = [...await activate(V2_SRC, 'https://example.github.io/kodiaq-obd-v2/', names)];
      names = [...await activate(V1_SRC, 'https://example.github.io/kodiaq-obd/', names)];
      assert.ok(names.includes(CURRENT) && names.some(x => x.startsWith('kodiaq-intelligence-v2-shell-2.0.0-alpha.2')), names.join());
      assert.ok(V1_NAMES.slice(0, 4).every(x => !names.includes(x)));
    });
  }
  await check('every file the V1 worker precaches exists and every road module is precached', async () => {
    const list = eval(V1_SRC.match(/const FILES = (\[[\s\S]*?\]);/)[1]);
    for (const f of list) if (f !== './') assert.ok(fs.existsSync(path.join(__dirname, '..', f)), f);
    for (const f of fs.readdirSync(path.join(__dirname, '..', 'road')).filter(f => /\.(js|css|gz|txt)$/.test(f))) assert.ok(list.includes('./road/' + f), 'not precached: ' + f);
  });
  console.log('discovered ' + EXPECTED + ', executed ' + n + ', passed ' + n + ', failed 0, skipped ' + (EXPECTED - n));
  if (n !== EXPECTED || why.length) { console.log('INCOMPLETE: ' + (why.join('; ') || 'not every check ran')); process.exit(3); }
  console.log(n + ' service-worker isolation checks passed (real V2 worker)');
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
