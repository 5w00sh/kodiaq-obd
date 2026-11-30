#!/usr/bin/env bash
# Re-runs the size/readability-sensitive suites with the display units set to metric (km, km/h, L/100 km): longer strings and 3-digit speeds are where layouts break.
set -e
cd "$(dirname "$0")"
export KOBD_UNITS=metric
python3 test_layouts.py
python3 test_readability.py
python3 test_v604.py
python3 test_v617.py
python3 test_overlimit.py
python3 test_map.py
