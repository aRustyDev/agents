import base64
import contextlib
import hashlib
import hmac
import importlib.util
import io
import json
from pathlib import Path
import select
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest import mock

PATH = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(PATH))
import app_host
import host_runner
import policy
from test_release_protection import GitHubFixture, FakeAdmission, fake_authorization


def fake_token_authority(target):
    # Synthetic control only; no durable reservation or writer exclusion.
    return contextlib.nullcontext(SimpleNamespace(confirm=lambda observed: observed == target))


class AppHostTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = str(Path(self.temp.name) / 'deliveries.sqlite')
        self.store = app_host.Store.initialize_fresh_offline(self.db, operator_attests_new_and_reviewed=True)
        self.secret = b'test-webhook-secret'
        self.config = policy.Config('acme', 'project', 101, 19, 'main', 'release', 23,
                                    'REPO_INIT_RELEASE_ENABLED', (policy.WorkflowRule(7, '.github/workflows/proposal.yml', 'push', 'bootstrap'),))
        self.payload = {'action': 'requested', 'environment': 'release', 'repository': {'id': 101, 'full_name': 'acme/project'},
                        'installation': {'id': 19}, 'deployment': {'id': 33}, 'sha': 'a' * 40,
                        'ref': 'refs/heads/main', 'event': 'push',
                        'deployment_callback_url': 'https://api.github.com/repos/acme/project/actions/runs/42/deployment_protection_rule'}
        self.body = json.dumps(self.payload).encode()
        self.sig = 'sha256=' + hmac.new(self.secret, self.body, hashlib.sha256).hexdigest()
        self.github = GitHubFixture()

    def environment(self, **kwargs):
        result = {'REQUEST_METHOD': 'POST', 'PATH_INFO': '/webhook', 'wsgi.url_scheme': 'https',
                  'CONTENT_LENGTH': str(len(self.body)), 'wsgi.input': io.BytesIO(self.body),
                  'HTTP_X_GITHUB_DELIVERY': '12345678-1234-1234-1234-123456789abc',
                  'HTTP_X_GITHUB_EVENT': 'deployment_protection_rule', 'HTTP_X_HUB_SIGNATURE_256': self.sig}
        result.update(kwargs)
        return result

    def send(self, host, **kwargs):
        status = []
        host(self.environment(**kwargs), lambda value, headers: status.append(value))
        return status[0]

    def host(self, verifier=None, fence=None):
        return app_host.WebhookHost(self.config, self.secret, self.store, lambda: self.github, verifier, fence,
                                    fake_authorization, token_authority=fake_token_authority)

    def state(self):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            return db.execute('SELECT status FROM deliveries').fetchall()

    def test_webhook_rejects_invalid_tls_signature_and_oversize_before_enqueue(self):
        host = self.host()
        self.assertEqual(self.send(host, **{'wsgi.url_scheme': 'http', 'HTTP_X_FORWARDED_PROTO': 'https'}), '403 Forbidden')
        self.assertEqual(self.send(host, HTTP_X_HUB_SIGNATURE_256='sha256=' + '0' * 64), '400 Bad Request')
        self.assertEqual(self.send(host, CONTENT_LENGTH=str(app_host.MAX_BODY + 1)), '413 Payload Too Large')
        self.assertEqual(self.state(), [])

    def test_signed_ping_acknowledges_without_queue_or_callback(self):
        ping = json.dumps({'zen': 'Keep it logically awesome', 'hook_id': 42}).encode()
        signature = 'sha256=' + hmac.new(self.secret, ping, hashlib.sha256).hexdigest()
        args = {'HTTP_X_GITHUB_EVENT': 'ping', 'HTTP_X_HUB_SIGNATURE_256': signature,
                'CONTENT_LENGTH': str(len(ping)), 'wsgi.input': io.BytesIO(ping)}
        host = self.host()
        self.assertEqual(self.send(host, **args), '200 OK')
        self.assertEqual(self.state(), [])
        self.assertEqual(self.github.posts, [])
        self.assertFalse(host.process_one())
        args['wsgi.input'] = io.BytesIO(ping)
        args['HTTP_X_HUB_SIGNATURE_256'] = 'sha256=' + '0' * 64
        self.assertEqual(self.send(host, **args), '400 Bad Request')
        self.assertEqual(self.state(), [])

    def test_signed_ping_rejects_non_object_json(self):
        ping = b'[]'
        signature = 'sha256=' + hmac.new(self.secret, ping, hashlib.sha256).hexdigest()
        self.assertEqual(self.send(self.host(), HTTP_X_GITHUB_EVENT='ping',
                                   HTTP_X_HUB_SIGNATURE_256=signature,
                                   CONTENT_LENGTH=str(len(ping)),
                                   **{'wsgi.input': io.BytesIO(ping)}), '400 Bad Request')
        self.assertEqual(self.state(), [])

    def test_durable_replay_detection_and_missing_controls_block_approval(self):
        host = self.host()
        self.assertEqual(self.send(host), '202 Accepted')
        self.assertEqual(self.send(host), '202 Accepted')
        self.assertEqual(self.send(host, HTTP_X_GITHUB_DELIVERY='ffffffff-ffff-ffff-ffff-ffffffffffff'), '503 Service Unavailable')
        self.assertEqual(len(self.state()), 1)
        self.assertTrue(host.process_one())
        self.assertEqual(self.state(), [('needs_reconciliation',)])
        self.assertEqual(self.github.posts, [])
        self.assertFalse(host.process_one())

    def test_authenticated_delivery_id_conflict_is_not_acknowledged_as_duplicate(self):
        host = self.host()
        self.assertEqual(self.send(host), '202 Accepted')
        other = dict(self.payload, deployment_callback_url=(
            'https://api.github.com/repos/acme/project/actions/runs/43/deployment_protection_rule'))
        raw = json.dumps(other).encode()
        signature = 'sha256=' + hmac.new(self.secret, raw, hashlib.sha256).hexdigest()
        self.assertEqual(self.send(host, HTTP_X_HUB_SIGNATURE_256=signature,
                                   CONTENT_LENGTH=str(len(raw)), **{'wsgi.input': io.BytesIO(raw)}),
                         '503 Service Unavailable')
        self.assertEqual(len(self.state()), 1)
        self.assertEqual(self.store.claim()[:2], ('12345678-1234-1234-1234-123456789abc', self.body))

    def test_replay_resigned_after_secret_rotation_requires_investigation(self):
        host = self.host()
        self.assertEqual(self.send(host), '202 Accepted')
        host.secret = b'rotated-webhook-secret'
        signature = 'sha256=' + hmac.new(host.secret, self.body, hashlib.sha256).hexdigest()
        self.assertEqual(self.send(host, HTTP_X_HUB_SIGNATURE_256=signature), '503 Service Unavailable')
        self.assertEqual(len(self.state()), 1)

    def test_unexpected_insert_integrity_error_is_not_acknowledged_as_duplicate(self):
        class FailingInsert(sqlite3.Connection):
            def execute(self, sql, *args, **kwargs):
                if sql.startswith('INSERT INTO deliveries'):
                    raise sqlite3.IntegrityError('synthetic unexpected constraint failure')
                return super().execute(sql, *args, **kwargs)

        with mock.patch.object(self.store, '_connect',
                               side_effect=lambda: sqlite3.connect(self.db, factory=FailingInsert)):
            self.assertEqual(self.send(self.host()), '503 Service Unavailable')
        self.assertEqual(self.state(), [])

    def test_fixture_qualified_policy_runs_once_and_awaits_reconciliation(self):
        host = self.host(lambda snapshot, github: True,
                         lambda snapshot, github: contextlib.nullcontext(FakeAdmission(snapshot)))
        self.assertEqual(self.send(host), '202 Accepted')
        self.assertTrue(host.process_one())
        self.assertEqual(self.state(), [('awaiting_reconciliation',)])
        self.assertEqual(len(self.github.posts), 1)
        self.assertFalse(host.process_one())

    def test_successful_callback_blocks_distinct_later_delivery_after_restart(self):
        host = self.host(lambda snapshot, github: True,
                         lambda snapshot, github: contextlib.nullcontext(FakeAdmission(snapshot)))
        self.assertEqual(self.send(host), '202 Accepted')
        self.assertTrue(host.process_one())
        self.assertEqual(len(self.github.posts), 1)
        later = dict(self.payload, fixture_nonce='later-deployment-request')
        raw = json.dumps(later).encode()
        signature = 'sha256=' + hmac.new(self.secret, raw, hashlib.sha256).hexdigest()
        self.assertEqual(self.send(host, HTTP_X_GITHUB_DELIVERY='ffffffff-ffff-ffff-ffff-ffffffffffff',
                                   HTTP_X_HUB_SIGNATURE_256=signature, CONTENT_LENGTH=str(len(raw)),
                                   **{'wsgi.input': io.BytesIO(raw)}), '202 Accepted')
        host.store = app_host.Store(self.db)
        self.assertFalse(host.process_one())
        self.assertEqual(len(self.github.posts), 1)
        self.assertEqual(self.state(), [('awaiting_reconciliation',), ('queued',)])

    def test_unexpected_success_status_quarantines_callback(self):
        from test_host_scope_status import Response
        client = app_host.GitHubClient('https://api.github.com', 'test-token')
        client.opener = SimpleNamespace(open=lambda *args, **kwargs: Response(202))
        self.github.post = client.post
        host = self.host(lambda snapshot, github: True,
                         lambda snapshot, github: contextlib.nullcontext(FakeAdmission(snapshot)))
        self.assertEqual(self.send(host), '202 Accepted')
        self.assertTrue(host.process_one())
        self.assertEqual(self.state(), [('needs_reconciliation',)])
        self.assertFalse(host.process_one())

    def test_ambiguous_callback_never_automatically_retries(self):
        def fail(path, data):
            raise OSError('lost reply')
        self.github.post = fail
        host = self.host(lambda snapshot, github: True,
                         lambda snapshot, github: contextlib.nullcontext(FakeAdmission(snapshot)))
        self.send(host)
        self.assertTrue(host.process_one())
        self.assertFalse(host.process_one())
        self.assertEqual(self.state(), [('needs_reconciliation',)])

    def test_distinct_delivery_is_quarantined_after_lost_callback_and_restart(self):
        first_delivery = '12345678-1234-1234-1234-123456789abc'
        calls = []
        def lost_response(path, data):
            calls.append((path, data))  # The simulated callback may have succeeded.
            raise OSError('lost reply')
        self.github.post = lost_response
        host = self.host(lambda snapshot, github: True,
                         lambda snapshot, github: contextlib.nullcontext(FakeAdmission(snapshot)))
        self.assertEqual(self.send(host), '202 Accepted')
        self.assertTrue(host.process_one())
        other = dict(self.payload, fixture_nonce='distinct-body')
        raw = json.dumps(other).encode()
        sig = 'sha256=' + hmac.new(self.secret, raw, hashlib.sha256).hexdigest()
        self.assertEqual(self.send(host, HTTP_X_GITHUB_DELIVERY='ffffffff-ffff-ffff-ffff-ffffffffffff',
                                   HTTP_X_HUB_SIGNATURE_256=sig, CONTENT_LENGTH=str(len(raw)),
                                   **{'wsgi.input': io.BytesIO(raw)}), '202 Accepted')
        restarted = app_host.Store(self.db)
        self.assertIsNone(restarted.claim())
        self.assertEqual(self.state(), [('needs_reconciliation',), ('queued',)])
        self.assertEqual(len(calls), 1)
        # This operator action is valid only after independently resolving the
        # uncertain callback; the run remains permanently quarantined.
        restarted.reconcile(first_delivery)
        self.assertIsNone(restarted.claim())

    def test_crash_reservation_blocks_all_runs_across_restart(self):
        for delivery, body, run in [('one', b'one', 42), ('two', b'two', 42), ('three', b'three', 43)]:
            self.assertTrue(self.store.enqueue(delivery, body, 'signature', 'event', 101, run))
        self.assertEqual(self.store.claim()[0], 'one')
        restarted = app_host.Store(self.db)
        self.assertIsNone(restarted.claim())
        with self.assertRaises(app_host.HostError):
            restarted.reconcile('one')  # A processing worker may still be active.
        self.assertIsNone(restarted.claim())

    def test_process_killed_during_fake_revocation_blocks_other_run_after_restart(self):
        # This only exercises local durable state, not GitHub revocation or drain.
        self.assertTrue(self.store.enqueue('first', b'first', 'signature', 'event', 101, 42))
        self.assertTrue(self.store.enqueue('other', b'other', 'signature', 'event', 101, 43))
        script = r'''
import signal, sys
sys.path.insert(0, sys.argv[1])
import app_host
store = app_host.Store(sys.argv[2])
assert store.claim()[0] == 'first'
class FakeIssuedToken:
    def revoke_installation_token(self):
        print('fake-revocation-started', flush=True)
        signal.pause()
with app_host.installation_token_lease(FakeIssuedToken()):
    pass
'''
        proc = subprocess.Popen([sys.executable, '-c', script, str(PATH), self.db],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            ready, _, _ = select.select([proc.stdout], [], [], 5)
            self.assertTrue(ready, 'fake revocation did not start')
            self.assertEqual(proc.stdout.readline().strip(), 'fake-revocation-started')
        finally:
            proc.kill()
            proc.communicate(timeout=5)
        restarted = app_host.Store(self.db)
        self.assertIsNone(restarted.claim())
        self.assertEqual(self.state(), [('processing',), ('queued',)])
        with self.assertRaises(app_host.HostError):
            restarted.reconcile('first')  # Processing requires offline investigation.
        self.assertIsNone(restarted.claim())

    def test_uncertain_outcome_blocks_other_runs_until_reconciliation(self):
        for delivery, body, run in [('one', b'one', 42), ('two', b'two', 42), ('three', b'three', 43)]:
            self.assertTrue(self.store.enqueue(delivery, body, 'signature', 'event', 101, run))
        self.assertEqual(self.store.claim()[0], 'one')
        self.store.finish('one', 'needs_reconciliation')
        restarted = app_host.Store(self.db)
        self.assertIsNone(restarted.claim())
        restarted.reconcile('one')  # Only after independent outcome investigation.
        self.assertEqual(restarted.claim()[0], 'three')
        restarted.finish('three', 'awaiting_reconciliation')
        restarted.reconcile('three')
        self.assertIsNone(restarted.claim())  # The original run remains tombstoned.

    def test_success_blocks_unrelated_run_until_reconciled(self):
        for delivery, body, run in [('one', b'one', 42), ('two', b'two', 42), ('three', b'three', 43)]:
            self.assertTrue(self.store.enqueue(delivery, body, 'signature', 'event', 101, run))
        self.assertEqual(self.store.claim()[0], 'one')
        self.store.finish('one', 'awaiting_reconciliation')
        restarted = app_host.Store(self.db)
        self.assertIsNone(restarted.claim())
        restarted.reconcile('one')
        self.assertEqual(self.store.claim()[0], 'three')
        self.store.finish('three', 'awaiting_reconciliation')
        self.store.reconcile('three')
        self.assertIsNone(self.store.claim())

    def test_simulated_queue_rollback_can_erase_run_quarantine(self):
        # Counterexample: an older valid database cannot prove it contains all
        # previously accepted callback decisions or reservations.
        old_database = Path(self.db).read_bytes()
        self.assertTrue(self.store.enqueue('one', b'one', 'signature', 'event', 101, 42))
        self.assertEqual(self.store.claim()[0], 'one')
        self.store.finish('one', 'needs_reconciliation')
        self.assertTrue(self.store.enqueue('two', b'two', 'signature', 'event', 101, 42))
        self.assertIsNone(self.store.claim())
        Path(self.db).write_bytes(old_database)
        restarted = app_host.Store(self.db)
        self.assertTrue(restarted.enqueue('three', b'three', 'signature', 'event', 101, 42))
        self.assertEqual(restarted.claim()[0], 'three')

    def test_concurrent_workers_cannot_claim_the_same_run(self):
        for delivery in ('one', 'two'):
            self.assertTrue(self.store.enqueue(delivery, delivery.encode(), 'signature', 'event', 101, 42))
        barrier = threading.Barrier(3)
        results = []
        def claim():
            barrier.wait()
            results.append(app_host.Store(self.db).claim())
        threads = [threading.Thread(target=claim) for _ in range(2)]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive())
        self.assertEqual(sum(result is not None for result in results), 1)
        self.assertEqual(sum(result is None for result in results), 1)

    def test_concurrent_workers_cannot_claim_different_runs(self):
        for delivery, run in (('one', 42), ('two', 43)):
            self.assertTrue(self.store.enqueue(delivery, delivery.encode(), 'signature', 'event', 101, run))
        barrier = threading.Barrier(3)
        results = []
        def claim():
            barrier.wait()
            results.append(app_host.Store(self.db).claim())
        threads = [threading.Thread(target=claim) for _ in range(2)]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive())
        self.assertEqual(sum(result is not None for result in results), 1)
        self.assertEqual(sum(result is None for result in results), 1)

    def test_unmapped_legacy_pending_delivery_blocks_all_claims(self):
        old_path = str(Path(self.temp.name) / 'legacy.sqlite')
        with sqlite3.connect(old_path) as db:
            db.execute("CREATE TABLE deliveries (delivery TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, "
                       "body BLOB NOT NULL, signature TEXT NOT NULL, event TEXT NOT NULL, status TEXT NOT NULL)")
            db.execute("INSERT INTO deliveries VALUES ('old', 'digest', X'00', 'sig', 'event', 'processing')")
        Path(old_path).chmod(0o600)
        with self.assertRaises(app_host.HostError):
            app_host.Store(old_path)
        old_store = app_host.Store.adopt_legacy_offline(old_path, operator_attests_stopped_and_drained=True)
        self.assertTrue(old_store.enqueue('new', b'new', 'signature', 'event', 101, 42))
        self.assertIsNone(old_store.claim())
        with self.assertRaises(app_host.HostError):
            old_store.reconcile('old')

    def test_missing_authorization_control_does_not_mint_or_approve(self):
        client_factory = mock.Mock(return_value=self.github)
        host = app_host.WebhookHost(self.config, self.secret, self.store, client_factory,
                                   lambda snapshot, github: True,
                                   lambda snapshot, github: contextlib.nullcontext(FakeAdmission(snapshot)))
        self.send(host)
        self.assertTrue(host.process_one())
        client_factory.assert_not_called()
        self.assertEqual(self.github.posts, [])
        self.assertEqual(self.state(), [('needs_reconciliation',)])

    def test_webhook_enqueue_remains_available_while_callback_is_locked(self):
        completed = threading.Event()
        host = self.host()
        statuses = []
        def submit():
            statuses.append(self.send(host))
            completed.set()
        with self.store.callback_lock((101, 42, 23)):
            thread = threading.Thread(target=submit)
            thread.start()
            acknowledged = completed.wait(2)
        thread.join(timeout=5)
        self.assertTrue(acknowledged, 'Webhook ingress blocked on callback lock')
        self.assertEqual(statuses, ['202 Accepted'])

    def test_store_rejects_unsafe_directory_and_symlinked_database(self):
        unsafe = Path(self.temp.name) / 'unsafe'
        unsafe.mkdir(mode=0o777)
        unsafe.chmod(0o777)
        with self.assertRaises(app_host.HostError):
            app_host.Store(unsafe / 'queue.sqlite')
        target = Path(self.temp.name) / 'actual'
        target.write_text('do not overwrite')
        link = Path(self.temp.name) / 'linked'
        link.symlink_to(target)
        with self.assertRaises(app_host.HostError):
            app_host.Store(link)
        self.assertEqual(target.read_text(), 'do not overwrite')

    def test_api_client_rejects_external_paths_and_redirects(self):
        client = app_host.GitHubClient('https://api.github.com', 'secret')
        for path in ('https://bad.test/', '//bad.test/', '/repos/a/../b', '/path?token=x'):
            with self.assertRaises(app_host.HostError):
                client.get(path)
        handler = app_host.NoRedirect()
        with self.assertRaises(app_host.HostError):
            handler.redirect_request(None, None, 302, '', None, 'https://bad.test/')

    def test_github_app_jwt_is_rsa_signed_with_short_expiry(self):
        key = Path(self.temp.name) / 'key.pem'
        public = Path(self.temp.name) / 'public.pem'
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048', '-out', str(key)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        with public.open('wb') as output:
            subprocess.run(['openssl', 'pkey', '-in', str(key), '-pubout'], stdout=output, stderr=subprocess.DEVNULL, check=True)
        token = app_host.app_jwt('1234', key, now=1000)
        header, payload, signature = token.split('.')
        decode = lambda value: base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))
        self.assertEqual(json.loads(decode(header))['alg'], 'RS256')
        self.assertEqual(json.loads(decode(payload)), {'iat': 940, 'exp': 1540, 'iss': '1234'})
        sig_path = Path(self.temp.name) / 'signature'
        sig_path.write_bytes(decode(signature))
        result = subprocess.run(['openssl', 'dgst', '-sha256', '-verify', str(public), '-signature', str(sig_path)],
                                input=(header + '.' + payload).encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0)

    def test_installation_token_is_narrowed_and_scope_checked(self):
        permissions = {'deployments': 'write', 'actions': 'read', 'actions_variables': 'read'}
        response = {'token': 'temporary-token', 'repositories': [{'id': 101}], 'permissions': permissions}
        clients = []
        class FakeClient:
            def __init__(self, origin, token):
                self.token = token
                self.revoked = False
                clients.append(self)
            def get(self, path):
                if path == '/app':
                    return {'id': 22}
                return {'id': 19, 'app_id': 22}
            def post(self, path, body):
                self.path = path
                self.body = body
                return response
            def revoke_installation_token(self):
                self.revoked = True
        with mock.patch.object(app_host, 'GitHubClient', FakeClient), mock.patch.object(app_host, 'app_jwt', return_value='app-jwt'):
            identity = {'policy_app_id': 22, 'release_app_id': 23, 'release_installation_id': 20}
            result = app_host.installation_client(self.config, '22', 'key', permissions, **identity)
            self.assertEqual(result.token, 'temporary-token')
            self.assertFalse(result.revoked)
            self.assertEqual(clients[0].body['repository_ids'], [101])
            self.assertEqual(clients[0].body['permissions']['actions_variables'], 'read')
            self.assertNotIn('variables', clients[0].body['permissions'])
            with self.assertRaises(app_host.HostError):
                app_host.installation_client(self.config, '22', 'key',
                                             {'deployments': 'write', 'actions': 'read', 'variables': 'read'},
                                             **identity)
            response['repositories'] = [{'id': 102}]
            with self.assertRaises(app_host.HostError):
                app_host.installation_client(self.config, '22', 'key', permissions, **identity)
            self.assertTrue(clients[-1].revoked)
            with self.assertRaises(app_host.HostError):
                app_host.installation_client(self.config, '22', 'key', {**permissions, 'contents': 'write'}, **identity)
            response['repositories'] = [{'id': 101}]
            with self.assertRaises(app_host.HostError):
                app_host.installation_client(self.config, '22', 'key', permissions, **{**identity, 'release_app_id': 22})
            with self.assertRaises(app_host.HostError):
                app_host.installation_client(self.config, '22', 'key', permissions, **{**identity, 'release_installation_id': 19})
            with self.assertRaises(app_host.HostError):
                app_host.installation_client(self.config, '22', 'key', permissions, **{**identity, 'policy_app_id': 24})

    def test_runner_requires_explicit_control_bundle_and_independent_app(self):
        settings = {
            'policy': {
                'owner': 'acme', 'repo': 'project', 'repository_id': 101,
                'installation_id': 19, 'default_branch': 'main',
                'environment_name': 'release', 'environment_id': 23,
                'opt_in_name': 'REPO_INIT_RELEASE_ENABLED',
                'rules': [{'workflow_id': 7, 'path': '.github/workflows/proposal.yml',
                           'event': 'push', 'operation': 'bootstrap'}],
            },
            'policy_app_id': 22, 'release_app_id': 23, 'release_installation_id': 20,
            'permissions': {'deployments': 'write', 'actions': 'read', 'actions_variables': 'read'},
        }
        runner_db = str(Path(self.temp.name) / 'runner.sqlite')
        app_host.Store.initialize_fresh_offline(runner_db, operator_attests_new_and_reviewed=True)
        with self.assertRaises(app_host.HostError):
            host_runner.build_host(settings, self.secret, 'key', runner_db, None)
        with self.assertRaises(app_host.HostError):
            host_runner.build_host(settings, self.secret, 'key', runner_db, lambda cfg: (lambda *_: True, None))
        with self.assertRaises(app_host.HostError):
            host_runner.build_host(settings, self.secret, 'key', runner_db,
                                   lambda cfg: (lambda *_: True, lambda *_: contextlib.nullcontext(), None))
        with self.assertRaises(app_host.HostError):
            host_runner.build_host(settings, self.secret, 'key', runner_db,
                                   lambda cfg: (lambda *_: True, lambda *_: contextlib.nullcontext(),
                                                fake_authorization))
        host = host_runner.build_host(settings, self.secret, 'key', runner_db,
                                      lambda cfg: (lambda *_: True, lambda *_: contextlib.nullcontext(),
                                                   fake_authorization, fake_token_authority))
        self.assertIsInstance(host, app_host.WebhookHost)
        settings['release_app_id'] = settings['policy_app_id']
        with self.assertRaises(app_host.HostError):
            host_runner.build_host(settings, self.secret, 'key', runner_db,
                                   lambda cfg: (lambda *_: True, lambda *_: contextlib.nullcontext(),
                                                fake_authorization, fake_token_authority))

    def test_runner_reports_worker_failure(self):
        config = Path(self.temp.name) / 'config.json'
        secret = Path(self.temp.name) / 'webhook-secret'
        config.write_text('{}')
        secret.write_bytes(self.secret)
        args = SimpleNamespace(config=str(config), webhook_secret_file=str(secret),
                               controls_module='trusted_controls', private_key_file='key',
                               database=self.db, tls_cert_file='cert', tls_key_file='tls-key',
                               bind='127.0.0.1', port=8443)
        class BrokenHost:
            def process_one(self):
                raise OSError('offline')
        class FakeServer:
            socket = object()
            base_environ = {}
            timeout = None
            def handle_request(self):
                time.sleep(0.01)
            def server_close(self):
                pass
        server = FakeServer()
        module = ModuleType('trusted_controls')
        module.build_controls = lambda cfg: None
        tls = mock.Mock()
        with mock.patch.dict(sys.modules, {'trusted_controls': module}), \
             mock.patch.object(host_runner, 'build_host', return_value=BrokenHost()), \
             mock.patch.object(host_runner, 'make_server', return_value=server), \
             mock.patch.object(host_runner.ssl, 'SSLContext', return_value=tls), \
             mock.patch.object(sys, 'stderr', new_callable=io.StringIO) as stderr:
            self.assertEqual(host_runner.run(args), 1)
            self.assertIn('Queue worker stopped; inspect storage before restart', stderr.getvalue())


if __name__ == '__main__':
    unittest.main()
