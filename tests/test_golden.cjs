// Golden test: the shared fixtures must reproduce tests/shared/road-golden.json exactly (same file used by V2).
// Regenerate ONLY on a deliberate algorithm change (bump the model version, update both repos): `node tests/test_golden.cjs --write`.
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const model = require('../road/analytics.js'), {SCENARIOS, run} = require('./shared/fixtures.js');
const file = path.join(__dirname, 'shared', 'road-golden.json');
const actual = Object.fromEntries(Object.keys(SCENARIOS).map(n => [n, run(model, n)]));
if (process.argv.includes('--write')) { fs.writeFileSync(file, JSON.stringify({model: 1, scenarios: actual}, null, 1) + '\n'); console.log('wrote ' + file); process.exit(0); }
const golden = JSON.parse(fs.readFileSync(file, 'utf8'));
assert.equal(golden.model, 1);
let n = 0;
for (const name of Object.keys(SCENARIOS)) { assert.deepEqual(actual[name], golden.scenarios[name], name); n++; console.log('PASS golden: ' + name); }
assert.deepEqual(Object.keys(golden.scenarios).sort(), Object.keys(SCENARIOS).sort());
console.log(n + ' golden scenarios match');
