"""Experimental preflight wrapper for the shared checkpoint; not a fence.

All preflight observations and GitHub effects must use the SAME independently
administered rollback-resistant, linearizable authority and common exclusion
boundary. Every controller and every preflight entry point must participate.
The checkpoint snapshot must cover all relevant stores and configuration; this
wrapper cannot establish that its snapshot provider actually does so.

The host runner is not integrated. A caller holding the underlying evidence
can bypass this wrapper. Successful and failed operations leave an intent until
independently verified recovery. Process death or a free local lock does not
establish old-worker quiescence or the settlement of delayed GitHub requests.
Authority provisioning, immutable history, recovery verification and every
GitHub-side fence are outside this prototype.

The preflight intent is repository-wide and contains neither a run nor a token.
If local state is lost, it cannot identify the affected run; recovery must
investigate conservatively and remain blocked when the impact is uncertain.
"""
import durable_preflight
import experimental_checkpoint as checkpoint
import experimental_checkpoint_lock as locking


class QuarantineError(RuntimeError):
    """The shared preflight quarantine cannot be safely configured."""


class QuarantinedPreflight:
    """Reserve the shared checkpoint before either preflight observation.

    There is deliberately no automatic settlement, even after success: every
    invocation blocks future participants pending separately verified recovery.
    """
    def __init__(self, evidence, serialized_checkpoint, *, repository_id):
        if (not isinstance(evidence, durable_preflight.DurablePreflightEvidence)
                or not isinstance(serialized_checkpoint, locking.SerializedCheckpoint)
                or type(repository_id) is not int or not 0 < repository_id < 2**63
                or evidence.config.repository_id != repository_id
                or serialized_checkpoint._checkpoint._repository_id != repository_id):
            raise QuarantineError('invalid pinned preflight checkpoint')
        self._evidence = evidence
        self._serialized = serialized_checkpoint
        self._repository_id = repository_id

    def _run(self, kind, action):
        target = checkpoint.Target('preflight', self._repository_id, 'preflight', kind)
        try:
            # The checkpoint reserves its durable intent before invoking action,
            # then retains it regardless of action result or exception. A lost
            # CAS response cannot cause this caller to observe local state.
            return self._serialized.run(target, action) is True
        except Exception:
            return False

    def submit(self, token):
        return self._run('submit', lambda: self._evidence.submit(token))

    def matches(self, snapshot):
        return self._run('matches', lambda: self._evidence.matches(snapshot))
