# Kodiaq OBD roadmap

## v6.0.6 (deferred fixes from real logs)
> Status: these four items were already implemented and pushed inside v6.0.5 (commits b6c1e7f, 04a3bae). Kept here as the record; nothing left to build.
- Decode (label "experimental"): 9B "3f 80 2c 3a" AdBlue (tank temp C-40, level D*100/255) shown on Car tab; A4 gear; 77 charge-air temps (B-40, C-40); 67 coolant sensor (B-40); A2 fuel mg/stroke (/32).
- Health scan: if engine already running, note "Connect before starting the engine for a battery reading".
- Merge engine restarts within 10 min into the same trip (log the stop).
- Ignore ATRV samples within 10 s of engine start for learning/alerts; record them as "crank voltage" (battery-health data).

## Stage 2 – Phone GPS (v6.1.0) — DONE (rebased onto v6.0.5, shipped)
- As per original brief: GPS vs OBD speed (speedo error), altitude + smoothed gradient (feature in expected-mpg model), simplified route per trip (on-device), OSM maxspeed via Overpass cached ("OSM limit, may be wrong", roundel + % over limit), Open-Meteo weather at trip start (temp, wind, rain) into the mpg model.
- Degrade gracefully with no GPS / no data; GPS only while connected; keep kobd_loc fresh for auto theme; range tile + speed-limit roundel must fit at 360x760; mock GPS (hill, limit change, dropout) in tests.
- Commit locally after each sub-feature.

## Stage 2.5 – On-device simulator (v6.1.1) — DONE
- Hidden dev menu (tap version 5×): "Simulated car" connection using tests/mock-adapter.js logic bundled into the app, so the REAL code path runs (parsing, 2 ECUs, ISO-TP, scans, trips, learning, DPF).
- Scenarios: cold-start school run, motorway, DPF regen, hot coolant, low fuel, refuel, engine stop/restart, adapter asleep, weak battery.
- Replay: load a real CSV log (incl. GPS if present) and play back at 1×/10×/60× through the same pipeline; simulated GPS along the route.
- Sim data isolated (separate kobd_sim_ keys), never mixed with real trips/learning; cleared on leaving sim mode; clear "SIMULATION" banner.

## v6.1.4 – Over-limit highlight — DONE
- Speed tile: steady red ring + faint tint when OBD speed > OSM limit + tolerance (amber between limit and limit + tolerance). Tolerance: +2 mph (default) / 10% + 2 mph / exact. Red after 2 s, clears 1 mph under. Only with a known limit and GPS accuracy <= 20 m. No flashing, no sound.

## v6.1.5 – Road data recorder — DONE
- Car tab "Road mapping" (per device, default OFF): DeviceMotion -> 1 Hz rows (accel RMS/pp/jerk, gyro RMS, gravity, GPS, OBD speed, rpm) per trip in IndexedDB, ~50 MB cap with oldest-trip eviction, 30 s mount-noise sample at idle, CSV + JSON export with a GPS warning. Records only: no analysis.

## v6.1.6 – Raw road overlay map (uncalibrated) — DONE
- Vendored Leaflet 1.9.4 (`vendor/`, no CDN). OSM tiles when online with attribution (light use: visible tiles only, no preloading, never cached); offline fallback draws the route outline on a blank map. Style tab → tap a trip → map of its route. Layers: speed / roughness (raw accel RMS, green→red, labelled "uncalibrated – speed bumps not excluded"). Tap a point: time, speed, raw values. Fits and stays readable at 360x760 and 412x915.

## v6.1.7 – Auto-start, touched flag, export + map fixes — DONE
- Road mapping/GPS stay on across restarts and start on Connect (motion permission requested in the tap; a denial keeps the setting on and shows "waiting for motion permission"). `touched` per 1 Hz row (taps +-2 s, hidden/blur). Export schema 2 with units + mountNoise. Fullscreen button moved off the speed-limit roundel. Map finds road rows by time overlap; "View on map" in the Car tab.

