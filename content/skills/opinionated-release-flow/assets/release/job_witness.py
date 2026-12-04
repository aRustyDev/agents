"""Unwired job-bound receipt witness primitives.

The host must supply a trusted GitHub OIDC validator, an independently fetched
complete attempt listing, and durable, atomic nonce storage.  It must protect
its signing key independently, verify the deployed target and receipt itself,
and reconcile uncertain signing outcomes.  This module does none of those jobs
and must not be used as a release-activation control without qualification.
"""
import base64
from dataclasses import asdict, dataclass
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import tempfile
import time


ISSUER = 'https://token.actions.githubusercontent.com'
PREFIX = 'urn:repo-init:stage-witness:v1:'
WITNESS_TYPE = 'repo-init.stage-job-witness.v1'
ED25519_SPKI_PREFIX = bytes.fromhex('302a300506032b6570032100')


class WitnessDenied(Exception):
    """A witness cannot be safely issued or verified."""


def _deny():
    raise WitnessDenied('Stage witness denied')


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                      allow_nan=False).encode('ascii')


def _positive(value):
    return type(value) is int and 0 < value < 10 ** 20


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r'sha256:[0-9a-f]{64}', value) is not None


def _clock():
    return int(time.time())


@dataclass(frozen=True)
class ExpectedJob:
    """Identity resolved and pinned by the trusted host, not by the requester."""
    repository: str
    repository_id: int
    workflow_id: int
    workflow_ref: str
    workflow_sha: str
    ref: str
    sha: str
    event_name: str
    run_id: int
    run_attempt: int
    job_id: int
    check_run_id: int
    job_name: str
    environment: str

    def __post_init__(self):
        if (not isinstance(self.repository, str)
                or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', self.repository)
                or not all(_positive(getattr(self, k)) for k in
                           ('repository_id', 'workflow_id', 'run_id', 'run_attempt', 'job_id', 'check_run_id'))
                or not all(isinstance(getattr(self, k), str) and re.fullmatch(r'[0-9a-f]{40}', getattr(self, k))
                           for k in ('workflow_sha', 'sha'))
                or not isinstance(self.ref, str) or not self.ref.startswith('refs/heads/')
                or len(self.ref) > 255 or any(c.isspace() for c in self.ref)
                or not isinstance(self.workflow_ref, str)
                or not self.workflow_ref.startswith(self.repository + '/.github/workflows/')
                or not self.workflow_ref.endswith('@' + self.ref) or len(self.workflow_ref) > 512
                or self.event_name not in ('push', 'workflow_dispatch', 'workflow_run')
                or not isinstance(self.job_name, str) or not self.job_name or len(self.job_name) > 200
                or not isinstance(self.environment, str) or not self.environment or len(self.environment) > 100):
            _deny()


def audience(digest, nonce):
    if not _digest(digest) or not isinstance(nonce, str) or not re.fullmatch(r'[0-9a-f]{64}', nonce):
        _deny()
    return PREFIX + digest[7:] + ':' + nonce


def _claims_match(claims, expected, aud, now):
    required = {'iss': ISSUER, 'aud': aud, 'repository': expected.repository,
                'repository_id': str(expected.repository_id), 'workflow_ref': expected.workflow_ref,
                'workflow_sha': expected.workflow_sha, 'ref': expected.ref, 'sha': expected.sha,
                'event_name': expected.event_name, 'run_id': str(expected.run_id),
                'run_attempt': str(expected.run_attempt), 'check_run_id': str(expected.check_run_id),
                'environment': expected.environment}
    if (not isinstance(claims, dict) or any(claims.get(k) != v for k, v in required.items())
            or any(type(claims.get(k)) is not int for k in ('iat', 'nbf', 'exp'))
            or not claims['iat'] <= now or not claims['nbf'] <= now < claims['exp']
            or claims['iat'] >= claims['exp'] or claims['nbf'] > claims['exp']
            or claims['exp'] - claims['iat'] > 600):
        _deny()


