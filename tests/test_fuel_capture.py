"""Test 26 (v6.5.0): synchronised OBD fuel capture. Mock adapter (PID 5E), mock GPS with a hill, mock motion. Synthetic only.
Rows gain OPTIONAL fields (raw lph, fcal, fsrc, coolant, alt, regen) without changing CSV columns; FuelCore turns recorded rows into model windows."""
import json
from common import app, check

def wait(page, expr, t=60000): page.wait_for_function(expr, timeout=t)
GPS = {"permission": "granted"}; PERM = ["accelerometer", "gyroscope"]
with app(motion={"amp": 0.4, "freq": 2}, gps=GPS, permissions=PERM) as page:
    check(page.evaluate("typeof FuelCore") == "object", "FuelCore loaded in the app")
    page.evaluate("__mock.cruise = 72; __mock.gps.speed = 20")      # the test mock derives PID 5E from speed (0.75 + speed*0.05 L/h); no override exists
    page.click('nav button[data-p="car"]'); page.click("#btnRoad"); page.click("#btnConnect")
    wait(page, "document.getElementById('status').textContent.includes('trip running')"); wait(page, "RR.rowsThisTrip >= 42", 90000)
    page.evaluate("RR.flush(true)"); page.wait_for_timeout(700)
    rows = page.evaluate("RR.rows(RR.curId())"); body = rows[6:]
    fuel = [r for r in body if r.get("lph") is not None]
    check(len(fuel) >= 0.8 * len(body), f"{len(fuel)}/{len(body)} rows carry a raw fuel rate")
    r = fuel[len(fuel) // 2]
    live = page.evaluate("curLph")
    check(live is not None and abs(r["lph"] - live) < 0.3 and r["fcal"] == page.evaluate("+cal.toFixed(4)") and r["fsrc"] == "obd-pid5E", f"raw lph {r['lph']} vs live OBD reading {live}, fcal {r['fcal']}, source {r['fsrc']}")
    check(isinstance(r.get("coolant"), (int, float)) and 40 <= r["coolant"] <= 110, f"coolant {r.get('coolant')} C recorded")
    check(any(isinstance(x.get("alt"), (int, float)) for x in body), "GPS altitude recorded when accurate (<= 20 m)")
    csv = page.evaluate("RR.csvOf([{id: RR.curId(), rows: %s}])" % json.dumps(rows[:3])) if page.evaluate("typeof RR.csvOf") == "function" else None
    if csv: check(not any(k in csv.split("\n")[0] for k in ("lph", "fcal", "fsrc")), "CSV header unchanged: optional fields are not CSV columns")
    # recorded rows -> windows (30 s, >= 24 rows, contiguous) -> real numbers, nothing invented
    res = page.evaluate("(rows) => FuelCore.windowsFromRows(rows)", rows)
    check(len(res["windows"]) >= 1, f"{len(res['windows'])} model window(s) from the recorded rows; skipped {res['skipped']}")
    w = res["windows"][0]
    ms = sum(x["speed"] for x in body if x.get("lph") is not None) / len(fuel); ml = sum(x["lph"] * x["fcal"] for x in fuel) / len(fuel)
    check(abs(w["kmh"] - ms) < 6 and abs(w["lPer100"] - ml / ms * 100) < 0.12 * ml / ms * 100, f"window {w['kmh']:.1f} km/h, {w['lPer100']:.2f} L/100 km vs {ml / ms * 100:.2f} from the row means (speed {ms:.1f}, lph {ml:.2f})")
    check(w["coldStart"] is False and w["regen"] is False, "warm engine (coolant 90 C): window is not flagged cold-start or regen")
    check(not page.errors, "fuel capture: no JS errors " + str(page.errors))
