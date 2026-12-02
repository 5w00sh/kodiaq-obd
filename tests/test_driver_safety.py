"""v6.7.4 driver safety and wellbeing (permanent requirement): the DPF messages inform without encouraging continued driving (C34), and rest is never
penalised in the eco score (C35). Old trips keep their saved score; new trips carry scoreV 2; re-scored comparisons are labelled. Synthetic data only."""
import json, re
from common import app, check
FORBIDDEN = re.compile(r"keep driving|avoid switching off|try to finish|interrupts the clean|you should keep|don'?t stop|until (your|the) (next )?break", re.I)
with app(viewport=(412, 915)) as p:
    dialogs = []
    p.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    # ---------- C34: the live banner ----------
    p.click("#btnDemo"); p.wait_for_timeout(400)
    p.evaluate("ds = 13")
    p.wait_for_selector("#regen.show", timeout=15000)
    banner = p.inner_text("#regen")
    check("exhaust filter" in banner.lower() and "stopping safely" in banner.lower(), f"banner informs and says stopping safely is fine: {banner!r}")
    check(not FORBIDDEN.search(banner), "banner does not tell the driver to keep driving or avoid switching off")
    # ---------- C34: the Car-tab note (both the static copy and the unit-aware copy) ----------
    p.click('nav button[data-p="car"]'); p.wait_for_timeout(300)
    note = p.inner_text("#noteRegen")
    check("safety and how you feel come first" in note and not FORBIDDEN.search(note), f"Car tab note: {note[:90]!r}")
    # ---------- C34: the stop-the-app confirmation ----------
    p.click("#btnDemo") if p.is_visible("#btnDemo") else None
    p.evaluate("demo = false; dpf.active = true")
    try: p.evaluate("stop('Stopped')")
    except Exception: pass
    p.wait_for_timeout(200)
    check(any("exhaust filter" in m for m in dialogs) and not any(FORBIDDEN.search(m) for m in dialogs), f"stop confirmation informs only: {dialogs[-1:]}")
    # ---------- C34: the whole file never contains the old wording ----------
    src = open("../index.html", encoding="utf-8").read()
    check(not re.search(r"Keep driving if you can|Avoid switching off|Try to finish them with a longer drive|interrupts the clean", src), "the old encouraging DPF wording is gone from the app source")
    # ---------- C35: rest is not penalised ----------
    r = p.evaluate("""(()=>{ newStyle(); st.runS = 600; st.moveS = 300; st.hacc = 0; st.hbrk = 0; st.hiS = 0; st.coastS = 0; st.idleS = 0; const a = styleMetrics();
                       st.idleS = 500; const b = styleMetrics(); st.idleS = 599; const c = styleMetrics(); return [a.score, b.score, c.score, b.idlePct, c.idlePct]; })()""")
    check(r[0] == r[1] == r[2], f"the score is identical with 0, 500 and 599 s stopped with the engine on: {r[:3]}")
    check(r[3] > 80 and r[4] > 99, f"the idle share is still measured and shown: {r[3]:.0f}%, {r[4]:.0f}%")
    check(p.evaluate("SCORE_V") == 2 and abs(p.evaluate("scoreV2(2, 10, 20)") - (100 - 12 - 15 + 6)) < 1e-9, "method 2 formula: 100 - braking/accel - revs + coasting, no idle term")
    check("idling" not in p.inner_text("#p_style .note").lower().replace("idling tile", ""), "the Style tab explains the score without an idling penalty")
    # ---------- C35: history is preserved, comparisons are labelled ----------
    now = "2026-11-%02dT10:00:00.000Z"
    old = lambda i, score: {"date": now % i, "miles": 10, "litres": 4, "mpg": 40, "km": 16.1, "lPer100": 7, "per10": 2, "idlePct": 40, "hiPct": 10, "coastPct": 20, "score": score, "stops": []}
    trips = [old(1, 61), old(2, 62), old(3, 63), {**old(4, 90), "scoreV": 2}]
    p.evaluate("t => { localStorage.setItem('kobd_trips', JSON.stringify(t)); }", trips)
    p.evaluate("renderStyle(); typeof renderTrips === 'function' && renderTrips();") if p.evaluate("typeof renderTrips") == "function" else p.evaluate("renderStyle()")
    p.click('nav button[data-p="style"]'); p.wait_for_timeout(300)
    html = p.inner_text("#trips") + " " + p.inner_text("#insights")
    check("score 61 (earlier method)" in html and "score 90" in html and "score 90 (earlier" not in html, "saved scores are shown as saved; only older ones are labelled")
    check("re-scored with the current method for this comparison only" in html, "a comparison that re-scores older trips says so")
    saved = json.loads(p.evaluate("localStorage.getItem('kobd_trips')"))
    check([t["score"] for t in saved] == [61, 62, 63, 90] and [t.get("scoreV") for t in saved] == [None, None, None, 2], "stored scores and their method markers are unchanged by viewing or comparing")
    check(abs(p.evaluate("scoreForCompare(arguments[0])", ) if False else p.evaluate("t => scoreForCompare(t)", trips[0]) - (100 - 12 - 15 + 6)) < 1e-9, "an older trip is re-scored from its stored components (per10, hiPct, coastPct)")
    check(p.evaluate("t => scoreForCompare(t)", {**trips[0], "per10": None}) is None, "a trip without the stored components is left out of comparisons, never guessed")
    check(p.evaluate("t => scoreForCompare(t)", trips[3]) == 90, "a method-2 trip is used as saved")
    # a trip saved by the app itself carries the method marker and an unchanged score formula input set
    p.evaluate("localStorage.setItem('kobd_trips', '[]'); newStyle(); st.runS = 600; st.moveS = 300; st.idleS = 400; trip.t0 = Date.now() - 600000; trip.km = 5; trip.L = 0.3; saveTrip()")
    saved = json.loads(p.evaluate("localStorage.getItem('kobd_trips')"))
    check(len(saved) == 1 and saved[0].get("scoreV") == 2 and saved[0]["score"] == 100 and saved[0]["idlePct"] > 60, f"a newly saved trip is stamped scoreV 2, scored without the idle term, and keeps its measured idle share: {saved[0].get('scoreV')}, {saved[0].get('score')}, {saved[0].get('idlePct'):.0f}%")
    check(not p.errors, "no runtime errors " + str(p.errors))
