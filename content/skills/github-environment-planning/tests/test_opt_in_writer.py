import dataclasses
import ast
import contextlib
import sqlite3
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
import test_token_lifecycle_authority
import test_app_host
from test_release_protection import FakeAdmission

RealGitHubClient = app_host.GitHubClient


class PermissiveAuthority:
    """Contract stub for unrelated tests; provides no actual exclusion."""
    def __call__(self, target):
        return contextlib.nullcontext(self)

    def confirm(self, target):
        return True

    def bind_before(self, target, value):
        return True

    def confirm_before(self, target, value):
        return True


class BoundFixtureAuthority(test_token_lifecycle_authority.FixtureAuthority):
    """SQLite contract double; it is not an independently protected authority."""
    def __init__(self, path):
        super().__init__(path)
        with contextlib.closing(sqlite3.connect(path)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS before_bindings '
                       '(target TEXT PRIMARY KEY, value TEXT NOT NULL)')

    def __call__(self, target):
        parent = super().__call__(target)
        owner = self
        class Lease:
            def __enter__(self):
                parent.__enter__()
                return self

            def __exit__(self, *args):
                return parent.__exit__(*args)

            def confirm(self, observed):
                return parent.confirm(observed)

            def bind_before(self, observed, value):
                if owner.lost or observed != target or value not in ('true', 'false'):
                    return False
                with contextlib.closing(sqlite3.connect(owner.path)) as db, db:
                    result = db.execute('INSERT INTO before_bindings SELECT ?, ? WHERE EXISTS '
                                        '(SELECT 1 FROM intents WHERE repository=? AND target=?)',
                                        (repr(observed), value, target[0], repr(target)))
                    return result.rowcount == 1

            def confirm_before(self, observed, value):
                if owner.lost or observed != target:
                    return False
                with contextlib.closing(sqlite3.connect(owner.path)) as db:
                    row = db.execute('SELECT b.value FROM before_bindings b JOIN intents i '
                                     'ON b.target=i.target WHERE i.repository=? AND b.target=?',
                                     (target[0], repr(observed))).fetchone()
                return row == (value,)
        return Lease()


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
        self.writer = opt_in_writer.OptInWriter(self.cfg, '/protected/writer-key.pem', self.sequencer,
                                                token_authority=PermissiveAuthority())
        self.patcher = mock.patch.object(app_host, 'GitHubClient', side_effect=self.github.client)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.jwt = mock.patch.object(app_host, 'app_jwt', return_value='fake-app-jwt')
        self.jwt.start()
        self.addCleanup(self.jwt.stop)

    def test_missing_authority_does_not_issue_or_reserve(self):
        self.writer.token_authority = None
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)
        self.assertEqual(self.github.calls, [])
        self.assertIsNone(self.sequencer.unresolved())

    def test_missing_before_binding_api_denies_before_token_issuance(self):
        class LegacyAuthority:
            def __call__(self, target):
                return contextlib.nullcontext(self)
            def confirm(self, target):
                return True
        self.writer.token_authority = LegacyAuthority()
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)
        self.assertEqual(self.github.calls, [])
        self.assertEqual(self.sequencer.unresolved()[1:], ('mutation', 'uncertain'))

    def test_prior_value_is_bound_before_patch_and_survives_reopening(self):
        authority = BoundFixtureAuthority(str(Path(self.temp.name) / 'authority.sqlite'))
        self.writer.token_authority = authority
        original_patch = FakeGitHub.Repo.patch_variable
        def patch_with_binding(client, path, body):
            with contextlib.closing(sqlite3.connect(authority.path)) as db:
                intent = db.execute('SELECT target FROM intents WHERE repository=101').fetchone()
                binding = db.execute('SELECT value FROM before_bindings WHERE target=?', intent).fetchone()
            self.assertEqual(binding, ('false',))
            return original_patch(client, path, body)
        with mock.patch.object(FakeGitHub.Repo, 'patch_variable', patch_with_binding):
            self.writer.set_enabled(True)
        with contextlib.closing(sqlite3.connect(authority.path)) as db:
            self.assertEqual(db.execute('SELECT value FROM before_bindings').fetchall(), [('false',)])
        self.assertTrue(BoundFixtureAuthority(authority.path).blocked())

    def test_binding_failure_or_lost_response_denies_patch_and_quarantines(self):
        for result in (False, None, 1, 'lost'):
            with self.subTest(result=result), tempfile.TemporaryDirectory() as directory:
                authority = BoundFixtureAuthority(str(Path(directory) / 'authority.sqlite'))
                seq = writer_sequencer.WriterSequencer.initialize_fresh_offline(
                    str(Path(directory) / 'seq.sqlite'), operator_attests_new_and_reviewed=True)
                def wrapping(target):
                    lease = authority(target)
                    class Fault:
                        def __enter__(self):
                            lease.__enter__()
                            return self
                        def __exit__(self, *args):
                            return lease.__exit__(*args)
                        def confirm(self, observed):
                            return lease.confirm(observed)
                        def bind_before(self, observed, value):
                            if result == 'lost':
                                self.assert_bound = lease.bind_before(observed, value)
                                raise OSError('binding response lost')
                            return result
                        def confirm_before(self, observed, value):
                            return lease.confirm_before(observed, value)
                    return Fault()
                github = FakeGitHub()
                writer = opt_in_writer.OptInWriter(self.cfg, 'key', seq, token_authority=wrapping)
                with mock.patch.object(app_host, 'GitHubClient', side_effect=github.client):
                    with self.assertRaises(opt_in_writer.OptInWriterError):
                        writer.set_enabled(True)
                self.assertFalse(any(c[0] == 'PATCH' for c in github.calls))
                self.assertEqual(github.calls.count(('REVOKE',)), 1)
                self.assertEqual(seq.unresolved()[1:], ('mutation', 'uncertain'))
                self.assertTrue(authority.blocked())
                if result == 'lost':
                    with contextlib.closing(sqlite3.connect(authority.path)) as db:
                        self.assertEqual(db.execute('SELECT value FROM before_bindings').fetchall(), [('false',)])

    def test_changed_binding_or_target_denies_patch(self):
        for tamper in ('value', 'target'):
            with self.subTest(tamper=tamper), tempfile.TemporaryDirectory() as directory:
                authority = BoundFixtureAuthority(str(Path(directory) / 'authority.sqlite'))
                seq = writer_sequencer.WriterSequencer.initialize_fresh_offline(
                    str(Path(directory) / 'seq.sqlite'), operator_attests_new_and_reviewed=True)
                def wrapping(target):
                    lease = authority(target)
                    class Changed:
                        def __enter__(self):
                            lease.__enter__()
                            return self
                        def __exit__(self, *args):
                            return lease.__exit__(*args)
                        def confirm(self, observed):
                            return lease.confirm(observed)
                        def bind_before(self, observed, value):
                            lease.bind_before(observed, value)
                            with contextlib.closing(sqlite3.connect(authority.path)) as db, db:
                                if tamper == 'value':
                                    db.execute('UPDATE before_bindings SET value=?', ('true',))
                                else:
                                    db.execute('UPDATE before_bindings SET target=?', ('other operation',))
                            return True
                        def confirm_before(self, observed, value):
                            return lease.confirm_before(observed, value)
                    return Changed()
                github = FakeGitHub()
                writer = opt_in_writer.OptInWriter(self.cfg, 'key', seq, token_authority=wrapping)
                with mock.patch.object(app_host, 'GitHubClient', side_effect=github.client):
                    with self.assertRaises(opt_in_writer.OptInWriterError):
                        writer.set_enabled(True)
                self.assertFalse(any(c[0] == 'PATCH' for c in github.calls))
                self.assertEqual(github.calls.count(('REVOKE',)), 1)
                self.assertTrue(authority.blocked())
                self.assertEqual(seq.unresolved()[1:], ('mutation', 'uncertain'))

    def test_binding_confirmation_failure_at_each_boundary_is_uncertain(self):
        for failure in (1, 2, 3):
            for answer in (False, None, 1, OSError('confirmation lost')):
                with self.subTest(failure=failure, answer=answer), tempfile.TemporaryDirectory() as directory:
                    seq = writer_sequencer.WriterSequencer.initialize_fresh_offline(
                        str(Path(directory) / 'seq.sqlite'), operator_attests_new_and_reviewed=True)
                    class Fault(PermissiveAuthority):
                        def __init__(self):
                            self.calls = 0
                        def confirm_before(self, target, value):
                            self.calls += 1
                            if self.calls != failure:
                                return True
                            if isinstance(answer, Exception):
                                raise answer
                            return answer
                    github = FakeGitHub()
                    writer = opt_in_writer.OptInWriter(self.cfg, 'key', seq, token_authority=Fault())
                    with mock.patch.object(app_host, 'GitHubClient', side_effect=github.client):
                        with self.assertRaises(opt_in_writer.OptInWriterError):
                            writer.set_enabled(True)
                    self.assertEqual(any(c[0] == 'PATCH' for c in github.calls), failure > 1)
                    self.assertEqual(github.calls.count(('REVOKE',)), 1)
                    self.assertEqual(seq.unresolved()[1:], ('mutation', 'uncertain'))

    def test_lost_authority_acquisition_response_blocks_issuance(self):
        authority = BoundFixtureAuthority(
            str(Path(self.temp.name) / 'authority.sqlite'))
        def unavailable(target):
            lease = authority(target)
            class LostAfterReserve:
                def __enter__(self):
                    lease.__enter__()
                    raise OSError('reservation response lost')
                def __exit__(self, *args):
                    return False
            return LostAfterReserve()
        self.writer.token_authority = unavailable
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)
        self.assertEqual(self.github.calls, [])
        self.assertEqual(self.sequencer.unresolved()[1:], ('mutation', 'uncertain'))
        self.assertTrue(authority.blocked())

    def test_authority_covers_issuance_patch_and_revocation(self):
        authority = BoundFixtureAuthority(
            str(Path(self.temp.name) / 'authority.sqlite'))
        self.writer.token_authority = authority
        original_post, original_patch = FakeGitHub.App.post, FakeGitHub.Repo.patch_variable
        def check_post(client, path, body):
            self.assertTrue(authority.blocked())
            return original_post(client, path, body)
        def check_patch(client, path, body):
            self.assertTrue(authority.blocked())
            return original_patch(client, path, body)
        self.github.revoke_hook = lambda: self.assertTrue(authority.blocked())
        with mock.patch.object(FakeGitHub.App, 'post', check_post), \
                mock.patch.object(FakeGitHub.Repo, 'patch_variable', check_patch):
            self.writer.set_enabled(True)
        self.assertTrue(authority.blocked())
        with contextlib.closing(sqlite3.connect(authority.path)) as db:
            target = db.execute('SELECT target FROM intents WHERE repository=101').fetchone()[0]
        target = ast.literal_eval(target)
        self.assertEqual(target[:-1], (101, 'repository_variable', 22, 23, 'acme', 'project',
                                       'REPO_INIT_RELEASE_ENABLED', 'true', 'https://api.github.com'))
        self.assertRegex(target[-1], r'^[0-9a-f]{32}$')

    def test_repeated_identical_updates_use_distinct_authority_targets(self):
        leases = []
        authority = BoundFixtureAuthority(
            str(Path(self.temp.name) / 'authority.sqlite'))
        def capture(target):
            lease = authority(target)
            leases.append((target, lease))
            return lease
        self.writer.token_authority = capture
        with mock.patch.object(opt_in_writer.secrets, 'token_hex', side_effect=['a' * 32, 'b' * 32]) as nonce:
            self.writer.set_enabled(True)
            operation_id, _, _ = self.sequencer.unresolved()
            self.sequencer.reconcile(operation_id, 'applied')
            # Test-only simulated settlement; the real authority requires an
            # independent verifier and may not clear a reservation this way.
            with contextlib.closing(sqlite3.connect(authority.path)) as db, db:
                db.execute('DELETE FROM intents WHERE repository=101')
            self.writer.set_enabled(True)
        self.assertEqual(nonce.call_args_list, [mock.call(16), mock.call(16)])
        first, second = leases
        self.assertEqual(first[0][:-1], second[0][:-1])
        self.assertNotEqual(first[0], second[0])
        self.assertFalse(first[1].confirm(first[0]))
        self.assertFalse(first[1].confirm(second[0]))
        self.assertTrue(second[1].confirm(second[0]))

    def test_authority_failures_quarantine_and_stop_at_each_boundary(self):
        for failed in range(1, 7):
            with self.subTest(failed=failed), tempfile.TemporaryDirectory() as directory:
                seq = writer_sequencer.WriterSequencer.initialize_fresh_offline(
                    str(Path(directory) / 'seq.sqlite'), operator_attests_new_and_reviewed=True)
                class Authority(PermissiveAuthority):
                    def __init__(self):
                        self.calls = 0
                    def __call__(self, target):
                        return contextlib.nullcontext(self)
                    def confirm(self, target):
                        self.calls += 1
                        return False if self.calls == failed else True
                github = FakeGitHub()
                writer = opt_in_writer.OptInWriter(self.cfg, 'key', seq, token_authority=Authority())
                with mock.patch.object(app_host, 'GitHubClient', side_effect=github.client):
                    with self.assertRaises(opt_in_writer.OptInWriterError):
                        writer.set_enabled(True)
                self.assertEqual(seq.unresolved()[1:], ('mutation', 'uncertain'))
                self.assertEqual(any(c[0] == 'POST' for c in github.calls), failed > 2)
                self.assertEqual(any(c[0] == 'PATCH' for c in github.calls), failed > 4)
                self.assertEqual(any(c[0] == 'REVOKE' for c in github.calls), failed > 2)

    def test_authority_suppression_and_nonliteral_confirmation_fail_closed(self):
        class Suppressing(PermissiveAuthority):
            def __call__(self, target):
                return self
            def __enter__(self):
                return self
            def confirm(self, target):
                return True
            def __exit__(self, *args):
                return True
        self.writer.token_authority = Suppressing()
        self.github.patch_failure = OSError('possibly sent')
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)
        self.assertEqual(self.sequencer.unresolved()[1:], ('mutation', 'uncertain'))
        self.assertEqual(self.github.calls.count(('REVOKE',)), 1)
        with tempfile.TemporaryDirectory() as directory:
            seq = writer_sequencer.WriterSequencer.initialize_fresh_offline(
                str(Path(directory) / 'seq.sqlite'), operator_attests_new_and_reviewed=True)
            authority = PermissiveAuthority()
            authority.confirm = lambda target: 1
            writer = opt_in_writer.OptInWriter(self.cfg, 'key', seq, token_authority=authority)
            before = list(self.github.calls)
            with self.assertRaises(opt_in_writer.OptInWriterError):
                writer.set_enabled(True)
            self.assertEqual(self.github.calls, before)

    def test_ambiguous_revocation_retains_shared_barrier_and_blocks_other_writers(self):
        authority = BoundFixtureAuthority(
            str(Path(self.temp.name) / 'authority.sqlite'))
        self.writer.token_authority = authority
        self.github.revoke_failure = OSError('revocation response lost')
        with self.assertRaises(opt_in_writer.OptInWriterError):
            self.writer.set_enabled(True)
        self.assertEqual(self.sequencer.unresolved()[1:], ('mutation', 'uncertain'))
        self.assertTrue(authority.blocked())
        self.assertEqual(self.github.calls.count(('REVOKE',)), 1)
        self.assertEqual(len([c for c in self.github.calls if c[0] == 'PATCH']), 1)

    def test_host_and_optin_writer_compete_for_same_repository_barrier(self):
        for first in ('writer', 'callback'):
            with self.subTest(first=first), tempfile.TemporaryDirectory() as directory:
                authority = BoundFixtureAuthority(str(Path(directory) / 'authority.sqlite'))
                fixture = test_app_host.AppHostTests()
                fixture.setUp()
                try:
                    host = fixture.host(lambda *_: True, lambda snapshot, _: contextlib.nullcontext(FakeAdmission(snapshot)))
                    host.token_authority = authority
                    seq = writer_sequencer.WriterSequencer.initialize_fresh_offline(
                        str(Path(directory) / 'seq.sqlite'), operator_attests_new_and_reviewed=True)
                    github = FakeGitHub()
                    writer = opt_in_writer.OptInWriter(self.cfg, 'key', seq, token_authority=authority)
                    with mock.patch.object(app_host, 'GitHubClient', side_effect=github.client):
                        if first == 'writer':
                            writer.set_enabled(True)
                            fixture.send(host)
                            host.process_one()
                            self.assertEqual(fixture.github.posts, [])
                            self.assertEqual(fixture.state(), [('needs_reconciliation',)])
                        else:
                            fixture.send(host)
                            host.process_one()
                            self.assertEqual(len(fixture.github.posts), 1)
                            with self.assertRaises(opt_in_writer.OptInWriterError):
                                writer.set_enabled(True)
                            self.assertEqual(github.calls, [])
                    self.assertTrue(authority.blocked())
                finally:
                    fixture.doCleanups()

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
            self.writer._installation_client(PermissiveAuthority(), ())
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
                    writer = opt_in_writer.OptInWriter(self.cfg, 'key', seq, token_authority=PermissiveAuthority())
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
