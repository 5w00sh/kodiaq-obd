#!/usr/bin/env bash
# Run every test; screenshots land in a fresh tests/out/run-<time>-<pid>/ per run. Needs: python3 + playwright (chromium installed).
# Fast tests first; the engine-cycle test takes ~1.5 min (real 30 s engine-off timer). FAST=1 skips it.
set -e
cd "$(dirname "$0")"
# Exit code 3 from a suite = INCOMPLETE (it ran, but part of it could not: e.g. the V2 worker is missing). That must not abort the run and must not look like a failure or a pass:
# the run continues, and the script ends with exit 3 (the release gate reads that as INCOMPLETE). Any other non-zero exit still stops the run at once (a failure).
INCOMPLETE=""
suite(){ local rc=0; "$@" || rc=$?; if [ "$rc" = 3 ]; then INCOMPLETE="$INCOMPLETE $*"; echo "INCOMPLETE (exit 3): $*"; elif [ "$rc" != 0 ]; then exit "$rc"; fi; }
finish(){ if [ -n "$INCOMPLETE" ]; then echo "RUN INCOMPLETE (nothing failed): $INCOMPLETE"; exit 3; fi; exit 0; }
export KOBD_OUT="${KOBD_OUT:-$PWD/out/run-imperial-$(date +%Y%m%d-%H%M%S)-$$}"; mkdir -p "$KOBD_OUT"; echo "run output directory: $KOBD_OUT"   # unique per run: no stale screenshots or results
# Standalone (no browser) tests run under Node: system node, else the one bundled with Playwright.
NODE="$(command -v node || python3 -c 'import playwright,os;print(os.path.join(os.path.dirname(playwright.__file__),"driver","node"))')"
"$NODE" test_road_model.cjs
python3 test_rehearsal_compare.py
"$NODE" test_csv.cjs
suite "$NODE" test_sw_isolation.cjs
[ "${KOBD_STOP_AFTER:-}" != isolation ] || { echo "STOPPED AFTER isolation (test hook KOBD_STOP_AFTER)"; INCOMPLETE="$INCOMPLETE (run stopped early by KOBD_STOP_AFTER)"; finish; }
python3 test_gate_logic.py                  # runs this script again with KOBD_STOP_AFTER=isolation: it must come AFTER the hook above
"$NODE" test_sw_install.cjs
"$NODE" test_golden.cjs
"$NODE" test_fuel_core.cjs
"$NODE" test_routing.cjs
"$NODE" test_units_core.cjs
"$NODE" test_rankings.cjs
"$NODE" test_events.cjs
"$NODE" test_names.cjs
"$NODE" test_privacy_core.cjs
"$NODE" test_fuelledger.cjs
"$NODE" test_report_leaks.cjs
python3 test_demo.py
python3 test_connect.py
python3 test_layouts.py
python3 test_dtc.py
python3 test_theme_splash.py
python3 test_fuel.py
python3 test_fill_entry.py
python3 test_driver_safety.py
python3 test_readability.py
python3 test_v604.py
python3 test_isotp.py
python3 test_robust.py
python3 test_gps.py
python3 test_gps_degrade.py
python3 test_model.py
python3 test_sim.py
python3 test_v612.py
python3 test_v613.py
python3 test_overlimit.py
python3 test_road.py
python3 test_motion_diag.py
python3 test_recorder_gaps.py
python3 test_diag3_fixup.py
python3 test_diag3_fixup2.py
python3 test_diag3_fixup3.py
python3 test_diag3_fixup4.py
python3 test_diag4_fixup1.py
python3 test_diag4_boundaries.py
python3 test_diag4_fixup1b.py
python3 test_diag4_fixup1c.py
python3 test_diag4_fixup1d.py
python3 test_diag4_fixup1e.py
python3 test_diag4_inherited_xfail.py
python3 test_map.py
python3 test_v617.py
python3 test_storage.py
python3 test_roads.py
python3 test_reporting.py
python3 test_pdf_render.py
python3 test_recorder.py
python3 test_fuel_capture.py
python3 test_units.py
python3 test_speed_unit.py
python3 test_road_rankings.py
python3 test_privacy.py
python3 test_roads_map.py
python3 ../tools/privacy_audit.py --tree
[ -n "$FAST" ] || python3 test_engine_cycle.py
finish
