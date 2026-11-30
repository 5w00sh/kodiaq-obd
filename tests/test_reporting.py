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
    check(p.evaluate("r=>JSON.parse(RoadEvidence.exportText(r,'GeoJSON')).features[0].geometry.coordinates[0][0]<0",r),'GeoJSON uses longitude first')
    check(p.evaluate("r=>RoadEvidence.exportText(r,'CSV').includes('vRms') && RoadEvidence.exportText(r,'TXT').includes(r.payload.defectId)",r),'scoped CSV and portal text generated')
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
    check(p.locator('#roads-register').is_disabled() and p.locator('.report-start').is_disabled(),'reporting interactions lock while vehicle session is live')
    check(not p.errors,'reporting has no runtime errors '+str(p.errors))
