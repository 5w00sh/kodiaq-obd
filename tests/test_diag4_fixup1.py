"""v6.7.5-diag.4 fix-up 1: log WHY a trip ended and which source produced each regen row. Test-first (written before the code).
 1 Stop button -> endReason 'stop'.            2 page hidden -> 'hidden'; pagehide -> 'closed'.      3 OBD replies stop, page visible -> 'obd-lost' (no ignition inference).
 4 every trip record carries endEvidence (no coordinates / place data).   5 a regen row says where it came from: regenSrc 'car-8B' | 'learned' (regen=1 kept).
 6 trip summary gains regenRowsCar / regenRowsLearned (regenDuring unchanged, documented in a code comment).   7 an old schema-3 backup imports and shows 'unknown'.
 8 the new fields reach the JSON export and the export still fails closed.
Everything is synthetic: the mock adapter, mock motion and no coordinates at all."""
import json, os, re, sys
os.environ.setdefault('KEEP_GOING', '1')
from common import app, check, FAILS, ROOT

PERM = ["accelerometer", "gyroscope"]
EVIDENCE_KEYS = {"lastRpm", "lastSpeedKmh", "msSinceLastObdReply", "lastVoltage", "regenAtEnd", "regenSrcAtEnd"}
wait = lambda page, e, t=60000: page.wait_for_function(e, timeout=t)
DROP = """(() => { window.__rup = readUntilPrompt; window.__wr = writer.write; writer.write = () => Promise.resolve(); readUntilPrompt = t => new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), t || 2500)); })()"""
UNDROP = "readUntilPrompt = window.__rup; writer.write = window.__wr; true"
FOCUS = """(() => { window.__vis = 'visible'; Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => window.__vis});
  Object.defineProperty(document, 'hidden', {configurable: true, get: () => window.__vis === 'hidden'}); })()"""
RECORDS = []                                                           # every trip record produced below, for the evidence checks

def trips(page): return json.loads(page.evaluate("localStorage.getItem('kobd_trips') || '[]'"))
def drive(page, road=False):
    """connect, open a trip and make it long enough to be saved (the mock cruises; the distance is set directly so the test stays short)"""
    page.evaluate(FOCUS); page.evaluate("__mock.cruise = 90")
    if road: page.click('nav button[data-p="car"]'); page.click("#btnRoad")
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('trip running')")
    wait(page, "latest.rpm > 300 && latest.speed > 5 && latest.volt != null", 30000); page.evaluate("trip.km = 1")
def last(page): t = trips(page); return t[-1] if t else None
def silence(page): page.evaluate("OBD_LOST_MS = 3000; " + DROP)       # the adapter stops answering; the 2.5 s command timeout fires on every read; threshold shrunk for the test

# ---------- 1. Stop button ----------
with app() as page:
    drive(page); page.click("#btnStop"); wait(page, "!running"); t = last(page); RECORDS.append(("stop", t))
    check(t is not None and t.get("endReason") == "stop", f"1: Stop button -> endReason 'stop' ({t and t.get('endReason')})")
    check(not page.errors, "1: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

# ---------- 2. hidden / closed (amended: pagehide is PROVISIONAL, silence only labels) ----------
HIDE = "window.__vis = 'hidden'; document.dispatchEvent(new Event('visibilitychange'))"
CLOSE_LINK = "reader.read = () => Promise.resolve({done: true})"       # the serial port closes: the app's own 'Connection lost' path
def wait_saved(page, t=40000):
    try: wait(page, "JSON.parse(localStorage.getItem('kobd_trips') || '[]').length > 0", t)
    except Exception: pass
with app() as page:                                                    # the link closes while the page is hidden
    drive(page); page.evaluate(HIDE); page.evaluate(CLOSE_LINK); wait_saved(page); t = last(page); RECORDS.append(("hidden", t))
    check(t is not None and t.get("endReason") == "hidden", f"2: trip ended (link lost) while the page is hidden -> 'hidden' ({t and t.get('endReason')})")
with app() as page:                                                    # same, page visible
    drive(page); page.evaluate(CLOSE_LINK); wait_saved(page); t = last(page)
    check(t is not None and t.get("endReason") == "obd-lost", f"2: the link lost with the page visible -> 'obd-lost' ({t and t.get('endReason')})")
with app() as page:                                                    # pagehide: saved best-effort as 'closed', but NOTHING in memory ends
    drive(page); page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: false}))"); t = last(page); RECORDS.append(("closed", t))
    check(t is not None and t.get("endReason") == "closed" and t.get("provisional") is True, f"2: pagehide -> a provisional record with endReason 'closed' ({t and (t.get('endReason'), t.get('provisional'))})")
    check(page.evaluate("tripOpen") is True and page.evaluate("running") is True, "2: pagehide ends nothing in memory: the trip is still open and the connection still running")
