# Read-only paired-run evidence collection

Follow the [fixture runbook](README.md) for setup and runs. These commands only read GitHub; the human performs dispatch, variable changes and cleanup. Use a private local directory and review logs before sharing. Set the independently verified repository and numeric run IDs below. `gh` needs read access to Actions and repository variables. Attempt 1 is selected explicitly. The request ID is not in these responses; retain the dispatch records separately.

```sh
REPO=OWNER/DEDICATED-DISPOSABLE-REPO
CONTROL=CONTROL_RUN_ID
REVOKED=REVOKED_RUN_ID
HOLDER=HOLDER_RUN_ID
mkdir -m 700 queue-evidence || exit 1
set -C  # Refuse to overwrite a captured observation.
```

Before dispatching the positive control, capture the exact `true` value.

```sh
gh api --method GET "repos/$REPO/actions/variables/REPO_INIT_STAGE_ENABLED" > queue-evidence/true-before-control.json
```

Observe and record holder acquisition in the live job log and any environment wait separately. After revoked preflight succeeds, while the holder remains active and the stage job is queued, capture the jobs response. After the human sets the variable to `false`, capture its readback while the holder still holds the lock. Capture UTC times before and after the read. Capture another readback immediately after the revoked run finishes. Do not overwrite these files:

```sh
# While holder is active and revoked stage is queued:
date -u +%Y-%m-%dT%H:%M:%SZ > queue-evidence/queued-observed-at.txt
gh api --method GET "repos/$REPO/actions/runs/$REVOKED/attempts/1/jobs?per_page=100" > queue-evidence/queued-jobs.json
# Immediately after setting false, while holder is still active:
date -u +%Y-%m-%dT%H:%M:%SZ > queue-evidence/false-during-holder-observed-at.txt
gh api --method GET "repos/$REPO/actions/variables/REPO_INIT_STAGE_ENABLED" > queue-evidence/false-during-holder.json
date -u +%Y-%m-%dT%H:%M:%SZ > queue-evidence/false-during-holder-captured-at.txt
# Immediately after the revoked run finishes:
date -u +%Y-%m-%dT%H:%M:%SZ > queue-evidence/false-after-run-observed-at.txt
gh api --method GET "repos/$REPO/actions/variables/REPO_INIT_STAGE_ENABLED" > queue-evidence/false-after-run.json
```

After all three runs finish, collect the exact attempts and logs. A failed command or unavailable log makes the pair inconclusive; an empty file is not evidence. Verify every jobs response's `total_count` equals the number returned so no page is omitted.

```sh
for pair in "control:$CONTROL" "revoked:$REVOKED" "holder:$HOLDER"; do
  label=${pair%%:*}; run=${pair#*:}
  gh api --method GET "repos/$REPO/actions/runs/$run/attempts/1" > "queue-evidence/$label-attempt.json" || break
  gh api --method GET "repos/$REPO/actions/runs/$run/attempts/1/jobs?per_page=100" > "queue-evidence/$label-jobs.json" || break
  gh run view "$run" --repo "$REPO" --attempt 1 --log > "queue-evidence/$label.log" || break
done
```

Review responses and logs together. Both stage attempts must have reviewed B `head_sha`, distinct run IDs, attempt 1, and the same separately recorded request ID. Check the queued snapshot's `preflight` conclusion and `stage` status, holder acquisition and release log timestamps, the initial `true` response, both timed readbacks of the named variable as `false`, and the revoked stage job start time. Compare the two `false` responses' `updated_at` values and investigate any change. Check the successful control steps and all four `ISSUE868_FIXTURE_*` markers. For the revoked run, check successful reader-token creation and `Validate controller after queueing`, failure of `Read stage opt-in after queueing` with `Repository-level deployment opt-in is absent or disabled` in the log, and skipped subsequent steps through `Recheck authorization and record evidence under the stage lock`. Verify all four adapter markers are absent from the complete available log.

A missing step, contradictory time, missing log, failed readback, or different failure is inconclusive. The start and completion times bound the in-hold read; compare them with holder log and job timestamps, and retain the live acquisition and environment-wait observations. Queued state does not prove GitHub's internal wait cause. These records do not establish issuer or admission qualifications or an external target write.
