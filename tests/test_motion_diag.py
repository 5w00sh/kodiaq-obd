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
    m = mlog(page); check("Page: freeze" in m and "Page: resume" in m and "Page: blur" not in m, "page freeze/resume logged while connected; focus is logged as a state change (test_recorder_gaps.py)")
    page.click("#btnStop"); page.wait_for_timeout(1500)
    m = mlog(page); check("Serial: stop: Stopped" in m and "listener detached: not connected" in m, "Stop: stop reason and listener detach logged")
    check(not page.errors, "no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))
print("OK")

# ---------- v6.7.5-diag.2: engine transitions, adapter trouble replies, adapter init, loop rate (log only) ----------
with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    page.evaluate("TRIP_STOP_MS = 3000; TRIP_MERGE_MS = 60000")
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('Connected')")
    m = mlog(page)
    check("Adapter: init ATZ=ELM327 v2.2" in m and "proto=" in m and " in " in m, "adapter init logged in one short line: " + [x for x in m.split(" | ") if x.startswith("Adapter: init")][0][:110])
    wait(page, "document.getElementById('status').textContent.includes('trip running')", 20000); page.wait_for_timeout(1500)
    check("Engine: start → running" in mlog(page) or "Engine: " in mlog(page), "first engine state logged")
    page.evaluate("__mock.engine = false"); wait(page, "document.getElementById('status').textContent.includes('paused')", 30000)
    m = mlog(page)
    check("Engine: running → off (rpm 0; rpm<=300; trip open)" in m, "running → off logged with rpm and the rule")
    check("Trip: engine off > 3 s: trip paused" in m, "trip pause logged")
    wait(page, "loopD.next > 15000", 40000); page.wait_for_timeout(300)
    check(any(x.startswith("Loop: engine off:") and "polls in" in x for x in mlog(page).split(" | ")), "loop poll rate while off logged: " + [x for x in mlog(page).split(" | ") if x.startswith("Loop:")][0][:100])
    for i in range(30): page.evaluate("cmd('01FF').catch(()=>{})")                       # unsupported PID: the mock answers NO DATA
    page.wait_for_timeout(800)
    nd = [x for x in mlog(page).split(" | ") if x.startswith("Adapter:") and "NO DATA" in x]
    sup = page.evaluate("diagRate.get('NO DATA').n")
    check(len(nd) <= 1 and sup >= 30, f"30+ NO DATA replies -> at most one log line, the rest counted: {nd[:1]} suppressed {sup}")
    page.evaluate("__mock.engine = true"); wait(page, "document.getElementById('status').textContent.includes('trip running')", 30000)
    m = mlog(page)
    check("Engine: off → running" in m and "trip paused" in m and "Trip: engine restarted after" in m, "off → running logged with trip state, restart merge logged")
    check(len(page.evaluate("JSON.parse(localStorage.getItem('kobd_motionLog'))")) < 60, "a drive with one stop stays well under the 300-line cap")
    check(not page.errors, "no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))
print("OK2")

# ---------- the diagnostic log is part of the full backup ----------
with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    page.evaluate("diagLog('Test', 'backup probe')")
    b = page.evaluate("RoadStore.open().then(()=>RoadStore.backup()).then(b=>({has: 'kobd_motionLog' in b.settings, n: JSON.parse(b.settings.kobd_motionLog||'[]').length, bytes: (b.settings.kobd_motionLog||'').length}))")
    check(b["has"] and b["n"] >= 1, f"full backup (RoadStore.backup) includes kobd_motionLog: {b['n']} entries, {b['bytes']} bytes")
    page.evaluate("for (let i = 0; i < 400; i++) diagLog('Test', 'line ' + i + ' padding padding padding padding')")
    n = page.evaluate("JSON.parse(localStorage.getItem('kobd_motionLog')).length"); sz = page.evaluate("localStorage.getItem('kobd_motionLog').length")
    check(n == 300 and sz < 60000, f"cap is 300 entries ({n}), about {sz // 1024} KB at ~90-character lines")
print("OK3")
