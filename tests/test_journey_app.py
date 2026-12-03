"""v6.7.5b: journeys in the real app. Phone-only start, adapter joining late, adapter stop/reconnect keeps ONE journey, reload recovery, no duplicates,
journal settled, backup carries the journal. Evidence class: SYNTHETIC (mock GPS + fake serial in headless Chromium)."""
import json
from common import app, check

def wait(page, expr, t=30000): page.wait_for_function(expr, timeout=t)
def trips(page): return json.loads(page.evaluate("localStorage.getItem('kobd_trips') || '[]'"))
def connect(page):
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('Connected')", 40000)

with app(sim={"granted": False}, gps={"permission": "granted", "speed": 0}) as page:
    page.evaluate("JR.cfg.flushMs = 2000; JR.cfg.minS = 5")
    wait(page, "G.active && G.fixes >= 1", 15000)
    check(page.evaluate("__mock.gps.prompts") == 0, "no location prompt: only a permission already granted is used")
    check(page.evaluate("JR.active") is False, "parked: no journey")
    # 1. drive with NO adapter
    page.evaluate("__mock.gps.speed = 15")
    wait(page, "JR.active", 20000)
    jid = page.evaluate("JR.jid")
    check(page.evaluate("JR.live().phoneOnly") is True, f"journey {jid} started from the phone alone, no adapter")
    wait(page, "JR.live().distKm > 0.1", 20000)
    check("phone only" in page.inner_text("#jrInfo"), "status line says phone only: " + page.inner_text("#jrInfo"))
    check(len(trips(page)) == 0, "nothing is written to the history while the journey is still open")
    wait(page, "JR.seq >= 2", 20000)
    # 2. reload mid journey: the SAME journey comes back
    d_before = page.evaluate("JR.live().distKm")
    page.reload(); page.wait_for_timeout(300)
    wait(page, "JR.active", 15000)
    check(page.evaluate("JR.jid") == jid, "after a reload the same journey id resumes")
    check(page.evaluate("JR.live().distKm") >= d_before - 0.12, "the reload lost at most seconds of recording")
    page.evaluate("JR.cfg.flushMs = 2000; JR.cfg.minS = 5; __mock.gps.speed = 15")        # the mock is rebuilt by a reload
    # 3. the adapter joins late
    connect(page)
    wait(page, "JR.live().adapter.length === 1 && JR.live().obdSeconds >= 3", 30000)
    check(page.evaluate("JR.jid") == jid, "adapter connecting mid-journey keeps the journey id")
    check(page.evaluate("JR.live().firstObdAt") > page.evaluate("JR.live().start") + 1000, "OBD data starts when the adapter did, not at the journey start")
    # 4. manual stop does not end the journey; reconnecting continues it
    page.evaluate("stop('Stopped')")
    wait(page, "!running", 20000)
    check(page.evaluate("JR.active") and page.evaluate("JR.jid") == jid, "stopping the adapter does not end the journey")
    check(page.evaluate("tripOpen") is True, "the trip stays open")
    d1 = page.evaluate("JR.live().distKm"); wait(page, f"JR.live().distKm > {d1} + 0.02", 20000)
    check(True, "the phone keeps measuring distance with the adapter off")
    print("DIAG before reconnect", page.evaluate("({r:running,c:connecting,st:document.getElementById('status').textContent,cs:Conn.state,pr:Conn.prefs,w:waitingEcu})"))
    try: connect(page)
    except Exception:
        print("DIAG fail", page.evaluate("({r:running,c:connecting,st:document.getElementById('status').textContent,cs:Conn.state,ad:JR.live().adapter,t:tripOpen})"), page.evaluate("document.getElementById('log').textContent").splitlines()[-8:]); raise
    wait(page, "JR.live().adapter.length >= 2", 30000)
    check(page.evaluate("JR.jid") == jid, "reconnecting continues the same journey")
    # 5. explicit completion: exactly one history entry, journal settled, no duplicate on reload
    page.evaluate("__mock.gps.speed = 0")
    page.evaluate("JR.end('user')"); page.wait_for_timeout(1500)
    print("DIAG end", page.evaluate("({t:tripOpen,a:JR.active,trips:localStorage.getItem('kobd_trips'),last:jrLast,km:tripKm()})"), page.errors)
    wait(page, "JSON.parse(localStorage.getItem('kobd_trips')||'[]').length === 1", 15000)
    t = trips(page); e = t[0]
    check(e.get("jid") == jid and e["jr"]["sessions"] == 2 and e["jr"]["obdS"] >= 3, f"one history entry with the journey id and coverage: {e['jr']}")
    check(abs(e["jKm"] - e["jr"]["distKm"]) < 1e-6 and e["jr"]["gpsKm"] > 0, "whole-journey distance is carried separately from the fuel-compatible figures")
    check(e["jr"]["fuelKm"] <= e["jKm"] + 1e-6, "fuel-covered distance never exceeds the journey distance")
    page.wait_for_timeout(1000)
    check(page.evaluate("JStore.doneJourneys().then(d=>d.length)") == 0, "the journal is settled once the history has it")
    page.reload(); page.wait_for_timeout(1500)
    check(len(trips(page)) == 1, "reloading never duplicates the journey")
    # 6. backup carries the journal (additive key) and keeps schema 3
    b = page.evaluate("RoadStore.backup()")
    check(b["schema"] == 3 and "journal" in b and "stores" in b, "backup keeps schema 3 and gains the optional journal key")
    check(not page.errors, "no JS errors: " + str(page.errors[:2]))

