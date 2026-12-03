"""v6.8.0 visual acceptance for Home: no clipped, overlapping or vanishing text under content growth. Matrix: 5 viewports x browser zoom 100/200% x font scale 1/1.5 x day/night x
Motorist/Insight/Engineer x pseudo-localised (about 1.5x longer, long words) status text x edit mode x status panel open. Two independent checks: (a) DOM geometry of every text run
(inside its tile, no overlap between runs, no tile whose content is taller than the tile, no horizontal overflow) and (b) RENDERED PIXELS of each tile screenshot (ink must not touch the
padding ring, which would mean clipped glyphs). Evidence class: SYNTHETIC. Browser zoom is emulated by a smaller viewport at a higher device scale factor; Android font size by scaling
the app's font tokens; neither is a substitute for a real device."""
import io, json, sys
from PIL import Image
from common import app, check, OUT

JS = r"""() => { const out = [], P = document.getElementById('p_home');
  const regs = [...P.querySelectorAll('.ht, .hs')];
  for (const t of regs) { const id = t.dataset.id || 'strip', tr = t.getBoundingClientRect(), runs = [];
    const w = document.createTreeWalker(t, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) { const n = w.currentNode; if (!n.textContent.trim()) continue; const el = n.parentElement, cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden' || el.closest('.svw') || el.getClientRects().length === 0) continue;
      const r = document.createRange(); r.selectNodeContents(n); for (const q0 of r.getClientRects()) if (q0.width > 0.5 && q0.height > 0.5) { const sh = q0.height * .12, q = {left: q0.left, right: q0.right, top: q0.top + sh, bottom: q0.bottom - sh}; runs.push({q, txt: n.textContent.trim().slice(0, 30)}); } }
    for (const x of runs) if (x.q.left < tr.left - .5 || x.q.right > tr.right + .5 || x.q.top < tr.top - .5 || x.q.bottom > tr.bottom + .5) out.push(['outside', id, x.txt]);
    for (let i = 0; i < runs.length; i++) for (let j = i + 1; j < runs.length; j++) { const a = runs[i].q, b = runs[j].q, ow = Math.min(a.right, b.right) - Math.max(a.left, b.left), oh = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      if (ow > 2 && oh > 3) out.push(['overlap', id, runs[i].txt + ' | ' + runs[j].txt]); }
    if (t.scrollHeight > t.clientHeight + 1) out.push(['taller-than-tile', id, t.scrollHeight + '>' + t.clientHeight]);
    if (t.scrollWidth > t.clientWidth + 1) out.push(['wider-than-tile', id, t.scrollWidth + '>' + t.clientWidth]);
    for (const e of t.querySelectorAll('*')) { const cs = getComputedStyle(e); if ((cs.overflow !== 'visible') && e.scrollWidth > e.clientWidth + 1 && e.clientWidth > 0 && !e.matches('pre, .svw')) out.push(['clipped-element', id, e.className || e.tagName]); } }
  if (P.scrollWidth > P.clientWidth + 1) out.push(['page-overflow-x', 'p_home', P.scrollWidth + '>' + P.clientWidth]);
  return out; }"""

