# Cooperating opt-in writer

`opt_in_writer.py` provides a bounded, controller-mediated update of one
existing repository opt-in variable. It is **not an authorization fence** and
is not wired into the policy host. It does not prevent an owner, collaborator,
other App, token, or platform behavior from changing the opt-in or any other
authorization input outside the controller. It cannot freeze PR state, reviews,
branch or environment protections, release evidence, or key access. The
independent admission and authorization controls remain mandatory.

Configure `WriterConfig` from trusted operator-controlled data: exact owner,
repository, numeric repository ID and variable name; distinct numeric writer,
policy and release App and installation IDs; and the HTTPS GitHub API origin.
Provision a separate writer App and installation with Variables write and the
implicit Metadata read permission. The writer App key path must be readable only
by its trusted host identity. Do not accept configuration, identities, key
paths, or the sequencer location from workflow inputs or webhook data.
Independently restrict who can mint other tokens for the writer App; narrowing
this client's token does not restrict other tokens or independently exclude
other writers.

`OptInWriter.set_enabled(True)` and `set_enabled(False)` require an injected
`token_authority` as well as the provided `WriterSequencer` mutation reservation.
The authority must reserve the same independently protected, repository-wide
barrier used by the host's policy-token lifecycle. Its immutable target is
`(repository_id, 'repository_variable', writer_app_id, writer_installation_id,
owner, repo, variable_name, requested_value, api_origin, operation_nonce)`, where
the operation nonce is a fresh 128-bit value in hexadecimal for each update.
The authority must bind and confirm the entire target so a reservation from an
earlier identical update cannot authorize a later one. The first tuple field
is the same repository key as the host's callback target. The provider must pin
the GitHub API origin in its protected configuration because numeric repository
IDs alone do not identify a GitHub instance. A real provider must make these
target kinds compete, and preserve a reservation until independent
settlement has established both outcome and request/token drainage. There is no
qualified provider in this starter. The reservation starts before the writer
token is minted and covers the patch and token revocation. Literal `True`
confirmation is required before issuance and the patch, after issuance and
revocation, and after context exit. These sampled checks cannot restore a lost
barrier or prove that it remained enforced between checks. The previous variable
value is observed after reservation. Before patching, the writer requires
`bind_before(target, value)` and then `confirm_before(target, value)` to return
literal `True`; it checks that binding again after token revocation and context
exit. A conforming provider must atomically and durably bind exactly one observed
`true` or `false` value to the entire unique target while that reservation remains
held, reject a different target or value, and retain the binding through recovery.
An unavailable, ambiguous, conflicting, or lost binding prevents the patch or
leaves the completed operation uncertain, as appropriate. An older provider
without these methods fails before token issuance. These checks cannot establish
that an independent observer authenticated the prior value or that GitHub writers
were excluded; a qualified recovery verifier still needs to establish those facts
and request drainage. No provider or recovery verifier is supplied. After checking
App and installation identity, the writer requests an installation token narrowed to the configured
repository ID and Variables write. It rejects any token response that does not
confirm precisely that repository and Variables write plus Metadata read. It
reads the repository identity and existing variable, patches the fixed variable
path with only the literal `true` or `false`, requires HTTP 204, and rechecks
the repository identity and variable value. It does not create missing variables
or retry. An API failure, ambiguous response or failed readback leaves the
sequencer uncertain and requires independently established operator
reconciliation. A concurrent direct writer can still change state after
readback. Invalid local arguments are rejected before any reservation or API
call. A successful update also leaves an `awaiting_reconciliation` record;
the operator must independently establish the final outcome and explicitly
reconcile it before another cooperating action can start.

`OptInWriter.run_callback(action)` can order a cooperating synchronous callback
against these mutations on the same sequencer. The action must establish a
final outcome before returning and must raise on any uncertainty. This wrapper
does not acquire the shared token authority and is **not** connected to
`policy.approve`; callers must not use it as an authorization control. It does
not prove that a callback
targets a particular job or attempt. Its successful return also requires
explicit operator reconciliation. Read [WRITER-SEQUENCER.md](WRITER-SEQUENCER.md)
for single-host storage, process lifetime, recovery and reconciliation
requirements. The underlying GitHub client uses HTTPS, rejects redirects and
restricts paths; the writer does not log or persist tokens or payloads. Configure
host logging and error reporting to avoid capturing credentials from any other
component. A token is scoped in memory for this operation only.

The host must remain fail closed until qualified controls independently exclude
all out-of-band authorization writers and bind admission to the intended
request. This module and local tests establish neither condition. See GitHub's
[repository-variable API](https://docs.github.com/en/rest/actions/variables#update-a-repository-variable)
and [installation-token API](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app).
