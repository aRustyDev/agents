# Personal-repository writer drift observation

`writer_inventory.py` and `writer_inventory_github.py` provide a **read-only
snapshot comparison**, not a writer-exclusion proof, an admission fence, an
authorization-change fence, or an activation gate. They are not wired into the
policy host. A matching result means only that the supported observations match
an independently reviewed manifest at the times the APIs were read.

The manifest pins the numeric personal-repository and owner IDs, default branch,
all expected collaborator IDs and their five effective permission flags, all
deploy-key IDs and read-only flags, and all expected workflow IDs, paths,
states, and SHA-256 digests of exact workflow bytes. The owner must appear in
both the manifest and the visible collaborator list with admin, push, and pull
permissions. The current default branch head is sampled before and after the
reads, and workflow bytes are fetched at that immutable commit. A pending
collaborator invitation is drift: its recipient may acquire access later.
Unknown, hidden, malformed, duplicate, incomplete or inaccessible facts fail
closed as `unavailable`. GitHub-generated dynamic workflows and workflow IDs
whose file is absent at the sampled head are unsupported and also yield
`unavailable`; never silently ignore them. Exact workflow bytes do not by
themselves prove runtime permissions or the behavior of referenced actions.

Construct `GitHubPersonalReader(owner, repo, repository_id, owner_id, token,
owner_visibility_reviewed=True)` with a trusted, owner-authenticated **user
token** after independently reviewing its effective owner visibility. The
required flag is a trusted operator assertion, not evidence that GitHub has
enforced that visibility. The repository's Metadata,
Administration, Actions and Contents read permissions and sufficient effective
owner visibility are required; inaccessible endpoints make the observation
unavailable. The token is only used in memory for GET requests to fixed
`https://api.github.com`, with TLS, bounded responses and redirects rejected.
All collaborator, deploy-key, invitation and workflow pages must be consumed;
page limits, malformed links, duplicate IDs, inconsistent totals and
changed branch heads fail closed. GitHub may use a numeric repository URL in
pagination metadata; its ID and endpoint must match the pinned repository, and
the adapter synthesizes the next request at the configured owner/repository
path instead of fetching the supplied link. Do not use a policy App installation
token as proof that it can see all owner-level data. The supported API pages are not an
atomic snapshot and the owner must independently confirm that the chosen token
has complete visibility. Store the manifest and any token in protected local
storage; do not log tokens, public key material, identity-bearing API bodies,
headers, or underlying adapter exceptions.

`observe(manifest, reader)` returns only `observed_match`, `drift`, or
`unavailable` and a fixed list of unresolved coverage categories. It always
marks App installations, personal tokens and SSH keys, OAuth authorizations,
GitHub/platform actors, workflow runtime and credentials, external actors,
branch/ruleset and environment protections, repository/organization variables,
PR/review/release evidence, and concurrent changes as **unknown**. The installed
App/credential inventory is not made complete by `/user/installations`, which is
scoped to the requesting App. The auditor does not emit principal IDs or public
keys. Do not interpret `observed_match` as safe, complete, authorized, or
proof that no writer can act. A malicious or accidental change can occur after
any read, and owner cooperation is a trust assumption, not enforced exclusion.

Before creating a manifest, independently review owner account App/OAuth/PAT
and SSH settings, workflow capability and action provenance, review actors and
other relevant writers. Record numeric IDs and exact expected bytes in the
protected reviewed manifest without copying secret values. For a transport
fixture, a self-generated manifest can check API compatibility only; it is not
independent review. Keep the independent admission and authorization fences in
place regardless of the auditor's output. The optional
[owner assertion verifier](OWNER-ATTESTATION.md) can record a signed review,
but does not prove completeness or prevent an out-of-band write.
