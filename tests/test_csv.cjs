// Synthetic data only. Run with Node (see HANDOVER.md for the bundled binary).
const assert = require('node:assert/strict');
const {readRoadCsv} = require('../road/csv.js');
const H = 'trip,t,lat,lon,acc,speed,rpm,n,vRms,vPp,jerkMax,rollRms,pitchRms,yawRms,gx,gy,gz';
const row = (trip, t, extra = {}) => [trip, t, 54.05, -1.91, 5, 50, 1800, 50, 0.4, 1, 5, 2, 2, 2, 0, 0, 9.8].map((v, i) => Object.values({...{}, ...extra})[i] ?? v).join(',');
let n = 0; const check = (name, fn) => { fn(); n++; console.log('PASS ' + name); };
const throwsMsg = (fn, re) => assert.throws(fn, e => re.test(e.message));
check('multi-trip file groups rows by trip id in file order', () => {
  const g = readRoadCsv([H, row(7, 1000), row(7, 2000), row(9, 3000)].join('\n'));
  assert.deepEqual(g.map(x => [x.id, x.rows.length]), [[7, 2], [9, 1]]);
  assert.equal(g[0].rows[0].t, 1000); assert.equal(g[0].rows[0].vRms, 0.4); assert.equal(g[0].rows[0].touched, null);
});
check('BOM, CRLF and blank lines are accepted', () => {
  assert.equal(readRoadCsv('﻿' + [H, row(1, 1000), '', row(1, 2000)].join('\r\n') + '\r\n')[0].rows.length, 2);
});
check('empty numeric fields stay null, never zero', () => {
  const r = readRoadCsv(H + '\n1,1000,54.05,-1.91,,,,,,,,,,,,,\n')[0].rows[0];
  assert.equal(r.lat, 54.05); for (const k of ['acc', 'speed', 'rpm', 'vRms', 'gz']) assert.equal(r[k], null, k);
});
check('touched column parses true/false/1/0 and is null when absent or blank', () => {
  const g = readRoadCsv(H + ',touched\n' + [1,1000,'true'].join(',').replace('1,1000,true', '1,1000,54.05,-1.91,5,50,1800,50,0.4,1,5,2,2,2,0,0,9.8,true') + '\n1,2000,54.05,-1.91,5,50,1800,50,0.4,1,5,2,2,2,0,0,9.8,0\n1,3000,54.05,-1.91,5,50,1800,50,0.4,1,5,2,2,2,0,0,9.8,\n');
  assert.deepEqual(g[0].rows.map(r => r.touched), [true, false, null]);
});
check('quoted road names with commas and doubled quotes survive', () => {
  const g = readRoadCsv(H + ',roadName\n1,1000,54.05,-1.91,5,50,1800,50,0.4,1,5,2,2,2,0,0,9.8,"High St, ""Old"" Town"\n');
  assert.equal(g[0].rows[0].roadName, 'High St, "Old" Town');
});
check('wrong schema, duplicate columns and empty files are rejected', () => {
  throwsMsg(() => readRoadCsv('a,b\n1,2\n'), /V1 or V2 road recording CSV/);
  throwsMsg(() => readRoadCsv(H + ',vRms\n'), /V1 or V2 road recording CSV/);
  throwsMsg(() => readRoadCsv(H + '\n'), /no measurements/);
  throwsMsg(() => readRoadCsv(''), /V1 or V2 road recording CSV/);
});
check('bad trip id, timestamp or column count rejects the whole file (nothing imported)', () => {
  for (const bad of ['x,1000', '1,abc', '1,-5', '1,1.5', '-1,1000', '1,9000000000000000']) throwsMsg(() => readRoadCsv(H + '\n' + row(1, 1000) + '\n' + bad + ',54.05\n'), /record 3|Invalid/);
  throwsMsg(() => readRoadCsv(H + '\n' + row(1, 1000) + ',99\n'), /Invalid trip, timestamp or column count in record 2/);
});
check('unclosed quote is an error', () => throwsMsg(() => readRoadCsv(H + ',roadName\n1,1000,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,"oops\n'), /Unclosed/));
check('non-numeric measurement text becomes null (not NaN, not 0)', () => {
  const r = readRoadCsv(H + '\n1,1000,54.05,-1.91,5,fast,1800,50,NaN,1,5,2,2,2,0,0,9.8\n')[0].rows[0];
  assert.equal(r.speed, null); assert.equal(r.vRms, null);
});
console.log(n + ' CSV checks passed');
