"""Retain verified producer facts; this module does not provide an authority.

The caller must protect the capture code, signer, policy and history separately
from the producer and publisher. A signature alone does not prove that capture
ran honestly or establish immutable storage, freshness, ordering or admission.
Workflow-run candidate capture requires a separately supplied live association
control; this module does not establish its correctness or custody.
"""
import base64
from dataclasses import dataclass
import hashlib
import json
import re

import job_witness
import producer_provenance as producer
import receipt


class HistoryDenied(ValueError):
    """The producer record or an independent control is unavailable."""


@dataclass(frozen=True)
class Pins:
    """Host-provided receipt digest and independent producer policy."""
    receipt_digest: str
    policy: producer.Policy


@dataclass(frozen=True)
class HistoryRecord:
    envelope: bytes
    producer_witness: bytes


_MAX = 131072
_DIGEST = re.compile(r'sha256:[0-9a-f]{64}\Z')


def _require(value):
    if not value:
        raise HistoryDenied('Historical producer evidence denied')


def _canonical(value):
    data = json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('ascii')
    _require(0 < len(data) <= _MAX)
    return data


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _parse(data):
    _require(type(data) is bytes and 0 < len(data) <= _MAX)
    value = json.loads(data.decode('ascii'), object_pairs_hook=_unique,
                       parse_constant=lambda _: _require(False))
    _require(type(value) is dict and _canonical(value) == data)
    return value


def _digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def _validate(raw_receipt, witness_bytes, pins, openssl):
    _require(type(pins) is Pins and type(pins.receipt_digest) is str
             and _DIGEST.fullmatch(pins.receipt_digest)
             and type(raw_receipt) is bytes and 0 < len(raw_receipt) <= _MAX
             and _digest(raw_receipt) == pins.receipt_digest)
    record = receipt.parse_receipt(raw_receipt)
    producer._pins(pins.policy, record)
    witness = _parse(witness_bytes)
    producer._verify_witness(pins.policy, witness, openssl=openssl)
    return {'schema': 'repo-init.producer-history.v1',
            'receipt_digest': pins.receipt_digest,
            'producer_evidence_digest': producer.evidence_digest(pins.policy),
            'producer_witness_digest': _digest(witness_bytes),
            'producer_witness_key_sha256': pins.policy.witness_key_sha256,
            'artifact_verifier_sha256': pins.policy.verifier_sha256,
            'github_cli_sha256': pins.policy.gh_sha256}


def capture(raw_receipt, pins, producer_witness, signer, *, reader, credential,
            verify_execution_graph, verify_candidate_association=None, openssl='/usr/bin/openssl'):
    """Sign only after fresh completed-attempt, graph and artifact verification.

    ``pins`` and the history signer must come from a trusted capture host, never
    from a requester. The independently signed producer witness is bounded,
    canonical JSON bytes. The existing
    producer verifier brackets exact artifact verification with completed-attempt
    and graph checks. Signing is neither durable acknowledgement nor admission;
    the caller must durably acknowledge H before S and independently verify
    capture custody, honest execution and writer exclusion.
    """
    try:
        _require(callable(signer))
        witness_bytes = producer_witness
        witness = _parse(witness_bytes)
        payload = _validate(raw_receipt, witness_bytes, pins, openssl)
        # Verify the captured witness, not the caller's mutable dictionary.
        _require(producer.verify_provenance(raw_receipt, pins.policy, witness,
                                            reader=reader, credential=credential,
                                            verify_execution_graph=verify_execution_graph,
                                            verify_candidate_association=verify_candidate_association,
                                            openssl=openssl) is True)
        signature = signer(_canonical(payload))
        _require(type(signature) is bytes and len(signature) == 64)
        envelope = _canonical({'payload': payload, 'signature': base64.b64encode(signature).decode('ascii')})
        return HistoryRecord(envelope, witness_bytes)
    except Exception:
        pass
    raise HistoryDenied('Producer history capture denied') from None


class HistoryVerifier:
    """Verify retained evidence with host-pinned policies and history authority.

    ``load_record(receipt_digest)`` returns one HistoryRecord. Independently
    protected ``verify_history(pins, raw_receipt, record)`` must authenticate
    the capture host and signer, honest graph and artifact verification, exact
    attempt, immutable retention, freshness/anti-rollback, and H-before-S order.
    A callback returning True is an interface, not proof of any of those facts.
    Stored signatures do not replace the publisher's authorization fence.
    """
    def __init__(self, pins, public_key, *, key_sha256, load_record, verify_history,
                 openssl='/usr/bin/openssl'):
        try:
            _require(type(pins) is tuple and 1 <= len(pins) <= 2
                     and callable(load_record) and callable(verify_history))
            for item in pins:
                _require(type(item) is Pins and type(item.receipt_digest) is str
                         and _DIGEST.fullmatch(item.receipt_digest))
                producer._validate_policy(item.policy)
            _require(len({item.receipt_digest for item in pins}) == len(pins))
            self.pins = {item.receipt_digest: item for item in pins}
            self.der = job_witness._pinned_public_der(openssl, public_key, key_sha256)
            self.openssl, self.load_record, self.verify_history = openssl, load_record, verify_history
            return
        except Exception:
            pass
        raise HistoryDenied('Producer history configuration denied') from None

    def __call__(self, raw_receipt):
        try:
            _require(type(raw_receipt) is bytes and 0 < len(raw_receipt) <= _MAX)
            digest = _digest(raw_receipt)
            _require(digest in self.pins)
            pins = self.pins[digest]
            record = self.load_record(digest)
            _require(type(record) is HistoryRecord)
            payload = _validate(raw_receipt, record.producer_witness, pins, self.openssl)
            envelope = _parse(record.envelope)
            _require(set(envelope) == {'payload', 'signature'}
                     and _canonical(envelope['payload']) == _canonical(payload)
                     and type(envelope['signature']) is str and len(envelope['signature']) == 88)
            signature = base64.b64decode(envelope['signature'], validate=True)
            _require(len(signature) == 64 and base64.b64encode(signature).decode('ascii') == envelope['signature'])
            job_witness._verify_signature(self.openssl, self.der, _canonical(payload), signature)
            _require(self.verify_history(pins, raw_receipt, record) is True)
            return True
        except Exception:
            pass
        raise HistoryDenied('Producer history verification denied') from None
