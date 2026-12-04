import importlib.util
import base64
import copy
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
        self.run = {'id': 10, 'run_attempt': 2, 'workflow_id': 40, 'status': 'completed', 'conclusion': 'success', 'event': 'push', 'head_sha': 'c' * 40}
        self.artifact = {'id': 30, 'workflow_run': {'id': 10}, 'expired': False, 'digest': self.archive_digest}
        self.predicate = {'repository': 'org/repo', 'repository_id': '99', 'producer_workflow_id': '40', 'producer_run_id': '10',
                          'producer_attempt': '2', 'source_sha': 'a' * 40, 'artifact_id': '30',
                          'archive_sha256': self.archive_digest}
        self.certificate = {'runInvocationURI': 'https://github.com/org/repo/actions/runs/10/attempts/2',
                            'sourceRepositoryIdentifier': '99', 'sourceRepositoryURI': 'https://github.com/org/repo',
                            'sourceRepositoryDigest': 'c' * 40}
        self.pr = {'id': 50, 'number': 5, 'state': 'open', 'mergeable': True, 'merge_commit_sha': 'd' * 40,
                   'head': {'ref': 'feature', 'sha': 'c' * 40, 'repo': {'id': 99}},
                   'base': {'ref': 'main', 'sha': 'e' * 40, 'repo': {'id': 99}}}
        self.ref = {'ref': 'refs/pull/5/merge', 'object': {'type': 'commit', 'sha': 'd' * 40}}
        self.commit = {'sha': 'd' * 40, 'parents': [{'sha': 'e' * 40}, {'sha': 'c' * 40}]}

    def response(self, *arguments):
        if arguments == ('--version',):
            return b'gh version 2.102.0 (2026-09-30)\n'
        if arguments[0] == 'attestation':
            self.assertIn('--signer-workflow', arguments)
            self.assertIn('--signer-digest', arguments)
            statement = {'predicateType': self.args.predicate_type, 'predicate': self.predicate,
                         'subject': [{'digest': {'sha256': module.digest(b'verified bytes')}}]}
            encoded = lambda value: base64.b64encode(value).decode('ascii')
            signed_bundle = {'mediaType': 'application/vnd.dev.sigstore.bundle.v0.3+json',
                             'verificationMaterial': {'certificate': {'rawBytes': encoded(b'fixture cert')}},
                             'dsseEnvelope': {'payloadType': 'application/vnd.in-toto+json',
                                              'payload': encoded(json.dumps(statement).encode()),
                                              'signatures': [{'sig': encoded(b'fixture signature')}]}}
            return json.dumps([{'attestation': {'bundle': signed_bundle},
                                'verificationResult': {'signature': {'certificate': self.certificate},
                                                       'statement': statement}}]).encode()
        if arguments[-1].endswith('/zip'):
            return self.archive
        if arguments[-1] == 'repos/org/repo':
            return json.dumps({'id': 99, 'full_name': 'org/repo'}).encode()
        if arguments[-1] == 'repos/org/repo/pulls/5':
            return json.dumps(self.pr).encode()
        if arguments[-1] == 'repos/org/repo/git/ref/pull/5/merge':
            return json.dumps(self.ref).encode()
        if arguments[-1] == 'repos/org/repo/git/commits/' + 'd' * 40:
            return json.dumps(self.commit).encode()
        if '/attempts/' in arguments[-1]:
            return json.dumps(self.run).encode()
        return json.dumps(self.artifact).encode()

    def verify(self):
        with patch.object(module, 'gh', side_effect=self.response):
            module.verify(self.args)

    def prepare_pr(self):
        self.args.pull_request = '5'
        self.run['event'] = 'pull_request'
        self.run['pull_requests'] = [{key: self.pr[key] for key in ('id', 'number', 'head', 'base')}]
        # Snapshot independently, so PR mutation does not mutate the run association.
        self.run['pull_requests'] = json.loads(json.dumps(self.run['pull_requests']))
        self.certificate['sourceRepositoryDigest'] = 'd' * 40

    def test_pr_merge_is_bound_separately_from_signed_source(self):
        self.prepare_pr()
        self.verify()
        self.args.source_sha = 'c' * 40
        with self.assertRaises(module.VerificationError):
            self.verify()
        self.assertFalse((Path(self.temp.name) / 'bundle').exists())

    def test_pr_requires_matching_current_snapshot_and_merge(self):
        cases = [
            ('missing authorization', lambda: delattr(self.args, 'pull_request')),
            ('wrong authorization', lambda: setattr(self.args, 'pull_request', '6')),
            ('missing association', lambda: self.run.update(pull_requests=[])),
            ('ambiguous association', lambda: self.run['pull_requests'].append(self.run['pull_requests'][0])),
            ('closed', lambda: self.pr.update(state='closed')),
            ('unknown mergeability', lambda: self.pr.update(mergeable=None)),
            ('changed head', lambda: self.pr['head'].update(sha='f' * 40)),
            ('changed base', lambda: self.pr['base'].update(sha='f' * 40)),
            ('changed repo', lambda: self.pr['base']['repo'].update(id=100)),
            ('changed ref', lambda: self.ref['object'].update(sha='f' * 40)),
            ('changed parents', lambda: self.commit['parents'].reverse()),
            ('wrong certificate', lambda: self.certificate.update(sourceRepositoryDigest='c' * 40)),
        ]
        for name, change in cases:
            with self.subTest(name=name):
                self.setUp()
                self.prepare_pr()
                change()
                with self.assertRaises(module.VerificationError):
                    self.verify()

    def test_rejects_unsupported_events(self):
        for event in ('workflow_run', None):
            with self.subTest(event=event):
                self.run['event'] = event
                with self.assertRaises(module.VerificationError):
                    self.verify()

    def test_dispatch_requires_reviewed_branch_and_matching_certificate(self):
        self.run.update(event='workflow_dispatch', head_branch='trusted/build')
        self.args.producer_ref = 'refs/heads/trusted/build'
        self.certificate.update(buildTrigger='workflow_dispatch', sourceRepositoryRef=self.args.producer_ref)
        self.verify()
        cases = [
            ('missing reviewed ref', lambda: delattr(self.args, 'producer_ref')),
            ('tag ref', lambda: setattr(self.args, 'producer_ref', 'refs/tags/trusted/build')),
            ('malformed ref', lambda: setattr(self.args, 'producer_ref', 'refs/heads/trusted/../other')),
            ('different branch', lambda: self.run.update(head_branch='other')),
            ('certificate tag', lambda: self.certificate.update(sourceRepositoryRef='refs/tags/trusted/build')),
            ('certificate branch', lambda: self.certificate.update(sourceRepositoryRef='refs/heads/other')),
            ('certificate trigger', lambda: self.certificate.update(buildTrigger='push')),
            ('certificate source', lambda: self.certificate.update(sourceRepositoryDigest='d' * 40)),
            ('authorized source', lambda: setattr(self.args, 'source_sha', 'd' * 40)),
        ]
        for name, change in cases:
            with self.subTest(name=name):
                self.setUp()
                self.run.update(event='workflow_dispatch', head_branch='trusted/build')
                self.args.producer_ref = 'refs/heads/trusted/build'
                self.certificate.update(buildTrigger='workflow_dispatch', sourceRepositoryRef=self.args.producer_ref)
                change()
                with self.assertRaises(module.VerificationError):
                    self.verify()
                self.assertFalse((Path(self.temp.name) / 'artifact-record.json').exists())

    def test_dispatch_ref_cannot_be_silently_used_for_push(self):
        self.args.producer_ref = 'refs/heads/trusted/build'
        with self.assertRaises(module.VerificationError):
            self.verify()

    def test_pr_changed_during_verification_is_rejected(self):
        self.prepare_pr()
        calls = 0
        def changing(*arguments):
            nonlocal calls
            if arguments[-1] == 'repos/org/repo/pulls/5':
                calls += 1
                if calls == 2:
                    self.pr['head']['sha'] = 'f' * 40
            return self.response(*arguments)
        with patch.object(module, 'gh', side_effect=changing):
            with self.assertRaises(module.VerificationError):
                module.verify(self.args)
        self.assertFalse((Path(self.temp.name) / 'bundle').exists())

    def test_attempt_and_merge_changes_during_verification_clear_evidence(self):
        cases = [
            ('attempt', 'repos/org/repo/actions/runs/10/attempts/2',
             lambda: self.run.update(conclusion='failure'), 'Producer attempt or PR changed'),
            ('merge ref', 'repos/org/repo/git/ref/pull/5/merge',
             lambda: self.ref['object'].update(sha='f' * 40), 'Current PR merge ref mismatch'),
            ('merge parents', 'repos/org/repo/git/commits/' + 'd' * 40,
             lambda: self.commit['parents'].reverse(), 'Current PR merge parents mismatch'),
        ]
        for name, endpoint, change, error in cases:
            with self.subTest(name=name):
                self.setUp()
                self.prepare_pr()
                self.verify()  # Seed previous output to verify that failure clears it.
                calls = 0

                def changing(*arguments):
                    nonlocal calls
                    if arguments[-1] == endpoint:
                        calls += 1
                        if calls == 2:
                            change()
                    return self.response(*arguments)

                with patch.object(module, 'gh', side_effect=changing):
                    with self.assertRaisesRegex(module.VerificationError, error):
                        module.verify(self.args)
                self.assertEqual(calls, 2)
                for output in ('bundle', 'verified-attestation.json', 'attestation-identity.json', 'artifact-record.json'):
                    self.assertFalse((Path(self.temp.name) / output).exists())

    def test_verifies_separate_archive_and_bundle_and_pinned_signer(self):
        self.verify()
        self.assertEqual((Path(self.temp.name) / 'bundle').read_bytes(), b'verified bytes')
        record = json.loads((Path(self.temp.name) / 'artifact-record.json').read_text())
        self.assertEqual(record['bundle_sha256'], module.digest(b'verified bytes'))
        self.assertNotEqual(record['archive_sha256'], 'sha256:' + record['bundle_sha256'])

    def test_versioned_attestation_identity_has_stable_binary_framing(self):
        entry = {'attestation': {'bundle': {
            'mediaType': 'application/vnd.dev.sigstore.bundle.v0.3+json',
            'verificationMaterial': {'certificate': {'rawBytes': 'Y2VydA=='}},
            'dsseEnvelope': {'payloadType': 'application/vnd.in-toto+json',
                             'payload': 'eyJvayI6dHJ1ZX0=', 'signatures': [{'sig': 'c2ln'}]}}},
                 'verificationResult': {'statement': {'ok': True},
                                        'verifiedTimestamps': [{'timestamp': '2026-11-30T20:00:00-05:00'}]}}
        identity = module.attestation_identity(entry)
        self.assertEqual(identity, {'scheme': 'dsse-cert-sha256-v1',
                                    'digest': 'sha256:1859e676d7e4ff9c2fedda2adb96664368c001887af2063da6e9ec9a136cecad'})
        entry['verificationResult']['verifiedTimestamps'][0]['timestamp'] = '2026-12-01T01:00:00Z'
        entry['attestation']['bundle_url'] = 'https://example.invalid/changed-ephemeral-url'
        self.assertEqual(module.attestation_identity(entry), identity)
        for part, value in (('sig', 'bmV3'), ('rawBytes', 'bmV3')):
            changed = copy.deepcopy(entry)
            bundle = changed['attestation']['bundle']
            target = bundle['dsseEnvelope']['signatures'][0] if part == 'sig' else bundle['verificationMaterial']['certificate']
            target[part] = value
            self.assertNotEqual(module.attestation_identity(changed), identity)

    def test_attestation_identity_rejects_ambiguous_or_inconsistent_material(self):
        entry = json.loads(self.response('attestation', 'verify', '--signer-workflow', '--signer-digest'))[0]
        for kind in ('multiple signatures', 'wrong payload', 'bad base64', 'empty certificate',
                     'unsupported bundle', 'duplicate payload key'):
            with self.subTest(kind=kind):
                changed = copy.deepcopy(entry)
                bundle = changed['attestation']['bundle']
                envelope = bundle['dsseEnvelope']
                if kind == 'multiple signatures':
                    envelope['signatures'].append({'sig': 'c2ln'})
                elif kind == 'wrong payload':
                    envelope['payload'] = base64.b64encode(b'{"unexpected":true}').decode()
                elif kind == 'bad base64':
                    envelope['signatures'][0]['sig'] = '%%%'
                elif kind == 'empty certificate':
                    bundle['verificationMaterial']['certificate']['rawBytes'] = ''
                elif kind == 'unsupported bundle':
                    bundle['mediaType'] = 'application/vnd.dev.sigstore.bundle.v0.2+json'
                else:
                    envelope['payload'] = base64.b64encode(b'{"ok":true,"ok":false}').decode()
                with self.assertRaises(module.VerificationError):
                    module.attestation_identity(changed)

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
        for name in ('bundle', 'verified-attestation.json', 'attestation-identity.json', 'artifact-record.json'):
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
