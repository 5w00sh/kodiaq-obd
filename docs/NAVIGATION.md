# Intelligent navigation and road economics - design (not implemented)

Status 2026-11-30: DESIGN ONLY. Nothing here is built. Blocked behind council reporting and a validated fuel model (MASTER_SPEC section 4 and 8).
Licence/limit statements below are from general knowledge and MUST be re-checked on each project's current page before adoption; none is a verified quote.

## Goal and honesty rule
Answer one question with evidence: can a longer route on smoother, less congested roads use less fuel and cost less than a shorter one? Present it as a *prediction with an interval*, compare it to OBD-measured fuel afterwards, and **abstain** when the vehicle model has not been validated on held-out journeys. Never present reranked alternatives as "globally optimal".

## Routing engine options (OSM-based)
| Engine | Licence (verify) | Fit for this project | Concern |
|---|---|---|---|
| Valhalla | MIT | Tile graph, turn-by-turn manoeuvres, alternates, map matching (`trace_attributes` returns OSM edge/way ids), elevation along route, dynamic costing | More moving parts; self-host needs a regional extract + tiles |
| GraphHopper | Apache-2.0 core | `custom_model` lets a request penalise edges by an attribute: closest match to "smoothness penalty" | Flexible-mode memory use on a Pi 5; some features are commercial |
| OSRM | BSD-2 | Fastest; alternatives; simple | Profiles are compiled in (Lua): no per-request custom penalty; traffic only via speed-file updates |
| OpenRouteService | GPL-3 server | Rich profiles | Heavier; public API has quotas |
Public demo servers (OSRM demo, FOSSGIS Valhalla) have usage policies against app-scale use and would receive the user's origin/destination: **not** for production.

**Recommendation (evidence-gated: benchmark the graph's memory before choosing hosting):** an optional self-hosted engine (Valhalla or GraphHopper) with a regional OSM extract, graphs built off the serving machine, reached by the PWA over a private network. Phase 1 uses request-time alternatives (`alternates`) and **reranks them** with our per-segment scores, labelled "reranked alternatives". Phase 2 only: true edge-penalty routing.

## The hard part: our segments are not OSM edges
`road/analytics.js` bins GPS traces into direction-aware 80 m Web-Mercator stations (stable IDs in the `segments` store). Valhalla/GraphHopper work on OSM edges. A bridging table `{segmentId -> [osmWayId, direction, fraction]}` is needed, produced by map matching our recorded traces with the engine's trace API. Until that exists, a candidate route's quality is estimated by projecting the route polyline onto our segments (<= 7 m lateral tolerance, same rule as `match()`), with **unknown roads reported as unknown** (neither good nor bad) and a coverage %.

## Route comparison output
Per route: time, distance, predicted fuel (L, with 80% interval), cost (user-entered price, UK gallon conversion for mpg), tailpipe CO2 (documented factor, labelled), road-quality summary (mean score, % surveyed, worst sections, recurring impacts, confidence), traffic delay (if a provider is configured). Show "insufficient evidence" instead of a number when the fuel model abstains.

## Fuel prediction dependencies (stage 7, must land first)
OBD PID 5E fuel rate (L/h; or a labelled estimate), speed, rpm, accel, gradient (GPS altitude; engine-side elevation if routed), cold start, DPF regen flag, weather, load. Model per vehicle; validate on held-out days; report n, interval, error, model version; abstain when n or error is outside gates. Rough-road excess fuel only if matched repeated segments support it. Research priors (e.g. pavement-roughness vehicle-operating-cost literature such as NCHRP Report 720 and HDM-4 models - locate and read before citing) are labelled priors, never "measured Kodiaq savings".

## Search, guidance, rerouting
- Destination/postcode search needs a geocoder. Options: postcodes.io-style UK postcode lookup, Nominatim (public instance: low rate, no autocomplete, attribution, no bulk), or self-hosted. Every lookup discloses text to a third party: user-initiated, parked-only, cached, budgeted.
- Turn-by-turn from engine manoeuvres; progress via GPS snapped to the route. Reroute only when off-route > N m for > T s (hysteresis) and within a request budget.
- Voice: Web Speech `speechSynthesis` (offline voice availability varies by device; test on the Pixel).
- Interaction lock: destination entry, route choice and settings disabled while a vehicle session is live (same rule as reporting). Voice and glanceable banners only while moving.
- Offline: no routing without a reachable engine; fall back to showing the last route polyline and saying so. Never draw a straight line as a navigable route.

## Privacy and secrets
Positions go only to the user's own backend. No third-party routing/traffic key in the repo (public). See TRAFFIC.md.
