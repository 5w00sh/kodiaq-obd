#!/usr/bin/env bash
# Serve THIS working tree for test on 127.0.0.1:8766 only (loopback; never the LAN). Separate origin from the production site and from the diagnostic page.
# Pixel: adb reverse tcp:8766 tcp:8766 then open http://localhost:8766/ in Chrome. Undo: adb reverse --remove tcp:8766. Ctrl-C stops the server.
set -euo pipefail
cd "$(dirname "$0")/.."
echo "Serving $(pwd) at http://localhost:8766/ (loopback only)"
exec python3 -m http.server 8766 --bind 127.0.0.1
