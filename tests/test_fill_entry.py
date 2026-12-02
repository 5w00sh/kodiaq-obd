"""Test 40 (v6.7.3): fill-up entry. Synthetic data only (fictional dates and amounts, no places, no real purchase).
Original bug (6.7.2, Pixel): tapping the litres box opened the Android keyboard, the viewport shrank, fitFill() hid the card (display:none) under the
user's finger, the input lost focus and the keyboard closed: nothing could be typed. Covered here: that, plus the fuel ledger on the Fuel tab
(add / complete later / edit / delete without duplicates, price + discount + receipt rounding, calibration recomputed once, history preserved)."""
import json, time
from datetime import datetime, timezone
from common import app, check, OUT

def ls(page, key): return json.loads(page.evaluate(f"localStorage.getItem('kobd_{key}') || 'null'"))
def wait(page, expr, t=20000): page.wait_for_function(expr, timeout=t)
def ms(s): return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp() * 1000)
def seed(page, ledger=False, **kv):
    """Seed legacy v6.7.2-shaped data BEFORE the page scripts run, once per tab (sessionStorage guard, so a later reload keeps what the app wrote)."""
    reset = "" if ledger else "for (const k of ['fuelLogMig','fuelLog','obdCum','calBase','fuelDrafts']) localStorage.removeItem('kobd_' + k);"
    page.context.add_init_script("if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); " + reset +
                                 f" for (const [k, v] of Object.entries({json.dumps(kv)})) localStorage.setItem('kobd_' + k, JSON.stringify(v)); }}")
    page.reload(); page.wait_for_timeout(600)
def connect(page):
    page.evaluate("__mock.cruise = 0")                                                     # parked at the pump (the mock cruises by default)
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('Connected')")
def goto_fuel(page): page.click('nav button[data-p="fuel"]'); page.wait_for_timeout(400)

FILL = "2026-12-01T17:00:00.000Z"
def det(after=97, obd=None):
    d = {"date": FILL, "before": 30, "after": after, "estL": 38.9, "receipt": None}
    if obd: d["obd"] = obd
    return d
BASE = dict(fillStarted=True, cal=1.1, tank=58, price=1.459, units="metric", roadMap=True, gpsOn=True, bands=[{"km": 5, "L": 1}] * 9)
TRIPS = [{"date": "2026-11-20T08:00:00Z", "km": 50, "miles": 31.1, "litres": 3.0, "mpg": 45, "end": ms("2026-11-20T09:00:00")},
         {"date": "2026-12-01T17:05:00.000Z", "km": 30, "miles": 18.6, "litres": 1.65, "mpg": 45},
         {"date": "2026-12-02T08:00:00.000Z", "km": 30, "miles": 18.6, "litres": 1.65, "mpg": 45}]     # 60 km and 3.0 L (raw, at x1.1) since the fill
SENSITIVE = ["trips", "bands", "price", "tank", "fillStarted", "units", "roadMap", "gpsOn", "fills"]

def card_state(page):
    return page.evaluate("""(() => { const c = document.getElementById('fillCard'), i = document.getElementById('fillLit'), r = c.getBoundingClientRect(), ir = i.getBoundingClientRect();
      return {shown: c.classList.contains('show'), visible: !!c.offsetParent, focused: document.activeElement === i, val: i.value, fillhide: document.getElementById('p_drive').classList.contains('fillhide'),
              inView: r.top >= 0 && r.bottom <= window.innerHeight && ir.height >= 28 && ir.width >= 80}; })()""")
def inview(page, sel):
    return page.evaluate(f"(() => {{ const r = document.querySelector('{sel}').getBoundingClientRect(); return r.top >= 0 && r.bottom <= window.innerHeight && r.height > 20; }})()")
def entries(page): return [e for e in ls(page, "fuelLog") if e.get("litres")]
def type_into(page, sel, text):
    page.click(sel); page.keyboard.press("Control+A"); page.keyboard.type(text)

