"""diag.3 fix-up 2: gate and test-runner honesty (Codex G1, G2, G3). Every block FAILED on a993d5f."""
import hashlib, json, os, pathlib, subprocess, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent; FAILS = []
def check(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c: FAILS.append(m)
def run(cmd, env=None, cwd=ROOT):
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, env={**os.environ, **(env or {})}); return r.returncode, r.stdout + r.stderr
NODE = subprocess.run(["bash", "-c", "command -v node"], capture_output=True, text=True).stdout.strip() or subprocess.run([sys.executable, "-c", "import playwright,os;print(os.path.join(os.path.dirname(playwright.__file__),'driver','node'))"], capture_output=True, text=True).stdout.strip()   # same fallback as tests/run.sh
FIX = ROOT / "tests" / "fixtures" / "v2-sw.js"; REAL_SHA = "426035d0e2645226bb7b1da38f52ef7fc73a3467f33cc8651b65d63e14a83e37"

# ---------- G1: the isolation test identifies the real V2 worker by sha256 against the archived copy ----------
check(FIX.exists() and hashlib.sha256(FIX.read_bytes()).hexdigest() == REAL_SHA, "G1: tests/fixtures/v2-sw.js is the archived V2 worker (sha256 426035d0...)")
CUR = "kodiaq-intelligence-v2-shell-2.0.0-alpha.2"
SUBST = ("self.addEventListener('install', e => e.waitUntil(caches.open('" + CUR + "')));\n"
         "self.addEventListener('activate', e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => n.startsWith('kodiaq-intelligence-v2-shell-') && n !== '" + CUR + "').map(n => caches.delete(n))))));\n")
with tempfile.TemporaryDirectory() as home:
    d = pathlib.Path(home, "kodiaq-obd-v2"); d.mkdir(); (d / "sw.js").write_text(SUBST)
    rc, out = run([NODE, "tests/test_sw_isolation.cjs"], {"HOME": home, "KODIAQ_V2_SW": ""})
    check(rc == 3 and "INCOMPLETE" in out, f"G1: a look-alike worker at the default location is INCOMPLETE, not a pass (exit {rc})")
with tempfile.TemporaryDirectory() as home:
    d = pathlib.Path(home, "kodiaq-obd-v2"); d.mkdir(); (d / "sw.js").write_bytes(FIX.read_bytes())
    rc, out = run([NODE, "tests/test_sw_isolation.cjs"], {"HOME": home, "KODIAQ_V2_SW": ""})
    check(rc == 0 and "426035d0e2645226" in out, f"G1 control: the real worker at the default location passes (exit {rc})")
with tempfile.TemporaryDirectory() as home:
    rc, out = run([NODE, "tests/test_sw_isolation.cjs"], {"HOME": home, "KODIAQ_V2_SW": ""})
    check(rc == 0 and "archived copy" in out, f"G1: with the sibling folder gone, the archived copy is the official identity and every check runs (exit {rc})")
rc, out = run([NODE, "tests/test_sw_isolation.cjs"], {"KODIAQ_V2_SW": str(FIX)})
check(rc == 3 and "override" in out, f"G1: an override is never a pass, even with the real bytes (exit {rc})")

# ---------- G2: exit 3 (INCOMPLETE) survives tests/run.sh and the gate ----------
rc, out = run(["bash", "tests/run.sh"], {"KOBD_STOP_AFTER": "isolation", "KODIAQ_V2_SW": str(ROOT / "nonexistent-v2-sw.js"), "KOBD_OUT": tempfile.mkdtemp()})
check(rc == 3 and "STOPPED AFTER isolation" in out, f"G2: run.sh carries on after an INCOMPLETE suite and ends with exit 3 (exit {rc})")
sys.path.insert(0, str(ROOT / "tools"))
try:
    import gate_logic as g
    check([g.status_for_rc(x) for x in (0, 1, 3, 2)] == ["PASS", "FAIL", "INCOMPLETE", "FAIL"], "G2: gate maps exit 0 PASS, 3 INCOMPLETE, anything else FAIL")
    check(g.exit_code([("PASS", "a", ""), ("INCOMPLETE", "b", "")]) == 2 and g.exit_code([("FAIL", "a", ""), ("INCOMPLETE", "b", "")]) == 1 and g.exit_code([("PASS", "a", "")]) == 0, "G2: gate exit codes: failed 1 before incomplete 2 before pass 0")
    # G3
    check(g.sbom_date_status("2026-12-13", "2026-12-13") == "PASS" and g.sbom_date_status("2026-12-14", "2026-12-13") == "PASS", "G3: an SBOM dated on or after the commit date passes")
    check(g.sbom_date_status("2026-12-02", "2026-12-13") == "FAIL" and g.sbom_date_status("", "2026-12-13") == "FAIL" and g.sbom_date_status("13/12/2026", "2026-12-13") == "FAIL", "G3: an SBOM dated before the commit date (or undated / not ISO) FAILS")
