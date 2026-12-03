"""V1 local-only council evidence workflow (authority lookup, evidence pack, register, duplicate warning, privacy, PDF, driving lock). Synthetic coordinates, no external submissions. Adapted from the V2 reference test."""
import json, base64, time
from common import app, check, OUT
from datetime import datetime, timezone
start=int(datetime(2026,1,1,tzinfo=timezone.utc).timestamp()*1000)
with app(viewport=(412,915),mock=False) as p:
    p.on("dialog",lambda dialog:dialog.accept())
    p.evaluate("""async start=>{
      for(let d=0;d<4;d++){
        const rows=Array.from({length:140},(_,i)=>({t:start+d*86400000+i*1000,lat:51.50+i*.00011,lon:-2.70,
          acc:4,speed:42,n:50,vRms:d<2?.3:.8,vPp:i===70?7:1,jerkMax:i===70?90:5,gx:0,gy:0,gz:9.8,rollRms:1,pitchRms:1,touched:false,roadName:'Synthetic Way'}));
        await RR.put(100+d,rows[0].t,rows);
      }
    }""",start)
    p.click('nav button[data-p=roads]')
    p.wait_for_function("document.querySelector('#roads-hits')?.options.length>1")
    p.evaluate("document.querySelector('#roads-more').open=true"); p.select_option('#roads-hits', index=1)
    p.locator('#roads-map').scroll_into_view_if_needed()
    p.wait_for_function("(()=>{const m=document.querySelector('#roads-map');if(!m)return false;const r=m.getBoundingClientRect();return r.width>50&&r.height>50&&m.querySelectorAll('.leaflet-interactive,.leaflet-marker-icon,path').length>0})()")
    p.wait_for_timeout(400)
    started=time.monotonic()
    p.locator('#roads-map').click()

    p.get_by_role('button',name='Report this defect').click()
    p.wait_for_selector('#report-sheet')
    check('Bristol City Council' in p.inner_text('#report-sheet'),'offline polygon lookup suggests Bristol')
    report=p.evaluate("RoadStore.all('reports').then(a=>a[0])"); payload=report['payload']
    check(payload['type']=='Individual highway defect report' and len(payload['measurements'])==1,'individual evidence pack contains only the selected observation')
    check(p.evaluate("async r=>await RoadEvidence.hashText(JSON.stringify(r.payload))===r.digest",report),'SHA-256 verifies saved payload')
    check(payload['accuracy']>=4 and payload['features'][0]['history'] and payload['independentJourneys']==4,'uncertainty and independent survey history retained')
    check(p.evaluate("async()=> (await HighwayAuthority.lookup(51.6094,-2.5247,5)).name")== 'South Gloucestershire Council','South Gloucestershire official route recognised')
    check(p.evaluate("async()=> (await HighwayAuthority.lookup(0,0,5)).url")== 'https://www.gov.uk/report-pothole','unknown jurisdiction goes to authority finder')
    p.locator('#report-ack').check()                                   # v6.7.4: handing over needs the disclosure preview to be acknowledged
    p.evaluate("window.open=url=>window.openedHighway=url")
    p.get_by_role('button',name='Parked · confirm, copy & open service').click()
    print(f'Synthetic desktop flow, including intervening assertions, {time.monotonic()-started:.2f} seconds')
    check('fixmystreet.bristol.gov.uk/report/new?latitude=' in p.evaluate('openedHighway'),'confirmed hand-off uses a coordinate link')
    p.locator('#highway-report summary',has_text='Highway authority reporting register').click()
    p.get_by_label('Date actually reported').fill('2026-01-10')
    p.get_by_label('Council reference',exact=True).fill('SYNTHETIC-1')
    p.get_by_role('button',name='Save register update').click()
    p.wait_for_function("document.querySelector('#report-status').textContent.includes('saved')")
    original=p.evaluate("RoadStore.all('reports').then(a=>a[0].digest)")
    check(original==report['digest'],'authority updates preserve original report digest and generation date')
    p.get_by_role('button',name='Close',exact=True).click()
    p.get_by_role('button',name='Report this defect').click();p.wait_for_selector('#report-sheet')
    check('Already reported nearby' in p.inner_text('#highway-report'),'duplicate submission warning includes saved case')
    p.emulate_media(media='print')
    check(p.locator('#report-sheet').is_visible() and not p.locator('nav').is_visible(),'print view contains the reviewed sheet without dashboard')
    pdf=p.pdf(path=str(OUT/'synthetic-evidence.pdf'),prefer_css_page_size=True)
    check(pdf.startswith(b'%PDF') and len(pdf)>10000,'A4 evidence renders as a PDF')
    p.emulate_media(media='screen')
    r=p.evaluate("RoadStore.all('reports').then(a=>a[0])")
    safe=p.evaluate("r=>RoadEvidence.safe(r)",r)
    check(p.evaluate("s=>JSON.parse(RoadEvidence.exportText(s,'GeoJSON')).features[0].geometry.coordinates[0][0]<0",safe),'GeoJSON uses longitude first')
    check(p.evaluate("s=>{const c=RoadEvidence.exportText(s,'CSV'),t=RoadEvidence.exportText(s,'TXT');return c.includes('condition') && !c.includes('vRms') && !c.includes('speed') && t.includes(s.ref)}",safe),'scoped CSV and portal text generated from the closed report only')
    check(safe['integrity']['sha256']==p.evaluate("s=>RoadEvidence.hashText(ReportSafe.canonical(s))",safe),'the integrity digest covers exactly the closed report')
    # ---- v6.7.4: disclosure preview, review gate, and every downloaded format scanned for prohibited content ----
    p.get_by_role('button',name='Close',exact=True).click()
    p.get_by_role('button',name='Report this defect').click();p.wait_for_selector('#report-sheet')
    check(p.locator('#report-disclosure').is_visible() and 'What will be shared' in p.inner_text('#report-disclosure'),'a disclosure preview is shown')
    gated=['Copy description','Copy GPS','Copy supporting details','Print / Save A4 PDF','CSV','GeoJSON','JSON','TXT','Parked · confirm, copy & open service']
    check(all(p.get_by_role('button',name=g,exact=True).is_disabled() for g in gated),'sharing is off until the preview is acknowledged')
    p.locator('#report-ack').check()
    check(not any(p.get_by_role('button',name=g,exact=True).is_disabled() for g in gated),'sharing is on after the preview is acknowledged')
    preview=p.inner_text('#report-disclosure')
    exports={}
    for f in ['CSV','GeoJSON','JSON','TXT']:
        with p.expect_download() as d: p.get_by_role('button',name=f,exact=True).click()
        dl=d.value; exports[f]=open(dl.path(),encoding='utf-8').read(); exports[f+'.name']=dl.suggested_filename
    sf=json.loads(exports['JSON'])
    check(sf['schema']=='KI-EXTERNAL-REPORT' and sf['ref'] in p.inner_text('#report-sheet') and sf['ref'] in preview and sf['integrity']['sha256']==p.evaluate("s=>RoadEvidence.hashText(ReportSafe.canonical(s))",sf),'JSON export is the closed report, shown in the sheet and the preview, with a verifiable digest')
    leaves=[]
    def walk(v,k=''):
        if isinstance(v,dict): [walk(x,kk) for kk,x in v.items()]
        elif isinstance(v,list): [walk(x,k) for x in v]
        elif v is not None and k not in ('data','sha256','text') and str(v)!='': leaves.append(str(v))
    walk(sf)
    check(all(l in preview for l in leaves if len(l)<200),'every value in the JSON export appears in the disclosure preview: '+str([l for l in leaves if len(l)<200 and l not in preview][:3]))
    import re as _re
    blob='\n'.join(exports[k] for k in ['CSV','GeoJSON','JSON','TXT'])
    check(not _re.search(r'1\d{12}',blob) and not _re.search(r'\d{1,2}:\d{2}',blob),'no epoch timestamp or clock time in any exported format')
    check(not _re.search(r'vRms|vPp|jerk|(?<!vehicle )\bspeed\b(?!-adjusted)|km/h|mph|waveform|measurementsSha256|sourceDigests|defectId|appVersion|\"history\"|privatePlaces|independentJourneys',blob),'no raw measurement, speed, digest or private field name in any exported format')
    check(all(exports[f+'.name']==sf['ref']+'.'+f.lower() for f in ['CSV','GeoJSON','JSON','TXT']),'file names are exactly the random reference plus the extension')
    check(p.evaluate("RoadStore.all('reports').then(a=>a[0].payload.measurements.length===1 && a[0].payload.measurements[0].speed!=null)"),'the private saved snapshot still holds the complete record')
    check(p.get_by_role('button',name='Save original attachment 1').count()==0,'original attachments cannot be exported from a report')
    p.get_by_role('button',name='Close',exact=True).click()
    p.get_by_role('button',name='Report this defect').click();p.wait_for_selector('#report-sheet')
    for typ,scope in [('Complete road condition assessment','Named road'),('Monthly regional highway condition report','Map area'),('Vehicle damage incident evidence pack','Selected defect')]:
        p.get_by_text('Report scope, privacy and attachments',exact=True).click()
        p.get_by_label('Report type',exact=True).select_option(typ)
        p.get_by_label('Selection',exact=True).select_option(scope)
        p.get_by_label('Regional reporting month').fill('2026-01')
        p.get_by_label('Round shared coordinates').check()
        p.get_by_label('Include road names').uncheck()
        if typ.startswith('Vehicle'):
            # A browser-produced JPEG is a deterministic, metadata-free synthetic attachment.
            photo=base64.b64decode(p.evaluate("document.createElement('canvas').toDataURL('image/jpeg').split(',')[1]"))
            p.get_by_label('Optional photos or dashcam clip').set_input_files({'name':'synthetic.jpg','mimeType':'image/jpeg','buffer':photo})
            p.get_by_label('Optional reviewed incident account').fill('Synthetic incident, vehicle stationary at review.')
        p.get_by_role('button',name='Regenerate reviewed scope').click()
        p.wait_for_function("type=>document.querySelector('#report-sheet h1')?.textContent===type",arg=typ)
        pack=p.evaluate("async type=>(await RoadStore.all('reports')).filter(r=>r.payload.type===type).at(-1).payload",typ)
        check(all(f['name']=='Road name withheld' for f in pack['features']) and all(round(v,3)==v for m in pack['measurements'] for v in m['location']),typ+' respects privacy controls')
        check(all(g['sha256'] for g in pack['sourceDigests']),typ+' references original measurements by digest')
        if typ.startswith('Vehicle'):
            check(pack['attachments'][0]['preview'].startswith('data:image/jpeg') and p.evaluate("RoadStore.backup().then(b=>b.stores.media.length===1)"),'original attachment backed up with printable photo derivative')
    p.get_by_role('button',name='Close',exact=True).click()
    p.click('#btnDemo');p.wait_for_timeout(450)
    p.wait_for_function("document.querySelector('#roads-register')?.disabled===true",timeout=8000)
    check(p.locator('#roads-register').is_disabled() and p.locator('.report-start').is_disabled(),'reporting interactions lock while vehicle session is live')
    check(not p.errors,'reporting has no runtime errors '+str(p.errors))
