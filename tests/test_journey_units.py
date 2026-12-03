"""v6.7.5b: the journey status line follows the display units (run in imperial by run.sh and in metric by run-metric.sh); stored figures stay canonical (km). SYNTHETIC."""
import json, os
from common import app, check
metric = os.environ.get("KOBD_UNITS") == "metric"
with app(gps={"permission": "granted", "speed": 15}) as page:
    page.evaluate("JR.cfg.minS = 5; JR.cfg.flushMs = 2000")
    page.wait_for_function("JR.active && JR.live().distKm > 0.1", timeout=30000); page.wait_for_timeout(1500)
    t = page.inner_text("#jrInfo"); check(("km" in t and " mi " not in t) if metric else (" mi " in t and "km" not in t), f"status line uses {'km' if metric else 'miles'}: {t}")
    page.evaluate("__mock.gps.speed = 0"); page.evaluate("JR.end('user')"); page.wait_for_function("JSON.parse(localStorage.getItem('kobd_trips')||'[]').length === 1", timeout=15000)
    e = json.loads(page.evaluate("localStorage.getItem('kobd_trips')"))[0]
    check(abs(e["jKm"] - e["jr"]["distKm"]) < 1e-9 and abs(e["miles"] * 1.609344 - e["km"]) < 0.01 and e["jr"]["distKm"] > 0.1, f"stored distances are canonical in either unit setting: jKm {e['jKm']}, km {e['km']}, miles {e['miles']:.3f}")
    check(not page.errors, "no JS errors")
