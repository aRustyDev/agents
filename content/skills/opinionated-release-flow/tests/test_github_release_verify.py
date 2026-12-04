import copy
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release'))
import github_release_verify as verify
import release_pair
import test_github_publisher as publisher_fixtures

TEST_TEMP_ROOT = os.path.realpath(tempfile.gettempdir())


class ReleaseVerificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=TEST_TEMP_ROOT)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.binary = self.root / 'gh'
        self.binary.write_bytes(b'trusted gh fixture')
        self.binary.chmod(0o700)
        self.config = self.root / 'config'
        self.config.mkdir(mode=0o700)
        (self.config / 'config.yml').write_bytes(b'fixture config\n')
        (self.config / 'config.yml').chmod(0o600)
        self.fixture = publisher_fixtures.PublishTests()
        self.fixture.setUp()
        self.fixture.run_publish()
        self.client = self.fixture.api
        self.client.path = '/repos/owner/repo'
        self.client.repository_id = 100
        self.pair = release_pair.VerifiedPair(
            self.fixture.candidate_bytes, self.fixture.squash_bytes,
            tuple(sorted(self.fixture.asset_bytes.items())), self.fixture.squash['inventory_digest'],
            self.fixture.squash['release_notes_digest'], self.fixture.squash['final_head_sha'],
            self.fixture.squash['source_sha'])
        self.policy = verify.VerificationPolicy(
            owner='owner', repo='repo', owner_id=101, repository_id=100, package_id=200,
            release_id=7, tag='v1.2.3',
            tag_object_sha='1' * 40, tagger_name='Fixture', tagger_email='fixture@example.invalid',
            tagger_date='2026-01-01T00:00:00Z', gh_path=str(self.binary),
            gh_sha256=hashlib.sha256(self.binary.read_bytes()).hexdigest(), gh_version='2.102.0',
            gh_config_dir=str(self.config), gh_config_sha256=hashlib.sha256(b'fixture config\n').hexdigest(),
            temp_root=str(self.root))
        purl = 'pkg:github/owner/repo@v1.2.3'
        self.statement = {
            '_type': 'https://in-toto.io/Statement/v1',
            'predicateType': 'https://in-toto.io/attestation/release/v0.2',
            'predicate': {'ownerId': '101', 'purl': purl, 'databaseId': '7', 'packageId': '200',
                          'repository': 'owner/repo', 'repositoryId': '100', 'tag': 'v1.2.3'},
            'subject': [{'uri': purl, 'digest': {'sha1': '1' * 40}}] + [
                {'name': item['name'], 'digest': {'sha256': item['sha256']}}
                for item in self.fixture.squash['asset_inventory']],
        }
        self.output = {'attestation': {'bundle': {'sig': 'fixture'}},
                       'verificationResult': {
                           'mediaType': 'application/vnd.dev.sigstore.verificationresult+json;version=0.1',
                           'signature': {'certificate': {'subjectAlternativeName': 'fixture'}},
                           'verifiedTimestamps': [{'timestamp': 'fixture'}], 'statement': self.statement}}
        self.calls = []

    def execute(self, argv, *, env, cwd):
        self.calls.append((list(argv), dict(env), cwd))
        if argv[1:] == ['--version']:
            return b'gh version 2.102.0 (2026-09-30)\nhttps://github.com/cli/cli/releases/tag/v2.102.0\n', b''
        self.assertEqual(env['GH_HOST'], 'github.com')
        self.assertEqual(env['GH_CONFIG_DIR'], str(self.config))
        self.assertNotIn('HOME', env)
        for key in ('HTTPS_PROXY', 'HTTP_PROXY', 'ALL_PROXY', 'GH_REPO', 'GITHUB_TOKEN'):
            self.assertNotIn(key, env)
        self.assertEqual(argv[-4:], ['--repo', 'github.com/owner/repo', '--format', 'json'])
        if argv[2] == 'verify-asset':
            path = Path(argv[4])
            self.assertEqual(path.parent, Path(cwd))
            self.assertEqual(path.read_bytes(), self.fixture.asset_bytes[path.name])
        return json.dumps(self.output, sort_keys=True).encode(), b''

    def check(self, *, policy=None, pair=None, release_id=7):
        return verify.verify_release(policy or self.policy, self.client, pair or self.pair, release_id, token='fixture-token')

    def test_exact_release_and_each_staged_asset_are_verified(self):
        with mock.patch.dict(os.environ, {'HTTPS_PROXY': 'http://untrusted.invalid', 'GH_REPO': 'other/repo'}), \
                mock.patch.object(verify, '_execute', side_effect=self.execute):
            policy = dataclasses.replace(self.policy, release_id=None, tag_object_sha=None)
            callback = verify.publication_verifier(policy, self.client, token='fixture-token',
                                                   tag_witness=self.fixture.witness,
                                                   release_witness=self.fixture.release_witness)
            self.assertIs(callback(self.pair, 7), True)
        self.assertEqual([call[0][1:3] for call in self.calls],
                         [['--version'], ['release', 'verify'], ['release', 'verify-asset'], ['release', 'verify-asset']])
        self.assertTrue(all(call[0][-4:] == ['--repo', 'github.com/owner/repo', '--format', 'json']
                            for call in self.calls[1:]))

    def test_callback_requires_independent_exact_release_and_tag_witnesses(self):
        policy = dataclasses.replace(self.policy, release_id=None, tag_object_sha=None)
        callback = verify.publication_verifier(policy, self.client, token='fixture-token',
                                               tag_witness=self.fixture.witness,
                                               release_witness=self.fixture.release_witness)
        with mock.patch.object(verify, '_execute', side_effect=self.execute):
            with self.assertRaises(verify.VerificationError):
                callback(self.pair, 8)
        self.assertEqual(self.calls, [])
        self.fixture.release_witness.values.clear()
        with mock.patch.object(verify, '_execute', side_effect=self.execute):
            with self.assertRaises(verify.VerificationError):
                callback(self.pair, 7)
        self.assertEqual(self.calls, [])

    def test_callback_detects_witness_change_during_verification(self):
        callback = verify.publication_verifier(self.policy, self.client, token='fixture-token',
                                               tag_witness=self.fixture.witness,
                                               release_witness=self.fixture.release_witness)
        def change(argv, *, env, cwd):
            result = self.execute(argv, env=env, cwd=cwd)
            if argv[1:3] == ['release', 'verify-asset']:
                self.fixture.release_witness.values['100:v1.2.3']['release_id'] = 8
            return result
        with mock.patch.object(verify, '_execute', side_effect=change):
            with self.assertRaises(verify.VerificationError):
                callback(self.pair, 7)

    def test_callback_snapshots_mutable_witness_records(self):
        for which in ('tag', 'release'):
            with self.subTest(which=which):
                self.setUp()
                # Model an authority that returns its own mutable object.
                self.fixture.witness.read = lambda key: self.fixture.witness.values.get(key)
                self.fixture.release_witness.read = lambda key: self.fixture.release_witness.values.get(key)
                callback = verify.publication_verifier(self.policy, self.client, token='fixture-token',
                    tag_witness=self.fixture.witness, release_witness=self.fixture.release_witness)
                def change(*_args, **_kwargs):
                    if which == 'tag':
                        self.fixture.witness.values['100:v1.2.3']['sha'] = '2' * 40
                    else:
                        self.fixture.release_witness.values['100:v1.2.3']['release_id'] = 8
                    return True
                with mock.patch.object(verify, 'verify_release', side_effect=change):
                    with self.assertRaises(verify.VerificationError):
                        callback(self.pair, 7)

    def test_callback_rejects_boolean_release_id_after_verification(self):
        self.fixture.release_witness.values['100:v1.2.3']['release_id'] = 1
        self.fixture.release_witness.read = lambda key: self.fixture.release_witness.values.get(key)
        policy = dataclasses.replace(self.policy, release_id=1)
        callback = verify.publication_verifier(policy, self.client, token='fixture-token',
            tag_witness=self.fixture.witness, release_witness=self.fixture.release_witness)
        def change(*_args, **_kwargs):
            self.fixture.release_witness.values['100:v1.2.3']['release_id'] = True
            return True
        with mock.patch.object(verify, 'verify_release', side_effect=change):
            with self.assertRaises(verify.VerificationError):
                callback(self.pair, 1)

    def test_publisher_uses_real_release_verifier_and_rejects_witness_drift(self):
        for drift in (False, True):
            with self.subTest(drift=drift):
                self.setUp()
                # Start a new fake publisher rather than reusing setUp's published release.
                self.fixture = publisher_fixtures.PublishTests()
                self.fixture.setUp()
                self.client = self.fixture.api
                self.client.path = '/repos/owner/repo'
                self.client.repository_id = 100
                self.fixture.release_witness.read = lambda key: self.fixture.release_witness.values.get(key)
                callback = verify.publication_verifier(self.policy, self.client, token='fixture-token',
                    tag_witness=self.fixture.witness, release_witness=self.fixture.release_witness)
                def execute(argv, *, env, cwd):
                    result = self.execute(argv, env=env, cwd=cwd)
                    if drift and argv[1:3] == ['release', 'verify-asset']:
                        self.fixture.release_witness.values['100:v1.2.3']['release_id'] = 8
                    return result
                with mock.patch.object(verify, '_execute', side_effect=execute):
                    if drift:
                        with self.assertRaises(publisher_fixtures.publisher.PublishError):
                            self.fixture.run_publish(verify_publication=callback,
                                                     pair_verifier=lambda *_: self.pair)
                    else:
                        result = self.fixture.run_publish(verify_publication=callback,
                                                          pair_verifier=lambda *_: self.pair)
                        self.assertEqual(result['source_sha'], self.fixture.squash['source_sha'])
                self.assertEqual(self.client.writes, ['create-tag-object', 'create-tag-ref', 'create-draft',
                    'upload-asset', 'upload-asset', 'publish'])
                # Drift is detected after publication; the immutable write cannot be undone.
                self.assertFalse(self.client.releases_by_id[7]['draft'])
                self.assertTrue(self.client.releases_by_id[7]['immutable'])
                self.assertEqual(self.fixture.release_witness.values['100:v1.2.3']['release_id'],
                                 8 if drift else 7)

    def test_mutable_or_changed_github_state_blocks_before_gh(self):
        changes = [
            lambda: self.client.releases_by_id[7].update(immutable=False),
            lambda: self.client.releases_by_id[7].update(draft=True),
            lambda: self.client.releases_by_id[7].update(prerelease=True),
            lambda: self.client.releases_by_id[7].update(body='wrong'),
            lambda: self.client.refs['v1.2.3']['object'].update(sha='2' * 40),
            lambda: self.client.release_assets[7][0].update(digest='sha256:' + '0' * 64),
            lambda: self.client.release_assets[7].append(copy.deepcopy(self.client.release_assets[7][0])),
            lambda: setattr(self.client, 'repository_id', 101),
        ]
        for change in changes:
            with self.subTest(change=change):
                self.setUp()
                change()
                with mock.patch.object(verify, '_execute', side_effect=self.execute):
                    with self.assertRaises(verify.VerificationError):
                        self.check()
                self.assertEqual(self.calls, [])

    def test_missing_or_ambiguous_output_is_denied(self):
        variants = [
            [], {}, {'attestation': {}, 'verificationResult': {}},
            {'attestation': {'bundle': {}}, 'verificationResult': {'statement': self.statement}},
        ]
        for output in variants:
            self.output = output
            with self.subTest(output=output), mock.patch.object(verify, '_execute', side_effect=self.execute):
                with self.assertRaises(verify.VerificationError):
                    self.check()
        raw = json.dumps(self.output).encode() + b'\x1b'
        def controls(argv, *, env, cwd):
            if argv[1:] == ['--version']:
                return self.execute(argv, env=env, cwd=cwd)
            return raw, b''
        with mock.patch.object(verify, '_execute', side_effect=controls):
            with self.assertRaises(verify.VerificationError):
                self.check()

    def test_wrong_signed_identity_or_asset_set_is_denied(self):
        changes = [
            lambda s: s['predicate'].update(repositoryId='101'),
            lambda s: s['predicate'].update(databaseId='8'),
            lambda s: s['predicate'].update(ownerId='102'),
            lambda s: s['predicate'].update(packageId='201'),
            lambda s: s['predicate'].update(tag='v9.9.9'),
            lambda s: s['predicate'].update(repository='other/repo'),
            lambda s: s['predicate'].update(purl='pkg:github/other/repo@v1.2.3'),
            lambda s: s['subject'][0]['digest'].update(sha1='2' * 40),
            lambda s: s['subject'][1].update(name='other.tar.gz'),
            lambda s: s['subject'][1]['digest'].update(sha256='0' * 64),
            lambda s: s['subject'].append(copy.deepcopy(s['subject'][1])),
            lambda s: s['subject'][1].update(name='bad\nname'),
            lambda s: s.update(predicateType='https://invalid.example/other'),
            lambda s: s.update(predicateType='https://in-toto.io/attestation/release/v0.1'),
        ]
        original = copy.deepcopy(self.statement)
        for change in changes:
            self.output['verificationResult']['statement'] = copy.deepcopy(original)
            change(self.output['verificationResult']['statement'])
            with self.subTest(change=change), mock.patch.object(verify, '_execute', side_effect=self.execute):
                with self.assertRaises(verify.VerificationError):
                    self.check()

    def test_each_asset_must_use_same_verified_statement(self):
        def changed(argv, *, env, cwd):
            if argv[1:3] == ['release', 'verify-asset']:
                different = copy.deepcopy(self.output)
                different['verificationResult']['statement']['subject'].reverse()
                return json.dumps(different).encode(), b''
            return self.execute(argv, env=env, cwd=cwd)
        with mock.patch.object(verify, '_execute', side_effect=changed):
            with self.assertRaises(verify.VerificationError):
                self.check()

    def test_cli_failure_or_version_mismatch_does_not_verify(self):
        for output in (b'gh version 2.103.0 (2026-09-30)\nhttps://github.com/cli/cli/releases/tag/v2.103.0\n',
                       b'gh version 2.102.0\n', b''):
            with self.subTest(output=output), mock.patch.object(verify, '_execute', return_value=(output, b'')):
                with self.assertRaises(verify.VerificationError):
                    self.check()
        with mock.patch.object(verify, '_execute', side_effect=RuntimeError('failed')):
            with self.assertRaises(verify.VerificationError):
                self.check()

    def test_runtime_binary_and_config_are_pinned(self):
        self.binary.write_bytes(b'changed')
        with mock.patch.object(verify, '_execute', side_effect=self.execute) as call:
            with self.assertRaises(verify.VerificationError):
                self.check()
            call.assert_not_called()
        self.binary.write_bytes(b'trusted gh fixture')
        (self.config / 'hosts.yml').write_text('unexpected')
        with mock.patch.object(verify, '_execute', side_effect=self.execute) as call:
            with self.assertRaises(verify.VerificationError):
                self.check()
            call.assert_not_called()

    def test_asset_change_or_github_change_during_verification_is_denied(self):
        def changed_asset(argv, *, env, cwd):
            result = self.execute(argv, env=env, cwd=cwd)
            if argv[1:3] == ['release', 'verify-asset']:
                Path(argv[4]).write_bytes(b'changed')
            return result
        with mock.patch.object(verify, '_execute', side_effect=changed_asset):
            with self.assertRaises(verify.VerificationError):
                self.check()
        def changed_release(argv, *, env, cwd):
            result = self.execute(argv, env=env, cwd=cwd)
            if argv[1:3] == ['release', 'verify-asset']:
                self.client.releases_by_id[7]['immutable'] = False
            return result
        with mock.patch.object(verify, '_execute', side_effect=changed_release):
            with self.assertRaises(verify.VerificationError):
                self.check()


