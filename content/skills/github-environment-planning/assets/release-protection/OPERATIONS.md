# Release operation verifier

`operations.py` provides `OperationVerifier(config, evidence)` for the policy
core's `verify_operation` argument. The host constructs `OperationConfig` from
reviewed server-side configuration, never from a webhook or workflow input.
Bind the repository ID, default branch, release bot, release App and its
installation, release branch, observer workflow ID and path, and stage
workflow ID to independently reviewed values. The `github` client is the
policy host's authenticated read-only API client. API and evidence failures
stop the policy callback.

The verifier checks protected branch ancestry on every operation. For RC it
independently reads the named observer run attempt and PR association, the
current PR, and the signed head commit. For stable it reads the merged PR and
squash commit, checks ancestry, and checks both stage workflow run attempts and
the stable inventory. These lookups supplement the policy core's controller
run and environment checks. A GitHub verified signature alone does not prove
that the release App issued a commit.

The `evidence` object is a **required trusted integration** with these methods.
Every method must independently validate evidence against its trust anchors and
return `True` only for the exact objects supplied. It must reject stale,
ambiguous or missing evidence and use no untrusted requester-selected trust
anchor. `resolve_observer` and `resolve_stable` return data only after their
own cryptographic and authoritative checks, otherwise they must raise.

- `verify_protections(snapshot, github)` verifies the independent rule and
  non-bypassable environment, branch and other required protections, including
  the App's separate identity and exact permission and installation scope.
- `verify_release_app(snapshot, app_id, installation_id, github)` verifies the
  configured release App and installation for the named repository. It must
  not request the release private key from the protected environment.
- `verify_source_ref(snapshot, github)` is mandatory when `webhook_ref` is the
  bare default branch name. It must establish from authenticated historical
  event evidence that the triggering ref was exactly
  `refs/heads/<configured default branch>`, bound to the snapshot's repository,
  workflow, run, attempt, event, SHA and deployment. A run's `head_branch`,
  commit ancestry, or the current absence of an equally named tag does not
  establish the historical ref. Reject missing, stale, or ambiguous evidence.
  There is currently no qualified provider of this proof; bare-ref requests
  therefore remain blocked until one is implemented and validated.
- `verify_bootstrap(snapshot, github)` verifies the eligible protected push,
  selected package/version baseline, single writer and any prior PR. It must
  support the first run with no prior PR or tags.
- `resolve_observer(snapshot, github)` verifies the #872 observer-to-controller
  linkage, including the authoritative observer run and attempt and exact
  event association. It returns `run_id`, `attempt`, `pr_number`, and
  `head_sha`. If GitHub cannot establish an unambiguous association, it blocks.
- `verify_issuance(snapshot, pr, commit, github)` verifies #847's authenticated
  App issuance receipt for the exact commit, repository, App, successful
  producer run and attempt, and checks PR metadata attribution separately.
- `resolve_stable(snapshot, github)` verifies and returns `pr_number`,
  `final_head`, `squash_sha`, `assets_digest`, `candidate_stage`, and
  `squash_stage`. Receipt objects contain `kind`, `source_sha`, `result`,
  `run_id`, `run_attempt`, `job_id`, `workflow_id`, and for squash
  `assets_digest`. The asset digest uses `sha256:<lowercase hex>`.
- `verify_merge(snapshot, pr, squash, github)` verifies final-head approval,
  review and actual squash-signature/message policies, Git ancestry, and that
  the squash is included in the triggering push's introduced history.
- `verify_stage_receipt(snapshot, receipt, run, github)` verifies the signed
  receipt's signer, repository, exact stage job and attempt, target and
  deployed revision, asset inventory, successful integration, and producer
  provenance. It confirms that the job completed successfully after recording
  the receipt. A successful workflow run alone is insufficient. Query GitHub's
  list-jobs-for-a-run-attempt endpoint and consume every page before matching
  the exact job ID, completion, and success. A direct job lookup alone does not
  prove membership in that attempt. The host client exposes
  `list_attempt_jobs(owner, repo, repository_id, run_id, attempt, max_jobs=...)`
  using its scoped installation token and the bounded graph reader. Supply the
  reviewed repository identity and a justified limit, never values selected by
  the receipt. The reader rejects redirects, mismatched identities, duplicate
  jobs, changing counts and incomplete pages. Each call fetches fresh pages;
  pagination is not an atomic snapshot and a stable count does not rule out
  concurrent replacements. The owner must independently evaluate freshness,
  job membership, successful completion and the signed receipt. This reader
  does not implement or qualify the receipt verifier.
- `verify_publication(snapshot, release, github)` verifies the approved stable
  tag protections, immutability and all publication prerequisites, including
  the asset inventory that will be published.

No provider implementing these trusted methods, App host, or admission fence is
included here. The owner must implement and qualify them before activation;
wrapping unverified request JSON in these methods is not an implementation.
The host must also use the policy core's independently enforced admission
fence through callback completion, and the key-bearing worker must recheck the
live opt-in and eligibility before using credentials. The policy rejects null
deployments and ambiguous PR associations pending live qualification.

The unit tests use fake API and evidence implementations. They test the
verifier's own fail-closed checks, not App signing, the independent protection
rule, actual review state, signed receipts, provider controls, or real GitHub
callback timing.
