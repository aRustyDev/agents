# Generic workflow wrappers

These workflow assets are starters. Copy only selected workflows to the target
repository's `.github/workflows/` directory and reconcile them with existing
jobs and the workflow index. The project supplies the named scripts and their
commands after reviewing the repository brief. Missing scripts fail closed.

## Build and security

The callable `build.yml` and `security.yml` each require an explicit full
checkout SHA and verify it before running `.github/scripts/repo-init/build.sh`
or `security.sh`, and again after it returns. A changed checkout fails before
the build upload or a success verdict. These checks do not prove that the script
used only those source bytes or did not switch revisions temporarily; trusted
producer provenance remains required. Supply a read-only, project-specific check in each script.
Build must write `build-bundle.tar` at the repository root. Build and security
return the foundation gate's `build` and `security` lane verdicts respectively.
Each starter runs one Linux job and reports the fixed cell `linux`; declare
`["linux"]` for each selected lane. If adapting a job or cell identity, update
the job, its reported cell, and the declaration together. Do not copy a caller's
unverified expected cell list into a success verdict. Configure the caller
declaration, selector, job names, and gate dependencies for those lane IDs. A
build also returns the uploaded artifact ID and archive digest.
An uploaded bundle by itself is not sufficient deployment provenance. The
trusted producer owner must attest the exact bundle and include its repository,
workflow, run ID and attempt, verified source SHA, artifact ID, and archive
digest in the signed predicate described in the environment planning contract.

## Preview, development, and production

The `deploy-preview.yml`, `deploy-dev.yml`, and `deploy-prod.yml` starters use
`workflow_dispatch` only on the default branch. Invocation inputs are claims,
not authorization. Fork PRs can use runner-local checks and a dry run. A real
preview requires an isolated provisioned target. Production is controlled by a
trusted default-branch controller and consumes a verified immutable stable
release, not a direct tag-triggered environment entry.

Both jobs explicitly check out the event's controller SHA. The preflight,
post-wait verification, and deploy steps check `HEAD` and ask Git to reject
tracked working-tree and index differences before owner code and after it
returns. A lasting checkout or tracked-file change stops subsequent steps or
fails the job, but cannot undo a target write already made. These cooperative
checks do not detect untracked or ignored files, transient changes, or changes
concealed by Git state or configuration, and do not establish that the event or
controller revision is authorized; the owner-supplied verifier must do that.
Owner scripts remain trusted.

Copy `.github/scripts/repo-init-deploy.py` alongside the selected workflow.
Each preflight runs outside any environment. It requires the environment
owner's `.github/scripts/repo-init/verify-<role>.sh` and deploy owner's
`deploy-<role>.sh`, and uses a repository-scoped read-only GitHub App to read
`REPO_INIT_<ROLE>_ENABLED` directly from the repository API. The value must be
exactly `true`. The app ID is `REPO_INIT_PREFLIGHT_APP_ID`; the app private key
is `REPO_INIT_PREFLIGHT_APP_PRIVATE_KEY`. The App installation must be scoped
to this repository and limited to Variables read and the mandatory Metadata
read permission. The pinned App-token action
cannot explicitly select the Variables permission, so the owner must review
and restrict the App installation itself; otherwise its token may inherit other
installation permissions. The workflow passes the token in the environment of
the opt-in reader step, not the owner verifier step. This limits routine
exposure but does not isolate credentials from malicious code in the same job
or on the same runner. Owner verifiers receive the Actions job token with
contents, actions, attestations,
and pull-requests read permissions. If a verifier needs facts unavailable to
that token, the owner must provide a separately reviewed least-privilege reader;
missing access must block deployment. Never grant the metadata App content,
deployment, or release write access.

Copy the environment-planning skill's `assets/scripts/repo-opt-in.py` to
`.github/scripts/repo-init-env/repo-opt-in.py` before enabling a wrapper.

The environment owner must verify that the App installation is limited to the
named repository and to the approved read-only permissions, and must check the
reserved metadata-reader secret name for collisions at repository, organization,
and target-environment scope. Preflight resolves the secret before entering the
environment; the deployment job resolves it again after entry, where a same-name
environment secret can take precedence. Unexpected or unreadable scope,
installation, or collisions block activation.

The verifier is an activation prerequisite, not supplied by this generic
starter. It receives `preflight` or `recheck` and the `PRODUCER_RUN`,
`PRODUCER_ATTEMPT`, `SOURCE_SHA`, `TARGET`, and `GH_TOKEN` environment values.
Preview and dev also receive `ARTIFACT_ID`; prod receives `RELEASE_ID` and
`STABLE_TAG` naming the intended published release. Both modes must reject untrusted controller identity or
ref, absent or unreadable environment and protection policy, unprovisioned or
unauthorized target, and stale or ineligible source. Resolve the trusted
producer workflow and successful exact attempt, verify its signed artifact
attestation and signer, and compare repository, run, attempt, SHA, artifact
ID, archive digest and bundle bytes. For preview, resolve the current eligible
PR and isolated target. For dev, verify the eligible default-branch SHA. For
prod, independently verify the authorized stable publisher, exact protected
stable tag, requested release ID, published immutable release, and complete
release asset inventory and asset digests. Read production payloads from those
verified release assets. Confirm the
provider identity independently enforces the authorized workflow, repository,
environment, target and audience. An unsupported or unreadable boundary blocks
activation. The recheck repeats mutable eligibility and provenance checks
immediately before the first write after approval and queueing.

During recheck the trusted verifier writes the exact verified payload to
`$RUNNER_TEMP/repo-init-deploy-bundle` and a JSON authorization to
`$RUNNER_TEMP/repo-init-deploy-authorization.json`. The workflow removes stale
files before invoking it and uses `repo-init-deploy.py` to check the identity
and bundle digest immediately before the deployment adapter runs. The JSON
must contain `authorized: true` plus nonempty string fields `role`,
`repository_id`, `producer_run_id`, `producer_attempt`, `source_sha`,
`target`, and lowercase `bundle_sha256`. Preview and dev include `artifact_id`.
Prod includes `release_id`, `stable_tag`, `published_immutable: true`, and
`inventory_digest` in `sha256:<64 lowercase hex>` format. The identity and
digest are outputs of authoritative verification by the owner-supplied
verifier. JSON alone is not authorization or an attestation.
Duplicate JSON keys are rejected to avoid ambiguous identities between the
handoff guard and the deployment adapter.

The deployment script receives the authorization path as its first argument and
the verified payload path as its second argument. It consumes the verified
payload and target without refetching by an input claim. Install
and review both scripts, provision and verify the environment and provider
identity, and qualify the verifier against passing and failing disposable
fixtures before enabling the repository flag. Initial runs add no required
checks and create no environment when a prerequisite is missing. The example
uses a global per-role concurrency key. Adapt the preview key to the verified
isolated target when parallel targets are required.
