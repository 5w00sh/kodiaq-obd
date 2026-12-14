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

## 6.7.5-diag state (5 Dec 2026, written before a context compaction)
Branch `release/v6.7.5-diag` = production 6.7.4 (`origin/main`, tag `production-6.7.4` local only until pushed) + observation-only diagnostics. NOT deployed; deploy only when the gate is fully green and the owner says "deploy".

### Done
- diag.1 (`bc057ae`): Car tab "Motion sensor" line; log of devicemotion listener attach/detach/silence/resume, Web Serial tap/chooser/open/ready/stop/errors/port events, page visibility/focus/freeze/resume, wake lock, geolocation/accelerometer/gyroscope permission state. Log tab + `kobd_motionLog`.
- diag.2: engine running/off transitions with the rpm reading and the rule (rpm>300 / rpm<=300 / no reading counts as off) and trip state; adapter trouble replies (NO DATA, CAN ERROR, STOPPED, BUS INIT, UNABLE TO CONNECT, ?, SEARCHING, timeouts) one line per kind per minute with a suppressed count; one-line adapter init summary; main-loop poll rate while the engine is off (after 15 s, 60 s, then every 5 min). Log cap 300 entries (about 25-35 KB in localStorage). No behaviour change.
- Cache name `kodiaq-obd-v40` (v33/v34 were used by unreleased dev lines; production is v32). The 6.8.0 release must use v41 or higher.
- Bench result (localhost simulator, 10 min, screen on): 60 events/s, 0 null, no silence while visible and focused. The listener is fine at rest; the morning loss needs a real-drive trigger.

### Running / still to do before deploy
- [x] `tools/release_gate.py --base origin/main --full` on 4ec05b2, 6 Dec 2026: 31 passed, 0 failed, 1 incomplete (the accepted private-points proximity check, KODIAQ_PRIVATE_POINTS not set); Imperial and Metric suites, rehearsal and privacy audit (20 private terms loaded) all PASS; exit 2 = INCOMPLETE as expected, not a pass of the proximity check. Log (gate output; per-test run.sh output is summarised there, not captured line by line): `~/kodiaq-gate-logs/release-gate-v6.7.5-diag.2-4ec05b2-2026-12-06.log`. Not deployed: waits for the owner's "deploy".
- [ ] Owner says "deploy"; then push `release/v6.7.5-diag` to `main` and push tag `production-6.7.4`; confirm the live site serves 6.7.5-diag.2 and cache v40.

### Test and tooling changes made only to keep the gate green (each is a consequence of the new diagnostic key `kobd_motionLog`, written on page load and while connected)
- `tests/test_sim.py`: the "real storage unchanged after simulation" snapshot ignores `kobd_motionLog`.
- `tools/verify_deploy.py`: the strict "keys an update may add" allow-list includes `kobd_motionLog`.
- `tests/run.sh`: runs the new `tests/test_motion_diag.py`.

### Open decisions
- iCar2 button wake: documented (the BT3.0 quick start guide: sleeps after 30 min engine-off, "push wake up button"), but "wakes ONLY by the button" is not established by documentation, and other iCar2 variants document wake on ignition. Observed on this car: no auto-wake. Decide after the bench wake test (engine off 35 min, ignition on, no button, scan for 2 min; repeat on the iCar Pro 2S if owned). Then reword CLAUDE.md from "ONLY" to the measured result.
- KOD-NATIVE-001 (native background recording): sideload-first approved; the prototype waits for the real drive and fixes 2-5 (road gap, regen settle, 7A/units, monitors, roadName). Adapter choice (iCar2 Classic SPP vs iCar Pro 2S, Bluetooth type unresolved) depends on the bench test.
- Fixes 2-5 and the battery changes are NOT started (see the 6.8.0 branch PENDING.md).

