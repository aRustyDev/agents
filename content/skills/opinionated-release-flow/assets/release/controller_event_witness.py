"""Purpose-bound workflow_run event witness, not an event-capture authority.

A protected host must pin its inputs and independently authenticate the actual
controller event and executed graph. OIDC authenticates the job and audience,
not arbitrary bytes supplied by it. This module supplies no ingress, durable
nonce store, event truth, signer custody, anti-rollback or writer fence.
"""
import base64
import copy
from dataclasses import asdict
import hashlib
import json
import re
import secrets
import time

import job_witness
import pr_controller_link
import pr_job_identity
import pr_observer_completed
import producer_provenance as producer
import producer_witness

TYPE = 'repo-init.controller-event-witness.v1'
PROJECTION_TYPE = 'repo-init.controller-event-projection.v1'
PREFIX = 'urn:repo-init:controller-event:v1:'
MAX_EVENT = 1024 * 1024


class ControllerEventDenied(Exception):
    """The event assertion or its independently protected controls failed."""


def _require(value):
    if not value:
        raise ControllerEventDenied('Controller event denied') from None


def _unique(pairs):
    value = {}
    for key, item in pairs:
        _require(key not in value)
        value[key] = item
    return value


def _digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def audience(digest, nonce):
    _require(type(digest) is str and job_witness._digest(digest)
             and type(nonce) is str and re.fullmatch(r'[0-9a-f]{64}', nonce))
    return PREFIX + digest[7:] + ':' + nonce


def _event(raw, policy):
    """Validate bounded submitted event data; protected graph must prove origin."""
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_EVENT)
    event = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique,
                       parse_constant=lambda _: _require(False))
    c, j = policy.candidate, policy.expected_job
    _require(type(event) is dict and event.get('action') == 'completed'
             and type(event.get('repository')) is dict
             and type(event['repository'].get('id')) is int
             and event['repository']['id'] == c.repository_id
             and event['repository'].get('full_name') == j.repository
             and type(event.get('workflow_run')) is dict)
    run = event['workflow_run']
    _require(type(run.get('id')) is int and run['id'] == c.observer_run_id
             and type(run.get('run_attempt')) is int and run['run_attempt'] == c.observer_attempt
             and type(run.get('workflow_id')) is int and run['workflow_id'] == c.observer_workflow_id
             and run.get('event') == 'pull_request' and run.get('status') == 'completed'
             and run.get('conclusion') == 'success' and run.get('head_sha') == c.final_head_sha
             and run.get('head_branch') == c.head_ref[len('refs/heads/'):]
             and type(run.get('head_repository')) is dict
             and type(run['head_repository'].get('id')) is int
             and run['head_repository']['id'] == c.repository_id)
    prs = run.get('pull_requests')
    _require(type(prs) is list and len(prs) == 1 and type(prs[0]) is dict
             and type(prs[0].get('number')) is int and prs[0]['number'] == c.pull_request)
    for side, ref in (('base', c.base_ref), ('head', c.head_ref)):
        item = prs[0].get(side)
        _require(type(item) is dict and item.get('ref') == ref[len('refs/heads/'):]
                 and type(item.get('repo')) is dict and type(item['repo'].get('id')) is int
                 and item['repo']['id'] == c.repository_id)
    # The nested PR SHA is intentionally ignored: later API associations may
    # contain current rather than event-time PR state.
    return True


def _projection(policy, observer, witness_bytes, event_sha256, controller_workflow_sha256):
    pr_controller_link._same_candidate(policy, observer)
    _require(type(witness_bytes) is bytes and 0 < len(witness_bytes) <= 131072
             and _digest(witness_bytes) == policy.candidate.observer_witness_digest
             and type(event_sha256) is str and job_witness._digest(event_sha256)
             and type(controller_workflow_sha256) is str
             and re.fullmatch(r'[0-9a-f]{64}', controller_workflow_sha256))
    pr_controller_link._envelope(witness_bytes)
    return {'type': PROJECTION_TYPE, 'version': 1,
            'controller': asdict(policy.expected_job),
            'candidate': asdict(policy.candidate),
            'observer_identity': asdict(observer),
            'producer_evidence_digest': producer.evidence_digest(policy),
            'controller_workflow_sha256': controller_workflow_sha256,
            'workflow_run_event_digest': event_sha256}


