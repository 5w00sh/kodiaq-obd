"""Test 21 (v6.2.0): durable road storage. Synthetic rows only.
(1) a real v1-shaped `kobd_road` DB (as shipped in v6.1.7) upgrades to v3 additively with every record intact;
(2) the 50 MB cap moves the oldest trip to the archive instead of deleting it (rows still readable);
(3) CSV import: new rows added, same file = duplicate no-op, conflicting measurement = whole import rolled back;
(4) backup carries a SHA-256: a tampered backup is rejected with data unchanged, a good one restores a deleted trip."""
import json
from common import app, check, ROOT

SEED = """async () => {
  await new Promise((res, rej) => { const r = indexedDB.open(KP + 'road', 1);
    r.onupgradeneeded = () => { const d = r.result; d.createObjectStore('trips', {keyPath: 'id'}); d.createObjectStore('chunks', {keyPath: ['tripId', 'i']}); d.createObjectStore('noise', {keyPath: 'id'}); };
    r.onsuccess = () => { const db = r.result, t = db.transaction(['trips', 'chunks', 'noise'], 'readwrite');
      const rows = n => Array.from({length: n}, (_, i) => ({t: 1700000000000 + i * 1000, lat: 54.05 + i * 1e-4, lon: -1.91, acc: 5, speed: 50, rpm: 1800, n: 50, vRms: 0.4, vPp: 1, jerkMax: 5, rollRms: 2, pitchRms: 2, yawRms: 2, gx: 0, gy: 0, gz: 9.8, touched: false}));
      t.objectStore('trips').put({id: 1, start: 1700000000000, end: 1700000059000, n: 60, bytes: 11400, rr: 1});
      t.objectStore('trips').put({id: 2, start: 1700100000000, end: 1700100029000, n: 30, bytes: 5700, rr: 1});
      t.objectStore('chunks').put({tripId: 1, i: 0, rows: rows(30)}); t.objectStore('chunks').put({tripId: 1, i: 1, rows: rows(30)}); t.objectStore('chunks').put({tripId: 2, i: 0, rows: rows(30)});
      t.objectStore('noise').put({id: 1, t: 1700000000000, tripId: 1, rpm: 800, coolant: 90, n: 3, cols: 'dtMs,ax,ay,az,alpha,beta,gamma', bytes: 100, data: [1, 2, 3, 4, 5, 6, 7]});
      t.oncomplete = () => { db.close(); res(); }; t.onerror = () => rej(t.error); };
    r.onerror = () => rej(r.error); }); }"""
SNAP = """async () => { const db = await RoadStore.open(); const out = {version: db.version, stores: [...db.objectStoreNames].sort()};
  for (const n of ['trips', 'chunks', 'noise']) out[n] = await RoadStore.all(n); return out; }"""

