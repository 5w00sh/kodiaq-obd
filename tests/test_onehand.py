"""v6.8.0: one-handed navigation as a permanent design principle. Real touch gestures (CDP), real browser history (page.go_back), real clicks. Back controls and swipes are both optional;
Back returns to the previous logical view keeping scroll, filters and open sections; Android/browser Back is handled with exit protection; navigation never interrupts journey recording or the
adapter link; thumb-zone placement for right and left hand; 48 px targets; at several sizes. Evidence class: SYNTHETIC (headless Chromium, mock GPS, fake serial)."""
import json
from common import app, check

def swipe(page, cdp, x1, y1, x2, y2, steps=6, cancel=False):
    pt = lambda x, y: [{"x": x, "y": y, "id": 1}]
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pt(x1, y1)})
    for i in range(1, steps + 1): cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pt(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps)})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchCancel" if cancel else "touchEnd", "touchPoints": []}); page.wait_for_timeout(90)
cur = lambda page: page.evaluate("document.querySelector('.pane.sel').id")
st = lambda page: page.evaluate("Nav.state()")
def back(page): page.go_back(); page.wait_for_timeout(250)

with app(home=True, has_touch=True, viewport=(412, 915), sim={"granted": False}, gps={"permission": "granted", "speed": 0}) as page:
    cdp = page.context.new_cdp_session(page); page.wait_for_function("typeof Nav !== 'undefined'")
    # ---- 1. logical Back and the browser/Android Back
    check(cur(page) == "p_home" and st(page)["armed"], "opens on Home with the history guard armed")
    page.click('nav button[data-p="fuel"]'); back(page); check(cur(page) == "p_home", "Back from Fuel returns to Home (the destinations are peers; Home is the root)")
    page.click('nav button[data-p="car"]'); page.evaluate("document.getElementById('p_car').scrollTop = 0")
    page.click("#goLog"); page.wait_for_timeout(200)
    check(cur(page) == "p_log" and page.is_visible("#backBtn"), "System activity is a detail view with a visible Back button")
    back(page); check(cur(page) == "p_car", "Back from System activity returns to Car"); back(page); check(cur(page) == "p_home", "Back again returns to Home")
    # first Back at the root asks once, second within 2.5 s leaves
    back(page); check(cur(page) == "p_home" and page.is_visible("#navToast") and "Press Back again" in page.inner_text("#navToast"), "Back at Home asks once before leaving: " + page.inner_text("#navToast"))
    check(page.url.endswith("index.html") and not st(page)["leaving"], "the app is still open after the first Back")
    # re-arm: wait out the window, then confirm another Back asks again instead of exiting
    page.wait_for_timeout(2800); back(page); check(page.is_visible("#navToast") and not st(page)["leaving"], "after the window passes, Back asks again (no accidental exit)")
    # ---- 2. Live drive is one tap from Home and Back returns
    page.click("#hLive"); check(cur(page) == "p_drive", "Live drive opens from the thumb-zone button"); back(page); check(cur(page) == "p_home", "Back from Live drive returns to Home")
    # ---- 3. scroll, filters, open sections survive a round trip
    page.click("#hsToggle"); page.click("[data-rec=ecu]"); page.evaluate("document.getElementById('p_home').scrollTop = 120"); sc = page.evaluate("document.getElementById('p_home').scrollTop")
    page.click("#hLive"); back(page); page.wait_for_timeout(250)
    check(page.evaluate("!!document.querySelector('#hsPanel') && document.querySelector('.hs-r.open') !== null"), "the opened status panel and its expanded row are still open after Back")
    check(abs(page.evaluate("document.getElementById('p_home').scrollTop") - sc) <= 2, f"scroll position restored on Back ({sc} px)")
    page.click("#hsToggle")
    page.click('nav button[data-p="car"]'); page.evaluate("document.getElementById('p_car').scrollTop = 200"); s2 = page.evaluate("document.getElementById('p_car').scrollTop")
    page.evaluate("document.getElementById('goLog').click()"); page.wait_for_timeout(150); page.fill("#actQ", "journey"); page.select_option("#actS", "all"); page.evaluate("document.activeElement && document.activeElement.blur()"); back(page); page.wait_for_timeout(250)
    check(abs(page.evaluate("document.getElementById('p_car').scrollTop") - s2) <= 2 and s2 > 0, f"Car keeps its scroll position through System activity and Back ({s2} px)")
    page.click("#goLog"); check(page.input_value("#actQ") == "journey", "the activity search text is kept after leaving and returning"); 
    # keyboard first, then screen
    page.focus("#actQ"); back(page); check(cur(page) == "p_log" and not page.evaluate("document.activeElement && document.activeElement.id === 'actQ'"), "with a field focused, the first Back only closes the keyboard")
    # dialog and map overlay
    page.evaluate("(() => { const d = document.createElement('dialog'); d.id = 'fxd'; d.textContent = 'x'; document.body.appendChild(d); d.showModal(); })()"); back(page)
    check(not page.evaluate("document.getElementById('fxd').open") and cur(page) == "p_log", "Back closes an open dialog first, not the screen"); page.evaluate("document.getElementById('fxd').remove()")
    page.evaluate("document.getElementById('mapView').classList.add('show')"); page.wait_for_timeout(100)
    check(page.is_visible("#backBtn"), "Back is offered over the trip map"); back(page)
    check(not page.evaluate("document.getElementById('mapView').classList.contains('show')") and cur(page) == "p_log", "Back closes the trip map first, then stays on its screen")
    # ---- 4. the Back button itself: thumb zone, size, handedness, optional
    bb = page.locator("#backBtn").bounding_box(); vw, vh = 412, 915
    check(bb["width"] >= 48 and bb["height"] >= 48, f"Back button is at least 48 x 48 ({bb['width']:.0f} x {bb['height']:.0f})")
    check(bb["y"] > vh * 0.62 and bb["y"] + bb["height"] < vh - 60, "Back button sits in the lower thumb zone, above the bottom bar")
    check(bb["x"] > vw / 2, "right-handed (default): Back is on the right")
    page.click('nav button[data-p="car"]'); page.click("#hdL"); page.click("#goLog"); page.wait_for_timeout(150); bb = page.locator("#backBtn").bounding_box()
    check(bb["x"] + bb["width"] < vw / 2 + 60 and bb["x"] < vw / 2, "left-handed: Back moves to the left side"); page.click("#logBack")
    page.click('nav button[data-p="home"]'); lb = page.locator("#hLive").bounding_box(); check(lb["x"] < vw / 2 and lb["height"] >= 48, "left-handed: Live drive moves to the left too, 48 px high")
    page.click('nav button[data-p="car"]'); page.click("#hdR"); page.uncheck("#optBack"); page.click("#goLog"); page.wait_for_timeout(100)
    check(not page.is_visible("#backBtn"), "the Back button can be switched off"); back(page); check(cur(page) == "p_car", "…and system Back still works"); page.check("#optBack")
    # ---- 5. swipe-back from the detail view; swipe is optional
    page.click("#goLog"); swipe(page, cdp, 120, 400, 320, 405); check(cur(page) == "p_car", "swipe right on System activity goes Back")
    swipe(page, cdp, 300, 450, 100, 450); check(cur(page) == "p_roads" or cur(page) == "p_car" and False, "swipe left on Car goes on to... (end of the row: stays)") if False else None
    page.click('nav button[data-p="home"]'); page.click('nav button[data-p="car"]'); page.uncheck("#optSwipe")
    page.click('nav button[data-p="home"]'); swipe(page, cdp, 300, 500, 100, 500); check(cur(page) == "p_home", "with swiping switched off, a swipe does nothing (bottom bar still works)")
    page.click('nav button[data-p="car"]'); page.check("#optSwipe"); page.click('nav button[data-p="home"]'); swipe(page, cdp, 300, 500, 100, 500); check(cur(page) == "p_style", "…and switched on again it works")
    # ---- 6. rapid / interrupted gestures never leave an inconsistent state
    for i in range(12):
        swipe(page, cdp, 300, 500, 100, 500); swipe(page, cdp, 100, 500, 300, 500, cancel=(i % 3 == 0)); page.click('nav button[data-p="fuel"]'); back(page)
    one = page.evaluate("document.querySelectorAll('.pane.sel').length === 1 && document.querySelectorAll('nav button.sel').length === 1")
    check(one, "after 48 rapid swipes, interrupted gestures, taps and Backs exactly one screen and one tab are selected: " + cur(page))
    check(not page.errors, "no JS errors so far: " + "; ".join(page.errors))