### Next real-drive test (one stop under 30 min, adapter still awake)
1. Install 6.7.5-diag.2 from the live site; Car tab: Road mapping ON; note the version in the Log tab.
2. Connect with the engine off, wait for the "Before start" reading, start the engine, drive about 10 minutes.
3. Park, engine OFF, leave the car for 5-25 minutes (under 30, so the iCar2 stays awake), do NOT press the adapter button, keep the phone in the mount; do not disconnect.
4. Return, start the engine, drive about 10 minutes. Note whether the app returned to "trip running" (and when), or stayed on "engine off".
5. Stop, then copy the Car tab diagnostic line and the Log tab. Check for: `Engine: running -> off` and `off -> running` with rpm and rule, `Adapter:` trouble lines (NO DATA, CAN ERROR, BUS INIT, SEARCHING, timeout) around the restart, `Loop:` poll counts while off, `Motion:` silence/resume, `Page:`/`Wake lock:`/`Serial:` events, and whether any adapter re-init happened (there is none after Connect in this version).
6. Pass = the log lets the loss or the stuck "engine off" be matched to a cause. Do not paste the log anywhere public without checking it for locations.

### Tooling to-do (owner, 5 Dec 2026)
- [ ] `tools/release_gate.py` must save the output of `tests/run.sh`, `tests/run-metric.sh` and `tools/verify_deploy.py` (for example to `tests/out/gate-<time>/*.log`) and print the path and the first failing line, so a gate failure names the test. Today it records only the exit code ("FAIL Imperial suite [exit 1]"), which is why the 5 Dec failure (test_sim "stop/restart", a capped on-screen log) could not be named from the gate log.
- Diagnostic log in the full backup: `kobd_motionLog` is included (RoadStore.backup saves every `kobd_*` key); it holds timestamps and event text, no coordinates.

