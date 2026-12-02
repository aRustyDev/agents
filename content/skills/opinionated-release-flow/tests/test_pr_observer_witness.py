import copy
from dataclasses import replace
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import traceback
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'assets/release'))
import job_witness
import pr_observer_witness as witness
import test_pr_job_identity as identity_fixtures
import test_producer_witness as producer_fixtures


class PRObserverWitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        identity_fixtures.PRJobIdentityTests.setUpClass()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.openssl = '/opt/homebrew/bin/openssl' if Path('/opt/homebrew/bin/openssl').exists() else shutil.which('openssl')
        if not cls.openssl:
            raise unittest.SkipTest('OpenSSL unavailable')
        cls.private = str(Path(cls.tmp.name) / 'private.pem')
        cls.public = str(Path(cls.tmp.name) / 'public.pem')
        subprocess.run([cls.openssl, 'genpkey', '-algorithm', 'ED25519', '-out', cls.private],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run([cls.openssl, 'pkey', '-in', cls.private, '-pubout', '-out', cls.public],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        der = subprocess.check_output([cls.openssl, 'pkey', '-pubin', '-in', cls.public, '-outform', 'DER'])
        cls.key = hashlib.sha256(der).hexdigest()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
        identity_fixtures.PRJobIdentityTests.tearDownClass()

    def setUp(self):
        self.f = identity_fixtures.PRJobIdentityTests('test_signed_merge_oidc_and_distinct_rest_head_are_checked_twice')
        self.f.setUp()
        self.f.e = replace(self.f.e, binding_digest=witness.projection_digest(self.f.e))
        self.store = producer_fixtures.Store()
        self.actual_signer = job_witness.OpenSSLEd25519Signer(self.private, self.public,
                                                              key_sha256=self.key, openssl=self.openssl)
        self.signed = []
        def signer(data):
            sig = self.actual_signer(data)
            self.signed.append(sig)
            return sig
        self.signer = signer
        self.service = self.make_service()

    def make_service(self, **overrides):
        args = dict(expected=self.f.e, nonce_store=self.store, validator_factory=self.f.validator,
                    lookup=self.f.lookup, read_workflow=lambda *_: self.f.workflow,
                    verify_event_graph=self.f.graph, signer=self.signer, public_key=self.public,
                    key_sha256=self.key, clock=lambda: self.f.now, nonce_factory=lambda _: 'f' * 64,
                    ttl=9, openssl=self.openssl)
        args.update(overrides)
        return witness.PRObserverWitness(**args)

    def start(self):
        challenge = self.service.challenge()
        claims = dict(self.f.claims, aud=challenge['audience'])
        return challenge, self.f.token(claims)

    def test_signed_pr_job_and_projection_round_trip_with_one_time_challenge(self):
        challenge, token = self.start()
        envelope = self.service.sign(challenge['nonce'], token)
        self.assertTrue(witness.verify_witness(envelope, self.f.e, self.public,
                                               key_sha256=self.key, openssl=self.openssl))
        self.assertEqual(envelope['payload']['projection_digest'], self.f.e.binding_digest)
        self.assertNotIn(token, repr(envelope))
        self.assertEqual((self.f.lookups, self.f.graphs, len(self.signed)), (6, 6, 1))
        with self.assertRaises(witness.PRWitnessDenied): self.service.sign(challenge['nonce'], token)
        self.service._nonce_factory = lambda _: 'a' * 64
        with self.assertRaises(witness.PRWitnessDenied): self.service.challenge()

    def test_invalid_projection_pins_key_or_signature_deny(self):
        with self.assertRaises(witness.PRWitnessDenied):
            self.make_service(expected=replace(self.f.e, head_sha='1' * 40))
        with self.assertRaises(witness.PRWitnessDenied): self.make_service(key_sha256='0' * 64)
        challenge, token = self.start()
        envelope = self.service.sign(challenge['nonce'], token)
        for altered in (replace(self.f.e, head_sha='1' * 40), replace(self.f.e, attempt=1)):
            with self.assertRaises(witness.PRWitnessDenied):
                witness.verify_witness(envelope, altered, self.public, key_sha256=self.key, openssl=self.openssl)
        bad = copy.deepcopy(envelope); bad['payload']['issued_at'] += 1
        with self.assertRaises(witness.PRWitnessDenied):
            witness.verify_witness(bad, self.f.e, self.public, key_sha256=self.key, openssl=self.openssl)
        bad = copy.deepcopy(envelope); bad['signature'] = 'A' * 88
        with self.assertRaises(witness.PRWitnessDenied):
            witness.verify_witness(bad, self.f.e, self.public, key_sha256=self.key, openssl=self.openssl)

    def test_wrong_job_attempt_and_expired_token_deny_before_signing(self):
        challenge, token = self.start()
        self.f.run['run_attempt'] = 1
        with self.assertRaises(witness.PRWitnessDenied): self.service.sign(challenge['nonce'], token)
        self.assertEqual(self.signed, [])
        self.service._nonce_factory = lambda _: 'a' * 64
        with self.assertRaises(witness.PRWitnessDenied): self.service.challenge()
        self.setUp(); challenge, token = self.start(); self.f.now = 110
        with self.assertRaises(witness.PRWitnessDenied): self.service.sign(challenge['nonce'], token)
        self.assertEqual(self.signed, [])

    def test_graph_failure_after_consume_quarantines_binding(self):
        calls = []
        def graph(*args):
            calls.append(1)
            return len(calls) < 3
        self.service = self.make_service(verify_event_graph=graph)
        challenge, token = self.start()
        with self.assertRaises(witness.PRWitnessDenied): self.service.sign(challenge['nonce'], token)
        self.assertEqual(self.signed, [])
        self.assertEqual(len(self.store.entries[challenge['nonce']]), 3)
        with self.assertRaises(witness.PRWitnessDenied): self.service.sign(challenge['nonce'], token)
        self.service._nonce_factory = lambda _: 'a' * 64
        with self.assertRaises(witness.PRWitnessDenied): self.service.challenge()

    def test_post_sign_failure_withholds_signature_and_blocks_retry(self):
        calls = []
        def graph(*args):
            calls.append(1)
            return len(calls) < 5
        self.service = self.make_service(verify_event_graph=graph)
        challenge, token = self.start()
        with self.assertRaises(witness.PRWitnessDenied): self.service.sign(challenge['nonce'], token)
        self.assertEqual(len(self.signed), 1)
        with self.assertRaises(witness.PRWitnessDenied): self.service.sign(challenge['nonce'], token)
        self.service._nonce_factory = lambda _: 'a' * 64
        with self.assertRaises(witness.PRWitnessDenied): self.service.challenge()
        self.assertEqual(len(self.signed), 1)

    def test_token_expiry_during_signing_withholds_signature(self):
        def signer(data):
            sig = self.actual_signer(data)
            self.signed.append(sig)
            self.f.now = 110
            return sig
        self.service = self.make_service(signer=signer)
        challenge, token = self.start()
        with self.assertRaises(witness.PRWitnessDenied): self.service.sign(challenge['nonce'], token)
        self.assertEqual(len(self.signed), 1)
        self.f.now = 100
        with self.assertRaises(witness.PRWitnessDenied): self.service.sign(challenge['nonce'], token)

    def test_callback_error_and_mutated_pins_never_release_token_or_signature(self):
        challenge, token = self.start()
        def leaking(*_): raise ValueError('sensitive-token:' + token)
        self.service._graph = leaking
        try:
            self.service.sign(challenge['nonce'], token)
        except witness.PRWitnessDenied as error:
            self.assertNotIn(token, ''.join(traceback.format_exception(type(error), error, error.__traceback__)))
        else:
            self.fail('sensitive callback must deny')
        self.assertEqual(self.signed, [])
        self.setUp()
        def mutate(expected, *_):
            object.__setattr__(expected, 'head_sha', '1' * 40)
            return True
        self.service = self.make_service(verify_event_graph=mutate)
        challenge, token = self.start()
        with self.assertRaises(witness.PRWitnessDenied): self.service.sign(challenge['nonce'], token)
        self.assertEqual(self.signed, [])


if __name__ == '__main__': unittest.main()
