"""v6.7.5-diag.3: rows without motion data, focus/visibility log, re-attach only when focused, banner, counted repeats, combined supported PIDs.
Headless Chromium cannot take focus away from a page, so focus and visibility are overridden and the events dispatched. The phone is still the real check."""
import json
from common import app, check

GPS = {"permission": "granted"}; PERM = ["accelerometer", "gyroscope"]
FOCUS = """(() => { window.__focus = true; window.__vis = 'visible';
  document.hasFocus = () => window.__focus;
  Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => window.__vis});
  Object.defineProperty(document, 'hidden', {configurable: true, get: () => window.__vis === 'hidden'}); })()"""
BLUR = "__focus = false; window.dispatchEvent(new Event('blur')); __motion.running = false"
FOCUS_BACK = "__focus = true; window.dispatchEvent(new Event('focus'))"
HIDE = "__focus = false; __vis = 'hidden'; document.dispatchEvent(new Event('visibilitychange')); __motion.running = false"
SHOW = "__vis = 'visible'; __focus = true; document.dispatchEvent(new Event('visibilitychange'))"
LOG = "JSON.parse(localStorage.getItem('kobd_motionLog') || '[]')"
mlog = lambda page: [x["m"] for x in page.evaluate(LOG)]
ROWS = "RR.flush(true).then(()=>RR.trips()).then(async t => { const o = []; for (const x of t) o.push(...await RR.rows(x.id)); return o.sort((a, b) => a.t - b.t); })"
wait = lambda page, e, t=40000: page.wait_for_function(e, timeout=t)

def start(page):
    page.evaluate(FOCUS); page.click('nav button[data-p="car"]'); page.click("#btnRoad")
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('trip running')")

banner = lambda page: page.is_visible("#motionBar")

