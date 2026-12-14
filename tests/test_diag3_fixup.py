"""v6.7.5-diag.3 fix-up (Codex review F1-F4): a row never holds a value received after its second, the banner counts only real motion samples,
route endpoints come from every GPS row (gap rows too), and a cached profile from the previous algorithm is recomputed. Synthetic coordinates only."""
import json
from common import app, check

GPS = {"permission": "granted"}; PERM = ["accelerometer", "gyroscope"]
FOCUS = """(() => { window.__focus = true; window.__vis = 'visible'; document.hasFocus = () => window.__focus;
  Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => window.__vis});
  Object.defineProperty(document, 'hidden', {configurable: true, get: () => window.__vis === 'hidden'}); })()"""
ROWS = "RR.flush(true).then(()=>RR.trips()).then(async t => { const o = []; for (const x of t) o.push(...await RR.rows(x.id)); return o.sort((a, b) => a.t - b.t); })"
wait = lambda page, e, t=60000: page.wait_for_function(e, timeout=t)

def start(page):
    page.evaluate(FOCUS); page.click('nav button[data-p="car"]'); page.click("#btnRoad")
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('trip running')")

# ---------- F1: readAt / fixAt are pure functions of receive time ----------
with app() as page:
    r = page.evaluate("""() => {
      const S = 1700000000, end = (S + 1) * 1000;
      readHist.t1 = [[end - 3000, 10], [end + 500, 99]];            // a reading 3 s before the end of S, and one 0.5 s AFTER it
      readHist.t2 = [[end - 6000, 7]];                              // too old for a 5 s window
      readHist.t3 = [[end + 100, 5]];                               // only a later reading exists
      readHist.t4 = [[end - 12000, 3]];                             // 12 s old: only the 15 s window (coolant) accepts it
      fixHist.length = 0; fixHist.push({t: end - 2000, lat: 1}, {t: end + 800, lat: 2});
      return {a: readAt('t1', S, 5000), b: readAt('t1', S + 1, 5000), c: readAt('t2', S, 5000), d: readAt('t3', S, 5000), e: readAt('t4', S, 5000), f: readAt('t4', S, COOLANT_FRESH_MS),
              g: readAt('nothing', S, 5000), fx1: (fixAt(S, 5000) || {}).lat, fx2: (fixAt(S + 1, 5000) || {}).lat, fx3: fixAt(S - 20, 5000)};
    }""")
    check(r["a"] == 10 and r["b"] == 99, f"a second keeps the newest reading received by its end; the later one goes to the next second {r['a'], r['b']}")
    check(r["c"] is None and r["d"] is None and r["g"] is None, "older than the window, received later, or never read: empty")
    check(r["e"] is None and r["f"] == 3, "coolant's 15 s window is the only exception (12 s old: 5 s window empty, 15 s window accepts)")
    check(r["fx1"] == 1 and r["fx2"] == 2 and r["fx3"] is None, f"GPS fixes follow the same rule {r['fx1'], r['fx2'], r['fx3']}")
    check(not page.errors, "F1 unit: no JS errors")

# ---------- F1: a 12 s page freeze: no value is written into a second before it was received; stalled seconds are not backfilled ----------
with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    start(page); wait(page, "RR.rowsThisTrip >= 8")
    f0 = page.evaluate("Date.now()")
    page.evaluate("(() => { const e = Date.now() + 12000; while (Date.now() < e); })()")
    f1 = page.evaluate("Date.now()"); page.wait_for_timeout(9000)
    rows = page.evaluate(ROWS); hist = page.evaluate("JSON.parse(JSON.stringify(readHist))"); fixes = page.evaluate("fixHist.map(f => ({t: f.t, lat: +f.lat.toFixed(6), lon: +f.lon.toFixed(6)}))")
    inside = [r for r in rows if f0 + 3000 <= r["t"] <= f1 - 3000]
    check(len(inside) == 0, f"{len(inside)} rows inside the stalled interval (none expected: the seconds are not invented)")
    bad, checked = [], 0
    for r in rows:
        end = r["t"] + 1000
        for k, col in (("speed", "speed"), ("rpm", "rpm")):
            if r.get(col) is None: continue
            checked += 1
            src = [(t, v) for t, v in hist.get(k, []) if t < end]                      # received strictly before the end of the second
            if not src or end - src[-1][0] >= 5000 or abs(src[-1][1] - r[col]) >= 0.6: bad.append((r["t"], col))   # the row must hold the NEWEST such reading, within the 5 s window
        if r.get("lat") is not None:
            checked += 1; src = [f for f in fixes if f["t"] < end]
            if not src or end - src[-1]["t"] >= 15000 or (src[-1]["lat"], src[-1]["lon"]) != (r["lat"], r["lon"]): bad.append((r["t"], "gps"))   # and the EXPORTED coordinate is that fix's, not just some fix
    check(checked >= 20 and not bad, f"every speed / rpm / position in a row equals the newest reading received before the end of that second ({checked} values compared, violations: {bad[:3]})")
    check(len({r["t"] for r in rows}) == len(rows), "no second written twice")
    check(not page.errors, "F1 freeze: no JS errors")

