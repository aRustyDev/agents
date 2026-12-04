"""Unwired append-only checkpoint authority; not a qualified service.

The injected journal must be independently administered, authenticated and
linearizable. ``read`` must return the complete, current, immutable history
from one pinned incarnation; ``append`` must atomically reject stale revisions
and preserve every earlier entry. A hash chain cannot prove freshness or stop
rollback of the journal itself. Its administration, availability, retention,
credentials and recovery are outside this module's protection.

The journal is the *sole* checkpoint authority, not an audit log written in a
second transaction beside another mutable authority. A timeout may mean the
append committed; do not retry an action. Provisioning, initial enrollment,
transport, authentication and external verification are deliberately absent.
Settlement commits a claimed outcome and the digest of nonsecret evidence, but
the digest is a commitment, not proof: a separately qualified verifier must
establish quiescence and the outcome independently. The evidence bytes are not
retained here and must be preserved separately; the digest cannot reconstruct
them. This module does not authenticate the verifier or verify reality.
"""
import hashlib
import json
import re
from typing import Protocol

import experimental_blob_authority as blob
import experimental_checkpoint as checkpoint


class HistoryError(checkpoint.CheckpointError):
    """The independent append-only authority is unavailable or invalid."""


class Journal(Protocol):
    def read(self) -> tuple[int, tuple[bytes, ...]]:
        """Return the latest server revision and the complete immutable history."""

    def append(self, expected_revision: int, entry: bytes) -> bool:
        """Atomically append only when revision is exact; never overwrite."""


_FIRST = '0' * 64


