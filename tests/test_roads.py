"""V1 Roads dashboard: non-destructive v1->v3 upgrade, CSV import (dedupe, conflict rollback), filters, history, backup, eviction archive, waveform window, road-name enrichment. Synthetic data only. Adapted from the V2 reference test."""
from common import app, check, OUT
from pathlib import Path

header="trip,t,lat,lon,acc,speed,rpm,n,vRms,vPp,jerkMax,rollRms,pitchRms,yawRms,gx,gy,gz,touched,roadName"
def fixture(days=4):
    rows=[]
    for d in range(days):
        for i in range(45):
            rows.append(f'{100+d},{1767225600000+d*86400000+i*1000},{54.005+i*.00011:.6f},-2.006,4,44,1500,50,{.3 if d<2 else .9},{8 if i==20 else 1},{100 if i==20 else 5},2,2,1,0,0,9.8,false,Synthetic Road')
    return '\r\n'.join([header,*rows])

def upload(page,text):
    page.set_input_files('#roads-csv',{'name':'fixture.csv','mimeType':'text/csv','buffer':text.encode()})

with app(mock=False) as page:
    page.evaluate("""async () => {
      const r=indexedDB.open('kobd_road',1);
      r.onupgradeneeded=()=>{const db=r.result;db.createObjectStore('chunks',{keyPath:['tripId','i']});db.createObjectStore('trips',{keyPath:'id'});db.createObjectStore('noise',{keyPath:'id'});};
      await new Promise(ok=>{r.onsuccess=()=>{const tx=r.result.transaction('noise','readwrite');tx.objectStore('noise').put({id:1,data:[12,3]});tx.oncomplete=()=>{r.result.close();ok();};};});
    }""")
    page.click('nav button[data-p=roads]')
    page.wait_for_function("document.querySelector('#roads-count')?.textContent==='0'")
    check(page.evaluate("RoadStore.all('noise').then(n=>n[0].data[0]===12)"),"schema upgrade preserves original noise")
    upload(page,fixture())
    page.wait_for_function("document.querySelector('#roads-status').textContent.includes('180 new')")
    check(page.inner_text('#roads-count')=='4' and page.inner_text('#roads-distance')!='0.0 km','four imported journeys and measured distance')
    check(page.evaluate("RoadStore.all('profiles').then(a=>a.length===4 && a.every(p=>p.segments.every(s=>!!s.segmentId)))"),'canonical segment references persisted')
    check(page.evaluate("RoadStore.all('sources').then(a=>a[0].csv.includes('Synthetic Road'))"),'original imported measurements retained')
    upload(page,fixture())
    page.wait_for_function("document.querySelector('#roads-status').textContent.includes('Already archived')")
    check(page.evaluate("RoadStore.readRows(100).then(a=>a.length===45)"),'duplicate import adds zero rows')
    upload(page,fixture().replace('44,1500','47,1500',1))
    page.wait_for_function("document.querySelector('#roads-status').textContent.includes('Conflicting')")
    check(page.evaluate("RoadStore.readRows(100).then(a=>a[0].speed===44)"),'conflicting import rolls back')
    page.select_option('#roads-mode','Change')
    page.wait_for_function("document.querySelector('#roads-legend').textContent.includes('fallen on repeat visits')")
    page.evaluate("document.querySelector('#roads-more').open=true")      # section pickers live under More
    page.select_option('#roads-inspect',index=page.evaluate("[...document.querySelectorAll('#roads-inspect option')].findIndex((o,i)=>i>0&&!/Unscored/.test(o.textContent))"))      # first SCORED section (a short unscored sliver can open the route)
    check('deteriorating' in page.inner_text('#roads-detail') and '4 journeys' in page.inner_text('#roads-detail'),'short answer for the tapped section: condition, journeys and trend (details on demand)')
    page.screenshot(path=str(OUT/'phase2-roads.png'))
    page.evaluate("document.querySelector('#roads-journey').closest('details').open=true")
    page.select_option('#roads-journey','road:100')
    page.wait_for_function("document.querySelector('#roads-count').textContent==='1'")
    page.select_option('#roads-inspect',index=page.evaluate("[...document.querySelectorAll('#roads-inspect option')].findIndex((o,i)=>i>0&&!/Unscored/.test(o.textContent))"))      # first SCORED section (a short unscored sliver can open the route)
    check('not enough repeat visits' in page.inner_text('#roads-detail') and 'deteriorating' not in page.inner_text('#roads-detail'),'filtered single journey cannot show historical change')
    page.evaluate('window.bakPromise=RoadStore.backup()')
    page.evaluate('RoadStore.deleteJourney([100],[])')
    check(page.evaluate("RoadStore.readRows(100).then(a=>a.length===0)"),'explicit journey deletion')
    page.evaluate("bakPromise.then(b=>RoadStore.restore(JSON.parse(JSON.stringify(b))))")
    check(page.evaluate("RoadStore.readRows(100).then(a=>a.length===45)"),'full JSON backup restores original measurements')
    page.reload();page.wait_for_function("document.querySelector('#roads-count')?.textContent==='4'")
    check(not any('tile.openstreetmap' in e['url'] for e in page.net['log']),'all-journeys view makes no external tile requests by default')
    check(not page.errors,'Roads integration has no runtime errors: '+str(page.errors))

