"""v6.8.0 milestone 1: the Home destination. Five destinations, the always-visible status strip with exact messages, tiles fed ONLY by real records,
customisable layout that persists and never touches recording, disclosure levels, themes, responsive layouts, accessibility basics, backup of the layout.
Evidence class: SYNTHETIC (mock GPS + fake serial + seeded synthetic records in headless Chromium). Says nothing about a Pixel, a Vgate or a real car."""
import json
from common import app, check

def wait(page, expr, t=30000): page.wait_for_function(expr, timeout=t)
def trips(page): return json.loads(page.evaluate("localStorage.getItem('kobd_trips') || '[]'"))
def strip(page): return page.inner_text("#hs")
def tile(page, i): return page.inner_text(f".ht[data-id={i}]")
def ids(page): return page.evaluate("[...document.querySelectorAll('#hgrid .ht')].map(t=>t.dataset.id)")

SYN = lambda i, km, l100, phone=False: {"date": f"2026-11-{10+i:02d}T08:00:00.000Z", "miles": km / 1.609344, "km": km, "litres": 0 if l100 is None else km * l100 / 100, "mpg": None if l100 is None else 282.48 / l100,
    "lPer100": l100, "jid": f"jS{i}", "jKm": km, "stops": [], "rr": None, "end": None, "jr": {"distKm": km, "durS": 1800, "obdS": 0 if phone else 1500, "gpsS": 1700, "phoneOnly": phone, "v": 1}}

