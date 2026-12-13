"""Pure decision rules of tools/release_gate.py, kept apart so tests/test_gate_logic.py can exercise them without running the gate."""
import re

def status_for_rc(rc):
    """A suite's exit code as a gate status: 0 PASS, 3 INCOMPLETE (the suite says part of it could not run: never a pass), anything else FAIL."""
    return "PASS" if rc == 0 else "INCOMPLETE" if rc == 3 else "FAIL"

def sbom_date_status(generated, commit_date):
    """docs/SBOM.json `generated` (ISO YYYY-MM-DD) must be on or after the date of the commit being gated, otherwise it describes an older build. Undated or not-ISO = FAIL."""
    iso = re.compile(r"\d{4}-\d{2}-\d{2}")
    if not isinstance(generated, str) or not iso.fullmatch(generated) or not isinstance(commit_date, str) or not iso.fullmatch(commit_date):
        return "FAIL"
    return "PASS" if generated >= commit_date else "FAIL"

def exit_code(results):
    """results: (status, name, detail). Any FAIL = 1 (failures win over incomplete results), else any INCOMPLETE = 2, else 0."""
    st = [r[0] for r in results]
    return 1 if "FAIL" in st else 2 if "INCOMPLETE" in st else 0
