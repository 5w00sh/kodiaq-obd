// Controlled impact-detector study (reads a LOCAL export given by $KODIAQ_REAL_CSV; prints aggregates only; no data is stored in the repo).
const fs=require('fs'),os=require('os'),path=require('path');
const {readRoadCsv}=require(path.join(__dirname,'..','road','csv.js'));
const groups=readRoadCsv(fs.readFileSync(process.env.KODIAQ_REAL_CSV||(()=>{throw Error('Set KODIAQ_REAL_CSV to a local export (never committed)')})(),'utf8'));
const q=(a,p)=>{if(!a.length)return NaN;const s=[...a].sort((x,y)=>x-y);return s[Math.min(s.length-1,Math.floor(p*(s.length-1)))];};
const day=t=>new Date(t).toISOString().slice(0,10);
const valid=r=>r.touched!==true&&r.speed>=10&&r.speed<=130&&r.n>=12&&r.n<=400&&Number.isFinite(r.vRms)&&r.vRms<30&&Number.isFinite(r.vPp);
const all=[];for(const g of groups){const rows=g.rows.slice().sort((a,b)=>a.t-b.t);rows.forEach((r,i)=>{r.trip=g.id;r.i=i;r.day=day(r.t);r.rows=rows;all.push(r);});}
const V=all.filter(valid).filter(r=>Number.isFinite(r.lat));
// local baseline of vPp on the same pass (+-15 s, excluding the row itself)
for(const r of V){const rows=r.rows,lo=Math.max(0,r.i-15),hi=Math.min(rows.length-1,r.i+15),nb=[];for(let k=lo;k<=hi;k++)if(k!==r.i&&valid(rows[k]))nb.push(rows[k].vPp);
  if(nb.length<10){r.z=NaN;r.base=NaN;continue;}const m=q(nb,.5),mad=q(nb.map(x=>Math.abs(x-m)),.5)*1.4826;r.base=m;r.z=(r.vPp-m)/Math.max(mad,0.25);}
const W=V.filter(r=>Number.isFinite(r.z));
const kx=Math.cos(51.4*Math.PI/180), cell=20/111320, cy=cell/kx; const grid=new Map();
for(const r of W){const k=Math.floor(r.lat/cell)+','+Math.floor(r.lon/cy);if(!grid.has(k))grid.set(k,[]);grid.get(k).push(r);}
function others(r){const out=[],cx=Math.floor(r.lat/cell),cyy=Math.floor(r.lon/cy);for(let a=-1;a<=1;a++)for(let b=-1;b<=1;b++)for(const o of grid.get((cx+a)+','+(cyy+b))||[]){if(o.day===r.day)continue;const dy=(o.lat-r.lat)*111320,dx=(o.lon-r.lon)*111320*Math.cos(r.lat*Math.PI/180);if(Math.hypot(dx,dy)<=9)out.push(o);}return out;}
const wilson=(k,n)=>{if(!n)return[NaN,NaN];const z=1.96,p=k/n,d=1+z*z/n,c=p+z*z/(2*n),h=z*Math.sqrt(p*(1-p)/n+z*z/(4*n*n));return[(c-h)/d,(c+h)/d];};
const pct=x=>(100*x).toFixed(1).padStart(5)+'%';
const FLOOR=4; // keeps the absolute floor (about 3x the idle p99 of 1.27 m/s2)
// reproducible matched controls: ordinary rows (|z|<1) with a similar local baseline (+-15%) from the same set
const ordinary=W.filter(r=>Math.abs(r.z)<1&&r.vPp>=FLOOR*0.5);
let seed=12345;const rnd=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
console.log('valid rows with a local baseline:',W.length,' ordinary-row pool:',ordinary.length);
console.log('t = local z threshold. confirmed = fraction of REVISITED events that are again anomalous (same t) on another day at the same place; control = same measure for matched ordinary rows on equally rough road\n');
console.log(' t    events clusters  revisited  confirmed [95% CI]        control [95% CI]          enrichment  verdict');
for(const t of [2,2.5,3,3.5,4,5,6]){
  const det=r=>r.z>=t&&r.vPp>=FLOOR, E=W.filter(det);
  // consolidate consecutive detections on one pass (<=2 s apart) into one event
  let clusters=0,last=null;for(const r of E){if(!last||r.trip!==last.trip||r.t-last.t>2000)clusters++;last=r;}
  let rev=0,conf=0;for(const r of E){const o=others(r);if(o.length){rev++;if(o.some(det))conf++;}}
  // matched controls: for each event pick a random ordinary row with base within +-15% ; same revisit logic
  let crev=0,cconf=0;const pool=ordinary.slice().sort((a,b)=>a.base-b.base);
  for(const r of E){const lo=r.base*.85,hi=r.base*1.15;let L=0,R=pool.length;while(L<R){const m=(L+R)>>1;if(pool[m].base<lo)L=m+1;else R=m;}const cands=[];for(let k=L;k<pool.length&&pool[k].base<=hi&&cands.length<400;k++)cands.push(pool[k]);
    for(let tries=0;tries<12&&cands.length;tries++){const c=cands[Math.floor(rnd()*cands.length)],o=others(c);if(o.length){crev++;if(o.some(det))cconf++;break;}}}
  const [a,b]=wilson(conf,rev),[ca,cb]=wilson(cconf,crev),p=conf/rev,pc=cconf/crev;
  const enr=pc>0?p/pc:Infinity, sig=a>cb; 
  console.log(String(t).padStart(4),String(E.length).padStart(7),String(clusters).padStart(8),String(rev).padStart(9),' ',pct(p),'['+(100*a).toFixed(0)+'-'+(100*b).toFixed(0)+']'.padEnd(8),' ',pct(pc),'['+(100*ca).toFixed(0)+'-'+(100*cb).toFixed(0)+']'.padEnd(8),' x'+(Number.isFinite(enr)?enr.toFixed(1):'inf').padEnd(6),sig?'recurs MORE than ordinary rough road (CIs do not overlap)':'not distinguishable from ordinary rough road');
}
