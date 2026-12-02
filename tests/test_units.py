"""Test 27 (v6.6.0): global Metric / UK Imperial units. ONE preference (store 'units', default imperial). Canonical metric stays in storage; conversion only at the display edge.
Covers: conversion accuracy at the tiles, persistence across reload, no unit leaks in ANY pane in either mode, exact conversion of legacy stored trips/fills (miles/mpg),
new records carrying canonical km/lPer100, stored data byte-identical after switching, roundel/tolerance/range/scan text. Synthetic data only."""
import json, re
from common import app, check

def units_btn(page):
    page.click('nav button[data-p="car"]'); page.click("#btnUnits"); page.wait_for_timeout(250)
def snap(page):    # the stored data that must never change when the display unit changes
    return page.evaluate("""() => { const keys = ['trips','fills','bands','scans','cal','price','tank','sinceFill'], o = {}; for (const k of keys) o[k] = localStorage.getItem(KP + k); return o; }""")

IMPERIAL_LEAK = re.compile(r"\bmph\b|\bmpg\b|\bmiles?\b|\bmi\b|p/mi\b|\bft\b|\bUK imperial\b", re.I)
METRIC_LEAK = re.compile(r"km/h|\bkm\b|L/100|p/km\b|\bmetres?\b|\bmetric\b", re.I)

TRIPS = [{"date": f"2026-11-{10+i}T08:00:00.000Z", "miles": 10.0 + i, "litres": 1.2 + i * .1, "mpg": 50.0 - i, "idleL": .05, "per10": 1, "score": 80 - i, "feat": None} for i in range(7)]
FILLS = [{"date": "2026-11-05", "miles": 310.0, "litres": 36.0, "mpg": 39.1, "obdMpg": 40.2}]
SCANS = [{"t": 1764000000000, "auto": False, "vin": None, "supported": 3, "sweep": {"out": {"31": {"ok": True, "v": 100, "unit": "km", "label": "Distance since codes cleared", "raw": "00 64"}, "0D": {"ok": True, "v": 80, "unit": "km/h", "label": "Vehicle speed", "raw": "50"}}},
          "verdict": [{"lvl": "warn", "txt": "Codes last cleared ‹d:100› / 3 warm-ups ago (recent: worth knowing why)"}, {"lvl": "ok", "txt": "Coolant 75 °C (still warming up: 8 min running, ‹d:3.2› above ‹v:48.28032›; normal)"}], "codes": {"stored": [], "pending": [], "permanent": []}}]
SEED = f"""() => {{ localStorage.setItem(KP + 'trips', {json.dumps(json.dumps(TRIPS))}); localStorage.setItem(KP + 'fills', {json.dumps(json.dumps(FILLS))}); localStorage.setItem(KP + 'scans', {json.dumps(json.dumps(SCANS))});
  localStorage.setItem(KP + 'bands', JSON.stringify(Array.from({{length: 9}}, (_, i) => ({{km: i === 5 || i === 7 ? 40 : 0, L: i === 5 ? 2.3 : i === 7 ? 3.0 : 0}})))); }}"""

BANDS = "() => { bands[5] = {km: 40, L: 2.3}; bands[7] = {km: 40, L: 3.0}; store.set('bands', bands); renderLearned(); }"