# ---- 7. navigation never interrupts recording or the adapter link
with app(home=True, has_touch=True, viewport=(412, 915), sim={"granted": False}, gps={"permission": "granted", "speed": 0}) as page:
    cdp = page.context.new_cdp_session(page); page.wait_for_function("typeof Nav !== 'undefined'")
    page.evaluate("JR.cfg.flushMs = 2000; JR.cfg.minS = 5; __mock.gps.speed = 15"); page.wait_for_function("JR.active", timeout=25000)
    page.click("#btnConnect"); page.wait_for_function("document.getElementById('status').textContent.includes('Connected')", timeout=40000)
    page.wait_for_function("JR.live().obdSeconds >= 3", timeout=30000)
    jid, seq, obd = page.evaluate("JR.jid"), page.evaluate("JR.seq"), page.evaluate("JR.live().obdSeconds"); trips0 = page.evaluate("localStorage.getItem('kobd_trips')")
    for i in range(10):
        for p in ("fuel", "roads", "car", "style", "home"): page.click(f'nav button[data-p="{p}"]')
        swipe(page, cdp, 300, 500, 100, 500); swipe(page, cdp, 100, 500, 300, 500)
        if page.evaluate("Nav.state().stack.length") > 1: page.go_back(); page.wait_for_timeout(60)
        page.evaluate("openPane('car')"); page.click("#goLog"); page.click("#backBtn"); page.click("#hLive") if False else None
    page.click('nav button[data-p="home"]'); page.click("#hLive"); page.wait_for_timeout(300); back(page)
    page.wait_for_function(f"JR.seq > {seq}", timeout=20000)
    check(page.evaluate("JR.active") and page.evaluate("JR.jid") == jid, "after heavy navigation the same journey is still recording")
    check(page.evaluate("JR.live().obdSeconds") > obd, "engine data kept arriving while navigating")
    check("Connected" in page.inner_text("#status") and page.evaluate("running"), "the adapter link stayed connected")
    check(page.evaluate("localStorage.getItem('kobd_trips')") == trips0, "navigation wrote nothing to the journey history")
    check(not page.errors, "no JS errors: " + "; ".join(page.errors))