## 6.7.5-diag.3 (10 Dec 2026): committed locally on release/v6.7.5-diag; NOT pushed, NOT deployed
Background: devicemotion is expected to deliver nothing while the page has no focus (the cause on a real drive is still to be confirmed with the diag.3 log; the owner keeps the earlier observations privately).
- Rows without motion (`motion=unavailable`, `reason=unfocused|hidden|none`), focus state logged once with duration, repeated lines counted, re-attach only when focused, banner, raw support-list replies logged, supported PIDs combined from all ECU replies (was: first reply only).
- Analysis skips rows without motion in `road/storage.js`. `road/csv.js` is unchanged. `road/analytics.js` is NO LONGER identical to V2's (profile model 3 since fix-up 2: outlines keep the true last fix of every path; model 2 in fix-up 1: outlines include gap-row GPS); the hash pin on it was retired with `tests/test_core_parity.cjs`, and `tests/test_golden.cjs` pins the behaviour instead.
- [ ] Real drive with Android Auto on: rows continue, banner shows, log has one loss and one recovery line; read the `PIDs:` lines.
- [ ] A CSV re-imported into Roads keeps gap rows (n = 0) but loses the `motion` and `reason` fields (needs a V1 + V2 change to `road/csv.js`).
- [ ] Release gate: private proximity input still missing; the 6.7.5-diag.2 acceptance covered that build only.
- Re-imported gap rows (CSV without `motion`/`reason`) add no roughness, score, disturbance, event or survey day in V1: `n = 0` is kept and filtered (tests/test_recorder_gaps.py).
- [ ] V2 reading a V1 diag.3 export is NOT verified. Gap rows carry `touched=true`; unless V2 drops `n = 0` rows its model would read them as "Sensor disturbance".
- `tests/test_core_parity.cjs` is RETIRED (F7, V2 is being retired); `tests/test_golden.cjs` still pins the shared algorithms' behaviour. NB: `road/analytics.js` is no longer identical to V2's (profile model 2, F3/F4).
- [ ] `road/storage.js` now diverges from V2's version (V2's was not read or changed).
- `tests/test_sw_isolation.cjs` (kept until V2's Pages deployment is taken down) prints its inputs and counts and exits 3 = INCOMPLETE (never PASS) when the V2 worker is missing, an override or a stand-in; the gate reports that as INCOMPLETE.
- Upgrade rehearsal: `kobd_motionLog` is compared as append-only (old entries survive by time and message, in order; only the 300 cap trims the oldest); every other key stays byte-identical (tools/rehearsal_compare.py).

### diag.3 fix-up (13 Dec 2026): review findings F1-F7 (uncommitted until approved)
- F1 timer stall: a recorded second only carries values RECEIVED by the end of that second (per-key history `readHist`, GPS `fixHist`). After a stall of 3 or more pending seconds (a pause of 3 s or longer between beats; at most 2 pending seconds are written one by one) the skipped seconds are NOT written (a gap in `t`, logged as "recorder stalled"); only the newest second gets a gap row, and its OBD/GPS fields are empty unless something was really received by its end. Why: after a freeze we cannot know what the page saw, and writing the resumption values into earlier seconds would invent data. The regen flag has an age: the car's 8B status counts for 30 s from the moment it was READ (fix-up 2), a learned flag for 5 s.
- Deliberate exception (coolant): coolant keeps a 15 s freshness window (speed, rpm, fuel rate and regen: 5 s). It is a slow PID read about every 5th loop pass and changes over minutes, so 5 s would blank it in most rows. It is still never assigned to a second before it was received.
- F3/F4: route paths (and so trip endpoints for private-place detection) come from every GPS row including gap rows; scoring still excludes them. Profile model 2; cached model-1 profiles are recomputed.
- Accepted known limits (no code change, owner decision 13 Dec 2026):
  - KNOWN-DATE-01: a profile's start/end come from all its rows including gap rows, so a recording whose first row is a gap at 23:59:59 UTC and whose measurements follow on the next day is dated to the earlier day. Cosmetic: the survey date can be one day early.
  - KNOWN-LOG-01: the Car-tab/Log-tab motion lines can appear twice (the in-page log and the diagnostic log both show them).
  - KNOWN-FOCUS-01: `RR.sync()` can attach the motion listener while the page is unfocused after a detach; the listener then simply receives nothing until focus returns.
  - KNOWN-PID-02: supported-PID continuation stops at `01A0` (no `01C0` request), and the supported-PID set accumulates across connections instead of being rebuilt per connection.
  - KNOWN-CSV-01: the CSV gained `motion` and `reason` columns without a schema version bump.
  - KNOWN-UI-01: the Car tab truncates diagnostic messages to 160 characters.
- `tests/test_core_parity.cjs` is retired together with V2. Its V1 pin coverage (sha256 of `road/{analytics,csv,sensors,worker,units,rankings,events,names}.js`) is dropped deliberately: `road/analytics.js` changed in F4 (profile model 2). `tests/test_golden.cjs` still pins the shared algorithms' behaviour.
- DONE in fix-up 2 (G1): `tests/test_sw_isolation.cjs` identifies the real V2 worker by sha256 against `tests/fixtures/v2-sw.js` (the archived worker, itself pinned to sha256 426035d0...). It reads `~/kodiaq-obd-v2/sw.js` while that exists, else the archived copy; anything not byte-identical, or an override, is INCOMPLETE (exit 3).

### diag.3 fix-up 2 (13 Dec 2026): Codex's re-review of a993d5f (uncommitted until approved)
- P1: the outline keeps the TRUE first and last valid GPS fix of every path, so the endpoint zones are centred on the real last fix (a gap tail of 8 fixes no longer leaves fixes 6-8 in the export). Profile model 3; cached model-2 profiles are recomputed.
- P2: `gpsStop()` clears the fix and road-name history: no row for a second after Stop carries a pre-Stop coordinate.
- T1: a reading, fix or road name stamped exactly on a second boundary belongs to the NEXT second (`<`, not `<=`); the road name is kept with its time (`roadAt`) instead of being read when the row is written.
- T2: more than 2 pending seconds (a pause of 3 s or more between beats) is a stall; this now matches the text above.
- T3: the regen flag from the car's 8B status is stamped with the time of that reading (30 s), however late it is evaluated.
- G1/G2/G3: isolation identity by sha256 (see above); `tests/run.sh` carries on after an INCOMPLETE suite and ends with exit 3, which `tools/release_gate.py` reports as INCOMPLETE (a failure still wins); the gate fails when `docs/SBOM.json` is dated before the commit being gated (regenerate with `--update-sbom` after a day change). Rules live in `tools/gate_logic.py`, tested by `tests/test_gate_logic.py`.
- C1: the rehearsal comparator rejects a repeated entry whose `last` time moves backwards.
- ACCEPTED LIMIT (accepted by the owner, 13 Dec 2026; conservative): the comparator rejects 300 genuinely NEW diagnostic-log appends that evict every old entry (it cannot tell them from a replaced log); a rehearsal that adds 300 or more lines in one step needs a manual look. Tested as an accepted limit in `tests/test_rehearsal_compare.py`.
- ACCEPTED LIMIT: a recording stalled for 3 s or more loses those seconds (a gap in `t`), and the first rows after Stop (up to 5 s of backlog) have no GPS: both are deliberate, nothing is invented.
- Tests strengthened: the freeze test now compares every exported coordinate, speed and rpm with the newest reading received before the end of its second (the 25 s guard that was always true is gone).

## diag.3 fix-up 3 (13 Dec 2026, Codex re-review of fe337a9)
- F1 (privacy on upgrade): `exportTrips` first calls `RoadDashboard.refreshZones()`, which rebuilds the private places from the CURRENT profile model's endpoints (profiles of an older model are recomputed on the way). The first export after an upgrade therefore no longer uses places saved by the previous version, and Roads need not be opened. `refresh()` was split into `assemble()` + the rendering; the Roads view is unchanged (same sections, zones, map). If the refresh fails the saved places are used and the Log says so.
- F2: stopping `tests/run.sh` early with `KOBD_STOP_AFTER` always ends with exit 3 (INCOMPLETE), and `tools/release_gate.py` removes that variable from every child environment.
- F3: a newer 8B reply that withdraws status support (flag null) is recorded as 0, so regen no longer survives from an earlier affirmative reading.
- F4: `tests/test_gate_logic.py` finds Playwright's bundled Node when `node` is not on PATH (same fallback as `tests/run.sh`).
- F5: the SBOM date must be a real calendar date (2026-12-32 fails) as well as not earlier than the commit date.
- F6: the comparator accepts a repeat only when its count goes UP and `last` does not move backwards (production `diagLog()` always counts a repeat up).
- ACCEPTED LIMIT (owner): the comparator rejects 300 genuinely new appends that evict all old entries (conservative false fail); a rehearsal adding 300 or more lines in one step needs a manual look.

### diag.3 fix-up 3, part 2 (Gemini review of fe337a9, `~/kodiaq-status/gemini-review-diag3.md`)
- G-A: banner still covers header text visually; taps pass through; header layout to be reworked in 6.8.0. Detail: `#motionBar` has `pointer-events:none`, so a tap on it reaches the header (Stop, status). Known limit: while the banner shows, it still covers the header visually (the status text is not readable under it until focus returns).
- G-B: coarse fixes (accuracy above 35 m) are NOT stored in road rows any more: `onFix` adds only fine fixes to the recorder's fix history (the coarse fix still feeds weather and theme). Gap rows therefore never carry a coarse position. `pathsOf` also ignores coarse rows in older recordings (they neither draw nor end a path), `PROFILE_MODEL` is 4 (cached profiles are recomputed), and `endpointsOf` takes the start and end from the recording's own time-ordered fine fixes; the saved route (`kobd_trips.route`) is only the fallback when there is no recording.
- G-C: `focusBack()` and `diag()` judge silence by `D.lastGood`, not `D.last`: a stream of null-only events no longer prevents the re-attach or the log line.
- G-D: `sw.js` install no longer swallows `addAll()` failures: a failed precache rejects the install, removes the half-filled new cache and leaves the old worker and its cache in charge.
- G-E (done): `RR` writes the completed rows (`flush(true)`) on `visibilitychange` to hidden and on `pagehide`. The trip stays open; only rows already completed are written (the row being built and the trip summary are not). Cost: a few small chunks per screen lock. The `kobd_trips` summary is still written only when the trip ends: a killed tab loses the summary, not the rows.
- INHERITED, DEFERRED (not fixed in diag.3): `readUntilPrompt` timeouts leave the abandoned `reader.read()` pending; a serial error that does not match /closed|lost|disconnect/ freezes the tiles and leaves the trip open; backward clock steps drop recordings until the clock catches up; `store.set()` swallows `QuotaExceededError`; `RR.endTrip()` leaks `cur` into the next trip when `flush(true)` fails.
- RUNBOOK: after ANY rollback to diag.2, do NOT open Roads and do NOT export until rolled forward to diag.3 again (diag.2's Roads rewrites the cached profiles, the private places and segments from the old model). `tools/verify_deploy.py` does not exercise Roads on the rollback build, so the rehearsal does not cover this.

### diag.3 fix-up 4 (Codex re-review of e5b6ef5, `~/kodiaq-status/codex-review-diag3-fixup3.md`); app label still 6.7.5-diag.3, cache still v41
- Privacy invariant test first (`tests/test_diag3_fixup4.py`, seeded, synthetic, 11 fixtures): no positioned row in the CSV or JSON export lies inside a place Roads displays; export and Roads use the same places; a qualifying place is centred on its true start fixes; a failed refresh refuses the export. It failed on e5b6ef5 (19 failures) and passes now.
- 1: ONE selector. `RoadPrivacy.suggest` puts the endpoints in a canonical order and breaks ties at the 4-place cap by days, then most recent day, then endpoint count, then position, so the result does not depend on catalogue order. Roads (`refresh`) and export (`refreshZones`) both go through `applyZones` in `road/dashboard.js`.
- 2: export FAILS CLOSED. If the places cannot be recomputed (any error), no file is made, no confirm() is shown, and the Car tab says "Export not made: your private places could not be checked...". With "Hide private places" switched off by the user nothing is claimed and the export proceeds as before. A deliberate full copy stays Roads > More > Save full backup. This SUPERSEDES the earlier "use the saved places" fallback.
- 3: `sw.js` install deletes the cache only if THIS install created it (`caches.has(C)` before opening). `tools/release_gate.py` now also fails when the cache name equals production's (`origin/main`), whatever `--base` is.
- 4: hide/pagehide flush writes only rows older than the 2 s touch window (`flush(true, secNow() - 2)`); the newest ~3 s stay in memory so a tap after resuming still flags them. Cost: a tab killed while hidden loses the last ~3 s instead of 0. The G-E test now waits for 9 rows.
- 5: `dpfUpdate` records the 8B reading (including a withdrawal) before the `rpm < 300` guard.
- 6: a fix with unknown accuracy counts as coarse for outlines, endpoints and private places when the recording has any known-fine fix; a recording with no accuracy at all (legacy) keeps every fix. `PROFILE_MODEL` is now 5 (cached profiles are recomputed once). RUNBOOK above still applies: do not open Roads or export on a diag.2 rollback.
- 7: trailing blank line in this file removed.
- Gate: report the failing child suite name and last output lines (follow-up). Today `release_gate.py` records only the exit code of `tests/run.sh`, `tests/run-metric.sh` and the rehearsal; fix-up 4 needed a manual search to find the failing suite.
