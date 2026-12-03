"""v6.8.0 release clearance: the floating thumb-zone controls (Live drive on Home, Back on the other screens) never permanently cover an actionable control.
At the TRUE maximum scroll of every pane (the document itself does not scroll; each pane does), no focusable control may overlap a visible floating control.
Sizes: phone portrait/landscape, small phone, tablet; both hands; every destination; collapsible sections opened. SYNTHETIC."""
import sys; sys.path.insert(0,'.')
from common import app, check
PROBE = """()=>{
 const fl=[...document.querySelectorAll('#backBtn,#p_home #hLive')].filter(e=>{const r=e.getBoundingClientRect(),c=getComputedStyle(e);return r.width>0&&r.height>0&&c.display!=='none'&&c.visibility!=='hidden'});
 const bad=[]; const sel='button,a[href],input,select,textarea,summary,[role=button],[tabindex="0"]';
 for(const e of document.querySelectorAll(sel)){
  if(fl.includes(e))continue; const r=e.getBoundingClientRect(); if(r.width<2||r.height<2)continue;
  const cs=getComputedStyle(e); if(cs.visibility==='hidden'||cs.display==='none'||e.closest('[hidden],nav,header,#splash'))continue;
  if(e.closest('details:not([open])')&&e.tagName!=='SUMMARY')continue; if(r.bottom<0||r.top>innerHeight)continue;
  for(const f of fl){const q=f.getBoundingClientRect();const ox=Math.min(r.right,q.right)-Math.max(r.left,q.left),oy=Math.min(r.bottom,q.bottom)-Math.max(r.top,q.top);
   if(ox>2&&oy>2)bad.push((e.id||(e.textContent||'').trim().slice(0,24)||e.tagName)+' under '+f.id);}}
 return {floating:fl.map(f=>f.id),bad};}"""
MAX = "()=>{document.querySelectorAll('*').forEach(e=>{if(e.scrollHeight>e.clientHeight+4&&/(auto|scroll)/.test(getComputedStyle(e).overflowY))e.scrollTop=1e7});window.scrollTo(0,1e7)}"
seen = {"hLive": 0, "backBtn": 0}
for vp in ((412,915),(360,640),(915,412),(820,1180)):
    with app(home=True, viewport=vp, sim={"granted": False}) as page:
        page.wait_for_function("typeof Nav !== 'undefined'")
        for hand in ("R","L"):
            page.evaluate("openPane('car')"); page.click("#hd"+hand)
            for pane in ("home","log","fuel","style","roads","car"):
                page.evaluate(f"openPane('{pane}')"); page.wait_for_timeout(250)
                page.evaluate("document.querySelectorAll('#p_log details,#p_car details').forEach(d=>d.open=true)")
                page.evaluate(MAX); page.wait_for_timeout(250)
                r = page.evaluate(PROBE)
                for f in r["floating"]: seen[f] += 1
                check(not r["bad"], f"{vp[0]}x{vp[1]} {'left' if hand=='L' else 'right'} hand, {pane}: nothing under the floating control at max scroll {r['bad'][:2]}")
        check(not page.errors, f"{vp[0]}x{vp[1]}: no runtime errors "+str(page.errors))
check(seen["hLive"] > 0, "the probe really saw the Live drive button (it is not vacuous)")
check(seen["backBtn"] > 0, "the probe really saw the Back button (it is not vacuous)")
