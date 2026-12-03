"""v6.8.0: the selected option of the segmented controls (detail level, hand side) is visibly distinct, with readable contrast in both themes. SYNTHETIC."""
import sys; sys.path.insert(0,'.')
from common import app, check
with app(home=True, viewport=(412,915), sim={"granted": False}) as page:
    page.wait_for_function("typeof Nav !== 'undefined'")
    bg=lambda sel: page.evaluate(f"getComputedStyle(document.querySelector('{sel}')).backgroundColor")
    check(bg("button[data-lvl=motorist]") != bg("button[data-lvl=insight]"), "the selected detail level is visibly different from the others")
    page.click("button[data-lvl=engineer]"); check(bg("button[data-lvl=engineer]") != bg("button[data-lvl=motorist]"), "selection moves with the choice")
    page.evaluate("openPane('car')"); check(bg("#hdR") != bg("#hdL"), "the selected hand is visibly different")
    page.click("#hdL"); check(bg("#hdL") != bg("#hdR"), "the hand choice moves the highlight")
    def lum(c):
        v=[int(x)/255 for x in c[c.index('(')+1:c.index(')')].split(',')[:3]]; v=[x/12.92 if x<=.03928 else ((x+.055)/1.055)**2.4 for x in v]; return .2126*v[0]+.7152*v[1]+.0722*v[2]
    for th in ("night","day"):
        page.evaluate(f"document.documentElement.dataset.theme='{th}'")
        a=page.evaluate("getComputedStyle(document.querySelector('#hdL')).backgroundColor"); f=page.evaluate("getComputedStyle(document.querySelector('#hdL')).color")
        r=(max(lum(a),lum(f))+.05)/(min(lum(a),lum(f))+.05); check(r>=4.5, f"{th}: selected segment text contrast {r:.1f}:1")