with app() as page:                                                    # BACK-FORWARD CACHE: pageshow with persisted=true takes the provisional end back; the SAME trip continues
    drive(page); n_new = page.inner_text("#log").count("→ new trip")
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true}))"); check(len(trips(page)) == 1 and trips(page)[0].get("provisional") is True, "2b: pagehide saved the provisional record")
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))"); page.wait_for_timeout(300)
    check(trips(page) == [], f"2b: pageshow(persisted) removed the provisional record ({len(trips(page))} left)")
    check(page.evaluate("tripOpen") is True and page.inner_text("#log").count("→ new trip") == n_new, "2b: the same trip continues: still open, no new trip opened")
    page.wait_for_timeout(3000); page.evaluate("trip.km = 1.5"); page.click("#btnStop"); wait(page, "!running"); ts = trips(page)
    check(len(ts) == 1 and ts[0]["endReason"] == "stop" and "provisional" not in ts[0] and ts[0]["km"] >= 1.4, f"2b: one trip in the end, ended by Stop, not provisional ({len(ts)} saved, {ts and ts[0].get('endReason')})")
    check(not page.errors, "2b: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))
with app(motion={"rate": 50}, permissions=PERM) as page:               # the road recording follows the same rule
    page.evaluate(FOCUS); page.click('nav button[data-p="car"]'); page.click("#btnRoad"); page.evaluate("__mock.cruise = 90"); page.click("#btnConnect")
    wait(page, "document.getElementById('status').textContent.includes('trip running')"); wait(page, "RR.rowsThisTrip >= 5", 40000); page.evaluate("trip.km = 1")
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true}))"); page.wait_for_timeout(800)
    meta = page.evaluate("RR.trips().then(t => t[0])"); check(meta.get("endReason") == "closed" and meta.get("provisional") is True, f"2c: the road recording's own record carries the provisional end ({meta.get('endReason')})")
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))"); page.wait_for_timeout(800)
    meta = page.evaluate("RR.trips().then(t => t[0])"); check("endReason" not in meta and "provisional" not in meta, "2c: and it is cleared again when the page comes back")

# ---------- 3. silence only LABELS (amended): the trip stays open, intervals are recorded, the end is labelled by the silence right before it ----------
with app() as page:
    drive(page); silence(page); page.wait_for_timeout(6500)
    check(page.evaluate("tripOpen") is True and trips(page) == [], "3: 6 s of silence ends nothing: the trip is still open and nothing is saved")
    page.click("#btnStop"); wait(page, "!running"); t = last(page); RECORDS.append(("obd-lost", t)); ev = (t or {}).get("endEvidence") or {}
    check(t is not None and t.get("endReason") == "obd-lost", f"3: Stop after the adapter had been silent for more than the threshold -> 'obd-lost' ({t and t.get('endReason')})")
    check(t is not None and t.get("endReason") not in ("ignition-off", "engine-off", "ignition_off"), "3: silence is never classified as ignition-off (no inference)")
    check(isinstance(ev.get("msSinceLastObdReply"), (int, float)) and ev["msSinceLastObdReply"] >= 3000, f"3: evidence shows how long the adapter had been silent ({ev.get('msSinceLastObdReply')} ms)")
    sil = (t or {}).get("obdSilences") or []
    check(len(sil) == 1 and sil[0]["secs"] >= 3 and sil[0].get("open") is True and sil[0]["start"] < sil[0]["end"], f"3: the silence is recorded inside the trip (start, end, secs; still open at the end): {sil}")
with app() as page:                                                    # the same, with the page hidden
    drive(page); page.evaluate(HIDE); silence(page); page.wait_for_timeout(4500); page.evaluate("document.getElementById('btnStop').click()"); wait(page, "!running"); t = last(page)
    check(t is not None and t.get("endReason") == "hidden", f"3: silent for the threshold while the page is hidden -> 'hidden' ({t and t.get('endReason')})")
