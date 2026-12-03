// Kodiaq OBD V1 — Home destination (v6.8.0, milestone 1). The customisable dashboard and the always-visible status strip.
// Every number shown comes from a record or a live reading the app already has, passed in through `deps`; nothing is estimated here and
// nothing synthetic is bundled. A tile that has no data says so ("unknown" / "no journey yet"), it never shows zero or a placeholder figure.
// Tiles are views: removing one changes only the stored layout (road/dashboard.js). The status strip is not a tile and cannot be removed.
const HomeUI = (() => {
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const GLYPH = {ok: '✓', info: 'i', unknown: '?', attn: '!', fault: '×'}, WORD = {ok: 'OK', info: 'Info', unknown: 'Unknown', attn: 'Attention', fault: 'Fault'};
  const sv = sev => `<span class="sv ${sev}" aria-hidden="true">${GLYPH[sev]}</span><span class="svw">${WORD[sev]}</span>`;
  const ago = s => s < 90 ? Math.round(s) + ' s' : s < 5400 ? Math.round(s / 60) + ' min' : s < 172800 ? (s / 3600).toFixed(1) + ' h' : Math.round(s / 86400) + ' days';

  // The only place Home writes markup. Every dynamic value is already escaped by esc(); on top of that the parsed markup is filtered to an allow-list
  // (no script, no inline handlers, no URLs), so a future mistake in a tile cannot become script execution.
  const TAGS = new Set(['DIV', 'SPAN', 'BUTTON', 'ARTICLE', 'DL', 'DT', 'DD', 'PRE', 'SMALL', 'B', 'I', 'BR', 'INPUT', 'SELECT', 'OPTION']);
  const ATTR = /^(class|id|tabindex|type|role|title|value|placeholder|selected|disabled|aria-[a-z]+|data-[a-z-]+|style)$/;
  function put(el, html) {
    const doc = new DOMParser().parseFromString('<body>' + html + '</body>', 'text/html');
    const walk = n => { for (const c of [...n.childNodes]) { if (c.nodeType === 1) { if (!TAGS.has(c.tagName)) { c.remove(); continue; } for (const a of [...c.attributes]) if (!ATTR.test(a.name) || (a.name === 'style' && /url\(|expression|@import/i.test(a.value))) c.removeAttribute(a.name); walk(c); } else if (c.nodeType !== 3) c.remove(); } };
    walk(doc.body); el.replaceChildren(...doc.body.childNodes); el.__h = html;
  }
  function create({root, deps, Dashboard, OpStatus, store}) {
    const D = deps, act = D.activity;            // persisted, bounded application activity (road/activity.js)
    let model = null, editing = false, openRec = null, openEv = null, lastCodes = '';
    const TILES = [
      {id: 'journey', title: 'Journey recording', go: 'drive', def: 'm', render: t => {
        const j = D.liveJourney(), r = rec('journey');
        if (j) return `<div class="big num">${esc(D.fmt.dist(j.distKm))}<small>${esc(D.fmt.distUnit())}</small></div><div class="cap">${esc(D.fmt.dur(j.durationS))} · ${j.phoneOnly ? 'phone only: no engine data' : 'phone + adapter'}</div><div class="cap ins">${esc(r.msg)}</div>`;
        const l = D.lastJourney();
        return `<div class="mid">${esc(r.msg)}</div>${l ? `<div class="cap">Last: ${esc(D.fmt.date(l.date))} · ${esc(D.fmt.dist(D.tripKm(l)))} ${esc(D.fmt.distUnit())}</div>` : '<div class="cap">No journey has been recorded yet.</div>'}`; }},
      {id: 'connection', title: 'Connection', def: 'l', render: t => ['adapter', 'ecu', 'gps'].map(k => { const r = rec(k); return `<div class="srow1">${sv(r.sev)}<div class="grow"><div class="nm">${esc(r.name)}</div><div>${esc(r.msg)}</div></div></div>`; }).join('')},
      {id: 'economy', title: 'Fuel economy', go: 'fuel', def: 'm', render: t => {
        const e = D.economy();
        if (!e.n) return `<div class="mid unk">Unknown</div><div class="cap">${e.total ? `None of your ${e.total} saved journey${e.total === 1 ? '' : 's'} has fuel data.` : 'No journey has been saved yet.'}</div>`;
        return `<div class="big num">${esc(D.fmt.eco(e.l100))}<small>${esc(D.fmt.ecoUnit())}</small></div><div class="cap">Average of your last ${e.n} journey${e.n === 1 ? '' : 's'} with fuel data${e.n < e.total ? ` (${e.total - e.n} of ${e.total} had none: shown as unknown, not zero)` : ''}.</div><div class="cap eng">source=OBD fuel flow; distance-weighted; n=${e.n}/${e.total}</div>`; }},
      {id: 'fuelledger', title: 'Fuel ledger', go: 'fuel', def: 'm', render: t => {
        const f = D.lastFill();
        if (!f) return `<div class="mid">No fill-ups recorded</div><div class="cap">Receipts you enter after refuelling appear here.</div>`;
        return `<div class="big num">${esc(f.litres)}<small>L</small></div><div class="cap">Last fill-up ${esc(D.fmt.date(f.t))}${f.price != null ? ` · ${esc(f.price)} per litre` : ''}</div><div class="cap">${f.count} fill-up${f.count === 1 ? '' : 's'} in the ledger</div>`; }},
      {id: 'history', title: 'Recent journeys', go: 'style', def: 'l', render: t => {
        const l = D.recentJourneys(4);
        if (!l.length) return `<div class="mid">No journeys yet</div><div class="cap">Journeys are saved when they end.</div>`;
        return `<div class="list1">${l.map(x => `<div class="li1"><span class="grow">${esc(D.fmt.date(x.date))}${x.phoneOnly ? ' <span class="tg">phone only</span>' : ''}</span><b class="num">${esc(D.fmt.dist(D.tripKm(x)))} ${esc(D.fmt.distUnit())}</b><span class="num cap">${x.l100 != null ? esc(D.fmt.eco(x.l100)) + ' ' + esc(D.fmt.ecoUnit()) : 'fuel unknown'}</span></div>`).join('')}</div>`; }},
      {id: 'quality', title: 'Measurement quality', def: 'm', render: t => {
        const q = D.quality();
        if (!q) return `<div class="mid unk">Unknown</div><div class="cap">Coverage is shown once a journey has been recorded by this version.</div>`;
        const row = (n, v) => `<div class="qrow"><span>${n}</span><b class="num">${v == null ? 'unknown' : Math.round(v) + '%'}</b></div><div class="bar"><i style="width:${v == null ? 0 : Math.min(100, v)}%"></i></div>`;
        return `<div class="cap">Last journey, share of its duration measured by:</div>${row('Engine (adapter)', q.obd)}${row('Phone GPS', q.gps)}<div class="cap eng">obdS=${q.obdS} gpsS=${q.gpsS} durS=${q.durS}</div>`; }},
      {id: 'roads', title: 'Road intelligence', go: 'roads', def: 'm', render: t => { const r = D.roadInfo(); return `<div class="mid">${esc(r.title)}</div><div class="cap">${esc(r.text)}</div>`; }},
      {id: 'activity', title: 'System activity', go: 'log', def: 'm', render: t => act.list().length ? `<div class="list1">${act.list().slice(0, 3).map(a => `<div class="li1"><span class="num cap">${esc(D.fmt.when(a.t))}</span><span class="grow">${esc(a.msg)}${a.n > 1 ? ` <span class="tg">×${a.n}</span>` : ''}</span></div>`).join('')}</div><div class="cap eng">${esc(act.list()[0].code)}</div>` : `<div class="mid">Nothing yet</div><div class="cap">Changes in connection, GPS, recording and saving are listed here.</div>`},
    ];
    const DEFAULTS = [['journey', 'm'], ['connection', 'l'], ['economy', 'm'], ['fuelledger', 'm'], ['history', 'l'], ['quality', 'm'], ['roads', 'm'], ['activity', 'm']].map(([id, sz]) => ({id, sz}));
    const dash = Dashboard.create({store, key: 'dash', tiles: TILES.map(({id, title, def}) => ({id, title, def, autoAdd: true})), defaults: DEFAULTS});
    const byId = Object.fromEntries(TILES.map(t => [t.id, t]));
    const rec = sub => (model || OpStatus.build(D.snapshot())).records.find(r => r.sub === sub);

    function refreshModel() {
      model = OpStatus.build(D.snapshot());
      const codes = model.records.map(r => r.code).join('|');
      if (codes !== lastCodes) {
        const prev = lastCodes ? lastCodes.split('|') : null;
        model.records.forEach((r, i) => { if (!prev || prev[i] !== r.code) { if (prev) act.record(r.code, r.sub, r.msg); } });
        lastCodes = codes;
      }
      return model;
    }
    function strip() {
      const m = model, a = m.attention, u = m.unknown, sev = a.length ? (a.some(x => x.sev === 'fault') ? 'fault' : 'attn') : u.length ? 'unknown' : 'ok';
      const head = a.length ? `${a.length} need${a.length === 1 ? 's' : ''} attention: ${a.map(x => x.name).join(', ')}.` : 'Nothing needs attention.';
      const ul = m.unknownLoud, unk = ul.length ? ` Unknown: ${ul.map(x => x.name).join(', ')}.` : (u.length ? ` ${u.length} item${u.length === 1 ? ' is' : 's are'} unknown (see details).` : '');
      let h = `<button class="hs-main" id="hsToggle" aria-expanded="${openRec != null}" aria-controls="hsPanel">${sv(sev)}<span class="grow">${esc(head + unk)}</span>${m.simulated ? '<span class="tg sim">SIMULATED</span>' : ''}<span class="chev">${openRec != null ? '⌃' : '⌄'}</span></button>`;
      if (openRec != null) h += `<div id="hsPanel" class="hs-panel">${m.records.map(r => `<div class="hs-r${openRec === r.sub ? ' open' : ''}"><button class="hs-rb" data-rec="${r.sub}">${sv(r.sev)}<span class="grow"><span class="nm">${esc(r.name)}</span><br>${esc(r.msg)}</span>${r.simulated ? '<span class="tg sim">SIMULATED</span>' : ''}</button>${openRec === r.sub ? `<dl class="hs-d"><dt>Reason</dt><dd>${esc(r.reason)}</dd><dt>Impact</dt><dd>${esc(r.impact)}</dd><dt>Recovery</dt><dd>${esc(r.recovery)}</dd><dt>Action</dt><dd>${esc(r.action)}</dd></dl><button class="hs-ev" data-ev="${r.sub}">${openEv === r.sub ? 'Hide' : 'Show'} technical evidence</button>${openEv === r.sub ? `<pre class="evb">code ${esc(r.code)}\n${esc(r.evidence || '(no counters)')}</pre>` : ''}` : ''}</div>`).join('')}<div class="cap ins" style="padding:8px 4px">Not yet reported by this version: ${esc(m.notYetReported.join(', '))}.</div></div>`;
      return h;
    }
    function tileHtml(it) {
      const t = byId[it.id]; if (!t) return '';
      return `<article class="ht sz-${it.sz}" data-id="${it.id}" tabindex="0" aria-label="${esc(t.title)}"><div class="ht-edit"><button data-mv="-1" aria-label="Move ${esc(t.title)} earlier">◀</button><button data-mv="1" aria-label="Move ${esc(t.title)} later">▶</button><button data-sz aria-label="Resize ${esc(t.title)}">⤢</button><button data-rm aria-label="Remove ${esc(t.title)} from Home">✕</button></div><div class="ht-h"><span>${esc(t.title)}</span>${t.go ? '<span class="chev">›</span>' : ''}</div><div class="ht-b">${safe(t)}</div></article>`;
    }
    function safe(t) { try { return t.render(t); } catch (e) { return `<div class="cap">This tile could not be drawn (${esc(e && e.name || 'error')}). Your data is not affected.</div>`; } }
    function render() {
      refreshModel();
      const items = dash.items(), av = dash.available();
      put(root, `<div class="hs" id="hs">${strip()}</div>
        <div class="hbar"><div class="seg" role="group" aria-label="Detail level">${[['motorist', 'Motorist'], ['insight', 'Insight'], ['engineer', 'Engineer']].map(([k, n]) => `<button data-lvl="${k}" aria-pressed="${D.level() === k}">${n}</button>`).join('')}</div>
        <button id="hLive" class="sbtn live">Live drive ›</button><span class="grow"></span>${editing ? '<button id="hReset" class="sbtn">Reset layout</button>' : ''}<button id="hEdit" class="sbtn${editing ? ' on' : ''}" aria-pressed="${editing}">${editing ? 'Done' : 'Customise'}</button></div>
        ${editing && av.length ? `<div class="hadd"><span class="cap">Add:</span>${av.map(t => `<button class="sbtn" data-add="${t.id}">＋ ${esc(t.title)}</button>`).join('')}</div>` : ''}
        <div class="hgrid${editing ? ' editing' : ''}" id="hgrid">${items.map(tileHtml).join('')}</div>
        ${items.length ? '' : '<div class="cap" style="padding:14px">Every tile has been removed. Recording and warnings carry on regardless. Use Customise to add tiles back.</div>'}
        <div class="cap hfoot">Tiles only show what the app has already recorded. Removing a tile never stops recording or deletes anything.</div>`);
    }
    function tick() {          // cheap refresh while Home is visible: status strip + tile bodies; never while editing (would disturb a drag)
      refreshModel(); const hs = root.querySelector('#hs'); if (hs) put(hs, strip());
      if (editing) return;
      for (const el of root.querySelectorAll('.ht')) { const t = byId[el.dataset.id], b = el.querySelector('.ht-b'); if (t && b) { const h = safe(t); if (b.__h !== h) put(b, h); } }
    }
    // ---- events
    root.addEventListener('click', e => {
      const q = s => e.target.closest(s);
      if (q('#hsToggle')) { openRec = openRec == null ? '' : null; openEv = null; const hs = root.querySelector('#hs'); put(hs, strip()); return; }
      const rb = q('[data-rec]'); if (rb) { openRec = openRec === rb.dataset.rec ? '' : rb.dataset.rec; put(root.querySelector('#hs'), strip()); return; }
      const ev = q('[data-ev]'); if (ev) { openEv = openEv === ev.dataset.ev ? null : ev.dataset.ev; put(root.querySelector('#hs'), strip()); return; }
      const lv = q('button[data-lvl]'); if (lv) { D.setLevel(lv.dataset.lvl); root.querySelectorAll('button[data-lvl]').forEach(b => b.setAttribute('aria-pressed', String(b === lv))); return; }
      if (q('#hLive')) { D.open('drive'); return; }
      if (q('#hEdit')) { editing = !editing; render(); return; }
      if (q('#hReset')) { dash.reset(); render(); return; }
      const ad = q('[data-add]'); if (ad) { dash.add(ad.dataset.add); render(); return; }
      const tile = q('.ht'); if (!tile) return;
      const id = tile.dataset.id;
      if (q('[data-mv]')) { dash.move(id, +q('[data-mv]').dataset.mv); render(); return; }
      if (q('[data-sz]')) { dash.resize(id); render(); return; }
      if (q('[data-rm]')) { dash.remove(id); render(); return; }
      if (!editing && byId[id].go) D.open(byId[id].go);
    });
    root.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.classList && e.target.classList.contains('ht') && !editing) { e.preventDefault(); e.target.click(); } });
    root.addEventListener('pointerdown', e => {      // drag to reorder (edit mode only)
      if (!editing) return; const t = e.target.closest('.ht'); if (!t || e.target.closest('.ht-edit')) return;
      e.preventDefault(); const grid = root.querySelector('#hgrid'), sx = e.clientX, sy = e.clientY; let moved = false; try { t.setPointerCapture(e.pointerId); } catch {}
      const mv = ev => {
        if (!moved && Math.hypot(ev.clientX - sx, ev.clientY - sy) < 7) return; if (!moved) { moved = true; t.classList.add('drag'); }
        t.style.pointerEvents = 'none'; const el = document.elementFromPoint(ev.clientX, ev.clientY); t.style.pointerEvents = '';
        const o = el && el.closest && el.closest('.ht');
        if (o && o !== t && o.parentNode === grid) { const kids = [...grid.children]; if (kids.indexOf(t) < kids.indexOf(o)) o.after(t); else o.before(t); }
        t.style.transform = 'none'; const r = t.getBoundingClientRect(); t.style.transform = `translate(${ev.clientX - (r.left + r.width / 2)}px,${ev.clientY - (r.top + r.height / 2)}px)`;
      };
      const up = () => { t.removeEventListener('pointermove', mv); t.removeEventListener('pointerup', up); t.removeEventListener('pointercancel', up); t.classList.remove('drag'); t.style.transform = '';
        if (moved) { dash.setOrder([...grid.children].map(c => c.dataset.id)); } };
      t.addEventListener('pointermove', mv); t.addEventListener('pointerup', up); t.addEventListener('pointercancel', up);
    });

    // ---- System activity screen (Car > System activity): the persisted history with filter, search and clear
    function mountActivity(el) {
      let sub = 'all', q = '';
      const draw = () => {
        const all = act.list(), subs = ['all', ...new Set(all.map(x => x.sub).filter(Boolean))];
        const f = all.filter(x => (sub === 'all' || x.sub === sub) && (!q || (x.code + ' ' + x.msg).toLowerCase().includes(q.toLowerCase())));
        put(el, `<div class="row1"><input type="search" id="actQ" placeholder="Search activity" value="${esc(q)}" aria-label="Search activity"><select id="actS" aria-label="Subsystem">${subs.map(x => `<option value="${esc(x)}"${x === sub ? ' selected' : ''}>${x === 'all' ? 'All subsystems' : esc(OpStatus.NAME[x] || x)}</option>`).join('')}</select></div>
          <div class="list1" id="actList">${f.length ? f.map(x => `<div class="li1"><span class="num cap">${esc(D.fmt.when(x.t))}</span><span class="grow"><b class="mono">${esc(x.code)}</b>${x.n > 1 ? ` <span class="tg">×${x.n}</span>` : ''}<br>${esc(x.msg)}</span></div>`).join('') : '<div class="cap" style="padding:8px 0">' + (all.length ? 'No matching activity.' : 'Nothing recorded yet. Changes in connection, GPS, recording and saving appear here.') + '</div>'}</div>
          <p class="note">Kept on this device only, included in your complete backup, never uploaded. At most ${act.limits.max} entries and ${act.limits.days} days; repeats are counted. Entries hold codes and standard sentences only: no addresses, device names or locations.</p>
          <button type="button" id="actClear" class="sbtn"${all.length ? '' : ' disabled'}>Clear activity history</button>`);
        const qi = el.querySelector('#actQ'); if (document.activeElement === document.body && qi && q) { qi.focus(); qi.setSelectionRange(q.length, q.length); }
      };
      el.addEventListener('input', e => { if (e.target.id === 'actQ') { q = e.target.value; draw(); const i = el.querySelector('#actQ'); i.focus(); i.setSelectionRange(q.length, q.length); } });
      el.addEventListener('change', e => { if (e.target.id === 'actS') { sub = e.target.value; draw(); } });
      el.addEventListener('click', e => { if (e.target.id === 'actClear' && (D.confirm ? D.confirm('Clear the application activity history on this device? Your journeys, fuel records and settings are not affected.') : true)) { act.clear(); draw(); } });
      return draw;
    }
    return {render, tick, track: refreshModel, put, dash, act, mountActivity, model: () => model, setEditing: v => { editing = !!v; }, TILES};
  }
  return {create, put};
})();
if (typeof module !== 'undefined') module.exports = HomeUI;