def verify_witness(envelope, policy, observer, witness_bytes, event_sha256, public_key, *, controller_workflow_sha256,
                   key_sha256, openssl='/usr/bin/openssl'):
    """Check exact pins and signature only; event origin/custody remain external."""
    try:
        expected = _projection(policy, observer, witness_bytes, event_sha256, controller_workflow_sha256)
        _require(type(envelope) is dict and set(envelope) == {'payload', 'signature'}
                 and type(envelope['payload']) is dict)
        payload = envelope['payload']
        _require(set(payload) == {'type', 'version', 'projection', 'projection_digest', 'nonce', 'issued_at'}
                 and payload['type'] == TYPE and type(payload['version']) is int and payload['version'] == 1
                 and job_witness._canonical(payload['projection']) == job_witness._canonical(expected)
                 and payload['projection_digest'] == _digest(job_witness._canonical(expected))
                 and type(payload['issued_at']) is int and payload['issued_at'] >= 0)
        audience(payload['projection_digest'], payload['nonce'])
        encoded = envelope['signature']
        _require(type(encoded) is str and len(encoded) == 88)
        signature = base64.b64decode(encoded, validate=True)
        _require(len(signature) == 64 and base64.b64encode(signature).decode('ascii') == encoded)
        der = job_witness._pinned_public_der(openssl, public_key, key_sha256)
        job_witness._verify_signature(openssl, der, job_witness._canonical(payload), signature)
        return True
    except Exception:
        pass
    raise ControllerEventDenied('Controller event witness unavailable') from None


