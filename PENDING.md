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
Evidence (read from the 10 Dec full backup, `kobd_motionLog` and road rows): devicemotion delivers nothing while the page has no focus. Consistent with Android Auto taking focus: 100% coverage with the radio off, 0-1% with Android Auto on (radio state: owner's observation, not in the log).
- Rows without motion (`motion=unavailable`, `reason=unfocused|hidden|none`), focus state logged once with duration, repeated lines counted, re-attach only when focused, banner, raw support-list replies logged, supported PIDs combined from all ECU replies (was: first reply only).
- Analysis skips rows without motion in `road/storage.js` (`road/analytics.js` and `road/csv.js` are hash-pinned to V2 and unchanged).
- [ ] Real drive with Android Auto on: rows continue, banner shows, log has one loss and one recovery line; read the `PIDs:` lines.
- [ ] A CSV re-imported into Roads keeps gap rows (n = 0) but loses the `motion` and `reason` fields (needs a V1 + V2 change to `road/csv.js`).
- [ ] Release gate: private proximity input still missing; the 6.7.5-diag.2 acceptance covered that build only.
- Re-imported gap rows (CSV without `motion`/`reason`) add no roughness, score, disturbance, event or survey day in V1: `n = 0` is kept and filtered (tests/test_recorder_gaps.py).
- [ ] V2 reading a V1 diag.3 export is NOT verified. Gap rows carry `touched=true`; unless V2 drops `n = 0` rows its model would read them as "Sensor disturbance".
- [ ] `tests/test_core_parity.cjs` skipped the V1/V2 comparison: no sibling V2 checkout with `road/` files was used. The pinned V1 hashes passed.
- [ ] `road/storage.js` now diverges from V2's version (V2's was not read or changed).
- [ ] `tests/test_sw_isolation.cjs` passed only against a stand-in V2 worker (the public alpha.1 `sw.js` with its version renamed to alpha.2). Against the public alpha.1 it fails, on 6.7.5-diag.2 too; the local V2 worker was not read.
- Upgrade rehearsal: `kobd_motionLog` is compared as append-only (old entries survive by time and message, in order; only the 300 cap trims the oldest); every other key stays byte-identical (tools/rehearsal_compare.py).