with app(mock=False) as page:
    check(page.evaluate("Units.mode()") == "imperial" and page.evaluate("localStorage.getItem('kobd_units')") is None, "default = UK imperial (the app's existing behaviour); nothing stored until the user chooses")
    page.evaluate(SEED); page.reload(); page.wait_for_timeout(400); page.evaluate(BANDS)
    # ---- (1) conversion accuracy at the tiles ----
    page.evaluate("show('speed', 100); show('gspd', 50); show('mpgTrip', 40, 1); show('mpgInst', 40); show('alt', 100, 0)")
    tile = lambda id_: page.inner_text(f"#t_{id_} .val").replace("\n", "")
    check(tile("speed").startswith("62") and "mph" in tile("speed"), f"imperial: 100 km/h -> '{tile('speed')}' (62.1 mph)")
    check(tile("gspd").startswith("31") and tile("mpgTrip").startswith("40.0") and tile("alt").startswith("328"), f"imperial: GPS 50 km/h -> {tile('gspd')}, 40 mpg -> {tile('mpgTrip')}, 100 m -> {tile('alt')}")
    before = snap(page); units_btn(page)
    check(page.evaluate("Units.mode()") == "metric" and json.loads(page.evaluate("localStorage.getItem('kobd_units')")) == "metric", "tapping Units switches to metric and persists it under the existing kobd_ prefix")
    page.evaluate("show('speed', 100); show('gspd', 50); show('mpgTrip', 40, 1); show('mpgInst', 40); show('alt', 100, 0)")
    check(tile("speed").startswith("100") and "km/h" in tile("speed"), f"metric: speed '{tile('speed')}'")
    check(tile("gspd").startswith("50") and tile("mpgTrip").startswith("7.1") and "L/100 km" in tile("mpgTrip") and tile("alt").startswith("100"), f"metric: GPS {tile('gspd')}, 40 mpg -> {tile('mpgTrip')} (282.481/40 = 7.06), altitude {tile('alt')}")
    check(abs(float(re.match(r"[\d.]+", tile("mpgTrip")).group()) - 282.481 / 40) < 0.06, "L/100 km value uses the UK gallon (US gallon would give 5.88)")
    # ---- (2) legacy stored data: exact conversion, never rewritten ----
    page.click('nav button[data-p="style"]'); page.wait_for_timeout(300)
    st = page.inner_text("#p_style")
    check("25.7 km · 6.4 L/100 km" in st, "newest legacy trip (stored 16.0 mi @ 44 mpg) shows as 25.7 km · 6.4 L/100 km (16 x 1.609344, 282.481/44): " + str(re.findall(r"[\d.]+ km · [\d.]+ L/100 km", st)[:2]))
    check("97–105 km/h" in st or "97-105 km/h" in st, "speed-band labels convert their mph edges (60-65 mph -> 97-105 km/h)")
    check(snap(page) == before, "STORED DATA IS BYTE-IDENTICAL after switching to metric (trips, fills, bands, scans, calibration, price, tank)")
    # ---- (3) range / limit roundel / tolerance / scan text ----
    page.evaluate("fuelMed = 50; tripsCache = []; rangeAt = 0; renderRange()")
    rg = page.inner_text("#t_range .val").replace("\n", "")
    check("km" in rg and "L/100 km" in rg and "mi" not in rg.replace("km", ""), f"metric range tile: {rg}")
    page.evaluate("limitUi(30)"); check(page.inner_text("#limit .rnd") == "48" and "48 km/h" in page.get_attribute("#limit", "aria-label"), "OSM 30 mph limit shows as 48 on the roundel (aria: " + str(page.get_attribute("#limit", "aria-label")) + ")")
    page.click('nav button[data-p="car"]'); check("+3 km/h" in page.inner_text("#btnTol"), "tolerance button: " + page.inner_text("#btnTol") + " (rule itself stays 2 mph)")
    page.evaluate("renderScans(); showScan(scans[0])"); so = page.evaluate("document.getElementById('scanOut').textContent")
    check("Codes last cleared 100 km" in so and "3 km above 48 km/h" in so and "Distance since codes cleared: 100.00 km" in so and "Vehicle speed: 80.00 km/h" in so, "metric scan: messages (100 km, 48 km/h) and the collapsed raw readings (100.00 km, 80.00 km/h)")
    # ---- (4) NO LEAKS in any pane, metric mode ----
    page.click("#btnDemo"); page.wait_for_timeout(2500)
    leaks = {}
    for pane in ("drive", "style", "car", "fuel", "log"):
        page.click(f'nav button[data-p="{pane}"]'); page.wait_for_timeout(300)
        txt = page.evaluate("id => document.getElementById('p_' + id).innerText", pane)
        m = IMPERIAL_LEAK.findall(txt)
        if m: leaks[pane] = sorted(set(x.lower() for x in m))
    check(not leaks, f"metric mode: no imperial unit text in any pane {leaks}")
    page.click("#btnStop"); page.wait_for_timeout(500)
    # ---- (5) switch back and persistence across a reload ----
    mid = snap(page)                      # Demo legitimately updates learning data; compare only around the toggle itself
    units_btn(page); check(page.evaluate("Units.mode()") == "imperial" and snap(page) == mid, "switching back to imperial: stored data byte-identical across the toggle")
    page.evaluate("show('speed', 100)"); check(tile("speed").startswith("62"), "imperial again: 100 km/h -> 62")
    page.evaluate("showScan(scans[0])"); so = page.evaluate("document.getElementById('scanOut').textContent")
    check("Codes last cleared 62 miles" in so and "2 miles above 30 mph" in so and "Distance since codes cleared: 62.14 mi" in so and "Vehicle speed: 49.71 mph" in so, "the SAME stored scan now reads in imperial (62 miles, 30 mph, 62.14 mi, 49.71 mph): text follows the unit, data unchanged")
    units_btn(page); page.reload(); page.wait_for_timeout(500)
    check(page.evaluate("Units.mode()") == "metric", "the preference survives a reload (and so an app update: it lives in kobd_units, not in the cache)")
    page.click('nav button[data-p="car"]'); check("Metric" in page.inner_text("#btnUnits"), "button shows the saved mode after reload: " + page.inner_text("#btnUnits"))
    check(not page.errors, "no JS errors " + str(page.errors))

