/* SI-3 read-only diagnostic gateway (v6.7.5a). EVERY command the app sends to the adapter passes through check() first.
   Anything not on the allowlist is refused here, before a single byte reaches the Bluetooth port. There is deliberately NO write, clear (Mode 04),
   actuator, coding, adaptation, security-access, session-control, ECU-reset or header-changing request, and no way to add one at run time.
   Replies are also bounded and cleaned (SI-2) before the app parses them. Pure functions, no DOM: unit-tested in Node. */
const ObdGateway = (() => {
  'use strict';
  // [pattern, kind]. The patterns are anchored; the command is upper-cased and trimmed first. Nothing else is ever sent.
  const RULES = [
    [/^AT(Z|E0|L0|S0|H0|SP0|DPN|RV)$/, 'adapter-setup'],        // initialise / report protocol / battery voltage. ATSH (header change) and ATPP (programming) are NOT here.
    [/^01[0-9A-F]{2}$/, 'mode01-read'],                          // live data, one PID
    [/^0902$/, 'mode09-vin'],                                    // vehicle identification (read)
    [/^(03|07|0A)$/, 'dtc-read'],                                // stored / pending / permanent fault codes (read only)
  ];
  const MAX_CMD = 8, MAX_LINES = 64, MAX_LINE = 200;
  const stats = {allowed: 0, blocked: 0, lastBlocked: null};
  function classify(c) {
    if (typeof c !== 'string') return null;
    const t = c.trim().toUpperCase();
    if (!t || t.length > MAX_CMD) return null;
    for (const [re, kind] of RULES) if (re.test(t)) return {cmd: t, kind};
    return null;
  }
  function check(c) {
    const r = classify(c);
    if (!r) { stats.blocked++; stats.lastBlocked = String(c).slice(0, 12).replace(/[^\x20-\x7e]/g, '?'); const e = new Error('Blocked by the read-only gateway'); e.code = 'GATEWAY_BLOCKED'; throw e; }
    stats.allowed++; return r.cmd;
  }
  // SI-2: adapter text is untrusted. Keep plain printable ASCII, cap line count and length, never let it carry markup or control bytes into the app.
  function cleanLines(lines) {
    const out = []; let rejected = 0;
    for (const l of (Array.isArray(lines) ? lines : [])) {
      if (out.length >= MAX_LINES) { rejected++; continue; }
      const s = String(l);
      if (/[^\x20-\x7e]/.test(s)) { rejected++; continue; }
      out.push(s.length > MAX_LINE ? s.slice(0, MAX_LINE) : s);
    }
    return {lines: out, rejected};
  }
  return {check, classify, cleanLines, stats, RULES, MAX_LINES, MAX_LINE};
})();
if (typeof module !== 'undefined') module.exports = ObdGateway;
