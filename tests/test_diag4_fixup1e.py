"""v6.7.5-diag.4 fix-up 1e: no retry queue (failed rows are dropped and counted), a startup cleanup that cannot stop the start, and road exports limited to the
documented fields (I3). Synthetic only: mock adapter, mock motion, the fictional test anchor."""
import json, os, sys
os.environ.setdefault('KEEP_GOING', '1')
from common import app, check, FAILS, LAT0, LON0

PERM = ["accelerometer", "gyroscope"]
wait = lambda page, e, t=60000: page.wait_for_function(e, timeout=t)
def trips(page): return json.loads(page.evaluate("localStorage.getItem('kobd_trips') || '[]'"))
def start(page, rows):
    page.evaluate("__mock.cruise = 90; window.confirm = () => true")
    if not page.evaluate("RR.on"): page.click('nav button[data-p="car"]'); page.click("#btnRoad")
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('trip running')")
    wait(page, "latest.rpm > 300 && latest.speed > 5 && latest.volt != null", 30000); page.evaluate("trip.km = 1")
    wait(page, f"RR.rowsThisTrip >= {rows}", 40000)
def stop(page): page.evaluate("document.getElementById('btnStop').click()"); wait(page, "!running"); page.wait_for_timeout(800)
def no_errors(page, tag): check(not page.errors, f"{tag}: no JS errors or unhandled rejections" + ("" if not page.errors else ": " + "; ".join(page.errors)))
FAIL = """(() => { const put = IDBObjectStore.prototype.put; window.__failId = null; window.__aborts = 0;
  IDBObjectStore.prototype.put = function(v, ...a){ const r = put.call(this, v, ...a);
    if (this.name === 'trips' && v.id === window.__failId){ window.__aborts++; this.transaction.abort(); } return r; }; })()"""
IDS = "(async () => ({recent: (await RoadStore.all('trips')).map(t => t.id), old: (await RoadStore.all('archive')).map(t => t.id), chunks: (await RoadStore.all('chunks')).map(c => c.tripId), oldChunks: (await RoadStore.all('archivedChunks')).map(c => c.tripId)}))()"
DROPLOG = "store.get('motionLog', []).filter(x => x.m.includes('could not be saved')).reduce((n, x) => n + (x.n || 1), 0)"

EXPORT0 = "(async () => { window.confirm = () => true; window.__exports = []; const ok = await RR.exportTrips(null, 'x'); return {ok, files: window.__exports.map(f => f.text)}; })()"
LEFT = "document.getElementById('log').textContent.split('\\n').filter(l => l.includes('left out'))"
# ---------- failed rows are dropped, counted, logged once, never retried ----------
with app(motion={"rate": 50}, permissions=PERM) as page:
    page.evaluate(FAIL); start(page, 6); page.evaluate("RR.flush(true).catch(() => {})"); page.wait_for_timeout(300); page.evaluate("__failId = RR.curId()"); id1 = page.evaluate("__failId")
    kept = len(page.evaluate(f"RR.rows({id1})"))
    wait(page, "RR.rowsThisTrip >= 9", 40000); page.evaluate("RR.flush(true).catch(() => {})"); page.wait_for_timeout(300)
    wait(page, "RR.rowsThisTrip >= 13", 40000); page.evaluate("RR.flush(true).catch(() => {})"); page.wait_for_timeout(300)
    made = page.evaluate("RR.rowsThisTrip"); stop(page); aborts = page.evaluate("__aborts"); page.wait_for_timeout(7000)
    t = trips(page)[0]; d = t.get("droppedRows") or {}; now = len(page.evaluate(f"RR.rows({id1})"))
    check(now == kept and page.evaluate("__aborts") == aborts, f"drop: nothing is retried once storage works again ({kept} rows -> {now})")
    check(d.get("count", 0) >= made - kept and str(d.get("at", "")).endswith("Z"), f"drop: the summary counts the dropped rows with the failure time ({d}; {made - kept}+ expected)")
    out = page.evaluate("RoadStore.all('outlines')"); check(out[0].get("droppedRows") == d, "drop: the outline says the same")
    rec = page.evaluate("RR.trips().then(l => l.find(x => x.id === __failId))")      # the stored record (its last write failed)
    check(not rec.get("droppedRows") or rec["droppedRows"].get("count", 0) < d.get("count", 0), f"export: precondition: the stored record does not carry the final count ({rec.get('droppedRows')} vs {d})")
    ex = page.evaluate(EXPORT0); jx = json.loads(ex["files"][1]); tx = [x for x in jx["trips"] if x["id"] == id1]
    check(ex["ok"] is True and tx and tx[0].get("droppedRows") == d, f"export: a trip whose last write failed still carries droppedRows from its summary ({tx[0].get('droppedRows') if tx else None} vs {d})")
    check(page.evaluate(DROPLOG) == 1, f"drop: logged once for the trip, not per failed write ({page.evaluate(DROPLOG)}, {aborts} failed writes)")
    start(page, 4); page.wait_for_timeout(6500); id2 = page.evaluate("RR.curId()")     # the failure is still in place
    check(id2 != id1 and len(page.evaluate(f"RR.rows({id2})")) == 0, f"touch: no timer writes the next drive's newest rows ({len(page.evaluate(f'RR.rows({id2})'))} already stored)")
    page.keyboard.press("Shift"); page.wait_for_timeout(1500); stop(page); h = trips(page)
    check(any(r["touched"] for r in page.evaluate(f"RR.rows({id2})")), "touch: a tap in the next drive is still flagged")
    page.evaluate("__failId = null"); page.wait_for_timeout(6000)
    check("droppedRows" not in h[1] and len(page.evaluate(f"RR.rows({id1})")) == kept, "nothing carries over: the next trip has no droppedRows and the first recording did not grow")
    no_errors(page, "drop")