with app() as page:                                                    # a silence that ENDED before the trip did is recorded but does not label the end
    drive(page); page.evaluate(DROP); page.wait_for_timeout(4500); page.evaluate(UNDROP); wait(page, "silenceOpen === null && tripSilences.length === 1", 20000); page.wait_for_timeout(2500)
    page.click("#btnStop"); wait(page, "!running"); t = last(page); sil = (t or {}).get("obdSilences") or []
    check(t is not None and t["endReason"] == "stop" and len(sil) == 1 and sil[0]["secs"] >= 4 and "open" not in sil[0], f"3: a recovered silence is recorded ({sil}) and the end keeps its real cause ({t and t.get('endReason')})")
with app() as page:                                                    # 'rpm-low-timeout' (the existing engine-off timer): an observation of rpm, no ignition inference
    page.evaluate("__mock.cruise = 90; TRIP_STOP_MS = 3000; TRIP_MERGE_MS = 9000"); page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('trip running')"); wait(page, "latest.volt != null", 30000); page.evaluate("trip.km = 1")
    page.evaluate("__mock.engine = false"); wait(page, "document.getElementById('status').textContent.includes('trip saved')", 40000); t = last(page); ev = (t or {}).get("endEvidence") or {}; RECORDS.append(("rpm-low-timeout", t))
    check(t is not None and t["endReason"] == "rpm-low-timeout", f"3: the existing engine-off timer ends the trip as before, labelled 'rpm-low-timeout' ({t and t.get('endReason')})")
    check(ev.get("lastRpm") is not None and ev["lastRpm"] <= 300 and ev.get("rpmLowWindowS") == 9 and "ignition" not in json.dumps(t).lower(), f"3: evidence = rpm {ev.get('lastRpm')} <= 300 for the {ev.get('rpmLowWindowS')} s window, nothing about the ignition")

# ---------- 4. evidence on every record ----------
for name, t in RECORDS:
    ev = (t or {}).get("endEvidence")
    check(isinstance(ev, dict) and set(ev) - {"rpmLowWindowS"} == EVIDENCE_KEYS, f"4: [{name}] endEvidence has exactly lastRpm, lastSpeedKmh, msSinceLastObdReply, lastVoltage, regenAtEnd, regenSrcAtEnd ({sorted(ev) if isinstance(ev, dict) else ev})")
    if isinstance(ev, dict):
        check(isinstance(ev["regenAtEnd"], bool) and (ev["regenSrcAtEnd"] is None or ev["regenSrcAtEnd"] in ("car-8B", "learned")), f"4: [{name}] regenAtEnd is a bool, regenSrcAtEnd is null or a known source")
        check(all(v is None or isinstance(v, (bool, int, float, str)) for v in ev.values()) and not re.search(r"lat|lon|gps|place|route|pos", " ".join(ev), re.I), f"4: [{name}] endEvidence holds scalars only and no coordinate or place field")
with app() as page:                                                    # a voltage that was never read is null, not 0 and not missing
    drive(page); page.evaluate("latest.volt = undefined; document.getElementById('btnStop').click()"); wait(page, "!running"); t = last(page)
    ev = (t or {}).get("endEvidence") or {}
    check(t is not None and "lastVoltage" in ev and ev["lastVoltage"] is None, f"4: no voltage read -> lastVoltage null ({ev.get('lastVoltage', 'MISSING')})")
    check(isinstance(ev.get("lastRpm"), (int, float)) and ev["lastRpm"] > 300 and isinstance(ev.get("lastSpeedKmh"), (int, float)) and 0 <= ev["msSinceLastObdReply"] < 3000, f"4: last rpm {ev.get('lastRpm')}, speed {ev.get('lastSpeedKmh')}, last reply {ev.get('msSinceLastObdReply')} ms ago")

# ---------- 5. regenSrc per row ----------
with app() as page:
    check(page.evaluate("""() => { const sec = Math.floor(Date.now() / 1000), r = [];
        for (const k of ['regen', 'regenCar', 'regenLearn']) delete readHist[k];
        r.push([regenAt(sec), regenSrcAt(sec)]);                                                    // nothing: no regen, no source
        noteRead('regenLearn', 1); r.push([regenAt(sec), regenSrcAt(sec)]);                         // the learned heuristic only
        noteRead('regenCar', 1); r.push([regenAt(sec), regenSrcAt(sec)]);                           // the car's own 8B status as well: the car wins
        delete readHist.regenLearn; r.push([regenAt(sec), regenSrcAt(sec)]);                        // the car only
        return r; }""") == [[None, None], [1, "learned"], [1, "car-8B"], [1, "car-8B"]], "5: regenSrcAt: none -> null, learned heuristic -> 'learned', car 8B -> 'car-8B' (the car wins a tie); regenAt still 1 / null")
