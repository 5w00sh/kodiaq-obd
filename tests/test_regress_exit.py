"""v6.7.5b: the regression runner's exit status reaches the caller: directly, through `set -o pipefail` pipelines, and through the EXIT_CODE line /
regress-last.json that survive a plain pipe (which, in a shell, always reports the LAST command's status: that is shell behaviour, not something a program can change)."""
import json, pathlib, subprocess, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent; R = [sys.executable, str(ROOT / "tools" / "regress.py")]
bad = 0
def check(c, m):
    global bad; print(("PASS " if c else "FAIL ") + m); bad += (not c)
def sh(cmd): return subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, cwd=ROOT)
for n in (0, 1, 2, 3):
    p = subprocess.run(R + ["--exit-selftest", str(n)], capture_output=True, text=True, cwd=ROOT)
    check(p.returncode == n, f"direct run returns {n}")
    check(p.stdout.strip().splitlines()[-1].startswith(f"EXIT_CODE={n} "), f"last output line reports EXIT_CODE={n}")
    check(json.loads((ROOT / "tests" / "out" / "regress-last.json").read_text())["exit_code"] == n, f"regress-last.json records {n}")
    q = sh(f"set -o pipefail; {sys.executable} tools/regress.py --exit-selftest {n} | tail -1"); check(q.returncode == n, f"with pipefail, `| tail -1` returns {n}")
    g = sh(f"set -o pipefail; {sys.executable} tools/regress.py --exit-selftest {n} | grep EXIT_CODE"); check(g.returncode == n or (n == 0 and g.returncode == 0), f"with pipefail, `| grep` returns {n}")
    plain = sh(f"{sys.executable} tools/regress.py --exit-selftest {n} | tail -1"); check(plain.returncode == 0, "without pipefail a pipe reports the pipe's own status (shell behaviour, so automation must use pipefail or the EXIT_CODE line)")
    check(plain.stdout.strip().startswith(f"EXIT_CODE={n} "), f"...but the piped output still carries EXIT_CODE={n}")
raise SystemExit(1 if bad else 0)
