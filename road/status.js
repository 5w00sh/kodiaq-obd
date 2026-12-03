// Kodiaq OBD V1 — operational status registry (v6.8.0 foundation).
// A pure function of a plain snapshot of what the app OBSERVES: no DOM, no clock, no storage. One catalogue keyed by a stable code
// (the code is also the i18n key); screens never contain their own status sentences. Messages state what happened and what it means.
// Unknown stays unknown (never zero, never healthy); a simulated or demo condition is always marked simulated; the cause is
// stated as "cause not established" unless it was observed. Subsystems the app cannot yet observe are listed in NOT_YET_REPORTED
// instead of being invented.
const OpStatus = (() => {
  const SEV = ['ok', 'info', 'unknown', 'attn', 'fault'];                    // low → high
  const rank = s => SEV.indexOf(s);
  const NAME = {bluetooth: 'Bluetooth', adapter: 'Adapter connection', ecu: 'ECU communication', gps: 'GPS acquisition', journey: 'Journey recording', fuel: 'Fuel measurement', storage: 'Storage and persistence', backup: 'Backup and recovery'};
  const ORDER = Object.keys(NAME);
  const NOT_YET_REPORTED = ['Bluetooth permissions', 'Adapter discovery', 'Measurement freshness', 'Motion-sensor acquisition', 'Road recording', 'External services', 'Offline availability', 'Vehicle condition', 'Application updates', 'Analytical confidence', 'Privacy protection'];
  const NONE = 'None needed.';
  const CAT = {};
  const C = (code, sub, sev, msg, o) => { CAT[code] = Object.assign({code, sub, sev, msg, reason: 'Observed state.', impact: 'Nothing is affected.', recovery: 'None needed.', action: NONE}, o || {}); };
  const f = v => typeof v === 'function' ? v : () => v;

  // ---- bluetooth
  C('BT.SERIAL.OK', 'bluetooth', 'ok', 'Bluetooth serial is available in this browser.');
  C('BT.SERIAL.UNSUPPORTED', 'bluetooth', 'attn', 'Bluetooth serial is not available in this browser: adapters cannot connect.', {reason: 'This browser does not provide Web Serial.', impact: 'Demo mode and phone-only recording still work. Engine data is unavailable.', action: 'Open the app in Chrome over https.'});
  // ---- adapter
  C('ADAPTER.UP', 'adapter', 'ok', 'Adapter connected.');
  C('ADAPTER.CONNECTING', 'adapter', 'info', p => `Connecting to your adapter${p.attempt > 1 ? ` (attempt ${p.attempt})` : ''}.`, {impact: 'Engine data is not available until it connects.', recovery: 'Searching automatically.'});
  C('ADAPTER.LOST', 'adapter', 'attn', 'Connection lost: reconnecting automatically.', {reason: 'The link closed or stopped answering. Cause not established.', impact: 'Engine data is paused. A journey keeps recording from the phone if phone recording is on.', recovery: p => `Retrying${p.attempt ? ` (attempt ${p.attempt})` : ''}.`});
  C('ADAPTER.LOST.MANUAL', 'adapter', 'info', 'Connection lost: automatic reconnection is off.', {reason: 'Automatic connection is switched off or was stopped by you.', action: 'Tap Connect to reconnect.'});
  C('ADAPTER.NEEDSTAP', 'adapter', 'info', 'Tap Connect to choose your adapter.', {reason: 'The browser needs a tap to open the Bluetooth chooser.', action: 'Tap Connect.'});
  C('ADAPTER.MANUALOFF', 'adapter', 'info', 'Automatic connection is off.', {reason: 'You stopped the connection, or switched automatic connection off.', action: 'Tap Connect when you want to connect.'});
  C('ADAPTER.NONE', 'adapter', 'info', 'No adapter chosen yet.', {impact: 'Engine data is unavailable. Phone-only recording still works.', action: 'Tap Connect to choose your adapter.'});
  C('ADAPTER.IDLE', 'adapter', 'info', 'Adapter not connected.', {impact: 'Engine data is unavailable.', action: 'Tap Connect.'});
  C('ADAPTER.UNSUPPORTED', 'adapter', 'info', 'No adapter connection is possible in this browser.', {impact: 'Demo mode and phone-only recording still work.'});
  C('ADAPTER.DEMO', 'adapter', 'info', 'Demo mode: simulated data, no adapter is used.', {reason: 'You started Demo.', impact: 'Every reading shown is simulated.'});
  // ---- ecu
  C('ECU.OK', 'ecu', 'ok', 'ECU responding.');
  C('ECU.SILENT', 'ecu', 'attn', 'Bluetooth connected: ECU not responding.', {reason: 'Cause not established (ignition off or ECU silent).', impact: 'Engine readings and fuel are unknown. GPS distance continues.', recovery: 'Asking again automatically.', action: 'Check the ignition is on.'});
  C('ECU.WAITING', 'ecu', 'unknown', 'Adapter connected: waiting for the first ECU reply.', {reason: 'No reply yet.', impact: 'Engine readings are unknown until the ECU answers.'});
  C('ECU.NA', 'ecu', 'info', 'ECU not queried: no adapter is connected.', {reason: 'There is no link to ask.', impact: 'Engine readings are not available.'});
  C('ECU.NA.RECORDING', 'ecu', 'unknown', 'ECU not queried: no adapter is connected.', {reason: 'There is no link to ask.', impact: 'Engine readings and fuel are unknown while the journey is recorded.'});
  C('ECU.DEMO', 'ecu', 'info', 'Demo mode: engine readings are simulated.');
  // ---- gps
  C('GPS.FIX', 'gps', 'ok', p => `GPS fix${p.acc != null ? `: accuracy ${Math.round(p.acc)} m` : ''}.`);
  C('GPS.COARSE', 'gps', 'attn', p => `GPS fix is coarse${p.acc != null ? ` (${Math.round(p.acc)} m)` : ''}: distance is not added from it.`, {reason: 'Accuracy is too low to measure distance reliably.', impact: 'Distance during this time may be incomplete. It is never estimated.', recovery: 'Waiting for a better fix.'});
  C('GPS.LOST', 'gps', 'attn', 'GPS signal lost: location recording paused.', {reason: 'No usable fix (tunnel, covered parking or poor sky view).', impact: 'Distance for this gap is unknown and is not bridged.', recovery: 'Searching for a fix.', action: NONE});
  C('GPS.SEARCHING', 'gps', 'info', 'Searching for a GPS fix.', {recovery: 'Searching.'});
  C('GPS.OFF', 'gps', 'info', 'GPS is off: location recording is off.', {impact: 'Distance and road recording are limited to what the adapter reports.', action: 'Switch GPS on in Settings if you want location recording.'});
  C('GPS.DENIED', 'gps', 'attn', 'Location permission denied: location recording is unavailable.', {reason: 'The browser blocked location for this app.', impact: 'Phone-only recording and road intelligence need location.', action: 'Allow location for this site in the browser settings.'});
  C('GPS.UNSUPPORTED', 'gps', 'attn', 'This browser has no location service: location recording is unavailable.');
  // ---- journey
  C('JOURNEY.IDLE', 'journey', 'info', 'No journey is being recorded.', {reason: 'Recording starts when you start moving or the engine starts.'});
  C('JOURNEY.IDLE.PHONEOFF', 'journey', 'info', 'No journey is being recorded: phone recording is off.', {reason: 'Journeys are recorded only while the adapter is connected.', action: 'Switch phone recording on to record without the adapter.'});
  C('JOURNEY.HYBRID', 'journey', 'ok', 'Recording this journey from the phone and the adapter.');
  C('JOURNEY.OBDONLY', 'journey', 'ok', 'Recording this journey from the adapter.');
  C('JOURNEY.PHONEONLY', 'journey', 'attn', 'Phone-only recording active: engine measurements unavailable.', {reason: 'No adapter connected, or the adapter is not answering.', impact: 'Distance and time are recorded. Fuel and engine data are not.', recovery: 'The journey continues and merges adapter data if it reconnects.'});
  C('JOURNEY.UNSAVED', 'journey', 'attn', p => `Journey recording: saving is retrying; ${p.pending} interval${p.pending === 1 ? ' is' : 's are'} held in memory.`, {reason: p => `The last save failed (${p.error || 'error not named'}).`, impact: 'Nothing is lost while the app stays open.', recovery: 'Saving again every few seconds.', action: 'Back up soon.'});
  C('JOURNEY.UNSAVED.FULL', 'journey', 'fault', p => `Storage full: new measurements cannot be saved (${p.pending} held in memory).`, {reason: 'The browser refused further writes.', impact: 'Recent measurements are lost if the app closes now.', recovery: 'Holding data in memory; the oldest is dropped, and counted, past the limit.', action: 'Back up, then free space.'});
  // ---- fuel
  C('FUEL.MEASURED', 'fuel', 'ok', 'Fuel is measured from the engine.');
  C('FUEL.UNKNOWN', 'fuel', 'unknown', 'Fuel use unknown: no engine data. Distance is still recorded.', {reason: 'Fuel is only measured from the engine.', impact: 'Economy and cost for this time are shown as “–”, never as zero.'});
  C('FUEL.IDLE', 'fuel', 'info', 'Fuel is measured while the adapter is connected and the ECU responds.');
  C('FUEL.DEMO', 'fuel', 'info', 'Demo mode: fuel figures are simulated.');
  // ---- storage / backup
  C('STORE.OK', 'storage', 'ok', 'Saving normally.');
  C('STORE.RETRYING', 'storage', 'attn', p => `Saving is struggling: ${p.pending || 0} interval${p.pending === 1 ? ' is' : 's are'} waiting.`, {reason: p => `The last save failed (${p.error || 'error not named'}).`, recovery: 'Saving again every few seconds.', action: 'Back up soon.'});
  C('STORE.FULL', 'storage', 'fault', 'Storage full: new measurements cannot be saved.', {reason: 'The browser refused further writes (quota).', impact: 'Recent measurements are held in memory only.', action: 'Back up, then free space.'});
  C('BACKUP.UNKNOWN', 'backup', 'unknown', 'No backup date is recorded by this version.', {reason: 'This version does not keep a record of when a backup was made.', action: 'Create a complete backup from Settings.', quiet: true});

  const SIM_NOTE = 'SIMULATED';
  function pick(s) {
    const out = {};
    const conn = s.conn || 'idle', demo = !!s.demo, serial = s.serial !== false;
    out.bluetooth = [serial ? 'BT.SERIAL.OK' : 'BT.SERIAL.UNSUPPORTED', {}];
    // adapter
    let a;
    if (demo) a = 'ADAPTER.DEMO';
    else if (conn === 'unsupported' || !serial) a = 'ADAPTER.UNSUPPORTED';
    else if (conn === 'connected') a = 'ADAPTER.UP';
    else if (conn === 'searching' || conn === 'connecting') a = 'ADAPTER.CONNECTING';
    else if (conn === 'lost') a = s.canAuto ? 'ADAPTER.LOST' : 'ADAPTER.LOST.MANUAL';
    else if (conn === 'needsTap') a = 'ADAPTER.NEEDSTAP';
    else if (conn === 'manualOff') a = 'ADAPTER.MANUALOFF';
    else a = s.connReason === 'no-adapter' ? 'ADAPTER.NONE' : 'ADAPTER.IDLE';
    out.adapter = [a, {attempt: s.attempt || 0}];
    // ecu
    const linked = conn === 'connected' && serial && !demo;
    let e;
    if (demo) e = 'ECU.DEMO';
    else if (!linked) e = (s.journey && s.journey.active) ? 'ECU.NA.RECORDING' : 'ECU.NA';
    else e = s.ecu === 'responding' ? 'ECU.OK' : s.ecu === 'silent' ? 'ECU.SILENT' : 'ECU.WAITING';
    out.ecu = [e, {}];
    // gps
    const g = s.gps || 'off', gm = {ok: 'GPS.FIX', coarse: 'GPS.COARSE', lost: 'GPS.LOST', searching: 'GPS.SEARCHING', off: 'GPS.OFF', denied: 'GPS.DENIED', unsupported: 'GPS.UNSUPPORTED'};
    out.gps = [gm[g] || 'GPS.SEARCHING', {acc: s.gpsAcc}];
    // journey
    const j = s.journey || {}, persist = (s.persist || 'ok');
    let jc;
    const engineOk = linked && s.ecu === 'responding';
    if (!j.active) jc = s.phoneRec === false ? 'JOURNEY.IDLE.PHONEOFF' : 'JOURNEY.IDLE';
    else if (persist === 'full') jc = 'JOURNEY.UNSAVED.FULL';
    else if (persist === 'retrying') jc = 'JOURNEY.UNSAVED';
    else if (demo) jc = 'JOURNEY.HYBRID';
    else if (engineOk && j.phone) jc = 'JOURNEY.HYBRID';
    else if (engineOk) jc = 'JOURNEY.OBDONLY';
    else jc = 'JOURNEY.PHONEONLY';
    out.journey = [jc, {pending: s.pending || 0, error: s.persistError}];
    // fuel
    let fc;
    if (demo) fc = 'FUEL.DEMO'; else if (engineOk) fc = 'FUEL.MEASURED'; else fc = j.active ? 'FUEL.UNKNOWN' : 'FUEL.IDLE';
    out.fuel = [fc, {}];
    out.storage = [persist === 'full' ? 'STORE.FULL' : persist === 'retrying' ? 'STORE.RETRYING' : 'STORE.OK', {pending: s.pending || 0, error: s.persistError}];
    out.backup = ['BACKUP.UNKNOWN', {}];
    return out;
  }
  function build(s) {
    const picks = pick(s || {}), simulated = !!(s && (s.demo || s.sim)), records = [];
    for (const sub of ORDER) {
      const [code, p] = picks[sub], c = CAT[code];
      records.push({sub, name: NAME[sub], code, sev: c.sev, msg: f(c.msg)(p), reason: f(c.reason)(p), impact: f(c.impact)(p), recovery: f(c.recovery)(p), action: f(c.action)(p),
        simulated: simulated && (sub === 'adapter' || sub === 'ecu' || sub === 'fuel' || sub === 'journey'), since: (s && s.since && s.since[sub]) || null, evidence: evidence(sub, s || {}, p)});
    }
    const attention = records.filter(r => rank(r.sev) >= rank('attn')), unknown = records.filter(r => r.sev === 'unknown'), unknownLoud = unknown.filter(r => !CAT[r.code].quiet);
    return {records, attention, unknown, unknownLoud, simulated, notYetReported: NOT_YET_REPORTED.slice(), worst: records.reduce((m, r) => rank(r.sev) > rank(m) ? r.sev : m, 'ok')};
  }
  function evidence(sub, s, p) {      // counters and names only; never addresses, device names or locations
    if (sub === 'adapter') return `state=${s.conn || 'idle'} attempts=${s.attempt || 0}`;
    if (sub === 'ecu') return `ecu=${s.ecu || 'n/a'}`;
    if (sub === 'gps') return `gps=${s.gps || 'off'}${p.acc != null ? ' acc=' + Math.round(p.acc) + 'm' : ''}`;
    if (sub === 'journey') return `active=${!!(s.journey && s.journey.active)} pending=${s.pending || 0}`;
    if (sub === 'storage') return `persist=${s.persist || 'ok'} pending=${s.pending || 0}${s.persistError ? ' err=' + s.persistError : ''}`;
    return '';
  }
  // Statements that must never be displayed together; used by tests that enumerate input combinations.
  function contradictions(model) {
    const r = Object.fromEntries(model.records.map(x => [x.sub, x])), bad = [];
    if (r.ecu.code === 'ECU.OK' && r.adapter.code !== 'ADAPTER.UP') bad.push('ECU responding without a connected adapter');
    if (r.fuel.code === 'FUEL.MEASURED' && r.ecu.code !== 'ECU.OK') bad.push('fuel measured without a responding ECU');
    if (r.journey.code === 'JOURNEY.OBDONLY' && r.ecu.code !== 'ECU.OK') bad.push('adapter-only journey without a responding ECU');
    if (r.journey.code === 'JOURNEY.HYBRID' && r.ecu.code !== 'ECU.OK' && r.ecu.code !== 'ECU.DEMO') bad.push('hybrid journey without engine data');
    if (r.journey.code === 'JOURNEY.PHONEONLY' && r.ecu.code === 'ECU.OK') bad.push('phone-only recording while the ECU responds');
    if (r.storage.sev !== 'ok' && r.journey.sev === 'ok') bad.push('journey recording OK while storage is failing');
    if (r.bluetooth.code === 'BT.SERIAL.UNSUPPORTED' && r.adapter.code === 'ADAPTER.UP') bad.push('adapter connected without Bluetooth serial');
    for (const x of model.records) if (!x.msg || /something went wrong|limited functionality|\bhealthy\b/i.test(x.msg)) bad.push('forbidden or empty message: ' + x.code);
    return bad;
  }
  return {build, contradictions, CAT, NAME, ORDER, NOT_YET_REPORTED, SEV, rank};
})();
if (typeof module !== 'undefined') module.exports = OpStatus;
