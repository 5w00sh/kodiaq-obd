#!/usr/bin/env python3
"""Builds the PRIVATE points file for the anchor-proximity privacy check from YOUR OWN complete backup (Roads > Save full backup).
Local only: reads the backup you name, writes lat,lon rows to ~/.config/kodiaq-private/points.csv (mode 600), prints COUNTS only, never a coordinate.
Refuses to read or write anything inside a git repository or a cloud-synced folder, so the real points cannot reach the repo by accident.
Usage: python3 tools/make_private_points.py /path/to/kodiaq-backup.json [--out PATH]
Then:  KODIAQ_PRIVATE_POINTS=~/.config/kodiaq-private/points.csv KODIAQ_PRIVATE_TERMS=~/.config/kodiaq-private/terms.txt python3 tools/privacy_audit.py --tree"""
import argparse, json, os, sys, stat
HOME = os.path.expanduser("~"); DEFAULT = os.path.join(HOME, ".config", "kodiaq-private", "points.csv")
CLOUD = ("Dropbox", "OneDrive", "Google Drive", "GoogleDrive", "iCloud", "Nextcloud", "Sync", "pCloud")
def inside_repo(p):
    d = os.path.dirname(os.path.abspath(p))
    while d and d != os.path.dirname(d):
        if os.path.exists(os.path.join(d, ".git")): return True
        d = os.path.dirname(d)
    return False
def cloudy(p): return any(c.lower() in os.path.abspath(p).lower() for c in CLOUD)
def pts_from(b):
    out = set()
    def add(lat, lon):
        try:
            lat, lon = float(lat), float(lon)
            if -90 <= lat <= 90 and -180 <= lon <= 180 and not (lat == 0 and lon == 0): out.add((round(lat, 4), round(lon, 4)))
        except Exception: pass
    try:
        for t in json.loads(b.get("settings", {}).get("kobd_trips", "[]") or "[]"):
            for q in (t.get("route") or []):
                if isinstance(q, (list, tuple)) and len(q) >= 2: add(q[0], q[1])
    except Exception: pass
    for store in ("chunks", "archivedChunks"):
        for c in (b.get("stores", {}).get(store) or []):
            for r in (c.get("rows") or []):
                if isinstance(r, dict): add(r.get("lat"), r.get("lon"))
    return out
def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("backup"); ap.add_argument("--out", default=DEFAULT); a = ap.parse_args(argv)
    for label, p in (("backup", a.backup), ("output", a.out)):
        if inside_repo(p): print(f"refused: the {label} path is inside a git repository"); return 2
        if cloudy(p): print(f"refused: the {label} path looks cloud-synced"); return 2
    try: b = json.load(open(a.backup, encoding="utf-8"))
    except Exception as e: print("refused: not a readable backup file (" + type(e).__name__ + ")"); return 2
    if b.get("format") != "Kodiaq Intelligence V1 backup": print("refused: not a Kodiaq Intelligence V1 backup"); return 2
    pts = pts_from(b)
    if not pts: print("no journey locations were found in that backup; nothing written"); return 1
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), mode=0o700, exist_ok=True)
    fd = os.open(a.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("lat,lon\n"); [f.write(f"{la},{lo}\n") for la, lo in sorted(pts)]
    os.chmod(a.out, 0o600)
    print(f"wrote {len(pts)} private points (rounded to ~10 m) to {a.out} with mode 600; coordinates are not shown")
    return 0
if __name__ == "__main__": sys.exit(main())