# ---- resilience: silent ECU, stale readings, interrupted persistence, storage exhaustion, backup round trip (SYNTHETIC) ----
with app(sim={"granted": False}, gps={"permission": "granted", "speed": 15}) as page:
    page.evaluate("JR.cfg.flushMs = 2000; JR.cfg.minS = 5")
    wait(page, "JR.active", 20000); jid = page.evaluate("JR.jid")
    connect(page); wait(page, "JR.live().obdSeconds >= 4", 30000)
    o1 = page.evaluate("JR.live().obdSeconds")
    page.evaluate("__sim.op({op:'ecu', mode:'dead'})")
    wait(page, "Conn.ecuState() === 'silent'", 60000)
    check(page.evaluate("JR.jid") == jid and page.evaluate("JR.active"), "silent ECU: the journey carries on (adapter up, car not answering)")
    page.wait_for_timeout(6000)
    o2 = page.evaluate("JR.live().obdSeconds")
    check(o2 <= o1 + 12, f"silent ECU: OBD coverage stops growing instead of being filled in ({o1} -> {o2} s)")
    d1 = page.evaluate("JR.live().distKm"); wait(page, f"JR.live().distKm > {d1} + 0.02", 20000)
    check(True, "silent ECU: the phone keeps measuring distance")
    check("car not answering" in page.inner_text("#jrInfo"), "silent ECU: plain-English status: " + page.inner_text("#jrInfo"))

    page.evaluate("__sim.op({op:'ecu', mode:'ok'})")
    wait(page, "Conn.ecuState() === 'responding'", 60000)
    wait(page, f"JR.live().obdSeconds > {o2} + 3", 30000)
    check(True, "ECU back: OBD coverage resumes in the same journey")
    # interrupted persistence: commits fail, data is held, the live journey is unaffected, then it recovers
    page.evaluate("void (window.__realCommit = JStore.commit, JStore.commit = () => Promise.reject(new Error('transaction aborted')))")
    wait(page, "JR.health.persist === 'retrying'", 20000)
    held = page.evaluate("JR.pendingCount"); check(held > 0, f"interrupted persistence: {held} buckets held in memory, journey still recording")
    check("saving is struggling" in page.inner_text("#jrInfo"), "interrupted persistence: the person is told (plain English)")
    page.evaluate("void (JStore.commit = window.__realCommit)")
    wait(page, "JR.health.persist === 'ok' && JR.pendingCount <= 3", 30000)
    check(True, "interrupted persistence: held data is written once storage works again")
    # storage exhaustion
    page.evaluate("void (JStore.commit = () => { const e = new Error('full'); e.name = 'QuotaExceededError'; return Promise.reject(e); })")
    wait(page, "JR.health.persist === 'full'", 20000)
    check(page.evaluate("JR.active"), "storage exhaustion: recording continues in memory, never silently stopped")
    page.evaluate("void (JStore.commit = window.__realCommit)")
    wait(page, "JR.health.persist === 'ok'", 30000)
    check(True, "storage exhaustion: recovers when space returns")
    # backup round trip: an open journey in the backup is restorable
    b = page.evaluate("JR.flush(true).then(()=>RoadStore.backup())")
    check(any(m["jid"] == jid and m["status"] == "open" for m in b["journal"]["meta"]), "the complete backup carries the open journey")
    page.evaluate("JR.end('user')"); page.wait_for_timeout(1500)
    n_hist = len(trips(page)); check(n_hist == 1, f"completion: exactly one history entry ({n_hist})")
    page.evaluate("b => RoadStore.restore(b)", b); page.wait_for_timeout(1500)
    page.reload(); page.wait_for_timeout(2500)
    ids = [t.get("jid") for t in trips(page)]
    check(len(ids) == len(set(ids)), "restoring a backup taken mid-journey never produces a duplicate journey: " + str(len(ids)) + " entr(ies)")
    check(not page.errors, "no JS errors: " + str(page.errors[:2]))