# ------------- 1. Drive card with the Android keyboard open: portrait and landscape -------------
for name, vp, kb in (("portrait", (412, 915), 340), ("landscape", (915, 412), 200)):
    with app(viewport=vp) as page:
        seed(page, fillPending=det(), autoFills=[det()], sinceFill={"km": 100.0, "L": 8.0}, **BASE)
        connect(page); wait(page, "document.getElementById('fillCard').classList.contains('show')", 30000)
        s = card_state(page); check(s["shown"] and s["visible"] and s["inView"], f"{name}: card shown and on screen before typing")
        page.click("#fillLit"); page.keyboard.type("4")
        page.set_viewport_size({"width": vp[0], "height": vp[1] - kb})                     # the Android keyboard opens: the viewport shrinks
        page.wait_for_timeout(1500)
        s = card_state(page); check(s["visible"] and s["focused"] and not s["fillhide"] and s["inView"] and s["val"] == "4", f"{name}: keyboard open -> card stays, input keeps focus, '4' kept ({s})")
        page.keyboard.type("2.35"); page.wait_for_timeout(3500)                            # several dashboard refreshes (loop ticks) while typing
        s = card_state(page); check(s["visible"] and s["focused"] and s["val"] == "42.35", f"{name}: '42.35' typed and untouched by refreshes ({s['val']!r})")
        page.screenshot(path=str(OUT / f"fill-entry-{name}-keyboard.png"))
        page.evaluate("__mock.cruise = 3"); page.wait_for_timeout(2500)                    # a speed flicker must not take the card away
        s = card_state(page); check(s["visible"] and s["val"] == "42.35", f"{name}: a speed flicker while typing keeps the card and the value")
        page.evaluate("__mock.cruise = 0")
        page.set_viewport_size({"width": vp[0], "height": vp[1]}); page.wait_for_timeout(800)            # keyboard closes
        s = card_state(page); check(s["visible"] and s["val"] == "42.35", f"{name}: keyboard closed -> value still there")
        page.click("#fillSave"); page.wait_for_timeout(400)
        es = entries(page)
        check(len(es) == 1 and es[0]["litres"] == 42.35 and es[0]["detectedId"] == FILL and es[0]["confirmed"] and ls(page, "fillPending") is None and not page.is_visible("#fillCard"), f"{name}: receipt saved once into the ledger, card gone")
        check(ls(page, "autoFills")[0]["receipt"] == 42.35, f"{name}: detection mirrors the receipt")
        check(not page.errors, f"{name}: no JS errors " + "; ".join(page.errors))

# ------------- 2. driving off keeps the half-typed value; comma decimals; bad input says why -------------
with app() as page:
    seed(page, fillPending=det(), autoFills=[det()], sinceFill={"km": 100.0, "L": 8.0}, **BASE)
    connect(page); wait(page, "document.getElementById('fillCard').classList.contains('show')", 30000)
    page.fill("#fillLit", "17"); page.evaluate("__mock.cruise = 60"); page.wait_for_timeout(6500)
    check(not page.is_visible("#fillCard"), "really driving off (60 km/h for 6 s) hides the card, even half-typed")
    page.evaluate("__mock.cruise = 0"); wait(page, "document.getElementById('fillCard').classList.contains('show')", 20000)
    check(page.input_value("#fillLit") == "17", "back at a stop: same fill-up, the half-typed value is still there")
    page.fill("#fillLit", ""); page.click("#fillSave"); page.wait_for_timeout(200)
    check(page.is_visible("#fillCard") and "litres" in page.inner_text("#fillMsg").lower() and ls(page, "fillPending") is not None, "empty Save says what to type, nothing is saved")
    for bad in ("abc", "400", "1.2.3"):
        page.fill("#fillLit", bad); page.click("#fillSave"); page.wait_for_timeout(200)
        check(page.is_visible("#fillMsg") and not entries(page), f"'{bad}' is rejected with a message")
    page.fill("#fillLit", "42,35"); page.click("#fillSave"); page.wait_for_timeout(300)
    check(entries(page)[0]["litres"] == 42.35, "a comma decimal (42,35) is accepted as 42.35")