## Stage 3 – Motion sensors + Road condition map (v6.2.0)
- Note: Stage 3 REPROCESSES the rows recorded since v6.1.5 (1 Hz aggregates in IndexedDB + the mount-noise samples): calibration, eIRI, pothole detection, speed-bump exclusion and the council report all run over stored data. It builds on the v6.1.6 map (same Leaflet view; segments coloured by eIRI instead of raw accel RMS).
- Per-device setting "Road mapping" default OFF; only on for the Pixel 10 Pro XL in a Spigen Cryomax MagFit Qi2 vent mount (Peltier fan). Devices are independent, no syncing.
- G-forces (long/lat), harsh cornering, braking in g → eco score.
- Learning/calibration: first 3 drives "calibrating" (show progress, map marked low-confidence). Continuous gravity estimation for orientation; learn mount noise floor at idle (incl. fan); learn the vent mount's resonance (FFT) and attenuate; road band ~0.5–20 Hz; normalise via repeat passes; auto re-learn if noise/resonance shifts. Warn if the mount looks loose.
- Road score: estimated IRI (eIRI, m/km) per ~25–100 m segment, speed-normalised (OBD speed), RoadLab-style, labelled "estimated". Bands <1.5 excellent, 1.5–2.7 good, 2.7–4 fair, 4–6 poor, >6 very poor; also UK-style green/amber/red. Per-road/route score (distance-weighted eIRI + pothole count), worst/best roads list, history per pass to show deterioration.
- Potholes: Pothole Patrol-style speed-normalised spike detection, confirmed across passes (Street Bump-style aggregation, confidence per segment), severity, date first seen.
- Exclude speed bumps: OBD slowdown <20 mph before + re-acceleration after; long symmetric waveform vs short sharp drop; gyro roll (both wheels = little roll); OSM traffic_calming tags nearby; consistent signature each pass; user can tag "speed bump – ignore" (remembered by location). Bumps = own layer, excluded from scores and reports.
- Map overlay: OSM street map, switchable layers (roughness, potholes, bumps, later mpg/speed limits), tap segment for details; offline fallback draws routes on blank canvas. Vendor any map library (no CDNs).
- "Report to council": builds report (date, lat/lon, severity, eIRI, map link), opens share sheet/email with CSV + GeoJSON. User reviews and sends; never auto-send. GeoJSON export for Google My Maps.
- **Stage 3 must skip rows with `touched = true`** (screen taps / page hidden) in roughness (eIRI) and pothole scoring.
- Mock motion + GPS in tests (smooth road, rough road, pothole, speed bump, loose mount).

## Stage 4 – Data
- Export all (JSON via share sheet), Import (restore/other device), all trips CSV, roughness/pothole GeoJSON; warn exports include GPS.

## Real-data audit backlog (2 Dec 2026) - input for the next phases, none of it is in v6.7.3
A local audit of a real private v6.7.2 export (kept OUTSIDE this repo; only aggregate findings are recorded here) gave these priorities. Method for every item: validate privately on real data, publish only synthetic fixtures, never delete or alter original recordings.
1. **Export metadata must describe the exported rows.** The journey header `n` is the recorded count and is not recomputed after privacy-zone filtering: in the audit 27 of 33 journeys claimed more rows than were exported (about 6 % in total), almost all of it departures/arrivals trimmed at the private place (the leading and trailing seconds explain about 90 %). Not data loss and not release-blocking. TODO: write `n` (and start/end) of the exported rows plus a separate `recorded` count; add a regression test with a synthetic zone.
2. **Journey continuity and gap reasons.** 31 gaps over 2 s inside journeys (longest > 1 h), 13 stationary with matching positions either side, 18 with no GPS either side. Verified in code: live fuel/distance integration skips intervals over about 10 s, road analytics restarts its anchor after 6 s, the map does not join rows more than 20 s or 500 m apart, so nothing is integrated across unobserved time. Gap: the recorder cannot say WHY a gap happened (engine off, OBD loss, screen off, Android suspend, GPS loss). TODO: write a gap marker row with a reason, show gaps in the journey summary, test pause/resume per cause with the simulator.
3. **Missing versus zero.** Distinguish absent values from genuine zeros in export and analytics (rows without full GPS, without OBD speed, GPS accuracy worse than 20 m, few sensor samples, legacy rows without a `touched` flag); report coverage per journey; never let missing speed or fuel samples bias a consumption figure.
4. **Adaptive vibration baseline.** Stationary, unflagged rows show vRms rising with RPM (median about 0.07 at 700-899 rpm, 0.09 at 900-1,099, 0.13 at 1,100-1,499 m/s2). Build a baseline per RPM band, engine temperature, mount orientation and sensor quality from those rows plus the mount-noise recordings; keep a short-term and a long-term profile; the long-term profile must not absorb gradual change (no auto-learning-away of mechanical deterioration); keep raw data; no mechanical diagnoses.
5. **Road intelligence.** Median moving vRms is not flat by speed (about 0.36 at 5-19 km/h, 0.77 at 20-39, 0.79 at 40-59, 0.77 at 60-79, 0.70 at 80-109 m/s2): study speed-normalised scoring with repeated independent observations, directional segments and confidence; study the waveform-bearing rows (a small fraction of all rows) for event classification, never calling every spike a pothole; road names are present on only a small share of rows: study retrospective name enrichment without weakening privacy (tile-level requests only, consent as today).
6. **Fuel intelligence on top of the v6.7.3 ledger.** The audit's fuel samples come from PID 015E with the multiplier at 1.000 and cover only part of the distance driven: they are NOT a tank measurement. TODO: keep measured (raw OBD), estimated and calibrated figures separate; compute consumption only over intervals where both speed and fuel were observed; feed confirmed full-to-full tanks (ledger periods) into the calibration and show how much of each tank the OBD data covered.
7. **Privacy verification.** The export reported one private place excluded. TODO: prove with synthetic zones that filtering is consistent across GPS rows, journey metadata, raw waveform windows, timestamps, derived road segments and mount-noise records (the last only where it carries a location or a time that identifies a place).