def _entry(sequence: int, previous: str, record: checkpoint.Record, recovery=None) -> bytes:
    return json.dumps({'version': 2, 'sequence': sequence, 'previous': previous,
                       'record': blob._encode(record).decode('ascii'), 'recovery': recovery},
                      sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def enrollment_entry(record: checkpoint.Record) -> bytes:
    """Create genesis bytes for separately reviewed, one-time enrollment.

    This does not create or reset an authority. Never use it to replace a lost
    or rolled-back history; independent recovery must establish continuity.
    """
    checkpoint._validate(record)
    if record.generation != 0 or record.phase != 'settled':
        raise HistoryError('invalid enrollment record')
    return _entry(0, _FIRST, record)


def _decode(entry: bytes, sequence: int, previous: str):
    if type(entry) is not bytes or len(entry) > 2048:
        raise HistoryError('invalid history entry')
    try:
        def pairs(values):
            result = {}
            for key, value in values:
                if key in result:
                    raise ValueError('duplicate field')
                result[key] = value
            return result
        decoded = json.loads(entry.decode('ascii'), object_pairs_hook=pairs)
        if (type(decoded) is not dict or set(decoded) != {'version', 'sequence', 'previous', 'record', 'recovery'}
                or type(decoded['version']) is not int or decoded['version'] != 2
                or type(decoded['sequence']) is not int or decoded['sequence'] != sequence
                or decoded['previous'] != previous or type(decoded['record']) is not str):
            raise ValueError('invalid entry fields')
        record = blob._decode(decoded['record'].encode('ascii'))
        if record.generation != sequence or entry != _entry(sequence, previous, record, decoded['recovery']):
            raise ValueError('noncanonical history entry')
        return record, decoded['recovery']
    except (ValueError, TypeError, UnicodeError, checkpoint.CheckpointError) as exc:
        raise HistoryError('invalid history entry') from exc


class HistoryAuthority:
    """Checkpoint CAS backed by an independently trusted atomic journal.

    Historical targets, claimed outcomes and evidence digests remain inspectable
    after settlement. A separately authorized recovery path and qualified
    independent verifier are necessary for production recovery.
    The host and every relevant writer must be integrated under one separate
    exclusion boundary, and the GitHub callback cannot consume a fencing token.
    """

    def __init__(self, journal: Journal, domain: str, *, repository_id: int, max_entries: int = 10000):
        if type(domain) is not str or not re.fullmatch(r'[0-9a-f]{64}', domain):
            raise HistoryError('invalid pinned domain')
        if type(repository_id) is not int or not 0 < repository_id < 2**63:
            raise HistoryError('invalid pinned repository')
        if type(max_entries) is not int or not 3 <= max_entries <= 100000:
            raise HistoryError('invalid history capacity')
        self._journal = journal
        self._domain = domain
        self._repository_id = repository_id
        self._max_entries = max_entries

    def _repository(self, record):
        checkpoint._validate(record)
        if record.domain != self._domain:
            raise HistoryError('history domain mismatch')
        if record.phase == 'intent' and record.target.repository_id != self._repository_id:
            raise HistoryError('history repository mismatch')

    def _history(self):
        revision, entries = self._journal.read()
        if (type(revision) is not int or type(entries) is not tuple
                or not 1 <= len(entries) <= self._max_entries or revision != len(entries)):
            raise HistoryError('missing or invalid complete history')
        records = []
        recoveries = []
        previous = _FIRST
        for sequence, entry in enumerate(entries):
            record, recovery = _decode(entry, sequence, previous)
            self._repository(record)
            if sequence == 0:
                if record.phase != 'settled' or recovery is not None:
                    raise HistoryError('history lacks settled genesis')
            else:
                blob._transition(records[-1], record, self._domain)
                if record.phase == 'intent':
                    if recovery is not None:
                        raise HistoryError('intent contains recovery evidence')
                else:
                    self._validate_recovery(records[-1], recovery)
            records.append(record)
            recoveries.append(recovery)
            previous = hashlib.sha256(entry).hexdigest()
        return revision, tuple(records), tuple(recoveries), previous

    def _validate_recovery(self, intent, recovery):
        if (type(recovery) is not dict
                or set(recovery) != {'outcome', 'evidence_digest', 'intent_operation',
                                     'repository_id', 'intent_digest'}
                or recovery['outcome'] not in ('applied', 'not_applied')
                or type(recovery['evidence_digest']) is not str
                or not re.fullmatch(r'[0-9a-f]{64}', recovery['evidence_digest'])
                or recovery['intent_operation'] != intent.operation
                or type(recovery['repository_id']) is not int
                or recovery['repository_id'] != self._repository_id
                or recovery['intent_digest'] != hashlib.sha256(blob._encode(intent)).hexdigest()):
            raise HistoryError('recovery evidence does not bind prior intent')

    def records(self) -> tuple[checkpoint.Record, ...]:
        """Return verified records for investigation, including prior targets."""
        return self._history()[1]

    def recoveries(self):
        """Return validated nonsecret recovery commitments aligned to records."""
        return self._history()[2]

    def read(self) -> checkpoint.Record:
        return self._history()[1][-1]

    def compare_and_swap(self, expected: checkpoint.Record, replacement: checkpoint.Record) -> bool:
        blob._transition(expected, replacement, self._domain)
        self._repository(expected)
        self._repository(replacement)
        # Generic checkpoint recovery is not an authorized history settlement.
        if replacement.phase != 'intent':
            raise HistoryError('evidence-bound recovery is required')
        revision, records, _, previous = self._history()
        if records[-1] != expected:
            return False
        # Reserve room for a settlement before accepting a new intent. An
        # existing intent may consume the last slot only for its settlement.
        needed = 2 if replacement.phase == 'intent' else 1
        if revision + needed > self._max_entries:
            raise HistoryError('history capacity exhausted')
        entry = _entry(revision, previous, replacement)
        # One conditional append. An exception or non-Boolean is indeterminate;
        # no action or implicit retry follows from this method.
        result = self._journal.append(revision, entry)
        if type(result) is not bool:
            raise HistoryError('ambiguous journal response')
        return result

    def _recover(self, expected, snapshot, outcome, evidence, verifier):
        """Called only while the same qualified checkpoint lock is held.

        Evidence must be nonsecret bytes. Only a domain-separated digest is
        persisted, and the trusted verifier must independently verify the actual
        outcome, quiescence, snapshot provenance and evidence. A no-op verifier
        is not a security boundary. A lost append reply is never retried here.
        """
        self._repository(expected)
        if (expected.phase != 'intent' or outcome not in ('applied', 'not_applied')
                or type(evidence) is not bytes or not 0 < len(evidence) <= 65536
                or not callable(snapshot) or not callable(getattr(verifier, 'verify', None))):
            raise HistoryError('invalid recovery request')
        revision, records, _, previous = self._history()
        if records[-1] != expected:
            raise HistoryError('recovery intent changed or absent')
        if revision + 1 > self._max_entries:
            raise HistoryError('history capacity exhausted')
        digest = checkpoint.snapshot_digest(snapshot())
        evidence_digest = hashlib.sha256(b'issue-868/recovery-evidence/v1\0' + evidence).hexdigest()
        if verifier.verify(expected, digest, outcome, evidence_digest, evidence) is not None:
            raise HistoryError('invalid recovery verifier result')
        recovery = {'outcome': outcome, 'evidence_digest': evidence_digest,
                    'intent_operation': expected.operation, 'repository_id': self._repository_id,
                    'intent_digest': hashlib.sha256(blob._encode(expected)).hexdigest()}
        settled = checkpoint.Record(self._domain, expected.generation + 1, 'settled', digest)
        entry = _entry(revision, previous, settled, recovery)
        result = self._journal.append(revision, entry)
        if type(result) is not bool:
            raise HistoryError('ambiguous journal response')
        if result is not True:
            raise HistoryError('recovery journal changed')
