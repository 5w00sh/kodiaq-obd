// Survey model 1 (profile model 2 since the diag.3 fix-up: route paths come from every GPS row, scoring still excludes rows without motion data). Geometry in Web Mercator metres, distances corrected at the observation latitude.
const RoadModel = (() => {
  const R = 6378137, DEG = Math.PI / 180, BIN = 80;
  const median = values => {
    if (!values.length) return null;
    const a = values.slice().sort((x,y) => x-y), m = Math.floor(a.length/2);
    return (a[m] + a[Math.floor((a.length-1)/2)])/2;
  };
  const gps = r => Number.isFinite(r.lat) && Math.abs(r.lat)<85 && Number.isFinite(r.lon) && Math.abs(r.lon)<=180;
  const project = r => [R*r.lon*DEG, R*Math.log(Math.tan(Math.PI/4+r.lat*DEG/2))];
  const point = (x,y) => [(2*Math.atan(Math.exp(y/R))-Math.PI/2)/DEG, x/R/DEG];
  function measurement(r, prev, dt, noise, next) {
    const vector = x => [x.gx,x.gy,x.gz];
    const g = vector(r), h = vector(prev);
    const orientation = g.every(Number.isFinite) && h.every(Number.isFinite) && Math.hypot(...g)>7 && Math.hypot(...h)>7;
    const tilt = orientation && g.reduce((s,v,i)=>s+v*h[i],0)/(Math.hypot(...g)*Math.hypot(...h)) < 0.96;
    const disturbed = r.touched === true || tilt || r.rollRms>22 || r.pitchRms>22;
    if (disturbed) return {event:'Sensor disturbance'};
    if (!(r.speed>=10 && r.speed<=130 && r.n>=12 && r.n<=400 && Number.isFinite(r.vRms) && r.vRms>=0 && r.vRms<30)) return {};
    const braking = Number.isFinite(prev.speed) && Math.abs(r.speed-prev.speed)/dt>7;
    const impact = r.vPp>=4 && r.jerkMax>=30;
    let event;
    if (impact) {
      event = next && r.speed<36 && prev.speed-r.speed>=3 && next.speed-r.speed>=3
        ? 'Possible speed bump' : 'Impact · pothole or drain cover uncertain';
    } else if (r.vRms>1.1) event='Uneven surface candidate';
    if (braking) return {event};
    const vibration = Math.sqrt(Math.max(0,r.vRms**2-noise**2))*Math.sqrt(40/r.speed);
    return {score:100/(1+vibration), event, quality:orientation && r.touched===false && r.acc<=10 && r.n>=25};
  }
  // Match only nearly collinear traces in the same longitudinal station. Parallel traces
  // farther than seven ground metres remain independent even when they share a station.
  function match(index, p, create) {
    const base = p.axis+'|'+p.bin+'|', width=8/p.scale;
    // Use fixed projected buckets for a stable lookup across nearby latitudes.
    const b=Math.floor(p.cross/32), span=Math.ceil(width/32);
    let best=null, distance=Infinity;
    for(let i=b-span;i<=b+span;i++) for(const s of index.get(base+i)||[]) {
      const delta=Math.abs(s.cross-p.cross)*p.scale;
      if(delta<=7 && delta<distance && Math.abs(Math.atan(s.slope)-Math.atan(p.slope))<0.38) {best=s; distance=delta;}
    }
    if(best) return best;
    const s=create(); const key=base+b;
    if(!index.has(key)) index.set(key,[]);
    index.get(key).push(s); return s;
  }
  // F3 (diag.3 fix-up): the route outline, and with it the trip's endpoints that private-place detection uses, is built from EVERY row that has a GPS fix, including the rows without
  // motion data (n = 0). Only scoring, sections and events use the filtered rows. Without this a trip whose first or last minutes were gap rows lost its real start/end.
  // Fix-up 2 (P1): the outline is downsampled (every 4th point), but the FIRST and the LAST valid GPS fix of every path are always kept, so the endpoints that private-place detection reads
  // (the first point of the first path and the last point of the last path) are the true first and last fixes, never a nearby downsampled point.
  const FINE_ACC_M = 35;      // the recorder's own 'fine' limit (index.html onFix)
  // fix-up 4 (G-B, unknown accuracy): a fix with NO accuracy counts as coarse when the recording has any known-fine fix (a CSV import or a gap can leave outer fixes blank). A recording with no accuracy
  // data at all (legacy) keeps the old behaviour: every fix counts.
  const known=r=>Number.isFinite(r.acc);
  function pathsOf(all) {
    const data=all.filter(r=>Number.isFinite(r.t)).sort((a,b)=>a.t-b.t), paths=[]; let path=null, last=null, pending=null;
    const anyFine=data.some(r=>gps(r) && known(r) && r.acc<=FINE_ACC_M);
    const close=()=>{ if(path && pending) path.push(pending); pending=null; };
    for(let i=0;i<data.length;i++) {
      const r=data[i];
      if(gps(r) && (known(r) ? r.acc>FINE_ACC_M : anyFine)) continue;      // G-B: a coarse fix (acc above 35 m, or unknown accuracy in a recording that has fine fixes) is neither an outline point nor an endpoint (it does not break the path either)
      if(!gps(r)) {close(); last=path=null; continue;}
      const breaks=!last || r.t-last.t>6000 || r.t<=last.t || Math.abs(r.lon-last.lon)>1;
      if(breaks){close(); path=[]; paths.push(path);}
      last=r;
      if(!path.length || i%4===0 || i===data.length-1){path.push([r.lat,r.lon]); pending=null;} else pending=[r.lat,r.lon];
    }
    close();
    return paths;
  }
  const PROFILE_MODEL = 5;      // F4: bump when profile() output changes (3: outlines keep the true last fix of every path; 4: coarse fixes (acc > 35 m) are not outline points or endpoints; 5: so are unknown-accuracy fixes in a recording that has known-fine fixes); road/storage.js recomputes any cached profile with another model
  function profile(id, rows, all) {
    const data=rows.slice().filter(r=>Number.isFinite(r.t)).sort((a,b)=>a.t-b.t);
    const idle=data.filter(r=>r.speed!=null && r.speed<2 && r.n>=12 && Number.isFinite(r.vRms) && r.vRms>=0 && !r.touched).map(r=>r.vRms);
    const noise=idle.length>=5 ? Math.min(1,median(idle)) : 0;
    const parts=[], index=new Map(); let anchor=null, anchorIndex=0, last=null;
    for(let i=0;i<data.length;i++) {
      const r=data[i];
      if(!gps(r)) {anchor=last=null; continue;}
      const breaks=!last || r.t-last.t>6000 || r.t<=last.t || Math.abs(r.lon-last.lon)>1;
      if(breaks) anchor=null;
      last=r;
      if(!(r.acc>0 && r.acc<=18)){anchor=null; continue;}
      if(!anchor){anchor=r;anchorIndex=i;continue;}
      const dt=(r.t-anchor.t)/1000, scale=Math.cos(r.lat*DEG);
      const [x,y]=project(anchor), [xx,yy]=project(r), dx=xx-x, dy=yy-y;
      const metres=Math.hypot(dx,dy)*scale;
      if(dt>6 || metres>Math.max(35,dt*55)){anchor=r;anchorIndex=i;continue;}
      if(metres<Math.max(7,1.5*Math.max(r.acc,anchor.acc))) continue;
      const axis=Math.abs(dx)>=Math.abs(dy)?0:1, a=axis?y:x, end=axis?yy:xx;
      const cross=axis?x:y, slope=(axis?dx:dy)/(end-a), dir=end>a?1:-1;
      const measures=[];
      const firstBin=Math.floor(Math.min(a,end)/BIN),lastBin=Math.ceil(Math.max(a,end)/BIN)-1;
      for(let k=anchorIndex+1;k<=i;k++){
        const row=data[k], prev=data[k-1];
        const station=Math.floor(project(row)[axis]/BIN);
        measures.push({row,bin:Math.max(firstBin,Math.min(station,lastBin)),m:measurement(row,prev,Math.max(.25,(row.t-prev.t)/1000),noise,data[k+1])});
      }
      for(let bin=Math.floor(Math.min(a,end)/BIN);bin<=Math.floor(Math.max(a,end)/BIN);bin++){
        const lo=Math.max(a<end?a:end,bin*BIN), hi=Math.min(a<end?end:a,(bin+1)*BIN);
        if(hi-lo<0.01) continue;
        const p={axis,bin,cross:cross+((bin+.5)*BIN-a)*slope,slope,scale};
        const group=match(index,p,()=>({...p,dirs:{}}));
        if(!group.dirs[dir]) {group.dirs[dir]={...p,dir,lo,hi,values:[],speeds:[],events:new Set(), samples:[], impacts:[], good:0, count:0,name:''};parts.push(group.dirs[dir]);}
        const s=group.dirs[dir]; s.lo=Math.min(lo,s.lo);s.hi=Math.max(hi,s.hi);s.count++;
        const local=measures.filter(v=>v.bin===bin);
        // Empty slivers can lie between consecutive one-second fixes. Show coverage
        // there, but attach measurements and impacts only to their observation bin.
        for(const {row:r,m} of local){
        if(Number.isFinite(m.score)){s.values.push(m.score);s.speeds.push(r.speed);if(m.quality)s.good++;}
        s.samples.push(r.t);
        if(m.event){
          s.events.add(m.event);
          if(m.event!=='Sensor disturbance' && m.event!=='Uneven surface candidate')
            s.impacts.push({id,t:r.t,lat:r.lat,lon:r.lon,acc:r.acc,event:m.event,vPp:r.vPp,jerkMax:r.jerkMax});
        }
        if(typeof r.roadName==='string' && r.roadName)s.name=r.roadName;
        }
      }
      anchor=r;anchorIndex=i;
    }
    return {id,model:PROFILE_MODEL,start:data[0]?.t??0,end:data.at(-1)?.t??0,n:rows.length,paths:pathsOf(all||rows),
      segments:parts.map(({values,speeds,events,...p})=>({...p,score:median(values),speed:median(speeds),events:[...events],used:values.length}))};
  }
  const day = t => new Date(t).toISOString().slice(0,10);
  function history(obs) {
    const days=new Map();
    for(const o of obs.filter(o=>o.score!=null && o.good>0)){
      const k=day(o.t); if(!days.has(k))days.set(k,[]);days.get(k).push(o);
    }
    const points=[...days].sort(([a],[b])=>a.localeCompare(b)).map(([date,v])=>({date,score:median(v.map(o=>o.score)),speed:median(v.map(o=>o.speed))}));
    const result={trend:'Insufficient evidence',delta:null,points,reason:points.length+' eligible survey days; two earlier and two later days required.'};
    if(points.length<4)return result;
    const mid=Math.floor(points.length/2), earlier=points.slice(0,mid), later=points.slice(mid);
    const midOf=(group,k)=>median(group.map(o=>o[k]));
    const a=midOf(earlier,'score'), b=midOf(later,'score');
    if(Math.abs(midOf(earlier,'speed')-midOf(later,'speed'))>18)return {...result,reason:'Earlier and later survey speeds differ by over 18 km/h.'};
    const delta=Math.round(b-a);
    const variability=median([...earlier.map(o=>Math.abs(o.score-a)),...later.map(o=>Math.abs(o.score-b))]);
    const threshold=Math.max(8,3*variability);
    const agrees=later.filter(o=>(o.score-a)*Math.sign(delta)>=threshold).length>=2;
    const trend=Math.abs(delta)<threshold?'Stable':!agrees?'Insufficient evidence':delta>0?'Improving':'Deteriorating';
    return {trend,delta,points,reason:earlier.length+' earlier vs '+later.length+' later survey days. Median '+Math.round(a)+' → '+Math.round(b)+'/100; change threshold '+Math.ceil(threshold)+' points.'};
  }
  function combine(profiles) {
    const index=new Map(), persistent=new Map(), roads=[];
    for(const j of profiles.slice().sort((a,b)=>a.start-b.start || String(a.id).localeCompare(String(b.id)))) for(const p of j.segments){
      const create=()=>{const s={...p,dirs:new Map(),key:p.segmentId??roads.length};roads.push(s);return s;};
      let road;
      if(p.segmentId){if(!persistent.has(p.segmentId))persistent.set(p.segmentId,create());road=persistent.get(p.segmentId);}
      else road=match(index,p,create);
      if(!road.dirs.has(p.dir))road.dirs.set(p.dir,new Map());
      const surveys=road.dirs.get(p.dir), old=surveys.get(j.id);
      if(!old || old.used<p.used) surveys.set(j.id,{...p,t:j.start,id:j.id});
    }
    const segments=[];
    for(const road of roads)for(const [dir,surveys] of road.dirs){
      const obs=[...surveys.values()], clean=obs.filter(o=>o.score!=null);
      const last=obs.at(-1), score=median(clean.slice(-3).map(o=>o.score));
      const hi=Math.max(...obs.map(p=>p.hi)),lo=Math.min(...obs.map(p=>p.lo));
      const xy=a=>{const b=road.cross+(a-(road.bin+.5)*BIN)*road.slope;return road.axis?point(b,a):point(a,b);};
      const days=new Set(clean.filter(o=>o.good).map(o=>day(o.t))).size;
      const impacts=obs.filter(o=>o.events.some(e=>e.startsWith('Impact'))), impactDays=new Set(impacts.map(o=>day(o.t))).size;
      const changes=history(obs);
      const defects=Array.from(new Set(last.events));
      if(impactDays>=2){
        const places=new Map();let repeated=false,severe=false;
        for(const visit of impacts)for(const hit of visit.impacts||[]){
          if(!hit.event.startsWith('Impact'))continue;
          const [x,y]=project(hit),k=Math.cos(hit.lat*DEG),ix=Math.floor(x*k/10),iy=Math.floor(y/16);
          // A local spatial index avoids comparing every impact with the entire history.
          const key=ix+','+iy;
          for(let a=ix-2;a<=ix+2;a++)for(let b=iy-5;b<=iy+5;b++)for(const other of places.get(a+','+b)||[]){
            if(day(other.t)!==day(hit.t) && Math.hypot((hit.lon-other.lon)*111320*k,(hit.lat-other.lat)*111320)<=9){
              repeated=true;if(hit.vPp>=7 && other.vPp>=7)severe=true;
            }
          }
          if(!places.has(key))places.set(key,[]);places.get(key).push(hit);
        }
        if(repeated)defects.push('Recurring impact candidate');
        if(severe)defects.push('Recurring high-amplitude impact');
        if(repeated && obs.slice(0,2).every(o=>o.score!=null && !o.impacts?.length) && obs.slice(-2).every(o=>o.impacts?.length))defects.push('Emerging impact candidate');
      }
      else if(impacts.length && last===impacts.at(-1) && clean.length>=3) defects.push('New impact candidate');
      if(changes.trend==='Improving' && changes.delta>=18) defects.push('Possible resurfacing');
      segments.push({key:road.key,dir,coords:[xy(dir>0?lo:hi),xy(dir>0?hi:lo)],metres:(hi-lo)*road.scale*Math.hypot(1,road.slope),
        lo,hi,name:obs.find(o=>o.name)?.name||'Unnamed segment',score,confidence:days>=3?'High':days>=1 && clean.length>=2?'Moderate':'Low',
        count:obs.length,last:last.t,impacts:obs.flatMap(o=>o.impacts||[]),defects,...changes});
    }
    return segments;
  }
  function uniqueDistance(segments) {
    const roads=new Map();
    for(const s of segments){if(!roads.has(s.key))roads.set(s.key,[]);roads.get(s.key).push(s);}
    let total=0;for(const items of roads.values()){
      const [a,b]=items; total+=a.metres;
      if(b) total+=b.metres-Math.max(0,Math.min(a.hi,b.hi)-Math.max(a.lo,b.lo))*b.metres/(b.hi-b.lo);
    }return total;
  }
  return {profile,combine,uniqueDistance,median,PROFILE_MODEL};
})();
if(typeof module!=='undefined') module.exports=RoadModel;
