"""tools/make_private_points.py: builds the private proximity input from a complete backup, locally, printing counts only. Synthetic backup (fictional coordinates). SYNTHETIC."""
import io, json, os, subprocess, sys, tempfile, contextlib
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import make_private_points as M
from common import check
# the regression runner's temp directory is INSIDE the repository, and the tool rightly refuses that: use a directory outside any repo
def outside_tmp():
    for base in ("/var/tmp", "/dev/shm", os.path.expanduser("~/.cache")):
        if os.path.isdir(base) and not M.inside_repo(os.path.join(base, "x")): return tempfile.mkdtemp(prefix="kq-pts-", dir=base)
    raise SystemExit("no temp directory outside a repository")
tmp = outside_tmp()
LA, LO = 10 + 41e-5, 20 + 12e-5        # fictional, computed so the source holds no coordinate literal pair
bk = {"format": "Kodiaq Intelligence V1 backup", "schema": 3, "prefix": "kobd_",
      "settings": {"kobd_trips": json.dumps([{"route": [[LA, LO], [LA + 2e-4, LO + 6e-4]]}])},
      "stores": {"chunks": [{"tripId": 1, "i": 0, "rows": [{"lat": LA, "lon": LO}, {"lat": 11.5, "lon": 21.5}, {"lat": None, "lon": 3}]}], "archivedChunks": []}}
src, out = os.path.join(tmp, "b.json"), os.path.join(tmp, "p", "points.csv"); json.dump(bk, open(src, "w"))
buf = io.StringIO()
with contextlib.redirect_stdout(buf): rc = M.main([src, "--out", out])
txt = buf.getvalue()
check(rc == 0 and os.path.exists(out), "builds the points file from a backup")
check(oct(os.stat(out).st_mode & 0o777) == "0o600" and oct(os.stat(os.path.dirname(out)).st_mode & 0o777) == "0o700", "file mode 600 in a mode 700 directory")
rows = open(out).read().split("\n")
check(rows[0] == "lat,lon" and len([r for r in rows[1:] if r]) == 3, f"deduplicated rounded points ({len([r for r in rows[1:] if r])}): trips routes and recording chunks both used, invalid rows dropped")
check(f"{LA:.4f}" not in txt and f"{LO:.4f}" not in txt and "points" in txt, "the console shows counts only, never a coordinate")
with contextlib.redirect_stdout(io.StringIO()): rc2 = M.main([src, "--out", os.path.join(os.path.dirname(__file__), "out", "x.csv")])
check(rc2 == 2, "refuses to write inside the git repository")
bad = os.path.join(tmp, "bad.json"); json.dump({"format": "other"}, open(bad, "w"))
with contextlib.redirect_stdout(io.StringIO()): rc3 = M.main([bad, "--out", out])
check(rc3 == 2, "refuses a file that is not a Kodiaq backup")
env = dict(os.environ, KODIAQ_PRIVATE_POINTS=out, KODIAQ_PRIVATE_TERMS="")
r = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "..", "tools", "privacy_audit.py"), "--tree"], capture_output=True, text=True, env=env, cwd=os.path.join(os.path.dirname(__file__), ".."))
check("proximity: checked against 3 private points" in r.stdout, "the privacy audit consumes the file and reports the proximity check as run: " + [l for l in r.stdout.split("\n") if "proximity" in l][0])
check(f"{LA:.4f}" not in r.stdout + r.stderr, "the audit output never shows a coordinate")