def ink_clipped(png, sc=1):
    """Rendered check: the ring 3.5..5.5 css px inside the tile border (the padding area) must hold no glyph ink. Rounded corners are skipped; a divider rule that spans the
    whole width (the strip's panel separator) is a border, not text, and is ignored."""
    im = Image.open(io.BytesIO(png)).convert("RGB"); w, h = im.size; px = im.load(); k = int(16 * sc) + 6
    bgc = px[w // 2, int(4.5 * sc)] if h > 12 * sc else px[w // 2, 2]
    far = lambda c: sum(abs(c[i] - bgc[i]) for i in range(3)) > 120
    rule_rows = {y for y in range(h) if sum(1 for x in range(int(8 * sc), w - int(8 * sc)) if far(px[x, y])) > 0.9 * (w - 16 * sc)}
    rule_cols = {x for x in range(w) if sum(1 for y in range(int(8 * sc), h - int(8 * sc)) if far(px[x, y])) > 0.9 * (h - 16 * sc)}
    bad = 0
    for d in (int(3.5 * sc), int(4.5 * sc), int(5.5 * sc)):
        for x in range(k, w - k):
            if x in rule_cols: continue
            bad += far(px[x, d]) + far(px[x, h - 1 - d])
        for y in range(k, h - k):
            if y in rule_rows: continue
            bad += far(px[d, y]) + far(px[w - 1 - d, y])
    return bad


def sliced_ring(page, sel, sc, vh):
    """Rendered-pixel check for an element taller than the browser's screenshot limit: scroll through it in viewport-sized slices (header and navigation hidden so they cannot
    paint over it) and test the left and right padding rings of every visible row. Top and bottom rings are covered by the geometry check."""
    page.add_style_tag(content="header,nav{visibility:hidden!important}"); page.wait_for_timeout(80); bad = 0
    el = page.query_selector(sel); H = el.bounding_box()["height"]; step = max(200, vh - 200); pos = 0
    while True:
        page.evaluate("p => { document.getElementById('p_home').scrollTop = p }", pos); page.wait_for_timeout(60)
        bb = el.bounding_box(); im = Image.open(io.BytesIO(page.screenshot())).convert("RGB"); w, h = im.size; px = im.load()
        x0, x1 = int(bb["x"] * sc), int((bb["x"] + bb["width"]) * sc); ya, yb = max(0, int(bb["y"] * sc) + int(18 * sc)), min(h, int((bb["y"] + bb["height"]) * sc) - int(18 * sc))
        if yb > ya:
            bg = px[x0 + int(4.5 * sc), (ya + yb) // 2]; far = lambda c: sum(abs(c[i] - bg[i]) for i in range(3)) > 120
            for y in range(ya, yb):
                if sum(1 for x in range(x0 + int(8 * sc), x1 - int(8 * sc), 2) if far(px[x, y])) > 0.9 * ((x1 - x0 - 16 * sc) / 2): continue          # a divider rule, not text
                for d in (int(3.5 * sc), int(4.5 * sc), int(5.5 * sc)): bad += far(px[x0 + d, y]) + far(px[x1 - 1 - d, y])
        if pos + vh >= H + 220: break
        pos += step
    return bad

PSEUDO = """() => { const pl = t => String(t).split(' ').map(w => w.length > 5 ? w + 'ungsmäßig' : w).join(' ') + ' ····';
  for (const c of Object.values(OpStatus.CAT)) for (const k of ['msg', 'reason', 'impact', 'recovery', 'action']) { const f = c[k]; if (f == null || f.__pl) continue; const g = typeof f === 'function' ? (p => pl(f(p))) : pl(f); if (typeof g === 'function') g.__pl = 1; c[k] = g; } }"""
SEED = """() => { const mk = (i, km, l, ph) => ({date: new Date(Date.UTC(2026, 10, 30 - i, 7, 45)).toISOString(), miles: km / 1.609344, km, litres: l == null ? 0 : km * l / 100, mpg: l == null ? null : 282.48 / l, lPer100: l, jid: 'jL' + i, jKm: km, stops: [], rr: null, end: null,
    jr: {distKm: km, durS: km * 80, obdS: ph ? 0 : km * 78, gpsS: km * 79, phoneOnly: ph, v: 1}});
  localStorage.setItem('kobd_trips', JSON.stringify([mk(9, 23.9, 5.9), mk(8, 24.6, 5.6), mk(7, 96.2, 5.1), mk(6, 11.3, null, true), mk(5, 23.7, 6.2), mk(4, 24.2, 5.7)])); tripsCache = JSON.parse(localStorage.getItem('kobd_trips'));
  localStorage.setItem('kobd_fuelLogMig', '1'); localStorage.setItem('kobd_fuelLog', JSON.stringify([{id: 'l1', t: '2026-11-22T10:10:00.000Z', litres: 46.2, price: 1.459, full: true, tKnown: true}])); }"""

VPS = [(360, 690), (412, 915), (915, 412), (800, 1280), (1280, 800)]
CONF = [(1, 1, "night"), (2, 1, "night"), (1, 1.5, "night"), (2, 1.5, "night"), (1, 1, "day")]
fails = 0; n = 0
for (vw, vh) in VPS:
    for (zoom, fs, theme) in CONF:
        if zoom == 2 and (vw, vh) in [(800, 1280), (1280, 800)] and fs == 1.5: continue
        vp = (round(vw / zoom), round(vh / zoom))
        with app(home=True, viewport=vp, theme=theme, device_scale_factor=zoom, sim={"granted": False}, gps={"permission": "granted", "speed": 0}) as page:
            page.wait_for_function("typeof HomeUI_ !== 'undefined'")
            if fs != 1: page.add_style_tag(content=":root{--fscale:%s;--fs-xs:calc(11px*%s);--fs-s:calc(13px*%s);--fs-m:calc(15px*%s);--fs-l:calc(18px*%s);--fs-xl:calc(22px*%s)}" % ((fs,) * 6))
            page.add_style_tag(content='*{animation:none!important;transition:none!important}#hLive,#backBtn,#navToast{visibility:hidden!important}')      # floating thumb-zone controls are checked by test_onehand.py; they would paint over a tile in an element screenshot      # rendered-pixel checks must not catch a fade in progress
            page.evaluate(SEED); page.evaluate(PSEUDO)
            tag = f"{vw}x{vh} zoom{int(zoom*100)} font{fs} {theme}"
            for lvl in ("motorist", "insight", "engineer"):
                for variant in ("closed", "panel", "edit"):
                    page.evaluate("openPane('home')"); page.evaluate("HomeUI_.setEditing(false); HomeUI_.render()")
                    if page.query_selector("#hsPanel"): page.click("#hsToggle")
                    page.click(f"button[data-lvl={lvl}]")
                    if variant == "panel": page.click("#hsToggle"); page.click("[data-rec=ecu]"); page.click("[data-ev=ecu]")
                    if variant == "edit": page.click("#hEdit")
                    page.wait_for_timeout(120)
                    probs = page.evaluate(JS); n += 1
                    ok = not probs
                    if not ok: fails += 1
                    check(ok, f"{tag} {lvl}/{variant}: no clipped, overlapping or overflowing text{'' if ok else ' -> ' + json.dumps(probs[:4])}")
                    if variant in ("closed", "panel"):
                        bad = []; tall = []; page.set_viewport_size({'width': vp[0], 'height': 4000}); need = page.evaluate("document.getElementById('p_home').scrollHeight") + 400; page.set_viewport_size({'width': vp[0], 'height': min(int(15000 / zoom), max(vp[1], need))}); page.evaluate("document.getElementById('p_home').scrollTop = 0"); page.wait_for_timeout(80)
                        for t in page.query_selector_all("#p_home .ht, #p_home .hs"):
                            if t.bounding_box()['height'] * zoom > 12000: tall.append(t); continue
                            png = t.screenshot(); k = ink_clipped(png, zoom)
                            if k: page.wait_for_timeout(400); page.evaluate("document.getElementById('p_home').scrollTop = 0"); png = t.screenshot(); k = ink_clipped(png, zoom)      # a live tick can repaint mid-capture; real clipping persists
                            if k: bad.append((t.get_attribute("data-id") or "strip", k))
                        page.set_viewport_size({'width': vp[0], 'height': vp[1]})
                        for t in tall:
                            k = sliced_ring(page, "#p_home .hs", zoom, vp[1]); page.evaluate("document.getElementById('p_home').scrollTop = 0"); page.evaluate("[...document.querySelectorAll('style')].forEach(e => { if (e.textContent.startsWith('header,nav{visibility:hidden')) e.remove() })")
                            print(f"NOTE {tag} {lvl}/{variant}: strip is {t.bounding_box()['height']:.0f} css px tall: checked in scrolled slices (left/right rings)")
                            if k: bad.append(('strip', k))
                        check(not bad, f"{tag} {lvl}/{variant}: rendered pixels: no glyph ink in the padding ring of any tile{'' if not bad else ' -> ' + str(bad)}")
            if (vw, vh, zoom, fs, theme) in [(412, 915, 1, 1, "night"), (412, 915, 2, 1.5, "night"), (915, 412, 1, 1, "night"), (1280, 800, 1, 1, "day")]:
                page.click("button[data-lvl=engineer]"); page.evaluate("HomeUI_.render()"); page.screenshot(path=str(OUT / f"homelayout-{vw}x{vh}-z{int(zoom*100)}-f{fs}-{theme}.png"), full_page=False)
            chrome = page.evaluate("""() => { const out = [];
              for (const bar of [document.querySelector('header'), document.querySelector('nav')]) {
                const runs = []; for (const b of bar.querySelectorAll('button, #status, h1')) { if (!b.getClientRects().length) continue; const r = b.getBoundingClientRect(); runs.push({n: (b.id || b.dataset.p || b.tagName), r}); }
                for (let i = 0; i < runs.length; i++) for (let j = i + 1; j < runs.length; j++) { const a = runs[i].r, c = runs[j].r; if (Math.min(a.right, c.right) - Math.max(a.left, c.left) > 2 && Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top) > 3) out.push([bar.tagName, 'overlap', runs[i].n, runs[j].n]); }
                for (const b of bar.querySelectorAll('button')) if (b.getClientRects().length && b.scrollWidth > b.clientWidth + 1) out.push([bar.tagName, 'label-clipped', b.id || b.dataset.p]); }
              return out; }""")
            check(not chrome, f"{tag}: header and navigation: no overlapping or clipped controls{'' if not chrome else ' -> ' + json.dumps(chrome[:4])}")
            for sel in ["#btnConnect", "#btnDemo", 'nav button[data-p="home"]', 'nav button[data-p="car"]']:
                page.locator(sel).scroll_into_view_if_needed(); bb = page.locator(sel).bounding_box()
                check(bb and bb["x"] >= -1 and bb["x"] + bb["width"] <= vp[0] + 1, f"{tag}: {sel} can be scrolled fully into view and tapped")
            check(not page.errors, f"{tag}: no JS errors")
print(f"{n} geometry configurations checked, {fails} with problems")
