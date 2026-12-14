"""v6.7.5-diag.3 fix-up 4 (Codex re-review of e5b6ef5). Browser parts.
PRIVACY INVARIANT (property style, synthetic, seeded random): over generated fixtures (zone ties at the 4-zone cap, refresh failure, upgrade from older zones, coarse / unknown / missing
accuracy, CSV import, several days, shuffled import order)
  (a) no positioned row in the CSV or the JSON export lies inside any private place the Roads view displays,
  (b) the export uses the SAME places Roads shows (one selector, same order, same tie-break),
  (c) a place that qualifies is centred on the TRUE start fixes (a coarse or unknown-accuracy outer fix never moves it), when there is room for it under the 4-place cap,
  (d) if the places cannot be computed, the export is REFUSED with a clear message: no file, no 'protected' confirmation (fail closed).
Then items 4 (hide-and-resume keeps the two-second touch window) and 5 (8B withdrawal at 0 rpm). Coordinates are synthetic: offsets from the fictional anchor in tools/privacy_allow_coords.json."""
import json, math, os, random, sys
os.environ.setdefault('KEEP_GOING', '1')
from common import app, check, FAILS

SEED = 20261214
def metres(a, b): return math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])))
wait = lambda page, e, t=60000: page.wait_for_function(e, timeout=t)
ANCHOR = (54.0, -2.0)
def place(i, j): return (ANCHOR[0] + i * 0.02, ANCHOR[1] + j * 0.03)          # a grid 2.2 km x 2.0 km apart: never merged (merge distance 300 m)

def make(rng, kind):
    """-> dict(places=[(lat, lon)], trips=[{...}], expect_cover=bool, stale=bool, fail=bool, acc_mode)"""
    n_places = {"ties5": 5, "ties5_b": 5, "ties6": 6}.get(kind, rng.choice([2, 3]))
    cells = [(i, j) for i in range(3) for j in range(3)]; rng.shuffle(cells)
    places = [place(*c) for c in cells[:n_places]]
    trips, tid = [], 0
    for k, p in enumerate(places):
        days = 3 if kind.startswith("ties") else rng.choice([3, 4, 5])
        if kind == "ties5_b" and k == 0: days = 4                       # one place clearly ahead, four tied behind it
        for d in rng.sample(range(0, 12), days):
            tid += 1; ang = rng.uniform(0, 2 * math.pi); step = rng.uniform(14, 18)      # metres per second: the journey ends 560-720 m from its start, outside every merge distance
            trips.append({"id": tid, "t0": 1700000000000 + d * 86400000 + (k * 2 + rng.randint(0, 1)) * 3600000, "lat": p[0] + rng.uniform(-6e-5, 6e-5), "lon": p[1] + rng.uniform(-6e-5, 6e-5),
                          "dlat": step * math.cos(ang) / 111320, "dlon": step * math.sin(ang) / (111320 * math.cos(math.radians(p[0]))), "place": k})
    for t in trips:      # lead / trail rows: a coarse or unknown-accuracy fix well outside the fine ones
        if kind == "coarse_lead": t["lead"] = {"dlat": -0.0035, "dlon": 0, "acc": 80}; t["trail"] = {"dlat": 0.012, "dlon": 0, "acc": 400}
        if kind == "unknown_lead": t["lead"] = {"dlat": -0.0035, "dlon": 0, "acc": None}; t["trail"] = {"dlat": 0.012, "dlon": 0, "acc": None}
    rng.shuffle(trips)                                                  # catalogue order must not matter
    return {"kind": kind, "places": places, "trips": trips, "acc_mode": "none" if kind == "legacy_unknown" else "fine", "n_places": n_places}

BUILD = """(args) => { const {trips, acc_mode} = args, out = [];
  for (const t of trips) { const rows = [], base = {speed: 50, rpm: 1500, coolant: 85, n: 50, vRms: .5, vPp: 1, jerkMax: 5, rollRms: 3, pitchRms: 3, yawRms: 1, gx: 0, gy: 0, gz: 9.8, touched: false};
      const acc = acc_mode === 'none' ? null : 6;
      if (t.lead) rows.push({...base, t: t.t0 - 1000, lat: t.lat + t.lead.dlat, lon: t.lon + t.lead.dlon, acc: t.lead.acc});
      for (let i = 0; i < 40; i++) rows.push({...base, t: t.t0 + i * 1000, lat: t.lat + i * t.dlat, lon: t.lon + i * t.dlon, acc});
      if (t.trail) rows.push({...base, t: t.t0 + 41000, lat: t.lat + 39 * t.dlat + t.trail.dlat, lon: t.lon + 39 * t.dlon + t.trail.dlon, acc: t.trail.acc});
      out.push({id: t.id, rows}); }
  return {out, csv: RR.csvOf(out)}; }"""

def positioned(text_csv, js_text):
    cs = text_csv.strip().split("\n"); hd = cs[0].split(","); li, lo = hd.index("lat"), hd.index("lon")
    c = [(float(r[li]), float(r[lo])) for r in (l.split(",") for l in cs[1:]) if r[li] not in ("", "null")]
    j = [(r["lat"], r["lon"]) for t in json.loads(js_text)["trips"] for r in t["rows"] if r.get("lat") is not None]
    return c, j