class BoundedProcessTests(unittest.TestCase):
    def test_local_process_capture_and_output_limit(self):
        out, err = verify._execute([sys.executable, '-c', 'print("ok")'], env={}, cwd=TEST_TEMP_ROOT)
        self.assertEqual(out, b'ok\n')
        self.assertEqual(err, b'')
        with self.assertRaises(verify.VerificationError):
            verify._execute([sys.executable, '-c', 'import sys; sys.stdout.write("x" * (9 * 1024 * 1024))'],
                            env={}, cwd=TEST_TEMP_ROOT)

    def test_fifo_is_rejected_without_waiting_for_writer(self):
        with tempfile.TemporaryDirectory(dir=TEST_TEMP_ROOT) as temp:
            path = os.path.join(temp, 'fifo')
            os.mkfifo(path, 0o600)
            with self.assertRaises(verify.VerificationError):
                verify._sha_file(path)

    def test_file_growth_during_hash_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=TEST_TEMP_ROOT) as temp:
            path = Path(temp) / 'file'
            path.write_bytes(b'first')
            path.chmod(0o600)
            real_read = os.read
            changed = []
            def growing(fd, size):
                chunk = real_read(fd, size)
                if not changed:
                    changed.append(True)
                    with path.open('ab') as stream:
                        stream.write(b'extra')
                return chunk
            with mock.patch.object(verify.os, 'read', side_effect=growing):
                with self.assertRaises(verify.VerificationError):
                    verify._sha_file(str(path))


if __name__ == '__main__':
    unittest.main()
