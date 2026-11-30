// Global display units (shared V1/V2, pure, no DOM). CANONICAL UNITS ARE METRIC everywhere (storage, analytics, exports, CSV): km, km/h, L/100 km, GBP/km, m, degC.
// This module converts ONLY for display (and parses user input back to canonical). It never touches stored data.
// Imperial means UK imperial: miles, mph, UK MPG (imperial gallon = 4.54609 L, never the US gallon), GBP/mile, feet. Temperature is degC in both.
const Units = (() => {
  const KM_PER_MILE = 1.609344, M_PER_FT = 0.3048, L_PER_UK_GALLON = 4.54609;
  const LKM_TO_MPG = 100 * L_PER_UK_GALLON / KM_PER_MILE;              // = 282.4809...: UK mpg = LKM_TO_MPG / (L per 100 km)
  const MODES = ['imperial', 'metric'];                                 // imperial first: it is the app's existing (and default) behaviour
  let current = 'imperial', adapter = null; const listeners = new Set();
  const ok = m => MODES.includes(m);
  const mode = () => current;
  function init(a) { adapter = a || null; let v; try { v = adapter && adapter.get ? adapter.get() : null; } catch { v = null; } current = ok(v) ? v : 'imperial'; return current; }
  function setMode(m) { if (!ok(m)) throw Error('Unknown units: ' + m); if (m === current) return current; current = m; try { adapter && adapter.set && adapter.set(m); } catch {} for (const f of listeners) { try { f(m); } catch {} } return current; }
  const onChange = f => { listeners.add(f); return () => listeners.delete(f); };
  const M = m => ok(m) ? m : current, imp = m => M(m) === 'imperial';
  // canonical -> display numbers
  const distance = (km, m) => km == null ? null : imp(m) ? km / KM_PER_MILE : km;
  const speed = (kmh, m) => kmh == null ? null : imp(m) ? kmh / KM_PER_MILE : kmh;
  const elevation = (metres, m) => metres == null ? null : imp(m) ? metres / M_PER_FT : metres;
  const economy = (lPer100, m) => lPer100 == null || !(lPer100 > 0) ? null : imp(m) ? LKM_TO_MPG / lPer100 : lPer100;          // higher mpg is better; lower L/100 km is better
  const costPerDistance = (gbpPerKm, m) => gbpPerKm == null ? null : imp(m) ? gbpPerKm * KM_PER_MILE : gbpPerKm;
  // display -> canonical (for settings / typed values)
  const toKm = (v, m) => imp(m) ? v * KM_PER_MILE : v, toKmh = (v, m) => imp(m) ? v * KM_PER_MILE : v, toMetres = (v, m) => imp(m) ? v * M_PER_FT : v;
  const toLPer100 = (v, m) => imp(m) ? LKM_TO_MPG / v : v, toGbpPerKm = (v, m) => imp(m) ? v / KM_PER_MILE : v;
  const label = {distance: m => imp(m) ? 'mi' : 'km', speed: m => imp(m) ? 'mph' : 'km/h', economy: m => imp(m) ? 'mpg' : 'L/100 km', cost: m => imp(m) ? '/mile' : '/km', elevation: m => imp(m) ? 'ft' : 'm', temperature: () => '°C'};
  const num = (v, dp) => v == null || !Number.isFinite(v) ? '–' : v.toFixed(dp);
  const fmt = {
    distance: (km, o = {}) => num(distance(km, o.mode), o.dp ?? 1) + ' ' + label.distance(o.mode),
    speed: (kmh, o = {}) => num(speed(kmh, o.mode), o.dp ?? 0) + ' ' + label.speed(o.mode),
    economy: (lPer100, o = {}) => num(economy(lPer100, o.mode), o.dp ?? 1) + ' ' + label.economy(o.mode),
    elevation: (metres, o = {}) => num(elevation(metres, o.mode), o.dp ?? 0) + ' ' + label.elevation(o.mode),
    temperature: (c, o = {}) => num(c, o.dp ?? 0) + ' °C',
    cost: (gbpPerKm, o = {}) => gbpPerKm == null ? '–' : '£' + num(costPerDistance(gbpPerKm, o.mode), o.dp ?? 2) + label.cost(o.mode),
    // short distances (road sections): metres / feet, switching to km / miles when large
    shortDistance: (metres, o = {}) => { if (metres == null) return '–'; const m = M(o.mode);
      if (m === 'metric') return metres < 1000 ? Math.round(metres) + ' m' : (metres / 1000).toFixed(o.dp ?? 1) + ' km';
      const ft = metres / M_PER_FT; return ft < 1000 ? Math.round(ft) + ' ft' : (metres / 1000 / KM_PER_MILE).toFixed(o.dp ?? 2) + ' mi'; },
  };
  return {KM_PER_MILE, M_PER_FT, L_PER_UK_GALLON, LKM_TO_MPG, MODES, mode, setMode, init, onChange, distance, speed, elevation, economy, costPerDistance, toKm, toKmh, toMetres, toLPer100, toGbpPerKm, label, fmt};
})();
if (typeof module !== 'undefined') module.exports = Units;
