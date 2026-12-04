"""Environment-free producer-job OIDC witness; not a deployed authority.

The host must independently protect policy, nonce storage, signer and controls.
The evidence/graph verifier must authenticate the actual source and artifact
handoff, attestation issuance, every executed step and absence of secret access;
a job-bound token alone does not establish those facts. A separate completed-job
verifier and durable candidate history are still required before publication.
"""
import base64
from dataclasses import asdict
import re
import secrets
import time

import job_witness
import producer_provenance as provenance


PREFIX = 'urn:repo-init:producer-witness:v1:'


class ProducerWitnessDenied(Exception):
    pass


def _require(value):
    if not value:
        raise ProducerWitnessDenied('Producer witness denied')


def audience(digest, nonce):
    _require(job_witness._digest(digest) and type(nonce) is str and re.fullmatch(r'[0-9a-f]{64}', nonce))
    return PREFIX + digest[7:] + ':' + nonce


def _claims_match(claims, expected, expected_audience, now):
    required = {'iss': job_witness.ISSUER, 'aud': expected_audience, 'repository': expected.repository,
                'repository_id': str(expected.repository_id), 'workflow_ref': expected.workflow_ref,
                'workflow_sha': expected.workflow_sha, 'ref': expected.ref, 'sha': expected.sha,
                'event_name': expected.event_name, 'run_id': str(expected.run_id),
                'run_attempt': str(expected.run_attempt), 'check_run_id': str(expected.check_run_id)}
    _require(type(claims) is dict and 'environment' not in claims
             and all(type(claims.get(key)) is str and claims[key] == value for key, value in required.items())
             and all(type(claims.get(key)) is int for key in ('iat', 'nbf', 'exp'))
             and claims['iat'] <= now and claims['nbf'] <= now < claims['exp']
             and claims['iat'] < claims['exp'] and claims['nbf'] <= claims['exp']
             and claims['exp'] - claims['iat'] <= 600)


