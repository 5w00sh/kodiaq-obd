#!/usr/bin/env python3
"""Autonomous regression runner (permanent engineering capability for Claude Code, Codex and humans).  One command, one summary, one manifest.

  python3 tools/regress.py --release            full verification of a CLEAN committed tree (the only mode that can say VERIFIED for a release)
  python3 tools/regress.py --full               the same suites on the working tree (uncommitted work allowed; reported as such)
  python3 tools/regress.py --smoke              development only: Node suites + a few fast browser suites. NEVER verification.
  python3 tools/regress.py --only connect gateway   development only: suites whose name contains any word. NEVER verification.
  Options: --workers N (default: min(4, CPUs/3, free-RAM/1.5 GB))  --baseline REF (deployed build for the rehearsal/gate, default origin/main)  --sequential (= --workers 1)

What it runs (derived from tests/run.sh and tests/run-metric.sh so they cannot drift): every Node suite, every browser suite in Imperial and Metric units, the privacy audit,
the release gate (tools/release_gate.py) and the upgrade/rollback rehearsal (tools/verify_deploy.py).  Every suite runs in its own process with its OWN output directory,
temp directory, browser profile (Playwright contexts are in-memory) and web-server port (port 0), so parallel runs share nothing.  A suite that fails under parallel load
is re-run ALONE once; if it then passes it is reported UNSTABLE and still counts as a failure for --release (nothing is hidden, nothing is weakened).
Evidence integrity: the working tree is fingerprinted as a git tree id (same id a commit of that tree would have) before, during and after the run.  If the tree changes the
affected results are INVALIDATED.  A manifest only ever describes the exact tree it ran on; nothing is inherited from another revision.
Outputs: tests/out/regress-<time>/manifest.json, report.md, report.html, suites/<name>.log, plus tests/out/regress-history.jsonl (duration and result history).
Exit status (also written to tests/out/regress-last.json and printed as the LAST line `EXIT_CODE=n VERDICT=...`; a pipe such as `| tail` hides it unless `set -o pipefail`): 0 verified (release/full) or all selected passed (development modes, still labelled NOT VERIFICATION), 1 failures, 2 incomplete, 3 invalidated."""
import argparse, concurrent.futures as cf, datetime, html, json, os, pathlib, platform, re, shutil, subprocess, sys, tempfile, threading, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
OUTROOT = TESTS / "out"
LEDGER = ROOT / "docs" / "EVIDENCE_LEDGER.json"
EVIDENCE_CLASSES = ("SYNTHETIC", "PIXEL-ONLY", "PIXEL+SIM-BT", "PHYSICAL")
SMOKE_PY = ("test_connect.py", "test_conn_sim.py", "test_demo.py", "test_driver_safety.py", "test_reporting.py", "test_dtc.py")
DEFAULT_DUR = {"test_engine_cycle.py": 120, "test_layouts.py": 200, "rehearsal": 150}      # scheduling hints only (longest first) until history exists


def git(*a, env=None, check=True):
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, env=env)
    if check and r.returncode: raise RuntimeError("git " + " ".join(a) + ": " + r.stderr.strip())
    return r.stdout.strip()


def tree_id():
    """Content fingerprint of the working tree (tracked + untracked, .gitignore honoured): the tree object id a commit of it would have."""
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(d, "idx"))
        git("add", "-A", env=env); return git("write-tree", env=env)


def parse_script(path, label, env):
    """Suites from a run script: '"$NODE" x.cjs' and 'python3 x.py [args]' lines."""
    out = []
    for ln in (TESTS / path).read_text().splitlines():
        ln = ln.strip()
        m = re.match(r'^"\$NODE"\s+(\S+\.cjs)\s*$', ln)
        if m: out.append(dict(name=f"{label}:{m[1]}", kind="node", args=[m[1]], env=dict(env), file=m[1])); continue
        m = re.search(r'python3\s+(\S+\.py)(.*)$', ln)
        if m and not ln.startswith("#"):
            f = m[1]; args = m[2].split()
            nm = pathlib.Path(f).name + (" " + " ".join(args) if args else "")
            out.append(dict(name=f"{label}:{nm}", kind="py", args=[f, *args], env=dict(env), file=f))
    return out