class ControllerEventWitness:
    """Issue one signed assertion for a host-pinned controller attempt.

    ``verify_capture`` must independently prove the supplied bytes are the
    controller's actual GitHub event, authenticate its full trusted execution
    graph and current PR/observer eligibility, and exclude competing OIDC
    issuers and release-key access. Passing this callback does not provision
    that authority. The separately protected nonce store must durably reserve
    at most one challenge for this controller job/attempt, consume it once,
    retain tombstones and quarantine uncertain writes. The completed-observer
    graph/history authorities and scoped reader must be independently qualified.
    The signing host must hold signatures locally until all postchecks finish,
    suppress token logging, isolate custody and enforce ingress/rate limits.
    """
    def __init__(self, policy, observer, witness_bytes, event_sha256, nonce_store,
                 validator_factory, job_lookup, verify_capture, signer, public_key, *, key_sha256, controller_workflow_sha256,
                 observer_public_key, observer_key_sha256, observer_reader,
                 verify_observer_graph, verify_observer_history,
                 clock=lambda: int(time.time()), nonce_factory=secrets.token_hex,
                 ttl=120, openssl='/usr/bin/openssl'):
        try:
            projection = _projection(policy, observer, witness_bytes, event_sha256, controller_workflow_sha256)
            _require(all(callable(getattr(nonce_store, name, None)) for name in
                         ('reserve', 'consume', 'check_consumed'))
                     and all(callable(x) for x in (validator_factory, job_lookup, verify_capture, signer,
                                                    verify_observer_graph, verify_observer_history, clock, nonce_factory))
                     and type(ttl) is int and 1 <= ttl <= 300 and type(openssl) is str and openssl)
            self._policy, self._observer = copy.deepcopy(policy), copy.deepcopy(observer)
            self._policy_bytes = job_witness._canonical(asdict(policy))
            self._observer_bytes = job_witness._canonical(asdict(observer))
            self._witness, self._event_sha = witness_bytes, event_sha256
            self._workflow_sha256 = controller_workflow_sha256
            self._projection = job_witness._canonical(projection)
            self._digest = _digest(self._projection)
            # One reservation per controller job attempt, even across different
            # proposed observer/event digests. The store must enforce this key.
            self._binding = job_witness._canonical({'type': 'repo-init.controller-event-binding.v1',
                'version': 1, 'controller': asdict(policy.expected_job)})
            self._store, self._validator, self._lookup = nonce_store, validator_factory, job_lookup
            self._capture, self._signer = verify_capture, signer
            self._observer_reader, self._observer_graph, self._observer_history = observer_reader, verify_observer_graph, verify_observer_history
            self._observer_key, self._observer_key_sha = observer_public_key, observer_key_sha256
            self._clock, self._nonce_factory, self._ttl, self._openssl = clock, nonce_factory, ttl, openssl
            self._der = job_witness._pinned_public_der(openssl, public_key, key_sha256)
            self._config = (event_sha256, controller_workflow_sha256, observer_public_key,
                            observer_key_sha256, ttl, openssl, self._der)
            self._controls = (nonce_store, validator_factory, job_lookup, verify_capture, signer,
                              observer_reader, verify_observer_graph, verify_observer_history, clock, nonce_factory)
            return
        except Exception:
            pass
        raise ControllerEventDenied('Controller event configuration unavailable') from None

    def _unchanged(self):
        _require(job_witness._canonical(asdict(self._policy)) == self._policy_bytes
                 and job_witness._canonical(asdict(self._observer)) == self._observer_bytes
                 and job_witness._canonical(_projection(self._policy, self._observer, self._witness,
                                                         self._event_sha, self._workflow_sha256)) == self._projection
                 and _digest(self._projection) == self._digest
                 and (self._event_sha, self._workflow_sha256, self._observer_key, self._observer_key_sha,
                      self._ttl, self._openssl, self._der) == self._config
                 and all(a is b for a, b in zip((self._store, self._validator, self._lookup, self._capture,
                      self._signer, self._observer_reader, self._observer_graph, self._observer_history,
                      self._clock, self._nonce_factory), self._controls))
                 and self._binding == job_witness._canonical({'type': 'repo-init.controller-event-binding.v1',
                       'version': 1, 'controller': asdict(self._policy.expected_job)}))

    def _now(self):
        value = self._clock()
        _require(type(value) is int and value >= 0)
        return value

    def challenge(self):
        try:
            self._unchanged()
            nonce = self._nonce_factory(32)
            aud = audience(self._digest, nonce)
            expires = self._now() + self._ttl
            self._unchanged()
            _require(self._store.reserve(nonce, self._binding, expires) is True)
            self._unchanged()
            return {'nonce': nonce, 'audience': aud, 'expires_at': expires}
        except Exception:
            pass
        raise ControllerEventDenied('Controller event challenge unavailable') from None

    def _observe(self, raw):
        self._unchanged()
        _require(type(raw) is bytes and _digest(raw) == self._event_sha and _event(raw, self._policy) is True)
        expected = self._policy.expected_job
        observation = self._lookup(expected)
        self._unchanged()
        metadata = job_witness.ExpectedJob(**asdict(expected), environment='metadata-only')
        job_witness._verify_attempt(observation, metadata)
        _require(pr_observer_completed.verify_completed(
            pr_controller_link._envelope(self._witness), self._observer, self._observer_key,
            key_sha256=self._observer_key_sha, reader=self._observer_reader,
            verify_event_graph=self._observer_graph, verify_history=self._observer_history,
            openssl=self._openssl) is True)
        self._unchanged()
        # Capture authority must independently verify actual event origin and
        # the pinned graph, not trust this caller-supplied event or digest.
        _require(self._capture(copy.deepcopy(self._policy), copy.deepcopy(self._observer), self._witness,
                               raw, copy.deepcopy(observation), self._workflow_sha256, self._digest) is True)
        self._unchanged()
        # Re-read after the potentially slow authority call. This is sampled
        # detection, not an atomic fence against a later or transient change.
        after = self._lookup(self._policy.expected_job)
        self._unchanged()
        job_witness._verify_attempt(after, metadata)
        _require(pr_observer_completed.verify_completed(
            pr_controller_link._envelope(self._witness), self._observer, self._observer_key,
            key_sha256=self._observer_key_sha, reader=self._observer_reader,
            verify_event_graph=self._observer_graph, verify_history=self._observer_history,
            openssl=self._openssl) is True)
        final = self._lookup(self._policy.expected_job)
        self._unchanged()
        job_witness._verify_attempt(final, metadata)

    def sign(self, nonce, token, raw_event):
        try:
            self._unchanged()
            _require(type(token) is str and 0 < len(token) <= 32768)
            aud = audience(self._digest, nonce)
            started = self._now()
            validator = self._validator(aud)
            _require(callable(validator))
            claims = validator(token, job_witness.ISSUER, aud)
            producer_witness._claims_match(claims, self._policy.expected_job, aud, started)
            self._observe(raw_event)
            settled = self._now()
            _require(settled >= started)
            producer_witness._claims_match(claims, self._policy.expected_job, aud, settled)
            _require(self._store.consume(nonce, self._binding, settled) is True)
            self._observe(raw_event)
            before_sign = self._now()
            _require(before_sign >= settled)
            producer_witness._claims_match(claims, self._policy.expected_job, aud, before_sign)
            _require(self._store.check_consumed(nonce, self._binding, before_sign) is True)
            payload = {'type': TYPE, 'version': 1, 'projection': json.loads(self._projection.decode('ascii')),
                       'projection_digest': self._digest, 'nonce': nonce, 'issued_at': before_sign}
            encoded = job_witness._canonical(payload)
            signature = self._signer(encoded)
            _require(type(signature) is bytes and len(signature) == 64)
            job_witness._verify_signature(self._openssl, self._der, encoded, signature)
            self._observe(raw_event)
            finished = self._now()
            _require(finished >= before_sign)
            producer_witness._claims_match(claims, self._policy.expected_job, aud, finished)
            _require(self._store.check_consumed(nonce, self._binding, finished) is True)
            self._unchanged()
            return {'payload': payload, 'signature': base64.b64encode(signature).decode('ascii')}
        except Exception:
            pass
        raise ControllerEventDenied('Controller event issuance unavailable') from None