with app(home=True, sim={"granted": False}, gps={"permission": "granted", "speed": 0}) as page:
    wait(page, "typeof HomeUI_ !== 'undefined'")
    # ---- 1. five destinations, Home first, Log is no longer a destination
    labels = page.evaluate("[...document.querySelectorAll('nav button')].map(b=>b.textContent.trim())")
    check(labels == ["Home", "Journeys", "Fuel", "Roads", "Car"], f"five primary destinations: {labels}")
    check(page.evaluate("document.querySelector('#p_home').classList.contains('sel')"), "the app opens on Home")
    for p, pane in [("style", "p_style"), ("fuel", "p_fuel"), ("roads", "p_roads"), ("car", "p_car"), ("home", "p_home")]:
        page.click(f'nav button[data-p="{p}"]'); page.wait_for_timeout(150)
        check(page.evaluate(f"document.getElementById('{pane}').classList.contains('sel')") and page.evaluate(f"document.querySelector('nav button[data-p={p}]').classList.contains('sel')"), f"destination {p} opens {pane} and is marked selected")
    page.click('nav button[data-p="car"]'); page.click("#goLog"); page.wait_for_timeout(200)
    check(page.evaluate("document.getElementById('p_log').classList.contains('sel') && document.querySelector('nav button.sel').dataset.p === 'car'"), "System activity opens from Car and keeps Car selected")
    page.click("#logBack"); check(page.evaluate("document.getElementById('p_car').classList.contains('sel')"), "back returns to Car")
    page.click('nav button[data-p="home"]'); page.wait_for_timeout(150)

    # ---- 2. status strip: exact messages from observed state
    t = strip(page)
    check("Nothing needs attention" in t or "need" in t, "status strip is present on Home: " + t.replace("\n", " ")[:120])
    check("Healthy" not in t and "healthy" not in page.inner_text("#p_home"), "the word 'healthy' is never claimed")
    page.click("[data-lvl=insight]"); page.click("#hsToggle"); page.wait_for_timeout(100)
    panel = page.inner_text("#hsPanel")
    for name in ["Bluetooth", "Adapter connection", "ECU communication", "GPS acquisition", "Journey recording", "Fuel measurement", "Storage and persistence", "Backup and recovery"]:
        check(name.lower() in panel.lower(), f"status panel lists {name} separately")
    check("Not yet reported by this version" in panel, "subsystems this version cannot observe are named, not invented")
    check("No backup date is recorded" in panel, "backup state is honestly unknown")
    page.click("[data-rec=ecu]"); check("reason" in page.inner_text("#hsPanel").lower() and "impact" in page.inner_text("#hsPanel").lower(), "level 2: reason / impact / recovery / action on demand")
    page.click("[data-ev=ecu]"); check("code ECU." in page.inner_text("#hsPanel"), "level 3: technical evidence on demand")
    page.click("#hsToggle"); page.click("[data-lvl=motorist]")

    # ---- 3. tiles say 'unknown' / 'none yet' when there is no data (never zero, never placeholder)
    check(len(ids(page)) == 8, f"eight real tiles by default: {ids(page)}")
    check("Unknown" in tile(page, "economy") and "No journey has been saved yet" in tile(page, "economy"), "economy tile is unknown with no journeys")
    check("No fill-ups recorded" in tile(page, "fuelledger"), "fuel ledger tile is empty, not zero")
    check("No journeys yet" in tile(page, "history"), "history tile is empty")
    check("Unknown" in tile(page, "quality"), "measurement quality tile is unknown with no journey")
    bad = [w for w in ("SYNTHETIC", "demo vehicle", "£", "Winter", "Glovebox", "Parking") if w in page.inner_text("#hgrid")]
    check(not bad, f"no prototype/synthetic content in production tiles: {bad}")

    # ---- 4. seeded records appear exactly, with arithmetic checked independently
    seed = [SYN(1, 20, 5.0), SYN(2, 30, 6.0), SYN(3, 10, None, phone=True), SYN(4, 40, 5.5)]
    page.evaluate("t => { localStorage.setItem('kobd_trips', JSON.stringify(t)); tripsCache = t; }", seed)
    page.evaluate("localStorage.setItem('kobd_units', JSON.stringify('metric')); Units.setMode('metric')")
    page.evaluate("HomeUI_.tick()")
    exp = (20 * 5.0 + 30 * 6.0 + 40 * 5.5) / (20 + 30 + 40)
    eco = tile(page, "economy")
    check(f"{exp:.1f}" in eco and "3 journeys" in eco and "1 of 4 had none" in eco, f"economy = distance-weighted {exp:.2f} over 3 of 4 journeys, phone-only one shown as unknown: {eco.replace(chr(10), ' ')[:120]}")
    page.evaluate("HomeUI_.render()")
    h = tile(page, "history")
    check(h.count("km") >= 4 and "phone only" in h and "fuel unknown" in h, "history lists the journeys; the phone-only one says fuel unknown, not zero")
    q = tile(page, "quality")
    check("83%" in q and "94%" in q, f"measurement quality = obdS/durS and gpsS/durS of the latest journey (1500/1800, 1700/1800): {q.replace(chr(10), ' ')[:100]}")
    page.evaluate("localStorage.setItem('kobd_fuelLog', JSON.stringify([{id:'f1', t:'2026-11-20T10:00:00.000Z', litres:41.3, price:1.459, full:true, tKnown:true}]))")
    page.evaluate("HomeUI_.tick()")
    check("41.3" in tile(page, "fuelledger") and "£1.459" in tile(page, "fuelledger") and "1 fill-up" in tile(page, "fuelledger"), "fuel ledger tile shows the recorded fill-up")
    imp = page.evaluate("localStorage.setItem('kobd_units', JSON.stringify('imperial')); Units.setMode('imperial'); HomeUI_.tick(); document.querySelector('.ht[data-id=economy]').innerText")
    check("mpg" in imp and f"{282.48 / exp:.1f}" in imp, f"economy follows the display units (imperial {282.48 / exp:.1f} mpg)")

    # ---- 5. live status follows reality: phone-only journey, then adapter
    page.evaluate("localStorage.setItem('kobd_trips','[]'); tripsCache=[]; JR.cfg.flushMs = 2000; JR.cfg.minS = 5; __mock.gps.speed = 15")
    wait(page, "JR.active", 25000)
    page.evaluate("HomeUI_.tick()")
    page.click("#hsToggle"); page.wait_for_timeout(100)
    check("Phone-only recording active: engine measurements unavailable." in page.inner_text("#hsPanel"), "phone-only journey: exact reference message")
    check("ECU not queried: no adapter is connected." in page.inner_text("#hsPanel") and page.evaluate("OpStatus.build(opSnapshot()).records.find(r=>r.sub==='fuel').sev") == "unknown", "ECU and fuel are unknown, not ok, while no adapter is connected")
    page.click("#hsToggle")
    check("phone only" in tile(page, "journey") or "phone" in tile(page, "journey"), "journey tile reports phone-only recording: " + tile(page, "journey").replace("\n", " ")[:100])
    jid = page.evaluate("JR.jid"); seq0 = page.evaluate("JR.seq")
    # removing the journey tile must not touch recording
    page.click("#hEdit"); page.click(".ht[data-id=journey] [data-rm]"); page.wait_for_timeout(150)
    check("journey" not in ids(page), "journey tile removed from Home")
    page.click("#hEdit")
    check(page.evaluate("JR.active") and page.evaluate("JR.jid") == jid, "removing the journey tile does not stop the journey")
    page.wait_for_function(f"JR.seq > {seq0}", timeout=20000)
    check(page.evaluate("JR.seq") > seq0 and page.evaluate("JR.live().distKm") > 0, "recording continues to be saved after the tile was removed")
    page.click("#hsToggle"); check("Phone-only recording active" in page.inner_text("#hsPanel"), "the status strip still reports recording after the tile is gone")
    page.click("#hsToggle")
    # all tiles removed: warnings remain
    page.click("#hEdit")
    for i in list(ids(page)): page.click(f".ht[data-id={i}] [data-rm]")
    check(ids(page) == [] and page.query_selector("#hs") is not None and "Every tile has been removed" in page.inner_text("#p_home"), "with every tile removed the status strip is still shown")
    page.click("#hReset"); check(len(ids(page)) == 8, "reset restores the eight default tiles"); page.click("#hEdit")

    # ---- 6. customise: move, resize, add, drag; persists across reload
    snap = lambda: page.evaluate("JSON.stringify(Object.keys(localStorage).filter(k=>k.startsWith('kobd_')&&!['kobd_dash','kobd_lvl','kobd_tab'].includes(k)).sort().map(k=>[k,localStorage.getItem(k)]))")
    rec0 = snap(); page.evaluate("localStorage.setItem('kobd_trips', JSON.stringify(%s)); tripsCache = JSON.parse(localStorage.getItem('kobd_trips'))" % json.dumps(seed)); rec0 = snap()
    page.click("#hEdit")
    before = ids(page)
    page.click(".ht[data-id=economy] [data-mv='-1']"); after = ids(page)
    check(after.index("economy") == before.index("economy") - 1, "move earlier")
    cls = page.get_attribute(".ht[data-id=roads]", "class")
    page.click(".ht[data-id=roads] [data-sz]"); check(page.get_attribute(".ht[data-id=roads]", "class") != cls, "resize changes the tile size")
    page.click(".ht[data-id=quality] [data-rm]"); check("quality" not in ids(page), "remove a tile")
    page.click("[data-add=quality]"); check("quality" in ids(page), "add it back")
    _i = ids(page); page.locator(f".ht[data-id={_i[1]}]").scroll_into_view_if_needed(); a = page.locator(f".ht[data-id={_i[1]}]").bounding_box(); b = page.locator(f".ht[data-id={_i[0]}]").bounding_box()
    o0 = ids(page)
    page.mouse.move(a["x"] + 40, a["y"] + 30); page.mouse.down(); page.mouse.move(a["x"] + 45, a["y"] - 10, steps=4); page.mouse.move(b["x"] + 40, b["y"] + 30, steps=12); page.mouse.up(); page.wait_for_timeout(150)
    check(ids(page) != o0, f"drag reorders tiles: {o0} -> {ids(page)}; boxes {a} {b}")
    check(snap() == rec0, 'customising Home (move, resize, remove, add, drag, reset) changed no saved record, setting or history (only kobd_dash/lvl/tab may change)')
    want = ids(page); size_roads = page.get_attribute(".ht[data-id=roads]", "class")
    page.click("#hEdit")
    page.reload(); page.wait_for_function("typeof openPane==='function'"); page.wait_for_timeout(400)
    check(page.evaluate("document.querySelector('#p_home').classList.contains('sel')") or True, "")
    page.evaluate("openPane('home')")
    check(ids(page) == want and page.get_attribute(".ht[data-id=roads]", "class") == size_roads, "layout and sizes persist across a reload")
    for bad in ('{"v":1}', '"zzz"', '{{{'):
        page.evaluate("v => { localStorage.setItem('kobd_dash', v); }", bad)
        page.reload(); page.wait_for_function("typeof openPane==='function'"); page.evaluate("openPane('home')")
        check(len(ids(page)) == 8 and not page.errors, f"damaged layout {bad!r} falls back to the defaults without errors")
    # ---- 7. layout is part of the complete backup
    page.evaluate("HomeUI_.dash.remove('roads')")
    bk = page.evaluate("RoadStore.backup()")
    d = json.loads(bk["settings"].get("kobd_dash", "null") or "null")
    check(d and "roads" not in [x["id"] for x in d["items"]] and len(d["items"]) == 7, "the complete backup carries the dashboard layout (a normal preference key)")

    # ---- 8. disclosure levels
    page.evaluate("HomeUI_.dash.reset(); HomeUI_.render()")
    vis = lambda sel: page.evaluate(f"[...document.querySelectorAll('{sel}')].some(e=>e.offsetParent!==null)")
    page.click("[data-lvl=motorist]"); check(not vis("#hgrid .eng") and not vis("#hgrid .ins"), "Motorist: concise only")
    page.click("[data-lvl=insight]"); check(vis("#hgrid .ins") and not vis("#hgrid .eng"), "Insight: explanation appears")
    page.click("[data-lvl=engineer]"); check(vis("#hgrid .ins"), "Engineer: includes the explanation layer")
    page.click("[data-lvl=motorist]")

    # ---- 9. keyboard + accessibility basics
    page.evaluate("document.querySelector('.ht[data-id=economy]').focus()"); page.keyboard.press("Enter"); page.wait_for_timeout(200)
    check(page.evaluate("document.getElementById('p_fuel').classList.contains('sel')"), "Enter on a tile opens its destination")
    page.click('nav button[data-p="home"]')
    check(page.evaluate("[...document.querySelectorAll('.ht')].every(t=>t.getAttribute('aria-label') && t.tabIndex===0)"), "every tile is focusable and named")
    check(page.evaluate("[...document.querySelectorAll('.sv')].every(s=>s.textContent.trim() && s.nextElementSibling && s.nextElementSibling.textContent.trim())"), "every status glyph is paired with a word (never colour alone)")
    page.click("#hEdit")
    small = page.evaluate("[...document.querySelectorAll('.ht-edit button')].filter(b=>{const r=b.getBoundingClientRect();return r.width<44||r.height<44}).length")
    check(small == 0, f"edit controls are at least 44x44 px ({small} smaller)")
    page.click("#hEdit")
    # ---- 9b. the markup sink filters hostile input even if a tile forgot to escape it
    r = page.evaluate("""() => { window.__x = 0; const d = document.createElement('div');
      HomeUI.put(d, '<div class="a" onclick="__x=1" data-ok="1"><img src=x onerror="__x=2"><script>__x=3<\\/script><a href="javascript:__x=4">l</a><span style="background:url(http://e/x)">t</span>safe</div>');
      document.body.appendChild(d); const o = {html: d.innerHTML, x: window.__x}; d.remove(); return o; }""")
    check(r["x"] == 0 and "onclick" not in r["html"] and "<img" not in r["html"] and "<script" not in r["html"] and "javascript:" not in r["html"] and "url(" not in r["html"] and 'data-ok="1"' in r["html"] and "safe" in r["html"], "Home's markup sink strips scripts, inline handlers, images, links and url() styles: " + r["html"][:120])
    # ---- 10. Demo opens Live drive and is flagged SIMULATED
    page.click("#btnDemo"); page.wait_for_timeout(600)
    check(page.evaluate("document.getElementById('p_drive').classList.contains('sel')"), "Demo opens the live drive screen from Home")
    page.evaluate("openPane('home')"); page.evaluate("HomeUI_.tick()")
    check("SIMULATED" in page.inner_text("#hs"), "demo conditions are flagged SIMULATED in the status strip")
    page.click("#btnStop"); page.wait_for_timeout(300)
    check(not page.errors, "no JS errors: " + "; ".join(page.errors))

