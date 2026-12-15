"""v6.7.5-diag.4 fix-up 1 (amendment 5): trip BOUNDARIES are unchanged. Fix-up 1 only labels why a trip ended; it must never change when a trip starts or ends.
This file uses nothing introduced by fix-up 1, so it runs unchanged on d616a97 and on the fix-up (the same synthetic drive, a 15 s adapter dropout mid-trip, ONE trip)."""
import json, os, sys
os.environ.setdefault('KEEP_GOING', '1')
from common import app, check, FAILS
wait = lambda page, e, t=60000: page.wait_for_function(e, timeout=t)
# the adapter stops answering: commands are not delivered and every read times out after the app's own 2.5 s (the original write method is put back afterwards, so the adapter really answers again)
DROP = """(() => { window.__rup = readUntilPrompt; window.__wr = writer.write; writer.write = () => Promise.resolve(); readUntilPrompt = t => new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), t || 2500)); })()"""
UNDROP = "readUntilPrompt = window.__rup; writer.write = window.__wr; true"
with app() as page:
    page.evaluate("__mock.cruise = 90"); page.click("#btnConnect")
    wait(page, "document.getElementById('status').textContent.includes('trip running')"); wait(page, "latest.rpm > 300 && latest.speed > 5", 30000); page.evaluate("trip.km = 1")
    n_new = page.inner_text("#log").count("→ new trip")
    page.evaluate(DROP)
    page.wait_for_timeout(15000)
    mid = page.evaluate("({open: tripOpen, running, paused: !!tripPausedAt, saved: JSON.parse(localStorage.getItem('kobd_trips') || '[]').length, status: document.getElementById('status').textContent})")
    check(mid["open"] and mid["running"] and not mid["paused"] and mid["saved"] == 0, f"15 s without OBD replies: the trip stays open, not paused, nothing saved ({mid})")
    page.evaluate(UNDROP + "; __mock.cruise = 40")                       # the adapter answers again; the car is now doing 40
    wait(page, "latest.speed < 60", 30000); page.wait_for_timeout(3000)
    check(page.evaluate("latest.speed") < 60 and page.evaluate("latest.rpm") > 300, "the adapter really did recover: new readings arrive (speed now %s km/h)" % page.evaluate("latest.speed"))
    log = page.inner_text("#log")
    check(page.evaluate("tripOpen") and not page.evaluate("tripPausedAt") and log.count("→ new trip") == n_new and "same trip" not in log and "stop logged" not in log, f"after the dropout: the SAME trip carries on (new-trip lines {log.count('→ new trip')}, was {n_new}; no pause, no restart)")
    page.click("#btnStop"); wait(page, "!running"); t = json.loads(page.evaluate("localStorage.getItem('kobd_trips') || '[]'"))
    check(len(t) == 1 and t[0]["km"] >= 1 and t[0]["stops"] == [], f"one trip in the end, with no stops ({len(t)} trip(s), {t and t[0]['stops']})")
    check(not page.errors, "no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))
print("RESULT", "ALL OK" if not FAILS else f"{len(FAILS)} FAILED"); sys.exit(1 if FAILS else 0)
