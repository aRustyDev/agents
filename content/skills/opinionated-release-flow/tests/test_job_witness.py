import base64
import copy
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT.parent / 'github-environment-planning/assets/release-protection'
sys.path[:0] = [str(ROOT / 'assets/release'), str(ENV)]
import job_witness as witness
import oidc_validator


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def compact(value):
    return json.dumps(value, separators=(',', ':')).encode()


class FakeDurableStore:
    """A test double, not durable or independently administered."""
    def __init__(self):
        self.entries = {}
        self.lock = threading.Lock()

    def reserve(self, nonce, binding, expires_at):
        with self.lock:
            if nonce in self.entries:
                return False
            self.entries[nonce] = (binding, expires_at)
            return True

    def consume(self, nonce, binding, now):
        with self.lock:
            record = self.entries.get(nonce)
            if record is None or record[0] != binding or now >= record[1] or len(record) != 2:
                return False
            self.entries[nonce] = (binding, record[1], 'consumed')
            return True


class JobWitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.openssl = '/opt/homebrew/bin/openssl' if Path('/opt/homebrew/bin/openssl').exists() else shutil.which('openssl')
        if not cls.openssl:
            raise unittest.SkipTest('OpenSSL is unavailable')
        cls.private = str(Path(cls.tmp.name) / 'witness-private.pem')
        cls.public = str(Path(cls.tmp.name) / 'witness-public.pem')
        cls.other_private = str(Path(cls.tmp.name) / 'other-private.pem')
        cls.other_public = str(Path(cls.tmp.name) / 'other-public.pem')
        cls.oidc_private = str(Path(cls.tmp.name) / 'issuer-private.pem')
        for private, public in ((cls.private, cls.public), (cls.other_private, cls.other_public)):
            subprocess.run([cls.openssl, 'genpkey', '-algorithm', 'ED25519', '-out', private],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run([cls.openssl, 'pkey', '-in', private, '-pubout', '-out', public],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.key_sha256 = hashlib.sha256(subprocess.check_output([cls.openssl, 'pkey', '-pubin', '-in', cls.public, '-outform', 'DER'])).hexdigest()
        subprocess.run([cls.openssl, 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048',
                        '-out', cls.oidc_private], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        modulus = subprocess.check_output([cls.openssl, 'rsa', '-in', cls.oidc_private, '-noout', '-modulus'],
                                          stderr=subprocess.DEVNULL).decode().strip().split('=', 1)[1]
        cls.jwks = compact({'keys': [{'kid': 'test-key', 'kty': 'RSA', 'alg': 'RS256', 'use': 'sig',
                                      'n': b64(bytes.fromhex(modulus)), 'e': b64(b'\x01\x00\x01')}]})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.now = 100
        self.expected = witness.ExpectedJob(
            repository='fixture/repo', repository_id=8, workflow_id=23,
            workflow_ref='fixture/repo/.github/workflows/stage.yml@refs/heads/main',
            workflow_sha='a' * 40, ref='refs/heads/main', sha='b' * 40,
            event_name='workflow_dispatch', run_id=42, run_attempt=2,
            job_id=66, check_run_id=77, job_name='stage', environment='stage')
        self.digest = 'sha256:' + 'c' * 64
        self.store = FakeDurableStore()
        self.signer = witness.OpenSSLEd25519Signer(self.private, self.public, key_sha256=self.key_sha256, openssl=self.openssl)
        self.jobs = [self.job()]
        self.complete = True
        self.run_data = {'id': 42, 'run_attempt': 2, 'workflow_id': 23, 'head_sha': 'b' * 40,
                         'event': 'workflow_dispatch', 'head_branch': 'main',
                         'path': '.github/workflows/stage.yml', 'status': 'in_progress', 'conclusion': None,
                         'repository': {'id': 8, 'full_name': 'fixture/repo'},
                         'head_repository': {'id': 8, 'full_name': 'fixture/repo'}}
        self.sign_calls = []
        def signer(data):
            self.sign_calls.append(data)
            return self.signer(data)
        self.service = witness.JobWitness(self.expected, self.store, self.validator, self.listing, signer,
                                          clock=lambda: self.now, nonce_factory=lambda _: 'd' * 64)

    def validator(self, audience):
        return oidc_validator.GitHubOIDCValidator(audience, fetch_jwks=lambda: self.jwks,
                                                 openssl=self.openssl, clock=lambda: self.now)

    def listing(self, expected):
        listing = SimpleNamespace(complete=self.complete, run_id=expected.run_id, attempt=expected.run_attempt,
                                  total_count=len(self.jobs), jobs=copy.deepcopy(self.jobs))
        return witness.AttemptObservation(copy.deepcopy(self.run_data), listing)

    def job(self):
        return {'id': 66, 'run_id': 42, 'run_attempt': 2, 'head_sha': 'b' * 40,
                'check_run_url': 'https://api.github.com/repos/fixture/repo/check-runs/77',
                'name': 'stage', 'status': 'in_progress', 'conclusion': None}

    def claims(self, audience):
        return {'iss': witness.ISSUER, 'aud': audience, 'iat': 90, 'nbf': 90, 'exp': 110,
                'repository': 'fixture/repo', 'repository_id': '8',
                'workflow_ref': self.expected.workflow_ref, 'workflow_sha': 'a' * 40,
                'ref': 'refs/heads/main', 'sha': 'b' * 40, 'event_name': 'workflow_dispatch',
                'run_id': '42', 'run_attempt': '2', 'check_run_id': '77', 'environment': 'stage'}

    def token(self, claims):
        header = b64(compact({'alg': 'RS256', 'kid': 'test-key', 'typ': 'JWT'}))
        signed = (header + '.' + b64(compact(claims))).encode('ascii')
        signature = subprocess.check_output([self.openssl, 'dgst', '-sha256', '-sign', self.oidc_private],
                                            input=signed, stderr=subprocess.DEVNULL)
        return signed.decode() + '.' + b64(signature)

    def start(self):
        challenge = self.service.challenge(self.digest)
        return challenge, self.token(self.claims(challenge['audience']))

    def test_real_signed_oidc_and_ed25519_witness(self):
        challenge, token = self.start()
        result = self.service.sign(self.digest, challenge['nonce'], token)
        self.assertTrue(witness.verify_witness(result, self.expected, self.digest, self.public,
                                               key_sha256=self.key_sha256, openssl=self.openssl))
        self.assertNotIn(token, repr(result))
        self.assertEqual(len(self.sign_calls), 1)

        for bad in (self.other_public,):
            with self.assertRaises(witness.WitnessDenied):
                witness.verify_witness(result, self.expected, self.digest, bad, key_sha256=self.key_sha256, openssl=self.openssl)
        changed = copy.deepcopy(result)
        changed['payload']['receipt_digest'] = 'sha256:' + 'e' * 64
        with self.assertRaises(witness.WitnessDenied):
            witness.verify_witness(changed, self.expected, 'sha256:' + 'e' * 64, self.public,
                                   key_sha256=self.key_sha256, openssl=self.openssl)
        with self.assertRaises(witness.WitnessDenied):
            self.service.sign(self.digest, challenge['nonce'], token)
        self.assertEqual(len(self.sign_calls), 1)
        with self.assertRaises(witness.WitnessDenied):
            self.service.challenge(self.digest)

    def test_validly_signed_boolean_attempt_is_not_integer_attempt(self):
        expected = replace(self.expected, run_attempt=1)
        payload = {'type': witness.WITNESS_TYPE, 'version': 1,
                   'receipt_digest': self.digest, 'identity': asdict(expected),
                   'nonce': 'd' * 64, 'issued_at': 100}
        def envelope(value):
            return {'payload': value, 'signature': base64.b64encode(
                self.signer(witness._canonical(value))).decode('ascii')}
        self.assertTrue(witness.verify_witness(envelope(payload), expected, self.digest, self.public,
                                               key_sha256=self.key_sha256, openssl=self.openssl))
        altered = copy.deepcopy(payload)
        altered['identity']['run_attempt'] = True
        with self.assertRaises(witness.WitnessDenied):
            witness.verify_witness(envelope(altered), expected, self.digest, self.public,
                                   key_sha256=self.key_sha256, openssl=self.openssl)


    def test_public_key_pin_and_snapshot_prevent_replacement(self):
        challenge, token = self.start()
        result = self.service.sign(self.digest, challenge['nonce'], token)
        with self.assertRaises(TypeError):
            witness.verify_witness(result, self.expected, self.digest, self.public, openssl=self.openssl)
        for bad_pin in (None, '0' * 64, 'A' * 64):
            with self.subTest(pin=bad_pin), self.assertRaises(witness.WitnessDenied):
                witness.verify_witness(result, self.expected, self.digest, self.public,
                                       key_sha256=bad_pin, openssl=self.openssl)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'public.pem'
            shutil.copyfile(self.public, path)
            original = witness._openssl
            def replace_after_capture(args, **kwargs):
                data = original(args, **kwargs)
                if args[1] == 'pkey':
                    shutil.copyfile(self.other_public, path)
                return data
            with mock.patch.object(witness, '_openssl', side_effect=replace_after_capture):
                self.assertTrue(witness.verify_witness(result, self.expected, self.digest, str(path),
                                                       key_sha256=self.key_sha256, openssl=self.openssl))
            other_pin = hashlib.sha256(subprocess.check_output(
                [self.openssl, 'pkey', '-pubin', '-in', self.other_public, '-outform', 'DER'])).hexdigest()
            other_signer = witness.OpenSSLEd25519Signer(self.other_private, self.other_public,
                                                       key_sha256=other_pin, openssl=self.openssl)
            forged = copy.deepcopy(result)
            forged['signature'] = base64.b64encode(other_signer(witness._canonical(forged['payload']))).decode('ascii')
            shutil.copyfile(self.public, path)
            with mock.patch.object(witness, '_openssl', side_effect=replace_after_capture):
                with self.assertRaises(witness.WitnessDenied):
                    witness.verify_witness(forged, self.expected, self.digest, str(path),
                                           key_sha256=self.key_sha256, openssl=self.openssl)
            with self.assertRaises(witness.WitnessDenied):
                witness.verify_witness(result, self.expected, self.digest, str(path),
                                       key_sha256=self.key_sha256, openssl=self.openssl)
            path.unlink()
            path.write_bytes(b'x' * 8193)
            with self.assertRaises(witness.WitnessDenied):
                witness.verify_witness(result, self.expected, self.digest, str(path),
                                       key_sha256=self.key_sha256, openssl=self.openssl)
            path.unlink()
            path.symlink_to(self.public)
            with self.assertRaises(witness.WitnessDenied):
                witness.verify_witness(result, self.expected, self.digest, str(path),
                                       key_sha256=self.key_sha256, openssl=self.openssl)

    def test_signer_refuses_private_key_replaced_after_initial_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            private = Path(tmp) / 'private.pem'
            shutil.copyfile(self.private, private)
            with self.assertRaises(TypeError):
                witness.OpenSSLEd25519Signer(str(private), self.public, openssl=self.openssl)
            signer = witness.OpenSSLEd25519Signer(str(private), self.public,
                                                 key_sha256=self.key_sha256, openssl=self.openssl)
            shutil.copyfile(self.other_private, private)
            with self.assertRaises(witness.WitnessDenied):
                signer(b'synthetic test payload')
    def test_sibling_signer_attempt_and_workflow_are_denied(self):
        for key, value in (('check_run_id', '78'), ('run_attempt', '1'), ('run_id', '43'),
                           ('repository_id', '9'), ('workflow_ref', 'fixture/repo/.github/workflows/other.yml@refs/heads/main'),
                           ('workflow_sha', 'f' * 40), ('sha', 'f' * 40), ('environment', 'other')):
            with self.subTest(key=key):
                self.setUp()
                challenge = self.service.challenge(self.digest)
                claims = self.claims(challenge['audience'])
                claims[key] = value
                with self.assertRaises(witness.WitnessDenied):
                    self.service.sign(self.digest, challenge['nonce'], self.token(claims))
                self.assertEqual(self.sign_calls, [])

    def test_nonce_digest_audience_and_token_expiry_are_bound(self):
        challenge, token = self.start()
        for digest, nonce in (('sha256:' + 'e' * 64, challenge['nonce']), (self.digest, 'e' * 64)):
            with self.subTest(digest=digest, nonce=nonce), self.assertRaises(witness.WitnessDenied):
                self.service.sign(digest, nonce, token)
        self.now = 110
        with self.assertRaises(witness.WitnessDenied):
            self.service.sign(self.digest, challenge['nonce'], token)
        self.assertEqual(self.sign_calls, [])

    def test_tampered_signed_oidc_payload_is_denied(self):
        challenge, token = self.start()
        parts = token.split('.')
        changed = self.claims(challenge['audience'])
        changed['check_run_id'] = '78'
        parts[1] = b64(compact(changed))
        with self.assertRaises(witness.WitnessDenied):
            self.service.sign(self.digest, challenge['nonce'], '.'.join(parts))
        self.assertEqual(self.sign_calls, [])

    def test_atomic_consumption_allows_only_one_concurrent_signer(self):
        challenge, token = self.start()
        barrier = threading.Barrier(2, timeout=5)
        def simultaneous(expected):
            listing = self.listing(expected)
            barrier.wait()
            return listing
        self.service.job_lookup = simultaneous
        results = []
        def worker():
            try:
                results.append(self.service.sign(self.digest, challenge['nonce'], token))
            except witness.WitnessDenied:
                results.append(None)
        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
            self.assertFalse(thread.is_alive())
        self.assertEqual(sum(result is not None for result in results), 1)
        self.assertEqual(len(self.sign_calls), 1)

    def test_attempt_listing_must_be_complete_unique_and_exact(self):
        variants = [[], [{**self.job(), 'id': 67}], [{**self.job(), 'run_attempt': 1}],
                    [{**self.job(), 'check_run_url': 'https://api.github.com/repos/fixture/repo/check-runs/78'}],
                    [{**self.job(), 'status': 'completed', 'conclusion': 'success'}],
                    [self.job(), self.job()]]
        for jobs in variants:
            with self.subTest(jobs=jobs):
                self.setUp()
                self.jobs = jobs
                challenge, token = self.start()
                with self.assertRaises(witness.WitnessDenied):
                    self.service.sign(self.digest, challenge['nonce'], token)
                self.assertEqual(self.sign_calls, [])
        self.setUp()
        self.complete = False
        challenge, token = self.start()
        with self.assertRaises(witness.WitnessDenied):
            self.service.sign(self.digest, challenge['nonce'], token)

    def test_exact_run_attempt_metadata_is_independently_verified(self):
        variants = [('id', 43), ('run_attempt', 1), ('workflow_id', 24), ('head_sha', 'f' * 40),
                    ('event', 'push'), ('head_branch', 'other'), ('path', '.github/workflows/other.yml'),
                    ('status', 'completed'), ('conclusion', 'success'),
                    ('repository', {'id': 9, 'full_name': 'fixture/repo'}),
                    ('head_repository', {'id': 8, 'full_name': 'attacker/repo'})]
        for key, value in variants:
            with self.subTest(key=key):
                self.setUp()
                self.run_data[key] = value
                challenge, token = self.start()
                with self.assertRaises(witness.WitnessDenied):
                    self.service.sign(self.digest, challenge['nonce'], token)
                self.assertEqual(self.sign_calls, [])

    def test_missing_conclusion_is_not_a_running_job_or_run(self):
        for target in ('job', 'run'):
            with self.subTest(target=target):
                self.setUp()
                if target == 'job':
                    del self.jobs[0]['conclusion']
                else:
                    del self.run_data['conclusion']
                challenge, token = self.start()
                with self.assertRaises(witness.WitnessDenied):
                    self.service.sign(self.digest, challenge['nonce'], token)
                self.assertEqual(self.sign_calls, [])

    def test_sign_failure_consumes_nonce_and_unknown_store_fails_closed(self):
        challenge, token = self.start()
        def fail(_):
            raise OSError('lost signing response')
        self.service.signer = fail
        with self.assertRaises(witness.WitnessDenied):
            self.service.sign(self.digest, challenge['nonce'], token)
        self.service.signer = self.signer
        with self.assertRaises(witness.WitnessDenied):
            self.service.sign(self.digest, challenge['nonce'], token)
        with self.assertRaises(witness.WitnessDenied):
            witness.JobWitness(self.expected, None, self.validator, self.listing, self.signer)
        with self.assertRaises(witness.WitnessDenied):
            witness.OpenSSLEd25519Signer(self.private, self.other_public, key_sha256=self.key_sha256, openssl=self.openssl)

    def test_nonce_expiry_and_ambiguous_consume_fail_closed(self):
        challenge, token = self.start()
        self.now = challenge['expires_at']
        claims = self.claims(challenge['audience'])
        claims.update(iat=self.now - 1, nbf=self.now - 1, exp=self.now + 20)
        with self.assertRaises(witness.WitnessDenied):
            self.service.sign(self.digest, challenge['nonce'], self.token(claims))
        self.assertEqual(self.sign_calls, [])
        self.setUp()
        challenge, token = self.start()
        self.store.consume = lambda *_: None
        with self.assertRaises(witness.WitnessDenied):
            self.service.sign(self.digest, challenge['nonce'], token)
        self.assertEqual(self.sign_calls, [])

    def test_lost_consume_response_remains_consumed(self):
        challenge, token = self.start()
        original = self.store.consume
        def lost(*args):
            self.assertTrue(original(*args))
            raise OSError('response lost after commit')
        self.store.consume = lost
        with self.assertRaises(witness.WitnessDenied):
            self.service.sign(self.digest, challenge['nonce'], token)
        self.store.consume = original
        with self.assertRaises(witness.WitnessDenied):
            self.service.sign(self.digest, challenge['nonce'], token)
        self.assertEqual(self.sign_calls, [])

    def test_expiry_or_clock_rollback_during_job_listing_denies_signing(self):
        for new_time in (110, 99):
            with self.subTest(new_time=new_time):
                self.setUp()
                challenge, token = self.start()
                def slow_listing(expected):
                    self.now = new_time
                    return self.listing(expected)
                self.service.job_lookup = slow_listing
                with self.assertRaises(witness.WitnessDenied):
                    self.service.sign(self.digest, challenge['nonce'], token)
                self.assertEqual(self.sign_calls, [])


if __name__ == '__main__':
    unittest.main()
