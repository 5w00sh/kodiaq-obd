# Pending

## v6.1.7 (done, tick-list)
- [x] Auto-start GPS + Road mapping (persisted, permission in the Connect tap, denial keeps setting on)
- [x] 15:01 "Road mapping OFF" bug: no code path found; hardened (intent log, cookie backup, persist()) - watch `kobd_roadMapLog` if it happens again
- [x] `touched` flag on road rows (CSV/JSON/map); Stage 3 must exclude them
- [x] Export: mountNoise, units, schema 2
- [x] Speed tile: fullscreen button vs roundel overlap + layout test
- [x] Map: lookup by time overlap, "View on map", live trip, Leaflet error message, sw precache

## Open
- [ ] Confirm on the Pixel after deploying v6.1.7: Road mapping stays on after an update.

## 6.8.0-dev.2 - 5 Dec 2026 real-data investigation (owner-approved plan, in this order)
- [x] Step 0 diagnostic build: Car tab "Motion sensor" line (listener attached y/n + why not, events/s, null events/s, seconds since the last event, loop-sync age) and every attach/detach/silence/resume of the devicemotion listener in the Log tab and `kobd_motionLog` (last 40). Observation only, no behaviour change. `tests/test_motion_diag.py`.
- [x] OWNER: 10-minute bench test DONE (5 Dec 2026, 18:20-18:30, Pixel, localhost `?sim=1`, Road mapping ON, 6.8.0-dev.2 diagnostics): 60 events/s throughout, 39,406 events, 0 null, 1 attach, 0 detaches, 625 rows. The only app switch was 18:20:04 to 18:20:12, before the timed window (logged correctly). From 18:20:12 to 18:29:42 (9.5 min) the phone was untouched, with no silence or focus entries; an incoming SMS in that window did not take focus. Result: the listener is healthy at rest, so the road-gap cause needs a real drive (6.7.5-diag.2). Evidence class: bench/simulator, not a drive.
- [ ] Fix 1 road gap: gap markers with reasons, flagged 1 Hz backfill rows (roughness skips them), drop stale accumulators > 2 s, wake-lock re-request, status line, first-row time as the start (rr id is the row-CREATION time, not the row time).
- [ ] Fix 2 regen: settle at the next 8B reading; store the trigger % at regen start (and last).
- [ ] Fix 3 small: PID 7A signed decode (verify J1979 first); units: analytics.js:113 "km/h", dashboard.js:329 "about 80 m"; sweep every analysed road/journey screen for imperial (mph, miles, yards). Exports stay raw km/h.
- [ ] Fix 4 monitors: ATH1 to pick the engine ECU reply, store raw bytes, "rescan" on an inconsistent reply, never "MOT-ready" on a doubtful read.
- [ ] Fix 5 roadName: refetch old-format OSM tiles (no name slot), use the RoadNames matcher.
- [ ] Fuel "missing": `fuel: "missing"`, "no fuel data" in the UI, excluded from sums, retry the 0x40 support block with a log line. (The "0 mpg" itself was an outside script; no screen shows it.)
- [ ] Battery: investigated, report only (see the 5 Dec report). Pending decisions: label ATRV vs PID 42 in the UI, fast ATRV burst armed BEFORE the start, discard n=1 or > 12.5 V crank captures.

## Bugs found 5 Dec 2026 (bench)
- [ ] BUG: no usable mobile entry point to simulation mode. On the Pixel the version row (5 taps) is not reachable in the mobile layout, and in Chrome desktop mode the 5 taps trigger double-tap zoom. Needs a reachable, deliberate unlock (e.g. long-press, or a Car tab > About row) with `touch-action: manipulation` on the tap target; keep it hidden from normal use.
- [ ] REMOVE BEFORE RELEASE: the dev-only `?sim=1` line at the top of the first script in `index.html` (localhost/127.0.0.1 only, marked "DEV BENCH ONLY"). Uncommitted; do not commit it to a release.

## 6.8.0 RELEASE BLOCKERS (owner, 5 Dec 2026)
- [ ] BLOCKER: private proximity audit not run. The private proximity points file (outside the repo) is missing, so `tools/privacy_audit.py` reports "proximity: skipped" and `tools/release_gate.py` reports INCOMPLETE. 6.8.0 must not be released until that file exists (built from a real full backup with `tools/make_private_points.py`, kept outside every repo and cloud folder) and the audit reports proximity as run and passed. Skipped is never a pass.
- Note: `--authors` with no range checks the whole history and fails on 62 older commits already public with non-noreply emails (no rewrite without owner approval); release checks use `--authors <range>`.
