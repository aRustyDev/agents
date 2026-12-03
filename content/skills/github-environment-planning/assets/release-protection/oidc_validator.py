"""Validate GitHub Actions OIDC JWTs with a fixed issuer and JWKS endpoint.

This adapter is not wired into release activation. The caller supplies a reviewed
fixed audience and must qualify its network, OpenSSL and graph integrations.
"""
import base64
import json
import math
import os
import re
import subprocess
import tempfile
import time
from urllib import request

ISSUER = 'https://token.actions.githubusercontent.com'
JWKS_URL = ISSUER + '/.well-known/jwks'
MAX_TOKEN = 32768
MAX_JWKS = 262144


class OIDCDenied(Exception):
    """The token or its independent verification could not be trusted."""


def _deny():
    raise OIDCDenied('GitHub OIDC validation failed')


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _deny()
        result[key] = value
    return result


def _json(data):
    try:
        value = json.loads(data, object_pairs_hook=_unique,
                           parse_constant=lambda _: _deny())
    except (ValueError, UnicodeError, TypeError, RecursionError):
        _deny()
    if not isinstance(value, dict):
        _deny()
    return value


def _decode(value, maximum):
    if (not isinstance(value, str) or not value or len(value) > maximum
            or not re.fullmatch(r'[A-Za-z0-9_-]+', value)):
        _deny()
    try:
        raw = base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))
    except (ValueError, TypeError):
        _deny()
    if base64.urlsafe_b64encode(raw).rstrip(b'=').decode('ascii') != value:
        _deny()
    return raw


def _length(n):
    if n < 128:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, 'big')
    return bytes([0x80 | len(b)]) + b


def _der_integer(value):
    if value[0] & 0x80:
        value = b'\0' + value
    return b'\x02' + _length(len(value)) + value


def _public_key(key):
    # Wrap a PKCS#1 RSA public key in SubjectPublicKeyInfo for OpenSSL.
    n = _decode(key.get('n'), 1024)
    e = _decode(key.get('e'), 16)
    if (not n or n[0] == 0 or not e or e[0] == 0
            or not 2048 <= int.from_bytes(n, 'big').bit_length() <= 4096
            or int.from_bytes(n, 'big') % 2 == 0 or int.from_bytes(e, 'big') != 65537):
        _deny()
    body = _der_integer(n) + _der_integer(e)
    der = b'\x30' + _length(len(body)) + body
    algorithm = bytes.fromhex('300d06092a864886f70d0101010500')
    bits = b'\x00' + der
    payload = algorithm + b'\x03' + _length(len(bits)) + bits
    encoded = base64.b64encode(b'\x30' + _length(len(payload)) + payload).decode('ascii')
    lines = '\n'.join(encoded[i:i + 64] for i in range(0, len(encoded), 64))
    return ('-----BEGIN PUBLIC KEY-----\n' + lines + '\n-----END PUBLIC KEY-----\n').encode('ascii')


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        _deny()


def _fetch_jwks():
    # No discovery document or token header chooses a key endpoint. TLS uses
    # the system trust store; ambient proxies and redirects are forbidden.
    opener = request.build_opener(request.ProxyHandler({}), _NoRedirect())
    req = request.Request(JWKS_URL, headers={'Accept': 'application/json', 'User-Agent': 'release-policy-oidc'})
    try:
        with opener.open(req, timeout=10) as response:
            if response.status != 200:
                _deny()
            result = response.read(MAX_JWKS + 1)
    except Exception as exc:
        raise OIDCDenied('GitHub OIDC keys unavailable') from exc
    if len(result) > MAX_JWKS:
        _deny()
    return result