class ControllerEventLinkVerifier:
    """Check a signed controller capture for ``PRControllerLink``.

    The host independently pins the exact envelope, policy, observer and key.
    ``verify_capture_history`` must authenticate honest event capture and
    executed graph for the exact controller attempt, the consumed nonce,
    protected durable record, freshness and anti-rollback. A signed assertion
    alone cannot prove actual GitHub event bytes or protect against replay. The
    caller must independently verify completed observer and link history and
    maintain the authorization fence.
    """
    def __init__(self, policy, observer, witness_bytes, event_sha256, envelope_bytes, public_key, *,
                 key_sha256, controller_workflow_sha256, verify_capture_history, openssl='/usr/bin/openssl'):
        try:
            projection = _projection(policy, observer, witness_bytes, event_sha256, controller_workflow_sha256)
            _require(type(envelope_bytes) is bytes and 0 < len(envelope_bytes) <= 131072
                     and callable(verify_capture_history))
            value = json.loads(envelope_bytes.decode('ascii'), object_pairs_hook=_unique,
                               parse_constant=lambda _: _require(False))
            _require(type(value) is dict and job_witness._canonical(value) == envelope_bytes)
            _require(verify_witness(value, policy, observer, witness_bytes, event_sha256,
                                    public_key, key_sha256=key_sha256, controller_workflow_sha256=controller_workflow_sha256,
                                    openssl=openssl) is True)
            self._policy, self._observer = copy.deepcopy(policy), copy.deepcopy(observer)
            self._policy_bytes, self._observer_bytes = job_witness._canonical(asdict(policy)), job_witness._canonical(asdict(observer))
            self._witness, self._event_sha, self._envelope = witness_bytes, event_sha256, envelope_bytes
            self._workflow_sha256 = controller_workflow_sha256
            self._projection = job_witness._canonical(projection)
            self._key, self._key_sha, self._openssl = public_key, key_sha256, openssl
            self._history = verify_capture_history
            self._config = (witness_bytes, event_sha256, controller_workflow_sha256, envelope_bytes, public_key, key_sha256, openssl)
            self._pinned_history = verify_capture_history
            return
        except Exception:
            pass
        raise ControllerEventDenied('Controller event link configuration unavailable') from None

    def __call__(self, policy, observer, witness_bytes, controller_first, controller_second,
                 observer_runs, prs, jobs, evidence_digest):
        try:
            def unchanged():
                _require((self._witness, self._event_sha, self._workflow_sha256, self._envelope,
                          self._key, self._key_sha, self._openssl) == self._config
                         and self._history is self._pinned_history)
            unchanged()
            _require(job_witness._canonical(asdict(policy)) == self._policy_bytes
                     and job_witness._canonical(asdict(self._policy)) == self._policy_bytes
                     and job_witness._canonical(asdict(observer)) == self._observer_bytes
                     and job_witness._canonical(asdict(self._observer)) == self._observer_bytes
                     and witness_bytes == self._witness
                     and job_witness._canonical(_projection(policy, observer, witness_bytes,
                                                             self._event_sha, self._workflow_sha256)) == self._projection
                     and evidence_digest == producer.evidence_digest(policy))
            envelope = json.loads(self._envelope.decode('ascii'), object_pairs_hook=_unique,
                                  parse_constant=lambda _: _require(False))
            _require(verify_witness(envelope, policy, observer, witness_bytes, self._event_sha,
                                    self._key, key_sha256=self._key_sha, controller_workflow_sha256=self._workflow_sha256,
                                    openssl=self._openssl) is True)
            _require(self._history(copy.deepcopy(policy), copy.deepcopy(observer), self._envelope,
                                   copy.deepcopy(controller_first), copy.deepcopy(controller_second),
                                   copy.deepcopy(observer_runs), copy.deepcopy(prs), copy.deepcopy(jobs),
                                   evidence_digest) is True)
            unchanged()
            _require(job_witness._canonical(asdict(policy)) == self._policy_bytes
                     and job_witness._canonical(asdict(self._policy)) == self._policy_bytes
                     and job_witness._canonical(asdict(observer)) == self._observer_bytes
                     and job_witness._canonical(asdict(self._observer)) == self._observer_bytes)
            return True
        except Exception:
            pass
        raise ControllerEventDenied('Controller event link unavailable') from None