# ---------- F1: derived regen flag has an age ----------
with app() as page:
    r = page.evaluate("""() => { const S = 1700000000, end = (S + 1) * 1000; readHist.regenLearn = [[end - 2000, 1]]; const fresh = regenAt(S); readHist.regenLearn = [[end - 9000, 1]]; const old = regenAt(S); delete readHist.regenLearn; readHist.regenCar = [[end - 20000, 1]]; const car = regenAt(S); readHist.regenCar = [[end - 31000, 1]]; return [fresh, old, car, regenAt(S)]; }""")
    check(r == [1, None, 1, None], f"regen: a learned flag counts for 5 s, the car's 8B status for 30 s from its own reading {r}")

# ---------- F2: banner counts only real motion samples ----------
with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    start(page); wait(page, "RR.rowsThisTrip >= 4")
    page.evaluate("__focus = false; window.dispatchEvent(new Event('blur')); __motion.running = false")
    page.evaluate("window.__nul = setInterval(() => { const e = new Event('devicemotion'); e.accelerationIncludingGravity = {x: null, y: null, z: null}; window.dispatchEvent(e); }, 300)")
    page.wait_for_timeout(5500)
    check(page.is_visible("#motionBar"), "focus lost and only null events arrive: the banner is shown (they are not motion)")
    page.evaluate("clearInterval(window.__nul); __motion.running = true; __focus = true; window.dispatchEvent(new Event('focus'))"); page.wait_for_timeout(4000)
    check(not page.is_visible("#motionBar"), "real samples again and focus back: banner gone")
    check(not page.errors, "F2: no JS errors")

# ---------- F3 + F4: gap rows keep the route endpoints; cached model-1 profiles are recomputed ----------
def trip_csv(page, gap_head, gap_tail, days=4, rows_n=120):
    return page.evaluate("""([gh, gt, days, n]) => {
      const row = (i, t0) => { const gap = i < gh || i >= n - gt; return {t: t0 + i * 1000, lat: 54 + i * 0.00012, lon: -2, acc: 5, speed: 50, rpm: 1500, coolant: 85, n: gap ? 0 : 50, vRms: gap ? null : 0.6, vPp: gap ? null : 2, jerkMax: gap ? null : 5,
        rollRms: gap ? null : 3, pitchRms: gap ? null : 3, yawRms: gap ? null : 1, gx: gap ? null : 0, gy: gap ? null : 0, gz: gap ? null : 9.8, touched: gap, motion: gap ? 'unavailable' : undefined, reason: gap ? 'unfocused' : undefined}; };
      const trips = Array.from({length: days}, (_, k) => ({id: k + 1, rows: Array.from({length: n}, (_, i) => row(i, 1700000000000 + k * 86400000))}));
      const lines = RR.csvOf(trips).trim().split('\\n').map(l => l.split(','));
      const keep = lines[0].map((h, i) => h === 'motion' || h === 'reason' ? -1 : i).filter(i => i >= 0);
      return lines.map(l => keep.map(i => l[i]).join(',')).join('\\n') + '\\n';
    }""", [gap_head, gap_tail, days, rows_n])

