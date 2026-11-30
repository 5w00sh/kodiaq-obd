# Real-time traffic - provider-independent design (not implemented)

Status 2026-11-30: DESIGN ONLY. Terms, free tiers, prices and coverage below are NOT verified; confirm on each provider's current documentation before building. No credential belongs in this public repo.

## Provider interface (JS contract, to be implemented in `road/traffic.js` behind a backend)
```
TrafficProvider {
  id, licence: {cacheSeconds, attributionText, displayRestrictions}, budget: {perDay, perMinute},
  flow(bbox | polyline)      -> [{edgeRef, speedKmh, freeFlowKmh, confidence, asOf}]
  incidents(bbox)            -> [{id, type: 'accident'|'closure'|'roadworks'|'congestion'|'other', geometry, start, end?, severity, asOf}]
  routeWithTraffic(o, d, opts) -> [{polyline, etaSeconds, delaySeconds, asOf}]   // optional
}
```
All answers carry `asOf` and `source`; stale data is labelled, not hidden. The app logic never imports a vendor SDK; adapters normalise to this shape. A `NullProvider` (no traffic) is the default and must always work.

## Candidates to investigate (verify each)
- **TomTom Traffic** (Flow Segment Data, Incident Details, Routing API with traffic): check free-tier daily quota, caching rules, and whether data may be shown on a non-TomTom map.
- **HERE** (Traffic API v7, Routing v8): check freemium limits and storage/caching terms.
- **Google Routes API** (traffic-aware routing): usually restricts caching, requires display on Google maps and bills per request - likely incompatible with an OSM-based UI; assess the terms before any use.
- **National Highways** (strategic road network: motorways and trunk A-roads only): open data feeds (e.g. DATEX II events/roadworks, WebTRIS sensor flows) under open licences; coverage excludes local roads. Likely the lowest-cost, privacy-friendly source for incidents/closures on the SRN; verify endpoints, registration and update cadence.

## Optional self-hosted backend - proposal only
A small authenticated proxy service holds credentials in a root-only env file (mode 600, never printed or logged), caches responses within licence limits, enforces per-provider request budgets, quantises/coarsens queries (bounding boxes, not exact trip points) and exposes only the normalised interface to the PWA. This is a *proposal*: the owner decides whether to host it; no service, firewall rule or network route is added without approval.

## Request budget and privacy
Budget per provider per day and per minute, shared across users/devices; degrade to cached then to no-traffic. Send the least location detail that works; no vehicle identifiers; no keys to the browser. Log counts, never coordinates. Offline: last cached flow only, labelled with its age.

## Traffic-aware rerouting
Reroute only when predicted saving exceeds a threshold *and* confidence is adequate, rate-limited, and never by surprise: announce by voice/banner. Closures on the current route are hard triggers.
