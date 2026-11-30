"""Verify signed recovery statements, not the truth of their assertions.

This parser is deliberately not a HistoryAuthority recovery verifier. A valid
signature establishes only who signed an exactly bound statement. It does not
establish quiescence, remote settlement, snapshot provenance, a trustworthy
clock, or the independent integrity and freshness of the authority. A separate
qualified verifier must establish those facts before any recovery, including an
independently protected anti-rollback clock. The host does not use this module.
This parser is stateless: a clock rollback can make an expired assertion valid
again. A report digest is only a signed claim; this component does not fetch or
verify the referenced report, whose existence and contents require independent
verification.
"""
from dataclasses import dataclass
import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
import time

import experimental_blob_authority as blob
import experimental_checkpoint as checkpoint
import oidc_validator


SIGNATURE_DOMAIN = b'repo-init-recovery-attestation-v1\0'
MAX_EVIDENCE = 32768
MAX_VALIDITY = 300
_HEX = re.compile(r'[0-9a-f]{64}')


class RecoveryAttestationError(Exception):
    """Recovery assertion is invalid or cannot be independently authenticated."""


@dataclass(frozen=True)
class RecoveryTrust:
    domain: str
    repository_id: int
    key_epoch: str


@dataclass(frozen=True)
class RecoveryAssertion:
    """Nonsecret signed values; no verified claim about external events."""
    intent_digest: str
    snapshot_digest: str
    outcome: str
    report_digest: str
    issued_at: int
    expires_at: int


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                      allow_nan=False).encode('ascii')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate field')
        result[key] = value
    return result


def _jwk(value):
    if type(value) is not dict or set(value) != {'kty', 'n', 'e'} or value['kty'] != 'RSA':
        raise RecoveryAttestationError('Invalid configured public key')
    try:
        return oidc_validator._public_key(value), len(oidc_validator._decode(value['n'], 1024))
    except Exception:
        raise RecoveryAttestationError('Invalid configured public key') from None


def _now(clock):
    value = clock()
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value < 2**63:
        raise RecoveryAttestationError('Trusted clock unavailable')
    return value


class RecoveryAttestationParser:
    """Check a pinned, independent key and exact intended recovery context.

    `forbidden_public_keys` must include the verified public identities of the
    release App key and all other keys forbidden for recovery signing. This
    compares public keys only; it cannot prove independent key custody. Trusted
    configuration, key epoch, clock and the non-rollback authority are external
    requirements. No private key is read or stored here.
    """

    def __init__(self, trust, public_jwk, *, forbidden_public_keys, clock=time.time, openssl='/usr/bin/openssl'):
        if (type(trust) is not RecoveryTrust or type(trust.domain) is not str
                or not _HEX.fullmatch(trust.domain) or type(trust.repository_id) is not int
                or not 0 < trust.repository_id < 2**63 or type(trust.key_epoch) is not str
                or not _HEX.fullmatch(trust.key_epoch) or not callable(clock)
                or type(openssl) is not str or not os.path.isabs(openssl)
                or type(forbidden_public_keys) is not tuple or not forbidden_public_keys):
            raise RecoveryAttestationError('Invalid recovery trust configuration')
        self._key, self._signature_size = _jwk(public_jwk)
        if any(_jwk(value)[0] == self._key for value in forbidden_public_keys):
            raise RecoveryAttestationError('Recovery signer must use a separate key')
        self._trust, self._clock, self._openssl = trust, clock, openssl

    def _signature_ok(self, statement, signature):
        if len(signature) != self._signature_size:
            return False
        with tempfile.TemporaryDirectory(prefix='recovery-attestation-') as directory:
            key_path = os.path.join(directory, 'public.pem')
            signature_path = os.path.join(directory, 'signature')
            for path, data in ((key_path, self._key), (signature_path, signature)):
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, 'wb') as file:
                    file.write(data)
            result = subprocess.run([self._openssl, 'dgst', '-sha256', '-verify', key_path,
                                     '-signature', signature_path], input=SIGNATURE_DOMAIN + statement,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=10, check=False)
        return result.returncode == 0

    def validate(self, intent, snapshot_digest, outcome, evidence):
        """Return a signed assertion or raise; never authorize recovery."""
        try:
            return self._validate(intent, snapshot_digest, outcome, evidence)
        except RecoveryAttestationError:
            raise
        except Exception:
            raise RecoveryAttestationError('Recovery assertion rejected') from None

    def _validate(self, intent, snapshot_digest, outcome, evidence):
        checkpoint._validate(intent)
        if (intent.phase != 'intent' or intent.domain != self._trust.domain
                or intent.target.repository_id != self._trust.repository_id
                or type(snapshot_digest) is not str or not _HEX.fullmatch(snapshot_digest)
                or outcome not in ('applied', 'not_applied')
                or type(evidence) is not bytes or not 0 < len(evidence) <= MAX_EVIDENCE):
            raise RecoveryAttestationError('Recovery context rejected')
        envelope = json.loads(evidence, object_pairs_hook=_unique,
                              parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
        if (type(envelope) is not dict or set(envelope) != {'statement', 'signature'}
                or _canonical(envelope) != evidence or type(envelope['statement']) is not dict):
            raise RecoveryAttestationError('Invalid recovery envelope')
        statement = envelope['statement']
        if set(statement) != {'version', 'domain', 'repository_id', 'key_epoch', 'generation', 'operation',
                              'intent_digest', 'snapshot_digest', 'outcome', 'report_digest',
                              'issued_at', 'expires_at'}:
            raise RecoveryAttestationError('Invalid recovery statement')
        intent_digest = hashlib.sha256(blob._encode(intent)).hexdigest()
        if (type(statement['version']) is not int or statement['version'] != 1
                or statement['domain'] != self._trust.domain
                or type(statement['repository_id']) is not int
                or statement['repository_id'] != self._trust.repository_id
                or statement['key_epoch'] != self._trust.key_epoch
                or type(statement['generation']) is not int or statement['generation'] != intent.generation
                or statement['operation'] != intent.operation or statement['intent_digest'] != intent_digest
                or statement['snapshot_digest'] != snapshot_digest or statement['outcome'] != outcome
                or type(statement['report_digest']) is not str or not _HEX.fullmatch(statement['report_digest'])
                or type(statement['issued_at']) is not int or type(statement['expires_at']) is not int
                or not 0 < statement['issued_at'] < statement['expires_at'] < 2**63
                or statement['expires_at'] - statement['issued_at'] > MAX_VALIDITY):
            raise RecoveryAttestationError('Recovery statement context mismatch')
        now = _now(self._clock)
        if not statement['issued_at'] <= now < statement['expires_at']:
            raise RecoveryAttestationError('Recovery statement expired')
        signature = oidc_validator._decode(envelope['signature'], 1024)
        if not self._signature_ok(_canonical(statement), signature):
            raise RecoveryAttestationError('Recovery signature rejected')
        if not statement['issued_at'] <= _now(self._clock) < statement['expires_at']:
            raise RecoveryAttestationError('Recovery statement expired')
        return RecoveryAssertion(intent_digest, snapshot_digest, outcome, statement['report_digest'],
                                 statement['issued_at'], statement['expires_at'])