except ImportError as e:
    check(False, f"G2/G3: tools/gate_logic.py is missing ({e})")
src = (ROOT / "tools" / "release_gate.py").read_text()
check("gate_logic" in src and "sbom_date_status" in src and "status_for_rc" in src and "exit_code" in src, "G2/G3: tools/release_gate.py uses gate_logic for the SBOM date, suite exit codes and its own exit code")

# ---------- fix-up 3 (Codex re-review of fe337a9) ----------
# F2: a stopped-early run can never be a pass: run.sh exits 3 even with the REAL worker, and the gate strips the hook from every child environment
rc, out = run(["bash", "tests/run.sh"], {"KOBD_STOP_AFTER": "isolation", "KODIAQ_V2_SW": "", "KOBD_OUT": tempfile.mkdtemp()})
check(rc == 3 and "STOPPED AFTER isolation" in out, f"F2: run.sh stopped early by KOBD_STOP_AFTER exits 3 (INCOMPLETE) even with the real worker (exit {rc})")
try:
    check("KOBD_STOP_AFTER" not in g.child_env({"KOBD_STOP_AFTER": "isolation", "PATH": "/bin"}, {"X": "1"}) and g.child_env({"A": "1"}, {"B": "2"}) == {"A": "1", "B": "2"}, "F2: gate child environments never carry KOBD_STOP_AFTER (other variables kept)")
except AttributeError as e:
    check(False, f"F2: tools/gate_logic.py has no child_env ({e})")
check("child_env(os.environ" in src, "F2: release_gate.py builds EVERY child environment through child_env")
# F5: an impossible calendar date is not a date
check(g.sbom_date_status("2026-12-32", "2026-12-13") == "FAIL" and g.sbom_date_status("2026-02-30", "2026-02-01") == "FAIL" and g.sbom_date_status("2026-12-13", "2026-13-01") == "FAIL", "F5: SBOM date 2026-12-32 / 2026-02-30 (or an impossible commit date) fails")
check(g.sbom_date_status("2026-12-13", "2026-12-13") == "PASS" and g.sbom_date_status("2028-02-29", "2026-12-13") == "PASS" and g.sbom_date_status("2026-12-12", "2026-12-13") == "FAIL", "F5 control: a real date on or after the commit date passes, earlier fails")
# fix-up 4 (G-D): the cache NAME must differ from production's
check(g.cache_name_status("kodiaq-obd-v41", "kodiaq-obd-v40") == "PASS" and g.cache_name_status("kodiaq-obd-v40", "kodiaq-obd-v40") == "FAIL" and g.cache_name_status("kodiaq-obd-v41", "bogus") == "FAIL" and g.cache_name_status(None, "kodiaq-obd-v40") == "FAIL", "fix-up 4: the gate fails when the cache name equals production's (or either is unreadable)")
check("cache_name_status" in src and "git show origin/main:sw.js" in src, "fix-up 4: release_gate.py compares the cache name with origin/main's sw.js")
# F4: the whole file works with only Playwright's bundled Node (no `node` on PATH)
if not os.environ.get("GATE_LOGIC_NESTED"):
    r = subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve())], capture_output=True, text=True, cwd=ROOT, env={**os.environ, "PATH": "/usr/bin:/bin", "GATE_LOGIC_NESTED": "1"})
    check(r.returncode == 0 and "FileNotFoundError" not in r.stdout + r.stderr and "RESULT ALL OK" in r.stdout, f"F4: test_gate_logic.py passes with PATH=/usr/bin:/bin (only Playwright's bundled Node; exit {r.returncode})")
print("RESULT", "ALL OK" if not FAILS else f"{len(FAILS)} FAILED"); sys.exit(1 if FAILS else 0)
