"""Test 29 (v6.6.0): the speed UNIT (mph or km/h) stays clearly visible at every supported size and orientation, including three-digit speeds, in both unit modes, both themes,
normal and BIG mode, with and without a speed-limit roundel. Digits keep their ink-height floor (72 px phones / 96 px tablets): the layout adapts around them, nothing shrinks or hides.
Checks per state: unit element displayed, >= 13 px font, fully inside the speed tile, not overlapped by the digits' ink or the roundel; digits fully inside the tile; roundel clear of digits' ink."""
from common import app, check
SIZES = [(360, 760), (760, 360), (412, 915), (915, 412), (800, 1280), (1280, 800), (800, 1100), (1280, 700), (412, 840), (360, 690), (760, 320)]
JS = """([want, floor]) => { const bad = [], t = document.getElementById('t_speed'), v = t.querySelector('.val'), u = v.querySelector('.unit'), tr = t.getBoundingClientRect(), lim = document.getElementById('limit');
  const box = e => e.getBoundingClientRect(), inside = (b, o = 0.5) => b.left >= tr.left - o && b.right <= tr.right + o && b.top >= tr.top - o && b.bottom <= tr.bottom + o, hit = (a, b) => a.right > b.left + 1 && a.left < b.right - 1 && a.bottom > b.top + 1 && a.top < b.bottom - 1;
  const numNode = v.firstChild, r = document.createRange(); r.selectNode(numNode); const nb = r.getBoundingClientRect(), cs = getComputedStyle(v), c = document.createElement('canvas').getContext('2d'); c.font = cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
  const m = c.measureText(numNode.textContent.trim()), ink = {left: nb.left, right: nb.right, top: nb.top + m.fontBoundingBoxAscent - m.actualBoundingBoxAscent, bottom: nb.top + m.fontBoundingBoxAscent + m.actualBoundingBoxDescent}, inkH = ink.bottom - ink.top;
  if (!u) return ['no unit element']; const ub = box(u), ucs = getComputedStyle(u);
  if (ucs.display === 'none' || ucs.visibility === 'hidden' || !ub.width || !ub.height) bad.push('unit is not displayed');
  if (u.textContent.trim() !== want) bad.push('unit text "' + u.textContent.trim() + '" != "' + want + '"');
  if (parseFloat(ucs.fontSize) < 13) bad.push('unit font ' + ucs.fontSize + ' < 13px');
  if (!inside(ub)) bad.push('unit not fully inside the speed tile');
  if (!inside(ink)) bad.push('digits ink outside the speed tile');
  if (hit(ink, ub)) bad.push('digits overlap the unit');
  if (inkH < floor) bad.push('digit ink height ' + inkH.toFixed(0) + ' < ' + floor);
  if (lim.classList.contains('show')) { const lb = box(lim.querySelector('.rnd')); if (hit(ink, lb)) bad.push('roundel overlaps the digits'); if (hit(ub, lb)) bad.push('roundel overlaps the unit'); if (!inside(lb)) bad.push('roundel outside the tile'); }
  return bad; }"""
total = 0
for units, want in (("imperial", "mph"), ("metric", "km/h")):
    for theme in ("day", "night"):
        for (w, h) in SIZES:
            floor = 96 if (w >= 800 and h >= 700) else 72
            with app(viewport=(w, h), mock=False, theme=theme) as page:
                page.evaluate(f"Units.setMode('{units}')"); page.click('nav button[data-p="drive"]'); page.wait_for_timeout(150)
                for big in (False, True):
                    page.evaluate(f"setBig({str(big).lower()})")
                    for kmh in (7, 45, 113, 160):
                        for lim in (None, 70):
                            page.evaluate(f"limitUi({lim if lim else 'null'})"); page.evaluate(f"show('speed', {kmh})"); page.wait_for_timeout(40)
                            bad = page.evaluate(JS, [want, floor]); total += 1
                            check(not bad, f"{units} {theme} {w}x{h} {'BIG ' if big else ''}{kmh} km/h{' + limit roundel' if lim else ''}: unit {want} visible, digits intact" + ("" if not bad else ": " + "; ".join(bad)))
                check(not page.errors, f"{units} {theme} {w}x{h}: no JS errors " + str(page.errors))
print(f"{total} speed-unit states checked")
