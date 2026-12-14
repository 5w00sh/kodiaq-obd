"""v6.7.5-diag.3 fix-up 2 (Codex re-review of a993d5f). Each block encodes one of Codex's failing counterexamples; every block FAILED on a993d5f.
P1 endpoint zones use the TRUE last valid GPS fix, P2 gpsStop() clears the fix history, T1 a reading stamped exactly on a second boundary belongs to the NEXT second (also the road name),
T2 more than 2 pending seconds is a stall, T3 the regen flag ages from the 8B reading's own time. Synthetic coordinates only (fictional round numbers)."""
import json, math, sys
import os
os.environ.setdefault('KEEP_GOING', '1')      # report every failing check, not just the first
from common import app, check, FAILS

GPS = {"permission": "granted"}; PERM = ["accelerometer", "gyroscope"]
FOCUS = """(() => { window.__focus = true; window.__vis = 'visible'; document.hasFocus = () => window.__focus;
  Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => window.__vis});
  Object.defineProperty(document, 'hidden', {configurable: true, get: () => window.__vis === 'hidden'}); })()"""
ROWS = "RR.flush(true).then(()=>RR.trips()).then(async t => { const o = []; for (const x of t) o.push(...await RR.rows(x.id)); return o.sort((a, b) => a.t - b.t); })"
wait = lambda page, e, t=60000: page.wait_for_function(e, timeout=t)
def start(page):
    page.evaluate(FOCUS); page.click('nav button[data-p="car"]'); page.click("#btnRoad")
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('trip running')")
def metres(a, b): return math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])))

