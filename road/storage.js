// Kodiaq OBD V1 road storage. DB `<KP>road` v3 adds archive/derived stores ADDITIVELY to the v1 recorder stores
// (trips, chunks, noise keep their keys). Schema and import/segment logic match V2 so exports stay compatible;
// identity (KP='kobd_'|'kobd_sim_', cookie, messages, backup format name) is V1's. Owns the single DB connection: RR must open through RoadStore.open().
const RoadStore = (() => {
  const schema={trips:'id',chunks:['tripId','i'],noise:'id',archive:'id',archivedChunks:['tripId','i'],
    archivedNoise:'id',sources:'hash',profiles:'id',outlines:'date',segments:'id',reports:'id',register:'id',media:'sha256'};
  const request=r=>new Promise((resolve,reject)=>{r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});
  const complete=t=>new Promise((resolve,reject)=>{t.oncomplete=resolve;t.onabort=t.onerror=()=>reject(t.error||new Error('Storage transaction aborted'));});
  let connection,releaseView,viewLock;
  const hashText=async t=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(t))),x=>x.toString(16).padStart(2,'0')).join('');
  const recoveryKey=KP+'restorePending';
  function shareView(){
    if(!navigator.locks)return;
    viewLock=navigator.locks.request(KP+'openTabs',{mode:'shared'},()=>new Promise(resolve=>{releaseView=resolve;}));
  }
  shareView();
  async function exclusiveRestore(fn){
    if(!navigator.locks)return fn();
    // The release and exclusive request are ordered through the browser's lock manager.
    if(!releaseView)throw Error('Wait for Kodiaq OBD to finish opening, then retry.');
    releaseView();releaseView=null;await viewLock;
    try{return await navigator.locks.request(KP+'openTabs',{ifAvailable:true},lock=>{
      if(!lock)throw Error('Close other Kodiaq OBD tabs before replacing this dataset.');return fn();
    });}finally{shareView();}
  }
  function open(){
    if(!connection){
      const r=indexedDB.open(KP+'road',3);
      r.onblocked=()=>{const notice='Close other open Kodiaq OBD tabs to finish upgrading road storage.'; const target=document.getElementById('roads-status');if(target)target.textContent=notice;else setStatusHint(notice);};
      r.onupgradeneeded=()=>{for(const [name,keyPath] of Object.entries(schema))if(!r.result.objectStoreNames.contains(name))r.result.createObjectStore(name,{keyPath});
        if(!r.result.objectStoreNames.contains('recovery'))r.result.createObjectStore('recovery',{keyPath:'id'});
        const segments=r.transaction.objectStore('segments');if(!segments.indexNames.contains('station'))segments.createIndex('station',['axis','bin','bucket']);};
      connection=request(r).then(db=>{db.onversionchange=()=>{db.close();connection=null;};return db;}).catch(e=>{connection=null;throw e;});
    }
    return connection;
  }
  async function transaction(names,mode,fn){
    const db=await open(),t=db.transaction(names,mode),done=complete(t);
    try{const value=await fn(name=>t.objectStore(name));await done;return value;}
    catch(e){try{t.abort();}catch{} await done.catch(()=>{});throw e;}
  }
  const range=id=>IDBKeyRange.bound([id,0],[id,Number.MAX_SAFE_INTEGER]);
  const all=name=>transaction([name],'readonly',s=>request(s(name).getAll()));
  const signal=()=>window.dispatchEvent(new Event('roads-changed'));
  async function archiveTrip(id){
    await transaction(['trips','chunks','archive','archivedChunks'],'readwrite',async s=>{
      const meta=await request(s('trips').get(id));if(!meta)return;
      s('archive').put(meta);
      for(const c of await request(s('chunks').getAll(range(id))))s('archivedChunks').put(c);
      s('trips').delete(id);s('chunks').delete(range(id));
    });
  }
  async function captureOutlines(list){
    if(!list.length)return;
    await transaction(['outlines'],'readwrite',s=>{for(const t of list)s('outlines').put(t);});signal();
  }
  const loadChunks=async(s,store,id)=>(await request(s(store).getAll(range(id)))).flatMap(c=>c.rows);
  function readRows(id){
    return transaction(['chunks','archivedChunks'],'readonly',async s=>[...await loadChunks(s,'chunks',id),...await loadChunks(s,'archivedChunks',id)]);
  }
  async function catalogue(){
    return transaction(['archive','trips','outlines'],'readonly',async s=>({
      recordings:[...await request(s('archive').getAll()),...await request(s('trips').getAll())],outlines:await request(s('outlines').getAll())}));
  }
  async function profile(meta,compute){
    const cached=await transaction('profiles','readonly',s=>request(s('profiles').get(meta.id)));
    if(cached && cached.model===1 && cached.revision===meta.revision && cached.n===meta.n && cached.end===meta.end)return cached;
    const p=await compute(meta.id,await readRows(meta.id));
    p.revision=meta.revision;
    await transaction(['trips','archive','profiles','segments'],'readwrite',async s=>{
      const now=await request(s('trips').get(meta.id)) || await request(s('archive').get(meta.id));
      if(!now || now.revision!==meta.revision || now.n!==p.n || now.end!==meta.end)return;
      const definitions=s('segments');
      const stations=new Map();
      for(const part of p.segments){
        const {axis,bin,cross,slope,scale}=part,bucket=Math.floor(cross/32),span=Math.ceil(7/(scale*32));
        const key=[axis,bin,bucket].join(':');
        if(!stations.has(key))stations.set(key,await request(definitions.index('station').getAll(
          IDBKeyRange.bound([axis,bin,bucket-span],[axis,bin,bucket+span]))));
        const nearby=stations.get(key).filter(d=>Math.abs(d.cross-cross)*scale<=7 && Math.abs(Math.atan(d.slope)-Math.atan(slope))<.38)
          .sort((a,b)=>Math.abs(a.cross-cross)-Math.abs(b.cross-cross));
        const d=nearby[0] || {id:[axis,bin,cross.toFixed(3),slope.toFixed(4)].join(':'),axis,bin,bucket,cross,slope};
        if(!nearby.length){definitions.put(d);stations.clear();}
        part.segmentId=d.id;
      }
      s('profiles').put(p);
    });
    return p;
  }
  async function importFile(file,parse){
    const bytes=await file.arrayBuffer();
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');
    const csv=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);
    const groups=await parse(csv);
    const result=await transaction(['sources','trips','chunks','archive','archivedChunks','profiles'],'readwrite',async s=>{
      if(await request(s('sources').get(hash)))return {added:0,duplicates:true};
      let added=0;
      for(const {id,rows} of groups){
        const live=await request(s('trips').get(id)), old=await request(s('archive').get(id));
        const stored=live?await loadChunks(s,'chunks',id):old?await loadChunks(s,'archivedChunks',id):[];
        const byTime=new Map(stored.map(r=>[r.t,r]));let changed=false;
        for(const r of rows){
          const before=byTime.get(r.t);
          if(before){
            for(const [k,v] of Object.entries(r))if(v!=null && before[k]!=null && before[k]!==v)throw Error('Conflicting measurements for trip '+id+' at '+r.t+'. Import cancelled.');
            continue;
          }
          if(live)throw Error('This CSV overlaps a device recording with additional rows. Import cancelled.');
          byTime.set(r.t,r);changed=true;added++;
        }
        if(!changed)continue;
        const data=[...byTime.values()].sort((a,b)=>a.t-b.t);
        const revision=(old?.revision||0)+1;
        s('archive').put({id,start:data[0].t,end:data.at(-1).t,n:data.length,revision,imported:true});
        s('archivedChunks').delete(range(id));
        for(let i=0;i<data.length;i+=256)s('archivedChunks').put({tripId:id,i:i/256,rows:data.slice(i,i+256)});
        s('profiles').delete(id);
      }
      s('sources').put({hash,name:file.name,csv,ids:groups.map(j=>j.id)});
      return {added,duplicates:!added};
    });
    signal();return result;
  }
  async function deleteJourney(ids,dates){
    await transaction(Object.keys(schema),'readwrite',async s=>{
      for(const id of ids){
        for(const name of ['trips','archive','profiles'])s(name).delete(id);
        for(const name of ['chunks','archivedChunks'])s(name).delete(range(id));
      }
      for(const name of ['noise','archivedNoise'])for(const n of await request(s(name).getAll()))if(ids.includes(n.tripId))s(name).delete(n.id);
      for(const source of await request(s('sources').getAll()))if(source.ids.some(id=>ids.includes(id)))s('sources').delete(source.hash);
      for(const date of dates)s('outlines').delete(date);
      const remaining=new Set((await request(s('profiles').getAll())).flatMap(p=>p.segments.map(x=>x.segmentId)));
      for(const key of await request(s('segments').getAllKeys()))if(!remaining.has(key))s('segments').delete(key);
    });signal();
  }
  const ownKey=k=>k!==recoveryKey && k.startsWith(KP) && (SIM || !k.startsWith('kobd_sim_'));
  async function backup(){
    const stores=await transaction(Object.keys(schema),'readonly',async s=>Object.fromEntries(await Promise.all(Object.keys(schema).map(async name=>[name,await request(s(name).getAll())]))));
    const settings=Object.fromEntries(Object.keys(localStorage).filter(ownKey).map(k=>[k,localStorage.getItem(k)]));
    const journal=window.JStore?await window.JStore.exportAll().catch(()=>null):null;     // v6.7.5b: optional additive key; schema stays 3 so older builds restore the rest unchanged
    const data={format:'Kodiaq Intelligence V1 backup',schema:3,prefix:KP,settings,stores,...(journal?{journal}:{})};
    return {...data,sha256:await hashText(JSON.stringify(data))};
  }
  async function restore(b){
    if(b?.schema===3){
      const {sha256,...data}=b;
      if(await hashText(JSON.stringify(data))!==sha256)throw Error('Backup checksum mismatch. Local data unchanged.');
    }
    if(b?.schema===2 && b.stores)b={...b,schema:3,stores:{...b.stores,reports:[],register:[],media:[]}};
    if(b?.format!=='Kodiaq Intelligence V1 backup'||b.schema!==3||b.prefix!==KP||!b.settings||!b.stores)throw Error('Incompatible Kodiaq OBD V1 backup.');
    for(const name of Object.keys(schema))if(!Array.isArray(b.stores[name]))throw Error('Incomplete backup: '+name);
    const entries=Object.entries(b.settings);
    if(entries.some(([k,v])=>!ownKey(k)||typeof v!=='string'))throw Error('Invalid preference namespace.');
    // Existing diagnostic views format stored text as markup. Reject markup from untrusted backups.
    if(entries.some(([k,v])=>/<[!a-z/]/i.test(k+v)) || b.stores.trips.some(t=>!Number.isSafeInteger(t.id)))throw Error('Unsafe diagnostic record.');
    return exclusiveRestore(async()=>{
      const before=Object.fromEntries(Object.keys(localStorage).filter(ownKey).map(k=>[k,localStorage[k]]));
      // IndexedDB and localStorage cannot share a transaction. The committed journal
      // identifies which generation of settings belongs to the committed DB after a crash.
      await transaction('recovery','readwrite',s=>s('recovery').put({id:'prefs',settings:before}));
      localStorage.setItem(recoveryKey,'1');
      try{await transaction([...Object.keys(schema),'recovery'],'readwrite',s=>{
        for(const name of Object.keys(schema)){s(name).clear();for(const row of b.stores[name])s(name).add(row);}
        s('recovery').put({id:'prefs',settings:b.settings});applySettings(b.settings);
      });}catch(e){await finishRecovery();throw e;}
      await finishRecovery();
      if(window.JStore){try{if(b.journal&&Array.isArray(b.journal.meta)&&Array.isArray(b.journal.rec))await window.JStore.importAll(b.journal);else await window.JStore.clear();}catch(e){console.warn('journal restore',e);}}
      signal();
    });
  }
  function applySettings(values){
    for(const k of Object.keys(localStorage).filter(ownKey))localStorage.removeItem(k);
    for(const [k,v] of Object.entries(values))localStorage.setItem(k,v);
    if(!SIM)document.cookie='kobd_roadMap='+(values.kobd_roadMap==='true'?1:0)+'; max-age=31536000; path=/; SameSite=Lax';
  }
  async function finishRecovery(){
    const committed=await transaction('recovery','readonly',s=>request(s('recovery').get('prefs')));
    if(committed)applySettings(committed.settings);
    localStorage.removeItem(recoveryKey);
    await transaction('recovery','readwrite',s=>s('recovery').delete('prefs'));
  }
  try{if(localStorage.getItem(recoveryKey)){
    window.restoringRoadBackup=true;
    finishRecovery().then(()=>location.reload()).catch(e=>alert('Restore recovery needs available device storage: '+e.message));
  }}catch{}
  return {open,archiveTrip,captureOutlines,readRows,catalogue,profile,importFile,deleteJourney,backup,restore,transaction,request,signal,all};
})();
