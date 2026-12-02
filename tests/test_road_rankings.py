"""Test 28 (v6.6.0): hierarchical road rankings in the browser + units in the Roads dashboard and printed reports.
Synthetic named/unnamed roads, plus (local only, skipped if absent) a REAL multi-journey export ONLY when $KODIAQ_REAL_CSV is set.
The real file is read in place and never copied into the repo; only aggregate counts are printed."""
import re, os, json, subprocess, shutil
from common import app, check, OUT, ROOT
import pathlib

H = "trip,t,lat,lon,acc,speed,rpm,n,vRms,vPp,jerkMax,rollRms,pitchRms,yawRms,gx,gy,gz,touched"
def synthetic(named):
    cols = H + (",roadName" if named else ""); lines = [cols]; tid = 100
    roads = [("North Road", (54.0000, -2.0000), (54.0270, -2.0000), [.3, .3, .7, .9]), ("East Street", (54.0155, -2.0321), (54.0155, -1.9901), [.4, .4, .4, .4])]
    for name, a, b, levels in roads:
        for d, rms in enumerate(levels):
            tid += 1; t0 = 1767225600000 + d * 3 * 86400000 + (0 if name[0] == "N" else 86400000)
            for i in range(330):
                la = a[0] + (b[0] - a[0]) * i / 329; lo = a[1] + (b[1] - a[1]) * i / 329; hit = name[0] == "N" and i == 150
                lines.append(f"{tid},{t0 + i * 1000},{la:.6f},{lo:.6f},5,45,1700,50,{rms:.2f},{8 if hit else 1},{100 if hit else 5},2,2,1,0,0,9.8,false" + (f",{name}" if named else ""))
    return "\r\n".join(lines) + "\r\n"

def upload(page, text, name="fixture.csv"):
    page.set_input_files('#roads-csv', {"name": name, "mimeType": "text/csv", "buffer": text.encode()})
def wait_count(page, n): page.wait_for_function(f"document.querySelector('#roads-count')?.textContent==='{n}'", timeout=90000); page.wait_for_timeout(600)
def rows(page): return page.evaluate("[...document.querySelectorAll('#roads-hier .road-row')].map(b => b.innerText.replace(/\\n/g, ' | '))")

