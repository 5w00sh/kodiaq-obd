#!/usr/bin/env python3
"""Local release gate (SI-1). Runs on the developer's machine before any deployment; it changes nothing and needs no network or repository setting.
It checks what a push to the published branch would ship: version and cache consistency, the precache list, vendored-library licences and hashes against the
software bill of materials, forbidden code patterns, the closed list of OBD commands, the privacy audit (a zero-term audit is INCOMPLETE, never a pass) and,
with --full, the complete Imperial and Metric regression suites and the upgrade/rollback rehearsal.

  python3 tools/release_gate.py --base d190d3d            quick checks (about a minute)
  python3 tools/release_gate.py --base d190d3d --full     adds the full suites and the rehearsal (long)
  python3 tools/release_gate.py --update-sbom             rewrite docs/SBOM.json hashes after an intentional change to a vendored file

Private inputs (never printed): KODIAQ_PRIVATE_TERMS, KODIAQ_PRIVATE_POINTS. Exit status 0 only when every check passed and nothing is INCOMPLETE."""
import argparse, datetime, hashlib, json, os, re, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from gate_logic import status_for_rc, sbom_date_status, exit_code, child_env, cache_name_status
results = []                                   # (status, name, detail)  status: PASS FAIL INCOMPLETE
def rec(status, name, detail=""): results.append((status, name, detail)); print(f"{status:10} {name}" + (f"  [{detail}]" if detail else ""))
def sh(cmd, env=None, check=False):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, env=child_env(os.environ, env)); return r.returncode, (r.stdout + r.stderr)
def read(p): return open(os.path.join(ROOT, p), encoding="utf-8").read()
def sha(p): return hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest()

ap = argparse.ArgumentParser(); ap.add_argument("--base", default="origin/main", help="the currently deployed commit or ref"); ap.add_argument("--full", action="store_true"); ap.add_argument("--update-sbom", action="store_true")
a = ap.parse_args()
SBOM = "docs/SBOM.json"

if a.update_sbom:
    s = json.load(open(SBOM))
    for c in s["components"]:
        for f in c["files"]: f["sha256"] = sha(f["path"])
    # F5: the label and date follow the build too (the gate fails when the label differs from APP_VERSION)
    s["app"] = "Kodiaq OBD " + re.search(r"const APP_VERSION = '([^']+)'", read("index.html")).group(1); s["generated"] = datetime.date.today().isoformat()
    json.dump(s, open(SBOM, "w"), indent=2); open(SBOM, "a").write("\n"); print("SBOM hashes, label and date rewritten"); sys.exit(0)

# 1. working tree and identity
rc, out = sh("git status --porcelain"); rec("PASS" if not out.strip() else "FAIL", "working tree is clean (the gate tests exactly what would be committed)", "" if not out.strip() else f"{len(out.splitlines())} changed path(s)")
rc, out = sh("git symbolic-ref -q HEAD"); rec("PASS" if rc == 0 else "FAIL", "HEAD is on a branch, not detached")
rc, out = sh(f"git rev-parse --verify -q {a.base}^{{commit}}"); base_ok = rc == 0
rec("PASS" if base_ok else "FAIL", f"base ref {a.base} exists (the rollback target)")
rc, out = sh(f"git merge-base --is-ancestor {a.base} HEAD"); rec("PASS" if rc == 0 else "FAIL", "the release builds on the deployed commit (a fast-forward, no history rewrite)")

# 2. version and cache consistency
html, sw = read("index.html"), read("sw.js")
ver = re.search(r"const APP_VERSION = '([^']+)'", html).group(1); cache = int(re.search(r"const C = 'kodiaq-obd-v(\d+)'", sw).group(1))
rc, old_sw = sh(f"git show {a.base}:sw.js") if base_ok else (1, "")
old_cache = int(re.search(r"const C = 'kodiaq-obd-v(\d+)'", old_sw).group(1)) if rc == 0 and re.search(r"const C = 'kodiaq-obd-v(\d+)'", old_sw) else None
rc, old_html = sh(f"git show {a.base}:index.html") if base_ok else (1, "")
old_ver = (re.search(r"const APP_VERSION = '([^']+)'", old_html) or [None, None])[1] if rc == 0 else None
rec("PASS" if old_cache is not None and cache > old_cache else "FAIL", "service-worker cache name is higher than the deployed one", f"v{old_cache} -> v{cache}")
rc, prod_sw = sh("git show origin/main:sw.js"); pm = re.search(r"const C = '(kodiaq-obd-v\d+)'", prod_sw) if rc == 0 else None      # production = origin/main, whatever --base says
rec(cache_name_status(f"kodiaq-obd-v{cache}", pm.group(1)) if pm else "INCOMPLETE", "service-worker cache NAME differs from production's (origin/main): a failed update can never touch the cache serving the live page", f"production {pm.group(1) if pm else 'unknown'} -> kodiaq-obd-v{cache}")
rec("PASS" if old_ver and ver != old_ver else "FAIL", "APP_VERSION differs from the deployed version", f"{old_ver} -> {ver}")
files = re.findall(r"'\./([^']*)'", re.search(r"const FILES = \[(.*?)\];", sw, re.S).group(1))
missing = [f for f in files if f and not os.path.exists(os.path.join(ROOT, f))]
rec("PASS" if not missing else "FAIL", "every precached file exists", ", ".join(missing))
tags = set(re.findall(r'<script src="([^"]+)"', html)); notcached = sorted(t for t in tags if t not in files and not t.startswith("http"))
rec("PASS" if not notcached else "FAIL", "every script the page loads is in the precache list (offline works)", ", ".join(notcached))
rec("PASS" if not re.search(r'<(script|link)[^>]+(src|href)="https?://', html) else "FAIL", "no external script, stylesheet, font or CDN")

