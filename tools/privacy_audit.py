#!/usr/bin/env python3
"""Pre-publication privacy gate (MASTER_SPEC s13). Fails (exit 1) if the files, or the commits about to be published, could identify a person's location, routes, vehicle, or private network.
  --tree                 scan every tracked file (or all files when not a git checkout)
  --history RANGE        scan lines ADDED by the commits in RANGE (e.g. origin/main..HEAD; use 'ROOT' for the whole history of HEAD)
  --authors [RANGE]      author/committer identities must be GitHub noreply addresses
Private inputs live OUTSIDE the repo and are never printed:
  KODIAQ_PRIVATE_TERMS   file, one regex/word per line (names, domains, street/town names, plate, hostnames)
  KODIAQ_PRIVATE_POINTS  CSV with lat,lon columns (your real journeys): no committed anchor may be near them
Output names only file:line and the rule broken, never the matched text."""
import argparse, csv, json, math, os, re, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "tools/privacy_allow_coords.json")))
NOREPLY = re.compile(r"^(\d+\+)?[A-Za-z0-9-]+@users\.noreply\.github\.com$|^noreply@github\.com$|^noreply@anthropic\.com$")
RULES = {
 "private-ip": re.compile(r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b|\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+\.\d+\b|\.ts\.net\b"),
 "email": re.compile(r"[\w.+-]+@(?!users\.noreply\.github\.com|noreply\.github\.com|noreply\.anthropic\.com|anthropic\.com|example\.(?:com|org))[\w-]+\.[\w.-]+"),
 "home-path": re.compile(r"/home/[a-z_][\w-]*|/Users/\w+|C:\\Users\\\w+"),
 "credential": re.compile(r"ghp_[A-Za-z0-9]{20,}|github_pat_\w+|BEGIN [A-Z ]*PRIVATE KEY|AKIA[0-9A-Z]{16}|xox[bp]-[\w-]+|(?:api|secret)[_-]?key\s*[:=]\s*['\"][\w-]{12,}"),
 "uk-registration": re.compile(r"\b[A-Z]{2}\d{2} ?[A-Z]{3}\b"),
 "vin": re.compile(r"\b(?=[A-HJ-NPR-Z0-9]*\d)(?=[A-HJ-NPR-Z0-9]*[A-HJ-NPR-Z])[A-HJ-NPR-Z0-9]{17}\b"),
 "bluetooth-address": re.compile(r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:-])"),
 "local-hostname": re.compile(r"\b(?!setup\.local\b)[A-Za-z0-9][A-Za-z0-9-]*\.(?:local|lan|home\.arpa|internal|localdomain)\b"),       # `setup.local` is a scenario-file field, not a host
 "personal-device-name": re.compile(r"\b[A-Z][a-z]+['\u2019]s (?:Pixel|iPhone|Galaxy|phone|PC|laptop|Mac|MacBook|tablet|car|Kodiaq)\b"),
 "private-path": re.compile(r"/media/[a-z_][\w-]*/|/run/user/\d+|/mnt/[a-z]/Users|/var/home/\w+"),
 "infrastructure-name": re.compile(r"\b(?:subactive|tsr-brain|ambilight|frigate|cloudflared?|homelab|tailscale|eero)\b", re.I),
}
ANALYTICS = re.compile(r"google-analytics|googletagmanager|gtag\(|sentry\.io|segment\.com|hotjar|mixpanel|plausible\.io|matomo|amplitude\.com|firebase|datadog|bugsnag|fullstory|clarity\.ms", re.I)
BAD_EXT = re.compile(r"\.(pyc|pyo|log|pem|key|p12|pfx|env|sqlite|db|har|zip|gz|png|jpe?g|gif|webp|heic|pdf|mp4|gpx|kml|csv)$|(^|/)__pycache__/|(^|/)\.env", re.I)
ALLOW_FILES = {"road/authorities.json.gz", "icon-192.png", "icon-512.png", "icon.svg", "favicon.ico"}      # public boundary data + app icons
LAT = re.compile(r"(?<![\d.])(4[89]|5\d|60)\.\d{3,}(?!\d)"); PAIR = re.compile(r"(?<![\d.])(4[89]|5\d|60)\.(\d{2,})\s*[,;)\]'\"]?\s*[,;]?\s*(-?[0-8]?\.\d{2,}|-?1\.[0-8]\d+)(?!\d)")
LATLON_NAMED = re.compile(r"(?:lat(?:itude)?0?)[^\d-]{1,4}(-?\d{1,2}\.\d{2,})\D{1,24}?(?:lon(?:gitude)?0?|lng)[^\d-]{1,4}(-?\d{1,3}\.\d{2,})", re.I)
LAT_KEY = re.compile(r"\blat(?:itude)?0?\b[^\d-]{1,4}(4[89]|5\d|60)\.\d{2,}", re.I)
HOSTS = re.compile(r"https?://([A-Za-z0-9.-]+\.[a-z]{2,})")
fails = []
def fail(where, rule): fails.append((where, rule))
def km(a, b): return math.hypot((a[0] - b[0]) * 111.32, (a[1] - b[1]) * 111.32 * math.cos(math.radians(a[0])))
def allowed_pt(lat, lon): return any(km((lat, lon), (a["lat"], a["lon"])) <= a["radius_km"] for a in CFG["anchors"])
def terms():
    p = os.environ.get("KODIAQ_PRIVATE_TERMS"); out = []
    if p and os.path.exists(p):
        for i, l in enumerate(open(p, encoding="utf-8", errors="ignore")):
            l = l.strip()
            if l and not l.startswith("#"): out.append((i + 1, re.compile(l, re.I)))
    return out
