"""Experimental CAS model for proving a request was not started.

This module is not wired into the host, journal service, or GitHub. It is not
an admission or authorization fence. The injected authority must independently
authenticate and atomically compare the *entire* GateRecord, durably preserve
monotonic revisions, and prevent deletion, rollback and unauthorized writes.
Every sender of the affected operation must use the same authority and must
send only after its prepared-to-started CAS returns success. These requirements
are not verified here; a fake authority cannot qualify them.

The prepared, started and recovered-unsent states must be transitions of the
same independently protected journal transaction stream as the original intent
and recovery, bound to the complete intent throughout. A separate gate store,
separate copies of that store, or a non-atomic dual write can disagree with
the journal or other senders and permit a stale send after apparent recovery.
This prototype does not integrate the transitions into the existing journal.
The authority service must enforce the legal transitions itself: prepared may
transition to exactly one of send_started or recovered_unsent. It must never
reset, recreate, or return a completed gate to prepared, including at a later
revision. A monotonic revision or a generic CAS interface alone does not
enforce that policy.

A recovered-unsent record proves only that compliant workers did not start the
recorded request under those assumptions. It does not prove that local state is
recoverable, exclude direct GitHub writers, bind GitHub's callback to an
attempt, or settle a previously started request. A lost CAS response must never
cause a send; if the CAS actually committed, the started state stays blocked.
Any future sender must derive exactly one request from the pinned target, using
an independently qualified one-shot transport and trusted caller. It cannot be
a detached, previously started, repeated or independently retrying request.
This model executes no send action and does not enforce those requirements.
"""
from dataclasses import dataclass, replace
from typing import Protocol

import experimental_checkpoint as checkpoint


class SendGateError(RuntimeError):
    """The send gate cannot safely start or recover this operation."""


@dataclass(frozen=True)
class GateRecord:
    """One authority generation bound to a complete immutable intent."""
    intent: checkpoint.Record
    revision: int
    phase: str


class GateAuthority(Protocol):
    def read(self) -> GateRecord:
        """Return the latest authenticated record, never an older snapshot."""

    def compare_and_swap(self, expected: GateRecord, replacement: GateRecord) -> bool:
        """Atomically replace exactly expected and preserve its history."""


def _validate(record):
    if type(record) is not GateRecord:
        raise SendGateError('Invalid gate record')
    try:
        checkpoint._validate(record.intent)
    except Exception:
        raise SendGateError('Invalid gate intent') from None
    if (record.intent.phase != 'intent' or type(record.revision) is not int
            or not 0 <= record.revision < 2**63 - 1
            or record.phase not in ('prepared', 'send_started', 'recovered_unsent')):
        raise SendGateError('Invalid gate state')
    return record


class PreparedSendGate:
    """Model one started claim or a competing unsent recovery claim."""
    def __init__(self, authority: GateAuthority, intent: checkpoint.Record):
        try:
            checkpoint._validate(intent)
        except Exception:
            raise SendGateError('Invalid pinned intent') from None
        if intent.phase != 'intent':
            raise SendGateError('A pending intent is required')
        self._authority = authority
        self._intent = intent

    def _prepared(self):
        try:
            record = _validate(self._authority.read())
        except Exception:
            raise SendGateError('Gate authority unavailable or invalid') from None
        if record.intent != self._intent or record.phase != 'prepared':
            raise SendGateError('Pinned intent is unavailable or already claimed')
        return record

    def _claim(self, phase):
        current = self._prepared()
        candidate = replace(current, revision=current.revision + 1, phase=phase)
        _validate(candidate)
        # An unknown result never permits this caller to send or recover. If
        # committed, the authority still retains the non-expiring claim.
        try:
            result = self._authority.compare_and_swap(current, candidate)
        except Exception:
            raise SendGateError('Gate claim outcome is uncertain') from None
        if result is not True:
            raise SendGateError('Gate claim failed or is uncertain')
        return candidate

    def send(self, action=None):
        """Deny all live effects before touching the authority or action."""
        raise SendGateError('Sending is not enabled')

    def claim_started(self):
        """Model a start claim only; no request is constructed or sent."""
        return self._claim('send_started')

    def recover_unsent(self):
        """Claim proof of non-start only; this does not settle local state."""
        return self._claim('recovered_unsent')