# 3. vendored software: licence file, hashes and versions against the bill of materials
sbom = json.load(open(os.path.join(ROOT, SBOM)))
rec("PASS" if sbom.get("app") == "Kodiaq OBD " + ver else "FAIL", "the software bill of materials names this build (label equals APP_VERSION)", f"SBOM '{sbom.get('app')}' vs APP_VERSION '{ver}'")
rc, cd = sh("git log -1 --format=%cs HEAD")                  # fix-up 2 (G3): the SBOM must not be older than the commit it describes
rec(sbom_date_status(sbom.get("generated"), cd.strip()) if rc == 0 else "FAIL", "the software bill of materials is dated on or after the commit being gated", f"SBOM {sbom.get('generated')} vs commit {cd.strip()}")
bad = []
for c in sbom["components"]:
    for f in c["files"]:
        if not os.path.exists(os.path.join(ROOT, f["path"])): bad.append("missing " + f["path"]); continue
        if sha(f["path"]) != f["sha256"]: bad.append("hash differs " + f["path"])
rec("PASS" if not bad else "FAIL", "every component in docs/SBOM.json matches its file hash", "; ".join(bad))
listed = {f["path"] for c in sbom["components"] for f in c["files"]}
vend = {os.path.join("vendor", f) for f in os.listdir(os.path.join(ROOT, "vendor"))}
rec("PASS" if vend <= listed else "FAIL", "nothing in vendor/ is missing from the bill of materials", ", ".join(sorted(vend - listed)))
rec("PASS" if all(any(os.path.basename(f["path"]).lower().startswith(("license", "licence")) for f in c["files"]) for c in sbom["components"] if c.get("vendored")) else "FAIL", "every vendored library ships its licence text")
lv = re.search(r"Leaflet (\d+\.\d+\.\d+)", read("vendor/leaflet.js")[:400])
decl = next(c["version"] for c in sbom["components"] if c["name"] == "Leaflet")
rec("PASS" if lv and lv.group(1) == decl else "FAIL", "vendored Leaflet version matches the bill of materials", f"{lv.group(1) if lv else '?'} vs {decl}")
pop = [f for f in ["index.html"] + [f"road/{x}" for x in os.listdir(os.path.join(ROOT, "road")) if x.endswith(".js")] if re.search(r"bindPopup|bindTooltip|L\.popup|openPopup|setPopupContent", read(f))]
rec("PASS" if not pop else "FAIL", "no Leaflet popup or tooltip use (keeps CVE-2025-69993 unreachable; SEC-001)", ", ".join(pop))

# 4. forbidden code patterns and ratchets
code = {f: read(f) for f in ["index.html", "sw.js"] + [f"road/{x}" for x in os.listdir(os.path.join(ROOT, "road")) if x.endswith(".js")]}
hits = [f for f, t in code.items() if re.search(r"\beval\(|new Function\(|document\.write\(|insertAdjacentHTML|importScripts\(\s*['\"]https?:", t)]
rec("PASS" if not hits else "FAIL", "no eval, Function constructor, document.write or insertAdjacentHTML", ", ".join(hits))
inner = sum(t.count("innerHTML") for t in code.values()); BASE_INNER = 46
rec("PASS" if inner <= BASE_INNER else "FAIL", "innerHTML use does not grow (ratchet toward SI-4)", f"{inner} now, limit {BASE_INNER}")
# OBD commands: a closed list of read-only requests. Mode 04 (clear codes) is a KNOWN exception until the gateway (SI-3) removes it from the public build.
cmds = set(re.findall(r"""cmd\(\s*['"`]([0-9A-Za-z]+)""", html))
allowed = {"ATDPN", "ATRV", "ATZ", "03", "07", "0A", "0902", "0100", "01", "04"}
extra = sorted(c for c in cmds if c not in allowed and not re.fullmatch(r"01[0-9A-F]{0,2}", c))
rec("PASS" if not extra else "FAIL", "the app only sends known OBD request types (04 is the recorded SI-3 exception)", ", ".join(extra))
rec("PASS" if not re.search(r"cmd\(\s*['\"`](2[0-9A-F]|3[0-9A-F]|1[0-4])", html) else "FAIL", "no write, actuator, coding or session-control service requests")

