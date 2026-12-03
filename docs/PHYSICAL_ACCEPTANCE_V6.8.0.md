# v6.8.0 physical acceptance — Pixel + Vgate iCar2 + the Kodiaq

Browser and simulator results are SYNTHETIC and do not replace this. Mark PASS / FAIL / N/A and the date; write only what you observed.
Never put real coordinates, plates or the adapter address in this file or the repository.

**SAFETY: every screen interaction is done PARKED (handbrake on). Nothing on the phone is touched while the car moves. A passenger may start/stop things; the driver drives.**

## 0. Commands (PC, once)
Isolated review origin = `http://localhost:8682`; production (`https://5w00sh.github.io/...`) is a different origin, so its data is never read or written.
```
~/kodiaq-v680-review/make_review.sh physical v6.8.0-rc2-known-good     # builds from the tag, NO seeded records, loopback only
adb devices                                                              # the Pixel must be listed as "device" (USB debugging on, RSA prompt accepted)
adb reverse tcp:8682 tcp:8682                                            # then on the Pixel, Chrome: http://localhost:8682/index.html
```
(run from the repository root.) After testing: `adb reverse --remove tcp:8682` and `kill $(cat ~/kodiaq-v680-review/server-physical.pid)`.
Backup for the proximity audit (the file stays out of every repo and synced folder; delete it afterwards):
```
mkdir -p -m 700 ~/kodiaq-private-backups
adb shell ls -t /sdcard/Download | head -3                                # find the file the app saved (Roads > Save full backup)
adb pull "/sdcard/Download/<that-file>.json" ~/kodiaq-private-backups/ && chmod 600 ~/kodiaq-private-backups/*.json
python3 tools/make_private_points.py ~/kodiaq-private-backups/<that-file>.json    # prints COUNTS only
```
Secure context: Chrome treats `http://localhost` as a secure context, so HTTPS is NOT required for this test. The app itself only registers its service worker on https (or when `window.__KOBD_SW` is set), so the `physical` review build sets that flag (review copy only; production code is untouched). Check, from the PC, with the phone's Chrome open on the review page:
```
adb forward tcp:9222 localabstract:chrome_devtools_remote
python3 ~/kodiaq-v680-review/pixel_check.py --cdp http://localhost:9222 --url http://localhost:8682/index.html
```
It reports isSecureContext, service worker state/scope/errors, cache contents against `sw.js` FILES, manifest and Chrome's installability errors. Add `--offline` to also reload the tab with the network emulated off. (`adb forward --remove tcp:9222` afterwards.)

## A. Navigation, one hand, display (parked)
- [ ] Opens on Home; Live drive is one tap away. Five bottom buttons work.
- [ ] Swipe left/right changes screen; it does NOT on the map, a slider, a text field, a dragged tile or a sideways-scrolling strip.
- [ ] Car > One-handed use: Right hand, then Left hand. With that thumb only: Live drive (Home), Back (System activity), bottom bar all reachable; at the very bottom of Home and Journeys nothing is hidden behind the floating button. Targets feel ≥ 48 dp.
- [ ] Android Back: System activity → Car (scroll and search kept). On Home, first Back shows "Press Back again to leave", second leaves. Keyboard open: Back closes it first.
- [ ] Largest Android font + Large display size, night and day themes: no clipped or overlapping text.
- [ ] Header buttons (Connect/Demo/Stop/theme) are at the top, not in thumb reach: acceptable? ______

## B. Car and adapter (SEC-005; ignition on, parked)
- [ ] Connect: the status strip describes the state in plain words. "ECU responding" only after real replies.
- [ ] Ignition off with adapter connected: "ECU not responding … cause not established" (not "healthy").
- [ ] Speed, rpm, coolant, fuel flow, fuel level all read. Nothing that worked before is blocked.
- [ ] No Clear codes / write option anywhere in the app.

## C. Recording and recovery — what is actually supported (record what you SEE; do not assume)
Documented design: the page cannot record while closed or frozen. Reopening the app within 30 min continues the same journey (the closed time is a gap); after 30 min it is closed at its last saved moment. Distance and fuel during the gap are unknown, not estimated.
- [ ] Short parked/low-speed drive (passenger operates): journey appears under Recent journeys with plausible distance, time, economy. Phone-only (no adapter) shows fuel "unknown", not 0.
- [ ] Unplug the adapter during a journey (parked, engine running): still ONE journey; replug merges engine data.
- [ ] Recovery test (parked, journey recording): Android recents → swipe the app away or Settings → Force stop. Wait ~1 min. Reopen. Observed: resumed same journey? ____ gap shown? ____ lost at most ___ s? ____ (If it did not resume, write that down: it is a finding, not a failure of the test.)
- [ ] Same, but wait > 30 min before reopening. Observed: journey closed at last saved time? ____
- [ ] Reopen only after the phone was locked for a while with a journey recording: what happened? ____

## D. Records and backup (review origin only)
- [ ] Enter a fuel receipt; economy, range and ledger agree with the pump within your tolerance.
- [ ] Roads > Save full backup. Clear site data for localhost:8682 in Chrome (this is the REVIEW origin only), reopen, Restore: journeys, ledger, settings, System activity all return.
- [ ] Remove tiles from Home, drive: recording unaffected, nothing deleted.

## E. Measured
- [ ] Battery drain over 30 min phone-only (screen on): ____ %
- [ ] Parked glance test on Live drive: speed and range readable in < 2 s.

## F. Offline (verified on the Pixel; parked)
- [ ] `pixel_check.py` (above) all PASS: secure context true, worker `activated`, scope = app root, every `sw.js` FILES entry cached, no installability errors.
- [ ] Load the review page once online and let it finish. Android **airplane mode ON** (Wi-Fi and Bluetooth stay off for this step). Fully close and reopen the app from Chrome: Home loads; open Journeys, Fuel, Roads, Car, System activity; the trip map shows "Offline: route outline only"; no blank screens. Airplane mode OFF.
- [ ] Same with `--offline` from the PC (emulated), for the record: PASS ____
- [ ] Update path: nothing to test on the review origin; on the production origin after deployment the "Update available – tap to reload" toast appears and does not reload by itself.
- [ ] Only after A–E pass: full backup of the REAL (production) app first; production is judged separately (see docs/DEPLOYMENT_RUNBOOK_V6.8.0.md).

**Result:** all PASS on the real phone and adapter, plus the items in docs/SECURITY_BLOCKERS_V6.8.0.md closed by the owner, before any deployment decision.
