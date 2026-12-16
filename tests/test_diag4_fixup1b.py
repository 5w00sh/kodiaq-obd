"""v6.7.5-diag.4 fix-up 1b: the Codex review of d6d216d (B1, S1, S2, S3, S5, S6). Test-first. Synthetic only: mock adapter, mock motion, no coordinates."""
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

# ---------- B1: a page that never comes back is recovered at the next start, from what was really stored ----------
with app(motion={"rate": 50}, permissions=PERM) as page:
    start(page, road=True); regen(page); n = page.evaluate("RR.rowsThisTrip"); wait(page, f"RR.rowsThisTrip >= {n + 5}", 40000)
    page.evaluate("RR.flush(true)"); page.reload(); wait(page, "typeof RR !== 'undefined'"); page.wait_for_timeout(2000)
    h = trips(page); t = last(page)
    stored = page.evaluate("RR.trips().then(async l => ({meta: l[0], car: (await RR.rows(l[0].id)).filter(r => r.regenSrc === 'car-8B').length}))")
    check(len(h) == 1 and t.get("endReason") == "closed", f"B1: not returning -> one journey 'closed' after the next start ({len(h)}, {t.get('endReason')})")
    check(t.get("regenRowsCar") == stored["car"] and stored["car"] >= 1, f"B1: its regen count is the stored rows ({t.get('regenRowsCar')} vs {stored['car']})")
    check(stored["meta"].get("endReason") == "closed", "B1: the recording's record says 'closed' too")
    check(page.evaluate("localStorage.getItem('kobd_tripPending')") is None, "B1: the recovery snapshot is used up")

# ---------- recovery: original times, exactly once, marked 'recovered', never merged with the next trip ----------
PENDING = "JSON.parse(localStorage.getItem('kobd_tripPending') || 'null')"
def killed(page):
    """pagehide, then the page dies: tripOpen is cleared so that the real pagehide of the reload cannot rewrite the snapshot (a killed page sends none)"""
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true}))"); p = page.evaluate(PENDING)
    t0 = page.evaluate("new Date(trip.t0).toISOString()"); page.evaluate("tripOpen = false; running = false"); return p, t0
def reload(page): page.reload(); wait(page, "typeof RR !== 'undefined'"); page.wait_for_timeout(2000)
with app(motion={"rate": 50}, permissions=PERM) as page:
    start(page, road=True); page.evaluate("RR.flush(true)"); p, t0 = killed(page)
    page.wait_for_timeout(8000); t_next = page.evaluate("Date.now()"); reload(page); h = trips(page); t = last(page); ev = t.get("endEvidence") or {}
    check(t.get("date") == t0 and t.get("end") == p["rec"]["end"] and t.get("end", t_next) <= t_next - 8000, f"R: original start and end kept, not the next start's time ({t.get('date')}, end {t_next - t.get('end', 0)} ms before the next start)")
    check(len(h) == 1 and t.get("endReason") == "closed" and ev.get("recovered") is True, f"R: one record, 'closed', endEvidence.recovered ({len(h)}, {t.get('endReason')}, {ev.get('recovered')})")
    meta = page.evaluate("RR.trips().then(l => l[0])")
    check(meta.get("endEvidence", {}).get("recovered") is True and meta["start"] < t_next - 8000 and meta["end"] < t_next - 8000, "R: the recording keeps its own times and is marked recovered")
    reload(page); check(trips(page) == h, f"R: another start adds nothing ({len(trips(page))})")
    start(page, road=True); page.evaluate("RR.flush(true)"); stop(page); h2 = trips(page); recs = page.evaluate("RR.trips().then(l => l.map(m => [m.id, m.endReason]))")
    check(len(h2) == 2 and h2[0] == h[0] and h2[1]["date"] != t0 and h2[1]["endReason"] == "stop" and h2[1]["km"] < 2 and "recovered" not in h2[1]["endEvidence"], f"R: the new trip is separate; the recovered one is untouched ({len(h2)})")
    check(h2[1].get("rr") != h2[0].get("rr") and [r[1] for r in sorted(recs)] == ["closed", "stop"], f"R: two separate recordings ({recs})")
    no_errors(page, "R")
with app() as page:                                                    # the rows were already summarised: the snapshot must not add or replace anything
    start(page); p, t0 = killed(page)
    done = {**p["rec"], "endReason": "stop", "km": 9.9}; del done["provisional"]
    page.evaluate("d => localStorage.setItem('kobd_trips', JSON.stringify([d]))", done); reload(page)
    check(trips(page) == [done] and page.evaluate(PENDING) is None, f"R: already summarised -> still exactly one, unchanged ({len(trips(page))}, {last(page).get('endReason')})")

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
