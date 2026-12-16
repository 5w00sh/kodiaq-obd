"""v6.7.5-diag.4 fix-up 1b: the Codex review of d6d216d (B1, S1, S2, S3, S5, S6). Fix-up 1c removed the recovery of dead pages (test_diag4_fixup1c.py). Test-first. Synthetic only: mock adapter, mock motion, no coordinates."""
import json, os, sys
os.environ.setdefault('KEEP_GOING', '1')
from common import app, check, FAILS

PERM = ["accelerometer", "gyroscope"]
wait = lambda page, e, t=60000: page.wait_for_function(e, timeout=t)
def trips(page): return json.loads(page.evaluate("localStorage.getItem('kobd_trips') || '[]'"))
def last(page): t = trips(page); return t[-1] if t else {}
def start(page, road=False):
    page.evaluate("__mock.cruise = 90; window.confirm = () => true")
    if road and not page.evaluate("RR.on"): page.click('nav button[data-p="car"]'); page.click("#btnRoad")
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('trip running')")
    wait(page, "latest.rpm > 300 && latest.speed > 5 && latest.volt != null", 30000); page.evaluate("trip.km = 1")
    if road: wait(page, "RR.rowsThisTrip >= 6", 40000)
def regen(page):
    page.evaluate("supportedPids.delete('8B')"); page.wait_for_timeout(2500)
    page.evaluate("dpf.flag8B = true; dpf.at8B = Date.now()"); wait(page, "dpf.active", 20000)
def stop(page): page.evaluate("document.getElementById('btnStop').click()"); wait(page, "!running"); page.wait_for_timeout(600)
def no_errors(page, tag): check(not page.errors, f"{tag}: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

FULL = [{"date": f"2026-01-{1 + i // 24:02d}T{i % 24:02d}:00:00.000Z", "miles": 1.0 + i / 1000, "litres": 0.1, "mpg": 45.0, "stops": []} for i in range(300)]
IDB = """async () => ({outlines: (await RoadStore.all('outlines')).map(o => JSON.stringify(o)).sort(),
  meta: (await RoadStore.all('trips')).map(({n, bytes, end, regenRowsCar, regenRowsLearned, ...m}) => JSON.stringify(m)).sort(),
  other: JSON.stringify([await RoadStore.all('archive'), await RoadStore.all('reports'), await RoadStore.all('register')])})"""
SNAP = "Object.fromEntries(Object.keys(localStorage).filter(k => k !== 'kobd_motionLog').sort().map(k => [k, localStorage.getItem(k)]))"

# ---------- B1: pagehide + back-forward restore leaves no trace; a full history keeps every entry ----------
with app(motion={"rate": 50}, permissions=PERM) as page:
    page.evaluate("h => localStorage.setItem('kobd_trips', JSON.stringify(h))", FULL); start(page, road=True)
    page.evaluate("RR.flush(true)"); page.wait_for_timeout(500); idb0 = page.evaluate(IDB)
    r = page.evaluate("""() => { saveSince(); store.set('bands', bands); const snap = () => """ + SNAP + """; const before = snap();
        window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true})); const hidden = snap();
        window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true})); return {before, hidden, after: snap()}; }""")
    page.wait_for_timeout(1500); idb1 = page.evaluate(IDB)
    check(r["hidden"]["kobd_trips"] == r["before"]["kobd_trips"], f"B1: pagehide leaves completed history alone, 300 of 300 entries ({len(json.loads(r['hidden']['kobd_trips']))})")
    diff = sorted(k for k in set(r["before"]) | set(r["after"]) if r["before"].get(k) != r["after"].get(k))
    check(not diff, f"B1: after the restore local storage is exactly as before pagehide (differs: {diff})")
    for k in ("outlines", "meta", "other"): check(idb0[k] == idb1[k], f"B1: after the restore IndexedDB '{k}' is exactly as before pagehide")
    check("provisional" not in json.dumps([r["after"], idb1]), "B1: no provisional record left anywhere")
    stop(page); h = trips(page)
    check(len(h) == 300 and h[:-1] == FULL[1:] and h[-1]["endReason"] == "stop", f"B1: the final Stop adds exactly one journey ({len(h)} entries)")
    no_errors(page, "B1")

# ---------- S1: restore while a write is still awaiting its commit ----------
with app(motion={"rate": 50}, permissions=PERM) as page:
    start(page, road=True); page.evaluate("RR.flush(true)")
    page.evaluate("""() => { const d = Object.getOwnPropertyDescriptor(IDBTransaction.prototype, 'oncomplete');
        Object.defineProperty(IDBTransaction.prototype, 'oncomplete', {configurable: true, get: d.get, set(fn){ d.set.call(this, e => setTimeout(() => fn.call(this, e), 700)); }}); }""")
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true}))"); page.wait_for_timeout(200)
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))"); page.wait_for_timeout(4000)
    m = page.evaluate("RR.trips().then(l => l[0])")
    check("endReason" not in m and "provisional" not in m, f"S1: a commit finishing after the restore cannot bring the end back ({m.get('endReason')})")

