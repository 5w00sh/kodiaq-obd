// V1 road exports are RFC-style CSV with a numeric trip id and epoch milliseconds.
function readRoadCsv(text){
  const records=[];let fields=[],field='',quoted=false;
  text=text.replace(/^\uFEFF/,'');
  for(let i=0;i<text.length;i++){
    const ch=text[i];
    if(ch==='"'){if(quoted && text[i+1]==='"'){field+='"';i++;}else quoted=!quoted;}
    else if(!quoted && ch===','){fields.push(field);field='';}
    else if(!quoted && (ch==='\n'||ch==='\r')){if(ch==='\r' && text[i+1]==='\n')i++; fields.push(field);if(fields.some(x=>x.trim()))records.push(fields);fields=[];field='';}
    else field+=ch;
  }
  if(quoted)throw Error('Unclosed quoted CSV field.');
  fields.push(field);if(fields.some(x=>x.trim()))records.push(fields);
  const header=records.shift()?.map(s=>s.trim())||[];
  if(!['trip','t','lat','lon','vRms'].every(k=>header.includes(k)) || new Set(header).size!==header.length)throw Error('Choose a V1 or V2 road recording CSV with trip, t, lat, lon and vRms columns.');
  const groups=new Map();
  const numeric=new Set('lat lon acc speed rpm n vRms vPp jerkMax rollRms pitchRms yawRms gx gy gz'.split(' '));
  for(const [i,values] of records.entries()){
    const data=Object.fromEntries(header.map((k,j)=>[k,(values[j]||'').trim()]));
    const id=Number(data.trip),t=Number(data.t);
    if(values.length!==header.length || !data.trip || !data.t || !Number.isSafeInteger(id) || id<0 || !Number.isSafeInteger(t) || t<0 || t>8640000000000000)throw Error('Invalid trip, timestamp or column count in record '+(i+2)+'. Nothing imported.');
    const row={t};
    for(const k of numeric){const v=data[k];row[k]=v && Number.isFinite(Number(v))?Number(v):null;}
    row.touched=data.touched==='true'||data.touched==='1'?true:data.touched==='false'||data.touched==='0'?false:null;
    if(data.roadName)row.roadName=data.roadName;
    if(!groups.has(id))groups.set(id,[]);groups.get(id).push(row);
  }
  if(!groups.size)throw Error('The CSV has no measurements.');
  return Array.from(groups,([id,rows])=>({id,rows}));
}

if(typeof module!=="undefined") module.exports={readRoadCsv};
