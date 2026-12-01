import dataclasses
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock


ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
import app_host
import opt_in_writer
import writer_sequencer

RealGitHubClient = app_host.GitHubClient


class FakeGitHub:
    def __init__(self):
        self.app = {'id': 22}
        self.installation = {'id': 23, 'app_id': 22}
        self.token = {'token': 'unique-test-secret-token', 'repositories': [{'id': 101}],
                      'permissions': {'actions_variables': 'write', 'metadata': 'read'}}
        self.repo = {'id': 101, 'full_name': 'acme/project'}
        self.variable = {'name': 'REPO_INIT_RELEASE_ENABLED', 'value': 'false'}
        self.calls = []
        self.patch_failure = None
        self.patch_failure_after_apply = None
        self.readback = None
        self.repo_after = None
        self.repo_reads = 0
        self.revoke_failure = None
        self.revoke_hook = None

    def client(self, origin, token):
        if token == 'fake-app-jwt':
            return self.App(self)
        if token == 'unique-test-secret-token':
            return self.Repo(self)
        raise ValueError('unexpected token')

    class App:
        def __init__(self, outer):
            self.outer = outer
        def get(self, path):
            self.outer.calls.append(('GET', path))
            return {'/app': self.outer.app, '/app/installations/23': self.outer.installation}[path]
        def post(self, path, body):
            self.outer.calls.append(('POST', path, body))
            return self.outer.token

    class Repo:
        def __init__(self, outer):
            self.outer = outer
        def get(self, path):
            self.outer.calls.append(('GET', path))
            if path == '/repos/acme/project':
                self.outer.repo_reads += 1
                return self.outer.repo_after if self.outer.repo_reads > 1 and self.outer.repo_after is not None else self.outer.repo
            if path == '/repos/acme/project/actions/variables/REPO_INIT_RELEASE_ENABLED':
                return self.outer.readback if self.outer.repo_reads > 1 and self.outer.readback is not None else dict(self.outer.variable)
            raise ValueError('unexpected path')
        def patch_variable(self, path, body):
            self.outer.calls.append(('PATCH', path, body))
            if self.outer.patch_failure:
                raise self.outer.patch_failure
            self.outer.variable['value'] = body['value']
            if self.outer.patch_failure_after_apply:
                raise self.outer.patch_failure_after_apply
        def revoke_installation_token(self):
            self.outer.calls.append(('REVOKE',))
            if self.outer.revoke_hook:
                self.outer.revoke_hook()
            if self.outer.revoke_failure:
                raise self.outer.revoke_failure


class OptInWriterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = str(Path(self.temp.name) / 'sequencer.sqlite')
        self.sequencer = writer_sequencer.WriterSequencer.initialize_fresh_offline(
            self.db, operator_attests_new_and_reviewed=True)
        self.cfg = opt_in_writer.WriterConfig('acme', 'project', 101, 'REPO_INIT_RELEASE_ENABLED',
                                              22, 23, 24, 25, 26, 27)
        self.github = FakeGitHub()
        self.writer = opt_in_writer.OptInWriter(self.cfg, '/protected/writer-key.pem', self.sequencer)
        self.patcher = mock.patch.object(app_host, 'GitHubClient', side_effect=self.github.client)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.jwt = mock.patch.object(app_host, 'app_jwt', return_value='fake-app-jwt')
        self.jwt.start()
        self.addCleanup(self.jwt.stop)

    def test_exact_scoped_enable_and_disable_with_no_persisted_token(self):
        self.writer.set_enabled(True)
        operation_id, kind, state = self.sequencer.unresolved()
        self.assertEqual((kind, state), ('mutation', 'awaiting_reconciliation'))
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(False)
        self.sequencer.reconcile(operation_id, 'applied')
        self.writer.set_enabled(False)
        self.assertEqual(self.sequencer.unresolved()[1:], ('mutation', 'awaiting_reconciliation'))
        self.assertEqual([item for item in self.github.calls if item[0] == 'PATCH'], [
            ('PATCH', '/repos/acme/project/actions/variables/REPO_INIT_RELEASE_ENABLED', {'value': 'true'}),
            ('PATCH', '/repos/acme/project/actions/variables/REPO_INIT_RELEASE_ENABLED', {'value': 'false'}),
        ])
        self.assertIn(('POST', '/app/installations/23/access_tokens',
                       {'repository_ids': [101], 'permissions': {'actions_variables': 'write'}}), self.github.calls)
        self.assertEqual(self.github.calls.count(('REVOKE',)), 2)
        self.assertNotIn(b'unique-test-secret-token', Path(self.db).read_bytes())

    def test_revocation_is_inside_reservation_and_failure_blocks_replay(self):
        self.github.revoke_hook = lambda: self.assertEqual(self.sequencer.unresolved()[1:], ('mutation', 'active'))
        self.github.revoke_failure = OSError('lost revocation response unique-test-secret-token')
        with self.assertRaises(opt_in_writer.OptInWriterError) as error:
            self.writer.set_enabled(True)
        self.assertNotIn('unique-test-secret-token', str(error.exception))
        self.assertEqual(self.github.variable['value'], 'true')
        self.assertEqual(self.sequencer.unresolved()[1:], ('mutation', 'uncertain'))
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)
        self.assertEqual(self.github.calls.count(('REVOKE',)), 1)
        self.assertEqual(len([c for c in self.github.calls if c[0] == 'PATCH']), 1)

    def test_missing_revocation_capability_prevents_variable_write(self):
        with mock.patch.object(FakeGitHub.Repo, 'revoke_installation_token', None):
            with self.assertRaises(opt_in_writer.OptInWriterError):
                self.writer.set_enabled(True)
        self.assertFalse(any(c[0] == 'PATCH' for c in self.github.calls))
        self.assertEqual(self.sequencer.unresolved()[1:], ('mutation', 'uncertain'))

    def test_scope_failure_revokes_token_even_when_revocation_fails(self):
        self.github.token['repositories'] = [{'id': 999}]
        self.github.revoke_failure = OSError('provider-token-must-not-escape')
        with self.assertRaisesRegex(opt_in_writer.OptInWriterError, 'Writer token scope unavailable'):
            self.writer._installation_client()
        self.assertEqual(self.github.calls.count(('REVOKE',)), 1)
        self.assertFalse(any(c[0] == 'PATCH' for c in self.github.calls))

    def test_scope_rejection_after_issuance_leaves_durable_uncertainty(self):
        self.github.token['repositories'] = [{'id': 999}]
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)
        self.assertEqual(self.github.calls.count(('REVOKE',)), 1)
        self.assertEqual(self.sequencer.unresolved()[1:], ('mutation', 'uncertain'))
        self.assertFalse(any(c[0] == 'PATCH' for c in self.github.calls))

    def test_malformed_issuance_token_is_uncertain(self):
        self.github.token['token'] = None
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)
        self.assertEqual(self.sequencer.unresolved()[1:], ('mutation', 'uncertain'))
        self.assertFalse(any(c[0] in ('PATCH', 'REVOKE') for c in self.github.calls))

    def test_lost_issuance_response_leaves_uncertain_without_replay(self):
        with mock.patch.object(FakeGitHub.App, 'post', side_effect=OSError('lost issuance response')):
            with self.assertRaises(opt_in_writer.OptInWriterError):
                self.writer.set_enabled(True)
        self.assertEqual(self.sequencer.unresolved()[1:], ('mutation', 'uncertain'))
        self.assertFalse(any(c[0] in ('PATCH', 'REVOKE') for c in self.github.calls))
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)

    def test_prior_action_error_still_attempts_revocation(self):
        self.github.patch_failure = OSError('lost patch response')
        self.github.revoke_failure = OSError('lost revocation response')
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)
        self.assertEqual(self.github.calls.count(('REVOKE',)), 1)
        self.assertEqual(self.sequencer.unresolved()[1:], ('mutation', 'uncertain'))

    def test_invalid_configuration_or_value_never_attempts_api(self):
        for field, value in (('writer_app_id', 24), ('writer_installation_id', 27),
                             ('repository_id', True), ('variable_name', '../evil'),
                             ('owner', 'evil/name'), ('api_origin', 'http://bad')):
            with self.subTest(field=field), self.assertRaises(opt_in_writer.OptInWriterError):
                opt_in_writer.OptInWriter(dataclasses.replace(self.cfg, **{field: value}), 'key', self.sequencer)
        for value in ('true', 1, None):
            with self.subTest(value=value), self.assertRaises(opt_in_writer.OptInWriterError):
                self.writer.set_enabled(value)
        self.assertEqual(self.github.calls, [])
        self.assertIsNone(self.sequencer.unresolved())

    def test_identity_scope_and_readback_failures_leave_uncertain(self):
        cases = (
            lambda g: g.app.update(id=999),
            lambda g: g.installation.update(app_id=999),
            lambda g: g.token.update(repositories=[{'id': 999}]),
            lambda g: g.token.update(repositories=[{'id': 101}, {'id': 102}]),
            lambda g: g.token.update(permissions={'actions_variables': 'write', 'metadata': 'read', 'contents': 'write'}),
            lambda g: g.token.update(permissions={'actions_variables': 'write'}),
            lambda g: g.repo.update(id=999),
            lambda g: g.repo.update(full_name='attacker/project'),
            lambda g: g.variable.update(name='OTHER'),
            lambda g: setattr(g, 'patch_failure', OSError('possibly sent unique-test-secret-token')),
            lambda g: setattr(g, 'patch_failure_after_apply', OSError('response lost after simulated update')),
            lambda g: setattr(g, 'repo_after', {'id': 999, 'full_name': 'acme/project'}),
            lambda g: setattr(g, 'readback', {'name': 'REPO_INIT_RELEASE_ENABLED', 'value': 'false'}),
        )
        for mutate in cases:
            with self.subTest(mutate=mutate):
                github = FakeGitHub()
                mutate(github)
                with tempfile.TemporaryDirectory() as directory:
                    db = str(Path(directory) / 'seq.sqlite')
                    seq = writer_sequencer.WriterSequencer.initialize_fresh_offline(
                        db, operator_attests_new_and_reviewed=True)
                    writer = opt_in_writer.OptInWriter(self.cfg, 'key', seq)
                    with mock.patch.object(app_host, 'GitHubClient', side_effect=github.client):
                        with self.assertRaises(opt_in_writer.OptInWriterError) as error:
                            writer.set_enabled(True)
                        self.assertNotIn('unique-test-secret-token', str(error.exception))
                        self.assertEqual(seq.unresolved()[1:], ('mutation', 'uncertain'))
                        with self.assertRaises(opt_in_writer.OptInWriterError):
                            writer.set_enabled(True)
                        self.assertLessEqual(len([c for c in github.calls if c[0] == 'PATCH']), 1)
                        self.assertNotIn(b'unique-test-secret-token', Path(db).read_bytes())

    def test_callback_and_mutation_share_the_same_sequencer(self):
        entered = threading.Event()
        release = threading.Event()
        def callback():
            entered.set()
            self.assertTrue(release.wait(5))
        thread = threading.Thread(target=lambda: self.writer.run_callback(callback))
        thread.start()
        self.addCleanup(lambda: release.set())
        self.assertTrue(entered.wait(5))
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)
        self.assertEqual(self.github.calls, [])
        release.set()
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        operation_id, kind, state = self.sequencer.unresolved()
        self.assertEqual((kind, state), ('callback', 'awaiting_reconciliation'))
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)
        self.sequencer.reconcile(operation_id, 'applied')
        self.writer.set_enabled(True)
        self.assertEqual(self.github.variable['value'], 'true')

    def test_uncertain_callback_blocks_later_mutation_without_a_retry(self):
        calls = []
        def callback():
            calls.append('possibly-applied')
            raise OSError('response lost')
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.run_callback(callback)
        self.assertEqual(self.sequencer.unresolved()[1:], ('callback', 'uncertain'))
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)
        self.assertEqual(calls, ['possibly-applied'])
        self.assertEqual(self.github.calls, [])

    def test_variable_patch_accepts_only_http_204(self):
        class Response:
            def __init__(self, status):
                self.status = status
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self, size):
                return b''
        client = object.__new__(RealGitHubClient)
        client.origin = 'https://api.github.com'
        client.token = 'token'
        client.opener = mock.Mock()
        path = '/repos/acme/project/actions/variables/REPO_INIT_RELEASE_ENABLED'
        for status in (200, 201, 202, 204):
            client.opener.open.return_value = Response(status)
            if status == 204:
                self.assertIsNone(client.patch_variable(path, {'value': 'true'}))
            else:
                with self.assertRaises(app_host.HostError):
                    client.patch_variable(path, {'value': 'true'})
        with self.assertRaises(app_host.HostError):
            client.patch_variable('/repos/acme/project/actions/variables/../../other', {'value': 'true'})
        for body in ({'name': 'OTHER', 'value': 'true'}, {'value': True}, {'value': 'maybe'}, {}):
            with self.subTest(body=body), self.assertRaises(app_host.HostError):
                client.patch_variable(path, body)


if __name__ == '__main__':
    unittest.main()