# ---------- a deleted recording stays deleted ----------
with app(motion={"rate": 50}, permissions=PERM) as page:
    page.evaluate(FAIL); start(page, 6); page.evaluate("RR.flush(true).catch(() => {})"); page.wait_for_timeout(300); page.evaluate("__failId = RR.curId()"); id1 = page.evaluate("__failId")
    wait(page, "RR.rowsThisTrip >= 10", 40000); stop(page)
    page.evaluate(f"RR.del({id1})"); page.evaluate("__failId = null"); page.wait_for_timeout(12000); s = page.evaluate(IDS)
    check(not any(id1 in v for v in s.values()), f"delete: no deleted row reappears ({s})")
    no_errors(page, "delete")

# ---------- archiving ----------
with app(motion={"rate": 50}, permissions=PERM) as page:
    start(page, 5); stop(page); id1 = trips(page)[0]["rr"]; n = len(page.evaluate(f"RR.rows({id1})"))
    page.evaluate("RR.CAP = 1"); start(page, 5); stop(page); id2 = trips(page)[1]["rr"]; s = page.evaluate(IDS)
    check(id1 in s["old"] and id1 not in s["recent"] and id1 not in s["chunks"] and len(page.evaluate(f"RoadStore.readRows({id1})")) == n, f"archive: the older recording moved whole ({n} rows)")
    check(not (set(s["old"]) & set(s["recent"])), f"archive: no recording is in both places ({s['recent']}, {s['old']})")
    no_errors(page, "archive")

# ---------- startup cleanup survives a storage that throws ----------
with app() as page:
    page.add_init_script("""for (const m of ['getItem', 'removeItem']){ const f = Storage.prototype[m]; Storage.prototype[m] = function(k){ if (k === 'kobd_tripPending') throw new Error('synthetic storage failure'); return f.call(this, k); }; }""")
    page.reload(); wait(page, "typeof RR !== 'undefined'"); page.wait_for_timeout(2000)
    check("synthetic storage failure" in page.inner_text("#log"), "startup: the storage error is logged")
    no_errors(page, "startup")