**Acceptance criteria for items 1 and 2 (owner, 2 Dec 2026):** (a) after privacy filtering, the exported journey count, row count and time boundaries (start, end, duration) are RECOMPUTED from the exported rows; (b) the original recorded count is kept as a separate field (`recorded`) so the two are never confused; (c) the reason for an interruption is recorded where it can be detected (engine off, OBD disconnect, screen off, app suspended, GPS lost); (d) regression tests with synthetic data and a synthetic private zone prove that distance, fuel and map paths never bridge an excluded or unobserved interval. All four are backlog items unless an investigation finds a release-blocking defect.

## Roadmap only (owner, 5 Dec 2026; do not build yet)
- **Repeat-segment comparison.** Automatically match repeat passes of the same stretch (for example one motorway section between two junctions, both directions) and compare roughness by direction and over time, speed-matched. Builds on the stable segment ids and speed-normalised scoring of Stage 3; gap/backfill rows (fix 1) and `touched` rows must be excluded.
- **KOD-TRIP-001 - Long-trip readiness (target August 2027; roadmap only, no code).** Scenario: Bristol to Kraków, about 1,100 miles each way, overnight stops, Eurotunnel or ferry, fuel bought in EUR and PLN. Needs:
  1. Background recording (**KOD-NATIVE-001**: background recording through a native foreground service, so recording and the adapter link survive the screen off and the app in the background; the full proposal is kept in private notes outside this repo).
  2. Self-waking adapter: reconnect to the OBD adapter without the app in the foreground, after engine-off and after overnight sleep.
  3. Storage cap review: the road-data cap is 50 MB (`o.CAP`); the oldest trip goes first, so a round trip could push out the outbound leg. Check the real MB per hour first, then decide the cap and the eviction rule (never evict a trip from a still-open long trip). Note the code archives the evicted trip (v6.2.0) while the Settings note still says "deleted first": reconcile the wording. The journey archive itself has no cap, so the real limit on a long trip is the browser quota. Add a `navigator.storage.estimate()` pre-check with an early warning (for example below 20% free or under 500 MB), and a pre-trip "back up and free space" prompt.
  4. Multi-currency fuel: EUR/PLN fills in the ledger, rate and its date stored with each fill, no silent conversion (see docs/INTERNATIONALISATION_AND_CURRENCY.md).
  5. Trip-merge rules across overnight stops: the merge window is 10 min (`TRIP_MERGE_MS`) and a stop is logged after 30 s (`TRIP_STOP_MS`), so an overnight stop saves a separate trip. Decide whether to link trips into a named multi-day journey (manual or rule-based) without widening the 10 min merge window.
  6. Android Auto focus test: audio focus, screen and notification behaviour while recording, on the Pixel.
  7. Phone heat and power: sustained GPS + motion sensors on a charger in a hot cabin; measure temperature, battery drain and throttling over a 10 h day.

## Parked ideas (don't build unless asked)
- Climate/A-C cost test; Service & parts log with baseline resets + DVSA MOT history; live mirroring to a second screen.
