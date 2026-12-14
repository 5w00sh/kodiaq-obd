"""v6.7.5-diag.3 fix-up 3 (Codex re-review of fe337a9), browser parts. F1: the FIRST export after an upgrade uses private places from the current profile model (no Roads visit); the Roads view is unchanged.
F3: a newer 8B reply that withdraws status support clears regen on later rows. Synthetic coordinates only (fictional round numbers inside the privacy allow-list)."""
import json, math, os
os.environ.setdefault('KEEP_GOING', '1')
from common import app, check, FAILS

LAST = (54.012, -2.0); STALE = (54.009, -2.0)       # the zone a parent-era profile produced: fix 5 of the gap tail, 334 m from the true last fix
def metres(a, b): return math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])))
wait = lambda page, e, t=60000: page.wait_for_function(e, timeout=t)

with app() as page:
    csv = page.evaluate("""() => {
      const row = (i, t0) => { const m = i < 40, k = i - 39, last = i === 48;
        return {t: t0 + (m ? i * 1000 : 39000 + 5000 * k), lat: last ? null : m ? 54 + i * 0.0001 : 54.004 + k * 0.001, lon: last ? null : -2, acc: last ? null : 5, speed: 50, rpm: 1500, coolant: 85, n: m ? 50 : 0, vRms: m ? .5 : null, vPp: m ? 1 : null, jerkMax: m ? 5 : null,
          rollRms: m ? 3 : null, pitchRms: m ? 3 : null, yawRms: m ? 1 : null, gx: m ? 0 : null, gy: m ? 0 : null, gz: m ? 9.8 : null, touched: !m}; };
      const trips = Array.from({length: 4}, (_, d) => ({id: d + 1, rows: Array.from({length: 49}, (_, i) => row(i, 1700000000000 + d * 86400000))}));
      return RR.csvOf(trips); }""")
    page.click('nav button[data-p="roads"]'); page.set_input_files("#roads-csv", {"name": "tail.csv", "mimeType": "text/csv", "buffer": csv.encode()})
    wait(page, "document.querySelector('#roads-count').textContent === '4'"); wait(page, "RoadPrivacy.info().zones.length > 0")
    view = lambda: page.evaluate("({count: document.querySelector('#roads-count').textContent, ctx: document.querySelector('#roads-context').textContent, dist: document.querySelector('#roads-distance').textContent, zones: RoadPrivacy.info().zones.length, map: !!RoadDashboard.map})")
    page.evaluate("""async () => { const t0 = Date.now() - 3600000, out = [];
      for (let i = 0; i < 40; i++) out.push({t: t0 + i * 1000, lat: 54 + i * 0.0001, lon: -2, acc: 5, speed: 50, rpm: 1500, n: 50, vRms: .5, vPp: 1, jerkMax: 5, rollRms: 1, pitchRms: 1, yawRms: 1, gx: 0, gy: 0, gz: 9.8, touched: false});
      for (let k = 1; k <= 8; k++) out.push({t: t0 + 39000 + 5000 * k, lat: 54.004 + k * 0.001, lon: -2, acc: 5, speed: 50, rpm: 1500, n: 0, vRms: null, vPp: null, jerkMax: null, rollRms: null, pitchRms: null, yawRms: null, gx: null, gy: null, gz: null, touched: true});
      out.push({t: t0 + 84000, lat: null, lon: null, acc: null, speed: 50, rpm: 1500, n: 0, vRms: null, vPp: null, jerkMax: null, rollRms: null, pitchRms: null, yawRms: null, gx: null, gy: null, gz: null, touched: true});
      await RR.put(7001, t0, out); }""")
    page.click('nav button[data-p="roads"]'); wait(page, "document.querySelector('#roads-count').textContent === '5'"); page.wait_for_timeout(1500)
    before = view()
    # Parent-era state: the saved private places came from the OLD downsampled endpoint (334 m from the true last fix). Persist exactly that, as the parent's own Roads visit would have.
    page.evaluate("""() => { const ep = [], days = ['2023-11-14','2023-11-15','2023-11-16','2023-11-17']; for (const d of days){ ep.push({lat: 54.0, lon: -2.0, day: d}, {lat: 54.009, lon: -2.0, day: d}); } RoadPrivacy.refreshAuto(ep); }""")
    zs = page.evaluate("RoadPrivacy.info().zones.map(z => [z.lat, z.lon])")
    check(min(metres(z, LAST) for z in zs) > 250 and any(metres(z, STALE) < 60 for z in zs), "F1 setup: the saved (parent-era) private places sit 334 m from the true last fix, outside their own 250 m radius")
    # Pre-resolve the dashboard: then clear it, so the export is the FIRST thing that touches Roads data after 'the upgrade'
    page.click('nav button[data-p="car"]')
    page.evaluate("window.confirm = () => true; window.__exports = []; RR.exportTrips([7001], 'up')"); wait(page, "(window.__exports || []).length >= 2")
    ex = page.evaluate("window.__exports"); cs = next(e for e in ex if e["name"].endswith(".csv"))["text"].strip().split("\n"); js = json.loads(next(e for e in ex if e["name"].endswith(".json"))["text"])
    hd = cs[0].split(","); li, lo = hd.index("lat"), hd.index("lon")
    csv_pts = [(float(c[li]), float(c[lo])) for c in (l.split(",") for l in cs[1:]) if c[li] not in ("", "null")]
    json_pts = [(r["lat"], r["lon"]) for t in js["trips"] for r in t["rows"] if r.get("lat") is not None]
    nc = [p for p in csv_pts if metres(p, LAST) <= 250]; nj = [p for p in json_pts if metres(p, LAST) <= 250]
    check(not nc and not nj, f"F1: the FIRST export after the upgrade has no endpoint row within the zone of the true last fix (CSV {len(nc)}, JSON {len(nj)} inside; no Roads visit)")
    check(len(csv_pts) >= 18 and len(json_pts) == len(csv_pts), f"F1 control: the rest of the journeys is still exported ({len(csv_pts)} CSV rows with GPS, {len(json_pts)} JSON)")
    zs2 = page.evaluate("RoadPrivacy.info().zones.map(z => [z.lat, z.lon])")
    check(min(metres(z, LAST) for z in zs2) <= 60, "F1: the private places were refreshed to the true endpoints by the export itself")
    # Roads view unchanged after the refreshZones split
    page.click('nav button[data-p="roads"]'); wait(page, "document.querySelector('#roads-count').textContent === '5'"); page.wait_for_timeout(1500)
    after = view()
    check(after["count"] == before["count"] and after["ctx"] == before["ctx"] and after["dist"] == before["dist"] and after["map"] and after["zones"] == before["zones"] and after["zones"] > 0,
          f"F1: the Roads view is unchanged after the split (journeys {after['count']}, '{after['ctx'][:40]}...', zones {after['zones']}, map present)")
    check(not page.errors, "F1: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

with app() as page:
    # F3: Codex's [1,1,0] at +0.1 s, then a NEWER reply [0,0,0] at +2.1 s that withdraws status support; rows from +3 s on must not carry regen
    r = page.evaluate("""() => { const S = Math.floor(Date.now() / 1000) - 20, t0 = S * 1000 + 100; latest.rpm = 1500; latest.speed = 50; for (const k of ['regen','regenCar','regenLearn']) delete readHist[k];
      dpf.flag8B = true; dpf.at8B = t0; dpfUpdate(0.001);
      const during = regenAt(S + 1);
      dpf.flag8B = null; dpf.at8B = t0 + 2000; dpfUpdate(0.001);
      return {during, afterWithdrawal: [regenAt(S + 2), regenAt(S + 3), regenAt(S + 5)]}; }""")
    check(r["during"] == 1, f"F3 control: while the car's status says regen the row carries it ({r['during']})")
    check(r["afterWithdrawal"] == [None, None, None], f"F3: after a newer 8B reply withdrawing support, rows at +2 s, +3 s and +5 s no longer carry regen ({r['afterWithdrawal']})")
    check(not page.errors, "F3: no JS errors")

# ===================== Gemini review additions (G-A .. G-E) =====================
GPS = {"permission": "granted"}; PERM = ["accelerometer", "gyroscope"]
FOCUS = """(() => { window.__focus = true; window.__vis = 'visible'; document.hasFocus = () => window.__focus;
  Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => window.__vis});
  Object.defineProperty(document, 'hidden', {configurable: true, get: () => window.__vis === 'hidden'}); })()"""
def start(page):
    page.evaluate(FOCUS); page.click('nav button[data-p="car"]'); page.click("#btnRoad")
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('trip running')")

# G-A: the motion banner must never take taps from Stop or the status line
with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    start(page); wait(page, "RR.rowsThisTrip >= 3")
    page.evaluate("__motion.running = false; window.__focus = false; RR.diag.lastGood = Date.now() - 10000")
    try: wait(page, "document.getElementById('motionBar').classList.contains('show')", 8000); real = True
    except Exception: page.evaluate("document.getElementById('motionBar').classList.add('show')"); real = False
    hit = page.evaluate("""() => { const out = {}; for (const id of ['btnStop', 'status']) { const e = document.getElementById(id), r = e.getBoundingClientRect(); const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        out[id] = {ok: !!t && (t === e || e.contains(t)), top: t ? (t.id || t.tagName) : null, shown: r.width > 0 && r.height > 0}; } return out; }""")
    check(hit["btnStop"]["shown"] and hit["btnStop"]["ok"], f"G-A: with the motion banner visible ({'real' if real else 'forced'}) a tap on #btnStop reaches it (top element: {hit['btnStop']['top']})")
    check(hit["status"]["shown"] and hit["status"]["ok"], f"G-A: with the banner visible a tap on #status reaches it (top element: {hit['status']['top']})")

# G-B (live recorder): a coarse fix (acc above 35 m) never enters the recorder's fix history, so no road row carries it; a fine one does
with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    start(page); wait(page, "RR.rowsThisTrip >= 2")
    r = page.evaluate("""() => { const fix = a => onFix({coords: {latitude: 54.0713, longitude: -1.9321, accuracy: a, altitude: null, altitudeAccuracy: null, speed: null, heading: null}});
      const n0 = fixHist.length; fix(500); const n1 = fixHist.length; fix(5); const n2 = fixHist.length; return {n0, n1, n2}; }""")
    check(r["n1"] == r["n0"] and r["n2"] == r["n0"] + 1, f"G-B: a coarse fix (500 m) is NOT stored for road rows; a fine fix (5 m) is ({r})")

# G-B (zones): early coarse start and a trailing coarse fix 900 m away must not set or move a private place
with app() as page:
    csv = page.evaluate("""() => {
      const base = {speed: 50, rpm: 1500, coolant: 85, n: 50, vRms: .5, vPp: 1, jerkMax: 5, rollRms: 3, pitchRms: 3, yawRms: 1, gx: 0, gy: 0, gz: 9.8, touched: false};
      const trips = Array.from({length: 4}, (_, d) => { const t0 = 1700000000000 + d * 86400000, rows = [];
        rows.push({...base, t: t0 - 1000, lat: 53.9965, lon: -2.0, acc: 80});                       // early COARSE start, 390 m before the first fine fix
        for (let i = 0; i < 40; i++) rows.push({...base, t: t0 + i * 1000, lat: 54 + i * 0.0001, lon: -2.0, acc: 6});
        rows.push({...base, t: t0 + 41000, lat: 54.012, lon: -2.0, acc: 400});                      // trailing COARSE fix 900 m past the last fine fix
        return {id: d + 1, rows}; });
      return RR.csvOf(trips); }""")
    page.click('nav button[data-p="roads"]'); page.set_input_files("#roads-csv", {"name": "coarse.csv", "mimeType": "text/csv", "buffer": csv.encode()})
    wait(page, "document.querySelector('#roads-count').textContent === '4'"); wait(page, "RoadPrivacy.info().zones.length > 0"); page.wait_for_timeout(800)
    zs = page.evaluate("RoadPrivacy.info().zones.map(z => [z.lat, z.lon])")
    near = lambda p, d: any(metres(z, p) <= d for z in zs)
    check(near((54.0, -2.0), 60) and near((54.0039, -2.0), 60), f"G-B: private places sit on the first and last FINE fixes ({len(zs)} places)")
    check(not near((53.9965, -2.0), 100) and not near((54.012, -2.0), 100), "G-B: no private place is centred on the coarse start or the trailing coarse fix")
    check(not page.errors, "G-B: no JS errors")

# G-C: null-only events (D.last fresh, D.lastGood stale) must not suppress the re-attach after focus returns, nor the 'no events' log
with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    start(page); wait(page, "RR.rowsThisTrip >= 3")
    page.evaluate("__motion.running = false"); page.wait_for_timeout(300)
    page.evaluate("""() => { window.__adds = 0; const add = window.addEventListener.bind(window); window.addEventListener = (t, ...a) => { if (t === 'devicemotion') window.__adds++; return add(t, ...a); };
      RR.diag.lastGood = Date.now() - 10000; window.__nulls = setInterval(() => { RR.diag.last = Date.now(); }, 200); RR.diag.silent = false; window.__focus = true; RR.focusBack(); }""")   # a steady stream of null-only events
    page.wait_for_timeout(3500)
    relog = page.evaluate("JSON.parse(localStorage.getItem('kobd_motionLog') || '[]').filter(e => e.m.includes('no events 3 s after focus returned')).length")
    check(page.evaluate("window.__adds") >= 1 and relog >= 1, f"G-C: focusBack() re-attaches the listener when only null events arrived ({page.evaluate('window.__adds')} re-attach, {relog} log line)")
    page.evaluate("RR.diag.lastGood = Date.now() - 10000; RR.diag.silent = false"); page.wait_for_timeout(2500); page.evaluate("clearInterval(window.__nulls)")
    check(page.evaluate("RR.diag.silent") is True, "G-C: diag() notices the silence when only null events arrive")

# G-E: hiding the page writes the rows already completed; the trip stays open
with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    start(page); wait(page, "RR.rowsThisTrip >= 9")        # fix-up 4: only rows already past the 2 s touch window are written on hide, so wait for more rows
    stored = lambda: page.evaluate("RR.trips().then(t => t.reduce((a, x) => a + (x.n || 0), 0))")
    n0 = stored()
    page.evaluate("window.__vis = 'hidden'; document.dispatchEvent(new Event('visibilitychange'))"); page.wait_for_timeout(1500)
    n1 = stored(); st = page.evaluate("({running, open: tripOpen, status: document.getElementById('status').textContent})")
    check(n1 > n0 and n1 >= 4, f"G-E: rows already completed are written when the page is hidden (stored {n0} -> {n1})")
    check(st["running"] and st["open"], f"G-E: the trip is still open and running after the write ({st['status'][:40]})")
    page.evaluate("window.__vis = 'visible'; document.dispatchEvent(new Event('visibilitychange'))"); page.wait_for_timeout(2500)
    check(page.evaluate("RR.rowsThisTrip") > n1 - 1 and not page.errors, "G-E: recording carries on after the page is visible again, no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))
print("RESULT", "ALL OK" if not FAILS else f"{len(FAILS)} FAILED"); import sys; sys.exit(1 if FAILS else 0)
