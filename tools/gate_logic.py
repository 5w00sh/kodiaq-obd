"""Pure decision rules of tools/release_gate.py, kept apart so tests/test_gate_logic.py can exercise them without running the gate."""
import datetime, re

def status_for_rc(rc):
    """A suite's exit code as a gate status: 0 PASS, 3 INCOMPLETE (the suite says part of it could not run: never a pass), anything else FAIL."""
    return "PASS" if rc == 0 else "INCOMPLETE" if rc == 3 else "FAIL"

def child_env(env, extra=None):
    """Environment for every child process of the gate: test-only hooks (KOBD_STOP_AFTER shortens tests/run.sh) must never reach a gated run, or a partial run could be counted as a pass."""
    e = {k: v for k, v in {**env, **(extra or {})}.items() if k != "KOBD_STOP_AFTER"}
    return e

def sbom_date_status(generated, commit_date):
    """docs/SBOM.json `generated` (ISO YYYY-MM-DD) must be on or after the date of the commit being gated, otherwise it describes an older build. Undated or not-ISO = FAIL."""
    iso = re.compile(r"\d{4}-\d{2}-\d{2}")
    def real(d):                                  # fix-up 3: shape AND a real calendar date (2026-12-32 is not one)
        if not isinstance(d, str) or not iso.fullmatch(d): return False
        try: datetime.date.fromisoformat(d); return True
        except ValueError: return False
    if not real(generated) or not real(commit_date):
        return "FAIL"
    return "PASS" if generated >= commit_date else "FAIL"

def cache_name_status(new_name, production_name):
    """fix-up 4 (G-D): the new build's service-worker cache must have a name that differs from the one production (origin/main) serves from, otherwise an update that fails would be judged against the very cache that
    is serving the old page. Missing/unreadable names are FAIL (production unknown is INCOMPLETE, decided by the caller)."""
    pat = re.compile(r"kodiaq-obd-v\d+")
    if not isinstance(new_name, str) or not pat.fullmatch(new_name) or not isinstance(production_name, str) or not pat.fullmatch(production_name): return "FAIL"
    return "PASS" if new_name != production_name else "FAIL"

def exit_code(results):
    """results: (status, name, detail). Any FAIL = 1 (failures win over incomplete results), else any INCOMPLETE = 2, else 0."""
    st = [r[0] for r in results]
    return 1 if "FAIL" in st else 2 if "INCOMPLETE" in st else 0
