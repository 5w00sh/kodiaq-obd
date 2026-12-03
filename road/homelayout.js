// Kodiaq OBD V1 — dashboard tile registry and persistent preferences (v6.8.0 foundation).
// Pure logic, no DOM. A tile is a VIEW onto data the app already records: adding, removing, resizing or moving a tile changes only
// the stored layout (one small preference). It never starts or stops acquisition and never deletes a record. Operational warnings
// are not tiles: the status strip is always rendered and cannot be removed. Stored layouts are validated on every load so a
// damaged, old or hand-edited value can never break the Home screen.
const HomeLayout = (() => {
  const SIZES = ['s', 'm', 'l', 'w'], VERSION = 1;
  function create({store, key = 'dash', tiles, defaults}) {
    const reg = new Map(tiles.map(t => [t.id, Object.assign({sizes: SIZES.slice(), def: 'm'}, t)]));
    const okSize = (t, sz) => t.sizes.includes(sz);
    const defaultItems = () => defaults.filter(d => reg.has(d.id)).map(d => ({id: d.id, sz: okSize(reg.get(d.id), d.sz) ? d.sz : reg.get(d.id).def}));
    let items = null;
    function sanitize(raw) {
      if (!raw || typeof raw !== 'object' || !Array.isArray(raw.items)) return null;
      const seen = new Set(), out = [];
      for (const x of raw.items) {
        if (!x || typeof x.id !== 'string' || !reg.has(x.id) || seen.has(x.id)) continue;
        seen.add(x.id); const t = reg.get(x.id); out.push({id: x.id, sz: okSize(t, x.sz) ? x.sz : t.def});
      }
      // tiles introduced after the layout was saved are offered once, at the end, unless the user had already removed them
      const known = new Set(Array.isArray(raw.known) ? raw.known : []);
      for (const t of reg.values()) if (t.autoAdd && !known.has(t.id) && !seen.has(t.id)) { out.push({id: t.id, sz: t.def}); }
      return out;
    }
    function load() {
      if (items) return items;
      let raw = null; try { raw = store.get(key, null); } catch { raw = null; }
      items = sanitize(raw) || defaultItems();
      return items;
    }
    function save() { try { store.set(key, {v: VERSION, items: items.map(x => ({id: x.id, sz: x.sz})), known: [...reg.keys()]}); } catch {} }
    const idx = id => load().findIndex(x => x.id === id);
    return {
      tiles: () => [...reg.values()],
      def: id => reg.get(id),
      items: () => load().map(x => ({...x})),
      has: id => idx(id) >= 0,
      available: () => [...reg.values()].filter(t => idx(t.id) < 0),
      move(id, d) { const i = idx(id); if (i < 0) return false; const j = Math.max(0, Math.min(load().length - 1, i + d)); if (i === j) return false; const [x] = items.splice(i, 1); items.splice(j, 0, x); save(); return true; },
      setOrder(ids) { const cur = load(), map = new Map(cur.map(x => [x.id, x])), out = []; for (const id of ids) if (map.has(id)) { out.push(map.get(id)); map.delete(id); } for (const x of map.values()) out.push(x); items = out; save(); return true; },
      resize(id) { const i = idx(id); if (i < 0) return false; const t = reg.get(id), ok = SIZES.filter(s => okSize(t, s)); items[i].sz = ok[(ok.indexOf(items[i].sz) + 1) % ok.length]; save(); return true; },
      remove(id) { const i = idx(id); if (i < 0 || reg.get(id).essential) return false; items.splice(i, 1); save(); return true; },
      add(id) { if (!reg.has(id) || idx(id) >= 0) return false; items.push({id, sz: reg.get(id).def}); save(); return true; },
      reset() { items = defaultItems(); save(); },
    };
  }
  return {create, SIZES, VERSION};
})();
if (typeof module !== 'undefined') module.exports = HomeLayout;
