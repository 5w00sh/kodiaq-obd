"""v6.7.5a: connection manager + read-only gateway against the KODIAQ simulator. Evidence class: SYNTHETIC (fake serial in headless Chromium; says nothing about Pixel or Vgate)."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "sim"))
from common import app, check
import run_scenarios

# gateway and public-build safety inside the real app
with app(sim={"granted": False}) as page:
    check(not page.evaluate("!!document.getElementById('btnClear')") and not page.evaluate("typeof clearCodes") == "function", "no Clear-codes button and no clearCodes function in the public build")
    page.click("#btnConnect"); page.wait_for_function("document.getElementById('status').textContent.includes('Connected')", timeout=20000)
    r = page.evaluate("(()=>{ try{ cmd('04'); return 'sent'; }catch(e){ return e.code; } })()")
    check(r == "GATEWAY_BLOCKED", "Mode 04 request refused by the gateway: " + str(r))
    for bad in ("2EF19000", "1101", "3101", "ATSH7E0", "ATPP"):
        check(page.evaluate("(()=>{ try{ cmd('" + bad + "'); return 'sent'; }catch(e){ return e.code; } })()") == "GATEWAY_BLOCKED", f"{bad} refused")
    check("04" not in page.evaluate("__simSerial.writes"), "no 04 was ever written to the port")
    check(page.evaluate("document.body.dataset.synthetic") == "1" and page.is_visible("#synthBanner"), "simulated adapter: SIMULATED banner shown on the test origin")
    t = page.evaluate("(()=>{ try{ synthGuard('ELM327 KODIAQ-SIM-ELM327', '5w00sh.github.io'); return 'accepted'; }catch(e){ return e.message; } })()")
    check(t.startswith("Simulated adapter refused"), "simulated adapter refused on any non-local origin: " + t[:60])
    t2 = page.evaluate("(()=>{ try{ synthGuard('ELM327 v2.2 genuine', '5w00sh.github.io'); return 'accepted'; }catch(e){ return e.message; } })()")
    check(t2 == "accepted", "a genuine adapter banner is unaffected")
    check(not page.errors, "no JS errors")
for n in sorted(p.name for p in run_scenarios.SCEN.glob("*.json")):
    run_scenarios.run(run_scenarios.SCEN / n)
