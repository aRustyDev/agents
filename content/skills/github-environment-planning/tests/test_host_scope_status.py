import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / 'assets/release-protection'))
import app_host


class Response:
    def __init__(self, status, body=b''):
        self.status = status
        self.body = body
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, limit):
        return self.body


class HostScopeStatusTests(unittest.TestCase):
    def test_standalone_import_and_missing_optional_reader_dependencies(self):
        source = Path(__file__).parents[1] / 'assets/release-protection'
        program = '''
import sys
sys.path.insert(0, sys.argv[1])
import app_host
client = app_host.GitHubClient("https://api.github.com", "test-token")
try:
    client.list_attempt_jobs("acme", "project", 101, 42, 2, max_jobs=2)
except app_host.HostError as exc:
    assert str(exc) == "Attempt jobs reader dependencies unavailable"
else:
    raise AssertionError("missing reader dependency was accepted")
'''
        for include_reader in (False, True):
            with self.subTest(include_reader=include_reader), tempfile.TemporaryDirectory() as directory:
                for name in ('app_host.py', 'policy.py', 'writer_sequencer.py'):
                    shutil.copy2(source / name, directory)
                if include_reader:
                    shutil.copy2(source / 'graph_github.py', directory)
                result = subprocess.run([sys.executable, '-I', '-c', program, directory],
                                        text=True, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)

    @staticmethod
    def json_response(value):
        return Response(200, json.dumps(value).encode())

    def test_attempt_jobs_use_scoped_client_and_exact_paginated_paths(self):
        client = app_host.GitHubClient('https://api.github.com', 'test-token')
        jobs = [{'id': i, 'run_id': 42, 'run_attempt': 2} for i in range(1, 102)]
        client.opener = mock.Mock()
        client.opener.open.side_effect = [self.json_response({'id': 101}),
            self.json_response({'total_count': 101, 'jobs': jobs[:100]}),
            self.json_response({'total_count': 101, 'jobs': jobs[100:]})]
        listing = client.list_attempt_jobs('acme', 'project', 101, 42, 2, max_jobs=101)
        self.assertTrue(listing.complete)
        self.assertEqual(listing.jobs, tuple(jobs))
        requests = [call.args[0] for call in client.opener.open.call_args_list]
        self.assertEqual([req.full_url for req in requests], [
            'https://api.github.com/repos/acme/project',
            'https://api.github.com/repos/acme/project/actions/runs/42/attempts/2/jobs?per_page=100&page=1',
            'https://api.github.com/repos/acme/project/actions/runs/42/attempts/2/jobs?per_page=100&page=2'])
        self.assertTrue(all(req.get_header('Authorization') == 'Bearer test-token' for req in requests))

    def test_attempt_jobs_fail_closed_on_identity_pagination_and_bounds(self):
        client = app_host.GitHubClient('https://api.github.com', 'test-token')
        first = [{'id': i, 'run_id': 42, 'run_attempt': 2} for i in range(1, 101)]
        scenarios = [
            [{'id': 102}],
            [{'id': 101}, {'total_count': 3, 'jobs': first[:3]}],
            [{'id': 101}, {'total_count': 101, 'jobs': first},
             {'total_count': 102, 'jobs': [{'id': 101, 'run_id': 42, 'run_attempt': 2}]}],
            [{'id': 101}, {'total_count': 101, 'jobs': first},
             {'total_count': 101, 'jobs': [first[0]]}],
            [{'id': 101}, {'total_count': 1, 'jobs': [{'id': 1, 'run_id': 42, 'run_attempt': 1}]}],
        ]
        for index, pages in enumerate(scenarios):
            with self.subTest(index=index):
                client.opener = mock.Mock()
                client.opener.open.side_effect = [self.json_response(value) for value in pages]
                limit = 2 if index == 1 else 101
                with self.assertRaises(app_host.HostError):
                    client.list_attempt_jobs('acme', 'project', 101, 42, 2, max_jobs=limit)
                self.assertEqual(client.opener.open.call_count, len(pages))
        for owner, repo, identifier, run, attempt, limit in [
                ('attacker.example/path', 'project', 101, 42, 2, 2),
                ('acme', '..', 101, 42, 2, 2), ('acme', 'project', 101, True, 2, 2),
                ('acme', 'project', 101, 42, 2, 0)]:
            with self.subTest(owner=owner, repo=repo, limit=limit):
                client.opener = mock.Mock()
                with self.assertRaises(app_host.HostError):
                    client.list_attempt_jobs(owner, repo, identifier, run, attempt, max_jobs=limit)
                client.opener.open.assert_not_called()

    def test_attempt_jobs_reject_redirects_and_perform_fresh_reads(self):
        client = app_host.GitHubClient('https://api.github.com', 'test-token')
        with self.assertRaises(app_host.HostError):
            app_host.NoRedirect().redirect_request(None, None, 302, '', {}, 'https://attacker.example')
        client.opener = mock.Mock()
        job = {'id': 1, 'run_id': 42, 'run_attempt': 2}
        client.opener.open.side_effect = [self.json_response({'id': 101}),
            self.json_response({'total_count': 1, 'jobs': [job]}),
            self.json_response({'id': 101}), self.json_response({'total_count': 0, 'jobs': []})]
        self.assertEqual(client.list_attempt_jobs('acme', 'project', 101, 42, 2, max_jobs=2).jobs, (job,))
        self.assertEqual(client.list_attempt_jobs('acme', 'project', 101, 42, 2, max_jobs=2).jobs, ())
        self.assertEqual(client.opener.open.call_count, 4)

    def test_only_callback_requires_204(self):
        client = app_host.GitHubClient('https://api.github.com', 'test-token')
        path = '/repos/acme/project/actions/runs/42/deployment_protection_rule'
        for status in (200, 201, 202, 206):
            with self.subTest(status=status):
                client.opener = SimpleNamespace(open=lambda *args, status=status, **kwargs: Response(status))
                with self.assertRaises(app_host.HostError):
                    client.post(path, {'environment_name': 'release', 'state': 'approved'})
        client.opener = SimpleNamespace(open=lambda *args, **kwargs: Response(204))
        self.assertIsNone(client.post(path, {'environment_name': 'release', 'state': 'approved'}))
        client.opener = SimpleNamespace(open=lambda *args, **kwargs: Response(201, b'{"ok":true}'))
        self.assertEqual(client.post('/app/installations/19/access_tokens', {}), {'ok': True})

    def test_returned_token_cannot_gain_unrequested_permissions(self):
        cfg = SimpleNamespace(installation_id=19, repository_id=101, api_origin='https://api.github.com')
        requested = {'deployments': 'write', 'actions': 'read', 'actions_variables': 'read'}
        response = {'token': 'test-token', 'repositories': [{'id': 101}],
                    'permissions': {**requested, 'metadata': 'read'}}
        revocations = []
        class FakeClient:
            def __init__(self, origin, token):
                self.token = token
            def get(self, path):
                return {'id': 22} if path == '/app' else {'id': 19, 'app_id': 22}
            def post(self, path, body):
                return response
            def revoke_installation_token(self):
                revocations.append(self.token)
        identity = {'policy_app_id': 22, 'release_app_id': 23, 'release_installation_id': 20}
        with mock.patch.object(app_host, 'GitHubClient', FakeClient), mock.patch.object(app_host, 'app_jwt', return_value='jwt'):
            self.assertEqual(app_host.installation_client(cfg, '22', 'key', requested, **identity).token, 'test-token')
            for extra in ({'contents': 'read'}, {'administration': 'admin'},
                          {'metadata': 'write'}, {'metadata': None}, {'actions': 'write'}):
                with self.subTest(extra=extra):
                    response['permissions'] = {**requested, 'metadata': 'read', **extra}
                    with self.assertRaises(app_host.HostError):
                        app_host.installation_client(cfg, '22', 'key', requested, **identity)
            self.assertEqual(revocations, ['test-token'] * 5)
            response['permissions'] = {**requested}
            self.assertEqual(app_host.installation_client(cfg, '22', 'key', requested, **identity).token, 'test-token')


if __name__ == '__main__':
    unittest.main()