# ------------- 3. complete yesterday's fill-up later on the Fuel tab: price, discount, receipt rounding, keyboard, drafts -------------
for name, vp, kb in (("portrait", (412, 915), 340), ("landscape", (915, 412), 200)):
  with app(viewport=vp) as page:
    seed(page, autoFills=[det()], sinceFill={"km": 460.0, "L": 30.0}, trips=TRIPS, fills=[{"date": "2026-11-01", "miles": 300, "litres": 40, "mpg": 34, "km": 482.8}], **BASE)
    legacy_fills = ls(page, "fills"); before = {k: ls(page, k) for k in SENSITIVE}
    check(len(ls(page, "fuelLog")) == 1 and ls(page, "fuelLogMig") == 1 and abs(ls(page, "calBase") - 1.1) < 1e-9, f"{name}: existing history migrated once into the ledger (1 legacy fill; the detected one waits for its receipt)")
    goto_fuel(page)
    check("no receipt yet" in page.inner_text("#fuelList") and "gauge" in page.inner_text("#fuelList"), f"{name}: the detected fill-up is listed as an estimate with no receipt")
    page.click("#fuelList .fladd"); check(page.is_visible("#fuelForm") and page.evaluate("document.activeElement.id") == "ff_l", f"{name}: Add receipt opens the form with the litres box focused")
    check(page.input_value("#ff_t") != "" and page.input_value("#ff_full") == "1", f"{name}: date/time filled in (editable), full tank suggested from the gauge")
    page.set_viewport_size({"width": vp[0], "height": vp[1] - kb}); page.wait_for_timeout(900)          # keyboard open
    page.keyboard.type("36.2"); page.press("#ff_l", "Enter"); page.keyboard.type("1.659"); page.press("#ff_p", "Enter"); page.keyboard.type("6")
    page.wait_for_timeout(2500)                                                                         # dashboard refreshes must not clear anything
    check(page.input_value("#ff_l") == "36.2" and page.input_value("#ff_p") == "1.659" and page.input_value("#ff_d") == "6", f"{name}: values survive live refreshes with the keyboard open")
    check(page.input_value("#ff_tot") == "57.89", f"{name}: total worked out for you (36.2 L x 1.659 less 6p/L = 57.89), not asked twice: " + page.input_value("#ff_tot"))
    sm = page.inner_text("#ff_sum"); check("£1.599/L" in sm and "£2.17" in sm and "£1.659" in sm, f"{name}: effective price, discount and pump price shown separately: {sm!r}")
    page.focus("#ff_tot"); page.wait_for_timeout(600); check(inview(page, "#ff_tot"), f"{name}: the focused total box is on screen above the keyboard")
    page.screenshot(path=str(OUT / f"fill-entry-{name}-fuel-form.png"))
    type_into(page, "#ff_tot", "57.88"); page.wait_for_timeout(200)
    check("receipt" in page.inner_text("#ff_sum") and "£57.88" in page.inner_text("#ff_sum"), f"{name}: the receipt total overrides the calculation (a penny of rounding)")
    page.fill("#ff_tot", ""); page.keyboard.press("Tab"); page.wait_for_timeout(200)
    check(page.input_value("#ff_tot") == "57.89", f"{name}: clearing the total goes back to the calculation")
    page.set_viewport_size({"width": vp[0], "height": vp[1]}); page.wait_for_timeout(500)
    page.click("#ff_close"); check(not page.is_visible("#fuelForm") and "Unfinished" in page.inner_text("#fuelDraftNote"), f"{name}: closing the form keeps an unfinished-entry note")
    page.reload(); page.wait_for_timeout(600); goto_fuel(page)
    check("Unfinished" in page.inner_text("#fuelDraftNote"), f"{name}: the draft survives a reload"); page.click("#ffResume"); page.wait_for_timeout(300)
    check(page.input_value("#ff_l") == "36.2" and page.input_value("#ff_p") == "1.659" and page.input_value("#ff_d") == "6", f"{name}: Continue restores every field")
    page.click("#ff_more > summary"); type_into(page, "#ff_st", "Test Station"); page.fill("#ff_odo", "")
    page.click("#ff_save"); page.wait_for_timeout(500)
    es = entries(page); leg = [e for e in es if e["source"] == "legacy"]; new = [e for e in es if e["detectedId"] == FILL]
    check(len(new) == 1 and len(es) == 2 and len(leg) == 1, f"{name}: ONE ledger record for the detected fill-up, legacy history still there")
    e = new[0]; check(e["litres"] == 36.2 and e["price"] == 1.659 and e["discPpl"] == 6 and e["total"] is None and e["full"] and e["station"] == "Test Station" and e["source"] == "detected", f"{name}: stored: litres/price/discount kept separately, total not duplicated ({e['litres']}, {e['price']}, {e['discPpl']}, {e['total']})")
    check(e["obd"] and abs(e["obd"]["cumKm"] - 400) < 0.01 and abs(e["obd"]["cumL"] - 27) < 0.01 and e["obd"]["approx"], f"{name}: OBD evidence rebuilt from the trips driven since ({e['obd']})")
    cal1 = ls(page, "cal"); want = 1.1 * 0.5 + (36.2 / 27) * 0.5
    check(abs(cal1 - want) < 1e-6, f"{name}: calibration moved once from x1.100 to x{cal1:.4f}")
    check(ls(page, "fillPending") is None and ls(page, "autoFills")[0]["receipt"] == 36.2 and not ls(page, "fuelDrafts"), f"{name}: prompt cleared, receipt mirrored, draft gone")
    sf = ls(page, "sinceFill"); check(abs(sf["km"] - 60) < 0.05 and abs(sf["L"] - 3.0) < 0.05, f"{name}: since-last-fill shows the 60 km driven after the fill")
    lst = page.inner_text("#fuelList"); check("✓ 36.20 L" in lst and "£57.89" in lst and "£1.599/L" in lst, f"{name}: list shows a confirmed receipt with paid and effective price")
    for lit, wantcal in (("38", 1.1 * 0.5 + 38 / 27 * 0.5), ("36.2", want)):                               # edit twice: ONE record, calibration recomputed from the base
        page.click("#fuelList .fledit"); type_into(page, "#ff_l", lit); page.click("#ff_save"); page.wait_for_timeout(400)
        check(len(entries(page)) == 2 and len([x for x in entries(page) if x["detectedId"] == FILL]) == 1 and abs(ls(page, "cal") - wantcal) < 1e-6, f"{name}: edited to {lit} L: still one record, calibration x{ls(page, 'cal'):.4f}")
    check([x for x in entries(page) if x["detectedId"] == FILL][0]["created"] == e["created"], f"{name}: editing keeps the record's identity")
    page.click("#fuelStats > summary"); page.wait_for_timeout(200)
    st = page.inner_text("#fuelStatsBody"); check("Spent" in st and "discounts" in st and "effective" in st, f"{name}: totals, discounts and average effective price shown")
    check("Calibration" in page.inner_text("#fuelStats") and "confidence" in page.inner_text("#fuelStats"), f"{name}: calibration confidence shown")
    page.once("dialog", lambda d: d.dismiss()); page.click("#fuelList .fledit"); page.click("#ff_del"); page.wait_for_timeout(300)
    check(len([x for x in entries(page) if x["detectedId"] == FILL]) == 1, f"{name}: declining the confirmation keeps the fill-up")
    page.once("dialog", lambda d: d.accept()); page.click("#ff_del"); page.wait_for_timeout(500)
    check(not [x for x in entries(page) if x["detectedId"] == FILL] and abs(ls(page, "cal") - 1.1) < 1e-9 and ls(page, "autoFills")[0]["receipt"] is None, f"{name}: deleted: calibration back to x1.100, nothing left behind")
    check("no receipt yet" in page.inner_text("#fuelList"), f"{name}: the detection is waiting for its receipt again")
    after = {k: ls(page, k) for k in SENSITIVE}
    check(before == after and ls(page, "fills") == legacy_fills, f"{name}: trips, bands, price, tank, units, road mapping, GPS and the legacy fill history untouched")
    check(not page.errors, f"{name}: no JS errors " + "; ".join(page.errors))

