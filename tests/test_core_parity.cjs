// Core algorithm parity between V1 and V2. The SHARED files must be byte-identical in both repos (csv.js: ignoring V1's trailing Node export line).
// Pinned hashes below are the contract; changing a shared file means updating BOTH repos, the golden file (tests/shared/road-golden.json) and this list in one step.
// If the sibling checkout exists ($KODIAQ_V2_DIR or ~/kodiaq-obd-v2) it is compared read-only: a difference WARNS (STRICT_PARITY=1 makes it fail).
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path'), os = require('node:os'), crypto = require('node:crypto');
const root = path.join(__dirname, '..'), sha = b => crypto.createHash('sha256').update(b).digest('hex');
const norm = (f, b) => f === 'csv.js' ? Buffer.from(b.toString('utf8').replace(/\n?if\(typeof module!=="undefined"\) module\.exports=\{readRoadCsv\};\n?$/, '\n').replace(/\n+$/, '\n')) : b;
const PINNED = {   // sha256 of road/<file> (normalised)
  'analytics.js': 'fb977d7bdaf74ab524820b7784b05603937a978b6952f1821990a3afc76afd39',
  'csv.js': 'c3c5ccb7aad1f5a7bc59f89100dc73bba35f7de2227fd223d47efa5eaae44335',
  'sensors.js': '0b1812b553c0e2c2cda8ef9cc3ef71c5ea62c0221d13e245777aa1a25c030f94',
  'worker.js': '7de9651329e25246d2679302d0c9af742be891d38373aaa2d2ee9bbf6b4a4663',
  'units.js': 'c340ba950bebc84b04ee12ce3dc212c1af17839d10970e4d3b75d872c483c625',
  'rankings.js': '9f454de30129a081cb86d107c2acfc8f59eee0bc51dfcd5a86c91ce7e54ed794',
  'events.js': '32b7c2a964c5e0e1d9611f21bc20eb8e04a295083461434ca36dd02cf43f370b',
  'names.js': '256afa8c9c007d7abd2689729b79ecd773c0df211e4d743b2697d73b3550dde3',
};
let n = 0, warn = 0;
for (const [f, want] of Object.entries(PINNED)) {
  const mine = sha(norm(f, fs.readFileSync(path.join(root, 'road', f))));
  if (want) { assert.equal(mine, want, f + ' changed: update both repos, golden file and PINNED together'); n++; console.log('PASS pinned ' + f); }
}
const sib = process.env.KODIAQ_V2_DIR || path.join(os.homedir(), 'kodiaq-obd-v2');
if (!fs.existsSync(path.join(sib, 'road'))) console.log('SKIP sibling checkout not found at ' + sib);
else for (const f of Object.keys(PINNED).filter(f => PINNED[f])) {
  const p = path.join(sib, 'road', f);
  if (!fs.existsSync(p)) { console.log('WARN sibling lacks ' + f); warn++; continue; }
  const same = sha(norm(f, fs.readFileSync(p))) === PINNED[f];
  console.log((same ? 'PASS' : 'WARN') + ' sibling ' + f + (same ? ' identical' : ' DIFFERS from the pinned core: algorithms have diverged'));
  if (!same) warn++;
}
if (warn && process.env.STRICT_PARITY) { console.error('FAIL ' + warn + ' sibling difference(s) with STRICT_PARITY=1'); process.exit(1); }
console.log(n + ' pinned core files verified' + (warn ? ', ' + warn + ' sibling warning(s)' : ''));