# ---------- S2: missing RPM is not measured low RPM (the timer itself is unchanged) ----------
NO_RPM = "(() => { window.__cmd = cmd; cmd = (c, t) => c === '010C' ? __cmd(c, t).then(() => ['NO DATA']) : __cmd(c, t); })()"
for name, gap in (("never read", None), ("long hole in the readings", 5000)):
    with app() as page:
        start(page); page.evaluate("OBD_LOST_MS = 3000; TRIP_STOP_MS = 3000; TRIP_MERGE_MS = 12000; __mock.engine = false")
        if gap is None: page.evaluate(NO_RPM)
        else:
            page.wait_for_timeout(2000); page.evaluate(NO_RPM); page.wait_for_timeout(gap); page.evaluate("cmd = window.__cmd")
        wait(page, "document.getElementById('status').textContent.includes('trip saved')", 60000); t = last(page); ev = t.get("endEvidence") or {}
        check(t.get("endReason") == "no-rpm-timeout", f"S2 {name}: labelled 'no-rpm-timeout' ({t.get('endReason')})")
        check("rpmLowWindowS" not in ev and ev.get("rpmUnreadMaxGapS", 0) >= 3, f"S2 {name}: evidence names the gap, claims no low-rpm window ({ev})")

# ---------- S3: time the app could not poll is not adapter silence ----------
with app() as page:
    start(page); regen(page)
    page.evaluate("OBD_LOST_MS = 3000; window.confirm = () => { const e = Date.now() + 4500; while (Date.now() < e); return true; }")
    stop(page); t = last(page); ev = t.get("endEvidence") or {}
    check(t.get("endReason") == "stop" and ev.get("msSinceLastObdReply", 1e9) < 3000, f"S3: 4.5 s in the Stop dialog is still 'stop' ({t.get('endReason')}, {ev.get('msSinceLastObdReply')} ms)")
with app() as page:
    start(page)
    page.evaluate("""() => { OBD_LOST_MS = 4000; let first = true; writer.write = () => Promise.resolve();
        readUntilPrompt = () => { if (!first) return new Promise(() => {}); first = false; const e = Date.now() + 4500; while (Date.now() < e); return Promise.reject(new Error('timeout')); }; }""")
    wait(page, "silenceOpen !== null", 20000); stop(page); t = last(page)
    check(t.get("endReason") == "stop", f"S3: a suspended page (one request timing out on return) is not 'obd-lost' ({t.get('endReason')})")

# ---------- S5: counts and recording end describe stored rows ----------
STORED = "(async () => { const m = (await RR.trips())[0], rows = await RR.rows(m.id); return {car: rows.filter(r => r.regenSrc === 'car-8B').length, meta: m.regenRowsCar, end: m.end, lastRow: Math.max(...rows.map(r => r.t))}; })()"
with app(motion={"rate": 50}, permissions=PERM) as page:
    start(page, road=True); regen(page); n = page.evaluate("RR.rowsThisTrip"); wait(page, f"RR.rowsThisTrip >= {n + 8}", 40000)
    s = page.evaluate("RR.flush().then(() => " + STORED + ")")
    check(s["meta"] == s["car"], f"S5: a normal flush reports only committed rows ({s['meta']} vs {s['car']})")
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true}))"); page.wait_for_timeout(1500); s = page.evaluate(STORED)
    check(s["meta"] == s["car"] and s["end"] == s["lastRow"], f"S5: after pagehide the record still describes stored rows ({s['meta']} vs {s['car']}, end past last row by {s['end'] - s['lastRow']} ms)")
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))")
    page.evaluate("document.getElementById('btnRoad').click()"); page.wait_for_timeout(1500); s = page.evaluate(STORED); stop(page); t = last(page)
    check(t.get("regenRowsCar") == s["car"] and s["car"] >= 3, f"S5: mapping switched off before Stop keeps the trip's counts ({t.get('regenRowsCar')} vs {s['car']})")
    no_errors(page, "S5")

# ---------- S6: the end evidence follows the latest car status ----------
with app() as page:
    start(page); regen(page); page.evaluate("__mock.engine = false"); wait(page, "latest.rpm < 300", 20000)
    page.evaluate("dpf.flag8B = false; dpf.at8B = Date.now()"); page.wait_for_timeout(2000); stop(page); t = last(page); ev = t.get("endEvidence") or {}
    check(ev.get("regenAtEnd") is False and ev.get("regenSrcAtEnd") is None, f"S6: 8B withdrawn at 0 rpm -> no regen at the end ({ev.get('regenAtEnd')}, {ev.get('regenSrcAtEnd')})")
    check(t.get("regenDuring") is True, "S6: the whole-trip flag is kept")

print("RESULT", "ALL OK" if not FAILS else f"{len(FAILS)} FAILED"); sys.exit(1 if FAILS else 0)