# ---- phone recording OFF: the classic behaviour is intact (journeys only while the adapter is connected; Stop ends the trip) ----
with app(sim={"granted": False}, gps={"permission": "granted", "speed": 15}) as page:
    page.context.add_init_script("localStorage.setItem('kobd_phoneRec', 'false')"); page.reload(); page.wait_for_timeout(500)
    page.evaluate("JR.cfg.minS = 5; JR.cfg.flushMs = 2000"); page.evaluate("__mock.gps.speed = 15")
    check(page.evaluate("jrPhoneOn") is False and not page.evaluate("$('phoneRec').checked"), "phone recording off: the setting is off and shown off")
    page.wait_for_timeout(8000)
    check(page.evaluate("JR.active") is False, "phone recording off: GPS movement starts no journey")
    connect(page); wait(page, "JR.active && tripOpen", 40000)
    check(page.evaluate("JR.live().phoneOnly") is False, "phone recording off: an engine start with the adapter still records the journey")
    wait(page, "JR.live().obdSeconds >= 8", 40000)
    page.evaluate("stop('Stopped')"); wait(page, "!running", 20000)
    check(page.evaluate("JR.active") is False and page.evaluate("tripOpen") is False, "phone recording off: Stop ends the trip exactly as before")
    wait(page, "JSON.parse(localStorage.getItem('kobd_trips')||'[]').length === 1", 15000)
    e = trips(page)[0]; check(e.get("jid") and e["jr"]["gpsKm"] == 0 and e["jr"]["obdKm"] > 0, f"phone recording off: one entry, OBD only, no GPS in it: {e['jr']['gpsKm']} / {e['jr']['obdKm']} km")
    check(not page.errors, "no JS errors: " + str(page.errors[:2]))

# ---- adapter loss in every way never ends a hybrid journey; explicit completion is reliable (button, full storage, reload) ----
with app(sim={"granted": False}, gps={"permission": "granted", "speed": 15}) as page:
    page.evaluate("JR.cfg.flushMs = 2000; JR.cfg.minS = 5")
    wait(page, "JR.active", 20000); jid = page.evaluate("JR.jid"); connect(page); wait(page, "JR.live().obdSeconds >= 3", 30000)
    for how in ("error", "close"):
        page.evaluate("o => __sim.op(o)", {"op": "adapter", "up": False, "how": how})
        wait(page, "!running", 60000)
        check(page.evaluate("JR.active") and page.evaluate("JR.jid") == jid and page.evaluate("tripOpen"), f"adapter lost ({how}): the journey is still recording, same id")
        check(len(trips(page)) == 0, f"adapter lost ({how}): nothing was saved to the history early")
        page.evaluate("o => __sim.op(o)", {"op": "adapter", "up": True})
        wait(page, "running", 90000)
        check(page.evaluate("JR.jid") == jid, f"adapter back after {how}: still the same journey")
    page.evaluate("o => __sim.op(o)", {"op": "adapter", "up": False, "how": "hang"})            # a link that stays open but says nothing
    wait(page, "Conn.ecuState() === 'silent'", 90000)
    check(page.evaluate("JR.active") and page.evaluate("JR.jid") == jid and len(trips(page)) == 0, "link hangs silently: the journey is still recording, same id, nothing saved early")
    check(page.evaluate("JR.live().adapter.length") >= 3, f"every connection is a session of the one journey ({page.evaluate('JR.live().adapter.length')} sessions)")
    # completion by the button, with the journal refusing writes
    page.evaluate("void (window.__rc = JStore.commit, JStore.commit = () => { const e = new Error('full'); e.name = 'QuotaExceededError'; return Promise.reject(e); })")
    page.evaluate("__mock.gps.speed = 0"); page.evaluate("document.getElementById('jrEnd').click()"); wait(page, "JSON.parse(localStorage.getItem('kobd_trips')||'[]').length === 1", 15000)
    check(page.evaluate("JR.active") is False and trips(page)[0]["jid"] == jid, "End journey button works even when the journal is full: the history has it once")
    page.evaluate("void (JStore.commit = window.__rc); localStorage.setItem('kobd_autoconn', JSON.stringify({enabled: false, manualOff: true, granted: true}))"); page.reload(); page.evaluate("__mock.gps.speed = 0"); page.wait_for_timeout(2500)      # the mock car restarts at 15 m/s on every load: park it so no NEW journey begins
    check(len(trips(page)) == 1 and sum(1 for t in trips(page) if t.get("jid") == jid) == 1, "reload afterwards: still exactly one entry (no duplicate from the stale journal)")
    check(page.evaluate("JStore.doneJourneys().then(d => d.length)") == 0 and page.evaluate("JStore.openJourneys().then(d => d.length)") == 0, "and the journal is clean")
    check(not page.errors, "no JS errors: " + str(page.errors[:2]))

