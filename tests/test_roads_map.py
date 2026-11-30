"""Test 31 (v6.7.2): the Roads tab opens as a real street map. Synthetic only (fictional position 54.1,-2.1).
Consent once (remembered) -> OpenStreetMap tiles; declined -> none; offline fallback note; empty-state note; centring on the device (with permission) or on journeys; legacy recordings appear without any import."""
import json
from common import app, check

DEV = {"latitude": 54.1, "longitude": -2.1}
def roads(page): page.click('nav button[data-p="roads"]'); page.wait_for_function("document.querySelector('#roads-count')?.textContent!=='—'", timeout=30000); page.wait_for_timeout(500)

# ---- empty app: note, consent, device centring ----
with app(geolocation=DEV, permissions=["geolocation"], net={"tiles": True}) as page:
    roads(page)
    check("No journeys yet" in page.inner_text("#roads-mapnote") and "earlier versions" in page.inner_text("#roads-mapnote"), "empty state explains what to do and that older journeys appear on their own: " + page.inner_text("#roads-mapnote")[:80])
    check(page.is_visible("#roads-consent") and "OpenStreetMap" in page.inner_text("#roads-consent"), "first visit asks once, in plain words, before any map pictures are fetched")
    check(len(page.net["tiles_log"]) == 0, "no tile request before consent")
    page.wait_for_timeout(1500); c = page.evaluate("(() => { const c = RoadDashboard.map.getCenter(); return [c.lat, c.lng, RoadDashboard.map.getZoom()] })()")
    check(abs(c[0] - 54.1) < .01 and abs(c[1] + 2.1) < .01 and c[2] == 14, f"with location permission and no journeys the map centres on the device at street level: zoom {c[2]}")
    page.click("#roads-consent-yes"); page.wait_for_timeout(1500)
    check(not page.is_visible("#roads-consent") and len(page.net["tiles_log"]) > 0, f"agreeing fetches map pictures ({len(page.net['tiles_log'])} tiles)")
    check(all("tile.openstreetmap.org/" in u for u in page.net["tiles_log"]) and all(u.split("/")[-3].isdigit() for u in page.net["tiles_log"]), "only tile requests (zoom/x/y), nothing about journeys")
    near = page.evaluate("(() => { const u = [...document.querySelectorAll('#roads-map img.leaflet-tile')].map(i => i.src); return u.length })()")
    check(near > 0, f"tiles are on screen ({near})")
    check(json.loads(page.evaluate("localStorage.getItem('kobd_roadsBasemap')")) is True, "preference remembered")
    page.reload(); roads(page); page.wait_for_timeout(1200)
    check(not page.is_visible("#roads-consent") and page.evaluate("document.querySelectorAll('#roads-map img.leaflet-tile').length") > 0, "after a restart the street map is simply there; no question asked again")
    page.evaluate("document.getElementById('roads-more').open = true"); check(page.is_checked("#roads-basemap"), "More shows the one switch, on")
    page.uncheck("#roads-basemap"); page.wait_for_timeout(500); check(page.evaluate("document.querySelectorAll('#roads-map img.leaflet-tile').length") == 0 and json.loads(page.evaluate("localStorage.getItem('kobd_roadsBasemap')")) is False, "the switch turns the street map off and remembers it")
    check(not page.errors, "no JS errors " + str(page.errors))

# ---- declined ----
with app(geolocation=DEV, permissions=["geolocation"], net={"tiles": True}) as page:
    roads(page); page.click("#roads-consent-no"); page.wait_for_timeout(800)
    page.reload(); roads(page); page.wait_for_timeout(800)
    check(not page.is_visible("#roads-consent") and len(page.net["tiles_log"]) == 0, "declined: remembered, never asked again, no tile request")

# ---- offline fallback ----
with app(net={"tiles": False}) as page:
    page.evaluate("localStorage.setItem('kobd_roadsBasemap', 'true')"); page.reload(); roads(page); page.wait_for_timeout(2500)
    check("unavailable offline" in page.inner_text("#roads-mapnote"), "tiles failing -> plain-language fallback note: " + page.inner_text("#roads-mapnote")[:100])
    check(page.is_visible("#roads-map") and "Condition" in page.inner_text("#roads-mode"), "the map and its Condition/Change/Defects overlays still work")

# ---- legacy recordings appear with no import; map centres on them, not on the device ----
with app(geolocation=DEV, permissions=["geolocation"], net={"tiles": True}) as page:
    page.evaluate("""async () => { store.set('trips', [{date: '2026-11-20T08:00:00.000Z', miles: 3.4, litres: .3, mpg: 45, per10: 1, score: 80, route: [[54.14, -2.06], [54.15, -2.05], [54.16, -2.04]]}]);
      const rows = Array.from({length: 90}, (_, i) => ({t: Date.UTC(2026, 10, 21, 8) + i * 1000, lat: 54.18 + i * .0001, lon: -2.02, acc: 5, speed: 40, n: 50, vRms: .4, vPp: 1, jerkMax: 5, gx: 0, gy: 0, gz: 9.8, rollRms: 1, pitchRms: 1, touched: false}));
      await RR.put(77, rows[0].t, rows); }""")
    page.reload(); roads(page); page.wait_for_timeout(1500)
    check(page.inner_text("#roads-count") == "2", "legacy stored trip (route outline) and legacy road recording both appear with NO import: " + page.inner_text("#roads-count") + " journeys")
    check(page.is_hidden("#roads-mapnote") or "No journeys" not in page.inner_text("#roads-mapnote"), "no empty-state message when journeys exist")
    cen = page.evaluate("(() => { const c = RoadDashboard.map && RoadDashboard.map.getCenter(); return c ? [c.lat, c.lng] : null })()")
    check(cen is not None and 54.12 < cen[0] < 54.2 and -2.1 < cen[1] < -2.0, f"map is centred on the recorded journeys (not the device, not the default view): {cen}")
    check(not page.errors, "no JS errors " + str(page.errors))