with app(mock=False) as page:
    page.evaluate(SEED); page.reload(); page.wait_for_timeout(300); page.evaluate(BANDS)
    # imperial mode: no metric leaks anywhere (and legacy values unchanged)
    page.evaluate("limitUi(30)"); check(page.inner_text("#limit .rnd") == "30", "imperial roundel unchanged (30)")
    page.click("#btnDemo"); page.wait_for_timeout(2500); leaks = {}
    for pane in ("drive", "style", "car", "fuel", "log"):
        page.click(f'nav button[data-p="{pane}"]'); page.wait_for_timeout(300)
        m = METRIC_LEAK.findall(page.evaluate("id => document.getElementById('p_' + id).innerText", pane))
        if m: leaks[pane] = sorted(set(x.lower() for x in m))
    check(not leaks, f"imperial mode: no metric unit text in any pane {leaks}")
    page.click("#btnStop"); page.wait_for_timeout(300)
    page.click('nav button[data-p="style"]'); st = page.inner_text("#p_style")
    check("16.0 mi · 44.0 mpg" in st, "legacy trips displayed exactly as stored in imperial: " + str(re.findall(r"[\d.]+ mi · [\d.]+ mpg", st)[:2]))
    # new records carry canonical fields while keeping legacy ones
    page.evaluate("trip.t0 = Date.now() - 600000; trip.km = 8.0; trip.L = 0.52; saveTrip()")
    t = page.evaluate("store.get('trips', []).slice(-1)[0]")
    check(abs(t["km"] - 8.0) < 1e-6 and abs(t["lPer100"] - 6.5) < 1e-3 and abs(t["miles"] - 8.0 / 1.609344) < 1e-9 and t["mpg"] > 0, f"new trip stores canonical km {t['km']} + L/100 km {t['lPer100']} alongside legacy miles/mpg")
    f = page.evaluate("""(() => { const A = {id:'a', t:new Date(Date.now()-864e6).toISOString(), litres:40, full:true, obd:{cumKm:0, cumL:0}}, B = {id:'b', t:new Date().toISOString(), litres:36, full:true, obd:{cumKm:400, cumL:30}};
      return FuelLedger.periods([A, B])[0]; })()""")      # v6.7.3: fills live in the fuel ledger; each full-to-full period carries canonical km + L/100 km (miles/mpg are display conversions)
    check(abs(f["km"] - 400) < 1e-3 and abs(f["lPer100"] - 9.0) < 1e-3 and f["miles"] > 0, f"new fill period stores km {f['km']} + L/100 km {f['lPer100']} (36 L over 400 km)")
    # and through the app's own save path: a full fill-up with OBD evidence is stored as a ledger record, and the stored history yields the same canonical figures
    g = page.evaluate("""(() => { const a = FuelLedger.build({t:new Date(Date.now()-864e6).toISOString(), litres:40, full:true}, {obd:{cumKm:0, cumL:0}, now:Date.now()}).entry, b = FuelLedger.build({t:new Date().toISOString(), litres:36, full:true}, {obd:{cumKm:400, cumL:30}, now:Date.now()}).entry;
      store.set('fuelLog', []); commitEntry(a); commitEntry(b); const log = store.get('fuelLog', []); return {n: log.length, last: log.at(-1), p: FuelLedger.periods(FuelLedger.sorted(log))[0]}; })()""")
    check(g["n"] == 2 and g["last"]["litres"] == 36 and g["last"]["confirmed"] and abs(g["p"]["km"] - 400) < 1e-3 and abs(g["p"]["lPer100"] - 9.0) < 1e-3, f"saved ledger records give km {g['p']['km']:.0f} and L/100 km {g['p']['lPer100']:.1f} for 36 L over 400 km")
    page.click('nav button[data-p="fuel"]'); page.wait_for_timeout(300); check("36.00 L" in page.inner_text("#fuelList"), "the Fuel tab lists the saved fill-up")
    check(not page.errors, "no JS errors " + str(page.errors))
