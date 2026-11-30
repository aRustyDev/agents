import sys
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
        class FakeClient:
            def __init__(self, origin, token):
                self.token = token
            def get(self, path):
                return {'id': 22} if path == '/app' else {'id': 19, 'app_id': 22}
            def post(self, path, body):
                return response
        identity = {'policy_app_id': 22, 'release_app_id': 23, 'release_installation_id': 20}
        with mock.patch.object(app_host, 'GitHubClient', FakeClient), mock.patch.object(app_host, 'app_jwt', return_value='jwt'):
            self.assertEqual(app_host.installation_client(cfg, '22', 'key', requested, **identity).token, 'test-token')
            for extra in ({'contents': 'read'}, {'administration': 'admin'},
                          {'metadata': 'write'}, {'metadata': None}, {'actions': 'write'}):
                with self.subTest(extra=extra):
                    response['permissions'] = {**requested, 'metadata': 'read', **extra}
                    with self.assertRaises(app_host.HostError):
                        app_host.installation_client(cfg, '22', 'key', requested, **identity)
            response['permissions'] = {**requested}
            self.assertEqual(app_host.installation_client(cfg, '22', 'key', requested, **identity).token, 'test-token')


if __name__ == '__main__':
    unittest.main()
