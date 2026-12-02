"""Verify a signed PR observer after its exact job and attempt succeed.

The host must independently protect the signing key, credential, graph and
event verifier, replay/history authority and their administration. This module
does not prove event-time payload truth, atomic eligibility, H-before-S order or
the downstream controller link. Live PR OIDC and REST behavior remain unqualified.
"""
from dataclasses import asdict
import copy
import hashlib
import json

import github_pr_observer_reader as reader_module
import job_witness
import pr_job_identity as identity
import pr_observer_witness as witness
import receipt


class CompletedObserverDenied(Exception):
    """The exact signed observer or a required independent control failed."""


def _require(value):
    if not value:
        raise CompletedObserverDenied('Completed PR observer denied') from None


def _capture_envelope(envelope, pinned):
    # Reject attacker-sized or shape-changing input before serializing it.
    _require(type(envelope) is dict and len(envelope) == 2
             and set(envelope) == {'payload', 'signature'}
             and type(envelope['signature']) is str and len(envelope['signature']) == 88
             and type(envelope['payload']) is dict and len(envelope['payload']) == 6
             and set(envelope['payload']) == {'type', 'version', 'projection_digest', 'identity', 'nonce', 'issued_at'})
    payload = envelope['payload']
    fields = asdict(pinned)
    _require(type(payload['identity']) is dict and len(payload['identity']) == len(fields)
             and set(payload['identity']) == set(fields)
             and all(type(payload['identity'][key]) is type(value) and payload['identity'][key] == value
                     for key, value in fields.items())
             and type(payload['type']) is str and payload['type'] == witness.TYPE
             and type(payload['version']) is int and payload['version'] == 1
             and type(payload['projection_digest']) is str
             and payload['projection_digest'] == pinned.binding_digest
             and type(payload['nonce']) is str and len(payload['nonce']) == 64
             and type(payload['issued_at']) is int and 0 <= payload['issued_at'] <= receipt.MAX_ID)
    raw = job_witness._canonical(envelope)
    _require(0 < len(raw) <= 131072)
    return raw


def verify_completed(envelope, expected, public_key, *, key_sha256, reader,
                     verify_event_graph, verify_history, openssl='/usr/bin/openssl'):
    """Verify an independently pinned signed witness and completed attempt.

    The reader must independently authenticate its repository-scoped read-only
    credential. ``verify_event_graph(expected, observation, digest)`` must prove
    the actual PR event H, complete trusted execution graph, full-attempt job
    execution and eligibility; it cannot derive event-time H from a mutable
    nested PR association. ``verify_history(expected, envelope_bytes,
    observation)`` must independently verify nonce consumption, replay and
    anti-rollback protection, honest issuance and durable H-before-S history.
    Both controls must return literal True. Neither a successful callback nor
    this sampled verification supplies those independently protected authorities,
    an atomic fence, or a controller link. All jobs must complete successfully;
    a skipped or mixed-attempt sibling is denied until separately qualified.
    """
    try:
        identity._validate_expected(expected)
        _require(type(reader) is reader_module.GitHubPRObserverReader
                 and reader.state == 'completed_success'
                 and callable(verify_event_graph) and callable(verify_history))
        original = job_witness._canonical(asdict(expected))
        pinned = identity.ExpectedPRJob(**asdict(expected))
        raw = _capture_envelope(envelope, pinned)
        captured = json.loads(raw.decode('ascii'))
        _require(type(captured) is dict)

        def unchanged():
            _require(job_witness._canonical(asdict(expected)) == original
                     and job_witness._canonical(asdict(pinned)) == original
                     and _capture_envelope(envelope, pinned) == raw)

        _require(witness.verify_witness(captured, pinned, public_key,
                                        key_sha256=key_sha256, openssl=openssl) is True)
        unchanged()
        for _ in range(2):
            observation = reader.lookup(pinned)
            unchanged()
            _require(type(observation) is tuple and len(observation) == 3)
            latest, exact, listing = observation
            identity._run(latest, pinned, state='completed_success')
            identity._run(exact, pinned, state='completed_success')
            identity._listing(listing, pinned, state='completed_success')
            workflow = reader.read_workflow(pinned.workflow_path, pinned.workflow_sha)
            unchanged()
            _require(type(workflow) is bytes and 0 < len(workflow) <= 1024 * 1024
                     and hashlib.sha256(workflow).hexdigest() == pinned.workflow_sha256)
            _require(verify_event_graph(pinned, copy.deepcopy(observation), pinned.binding_digest) is True)
            unchanged()
            _require(verify_history(pinned, raw, copy.deepcopy(observation)) is True)
            unchanged()
        # Re-read after the final potentially slow control to catch drift during
        # verification. This remains sampled, not an atomic authorization fence.
        final = reader.lookup(pinned)
        unchanged()
        _require(type(final) is tuple and len(final) == 3)
        identity._run(final[0], pinned, state='completed_success')
        identity._run(final[1], pinned, state='completed_success')
        identity._listing(final[2], pinned, state='completed_success')
        return True
    except Exception:
        pass
    raise CompletedObserverDenied('Completed PR observer unavailable') from None