# ---------- I3: only documented, well-typed fields leave the device; private places still apply ----------
EXPORT = "(async () => { window.confirm = () => true; window.__exports = []; const ok = await RR.exportTrips(null, 'x'); return {ok, files: window.__exports.map(f => f.text)}; })()"
with app(motion={"rate": 50}, permissions=PERM, gps=True) as page:
    start(page, 6); stop(page); r = page.evaluate(EXPORT); j = json.loads(r["files"][1]); id1 = trips(page)[0]["rr"]
    stored = page.evaluate(f"RR.rows({id1})"); meta = page.evaluate("RR.trips().then(l => l[0])")
    check(j["trips"][0] == {**meta, "rows": stored}, "I3: a live recording is exported exactly as stored (nothing documented is lost)")
    check(page.evaluate(LEFT) == [], f"I3: a normal export logs no left-out line ({page.evaluate(LEFT)})")
with app() as page:
    r = page.evaluate("""async ([lat, lon]) => { const b = await RoadStore.backup(), {sha256, ...data} = b, t = Math.floor(Date.now() / 1000) * 1000 - 60000, M = 'SYNTHETIC-MARKER';
        data.stores.trips = [{id: t, start: t, end: t + 3000, n: 4, bytes: 1000, rr: 1, extra: M, endReason: M, regenRowsCar: M, droppedRows: {count: 2, at: M, extra: M},
          endEvidence: {lastRpm: 800, lastSpeedKmh: M, extra: M, regenSrcAtEnd: M}, obdSilences: [{extra: M, start: M, end: '2026-01-01T00:00:00.000Z', secs: 3}, M]}];
        data.stores.chunks = [{tripId: t, i: 0, rows: [
          {t, lat: lat + 1, lon, speed: 40, extra: M, speedX: {M}, regenSrc: M, fsrc: M, reason: M, motion: M, waveforms: [{t, cols: [M], samples: [[t, 1, 2, 3]], extra: M}, {t, cols: ['epochMs', 'ax', 'ay', 'az'], samples: [[t, 1, 2, 3], [M, 1, 2, 3]], extra: M}]},
          {t: t + 1000, lat: String(lat) + '1234', lon: String(lon) + '5678', speed: M},
          {t: t + 2000, lat: lat + 0.000777, lon: null},
          {t: t + 3000, lat, lon, speed: 77, regen: 1, regenSrc: 'learned'}]}];
        data.stores.noise = [{id: t, t, tripId: t, rpm: 800, coolant: 80, n: 1, cols: M, bytes: 63, extra: M, data: [1, 2, 3, M]}];
        const text = JSON.stringify(data), h = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))), x => x.toString(16).padStart(2, '0')).join('');
        await RoadStore.restore({...data, sha256: h}); RoadPrivacy.setEnabled(true); RoadPrivacy.addManual(lat, lon, 150);
        return (""" + EXPORT + """).then(async r => ({...r, t, kept: (await RoadStore.all('trips'))[0].extra})); }""", [LAT0, LON0])
    text = "".join(r["files"]); j = json.loads(r["files"][1]) if r["ok"] else {"trips": [{"rows": []}]}; rows = j["trips"][0]["rows"]; tr = j["trips"][0]
    check(r["ok"] is True and "SYNTHETIC-MARKER" not in text, f"I3: no unknown or mistyped value is exported ({text.count('SYNTHETIC-MARKER')} markers)")
    check(tr.get("endEvidence") == {"lastRpm": 800} and "endReason" not in tr, f"I3: documented values survive ({tr.get('endEvidence')})")
    check("1234" not in text and "5678" not in text and str(LAT0 + 0.000777) not in text and not any(x.get("speed") == 77 for x in rows), "I3: protected positions do not leave, whatever their type; the private place applies")
    check(r["kept"] == "SYNTHETIC-MARKER", "I3: the stored originals are not rewritten")
    ll = page.evaluate(LEFT); check(len(ll) == 1 and any(ch.isdigit() for ch in ll[0]) and "SYNTHETIC" not in ll[0], f"I3: exactly ONE log line per export with the count, never the values ({ll})")
    page.evaluate("(() => { RoadPrivacy.exportRow = () => { throw new Error('forced'); }; })()"); r2 = page.evaluate(EXPORT)
    check(r2["ok"] is False and not r2["files"], f"I3: fail closed: a record that cannot be checked means no file ({r2['ok']}, {len(r2['files'])})")
    no_errors(page, "I3")

print("RESULT", "ALL OK" if not FAILS else f"{len(FAILS)} FAILED"); sys.exit(1 if FAILS else 0)