PT = None
def registry_hosts():
    s = open(os.path.join(ROOT, "road/privacy.js"), encoding="utf-8").read(); return set(re.findall(r"host:\s*'([^']+)'", s))
def scan_line(where, line, source=False, reg=None):
    for name, rx in RULES.items():
        if rx.search(line): fail(where, name)
    for i, rx in TERMS:
        if rx.search(line): fail(where, f"private-term #{i}")
    for m in LATLON_NAMED.finditer(line):
        la, lo = float(m.group(1)), float(m.group(2))
        if not allowed_pt(la, lo): fail(where, "coordinate-not-in-allow-list")
    for m in PAIR.finditer(line):
        la, lo = float(m.group(1) + "." + m.group(2)), float(m.group(3))
        if lo > 2 or lo < -9 or abs(lo) < 0.1: continue
        if not allowed_pt(la, lo): fail(where, "coordinate-not-in-allow-list")
    for m in LAT_KEY.finditer(line):
        la = float(re.search(r"\d+\.\d+", m.group(0)).group(0))
        if not any(abs(la - a["lat"]) * 111.32 <= a["radius_km"] for a in CFG["anchors"]): fail(where, "latitude-not-in-allow-list")
    if source:
        if ANALYTICS.search(line): fail(where, "analytics-or-tracking-library")
        for h in HOSTS.findall(line):
            if h not in reg and h not in ("www.w3.org", "localhost", "127.0.0.1", "claude.com", "github.com", "5w00sh.github.io"): fail(where, f"unregistered-external-host:{h}")
def files_tree():
    r = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.split("\n") if r.returncode == 0 and r.stdout.strip() else [os.path.relpath(os.path.join(d, f), ROOT) for d, _, fs in os.walk(ROOT) if ".git" not in d.split(os.sep) and "tests/out" not in d for f in fs]
def ignored(f): return any(f == i or f.startswith(i) for i in CFG["ignore_files"])
def tree(reg):
    n = 0
    for f in filter(None, files_tree()):
        if BAD_EXT.search(f) and f not in ALLOW_FILES and not f.startswith("tests/shared/") : fail(f, "forbidden-file-type"); continue
        if ignored(f) or f in ALLOW_FILES: continue
        p = os.path.join(ROOT, f)
        try: text = open(p, encoding="utf-8").read()
        except Exception: continue
        n += 1; src = f in ("index.html", "sw.js", "manifest.json") or f.startswith("road/") and f.endswith((".js", ".css"))
        for i, l in enumerate(text.split("\n"), 1): scan_line(f"{f}:{i}", l, src, reg)
    return n
