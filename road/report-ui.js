const HighwayReports=(()=>{
  const E=RoadEvidence;
  let dialog,body,context,current,selectedImpact,serial=0,files=[],draftOpts={},registerEntry;
  const element=(tag,text)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;return e;};
  function button(label,fn){
    const b=element('button',label);b.type='button';b.onclick=async()=>{try{E.parked();await fn();}catch(e){message(e.message);}};return b;
  }
  function message(s){const e=document.getElementById('report-status');if(e)e.textContent=s;}
  function field(parent,title,type='text',value=''){
    const l=element('label',title),input=element('input');input.type=type;input.setAttribute('aria-label',title);input.value=value;l.append(input);parent.append(l);return input;
  }
  function select(parent,title,values,value){
    const l=element('label',title),s=element('select');s.setAttribute('aria-label',title);for(const v of values)s.add(new Option(v,v));s.value=value??values[0];l.append(s);parent.append(l);return s;
  }
  function shell(title){
    if(!dialog){
      dialog=element('dialog');dialog.id='highway-report';document.body.append(dialog);
      setInterval(()=>{if(dialog.open && E.driving())dialog.close();},250);
    }
    dialog.replaceChildren();const head=element('div');head.className='report-head';head.append(element('h2',title));
    const close=element('button','Close');close.onclick=()=>dialog.close();head.append(close);
    body=element('div');const status=element('p');status.id='report-status';status.setAttribute('role','status');
    dialog.append(head,body,status);if(!dialog.open)dialog.showModal();
  }
  let originals=[];
  async function record(report){
    await RoadStore.transaction(['reports','register','media'],'readwrite',s=>{
      for(const f of originals)s('media').put(f);
      s('reports').add(report);s('register').add({id:report.id,defectId:report.payload.defectId,location:report.payload.location,
        direction:report.payload.features[0].direction,authority:report.payload.authority,status:'Draft',history:[]});
    });
  }
  async function update(id,patch){
    return RoadStore.transaction(['register'],'readwrite',async s=>{
      const old=await RoadStore.request(s('register').get(id));
      const next={...old,...patch,history:[...(old.history||[]),{at:new Date().toISOString(),...patch}]};
      s('register').put(next);return next;
    });
  }
  function copy(text){return navigator.clipboard.writeText(text).then(()=>message('Copied to clipboard.'));}
  function download(name,text,type){
    const url=URL.createObjectURL(new Blob([text],{type})),a=element('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
  function makeOptions(options){
    const advanced=element('details');advanced.className='report-options';advanced.append(element('summary','Report scope, privacy and attachments'));body.append(advanced);
    const opts=element('div');opts.className='report-fields';advanced.append(opts);
    const type=select(opts,'Report type',E.types,options.type);
    const scope=select(opts,'Selection',['Selected defect','Selected section','Named road','Map area'],options.scope);
    type.onchange=()=>{if(type.value===E.types[2])scope.value='Map area';else if(type.value===E.types[1])scope.value=context.section?.name && context.section.name!=='Unnamed segment'?'Named road':'Selected section';};
    const month=field(opts,'Regional reporting month','month',options.month||new Date(context.section?.last||Date.now()).toISOString().slice(0,7));
    const coarse=field(opts,'Round shared coordinates to 0.001°','checkbox');coarse.checked=!!options.coarse;
    const names=field(opts,'Include road names','checkbox');names.checked=options.names!==false;
    const lat=field(opts,'Exclude private location · latitude','number',options.home?.lat??'');lat.step='any';
    const lon=field(opts,'Exclude private location · longitude','number',options.home?.lon??'');lon.step='any';
    const radius=field(opts,'Exclusion radius (m)','number',options.home?.radius??150);
    const statement=field(opts,'Optional reviewed incident account','text',options.statement||'');
    const media=field(opts,'Optional photos or dashcam clip','file');media.accept='image/jpeg,image/png,video/mp4,video/webm';media.multiple=true;
    advanced.append(element('p','Vehicle registrations, addresses, private notes and unrelated journeys are excluded from automatically generated text. Review visible faces, plates and any personal details in your attachments.'));
    opts.oninput=()=>{for(const b of body.querySelectorAll('button'))if(!advanced.contains(b))b.disabled=true;message('Regenerate the report to apply your privacy and scope changes before export.');};
    advanced.append(button('Regenerate reviewed scope',async()=>{
      let home=null;if(lat.value||lon.value){
        if(!lat.value||!lon.value||Math.abs(+lat.value)>90||Math.abs(+lon.value)>180||!(+radius.value>0))throw Error('Enter a valid exclusion location and radius.');
        home={lat:+lat.value,lon:+lon.value,radius:+radius.value};
      }
      originals=[]; const attachments=await Promise.all([...media.files].map(attachment));
      draftOpts={type:type.value,scope:scope.value,month:month.value,coarse:coarse.checked,names:names.checked,statement:statement.value,home,zones:draftOpts.zones};
      files=attachments;await generate();
    }));
  }
  async function attachment(file){
    if(!['image/jpeg','image/png','video/mp4','video/webm'].includes(file.type))throw Error('Choose JPEG, PNG, MP4 or WebM evidence.');
    if(file.size>32*1024*1024)throw Error('Select a shorter clip (up to 32 MiB per attachment).');
    const checksum=await E.hash(await file.arrayBuffer());
    const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(reader.error);reader.readAsDataURL(file);});
    originals.push({sha256:checksum,data});
    // Keep original media on the user's device. Photos get a metadata-free visual copy.
    let preview=null;
    if(file.type.startsWith('image/')){
      const image=await createImageBitmap(file);const k=Math.min(1,1000/Math.max(image.width,image.height));
      const c=element('canvas');c.width=Math.round(image.width*k);c.height=Math.round(image.height*k);c.getContext('2d').drawImage(image,0,0,c.width,c.height);image.close();preview=c.toDataURL('image/jpeg',.78);
    }
    return {type:file.type,bytes:file.size,sha256:checksum,preview};
  }
  function graph(sections){      // surveyed geometry only (north up); no per-day history: that would show on which days the owner drove here
    const c=element('canvas');c.width=800;c.height=240;c.setAttribute('aria-label','Surveyed section geometry with north up');c.setAttribute('role','img');
    const g=c.getContext('2d');g.fillStyle='#eff4f6';g.fillRect(0,0,c.width,c.height);
    const lines=sections.filter(f=>f.geometry.length>1);
    if(!lines.length){g.fillStyle='#273849';g.fillText('Location point only',20,30);return c;}
    const scale=Math.cos(lines[0].geometry[0][0]*Math.PI/180),L=lines.map(f=>f.geometry.map(p=>[p[1]*scale,p[0]]));
    let x0=Infinity,x1=-Infinity,y0=Infinity,y1=-Infinity;
    for(const path of L)for(const [x,y] of path){x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y);}
    const k=Math.min(730/Math.max(.00001,x1-x0),170/Math.max(.00001,y1-y0));
    const px=x=>400+(x-(x0+x1)/2)*k,py=y=>115-(y-(y0+y1)/2)*k;
    g.strokeStyle='#bf533c';g.lineWidth=4;
    for(const path of L){g.beginPath();path.forEach(([x,y],i)=>i?g.lineTo(px(x),py(y)):g.moveTo(px(x),py(y)));g.stroke();}
    g.fillStyle='#263c4b';g.font='16px sans-serif';g.fillText('N \u2191   Surveyed geometry',14,22);g.fillText('Highlighted sections \u00b7 WGS84 \u00b7 relative local scale',14,228);return c;
  }
  function article(s){
    const a=element('article');a.id='report-sheet';
    a.append(element('p','HIGHWAY MAINTENANCE  /  SURVEY EVIDENCE'),element('h1',s.type),element('p',s.ref+' \u00b7 report date '+s.day),
      element('p',s.authority.name),element('h3','Inspection request'),element('p',E.summary(s)),
      element('p',s.authority.caution+' Coverage is limited to the selected surveyed sections.'),graph(s.sections));
    if(s.statement)a.append(element('h3','User-supplied account'),element('p',s.statement));
    const table=element('table'),head=element('tr');for(const h of ['Section / direction','Inspection coordinates','Condition','Survey evidence'])head.append(element('th',h));table.append(head);
    for(const f of s.sections){const tr=element('tr');for(const val of [f.name+' \u00b7 '+f.direction,f.geometry[0]?f.geometry[0].join(', '):'',f.condition+' \u00b7 '+f.confidence+' confidence',
      f.passes+' pass(es) on '+f.days+' day(s); trend: '+f.trend.toLowerCase()+'. '+f.labels.join(', ')])tr.append(element('td',val));table.append(tr);}
    if(s.period)a.append(element('p','Survey month (UTC): '+s.period));
    a.append(table,element('h3','Method and limitations'),element('p',s.method.text),...s.limitations.map(t=>element('p',t)),element('p',s.withheld));
    for(const f of s.photos){const img=element('img');img.src=f.data;img.alt='User-selected photographic evidence (metadata removed)';a.append(img);}
    a.append(element('h3','Integrity'),element('p','Report SHA-256: '+s.integrity.sha256+'. Recompute over the canonical JSON of this report with the integrity field set to null. Hashes support integrity checks; origin and authenticity require independent verification.'));
    return a;
  }
  // Display units changed: rebuild the printable sheet and the preview text from the canonical payload (the stored report itself never changes).
  window.addEventListener('units-changed',()=>{
    if(!dialog||!dialog.open||!current)return;
    const sheet=document.getElementById('report-sheet');if(sheet&&current.safe)sheet.replaceWith(article(current.safe));
    const pv=body&&body.querySelector('.report-review p');if(pv&&current.safe)pv.textContent=E.summary(current.safe);
  });
  async function show(report,allowOptions){
    E.parked();current=report;shell('Review highway evidence');const p=report.payload;
    const safe=await E.safe(report);report.safe=safe;       // the closed external report; nothing below reads the private snapshot except the register and follow-up
    const list=await RoadStore.all('register');registerEntry=list.find(x=>x.id===report.id);
    const duplicate=E.duplicates(report,list);
    if(duplicate.length)body.append(element('strong','Already reported nearby · '+(duplicate[0].reference||duplicate[0].reported)+'. Check the register before opening another case.'));
    const hint=await HighwayAuthority.lookup(...safe.location,safe.locationPrecisionM);
    if(current!==report || !dialog.open)return;
    const preview=element('div');preview.className='report-review';preview.append(element('p',E.summary(safe)),element('p',safe.authority.name+' · '+safe.authority.caution));
    body.append(preview);
    // Disclosure preview: every value that will leave the phone, from the same object as every export. Sharing stays off until it is acknowledged.
    const review=element('details');review.id='report-disclosure';review.open=true;review.append(element('summary','What will be shared'));
    review.append(element('p','This list is the whole report. Exports, copied text, the print sheet and the council link are made only from it. Your private records and complete backups are not part of it.'));
    const dt=element('table');for(const [k,v] of ReportSafe.previewRows(safe)){const tr=element('tr');tr.append(element('td',k),element('td',String(v)));dt.append(tr);}
    review.append(dt,element('p',safe.withheld));
    if(/\b\d{1,2}:\d{2}\b/.test(safe.statement))review.append(element('p','Your own account contains a time. It will be shared as you wrote it. Edit it and regenerate if you do not want that.'));
    if((p.attachments||[]).some(a=>!a.preview))review.append(element('p','Videos and other attachments that cannot be cleaned stay private on this phone and are not included.'));
    const ack=field(review,'I have reviewed what will be shared','checkbox');ack.id='report-ack';
    body.append(review);
    const gated=[];
    const services=element('div');services.className='atlas-actions';
    const choose=select(services,'Reporting service',[hint.name,'Bristol City Council form','South Gloucestershire Council form','UK authority finder']);
    const open=button('Parked · confirm, copy & open service',()=>{
      E.parked();if(!navigator.onLine)throw Error('Reconnect before opening the council service.');
      if(duplicate.length && !confirm('An existing report is recorded. Open the reporting service to review or follow up?'))return;
      const url=[hint.url,HighwayAuthority.bristol,HighwayAuthority.south,HighwayAuthority.gateway][choose.selectedIndex];
      const copied=navigator.clipboard?.writeText(E.summary(safe));
      copied?.catch(()=>message('Service opened. Clipboard permission unavailable. Use Copy description or select the preview text.'));
      window.open(url,'_blank','noopener,noreferrer');
      update(report.id,{opened:new Date().toISOString()}).catch(e=>message(e.message));
      message('Service opened. Record the date and council reference after you submit.');
    });
    gated.push(open);services.append(open);body.append(services,element('p','Confirm only while parked. Opening the service shares the location shown in the list above. You submit the council form yourself.'));
    const actions=element('div');actions.className='atlas-actions';
    const cd=button('Copy description',()=>copy(E.summary(safe))),cg=button('Copy GPS',()=>copy(safe.location.join(', '))),cs=button('Copy supporting details',()=>copy(safe.ref+' \u00b7 '+safe.day+' \u00b7 SHA-256 '+safe.integrity.sha256));
    gated.push(cd,cg,cs);actions.append(cd,cg,cs);
    body.append(actions);if(allowOptions)makeOptions(draftOpts);
    const exports=element('div');exports.className='atlas-actions';
    const pr=button('Print / Save A4 PDF',()=>window.print());gated.push(pr);exports.append(pr);
    for(const f of ['CSV','GeoJSON','JSON','TXT']){const b=button(f,()=>download(safe.ref+'.'+f.toLowerCase(),E.exportText(safe,f),f==='CSV'?'text/csv':f==='TXT'?'text/plain':'application/json'));gated.push(b);exports.append(b);}
    const gate=()=>{for(const b of gated)b.disabled=!ack.checked;};ack.onchange=gate;gate();
    body.append(exports,article(safe));
    body.append(element('p','Boundary source: Office for National Statistics licensed under the Open Government Licence v.3.0. Contains OS data © Crown copyright and database right 2025.'));
    editRegister(registerEntry);
    const follow=element('div');body.append(follow);followUp(report,registerEntry,follow).catch(e=>{follow.textContent=e.message;});
    body.append(button('Delete this local report',async()=>{
      if(!confirm('Permanently delete this report and its register history? Unreferenced attachments will also be deleted.'))return;
      await RoadStore.transaction(['reports','register','media'],'readwrite',async s=>{
        s('reports').delete(report.id);s('register').delete(report.id);
        const others=await RoadStore.request(s('reports').getAll());
        const used=new Set(others.flatMap(r=>r.payload.attachments.map(f=>f.sha256)));
        for(const a of p.attachments)if(!used.has(a.sha256))s('media').delete(a.sha256);
      });
      await history();
    }));
  }
  async function followUp(report,entry,target){
    const ids=new Set(report.payload.features.map(f=>f.id));
    const after=report.payload.features.reduce((end,f)=>Math.max(end,Date.parse(f.dates.at(-1))+86400000-1),Date.parse(entry.reported||'')||0);
    const profiles=(await RoadStore.all('profiles')).filter(p=>p.end>after);
    const keys=new Map(),days=new Map();
    for(const p of profiles)for(const s of p.segments){
      const key=s.segmentId+'|'+s.dir;
      if(!keys.has(key))keys.set(key,(await E.hashText('segment:'+key)).slice(0,20));
      if(ids.has(keys.get(key)) && s.score!=null && p.start>after){
        const d=new Date(p.start).toISOString().slice(0,10);if(!days.has(d))days.set(d,[]);days.get(d).push(s.score);
      }
    }
    if(!days.size)return;
    target.append(element('h3','Matched follow-up surveys'));
    for(const [d,scores] of [...days].sort())target.append(element('p',d+' · median relative score '+Math.round(RoadModel.median(scores))+'/100'));
  }
  function editRegister(entry){
    const panel=element('details');panel.append(element('summary','Highway authority reporting register'));const fields=element('div');fields.className='report-fields';panel.append(fields);
    const values={};for(const [key,label,type] of [
      ['authority','Responsible authority','text'],['reported','Date actually reported','date'],['reference','Council reference','text'],['response','Council response','text'],
      ['inspection','Inspection status','text'],['repair','Repair status','text'],['survey','Subsequent survey results','text'],['resurfacing','Possible repair or resurfacing evidence','text'],
      ['issues','Outstanding issues','text'],['followUp','Follow-up date','date']])values[key]=field(fields,label,type,entry[key]||'');
    const state=select(fields,'Case status',['Draft','Outstanding','Inspected','Repaired','Closed'],entry.status);
    panel.append(button('Save register update',async()=>{
      const data=Object.fromEntries(Object.entries(values).map(([k,v])=>[k,v.value]));
      if(state.value!=='Draft'&&!data.reported)throw Error('Enter the date actually reported.');
      await update(entry.id,{...data,status:state.value});message('Register update saved.');
    }));
    for(const h of entry.history.slice().reverse())panel.append(element('p',h.at+' · '+Object.entries(h).filter(([k,v])=>k!=='at'&&v).map(([k,v])=>k+' '+v).join(' · ')));
    body.append(panel);
  }
  async function generate(){
    const n=++serial;E.parked();message('Preparing selected evidence…');
    const scope=draftOpts.scope;const event=scope==='Selected defect'?selectedImpact:null;
    if(scope==='Selected defect'&&!event)throw Error('Choose an impact marker or change the selection to a section.');
    const sections=E.selection(context.section,context.segments,scope,context.bounds);
    const report=await E.create({...draftOpts,zones:event||scope==='Selected section'?[]:draftOpts.zones,sections,journeys:context.journeys,impact:event,attachments:files});
    if(n!==serial||!dialog.open)return;
    E.parked();await record(report);await show(report,true);
  }
  async function review(ctx,event){
    E.parked();context=ctx;selectedImpact=event;files=[];originals=[];
    draftOpts={type:event?E.types[0]:E.types[1],scope:event?'Selected defect':ctx.section?'Selected section':'Map area',names:true,zones:RoadPrivacy.zones()};      // your frequent places are left out automatically
    shell('Review highway evidence');
    try{await generate();}catch(e){makeOptions(draftOpts);message(e.message);}
  }
  async function history(){
    E.parked();shell('Highway authority reporting register');const entries=await RoadStore.all('register');
    const reports=await RoadStore.all('reports');const lookup=new Map(entries.map(r=>[r.id,r]));
    if(!reports.length)body.append(element('p','No evidence packs saved on this device.'));
    for(const r of reports.sort((a,b)=>b.payload.generated.localeCompare(a.payload.generated))){
      const e=lookup.get(r.id);body.append(button((e?.status||'Draft')+' · '+(e?.authority||'')+' · '+r.payload.generated.slice(0,10)+' · '+(e?.reference||r.id.slice(0,11))+(e?.followUp?' · follow up '+e.followUp:''),()=>show(r,false)));
    }
  }
  return {review,history};
})();