# 5. the privacy gate (private inputs are never printed)
env = {}
tf = os.environ.get("KODIAQ_PRIVATE_TERMS") or os.path.expanduser("~/.config/kodiaq-private/terms.txt")
if os.path.exists(tf): env["KODIAQ_PRIVATE_TERMS"] = tf
pf = os.environ.get("KODIAQ_PRIVATE_POINTS") or os.path.expanduser("~/.config/kodiaq-private/points.csv")
if os.path.exists(pf): env["KODIAQ_PRIVATE_POINTS"] = pf
rng = f"{a.base}..HEAD" if base_ok else "ROOT"
rc, out = sh(f"python3 tools/privacy_audit.py --tree --history {rng} --authors {rng}", env)
terms_n = re.search(r"private terms loaded: (\d+)", out); points = re.search(r"proximity: (.*)", out)
rec("PASS" if rc == 0 else "FAIL", "privacy audit: tree, added history and author identities", f"{terms_n.group(0) if terms_n else 'terms: ?'}")
rec("PASS" if terms_n and int(terms_n.group(1)) > 0 else "INCOMPLETE", "privacy audit ran with the private terms loaded (zero terms is never a pass)")
rec("PASS" if points and points.group(1).startswith("checked") else "INCOMPLETE", "private-points proximity check", points.group(1)[:40] if points else "")

# 6. quick tests (always) and the full suites (--full)
NODE = subprocess.run(["bash", "-c", "command -v node || python3 -c 'import playwright,os;print(os.path.join(os.path.dirname(playwright.__file__),\"driver\",\"node\"))'"], capture_output=True, text=True).stdout.strip()
quick = [f"{NODE} tests/test_report_leaks.cjs", f"{NODE} tests/test_fuelledger.cjs", f"{NODE} tests/test_privacy_core.cjs",
         "cd tests && python3 test_driver_safety.py", "cd tests && python3 test_reporting.py", "cd tests && python3 test_pdf_render.py"]
# test_core_parity.cjs is retired (V2 is being retired; tests/test_golden.cjs pins the shared algorithms' behaviour). The isolation test stays until V2's Pages deployment is gone.
rc, out = sh(f"{NODE} tests/test_sw_isolation.cjs"); inputs = " | ".join(l[6:90] for l in out.splitlines() if l.startswith("INPUT ")); counts = next((l for l in out.splitlines() if l.startswith("discovered")), "no count line")
print(out.strip())
rec(status_for_rc(rc), "test test_sw_isolation.cjs (real V2 worker, every check executed)", counts)
for c in quick:
    rc, out = sh(c); name = c.split()[-1] if "cd tests" not in c else c.split("&& ")[1]
    rec("PASS" if rc == 0 else "FAIL", "test " + name, "" if rc == 0 else out.strip().splitlines()[-1][:80])
if a.full:
    for label, c in [("Imperial suite (tests/run.sh)", "bash tests/run.sh"), ("Metric suite (tests/run-metric.sh)", "bash tests/run-metric.sh")]:
        rc, out = sh(c); m = re.findall(r"(\d[\d,]*) PASS[, ]+(\d+) FAIL", out); rec(status_for_rc(rc), label, f"exit {rc}")      # run.sh exits 3 when a suite was INCOMPLETE and nothing failed
    rc, out = sh(f"ROLLBACK_REF={a.base} python3 tools/verify_deploy.py {a.base}"); rec(status_for_rc(rc), "upgrade and rollback rehearsal (tools/verify_deploy.py)", f"exit {rc}")
else:
    rec("INCOMPLETE", "full Imperial and Metric suites and the rehearsal were NOT run (use --full before any deployment)")

print()
bad = [r for r in results if r[0] == "FAIL"]; inc = [r for r in results if r[0] == "INCOMPLETE"]
print(f"{len([r for r in results if r[0] == 'PASS'])} passed, {len(bad)} failed, {len(inc)} incomplete")
code = exit_code(results)
if code == 1: print("RELEASE GATE: FAILED")
elif code == 2: print("RELEASE GATE: INCOMPLETE (not a pass; see the INCOMPLETE lines)")
else: print("RELEASE GATE: PASSED")
sys.exit(code)