# ---------- P1: the endpoint zone is the TRUE last valid GPS fix, not a downsampled path point ----------
# Codex: eight valid fixes five seconds apart on gap rows, then a row with no GPS. The old outline kept fix 5 as its end (downsampling), so the zone was 334 m from the real last fix and that fix was exported.
LAST = (54.012, -2.0)
with app() as page:
    csv = page.evaluate("""() => {
      const row = (i, t0) => { const m = i < 40, k = i - 39, last = i === 48;
        return {t: t0 + (m ? i * 1000 : 39000 + 5000 * k), lat: last ? null : m ? 54 + i * 0.0001 : 54.004 + k * 0.001, lon: last ? null : -2, acc: last ? null : 5, speed: 50, rpm: 1500, coolant: 85, n: m ? 50 : 0, vRms: m ? 0.6 : null, vPp: m ? 2 : null, jerkMax: m ? 5 : null,
          rollRms: m ? 3 : null, pitchRms: m ? 3 : null, yawRms: m ? 1 : null, gx: m ? 0 : null, gy: m ? 0 : null, gz: m ? 9.8 : null, touched: !m}; };
      const trips = Array.from({length: 4}, (_, d) => ({id: d + 1, rows: Array.from({length: 49}, (_, i) => row(i, 1700000000000 + d * 86400000))}));
      return RR.csvOf(trips); }""")
    page.click('nav button[data-p="roads"]'); page.set_input_files("#roads-csv", {"name": "tail.csv", "mimeType": "text/csv", "buffer": csv.encode()})
    wait(page, "document.querySelector('#roads-count').textContent === '4'"); wait(page, "RoadPrivacy.info().zones.length > 0")
    zs = page.evaluate("RoadPrivacy.info().zones.map(z => [z.lat, z.lon])")
    d_last = min(metres(z, LAST) for z in zs)
    check(d_last <= 60, f"P1: a private place is centred on the TRUE last valid GPS fix (nearest zone centre is {round(d_last)} m from it)")
    page.evaluate("""async () => { const t0 = Date.now() - 3600000, out = [];
      for (let i = 0; i < 40; i++) out.push({t: t0 + i * 1000, lat: 54 + i * 0.0001, lon: -2, acc: 5, speed: 50, rpm: 1500, n: 50, vRms: .5, vPp: 1, jerkMax: 5, rollRms: 1, pitchRms: 1, yawRms: 1, gx: 0, gy: 0, gz: 9.8, touched: false});
      for (let k = 1; k <= 8; k++) out.push({t: t0 + 39000 + 5000 * k, lat: 54.004 + k * 0.001, lon: -2, acc: 5, speed: 50, rpm: 1500, n: 0, vRms: null, vPp: null, jerkMax: null, rollRms: null, pitchRms: null, yawRms: null, gx: null, gy: null, gz: null, touched: true, motion: 'unavailable', reason: 'unfocused'});
      out.push({t: t0 + 39000 + 45000, lat: null, lon: null, acc: null, speed: 50, rpm: 1500, n: 0, vRms: null, vPp: null, jerkMax: null, rollRms: null, pitchRms: null, yawRms: null, gx: null, gy: null, gz: null, touched: true, motion: 'unavailable', reason: 'unfocused'});
      await RR.put(7001, t0, out); }""")
    page.evaluate("window.confirm = () => true; window.__exports = []; RR.exportTrips([7001])"); wait(page, "(window.__exports || []).length >= 2")
    ex = page.evaluate("window.__exports"); cs = next(e for e in ex if e["name"].endswith(".csv"))["text"].strip().split("\n"); js = json.loads(next(e for e in ex if e["name"].endswith(".json"))["text"])
    hd = cs[0].split(","); li, lo = hd.index("lat"), hd.index("lon")
    csv_pts = [(float(c[li]), float(c[lo])) for c in (l.split(",") for l in cs[1:]) if c[li] not in ("", "null")]
    json_pts = [(r["lat"], r["lon"]) for t in js["trips"] for r in t["rows"] if r.get("lat") is not None]
    near_csv = [p for p in csv_pts if metres(p, LAST) <= 250]; near_json = [p for p in json_pts if metres(p, LAST) <= 250]
    check(not near_csv, f"P1: the exported CSV has no coordinate within the zone (250 m) of the true last fix ({len(near_csv)} inside; a993d5f kept fixes 6-8)")
    check(not near_json, f"P1: the exported JSON has no coordinate within the zone of the true last fix ({len(near_json)} inside)")
    check(len(csv_pts) >= 18 and len(json_pts) == len(csv_pts), f"P1 control: the export still holds the rest of the journey ({len(csv_pts)} CSV rows with GPS, {len(json_pts)} in JSON)")
    check(not page.errors, "P1: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

# ---------- P2: gpsStop() clears the fix history ----------
with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    start(page); wait(page, "RR.rowsThisTrip >= 4")
    page.evaluate("__motion.running = false"); page.wait_for_timeout(3000)
    stop = page.evaluate("""() => { onFix({coords: {latitude: 54.0713, longitude: -1.9321, accuracy: 5, altitude: null, altitudeAccuracy: null, speed: null, heading: null}}); const had = fixHist.length; gpsStop(); return {t: Date.now(), had, after: fixHist.length, fix: G.fix}; }""")
    page.wait_for_timeout(9000); rows = page.evaluate(ROWS); after = [r for r in rows if r["t"] >= stop["t"]]
    carried = [r for r in after if r.get("lat") is not None]
    check(stop["had"] > 0 and stop["after"] == 0 and stop["fix"] is None, f"P2: gpsStop() empties the fix history ({stop['had']} -> {stop['after']}) as well as G.fix")
    check(len(after) >= 4 and not carried, f"P2: no row for a second after Stop carries a coordinate ({len(carried)} of {len(after)} do)")
    check(not page.errors, "P2: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

# ---------- T1: a reading stamped exactly on a second boundary belongs to the NEXT second ----------
with app() as page:
    r = page.evaluate("""() => { const S = 1700000000, end = (S + 1) * 1000;
      readHist.k = [[end - 2000, 10], [end, 99]]; fixHist.length = 0; fixHist.push({t: end - 2000, lat: 1}, {t: end, lat: 2});
      return {a: readAt('k', S, 5000), b: readAt('k', S + 1, 5000), c: (fixAt(S, 5000) || {}).lat, d: (fixAt(S + 1, 5000) || {}).lat}; }""")
    check(r["a"] == 10 and r["b"] == 99, f"T1: a reading at exactly +1.000 s is in second +1, not +0 {r['a'], r['b']}")
    check(r["c"] == 1 and r["d"] == 2, f"T1: a GPS fix at exactly +1.000 s is in second +1, not +0 {r['c'], r['d']}")
with app(motion={"rate": 50}, permissions=PERM) as page:
    start(page); wait(page, "RR.rowsThisTrip >= 4"); page.evaluate("__motion.running = false")
    page.evaluate("window.__fx = setInterval(() => noteFix({t: Date.now(), lat: 54.1, lon: -2.1, acc: 5}), 300)"); page.wait_for_timeout(2500)
    s0 = page.evaluate("""async () => { while (Date.now() % 1000 < 150 || Date.now() % 1000 > 350); G.roadName = 'Zed Lane'; return Math.floor(Date.now() / 1000); }""")
    page.wait_for_timeout(7000); rows = page.evaluate(ROWS)
    early = [r["t"] for r in rows if r["t"] < s0 * 1000 and r.get("roadName") == "Zed Lane"]; later = [r for r in rows if r["t"] >= (s0 + 1) * 1000 and r.get("roadName") == "Zed Lane"]
    check(not early, f"T1: a road name first supplied during second S0 is in no row BEFORE S0 ({len(early)} earlier rows carry it; a993d5f read the current name)")
    check(len(later) >= 2, f"T1 control: the rows after S0 do carry it ({len(later)})")
    check(not page.errors, "T1: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

# ---------- T2: the stall rule: more than 2 pending seconds is a stall (a pause of 3 s or longer between beats) ----------
def gaps(rows): return max((b["t"] - a["t"] for a, b in zip(rows, rows[1:])), default=0)
# The freeze starts right after a row appears (= right after a beat, in the first 900 ms of a second) and lasts `ms` after that beat, so the next beat finds exactly floor(ms/1000) pending seconds.
FREEZE = """async (ms) => { let n = RR.rowsThisTrip; for (;;) { await new Promise(r => setTimeout(r, 4)); if (RR.rowsThisTrip !== n) { n = RR.rowsThisTrip; if (Date.now() % 1000 < 800) break; } }
  const t0 = Date.now(); while (Date.now() < t0 + ms); return t0; }"""
for ms, stalled, label in ((3050, True, "3 pending seconds (a pause of 3 s between beats)"), (2050, False, "2 pending seconds")):
    with app(motion={"rate": 50}, permissions=PERM) as page:
        start(page); wait(page, "RR.rowsThisTrip >= 5"); page.evaluate("__motion.running = false"); page.wait_for_timeout(4000)
        page.evaluate(FREEZE, ms); page.wait_for_timeout(5000)
        rows = page.evaluate(ROWS); g = gaps(rows); log = page.evaluate("document.getElementById('log').textContent")
        if stalled: check(g >= 3000 and "recorder stalled" in log, f"T2: {label} is a stall: the skipped seconds are not written (largest gap in t {g} ms) and it is logged")
        else: check(g <= 2000 and "recorder stalled" not in log, f"T2 control: {label} are written second by second (largest gap {g} ms, no stall logged)")
        check(not page.errors, f"T2 {ms}: no JS errors")

# ---------- T3: the regen flag ages from the 8B reading's own time (30 s), not from the evaluation time ----------
with app(motion={"rate": 50}, permissions=PERM) as page:
    start(page); wait(page, "RR.rowsThisTrip >= 4"); page.evaluate("__motion.running = false")
    ev = page.evaluate("""() => { supportedPids.delete('8B'); delete readHist.regen; delete readHist.regenCar; delete readHist.regenLearn; const orig = dpfUpdate;   // (the mock's own live 8B readings are newer than the one staged here)
       dpf.flag8B = true; dpf.at8B = Date.now() - 27000; latest.rpm = 1500; orig(0.0003); dpfUpdate = () => {};
      return {at: dpf.at8B, eval: Date.now(), active: dpf.active}; }""")
    page.wait_for_timeout(9000); rows = page.evaluate(ROWS)
    old = [r["t"] for r in rows if r["t"] + 1000 - ev["at"] > 30000 and r["t"] + 1000 > ev["eval"] and r.get("regen") == 1]
    live = [r for r in rows if r["t"] + 1000 > ev["eval"] and r["t"] + 1000 - ev["at"] <= 30000 and r.get("regen") == 1]
    check(ev["active"], "T3 setup: the evaluation made the regen flag active")
    check(not old, f"T3: no row ending more than 30 s after the 8B reading carries regen ({len(old)} do; a993d5f aged it from the evaluation time)")
    check(len(live) >= 1, f"T3 control: rows ending within 30 s of the reading do carry regen ({len(live)})")
    check(not page.errors, "T3: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))
# ---------- P1 (cache): a cached model-2 profile (a993d5f's outline, downsampled end) is recomputed ----------
with app() as page:
    csv = page.evaluate("""() => { const rows = Array.from({length: 49}, (_, i) => { const m = i < 40, k = i - 39, last = i === 48;
        return {t: 1700000000000 + (m ? i * 1000 : 39000 + 5000 * k), lat: last ? null : m ? 54 + i * 0.0001 : 54.004 + k * 0.001, lon: last ? null : -2, acc: last ? null : 5, speed: 50, rpm: 1500, n: m ? 50 : 0, vRms: m ? 0.6 : null, vPp: m ? 2 : null, jerkMax: m ? 5 : null, rollRms: m ? 3 : null, pitchRms: m ? 3 : null, yawRms: m ? 1 : null, gx: m ? 0 : null, gy: m ? 0 : null, gz: m ? 9.8 : null, touched: !m}; });
      return RR.csvOf([{id: 1, rows}]); }""")
    page.click('nav button[data-p="roads"]'); page.set_input_files("#roads-csv", {"name": "one.csv", "mimeType": "text/csv", "buffer": csv.encode()}); wait(page, "document.querySelector('#roads-count').textContent === '1'")
    r = page.evaluate("""async () => { const meta = (await RoadStore.catalogue()).recordings[0], calc = (i, rs, all) => RoadModel.profile(i, rs, all), fresh = await RoadStore.profile(meta, calc);
      const old = {...fresh, model: 2, paths: fresh.paths.map(p => p.slice(0, -1))};        // what model 2 stored: the downsampled end
      await RoadStore.transaction('profiles', 'readwrite', s => { s('profiles').put(old); });
      const again = await RoadStore.profile(meta, calc), last = a => a.paths.at(-1).at(-1);
      return {model: RoadModel.PROFILE_MODEL, again: again.model, oldEnd: last(old)[0], newEnd: last(again)[0]}; }""")
    check(r["model"] == 5 and r["again"] == 5 and abs(r["newEnd"] - 54.012) < 1e-6 and r["oldEnd"] < 54.012, f"P1 cache: a cached model-2 profile is recomputed and its outline ends on the true last fix {r}")
    check(not page.errors, "P1 cache: no JS errors")
print("RESULT", "ALL OK" if not FAILS else f"{len(FAILS)} FAILED"); sys.exit(1 if FAILS else 0)
