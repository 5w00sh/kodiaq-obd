"""EXPECTED FAILURES: defects inherited from d616a97 (Codex review of d6d216d). Each states the CORRECT behaviour and currently does not meet it. Not fixed here: each gets its own fix-up.
An unexpected pass fails the suite, so the test is turned into an ordinary one when the defect is fixed. A broken setup also fails (it is not an expected failure). Synthetic data only."""
import sys
from common import app, check, FAILS

def xfail(correct, name):
    print(("XPASS (fixed? make this an ordinary test) " if correct else "XFAIL ") + name)
    if correct: sys.exit(1)

with app() as page:
    out = page.evaluate("""async () => { let ctl, n = 0; reader = new ReadableStream({start(c){ ctl = c; }}).getReader(); buf = '';
        writer = {write: async () => { const k = ++n; if (k > 1) setTimeout(() => ctl.enqueue(enc.encode('R' + k + '\\r>')), 10); }};        // reply 1 is never delivered; every later one is
        const out = []; for (let i = 0; i < 5; i++){ try{ out.push((await cmd('010C', 300))[0]); }catch(e){ out.push(e.message); } } return out; }""")
    check(out[0] == "timeout" and len(out) == 5, f"setup: the first reply is lost ({out})")
    xfail(out[1:] == ["R2", "R3", "R4", "R5"], "a_timed_out_read_must_not_consume_the_next_reply")

with app() as page:
    seen = page.evaluate("""() => { noteRead('regenCar', 1); const sec = () => Math.floor(Date.now() / 1000), before = regenSrcAt(sec()); newTrip(); return [before, regenSrcAt(sec())]; }""")
    check(seen[0] == "car-8B", f"setup: the old trip's 8B reading is there ({seen[0]})")
    xfail(seen[1] is None, "a_previous_trips_8B_reading_must_not_label_the_next_trips_rows")

with app() as page:
    r = page.evaluate("""async () => { const b = await RoadStore.backup(), {sha256, ...data} = b, t = Date.now() - 60000;
        data.stores.trips = [{id: t, start: t, end: t, n: 1, bytes: 250, rr: 1, endEvidence: {lastRpm: 800, extra: 'SYNTHETIC-MARKER-A'}, obdSilences: [{extra: 'SYNTHETIC-MARKER-B'}]}];
        data.stores.chunks = [{tripId: t, i: 0, rows: [{t, regenSrc: 'SYNTHETIC-MARKER-C'}]}];
        const text = JSON.stringify(data), h = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))), x => x.toString(16).padStart(2, '0')).join('');
        await RoadStore.restore({...data, sha256: h}); window.confirm = () => true; window.__exports = []; const ok = await RR.exportTrips(null, 'x');
        return {ok, text: window.__exports.map(f => f.text).join('')}; }""")
    check(r["ok"] is True and '"lastRpm":800' in r["text"], "setup: the restored recording is exported")
    xfail("SYNTHETIC-MARKER" not in r["text"], "export_must_only_carry_the_documented_fields_of_restored_records")

sys.exit(1 if FAILS else 0)
