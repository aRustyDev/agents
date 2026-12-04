"""Purpose-separated PR observer witness; not a deployed event authority.

The host, graph/event verifier, nonce store, signer and public-key pin require
independent protection. OIDC authenticates a job and its chosen audience, not
the truth of submitted event data. This module does not capture GitHub events,
establish the downstream controller link, or supply durable storage. The
witness key is separate from the release App key.
"""
import base64
from dataclasses import asdict
import hashlib
import re
import secrets
import time

import job_witness
import pr_job_identity as pr


TYPE = 'repo-init.pr-observer-witness.v1'
PROJECTION_TYPE = 'repo-init.pr-observer-projection.v1'


class PRWitnessDenied(Exception):
    """Observer issuance or its independent controls are unavailable."""


def _require(value):
    if not value:
        raise PRWitnessDenied('PR observer witness denied') from None


def projection_digest(expected):
    """Digest the host-pinned projection; never accept it from a requester.

    The independent event/graph authority must prove these pins represent the
    actual triggering event and trusted executed graph. Hashing is not proof.
    """
    pr._validate_expected(expected)
    fields = asdict(expected)
    del fields['binding_digest']
    raw = job_witness._canonical({'type': PROJECTION_TYPE, 'version': 1, 'identity': fields})
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def _pinned(expected):
    pr._validate_expected(expected)
    snapshot = pr.ExpectedPRJob(**asdict(expected))
    _require(snapshot.binding_digest == projection_digest(snapshot))
    return snapshot


def verify_witness(envelope, expected, public_key, *, key_sha256, openssl='/usr/bin/openssl'):
    """Verify an exact independently pinned identity and witness signature.

    This is not verification of actual event truth, a completed job, current
    eligibility, replay state, protected custody or the controller link.
    """
    try:
        pinned = _pinned(expected)
        _require(type(envelope) is dict and set(envelope) == {'payload', 'signature'}
                 and type(envelope['payload']) is dict)
        payload = envelope['payload']
        _require(set(payload) == {'type', 'version', 'projection_digest', 'identity', 'nonce', 'issued_at'}
                 and payload['type'] == TYPE and type(payload['version']) is int and payload['version'] == 1
                 and payload['projection_digest'] == pinned.binding_digest
                 and job_witness._canonical(payload['identity']) == job_witness._canonical(asdict(pinned))
                 and type(payload['issued_at']) is int and payload['issued_at'] >= 0)
        pr.audience(pinned.binding_digest, payload['nonce'])
        encoded = envelope['signature']
        _require(type(encoded) is str and len(encoded) == 88)
        signature = base64.b64decode(encoded, validate=True)
        _require(len(signature) == 64 and base64.b64encode(signature).decode('ascii') == encoded)
        der = job_witness._pinned_public_der(openssl, public_key, key_sha256)
        job_witness._verify_signature(openssl, der, job_witness._canonical(payload), signature)
        return True
    except Exception:
        pass
    raise PRWitnessDenied('PR observer witness verification unavailable') from None


