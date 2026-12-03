#!/usr/bin/env python3
"""Pre-deployment rehearsal on ONE origin laid out like GitHub Pages (/kodiaq-obd/ and /kodiaq-obd-v2/, Cache-Control max-age=600 + content-hash ETag), real service workers.
 1. V1 = the currently DEPLOYED commit (OLD) is seeded with production-shaped data (settings, calibration, trips, fills, learning, road DB v1, cookie) through its own code.
 2. V2 (reference checkout, read-only archive of its HEAD) is seeded beside it on the same origin.
 3. V1 is switched to the NEW build and updated the way a phone does (refresh, update prompt).
 Checks: V1 data byte-identical, DB v1 -> v3 additive migration lossless, service-worker cache replaced, V2 storage + caches untouched; then V2 is updated and V1 must be untouched.
Usage: verify_deploy.py OLD_COMMIT [V2_REPO]   (NEW build = this working tree). Set ROLLBACK_REF=<branch/commit> to also prove a phone that already upgraded can fall back to that build without losing data. Nothing is pushed or deployed."""
import sys, os, shutil, subprocess, threading, http.server, hashlib, mimetypes, pathlib, tempfile, json, re, tarfile, io
from playwright.sync_api import sync_playwright
REPO = pathlib.Path(__file__).resolve().parent.parent; OLD = sys.argv[1]; V2REPO = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser("~/kodiaq-obd-v2"))
T = pathlib.Path(tempfile.mkdtemp()); ok = True
def build_info(ref=None):
    """(APP_VERSION, service-worker cache name) of a build: from a git ref, or from this working tree when ref is None."""
    get = (lambda f: subprocess.run(["git", "-C", str(REPO), "show", f"{ref}:{f}"], capture_output=True, text=True, check=True).stdout) if ref else (lambda f: (REPO / f).read_text(encoding="utf-8"))
    return re.search(r"APP_VERSION = '([^']+)'", get("index.html")).group(1), re.search(r"const C = '([^']+)'", get("sw.js")).group(1)
NEW_VER, NEW_CACHE = build_info()
def check(c, m):
    global ok; print(("PASS " if c else "FAIL ") + m); ok = ok and bool(c)
def extract(cmd, dst):
    data = subprocess.run(cmd, capture_output=True, check=True).stdout; dst.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as t: t.extractall(dst)
extract(["git", "-C", str(REPO), "archive", OLD], T / "old1"); extract(["git", "-C", str(V2REPO), "archive", "HEAD"], T / "v2")
new1 = T / "new1"; new1.mkdir()
for f in ("index.html", "sw.js", "manifest.json", "icon.svg"): shutil.copy2(REPO / f, new1 / f)
for d in ("vendor", "road"): shutil.copytree(REPO / d, new1 / d)
LIVE = {"v1": T / "old1", "v2": T / "v2"}
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        p = s.path.split("?")[0]; app = "v1" if p.startswith("/kodiaq-obd/") else "v2" if p.startswith("/kodiaq-obd-v2/") else None
        if not app: s.send_error(404); return
        rel = p.split("/", 2)[2] or "index.html"; f = LIVE[app] / rel
        if not f.is_file(): s.send_error(404); return
        body = f.read_bytes(); etag = '"' + hashlib.md5(body).hexdigest() + '"'
        if s.headers.get("If-None-Match") == etag: s.send_response(304); s.send_header("ETag", etag); s.send_header("Cache-Control", "public, max-age=600"); s.end_headers(); return
        s.send_response(200); s.send_header("Content-Type", mimetypes.guess_type(str(f))[0] or "application/octet-stream"); s.send_header("Content-Length", str(len(body))); s.send_header("ETag", etag); s.send_header("Cache-Control", "public, max-age=600"); s.end_headers(); s.wfile.write(body)
    def log_message(s, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); BASE = f"http://localhost:{srv.server_port}"