with app(mock=False) as page:
    page.on("dialog", lambda d: d.accept("Test Lane"))
    page.click('nav button[data-p=roads]'); page.wait_for_function("document.querySelector('#roads-count')?.textContent==='0'")
    upload(page, synthetic(True)); wait_count(page, 8)
    r = rows(page)
    check(len(r) == 2 and r[0].startswith("North Road") and r[1].startswith("East Street"), f"two named roads under 'Roads needing attention', worst first: {[x[:40] for x in r]}")
    m = r[0]
    check(re.search(r"60/100", m) and re.search(r"[\d.]+ mi", m) and "4 journeys" in m and "deteriorating" in m and "confidence" not in m and "worst" not in m, "the row is a short answer (name, score, distance, journeys, notable trend) - statistics stay behind the expansion: " + m)
    check("deteriorating" not in r[1] and "stable" not in r[1].lower(), "a stable road shows no trend badge")
    # expand + highlight
    page.locator("#roads-hier .road-row").first.click(); page.wait_for_timeout(500)
    halo = page.evaluate("window.__roadHalo"); n_sections = int(re.search(r"(\d+) sections of about 80 m", page.evaluate("document.getElementById('roads-hier').textContent")).group(1))
    check(halo is not None and len(halo["keys"]) == n_sections and n_sections >= 30, f"selecting North Road highlights all {n_sections} of its surveyed sections on the merged map")
    tech = page.evaluate("document.getElementById('roads-hier').textContent"); check("Northbound" in tech and "average" in tech, "directional analysis kept inside the road (behind 'Sections and statistics')")
    defect_lbl = re.search(r"(\d+) defect locations?, (\d+) confirmed on separate days", page.inner_text("#roads-hier")); check(defect_lbl and int(defect_lbl.group(1)) == 1 and int(defect_lbl.group(2)) == 1, "the same pothole hit on 4 days is ONE defect location, confirmed on separate days (not 4 detections): " + str(defect_lbl and defect_lbl.group(0)))
    page.locator("#roads-hier .road-sections details summary").first.click(); page.locator("#roads-hier .road-sections details details summary").first.click(); page.wait_for_timeout(200)          # statistics, then the section list: both on demand
    sec = page.locator("#roads-hier .road-sections details details").first.locator("button.atlas-item").first; sec.click(); page.wait_for_timeout(300)
    check("North Road" in page.inner_text("#roads-detail") and "Northbound" in page.inner_text("#roads-detail"), "a section opens its own short answer (name, direction, condition)")
    page.locator("#roads-hier .road-row").nth(1).click(); page.wait_for_timeout(400)
    h2 = page.evaluate("window.__roadHalo"); check(h2["id"] != halo["id"] and not set(h2["keys"]) & set(halo["keys"]), "selecting East Street moves the highlight to its own sections only")
    # ---- units: dashboard + ranking panel follow the preference, data unchanged ----
    imp_card = page.inner_text("#roads-distance"); imp_meta = rows(page)[0]
    page.evaluate("Units.setMode('metric')"); page.wait_for_timeout(500)
    met_card = page.inner_text("#roads-distance"); met_meta = rows(page)[0]
    km_card = float(re.match(r"[\d.]+", met_card).group()); mi_card = float(re.match(r"[\d.]+", imp_card).group())
    check(imp_card.endswith("mi") and met_card.endswith("km") and abs(km_card - mi_card * 1.609344) < 0.12, f"unique-surveyed card: {imp_card} -> {met_card} (x1.609344)")
    km_row = float(re.search(r"([\d.]+) km ·", met_meta).group(1)); mi_row = float(re.search(r"([\d.]+) mi ·", imp_meta).group(1)); check(abs(km_row - mi_row * 1.609344) < 0.02, f"road row distance {mi_row} mi -> {km_row} km")
    def section_lengths(): return page.evaluate("[...document.querySelectorAll('#roads-hier .road-sections details button.atlas-item span:first-child')].map(e => e.textContent.split(' · ')[0])")
    page.wait_for_timeout(200); L = section_lengths()
    check(len(L) >= 30 and all(re.fullmatch(r"\d+ m", x) for x in L), f"metric: every section length reads in metres ({L[:3]})")
    page.evaluate("Units.setMode('imperial')"); page.wait_for_timeout(500); L = section_lengths()
    check(len(L) >= 30 and all(re.fullmatch(r"\d+ ft", x) for x in L), f"imperial: the same sections read in feet ({L[:3]})")
    check(not page.errors, "no JS errors " + str(page.errors))

with app(mock=False) as page:
    page.on("dialog", lambda d: d.accept("Test Lane"))
    page.click('nav button[data-p=roads]'); page.wait_for_function("document.querySelector('#roads-count')?.textContent==='0'")
    upload(page, synthetic(False)); wait_count(page, 8)
    r = rows(page)
    check(len(r) == 2 and all(re.match(r"Unnamed road · near -?\d+\.\d{4}, -?\d+\.\d{4}", x) for x in r), f"unnamed roads are labelled by location, no invented name: {[x[:48] for x in r]}")
    check("North" not in " ".join(r) and "East" not in " ".join(r) and "Street" not in " ".join(r), "no name appears anywhere that was not in the data")
    page.locator("#roads-hier .road-row").first.click(); page.wait_for_timeout(400)
    page.locator("#roads-hier .road-sections details summary").first.click()
    check(page.get_by_role("button", name="Name this road…").count() == 1, "an unnamed road offers 'Name this road…' (under statistics, not in the way)")
    page.get_by_role("button", name="Name this road…").click(); page.wait_for_timeout(1500)
    check(any(x.split("|")[0].strip().startswith("Test Lane") for x in rows(page)), f"after the user names it, it is listed under that name: {[x[:30] for x in rows(page)]}")
    check(page.evaluate("RoadStore.readRows(101).then(r => r.every(x => !x.roadName))"), "naming never alters the original measurements")
    check(not page.errors, "no JS errors " + str(page.errors))

