# Simulated Bluetooth ELM327 adapter (Tier B) — procedure, safeguards, cleanup

Evidence class: **PIXEL+SIM-BT**. A real Bluetooth Classic link between the owner's PC and Pixel carrying a *simulated* adapter and car. It shows how Chrome on the Pixel behaves (grant persistence, `getPorts()`, reconnect without the chooser, loss signalling, background behaviour). It says **nothing** about the Vgate iCar2 or the Kodiaq. Physical acceptance is separate and outstanding.

## 1. Baseline recorded before anything is changed (2 Dec 2026)
The exact baseline (controller name and address, powered/discoverable/pairable values, the list of already-paired devices with their addresses) is recorded **privately outside the repository** by the owner's machine, because it identifies personal devices. The tool changes none of it. The facts that matter for procedure:
- BlueZ 5.72; the controller was already Discoverable (permanent timeout) and Pairable, so nothing needs changing for pairing and the tool changes neither.
- Several unrelated devices are already paired and must remain untouched.
- The user is not in the `bluetooth` group; the D-Bus default policy lets this user call org.bluez, so **no root is needed** (verified: the registration self-test ran as the normal user).
- Re-check any time with: `bluetoothctl show | grep -E "Powered|Discoverable|Pairable"; bluetoothctl devices Paired` and compare with the private record.

## 2. What the tool does and does not do
Does: registers a Serial Port Profile (UUID 0x1101, RFCOMM channel 22) named **KODIAQ-SIM-ELM327** with BlueZ over D-Bus for as long as it runs; answers ELM327 commands from the simulator; unregisters on exit (Ctrl-C, SIGTERM, `quit`, or after `--max-minutes`, default 30).
Does not: change power, discoverable or pairable, install anything, write any BlueZ/system file, use root, touch any already-paired device, open network ports, or log anything outside the terminal. Verified: `--selftest-register` registered, held 3 s and unregistered with the adapter settings identical afterwards.

## 3. Pairing (one-time; the only persistent change; the owner performs the phone steps)
The PC is already discoverable and pairable, so no setting change is needed on the PC.
1. PC terminal: `from the repository root: python3 tools/simbt/sim_elm327_bt.py` (leave running).
2. Pixel: Settings → Connected devices → Pair new device → choose **your PC** by its Bluetooth name. Confirm the pairing code on both sides. (The simulated adapter appears to Chrome as a paired device offering Serial Port.)
3. If the Pixel shows no PIN prompt that is fine; the simulator requires no authentication.

## 4. Use
1. Serve the test pages on loopback only (see section 6) and open them in Chrome on the Pixel.
2. In the page, choose the adapter in the Chrome chooser, then run the diagnostic tests (docs in `~/Downloads/kodiaq-connectivity-diagnostic/STEP0_REPORT.md`) or the app test copy.
3. Inject faults from the PC terminal while it is connected: `drop`, `drop hang`, `ecu silent|dead|ok`, `ignition off|on`, `engine on|off`, `fault 0D malformed garbage`, `clear 0D`, `latency 800`, `play tests/sim/scenarios/drop_and_reconnect.json` (the scenario's drop/ECU/fault steps are replayed; browser-only steps and re-enabling the adapter are skipped), `status`, `quit`.
4. Stop the tool when finished (Ctrl-C): the profile is unregistered and no process remains (`pgrep -af sim_elm327` shows nothing).

## 5. Cleanup (restores the PC and Pixel to the baseline)
- PC: stop the tool (Ctrl-C). Remove only the simulator's pairing record **if you want it gone**: it shows on the PC as the Pixel's device entry; the pairing belongs to the Pixel↔PC bond. On the PC: `bluetoothctl devices Paired` then `bluetoothctl remove <the Pixel's address>` **only for the Pixel's address** — never for any device in the private baseline record. On the Pixel: Settings → Connected devices → tap the gear beside your PC → Forget.
- Verify: `bluetoothctl devices Paired` lists exactly the devices in the private baseline record; `bluetoothctl show` still shows Powered/Discoverable/Pairable as in section 1; `pgrep -af "sim_elm327|node_engine"` is empty.
- Chrome on the Pixel: site settings for `localhost:8765`/`localhost:8766` → Clear & reset (removes the granted serial port).

## 6. Hosting and USB debugging (temporary; loopback only)
Servers bind **127.0.0.1 only**: `~/Downloads/kodiaq-connectivity-diagnostic/serve.sh` (diagnostic page, port 8765) and `tools/serve_local.sh` (this repo's working tree, port 8766; a different origin, so its storage is separate from the production site and from the diagnostic page).
Enable on the Pixel (you do this):
1. Settings → About phone → tap **Build number** 7 times (enter your PIN) → Developer options appear (Settings → System → Developer options).
2. Developer options → turn on **USB debugging**.
3. Connect the USB cable; accept **Allow USB debugging?** on the phone (tick "Always allow from this computer" only if you want to; leaving it unticked is fine).
4. PC: `adb devices` must list the phone as `device`. Then run the server script and, in another terminal: `adb reverse tcp:8765 tcp:8765` (and/or `tcp:8766 tcp:8766`). On the phone, Chrome: `http://localhost:8765/` or `http://localhost:8766/`.
Remove afterwards:
1. `adb reverse --remove tcp:8765`, `adb reverse --remove tcp:8766` (or `adb reverse --remove-all`); stop the server scripts (Ctrl-C); `adb kill-server`.
2. Pixel: Developer options → **Revoke USB debugging authorizations** → OK.
3. Developer options → turn off **USB debugging** (and, if you like, switch Developer options off at the top).
4. Unplug the cable.

## 7. Boundaries
No package installed, no permanent system change, no external network use. Never connect the production app to this adapter: the app refuses a KODIAQ-SIM banner anywhere except a localhost origin (tested). Do not record results from this tool as vehicle evidence; label them PIXEL+SIM-BT.
