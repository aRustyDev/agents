"""Experimental single-journal unsent claim; not a qualified recovery fence.

This model places a prepared intent and competing start/unsent claims in the
same conditional-append history. The injected journal must independently
authenticate requests, return its complete current history, atomically append
against the exact non-repeating revision, retain entries, and prevent rollback,
reset, recreation and all unauthorized writes. The authority service must
enforce the transitions itself; exposing raw append lets callers bypass them.

Every possible sender must reserve and claim a start in this same journal
before constructing or issuing exactly one request from that pinned target.
An unsent claim only establishes non-start under those independently verified
conditions. It does not exclude direct GitHub writers, bind a GitHub callback
to an attempt, establish local snapshot provenance, or settle a started or
delayed request. There is deliberately no transition back to settled or method
that sends a request. This one-operation v3 format is incompatible with the
existing v2 history and is not integrated into the host, service or AWS.
"""
from dataclasses import dataclass
import hashlib
import json
import re
import secrets

import experimental_blob_authority as blob
import experimental_checkpoint as checkpoint


class UnsentJournalError(checkpoint.CheckpointError):
    """The intent or journal state cannot be safely verified."""


@dataclass(frozen=True)
class UnsentProof:
    """Authenticated journal claim under the authority's trust assumptions."""
    intent: checkpoint.Record
    journal_revision: int
    entry_digest: str


_FIRST = '0' * 64


def _entry(sequence, previous, repository_id, phase, record):
    return json.dumps({'version': 3, 'sequence': sequence, 'previous': previous,
                       'repository_id': repository_id, 'phase': phase,
                       'record': blob._encode(record).decode('ascii')},
                      sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def enrollment_entry(record, repository_id):
    """Describe genesis for separately reviewed enrollment; never bootstrap."""
    if type(record) is not checkpoint.Record:
        raise UnsentJournalError('Invalid enrollment')
    checkpoint._validate(record)
    if (record.phase != 'settled' or record.generation != 0
            or type(repository_id) is not int or not 0 < repository_id < 2**63):
        raise UnsentJournalError('Invalid enrollment')
    return _entry(0, _FIRST, repository_id, 'settled', record)


def _decode(raw, sequence, previous, domain, repository_id):
    if type(raw) is not bytes or not 0 < len(raw) <= 2048:
        raise UnsentJournalError('Invalid journal entry')
    try:
        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError('duplicate field')
                result[key] = value
            return result
        value = json.loads(raw.decode('ascii'), object_pairs_hook=unique)
        if (type(value) is not dict
                or set(value) != {'version', 'sequence', 'previous', 'repository_id', 'phase', 'record'}
                or type(value['version']) is not int or value['version'] != 3
                or type(value['sequence']) is not int or value['sequence'] != sequence
                or value['previous'] != previous or type(value['repository_id']) is not int
                or value['repository_id'] != repository_id or type(value['record']) is not str):
            raise ValueError('invalid fields')
        record = blob._decode(value['record'].encode('ascii'))
        if (record.domain != domain or value['phase'] not in ('settled', 'prepared', 'send_started', 'unsent')
                or raw != _entry(sequence, previous, repository_id, value['phase'], record)):
            raise ValueError('invalid record')
        if record.phase == 'intent' and record.target.repository_id != repository_id:
            raise ValueError('wrong repository')
        return value['phase'], record
    except (ValueError, TypeError, UnicodeError, checkpoint.CheckpointError) as exc:
        raise UnsentJournalError('Invalid journal entry') from exc


class UnsentJournal:
    """Narrow one-intent state machine; all resulting states remain blocked."""

    def __init__(self, journal, domain, *, repository_id):
        if (type(domain) is not str or not re.fullmatch(r'[0-9a-f]{64}', domain)
                or type(repository_id) is not int or not 0 < repository_id < 2**63):
            raise UnsentJournalError('Invalid pinned identity')
        self._journal, self._domain, self._repository_id = journal, domain, repository_id

    def _head(self):
        try:
            revision, entries = self._journal.read()
            if (type(revision) is not int or type(entries) is not tuple
                    or not 1 <= revision <= 3 or revision != len(entries)):
                raise UnsentJournalError('Incomplete history')
            previous, phases, records = _FIRST, [], []
            for sequence, raw in enumerate(entries):
                phase, record = _decode(raw, sequence, previous, self._domain, self._repository_id)
                if sequence == 0:
                    if phase != 'settled' or record.phase != 'settled' or record.generation != 0:
                        raise UnsentJournalError('Invalid genesis')
                elif sequence == 1:
                    if (phase != 'prepared' or record.phase != 'intent' or record.generation != sequence
                            or record.digest != records[0].digest
                            or record.target.kind not in ('callback', 'repository_variable')):
                        raise UnsentJournalError('Invalid prepared intent')
                elif phase not in ('send_started', 'unsent') or record != records[-1]:
                    raise UnsentJournalError('Invalid terminal claim')
                phases.append(phase)
                records.append(record)
                previous = hashlib.sha256(raw).hexdigest()
            return revision, phases[-1], records[-1], previous
        except UnsentJournalError:
            raise
        except Exception:
            raise UnsentJournalError('Journal unavailable') from None

    def _append(self, revision, previous, phase, record):
        try:
            result = self._journal.append(revision, _entry(revision, previous, self._repository_id, phase, record))
        except Exception:
            raise UnsentJournalError('Append outcome uncertain') from None
        if result is not True:
            raise UnsentJournalError('Append conflict or uncertainty')

    def prepare(self, expected, target):
        """Record intent, without authorizing an action or comparing local state."""
        if type(expected) is not checkpoint.Record:
            raise UnsentJournalError('Invalid expected state')
        checkpoint._validate(expected)
        checkpoint._validate_target(target)
        if (expected.phase != 'settled' or expected.domain != self._domain
                or target.repository_id != self._repository_id
                or target.kind not in ('callback', 'repository_variable')):
            raise UnsentJournalError('Invalid intent target')
        revision, phase, current, previous = self._head()
        if phase != 'settled' or blob._encode(current) != blob._encode(expected):
            raise UnsentJournalError('Expected settled state unavailable')
        intent = checkpoint.Record(self._domain, revision, 'intent', expected.digest, secrets.token_hex(16), target)
        self._append(revision, previous, 'prepared', intent)
        return intent

    def _claim(self, intent, phase):
        if type(intent) is not checkpoint.Record:
            raise UnsentJournalError('Invalid intent')
        checkpoint._validate(intent)
        revision, current_phase, current, previous = self._head()
        if current_phase != 'prepared' or blob._encode(current) != blob._encode(intent):
            raise UnsentJournalError('Prepared intent unavailable')
        # Append only the independently decoded authoritative record, not the
        # caller's object, even after equality has been checked.
        self._append(revision, previous, phase, current)

    def claim_started(self, intent):
        """Record a start only; this module never executes an effect."""
        self._claim(intent, 'send_started')

    def claim_unsent(self, intent):
        """Race start and leave a permanent unsent claim; do not settle."""
        self._claim(intent, 'unsent')

    def verify_unsent(self, intent):
        """Return a bound journal observation; independent prerequisites remain."""
        if type(intent) is not checkpoint.Record:
            raise UnsentJournalError('Invalid intent')
        checkpoint._validate(intent)
        revision, phase, current, entry_digest = self._head()
        if phase != 'unsent' or blob._encode(current) != blob._encode(intent):
            raise UnsentJournalError('No unsent claim for this intent')
        return UnsentProof(current, revision, entry_digest)
