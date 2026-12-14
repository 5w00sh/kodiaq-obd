const RoadDashboard=(()=>{
  let root, worker, serial=0, refreshTimer, generation=0, renderId=0;
  let mapReady=false,cachedFilter=null, cachedRows=[], journeys=[], segments=[], map, tiles, layer, selected=null, active=false;
  const pending=new Map(), el=id=>document.getElementById('roads-'+id);
  const palette={good:'#29b89a',fair:'#e4b343',poor:'#df665f',unknown:'#8797a5',blue:'#4b91cd'};
  const fmt=t=>new Date(t).toLocaleDateString(undefined,{day:'numeric',month:'short',year:'numeric'});
  function job(op,...args){
    if(!worker){
      worker=new Worker('road/worker.js');
      worker.onmessage=({data})=>{const p=pending.get(data.id);if(!p)return;pending.delete(data.id);if(data.error)p.reject(Error(data.error));else p.resolve(data.result);};
      worker.onerror=e=>{for(const p of pending.values())p.reject(Error(e.message));pending.clear();worker.terminate();worker=null;};
    }
    return new Promise((resolve,reject)=>{const id=++serial;pending.set(id,{resolve,reject});worker.postMessage({id,op,args});});
  }
  const option=(value,label)=>new Option(label,value);
  const visible=()=>root?.classList.contains('sel');
  const status=text=>{if(root)el('status').textContent=text;};
  const fail=e=>status('Roads: '+e.message);
  function schedule(){if(visible()){clearTimeout(refreshTimer);refreshTimer=setTimeout(()=>refresh().catch(fail),300);}}
  window.addEventListener('roads-changed',schedule);
  // Display units changed (global preference): re-render in place, keeping the selected section and defect.
  let selectedImpact=null;
  window.addEventListener('units-changed',async()=>{
    if(!root||!visible())return;
    const keep=selected&&{key:selected.key,dir:selected.dir},impact=selectedImpact;
    try{await render();if(keep){const s=segments.find(x=>x.key===keep.key&&x.dir===keep.dir);if(s)detail(s,impact);}}catch(e){fail(e);}
  });
  function initialise(){
    root=document.getElementById('p_roads');
    root.innerHTML=`
      <div class="atlas">
        <header class="atlas-head"><div><h2>Roads</h2><p class="roads-summary"><span id="roads-count">—</span> journeys · <span id="roads-distance">—</span> surveyed · condition <b id="roads-score">—</b>/100</p></div><button id="roads-import">Import</button></header>
        <input hidden id="roads-csv" type="file" accept=".csv,text/csv" multiple>
        <section class="atlas-map"><div id="roads-map" aria-label="Interactive survey map"></div><p id="roads-mapnote" class="map-note" hidden></p><div id="roads-consent" class="map-consent" hidden><p>Show a street map behind your journeys? The map pictures come from OpenStreetMap, which can see which map areas you view and your IP address. Your journeys stay on this device.</p><div class="atlas-actions"><button id="roads-consent-yes">Show street map</button><button id="roads-consent-no">Not now</button></div></div><label class="map-view"><span class="sr">Map view</span><select id="roads-mode"></select></label></section>
        <p id="roads-legend"></p>
        <section class="atlas-panel" id="roads-detail" aria-live="polite"></section>
        <section class="atlas-panel" id="roads-hier" aria-live="polite"></section>
        <details class="atlas-panel" id="roads-more"><summary>More</summary>
          <div class="atlas-filters">
            <label>From<input type="date" id="roads-from"></label><label>Through<input type="date" id="roads-to"></label>
            <label>Journey<select id="roads-journey"></select></label><label>Condition<select id="roads-condition"></select></label>
            <label>Confidence<select id="roads-confidence"></select></label><label>Direction<select id="roads-direction"></select></label></div>
          <label>Defect sites<select id="roads-hits"></select></label><label>Jump to a section<select id="roads-inspect"></select></label>
          <div class="atlas-actions"><button id="roads-prev">Previous sections</button><button id="roads-next">More sections</button><button id="roads-fit">Fit journeys</button><label><input type="checkbox" id="roads-basemap"> Street map background</label></div>
          <div class="atlas-actions"><button id="roads-area-report">Review area report</button><button id="roads-register">Reporting history</button></div>
          <p id="roads-context"></p><p>Repeat coverage: <b id="roads-repeat">—</b> of the surveyed distance has been driven more than once.</p>
          <p id="roads-names"></p><button id="roads-names-toggle"></button>
          <p id="roads-privacy"></p><div id="roads-priv-list"></div><div class="atlas-actions"><button id="roads-priv-toggle"></button><button id="roads-priv-add">Add map centre as a private place</button></div>
          <details><summary>Local data and backups</summary><p>Backups include exact GPS locations, original recordings, vehicle history and settings. Save them somewhere private. Browser storage can be cleared by the browser or device owner.</p>
          <div class="atlas-actions"><button id="roads-backup">Save full backup</button><button id="roads-restore">Restore backup</button><button id="roads-delete">Delete selected journey</button></div>
          <input hidden type="file" id="roads-backfile" accept=".json,application/json"></details>
        </details>
        <p id="roads-status" role="status"></p>
    </div>`;
    for(const [id,items] of Object.entries({
      mode:['Condition','Change','Defects'],
      condition:['Any condition','Good','Fair','Poor','Unscored'],confidence:['Any confidence','High','Moderate','Low'],
      direction:['Both directions','Northbound','Southbound','Eastbound','Westbound']
    }))for(const v of items)el(id).add(option(v,v));
    for(const k of ['from','to','journey','condition','confidence','direction','mode'])el(k).onchange=()=>render().catch(fail);
    el('hits').onchange=()=>{if(!el('hits').value)return;const [i,j]=el('hits').value.split(':').map(Number),s=segments[i],hit=s.impacts[j];detail(s,hit);map.setView([hit.lat,hit.lon],17);el('detail').scrollIntoView({block:'nearest'});};
    el('fit').onclick=()=>fit();
    el('area-report').onclick=()=>HighwayReports.review({section:null,segments,journeys:filtered,bounds:map.getBounds()},null).catch(fail);
    el('register').onclick=()=>HighwayReports.history().catch(fail);
    setInterval(()=>{if(!visible())return;for(const b of root.querySelectorAll('#roads-area-report,#roads-register,.report-start')){b.disabled=RoadEvidence.driving();b.title=b.disabled?'Park and stop the connection to report.':'';}},300);
    el('prev').onclick=()=>listSegments(Math.max(0,offset-100));el('next').onclick=()=>listSegments(offset+100);
    el('inspect').onchange=()=>{if(el('inspect').value==='')return;const s=segments[+el('inspect').value];detail(s);map.fitBounds(s.coords,{padding:[30,30],maxZoom:17});};
    el('basemap').onchange=()=>chooseBasemap(el('basemap').checked);
    el('consent-yes').onclick=()=>chooseBasemap(true);el('consent-no').onclick=()=>chooseBasemap(false);
    window.addEventListener('online',mapNote);window.addEventListener('offline',mapNote);
    const namesBtn=()=>{el('names-toggle').textContent=store.get('nameLookup',null)===true?'Turn off automatic street names':'Turn on automatic street names';};
    el('names-toggle').onclick=()=>{const on=store.get('nameLookup',null)!==true;store.set('nameLookup',on);namesBtn();if(on)autoNames(cachedRows);else setNamesNote('Street names: automatic lookup is off.');};namesBtn();
    el('priv-toggle').onclick=()=>{RoadPrivacy.setEnabled(!RoadPrivacy.info().enabled);privacyUi();};
    el('priv-add').onclick=()=>{if(!map)return;const c=map.getCenter();RoadPrivacy.addManual(c.lat,c.lng);privacyUi();};
    el('import').onclick=()=>el('csv').click();
    el('csv').onchange=()=>action(async()=>{
      let added=0;for(const f of el('csv').files)added+=(await RoadStore.importFile(f,text=>job('csv',text))).added;
      navigator.storage?.persist?.().catch(()=>{});return added?'Imported '+added+' new measurements.':'Already archived. No duplicate measurements added.';
    },'csv');
    el('backup').onclick=()=>action(async()=>{
      if(running)throw Error('Stop the connection before making a complete backup.');
      if(!confirm('Save a full backup containing private GPS locations and vehicle history?'))return '';
      const url=URL.createObjectURL(new Blob([JSON.stringify(await RoadStore.backup())],{type:'application/json'}));
      const a=document.createElement('a');a.href=url;a.download='kodiaq-obd-'+new Date().toISOString().slice(0,10)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);return 'Backup downloaded.';
    });
    el('restore').onclick=()=>el('backfile').click();
    el('backfile').onchange=()=>action(async()=>{
      if(running || SIM)throw Error('Stop the connection and leave simulation before restoring.');
      const b=JSON.parse(await el('backfile').files[0].text());
      if(!confirm('Replace all local Kodiaq OBD history, settings and measurements with this trusted backup?'))return '';
      await RoadStore.restore(b);window.restoringRoadBackup=true;location.reload();return '';
    },'backfile');
    el('delete').onclick=()=>action(async()=>{
      const j=journeys.find(x=>x.id===el('journey').value);
      if(!j || running)throw Error('Stop recording and select one journey in Filter surveys.');
      if(!confirm('Permanently delete this journey, its measurements and associated original CSV file(s)? Other journeys retain their measurements.'))return '';
      await RoadStore.deleteJourney(j.ids,j.dates);
      const saved=store.get('trips',[]).filter(x=>!j.dates.includes(x.date));store.set('trips',saved);tripsCache=saved;renderLearned();return 'Journey deleted.';
    });
  }
  async function action(fn,input){
    if(active)return;active=true;
    try{const message=await fn();await refresh();status(message);}catch(e){fail(e);}finally{if(input)el(input).value='';active=false;}
  }
  // ---- private places (home/work): detected automatically from where journeys repeatedly start/end, hidden from everything that leaves the device ----
  function privacyUi(){
    const i=RoadPrivacy.info(),box=el('priv-list');if(!box)return;box.replaceChildren();
    el('privacy').textContent=!i.enabled?'Private places are NOT being hidden from exports and reports.':i.zones.length?i.zones.length+' private place'+(i.zones.length===1?'':'s')+' (found automatically from where your journeys often start or end) are left out of exports and reports. Your stored recordings are not changed.':'Places you start or end at on 3 or more different days are found automatically and left out of exports and reports.';
    for(const z of i.zones){const row=document.createElement('div');row.className='atlas-actions';row.append(textNode('span',(z.auto?'Private place':'Added place')+' · '+Units.fmt.shortDistance(z.radius)+' radius'));const b=textNode('button','Remove');b.onclick=()=>{RoadPrivacy.remove(z.id);privacyUi();};row.append(b);box.append(row);}
    el('priv-toggle').textContent=i.enabled?'Stop hiding private places':'Hide private places';
  }
  function endpointsOf(js){const out=[];for(const j of js){const ps=((j.recPaths&&j.recPaths.length?j.recPaths:j.paths)||[]).filter(p=>p&&p.length);   // G-B: the recording's own fine fixes (time-ordered) decide the endpoints; the saved route is only the fallback
    if(!ps||!ps.length)continue;const a=ps[0][0],z=ps[ps.length-1].at(-1),day=dateKey(j.start);if(a)out.push({lat:a[0],lon:a[1],day});if(z)out.push({lat:z[0],lon:z[1],day});}return out;}
  const eventCache=new Map();
  async function eventsFor(meta){
    const key=[meta.id,meta.revision,meta.n,meta.end].join(':');
    if(!eventCache.has(key))eventCache.set(key,RoadEvents.detect(meta.id,await RoadStore.readRows(meta.id)).events);
    return eventCache.get(key);
  }
  // Builds the journey list (outlines + recordings + profiles). rev = a generation number to honour (null = never cancelled); withEvents = also detect defect events.
  async function assemble(rev,withEvents){
    const {recordings,outlines}=await RoadStore.catalogue();
    const names=new Map((await RoadStore.all('segments')).filter(d=>d.name).map(d=>[d.id,d.name]));
    const byDate=new Map([...outlines,...store.get('trips',[])].map(t=>[t.date,t]));
    const missing=[...byDate.values()].filter(t=>!outlines.some(o=>o.date===t.date));
    if(missing.length)await RoadStore.captureOutlines(missing);
    const all=[...byDate.values()].map(t=>({id:'trip:'+t.date,start:Date.parse(t.date),end:t.end||Date.parse(t.date)+(t.miles||0)*360000,
      ids:[],dates:[t.date],rr:t.rr,paths:t.route?.length?[t.route.map(p=>p.slice(0,2))]:[],segments:[]}));
    for(const meta of recordings){
      if(rev!=null&&rev!==generation)return null;
      const p=await RoadStore.profile(meta,(id,rows,all)=>job('profile',id,rows,all));
      let j=all.find(x=>x.dates.length && (meta.id===x.rr || meta.start<=x.end+5000 && meta.end>=x.start-5000));
      if(!j){j={id:'road:'+meta.id,start:meta.start,end:meta.end,ids:[],dates:[],paths:[],segments:[]};all.push(j);}
      if(withEvents)j.events=(j.events||[]).concat(await eventsFor(meta));
      j.ids.push(meta.id);j.paths.push(...p.paths);j.recPaths=(j.recPaths||[]).concat(p.paths);j.segments.push(...p.segments.map(s=>({...s,name:names.get(s.segmentId)||s.name,sourceId:meta.id})));
    }
    return rev!=null&&rev!==generation?null:all;
  }
  // diag.3 fix-up 3 (P1 on upgrade): the private places must come from the CURRENT profile model before anything leaves the device. Export calls this first, so the first export after an
  // upgrade never uses places derived from an older model's endpoints (Roads need not have been opened).
  // fix-up 4: the ONE place that turns journeys into private places. Roads (refresh) and export (refreshZones) both call it, so they cannot disagree (the selector itself is order-independent).
  const applyZones=all=>RoadPrivacy.refreshAuto(endpointsOf(all));
  // Throws when the places cannot be computed: the export must then be refused (fail closed), never made with stale places.
  async function refreshZones(){
    const all=await assemble(null,false);if(!all)throw Error('journeys could not be read');
    return applyZones(all);
  }
  async function refresh(){
    const rev=++generation;
    const all=await assemble(rev,true);if(!all)return;
    cachedFilter=null;journeys=all.sort((a,b)=>b.start-a.start);
    applyZones(journeys);privacyUi();
    const select=el('journey'),old=select.value;
    select.replaceChildren(option('','All journeys'));
    for(const j of journeys)select.add(option(j.id,new Date(j.start).toLocaleString()));
    select.value=journeys.some(j=>j.id===old)?old:'';
    await render();
  }
  let filtered=[],shapes=[],fitted=false;
  const condition=s=>s.score==null?'Unscored':s.score>=75?'Good':s.score>=55?'Fair':'Poor';
  function direction(s){const [a,b]=s.coords, dy=b[0]-a[0],dx=(b[1]-a[1])*Math.cos(a[0]*Math.PI/180);return Math.abs(dx)>Math.abs(dy)?dx>0?'Eastbound':'Westbound':dy>0?'Northbound':'Southbound';}
  function dateKey(t){const d=new Date(t);return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');}
  function paint(s){
    const mode=el('mode').value;
    if(mode==='Condition')return ({Good:palette.good,Fair:palette.fair,Poor:palette.poor,Unscored:palette.unknown})[condition(s)];
    if(mode==='Change')return s.trend==='Deteriorating'?palette.poor:s.trend==='Improving'?palette.good:palette.unknown;
    return s.defects.some(x=>x.includes('Recurring'))?palette.poor:s.impacts.length?palette.fair:palette.unknown;
  }
  const legends={'Condition':'Green good · amber fair · red poor · grey not scored. Tap a road for details.',
    'Change':'Red: condition has fallen on repeat visits · green: it has improved · grey: no clear change yet.',
    'Defects':'Rings mark places where the road caused a jolt: red = confirmed on separate days, amber = seen once.'};
  async function render(){
    const token=++renderId;
    const from=el('from').value,to=el('to').value,id=el('journey').value;
    const js=journeys.filter(j=>(!id||j.id===id)&&(!from||dateKey(j.start)>=from)&&(!to||dateKey(j.start)<=to));
    const filter=JSON.stringify([id,from,to]);
    const rows=cachedFilter===filter?cachedRows:await job('combine',js.map(({id,start,segments})=>({id,start,segments:segments.map(({samples,...s})=>s)})));
    if(token!==renderId)return;
    cachedFilter=filter;cachedRows=rows;filtered=js;
    RoadEvents.applyToSegments(rows,RoadEvents.sites(js.flatMap(j=>j.events||[])));      // consolidated defect sites replace the per-second impact lists
    segments=rows.filter(s=>(el('condition').selectedIndex===0||condition(s)===el('condition').value)
      && (el('confidence').selectedIndex===0||s.confidence===el('confidence').value)
      && (el('direction').selectedIndex===0||direction(s)===el('direction').value));
    const dist=RoadModel.uniqueDistance(segments), scores=segments.filter(s=>s.score!=null);
    const avg=scores.reduce((sum,s)=>sum+s.score*s.metres,0)/scores.reduce((sum,s)=>sum+s.metres,0);
    el('score').textContent=Number.isFinite(avg)?Math.round(avg):'—';el('count').textContent=js.length;
    el('distance').textContent=Units.fmt.distance(dist/1000);el('repeat').textContent=dist?Math.round(100*RoadModel.uniqueDistance(segments.filter(s=>s.count>=2))/dist)+'%':'—';
    el('legend').textContent=legends[el('mode').value];
    el('context').textContent=segments.length+' directional segments · '+scores.length+' scored. GPS-only outlines give route context. Scores are experimental.';
    listSegments(0);selected=null;detail(null);rank();buildRanking(js);
    if(!id&&!from&&!to)autoNames(rows);
    draw(); if(!fitted && js.length){fit();fitted=true;}
    loaded=true;mapNote();centreOnDevice();
  }
  // ---- street map: asked once, remembered ('roadsBasemap' true/false); offline and empty states explained on the map ----
  let tileOk=0,tileErr=0,located=false,loaded=false;
  function chooseBasemap(on){
    store.set('roadsBasemap',!!on);el('basemap').checked=!!on;el('consent').hidden=true;
    if(!map)return;
    if(tiles){tiles.remove();tiles=null;}
    if(on){tileOk=0;tileErr=0;tiles=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© OpenStreetMap contributors',keepBuffer:1}).addTo(map);
      tiles.on('tileload',()=>{tileOk++;mapNote();});tiles.on('tileerror',()=>{tileErr++;mapNote();});}
    mapNote();
  }
  function mapNote(){
    const n=el('mapnote');if(!n)return;const offline=navigator.onLine===false||(tileErr>=3&&tileOk===0),on=store.get('roadsBasemap',null)===true,notes=[];
    if(loaded&&!journeys.length)notes.push('No journeys yet. Turn on Road recording and drive, or tap Import. Journeys saved by earlier versions appear here automatically.');
    if(on&&offline)notes.push('Street map unavailable offline. Your journeys are shown without it.');
    n.textContent=notes.join(' ');n.hidden=!notes.length;
  }
  function centreOnDevice(){
    if(located||journeys.length||!navigator.geolocation)return;located=true;      // once per visit, only when there is nothing of yours to show; the browser asks for permission
    const go=()=>navigator.geolocation.getCurrentPosition(p=>{if(map&&!journeys.length)map.setView([p.coords.latitude,p.coords.longitude],14);},()=>{},{timeout:8000,maximumAge:600000});
    if(navigator.permissions&&navigator.permissions.query)navigator.permissions.query({name:'geolocation'}).then(r=>{if(r.state!=='denied')go();},go);else go();
  }
  let offset=0;
  function listSegments(start){
    offset=start;const hits=el('hits');hits.replaceChildren(option('','Choose an impact'));
    segments.slice(start,start+100).forEach((s,i)=>s.impacts.forEach((h,j)=>hits.add(option((start+i)+':'+j,s.name+' · '+direction(s)+' · '+new Date(h.t).toLocaleString()+' · '+h.event))));
    const select=el('inspect');select.replaceChildren(option('','Choose a segment'));
    segments.slice(start,start+100).forEach((s,i)=>{select.add(option(start+i,s.name+' · '+direction(s)+' · '+s.coords[0].map(n=>n.toFixed(4)).join(', ')+' · '+condition(s)));});
    el('prev').disabled=start===0;el('next').disabled=start+100>=segments.length;
  }
  function textNode(tag,text){const e=document.createElement(tag);e.textContent=text;return e;}
  function rank(){
    const box=el('rankings');if(!box)return;box.replaceChildren();
    const top=(title,arr,metric)=>{
      const card=document.createElement('section');card.className='atlas-panel';card.append(textNode('h3',title));
      if(!arr.length)card.append(textNode('p','Insufficient evidence'));
      for(const s of arr.slice(0,4)){
        const b=document.createElement('button');b.className='atlas-item';b.append(textNode('span',s.name+' · '+direction(s)),textNode('b',metric(s)));
        b.onclick=()=>{detail(s);map.fitBounds(s.coords,{maxZoom:17,padding:[30,30]});el('detail').scrollIntoView({block:'nearest'});};card.append(b);
      }box.append(card);
    };
    top('Lowest condition',segments.filter(s=>s.score!=null).sort((a,b)=>a.score-b.score),s=>Math.round(s.score)+'/100');
    const rate=s=>s.delta/Math.max(1,(Date.parse(s.points.at(-1).date)-Date.parse(s.points[0].date))/86400000);
    top('Fastest deterioration',segments.filter(s=>s.trend==='Deteriorating').sort((a,b)=>rate(a)-rate(b)),s=>rate(s).toFixed(1)+'/day');
    top('Most improved',segments.filter(s=>s.trend==='Improving').sort((a,b)=>b.delta-a.delta),s=>'+'+s.delta);
    top('Recent discoveries',segments.filter(s=>s.defects.length).sort((a,b)=>b.last-a.last),s=>s.defects.at(-1));
  }
  function detail(s,impact=null){
    selected=s;selectedImpact=impact;const box=el('detail');box.replaceChildren();
    if(!s){box.append(textNode('p',journeys.length?'Tap a road on the map to see how it is doing.':'Import a road recording or record a journey with Road mapping on, and your roads will appear here.'));draw();return;}
    const where=s.name==='Unnamed segment'?'Unnamed road':s.name;
    box.append(textNode('h3',where+' · '+direction(s)),
      textNode('p',condition(s)+(s.score==null?'':' · '+Math.round(s.score)+'/100')),
      textNode('p',s.count+(s.count===1?' journey':' journeys')+' · '+(s.trend==='Insufficient evidence'?'not enough repeat visits to show a trend yet':s.trend.toLowerCase())));
    if(impact)box.append(textNode('p',impact.event.replace(' · pothole or drain cover uncertain',' (cause unknown)')+' · '+impact.status.toLowerCase()));
    const actions=document.createElement('div');actions.className='atlas-actions';
    const review=document.createElement('button');review.className='report-start';review.disabled=RoadEvidence.driving();
    review.textContent=impact?'Report this defect':'Report this section';
    review.onclick=()=>HighwayReports.review({section:s,segments,journeys:filtered,bounds:map.getBounds()},impact).catch(fail);actions.append(review);box.append(actions);
    const more=document.createElement('details');more.append(textNode('summary','Details'));
    more.append(textNode('p','Confidence: '+s.confidence.toLowerCase()+' · last surveyed '+fmt(s.last)),textNode('p',s.reason));
    if(s.defects.length)more.append(textNode('p',s.defects.join(' · ')));
    if(s.impacts.length){const sites=document.createElement('div');for(const h of s.impacts){const b=document.createElement('button');b.className='atlas-item';b.append(textNode('span',h.event.replace(' · pothole or drain cover uncertain','')+' · '+h.status.toLowerCase()),textNode('b',h.vPp+' m/s²'));
      b.onclick=()=>{detail(s,h);map.setView([h.lat,h.lon],18);};sites.append(b);}more.append(sites);}
    if(s.points.length){const hist=document.createElement('details');hist.append(textNode('summary','Condition history ('+s.points.length+' days)'));
      for(const o of s.points)hist.append(textNode('p',o.date+' · '+Math.round(o.score)+'/100 · '+Units.fmt.speed(o.speed)));more.append(hist);}
    const rename=textNode('button',s.name==='Unnamed segment'?'Name this road…':'Rename this road…');
    rename.onclick=async()=>{if(RoadEvidence.driving())return;const name=prompt('Road name for this mapped section (both directions)',s.name==='Unnamed segment'?'':s.name);if(!name?.trim())return;try{await saveNames(new Map([[s.key,name.trim().slice(0,180)]]),'You');}catch(e){fail(e);}};more.append(rename);
    box.append(more);draw();
  }
  async function saveNames(names,source='You',quiet=false){
    await RoadStore.transaction('segments','readwrite',async stores=>{
      const defs=stores('segments');
      for(const [id,name] of names){const d=await RoadStore.request(defs.get(id));if(d){d.name=typeof name==='string'?name:name.name;d.nameSource=typeof name==='string'?source:'OpenStreetMap';if(typeof name!=='string'){d.nameMatch=+name.share.toFixed(2);d.nameConfidence=name.confidence;}defs.put(d);}}
    });
    if(!quiet){await refresh();status(names.size+' road name(s) saved on this device.');}
  }
  // ---- automatic street names (retrospective): one OpenStreetMap lookup per ~2 km map tile, only tile bounds sent, results kept as segment names with their source ----
  let naming=false;
  async function autoNames(all){
    if(naming||!all.length||typeof RoadNames==='undefined')return;
    const pending=all.filter(s=>s.name==='Unnamed segment');if(!pending.length)return setNamesNote('');
    const consent=store.get('nameLookup',null);
    if(consent===false)return setNamesNote('Street names: automatic lookup is off.');
    if(consent==null){
      const ok=confirm('Identify street names for the roads you have driven, automatically, using OpenStreetMap? Only rounded map-tile areas (about 2 km squares) are sent, never your routes or exact positions. You can turn this off under More.');
      store.set('nameLookup',!!ok);if(!ok)return setNamesNote('Street names: automatic lookup is off.');
    }
    naming=true;
    try{
      const done=new Set(store.get('nameTilesDone',[]));
      const res=await RoadNames.run(pending,{
        fetchTile:async(a,b,q)=>{const r=await fetch('https://overpass-api.de/api/interpreter',{method:'POST',body:new URLSearchParams({data:q}),signal:AbortSignal.timeout(30000)});if(!r.ok)throw Error('Street name service unavailable');return r.json();},
        isDone:k=>done.has(k),markDone:k=>{done.add(k);store.set('nameTilesDone',[...done]);},
        apply:async m=>{if(m.size)await saveNames(new Map([...m].map(([k,v])=>[k,v])),'OpenStreetMap',true);},
        sleep:ms=>new Promise(r=>setTimeout(r,ms)),online:()=>navigator.onLine!==false,
        progress:p=>setNamesNote('Identifying street names… '+p.done+' of '+p.total+' areas'),
      });
      if(res.fetched){await refresh();}
      setNamesNote(res.failed?'Street names: will continue when a connection is available.':'');
    }catch(e){setNamesNote('Street names: will continue later.');}
    finally{naming=false;}
  }
  function setNamesNote(t){const n=el('names');if(n){n.textContent=t||'Street names are identified automatically from OpenStreetMap, one map area at a time.';n.hidden=false;}if(t&&visible())status(t);}
  // ---- hierarchical road rankings: whole roads (named, or unnamed runs chained from geometry) -> their 80 m sections ----
  let ranking=null,selectedRoad=null,showAllRoads=false,hideLow=false;
  const trendLabel=r=>r.trend==='Deteriorating'?'Deteriorating · '+Math.round(r.trendShare.deteriorating*100)+'% of length':r.trend==='Improving'?'Improving · '+Math.round(r.trendShare.improving*100)+'% of length':r.trend;
  const plural=(n,w)=>n+' '+w+(n===1?'':'s');
  function buildRanking(js){
    const ids=new Map();for(const j of js)for(const p of j.segments){if(p.segmentId==null)continue;if(!ids.has(p.segmentId))ids.set(p.segmentId,new Set());ids.get(p.segmentId).add(j.id);}
    ranking=RoadRankings.build(segments,{journeyIdsByKey:ids});
    if(selectedRoad)selectedRoad=[...ranking.roads,...ranking.unranked].find(r=>r.id===selectedRoad.id)||null;
    hier();
  }
  function roadMeta(r){
    const j=r.journeys!=null?plural(r.journeys,'journey'):plural(r.journeysAtMost,'journey');
    return Units.fmt.distance(r.metresSurveyed/1000,{dp:2})+' · '+j+(r.trend==='Deteriorating'||r.trend==='Improving'?' · '+r.trend.toLowerCase():'');
  }
  function roadButton(r){
    const b=document.createElement('button');b.className='atlas-item road-row';b.setAttribute('aria-expanded',String(selectedRoad?.id===r.id));
    const line=document.createElement('span');line.className='road-line';line.append(textNode('span',r.label),textNode('b',r.avg==null?'unscored':Math.round(r.avg)+'/100'));
    b.append(line,textNode('span',roadMeta(r)));b.lastChild.className='road-meta';
    b.onclick=()=>selectRoad(selectedRoad?.id===r.id?null:r);return b;
  }
  function selectRoad(r){
    selectedRoad=r;selected=null;hier();draw();
    if(r&&map){const b=L.latLngBounds([]);r.sections.forEach(s=>b.extend(s.coords));if(b.isValid())map.fitBounds(b,{padding:[30,30],maxZoom:17});}
  }
  function hier(){
    const box=el('hier');if(!box)return;box.replaceChildren();
    if(!ranking||!ranking.totals.sections)return;
    const list=ranking.roads.filter(r=>!hideLow||r.confidence!=='Low'),worst=list.filter(r=>r.avg<75);
    box.append(textNode('h3',worst.length?'Roads needing attention':'Road condition'));
    if(!list.length){box.append(textNode('p','Not enough surveyed road yet to rank.'));return;}
    if(!worst.length)box.append(textNode('p','Nothing stands out: the roads you have surveyed are in fair or good condition.'));
    const shown=showAllRoads?list:(worst.length?worst:list).slice(0,5);
    for(const r of shown){box.append(roadButton(r));if(selectedRoad?.id===r.id)box.append(roadDetail(r));}
    if(selectedRoad&&!shown.includes(selectedRoad)&&ranking.unranked.includes(selectedRoad)){box.append(roadButton(selectedRoad),roadDetail(selectedRoad));}
    if(!showAllRoads&&list.length>shown.length){const more=textNode('button','All '+list.length+' roads');more.onclick=()=>{showAllRoads=true;hier();};box.append(more);}
    if(showAllRoads){const opt=document.createElement('label');const cb=document.createElement('input');cb.type='checkbox';cb.checked=hideLow;cb.onchange=()=>{hideLow=cb.checked;hier();};opt.append(cb,' Hide roads with little evidence');box.append(opt);
      const less=textNode('button','Show fewer');less.onclick=()=>{showAllRoads=false;hier();};box.append(less);}
  }
  function roadDetail(r){
    const d=document.createElement('div');d.className='road-sections';
    d.append(textNode('p',(r.avg==null?'Not scored':Math.round(r.avg)+'/100 on average')+(r.worst?' · worst stretch '+Math.round(r.worst.score)+'/100':'')+' · '+(r.trend==='Insufficient evidence'?'trend: not enough repeat visits yet':trendLabel(r).toLowerCase())));
    if(r.defectCount)d.append(textNode('p',plural(r.defectCount,'defect location')+(r.recurringSections?', '+r.recurringSections+' confirmed on separate days':'')));
    const acts=document.createElement('div');acts.className='atlas-actions';
    const fitBtn=textNode('button','Show on map');fitBtn.onclick=()=>{selectRoad(r);el('map').scrollIntoView({block:'center'});};acts.append(fitBtn);d.append(acts);
    const tech=document.createElement('details');tech.append(textNode('summary','Sections and statistics'));
    tech.append(textNode('p','Confidence: '+r.confidence.toLowerCase()+' · '+plural(r.sectionCount,'section')+' of about 80 m'));
    for(const x of r.directions)tech.append(textNode('p',x.label+': '+(x.avg==null?'not scored':Math.round(x.avg)+'/100 average, worst '+Math.round(x.worst))+' · '+Units.fmt.distance(x.metres/1000,{dp:2})));
    const sec=document.createElement('details');sec.append(textNode('summary','Individual sections (worst first)'));
    for(const s of r.sections.slice(0,60)){
      const b=document.createElement('button');b.className='atlas-item';
      b.append(textNode('span',Units.fmt.shortDistance(s.metres)+' · '+RoadRankings.bearingLabel(s)+' · '+plural(s.count,'journey')),textNode('b',s.score==null?'not scored':Math.round(s.score)+'/100'));
      b.onclick=()=>{detail(s);map.fitBounds(s.coords,{padding:[30,30],maxZoom:17});el('detail').scrollIntoView({block:'nearest'});};sec.append(b);
    }
    if(r.sectionCount>60)sec.append(textNode('p','Showing the 60 worst of '+r.sectionCount+'.'));tech.append(sec);
    const name=textNode('button',r.named?'Rename this road…':'Name this road…');
    name.onclick=async()=>{if(RoadEvidence.driving())return;const v=prompt('Name for all '+r.sectionCount+' sections of this road (both directions)',r.named?r.name:'');if(!v?.trim())return;
      try{await saveNames(new Map([...new Set(r.sections.map(x=>x.key))].map(k=>[k,v.trim().slice(0,180)])),'You');}catch(e){fail(e);}};tech.append(name);
    d.append(tech);return d;
  }
  window.addEventListener('units-changed',()=>{if(root&&visible())hier();});
  function fit(){
    if(!map)return;
    const bounds=L.latLngBounds([]);
    if(el('condition').selectedIndex || el('direction').selectedIndex || el('confidence').selectedIndex)segments.forEach(s=>bounds.extend(s.coords));
    else filtered.forEach(j=>j.paths.forEach(path=>{for(const p of path)bounds.extend(p);}));
    if(bounds.isValid())map.fitBounds(bounds,{padding:[20,20],maxZoom:17});
  }
  function draw(){
    if(!map||!layer)return;
    layer.clearLayers(); shapes=[];
    const bounds=map.getBounds().pad(.1);
    const groups=new Map();
    const add=(coords,color,weight,dash)=>{
      if(coords.length<2 || !bounds.intersects(L.latLngBounds(coords)))return;
      const key=color+weight+(dash||''); if(!groups.has(key))groups.set(key,{lines:[],color,weight,dashArray:dash});
      groups.get(key).lines.push(coords);
    };
    if(!el('condition').selectedIndex && !el('confidence').selectedIndex && !el('direction').selectedIndex)
      for(const j of filtered)for(const path of j.paths)add(path,'#82929d',2,'3 5');
    window.__roadHalo=selectedRoad?{id:selectedRoad.id,keys:selectedRoad.sections.map(s=>s.key+'|'+s.dir)}:null;   // test hook: which sections carry the highlight
    if(selectedRoad)for(const s of selectedRoad.sections)add(s.coords,'#2f6df6',15,null);   // halo: the chosen road's surveyed sections stand out on the merged map
    for(const s of segments){add(s.coords,paint(s),s===selected?9:5,s.score==null?'4 5':null);if(bounds.intersects(L.latLngBounds(s.coords)))shapes.push(s);}
    for(const {lines,...options} of groups.values())L.polyline(lines,{...options,interactive:false,opacity:options.color==='#2f6df6'?.45:.9}).addTo(layer);
    if(selectedRoad)for(const hit of selectedRoad.defects){const coord=[hit.lat,hit.lon];if(!bounds.contains(coord))continue;
      L.circleMarker(coord,{radius:7,color:'#172e42',weight:2,fillColor:'#ffc865',fillOpacity:1,bubblingMouseEvents:false}).addTo(layer).on('click',()=>{const sec=selectedRoad.sections.find(x=>x.key===hit.segmentKey&&x.dir===hit.dir);if(sec){detail(sec,hit);el('detail').scrollIntoView({block:'nearest'});}});}
    if(el('mode').value==='Defects'||map.getZoom()>=16){
      for(const s of shapes)for(const hit of s.impacts){
        const coord=[hit.lat,hit.lon];if(!bounds.contains(coord))continue;
        L.circleMarker(coord,{radius:7,color:'#172e42',weight:2,fillColor:'#ffc865',fillOpacity:1,bubblingMouseEvents:false}).addTo(layer)
          .on('click',()=>{detail(s,hit);el('detail').scrollIntoView({block:'nearest'});});
      }
    }
  }
  function selectMap(e){
    let best=Infinity,pick=null;
    for(const s of shapes){
      const [a,b]=s.coords.map(p=>map.latLngToContainerPoint(p));
      const d=L.LineUtil.pointToSegmentDistance(e.containerPoint,a,b);
      if(d<best && d<=16){best=d;pick=s;}
    }
    if(pick){detail(pick);el('detail').scrollIntoView({block:'nearest'});}
  }
  async function open(){
    try{
      if(!root)initialise();
      await MapUI.loadLeaflet();
      if(!map){map=L.map(el('map'),{preferCanvas:true,scrollWheelZoom:false}).setView([54,-3],6);layer=L.layerGroup().addTo(map);map.on('moveend',draw);map.on('click',selectMap);}
      map.invalidateSize();
      if(!mapReady){mapReady=true;const pref=store.get('roadsBasemap',null);el('basemap').checked=pref===true;if(pref===true)chooseBasemap(true);else if(pref==null)el('consent').hidden=false;}
      await refresh();
    }catch(e){fail(e);}
  }
  return {open,refreshZones,get map(){return map;}};
})();