class ProducerWitness:
    """Issue one producer-purpose signature after independent evidence checks.

    ``nonce_store.reserve(nonce, binding, expires_at)``, ``consume(nonce,
    binding, now)`` and ``check_consumed(nonce, binding, now)`` must be
    independently protected, atomic and durable. Reservation must allow only
    one nonce for an exact binding across all concurrent and future requests,
    including after success, expiry or uncertain failure. A consumed binding
    remains pending or quarantined until independent recovery; it must not
    permit a fresh nonce or a second signature. Tombstones are permanent. The
    last method returns True only for the same consumed binding before its
    original expiry. No store or recovery authority is included.
    The graph/evidence control must independently verify the exact artifact,
    attestation issuance, checkout/build handoff and the whole executed graph,
    exclude competing issuers and environment/secret access, and return literal
    True. The signer must hold its signature in memory until this method returns;
    a signature already sent to another system cannot be recalled after failure.

    GitHub OIDC proves a check-run job, not an individual step. The existing
    artifact verifier requires a completed run, whereas this issuer requires the
    signer job in progress. A separately qualified in-progress observer is
    required; the completed-run verifier alone cannot implement this control.
    A workflow_run candidate additionally requires a separately protected
    triggering observer and current PR/H association verifier; neither this
    interface nor its bracketing supplies that authority or an atomic fence.
    An exposed challenge endpoint also requires independently enforced
    admission, rate limits and storage-exhaustion controls.
    """
    def __init__(self, policy, nonce_store, validator_factory, job_lookup,
                 verify_graph_and_evidence, signer, *, verify_candidate_association=None, clock=lambda: int(time.time()),
                 nonce_factory=secrets.token_hex, ttl=120, openssl='/usr/bin/openssl'):
        failed = False
        try:
            provenance._validate_policy(policy)
            _require(callable(getattr(nonce_store, 'reserve', None))
                     and callable(getattr(nonce_store, 'consume', None))
                     and callable(getattr(nonce_store, 'check_consumed', None))
                     and all(callable(v) for v in (validator_factory, job_lookup, verify_graph_and_evidence,
                                                    signer, clock, nonce_factory))
                     and (policy.expected_job.event_name != 'workflow_run'
                          or callable(verify_candidate_association))
                     and type(ttl) is int and 1 <= ttl <= 300 and type(openssl) is str and openssl)
            self.policy, self.nonce_store = policy, nonce_store
            self.validator_factory, self.job_lookup = validator_factory, job_lookup
            self.verify_graph_and_evidence, self.signer = verify_graph_and_evidence, signer
            self.candidate_association = verify_candidate_association
            self.clock, self.nonce_factory, self.ttl, self.openssl = clock, nonce_factory, ttl, openssl
            self.digest = provenance.evidence_digest(policy)
            self.binding = job_witness._canonical({'type': 'repo-init.producer-witness-binding.v1',
                'version': 1, 'identity': asdict(policy.expected_job), 'evidence_digest': self.digest})
        except Exception:
            failed = True
        if failed:
            raise ProducerWitnessDenied('Producer witness configuration denied')

    def _now(self):
        value = self.clock()
        _require(type(value) is int and value >= 0)
        return value

    def challenge(self, digest):
        failed = False
        try:
            _require(type(digest) is str and digest == self.digest)
            nonce = self.nonce_factory(32)
            aud = audience(digest, nonce)
            expires = self._now() + self.ttl
            _require(self.nonce_store.reserve(nonce, self.binding, expires) is True)
            result = {'nonce': nonce, 'audience': aud, 'expires_at': expires}
        except Exception:
            failed = True
        if failed:
            raise ProducerWitnessDenied('Producer witness challenge denied')
        return result

    def _observe(self):
        observation = self.job_lookup(self.policy.expected_job)
        metadata = job_witness.ExpectedJob(**asdict(self.policy.expected_job), environment='metadata-only')
        job_witness._verify_attempt(observation, metadata)
        _require(self.verify_graph_and_evidence(self.policy, observation, self.digest) is True)
        if self.policy.expected_job.event_name == 'workflow_run':
            _require(self.candidate_association(self.policy, observation, self.digest) is True)

    def sign(self, digest, nonce, token):
        failed = False
        try:
            _require(type(digest) is str and digest == self.digest and type(token) is str
                     and 0 < len(token) <= 32768)
            aud = audience(digest, nonce)
            now = self._now()
            validator = self.validator_factory(aud)
            _require(callable(validator))
            claims = validator(token, job_witness.ISSUER, aud)
            _claims_match(claims, self.policy.expected_job, aud, now)
            self._observe()
            settled_at = self._now()
            _require(settled_at >= now)
            _claims_match(claims, self.policy.expected_job, aud, settled_at)
            _require(self.nonce_store.consume(nonce, self.binding, settled_at) is True)
            self._observe()
            before_sign = self._now()
            _require(before_sign >= settled_at)
            _claims_match(claims, self.policy.expected_job, aud, before_sign)
            _require(self.nonce_store.check_consumed(nonce, self.binding, before_sign) is True)
            payload = {'type': provenance.TYPE, 'version': 1, 'evidence_digest': digest,
                       'identity': asdict(self.policy.expected_job), 'nonce': nonce, 'issued_at': before_sign}
            signature = self.signer(job_witness._canonical(payload))
            _require(type(signature) is bytes and len(signature) == 64)
            result = {'payload': payload, 'signature': base64.b64encode(signature).decode('ascii')}
            provenance._verify_witness(self.policy, result, openssl=self.openssl)
            self._observe()
            finished = self._now()
            _require(finished >= before_sign)
            _claims_match(claims, self.policy.expected_job, aud, finished)
            _require(self.nonce_store.check_consumed(nonce, self.binding, finished) is True)
        except Exception:
            failed = True
        if failed:
            raise ProducerWitnessDenied('Producer witness issuance denied')
        return result
