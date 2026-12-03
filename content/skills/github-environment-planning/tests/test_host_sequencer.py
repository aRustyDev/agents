import contextlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import test_app_host
from test_release_protection import FakeAdmission, fake_authorization

app_host = test_app_host.app_host
host_runner = test_app_host.host_runner
writer_sequencer = app_host.writer_sequencer


class HostSequencerTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_app_host.AppHostTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.path = os.path.realpath(str(Path(self.fixture.temp.name) / 'sequencer.sqlite'))
        self.seq = writer_sequencer.WriterSequencer.initialize_fresh_offline(
            self.path, operator_attests_new_and_reviewed=True)

    def host(self, verifier=None, fence=None, authorization=fake_authorization):
        f = self.fixture
        return app_host.WebhookHost(f.config, f.secret, f.store, lambda: f.github,
                                    verifier, fence, authorization, self.seq,
                                    token_authority=test_app_host.fake_token_authority)

    def test_both_verifications_and_callback_hold_cooperating_sequencer(self):
        f = self.fixture
        events = []
        competing = writer_sequencer.WriterSequencer(self.path)
        def verify(snapshot, github):
            self.assertEqual(self.seq.unresolved()[1:], ('callback', 'active'))
            with self.assertRaises(writer_sequencer.SequencerError):
                competing.run('mutation', lambda: self.fail('mutation ran inside callback'))
            events.append('verification')
            return True
        original_post = f.github.post
        def post(path, body):
            self.assertEqual(self.seq.unresolved()[1:], ('callback', 'active'))
            with self.assertRaises(writer_sequencer.SequencerError):
                competing.run('mutation', lambda: self.fail('mutation ran inside callback'))
            events.append('callback')
            return original_post(path, body)
        f.github.post = post
        host = self.host(verify, lambda snapshot, github: contextlib.nullcontext(FakeAdmission(snapshot)))
        self.assertEqual(f.send(host), '202 Accepted')
        self.assertTrue(host.process_one())
        self.assertEqual(events, ['verification', 'verification', 'callback'])
        self.assertEqual(f.state(), [('awaiting_reconciliation',)])
        operation_id, kind, state = self.seq.unresolved()
        self.assertEqual((kind, state), ('callback', 'awaiting_reconciliation'))
        with self.assertRaises(writer_sequencer.SequencerError):
            competing.run('mutation', lambda: self.fail('reconciliation required'))
        self.seq.reconcile(operation_id, 'applied')
        self.assertEqual(competing.run('mutation', lambda: 'settled'), 'settled')

    def test_busy_sequencer_fails_closed_without_mint_or_callback(self):
        f = self.fixture
        calls = []
        host = self.host(lambda *_: True, lambda s, g: contextlib.nullcontext(FakeAdmission(s)))
        host.client_factory = lambda: calls.append('mint')
        self.assertEqual(f.send(host), '202 Accepted')
        self.assertTrue(self.seq.run('mutation', lambda: host.process_one()))
        self.assertEqual(calls, [])
        self.assertEqual(f.github.posts, [])
        self.assertEqual(f.state(), [('needs_reconciliation',)])
        self.assertFalse(host.process_one())

    def test_uncertain_callback_blocks_sequencer_across_restart(self):
        f = self.fixture
        def lost(*args):
            raise OSError('simulated lost response')
        f.github.post = lost
        host = self.host(lambda *_: True, lambda s, g: contextlib.nullcontext(FakeAdmission(s)))
        self.assertEqual(f.send(host), '202 Accepted')
        self.assertTrue(host.process_one())
        self.assertEqual(f.state(), [('needs_reconciliation',)])
        restarted = writer_sequencer.WriterSequencer(self.path)
        self.assertEqual(restarted.unresolved()[1:], ('callback', 'uncertain'))
        with self.assertRaises(writer_sequencer.SequencerError):
            restarted.run('mutation', lambda: self.fail('uncertain callback was skipped'))

    def test_revocation_occurs_inside_claim_and_reservation(self):
        f = self.fixture
        def revoke():
            self.assertEqual(self.seq.unresolved()[1:], ('callback', 'active'))
            self.assertEqual(f.state(), [('processing',)])
            f.github.revocations += 1
        f.github.revoke_installation_token = revoke
        host = self.host(lambda *_: True, lambda s, g: contextlib.nullcontext(FakeAdmission(s)))
        self.assertEqual(f.send(host), '202 Accepted')
        self.assertTrue(host.process_one())
        self.assertEqual(f.github.revocations, 1)
        self.assertEqual(f.state(), [('awaiting_reconciliation',)])
        self.assertEqual(self.seq.unresolved()[1:], ('callback', 'awaiting_reconciliation'))

    def test_lost_revocation_after_callback_quarantines_and_never_replays(self):
        f = self.fixture
        def lost():
            self.assertEqual(self.seq.unresolved()[1:], ('callback', 'active'))
            raise OSError('lost token revocation response')
        f.github.revoke_installation_token = lost
        host = self.host(lambda *_: True, lambda s, g: contextlib.nullcontext(FakeAdmission(s)))
        self.assertEqual(f.send(host), '202 Accepted')
        self.assertTrue(host.process_one())
        self.assertEqual(len(f.github.posts), 1)
        self.assertEqual(f.state(), [('needs_reconciliation',)])
        self.assertEqual(self.seq.unresolved()[1:], ('callback', 'uncertain'))
        self.assertFalse(host.process_one())
        self.assertEqual(len(f.github.posts), 1)

    def test_policy_failure_still_attempts_revoke_and_remains_uncertain(self):
        f = self.fixture
        f.github.responses['/repos/acme/project/actions/variables/REPO_INIT_RELEASE_ENABLED']['value'] = 'false'
        def fail_revoke():
            f.github.revocations += 1
            raise OSError('lost revocation response')
        f.github.revoke_installation_token = fail_revoke
        host = self.host(lambda *_: True, lambda s, g: contextlib.nullcontext(FakeAdmission(s)))
        self.assertEqual(f.send(host), '202 Accepted')
        self.assertTrue(host.process_one())
        self.assertEqual(f.github.revocations, 1)
        self.assertEqual(f.github.posts, [])
        self.assertEqual(f.state(), [('needs_reconciliation',)])
        self.assertEqual(self.seq.unresolved()[1:], ('callback', 'uncertain'))

    def test_missing_revoke_capability_cannot_complete(self):
        f = self.fixture
        f.github.revoke_installation_token = None
        host = self.host(lambda *_: True, lambda s, g: contextlib.nullcontext(FakeAdmission(s)))
        self.assertEqual(f.send(host), '202 Accepted')
        self.assertTrue(host.process_one())
        self.assertEqual(f.state(), [('needs_reconciliation',)])
        self.assertEqual(self.seq.unresolved()[1:], ('callback', 'uncertain'))
        self.assertEqual(f.github.posts, [])

    def test_lost_issuance_response_quarantines_without_callback(self):
        f = self.fixture
        host = self.host(lambda *_: True, lambda s, g: contextlib.nullcontext(FakeAdmission(s)))
        def lost():
            raise OSError('installation token response lost')
        host.client_factory = lost
        self.assertEqual(f.send(host), '202 Accepted')
        self.assertTrue(host.process_one())
        self.assertEqual(f.state(), [('needs_reconciliation',)])
        self.assertEqual(self.seq.unresolved()[1:], ('callback', 'uncertain'))
        self.assertEqual(f.github.posts, [])
        self.assertFalse(host.process_one())

    def test_bad_issued_scope_revokes_exact_token_and_quarantines(self):
        f = self.fixture
        revoked = []
        class FakeClient:
            def __init__(self, origin, token):
                self.token = token
            def get(self, path):
                return {'id': 22} if path == '/app' else {'id': 19, 'app_id': 22}
            def post(self, path, body):
                return {'token': 'issued-token', 'repositories': [{'id': 999}],
                        'permissions': {'deployments': 'write', 'actions': 'read', 'actions_variables': 'read'}}
            def revoke_installation_token(self):
                self_outer.assertEqual(self_outer.seq.unresolved()[1:], ('callback', 'active'))
                revoked.append(self.token)
        self_outer = self
        permissions = {'deployments': 'write', 'actions': 'read', 'actions_variables': 'read'}
        host = self.host(lambda *_: True, lambda s, g: contextlib.nullcontext(FakeAdmission(s)))
        host.client_factory = lambda: app_host.installation_client(
            f.config, '22', 'key', permissions, policy_app_id=22,
            release_app_id=23, release_installation_id=20)
        self.assertEqual(f.send(host), '202 Accepted')
        with mock.patch.object(app_host, 'GitHubClient', FakeClient), mock.patch.object(app_host, 'app_jwt', return_value='jwt'):
            self.assertTrue(host.process_one())
        self.assertEqual(revoked, ['issued-token'])
        self.assertEqual(f.github.posts, [])
        self.assertEqual(f.state(), [('needs_reconciliation',)])
        self.assertEqual(self.seq.unresolved()[1:], ('callback', 'uncertain'))

    def test_sequencer_does_not_replace_independent_controls(self):
        f = self.fixture
        host = self.host(lambda *_: True, lambda s, g: contextlib.nullcontext(FakeAdmission(s)), None)
        calls = []
        host.client_factory = lambda: calls.append('mint')
        self.assertEqual(f.send(host), '202 Accepted')
        self.assertTrue(host.process_one())
        self.assertEqual(calls, [])
        self.assertEqual(f.github.posts, [])
        self.assertIsNone(self.seq.unresolved())
        self.assertEqual(f.state(), [('needs_reconciliation',)])

    def test_runner_rejects_bad_app_scope_before_creating_sequencer(self):
        f = self.fixture
        path = os.path.realpath(str(Path(f.temp.name) / 'never-created.sqlite'))
        settings = {'policy': {'owner': 'acme', 'repo': 'project', 'repository_id': 101,
                    'installation_id': 19, 'default_branch': 'main', 'environment_name': 'release',
                    'environment_id': 23, 'opt_in_name': 'REPO_INIT_RELEASE_ENABLED',
                    'rules': [{'workflow_id': 7, 'path': '.github/workflows/proposal.yml',
                               'event': 'push', 'operation': 'bootstrap'}]},
                    'policy_app_id': 22, 'release_app_id': 23, 'release_installation_id': 20,
                    'permissions': {'deployments': 'write', 'actions': 'read', 'actions_variables': 'read',
                                    'contents': 'write'},
                    'cooperating_sequencer': {'database_path': path}}
        with self.assertRaises(app_host.HostError):
            host_runner.build_host(settings, b'secret', '/private/tmp/test-only-key', f.db, lambda cfg: ())
        self.assertFalse(Path(path).exists())

    def test_runner_opt_in_rejects_collisions_and_aliases(self):
        f = self.fixture
        settings = {'policy': {'owner': 'acme', 'repo': 'project', 'repository_id': 101,
                    'installation_id': 19, 'default_branch': 'main', 'environment_name': 'release',
                    'environment_id': 23, 'opt_in_name': 'REPO_INIT_RELEASE_ENABLED',
                    'rules': [{'workflow_id': 7, 'path': '.github/workflows/proposal.yml',
                               'event': 'push', 'operation': 'bootstrap'}]},
                    'policy_app_id': 22, 'release_app_id': 23, 'release_installation_id': 20,
                    'permissions': {'deployments': 'write', 'actions': 'read', 'actions_variables': 'read'},
                    'cooperating_sequencer': {'database_path': self.path}}
        control = lambda cfg: (lambda *_: True, lambda *_: None, lambda *_: None, lambda *_: None)
        host = host_runner.build_host(settings, b'secret', '/private/tmp/test-only-key', f.db, control)
        self.assertIsInstance(host.cooperating_sequencer, writer_sequencer.WriterSequencer)
        self.assertEqual(host.cooperating_sequencer.path, self.path)
        bad_paths = [os.path.realpath(f.db), os.path.realpath(f.db) + '.callback-lock',
                     os.path.realpath(f.db) + '-wal', '/private/tmp/test-only-key', 'relative.sqlite']
        alias_dir = Path(f.temp.name) / 'alias'
        alias_dir.symlink_to(Path(f.temp.name), target_is_directory=True)
        bad_paths.append(str(alias_dir / 'different.sqlite'))
        hardlink = Path(f.temp.name) / 'hardlink.sqlite'
        os.link(f.db, hardlink)
        bad_paths.append(os.path.realpath(str(hardlink)))
        sidecar_queue = os.path.realpath(str(Path(f.temp.name) / 'overlap.sqlite-wal'))
        settings['cooperating_sequencer']['database_path'] = sidecar_queue[:-4]
        with self.assertRaises(app_host.HostError):
            host_runner.build_host(settings, b'secret', '/private/tmp/test-only-key', sidecar_queue, control)
        for bad in bad_paths:
            with self.subTest(path=bad):
                settings['cooperating_sequencer']['database_path'] = bad
                with self.assertRaises(app_host.HostError):
                    host_runner.build_host(settings, b'secret', '/private/tmp/test-only-key', f.db, control)


if __name__ == '__main__':
    unittest.main()