# ------------- 4. manual missed fill, part fills between full tanks, calibration from the evidence, offline -------------
with app() as page:
    base_entry = lambda i, t, l, full, obd=None, **k: {"v": 1, "id": i, "vehicleId": "default", "fuelType": "diesel", "unit": "L", "source": "manual", "detectedId": None, "t": t, "tKnown": True, "litres": l, "confirmed": True,
        "price": None, "discPpl": None, "discFixed": None, "total": None, "full": full, "odoKm": None, "station": "", "notes": "", "obd": obd, "created": t, "edited": None, **k}
    seed(page, ledger=True, fuelLogMig=1, calBase=1.0, cal=1.0, obdCum={"km": 800.0, "L": 60.0}, sinceFill={"km": 800.0, "L": 60.0}, tank=58, price=1.459, fillStarted=True,
         fuelLog=[base_entry("a", "2026-11-01T10:00:00.000Z", 50, True, {"cumKm": 0, "cumL": 0, "approx": False}), base_entry("p", "2026-11-05T10:00:00.000Z", 20, False)])
    page.context.set_offline(True); goto_fuel(page)                                      # everything below works with no network
    page.click("#btnFill"); check(page.is_visible("#fuelForm") and page.input_value("#ff_full") == "1", "Add fill-up: date/time default to now, full tank by default")
    type_into(page, "#ff_l", "30"); page.fill("#ff_p", "1.5"); page.click("#ff_save"); page.wait_for_timeout(500)
    es = entries(page); check(len(es) == 3 and es[-1]["source"] == "manual" and es[-1]["obd"]["cumKm"] == 800 and es[-1]["price"] == 1.5, "a manual full fill is pinned to the OBD counter 'now'")
    check(abs(ls(page, "cal") - (0.5 + 0.5 * 50 / 60)) < 1e-6, f"the part fill (20 L) counts with the full fill (30 L): 50 L pump vs 60 L OBD -> x{ls(page, 'cal'):.4f}")
    check(abs(ls(page, "sinceFill")["km"]) < 0.01, "since-last-fill restarts at the new full tank")
    page.click("#fuelStats > summary"); st = page.text_content("#fuelStatsBody")                  # evidence rows sit in a collapsed <details>: text_content, not inner_text
    check("confidence low" in page.text_content("#fuelStats") and "50.00 L" in st, "calibration evidence lists the tank (50.00 L = part fill + fill) with low confidence for one tank")
    page.click("#btnFill"); page.fill("#ff_t", "2026-11-20T10:00"); type_into(page, "#ff_l", "12.5"); page.select_option("#ff_full", "0"); page.fill("#ff_tot", "19.00"); page.dispatch_event("#ff_tot", "input"); page.click("#ff_save"); page.wait_for_timeout(500)
    old = [e for e in entries(page) if e["litres"] == 12.5]
    check(old and old[0]["t"].startswith("2026-11-20") and old[0]["full"] is False and old[0]["total"] == 19.0 and old[0]["price"] is None, "a missed part fill can be added with an earlier date and just the receipt total")
    check(not page.net["log"], "no network request was made")
    check(not page.errors, "no JS errors " + "; ".join(page.errors))

