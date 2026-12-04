"""Private independently witnessed journal protocol; no provider implementation.

The caller supplies independently protected and qualified linearizable witness
storage. Enrollment, recovery, provider fencing and deployment are outside
this module. Every uncertain transition fails the current operation closed.
"""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
from typing import Protocol


class WitnessError(RuntimeError):
    pass


@dataclass(frozen=True)
class Pins:
    scope: str
    incarnation: str
    journal_identity: str
    witness_identity: str

    def __post_init__(self):
        if any(type(x) is not str or not x or len(x) > 1024 for x in
               (self.scope, self.incarnation, self.journal_identity, self.witness_identity)):
            raise WitnessError('Invalid witness pins')
        if self.journal_identity == self.witness_identity:
            raise WitnessError('Witness must be independent')


@dataclass(frozen=True)
class WitnessState:
    pins: Pins
    phase: str
    revision: int
    history_digest: str
    next_revision: int | None = None
    next_entry_digest: str | None = None


class Witness(Protocol):
    def read(self, pins: Pins) -> WitnessState: ...
    def compare_and_swap(self, pins: Pins, expected: WitnessState, replacement: WitnessState) -> bool: ...


def history_digest(entries):
    """Hash the entire ordered byte history with unambiguous length framing."""
    if type(entries) is not tuple or not entries:
        raise WitnessError('Invalid history')
    h = hashlib.sha256(b'issue-868/witness-history/v1\0')
    for entry in entries:
        if type(entry) is not bytes or not 0 < len(entry) <= 2048:
            raise WitnessError('Invalid history entry')
        h.update(len(entry).to_bytes(8, 'big'))
        h.update(entry)
    return h.hexdigest()


class WitnessedJournal:
    """Wrap Journal.read/append with a separately pinned witness reservation."""

    def __init__(self, journal, witness: Witness, pins: Pins):
        if (type(pins) is not Pins or not callable(getattr(journal, 'read', None))
                or not callable(getattr(journal, 'append', None))
                or not callable(getattr(witness, 'read', None))
                or not callable(getattr(witness, 'compare_and_swap', None))):
            raise WitnessError('Invalid witnessed journal')
        self._journal, self._witness, self._pins = journal, witness, pins

    def _sealed(self):
        state = self._witness.read(self._pins)
        if (type(state) is not WitnessState or state.pins != self._pins or state.phase != 'sealed'
                or type(state.revision) is not int or state.revision < 1
                or type(state.history_digest) is not str or len(state.history_digest) != 64
                or state.next_revision is not None or state.next_entry_digest is not None):
            raise WitnessError('Witness unavailable or not sealed')
        return state

    def _read_history(self):
        result = self._journal.read()
        if type(result) is not tuple or len(result) != 2:
            raise WitnessError('Invalid journal result')
        revision, entries = result
        if type(revision) is not int or type(entries) is not tuple or revision != len(entries):
            raise WitnessError('Invalid journal result')
        return revision, entries, history_digest(entries)

    def _snapshot(self):
        state = self._sealed()
        revision, entries, digest = self._read_history()
        if revision != state.revision or digest != state.history_digest or self._sealed() != state:
            raise WitnessError('Witness and journal differ')
        return state, entries

    def read(self):
        try:
            state, entries = self._snapshot()
            return state.revision, entries
        except Exception as exc:
            raise WitnessError('Witnessed read unavailable') from exc

    def append(self, expected_revision, entry):
        try:
            if type(expected_revision) is not int or type(entry) is not bytes or not 0 < len(entry) <= 2048:
                raise WitnessError('Invalid append')
            state, entries = self._snapshot()
            if state.revision != expected_revision:
                raise WitnessError('Stale append')
            pending = WitnessState(self._pins, 'pending', state.revision, state.history_digest,
                                   state.revision + 1, hashlib.sha256(entry).hexdigest())
            if self._witness.compare_and_swap(self._pins, state, pending) is not True:
                raise WitnessError('Witness reservation unavailable')
            if self._journal.append(expected_revision, entry) is not True:
                raise WitnessError('Journal append unavailable')
            revision, committed, digest = self._read_history()
            if revision != expected_revision + 1 or committed != entries + (entry,):
                raise WitnessError('Committed history differs')
            sealed = WitnessState(self._pins, 'sealed', revision, digest)
            if self._witness.compare_and_swap(self._pins, pending, sealed) is not True:
                raise WitnessError('Witness seal unavailable')
            return True
        except Exception as exc:
            raise WitnessError('Witnessed append requires investigation') from exc
