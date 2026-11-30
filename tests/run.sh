#!/usr/bin/env bash
# Run every test; screenshots land in tests/out/. Needs: python3 + playwright (chromium installed).
# Fast tests first; the engine-cycle test takes ~1.5 min (real 30 s engine-off timer). FAST=1 skips it.
set -e
cd "$(dirname "$0")"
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
python3 test_demo.py
python3 test_connect.py
python3 test_layouts.py
python3 test_dtc.py
python3 test_theme_splash.py
python3 test_fuel.py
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