# ------------- 5. a journey straddling the fill cannot be split: receipt kept, nothing guessed -------------
with app() as page:
    span = [{"date": "2026-12-01T16:00:00.000Z", "km": 80, "miles": 49.7, "litres": 5.0, "mpg": 45, "end": ms("2026-12-01T21:00:00")}]    # 16:00 -> 21:00, the fill is at 17:00
    seed(page, autoFills=[det()], sinceFill={"km": 460.0, "L": 30.0}, trips=span, **BASE)
    goto_fuel(page); page.click("#fuelList .fladd"); type_into(page, "#ff_l", "36.2"); page.click("#ff_save"); page.wait_for_timeout(500)
    e = entries(page)[0]; check(e["litres"] == 36.2 and e["obd"] is None and abs(ls(page, "cal") - 1.1) < 1e-9, "straddling journey: receipt saved, no OBD evidence invented, calibration unchanged")
    page.click("#fuelStats > summary"); page.wait_for_timeout(200)
    check("Not changed" in page.text_content("#fuelStatsBody") or "not used" in page.text_content("#fuelStatsBody"), "and the statistics say the tank was not used, in plain words")

# ------------- 6. not while driving; journeys keep the price of their day -------------
with app() as page:
    seed(page, autoFills=[det()], sinceFill={"km": 100.0, "L": 8.0}, trips=[], **BASE)
    connect(page); goto_fuel(page); page.click("#btnFill"); type_into(page, "#ff_l", "20")
    page.evaluate("__mock.cruise = 60"); page.wait_for_timeout(6500)
    check(page.is_visible("#fuelMoving") and page.is_disabled("#ff_save") and page.is_disabled("#btnFill") and page.input_value("#ff_l") == "20", "driving: warning shown, Save and Add disabled, typed value kept")
    page.evaluate("__mock.cruise = 0"); page.wait_for_function("!document.getElementById('ff_save').disabled", timeout=20000)
    check(page.input_value("#ff_l") == "20", "parked again: Save is available and the value is still there")
    page.click("#ff_discard")
    page.click("#btnFill"); type_into(page, "#ff_l", "40"); page.fill("#ff_p", "1.5"); page.fill("#ff_d", "5"); page.dispatch_event("#ff_d", "input"); page.click("#ff_save"); page.wait_for_timeout(400)
    page.evaluate("trip = {km:12, L:1.2, idleL:0.3, t0:Date.now()-900000, odo0:null}; saveTrip();")
    t1 = ls(page, "trips")[-1]; check(abs(t1["ppl"] - 1.45) < 1e-9 and t1["pplSrc"] == "fill", f"a saved journey carries the effective price of the latest fill (£{t1['ppl']}/L)")
    page.evaluate("price = 2.5; store.set('price', 2.5); renderLearned();")
    check(ls(page, "trips")[-1]["ppl"] == t1["ppl"], "changing today's diesel price does not change the saved journey's price")
    check(page.evaluate("FuelLedger.tripPrice(store.get('trips', [])[store.get('trips', []).length-1], ledger()).ppl") == t1["ppl"], "journey cost is priced from the journey, not from the setting")

print("test_fill_entry: done")