ROWS = "RR.flush(true).then(async () => { const o = []; for (const t of await RR.trips()) o.push(...await RR.rows(t.id)); return o.sort((a, b) => a.t - b.t); })"
def regen_trip(page, mode):
    """drive with road mapping on; mode car: the 8B status says regen; learned: no 8B, the idle heuristic says regen; none: nothing"""
    page.evaluate(FOCUS); page.evaluate("__mock.cruise = 90"); page.click('nav button[data-p="car"]'); page.click("#btnRoad")
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('trip running')"); wait(page, "RR.rowsThisTrip >= 3 && latest.rpm > 300 && latest.volt != null", 40000)
    if mode != "none": page.evaluate("supportedPids.delete('8B')"); page.wait_for_timeout(2500)        # no new 8B read starts; let one already in flight finish before the state is staged
    if mode == "car": page.evaluate("dpf.flag8B = true; dpf.at8B = Date.now()")
    if mode == "learned": page.evaluate("dpf.flag8B = null; dpf.susp = 100")
    if mode != "none": wait(page, "dpf.active", 20000)
    wait(page, "RR.rowsThisTrip >= 12", 40000); page.evaluate("trip.km = 1")
    page.evaluate("window.confirm = () => true")                       # Stop during a regen asks 'Stop the app?': the answer here is yes
    page.click("#btnStop"); wait(page, "!running"); page.wait_for_timeout(600)
    return last(page), page.evaluate(ROWS)
