import base64
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys
import unittest
from unittest import mock
from types import SimpleNamespace
import warnings
import zipfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))

import github_attempt_reader as attempt_reader
import producer_in_progress as observer
import producer_provenance as producer
import job_witness
import receipt
from dataclasses import asdict
from test_receipt import sample
from test_github_attempt_reader import Transport, WORKFLOW, TOKEN


class ProducerInProgressTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.gh = root / 'gh'
        self.gh.write_bytes(b'synthetic pinned gh bytes')
        self.verifier = (Path(__file__).resolve().parents[2] / 'github-environment-planning'
                         / 'assets/scripts/verify-artifact.py')
        self.job = producer.ProducerJob('owner/repo', 42, 43,
            'owner/repo/.github/workflows/build.yml@refs/heads/main', 'a' * 40,
            'refs/heads/main', 'b' * 40, 'push', 44, 2, 45, 46, 'build')
        self.credential = attempt_reader.ReadCredential(TOKEN, 101, 102, 1000)
        self.transport = Transport(self.job)
        self.reader = attempt_reader.GitHubAttemptReader(self.job, hashlib.sha256(WORKFLOW).hexdigest(),
            self.credential, state='in_progress', verify_credential=lambda *_: True,
            clock=lambda: 100, transport=self.transport)
        self.body = b'synthetic candidate bundle'
        self.archive = self.zip_bytes([('lambda.zip', self.body)])
        self.archive_sha = hashlib.sha256(self.archive).hexdigest()
        predicate = {'repository': 'owner/repo', 'repository_id': '42', 'producer_workflow_id': '43',
                     'producer_run_id': '44', 'producer_attempt': '2', 'source_sha': 'c' * 40,
                     'artifact_id': '99', 'archive_sha256': 'sha256:' + self.archive_sha}
        self.statement = {'predicateType': 'https://example.invalid/predicate/v1', 'predicate': predicate,
                          'subject': [{'name': 'lambda.zip', 'digest': {'sha256': hashlib.sha256(self.body).hexdigest()}}]}
        self.entry = self.make_entry(self.statement)
        helper = observer._helper(str(self.verifier))
        identity = helper.attestation_identity(self.entry)['digest']
        self.policy = producer.Policy(self.job, 'c' * 40, 99, self.archive_sha, 'lambda.zip',
            hashlib.sha256(self.body).hexdigest(), identity, 'owner/repo/.github/workflows/build.yml',
            'a' * 40, 'https://example.invalid/predicate/v1', str(self.verifier),
            hashlib.sha256(self.verifier.read_bytes()).hexdigest(), str(self.gh),
            hashlib.sha256(self.gh.read_bytes()).hexdigest(), '/tmp/unused-test-key', '1' * 64)
        self.artifact = {'id': 99, 'expired': False, 'workflow_run': {'id': 44},
                         'digest': 'sha256:' + self.archive_sha, 'size_in_bytes': len(self.archive)}
        self.graph_calls = []
        self.commands = []
        self.evidence = json.dumps([self.entry]).encode()

    @staticmethod
    def zip_bytes(entries):
        raw = io.BytesIO()
        with warnings.catch_warnings(), zipfile.ZipFile(raw, 'w') as package:
            warnings.simplefilter('ignore', UserWarning)
            for name, data in entries:
                package.writestr(name, data)
        return raw.getvalue()

    def make_entry(self, statement):
        b64 = lambda data: base64.b64encode(data).decode('ascii')
        return {'attestation': {'bundle': {'mediaType': 'application/vnd.dev.sigstore.bundle.v0.3+json',
            'dsseEnvelope': {'payloadType': 'application/vnd.in-toto+json',
                'payload': b64(json.dumps(statement, sort_keys=True, separators=(',', ':')).encode()),
                'signatures': [{'sig': b64(b'synthetic-signature')}]},
            'verificationMaterial': {'certificate': {'rawBytes': b64(b'synthetic-certificate')}}}},
            'verificationResult': {'signature': {'certificate': {'runInvocationURI':
                'https://github.com/owner/repo/actions/runs/44/attempts/2',
                'sourceRepositoryIdentifier': '42', 'sourceRepositoryURI': 'https://github.com/owner/repo',
                'sourceRepositoryDigest': 'b' * 40, 'sourceRepositoryRef': 'refs/heads/main',
                'buildTrigger': 'push'}}, 'statement': statement}}

    def graph(self, policy, observation, digest):
        self.graph_calls.append((policy, observation, digest))
        return True

    def cli(self, argv, env, cwd, limit, timeout):
        self.commands.append(argv)
        self.assertEqual(env['GH_TOKEN'], TOKEN)
        self.assertNotIn('HTTPS_PROXY', env)
        self.assertNotIn('http_proxy', env)
        if argv[1:] == ['--version']:
            return b'gh version 2.102.0 (2026-01-01)\n'
        if argv[1:6] == ['api', '--hostname', 'github.com', '--method', 'GET']:
            if argv[-1].endswith('/zip'):
                return self.archive
            return json.dumps(self.artifact).encode()
        self.assertEqual(argv[1:3], ['attestation', 'verify'])
        self.assertEqual(Path(argv[3]).read_bytes(), self.body)
        self.assertEqual(argv[4:], ['--repo', 'owner/repo', '--hostname', 'github.com',
            '--signer-workflow', 'owner/repo/.github/workflows/build.yml', '--signer-digest', 'a' * 40,
            '--predicate-type', 'https://example.invalid/predicate/v1', '--format', 'json'])
        return self.evidence

    def run_observer(self):
        service = observer.InProgressArtifactVerifier(self.policy, self.reader, self.credential, self.graph)
        observation = self.reader.lookup(self.job)
        with mock.patch.object(observer, '_run_bounded', side_effect=self.cli):
            return service(self.policy, observation, producer.evidence_digest(self.policy))

    def test_pinned_synthetic_artifact_and_attestation_bytes(self):
        self.assertTrue(self.run_observer())
        self.assertEqual(len(self.commands), 4)
        self.assertEqual(len(self.graph_calls), 3)
        self.assertNotIn(TOKEN, repr(self.reader))

    def test_completed_provenance_runs_shared_bounded_artifact_core(self):
        openssl = '/opt/homebrew/bin/openssl' if Path('/opt/homebrew/bin/openssl').exists() else shutil.which('openssl')
        if not openssl:
            self.skipTest('OpenSSL unavailable')
        root = Path(self.temp.name)
        private, public = root / 'private.pem', root / 'public.pem'
        subprocess.run([openssl, 'genpkey', '-algorithm', 'ED25519', '-out', str(private)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run([openssl, 'pkey', '-in', str(private), '-pubout', '-out', str(public)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        der = subprocess.check_output([openssl, 'pkey', '-pubin', '-in', str(public), '-outform', 'DER'])
        key_pin = hashlib.sha256(der).hexdigest()
        policy = replace(self.policy, witness_public_key=str(public), witness_key_sha256=key_pin)
        signer = job_witness.OpenSSLEd25519Signer(str(private), str(public), key_sha256=key_pin, openssl=openssl)
        payload = {'type': producer.TYPE, 'version': 1, 'evidence_digest': producer.evidence_digest(policy),
                   'identity': asdict(self.job), 'nonce': 'd' * 64, 'issued_at': 100}
        envelope = {'payload': payload, 'signature': base64.b64encode(
            signer(job_witness._canonical(payload))).decode('ascii')}
        record = sample('candidate')
        record.update(repository_id=42, base_repository_id=42, head_repository_id=42,
                      final_head_sha=policy.source_sha, source_sha=policy.source_sha,
                      serving_revision=policy.source_sha, producer_workflow_id=43,
                      producer_job_id=45, producer_check_run_id=46, producer_run_id=44,
                      producer_attempt=2, producer_run_sha='b' * 40, producer_workflow_sha='a' * 40,
                      artifact_id=99, archive_sha256=self.archive_sha, bundle_path='lambda.zip',
                      bundle_sha256=policy.bundle_sha256, attestation_digest=policy.attestation_digest)
        completed = attempt_reader.GitHubAttemptReader(self.job, hashlib.sha256(WORKFLOW).hexdigest(),
            self.credential, state='completed_success', verify_credential=lambda *_: True,
            clock=lambda: 100, transport=Transport(self.job, state='completed_success'))
        with mock.patch.object(observer, '_run_bounded', side_effect=self.cli):
            self.assertTrue(producer.verify_provenance(receipt.encode_receipt(record), policy, envelope,
                reader=completed, credential=self.credential, verify_execution_graph=self.graph, openssl=openssl))
        self.assertEqual(len(self.commands), 4)
        self.assertEqual(len(self.graph_calls), 2)

    def test_drift_wrong_attempt_and_graph_denial(self):
        def later(path, query, value, transport):
            if path.endswith('/actions/runs/44') and transport.current_reads >= 5:
                value['run_attempt'] = 3
            return value
        self.transport.mutate = later
        with self.assertRaises(observer.InProgressDenied): self.run_observer()
        self.transport.mutate = None
        self.graph = lambda *_: False
        with self.assertRaises(observer.InProgressDenied): self.run_observer()

    def test_artifact_and_statement_substitutions_deny(self):
        for field, value in (('id', 98), ('expired', True), ('workflow_run', {'id': 45}),
                             ('digest', 'sha256:' + '0' * 64), ('size_in_bytes', 0)):
            original = self.artifact[field]
            self.artifact[field] = value
            with self.subTest(field=field), self.assertRaises(observer.InProgressDenied): self.run_observer()
            self.artifact[field] = original
        for field, value in (('producer_attempt', '1'), ('artifact_id', '100'), ('source_sha', 'd' * 40)):
            statement = json.loads(json.dumps(self.statement))
            statement['predicate'][field] = value
            self.evidence = json.dumps([self.make_entry(statement)]).encode()
            with self.subTest(field=field), self.assertRaises(observer.InProgressDenied): self.run_observer()
        self.evidence = json.dumps([self.entry, self.entry]).encode()
        with self.assertRaises(observer.InProgressDenied): self.run_observer()

    def test_duplicate_zip_names_and_oversized_bundle_deny(self):
        duplicate = self.zip_bytes([('lambda.zip', b'a'), ('lambda.zip', b'b')])
        with self.assertRaises(observer.InProgressDenied): observer._bundle(duplicate, 'lambda.zip')
        with mock.patch.object(observer, 'MAX_BUNDLE', 2):
            with self.assertRaises(observer.InProgressDenied): observer._bundle(self.archive, 'lambda.zip')

    def test_compressed_bundle_limit_is_independent_of_archive_size(self):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, 'w', compression=zipfile.ZIP_DEFLATED) as package:
            package.writestr('lambda.zip', b'x' * 8192)
        archive = raw.getvalue()
        self.assertLess(len(archive), 1024)
        with mock.patch.object(observer, 'MAX_BUNDLE', 1024):
            with self.assertRaises(observer.InProgressDenied):
                observer._bundle(archive, 'lambda.zip')

    def test_credential_binding_and_completed_reader_are_rejected(self):
        with self.assertRaises(observer.InProgressDenied):
            observer.InProgressArtifactVerifier(self.policy, self.reader, replace(self.credential), self.graph)
        complete = attempt_reader.GitHubAttemptReader(self.job, hashlib.sha256(WORKFLOW).hexdigest(),
            self.credential, state='completed_success', verify_credential=lambda *_: True,
            clock=lambda: 100, transport=Transport(self.job, state='completed_success'))
        with self.assertRaises(observer.InProgressDenied):
            observer.InProgressArtifactVerifier(self.policy, complete, self.credential, self.graph)

    def test_bool_policy_cannot_equal_numeric_pin(self):
        one_job = replace(self.job, run_attempt=1)
        one_policy = replace(self.policy, expected_job=one_job)
        reader = attempt_reader.GitHubAttemptReader(one_job, hashlib.sha256(WORKFLOW).hexdigest(),
            self.credential, state='in_progress', verify_credential=lambda *_: True,
            clock=lambda: 100, transport=Transport(one_job))
        service = observer.InProgressArtifactVerifier(one_policy, reader, self.credential, self.graph)
        observation = reader.lookup(one_job)
        bad = replace(one_policy, expected_job=replace(one_job, run_attempt=True))
        with self.assertRaises(observer.InProgressDenied):
            service(bad, observation, producer.evidence_digest(one_policy))

    def test_prior_verified_attestation_bytes_when_available(self):
        fixture = Path('/private/tmp/issue868-optin-verified-46707242180')
        if not fixture.is_dir():
            self.skipTest('Prior user-verified disposable fixture output unavailable')
        record = json.loads((fixture / 'artifact-record.json').read_text())
        identity = json.loads((fixture / 'attestation-identity.json').read_text())
        entry = json.loads((fixture / 'verified-attestation.json').read_text())
        cert = entry['verificationResult']['signature']['certificate']
        statement = entry['verificationResult']['statement']
        bundle = (fixture / 'bundle').read_bytes()
        job = replace(self.job, repository=record['repository'], repository_id=int(record['repository_id']),
                      workflow_id=int(record['producer_workflow_id']), run_id=int(record['producer_run_id']),
                      run_attempt=int(record['producer_attempt']), sha=cert['sourceRepositoryDigest'],
                      ref=cert['sourceRepositoryRef'], event_name='workflow_dispatch')
        policy = replace(self.policy, expected_job=job, source_sha=record['source_sha'],
                         artifact_id=int(record['artifact_id']), archive_sha256=record['archive_sha256'][7:],
                         bundle_sha256=record['bundle_sha256'], attestation_digest=identity['digest'],
                         predicate_type=statement['predicateType'])
        observer._verified_attestation(policy, bundle, json.dumps([entry]).encode(), observer._helper(str(self.verifier)))

    def test_shipped_completed_verifier_still_rejects_running_attempt(self):
        helper = observer._helper(str(self.verifier))
        paths = []
        def api(path):
            paths.append(path)
            if path == 'repos/owner/repo':
                return {'id': 42, 'full_name': 'owner/repo'}
            return {'id': 44, 'run_attempt': 2, 'workflow_id': 43,
                    'status': 'in_progress', 'conclusion': None}
        helper.api = api
        helper.require_safe_gh_version = lambda: None
        with tempfile.TemporaryDirectory() as root:
            args = SimpleNamespace(output_dir=root, repo='owner/repo', repository_id='42',
                run='44', attempt='2', artifact='99', workflow_id='43', source_sha='c' * 40,
                signer_digest='a' * 40, signer_workflow='owner/repo/.github/workflows/build.yml',
                bundle_path='lambda.zip', predicate_type='https://example.invalid/predicate/v1')
            with self.assertRaises(helper.VerificationError):
                helper.verify(args)
        self.assertEqual(paths, ['repos/owner/repo', 'repos/owner/repo/actions/runs/44/attempts/2'])

    def test_callback_failure_is_redacted_without_exception_context(self):
        def leaking(*_):
            raise ValueError('synthetic-credential-marker')
        self.graph = leaking
        try:
            self.run_observer()
        except observer.InProgressDenied as exc:
            self.assertNotIn('synthetic-credential-marker', str(exc))
            self.assertIsNone(exc.__context__)
            self.assertIsNone(exc.__cause__)
        else:
            self.fail('Observer unexpectedly accepted a failing graph control')

    def test_cli_output_limit_and_timeout_are_enforced(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(observer.InProgressDenied):
                observer._run_bounded(['/usr/bin/python3', '-c', 'print("x" * 1024)'], {}, root, 10, 2)
            with self.assertRaises(observer.InProgressDenied):
                observer._run_bounded(['/usr/bin/python3', '-c', 'import time; time.sleep(2)'], {}, root, 100, 0.1)


if __name__ == '__main__':
    unittest.main()
