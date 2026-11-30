// Proves that activating either app's service worker cannot delete the other's caches (shared origin).
// Runs the real sw.js files in a vm sandbox with a fake CacheStorage. The V2 worker is read (never written) from
// $KODIAQ_V2_SW or ~/kodiaq-obd-v2/sw.js when present; its documented cache names are always tested as fixtures.
const assert = require('node:assert/strict'), vm = require('node:vm'), fs = require('node:fs'), path = require('node:path'), os = require('node:os');
const V1_SRC = fs.readFileSync(path.join(__dirname, '..', 'sw.js'), 'utf8');
const CURRENT = V1_SRC.match(/const C = '([^']+)'/)[1];      // the worker's own current cache name: never hard-coded here, so version bumps do not break the test
const v2Path = process.env.KODIAQ_V2_SW || path.join(os.homedir(), 'kodiaq-obd-v2', 'sw.js');
const V2_SRC = fs.existsSync(v2Path) ? fs.readFileSync(v2Path, 'utf8') : null;
// Names each app really creates (V1: kodiaq-obd-v<N>; V2: kodiaq-intelligence-v2-shell-<semver>) plus hostile look-alikes.
const V1_NAMES = ['kodiaq-obd-v2', 'kodiaq-obd-v9', 'kodiaq-obd-v20', 'kodiaq-obd-v21', 'kodiaq-obd-v22'];   // older V1 releases; CURRENT is added where needed
const V2_NAMES = ['kodiaq-intelligence-v2-shell-2.0.0-alpha.1', 'kodiaq-intelligence-v2-shell-2.0.0-alpha.2'];
// NB 'kodiaq-obd-v2' is deliberately NOT here: V1 itself shipped caches kodiaq-obd-v2..v21, so that exact name is V1's own legacy cache.
const LOOKALIKES = ['kodiaq-obd-v2-shell-1', 'kodiaq-obd-v2.0.0', 'kodiaq-obd-vnext', 'kodiaq-obd-', 'kodiaq-obd', 'xkodiaq-obd-v21', 'kodiaq-intelligence-v2-shell', 'other-app-v1', 'workbox-precache'];

async function activate(src, scope, existing) {
  const store = new Set(existing), listeners = {};
  const sandbox = {URL, Promise, Set, Array, self: null, location: {origin: 'https://example.github.io'},
    caches: {keys: async () => [...store], delete: async n => store.delete(n), open: async n => { store.add(n); return {addAll: async () => {}, put: async () => {}, match: async () => undefined, keys: async () => []}; }}};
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
  if (!V2_SRC) { console.log('SKIP V2 worker not found at ' + v2Path + ' (fixture names above still pin the contract)'); }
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
  console.log(n + ' service-worker isolation checks passed');
})().catch(e => { console.error('FAIL', e.message); process.exit(1); });