def _verify_listing(listing, expected):
    """Require complete independently fetched attempt data with unique jobs."""
    if (getattr(listing, 'complete', None) is not True
            or type(getattr(listing, 'run_id', None)) is not int or listing.run_id != expected.run_id
            or type(getattr(listing, 'attempt', None)) is not int or listing.attempt != expected.run_attempt
            or type(getattr(listing, 'total_count', None)) is not int
            or not isinstance(getattr(listing, 'jobs', None), (tuple, list))
            or not 1 <= listing.total_count <= 256 or listing.total_count != len(listing.jobs)):
        _deny()
    ids, urls, matching = set(), set(), []
    pattern = (r'https://api\.github\.com/repos/' + re.escape(expected.repository)
               + r'/check-runs/([1-9][0-9]{0,19})')
    for job in listing.jobs:
        if (not isinstance(job, dict) or not _positive(job.get('id'))
                or job['id'] in ids or type(job.get('run_id')) is not int
                or job['run_id'] != expected.run_id or type(job.get('run_attempt')) is not int
                or job['run_attempt'] != expected.run_attempt or job.get('head_sha') != expected.sha
                or not isinstance(job.get('check_run_url'), str)):
            _deny()
        match = re.fullmatch(pattern, job['check_run_url'])
        if not match or job['check_run_url'] in urls:
            _deny()
        ids.add(job['id'])
        urls.add(job['check_run_url'])
        if job['id'] == expected.job_id:
            matching.append((job, int(match.group(1))))
    if (len(matching) != 1 or matching[0][1] != expected.check_run_id
            or matching[0][0].get('name') != expected.job_name
            or matching[0][0].get('status') != 'in_progress'
            or 'conclusion' not in matching[0][0]
            or matching[0][0].get('conclusion') is not None):
        _deny()


@dataclass(frozen=True)
class AttemptObservation:
    """Independent run-attempt metadata and complete paginated job listing."""
    run: dict
    listing: object


def _verify_attempt(observation, expected):
    if not isinstance(observation, AttemptObservation) or not isinstance(observation.run, dict):
        _deny()
    run = observation.run
    repository = run.get('repository')
    head_repository = run.get('head_repository')
    workflow_path = expected.workflow_ref[len(expected.repository) + 1:-(len(expected.ref) + 1)]
    if (type(run.get('id')) is not int or run['id'] != expected.run_id
            or type(run.get('run_attempt')) is not int or run['run_attempt'] != expected.run_attempt
            or type(run.get('workflow_id')) is not int or run['workflow_id'] != expected.workflow_id
            or run.get('head_sha') != expected.sha or run.get('event') != expected.event_name
            or run.get('head_branch') != expected.ref[len('refs/heads/'):]
            or run.get('path') != workflow_path or run.get('status') != 'in_progress'
            or 'conclusion' not in run
            or run.get('conclusion') is not None
            or not isinstance(repository, dict) or type(repository.get('id')) is not int
            or repository['id'] != expected.repository_id or repository.get('full_name') != expected.repository
            or not isinstance(head_repository, dict) or type(head_repository.get('id')) is not int
            or head_repository['id'] != expected.repository_id or head_repository.get('full_name') != expected.repository):
        _deny()
    _verify_listing(observation.listing, expected)