def history(rng, reg):
    revs = subprocess.run(["git", "rev-list", "--reverse", "HEAD" if rng == "ROOT" else rng], cwd=ROOT, capture_output=True, text=True).stdout.split(); n = 0
    for c in revs:
        d = subprocess.run(["git", "show", "--format=%B", "-U0", c], cwd=ROOT, capture_output=True, text=True, errors="ignore").stdout; cur = ""
        for l in d.split("\n"):
            if l.startswith("+++ "): cur = l[6:]
            elif l.startswith("+"):
                if not ignored(cur): n += 1; scan_line(f"{c[:7]}:{cur}", l[1:], False, reg)
            elif not l.startswith(("-", "@@", "diff", "index", "---", "new file", "deleted", "Binary", "similarity", "rename", "old mode", "new mode")) :
                scan_line(f"{c[:7]}:message", l, False, reg)
        names = subprocess.run(["git", "show", "--name-only", "--diff-filter=AM", "--format=", c], cwd=ROOT, capture_output=True, text=True).stdout.split()
        for f in names:
            if BAD_EXT.search(f) and f not in ALLOW_FILES and not f.startswith("tests/shared/"): fail(f"{c[:7]}:{f}", "forbidden-file-type-in-history")
    return len(revs)
def authors(rng):
    fmt = "%an <%ae>|%cn <%ce>"; rev = ["HEAD"] if rng in (None, "ROOT") else [rng]
    for l in subprocess.run(["git", "log", "--format=" + fmt] + rev, cwd=ROOT, capture_output=True, text=True).stdout.split("\n"):
        for part in filter(None, l.split("|")):
            m = re.search(r"<(.*)>", part)
            if m and not NOREPLY.match(m.group(1)): fail("git-identity", "non-noreply-author-or-committer-email")
def points_check():
    p = os.environ.get("KODIAQ_PRIVATE_POINTS")
    if not p or not os.path.exists(p): return "skipped (KODIAQ_PRIVATE_POINTS not set)"
    pts = set()
    for r in csv.DictReader(open(p, newline="", encoding="utf-8", errors="ignore")):
        try: pts.add((round(float(r["lat"]), 3), round(float(r["lon"]), 3)))
        except Exception: pass
    for a in CFG["anchors"]:
        if a["kind"] == "fictional" and a["lat"] == 0: continue
        d = min((km((a["lat"], a["lon"]), q) for q in pts), default=1e9) - a["radius_km"]
        if d < (2 if a["kind"] == "landmark" else 5): fail("tools/privacy_allow_coords.json", f"anchor '{a['name']}' is within {'2' if a['kind']=='landmark' else '5'} km of your real journeys")
    return f"checked against {len(pts)} private points"
ap = argparse.ArgumentParser(); ap.add_argument("--tree", action="store_true"); ap.add_argument("--history"); ap.add_argument("--authors", nargs="?", const="ROOT"); a = ap.parse_args()
TERMS = terms(); reg = registry_hosts(); out = []
if a.tree: out.append(f"tree: {tree(reg)} text files scanned")
if a.history: out.append(f"history {a.history}: {history(a.history, reg)} commits scanned")
if a.authors: authors(a.authors); out.append("authors checked")
if a.tree or a.history: out.append("proximity: " + points_check())
out.append(f"private terms loaded: {len(TERMS)}")
print("\n".join(out))
seen = set()
for w, r in fails:
    if (w, r) not in seen: seen.add((w, r)); print("FAIL", w, r)
print("PRIVACY AUDIT", "FAILED (%d findings)" % len(seen) if fails else "PASSED"); sys.exit(1 if fails else 0)
