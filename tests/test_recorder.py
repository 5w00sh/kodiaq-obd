"""Test 25 (v6.4.0): recorder hardening ported from V2. Mock motion/GPS, synthetic only.
(1) a real impulse stores a raw waveform window (lead-in + tail, raw axes) on its row - never reconstructed; none without an impulse
(2) OSM road names land on rows only when clearly on that way, and never change the measurements
(3) INVARIANT under concurrent flushes: unique contiguous chunk indices, stored rows == trip n. (The old writer also satisfies this; the V2 race the serialised writer fixes was not reproduced in V1, so this is not proof of that fix.)
(4) mount-noise samples dropped by the 5-sample rotation go to the archive, not the bin
(5) explicit delete removes a journey everywhere; 'Delete recent' leaves archived journeys alone."""
from common import app, check, overpass_fixture, LAT0, LON0

def wait(page, expr, t=40000): page.wait_for_function(expr, timeout=t)
def connect(page):
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('Connected')")
GPS = {"permission": "granted"}; PERM = ["accelerometer", "gyroscope"]
named = overpass_fixture()
for el in named["elements"]:
    if el["tags"].get("maxspeed") == "60 mph": el["tags"]["name"] = "Synthetic Lane"
    if el["tags"].get("maxspeed") == "30 mph": el["tags"]["name"] = "Synthetic Close"

with app(motion={"amp": 0.6, "freq": 2}, gps=GPS, permissions=PERM, net={"overpass": named}) as page:
    page.evaluate("__mock.cruise = 72"); page.click('nav button[data-p="car"]'); page.click("#btnRoad"); connect(page)
    wait(page, "document.getElementById('status').textContent.includes('trip running')"); wait(page, "RR.rowsThisTrip >= 8")
    page.evaluate("__motion.spike = 14"); wait(page, "RR.rowsThisTrip >= 14")
    # (3) invariant check: 8 concurrent forced flushes (does not prove the serialised-writer fix, see docstring)
    page.evaluate("Promise.all(Array.from({length: 8}, () => RR.flush(true)))"); page.wait_for_timeout(600)
    tid = page.evaluate("RR.curId()")
    chunks = page.evaluate("RoadStore.all('chunks').then(a => a.filter(c => c.tripId === %d).map(c => [c.i, c.rows.length]))" % tid)
    idx = [c[0] for c in chunks]; total = sum(c[1] for c in chunks)
    meta = page.evaluate("RR.trips().then(t => t.find(x => x.id === %d))" % tid)
    check(len(idx) == len(set(idx)) and sorted(idx) == list(range(len(idx))), f"chunk indices unique and contiguous: {idx}")
    check(total == meta["n"], f"rows stored ({total}) == trip n ({meta['n']}): none lost or doubled")
    rows = page.evaluate("RR.rows(%d)" % tid)
    # (1) waveform
    wf = [r for r in rows if r.get("waveforms")]
    check(len(wf) >= 1, f"{len(wf)} row(s) carry a waveform window (spike injected, rest of the drive has none)")
    check(len(wf) <= 3, "waveforms only around impulses, not on every row")
    w = wf[0]["waveforms"][0]; ts = [s[0] for s in w["samples"]]
    check(w["cols"] == ["epochMs", "ax", "ay", "az"], f"raw device axes columns {w['cols']}")
    check(min(ts) < w["t"] - 100 and max(ts) > w["t"] + 100, f"lead-in and tail around the trigger ({min(ts) - w['t']} .. {max(ts) - w['t']} ms)")
    check(max(s[3] for s in w["samples"]) > 20, f"the impulse is in the raw az samples (max {max(s[3] for s in w['samples']):.1f} m/s^2, gravity included)")
    check(all(not r.get("waveforms") for r in rows[:4]), "no waveform before any impulse")
    # (2) names
    nm = [r for r in rows if r.get("roadName")]
    check(len(nm) >= 3 and all(r["roadName"] in ("Synthetic Lane", "Synthetic Close") for r in nm), f"{len(nm)} rows carry a road name from the OSM tile: {sorted(set(r['roadName'] for r in nm))}")
    check(all(r["vRms"] is not None and r["n"] > 0 for r in rows[2:]), "measurements untouched by naming")
    check(not page.errors, "recorder: no JS errors " + str(page.errors))

# (4) noise rotation archives
with app(motion={"amp": 0.2, "freq": 11}, gps=GPS, permissions=PERM) as page:
    page.evaluate("RR.on = true; store.set('roadMap', true); RR.noiseMs = 2500; RR.noiseSettle = 1; __mock.cruise = 0"); connect(page)
    page.evaluate("setInterval(() => { if (RR.noiseDone) RR.noiseDone = false; }, 300)")
    wait(page, "RoadStore.all('archivedNoise').then(a => { window.__an = a.length; return true; }) && window.__an >= 1", 110000)
    live = page.evaluate("RoadStore.all('noise').then(a => a.length)"); arch = page.evaluate("RoadStore.all('archivedNoise').then(a => a.map(x => x.id))")
    ids = page.evaluate("Promise.all([RoadStore.all('noise'), RoadStore.all('archivedNoise')]).then(([a, b]) => [...a, ...b].map(x => x.id))")
    check(live <= 5 and len(arch) >= 1, f"{live} live noise samples (max 5), {len(arch)} archived")
    check(len(ids) == len(set(ids)), "no noise sample exists twice")
    check(not page.errors, "noise: no JS errors " + str(page.errors))

# (5) delete semantics
with app(mock=False) as page:
    page.evaluate("""async () => { const rows = n => Array.from({length: n}, (_, i) => ({t: 1750000000000 + i * 1000, lat: 54.05, lon: -1.91, acc: 5, speed: 50, n: 50, vRms: 0.5}));
      RR.CAP = 190 * 100; await RR.put(21, 1750000000000, rows(60)); await RR.put(22, 1760000000000, rows(60)); await RR.put(23, 1770000000000, rows(60)); }""")
    live = page.evaluate("RR.trips().then(t => t.map(x => x.id))"); cat = page.evaluate("RoadStore.catalogue().then(c => c.recordings.map(x => x.id).sort())")
    check(cat == [21, 22, 23] and 21 not in live, f"journey 21 archived by the cap (live {live}, all {cat})")
    page.evaluate("RR.CAP = 1e12")
    page.evaluate("RR.clearAll()"); page.wait_for_timeout(400)
    check(page.evaluate("RR.trips().then(t => t.length)") == 0 and len(page.evaluate("RoadStore.readRows(21)")) == 60, "'Delete recent' clears the live list and leaves archived journeys")
    page.evaluate("RR.del(21)"); page.wait_for_timeout(300)
    check(page.evaluate("RoadStore.readRows(21)") == [] and page.evaluate("RoadStore.catalogue().then(c => c.recordings.some(x => x.id === 21))") is False, "explicit delete removes the archived journey too")
    check(len(page.evaluate("RoadStore.readRows(22)")) == 60, "other journeys keep their rows")
    check(not page.errors, "delete: no JS errors " + str(page.errors))