class GitHubOIDCValidator:
    """Callable adapter for graph evidence; configured solely by the host.

    `fetch_jwks` and `openssl` are trusted host dependencies, not requester
    inputs. Defaults fetch the fixed public GitHub endpoint and invoke the
    system OpenSSL. No key or JWT response is cached or logged.
    """
    def __init__(self, audience, *, fetch_jwks=_fetch_jwks, openssl='/usr/bin/openssl', clock=time.time):
        if (not isinstance(audience, str) or not audience or len(audience) > 1024
                or not callable(fetch_jwks) or not callable(clock)
                or not isinstance(openssl, str) or not os.path.isabs(openssl)):
            _deny()
        self.audience = audience
        self.fetch_jwks = fetch_jwks
        self.openssl = openssl
        self.clock = clock

    def __call__(self, token, issuer, audience):
        try:
            return self._verify(token, issuer, audience)
        except OIDCDenied:
            raise
        except Exception as exc:
            raise OIDCDenied('GitHub OIDC validation failed') from exc

    def _verify(self, token, issuer, audience):
        if (issuer != ISSUER or audience != self.audience or not isinstance(token, str)
                or len(token) > MAX_TOKEN or token.count('.') != 2):
            _deny()
        encoded_header, encoded_claims, encoded_signature = token.split('.')
        header = _json(_decode(encoded_header, 4096))
        claims = _json(_decode(encoded_claims, 24576))
        signature = _decode(encoded_signature, 1024)
        kid = header.get('kid')
        if (set(header) - {'alg', 'kid', 'typ', 'x5t'} or header.get('alg') != 'RS256'
                or header.get('typ', 'JWT') != 'JWT' or not isinstance(kid, str)
                or not re.fullmatch(r'[A-Za-z0-9_.-]{1,256}', kid)):
            _deny()
        thumbprint = header.get('x5t')
        if 'x5t' in header and len(_decode(thumbprint, 27)) != 20:
            _deny()
        data = self.fetch_jwks()
        if not isinstance(data, bytes) or len(data) > MAX_JWKS:
            _deny()
        jwks = _json(data)
        keys = jwks.get('keys')
        if not isinstance(keys, list) or not 1 <= len(keys) <= 128:
            _deny()
        candidates = [k for k in keys if isinstance(k, dict) and k.get('kid') == kid]
        if len(candidates) != 1:
            _deny()
        key = candidates[0]
        if (key.get('kty') != 'RSA' or key.get('alg') != 'RS256' or key.get('use') != 'sig'
                or any(k in key for k in ('d', 'p', 'q', 'dp', 'dq', 'qi', 'oth'))
                or ('key_ops' in key and key['key_ops'] != ['verify'])
                or (thumbprint is not None and 'x5t' in key and key['x5t'] != thumbprint)):
            _deny()
        public_key = _public_key(key)
        self._verify_signature(public_key, signature, (encoded_header + '.' + encoded_claims).encode('ascii'))
        now = self.clock()
        if (type(now) not in (int, float) or not math.isfinite(now)
                or claims.get('iss') != ISSUER or claims.get('aud') != self.audience
                or any(type(claims.get(k)) is not int for k in ('iat', 'nbf', 'exp'))
                or not claims['iat'] <= now or not claims['nbf'] <= now < claims['exp']
                or claims['nbf'] > claims['exp'] or claims['iat'] >= claims['exp']
                or claims['exp'] - claims['iat'] > 600):
            _deny()
        return claims

    def _verify_signature(self, public_key, signature, signed):
        try:
            with tempfile.TemporaryDirectory(prefix='github-oidc-') as directory:
                key_path = os.path.join(directory, 'key.pem')
                signature_path = os.path.join(directory, 'signature')
                for path, data in ((key_path, public_key), (signature_path, signature)):
                    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                    with os.fdopen(fd, 'wb') as stream:
                        stream.write(data)
                result = subprocess.run([self.openssl, 'dgst', '-sha256', '-verify', key_path,
                                         '-signature', signature_path], input=signed,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        timeout=10, check=False)
            if result.returncode != 0:
                _deny()
        except (OSError, subprocess.SubprocessError) as exc:
            raise OIDCDenied('GitHub OIDC signature verification unavailable') from exc
