// Raw device axes, m/s² including gravity. A bounded lead-in and tail around a real impulse.
const RoadWaves=(()=>{
  let lead=[], tail=null, ready=[], last=-Infinity;
  function reset(){lead=[];tail=null;ready=[];last=-Infinity;}
  function sample(t,a,vertical){
    const pt=[t,a.x,a.y,a.z];
    lead.push(pt);while(lead.length>160 || lead[0][0]<t-450)lead.shift();
    if(tail){
      tail.samples.push(pt);
      if(t-tail.t>=550 || tail.samples.length>=320){ready.push(tail);tail=null;}
    }else if(Math.abs(vertical)>=3 && t-last>2000){
      last=t;tail={t,cols:['epochMs','ax','ay','az'],samples:lead.slice()};
    }
  }
  function take(final=false){if(final && tail){ready.push(tail);tail=null;}const result=ready;ready=[];return result;}
  return {reset,sample,take};
})();
