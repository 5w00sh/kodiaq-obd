"""CI workflow safety (static): the workflow can never receive, print or upload the owner's private audit inputs, every action is pinned to a commit, and a missing private audit is reported, not passed."""
import sys, re, pathlib; sys.path.insert(0,'.')
from common import check
import yaml
p = pathlib.Path(__file__).resolve().parent.parent / ".github" / "workflows" / "ci.yml"
txt = p.read_text(); d = yaml.safe_load(txt)
code = "\n".join(l.split("  #")[0] for l in txt.splitlines() if not l.lstrip().startswith("#"))
check(d["permissions"] == {"contents": "read"}, "token permissions are read-only")
check("secrets." not in code and "pull_request_target" not in code, "no secrets and no pull_request_target (forks get nothing)")
check("upload-artifact" not in code and "actions/cache" not in code, "nothing is uploaded or cached from the run")
uses = re.findall(r"uses:\s*(\S+)", txt); check(uses and all(re.search(r"@[0-9a-f]{40}$", u) for u in uses), "every action is pinned to a full commit SHA")
check(all(j["steps"][0].get("with", {}).get("persist-credentials") is False for j in d["jobs"].values()), "checkout does not keep credentials")
check("KODIAQ_PRIVATE_TERMS" in txt and "must not be set in CI" in txt, "the job refuses to run if private inputs are present")
check("NOT RUN" in txt and "not release clearance" in txt.lower(), "the run summary states the private audit was NOT RUN and that CI is not clearance")
check("branches-ignore: [main]" in txt, "checks run on branches and PRs before main, which is what Pages deploys")
