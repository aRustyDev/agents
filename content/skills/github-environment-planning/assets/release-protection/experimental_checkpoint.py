"""Experimental, unwired checkpoint protocol; this is not a qualified fence.

The injected authority must provide authenticated, linearizable reads and exact
compare-and-swap, reject rollback/reset, and enforce exclusive nonexpiring
intents independently of local SQLite. All actors and both logical stores must
participate. The snapshot callback must atomically cover both stores under an
external lock held throughout each operation and recovery. These properties are
assumptions, not enforced by this module; an in-memory fake is not an authority.

Recovery requires independently verified quiescence (including old processes
and outstanding network requests), external-effect settlement, and the exact
local snapshot's provenance. A verifier cannot make these true by assertion.
The authority's own administration, restoration and authentication are trusted.
The callback, repository-variable and preflight target records are narrowly
modeled inputs, not verification that the supplied action sends that request.
All other operations are unsupported. The target disappears at settlement;
independent immutable retention of the complete intent and outcome history is
required for recovery after local state loss. This module does not enforce it.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
import secrets
from typing import Callable, Protocol


class CheckpointError(RuntimeError):
    pass


@dataclass(frozen=True)
class Target:
    """Nonsecret identity of one modeled GitHub effect.

    The caller must independently ensure the actual request matches this
    descriptor. Only callbacks, repository-variable writes, and preflight
    observations are modeled; other authorization changes are rejected.
    """
    kind: str
    repository_id: int
    resource: str
    action: str
    run_id: int | None = None
    attempt: int | None = None
    deployment_id: int | None = None
    protected_job_id: int | None = None
    before: str | None = None


def _validate_target(target: object) -> Target:
    if type(target) is not Target or type(target.repository_id) is not int or not 0 < target.repository_id < 2**63:
        raise CheckpointError('invalid operation target')
    if target.kind == 'callback':
        if (not isinstance(target.resource, str) or not re.fullmatch(r'[A-Za-z0-9_. -]{1,100}', target.resource)
                or target.action not in ('approve', 'reject')
                or any(type(x) is not int or not 0 < x < 2**63
                       for x in (target.run_id, target.attempt, target.deployment_id, target.protected_job_id))
                or target.before is not None):
            raise CheckpointError('invalid callback target')
    elif target.kind == 'preflight':
        if (target.resource != 'preflight' or target.action not in ('submit', 'matches')
                or target.before is not None or any(x is not None for x in
                    (target.run_id, target.attempt, target.deployment_id, target.protected_job_id))):
            raise CheckpointError('invalid preflight target')
    elif target.kind == 'repository_variable':
        if (not isinstance(target.resource, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,99}', target.resource)
                or target.action not in ('set_true', 'set_false')
                or target.before not in ('true', 'false')
                or any(x is not None for x in (target.run_id, target.attempt, target.deployment_id,
                                               target.protected_job_id))):
            raise CheckpointError('invalid variable target')
    else:
        raise CheckpointError('unsupported operation kind')
    return target


@dataclass(frozen=True)
class Record:
    domain: str
    generation: int
    phase: str
    digest: str
    operation: str | None = None
    target: Target | None = None


class Authority(Protocol):
    def read(self) -> Record:
        """Return the latest record, never a stale or missing record."""

    def compare_and_swap(self, expected: Record, replacement: Record) -> bool:
        """Linearizable exact CAS; only the authority can persist records."""


class RecoveryVerifier(Protocol):
    def verify(self, record: Record, snapshot_digest: str, evidence: object) -> None:
        """Raise unless independent quiescence, settlement and provenance hold."""


def snapshot_digest(snapshot: tuple[bytes, bytes]) -> str:
    """Hash two framed opaque canonical logical snapshot components.

    Canonicalization and exclusion of secrets are the snapshot provider's
    responsibility. Include all security-relevant state, such as challenge and
    key epochs, in these logical snapshots or use a wider separately qualified
    snapshot. SQLite file bytes, including WAL state, are not canonical.
    """
    if not isinstance(snapshot, tuple) or len(snapshot) != 2 or any(
        type(part) is not bytes for part in snapshot
    ):
        raise CheckpointError('expected two canonical byte snapshots')
    digest = hashlib.sha256(b'issue-868/checkpoint/v1\0')
    for part in snapshot:
        digest.update(len(part).to_bytes(8, 'big'))
        digest.update(part)
    return digest.hexdigest()


def _validate(record: object) -> Record:
    if not isinstance(record, Record) or type(record.generation) is not int or record.generation < 0:
        raise CheckpointError('invalid authority record')
    if (type(record.domain) is not str or len(record.domain) != 64
            or any(c not in '0123456789abcdef' for c in record.domain)):
        raise CheckpointError('invalid authority domain')
    if (record.phase not in ('settled', 'intent') or type(record.digest) is not str
            or len(record.digest) != 64 or any(c not in '0123456789abcdef' for c in record.digest)):
        raise CheckpointError('invalid authority record')
    if record.phase == 'settled' and (record.operation is not None or record.target is not None):
        raise CheckpointError('invalid settled record')
    if record.phase == 'intent' and (type(record.operation) is not str
            or len(record.operation) != 32 or any(c not in '0123456789abcdef' for c in record.operation)):
        raise CheckpointError('invalid intent record')
    if record.phase == 'intent':
        _validate_target(record.target)
    return record


class Checkpoint:
    """Never automatically initialize, settle, expire or repair an anchor."""

    def __init__(self, authority: Authority, snapshot: Callable[[], tuple[bytes, bytes]], domain: str,
                 *, repository_id: int):
        # Domain is a pinned digest binding repository, controller, incarnation,
        # security configuration and schema. Never derive it from authority data.
        if type(domain) is not str or len(domain) != 64 or any(c not in '0123456789abcdef' for c in domain):
            raise CheckpointError('invalid pinned domain')
        if type(repository_id) is not int or not 0 < repository_id < 2**63:
            raise CheckpointError('invalid pinned repository')
        self._authority = authority
        self._snapshot = snapshot
        self._domain = domain
        self._repository_id = repository_id

    def _read(self) -> Record:
        record = _validate(self._authority.read())
        if record.domain != self._domain:
            raise CheckpointError('authority domain mismatch')
        if record.phase == 'intent' and record.target.repository_id != self._repository_id:
            raise CheckpointError('authority repository mismatch')
        return record

    def run(self, target: Target, action: Callable[[], object]) -> object:
        _validate_target(target)
        if target.repository_id != self._repository_id:
            raise CheckpointError('operation repository mismatch')
        if not callable(action):
            raise CheckpointError('invalid action')
        record = self._read()
        if record.phase != 'settled':
            raise CheckpointError('unsettled intent')
        if snapshot_digest(self._snapshot()) != record.digest:
            raise CheckpointError('snapshot mismatch')
        intent = Record(self._domain, record.generation + 1, 'intent', record.digest, secrets.token_hex(16), target)
        # If this call raises, this actor performs no action. If the CAS applied,
        # the intent persists. If it did not reach the authority, there is no
        # global freeze; another actor may safely acquire a fresh intent.
        if self._authority.compare_and_swap(record, intent) is not True:
            raise CheckpointError('intent reservation failed')
        # Never clear the intent here, including on success or exception. A
        # process crash and an unknown HTTP response are indistinguishable.
        return action()

    def recover(self, expected: Record, evidence: object, verifier: RecoveryVerifier) -> None:
        expected = _validate(expected)
        if expected.phase == 'intent' and expected.target.repository_id != self._repository_id:
            raise CheckpointError('recovery repository mismatch')
        if expected.phase != 'intent' or self._read() != expected:
            raise CheckpointError('intent changed or absent')
        digest = snapshot_digest(self._snapshot())
        # Verification is an independent trust boundary, not a Boolean supplied
        # by the operation. It must reject a restored or incomplete snapshot.
        if verifier.verify(expected, digest, evidence) is not None:
            raise CheckpointError('invalid verifier result')
        settled = Record(self._domain, expected.generation + 1, 'settled', digest)
        if self._authority.compare_and_swap(expected, settled) is not True:
            raise CheckpointError('recovery CAS failed')
        # A timeout after commit is ambiguous to the caller; quiescence and
        # settlement must already have been established before this CAS.
