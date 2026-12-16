"""v6.7.5-diag.4 fix-up 1d: a failed or retried road write never lets the next drive reuse the previous recording (S5), counts hold committed rows only, and the orphaned
kobd_tripPending key from fix-up 1b is removed at startup. Synthetic only: mock adapter, mock motion, no coordinates."""
import json, os, sys
os.environ.setdefault('KEEP_GOING', '1')
from common import app, check, FAILS

PERM = ["accelerometer", "gyroscope"]
wait = lambda page, e, t=60000: page.wait_for_function(e, timeout=t)
def trips(page): return json.loads(page.evaluate("localStorage.getItem('kobd_trips') || '[]'"))
def start(page, rows):
    page.evaluate("__mock.cruise = 90; window.confirm = () => true")
    if not page.evaluate("RR.on"): page.click('nav button[data-p="car"]'); page.click("#btnRoad")
    page.click("#btnConnect"); wait(page, "document.getElementById('status').textContent.includes('trip running')")
    wait(page, "latest.rpm > 300 && latest.speed > 5 && latest.volt != null", 30000); page.evaluate("trip.km = 1")
    wait(page, f"RR.rowsThisTrip >= {rows}", 40000)
def regen(page):
    page.evaluate("supportedPids.delete('8B')"); page.wait_for_timeout(2500)
    page.evaluate("dpf.flag8B = true; dpf.at8B = Date.now()"); wait(page, "dpf.active", 20000)
def stop(page): page.evaluate("document.getElementById('btnStop').click()"); wait(page, "!running"); page.wait_for_timeout(800)
# a write of a recording's record is aborted (the whole transaction, rows included): __failNext = the next n end-of-trip writes, __failId = every write of that recording
FAIL = """(() => { const put = IDBObjectStore.prototype.put; window.__failNext = 0; window.__failId = null; window.__aborts = 0;
  IDBObjectStore.prototype.put = function(v, ...a){ const r = put.call(this, v, ...a);
    if (this.name === 'trips' && (v.id === window.__failId || (v.endReason && window.__failNext > 0))){ if (v.id !== window.__failId) window.__failNext--; window.__aborts++; this.transaction.abort(); }
    return r; }; })()"""
STORE = """(async () => { const o = {}; for (const m of await RR.trips()) o[m.id] = {meta: m, t: (await RR.rows(m.id)).map(r => r.t).sort(), car: (await RR.rows(m.id)).filter(r => r.regenSrc === 'car-8B').length}; return o; })()"""
def no_errors(page, tag): check(not page.errors, f"{tag}: no JS errors or unhandled rejections" + ("" if not page.errors else ": " + "; ".join(page.errors)))

# ---------- a failed metadata-only write, then a successful retry, then the next drive ----------
with app(motion={"rate": 50}, permissions=PERM) as page:
    page.evaluate(FAIL); start(page, 6); page.evaluate("RR.flush(true)"); page.evaluate("__failNext = 1"); stop(page); page.wait_for_timeout(7000)
    check(page.evaluate("__aborts") == 1, "S5a setup: one end-of-trip write was aborted")
    one = page.evaluate(STORE); id1 = str(trips(page)[0]["rr"])
    check(len(one) == 1 and one[id1]["meta"].get("endReason") == "stop", f"S5a: the retry stored the end of the first recording ({[m['meta'].get('endReason') for m in one.values()]})")
    start(page, 4); stop(page); h = trips(page); two = page.evaluate(STORE)
    check(len(h) == 2 and h[0]["rr"] != h[1]["rr"] and len(two) == 2, f"S5a: the next drive has its own recording ({[t.get('rr') for t in h]}, {len(two)} stored)")
    check(two[id1]["t"] == one[id1]["t"] and two[id1]["meta"] == one[id1]["meta"], f"S5a: the first recording is unchanged by the second drive ({len(one[id1]['t'])} -> {len(two[id1]['t'])} rows)")
    no_errors(page, "S5a")

# ---------- persistent failure with rows still buffered ----------
with app(motion={"rate": 50}, permissions=PERM) as page:
    page.evaluate(FAIL); start(page, 3); regen(page); n = page.evaluate("RR.rowsThisTrip"); wait(page, f"RR.rowsThisTrip >= {n + 4}", 40000)
    page.evaluate("RR.flush(true)"); page.wait_for_timeout(300); page.evaluate("__failId = RR.curId()"); id1 = str(page.evaluate("__failId"))
    n = page.evaluate("RR.rowsThisTrip"); wait(page, f"RR.rowsThisTrip >= {n + 4}", 40000); stop(page); page.wait_for_timeout(1500)
    s = page.evaluate(STORE); t = trips(page)[0]; committed = s[id1]["car"]; out = page.evaluate("RoadStore.all('outlines')")
    check(t["regenRowsCar"] == committed and out[0]["regenRowsCar"] == committed, f"S5b: summary and outline count committed rows only ({t['regenRowsCar']}, {out[0]['regenRowsCar']} vs {committed})")
    start(page, 4); stop(page); h = trips(page); s2 = page.evaluate(STORE)
    check(len(h) == 2 and str(h[1]["rr"]) != id1 and s2[id1]["t"] == s[id1]["t"], f"S5b: the next drive has its own recording; the first is not appended to ({[x.get('rr') for x in h]})")
    page.evaluate("__failId = null"); page.wait_for_timeout(8000); s3 = page.evaluate(STORE); h = trips(page); out = {o["date"]: o for o in page.evaluate("RoadStore.all('outlines')")}
    check(len(s3[id1]["t"]) > len(s[id1]["t"]) and s3[id1]["meta"].get("endReason") == "stop", f"S5b: the kept rows are written once storage works again ({len(s[id1]['t'])} -> {len(s3[id1]['t'])})")
    check(h[0]["regenRowsCar"] == s3[id1]["car"] == out[h[0]["date"]]["regenRowsCar"] and s3[id1]["car"] > committed, f"S5b: and summary and outline follow ({h[0]['regenRowsCar']}, {s3[id1]['car']})")
    no_errors(page, "S5b")

# ---------- the orphaned fix-up 1b key ----------
SNAP = "Object.fromEntries(Object.keys(localStorage).filter(k => k !== 'kobd_motionLog').sort().map(k => [k, localStorage.getItem(k)]))"
def reload(page): page.reload(); wait(page, "typeof RR !== 'undefined'"); page.wait_for_timeout(1500)
with app() as page:
    reload(page); reload(page); before = page.evaluate(SNAP)
    page.evaluate("localStorage.setItem('kobd_tripPending', '{\"synthetic\": 1}'); localStorage.setItem('kobd_tripPendingKeep', 'x')"); reload(page); after = page.evaluate(SNAP)
    check("kobd_tripPending" not in after, "key: kobd_tripPending is deleted at startup")
    check(after == {**before, "kobd_tripPendingKeep": "x"}, f"key: no other key is touched ({sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))})")
    check(page.inner_text("#log").count("leftover recovery data") == 1, "key: logged once")
    reload(page); check("leftover recovery data" not in page.inner_text("#log"), "key: nothing to log at the next start")
    no_errors(page, "key")

print("RESULT", "ALL OK" if not FAILS else f"{len(FAILS)} FAILED"); sys.exit(1 if FAILS else 0)
