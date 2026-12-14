// fix-up 3 (G-D): a failed precache must FAIL the service worker's install (the old worker and its cache stay in charge); it must not install a half-filled cache.
const vm = require('node:vm'), fs = require('node:fs'), path = require('node:path'), assert = require('node:assert/strict');
const SRC = fs.readFileSync(path.join(__dirname, '..', 'sw.js'), 'utf8'), CUR = SRC.match(/const C = '([^']+)'/)[1];
let n = 0; const ok = m => { n++; console.log('PASS ' + m); };
async function install(failing, preexisting) {
  const store = new Map([['kodiaq-obd-v1', {old: true}]]), handlers = {}; if (preexisting) store.set(CUR, {parentEntries: 27});
  const caches = { async open(name) { if (!store.has(name)) store.set(name, {}); return { async addAll(reqs) { if (failing) throw new TypeError('Failed to fetch ' + (reqs[3] && reqs[3].url || 'a file')); store.get(name).full = true; } }; },
    async has(name) { return store.has(name); }, async keys() { return [...store.keys()]; }, async delete(name) { return store.delete(name); } };
  const sandbox = { self: { addEventListener: (t, f) => { handlers[t] = f; }, skipWaiting() {}, clients: { claim() {} } }, caches, Request: class { constructor(u, o) { this.url = u; } }, fetch: async () => ({}), URL, console };
  vm.createContext(sandbox); vm.runInContext(SRC, sandbox);
  let waited = null; handlers.install({ waitUntil: p => { waited = p; } });
  let result = 'resolved'; try { await waited; } catch (e) { result = 'rejected: ' + e.message; }
  return { result, store };
}
(async () => {
  const bad = await install(true);
  assert.ok(bad.result.startsWith('rejected'), 'install must reject when addAll fails: ' + bad.result); ok('a failed precache rejects the install (' + bad.result + ')');
  assert.ok(!bad.store.has(CUR), 'the half-filled new cache must be removed'); ok('the half-filled new cache ' + CUR + ' is removed');
  assert.ok(bad.store.get('kodiaq-obd-v1') && bad.store.get('kodiaq-obd-v1').old, 'the old cache is untouched'); ok('the previous version\'s cache is untouched');
  // fix-up 4: the parent already has a cache of the SAME name (same-name build update) and the update fails: that cache must survive untouched
  const same = await install(true, true);
  assert.ok(same.result.startsWith('rejected'), 'install still rejects: ' + same.result); ok('same-name update: the failed install still rejects');
  assert.ok(same.store.has(CUR) && same.store.get(CUR).parentEntries === 27, 'the pre-existing cache must survive'); ok('same-name update: the cache the parent is serving from (' + CUR + ') is NOT deleted');
  const good = await install(false);
  assert.equal(good.result, 'resolved'); assert.ok(good.store.get(CUR).full); ok('control: a complete precache installs and fills ' + CUR);
  console.log(n + ' service-worker install checks passed');
})().catch(e => { console.error('FAIL ' + (e && e.message || e)); process.exit(1); });