SNAP = """async (idbName) => { const ls = {}; for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); ls[k] = localStorage.getItem(k); }
  const out = {ls, cookie: document.cookie, caches: (await caches.keys()).sort(), idb: null};
  try { const dbs = await indexedDB.databases(); out.dbs = dbs.map(d => d.name + '@' + d.version).sort();
    if (dbs.some(d => d.name === idbName)) { const db = await new Promise((res, rej) => { const r = indexedDB.open(idbName); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); }); out.idbVersion = db.version; out.idb = {};
      for (const n of ['trips', 'chunks', 'noise']) if (db.objectStoreNames.contains(n)) out.idb[n] = await new Promise(res => { const q = db.transaction(n).objectStore(n).getAll(); q.onsuccess = () => res(q.result); }); out.stores = [...db.objectStoreNames].sort(); db.close(); } } catch (e) { out.err = String(e); }
  return out; }"""
SEED1 = """async () => { const t0 = Date.UTC(2026, 10, 20, 8);
  const feat = {miles: 12.4, avgMph: 34, mwShare: .1, amb: 7, cold: 1, wind: 8, rain: 0, climb: .4}, mk = (i, mi, mpg) => ({date: new Date(t0 + i * 86400000).toISOString(), miles: mi, litres: mi / mpg * 4.54609, mpg, idleL: .08, coldL: .12, feat, regenDuring: false, stops: [], rr: 1, end: t0 + i * 86400000 + 1800000, gpsKm: mi * 1.609, ascent: 40, descent: 38, route: [[54.01, -2.00, 30], [54.02, -1.99, 33]], spdErr: 1.2, overPct: 3, wx: {temp: 7, wind: 8, precip: 0, code: 3, rain: false}, hacc: 4, hbrk: 3, per10: 3.2, idlePct: 8, hiPct: 5, coastPct: 12, score: 78 - i});
  store.set('trips', [mk(0, 12.4, 46.1), mk(1, 31.7, 53.85), mk(2, 8.2, 38.9)]); store.set('fills', [{date: '2026-11-05', miles: 410.2, litres: 38.1, mpg: 48.9, obdMpg: 50.2}]); store.set('cal', 1.043); store.set('price', 1.459); store.set('tank', 58);
  store.set('bands', Array.from({length: 9}, (_, i) => ({km: i === 5 ? 61 : 0, L: i === 5 ? 3.9 : 0}))); store.set('sinceFill', {km: 120.5, L: 9.1}); store.set('big', true); store.set('overTol', 'pct'); store.set('gpsOn', false); store.set('roadMap', true); store.set('fuelLast', {pct: 62, t: t0});
  store.set('scans', [{t: t0, auto: false, vin: null, supported: 3, sweep: {out: {'31': {ok: true, v: 120, unit: 'km', label: 'Distance since codes cleared', raw: '00 78'}}}, verdict: [{lvl: 'ok', txt: 'No engine/emissions fault codes'}], codes: {stored: [], pending: [], permanent: []}}]);
  localStorage.setItem('kobd_themeMode', 'night'); document.cookie = 'kobd_roadMap=1; max-age=31536000; path=/; SameSite=Lax';
  const rows = (n, base) => Array.from({length: n}, (_, i) => ({t: base + i * 1000, lat: 54.01 + i * 1e-4, lon: -2.00, acc: 6, speed: 48, rpm: 1800, n: 50, vRms: .5 + (i % 7) * .05, vPp: 1.5, jerkMax: 90, rollRms: 2, pitchRms: 2, yawRms: 1, gx: .1, gy: .2, gz: 9.8, touched: false}));
  await RR.put(1001, t0, rows(90, t0)); await RR.put(1002, t0 + 86400000, rows(75, t0 + 86400000));
  await new Promise(res => { const r = indexedDB.open(KP + 'road'); r.onsuccess = () => { const tx = r.result.transaction('noise', 'readwrite'); tx.objectStore('noise').put({id: 5, t: t0, tripId: 1001, rpm: 800, coolant: 85, n: 3, cols: 'dtMs,ax,ay,az,alpha,beta,gamma', bytes: 100, data: [1, 2, 3, 4, 5, 6, 7]}); tx.oncomplete = () => { r.result.close(); res(); }; }; }); }"""
