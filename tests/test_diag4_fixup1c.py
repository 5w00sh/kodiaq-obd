"""v6.7.5-diag.4 fix-up 1c: trip recovery removed. A page that dies behaves as d616a97 did, and no page can touch another page's trip.
The dead-page scenario runs on a pristine `git archive d616a97` and on this tree, and the results are compared. Synthetic only: mock adapter, mock motion, no coordinates."""
import io, json, os, pathlib, subprocess, sys, tarfile, tempfile
os.environ.setdefault('KEEP_GOING', '1')
import common
from common import app, check, FAILS

PERM = ["accelerometer", "gyroscope"]
wait = lambda page, e, t=60000: page.wait_for_function(e, timeout=t)
def trips(page): return json.loads(page.evaluate("localStorage.getItem('kobd_trips') || '[]'"))
def start(page, road=False):
    page.evaluate("__mock.cruise = 90; window.confirm = () => true")
    if road and not page.evaluate("RR.on"): page.click('nav button[data-p="car"]'); page.click("#btnRoad")
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('trip running')")
    wait(page, "latest.rpm > 300 && latest.speed > 5 && latest.volt != null", 30000); page.evaluate("trip.km = 1")
    if road: wait(page, "RR.rowsThisTrip >= 6", 40000)
def stop(page): page.evaluate("document.getElementById('btnStop').click()"); wait(page, "!running"); page.wait_for_timeout(600)
HIDE = "window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted: true}))"
SHOW = "window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))"
OLD = [{"date": f"2026-01-01T0{i}:00:00.000Z", "miles": 2.0, "litres": 0.2, "mpg": 45.0, "stops": []} for i in range(3)]
NEW_FIELDS = {"regenRowsCar", "regenRowsLearned"}                      # kept by 1c: the only additions a recording's record may have

def dead_page():
    with app(motion={"rate": 50}, permissions=PERM) as page:
        page.evaluate("h => localStorage.setItem('kobd_trips', JSON.stringify(h))", OLD)
        page.reload(); wait(page, "typeof RR !== 'undefined'"); page.wait_for_timeout(1000)
        start(page, road=True); page.evaluate("RR.flush(true)"); page.evaluate(HIDE); page.wait_for_timeout(1500)
        page.reload(); wait(page, "typeof RR !== 'undefined'"); page.wait_for_timeout(2500)
        return page.evaluate("""async () => { const meta = await RR.trips();
            return {keys: Object.keys(localStorage).sort(), history: localStorage.getItem('kobd_trips'),
              outlines: (await RoadStore.all('outlines')).map(o => JSON.stringify(o)).sort(), meta: meta.map(m => Object.keys(m).sort()),
              archive: (await RoadStore.all('archive')).length}; }""")

# ---------- a page that dies: the same as d616a97 ----------
here = common.ROOT
base = pathlib.Path(tempfile.mkdtemp())
tar = subprocess.run(["git", "-C", str(here), "archive", "d616a97"], capture_output=True, check=True).stdout
with tarfile.open(fileobj=io.BytesIO(tar)) as t: t.extractall(base)
common.ROOT = base; was = dead_page()
common.ROOT = here; now = dead_page()
now["meta"] = [sorted(set(k) - NEW_FIELDS) for k in now["meta"]]
check(len(was["meta"]) == 1 and json.loads(was["history"]) == OLD, "setup: on d616a97 the dead trip leaves a recording and no history entry")
for k in ("keys", "history", "outlines", "meta", "archive"):
    check(now[k] == was[k], f"dead page: {k} as on d616a97" + ("" if now[k] == was[k] else f" (d616a97 {was[k]} / now {now[k]})"))

# ---------- two pages: neither finalises, discards or alters the other's trip ----------
with app() as a:
    start(a); a.evaluate(HIDE)                                          # A is cached with an open trip
    b = a.context.new_page(); errs = []; b.on("pageerror", lambda e: errs.append(str(e))); b.goto(a.url); b.wait_for_timeout(2000)
    check(trips(b) == [], f"two pages: opening B finalises nothing of A's ({len(trips(b))})")
    start(b); b.evaluate(HIDE); b.evaluate(SHOW); stop(b); only_b = trips(b)
    check(len(only_b) == 1, f"two pages: B's pagehide and Stop save only B's trip ({len(only_b)})")
    a.evaluate(SHOW); check(a.evaluate("tripOpen") is True and trips(a) == only_b, "two pages: A comes back with its trip open and history as B left it")
    a.evaluate("trip.km = 1.5"); stop(a); h = trips(a)
    check(len(h) == 2 and h[0] == only_b[0] and h[1]["km"] >= 1.4 and h[1]["endReason"] == "stop", f"two pages: A's Stop adds A's trip and leaves B's unaltered ({len(h)})")
    check(not a.errors and not errs, f"two pages: no JS errors {a.errors + errs}")

src = (here / "index.html").read_text(encoding="utf-8")
check(not [w for w in ("snapshotTripEnd", "provisional", "recoverPendingTrip", "RR.recover", "recovered=true") if w in src], "no recovery code is left")
print("RESULT", "ALL OK" if not FAILS else f"{len(FAILS)} FAILED"); sys.exit(1 if FAILS else 0)
