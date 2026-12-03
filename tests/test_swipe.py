"""v6.8.0 milestone 3: horizontal swipe between the five destinations, driven through the browser's REAL touch input pipeline (CDP Input.dispatchTouchEvent), plus every guard:
map, slider, text field, select, horizontally scrolling strip, tile drag, Live drive, edges, vertical scroll, short or slow gestures, pinch, open dialogs. Direct navigation stays. SYNTHETIC."""
from common import app, check

def swipe(page, cdp, x1, y1, x2, y2, steps=8, ms=0):
    pt = lambda x, y: [{"x": x, "y": y, "id": 1}]
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pt(x1, y1)})
    for i in range(1, steps + 1): cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pt(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps)})
    if ms: page.wait_for_timeout(ms)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}); page.wait_for_timeout(120)
cur = lambda page: page.evaluate("document.querySelector('.pane.sel').id")
def sy(page):   # a y position that is NOT on the Roads map (the map keeps its own gestures); elsewhere any y works
    if cur(page) == "p_roads" and page.query_selector(".atlas-head"):
        b = page.locator(".atlas-head").bounding_box(); return int(b["y"] + b["height"] / 2)
    return 500

with app(home=True, has_touch=True, viewport=(412, 915), sim={"granted": False}, gps={"permission": "granted", "speed": 0}) as page:
    cdp = page.context.new_cdp_session(page); page.wait_for_function("typeof Swipe !== 'undefined'")
    check(page.evaluate("Swipe.ORDER.join()") == "home,style,fuel,roads,car", "swipe order is Home, Journeys, Fuel, Roads, Car")
    W = 412
    # forward through all five, then stop at the end; back again
    for want in ["p_style", "p_fuel", "p_roads", "p_car"]:
        swipe(page, cdp, 300, sy(page), 100, sy(page) + 5); check(cur(page) == want, f"swipe left opens {want}")
    swipe(page, cdp, 300, 500, 100, 500); check(cur(page) == "p_car", "swipe left on the last destination does nothing")
    for want in ["p_roads", "p_fuel", "p_style", "p_home"]:
        swipe(page, cdp, 100, sy(page), 300, sy(page) - 5); check(cur(page) == want, f"swipe right opens {want}")
    swipe(page, cdp, 100, 500, 300, 500); check(cur(page) == "p_home", "swipe right on Home does nothing")
    check(page.evaluate("document.querySelector('nav button.sel').dataset.p") == "home", "the bottom bar follows")
    # direct navigation still works, and swiping continues from wherever it lands
    page.click('nav button[data-p="fuel"]'); swipe(page, cdp, 300, 500, 100, 500); check(cur(page) == "p_roads", "direct tap to Fuel, then swipe left opens Roads")
    # --- guards
    page.click('nav button[data-p="home"]')
    swipe(page, cdp, 300, 500, 300, 100, steps=8); check(cur(page) == "p_home", "a vertical scroll gesture never navigates")
    swipe(page, cdp, 300, 500, 180, 585); check(cur(page) == "p_home", "a diagonal drag (|dy| > half |dx|) never navigates")
    swipe(page, cdp, 300, 500, 250, 500); check(cur(page) == "p_home", "a short drag never navigates")
    swipe(page, cdp, 300, 500, 100, 500, ms=1000); check(cur(page) == "p_home", "a slow drag (over 800 ms) never navigates")
    swipe(page, cdp, 8, 500, 250, 500); check(cur(page) == "p_home", "a drag that starts at the screen edge is left to the system back gesture")
    swipe(page, cdp, 405, 500, 100, 500); check(cur(page) == "p_home", "a drag that starts at the right edge never navigates")
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": 300, "y": 500, "id": 1}, {"x": 200, "y": 500, "id": 2}]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": 150, "y": 500, "id": 1}, {"x": 60, "y": 500, "id": 2}]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}); page.wait_for_timeout(100); check(cur(page) == "p_home", "a two-finger gesture (pinch) never navigates")
    # controls with their own horizontal meaning: inject one of each into Home and swipe ON it
    page.evaluate("""() => { const d = document.createElement('div'); d.id = 'fx'; d.style.cssText = 'position:relative;padding:8px';
      d.innerHTML = '<input id="fxr" type="range" min="0" max="100" value="50" style="width:300px;display:block"><input id="fxt" type="text" value="abcdefghijklmnopqrstuvwxyz" style="width:300px;display:block"><select id="fxs" style="width:300px;display:block"><option>a</option></select><div id="fxh" class="scrollx" style="width:300px;overflow-x:auto;display:flex"><span style="flex:none;width:900px">wide</span></div>';
      document.getElementById('p_home').prepend(d); }""")
    page.evaluate("document.getElementById('p_home').scrollTop = 0")
    for sel, label in [("#fxr", "a slider"), ("#fxt", "a text field"), ("#fxs", "a select"), ("#fxh", "a horizontally scrolling strip")]:
        bb = page.locator(sel).bounding_box(); y = bb["y"] + bb["height"] / 2
        swipe(page, cdp, bb["x"] + 250, y, bb["x"] + 40, y); check(cur(page) == "p_home", f"a swipe that starts on {label} does not change destination")
    # edit mode: dragging tiles must not navigate
    page.evaluate("document.getElementById('fx').remove()"); page.click("#hEdit")
    tb = page.locator(".ht").first.bounding_box(); swipe(page, cdp, tb["x"] + 300, tb["y"] + 60, tb["x"] + 60, tb["y"] + 62); check(cur(page) == "p_home", "in tile edit mode a horizontal drag never navigates")
    page.click("#hEdit")
    # Live drive is never swiped away
    page.click("#hLive"); page.wait_for_timeout(200); swipe(page, cdp, 300, 450, 100, 450); check(cur(page) == "p_drive", "Live drive ignores swipes (no accidental navigation while driving)")
    page.click('nav button[data-p="home"]')
    # Roads map pan, an open map overlay, an open dialog
    page.click('nav button[data-p="roads"]'); page.wait_for_timeout(500)
    if page.query_selector("#roads-map"):
        mb = page.locator("#roads-map").bounding_box()
        swipe(page, cdp, mb["x"] + 300, mb["y"] + 100, mb["x"] + 60, mb["y"] + 100); check(cur(page) == "p_roads", "panning the Roads map never navigates")
    page.evaluate("document.getElementById('mapView').classList.add('show')"); swipe(page, cdp, 300, sy(page), 100, sy(page)); check(cur(page) == "p_roads", "with the trip map open a swipe never navigates"); page.evaluate("document.getElementById('mapView').classList.remove('show')")
    page.evaluate("(() => { const d = document.createElement('dialog'); d.id = 'fxd'; d.textContent = 'x'; document.body.appendChild(d); d.showModal(); })()")
    swipe(page, cdp, 300, sy(page), 100, sy(page)); check(cur(page) == "p_roads", "with a dialog open a swipe never navigates"); page.evaluate("document.getElementById('fxd').close(); document.getElementById('fxd').remove()")
    swipe(page, cdp, 300, sy(page), 100, sy(page)); check(cur(page) == "p_car", "after the dialog closes, swiping works again")
    check(not page.errors, "no JS errors: " + "; ".join(page.errors))
