# Disposable actor-policy qualification

This fixture measures rerun authorization for an owner-originated run.
Use the inert workflow and a fixture App scoped to the test repository.
A human performs GitHub API writes.

1. Reserve an exclusive window with the owners of the shared fixture and
   attempt-fence work. Verify the exact commit and state of
   `.github/workflows/disable-fence-fixture.yml`. Capture the repository ID,
   effective policies, active runs, release protection and bypass settings,
   and the release secret count. Use a fresh repository if the fixture is
   reserved or the baseline differs. Keep the release environment outside
   the trial.
2. Dispatch three separate owner-originated runs at the same reviewed SHA.
   Use the same workflow inputs and rerun route for each case. Wait for each
   first attempt to finish before submitting its rerun.

   | Policy | Rerun requester | Expected outcome |
   | --- | --- | --- |
   | Baseline | Fixture App | The exact next attempt starts and the inert job succeeds. |
   | Active and scoped to this exact workflow path | Allowed owner | The exact next attempt starts and the inert job succeeds. |
   | Same active policy | Excluded fixture App | GitHub explicitly rejects the rerun, or creates an attempt with a policy denial and zero jobs started. |

   Read back the temporary policy before both active-policy cases. Repeat
   with a separate repository and an intentionally failing job for the
   failed-jobs rerun route. For that route, the positive controls must
   reach the intentional failure step. In all controls, confirm the path,
   head SHA, original owner, and triggering actor on the exact attempt.
3. Record the request status, provider denial or annotation, UTC time,
   policy ID, installation ID, original actor, and triggering actor.
   Record the current attempt before and after a rejected request. Use the
   exact-attempt read and paginate jobs when a new attempt exists.

   ```bash
   gh api --method GET "repos/${FIXTURE_REPO}/actions/runs/${FIXTURE_RUN}/attempts/${FIXTURE_ATTEMPT}" \
     --jq '{id,workflow_id,path,head_branch,head_sha,run_attempt,status,conclusion,actor:.actor.id,triggering_actor:.triggering_actor.id}'

   gh api --method GET --paginate "repos/${FIXTURE_REPO}/actions/runs/${FIXTURE_RUN}/attempts/${FIXTURE_ATTEMPT}/jobs" \
     --jq '{total_count,jobs:[.jobs[]|{id,name,status,conclusion,started_at,completed_at}]}'
   ```

   If GitHub creates an attempt for the excluded App, wait for it to
   reach its terminal state and verify that no job started using the
   complete job listing. An excluded App that starts the inert job fails
   the case. A failed
   baseline control, unexplained denial, or incomplete readback leaves the
   result inconclusive. An HTTP success response needs the corresponding
   attempt and job outcome.
4. Remove only the policy created for this trial, settle its runs,
   revoke its fixture tokens, and restore any App installations or grants
   changed during setup. Compare final policies, workflow, release
   settings, App scope, and active runs with the baseline. Hand back the window after
   the owner verifies restoration. Retain the run and audit history links.

The result covers the tested actor, rerun route, and policy. Platform
exemptions, administrator changes, already accepted work, and callback
attempt binding require the separate [admission qualification](admission-fence.md).
