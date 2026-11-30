importScripts('analytics.js','csv.js');
onmessage=({data})=>{
  try{
    let result;
    if(data.op==='profile')result=RoadModel.profile(...data.args);
    else if(data.op==='combine')result=RoadModel.combine(data.args[0]);
    else if(data.op==='csv')result=readRoadCsv(data.args[0]);
    else throw Error('Unknown survey operation');
    postMessage({id:data.id,result});
  }catch(error){postMessage({id:data.id,error:error.message});}
};
