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
from types import SimpleNamespace
import unittest
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'assets/release'))
import job_witness
import producer_provenance as producer
import receipt
from test_receipt import sample


class ProducerProvenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.openssl = '/opt/homebrew/bin/openssl' if Path('/opt/homebrew/bin/openssl').exists() else shutil.which('openssl')
        if not cls.openssl:
            raise unittest.SkipTest('OpenSSL is unavailable')
        cls.private = str(Path(cls.tmp.name) / 'private.pem')
        cls.public = str(Path(cls.tmp.name) / 'public.pem')
        subprocess.run([cls.openssl, 'genpkey', '-algorithm', 'ED25519', '-out', cls.private],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run([cls.openssl, 'pkey', '-in', cls.private, '-pubout', '-out', cls.public],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        der = subprocess.check_output([cls.openssl, 'pkey', '-pubin', '-in', cls.public, '-outform', 'DER'])
        cls.key = hashlib.sha256(der).hexdigest()
        cls.signer = job_witness.OpenSSLEd25519Signer(cls.private, cls.public, key_sha256=cls.key, openssl=cls.openssl)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.record = sample('candidate')
        self.bundle = b'synthetic producer bundle'
        self.record['bundle_sha256'] = hashlib.sha256(self.bundle).hexdigest()
        self.data = receipt.encode_receipt(self.record)
        self.expected = producer.ProducerJob(
            repository='fixture/repo', repository_id=100, workflow_id=11,
            workflow_ref='fixture/repo/.github/workflows/build.yml@refs/heads/main',
            workflow_sha='8' * 40, ref='refs/heads/main', sha='7' * 40,
            event_name='workflow_dispatch', run_id=14, run_attempt=2,
            job_id=12, check_run_id=13, job_name='attest')
        self.policy = producer.Policy(self.expected, self.record['source_sha'], 25, 'c' * 64,
            self.record['bundle_path'], self.record['bundle_sha256'], self.record['attestation_digest'],
            'fixture/repo/.github/workflows/build.yml', '8' * 40, 'https://example.invalid/predicate/v1',
            '/tmp/fixture-verifier.py', '1' * 64, '/tmp/fixture-gh', '2' * 64, self.public, self.key)
        artifact = {'repository': 'fixture/repo', 'repository_id': '100', 'producer_workflow_id': '11',
                    'producer_run_id': '14', 'producer_attempt': '2', 'source_sha': self.record['source_sha'],
                    'artifact_id': '25', 'archive_sha256': 'sha256:' + 'c' * 64,
                    'bundle_sha256': self.record['bundle_sha256']}
        identity = {'scheme': 'dsse-cert-sha256-v1', 'digest': self.record['attestation_digest']}
        self.outputs = (json.dumps(artifact).encode(), json.dumps(identity).encode(), self.bundle)
        self.run = {'id': 14, 'run_attempt': 2, 'workflow_id': 11, 'head_sha': '7' * 40,
                    'event': 'workflow_dispatch', 'head_branch': 'main', 'path': '.github/workflows/build.yml',
                    'status': 'completed', 'conclusion': 'success',
                    'repository': {'id': 100, 'full_name': 'fixture/repo'},
                    'head_repository': {'id': 100, 'full_name': 'fixture/repo'}}
        self.job = {'id': 12, 'run_id': 14, 'run_attempt': 2, 'head_sha': '7' * 40,
                    'check_run_url': 'https://api.github.com/repos/fixture/repo/check-runs/13',
                    'name': 'attest', 'status': 'completed', 'conclusion': 'success'}
        self.envelope = self.sign(self.policy)

    def sign(self, policy):
        payload = {'type': producer.TYPE, 'version': 1, 'evidence_digest': producer.evidence_digest(policy),
                   'identity': asdict(policy.expected_job), 'nonce': 'd' * 64, 'issued_at': 100}
        return {'payload': payload, 'signature': base64.b64encode(
            self.signer(job_witness._canonical(payload))).decode('ascii')}

    def lookup(self, expected):
        listing = SimpleNamespace(complete=True, run_id=14, attempt=2, total_count=1, jobs=[copy.deepcopy(self.job)])
        return job_witness.AttemptObservation(copy.deepcopy(self.run), listing)

    def verify(self, *, data=None, policy=None, envelope=None, graph=None):
        graph = graph or (lambda policy, observation, digest: True)
        return producer.verify_provenance(data or self.data, policy or self.policy, envelope or self.envelope,
                                         token='fixture-token', lookup_completed_attempt=self.lookup,
                                         verify_execution_graph=graph, openssl=self.openssl)

    def test_real_signature_exact_attempt_and_verifier_output(self):
        with mock.patch.object(producer, '_invoke_verifier', return_value=self.outputs) as verifier:
            self.assertTrue(self.verify())
            verifier.assert_called_once_with(self.policy, 'fixture-token')

    def test_receipt_pins_and_output_fields_must_match(self):
        for field, value in (('producer_job_id', 88), ('producer_check_run_id', 99),
                             ('producer_attempt', 3), ('producer_run_sha', '1' * 40),
                             ('producer_workflow_sha', '2' * 40), ('artifact_id', 99),
                             ('archive_sha256', '2' * 64), ('bundle_sha256', '3' * 64),
                             ('attestation_digest', 'sha256:' + '0' * 64)):
            altered = dict(self.record, **{field: value})
            with self.subTest(field=field), mock.patch.object(producer, '_invoke_verifier') as verifier:
                with self.assertRaises(producer.ProducerDenied):
                    self.verify(data=receipt.encode_receipt(altered))
                verifier.assert_not_called()
        for index in range(3):
            altered = list(self.outputs)
            altered[index] = b'wrong'
            with self.subTest(output=index), mock.patch.object(producer, '_invoke_verifier', return_value=tuple(altered)):
                with self.assertRaises(producer.ProducerDenied):
                    self.verify()

    def test_sibling_attempt_and_stage_witness_are_denied(self):
        wrong = replace(self.expected, run_attempt=3)
        altered_policy = replace(self.policy, expected_job=wrong)
        envelopes = [self.sign(altered_policy), copy.deepcopy(self.envelope)]
        envelopes[1]['payload']['type'] = job_witness.WITNESS_TYPE
        for envelope in envelopes:
            with self.subTest(envelope=envelope['payload']['type']), \
                 mock.patch.object(producer, '_invoke_verifier', return_value=self.outputs):
                with self.assertRaises(producer.ProducerDenied):
                    self.verify(envelope=envelope)

    def test_signed_boolean_attempt_cannot_impersonate_integer_attempt(self):
        policy = replace(self.policy, expected_job=replace(self.expected, run_attempt=1))
        payload = {'type': producer.TYPE, 'version': 1, 'evidence_digest': producer.evidence_digest(policy),
                   'identity': asdict(policy.expected_job), 'nonce': 'd' * 64, 'issued_at': 100}
        payload['identity']['run_attempt'] = True
        envelope = {'payload': payload, 'signature': base64.b64encode(
            self.signer(job_witness._canonical(payload))).decode('ascii')}
        with self.assertRaises(producer.ProducerDenied):
            producer._verify_witness(policy, envelope, openssl=self.openssl)

    def test_job_completion_and_separate_graph_are_mandatory(self):
        with mock.patch.object(producer, '_invoke_verifier', return_value=self.outputs):
            self.job['conclusion'] = 'failure'
            with self.assertRaises(producer.ProducerDenied):
                self.verify()
            self.job['conclusion'] = 'success'
            with self.assertRaises(producer.ProducerDenied):
                self.verify(graph=lambda *_: False)
            with self.assertRaises(producer.ProducerDenied):
                self.verify(graph=lambda *_: 1)

    def test_independent_graph_can_deny_sibling_or_secret_access(self):
        observed = []
        def graph(policy, observation, digest):
            observed.append((policy, observation, digest))
            # The separate trusted graph found a sibling issuer or secret-bearing
            # job. A job signature alone cannot prove issuance or isolation.
            return False
        with mock.patch.object(producer, '_invoke_verifier', return_value=self.outputs):
            with self.assertRaises(producer.ProducerDenied):
                self.verify(graph=graph)
        self.assertEqual(observed[0][0], self.policy)
        self.assertEqual(observed[0][2], producer.evidence_digest(self.policy))

    def test_recorded_real_verifier_output_mapping_when_available(self):
        fixture = Path('/private/tmp/issue868-optin-verified-46707242180')
        if not fixture.is_dir():
            self.skipTest('Prior user-verified disposable fixture output unavailable')
        raw = (fixture / 'artifact-record.json').read_bytes()
        identity = (fixture / 'attestation-identity.json').read_bytes()
        bundle = (fixture / 'bundle').read_bytes()
        saved = json.loads(raw)
        job = replace(self.expected, repository=saved['repository'], repository_id=int(saved['repository_id']),
                      workflow_id=int(saved['producer_workflow_id']), run_id=int(saved['producer_run_id']),
                      run_attempt=int(saved['producer_attempt']))
        policy = replace(self.policy, expected_job=job, source_sha=saved['source_sha'],
                         artifact_id=int(saved['artifact_id']), archive_sha256=saved['archive_sha256'][7:],
                         bundle_sha256=saved['bundle_sha256'],
                         attestation_digest=json.loads(identity)['digest'])
        self.assertEqual(producer._verified_artifact(policy, raw, identity, bundle), saved)

    def test_callback_exception_is_redacted_without_chaining(self):
        def leaking(*_):
            raise producer.ProducerDenied('synthetic-credential-marker')
        with mock.patch.object(producer, '_invoke_verifier', return_value=self.outputs):
            for name in ('lookup_completed_attempt', 'verify_execution_graph'):
                options = {'lookup_completed_attempt': self.lookup, 'verify_execution_graph': lambda *_: True}
                options[name] = leaking
                with self.subTest(name=name):
                    try:
                        producer.verify_provenance(self.data, self.policy, self.envelope, token='fixture-token',
                                                   openssl=self.openssl, **options)
                    except producer.ProducerDenied as exc:
                        self.assertNotIn('synthetic-credential-marker', str(exc))
                        self.assertIsNone(exc.__cause__)
                        self.assertIsNone(exc.__context__)
                    else:
                        self.fail('Callback failure unexpectedly accepted')

    def test_pinned_digest_snapshot_rejects_replacement(self):
        with tempfile.TemporaryDirectory() as root:
            source, out = Path(root) / 'source', Path(root) / 'out'
            source.write_bytes(b'original')
            with self.assertRaises(producer.ProducerDenied):
                producer._snapshot(str(source), '0' * 64, str(out))
            out.unlink()
            producer._snapshot(str(source), hashlib.sha256(b'original').hexdigest(), str(out))
            source.write_bytes(b'changed')
            self.assertEqual(out.read_bytes(), b'original')


if __name__ == '__main__':
    unittest.main()
