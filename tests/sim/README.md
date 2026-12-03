# KODIAQ engineering simulator (reusable test capability)

Every result from this simulator is **SYNTHETIC** unless a tier below says otherwise. It never replaces Pixel or Vgate/Kodiaq validation.

## Evidence classes (never interchangeable)
| Class | Meaning | Produced by |
|---|---|---|
| SYNTHETIC | fake serial + modelled car in headless Chromium or Node | `tests/test_connection.cjs`, `tests/test_conn_sim.py`, `tests/sim/run_scenarios.py` |
| PIXEL-ONLY | real Pixel/Chrome behaviour with no adapter (timers, GPS, motion, screen-off) | the standalone Step 0 diagnostic page (kept outside the repository) |
| PIXEL+SIM-BT | real Pixel, real Bluetooth Classic link, simulated adapter and car | `tools/simbt/sim_elm327_bt.py` (see docs/SIMULATED_BLUETOOTH_ADAPTER.md) |
| PHYSICAL | the owner's Pixel with the Vgate iCar2 in the Kodiaq | owner only |

## Layers
1. **Vehicle model** (`tests/mock-adapter.js`, `mock.answer`): ELM327 text, the real Kodiaq's PID list/values, DPF, fuel, DTCs. Shared with every existing test.
2. **Adapter/fault layer** (`tests/sim/adapter-sim.js`): availability, ignition, ECU silent/dead, latency, per-PID faults (delay, malformed [truncate|garbage|control|short], stale, nodata, dead), alternative capability lists (a different vehicle), deterministic random, scenario operations (`sim.op({...})`). Banner always `... KODIAQ-SIM-ELM327 SYNTHETIC`.
3. **Transports**: `tests/sim/fake-serial.js` (browser `navigator.serial` with `getPorts`, grant persistence, drop modes `error|hang|close`, optional connect/disconnect events, reader-leak counters) and `tests/sim/node_engine.cjs` (stdin/stdout, used by the real Bluetooth Tier B tool).
4. **Scenarios** (`tests/sim/scenarios/*.json`): `{name, evidence, setup, timeline:[{t, op...}], expect:[{t, within?, probe, equals|contains|...}]}`. `tests/sim/run_scenarios.py` plays them against the real app and checks the expectations plus three standing invariants (no JS error, never more than one serial reader, every request on the read-only allowlist).

## Isolation from real records
- The simulator banner makes the app refuse it unless the page origin is `localhost`/`127.0.0.1` (a different origin from the production site, so its storage is physically separate); a red SIMULATED banner is shown whenever it is accepted.
- Tests run in fresh browser contexts; the diagnostic page and the test copy of the app use their own localhost origins/ports.
- Synthetic data is never exported into real backups: the test origin has its own storage.

## Adding a scenario
Copy a JSON file, set `setup.sim` (`granted`, `second`, `ignition`, `events`, `getPorts`), seed the `local` object in `setup` (e.g. `autoconn`), list timeline operations (`adapter`, `drop`, `ignition`, `engine`, `cruise`, `ecu`, `fault`, `clearFault`, `capabilities`, `fuel`, `dpf`, `coolant`, `mode03`, `latency`, plus browser-only `tap`, `reload`, `announce`) and expectations. Run `python3 tests/sim/run_scenarios.py name.json`. It is picked up automatically by `tests/test_conn_sim.py`.

## Not built yet (architecture is ready; extend when a release needs it)
Storage-full and recovery-failure injection; fuel-consumption scenario libraries; DPF cycles beyond the single example; multi-trip interruptions (needs v6.7.5b journey recovery); capture-and-replay of real adapter logs.