with app(mock=False) as page:
    page.evaluate("""async()=>{
      const rows=[{t:1000000,n:50,vRms:.4,lat:51,lon:-2}];
      RR.CAP=1;await RR.put(100,1000000,rows);
    }""")
    check(page.evaluate("RoadStore.readRows(100).then(r=>r[0].vRms===.4)"),'recorder recent-list eviction permanently archives original rows')
    check(page.evaluate("RoadStore.catalogue().then(c=>c.recordings.some(r=>r.id===100))"),'archived recordings stay in the all-journeys catalogue')
    page.evaluate("window.savedBackup=RoadStore.backup()")
    check(page.evaluate("""async()=>{const b=await savedBackup;b.stores.archivedChunks[0].rows[0].vRms=99;
      try{await RoadStore.restore(b);return false;}catch(e){return /checksum/.test(e.message) && (await RoadStore.readRows(100))[0].vRms===.4;}}"""),'corrupted backup fails before modifying existing data')
    check(page.evaluate("""()=>{RoadWaves.reset();for(let i=0;i<100;i++)RoadWaves.sample(1000000+i*20,{x:0,y:0,z:i===40?18:9.8},i===40?8:0);
        const w=RoadWaves.take();return w.length===1 && w[0].samples[0][0]<w[0].t && w[0].samples.at(-1)[0]>w[0].t && w[0].samples.some(s=>s[3]===18);}"""),'a real input impulse preserves its pre- and post-event device samples')

OSM = {"elements": [{"type": "way", "tags": {"highway": "residential", "name": "Synthetic Lane"}, "geometry": [{"lat": 54.005, "lon": -2.006}, {"lat": 54.0164, "lon": -2.006}]}]}
with app(mock=False, net={"overpass": OSM}) as page:
    page.click('nav button[data-p=roads]')
    page.evaluate("store.set('nameLookup', true)")                     # consent already given (the one-time prompt is tested separately)
    upload(page,fixture(1).replace('Synthetic Road','').replace(',0.3,',',invalid,',1))
    page.wait_for_function("document.querySelector('#roads-status').textContent.includes('45 new')")
    check(page.evaluate("RoadStore.readRows(100).then(r=>r[0].vRms===null)") and page.evaluate("RoadStore.all('sources').then(a=>a[0].csv.includes('invalid'))"),'unusable numeric value retained verbatim and excluded from scoring')
    page.wait_for_function("RoadStore.all('segments').then(d=>window.__named=d.filter(x=>x.name==='Synthetic Lane').length)&&window.__named>0",timeout=30000)
    seg = page.evaluate("RoadStore.all('segments').then(d=>d.find(x=>x.name))")
    check(seg['name']=='Synthetic Lane' and seg['nameSource']=='OpenStreetMap' and seg['nameConfidence'] in ('High','Moderate'),'street names are identified automatically, with their source recorded: '+str({k:seg[k] for k in ('name','nameSource','nameConfidence')}))
    req=[e for e in page.net['log'] if 'overpass-api.de' in e['url']]
    check(len(req)==1 and '54.00,-2.01,54.02,-1.98' in req[0]['body'].replace('%2C',',').replace('%28','(') and '54.0065' not in req[0]['body'] and '-2.006' not in req[0]['body'],'ONE request, containing only the rounded tile bounds (no route or exact position)')
    check(len(page.evaluate("store.get('nameTilesDone',[])"))==1,'the tile is remembered as done: it will not be asked again')
    page.wait_for_function("document.querySelector('#roads-hier').innerText.includes('Synthetic Lane')",timeout=30000)
    check('Synthetic Lane' in page.inner_text('#roads-hier'),'the roads list now shows the street name instead of "Unnamed road"')
    check(page.evaluate("RoadStore.readRows(100).then(r=>!r[0].roadName)"),'name enrichment preserves original measurements')
    check(not page.errors,'automatic naming has no runtime errors: '+str(page.errors))

# the single off-switch under More: turning it off stops lookups; nothing is asked without consent
with app(mock=False, net={"overpass": OSM}) as page:
    page.on("dialog", lambda d: d.dismiss())                           # the one-time prompt is declined
    page.click('nav button[data-p=roads]'); upload(page,fixture(1).replace('Synthetic Road',''))
    page.wait_for_function("document.querySelector('#roads-status').textContent.includes('45 new')"); page.wait_for_timeout(1500)
    check(page.evaluate("store.get('nameLookup', null)") is False and not [e for e in page.net['log'] if 'overpass-api.de' in e['url']],'declining the one-time prompt means NO street-name request is ever made')
    page.evaluate("document.querySelector('#roads-more').open=true")
    check('Turn on' in page.inner_text('#roads-names-toggle'),'the toggle under More offers to turn it on: '+page.inner_text('#roads-names-toggle'))
    page.click('#roads-names-toggle'); page.wait_for_function("RoadStore.all('segments').then(d=>window.__n=d.filter(x=>x.name).length)&&window.__n>0",timeout=30000)
    check('Turn off' in page.inner_text('#roads-names-toggle') and len([e for e in page.net['log'] if 'overpass-api.de' in e['url']])==1,'turning it on starts the lookup (one request) and the toggle now offers to turn it off')
    page.click('#roads-names-toggle'); check(page.evaluate("store.get('nameLookup', null)") is False,'turning it off is remembered')
    check(not page.errors,'no runtime errors: '+str(page.errors))
