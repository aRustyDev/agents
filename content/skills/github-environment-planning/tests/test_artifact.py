import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
import zipfile

SCRIPT = Path(__file__).resolve().parents[1] / 'assets/scripts/verify-artifact.py'
spec = importlib.util.spec_from_file_location('verify_artifact', SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.args = SimpleNamespace(repo='org/repo', repository_id='99', run='10', attempt='2', artifact='30',
                                    workflow_id='40', source_sha='a' * 40,
                                    signer_workflow='org/repo/.github/workflows/signer.yml',
                                    signer_digest='b' * 40, predicate_type='https://example.org/predicate/v1',
                                    bundle_path='bundle.tar', output_dir=self.temp.name)
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as archive:
            archive.writestr('bundle.tar', b'verified bytes')
        self.archive = stream.getvalue()
        self.archive_digest = 'sha256:' + module.digest(self.archive)
        self.run = {'id': 10, 'run_attempt': 2, 'workflow_id': 40, 'status': 'completed', 'conclusion': 'success', 'head_sha': 'c' * 40}
        self.artifact = {'id': 30, 'workflow_run': {'id': 10}, 'expired': False, 'digest': self.archive_digest}
        self.predicate = {'repository': 'org/repo', 'repository_id': '99', 'producer_workflow_id': '40', 'producer_run_id': '10',
                          'producer_attempt': '2', 'source_sha': 'a' * 40, 'artifact_id': '30',
                          'archive_sha256': self.archive_digest}
        self.certificate = {'runInvocationURI': 'https://github.com/org/repo/actions/runs/10/attempts/2',
                            'sourceRepositoryIdentifier': '99', 'sourceRepositoryURI': 'https://github.com/org/repo',
                            'sourceRepositoryDigest': 'c' * 40}

    def response(self, *arguments):
        if arguments == ('--version',):
            return b'gh version 2.102.0 (2026-09-30)\n'
        if arguments[0] == 'attestation':
            self.assertIn('--signer-workflow', arguments)
            self.assertIn('--signer-digest', arguments)
            return json.dumps([{'verificationResult': {'signature': {'certificate': self.certificate},
                                                      'statement': {'predicateType': self.args.predicate_type,
                                                                    'predicate': self.predicate,
                                                                    'subject': [{'digest': {'sha256': module.digest(b'verified bytes')}}]}}}]).encode()
        if arguments[-1].endswith('/zip'):
            return self.archive
        if arguments[-1] == 'repos/org/repo':
            return json.dumps({'id': 99, 'full_name': 'org/repo'}).encode()
        if '/attempts/' in arguments[-1]:
            return json.dumps(self.run).encode()
        return json.dumps(self.artifact).encode()

    def verify(self):
        with patch.object(module, 'gh', side_effect=self.response):
            module.verify(self.args)

    def test_verifies_separate_archive_and_bundle_and_pinned_signer(self):
        self.verify()
        self.assertEqual((Path(self.temp.name) / 'bundle').read_bytes(), b'verified bytes')
        record = json.loads((Path(self.temp.name) / 'artifact-record.json').read_text())
        self.assertEqual(record['bundle_sha256'], module.digest(b'verified bytes'))
        self.assertNotEqual(record['archive_sha256'], 'sha256:' + record['bundle_sha256'])

    def test_rejects_vulnerable_or_unparseable_cli_before_api_requests(self):
        for version in (b'gh version 2.101.0 (2026-08-01)\n',
                        b'gh version 2.103.0-pre (2026-10-01)\n', b'unexpected\n'):
            with self.subTest(version=version):
                with patch.object(module, 'gh', return_value=version) as command:
                    with self.assertRaises(module.VerificationError):
                        module.verify(self.args)
                    command.assert_called_once_with('--version')

    def test_rejects_prior_attempt_even_for_identical_bytes(self):
        self.predicate['producer_attempt'] = '1'
        with self.assertRaises(module.VerificationError):
            self.verify()

    def test_rejects_wrong_certificate_attempt_repository_and_revision(self):
        for key, value in [('runInvocationURI', 'https://github.com/org/repo/actions/runs/10/attempts/1'),
                           ('sourceRepositoryIdentifier', '100'), ('sourceRepositoryDigest', 'd' * 40)]:
            with self.subTest(key=key):
                original = self.certificate[key]
                self.certificate[key] = value
                with self.assertRaises(module.VerificationError):
                    self.verify()
                self.certificate[key] = original

    def test_failure_removes_previous_success_outputs(self):
        self.verify()
        self.predicate['producer_attempt'] = '1'
        with self.assertRaises(module.VerificationError):
            self.verify()
        for name in ('bundle', 'verified-attestation.json', 'artifact-record.json'):
            self.assertFalse((Path(self.temp.name) / name).exists())

    def test_rejects_failed_or_wrong_workflow_attempt(self):
        for key, value in [('conclusion', 'failure'), ('workflow_id', 41), ('run_attempt', 1)]:
            with self.subTest(key=key):
                original = self.run[key]
                self.run[key] = value
                with self.assertRaises(module.VerificationError):
                    self.verify()
                self.run[key] = original

    def test_rejects_wrong_archive_and_expired_artifact(self):
        self.artifact['digest'] = 'sha256:' + '0' * 64
        with self.assertRaises(module.VerificationError):
            self.verify()
        self.artifact['digest'] = self.archive_digest
        self.artifact['expired'] = True
        with self.assertRaises(module.VerificationError):
            self.verify()

    def test_rejects_unsigned_or_untrusted_signer(self):
        with patch.object(module, 'gh', side_effect=module.VerificationError('signature invalid')):
            with self.assertRaises(module.VerificationError):
                module.verify(self.args)

    def test_rejects_other_repository_or_signer_workflow(self):
        self.args.repository_id = '100'
        with self.assertRaises(module.VerificationError):
            self.verify()
        self.args.repository_id = '99'
        self.args.signer_workflow = 'attacker/repo/.github/workflows/signer.yml'
        with self.assertRaises(module.VerificationError):
            self.verify()

    def test_rejects_wrong_artifact_id_and_duplicate_attestations(self):
        self.predicate['artifact_id'] = '31'
        with self.assertRaises(module.VerificationError):
            self.verify()
        self.predicate['artifact_id'] = '30'
        def duplicate(*args):
            result = self.response(*args)
            if args[0] == 'attestation':
                entry = json.loads(result)[0]
                return json.dumps([entry, entry]).encode()
            return result
        with patch.object(module, 'gh', side_effect=duplicate):
            with self.assertRaises(module.VerificationError):
                module.verify(self.args)


if __name__ == '__main__':
    unittest.main()
