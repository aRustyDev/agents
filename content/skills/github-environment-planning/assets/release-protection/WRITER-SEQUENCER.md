# Cooperating-writer sequencer

`writer_sequencer.py` orders **only operations explicitly routed through it**.
It is not an admission fence, an authorization-change fence, or an independent
control over GitHub. The policy host can opt into this sequencer. In particular, it
cannot prevent a repository owner, collaborator, GitHub App, deploy key, review
author, external provider, or GitHub itself from changing relevant state by
another path. Do not supply it as `authorization_fence` or activate release
access on the basis of these tests.

To opt the host in, set `cooperating_sequencer` to
`{"database_path": "/absolute/canonical/path/writers.sqlite"}` in trusted host
settings. The host validates App permission configuration before constructing
the sequencer and rejects paths that alias the queue, SQLite sidecars, queue
lock, or App private key. Both independent policy fences remain required. It
runs the entire `policy.approve` call, including snapshots and callback settlement,
inside `run('callback', ...)`. A busy or uncertain sequencer causes the claimed
delivery to enter `needs_reconciliation`; there is no automatic retry. An
exception before the callback also leaves the sequencer uncertain, even when
the remote operation did not start. Inspect and reconcile both durable stores;
never clear uncertainty merely to restore throughput. A reconciled queue record
remains a permanent tombstone for that run.

**Every successful action also requires explicit operator reconciliation.** A
normal callback or mutation returns to its caller but leaves the sequencer in
`awaiting_reconciliation`, blocking every later cooperating action. The host
also leaves a successful delivery in `awaiting_reconciliation`, blocking all
new queue claims. The two stores must each be reconciled after an operator
independently establishes the outcome and any required drain. This manual
per-operation step is a deliberate throughput and availability tradeoff.

On one trusted host, construct `WriterSequencer` with an absolute path to a
private, persistent SQLite database on a local filesystem with reliable SQLite
transactions and `flock`. An ordinary open refuses a missing or unmarked store.
For a genuinely new, independently reviewed history, stop all workers and call
`WriterSequencer.initialize_fresh_offline(path, operator_attests_new_and_reviewed=True)`.
For an existing unmarked database with the exact current legacy schema, first
stop and independently drain all old workers, issued tokens and in-flight
requests; review **every** historical row, including already reconciled rows.
Then call `WriterSequencer.adopt_legacy_offline(path, operator_attests_stopped_and_drained=True)`.
Adoption keeps every row and does not settle outstanding barriers. Neither
assertion proves that a path is truly new, that remote operations drained, or
that another old worker cannot restart. If review is inconclusive, do not
initialize or adopt. A partial initialization leaves files that ordinary open
and fresh initialization refuse; preserve them for offline review. The marker
is checked with the state in each transaction, but it is not independent of
the database and cannot detect restoration of an older valid marked store.
Use one canonical database and lock path for every
cooperating operation. Protect the containing directory and all ancestors from
replacement; protect the files and operator identity from other writers. The
sequencer pins each database and lock file's device and inode and checks them
before reuse. SQLite reopens the database by pathname after that check, so a
trusted private directory remains necessary to prevent a check/open race.
The
sequencer has no independent anti-rollback anchor: restoring an older, valid
database snapshot can erase a later unresolved barrier. Prevent rollback and
require independently reviewed offline recovery before using a restored or
replacement database. Do not use path aliases, multiple database copies,
network filesystems, distributed
hosts, or action processes that can continue writing after the lock-holding
process dies. These restrictions are requirements, not properties verified by
the sequencer. The database stores random operation IDs, kinds, and states; it
does not need GitHub tokens, key material, payloads, or external responses.
The expected table, unique unsettled-operation index and enrollment marker are
checked before state transitions. Incompatible schema or malformed state is
rejected rather than automatically repaired or adopted.
The experimental protocol and broader recovery requirements are described in
[anti-rollback and recovery](ANTI-ROLLBACK.md); that protocol is not integrated.

Call `run('callback', action)` or `run('mutation', action)` for synchronous
cooperating work. The action must return only when its remote outcome has been
authoritatively settled; an HTTP timeout, lost reply, callback ambiguity, or
cleanup failure must raise rather than be suppressed. An operation is persisted
as `active` before its action runs and held under the cross-process lock until
the action and its settlement finish. The row remains `active` until the OS
lock is released and its descriptor closes successfully; a normal action then
records `awaiting_reconciliation`, which still blocks other operations. An
exception from the action records `uncertain`; a crash or lock-cleanup
failure before finalization leaves `active`. All three states block all
later cooperating actions across process restarts, with no automatic timeout or
retry. Local serialization cannot bind a GitHub callback to an attempt or
establish that a remote outcome is settled.

The policy host and controller-mediated opt-in writer attempt to revoke each
usable returned installation token with `DELETE /installation/token` before
their reserved operation can settle, including after an action or token-scope
validation failure. Only HTTP 204 is accepted. Failed or ambiguous revocation
leaves the operation uncertain, including when the GitHub write already
succeeded; the earlier action error remains primary if both fail. A lost or
malformed issuance response or a crash can leave an issued token unavailable
for revocation. Do not assume revocation or automatically replay: independently
investigate and reconcile the operation. A 204 response does not establish that
in-flight requests drained or that other writers are excluded. These checks do
not qualify this sequencer as an admission or authorization-change fence.

If the post-action SQLite commit or connection close reports an error, the row
may be `active` or `awaiting_reconciliation`; both preserve the barrier. A
failure while committing an explicit reconciliation may itself have an ambiguous
local outcome. The operator has already asserted a final outcome at that point
and must inspect the database rather than replay the remote action. Until
database-error and crash behavior are independently qualified, this sequencer
is not qualified for operational use.

`unresolved()` returns `(operation_id, kind, state)` for investigation. A
trusted operator must independently determine the final outcome and whether
releasing the barrier is safe, then call `reconcile(operation_id, 'applied')`
or `reconcile(operation_id, 'not_applied')`. The operator is asserting that
outcome; the method does not verify GitHub state or retry the operation. It
rejects a wrong ID or outcome and cannot run while another process holds the
sequencer lock. If an earlier remote callback might still take effect, or its
target attempt cannot be established, leave the barrier in place. Do not treat
an absent or ambiguous API response as proof that nothing was applied.
The action may already have finished and released its lock while its original
process is still finalizing the database. An operator reconciliation can race
that finalization; the operator must establish the remote outcome independently
and must not infer it merely from an unlocked file or an `active` row.

Before this groundwork could participate in a qualified control, independently
establish and enforce the complete writer inventory, admin and reviewer trust
boundary, exclusion of direct and platform-initiated changes, crash recovery,
callback settlement, and the selected revocation linearization point. Those
conditions are not established here. The separate admission and authorization
controls remain mandatory and release activation remains blocked.

The local tests exercise ordering with cooperating test actions. They do not
show that any GitHub writer is controlled. A read-only live fixture, even when
used to validate identity or API access, does not qualify GitHub mutation
exclusion, callback binding, or either independent fence.

In a read-only disposable-repository exercise, a GitHub GET held the callback
reservation while a competing in-memory mutation was rejected. The mutation
remained blocked after the GET completed and until explicit reconciliation.
No GitHub mutation or protection callback was sent.
