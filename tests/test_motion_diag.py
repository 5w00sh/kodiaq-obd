"""v6.7.5-diag: observation-only diagnostics. Car tab motion-sensor line; every attach/detach/silence/resume of the devicemotion listener, Web Serial connect/chooser/open/stop,
page lifecycle, wake-lock and permission events are logged with timestamps (Log tab + kobd_motionLog). No behaviour change."""
from common import app, check

def wait(page, expr, t=30000): page.wait_for_function(expr, timeout=t)
GPS = {"permission": "granted"}; PERM = ["accelerometer", "gyroscope"]
diag = lambda page: page.inner_text("#roadDiag")
mlog = lambda page: " | ".join(x["m"] for x in page.evaluate("JSON.parse(localStorage.getItem('kobd_motionLog') || '[]')"))

with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    page.click('nav button[data-p="car"]'); page.wait_for_timeout(1500)
    check("NOT attached" in diag(page) and "Road mapping is off" in diag(page), "OFF: panel says the listener is not attached and why")
    page.click("#btnRoad"); page.wait_for_timeout(1500)
    check("NOT attached" in diag(page) and "not connected" in diag(page), "ON but not connected: reason shown")
    page.click("#btnConnect"); wait(page, "RR.listening", 20000); page.wait_for_timeout(3500)
    check("listener attached" in diag(page) and page.evaluate("RR.diag.rate") >= 30, f"connected: attached, {page.evaluate('RR.diag.rate')} events/s shown")
    m = mlog(page)
    check("Serial: Connect tapped" in m and "Serial: device chooser opening" in m and "Serial: chooser returned a device after" in m, "Web Serial: tap, chooser opening and chooser result logged")
    check("Serial: port opened (attempt 1)" in m and "Serial: adapter ready" in m and "Serial: connected, main loop started" in m, "Web Serial: port open, adapter ready, loop started logged")
    check("Motion: listener attached" in m and "Motion: first event" in m and "after connecting" in m, "motion attach + first event logged with the delay after connecting")
    check("Motion: listener attached" in page.inner_text("#log"), "also in the Log tab")
    page.evaluate("__motion.running = false"); wait(page, "RR.diag.silent", 15000)
    check("Motion: no events for" in mlog(page), "silence over 5 s logged with page/focus state")
    page.evaluate("__motion.running = true"); wait(page, "!RR.diag.silent", 15000)
    check("Motion: events resumed after" in mlog(page), "resume logged")
    page.evaluate("window.dispatchEvent(new Event('blur')); document.dispatchEvent(new Event('freeze')); document.dispatchEvent(new Event('resume')); window.dispatchEvent(new Event('focus'))"); page.wait_for_timeout(300)
    m = mlog(page); check("Page: blur" in m and "Page: freeze" in m and "Page: resume" in m and "Page: focus" in m, "page blur/freeze/resume/focus logged while connected")
    page.click("#btnStop"); page.wait_for_timeout(1500)
    m = mlog(page); check("Serial: stop: Stopped" in m and "listener detached: not connected" in m, "Stop: stop reason and listener detach logged")
    check(not page.errors, "no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))
print("OK")
