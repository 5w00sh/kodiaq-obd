// Kodiaq OBD V1 — application activity history (v6.8.0 milestone 5). A small, private, local record of what the app itself did and why:
// connection and recording transitions, saving problems. One preference key (KP + 'activity'), therefore part of every complete backup with no schema change.
// Bounded twice: at most `max` entries AND nothing older than `days`. Repeats of the newest event are counted, not repeated. Entries hold a stable code, a subsystem and the
// catalogue sentence only: never an address, a device name, a coordinate or a reading. Pure logic (injected store and clock), Node-tested.
const Activity = (() => {
  const SAFE = /([0-9A-F]{2}:){5}[0-9A-F]{2}|\b-?\d{1,3}\.\d{4,}\s*,\s*-?\d{1,3}\.\d{4,}\b/i;
  function create({store, now = () => Date.now(), key = 'activity', max = 200, days = 90}) {
    let list = null;
    const keep = x => x && typeof x.t === 'string' && typeof x.code === 'string' && typeof x.msg === 'string' && Number.isFinite(Date.parse(x.t));
    function prune() {
      const cut = now() - days * 864e5;
      list = list.filter(x => Date.parse(x.t) >= cut).slice(0, max);
    }
    function load() {
      if (list) return list;
      let raw = null; try { raw = store.get(key, null); } catch { raw = null; }
      list = Array.isArray(raw && raw.items) ? raw.items.filter(keep).map(x => ({t: x.t, code: String(x.code).slice(0, 60), sub: String(x.sub || '').slice(0, 30), msg: String(x.msg).slice(0, 240), n: Math.max(1, Math.min(9999, x.n | 0 || 1))})) : [];
      list.sort((a, b) => Date.parse(b.t) - Date.parse(a.t)); prune();
      return list;
    }
    function save() { try { store.set(key, {v: 1, items: list}); } catch {} }
    return {
      record(code, sub, msg) {
        load(); const t = new Date(now()).toISOString(); msg = String(msg || '');
        if (SAFE.test(msg)) msg = '(text withheld: it looked like an address or a location)';
        if (list[0] && list[0].code === code) { list[0].n = Math.min(9999, list[0].n + 1); list[0].t = t; }
        else list.unshift({t, code, sub: sub || '', msg: msg.slice(0, 240), n: 1});
        prune(); save();
      },
      list: () => load().map(x => ({...x})),
      clear() { list = []; save(); },
      prune() { load(); prune(); save(); },
      limits: {max, days},
    };
  }
  return {create};
})();
if (typeof module !== 'undefined') module.exports = Activity;
