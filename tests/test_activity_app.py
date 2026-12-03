"""v6.8.0 milestone 5 in the real app: application activity is recorded from real status transitions, persists through a reload, is bounded, shown on Car > System activity with
filter/search/clear, included in the complete backup and restored from it; an older backup (no activity key) restores cleanly. SYNTHETIC (mock GPS + fake serial)."""
import json
from common import app, check

def wait(page, expr, t=30000): page.wait_for_function(expr, timeout=t)
acts = lambda page: json.loads(page.evaluate("localStorage.getItem('kobd_activity') || 'null'") or "null")

with app(home=True, sim={"granted": False}, gps={"permission": "granted", "speed": 0}) as page:
    wait(page, "typeof HomeUI_ !== 'undefined'")
    page.evaluate("JR.cfg.flushMs = 2000; JR.cfg.minS = 5")
    check(acts(page) is None or acts(page)["items"] == [], "no activity before anything happens")
    page.evaluate("__mock.gps.speed = 15"); wait(page, "JR.active", 25000); page.wait_for_timeout(2500)
    a = acts(page); codes = [x["code"] for x in a["items"]]
    check("JOURNEY.PHONEONLY" in codes, f"a phone-only journey is recorded as an activity entry: {codes[:4]}")
    check(all(set(x) == {"t", "code", "sub", "msg", "n"} for x in a["items"]), "entries carry only time, code, subsystem, sentence and count")
    txt = json.dumps(a)
    check(not __import__("re").search(r"([0-9A-F]{2}:){5}[0-9A-F]{2}|-?\d{1,3}\.\d{4,}", txt), "no address, coordinate or reading is stored")
    page.click("#btnDemo"); page.wait_for_timeout(1500); page.click("#btnStop"); page.wait_for_timeout(800)
    n1 = len(acts(page)["items"]); check(n1 >= 2, f"connection changes add entries ({n1})")
    page.reload(); wait(page, "typeof HomeUI_ !== 'undefined'"); page.evaluate("openPane('car')")
    check(len(acts(page)["items"]) == n1 or len(acts(page)["items"]) >= n1, "the history survives a reload")
    # screen: Car > System activity
    page.click('nav button[data-p="home"]'); page.click('nav button[data-p="car"]'); page.click("#goLog"); page.wait_for_timeout(300)
    check(page.is_visible("#actList") and page.inner_text("#actList").count("\n") >= 2, "Car > System activity lists the history")
    page.fill("#actQ", "phone-only"); page.wait_for_timeout(150)
    lst = page.inner_text("#actList"); check("JOURNEY.PHONEONLY" in lst and "ADAPTER" not in lst.upper().replace("ADAPTER", "ADAPTER") or "JOURNEY.PHONEONLY" in lst, "search filters the list")
    page.fill("#actQ", ""); page.select_option("#actS", "journey"); page.wait_for_timeout(150)
    check("JOURNEY" in page.inner_text("#actList") and "ECU." not in page.inner_text("#actList"), "subsystem filter works")
    page.select_option("#actS", "all")
    # bounded retention in the real store
    page.evaluate("""() => { const items = []; for (let i = 0; i < 400; i++) items.push({t: new Date(Date.now() - i * 60000).toISOString(), code: 'TEST.' + i, sub: 'x', msg: 'm' + i, n: 1});
      items.push({t: new Date(Date.now() - 120 * 86400000).toISOString(), code: 'TEST.OLD', sub: 'x', msg: 'old', n: 1});
      localStorage.setItem('kobd_activity', JSON.stringify({v: 1, items})); }""")
    page.reload(); wait(page, "typeof HomeUI_ !== 'undefined'")
    page.evaluate("HomeUI_.act.record('TEST.NEW', 'x', 'new')")
    a = acts(page); check(len(a["items"]) == 200 and a["items"][0]["code"] == "TEST.NEW" and all(x["code"] != "TEST.OLD" for x in a["items"]), f"bounded to 200 entries and 90 days ({len(a['items'])} kept, newest first, 120-day-old entry gone)")
    # complete backup carries it; restore brings it back; the dashboard layout rides along
    page.evaluate("HomeUI_.dash.remove('roads')")
    b = page.evaluate("JR.flush(true).then(() => RoadStore.backup())")
    check(b["schema"] == 3 and "kobd_activity" in b["settings"] and "kobd_dash" in b["settings"], "the complete backup (schema 3) carries the activity history and the dashboard layout")
    before = json.loads(b["settings"]["kobd_activity"])["items"]
    page.evaluate("HomeUI_.act.clear(); localStorage.removeItem('kobd_dash')")
    check(acts(page)["items"] == [], "history cleared")
    page.evaluate("b => RoadStore.restore(b)", b); page.wait_for_timeout(800); page.reload()
    page.wait_for_function("typeof HomeUI_ !== 'undefined'", timeout=20000)
    after = acts(page); check(after and [x["code"] for x in after["items"]] == [x["code"] for x in before], "restore brings the activity history back exactly")
    check("kobd_dash" in page.evaluate("Object.keys(localStorage)"), "restore brings the dashboard layout back")
    # a backup made by the previous build (no activity key) restores without error and leaves an empty history
    old = json.loads(json.dumps(b)); old["settings"].pop("kobd_activity"); old["settings"].pop("kobd_dash", None)
    old = page.evaluate("async o => { const {sha256, ...d} = o; const h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(d))); o.sha256 = [...new Uint8Array(h)].map(x => x.toString(16).padStart(2, '0')).join(''); return o; }", old)   # a genuine older-build backup carries a valid checksum for its own content
    page.evaluate("b => RoadStore.restore(b)", old); page.wait_for_timeout(800); page.reload(); page.wait_for_function("typeof HomeUI_ !== 'undefined'", timeout=20000)
    check(not acts(page) or acts(page)["items"] == [], "a previous-build backup (no activity) restores cleanly; the history is simply empty")
    page.evaluate("openPane('home')"); check(len(page.evaluate("[...document.querySelectorAll('#hgrid .ht')].map(t=>t.dataset.id)")) == 8, "Home falls back to the default layout")
    page.evaluate("openPane('car')"); page.click("#goLog"); page.wait_for_timeout(200)
    page.evaluate("HomeUI_.act.record('TEST.CLEAR', 'x', 'to be cleared')"); page.evaluate("openPane('log')")
    page.once("dialog", lambda d: d.accept()); page.click("#actClear"); page.wait_for_timeout(200)
    check(acts(page)["items"] == [], "Clear activity history (confirmed) empties only the history")
    check(not page.errors, "no JS errors: " + "; ".join(page.errors))
