"""KODIAQ simulator scenario runner (SYNTHETIC evidence). Plays tests/sim/scenarios/*.json against the real app behind the fake serial.
A scenario = {name, evidence, setup:{sim:{...fake-serial options}, local:{localStorage seed}, ecuWaitMs, connect:'tap'|'auto'|null}, timeline:[{t,op,...}], expect:[{t,probe,...}]}.
Probes: status (header text contains/equals), tile (value text of #t_<name>), counts (simulator counters: requestPort/opens/maxReaders...), conn (ConnectionManager state), eval (JS expression equals).
Times are real seconds from scenario start (keep scenarios short); the same timeline also drives the Tier B Bluetooth simulator."""
import json, pathlib, time, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from common import app, check

SCEN = pathlib.Path(__file__).resolve().parent / "scenarios"

def probe(page, e):
    k = e["probe"]
    if k == "status": return page.inner_text("#status").strip()
    if k == "tile": return page.inner_text(f"#t_{e['name']} .val").strip().split("\n")[0].strip()
    if k == "counts": return page.evaluate(f"__simSerial.{e['name']}")
    if k == "conn": return page.evaluate("Conn.state")
    if k == "eval": return page.evaluate(e["expr"])
    raise ValueError(k)

def holds(val, e):
    if "equals" in e: return val == e["equals"]
    if "contains" in e: return e["contains"] in str(val)
    if "not_contains" in e: return e["not_contains"] not in str(val)
    if "lte" in e: return val <= e["lte"]
    if "gte" in e: return val >= e["gte"]
    if "not_equals" in e: return val != e["not_equals"]
    raise ValueError(e)

def run(path):
    sc = json.loads(pathlib.Path(path).read_text())
    st = sc.get("setup", {})
    with app(sim=st.get("sim", {})) as page:
        if st.get("ecuWaitMs"): page.add_init_script(f"window.__ECU_WAIT_MS = {int(st['ecuWaitMs'])};")
        for k, v in (st.get("local") or {}).items(): page.add_init_script(f"try{{ if(!sessionStorage.getItem('__seeded_{k}')){{ localStorage.setItem('kobd_{k}', {json.dumps(json.dumps(v))}); sessionStorage.setItem('__seeded_{k}','1'); }} }}catch(e){{}}")
        if st.get("ecuWaitMs") or st.get("local"): page.reload()          # the seeds are init scripts: they apply from the next load
        t0 = time.time()
        if st.get("connect") == "tap": page.click("#btnConnect")
        events = sorted([("do", x["t"], x) for x in sc.get("timeline", [])] + [("exp", x["t"], x) for x in sc.get("expect", [])], key=lambda z: (z[1], 0 if z[0] == "do" else 1))
        for kind, t, x in events:
            wait = t - (time.time() - t0)
            if wait > 0: page.wait_for_timeout(int(wait * 1000))
            if kind == "do":
                if x["op"] == "reload": page.reload(); continue
                if x["op"] == "tap": page.click(x["sel"]); continue
                if x["op"] == "announce": page.evaluate("__sim.announce()"); continue
                page.evaluate("o => __sim.op(o)", x)
            else:
                deadline = time.time() + x.get("within", 0)
                while True:
                    v = probe(page, x)
                    if holds(v, x) or time.time() >= deadline: break
                    page.wait_for_timeout(200)
                check(holds(v, x), f"[{sc['name']}] t={t}s {x.get('label') or x['probe']}: {v!r}")
        check(not page.errors, f"[{sc['name']}] no JS errors" + ("" if not page.errors else ": " + "; ".join(page.errors)))
        check(page.evaluate("__simSerial.maxReaders") <= 1, f"[{sc['name']}] never more than one serial reader at a time")
        import re
        GRAMMAR = re.compile(r"^(AT(Z|E0|L0|S0|H0|SP0|DPN|RV)|01[0-9A-F]{2}|0902|03|07|0A)$")
        check(all(GRAMMAR.match(w) for w in page.evaluate("__simSerial.writes")), f"[{sc['name']}] every request that reached the adapter is on the read-only allowlist")

if __name__ == "__main__":
    names = sys.argv[1:] or sorted(p.name for p in SCEN.glob("*.json"))
    for n in names: run(SCEN / n)
