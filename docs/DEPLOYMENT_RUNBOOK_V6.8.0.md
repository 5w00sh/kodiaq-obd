# v6.8.0 controlled deployment runbook (nothing here is executed without the owner's explicit approval at each gate)

Production today: GitHub Pages "deploy from branch main, / (root)", `main` = v6.7.4. A push to `main` IS a deployment. Rollback target: `main` as it is now (kept as the tag `production-pre-v6.8.0`, created locally before any push).

## 0. Gates (all must be true; the owner confirms 1–5)
1. Physical acceptance (docs/PHYSICAL_ACCEPTANCE_V6.8.0.md sections A–E) PASS on the Pixel + Kodiaq, review origin.
2. Proximity input built (`tools/make_private_points.py`), and `python3 tools/regress.py --release` with `KODIAQ_PRIVATE_TERMS` and `KODIAQ_PRIVATE_POINTS` set says **VERIFIED** (not INCOMPLETE).
3. CI on the branch is green (public checks only; it is not clearance).
4. SEC-005 wording approved and placed in the app as a release commit if the owner wants it in this release; SEC-005 itself stays open until section B passes.
5. Owner says "deploy".

## 1. Backups (before anything changes)
- Phone: production app → Roads → Save full backup (twice, two places, outside any repo or synced folder). Note counts: journeys, fuel ledger entries, calibration values, System activity.
- Repo: `git tag production-pre-v6.8.0 origin/main` (local); with approval `git push origin production-pre-v6.8.0`. Existing known-good tags: `production-v6.7.2-known-good`, `production-v6.1.7-known-good`.

## 2. Release commit (version identity; no feature change)
On a fresh branch from the verified candidate:
```
sed -i "s/APP_VERSION = '6.8.0-dev.2'/APP_VERSION = '6.8.0'/" index.html
sed -i 's/kodiaq-obd-v36/kodiaq-obd-v41/' sw.js                       # cache name must change with every version AND be higher than every name ever deployed or used by a branch: v40 is the 6.7.5-diag build on main, v33-v35 are dev lines, so the 6.8.0 release uses v41 or higher
sed -i 's/Kodiaq OBD 6.8.0-dev.2/Kodiaq OBD 6.8.0/' docs/SBOM.json
git diff --stat      # expect exactly index.html, sw.js, docs/SBOM.json
```
Then repeat gate 2 (the version/cache change is a code change: one more VERIFIED release run is justified), tag `v6.8.0-release`.

## 3. Deploy (approval gate)
```
git switch main && git merge --ff-only <release-branch>
git push origin main                       # this deploys
gh api repos/5w00sh/kodiaq-obd/pages/builds/latest --jq '{status,commit,error}'     # wait for "built"
```
## 4. After deploying (phone, parked)
- Open the production app: "Update available – tap to reload" appears (the installed copy does not reload by itself); tap it. Version row shows 6.8.0.
- Compare counts with the numbers noted in step 1: identical. Home opens; Live drive one tap; System activity present.
- Airplane mode: reload; all five destinations open (offline). A short parked recording works.

## 5. Rollback (any time, any step)
- Code, preferred (no force-push): `git revert --no-edit <release-commit>...` on main, push; Pages rebuilds in minutes.
- Code, emergency (owner approval needed; force-push): `git push --force-with-lease origin production-pre-v6.8.0^{commit}:main`.
- The installed app then sees an older `sw.js` cache name and updates on the next load (toast).
- Data: a code rollback never deletes records. Older builds ignore the journal database and the layout/activity keys. If anything looks wrong, restore the step-1 backup into the older build (backup schema 3 is accepted by it).

## 6. Hosting migration (SEC-014) — NOT authorised; separate runbook after approval
Procedure is prepared in the owner's proposals folder (a dedicated-origin static host; GitHub stays the source of truth). Production stays on GitHub Pages until migration and rollback are verified.
