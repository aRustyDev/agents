"""Offline-only model of a shared snapshot and reservation boundary.

``execute`` always denies: no independent GitHub admission fence,
authorization-change fence or operation verifier is integrated. ``simulate``
accepts only the exact in-memory signer and transport defined here and returns
an inert request description. It cannot send a GitHub request or use a real
journal transport. Its assumptions and tests do not qualify those controls.
"""
from dataclasses import replace

import experimental_aws_client as aws
import experimental_checkpoint as checkpoint
import experimental_checkpoint_lock as checkpoint_lock
import experimental_request_binding as binding
import experimental_snapshots as snapshots


class GuardedDispatchError(Exception):
    """A production effect is disabled or a simulation is unavailable."""


class FixtureSigner:
    """In-memory test signer; it never accesses or signs credentials."""
    __slots__ = ()

    def sign(self, method, url, body):
        return {}


class FixtureTransport:
    """In-memory scripted responses only; this transport never uses network."""
    __slots__ = ('_responses', 'calls')

    def __init__(self, responses):
        if type(responses) is not list:
            raise GuardedDispatchError('Invalid fixture responses')
        self._responses = list(responses)
        self.calls = []

    def request(self, method, url, body, headers):
        self.calls.append((method, url, body))
        if not self._responses:
            raise GuardedDispatchError('Fixture response unavailable')
        result = self._responses.pop(0)
        if type(result) is not tuple or len(result) != 2:
            raise GuardedDispatchError('Invalid fixture response')
        return result


class GuardedDispatcher:
    """Hold a local lock across a four-store check and offline simulation.

    The provided local lock and snapshot provider have not been independently
    qualified. All local writers must use the same lock, and an independently
    protected journal and GitHub-side fences remain mandatory. The production
    entry point denies without reading the journal or sending an effect.
    """
    def __init__(self, api, lock, repo, *, queue_path, sequencer_path, challenge_path, evidence):
        if type(api) is not aws.JournalApiClient or type(lock) is not checkpoint_lock.SerializedCheckpoint:
            raise GuardedDispatchError('Invalid controller')
        try:
            self._repo = replace(binding._repository(repo))
            if (self._repo.repository_id != api._repository_id
                    or self._repo.repository_id != lock._checkpoint._repository_id
                    or api._domain != lock._checkpoint._domain):
                raise GuardedDispatchError('Repository or domain pin mismatch')
        except Exception:
            raise GuardedDispatchError('Invalid pinned repository or domain') from None
        self._api, self._lock = api, lock
        self._paths = (queue_path, sequencer_path, challenge_path)
        self._evidence = evidence

    def execute(self, target):
        """Production effects remain disabled until the fences are qualified."""
        raise GuardedDispatchError('GitHub effects are not enabled')

    def simulate(self, target):
        """Exercise an in-memory reservation and return an inert description."""
        if type(self._api._signer) is not FixtureSigner or type(self._api._transport) is not FixtureTransport:
            raise GuardedDispatchError('Simulation requires offline fixture transport')
        try:
            checkpoint._validate_target(target)
            if target.kind not in ('callback', 'repository_variable') or target.repository_id != self._repo.repository_id:
                raise GuardedDispatchError('Unsupported target')
            allowed = self._repo.environment if target.kind == 'callback' else self._repo.variable
            if target.resource != allowed:
                raise GuardedDispatchError('Target not pinned')
            target = replace(target)
            with self._lock._exclusive():
                expected = self._api.head()
                if expected.phase != 'settled':
                    raise GuardedDispatchError('Journal requires recovery')
                actual = checkpoint.snapshot_digest(snapshots.snapshot(*self._paths, self._evidence))
                if actual != expected.digest:
                    raise GuardedDispatchError('Protected snapshot mismatch')
                intent = self._api.reserve(expected, target)
                return intent, binding.describe(self._repo, intent.target)
        except Exception:
            raise GuardedDispatchError('Simulation unavailable') from None