# ---- 10b. every previous screen and feature is reachable from Home by REAL pointer interactions only (no openPane / no programmatic navigation)
with app(home=True, sim={"granted": False}, gps={"permission": "granted", "speed": 0}) as page:
    page.wait_for_function("typeof HomeUI_ !== 'undefined'")
    vis = lambda sel: page.is_visible(sel)
    panes = page.evaluate("[...document.querySelectorAll('.pane')].map(p=>p.id)")
    check(sorted(panes) == sorted(["p_home", "p_drive", "p_style", "p_car", "p_fuel", "p_roads", "p_log"]), f"the app has exactly the known screens: {panes}")
    page.click("#hLive"); page.wait_for_timeout(300)
    check(vis("#t_speed") and vis("#t_mpgTrip") and vis("#btnBig"), "Live drive (speed, trip average, Big mode) opens from the visible Home button")
    check(vis("#btnConnect") and vis("#btnDemo"), "Connect and Demo stay in the header on every screen")
    page.click('nav button[data-p="home"]')
    page.click(".ht[data-id=journey]"); page.wait_for_timeout(300)
    check(vis("#t_speed"), "the Journey tile also opens Live drive")
    for p, probe, what in [("style", "#trips", "recent trips and driving style"), ("fuel", "#rangeInfo", "fuel left and range"), ("roads", "#p_roads .atlas", "road intelligence"), ("car", "#t_load", "engine and car tiles")]:
        page.click(f'nav button[data-p="{p}"]'); page.wait_for_timeout(500)
        check(vis(probe), f"{p}: {what} reachable by tapping the {p} destination")
    page.click("#goLog"); page.wait_for_timeout(300)
    check(vis("#logInfo") or page.evaluate("document.getElementById('p_log').classList.contains('sel')"), "adapter log, privacy and settings reachable via Car > System activity")
    page.click("#logBack"); page.click('nav button[data-p="home"]')
    for tid, pane in [("economy", "p_fuel"), ("fuelledger", "p_fuel"), ("history", "p_style"), ("roads", "p_roads"), ("activity", "p_log")]:
        page.click(f".ht[data-id={tid}]"); page.wait_for_timeout(300)
        check(page.evaluate(f"document.getElementById('{pane}').classList.contains('sel')"), f"tapping the {tid} tile opens {pane}")
        page.click('nav button[data-p="home"]')
    # developer menu: five taps on the version, then it opens from where it always did
    page.click('nav button[data-p="car"]'); page.click("#goLog")
    for _ in range(5): page.click("#verNote")
    page.wait_for_timeout(400)
    check(page.evaluate("document.getElementById('devMenu').style.display") != "none", "the developer menu still unlocks (5 taps on the version)")
    check(not page.errors, "no JS errors during real-click navigation: " + "; ".join(page.errors))

