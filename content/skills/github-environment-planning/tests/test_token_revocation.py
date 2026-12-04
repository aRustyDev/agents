"""Offline tests for scoped installation-token settlement."""
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace
import unittest
from unittest import mock
from urllib import error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import app_host


class Response:
    def __init__(self, status):
        self.status = status
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, length):
        return b''


class TokenRevocationTests(unittest.TestCase):
    def test_exact_token_is_used_for_documented_delete_and_only_204_succeeds(self):
        client = app_host.GitHubClient('https://api.github.com', 'synthetic-installation-token')
        opener = mock.Mock()
        client.opener = opener
        opener.open.return_value = Response(204)
        self.assertIsNone(client.revoke_installation_token())
        req = opener.open.call_args.args[0]
        self.assertEqual((req.get_method(), req.full_url), ('DELETE', 'https://api.github.com/installation/token'))
        self.assertEqual(req.get_header('Authorization'), 'Bearer synthetic-installation-token')
        for status in (200, 202, 400, 500):
            with self.subTest(status=status):
                opener.open.return_value = Response(status)
                with self.assertRaises(app_host.HostError):
                    client.revoke_installation_token()
        opener.open.side_effect = error.URLError('synthetic-installation-token provider detail')
        with self.assertRaises(app_host.HostError) as result:
            client.revoke_installation_token()
        self.assertNotIn('synthetic-installation-token', str(result.exception))
        self.assertIsNone(result.exception.__cause__)

    def test_earlier_action_error_survives_failed_revocation(self):
        client = mock.Mock()
        client.revoke_installation_token.side_effect = OSError('sensitive provider detail')
        original = ValueError('original policy failure')
        with self.assertRaises(ValueError) as result:
            with app_host.installation_token_lease(client):
                raise original
        self.assertIs(result.exception, original)
        client.revoke_installation_token.assert_called_once_with()
        self.assertNotIn('sensitive provider detail', str(result.exception))

    def test_transport_traceback_does_not_expose_untrusted_credential(self):
        secret = 'synthetic-credential-in-provider-error'
        client = app_host.GitHubClient('https://api.github.com', 'test-token')
        client.opener = mock.Mock()
        client.opener.open.side_effect = error.URLError(secret)
        try:
            client.get('/app')
        except app_host.HostError as exc:
            rendered = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        else:
            self.fail('transport failure was accepted')
        self.assertNotIn(secret, rendered)

        class JsonResponse(Response):
            def read(self, length):
                return b'invalid'
        client.opener.open.side_effect = None
        client.opener.open.return_value = JsonResponse(200)
        with mock.patch.object(app_host.json, 'loads', side_effect=ValueError(secret)):
            try:
                client.get('/app')
            except app_host.HostError as exc:
                rendered = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            else:
                self.fail('malformed response was accepted')
        self.assertNotIn(secret, rendered)

    def test_missing_or_noncallable_revoker_never_enters_lease(self):
        for client in (SimpleNamespace(), SimpleNamespace(revoke_installation_token=None)):
            with self.subTest(client=client), self.assertRaises(app_host.HostError):
                with app_host.installation_token_lease(client):
                    self.fail('action ran without revocation capability')

    def test_policy_token_scope_failure_revokes_same_returned_token(self):
        cfg = SimpleNamespace(installation_id=19, repository_id=101, api_origin='https://api.github.com')
        permissions = {'deployments':'write', 'actions':'read', 'actions_variables':'read'}
        response = {'token':'issued-policy-token', 'repositories':[{'id':999}], 'permissions':permissions}
        revoked = []
        class FakeClient:
            def __init__(self, origin, token): self.token = token
            def get(self, path):
                return {'id':22} if path == '/app' else {'id':19, 'app_id':22}
            def post(self, path, body): return response
            def revoke_installation_token(self):
                revoked.append(self.token)
                raise OSError('sensitive provider detail')
        with mock.patch.object(app_host, 'GitHubClient', FakeClient), mock.patch.object(app_host, 'app_jwt', return_value='jwt'):
            with self.assertRaisesRegex(app_host.HostError, 'scope could not be verified') as result:
                app_host.installation_client(cfg, '22', 'key', permissions, policy_app_id=22,
                                             release_app_id=23, release_installation_id=20)
        self.assertEqual(revoked, ['issued-policy-token'])
        self.assertNotIn('sensitive provider detail', str(result.exception))

    def test_missing_or_malformed_token_cannot_be_assumed_revoked(self):
        for token in (None, '', 123, 'bad token'):
            with self.subTest(token=token), self.assertRaises(app_host.HostError):
                app_host.GitHubClient('https://api.github.com', token)


if __name__ == '__main__':
    unittest.main()