class JobWitness:
    """Host-side challenge/issuance; all constructor dependencies are trusted.

    nonce_store.reserve(nonce, binding, expires_at), consume(nonce, binding,
    now) and check_consumed(nonce, binding, now) must be independently
    protected, atomic, durable and return literal True only for the exact new
    reservation, first valid consumption, or unexpired consumed binding,
    respectively. A nonce must never be reserved again,
    including after consumption. Any uncertain result denies signing.
    A consumed nonce stays consumed even if signing fails. No store is included.
    validator_factory(audience) must return a configured GitHubOIDCValidator;
    job_lookup(expected) must independently establish that the exact attempt
    is latest, fetch its run metadata and every job page on each request, and
    return an AttemptObservation. Observations are sampled, not an atomic fence.
    The signer must keep signature bytes private until all host checks pass;
    withholding this function's return cannot retract an earlier disclosure.
    """
    def __init__(self, expected, nonce_store, validator_factory, job_lookup, signer,
                 *, clock=_clock, nonce_factory=secrets.token_hex, ttl=120):
        if (not isinstance(expected, ExpectedJob) or not callable(getattr(nonce_store, 'reserve', None))
                or not callable(getattr(nonce_store, 'consume', None))
                or not callable(getattr(nonce_store, 'check_consumed', None)) or not callable(validator_factory)
                or not callable(job_lookup) or not callable(signer) or not callable(clock)
                or not callable(nonce_factory) or type(ttl) is not int or not 1 <= ttl <= 300):
            _deny()
        self.expected, self.nonce_store, self.validator_factory = expected, nonce_store, validator_factory
        self.job_lookup, self.signer, self.clock, self.nonce_factory, self.ttl = job_lookup, signer, clock, nonce_factory, ttl

    def _now(self):
        now = self.clock()
        if type(now) is not int or now < 0:
            _deny()
        return now

    def _binding(self, digest):
        if not _digest(digest):
            _deny()
        return _canonical({'identity': asdict(self.expected), 'receipt_digest': digest, 'version': 1})

    def challenge(self, digest):
        try:
            binding = self._binding(digest)
            nonce = self.nonce_factory(32)
            aud = audience(digest, nonce)
            expires = self._now() + self.ttl
            if self.nonce_store.reserve(nonce, binding, expires) is not True:
                _deny()
            return {'nonce': nonce, 'audience': aud, 'expires_at': expires}
        except WitnessDenied:
            raise
        except Exception:
            raise WitnessDenied('Stage witness denied') from None

    def sign(self, digest, nonce, token):
        try:
            binding = self._binding(digest)
            aud = audience(digest, nonce)
            if not isinstance(token, str) or not token or len(token) > 32768:
                _deny()
            now = self._now()
            validator = self.validator_factory(aud)
            if not callable(validator):
                _deny()
            validated = validator(token, ISSUER, aud)
            if not isinstance(validated, dict):
                _deny()
            # Preserve the validated scalar claims across later host callbacks;
            # the validator's original dictionary may be aliased elsewhere.
            claims = dict(validated)
            _claims_match(claims, self.expected, aud, now)
            _verify_attempt(self.job_lookup(self.expected), self.expected)
            # Job pagination may be slow. Recheck the JWT and challenge time
            # immediately before consumption; reject a backwards clock jump.
            settled_at = self._now()
            if settled_at < now:
                _deny()
            _claims_match(claims, self.expected, aud, settled_at)
            if self.nonce_store.consume(nonce, binding, settled_at) is not True:
                _deny()
            # A consumed challenge is not enough if the job or its token went
            # stale while the durable write was in flight.
            _verify_attempt(self.job_lookup(self.expected), self.expected)
            before_sign = self._now()
            if before_sign < settled_at:
                _deny()
            _claims_match(claims, self.expected, aud, before_sign)
            if self.nonce_store.check_consumed(nonce, binding, before_sign) is not True:
                _deny()
            # A slow consumed-state read cannot attest freshness at a time
            # later than the timestamp it was asked to check.
            if self._now() != before_sign:
                _deny()
            # Consumption precedes signing. An ambiguous signer response requires
            # independent reconciliation; retrying this nonce is forbidden.
            payload = {'type': WITNESS_TYPE, 'version': 1, 'receipt_digest': digest, 'identity': asdict(self.expected),
                       'nonce': nonce, 'issued_at': before_sign}
            signature = self.signer(_canonical(payload))
            if not isinstance(signature, bytes) or len(signature) != 64:
                _deny()
            # Withhold the envelope if the exact job, token, or consumed
            # challenge no longer passes after the signer returns.
            _verify_attempt(self.job_lookup(self.expected), self.expected)
            finished = self._now()
            if finished < before_sign:
                _deny()
            _claims_match(claims, self.expected, aud, finished)
            if self.nonce_store.check_consumed(nonce, binding, finished) is not True:
                _deny()
            if self._now() != finished:
                _deny()
            return {'payload': payload, 'signature': base64.b64encode(signature).decode('ascii')}
        except WitnessDenied:
            raise
        except Exception:
            raise WitnessDenied('Stage witness denied') from None


def _openssl(args, *, data=None):
    try:
        result = subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=10, check=True)
        return result.stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise WitnessDenied('Stage witness cryptography unavailable') from exc


def _public_der(openssl, path, *, private):
    if not all(isinstance(x, str) and os.path.isabs(x) for x in (openssl, path)):
        _deny()
    args = [openssl, 'pkey', '-in', path, '-pubout', '-outform', 'DER']
    if not private:
        args.insert(2, '-pubin')
    data = _openssl(args)
    if len(data) != 44 or not data.startswith(ED25519_SPKI_PREFIX):
        _deny()
    return data