def zones_of(page): return page.evaluate("RoadPrivacy.zones().map(z => ({id: z.id, lat: z.lat, lon: z.lon, radius: z.radius}))")
def view_roads(page, n):
    page.click('nav button[data-p="roads"]'); wait(page, f"document.querySelector('#roads-count').textContent === '{n}'"); page.wait_for_timeout(1800)

def run_export(page):
    page.evaluate("window.__confirmCalls = []; window.confirm = m => { window.__confirmCalls.push(m); return true; }; window.__exports = []")
    page.click('nav button[data-p="car"]')
    page.evaluate("window.__exp = null; RR.exportTrips(null, 'inv').then(v => { window.__exp = v; }, e => { window.__exp = 'error: ' + e.message; })")
    wait(page, "window.__exp !== null", 30000)
    return page.evaluate("({ret: window.__exp, files: window.__exports.map(f => ({name: f.name, text: f.text})), confirms: window.__confirmCalls, info: (document.getElementById('roadInfo') || {}).textContent || '', status: document.getElementById('status').textContent})")

def scenario(rng, kind, stale=False, fail=False, visit_first=True):
    fx = make(rng, kind); name = f"{kind}{'+stale' if stale else ''}{'+refresh-fail' if fail else ''}{'+no-roads-visit' if not visit_first else ''}"
    with app() as page:
        built = page.evaluate(BUILD, {"trips": fx["trips"], "acc_mode": fx["acc_mode"]})
        n = len(fx["trips"])
        page.evaluate("async (list) => { for (const t of list) await RR.put(t.id, t.rows[0].t, t.rows); }", built["out"])      # the recorder's own trips: what an export contains
        page.click('nav button[data-p="roads"]')
        if fx["kind"] in ("unknown_lead", "coarse_lead"): page.set_input_files("#roads-csv", {"name": "fx.csv", "mimeType": "text/csv", "buffer": built["csv"].encode()})      # the same journeys arriving by CSV import as well
        wait(page, f"document.querySelector('#roads-count').textContent === '{n}'"); page.wait_for_timeout(1800)
        shown = zones_of(page)                                          # what Roads displays for this data
        if stale:                                                       # an older model's places (upgrade): endpoints shifted 330 m
            page.evaluate("(pl) => { const ep = []; pl.forEach((p, k) => { for (let d = 1; d <= 4; d++) ep.push({lat: p[0] + 0.003, lon: p[1], day: '2023-11-1' + d}); }); RoadPrivacy.refreshAuto(ep); }", fx["places"])
        if fail:
            page.evaluate("() => { RoadStore.catalogue = async () => { throw new Error('forced refresh failure'); }; }")
        r = run_export(page)
        if fail:
            check(not r["files"] and r["ret"] is False, f"[{name}] (d) refresh failure: NO file is produced and the export reports not done (files {len(r['files'])}, ret {r['ret']})")
            check(not r["confirms"], f"[{name}] (d) no 'protected' confirmation is shown for an unverified export ({len(r['confirms'])} confirm calls)")
            check("not exported" in (r["info"] + r["status"]).lower() or "export not made" in (r["info"] + r["status"]).lower(), f"[{name}] (d) a clear refusal message is shown ('{(r['info'] + ' | ' + r['status'])[:140]}')")
            check(not page.errors, f"[{name}] no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))
            return
        check(r["ret"] is True and len(r["files"]) == 2, f"[{name}] export produced both files (ret {r['ret']}, {len(r['files'])} files)")
        if len(r["files"]) != 2: return
        after = zones_of(page)                                          # what the export used
        view_roads(page, n); roads = zones_of(page)                     # what Roads displays after (re)opening
        csv_pts = [e for e in r["files"] if e["name"].endswith(".csv")][0]["text"]; js_txt = [e for e in r["files"] if e["name"].endswith(".json")][0]["text"]
        c, j = positioned(csv_pts, js_txt)
        ids = lambda zs: sorted(z["id"] for z in zs)
        check(ids(after) == ids(roads) and (not visit_first or ids(shown) == ids(roads)), f"[{name}] (b) export used the SAME private places as Roads (export {ids(after)}, Roads {ids(roads)}, Roads-before {ids(shown)})")
        for label, pts in (("CSV", c), ("JSON", j)):
            inside = [p for p in pts if any(metres((z["lat"], z["lon"]), p) <= z["radius"] for z in roads)]
            check(not inside, f"[{name}] (a) no {label} row lies inside a private place Roads displays ({len(inside)} inside of {len(pts)} positioned rows)")
        check(len(c) == len(j) and len(c) > 0, f"[{name}] control: the rest is still exported (CSV {len(c)}, JSON {len(j)} positioned rows)")
        if fx["n_places"] <= 3:                                         # room under the 4-place cap: every place that qualifies must be covered at its TRUE start
            far = [k for k, p in enumerate(fx["places"]) if not any(metres((z["lat"], z["lon"]), p) <= 60 for z in roads)]
            check(not far, f"[{name}] (c) every qualifying place has a private place centred on its true start fixes (uncovered places: {far})")
            starts = [(t["lat"], t["lon"]) for t in fx["trips"]]
            leaked = [p for p in c if any(metres(p, s) <= 40 for s in starts)]
            check(not leaked, f"[{name}] (c) no exported row sits at a true start ({len(leaked)} leaked)")
        check(not page.errors, f"[{name}] no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))

rng = random.Random(SEED)
for kind in ("ties5", "ties5_b", "ties6"): scenario(rng, kind)
for kind in ("coarse_lead", "unknown_lead", "legacy_unknown", "plain"): scenario(rng, kind)
scenario(rng, "plain", stale=True)                                  # upgrade from older zones: first export, places must follow the current endpoints
scenario(rng, "ties5", stale=True)
scenario(rng, "plain", stale=True, fail=True)                       # refresh failure with stale places: fail closed
scenario(rng, "ties5", fail=True)

# ===================== item 4: hide-and-resume keeps the two-second touch correction =====================
GPS = {"permission": "granted"}; PERM = ["accelerometer", "gyroscope"]
FOCUS = """(() => { window.__focus = true; window.__vis = 'visible'; document.hasFocus = () => window.__focus;
  Object.defineProperty(document, 'visibilityState', {configurable: true, get: () => window.__vis});
  Object.defineProperty(document, 'hidden', {configurable: true, get: () => window.__vis === 'hidden'}); })()"""
with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:
    page.evaluate(FOCUS); page.click('nav button[data-p="car"]'); page.click("#btnRoad"); page.click("#btnConnect")
    wait(page, "document.getElementById('status').textContent.includes('trip running')"); wait(page, "RR.rowsThisTrip >= 6")
    page.evaluate("window.__vis = 'hidden'; document.dispatchEvent(new Event('visibilitychange'))"); page.wait_for_timeout(1100)
    page.evaluate("window.__vis = 'visible'; document.dispatchEvent(new Event('visibilitychange'))")
    tap = page.evaluate("(() => { const s = Math.floor(Date.now() / 1000); window.dispatchEvent(new Event('pointerdown')); return s; })()")
    page.wait_for_timeout(400)
    page.evaluate("RR.endTrip()"); page.wait_for_timeout(800)
    rows = page.evaluate("RR.trips().then(async ts => { const o = []; for (const t of ts) o.push(...await RR.rows(t.id)); return o; })")
    win = [r for r in rows if abs(r["t"] / 1000 - tap) <= 2]
    check(len(win) >= 2, f"item 4 setup: at least two stored rows lie within 2 s of the tap ({len(win)} of {len(rows)})")
    check(all(r.get("touched") is True for r in win), f"item 4: every stored row within 2 s of a tap made after hide-and-resume is touched ({sum(1 for r in win if r.get('touched') is True)} of {len(win)})")
    check(not page.errors, "item 4: no JS errors")
with app(motion={"rate": 50}, gps=GPS, permissions=PERM) as page:       # control: rows older than the touch window ARE still written on hide
    page.evaluate(FOCUS); page.click('nav button[data-p="car"]'); page.click("#btnRoad"); page.click("#btnConnect")
    wait(page, "document.getElementById('status').textContent.includes('trip running')"); wait(page, "RR.rowsThisTrip >= 9")
    n0 = page.evaluate("RR.trips().then(t => t.reduce((a, x) => a + (x.n || 0), 0))")
    page.evaluate("window.__vis = 'hidden'; document.dispatchEvent(new Event('visibilitychange'))"); page.wait_for_timeout(1500)
    n1 = page.evaluate("RR.trips().then(t => t.reduce((a, x) => a + (x.n || 0), 0))")
    check(n1 > n0, f"item 4 control: rows already past the touch window are written when the page is hidden ({n0} -> {n1})")

# ===================== item 5: 8B withdrawal is recorded before the rpm guard =====================
with app() as page:
    r = page.evaluate("""() => { const S = Math.floor(Date.now() / 1000) - 20, t0 = S * 1000 + 100; latest.rpm = 1500; latest.speed = 50; for (const k of ['regen','regenCar','regenLearn']) delete readHist[k];
      dpf.flag8B = true; dpf.at8B = t0; dpfUpdate(0.001);
      const during = regenAt(S + 1);
      latest.rpm = 0; dpf.flag8B = null; dpf.at8B = t0 + 2000; dpfUpdate(0.001);
      return {during, after: [regenAt(S + 2), regenAt(S + 3), regenAt(S + 5)]}; }""")
    check(r["during"] == 1, f"item 5 control: while 8B says regen the row carries it ({r['during']})")
    check(r["after"] == [None, None, None], f"item 5: a newer 8B reply withdrawing support at 0 rpm clears regen on later rows ({r['after']})")
    check(not page.errors, "item 5: no JS errors")

print("RESULT", "ALL OK" if not FAILS else f"{len(FAILS)} FAILED"); sys.exit(1 if FAILS else 0)