with app() as page:
    csv = trip_csv(page, 40, 40)
    page.click('nav button[data-p="roads"]'); page.set_input_files("#roads-csv", {"name": "ends.csv", "mimeType": "text/csv", "buffer": csv.encode()})
    wait(page, "document.querySelector('#roads-count').textContent === '4'")
    wait(page, "RoadPrivacy.info().zones.length > 0")
    z = page.evaluate("""() => { const A = [54, -2], B = [54 + 119 * 0.00012, -2], m = (p, q) => Math.hypot((p[0] - q.lat) * 111320, (p[1] - q.lon) * 111320 * Math.cos(54 * Math.PI / 180));
      return RoadPrivacy.info().zones.map(q => ({a: Math.round(m(A, q)), b: Math.round(m(B, q))})); }""")
    check(any(q["a"] < 60 for q in z) and any(q["b"] < 60 for q in z), f"both real endpoints (first and last GPS fix, which are gap rows) are private places: distances to start/end {z}")
    # the export applies the zones: rows near the start are gone from a new recording's export
    page.evaluate("""async () => { const t0 = Date.now() - 3600000; const rows = Array.from({length: 90}, (_, i) => ({t: t0 + i * 1000, lat: 54 + i * 0.00012, lon: -2, acc: 5, speed: 50, rpm: 1500, n: i < 30 ? 0 : 50, vRms: .5, vPp: 1, jerkMax: 5, rollRms: 1, pitchRms: 1, yawRms: 1, gx: 0, gy: 0, gz: 9.8, touched: false}));
      await RR.put(7001, t0, rows); }""")
    page.evaluate("window.confirm = () => true; window.__exports = []; RR.exportTrips(null)"); wait(page, "(window.__exports || []).length >= 2")
    ex = json.loads(page.evaluate("window.__exports")[1]["text"]); rws = [r for t in ex["trips"] for r in t["rows"]]
    near = [r for r in rws if r.get("lat") is not None and abs(r["lat"] - 54) < 0.0009 and abs(r["lon"] + 2) < 0.002]
    check(ex["privacy"]["privatePlacesLeftOut"] > 0 and not near, f"the export leaves out rows near the start place ({len(near)} still inside, {ex['privacy']['privatePlacesLeftOut']} places)")
    check(not page.errors, "F3: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

with app() as page:
    csv = trip_csv(page, 120, 0, days=1)          # an all-gap recording
    page.click('nav button[data-p="roads"]'); page.set_input_files("#roads-csv", {"name": "gap.csv", "mimeType": "text/csv", "buffer": csv.encode()})
    wait(page, "document.querySelector('#roads-count').textContent === '1'")
    r = page.evaluate("""async () => {
      const meta = (await RoadStore.catalogue()).recordings[0], fresh = await RoadStore.profile(meta, (i, rs, all) => RoadModel.profile(i, rs, all));
      const fake = {...fresh, model: 1, segments: Array.from({length: 26}, (_, i) => ({segmentId: 'x' + i, score: 1, used: 5, events: []}))};
      await RoadStore.transaction('profiles', 'readwrite', s => { s('profiles').put(fake); });
      const cached = await RoadStore.transaction('profiles', 'readonly', s => RoadStore.request(s('profiles').get(meta.id)));
      const again = await RoadStore.profile(meta, (i, rs, all) => RoadModel.profile(i, rs, all));
      return {model: RoadModel.PROFILE_MODEL, freshSegs: fresh.segments.length, seeded: cached.model + '/' + cached.segments.length, again: again.model, againSegs: again.segments.length, paths: again.paths.flat().length}; }""")
    check(r["model"] == 4 and r["freshSegs"] == 0 and r["seeded"] == "1/26", f"setup: all-gap recording has no sections; a model-1 profile with 26 sections is seeded {r}")
    check(r["again"] == 4 and r["againSegs"] == 0, f"the cached model-1 profile is recomputed: model {r['again']}, {r['againSegs']} sections")
    check(r["paths"] > 0, "the recomputed profile still has the route outline from the gap rows")
    check(not page.errors, "F4: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))
print("ALL OK")