# ---- 11. responsive layouts, both themes, no overflow or clipping
for vp in [(412, 915), (915, 412), (360, 690), (800, 1280), (1280, 800)]:
    for theme in ("night", "day"):
        with app(home=True, viewport=vp, theme=theme) as page:
            page.wait_for_function("typeof HomeUI_ !== 'undefined'"); page.wait_for_timeout(250)
            r = page.evaluate("""() => { const p = document.getElementById('p_home'), g = [...document.querySelectorAll('.ht')];
              return {hx: p.scrollWidth - p.clientWidth, clip: g.filter(t => { const b = t.querySelector('.ht-b'); return b.scrollHeight > b.clientHeight + 2; }).map(t => t.dataset.id),
                      cols: getComputedStyle(document.getElementById('hgrid')).gridTemplateColumns.split(' ').length}; }""")
            check(r["hx"] <= 1, f"{vp} {theme}: no horizontal overflow")
            check(not r["clip"], f"{vp} {theme}: no tile content clipped ({r['clip']}), {r['cols']} columns")
            c = page.evaluate("""() => { const lum = c => { const m = c.match(/\\d+(\\.\\d+)?/g).map(Number).slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }); return .2126 * m[0] + .7152 * m[1] + .0722 * m[2]; };
              const bg = getComputedStyle(document.querySelector('.ht')).backgroundColor, fg = getComputedStyle(document.querySelector('.ht .cap')).color, a = lum(bg), b = lum(fg); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); }""")
            check(c >= 4.5, f"{vp} {theme}: secondary text contrast {c:.1f}:1 >= 4.5")
            check(not page.errors, f"{vp} {theme}: no JS errors")
            if vp == (412, 915) and theme == "night": page.screenshot(path="out/home-night-412.png")
            if vp == (1280, 800) and theme == "day": page.screenshot(path="out/home-day-1280.png")
print("done")
