#!/usr/bin/env bash
# Re-runs the size/readability-sensitive suites with the display units set to metric (km, km/h, L/100 km): longer strings and 3-digit speeds are where layouts break.
set -e
cd "$(dirname "$0")"
export KOBD_OUT="${KOBD_OUT:-$PWD/out/run-metric-$(date +%Y%m%d-%H%M%S)-$$}"; mkdir -p "$KOBD_OUT"; echo "run output directory: $KOBD_OUT"   # unique per run: no stale screenshots or results
export KOBD_UNITS=metric
python3 test_layouts.py
python3 test_readability.py
python3 test_v604.py
python3 test_v617.py
python3 test_overlimit.py
python3 test_map.py
python3 test_journey_units.py