# ---- measured abrupt-kill loss in the real page, for EVERY quantity, moving and stationary: commits freeze at an instant, the page reloads with no new data allowed in,
# and the resumed journey is compared with the truth taken at that instant ----
def kill_run(label, moving, trials=3):
    rows = []
    with app(sim={"granted": False}, gps={"permission": "granted", "speed": 15 if moving else 0}) as page:
        page.evaluate("JR.cfg.minS = 5")
        for k in range(trials):
            if moving: wait(page, "JR.active", 20000)
            if not running_state(page): connect(page)
            page.evaluate("o => __sim.op(o)", {"op": "cruise", "kmh": 60 if moving else 0}); wait(page, "JR.active && JR.live().obdSeconds >= 4", 40000)
            page.wait_for_timeout(2300 + k * 1700)
            r = page.evaluate("""(() => { localStorage.setItem('kobd_phoneRec', 'false'); localStorage.setItem('kobd_autoconn', JSON.stringify({enabled: false, manualOff: true, granted: true}));
                JStore.commit = () => new Promise(() => {}); const s = JR.live(); return {end: s.end, m: s.distKm * 1000, mL: s.fuel.measuredLitres * 1000, obd: s.obdSeconds, gps: s.gpsSeconds, eng: s.engineSeconds, jid: s.jid}; })()""")
            page.reload(); page.wait_for_timeout(1500); wait(page, "JR.active", 15000)
            s2 = page.evaluate("(() => { const s = JR.live(); return {end: s.end, m: s.distKm * 1000, mL: s.fuel.measuredLitres * 1000, obd: s.obdSeconds, gps: s.gpsSeconds, eng: s.engineSeconds, jid: s.jid}; })()")
            assert s2["jid"] == r["jid"], "same journey"
            rows.append({"s": (r["end"] - s2["end"]) / 1000, "m": r["m"] - s2["m"], "mL": r["mL"] - s2["mL"], "obd": r["obd"] - s2["obd"], "gps": r["gps"] - s2["gps"], "eng": r["eng"] - s2["eng"]})
            page.evaluate("JR.end('user')"); page.wait_for_timeout(500)
            page.evaluate("localStorage.setItem('kobd_phoneRec', 'true'); localStorage.setItem('kobd_autoconn', JSON.stringify({enabled: true, manualOff: false, granted: true}))"); page.reload(); page.wait_for_timeout(800)
    worst = {k: max(r[k] for r in rows) for k in rows[0]}
    print(f"MEASURED browser abrupt-kill loss, {label}, {trials} trials: worst {worst['s']:.1f} s elapsed, {worst['m']:.0f} m, {worst['mL']:.1f} mL fuel, {worst['obd']:.0f} OBD s, {worst['gps']:.0f} GPS s, {worst['eng']:.0f} engine s")
    check(all(r["s"] >= -0.01 for r in rows) and worst["s"] <= 5 + 3, f"{label}: elapsed recording lost <= flush interval + a tick (worst {worst['s']:.1f} s)")
    check(worst["m"] <= (60 / 3.6 if moving else 1) * 8 + 5 and worst["mL"] <= 8 / 3.6 * 8 + 5, f"{label}: distance ({worst['m']:.0f} m) and fuel ({worst['mL']:.1f} mL) lost are bounded by the same window")
    check(worst["obd"] <= 8 and worst["gps"] <= 8 and worst["eng"] <= 8, f"{label}: measurement samples lost are bounded (OBD {worst['obd']:.0f}, GPS {worst['gps']:.0f}, engine {worst['eng']:.0f} s)")