SEED2 = """async () => { store.set('price', 1.499); store.set('tank', 60); store.set('big', false); const t0 = Date.UTC(2026, 10, 21, 8); const rows = Array.from({length: 40}, (_, i) => ({t: t0 + i * 1000, lat: 54.00, lon: -2.01 + i * 1e-4, acc: 5, speed: 50, rpm: 1700, n: 50, vRms: .4, vPp: 1.2, jerkMax: 80, rollRms: 2, pitchRms: 2, yawRms: 1, gx: 0, gy: 0, gz: 9.8, touched: false})); await RR.put(2001, t0, rows); }"""
def wait_sw(page): page.wait_for_function("navigator.serviceWorker.getRegistration().then(r => !!(r && r.active))", timeout=20000); page.wait_for_timeout(1200)
def update_flow(page, url):
    page.goto(url); page.wait_for_timeout(2500); toast = page.evaluate("!!(document.getElementById('updToast') && document.getElementById('updToast').classList.contains('show'))")
    if toast: page.click('#updToast'); page.wait_for_timeout(2500)
    page.goto(url); page.wait_for_timeout(1500); return toast
with sync_playwright() as p:
    b = p.chromium.launch(); c = b.new_context(viewport={"width": 412, "height": 915}); c.add_init_script("window.__KOBD_SW = true; try{localStorage.setItem('kobd_splashDay', new Date().toLocaleDateString('sv'))}catch(e){}")
    errs = []; v1 = c.new_page(); v2 = c.new_page(); v1.on("pageerror", lambda e: errs.append("v1 " + str(e))); v2.on("pageerror", lambda e: errs.append("v2 " + str(e)))
    U1, U2 = BASE + "/kodiaq-obd/index.html", BASE + "/kodiaq-obd-v2/index.html"
    v1.goto(U1); wait_sw(v1); old_ver = v1.evaluate("APP_VERSION"); v1.evaluate(SEED1); v1.evaluate("localStorage.removeItem('kobd_fuelLogMig')"); v1.reload(); v1.wait_for_timeout(800); snap1 = v1.evaluate(SNAP, "kobd_road"); sw1 = v1.evaluate("caches.keys()")
    check(old_ver and len(snap1["ls"]) >= 12 and snap1["idbVersion"] >= 1 and len(snap1["idb"]["trips"]) == 2 and snap1["idb"]["chunks"], f"OLD V1 {old_ver} seeded with production-shaped data: {len(snap1['ls'])} settings keys, road DB v{snap1['idbVersion']} with {len(snap1['idb']['trips'])} trips, caches {sw1}")
    v2.goto(U2); wait_sw(v2); v2_ver = v2.evaluate("APP_VERSION"); v2.evaluate(SEED2); v2.reload(); v2.wait_for_timeout(800); snap2 = v2.evaluate(SNAP, "ki_v2_road"); check(v2_ver and snap2["idb"] and any(k.startswith("ki_v2_") for k in snap2["ls"]), f"V2 {v2_ver} seeded on the same origin: caches {snap2['caches']}")
    # the two apps share an origin: their localStorage keys must partition cleanly by prefix
    v1k = {k for k in snap1["ls"] if k.startswith("kobd_")}; v2k = {k for k in snap2["ls"] if k.startswith("ki_v2_")}; stray = [k for k in snap2["ls"] if not k.startswith(("kobd_", "ki_v2_"))]
    check(v1k and v2k and not stray, f"one origin, two key namespaces: {len(v1k)} kobd_* + {len(v2k)} ki_v2_* keys, unprefixed keys: {stray}")
    # ---- deploy NEW V1 and update the way a phone does ----
    LIVE["v1"] = new1; toast = update_flow(v1, U1); new_ver = v1.evaluate("APP_VERSION"); check(new_ver != old_ver, f"V1 updated {old_ver} -> {new_ver} by refresh (update prompt shown: {toast})")
    snap1b = v1.evaluate(SNAP, "kobd_road")
    changed = {k: (snap1["ls"][k][:40], snap1b["ls"].get(k, None) and snap1b["ls"][k][:40]) for k in snap1["ls"] if snap1b["ls"].get(k) != snap1["ls"][k]}
    check(not changed, f"EVERY existing V1 setting, calibration, trip, fill, learning and scan key is byte-identical after the update ({len(snap1['ls'])} keys)" + ("" if not changed else f": CHANGED {changed}"))
    added = sorted(k for k in set(snap1b["ls"]) - set(snap1["ls"]) if k.startswith("kobd_")); check(set(added) <= {"kobd_outlineSeeded", "kobd_units", "kobd_calBase", "kobd_fillStarted", "kobd_fuelLog", "kobd_fuelLogMig", "kobd_obdCum"}, f"the only V1 keys the update adds (v6.7.3 fuel ledger: calBase, fuelLog, fuelLogMig, obdCum, fillStarted): {added}")   # strict allow-list: any other new key fails
    check(snap1b["idbVersion"] == 3 and {"trips", "chunks", "noise", "archive", "archivedChunks", "archivedNoise", "sources", "profiles", "segments", "outlines", "reports", "register", "media"} <= set(snap1b["stores"]), f"road database upgraded v{snap1['idbVersion']} -> v{snap1b['idbVersion']}, additive stores present")
    check(all(json.dumps(snap1["idb"][n], sort_keys=True) == json.dumps(snap1b["idb"][n], sort_keys=True) for n in ("trips", "chunks", "noise")), "legacy road stores (trips, chunks, noise) are record-for-record identical after the migration")
    check(snap1b["cookie"] == snap1["cookie"] or "kobd_roadMap=1" in snap1b["cookie"], f"cookie kept: {snap1b['cookie']}")
    v1c = [k for k in snap1b["caches"] if k.startswith("kodiaq-obd-v")]; v2c = [k for k in snap1b["caches"] if k.startswith("kodiaq-intelligence-v2-shell-")]
    check(len(sw1) == 1 and len(v1c) == 1 and v1c[0] != sw1[0] and v1c == [NEW_CACHE], f"V1 service-worker cache replaced: {sw1[0] if sw1 else None} -> {v1c} (new build declares {NEW_CACHE})")
    check(v2c == [k for k in snap2["caches"] if k.startswith("kodiaq-intelligence-v2-shell-")] and v2c, f"V2's cache survived V1's update (the old V1 worker would have deleted it): {v2c}")
    st = v1.evaluate("({trips: store.get('trips', []).length, cal: store.get('cal'), price: store.get('price'), tank: store.get('tank'), fills: store.get('fills', []).length, roadOn: RR.on, rrTrips: null})"); st["rrTrips"] = v1.evaluate("RR.trips().then(t => t.length)")
    check(st == {"trips": 3, "cal": 1.043, "price": 1.459, "tank": 58, "fills": 1, "roadOn": True, "rrTrips": 2}, f"the app reads the migrated data: {st}")
    v1.click('nav button[data-p="style"]'); v1.wait_for_timeout(500); sty = v1.inner_text("#p_style"); check("46.1 mpg" in sty and ("53.9 mpg" in sty or "53.85 mpg" in sty), "Style tab shows the saved trips and their mpg exactly as before (46.1 / 53.85 mpg)")
    v1.click('nav button[data-p="roads"]'); v1.wait_for_function("document.querySelector('#roads-count')?.textContent === '3'", timeout=30000); check(True, "Roads tab opens on the migrated data: 3 journeys (2 with road recordings + 1 saved trip without)")
    v1.click('nav button[data-p="fuel"]'); v1.wait_for_timeout(300); fu = v1.inner_text("#p_fuel"); check("1.459" in fu and "58 L" in fu, "Fuel tab keeps price 1.459 and tank 58 L")
    # ---- v6.7.5b: a journey recorded by the new build lives in its OWN database (kobd_journal), so neither the road DB nor the backup schema changes ----
    JDUMP = "new Promise(res => { const r = indexedDB.open('kobd_journal'); r.onerror = () => res(null); r.onsuccess = () => { const db = r.result, t = db.transaction(['meta', 'rec']); const m = t.objectStore('meta').getAll(), c = t.objectStore('rec').getAll(); t.oncomplete = () => { db.close(); res({meta: m.result, rec: c.result}); }; }; })"
    jid_open = v1.evaluate("(async () => { const t = Date.now(); for (let i = 0; i < 40; i++) JR.fix({t: t - 40000 + i * 1000, lat: 51.5 + i * 4e-5, lon: -2.5, acc: 8, speed: 15}); await JR.flush(true); return JR.jid; })()")
    jr1 = v1.evaluate(JDUMP); check(jid_open and jr1 and any(m["jid"] == jid_open and m["status"] == "open" for m in jr1["meta"]) and jr1["rec"], f"an open journey {jid_open} is durable in its own database ({len(jr1['rec'])} increment(s))")
    check(v1.evaluate("indexedDB.databases().then(d => d.map(x => x.name).sort())") == sorted(["kobd_road", "kobd_journal"]) or "kobd_journal" in v1.evaluate("indexedDB.databases().then(d => d.map(x => x.name))"), "the journal is a separate database; the road database is not renamed or versioned for it")
    # ---- V2 untouched by the V1 update ----
    snap2b = v2.evaluate(SNAP, "ki_v2_road") if False else None
    v2.reload(); v2.wait_for_timeout(1000); snap2b = v2.evaluate(SNAP, "ki_v2_road")
    v2same = {k: snap2["ls"][k] for k in snap2["ls"] if k.startswith("ki_v2_")} == {k: snap2b["ls"][k] for k in snap2b["ls"] if k.startswith("ki_v2_")}
    check(v2same and json.dumps(snap2["idb"], sort_keys=True) == json.dumps(snap2b["idb"], sort_keys=True), "V2's storage (settings and its road database) is byte-identical after V1's update")
    check([k for k in snap2["caches"] if k.startswith("kodiaq-intelligence-v2-shell-")] == [k for k in snap2b["caches"] if k.startswith("kodiaq-intelligence-v2-shell-")], f"V2's service-worker caches untouched by V1's update: {[k for k in snap2b['caches'] if 'v2' in k]}")
    # ---- now update V2: V1 must not notice (V1 is snapshotted right before, so its own tab-saving is not mistaken for interference) ----
    snap1b = v1.evaluate(SNAP, "kobd_road")
    sw = (LIVE["v2"] / "sw.js").read_text(); m = re.search(r"const C = PREFIX \+ '([^']*)'", sw)
    if m: (LIVE["v2"] / "sw.js").write_text(sw.replace(m.group(0), m.group(0).replace(m.group(1), m.group(1) + '-next')))
    update_flow(v2, U2); snap2c = v2.evaluate(SNAP, "ki_v2_road"); snap1c = v1.evaluate(SNAP, "kobd_road")
    check(any(k.endswith("-next") for k in snap2c["caches"]) or not m, f"V2 updated its own cache: {snap2c['caches']}")
    check([k for k in snap1c["caches"] if k.startswith("kodiaq-obd-v")] == v1c, f"V1's service-worker cache untouched by V2's update: {[k for k in snap1c['caches'] if k.startswith('kodiaq-obd-v')]}")
    check({k: snap1c["ls"][k] for k in snap1c["ls"] if k.startswith("kobd_")} == {k: snap1b["ls"][k] for k in snap1b["ls"] if k.startswith("kobd_")} and json.dumps(snap1c["idb"], sort_keys=True) == json.dumps(snap1b["idb"], sort_keys=True), "V1's storage untouched by V2's update")
    # ---- offline: the new V1 shell works from its cache ----
    v1.goto(U1); v1.wait_for_timeout(800); c.set_offline(True); v1.reload(); v1.wait_for_timeout(1500); check(v1.evaluate("APP_VERSION") == new_ver and v1.evaluate("typeof RoadDashboard") == "object", f"offline reload serves V1 {new_ver} with the Roads modules"); c.set_offline(False)
    # ---- ROLLBACK leg: the phone has already upgraded (road DB v3); fall back to the rollback build ----
    RB = os.environ.get("ROLLBACK_REF")
    if RB:
        extract(["git", "-C", str(REPO), "archive", RB], T / "rb1"); LIVE["v1"] = T / "rb1"; snapN = v1.evaluate(SNAP, "kobd_road"); snap2n = v2.evaluate(SNAP, "ki_v2_road")
        toast = update_flow(v1, U1); rb_ver = v1.evaluate("APP_VERSION"); snapR = v1.evaluate(SNAP, "kobd_road")
        RB_VER, RB_CACHE = build_info(RB); check(rb_ver == RB_VER and rb_ver != NEW_VER, f"V1 rolled back to {rb_ver} (the ref declares {RB_VER}) by refresh (update prompt: {toast})")
        check(snapR["idbVersion"] == 3, f"the road database stays at v{snapR['idbVersion']} (a rollback build must not need a downgrade)")
        check({k: snapN["ls"][k] for k in snapN["ls"] if k.startswith("kobd_") and k != "kobd_tab"} == {k: snapR["ls"][k] for k in snapR["ls"] if k.startswith("kobd_") and k != "kobd_tab"}, "all V1 settings, calibration, trips, fills and scans are unchanged after the rollback")
        check(json.dumps(snapN["idb"], sort_keys=True) == json.dumps(snapR["idb"], sort_keys=True), "road recordings (trips, chunks, noise) are record-for-record identical after the rollback")
        r_st = v1.evaluate("({trips: store.get('trips', []).length, cal: store.get('cal'), roadOn: RR.on})"); r_st["rr"] = v1.evaluate("RR.trips().then(t => t.length)"); check(r_st == {"trips": 3, "cal": 1.043, "roadOn": True, "rr": 2}, f"the rolled-back app reads everything: {r_st}")
        v1.click('nav button[data-p="style"]'); v1.wait_for_timeout(400); check("46.1 mpg" in v1.inner_text("#p_style"), "Style tab shows the saved trips")
        v1c2 = [k for k in snapR["caches"] if k.startswith("kodiaq-obd-v")]; check(v1c2 == [RB_CACHE] and [k for k in snapR["caches"] if "v2-shell" in k] == [k for k in snap2n["caches"] if "v2-shell" in k], f"rollback cache {v1c2}; V2's cache untouched")
        jr2 = v1.evaluate(JDUMP); check(json.dumps(jr1, sort_keys=True) == json.dumps(jr2, sort_keys=True), "the rolled-back build leaves the open journey's journal untouched")
        v2.reload(); v2.wait_for_timeout(800); snap2r = v2.evaluate(SNAP, "ki_v2_road"); check(json.dumps(snap2r["idb"], sort_keys=True) == json.dumps(snap2n["idb"], sort_keys=True) and {k: v for k, v in snap2r["ls"].items() if k.startswith("ki_v2_")} == {k: v for k, v in snap2n["ls"].items() if k.startswith("ki_v2_")}, "V2's storage untouched by the rollback")
        v1.evaluate("RR.put(1999, Date.now(), [{t: Date.now(), lat: 53.95, lon: -1.91, acc: 5, speed: 40, n: 50, vRms: .5}])"); v1.wait_for_timeout(300); check(v1.evaluate("RR.trips().then(t => t.some(x => x.id === 1999))"), "the rolled-back recorder can still write to the upgraded database")
        c.set_offline(True); v1.reload(); v1.wait_for_timeout(1500); check(v1.evaluate("APP_VERSION") == RB_VER, f"rollback build {RB_VER} opens offline"); c.set_offline(False)
        # re-upgrade: the open journey is found again and is never duplicated
        LIVE["v1"] = new1; update_flow(v1, U1); v1.wait_for_timeout(1500)
        again = v1.evaluate("({a: JR.active, jid: JR.jid, ids: store.get('trips', []).map(t => t.jid).filter(Boolean)})")
        check(again["a"] and again["jid"] == jid_open, f"after upgrading again the same journey resumes: {again['jid']}")
        check(len(again["ids"]) == len(set(again["ids"])) and again["ids"].count(jid_open) == 0, "and it is not yet in the history (no duplicate)")
    check(not errs, f"no page errors: {errs}"); b.close()
srv.shutdown(); shutil.rmtree(T, ignore_errors=True); print("RESULT", "ALL OK" if ok else "FAILURES"); sys.exit(0 if ok else 1)