# ---------- visible but unfocused, then focus returns ----------
with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    start(page); wait(page, "RR.rowsThisTrip >= 4")
    check(not banner(page), "focused: no banner")
    page.evaluate(BLUR); t0 = page.evaluate("Date.now()"); page.wait_for_timeout(22000)
    check(banner(page) and page.inner_text("#motionBar") == "Motion not recording: app not in focus", "unfocused: banner shown with the agreed text")
    box = page.evaluate("(() => { const b = document.getElementById('motionBar').getBoundingClientRect(), h = document.querySelector('header').getBoundingClientRect(); return [b.bottom, h.bottom]; })()")
    check(box[0] <= box[1] + 1, f"banner covers only the header, no tile moves ({box})")
    rows = page.evaluate(ROWS); gap = [r for r in rows if r.get("motion") == "unavailable"]
    check(len(gap) >= 15 and all(r["reason"] == "unfocused" and r["n"] == 0 and r["vRms"] is None and r["gx"] is None for r in gap), f"{len(gap)} rows without motion, reason unfocused, motion values empty")
    check(all(r["speed"] is not None and r["rpm"] is not None and r["lat"] is not None for r in gap[-10:]), "OBD speed / rpm and GPS position kept")
    ts = [r["t"] for r in rows]; check(len(ts) == len(set(ts)), "no second written twice")
    check(not any("re-attaching" in m for m in mlog(page)), "no re-attach while unfocused (15 s timer passed)")
    lost = [m for m in mlog(page) if m.startswith("Page: focus lost")]
    check(len(lost) == 1 and "unfocused" in lost[0], f"loss logged once: {lost}")
    page.evaluate("__motion.running = true; " + FOCUS_BACK); page.wait_for_timeout(5000)
    check(not banner(page), "focus back: banner gone")
    back = [m for m in mlog(page) if m.startswith("Page: focus recovered after")]
    check(len(back) == 1 and "was unfocused" in back[0] and " s " in back[0], f"recovery logged once with the duration: {back}")
    check(not any("after focus returned" in m for m in mlog(page)), "events resumed by themselves: no re-attach")
    rows = page.evaluate(ROWS)
    check([r for r in rows if not r.get("motion")][-1]["t"] > gap[-1]["t"], "motion rows resume")
    ts = [r["t"] for r in rows]; check(len(ts) == len(set(ts)), "still no duplicate seconds")
    page.evaluate("__focus = false; window.dispatchEvent(new Event('blur')); __motion.running = false"); page.wait_for_timeout(1000)
    page.evaluate(FOCUS_BACK); page.wait_for_timeout(4500)
    check(sum("after focus returned: re-attaching" in m for m in mlog(page)) == 1, "no events 3 s after focus returns: one re-attach")
    page.click("#btnStop"); page.wait_for_timeout(1500)
    check(not banner(page), "Stop: no banner")
    check(not page.errors, "no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

# ---------- never focused (blur before the listener, as on 10 Dec), then hidden ----------
with app(motion={"rate": 50, "running": False}, gps=GPS, permissions=PERM) as page:
    page.evaluate(FOCUS); page.click('nav button[data-p="car"]'); page.click("#btnRoad")
    page.evaluate("__focus = false"); page.evaluate("document.getElementById('btnConnect').click()")      # no blur event at all
    wait(page, "RR.rowsThisTrip >= 4")
    rows = page.evaluate(ROWS)
    check(rows and all(r["reason"] == "unfocused" for r in rows), "no motion from the start: a trip is still saved, reason unfocused")
    check(any(m.startswith("Page: focus lost: unfocused") for m in mlog(page)), "never-focused page is logged")
    page.evaluate(HIDE); page.wait_for_timeout(9000)
    rows = page.evaluate(ROWS); hid = [r for r in rows if r.get("reason") == "hidden"]
    check(len(hid) >= 4 and all(r["lat"] is None and r["lon"] is None for r in hid), f"hidden: {len(hid)} rows, no position")
    check(all(r["speed"] is not None for r in hid), "hidden: OBD speed kept while the adapter loop runs")
    page.evaluate("window.noteRead = () => {}; for (const k of Object.keys(readHist)) delete readHist[k]"); page.wait_for_timeout(7000)    # no new readings are recorded: what was received is more than 5 s old
    last = page.evaluate(ROWS)[-1]
    check(last["speed"] is None and last["rpm"] is None, "OBD values older than 5 s are left empty, not repeated")
    page.evaluate(SHOW); page.wait_for_timeout(500)
    check(any(m.startswith("Page: focus recovered after") for m in mlog(page)), "recovery from hidden logged")

# ---------- focused and visible, but no events at all ----------
with app(motion={"rate": 50, "running": False}, gps=GPS, permissions=PERM) as page:
    start(page); wait(page, "RR.rowsThisTrip >= 3")
    check(all(r["reason"] == "none" for r in page.evaluate(ROWS)) and not banner(page), "focused with no events: reason none, no focus banner")
    page.click('nav button[data-p="car"]'); page.wait_for_timeout(800)
    info = page.inner_text("#roadInfo"); check("without motion data" in info and "permission" not in info, "status says rows are without motion, not 'waiting for permission': " + info[:90])
    page.evaluate("window.confirm = () => true; RR.exportTrips(null)"); wait(page, "(window.__exports || []).length >= 2")
    ex = page.evaluate("window.__exports"); head = ex[0]["text"].split("\n")[0]
    check(head.endswith("touched,motion,reason") and ",unavailable,none" in ex[0]["text"], "CSV: the two new columns at the end")
    j = json.loads(ex[1]["text"]); check(j["trips"][0]["rows"][0]["motion"] == "unavailable" and "motion" in j["units"], "JSON export keeps the fields and describes them")
    b = page.evaluate("RR.flush(true).then(()=>RoadStore.open()).then(()=>RoadStore.backup()).then(b => b.stores.chunks.flatMap(c => (c.value || c).rows || []))")
    check(any(r.get("motion") == "unavailable" for r in b), "full backup keeps the fields")

# ---------- gap rows add no score, event or survey ----------
with app() as page:
    r = page.evaluate("""async () => {
      await RoadStore.open();
      const row = (i, gap) => Object.assign({t: 1700000000000 + i * 1000, lat: 54 + i * 0.00012, lon: -2, acc: 5, speed: 50, rpm: 1500, n: gap ? 0 : 50, vRms: gap ? null : 0.6, vPp: gap ? null : 2, jerkMax: gap ? null : 5,
        rollRms: gap ? null : 3, pitchRms: gap ? null : 3, yawRms: gap ? null : 1, gx: gap ? null : 0, gy: gap ? null : 0, gz: gap ? null : 9.8, touched: !!gap}, gap ? {motion: 'unavailable', reason: 'unfocused'} : {});
      const run = async (id, gap) => { const rows = Array.from({length: 90}, (_, i) => row(i, gap)); const meta = {id, start: rows[0].t, end: rows[89].t, n: 90, rr: 1};
        await new Promise(res => { const r = indexedDB.open('kobd_road'); r.onsuccess = () => { const t = r.result.transaction(['trips','chunks'], 'readwrite'); t.objectStore('trips').put(meta); t.objectStore('chunks').put({tripId: id, i: 0, rows}); t.oncomplete = () => { r.result.close(); res(); }; }; });
        const p = await RoadStore.profile({id, revision: 1, n: 90, start: rows[0].t, end: rows[89].t}, (i, rs) => RoadModel.profile(i, rs));
        return {n: p.n, segs: p.segments.length, events: RoadEvents.detect(id, rows).events.length, end: p.end === rows[89].t}; };
      return {gap: await run(1, true), ok: await run(2, false)};
    }""")
    check(r["gap"] == {"n": 90, "segs": 0, "events": 0, "end": True}, f"all-gap recording: no section, score or event {r['gap']}")
    check(r["ok"]["segs"] > 0, f"the same rows with motion do make sections ({r['ok']['segs']})")

# ---------- a re-imported CSV without the motion / reason columns: gap rows still add nothing ----------
with app() as page:
    csv = page.evaluate("""() => {
      const row = (i, gap, lon, t0) => ({t: t0 + i * 1000, lat: 54 + i * 0.00012, lon, acc: 5, speed: 50, rpm: 1500, coolant: 85, n: gap ? 0 : 50, vRms: gap ? null : 0.6, vPp: gap ? null : 2, jerkMax: gap ? null : 5,
        rollRms: gap ? null : 3, pitchRms: gap ? null : 3, yawRms: gap ? null : 1, gx: gap ? null : 0, gy: gap ? null : 0, gz: gap ? null : 9.8, touched: gap, motion: gap ? 'unavailable' : undefined, reason: gap ? 'unfocused' : undefined});
      const trip = (id, lon, gapFrom) => ({id, rows: Array.from({length: 90}, (_, i) => row(i, i >= gapFrom, lon, 1700000000000 + (id - 1) * 86400000))});
      const lines = RR.csvOf([trip(1, -2.00, 0), trip(2, -2.02, 90), trip(3, -2.04, 45)]).trim().split('\\n').map(l => l.split(','));
      const keep = lines[0].map((h, i) => h === 'motion' || h === 'reason' ? -1 : i).filter(i => i >= 0);
      return lines.map(l => keep.map(i => l[i]).join(',')).join('\\n') + '\\n';
    }""")
    head = csv.split("\n")[0].split(",")
    check("motion" not in head and "reason" not in head and "n" in head, "CSV stripped of motion and reason keeps n")
    page.click('nav button[data-p="roads"]'); page.set_input_files("#roads-csv", {"name": "gaps.csv", "mimeType": "text/csv", "buffer": csv.encode()})
    wait(page, "document.querySelector('#roads-count').textContent === '3'")
    r = page.evaluate("""async () => {
      const out = {};
      for (const meta of (await RoadStore.catalogue()).recordings) {
        const rows = await RoadStore.readRows(meta.id), p = await RoadStore.profile(meta, (i, rs) => RoadModel.profile(i, rs));
        const roads = RoadModel.combine([{...p, start: meta.start}]);
        out[meta.id] = {gapRows: rows.filter(x => x.n === 0 && x.motion === undefined).length, segs: p.segments.length, used: p.segments.reduce((a, s) => a + s.used, 0), top: Math.max(0, ...p.paths.flat().map(q => q[0])),
          scores: roads.filter(s => s.score != null).length, days: roads.reduce((a, s) => a + s.points.length, 0), defects: roads.flatMap(s => s.defects).length,
          events: RoadEvents.detect(meta.id, rows).events.length, unfiltered: RoadModel.profile(meta.id, rows).segments.flatMap(s => s.events),
          // the real rule: where is every scored section, survey day and event? (latitudes; the motion half of the half-gap trip ends at 54 + 44 * 0.00012)
          scoredMaxLat: Math.max(-90, ...roads.filter(s => s.score != null).flatMap(s => s.coords.map(c => c[0]))), sectionMaxLat: Math.max(-90, ...roads.flatMap(s => s.coords.map(c => c[0]))),
          dayList: [...new Set(roads.flatMap(s => s.points.map(q => q.date)))], eventMaxLat: Math.max(-90, ...RoadEvents.detect(meta.id, rows).events.map(e => e.lat).filter(Number.isFinite)),
          // F3: the outline (p.paths) is built from every GPS row, gap rows included
          pathEndLat: Math.max(-90, ...p.paths.flat().map(q => q[0])), pathStartLat: Math.min(90, ...p.paths.flat().map(q => q[0]))};
      }
      return out;
    }""")
    gap, ok, mixed = r["1"], r["2"], r["3"]
    nothing = {k: gap[k] for k in ("segs", "used", "scores", "days", "defects", "events")}
    check(gap["gapRows"] == 90 and not any(nothing.values()), f"re-imported all-gap trip: no section, roughness, score, survey day, disturbance or event {nothing}")
    check("Sensor disturbance" in gap["unfiltered"], "control: without the n = 0 filter those rows would be read as a sensor disturbance")
    check(ok["segs"] > 0 and ok["scores"] > 0 and ok["days"] > 0, f"control: the same route with motion is surveyed {ok['segs'], ok['scores'], ok['days']}")
    LIM = 54 + 44 * 0.00012 + 1e-6; END = 54 + 89 * 0.00012 + 1e-6
    check(mixed["gapRows"] == 45 and mixed["segs"] == 14, f"half-gap trip: the section count is unchanged from bd91662 (14), got {mixed['segs']}")
    check(mixed["scoredMaxLat"] <= LIM and mixed["sectionMaxLat"] <= LIM and mixed["eventMaxLat"] <= LIM, f"every scored section, section and event lies within the motion half (to {mixed['scoredMaxLat']:.5f}, {mixed['sectionMaxLat']:.5f}, {mixed['eventMaxLat']:.5f}; bound {LIM:.5f})")
    check(len(mixed["dayList"]) == 1 and mixed["dayList"][0] == "2023-11-16" and not mixed["defects"] and not mixed["events"], f"one survey day (the trip's own), no defect, no disturbance or event {mixed['dayList']}")
    check(mixed["pathEndLat"] >= 54 + 88 * 0.00012 and mixed["pathEndLat"] <= END and mixed["pathStartLat"] <= 54 + 0.0005, f"F3: the outline now runs to the full trip end including the gap rows (to {mixed['pathEndLat']:.5f}, trip end {54 + 89 * 0.00012:.5f}); scoring above is unchanged")
    check(not page.errors, "import: no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

# ---------- repeated lines are counted, history survives ----------
with app() as page:
    page.evaluate("diagLog('Test', 'early history'); for (let i = 0; i < 400; i++){ diagLog('Motion', 'no motion data for 15 s (none seen): re-attaching the listener'); if (i % 100 === 0) diagLog('Adapter', 'x ' + i); }")
    l = page.evaluate(LOG); re_ = [x for x in l if "re-attaching" in x["m"]]
    check(any(x["m"] == "Test: early history" for x in l) and sum(x.get("n", 1) for x in re_) == 400 and len(l) < 20, f"400 repeats -> {len(re_)} counted entries, {len(l)} in all, history kept")
    page.evaluate("for (let i = 0; i < 400; i++) diagLog('Test', 'line ' + i)")
    check(len(page.evaluate(LOG)) == 300, "cap still 300")

# ---------- 5 / 5b: supported PIDs from every ECU reply ----------
for gb in (False, True):
    with app() as page:
        page.evaluate(f"__mock.gearboxFirst = {'true' if gb else 'false'}")
        page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('Connected')")
        m = [x for x in mlog(page) if x.startswith("PIDs:")]
        raw, old, new = m[0], m[1], m[2]
        first = "410098180001|4100981B8013" if gb else "4100981B8013|410098180001"
        check(first in raw and all(f"01{b}=" in raw for b in ("00", "20", "40", "60", "80", "A0")), f"{'gearbox' if gb else 'engine'}-first: every raw reply logged")
        have = page.evaluate("[...supportedPids]")
        check(all(p in have for p in ("0F", "2F", "5E", "8B", "A6")), f"combined set has the engine PIDs ({len(have)})")
        if gb: check("added by combining: none" not in new and "(6)" not in new and " 5E " not in old, "gearbox first: the old set was short: " + old[:80])
        else: check("added by combining: none" in new, "engine first: nothing added")
        check(page.evaluate("fuelMethod") == "rate5E", "fuel method rate5E")
print("OK recorder gaps")
