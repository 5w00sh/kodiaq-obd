"""v6.8.0 milestone 4: the approved visual identity is applied consistently to Journeys, Fuel, Roads, Car and System activity, with no clipped, overlapping or vanishing text, at
phone portrait/landscape, tablet and desktop sizes, browser zoom 100/200%, day and night, populated by a real Demo run so instrument tiles carry values. Geometry of every text run in every
card/tile (inside it, no overlap) + horizontal overflow + shared tokens + contrast + control size. Third-party map internals (Leaflet attribution) are excluded. SYNTHETIC."""
import json, sys
from common import app, check, OUT

JS = r"""(id) => { const P = document.getElementById(id), out = [];
  const cards = [...P.querySelectorAll('section, .tile, .atlas-panel, .atlas-head, .note, .warnbox')].filter(e => e.getClientRects().length && !e.closest('.leaflet-container'));
  for (const c of cards) { const cr = c.getBoundingClientRect(), runs = [];
    const w = document.createTreeWalker(c, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) { const n = w.currentNode; if (!n.textContent.trim()) continue; const el = n.parentElement; if (el.closest('.leaflet-container,.svw,.sr,script,style,option,textarea') || !el.getClientRects().length) continue; { const d = el.closest('details:not([open])'); if (d && !el.closest('summary')) continue; } const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none') continue;
      if (el.closest('select')) continue;
      const r = document.createRange(); r.selectNodeContents(n); for (const q0 of r.getClientRects()) if (q0.width > .5 && q0.height > .5) { const sh = q0.height * .12; runs.push({q: {left: q0.left, right: q0.right, top: q0.top + sh, bottom: q0.bottom - sh}, t: n.textContent.trim().slice(0, 28)}); } }
    const what = c.id || c.className.toString().slice(0, 18) || c.tagName;
    for (const x of runs) if (x.q.left < cr.left - .5 || x.q.right > cr.right + .5) out.push(['outside-x', what, x.t]);
    if (c.matches('.tile,section') ) for (const x of runs) if (x.q.top < cr.top - .5 || x.q.bottom > cr.bottom + .5) out.push(['outside-y', what, x.t]);
    for (let i = 0; i < runs.length; i++) for (let j = i + 1; j < runs.length; j++) { const a = runs[i].q, b = runs[j].q; if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 3) out.push(['overlap', what, runs[i].t + ' | ' + runs[j].t]); }
    if (c.matches('.tile') && c.scrollHeight > c.clientHeight + 1) out.push(['tile-content-taller', what, c.scrollHeight + '>' + c.clientHeight]); }
  if (P.scrollWidth > P.clientWidth + 1) out.push(['pane-overflow-x', id, P.scrollWidth + '>' + P.clientWidth]);
  const small = [...P.querySelectorAll('button, [role=button], select, input:not([type=checkbox]):not([type=hidden])')].filter(b => { if (!b.getClientRects().length || b.closest('.leaflet-container')) return false; const r = b.getBoundingClientRect(); return r.height < 40 || r.width < 40; }).map(b => (b.id || b.textContent.trim().slice(0, 16)));
  for (const s of small) out.push(['small-control', id, s]);
  return {out, acc: getComputedStyle(P).getPropertyValue('--acc').trim(), pad: getComputedStyle(P).backgroundImage.slice(0, 20)}; }"""
PANES = [("style", "p_style"), ("fuel", "p_fuel"), ("roads", "p_roads"), ("car", "p_car"), ("log", "p_log")]
lum = lambda c: None
bad_total = 0; accs = {}
for (vw, vh) in [(360, 690), (412, 915), (915, 412), (1280, 800)]:
    for zoom in (1, 2):
        for theme in ("night", "day"):
            vp = (round(vw / zoom), round(vh / zoom)); tag = f"{vw}x{vh} zoom{zoom * 100} {theme}"
            with app(home=True, viewport=vp, theme=theme, device_scale_factor=zoom, sim={"granted": False}, gps={"permission": "granted", "speed": 0}) as page:
                page.wait_for_function("typeof HomeUI_ !== 'undefined'")
                page.add_style_tag(content="*{animation:none!important;transition:none!important}#hLive,#backBtn,#navToast{visibility:hidden!important}")
                page.evaluate("""() => { const mk = (i, km, l, ph) => ({date: new Date(Date.UTC(2026, 10, 30 - i, 7, 45)).toISOString(), miles: km / 1.609344, km, litres: l == null ? 0 : km * l / 100, mpg: l == null ? null : 282.48 / l, lPer100: l, jid: 'jV' + i, jKm: km, stops: [], rr: null, end: null, jr: {distKm: km, durS: km * 80, obdS: ph ? 0 : km * 78, gpsS: km * 79, phoneOnly: ph, v: 1}});
                  localStorage.setItem('kobd_trips', JSON.stringify([mk(9, 23.9, 5.9), mk(8, 24.6, 5.6), mk(6, 11.3, null, true), mk(4, 24.2, 5.7)])); tripsCache = JSON.parse(localStorage.getItem('kobd_trips'));
                  localStorage.setItem('kobd_fuelLogMig', '1'); localStorage.setItem('kobd_fuelLog', JSON.stringify([{id: 'l1', t: '2026-11-22T10:10:00.000Z', litres: 46.2, price: 1.459, full: true, tKnown: true}])); }""")
                page.evaluate("openPane('drive')"); page.click("#btnDemo"); page.wait_for_timeout(2500); page.click("#btnStop"); page.wait_for_timeout(500)
                for p, pid in PANES:
                    page.evaluate(f"openPane('{p}')"); page.wait_for_timeout(700 if p == "roads" else 250)
                    r = page.evaluate(JS, pid); accs.setdefault(tag, set()).add(r["acc"])
                    check(not r["out"], f"{tag} {p}: no clipped, overlapping or overflowing text; controls >= 40 px{'' if not r['out'] else ' -> ' + json.dumps(r['out'][:5])}")
                    if (vw, vh, zoom, theme) in [(412, 915, 1, "night"), (1280, 800, 1, "day"), (915, 412, 1, "night"), (412, 915, 2, "day")]: page.screenshot(path=str(OUT / f"panes-{p}-{vw}x{vh}-z{zoom}-{theme}.png"))
                page.evaluate("openPane('home')"); home_acc = page.evaluate("getComputedStyle(document.getElementById('p_home')).getPropertyValue('--acc').trim()")
                check(len(accs[tag]) == 1 and list(accs[tag])[0] == home_acc, f"{tag}: Journeys, Fuel, Roads, Car and System activity share Home's accent token ({home_acc})")
                c = page.evaluate("""() => { const lum = c => { const m = c.match(/[\\d.]+/g).map(Number).slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }); return .2126 * m[0] + .7152 * m[1] + .0722 * m[2]; };
                  const out = []; for (const id of ['p_style', 'p_fuel', 'p_car']) { document.getElementById('p_' + id.slice(2)) ; openPane(id.slice(2)); const sec = document.querySelector('#' + id + ' section'), n = sec.querySelector('.note'); if (!n) continue; const a = lum(getComputedStyle(sec).backgroundColor), b = lum(getComputedStyle(n).color); out.push(Math.round((Math.max(a, b) + .05) / (Math.min(a, b) + .05) * 10) / 10); } return out; }""")
                check(all(x >= 4.5 for x in c), f"{tag}: note text contrast on cards {c} >= 4.5")
                check(not page.errors, f"{tag}: no JS errors: " + "; ".join(page.errors[:2]))
print("done")
