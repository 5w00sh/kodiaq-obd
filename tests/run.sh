#!/usr/bin/env bash
# Run every test; screenshots land in a fresh tests/out/run-<time>-<pid>/ per run. Needs: python3 + playwright (chromium installed).
# Fast tests first; the engine-cycle test takes ~1.5 min (real 30 s engine-off timer). FAST=1 skips it.
set -e
cd "$(dirname "$0")"
export KOBD_OUT="${KOBD_OUT:-$PWD/out/run-imperial-$(date +%Y%m%d-%H%M%S)-$$}"; mkdir -p "$KOBD_OUT"; echo "run output directory: $KOBD_OUT"   # unique per run: no stale screenshots or results
# Standalone (no browser) tests run under Node: system node, else the one bundled with Playwright.
NODE="$(command -v node || python3 -c 'import playwright,os;print(os.path.join(os.path.dirname(playwright.__file__),"driver","node"))')"
"$NODE" test_road_model.cjs
"$NODE" test_csv.cjs
"$NODE" test_sw_isolation.cjs
"$NODE" test_golden.cjs
"$NODE" test_core_parity.cjs
"$NODE" test_fuel_core.cjs
"$NODE" test_routing.cjs
"$NODE" test_units_core.cjs
"$NODE" test_rankings.cjs
"$NODE" test_events.cjs
"$NODE" test_names.cjs
"$NODE" test_privacy_core.cjs
"$NODE" test_fuelledger.cjs
"$NODE" test_report_leaks.cjs
"$NODE" test_gateway.cjs
"$NODE" test_connection.cjs
"$NODE" test_journey.cjs
"$NODE" test_status_dashboard.cjs
"$NODE" test_activity.cjs
python3 test_privacy_rules.py
python3 test_regress_exit.py
python3 test_demo.py
python3 test_connect.py
python3 test_layouts.py
python3 test_dtc.py
python3 test_theme_splash.py
python3 test_fuel.py
python3 test_fill_entry.py
python3 test_driver_safety.py
python3 test_conn_sim.py
python3 test_journey_app.py
python3 test_journey_units.py
python3 test_home.py
python3 test_home_layout.py
python3 test_private_points.py
python3 test_swipe.py
python3 test_onehand.py
python3 test_segments.py
python3 test_floating_controls.py
python3 test_ci_workflow.py
python3 test_panes_visual.py
python3 test_activity_app.py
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
