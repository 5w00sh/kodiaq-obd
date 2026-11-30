// No location is transmitted for this lookup. Boundaries describe council areas, not road ownership.
const HighwayAuthority=(()=>{
  const bristol='https://www.bristol.gov.uk/residents/streets-travel/report-a-street-issue/pothole-damaged-road-or-footpath';
  const south='https://beta.southglos.gov.uk/report-a-pothole-damaged-road-footpath-or-cycleway/';
  const gateway='https://www.gov.uk/report-pothole';
  let dataset;
  function contains(ring,x,y){
    let inside=false;
    for(let i=0,j=ring.length-1;i<ring.length;j=i++){
      const [a,b]=ring[i],[c,d]=ring[j];
      if((b>y)!==(d>y) && x<(c-a)*(y-b)/(d-b)+a)inside=!inside;
    }
    return inside;
  }
  function find(data,lat,lon){
    for(const record of data)for(const [bounds,poly] of record.polygons){
      if(lon<bounds[0]||lat<bounds[1]||lon>bounds[2]||lat>bounds[3])continue;
      if(contains(poly[0],lon,lat)&&!poly.slice(1).some(h=>contains(h,lon,lat)))return record;
    }
    return null;
  }
  async function lookup(lat,lon,accuracy){
    if(!dataset)dataset=fetch('road/authorities.json.gz').then(async r=>{
      if(!r.ok)throw Error('Boundary data unavailable');
      const bytes=await r.arrayBuffer();
      return new Uint8Array(bytes)[0]===31?new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(bytes));
    }).catch(e=>{dataset=null;throw e;});
    let a,near=false;
    try{
      const data=await dataset;a=find(data,lat,lon);
      if(a){const m=Math.max(45,accuracy||0),dy=m/111320,dx=dy/Math.cos(lat*Math.PI/180);
        near=[[dy,0],[-dy,0],[0,dx],[0,-dx]].some(([y,x])=>find(data,lat+y,lon+x)?.code!==a.code);}
    }catch{a=null;}
    const url=new URL('https://www.fixmystreet.com/report/new');
    const result={code:a?.code||'',name:a?.name||'Authority unconfirmed',near,url:gateway,fallback:gateway};
    if(!a || near)return result;
    if(a.code==='E06000023'){result.name='Bristol City Council';url.hostname='fixmystreet.bristol.gov.uk';result.fallback=bristol;}
    if(a.code==='E06000025')return {...result,name:'South Gloucestershire Council',url:south,fallback:south};
    if(a.code.startsWith('N'))return {...result,name:'DfI Roads (Northern Ireland)'};
    url.searchParams.set('latitude',lat.toFixed(5));url.searchParams.set('longitude',lon.toFixed(5));return {...result,url:url.href};
  }
  return {lookup,bristol,south,gateway};
})();
