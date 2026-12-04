import base64
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

path = Path(__file__).parents[1] / 'assets/release-protection/oidc_validator.py'
spec = importlib.util.spec_from_file_location('oidc_validator', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def compact(value):
    return json.dumps(value, separators=(',', ':')).encode()


class OIDCValidatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.private_key = Path(cls.temp.name) / 'private.pem'
        subprocess.run(['/usr/bin/openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048',
                        '-out', str(cls.private_key)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        modulus = subprocess.check_output(['/usr/bin/openssl', 'rsa', '-in', str(cls.private_key),
                                           '-noout', '-modulus'], stderr=subprocess.DEVNULL).decode().strip().split('=', 1)[1]
        cls.key = {'kid': 'test-key', 'kty': 'RSA', 'alg': 'RS256', 'use': 'sig',
                   'n': b64(bytes.fromhex(modulus)), 'e': b64(b'\x01\x00\x01')}

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.header = {'alg': 'RS256', 'kid': 'test-key', 'typ': 'JWT'}
        self.claims = {'iss': module.ISSUER, 'aud': 'test-audience', 'iat': 90, 'nbf': 90, 'exp': 110,
                       'run_id': '42'}
        self.jwks = {'keys': [copy.deepcopy(self.key)]}
        self.validator = module.GitHubOIDCValidator('test-audience', fetch_jwks=lambda: compact(self.jwks),
                                                     clock=lambda: 100)

    def token(self, header=None, claims=None):
        header = compact(self.header) if header is None else header
        claims = compact(self.claims) if claims is None else claims
        signed = (b64(header) + '.' + b64(claims)).encode('ascii')
        signature = subprocess.check_output(['/usr/bin/openssl', 'dgst', '-sha256', '-sign', str(self.private_key)],
                                            input=signed, stderr=subprocess.DEVNULL)
        return signed.decode() + '.' + b64(signature)

    def check(self, token=None):
        return self.validator(token or self.token(), module.ISSUER, 'test-audience')

    def denied(self, token=None):
        with self.assertRaises(module.OIDCDenied):
            self.check(token)

    def test_valid_signed_token_and_rotation(self):
        self.jwks['keys'].insert(0, {**self.key, 'kid': 'old-key'})
        self.assertEqual(self.check(), self.claims)

    def test_optional_certificate_thumbprint_is_only_a_key_hint(self):
        thumbprint = b64(b'a' * 20)
        self.header['x5t'] = thumbprint
        self.assertEqual(self.check(), self.claims)
        self.jwks['keys'][0]['x5t'] = thumbprint
        self.assertEqual(self.check(), self.claims)
        self.jwks['keys'][0]['x5t'] = b64(b'b' * 20)
        self.denied()
        self.header['x5t'] = 'bad!'
        self.denied()
        self.header['x5t'] = None
        self.denied()

    def test_unsigned_tampered_and_algorithm_confusion(self):
        token = self.token()
        parts = token.split('.')
        parts[1] = b64(compact({**self.claims, 'run_id': '43'}))
        self.denied('.'.join(parts))
        for header in ({**self.header, 'alg': 'none'}, {**self.header, 'alg': 'HS256'},
                       {**self.header, 'jku': 'https://attacker.invalid'},
                       {**self.header, 'crit': ['b64']}, {**self.header, 'kid': '../foo'}):
            with self.subTest(header=header):
                self.denied(self.token(header=compact(header)))
        self.denied(token + '.')
        self.denied(token + '=')

    def test_duplicate_json_rejected_before_signature_or_claim_use(self):
        self.denied(self.token(header=b'{"alg":"RS256","alg":"none","kid":"test-key"}'))
        self.denied(self.token(claims=b'{"iss":"a","iss":"b"}'))
        self.validator.fetch_jwks = lambda: b'{"keys":[],"keys":[]}'
        self.denied()

    def test_wrong_or_unavailable_keys_fail_closed(self):
        variants = [[], [self.key, self.key], [{**self.key, 'kid': 'other'}],
                    [{**self.key, 'alg': 'HS256'}], [{**self.key, 'kty': 'oct'}],
                    [{**self.key, 'use': 'enc'}], [{**self.key, 'e': b64(b'\x03')}],
                    [{**self.key, 'n': b64(b'\x01' * 128)}], [{**self.key, 'd': 'secret'}],
                    [{**self.key, 'key_ops': ['sign']}]]
        for keys in variants:
            with self.subTest(keys=len(keys)):
                self.jwks['keys'] = keys
                self.denied()
        self.validator.fetch_jwks = lambda: b'x' * (module.MAX_JWKS + 1)
        self.denied()
        def unavailable():
            raise OSError('unavailable')
        self.validator.fetch_jwks = unavailable
        self.denied()

    def test_claims_and_configured_trust_anchor_are_enforced(self):
        for key, bad in [('iss', 'https://attacker.invalid'), ('aud', 'other'), ('iat', 101),
                         ('nbf', 101), ('exp', 100), ('exp', 1000), ('iat', True), ('exp', '110')]:
            with self.subTest(key=key):
                old = self.claims[key]
                self.claims[key] = bad
                self.denied()
                self.claims[key] = old
        for key in ('iat', 'nbf', 'exp'):
            with self.subTest(missing=key):
                old = self.claims.pop(key)
                self.denied()
                self.claims[key] = old
        with self.assertRaises(module.OIDCDenied):
            self.validator(self.token(), 'https://attacker.invalid', 'test-audience')
        with self.assertRaises(module.OIDCDenied):
            self.validator(self.token(), module.ISSUER, 'other')

    def test_no_redirect_handler_rejects_redirects(self):
        with self.assertRaises(module.OIDCDenied):
            module._NoRedirect().redirect_request(None, None, None, None, None, None)

    def test_default_jwks_fetch_ignores_proxy_environment_and_uses_fixed_url(self):
        seen = []

        def open_without_network(opener, req, timeout):
            seen.append((req.full_url, timeout))
            proxies = [h.proxies for h in opener.handlers
                       if isinstance(h, module.request.ProxyHandler)]
            self.assertFalse(any(proxies), 'JWKS fetch must not inherit ambient proxies')
            response = mock.MagicMock()
            response.__enter__.return_value.status = 200
            response.__enter__.return_value.read.return_value = b'{"keys":[]}'
            return response

        with mock.patch.dict(os.environ, {'https_proxy': 'http://127.0.0.1:31234',
                                         'no_proxy': ''}, clear=True), \
             mock.patch.object(module.request.OpenerDirector, 'open', autospec=True,
                               side_effect=open_without_network):
            self.assertEqual(module._fetch_jwks(), b'{"keys":[]}')
        self.assertEqual(seen, [('https://token.actions.githubusercontent.com/.well-known/jwks', 10)])


if __name__ == '__main__':
    unittest.main()
