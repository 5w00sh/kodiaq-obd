// Synthetic coordinates and aggregate measurements only. Run directly with Node.
const assert = require('node:assert/strict');
const model = require('../road/analytics.js');
const day = 86400000;
const start = Date.UTC(2026, 0, 1);
function survey(i, options = {}) {
  const {speed=40, rms=.4, offset=0, reverse=false, drift=0, length=600, modify=()=>{}} = options;
  const data=[];
  const step=speed/3.6;
  for(let j=0;j*step<=length;j++){
    const row = {t:start+i*day+j*1000,lat:51+(reverse?length-j*step:j*step)/111320,
      lon:-1+(offset+drift*Math.sin(j/10))/(111320*Math.cos(51*Math.PI/180)),
      speed,n:50,vRms:rms*Math.sqrt(speed/40),acc:4,rollRms:2,pitchRms:2,
      gx:0,gy:0,gz:9.8,touched:false,vPp:1,jerkMax:5};
    modify(row,j);
    data.push(row);
  }
  return model.profile(String(i),data);
}
function check(name, fn) {fn(); console.log('PASS '+name);}
check('repeat surveys and modest GPS drift retain comparable scores across speeds',()=>{
  const s=model.combine([survey(0),survey(1,{speed:60,drift:2})]);
  assert.ok(s.filter(x=>x.count===2).length>=9);
  assert.ok(s.every(x=>Math.abs(x.score-100/1.4)<.1));
});
check('opposite directions remain distinct while unique distance counts the common road once',()=>{
  const s=model.combine([survey(0),survey(1,{reverse:true})]);
  assert.equal(new Set(s.map(x=>x.dir)).size,2);
  assert.ok(s.every(x=>x.count===1));
  assert.ok(model.uniqueDistance(s)>580 && model.uniqueDistance(s)<620);
});
check('a parallel road 22 metres away remains independent',()=>{
  const s=model.combine([survey(0),survey(1,{offset:22})]);
  assert.ok(s.every(x=>x.count===1)); assert.ok(model.uniqueDistance(s)>1150);
});
check('a single visit or several visits on one day cannot declare a change',()=>{
  const j=survey(0);
  const s=model.combine([j,{...j,id:'return'}]);
  assert.ok(s.every(x=>x.trend==='Insufficient evidence'));
});
check('independent days distinguish deterioration, stable conditions and possible repairs',()=>{
  for(const [levels,trend] of [[[.2,.25,.65,.85],'Deteriorating'],[[.8,.8,.2,.2],'Improving'],[[.4,.4,.4,.4],'Stable']]){
    const s=model.combine(levels.map((rms,i)=>survey(i,{rms})));
    assert.ok(s.every(x=>x.trend===trend && x.confidence==='High'));
    if(trend==='Improving')assert.ok(s.some(x=>x.defects.includes('Possible resurfacing')));
  }
});
check('touched rows, poor GPS and absent measurements cannot produce a condition score',()=>{
  for(const change of [{touched:true},{acc:60},{n:2},{vRms:null},{gz:0,gx:0,gy:0,vRms:NaN}]){
    const s=model.combine([survey(0,{modify:r=>Object.assign(r,change)})]);
    assert.ok(s.every(x=>x.score===null));
  }
});
check('impact candidates need independent days to be recurrent',()=>{
  const options={modify:(r,j)=>{if(j===22){r.vPp=8;r.jerkMax=100;}}};
  const s=model.combine([survey(0,options),survey(1,options)]);
  assert.ok(s.some(x=>x.defects.includes('Recurring impact candidate')));
});
check('a short speed dip and recovery marks a possible speed bump',()=>{
  const s=model.combine([survey(0,{speed:30,modify:(r,j)=>{if(j===22){r.vPp=6;r.jerkMax=60;r.speed=23;}}})]);
  assert.ok(s.some(x=>x.defects.includes('Possible speed bump')));
});
check('a single disturbed later day cannot establish deterioration',()=>{
  const a=model.combine([survey(0),survey(1),survey(2),survey(3,{rms:2})]);
  assert.ok(a.every(s=>s.trend!=='Deteriorating'));
});
check('speed groups with dissimilar ranges have insufficient historical evidence',()=>{
  const a=model.combine([survey(0,{speed:30}),survey(1,{speed:30}),survey(2,{speed:70}),survey(3,{speed:70})]);
  assert.ok(a.filter(s=>s.count===4).every(s=>s.trend==='Insufficient evidence'));
});
check('orientation changes, strong braking and handling reduce usable observations',()=>{
  const shaky=survey(0,{modify:(r,i)=>{if(i%2){r.gx=9.8;r.gz=0;}}});
  assert.ok(shaky.segments.every(s=>s.score===null));
  const braking=survey(0,{modify:(r,i)=>{r.speed=i%2?30:60;}});
  assert.ok(braking.segments.every(s=>s.score===null));
});
check('hundreds of repeated journeys aggregate by direction and independent survey',()=>{
  const started=Date.now();
  const surveys=Array.from({length:320},(_,i)=>survey(i,{drift:1,reverse:i%2===1,length:6000}));
  const s=model.combine(surveys);
  assert.ok(s.length<350 && s.some(x=>x.count===160));
  console.log('320 synthetic journeys / '+surveys.reduce((n,j)=>n+j.n,0)+' rows in '+(Date.now()-started)+' ms');
});
check('an impact between GPS direction anchors survives reduced speeds',()=>{
  const p=survey(0,{speed:20,modify:(r,i)=>{r.acc=8;if(i===1){r.vPp=8;r.jerkMax=90;}}});
  assert.ok(p.segments.some(s=>s.impacts.some(e=>e.vPp===8)));
});
