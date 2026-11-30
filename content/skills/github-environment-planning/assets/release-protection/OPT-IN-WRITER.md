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

`OptInWriter.set_enabled(True)` and `set_enabled(False)` run inside the provided
`WriterSequencer` mutation reservation. After checking App and installation
identity, the writer requests an installation token narrowed to the configured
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
is **not** connected to `policy.approve` and does not prove that a callback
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