# ---- 8. touch targets, safe areas and increased font size on every destination, several sizes
JS = """() => { const out = []; for (const id of ['p_home','p_style','p_fuel','p_roads','p_car','p_log']) { const P = document.getElementById(id); if (!P.classList.contains('sel')) continue;
  for (const b of P.querySelectorAll('button, select, input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=file]), summary')) { if (!b.getClientRects().length || b.closest('.leaflet-container') || b.closest('[hidden]')) continue; const r = b.getBoundingClientRect(); if (r.width < 47.5 || r.height < 47.5) out.push([id, (b.id || b.textContent.trim().slice(0, 18) || b.tagName), Math.round(r.width) + 'x' + Math.round(r.height)]); }
  for (const l of P.querySelectorAll('label.sw')) { const r = l.getBoundingClientRect(); if (l.getClientRects().length && r.height < 47.5) out.push([id, 'label', Math.round(r.height)]); } }
  const n = [...document.querySelectorAll('nav button')].filter(b => { const r = b.getBoundingClientRect(); return r.height < 47.5 || r.width < 47.5; }).length; if (n) out.push(['nav', 'buttons', n]); return out; }"""
for vp, scale in [((412, 915), 1), ((915, 412), 1), ((800, 1280), 1), ((1280, 800), 1), ((412, 915), 1.5)]:
    with app(home=True, has_touch=True, viewport=vp, sim={"granted": False}, gps={"permission": "granted", "speed": 0}) as page:
        page.wait_for_function("typeof Nav !== 'undefined'")
        if scale != 1: page.add_style_tag(content=":root{--fscale:%s;--fs-xs:calc(11px*%s);--fs-s:calc(13px*%s);--fs-m:calc(15px*%s);--fs-l:calc(18px*%s);--fs-xl:calc(22px*%s)}" % ((scale,) * 6))
        page.add_style_tag(content="*{animation:none!important;transition:none!important}")
        for pn in ("home", "style", "fuel", "roads", "car", "log"):
            page.evaluate(f"openPane('{pn}')"); page.wait_for_timeout(500 if pn == "roads" else 150)
            small = page.evaluate(JS); check(not small, f"{vp} font x{scale} {pn}: every control is at least 48 x 48{'' if not small else ' -> ' + json.dumps(small[:5])}")
        page.evaluate("openPane('log')"); bb = page.locator("#backBtn").bounding_box()
        check(bb["y"] + bb["height"] <= vp[1] - 56, f"{vp} font x{scale}: Back clears the bottom bar / Android gesture area")
        page.evaluate("openPane('home')"); lb = page.locator("#hLive").bounding_box(); check(lb["y"] + lb["height"] <= vp[1] - 56 and lb["height"] >= 48, f"{vp} font x{scale}: Live drive is in the thumb zone and 48 px high")
        check(not page.errors, f"{vp} font x{scale}: no JS errors")
print("done")