def discover(baseline):
    suites = parse_script("run.sh", "imperial", {}) + parse_script("run-metric.sh", "metric", {"KOBD_UNITS": "metric"})
    for s in suites: s.update(group="browser" if s["kind"] == "py" else "node", mandatory=True, evidence="SYNTHETIC", cwd=TESTS, timeout=1500)
    suites.append(dict(name="gate:release_gate.py", kind="tool", args=["../tools/release_gate.py", "--base", baseline], env={}, file="release_gate.py", group="tool", mandatory=True, evidence="SYNTHETIC", cwd=TESTS, timeout=900))
    suites.append(dict(name="rehearsal:verify_deploy.py", kind="tool", args=["../tools/verify_deploy.py", baseline], env={"ROLLBACK_REF": baseline}, file="verify_deploy.py", group="tool", mandatory=True, evidence="SYNTHETIC", cwd=TESTS, timeout=1500))
    listed = {s["file"] for s in suites}
    unlisted = sorted(p.name for p in TESTS.glob("test_*") if p.suffix in (".py", ".cjs") and p.name not in listed and p.name != "test_*.py")
    return suites, unlisted


def tool_versions():
    v = {"python": platform.python_version(), "os": platform.platform(), "cpus": os.cpu_count(), "git": git("--version")}
    try:
        import playwright, importlib.metadata as md; v["playwright"] = md.version("playwright")
        v["node"] = subprocess.run([str(pathlib.Path(playwright.__file__).parent / "driver" / "node"), "-v"], capture_output=True, text=True).stdout.strip()
    except Exception as e: v["playwright"] = "unknown: " + str(e)[:40]
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p: b = p.chromium.launch(); v["chromium"] = b.version; b.close()
    except Exception as e: v["chromium"] = "unknown"
    return v