def running_state(page): return page.evaluate("running")
kill_run("moving, adapter connected", True)
kill_run("stationary, engine running, adapter connected", False)

# ---- the End journey control as a person uses it: navigate to its screen, find it, size it, press it with a real pointer ----
with app(sim={"granted": False}, gps={"permission": "granted", "speed": 15}, viewport=(412, 915)) as page:
    page.evaluate("JR.cfg.minS = 5; JR.cfg.flushMs = 2000"); wait(page, "JR.active", 20000); page.wait_for_timeout(5000)
    check(not page.is_visible("#jrEnd"), "the control is not visible on the Drive screen (it lives on the Log screen)")
    page.click('nav button[data-p="log"]'); page.wait_for_timeout(400)
    check(page.is_visible("#jrEnd"), "on the Log screen the End journey control is visible while a journey is recording")
    box = page.locator("#jrEnd").bounding_box(); check(box and box["height"] >= 44 and box["width"] >= 44, f"touch target is at least 44 px: {box['width']:.0f} x {box['height']:.0f}")
    check("Recording a journey" in page.inner_text("#jrInfo"), "the status line next to it says what is being recorded: " + page.inner_text("#jrInfo"))
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    top = page.evaluate("(([x, y]) => document.elementFromPoint(x, y).id)", [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2]); check(top == "jrEnd", f"nothing covers the control at its centre (element there: {top})")
    page.evaluate("__mock.gps.speed = 0")
    page.click("#jrEnd")                                                  # a real pointer press with Playwright's own visibility, stability and hit-target checks
    wait(page, "JSON.parse(localStorage.getItem('kobd_trips')||'[]').length === 1", 15000)
    check(page.evaluate("JR.active") is False and not page.is_visible("#jrEnd"), "pressing it ends the journey, saves it once, and the control goes away")
    check("Waiting for a journey" in page.inner_text("#jrInfo"), "the status line returns to waiting: " + page.inner_text("#jrInfo"))
    check(not page.errors, "no JS errors: " + str(page.errors[:2]))