with app() as page:
    page.add_script_tag(path=str(ROOT / "road" / "csv.js"))
    check(page.evaluate("typeof RoadStore") == "object" and "kobd_road" not in page.evaluate("indexedDB.databases().then(l => l.map(d => d.name))"), "RoadStore loaded; nothing opened a road DB yet")
    page.evaluate(SEED)
    seeded = page.evaluate("""async () => { const r = indexedDB.open(KP + 'road', 1); const db = await new Promise(s => r.onsuccess = () => s(r.result)); const o = {};
      for (const n of ['trips', 'chunks', 'noise']) o[n] = await new Promise(s => { const q = db.transaction(n).objectStore(n).getAll(); q.onsuccess = () => s(q.result); }); db.close(); return o; }""")
    check(len(seeded["trips"]) == 2 and len(seeded["chunks"]) == 3, "seeded a v1 database: 2 trips, 3 chunks, 1 noise")
    snap = page.evaluate(SNAP)
    check(snap["version"] == 3, "opened through RoadStore: upgraded v1 -> v3")
    check({"trips", "chunks", "noise", "archive", "archivedChunks", "archivedNoise", "sources", "profiles", "outlines", "segments", "reports", "register", "media", "recovery"} <= set(snap["stores"]), f"additive stores created: {snap['stores']}")
    check(all(json.dumps(snap[n], sort_keys=True) == json.dumps(seeded[n], sort_keys=True) for n in ('trips', 'chunks', 'noise')), "every v1 trip, chunk and noise record is byte-identical after the upgrade")
    check(len(page.evaluate("RR.rows(1)")) == 60 and len(page.evaluate("RR.trips()")) == 2, "the legacy recorder API (RR.rows / RR.trips) reads the migrated data")
    again = page.evaluate(SNAP)
    check(json.dumps(again, sort_keys=True) == json.dumps(snap, sort_keys=True), "re-opening is idempotent (no second migration, no change)")

    # ---- (2) archive before evict ----
    page.evaluate("RR.clearAll()")
    page.evaluate("""async () => { const rows = n => Array.from({length: n}, (_, i) => ({t: 1710000000000 + i * 1000, lat: 54.05, lon: -1.91, acc: 5, speed: 50, n: 50, vRms: 0.5})); RR.CAP = 190 * 100;
      await RR.put(11, 1710000000000, rows(60)); await RR.put(12, 1720000000000, rows(60)); await RR.put(13, 1730000000000, rows(60)); }""")
    live = page.evaluate("RR.trips().then(t => t.map(x => x.id))")
    cat = page.evaluate("RoadStore.catalogue().then(c => c.recordings.map(x => x.id).sort())")
    check(live == [12, 13] or live == [13] or len(live) < 3, f"cap reached: only recent trips stay in the live list ({live})")
    check(cat == [11, 12, 13], f"nothing was lost: live + archive still hold all three trips ({cat})")
    check(len(page.evaluate("RoadStore.readRows(11)")) == 60, "an evicted trip's 60 rows are still readable from the archive")
    check("archive" in page.evaluate("RR.warn").lower() and "deleted." not in page.evaluate("RR.warn"), "warning says archived/kept, not deleted")

    # ---- (3) import: add / duplicate / conflict rollback ----
    H = "trip,t,lat,lon,acc,speed,rpm,n,vRms,vPp,jerkMax,rollRms,pitchRms,yawRms,gx,gy,gz"
    def csv(rows): return "\n".join([H] + [f"{a},{t},54.05,-1.91,5,50,1800,50,{v},1,5,2,2,2,0,0,9.8" for a, t, v in rows])
    run = """async ([text, name]) => { try { return await RoadStore.importFile(new File([text], name), t => readRoadCsv(t)); } catch (e) { return {error: e.message}; } }"""
    base = csv([(50, 1740000000000 + i * 1000, 0.4) for i in range(20)])
    r1 = page.evaluate(run, [base, "a.csv"]); check(r1.get("added") == 20, f"import adds 20 rows ({r1})")
    r2 = page.evaluate(run, [base, "copy.csv"]); check(r2.get("duplicates") is True and r2.get("added") == 0, f"the same file again is a duplicate no-op ({r2})")
    before = page.evaluate(SNAP + "")
    bad = csv([(50, 1740000000000 + 25000 + i * 1000, 0.4) for i in range(5)] + [(50, 1740000000000, 0.9)])
    r3 = page.evaluate(run, [bad, "conflict.csv"]); check("Conflicting measurements" in r3.get("error", ""), f"conflicting measurement rejected ({r3})")
    check(len(page.evaluate("RoadStore.readRows(50)")) == 20 and page.evaluate("RoadStore.all('sources').then(s => s.length)") == 1, "rollback: still exactly the original 20 rows and 1 source")
    r4 = page.evaluate(run, [csv([(51, 1750000000000 + i * 1000, 0.4) for i in range(10)]), "b.csv"]); check(r4.get("added") == 10, "a different file adds its journey")
    r5 = page.evaluate(run, ["a,b\n1,2\n", "junk.csv"]); check("road recording CSV" in r5.get("error", ""), "wrong schema is refused with a clear message")

    # ---- (4) backup / restore ----
    b = page.evaluate("RoadStore.backup()")
    check(b["schema"] == 3 and len(b["sha256"]) == 64 and b["prefix"] == "kobd_", "backup is schema 3 with a SHA-256 and the kobd_ prefix")
    tampered = json.loads(json.dumps(b)); tampered["stores"]["archive"][0]["n"] += 1
    rt = page.evaluate("async b => { try { await RoadStore.restore(b); return 'restored'; } catch (e) { return e.message; } }", tampered)
    check("checksum mismatch" in rt and len(page.evaluate("RoadStore.readRows(50)")) == 20, f"tampered backup rejected, data unchanged ({rt})")
    wrong = {k: v for k, v in b.items() if k != "sha256"}; wrong["prefix"] = "ki_v2_"          # forge a V2-namespace backup WITH a valid checksum
    wrong["sha256"] = page.evaluate("async d => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(d)))), x => x.toString(16).padStart(2, '0')).join('')", wrong)
    rw = page.evaluate("async b => { try { await RoadStore.restore(b); return 'restored'; } catch (e) { return e.message; } }", wrong)
    check("Incompatible" in rw, f"a V2-namespace backup is refused by V1 ({rw})")
    page.evaluate("RoadStore.deleteJourney([50], [])")
    check(page.evaluate("RoadStore.readRows(50)") == [], "journey 50 deleted")
    rr = page.evaluate("async b => { try { await RoadStore.restore(b); return 'ok'; } catch (e) { return e.message; } }", b)
    check(rr == "ok" or "reload" in rr.lower(), f"valid backup restores ({rr})")
    page.wait_for_timeout(500)
    check(len(page.evaluate("RoadStore.readRows(50)")) == 20, "restored journey 50 has its 20 rows back")
    check(not page.errors, f"no JS errors {page.errors}")
