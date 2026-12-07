"""v6.8.0-dev.2: motion-sensor diagnostics (observation only). Live counter on the Car tab, every attach/detach of the devicemotion listener logged with its
reason (Log tab + kobd_motionLog), silence / resume detection. No behaviour change: rows are recorded exactly as before."""
from common import app, check

def wait(page, expr, t=30000): page.wait_for_function(expr, timeout=t)
GPS = {"permission": "granted"}; PERM = ["accelerometer", "gyroscope"]
diag = lambda page: page.inner_text("#roadDiag")
mlog = lambda page: " | ".join(x["m"] for x in page.evaluate("JSON.parse(localStorage.getItem('kobd_motionLog') || '[]')"))

with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    page.click('nav button[data-p="car"]'); page.wait_for_timeout(1500)
    check("NOT attached" in diag(page) and "Road mapping is off" in diag(page), "OFF: panel says the listener is not attached and why: " + diag(page).split("\n")[0])
    page.click("#btnRoad"); page.wait_for_timeout(1500)
    check("NOT attached" in diag(page) and "not connected" in diag(page), "ON but not connected: reason shown")
    page.click("#btnConnect"); wait(page, "RR.listening", 20000); page.wait_for_timeout(3500)
    d = diag(page)
    check("listener attached" in d and page.evaluate("RR.diag.rate") >= 30, f"connected: attached, {page.evaluate('RR.diag.rate')} events/s shown")
    check("listener attached" in mlog(page) and "first event" in mlog(page) and "after connecting" in mlog(page), "attach + first event logged with the delay after connecting: " + mlog(page)[:160])
    check("Motion: listener attached" in page.inner_text("#log"), "attach is also in the Log tab")
    page.evaluate("__motion.running = false"); wait(page, "RR.diag.silent", 15000)
    check("no events for" in mlog(page), "silence over 5 s is logged with page/focus/wake-lock state: " + mlog(page).split("|")[-1][:140])
    page.evaluate("__motion.running = true"); wait(page, "!RR.diag.silent", 15000)
    check("events resumed after" in mlog(page), "resume is logged")
    page.click("#btnStop"); page.wait_for_timeout(1500)
    check(page.evaluate("RR.listening") is True, "Stop keeps the listener while the phone journey is still recording (v6.7.5b design)")
    page.click("#btnRoad"); page.wait_for_timeout(1500)
    check("listener detached: Road mapping is off" in mlog(page) and "NOT attached" in diag(page), "turning Road mapping off: detach logged with its reason")
    check(not page.errors, "no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))
print("OK")