def _pinned_public_der(openssl, path, key_sha256):
    """Capture a bounded public key once and compare its DER with an independent pin."""
    if (not all(isinstance(x, str) and os.path.isabs(x) for x in (openssl, path))
            or type(key_sha256) is not str or re.fullmatch(r'[0-9a-f]{64}', key_sha256) is None
            or not hasattr(os, 'O_NOFOLLOW')):
        _deny()
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                _deny()
            key = stream.read(8193)
        if not key or len(key) > 8192:
            _deny()
        der = _openssl([openssl, 'pkey', '-pubin', '-outform', 'DER'], data=key)
        if (len(der) != 44 or not der.startswith(ED25519_SPKI_PREFIX)
                or hashlib.sha256(der).hexdigest() != key_sha256):
            _deny()
        return der
    except WitnessDenied:
        raise
    except Exception:
        raise WitnessDenied('Stage witness key unavailable') from None


def _verify_signature(openssl, der, payload, signature):
    with tempfile.TemporaryDirectory(prefix='stage-witness-verify-') as tmp:
        paths = [os.path.join(tmp, name) for name in ('message', 'signature', 'key.der')]
        for path, data in zip(paths, (payload, signature, der)):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as out:
                out.write(data)
        _openssl([openssl, 'pkeyutl', '-verify', '-pubin', '-keyform', 'DER', '-inkey', paths[2],
                  '-rawin', '-in', paths[0], '-sigfile', paths[1]])


class OpenSSLEd25519Signer:
    """Use a separately provisioned key matching the independently pinned SPKI DER digest.

    Snapshot verification detects key-path replacement, but does not protect
    the process, key, pin or executable from a shared administrator.
    """
    def __init__(self, private_key, public_key, *, key_sha256, openssl='/usr/bin/openssl'):
        self.private_key, self.public_key, self.openssl = private_key, public_key, openssl
        self._public_snapshot = _pinned_public_der(openssl, public_key, key_sha256)
        if _public_der(openssl, private_key, private=True) != self._public_snapshot:
            _deny()

    def __call__(self, payload):
        if not isinstance(payload, bytes) or not payload or len(payload) > 16384:
            _deny()
        with tempfile.TemporaryDirectory(prefix='stage-witness-') as tmp:
            path = os.path.join(tmp, 'message')
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as out:
                out.write(payload)
            signature = _openssl([self.openssl, 'pkeyutl', '-sign', '-inkey', self.private_key,
                                  '-rawin', '-in', path])
        if len(signature) != 64:
            _deny()
        _verify_signature(self.openssl, self._public_snapshot, payload, signature)
        return signature


def verify_witness(envelope, expected, digest, public_key, *, key_sha256, openssl='/usr/bin/openssl'):
    """Verify against independently pinned identity, receipt digest and SPKI DER SHA-256.

    This checks neither target state, job success after issuance, signer custody,
    nor the freshness/eligibility of an otherwise valid receipt.
    """
    try:
        if (not isinstance(expected, ExpectedJob) or not _digest(digest) or not isinstance(envelope, dict)
                or set(envelope) != {'payload', 'signature'} or not isinstance(envelope['payload'], dict)):
            _deny()
        payload = envelope['payload']
        if (set(payload) != {'type', 'version', 'receipt_digest', 'identity', 'nonce', 'issued_at'}
                or payload['type'] != WITNESS_TYPE
                or type(payload['version']) is not int or payload['version'] != 1
                or payload['receipt_digest'] != digest
                or _canonical(payload['identity']) != _canonical(asdict(expected))
                or type(payload['issued_at']) is not int or payload['issued_at'] < 0):
            _deny()
        audience(digest, payload['nonce'])
        encoded = envelope['signature']
        if not isinstance(encoded, str) or len(encoded) != 88:
            _deny()
        signature = base64.b64decode(encoded, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode('ascii') != encoded:
            _deny()
        der = _pinned_public_der(openssl, public_key, key_sha256)
        _verify_signature(openssl, der, _canonical(payload), signature)
        return True
    except WitnessDenied:
        raise
    except Exception as exc:
        raise WitnessDenied('Stage witness denied') from exc
