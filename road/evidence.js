// A saved report is an immutable snapshot. The authority register is stored separately.
const RoadEvidence=(()=>{
  const types=['Individual highway defect report','Complete road condition assessment','Monthly regional highway condition report','Vehicle damage incident evidence pack'];
  const methodology='Experimental in-vehicle survey, model 1. Scores range from 0 to 100. Higher means lower speed-adjusted vertical vibration. Per-journey medians, idle noise where available and independent survey days support comparison. Touched, unstable, hard-braking and low-frequency observations are excluded from scoring. GPS and close parallel roads can misassign a section. The phone and mount have no certified roughness calibration. Impact candidates need inspection; dimensions, surface type, cause of vehicle damage and liability have not been established.';
  const hash=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
  const hashText=text=>hash(new TextEncoder().encode(text));
  const distance=(a,b)=>Math.hypot((b[0]-a[0])*111320,(b[1]-a[1])*111320*Math.cos((a[0]+b[0])*Math.PI/360));
  const when=t=>new Date(t).toISOString().slice(0,10);
  const driving=()=>running || !!port || connectingNow();
  function connectingNow(){return !!document.querySelector('#btnConnect:disabled') && document.querySelector('#status')?.textContent?.startsWith('Connecting');}
  function parked(){if(driving())throw Error('Park safely and stop the vehicle connection before reporting.');}
  const direction=s=>{const [a,b]=s.coords;const dx=(b[1]-a[1])*Math.cos(a[0]*Math.PI/180),dy=b[0]-a[0];return Math.abs(dx)>Math.abs(dy)?dx>0?'eastbound':'westbound':dy>0?'northbound':'southbound';};
  function selection(section,sections,mode,bounds){
    if(mode==='Map area')return sections.filter(s=>s.coords.every(p=>bounds.contains(p)));
    if(!section)throw Error('Select a mapped observation or section first.');
    if(mode==='Named road'){
      if(section.name==='Unnamed segment')throw Error('This section has no observed road name. Select a section or map area.');
      const byName=sections.filter(s=>s.name===section.name);
      const connected=new Set([section]),queue=[section];
      const cells=new Map(),step=.002;
      for(const s of byName)for(const p of s.coords){
        const k=Math.floor(p[0]/step)+','+Math.floor(p[1]/step);
        if(!cells.has(k))cells.set(k,[]);cells.get(k).push(s);
      }
      while(queue.length)for(const p of queue.pop().coords){
        const y=Math.floor(p[0]/step),x=Math.floor(p[1]/step);
        for(let i=-1;i<=1;i++)for(let j=-1;j<=1;j++)for(const near of cells.get((y+i)+','+(x+j))||[]){
          if(!connected.has(near)&&near.coords.some(q=>distance(p,q)<=35)){connected.add(near);queue.push(near);}
        }
      }
      return [...connected];
    }
    return [section];
  }
  function outsideHome(s,home){
    if(!home)return true;
    const a=s.coords[0],b=s.coords[1],kx=111320*Math.cos(home.lat*Math.PI/180);
    const x=(a[1]-home.lon)*kx,y=(a[0]-home.lat)*111320,dx=(b[1]-a[1])*kx,dy=(b[0]-a[0])*111320;
    const f=Math.max(0,Math.min(1,-(x*dx+y*dy)/(dx*dx+dy*dy||1)));
    return Math.hypot(x+dx*f,y+dy*f)>home.radius;
  }
  async function create(opts){
    parked();
    const {type,month,home,impact}=opts, decimals=opts.coarse?3:5, zones=[...(opts.zones||[]),...(home?[home]:[])];      // private places: nothing inside them is reported
    const pos=p=>p.map(n=>+n.toFixed(decimals));
    const segmentKey=s=>s.key+'|'+s.dir;
    const sections=opts.sections.filter(s=>zones.every(z=>outsideHome(s,z)));
    if(!sections.length)throw Error(zones.length?'No surveyed sections remain once your private places are left out. Pick a defect or section directly to report it.':'No surveyed sections remain in this selection.');
    const wanted=new Set(sections.map(segmentKey));
    const monthly=type===types[2];
    if(monthly && !/^\d{4}-\d{2}$/.test(month))throw Error('Select a reporting month.');
    const js=opts.journeys.filter(j=>!monthly||when(j.start).startsWith(month));
    const observations=new Map(), matching=new Map(), scopeJourneys=new Set();
    for(const j of js)for(const p of j.segments){
      const key=p.segmentId+'|'+p.dir;
      if(!wanted.has(key))continue;
      scopeJourneys.add(j.id);
      if(!matching.has(key))matching.set(key,[]);
      matching.get(key).push({day:when(j.start),id:j.id,score:p.score});
      if(!observations.has(p.sourceId))observations.set(p.sourceId,new Set());
      const times=observations.get(p.sourceId);for(const t of p.samples)if(!impact || (impact.id===p.sourceId && t===impact.t))times.add(t);
    }
    if(!matching.size)throw Error('No eligible surveys in the chosen period.');
    const measurements=[],sourceDigests=[];
    for(const [id,times] of observations){
      if(!times.size)continue;
      const originals=[],rows=await RoadStore.readRows(id),waves=new Map();
      for(const row of rows)for(const w of row.waveforms||[]){
        const sec=Math.floor(w.t/1000)*1000;
        if(!waves.has(sec))waves.set(sec,[]);waves.get(sec).push(w);
      }
      for(const r of rows){
        if(!times.has(r.t) || monthly && !when(r.t).startsWith(month) || zones.some(z=>distance([r.lat,r.lon],[z.lat,z.lon])<=z.radius))continue;
        const m={t:r.t,location:pos([r.lat,r.lon])};
        for(const k of ['acc','speed','n','vRms','vPp','jerkMax','rollRms','pitchRms','yawRms','touched'])if(r[k]!=null)m[k]=r[k];
        if(waves.has(r.t))m.waveforms=waves.get(r.t);
        measurements.push(m);originals.push(r);
      }
      if(originals.length)sourceDigests.push({count:originals.length,sha256:await hashText(JSON.stringify(originals.sort((a,b)=>a.t-b.t)))});
    }
    if(!measurements.length)throw Error('No selected measurements remain.');
    const features=[];
    // For a monthly report only evaluate observations within that calendar month.
    const effective=monthly?RoadModel.combine(js.map(j=>({...j,segments:j.segments.filter(p=>wanted.has(p.segmentId+'|'+p.dir))}))):sections;
    for(const s of effective){
      const matches=matching.get(segmentKey(s));if(!matches)continue;
      features.push({id:(await hashText('segment:'+segmentKey(s))).slice(0,20),name:opts.names?s.name:'Road name withheld',direction:direction(s),coords:s.coords.map(pos),
        score:s.score,confidence:s.confidence,trend:s.trend,explanation:s.reason,defects:s.defects,journeys:new Set(matches.map(m=>m.id)).size,
        dates:[...new Set(matches.map(m=>m.day))].sort(),history:s.points,metres:Math.round(s.metres)});
    }
    const location=impact?pos([impact.lat,impact.lon]):features[0].coords[0];
    const gps=measurements.map(m=>m.acc).filter(Number.isFinite);
    const worst=gps.reduce((m,v)=>Math.max(m,v),0);
    const hint=await HighwayAuthority.lookup(...location,worst+(opts.coarse?80:1));
    const stable=impact?['impact',impact.id,impact.t]:['section',...features.map(f=>f.id).sort()];
    const payload={id:'KI-'+crypto.randomUUID(),defectId:'OBS-'+(await hashText(JSON.stringify(stable))).slice(0,16),type,
      generated:new Date().toISOString(),appVersion:APP_VERSION,model:1,period:monthly?month:null,
      location,accuracy:gps.length?Math.ceil(worst+(opts.coarse?80:1)):null,authority:hint.name,authorityCode:hint.code,
      authorityCaution:hint.near?'Near a council boundary. Verify road responsibility.':'Geographical authority suggestion. Confirm adoption and strategic road responsibility.',
      independentJourneys:scopeJourneys.size,privatePlacesLeftOut:zones.length,features,measurements,sourceDigests,methodology,statement:opts.statement||'',
      attachments:opts.attachments||[],inspection:impact?'Inspect the indicated impact location and confirm surface type.':'Inspect the highlighted surveyed sections, prioritising repeat impacts and low scores.'};
    payload.measurementsSha256=await hashText(JSON.stringify(measurements));
    const digest=await hashText(JSON.stringify(payload));
    return {id:payload.id,payload,digest};
  }
  function summary(p){
    const f=p.features[0],max=p.measurements.reduce((v,m)=>Number.isFinite(m.vPp)?Math.max(v,m.vPp):v,-Infinity);
    return [p.type+'. '+f.name+' ('+f.direction+'), '+p.location.join(', ')+(p.accuracy!=null?' (approx. ±'+Units.fmt.shortDistance(p.accuracy)+').':'.'),
      p.independentJourneys+' surveyed journey(s); '+p.features.length+' directional section(s). '+f.dates[0]+' to '+f.dates.at(-1)+'.',
      'At the first section: '+(f.score==null?'unscored':Math.round(f.score)+'/100 relative condition')+', '+f.confidence.toLowerCase()+' confidence. '+f.trend+'.',
      Number.isFinite(max)?'Peak-to-peak vertical acceleration up to '+max.toFixed(2)+' m/s².':'',p.inspection,'Reference '+p.defectId+'.'].filter(Boolean).join(' ');
  }
  const csvCell=v=>'"'+String(v??'').replace(/^[=+@\t\r]/,"'$&").replace(/"/g,'""')+'"';
  function exportText(report,format){
    const p=report.payload;
    if(format==='JSON')return JSON.stringify(report,null,2);
    if(format==='GeoJSON')return JSON.stringify({type:'FeatureCollection',reportId:p.id,generated:p.generated,features:p.features.map(({coords,...properties})=>({type:'Feature',properties,geometry:{type:'LineString',coordinates:coords.map(([lat,lon])=>[lon,lat])}}))});
    if(format==='CSV'){
      const cols=['t','latitude','longitude','acc','speed','n','vRms','vPp','jerkMax','touched'];
      return [['reportId','generated',...cols],...p.measurements.map(m=>[p.id,p.generated,m.t,...m.location,...cols.slice(3).map(k=>m[k])])].map(r=>r.map(csvCell).join(',')).join('\r\n');
    }
    return summary(p);
  }
  function duplicates(report,register){
    return register.filter(r=>r.reported && (r.defectId===report.payload.defectId ||
      (r.direction===report.payload.features[0].direction && distance(r.location,report.payload.location)<=18)));
  }
  return {types,methodology,create,summary,exportText,duplicates,hash,hashText,parked,driving,selection};
})();
