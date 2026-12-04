# Disposable queued stage opt-in fixture

Live evidence for this reusable fixture is **pending**. Historical setup fixture PR #8 (commit `b07172e0f3f818ffc320167bb7c3d45d76cc840c`), cleanup PR #9, positive run `46718907161`, and revoked run `46715754533` do not qualify a new run. This bundle uses marker-only adapters, a synthetic artifact, and a fail-closed unconfigured authorizer. Never install a release key, real release authorization, or real target. The generated authorizer is a fixed synthetic assertion, not an independent production authority.

## Human operator setup

Use a dedicated disposable repository whose default branch is `main`. Prefer private if its plan supports artifact attestations; otherwise use a dedicated public repository and account for persistent public attestation records. Never change the shared actor fixture. A human performs all GitHub provisioning, configuration, dispatch and cleanup. Review existing settings first; preserve them, and do not weaken protections. In an existing dedicated local Git checkout, run `python3 tools/prepare-fixture.py /path/to/dedicated-checkout` from this directory. The helper copies the fixture files and exact shipped product files, preserves their modes, and refuses to overwrite existing files. Independently verify the checkout remote, repository name and numeric ID, confirm it is the intended dedicated fixture, and review the complete local diff before any GitHub writes. A human installs the reviewed files on the fixture default branch, plus a test-only stage environment and a separate metadata App with Variables read and Metadata read. Store its fixture-only App ID in repository variable `REPO_INIT_PREFLIGHT_APP_ID` and private key in repository secret `REPO_INIT_PREFLIGHT_APP_PRIVATE_KEY`. Install it only on the dedicated repository with Variables read and Metadata read. Check for organization or environment variables and secrets that could shadow these names; resolve conflicts before running. Use a fixture with no configured external provider trust: the shipped stage and producer can mint OIDC tokens. Ensure artifact attestations and GitHub Actions are available and `gh` is version 2.102.0 or newer. Complete both controls before the synthetic artifact expires (the producer retention is one day). Compare the five product files against the product checkout at the reviewed #884 head `da0557141769c0b27b8841bbaff2cbd1077b6cab`; do not modify them.

Set repository variable `REPO_INIT_STAGE_ENABLED` to `true` and read it back. Dispatch `fixture-producer.yml` at reviewed default-branch commit A. Review its successful run, attempt, artifact, archive and bundle hashes, actual signer/workflow identities and separately run the shipped verifier. Prepare reviewed input for `tools/build-fixture-authorization.py` using the policy, exact artifact record, attestation identity, fixture-only request ID and synthetic fields required by that tool. Invoke it with `--reviewed-input`, `--verifier-output`, independently verified `--fixture-repository` and `--fixture-repository-id`, and a new `--output-dir`; inspect all generated files and the fixed authorizer. The builder does not authenticate the evidence or install files. A human installs the reviewed policy, authorization and authorizer at later default-branch commit B, reviews the complete diff and verifies the five product files again. Producer identity is pinned to A; both controls must run at B with the same request ID and fresh run attempt 1. Freeze the default branch and fixture settings for both controls apart from the planned opt-in change. Rebuild pins if the producer changes; repeat both controls if B changes.

## Paired run and cleanup

Use the [read-only evidence commands](EVIDENCE.md) to capture the live observations and both exact attempts.

1. With the variable present and exactly `true`, dispatch the shipped stage workflow at B. Require successful preflight, post-queue rechecks, artifact verification and all four `ISSUE868_FIXTURE_*` adapter markers. An unsuccessful positive control makes the pair inconclusive.
2. Start `fixture-holder.yml` and observe `FIXTURE_HOLDER_ACQUIRED`. Dispatch the same stage workflow at B; require successful preflight and the stage job queued while the holder is active. Record run IDs, attempts and times. Set the variable to exact `false` and independently read back the named value while the holder still holds the lock. Let the bounded holder finish; record `FIXTURE_HOLDER_RELEASED` and require stage start afterward.
3. Require successful reader token creation and `Validate controller after queueing`, then failure of `Read stage opt-in after queueing` with `Repository-level deployment opt-in is absent or disabled`. Read back the same variable as present and `false` immediately afterward. Require subsequent reauthorization, artifact download, deploy, integration and evidence steps skipped and all four adapter markers absent from available logs. A different failure, missing logs, or failed control is inconclusive. The reader message alone does not distinguish false from absent. Record run URLs, attempts, controller SHA, readback and job/step times, marker observations, and whether environment waits occurred. Queued state does not prove GitHub's internal wait cause. Reader token creation precedes the reread; the observed claim is that the marker adapters were skipped, not that an external target was observed.
4. After runs finish, a human removes only test-created workflows, variable, App ID/key, installation and environment, restores and verifies the initial variable value or absence, stage environments, workflows, and App installation scope. Artifact retention and public transparency records can outlast cleanup. This fixture does not prove production writes, exclusion of other writers, or the callback attempt fence.

Run local checks from this directory: `python3 -m unittest tools/test_fixture_builder.py tools/test_fixture_contract.py -v`. These checks do not contact GitHub or establish live behavior.
## Read and verify the producer evidence

Set `FIXTURE_REPO` to the reviewed disposable repository and
`PRODUCER_RUN_ID` and `PRODUCER_ATTEMPT` to the dispatched producer. These
GitHub reads supply the repository, run, job, and artifact identifiers for
review.

