"""Test 30 (v6.7.1): privacy by design in the running app. Fully synthetic: a fictional HOME at (54.000, -2.000) and WORK 3 km north; 4 days of journeys between them.
Checks: in-app disclosure lists every external service; private places are found automatically; exports and council reports leave them out while the stored recordings stay untouched;
reports carry no journey identifiers or trip start times; the switch off/on and removal work and persist; no network request carries an exact position."""
import json, math, re
from common import app, check

HOME = (54.000, -2.000)
def csv(days=4):
    H = "trip,t,lat,lon,acc,speed,rpm,n,vRms,vPp,jerkMax,rollRms,pitchRms,yawRms,gx,gy,gz,touched,roadName"; lines = [H]
    for d in range(days):
        t0 = 1767225600000 + d * 86400000 + 8 * 3600000                                  # leaves "home" at 08:00 UTC each day
        for i in range(240):
            la = HOME[0] + 0.027 * i / 239; lines.append(f"{500 + d},{t0 + i * 1000},{la:.6f},{HOME[1]:.6f},5,45,1700,50,{.3 if d < 2 else .9:.2f},{8 if i in (10, 120) else 1},{100 if i in (10, 120) else 5},2,2,1,0,0,9.8,false,Synthetic Road")
    return "\r\n".join(lines) + "\r\n"
def dist(a, b): return math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])))
def upload(page, text): page.set_input_files('#roads-csv', {"name": "synthetic.csv", "mimeType": "text/csv", "buffer": text.encode()})