class PRObserverWitness:
    """Issue at most one signed observer projection per protected binding.

    ``nonce_store`` must atomically and durably implement reserve(nonce,
    binding, expires), consume(nonce, binding, now), and check_consumed(nonce,
    binding, now). It must reserve at most one challenge per binding forever,
    retain expiry/consumption tombstones, and quarantine uncertain outcomes.
    No store or recovery mechanism is supplied here. The independently
    protected graph/event authority must authenticate the actual event-time
    projection and every executed step, exclude competing token issuers and
    release-key access, and check eligibility. The host must independently
    protect ingress, policy, signer, store and execution graph, with rate limits
    and token redaction. The returned signature is withheld until post-sign
    checks complete. Later verification must require the exact successful
    completed attempt, full-attempt graph, durable H history and a separately
    authenticated controller link; sampled reads cannot provide an ABA fence.
    """
    def __init__(self, expected, nonce_store, validator_factory, lookup, read_workflow,
                 verify_event_graph, signer, public_key, *, key_sha256, clock=lambda: int(time.time()),
                 nonce_factory=secrets.token_hex, ttl=120, openssl='/usr/bin/openssl'):
        try:
            pinned = _pinned(expected)
            _require(all(callable(getattr(nonce_store, name, None)) for name in
                         ('reserve', 'consume', 'check_consumed'))
                     and all(callable(value) for value in (validator_factory, lookup, read_workflow,
                                                            verify_event_graph, signer, clock, nonce_factory))
                     and type(ttl) is int and 1 <= ttl <= 300 and type(openssl) is str and openssl)
            self._expected = pinned
            self._identity = job_witness._canonical(asdict(pinned))
            self._binding = job_witness._canonical({'type': 'repo-init.pr-observer-binding.v1',
                                                    'version': 1, 'identity': asdict(pinned)})
            self._store, self._validator, self._lookup = nonce_store, validator_factory, lookup
            self._workflow, self._graph, self._signer = read_workflow, verify_event_graph, signer
            self._clock, self._nonce_factory, self._ttl, self._openssl = clock, nonce_factory, ttl, openssl
            self._der = job_witness._pinned_public_der(openssl, public_key, key_sha256)
            return
        except Exception:
            pass
        raise PRWitnessDenied('PR observer witness configuration unavailable') from None

    def _now(self):
        value = self._clock()
        _require(type(value) is int and value >= 0)
        return value

    def _unchanged(self):
        _require(job_witness._canonical(asdict(self._expected)) == self._identity
                 and projection_digest(self._expected) == self._expected.binding_digest
                 and self._binding == job_witness._canonical({'type': 'repo-init.pr-observer-binding.v1',
                                                               'version': 1, 'identity': asdict(self._expected)}))

    def challenge(self):
        try:
            self._unchanged()
            nonce = self._nonce_factory(32)
            aud = pr.audience(self._expected.binding_digest, nonce)
            expires = self._now() + self._ttl
            self._unchanged()
            _require(self._store.reserve(nonce, self._binding, expires) is True)
            self._unchanged()
            return {'nonce': nonce, 'audience': aud, 'expires_at': expires}
        except Exception:
            pass
        raise PRWitnessDenied('PR observer challenge unavailable') from None

    def _verify_job(self, token, nonce):
        self._unchanged()
        _require(pr.verify(token, self._expected, nonce, validator_factory=self._validator,
                           lookup=self._lookup, read_workflow=self._workflow,
                           verify_event_graph=self._graph, clock=self._clock) is True)
        self._unchanged()

    def sign(self, nonce, token):
        try:
            _require(type(token) is str and 0 < len(token) <= 32768)
            pr.audience(self._expected.binding_digest, nonce)
            started = self._now()
            self._verify_job(token, nonce)
            settled = self._now()
            _require(settled >= started and self._store.consume(nonce, self._binding, settled) is True)
            self._verify_job(token, nonce)
            before_sign = self._now()
            _require(before_sign >= settled and self._store.check_consumed(nonce, self._binding, before_sign) is True)
            payload = {'type': TYPE, 'version': 1, 'projection_digest': self._expected.binding_digest,
                       'identity': asdict(self._expected), 'nonce': nonce, 'issued_at': before_sign}
            data = job_witness._canonical(payload)
            signature = self._signer(data)
            _require(type(signature) is bytes and len(signature) == 64)
            job_witness._verify_signature(self._openssl, self._der, data, signature)
            self._verify_job(token, nonce)
            finished = self._now()
            _require(finished >= before_sign and self._store.check_consumed(nonce, self._binding, finished) is True)
            self._unchanged()
            return {'payload': payload, 'signature': base64.b64encode(signature).decode('ascii')}
        except Exception:
            pass
        raise PRWitnessDenied('PR observer witness issuance unavailable') from None