```sh
gh api --method GET "repos/$FIXTURE_REPO" \
  --jq '{id,full_name,default_branch}'
gh api --method GET "repos/$FIXTURE_REPO/actions/runs/$PRODUCER_RUN_ID/attempts/$PRODUCER_ATTEMPT" \
  --jq '{id,run_attempt,workflow_id,path,event,head_branch,head_sha,status,conclusion}'
gh api --method GET --paginate "repos/$FIXTURE_REPO/actions/runs/$PRODUCER_RUN_ID/attempts/$PRODUCER_ATTEMPT/jobs" \
  --jq '{total_count,jobs:[.jobs[]|{id,name,conclusion,check_run_url}]}'
gh api --method GET --paginate "repos/$FIXTURE_REPO/actions/runs/$PRODUCER_RUN_ID/artifacts" \
  --jq '.artifacts[]|{id,name,digest,expired}'
```

Confirm a successful `workflow_dispatch` at the reviewed main commit A,
the exact producer path and workflow ID, the completed producer job and its
check-run URL, and the nonexpired artifact named
`issue865-producer-<run>-<attempt>`. For a branch dispatch with the signer
implemented in that same producer workflow, pin the signer revision to A.
Use the reviewed identifiers for `FIXTURE_REPO_ID`, `PRODUCER_WORKFLOW_ID`,
`PRODUCER_SHA`, and `ARTIFACT_ID` below. Set `FIXTURE_CHECKOUT` to the
prepared fixture checkout. Run in a shell with a repository-scoped read-only `GH_TOKEN` that can
read Actions and attestations, plus any required Contents and Metadata
permissions for this repository.

```sh
VERIFIER_OUTPUT=$(mktemp -d)
python3 "$FIXTURE_CHECKOUT/.github/scripts/repo-init-env/verify-artifact.py" \
  --repo "$FIXTURE_REPO" --repository-id "$FIXTURE_REPO_ID" \
  --run "$PRODUCER_RUN_ID" --attempt "$PRODUCER_ATTEMPT" \
  --workflow-id "$PRODUCER_WORKFLOW_ID" --artifact "$ARTIFACT_ID" \
  --source-sha "$PRODUCER_SHA" --producer-ref refs/heads/main \
  --signer-workflow "$FIXTURE_REPO/.github/workflows/fixture-producer.yml" \
  --signer-digest "$PRODUCER_SHA" \
  --predicate-type https://example.invalid/issue-868/optin-queue-fixture/v1 \
  --bundle-path lambda.zip --output-dir "$VERIFIER_OUTPUT"
```

Retain the nonsecret verifier record and attestation identity with the
GitHub readback. Verify that the archive digest agrees with GitHub's artifact
record, and that the recorded bundle digest agrees with the verified bytes.
Use this same private output directory as the builder's
`--verifier-output`. A verifier failure leaves the fixture unconfigured.

## Offline builder and required evidence

`tools/build-fixture-authorization.py` can prepare inert review files after a real synthetic producer run and an independently invoked shipped `verify-artifact.py` have completed. It does not call GitHub, prove that its input was produced by the verifier, or verify a signature. Supply a reviewed JSON file with these exact top-level keys:

- `fixture_only`: literal `true` and `request_id`: an explicit fixture request identifier.
- `policy`: exact reviewed dispatch policy with `version` 1, `repository`, `repository_id`, `producer_workflow` (`.github/workflows/fixture-producer.yml`), `producer_workflow_id`, `signer_workflow`, `signer_digest`, `predicate_type` (`https://example.invalid/issue-868/optin-queue-fixture/v1`), `bundle_path` (`lambda.zip`) and `producer_ref` (`refs/heads/main`).
- `expected_record`: the complete reviewed `artifact-record.json` object, explicitly compared with the separately supplied verifier output. It contains repository, repository ID, producer workflow/run/attempt IDs, source SHA, artifact ID and archive/bundle SHA-256 digests.
- `expected_attestation_identity`: reviewed `attestation-identity.json` with `scheme` and `digest`; the builder compares these to the independently supplied output.
- `synthetic_fields`: explicit `pull_request`, `producer_check_run_id`, `head_ref`, `release_version` and sorted `release_packages`. These exist solely to satisfy the example stage schema: the builder neither authenticates a PR nor establishes that a job signed an attestation.

All IDs and digests must be obtained after the producer run from explicitly reviewed GitHub evidence, never from dispatch inputs alone. Verify the actual successful producer attempt, exact signer revision and workflow, archive and bundle bytes, and independently run the shipped verifier with reviewed pins. Then run:

```sh
mkdir -p review-output
python3 tools/build-fixture-authorization.py \
  --fixture-repository OWNER/DEDICATED-DISPOSABLE-REPO \
  --fixture-repository-id VERIFIED_NUMERIC_ID \
  --reviewed-input /path/to/reviewed-fixture-input.json \
  --verifier-output /path/to/shipped-verifier-output \
  --output-dir review-output/reviewed-01
```

The output directory must be new. Review all generated data and authorize script before a human installs them into the fixture. The builder does not activate them. The stage bridge must independently rerun the real verifier at preflight and after queueing. The generated authorizer is a fixed synthetic assertion, not an independent production authorizer or an admission or writer fence; the setup is only appropriate with the local marker-only adapters.
