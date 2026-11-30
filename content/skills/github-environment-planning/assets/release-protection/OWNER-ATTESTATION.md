# Owner credential-inventory assertion

`owner_attestation.py` verifies a signed **owner assertion for audit evidence**.
It is not wired into the host and is not an admission fence, an authorization
fence, an inventory API, or proof that GitHub excludes any writer. A valid
signature shows that the holder of the configured private key signed the
statement. It does not establish who controls that key, whether the statement
is complete or true, whether a listed credential is harmless, or whether an
unlisted or future writer can act. Keep the independent controls mandatory.

The operator independently binds the numeric GitHub owner and repository IDs,
controller App and installation IDs, and owner's RSA public JWK to protected
host configuration. The public JWK has exactly `kty`, `n`, and `e`, with a
2048–4096-bit RSA modulus and exponent 65537. Pin the key through an
independently authenticated owner-setup process; do not accept it from a
statement, workflow input, webhook, or network request. The private signing key
remains with the owner. This component accepts no token, password, private key,
credential value, credential hash, free-form comment, or other secret field.

`ChallengeStore` requires a private persistent local SQLite file and a private
owner-controlled directory. Protect all ancestors, use one canonical ledger for
the verifier, and prevent restoration of an earlier database snapshot. The
ledger stores only random challenges, issuance times, consumption status, and a
clock watermark;
it does not store the signed statement, signature, or credential inventory. A
fresh `issue()` result is a 256-bit lowercase hex challenge. An owner signs a
statement containing that exact challenge. `verify(raw, signature, challenge)`
returns the nonsecret decoded statement only after signature, format, identity,
time, and atomic one-time challenge consumption all succeed; otherwise it
returns `None`. A replay or concurrent duplicate can succeed at most once for
the same non-rolled-back ledger. A crash or ambiguous consume commit can require
issuing a new challenge; never restore an old ledger to make a challenge usable.
The wall-clock high-water mark advances in SQLite write transactions on
issuance, every verification attempt (including rejected input), and challenge
consumption. A clock earlier than the persisted mark fails closed across
restart. If the clock jumps forward incorrectly, operations remain denied
until time catches up or an independently reviewed recovery is performed. A
previous ledger without a watermark is rejected, not automatically migrated.
This only detects regressions observed by this ledger: it cannot detect a
forward-and-back jump between calls, an inaccurate clock that never advanced,
or restoration of an earlier database snapshot. Trusted clock management and
anti-rollback persistent storage remain operator responsibilities.
Restoring an older valid ledger can make an already consumed signed statement
acceptable again. The experimental [anti-rollback and recovery](ANTI-ROLLBACK.md)
protocol is not integrated with this verifier.
The ledger retains consumed entries and fails closed after 10,000 challenges;
replace it only through an independently reviewed operator procedure that
preserves the no-rollback and challenge-binding requirements.

The input is the exact ASCII bytes from `json.dumps(statement, sort_keys=True,
separators=(',', ':'), ensure_ascii=True)`. The detached raw signature uses
OpenSSL-compatible RSA/SHA-256 over the domain separator bytes
`b'repo-init-owner-inventory-v1\0'` followed by those exact JSON bytes. The
statement has exactly these fields:

- `version`: integer `1`.
- `owner_id`, `repository_id`, `controller_app_id`, and
  `controller_installation_id`: the exact configured positive numeric IDs.
- `challenge`: the freshly issued lowercase hex challenge supplied separately
  to `verify` by the trusted caller.
- `issued_at` and `expires_at`: integer Unix seconds. Issuance must not precede
  the challenge; the statement must be currently valid for at most 300 seconds,
  and the challenge must be no more than 600 seconds old. Trustworthy host and
  owner clocks are required.
- `controller_routing`: literal `true`, recording the owner's statement that
  their relevant changes will follow the controller protocol.
- `inventory`: an object with exactly `installed_apps`, `authorized_apps`,
  `oauth_apps`, `personal_access_tokens`, `deploy_keys`, and `collaborators`.
  Each category is either `{"status":"unknown"}` or
  `{"status":"reviewed","ids":[...]}`, where IDs are sorted, unique,
  positive nonsecret integers (at most 128 per category). An explicitly
  reviewed empty list is distinct from unknown; if numeric IDs are unavailable,
  use unknown rather than inventing IDs or inserting credential values.
  A reviewed installed-App list must include the configured controller App ID.

The library does not fetch GitHub inventories, decide which listed identities
have permissions, or check whether the owner followed the routing commitment.
An unknown category can be faithfully recorded, but must not be interpreted as
an empty inventory or as evidence of exclusion. Acceptance does not extend the
statement's expiry, and an owner or other writer may change state immediately
after verification; callers
must not treat a cached result as current or as a lock on GitHub state.
Review installed and authorized
Apps separately: GitHub notes that suspending an installation does not revoke
user authorization. Include OAuth grants, PATs, write-capable deploy keys,
collaborators, automation, and platform-initiated changes in any independent
security review. See GitHub's [installed App guidance](https://docs.github.com/en/apps/using-github-apps/reviewing-and-modifying-installed-github-apps),
[OAuth scopes](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps),
and [deploy key guidance](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys).

Bound request size, connection count, signing/verification rate and request
timeouts at any future ingress. Verification uses the configured OpenSSL binary
and temporary private files for the public key and signature, not the private
signing key. A process killed during verification can leave those nonsecret
temporary files for the host operator to remove. No ingress, owner onboarding,
production key, or controller
integration is provided here. Local tests use generated disposable keys and do
not establish that a real GitHub account or repository has no other writers.