SRC = {}
for mode in ("car", "learned", "none"):
    with app(motion={"rate": 50}, permissions=PERM) as page:
        t, rows = regen_trip(page, mode); SRC[mode] = (t, rows); RECORDS.append((f"regen-{mode}", t))
        reg = [r for r in rows if r.get("regen") == 1]; srcs = {r.get("regenSrc") for r in reg}
        if mode == "car": check(len(reg) >= 3 and srcs == {"car-8B"}, f"5: rows made by the car's 8B status carry regen=1 and regenSrc 'car-8B' ({len(reg)} rows, {srcs})")
        if mode == "learned": check(len(reg) >= 3 and srcs == {"learned"}, f"5: rows made by the learned heuristic carry regen=1 and regenSrc 'learned' ({len(reg)} rows, {srcs})")
        if mode == "none": check(not reg and not any("regenSrc" in r for r in rows) and len(rows) >= 8, f"5: rows with no regen carry neither regen nor regenSrc ({len(rows)} rows)")
        check(all(("regenSrc" in r) == (r.get("regen") == 1) for r in rows), f"5: [{mode}] regenSrc is present on exactly the rows with regen=1")
        check(not page.errors, f"5: [{mode}] no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

# ---------- 6. summary counts ----------
for mode, key, other in (("car", "regenRowsCar", "regenRowsLearned"), ("learned", "regenRowsLearned", "regenRowsCar"), ("none", None, None)):
    t, rows = SRC[mode]; n = {s: sum(1 for r in rows if r.get("regenSrc") == s) for s in ("car-8B", "learned")}
    check(t is not None and "regenRowsCar" in t and "regenRowsLearned" in t, f"6: [{mode}] the trip summary has regenRowsCar and regenRowsLearned ({t and (t.get('regenRowsCar'), t.get('regenRowsLearned'))})")
    if t and key:
        want = n["car-8B" if mode == "car" else "learned"]
        check(t[key] == want and want >= 3 and t[other] == 0, f"6: [{mode}] {key} = {t[key]} equals the rows stored with that source ({want}); {other} = {t[other]}")
        check(t["regenDuring"] is True, f"6: [{mode}] regenDuring is unchanged (true)")
    if t and not key: check(t["regenRowsCar"] == 0 and t["regenRowsLearned"] == 0 and t["regenDuring"] is False, "6: [none] both counts 0 and regenDuring false")
check(SRC["car"][0] and SRC["car"][0]["endEvidence"]["regenAtEnd"] is True and SRC["car"][0]["endEvidence"]["regenSrcAtEnd"] == "car-8B", "4/6: a trip stopped during a car-reported regen says so in its evidence (regenAtEnd true, 'car-8B')")
check(SRC["learned"][0] and SRC["learned"][0]["endEvidence"]["regenSrcAtEnd"] == "learned", "4/6: a trip stopped during a learned regen says 'learned'")
src = (ROOT / "index.html").read_text(encoding="utf-8")
check(re.search(r"//[^\n]*regenDuring[^\n]*(whole|any|either)", src) is not None, "6: the definition of regenDuring is documented in a code comment")

# ---------- 7. old schema-3 backup ----------
OLD_TRIP = {"date": "2026-11-02T08:00:00.000Z", "miles": 4.2, "litres": 0.6, "mpg": 44.1, "km": 6.76, "lPer100": 8.9, "stops": [], "regenDuring": False, "end": 1793606400000, "score": 71, "scoreV": 2}
with app() as page:
    r = page.evaluate("""async (old) => {
        const b = await RoadStore.backup(), {sha256, ...data} = b; data.settings = {kobd_trips: JSON.stringify([old])};      // a backup made before this change: no endReason, no endEvidence, no regen counts
        const text = JSON.stringify(data), h = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))), x => x.toString(16).padStart(2, '0')).join('');
        let res = 'restored'; try { await RoadStore.restore({...data, sha256: h}); } catch (e) { res = e.message; }
        return res; }""", OLD_TRIP)
    check(r == "restored", f"7: a schema-3 backup without the new fields imports ({r})")
    stored = trips(page)
    check(len(stored) == 1 and stored[0] == OLD_TRIP, "7: the old trip record is stored exactly as it was (nothing added or rewritten)")
    page.evaluate("renderLearned()"); page.click('nav button[data-p="style"]'); txt = " ".join(page.inner_text("#trips").split())
    check("4.2" in txt or "6.8" in txt or "6.7" in txt, f"7: the old trip still displays ({txt[:80]})")
    check("unknown" in txt.lower(), f"7: and its end reason shows as 'unknown' ({txt[:120]})")
    check(not page.errors, "7: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

# ---------- 8. export + privacy, fail closed ----------
def run_export(page):
    page.evaluate("window.__confirmCalls = []; window.confirm = m => { window.__confirmCalls.push(m); return true; }; window.__exports = []; window.__exp = null")
    page.evaluate("RR.exportTrips(null, 'x').then(v => { window.__exp = v; }, e => { window.__exp = 'error: ' + e.message; })"); wait(page, "window.__exp !== null", 30000)
    return page.evaluate("({ret: window.__exp, files: window.__exports.map(f => ({name: f.name, text: f.text}))})")
with app(motion={"rate": 50}, permissions=PERM) as page:
    t, rows = regen_trip(page, "car")
    r = run_export(page); js = [f for f in r["files"] if f["name"].endswith(".json")]; cs = [f for f in r["files"] if f["name"].endswith(".csv")]
    check(r["ret"] is True and len(js) == 1 and len(cs) == 1, f"8: the export still produces its CSV and JSON ({r['ret']})")
    if js:
        j = json.loads(js[0]["text"]); tt = j["trips"][0]
        check(tt.get("endReason") == "stop" and set(tt.get("endEvidence", {})) == EVIDENCE_KEYS, f"8: the JSON trip carries endReason and endEvidence ({tt.get('endReason')})")
        check(tt.get("regenRowsCar", 0) >= 3 and tt.get("regenRowsLearned") == 0, f"8: and the regen counts ({tt.get('regenRowsCar')}, {tt.get('regenRowsLearned')})")
        check(any(x.get("regenSrc") == "car-8B" for x in tt["rows"]) and "regenSrc" in j.get("units", {}), "8: rows carry regenSrc in the JSON and the units block documents it")
        check(not re.search(r"lat|lon|gps|place|route", " ".join(tt["endEvidence"]), re.I), "8: nothing in endEvidence names a coordinate or place")
    if cs: check(cs[0]["text"].split("\n")[0].split(",") == ["trip", "t", "lat", "lon", "acc", "speed", "rpm", "n", "vRms", "vPp", "jerkMax", "rollRms", "pitchRms", "yawRms", "gx", "gy", "gz", "touched", "motion", "reason"], "8: the CSV columns are unchanged")
    page.evaluate("RoadDashboard.refreshZones = async () => { throw new Error('forced'); }; RoadPrivacy.info = () => ({enabled: true, zones: []})")
    r2 = run_export(page); check(not r2["files"] and r2["ret"] is False, f"8: fail closed still holds: a failure checking the private places produces NO file ({len(r2['files'])} files, ret {r2['ret']})")
    check(not page.errors, "8: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

print("RESULT", "ALL OK" if not FAILS else f"{len(FAILS)} FAILED"); sys.exit(1 if FAILS else 0)