# ---- backup and restore: existing records, settings, receipts and calibration survive, with or without the journal ----
with app(sim={"granted": False}, gps={"permission": "granted", "speed": 15}) as page:
    page.evaluate("JR.cfg.flushMs = 2000; JR.cfg.minS = 5")
    page.evaluate("""(async () => { store.set('cal', 1.043); store.set('calBase', 1.043); store.set('price', 1.459); store.set('tank', 58);
        store.set('fuelLog', [{id: 'f1', t: '2026-11-01T10:00:00.000Z', litres: 40.2, price: 1.459, full: true, confirmed: true}]);
        store.set('trips', [{date: '2026-11-02T08:00:00Z', miles: 12, litres: 1.2, mpg: 45, km: 19.3}]); await RR.put(4242, Date.now() - 9e6, [{t: Date.now() - 9e6, lat: 54.001, lon: -2.001, acc: 5, speed: 40, n: 50, vRms: .5}]); })()""")
    wait(page, "JR.active && JR.seq >= 1", 30000)
    SNAP = "(() => { const o = {}; for (const k of Object.keys(localStorage)) if (k.startsWith('kobd_') && !/^kobd_(tab|splashDay|restorePending)$/.test(k)) o[k] = localStorage.getItem(k); return o; })()"
    STORES = ["trips", "chunks", "noise", "archive", "archivedChunks", "archivedNoise", "sources", "profiles", "outlines", "segments", "reports", "register", "media"]
    DUMP = "(async () => { const o = {}; for (const n of %s) o[n] = JSON.stringify(await RoadStore.all(n)); return o; })()" % json.dumps(STORES)
    EXPECTED_META = {"kobd_tab": "last selected screen", "kobd_splashDay": "splash shown today", "kobd_restorePending": "restore bookkeeping, removed when finished"}      # UI / bookkeeping, not customer records
    before = page.evaluate(SNAP); idb_before = page.evaluate(DUMP); roads_before = page.evaluate("RR.trips().then(t => t.map(x => x.id).sort())")
    b = page.evaluate("RoadStore.backup()"); check("journal" in b and b["schema"] == 3, "the complete backup includes the journal and keeps schema 3")
    page.evaluate("store.set('cal', 9.999); store.set('calBase', 9.999); store.set('fuelLog', []); store.set('price', 3.5)"); page.evaluate("JR.end('user')"); page.wait_for_timeout(800)
    page.evaluate("RR.put(777, Date.now(), [{t: Date.now(), lat: 54.0, lon: -2.0, acc: 5, speed: 10, n: 50, vRms: .4}])"); page.wait_for_timeout(300)
    page.evaluate("b => RoadStore.restore(b)", b); page.wait_for_timeout(1500); page.reload(); page.wait_for_timeout(2500)
    after = page.evaluate(SNAP); idb_after = page.evaluate(DUMP)
    lost = [k for k in before if k not in after and k not in EXPECTED_META]
    altered = [k for k in before if k in after and before[k] != after[k] and k not in EXPECTED_META]
    added = [k for k in after if k not in before and k not in EXPECTED_META]
    check(not lost and not altered, f"restore: NO customer setting, receipt, calibration or history was lost or altered ({len(before)} keys compared; expected metadata ignored: {sorted(EXPECTED_META)}); lost={lost} altered={altered}")
    # keys the app itself (re)creates at start with DEFAULT content when the backup did not contain them: bookkeeping, not customer records
    DEFAULT_ONLY = {"kobd_outlineSeeded": lambda v: v == "true", "kobd_fillStarted": lambda v: v in ("false", "true"),
                    "kobd_bands": lambda v: all(b == {"km": 0, "L": 0} for b in json.loads(v)), "kobd_sinceFill": lambda v: json.loads(v).get("km") == 0 and json.loads(v).get("L") == 0}
    unexpected = [k for k in added if k not in DEFAULT_ONLY or not DEFAULT_ONLY[k](after[k])]
    check(not unexpected, f"restore: every new key is app bookkeeping holding default content ({sorted(set(added) - set(unexpected))}); anything else is a release blocker: {unexpected}")
    # 'outlines' is a DERIVED index (one outline per history journey, rebuilt by the app's one-time seeding); it may gain entries for history journeys but must never lose or change one
    def derived_ok(n):
        b, a2 = json.loads(idb_before[n]), json.loads(idb_after[n]); ntrips = len(json.loads(after["kobd_trips"]))
        return all(x in a2 for x in b) and len(a2) - len(b) <= ntrips
    idb_bad = {n: (len(json.loads(idb_before[n])), len(json.loads(idb_after[n]))) for n in STORES if idb_before[n] != idb_after[n] and not (n == "outlines" and derived_ok(n))}
    check(not idb_bad, f"restore: every road store is record-for-record identical to the backup ({len(STORES)} stores); differences: {idb_bad}")
    check(roads_before == page.evaluate("RR.trips().then(t => t.map(x => x.id).sort())") and 777 not in page.evaluate("RR.trips().then(t => t.map(x => x.id))"), "restore: road recordings are the backed-up set (the later one is correctly replaced)")
    check(json.loads(after["kobd_trips"])[0]["miles"] == 12 and json.loads(after["kobd_fuelLog"])[0]["litres"] == 40.2 and after["kobd_cal"] == before["kobd_cal"], "restore: journey history, the fuel receipt and the calibration are the originals")
    # a backup made by the previous build has no journal key: restoring it works, keeps everything else, leaves no stale journal
    old = page.evaluate("""async (b) => { const {sha256, journal, ...d} = b; const h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(d)));
        return {...d, sha256: Array.from(new Uint8Array(h), x => x.toString(16).padStart(2, '0')).join('')}; }""", b)
    check("journal" not in old, "constructed a backup in the previous build's shape (no journal key)")
    page.evaluate("store.set('cal', 7.777)"); page.evaluate("b => RoadStore.restore(b)", old); page.wait_for_timeout(1500); page.reload(); page.wait_for_timeout(2500)
    check(page.evaluate("localStorage.getItem('kobd_cal')") == before["kobd_cal"] and page.evaluate("RR.trips().then(t => t.map(x => x.id).sort())") == roads_before, "a previous-build backup restores completely")
    check(page.evaluate("JStore.openJourneys().then(d => d.length)") == 0, "and leaves no stale journey behind")
    check(not page.errors, "no JS errors: " + str(page.errors[:2]))