with app(mock=False, net={"overpass": None}) as page:
    page.on("dialog", lambda d: d.accept()); dialogs = []; page.on("dialog", lambda d: dialogs.append(d.message))
    # ---- disclosure ----
    page.click('nav button[data-p="log"]'); page.evaluate("document.getElementById('privacyInfo').open = true"); txt = page.inner_text("#privacyBody")
    hosts = page.evaluate("RoadPrivacy.SERVICES.map(s => s.host)")
    check(all(h in txt for h in hosts), f"the Privacy disclosure names every external service ({len(hosts)} hosts) and what each receives")
    check("no analytics" in txt.lower() and "stay on this device" in txt.lower() and "rounded" in txt.lower(), "it states: data stays on the device, no analytics, rounded locations")
    # ---- automatic private places ----
    page.click('nav button[data-p="roads"]'); page.wait_for_function("document.querySelector('#roads-count')?.textContent==='0'"); upload(page, csv()); page.wait_for_function("document.querySelector('#roads-count').textContent==='4'", timeout=60000); page.wait_for_timeout(1200)
    zones = page.evaluate("RoadPrivacy.zones()")
    check(len(zones) == 2 and all(z["auto"] and z["days"] == 4 for z in zones), f"home and work are found automatically from 4 days of starts/ends ({len(zones)} places, no user action)")
    check(any(dist((z["lat"], z["lon"]), HOME) < 60 for z in zones) and any(dist((z["lat"], z["lon"]), (HOME[0] + 0.027, HOME[1])) < 60 for z in zones), "one place is at the synthetic home, one at the synthetic work")
    page.evaluate("document.getElementById('roads-more').open = true"); check("2 private places" in page.inner_text("#roads-privacy"), "More says so in one line: " + page.inner_text("#roads-privacy")[:90])
    # ---- export leaves them out, originals untouched ----
    stored = page.evaluate("RoadStore.readRows(500)"); inz = lambda r: any(dist((r["lat"], r["lon"]), (z["lat"], z["lon"])) <= z["radius"] for z in zones)
    check(sum(1 for r in stored if inz(r)) >= 30, f"the STORED recording does include the private places ({sum(1 for r in stored if inz(r))} of {len(stored)} rows inside them)")
    page.evaluate("RR.put(900, Date.now() - 3600000, " + json.dumps([{"t": 1767225600000 + i * 1000, "lat": HOME[0] + i * 0.0001, "lon": HOME[1], "acc": 5, "speed": 40, "n": 50, "vRms": .5} for i in range(120)]) + ")")
    page.evaluate("RR.exportTrips([900], 'x')"); page.wait_for_timeout(600); ex = page.evaluate("window.__exports.filter(e => e.name.endsWith('.csv')).at(-1).text").strip().split("\n")[1:]
    ex_pts = [(float(l.split(",")[2]), float(l.split(",")[3])) for l in ex if l.split(",")[2]]
    check(0 < len(ex_pts) < 120 and not any(dist(p, (z["lat"], z["lon"])) <= z["radius"] for p in ex_pts for z in zones), f"the exported CSV keeps {len(ex_pts)} of 120 points and none lies inside a private place")
    js = json.loads(page.evaluate("window.__exports.filter(e => e.name.endsWith('.json')).at(-1).text")); check(js["privacy"]["privatePlacesLeftOut"] == 2 and any("left out" in m for m in dialogs), "the export says how many private places were left out, and the confirmation tells the user")
    check(len(page.evaluate("RoadStore.readRows(900)")) == 120, "the stored recording is unchanged (all 120 rows)")
    # ---- council report: only relevant sections, no private places, no journey ids / trip start times ----
    page.get_by_role("button", name="Review area report").click(); page.wait_for_selector('#report-sheet', timeout=30000)
    rep = page.evaluate("RoadStore.all('reports').then(a => a.at(-1))"); pay = rep["payload"]; blob = json.dumps(pay)
    pts = [tuple(m["location"]) for m in pay["measurements"]] + [tuple(c) for f in pay["features"] for c in f["coords"]]
    check(pts and not any(dist(p, (z["lat"], z["lon"])) <= z["radius"] for p in pts for z in zones), f"the council report ({len(pts)} points) contains nothing inside a private place")
    check(pay["privatePlacesLeftOut"] == 2, "the report records only the COUNT of places left out, never where they are")
    clean = blob.replace("independentJourneys", "").replace("journeys", "")
    print("   blob hits:", [clean[max(0, m.start() - 40):m.end() + 25] for m in re.finditer(r"\b50[0-3]\b|\"(journey|trip)[A-Za-z]*\"\s*:", clean)][:6])
    check(not re.search(r"\b50[0-3]\b|\"(journey|trip)[A-Za-z]*\"\s*:", clean), "no journey identifier or journey/trip key in the report payload (only counts)")
    start_ms = 1767225600000 + 8 * 3600000; check(not any(abs(m["t"] - (start_ms + d * 86400000)) < 1000 for m in pay["measurements"] for d in range(4)), "no measurement is stamped with a journey's START time (the departure from home)")
    # ---- a defect YOU pick inside a private place is still reportable (zones only trim bulk reports) ----
    page.get_by_role("button", name="Close", exact=True).click(); page.evaluate("document.getElementById('roads-more').open = true")
    idx = page.evaluate("[...document.querySelectorAll('#roads-hits option')].findIndex(o => /:\\d\\d:10\\b/.test(o.textContent))"); check(idx > 0, "a defect 110 m from home is in the list of impacts")
    page.select_option('#roads-hits', index=idx); page.locator('#roads-map').scroll_into_view_if_needed(); page.wait_for_timeout(500); page.locator('#roads-map').click(); nrep = page.evaluate("RoadStore.all('reports').then(a => a.length)"); page.get_by_role('button', name='Report this defect').click()
    page.wait_for_function("n => RoadStore.all('reports').then(a => a.length > n)", arg=nrep, timeout=30000)      # wait for the NEW report to be stored
    page.wait_for_selector('#report-sheet', timeout=30000); page.wait_for_timeout(300)
    # by type: IndexedDB returns reports in key order, not creation order (.at(-1) picked the older bulk report in about half the runs, on v6.7.2 too)
    one = page.evaluate("RoadStore.all('reports').then(a => a.find(r => r.payload.type === 'Individual highway defect report'))")["payload"]
    print("   ONE", len(one["measurements"]), one["privatePlacesLeftOut"], round(dist(tuple(one["location"]), HOME)), one["type"]); check(len(one["measurements"]) == 1 and one["privatePlacesLeftOut"] == 0 and dist(tuple(one["location"]), HOME) < 250, "an individual defect picked inside a private place is reported as chosen (1 observation, nothing else from the journey)")
    # ---- switching off / removal ----
    page.get_by_role("button", name="Close", exact=True).click(); page.evaluate("document.getElementById('roads-more').open = true"); page.click("#roads-priv-toggle"); page.wait_for_timeout(300)
    check(page.evaluate("RoadPrivacy.zones().length") == 0 and "NOT being hidden" in page.inner_text("#roads-privacy") and json.loads(page.evaluate("localStorage.getItem('kobd_privacyZones')"))["enabled"] is False, "the single switch turns hiding off, says so plainly, and is remembered")
    page.click("#roads-priv-toggle"); page.wait_for_timeout(300); page.locator("#roads-priv-list button").first.click(); page.wait_for_timeout(300)
    check(page.evaluate("RoadPrivacy.zones().length") == 1, "a detected place can be removed (it is not re-detected)")
    page.reload(); page.wait_for_timeout(800); check(page.evaluate("RoadPrivacy.zones().length") == 1, "private-place settings survive a reload")
    # ---- network: only the registered hosts, never an exact position ----
    ext = {re.sub(r"^https?://([^/]+)/.*", r"\1", e["url"]) for e in page.net["log"]}; known = set(page.evaluate("RoadPrivacy.SERVICES.map(s => s.host)"))
    check(ext <= known, f"every host contacted during the test is in the registry: {sorted(ext)}")
    check(not any(re.search(r"54\.0\d{3,}|-2\.00\d{3,}", (e.get("body") or "") + e["url"]) for e in page.net["log"]), "no request carried a full-precision position")
    check(not page.errors, "no JS errors " + str(page.errors))