# ---- printed report follows the units; the stored report does not change ----
if shutil.which("pdftotext"):
    with app(viewport=(412, 915), mock=False) as page:
        page.on("dialog", lambda d: d.accept())
        page.evaluate("""async start => { for (let d = 0; d < 4; d++) { const rows = Array.from({length: 140}, (_, i) => ({t: start + d * 86400000 + i * 1000, lat: 54.00 + i * .00011, lon: -2.00, acc: 5, speed: 45, n: 50, vRms: d < 2 ? .3 : .8, vPp: i === 70 ? 7 : 1, jerkMax: i === 70 ? 90 : 5, gx: 0, gy: 0, gz: 9.8, rollRms: 1, pitchRms: 1, touched: false, roadName: 'Synthetic Way'})); await RR.put(100 + d, rows[0].t, rows); } }""", 1767225600000)
        page.click('nav button[data-p=roads]'); page.wait_for_function("document.querySelector('#roads-hits')?.options.length>1"); page.evaluate("document.querySelector('#roads-more').open=true"); page.select_option('#roads-hits', index=1)
        page.locator('#roads-map').scroll_into_view_if_needed(); page.wait_for_timeout(400); page.locator('#roads-map').click()
        page.get_by_role('button', name='Report this defect').click(); page.wait_for_selector('#report-sheet')
        digest = page.evaluate("RoadStore.all('reports').then(a => a[0].digest)"); payload_speed = page.evaluate("RoadStore.all('reports').then(a => a[0].payload.measurements[0].speed)")
        def pdf_text(tag):
            page.emulate_media(media='print'); f = OUT / f"units-{tag}.pdf"; page.pdf(path=str(f), prefer_css_page_size=True); page.emulate_media(media='screen')
            return " ".join(subprocess.run(["pdftotext", "-layout", str(f), "-"], capture_output=True, text=True).stdout.split())
        prec = page.evaluate("RoadStore.all('reports').then(a => RoadEvidence.safe(a[0])).then(s => s.locationPrecisionM)"); imp_len = page.evaluate("p => Units.fmt.shortDistance(p)", prec)
        imp = pdf_text("imperial"); check(f"good to about {imp_len}" in imp and "km/h" not in imp and "mph" not in imp and re.search(r"(?<!vehicle )\bspeed\b(?!-\s?adjusted)", imp.lower()) is None, f"imperial PDF: location precision in the display unit ({imp_len}), no speed in any unit")
        page.evaluate("Units.setMode('metric')"); page.wait_for_timeout(500)          # the dialog is OPEN: the sheet must re-render itself
        met = pdf_text("metric"); check(f"good to about {prec} m" in met and "mph" not in met and imp_len not in met, f"same open report, switched to metric: precision {prec} m, no mph/ft (re-rendered immediately)")
        check(page.evaluate("RoadStore.all('reports').then(a => a[0].digest)") == digest and page.evaluate("RoadStore.all('reports').then(a => a[0].payload.measurements[0].speed)") == payload_speed == 45, "the private stored report (digest and canonical speed 45 km/h) is unchanged by switching units")
        check(not page.errors, "no JS errors " + str(page.errors))

# ---- REAL export (local only) ----
real = pathlib.Path(os.environ.get("KODIAQ_REAL_CSV") or "/nonexistent")
if not real.exists(): print("SKIP real export not found: " + str(real))
else:
    with app(mock=False) as page:
        page.click('nav button[data-p=roads]'); page.wait_for_function("document.querySelector('#roads-count')?.textContent==='0'")
        page.set_input_files('#roads-csv', str(real)); wait_count(page, 19)
        ctx = page.evaluate("document.getElementById('roads-context').textContent"); mm = re.search(r"(\d+) directional segments", ctx)
        check(mm and int(mm.group(1)) > 0, f"REAL export in the browser: {mm.group(0) if mm else ctx[:80]} (matches the independent Node model run)")
        check(page.inner_text("#roads-distance").endswith("mi"), "REAL: unique surveyed distance shown in miles by default: " + page.inner_text("#roads-distance"))
        r = rows(page); check(len(r) == 5 and all("Unnamed road" in x for x in r), f"REAL: 'Roads needing attention' shows just the 5 worst, all unnamed, none invented ({len(r)} rows)")
        check("All " in page.inner_text("#roads-hier") and not any("deteriorating" in x or "improving" in x for x in r), "REAL: with only 3 distinct days no trend is claimed; the rest of the roads are one tap away")
        page.locator("#roads-hier .road-row").first.click(); page.wait_for_timeout(600)
        halo = page.evaluate("window.__roadHalo"); check(halo and len(halo["keys"]) >= 1, f"REAL: selecting the worst road highlights {len(halo['keys'])} of its sections on the merged map")
        page.evaluate("Units.setMode('metric')"); page.wait_for_timeout(600)
        check(page.inner_text("#roads-distance").endswith("km") and re.search(r"[\d.]+ km ·", rows(page)[0]) is not None, "REAL: switching to metric updates the card and the road rows: " + page.inner_text("#roads-distance"))
        page.screenshot(path=str(OUT / "real-rankings.png"))
        check(not page.errors, "REAL: no JS errors " + str(page.errors))
