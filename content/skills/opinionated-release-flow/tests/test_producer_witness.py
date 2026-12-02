import copy
from dataclasses import replace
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

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'assets/release'),
                str(ROOT.parent / 'github-environment-planning/assets/release-protection')]
import job_witness
import oidc_validator
import producer_provenance as provenance
import producer_witness as witness
from test_job_witness import FakeDurableStore, b64, compact
from test_receipt import sample
import receipt


class Store(FakeDurableStore):
    def reserve(self, nonce, binding, expires_at):
        with self.lock:
            if nonce in self.entries or any(item[0] == binding for item in self.entries.values()):
                return False
            self.entries[nonce] = (binding, expires_at)
            return True

    def check_consumed(self, nonce, binding, now):
        with self.lock:
            value = self.entries.get(nonce)
            return bool(value and len(value) == 3 and value[0] == binding
                        and value[2] == 'consumed' and now < value[1])


class ProducerWitnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.openssl = '/opt/homebrew/bin/openssl' if Path('/opt/homebrew/bin/openssl').exists() else shutil.which('openssl')
        if not cls.openssl:
            raise unittest.SkipTest('OpenSSL unavailable')
        cls.private = str(Path(cls.tmp.name) / 'private.pem')
        cls.public = str(Path(cls.tmp.name) / 'public.pem')
        cls.oidc_private = str(Path(cls.tmp.name) / 'oidc.pem')
        subprocess.run([cls.openssl, 'genpkey', '-algorithm', 'ED25519', '-out', cls.private],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run([cls.openssl, 'pkey', '-in', cls.private, '-pubout', '-out', cls.public],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        der = subprocess.check_output([cls.openssl, 'pkey', '-pubin', '-in', cls.public, '-outform', 'DER'])
        cls.key = hashlib.sha256(der).hexdigest()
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
        self.expected = provenance.ProducerJob(
            repository='fixture/repo', repository_id=100, workflow_id=11,
            workflow_ref='fixture/repo/.github/workflows/build.yml@refs/heads/main',
            workflow_sha='8' * 40, ref='refs/heads/main', sha='7' * 40,
            event_name='workflow_dispatch', run_id=14, run_attempt=2,
            job_id=12, check_run_id=13, job_name='attest')
        self.bundle = b'synthetic producer bundle'
        self.policy = provenance.Policy(self.expected, 'a' * 40, 25, 'c' * 64,
            'dist/build-bundle.tar', hashlib.sha256(self.bundle).hexdigest(), 'sha256:' + 'e' * 64,
            'fixture/repo/.github/workflows/build.yml', '8' * 40, 'https://example.invalid/predicate/v1',
            '/tmp/fixture-verifier.py', '1' * 64, '/tmp/fixture-gh', '2' * 64, self.public, self.key)
        self.store = Store()
        self.real_signer = job_witness.OpenSSLEd25519Signer(self.private, self.public, key_sha256=self.key, openssl=self.openssl)
        self.signatures = []
        self.observations = 0
        self.fail_observation = None
        self.run = {'id': 14, 'run_attempt': 2, 'workflow_id': 11, 'head_sha': '7' * 40,
                    'event': 'workflow_dispatch', 'head_branch': 'main', 'path': '.github/workflows/build.yml',
                    'status': 'in_progress', 'conclusion': None,
                    'repository': {'id': 100, 'full_name': 'fixture/repo'},
                    'head_repository': {'id': 100, 'full_name': 'fixture/repo'}}
        self.job = {'id': 12, 'run_id': 14, 'run_attempt': 2, 'head_sha': '7' * 40,
                    'check_run_url': 'https://api.github.com/repos/fixture/repo/check-runs/13',
                    'name': 'attest', 'status': 'in_progress', 'conclusion': None}
        def sign(payload):
            signature = self.real_signer(payload)
            self.signatures.append(signature)
            return signature
        self.service = witness.ProducerWitness(self.policy, self.store, self.validator, self.lookup, self.graph,
                                                sign, clock=lambda: self.now, nonce_factory=lambda _: 'f' * 64,
                                                openssl=self.openssl)
        self.digest = provenance.evidence_digest(self.policy)

    def validator(self, aud):
        return oidc_validator.GitHubOIDCValidator(aud, fetch_jwks=lambda: self.jwks,
                                                 openssl=self.openssl, clock=lambda: self.now)

    def lookup(self, expected):
        listing = SimpleNamespace(complete=True, run_id=14, attempt=2, total_count=1, jobs=[copy.deepcopy(self.job)])
        return job_witness.AttemptObservation(copy.deepcopy(self.run), listing)

    def graph(self, policy, observation, digest):
        self.observations += 1
        return (self.observations != self.fail_observation and policy == self.policy
                and digest == self.digest)

    def claims(self, aud):
        return {'iss': job_witness.ISSUER, 'aud': aud, 'iat': 90, 'nbf': 90, 'exp': 110,
                'repository': 'fixture/repo', 'repository_id': '100',
                'workflow_ref': self.expected.workflow_ref, 'workflow_sha': '8' * 40,
                'ref': 'refs/heads/main', 'sha': '7' * 40, 'event_name': 'workflow_dispatch',
                'run_id': '14', 'run_attempt': '2', 'check_run_id': '13'}

    def token(self, claims):
        head = b64(compact({'alg': 'RS256', 'kid': 'test-key', 'typ': 'JWT'}))
        signed = (head + '.' + b64(compact(claims))).encode('ascii')
        signature = subprocess.check_output([self.openssl, 'dgst', '-sha256', '-sign', self.oidc_private],
                                            input=signed, stderr=subprocess.DEVNULL)
        return signed.decode() + '.' + b64(signature)

    def start(self):
        challenge = self.service.challenge(self.digest)
        return challenge, self.token(self.claims(challenge['audience']))

    def test_real_oidc_and_ed25519_producer_witness(self):
        challenge, token = self.start()
        self.assertTrue(challenge['audience'].startswith(witness.PREFIX))
        self.assertNotEqual(challenge['audience'], job_witness.audience(self.digest, challenge['nonce']))
        envelope = self.service.sign(self.digest, challenge['nonce'], token)
        self.assertEqual(envelope['payload']['type'], provenance.TYPE)
        self.assertTrue(provenance._verify_witness(self.policy, envelope, openssl=self.openssl) is None)
        stage_expected = job_witness.ExpectedJob(**vars(self.expected), environment='stage')
        with self.assertRaises(job_witness.WitnessDenied):
            job_witness.verify_witness(envelope, stage_expected, self.digest, self.public,
                                       key_sha256=self.key, openssl=self.openssl)
        record = sample('candidate')
        record['bundle_sha256'] = self.policy.bundle_sha256
        artifact = {'repository': 'fixture/repo', 'repository_id': '100', 'producer_workflow_id': '11',
                    'producer_run_id': '14', 'producer_attempt': '2', 'source_sha': 'a' * 40,
                    'artifact_id': '25', 'archive_sha256': 'sha256:' + 'c' * 64,
                    'bundle_sha256': self.policy.bundle_sha256}
        outputs = (json.dumps(artifact).encode(), json.dumps({'scheme': 'dsse-cert-sha256-v1',
                   'digest': self.policy.attestation_digest}).encode(), self.bundle)
        def completed(expected):
            run, job = copy.deepcopy(self.run), copy.deepcopy(self.job)
            run.update(status='completed', conclusion='success')
            job.update(status='completed', conclusion='success')
            listing = SimpleNamespace(complete=True, run_id=14, attempt=2, total_count=1, jobs=[job])
            return job_witness.AttemptObservation(run, listing)
        with mock.patch.object(provenance, '_invoke_verifier', return_value=outputs):
            self.assertTrue(provenance.verify_provenance(receipt.encode_receipt(record), self.policy, envelope,
                token='fixture-token', lookup_completed_attempt=completed,
                verify_execution_graph=lambda policy, observation, digest: True, openssl=self.openssl))
        self.assertEqual(self.observations, 3)
        self.assertNotIn(token, repr(envelope))
        with self.assertRaises(witness.ProducerWitnessDenied):
            self.service.sign(self.digest, challenge['nonce'], token)
        self.service.nonce_factory = lambda _: 'a' * 64
        with self.assertRaises(witness.ProducerWitnessDenied):
            self.service.challenge(self.digest)
        self.assertEqual(len(self.signatures), 1)

    def test_wrong_job_attempt_environment_and_stage_audience_are_denied(self):
        cases = [('check_run_id', '14'), ('run_attempt', '1'), ('repository_id', '101'),
                 ('sha', '1' * 40), ('workflow_sha', '2' * 40), ('environment', 'release')]
        for field, value in cases:
            self.setUp()
            challenge = self.service.challenge(self.digest)
            claims = self.claims(challenge['audience'])
            claims[field] = value
            with self.subTest(field=field), self.assertRaises(witness.ProducerWitnessDenied):
                self.service.sign(self.digest, challenge['nonce'], self.token(claims))
            self.assertFalse(self.signatures)
        self.setUp()
        challenge = self.service.challenge(self.digest)
        claims = self.claims(job_witness.audience(self.digest, challenge['nonce']))
        with self.assertRaises(witness.ProducerWitnessDenied):
            self.service.sign(self.digest, challenge['nonce'], self.token(claims))
        self.assertFalse(self.signatures)

    def test_job_and_independent_evidence_must_remain_valid(self):
        for field, value in (('id', 99), ('run_attempt', 1), ('status', 'completed'),
                             ('check_run_url', 'https://api.github.com/repos/fixture/repo/check-runs/99')):
            self.setUp()
            challenge, token = self.start()
            self.job[field] = value
            with self.subTest(field=field), self.assertRaises(witness.ProducerWitnessDenied):
                self.service.sign(self.digest, challenge['nonce'], token)
            self.assertFalse(self.signatures)
        for failure in (1, 2, 3):
            self.setUp()
            challenge, token = self.start()
            self.fail_observation = failure
            with self.subTest(failure=failure), self.assertRaises(witness.ProducerWitnessDenied):
                self.service.sign(self.digest, challenge['nonce'], token)
            self.assertEqual(len(self.signatures), int(failure == 3))
            self.service.nonce_factory = lambda _: 'a' * 64
            with self.assertRaises(witness.ProducerWitnessDenied):
                self.service.challenge(self.digest)

    def test_challenge_expiry_is_checked_after_slow_observation(self):
        for slow_stage in (2, 3):
            self.setUp()
            self.service.ttl = 3
            def graph(policy, observation, digest):
                self.observations += 1
                if self.observations == slow_stage:
                    self.now = 103
                return True
            self.service.verify_graph_and_evidence = graph
            challenge, token = self.start()
            with self.subTest(slow_stage=slow_stage), self.assertRaises(witness.ProducerWitnessDenied):
                self.service.sign(self.digest, challenge['nonce'], token)
            self.assertEqual(len(self.signatures), int(slow_stage == 3))
            self.service.nonce_factory = lambda _: 'a' * 64
            with self.assertRaises(witness.ProducerWitnessDenied):
                self.service.challenge(self.digest)

    def test_signer_failure_permanently_blocks_new_nonce_for_binding(self):
        challenge, token = self.start()
        def fail(_):
            raise RuntimeError('synthetic credential marker')
        self.service.signer = fail
        with self.assertRaises(witness.ProducerWitnessDenied) as context:
            self.service.sign(self.digest, challenge['nonce'], token)
        self.assertNotIn('synthetic credential marker', str(context.exception))
        self.assertIsNone(context.exception.__cause__)
        self.assertIsNone(context.exception.__context__)
        self.service.nonce_factory = lambda _: 'a' * 64
        with self.assertRaises(witness.ProducerWitnessDenied):
            self.service.challenge(self.digest)

    def test_concurrent_distinct_nonce_reservations_allow_one_per_binding(self):
        services = [witness.ProducerWitness(self.policy, self.store, self.validator, self.lookup, self.graph,
                    self.real_signer, clock=lambda: self.now, nonce_factory=lambda _, n=n: n * 64,
                    openssl=self.openssl) for n in ('a', 'b')]
        barrier = threading.Barrier(2)
        results = []
        def reserve(service):
            barrier.wait()
            try:
                service.challenge(self.digest)
                results.append('accepted')
            except witness.ProducerWitnessDenied:
                results.append('denied')
        workers = [threading.Thread(target=reserve, args=(service,)) for service in services]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=5)
        self.assertEqual(sorted(results), ['accepted', 'denied'])

    def test_changed_evidence_and_incomplete_authorities_deny(self):
        with self.assertRaises(witness.ProducerWitnessDenied):
            self.service.challenge('sha256:' + '0' * 64)
        with self.assertRaises(witness.ProducerWitnessDenied):
            witness.ProducerWitness(self.policy, FakeDurableStore(), self.validator, self.lookup,
                                    self.graph, self.real_signer, openssl=self.openssl)
        with self.assertRaises(witness.ProducerWitnessDenied):
            witness.ProducerWitness(self.policy, self.store, self.validator, self.lookup,
                                    None, self.real_signer, openssl=self.openssl)
        with self.assertRaises(witness.ProducerWitnessDenied):
            witness.ProducerWitness(replace(self.policy, signer_digest='3' * 40), self.store,
                                    self.validator, self.lookup, self.graph, self.real_signer,
                                    openssl=self.openssl)


if __name__ == '__main__':
    unittest.main()
