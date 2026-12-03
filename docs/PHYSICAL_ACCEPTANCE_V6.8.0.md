# v6.8.0 physical acceptance checklist (Pixel + Vgate iCar2)

Browser and simulator tests are SYNTHETIC evidence and do not replace this. Mark each line PASS / FAIL / N/A with a date; record only what you observed. Never paste real coordinates, plates or the adapter address into this file or the repository.

**Before you start (protects your records)**
- [ ] Roads > Save full backup, store the file somewhere private (not in a repository, not in a synced public folder).
- [ ] Review build first (isolated storage, synthetic records), then the real build only after the review build passes.
- [ ] Phone: battery above 50 %, location already allowed for the app, Bluetooth on, adapter paired once in Android settings.

**A. Start and navigation (phone only)**
- [ ] App opens on Home. "Live drive" is one tap away (button on Home, or any journey tile).
- [ ] Five destinations work by tap: Home, Journeys, Fuel, Roads, Car. System activity opens from Car.
- [ ] Swipe left/right moves between the five destinations; it does NOT trigger on the map, a chart, a slider, a text field or a dragged tile.
- [ ] Android font size at Large and Largest, and display size Large: no clipped or overlapping text on Home, Journeys, Fuel, Roads, Car.
- [ ] Dark and light themes both readable in daylight.

**A2. One-handed use (parked, one thumb, each hand in turn; Car > One-handed use sets the side)**
- [ ] Right hand and left hand: Live drive (Home) and Back (System activity, trip map) fall under the thumb, clear of Android's gesture bar; none needs a second hand.
- [ ] Android Back gesture: from System activity returns to Car with scroll position, search text and open sections kept; at Home the first Back asks "Press Back again to leave", the second leaves; with a journey recording the message says so.
- [ ] Back with the keyboard open closes the keyboard first; Back with a dialog or the trip map open closes that first.
- [ ] Back button and swipe gestures can each be switched off in Car > One-handed use; the bottom bar and system Back still work.
- [ ] Swipe right on System activity goes back; swipes on the map, a slider, a text field or a scrolling strip never change screen.
- [ ] 48 dp targets feel right with your thumb on Home, Journeys, Fuel, Roads, Car and System activity (note any you miss); the header buttons (Connect, Demo, Stop, theme) are still at the top: record whether that is acceptable.
- [ ] Navigate rapidly between screens during a recording drive (parked, engine running): the journey, the adapter link and live values are unaffected.

**B. Adapter and vehicle (ignition on, engine off, then running)**
- [ ] Connect: status strip says what is happening in plain words; ECU line says "ECU responding" only once real replies arrive.
- [ ] Switch the ignition off with the adapter connected: strip says "ECU not responding" with "cause not established", not "healthy".
- [ ] Unplug the adapter while driving: journey keeps recording from the phone ("Phone-only recording active"); replugging merges engine data; ONE journey, not two.
- [ ] Every value you rely on (speed, rpm, coolant, fuel flow, fuel level) still reads. Nothing that previously worked is now blocked by the read-only gateway.
- [ ] Clear codes / any write command is not offered anywhere (SEC-005).

**C. Recording and records**
- [ ] A normal drive appears under Recent journeys with plausible distance, time and economy; a phone-only drive shows "fuel unknown", not zero.
- [ ] Force-stop the app mid-journey, reopen: the same journey resumes (loss limited to a few seconds).
- [ ] Fuel ledger: enter a receipt after refuelling; economy, range and ledger figures agree with the pump to within your tolerance; calibration unchanged except as the ledger rules say.
- [ ] Save full backup, then Restore on the review build only: journeys, ledger, settings, System activity all return.
- [ ] Remove tiles from Home, then drive: recording is unaffected and nothing is deleted.

**D. Measured, not assumed**
- [ ] Battery drain over a 30-minute phone-only drive (screen on): ____ % (target: you decide; record it).
- [ ] Glance test while parked with the engine running: speed and range readable in under 2 seconds on Live drive.
- [ ] Roads: a recorded drive appears with surface colours; no export or share happens without the confirmation prompt.

**Result**: all lines PASS on the real phone and adapter, plus the open items in docs/SECURITY_BLOCKERS_V6.8.0.md closed by you, before any deployment decision.