def default_workers():
    cpus = os.cpu_count() or 2; mem = 4
    try:
        for ln in open("/proc/meminfo"):
            if ln.startswith("MemAvailable"): mem = int(ln.split()[1]) / 1048576 / 1.5
    except Exception: pass
    return max(1, min(4, cpus // 3, int(mem)))


def run_one(s, rundir, tag=""):
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", s["name"]) + tag
    out = rundir / "suites" / name; out.mkdir(parents=True, exist_ok=True); tmp = rundir / "tmp" / name; tmp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, KOBD_OUT=str(out), TMPDIR=str(tmp), PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0", **s["env"])
    node = None
    if s["kind"] == "node":
        import playwright; node = shutil.which("node") or str(pathlib.Path(playwright.__file__).parent / "driver" / "node"); cmd = [node, *s["args"]]
    else: cmd = [sys.executable, *s["args"]]
    t0 = time.time(); log = rundir / "suites" / (name + ".log")
    try:
        with open(log, "w") as f: r = subprocess.run(cmd, cwd=s["cwd"], env=env, stdout=f, stderr=subprocess.STDOUT, timeout=s["timeout"]); rc = r.returncode
    except subprocess.TimeoutExpired: rc = 124
    dur = time.time() - t0; text = log.read_text(errors="replace")
    pas = len(re.findall(r"^\s*PASS\b", text, re.M)); fail = len(re.findall(r"^\s*FAIL\b", text, re.M)); inc = len(re.findall(r"^\s*INCOMPLETE\b", text, re.M)); skip = len(re.findall(r"^\s*SKIP", text, re.M))
    if s["kind"] == "tool" and "release_gate" in s["file"]:                                    # regress runs the full suites itself: that gate line is not a gap here
        inc -= len(re.findall(r"^\s*INCOMPLETE\s+full Imperial and Metric suites", text, re.M))
    fm = re.findall(r"^\s*FAIL\b.*$", text, re.M)[:3]
    return dict(name=s["name"], rc=rc, dur=round(dur, 1), passed=pas, failed=fail, incomplete=inc, skipped=skip, log=str(log.relative_to(rundir)), first_failures=[x.strip()[:200] for x in fm],
                timed_out=(rc == 124))


def classify(r):
    if r["timed_out"]: return "failed"
    if r["rc"] == 0 and r["failed"] == 0: return "incomplete" if r["incomplete"] else "passed"
    if r["rc"] == 2 and r["failed"] == 0 and r["incomplete"]: return "incomplete"
    return "failed"


def history_load():
    p = OUTROOT / "regress-history.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def redact_text(t):
    ns = privacy_rules(); found = {}
    for name, rx in ns["RULES"].items():
        if name in ("uk-registration", "vin", "infrastructure-name"): continue      # source-tree rules that do not apply to a generated report
        t, n = rx.subn(f"[redacted:{name}]", t)
        if n: found[name] = found.get(name, 0) + n
    return t, found


def privacy_rules():
    src = (ROOT / "tools" / "privacy_audit.py").read_text().split("fails = []")[0]; ns = {"__file__": str(ROOT / "tools" / "privacy_audit.py")}; exec(compile(src, "privacy_audit", "exec"), ns)
    return ns


def redact_reports(files):
    found = {}
    for f in files:
        t, n = redact_text(f.read_text()); f.write_text(t)
        for k, v in n.items(): found[k] = found.get(k, 0) + v
    return found


def finish(code, verdict, rundir):
    """The ONE exit path. The status is also written to tests/out/regress-last.json and printed as the LAST line, because a pipe (`| tail`, `| grep`) replaces the
    shell's exit status with the pipe's own unless `set -o pipefail` is on. Automation should read regress-last.json or the EXIT_CODE line, never the status of a pipeline."""
    OUTROOT.mkdir(exist_ok=True)
    (OUTROOT / "regress-last.json").write_text(json.dumps({"exit_code": code, "verdict": verdict, "run_dir": str(rundir) if rundir else None, "time": datetime.datetime.now().isoformat(timespec="seconds")}) + "\n")
    print(f"EXIT_CODE={code} VERDICT={verdict}")
    sys.stdout.flush(); sys.exit(code)


def main():
    ap = argparse.ArgumentParser(description="autonomous regression runner")
    g = ap.add_mutually_exclusive_group(); g.add_argument("--release", action="store_true"); g.add_argument("--full", action="store_true"); g.add_argument("--smoke", action="store_true"); g.add_argument("--only", nargs="+")
    ap.add_argument("--exit-selftest", type=int, metavar="N", help="skip every suite and finish through the normal exit path with code N (tests the exit-status plumbing)")
    ap.add_argument("--workers", type=int); ap.add_argument("--sequential", action="store_true"); ap.add_argument("--baseline", default="origin/main")
    a = ap.parse_args()
    if a.exit_selftest is not None:
        finish(a.exit_selftest, "EXIT SELFTEST", None); return
    if not (a.release or a.full or a.smoke or a.only): a.full = True
    mode = "release" if a.release else "full" if a.full else "smoke" if a.smoke else "only"
    verification_mode = mode in ("release", "full")
    workers = 1 if a.sequential else (a.workers or default_workers())
    started = datetime.datetime.now(); rundir = OUTROOT / ("regress-" + started.strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}"); (rundir / "suites").mkdir(parents=True)
    suites, unlisted = discover(a.baseline)
    total_all = len(suites)
    if a.smoke: suites = [s for s in suites if s["group"] == "node" or s["file"] in SMOKE_PY]
    if a.only: suites = [s for s in suites if any(w in s["name"] for w in a.only)]
    head = git("rev-parse", "HEAD"); branch = git("rev-parse", "--abbrev-ref", "HEAD"); porcelain = git("status", "--porcelain"); dirty = bool(porcelain)
    t_start = tree_id(); incompletes = []
    if mode == "release" and dirty: incompletes.append("working tree is not clean: --release verifies a committed tree only")
    if verification_mode and unlisted: incompletes.append("test files not in run.sh/run-metric.sh: " + ", ".join(unlisted))
    if verification_mode and not shutil.which("git"): incompletes.append("git missing")
    hist = history_load(); last = {}
    for h in hist:
        if h["mode"] == mode: last = h
    dur_hint = {k: v["dur"] for k, v in (last.get("suites") or {}).items()}
    suites.sort(key=lambda s: -dur_hint.get(s["name"], DEFAULT_DUR.get(s["file"], DEFAULT_DUR.get(s["name"].split(":")[0], 20))))
    print(f"regress: mode={mode} suites={len(suites)}/{total_all} workers={workers} commit={head[:10]} tree={t_start[:10]}{' DIRTY' if dirty else ''} -> {rundir.relative_to(ROOT)}", flush=True)
    results = {}; invalid = []; lock = threading.Lock(); t0 = time.time()
    def work(s):
        r = run_one(s, rundir); now = tree_id()
        with lock:
            r["status"] = classify(r); r["workers_load"] = workers
            if now != t_start: r["status"] = "invalidated"; invalid.append(s["name"])
            results[s["name"]] = r
        return r
    with cf.ThreadPoolExecutor(max_workers=workers) as ex: list(ex.map(work, suites))
    # a failure under parallel load is re-run once ALONE; it is never silently accepted
    if workers > 1:
        for n in [n for n, r in results.items() if r["status"] == "failed"]:
            s = next(x for x in suites if x["name"] == n); r2 = run_one(s, rundir, tag=".solo"); r2["status"] = classify(r2)
            first = results[n]; first["solo_rerun"] = {k: r2[k] for k in ("rc", "dur", "passed", "failed", "status")}
            if r2["status"] == "passed": first["status"] = "unstable"
    wall = round(time.time() - t0, 1); t_end = tree_id()
    if t_end != t_start:
        for r in results.values(): r["status"] = "invalidated" if r["status"] != "invalidated" else r["status"]
        invalid = invalid or ["(whole run)"]
    cnt = {k: sum(1 for r in results.values() if r["status"] == k) for k in ("passed", "failed", "unstable", "incomplete", "invalidated")}
    tot = {k: sum(r[k] for r in results.values()) for k in ("passed", "failed", "incomplete", "skipped")}
    seq_equiv = round(sum(r["dur"] for r in results.values()), 1)
    strict_fail = cnt["failed"] + cnt["unstable"]
    _, leaks = redact_text(json.dumps({"suites": results, "tools": tool_versions()}))
    if leaks: incompletes.append("report privacy pre-scan found private-looking text (redacted from the published reports): " + ", ".join(f"{k} x{v}" for k, v in sorted(leaks.items())))
    if t_end != t_start: verdict, code = "INVALIDATED (the working tree changed during the run)", 3
    elif strict_fail: verdict, code = "FAILED", 1
    elif cnt["incomplete"] or incompletes: verdict, code = "INCOMPLETE", 2
    else: verdict, code = ("VERIFIED" if verification_mode else "DEVELOPMENT RUN PASSED (not verification)"), 0
    if mode == "release" and code == 0 and dirty: verdict, code = "INCOMPLETE", 2
    ledger = json.loads(LEDGER.read_text()) if LEDGER.exists() else {"entries": []}
    led = [dict(e, valid_for_this_commit=(e.get("commit") == head)) for e in ledger.get("entries", [])]
    ev = {c: ("this run: %d passed / %d failed" % (tot["passed"], tot["failed"]) if c == "SYNTHETIC" else
              ([f"{e['what']} — {e['result']} (commit {e.get('commit','?')[:10]}{'' if e['valid_for_this_commit'] else ', NOT this commit: not inherited'})" for e in led if e["class"] == c] or "none recorded")) for c in EVIDENCE_CLASSES}
    cmp_ = {}
    if last:
        cmp_["previous_wall_s"] = last.get("wall_s"); cmp_["previous_commit"] = last.get("commit", "")[:10]
        cmp_["status_changes"] = {n: (last["suites"][n]["status"], r["status"]) for n, r in results.items() if n in last.get("suites", {}) and last["suites"][n]["status"] != r["status"]}
        cmp_["slower"] = {n: (last["suites"][n]["dur"], r["dur"]) for n, r in results.items() if n in last.get("suites", {}) and r["dur"] > 1.5 * last["suites"][n]["dur"] and r["dur"] - last["suites"][n]["dur"] > 20}
    man = dict(schema="kodiaq-regress-1", mode=mode, verification_mode=verification_mode, verdict=verdict, exit_code=code, started=started.isoformat(timespec="seconds"), wall_s=wall, workers=workers,
               sequential_equivalent_s=seq_equiv, speedup_vs_sequential_equivalent=round(seq_equiv / wall, 2) if wall else None, commit=head, branch=branch, working_tree_dirty=dirty, tree_id=t_start, tree_id_end=t_end,
               baseline=a.baseline, tools=tool_versions(), counts=cnt, totals=tot, selected_suites=len(suites), all_suites=total_all, incompletes=incompletes, invalidated=invalid, unlisted_test_files=unlisted,
               evidence=ev, comparison_with_previous_run=cmp_, suites={n: r for n, r in sorted(results.items())})
    (rundir / "manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    # ---- reports ----
    L = [f"# Regression report — {verdict}", "", f"- mode **{mode}**{'' if verification_mode else ' (development only: NOT verification)'}; commit `{head[:10]}` on `{branch}`{' with uncommitted changes' if dirty else ' (clean)'}; tree id `{t_start}` (unchanged at end: {t_end == t_start})",
         f"- {len(suites)} of {total_all} suites, {workers} worker(s); wall {wall:.0f}s; sequential-equivalent {seq_equiv:.0f}s ({man['speedup_vs_sequential_equivalent']}x)",
         f"- suites: {cnt['passed']} passed, {cnt['failed']} failed, {cnt['unstable']} unstable, {cnt['incomplete']} incomplete, {cnt['invalidated']} invalidated; checks: {tot['passed']} PASS, {tot['failed']} FAIL, {tot['incomplete']} INCOMPLETE",
         f"- tools: " + ", ".join(f"{k} {v}" for k, v in man["tools"].items() if k in ("python", "playwright", "chromium", "node")), "", "## Evidence classes (never interchangeable)"]
    for c in EVIDENCE_CLASSES: L.append(f"- **{c}**: {ev[c] if isinstance(ev[c], str) else '; '.join(ev[c])}")
    if incompletes: L += ["", "## Incomplete", *[f"- {x}" for x in incompletes]]
    L += ["", "## Suites", "", "| suite | status | PASS | FAIL | INCOMPLETE | s |", "|---|---|---|---|---|---|"]
    for n, r in sorted(results.items(), key=lambda kv: (kv[1]["status"] == "passed", kv[0])): L.append(f"| {n} | {r['status']} | {r['passed']} | {r['failed']} | {r['incomplete']} | {r['dur']} |")
    bad = [(n, r) for n, r in results.items() if r["status"] != "passed"]
    if bad:
        L += ["", "## Not passed"]
        for n, r in bad: L += [f"- **{n}**: {r['status']} (exit {r['rc']}); log `{r['log']}`" + (f"; solo re-run: {r['solo_rerun']}" if 'solo_rerun' in r else ""), *[f"    - {x}" for x in r["first_failures"]]]
    if cmp_: L += ["", "## Against the previous run of this mode", f"- previous wall {cmp_.get('previous_wall_s')}s at `{cmp_.get('previous_commit')}`; status changes: {cmp_.get('status_changes') or 'none'}; suites >1.5x slower: {cmp_.get('slower') or 'none'}"]
    (rundir / "report.md").write_text("\n".join(L) + "\n")
    css = "body{font:14px system-ui;margin:20px;max-width:1000px}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:3px 8px;text-align:left}.passed{background:#e6f4e6}.failed,.unstable,.invalidated{background:#fbe3e3}.incomplete{background:#fff3cd}"
    rows = "".join(f"<tr class='{r['status']}'><td>{html.escape(n)}</td><td>{r['status']}</td><td>{r['passed']}</td><td>{r['failed']}</td><td>{r['incomplete']}</td><td>{r['dur']}</td></tr>" for n, r in sorted(results.items()))
    (rundir / "report.html").write_text(f"<!doctype html><meta charset=utf-8><title>Regression {html.escape(verdict)}</title><style>{css}</style><pre style='white-space:pre-wrap'>{html.escape(chr(10).join(L[:14]))}</pre><table><tr><th>suite<th>status<th>PASS<th>FAIL<th>INCOMPLETE<th>s</tr>{rows}</table>")
    # ---- the published reports must carry no private text: same detectors as tools/privacy_audit.py (addresses, device names, hostnames, home and private paths, ...) ----
    redact_reports([rundir / "manifest.json", rundir / "report.md", rundir / "report.html"])          # belt and braces: anything the pre-check below missed is still redacted
    OUTROOT.mkdir(exist_ok=True)
    with open(OUTROOT / "regress-history.jsonl", "a") as f:
        f.write(json.dumps(dict(time=man["started"], mode=mode, commit=head, tree_id=t_start, dirty=dirty, workers=workers, wall_s=wall, verdict=verdict, suites={n: dict(status=r["status"], dur=r["dur"], passed=r["passed"], failed=r["failed"]) for n, r in results.items()})) + "\n")
    summary = [f"REGRESSION {verdict}", f"  mode {mode} | commit {head[:10]}{' DIRTY' if dirty else ''} | tree {t_start[:12]} | {workers} worker(s) | wall {wall:.0f}s (sequential-equivalent {seq_equiv:.0f}s, {man['speedup_vs_sequential_equivalent']}x)",
               f"  suites {cnt['passed']} passed, {cnt['failed']} failed, {cnt['unstable']} unstable, {cnt['incomplete']} incomplete, {cnt['invalidated']} invalidated | checks {tot['passed']} PASS, {tot['failed']} FAIL, {tot['incomplete']} INCOMPLETE"]
    summary += [f"  NOT PASSED: {n} ({r['status']})" for n, r in bad[:10]] + [f"  incomplete: {x}" for x in incompletes] + [f"  manifest: {(rundir / 'manifest.json')}", f"  report:   {(rundir / 'report.md')}"]
    (rundir / "SUMMARY.txt").write_text("\n".join(summary) + "\n"); print("\n".join(summary)); finish(code, verdict, rundir)


if __name__ == "__main__":
    main()
