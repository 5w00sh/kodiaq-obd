// SI-3 / SI-2: the read-only gateway. Anything that could write, clear, actuate, code or reconfigure is refused; replies are bounded plain ASCII.
const G = require('../road/gateway.js'); let fail = 0;
const ok = (c, m) => { console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) fail++; };
const allowed = ['ATZ','ATE0','ATL0','ATS0','ATH0','ATSP0','ATDPN','ATRV','0100','010C','010d','0902','03','07','0A',' 0105 '];
for (const c of allowed) { let r = null; try { r = G.check(c); } catch (e) { r = e; } ok(typeof r === 'string', `allowed: ${JSON.stringify(c)}`); }
const denied = ['04','0400','14','11 01','1101','10 03','2E F190 00','2EF19000','2F','2F0301','27 01','3101','3103','3E','3E00','85 02','8501','22F190','2201','2101','1A87','ATSH7E0','ATPP','ATPPS','ATWS','ATCAF0','ATSP6','ATSP','ATI','ATD','ATFI','ATMA','ATPC','ATBRD10','AT@3','AT','0100 ','01','0','','0900','0901','0903','0A0','0B','0C','1','01000','010G','0102\r04','0102\n04','01;04','0102 04','\u0000','0104\u0000'];
for (const c of denied) { let thrown = null; try { G.check(c); } catch (e) { thrown = e; } if (c === '0100 ') { ok(thrown === null, 'trailing space is trimmed, still read-only 0100'); continue; } ok(thrown && thrown.code === 'GATEWAY_BLOCKED', `denied: ${JSON.stringify(c)}`); }
// every service byte other than 01, 03, 07, 09(02), 0A and the AT setup set is refused, for every 2-hex-digit service and a handful of payloads
let leaked = 0;
for (let sv = 0; sv < 256; sv++) { const h = sv.toString(16).toUpperCase().padStart(2, '0'); for (const tail of ['', '00', '02', '0C', 'F190', '0101', 'FF']) { const c = h + tail; if (G.classify(c)) { const okSv = ['01', '03', '07', '09', '0A'].includes(h); if (!okSv) leaked++; } } }
ok(leaked === 0, 'no service other than 01/03/07/09/0A is ever allowed (full 0x00-0xFF sweep)');
ok(!G.RULES.some(([re]) => re.test('04') || re.test('0400')), 'Mode 04 (clear fault codes) is not in the allowlist');
// random fuzz: nothing outside the exact grammar passes
let seed = 12345; const rnd = () => (seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff; const al = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ @;\r\n';
const grammar = /^(AT(Z|E0|L0|S0|H0|SP0|DPN|RV)|01[0-9A-F]{2}|0902|03|07|0A)$/; let bad = 0;
for (let i = 0; i < 20000; i++) { const n = 1 + Math.floor(rnd() * 7); let c = ''; for (let k = 0; k < n; k++) c += al[Math.floor(rnd() * al.length)]; let pass = true; try { G.check(c); } catch { pass = false; } if (pass !== grammar.test(c.trim().toUpperCase())) bad++; }
ok(bad === 0, 'fuzz 20000 random strings: gateway agrees exactly with the allowlist grammar');
const before = G.stats.blocked; try { G.check(4); } catch {} try { G.check(null); } catch {} try { G.check({ toString: () => '0100' }); } catch {}
ok(G.stats.blocked === before + 3, 'non-string input is refused and counted');
// replies
const r1 = G.cleanLines(['41 0C 1A F8', 'NO DATA', '<script>x</script>', 'café', 'ok\u0000', 'A'.repeat(500)]);
ok(r1.lines.length === 4 && r1.rejected === 2, 'replies: non-ASCII/control lines rejected, markup kept only as inert text');
ok(r1.lines.every(l => l.length <= G.MAX_LINE), 'replies: over-long lines truncated');
ok(G.cleanLines(Array(500).fill('41')).lines.length === G.MAX_LINES, 'replies: line count capped');
ok(G.cleanLines('nope').lines.length === 0, 'replies: non-array input yields nothing');
console.log(fail ? `${fail} FAILED` : 'ALL OK'); process.exit(fail ? 1 : 0);
