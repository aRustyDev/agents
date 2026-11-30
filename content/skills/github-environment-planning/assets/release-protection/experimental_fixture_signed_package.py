"""Inspect a detached, locally signed synthetic ZIP; never authorize a release.

This fixture format is not AWS Signer's ZIP signature format. The caller must
independently authenticate the RSA public key, source digest and the digest
observed from the deployed function. This helper does not read AWS, establish
signer custody, verify AWS Signer output, prove the observations are fresh, or
exclude replacement of code or administrators. A valid signature proves only
that the supplied key signed the fixture statement.
"""
import base64
from dataclasses import dataclass
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import tempfile
import zipfile

import oidc_validator
import recovery_attestation


DOMAIN = b'issue-868/fixture-signed-package/v1\0'
_MAX_PACKAGE = 1024 * 1024
_MAX_SOURCE = 256 * 1024


class FixturePackageError(RuntimeError):
    """A synthetic package, signature or external pin could not be verified."""


@dataclass(frozen=True)
class FixturePins:
    source_sha256: str
    deployed_code_sha256: str


def inspect(public_jwk, pins, package, envelope, *, openssl='/usr/bin/openssl'):
    """Verify a fixture signature, ZIP source bytes and external deployment pin.

    The external pins and key are inputs, not evidence of their own provenance.
    No network or deployment API is called. Returns only a nonsecret digest.
    """
    try:
        if (type(pins) is not FixturePins or type(pins.source_sha256) is not str
                or not re.fullmatch(r'[0-9a-f]{64}', pins.source_sha256)
                or type(pins.deployed_code_sha256) is not str
                or len(base64.b64decode(pins.deployed_code_sha256, validate=True)) != 32
                or base64.b64encode(base64.b64decode(pins.deployed_code_sha256, validate=True)).decode('ascii') != pins.deployed_code_sha256
                or type(package) is not bytes or not 0 < len(package) <= _MAX_PACKAGE
                or type(envelope) is not bytes or not 0 < len(envelope) <= 8192
                or type(openssl) is not str or not os.path.isabs(openssl)):
            raise ValueError('Invalid fixture inputs')
        public, signature_size = recovery_attestation._jwk(public_jwk)
        package_hash = hashlib.sha256(package).digest()
        if base64.b64encode(package_hash).decode('ascii') != pins.deployed_code_sha256:
            raise ValueError('Deployment digest differs')
        parsed = json.loads(envelope, object_pairs_hook=recovery_attestation._unique,
                            parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid constant')))
        if (type(parsed) is not dict or set(parsed) != {'statement', 'signature'}
                or recovery_attestation._canonical(parsed) != envelope or type(parsed['statement']) is not dict):
            raise ValueError('Invalid fixture envelope')
        expected = {'version': 1, 'signer': hashlib.sha256(public).hexdigest(),
                    'source_sha256': pins.source_sha256, 'package_sha256': package_hash.hex()}
        statement = parsed['statement']
        if type(statement.get('version')) is not int or statement != expected:
            raise ValueError('Fixture statement differs')
        signature = oidc_validator._decode(parsed['signature'], 1024)
        if len(signature) != signature_size:
            raise ValueError('Invalid fixture signature size')
        with tempfile.TemporaryDirectory(prefix='issue-868-fixture-signature-') as directory:
            key_path, sig_path = os.path.join(directory, 'public.pem'), os.path.join(directory, 'signature')
            for path, data in ((key_path, public), (sig_path, signature)):
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(data)
            verified = subprocess.run([openssl, 'dgst', '-sha256', '-verify', key_path, '-signature', sig_path],
                                      input=DOMAIN + recovery_attestation._canonical(statement),
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False)
            if verified.returncode:
                raise ValueError('Invalid fixture signature')
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            members = archive.infolist()
            if len(members) != 1 or members[0].filename != 'handler.py':
                raise ValueError('Unexpected archive members')
            member = members[0]
            mode = (member.external_attr >> 16) & 0xffff
            if (member.is_dir() or stat.S_ISLNK(mode) or member.flag_bits & 1
                    or member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                    or not 0 < member.file_size <= _MAX_SOURCE or member.compress_size > _MAX_PACKAGE):
                raise ValueError('Unsupported fixture member')
            source = archive.read(member)
            if len(source) != member.file_size or hashlib.sha256(source).hexdigest() != pins.source_sha256:
                raise ValueError('Fixture source differs')
        return hashlib.sha256(DOMAIN + recovery_attestation._canonical(statement)).hexdigest()
    except Exception:
        raise FixturePackageError('Synthetic package inspection failed') from None
