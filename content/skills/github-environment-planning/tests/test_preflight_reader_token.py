"""Preflight must not mint deployment-write installation tokens."""
import copy
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / 'assets/release-protection'))
import app_host


class ReaderTokenTests(unittest.TestCase):
    def setUp(self):
        self.cfg = SimpleNamespace(installation_id=19, repository_id=101,
                                   api_origin='https://api.github.com')
        self.grants = {'metadata': 'read', 'actions': 'read', 'contents': 'read'}
        self.response = {'token': 'issued-reader-token', 'repositories': [{'id': 101}],
                         'permissions': dict(self.grants)}
        self.requests = []
        self.revoked = []
        outer = self

        class FakeClient:
            def __init__(self, origin, token):
                self.token = token
            def get(self, path):
                if path == '/app':
                    return {'id': 24}
                if path == '/app/installations/21':
                    return {'id': 21, 'app_id': 24, 'permissions': outer.grants}
                raise AssertionError('unexpected identity request')
            def post(self, path, body):
                outer.requests.append((path, copy.deepcopy(body)))
                if isinstance(outer.response, Exception):
                    raise outer.response
                return outer.response
            def revoke_installation_token(self):
                outer.revoked.append(self.token)
                if outer.revoke_error:
                    raise OSError('ambiguous revoke')

        self.revoke_error = False
        self.clients = mock.patch.object(app_host, 'GitHubClient', FakeClient)
        self.jwt = mock.patch.object(app_host, 'app_jwt', return_value='app-jwt')
        self.clients.start()
        self.jwt.start()
        self.addCleanup(self.clients.stop)
        self.addCleanup(self.jwt.stop)

    def issue(self, **overrides):
        data = dict(app_id=24, private_key_path='reader-key', installation_id=21,
                    policy_app_id=22, release_app_id=23, release_installation_id=20)
        data.update(overrides)
        return app_host.graph_installation_client(self.cfg, **data)

    def test_only_exact_read_grants_and_single_repository_are_requested(self):
        client = self.issue()
        self.assertEqual(client.token, 'issued-reader-token')
        self.assertEqual(self.requests, [('/app/installations/21/access_tokens',
                                         {'repository_ids': [101],
                                          'permissions': {'actions': 'read', 'contents': 'read'}})])
        with app_host.installation_token_lease(client):
            self.assertEqual(self.revoked, [])
        self.assertEqual(self.revoked, ['issued-reader-token'])

    def test_reader_identities_must_be_distinct(self):
        for overrides in ({'app_id': 22}, {'app_id': 23}, {'installation_id': 19},
                          {'installation_id': 20}, {'app_id': True}, {'installation_id': 0}):
            with self.subTest(overrides=overrides), self.assertRaises(app_host.HostError):
                self.issue(**overrides)
        self.assertEqual(self.requests, [])

    def test_rejects_unknown_or_write_installation_grants_before_issuance(self):
        for grants in (None, {}, {'actions': 'read', 'contents': 'read'},
                       {**self.grants, 'deployments': 'write'},
                       {**self.grants, 'actions': 'write'},
                       {**self.grants, 'issues': 'read'}):
            with self.subTest(grants=grants):
                self.grants = grants
                with self.assertRaises(app_host.HostError):
                    self.issue()
        self.assertEqual(self.requests, [])

    def test_returned_scope_mismatch_attempts_revocation_before_denying(self):
        self.response['permissions']['deployments'] = 'write'
        self.revoke_error = True
        with self.assertRaisesRegex(app_host.HostError, 'scope could not be verified'):
            self.issue()
        self.assertEqual(self.revoked, ['issued-reader-token'])

    def test_other_bad_returned_scopes_revoke_before_denying(self):
        originals = copy.deepcopy(self.response)
        bad_scopes = (
            {'repositories': [{'id': 999}]},
            {'repositories': [{'id': 101}, {'id': 102}]},
            {'permissions': {'actions': 'read'}},
            {'permissions': {**self.grants, 'contents': 'write'}},
        )
        for change in bad_scopes:
            with self.subTest(change=change):
                self.response = {**copy.deepcopy(originals), **change}
                self.revoked.clear()
                with self.assertRaises(app_host.HostError):
                    self.issue()
                self.assertEqual(self.revoked, ['issued-reader-token'])

    def test_lost_issuance_cannot_be_assumed_revoked(self):
        self.response = TimeoutError('lost response')
        with self.assertRaises(TimeoutError):
            self.issue()
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.revoked, [])

    def test_reader_lease_revokes_on_failure(self):
        client = self.issue()
        with self.assertRaisesRegex(ValueError, 'read failure'):
            with app_host.installation_token_lease(client):
                raise ValueError('read failure')
        self.assertEqual(self.revoked, ['issued-reader-token'])


if __name__ == '__main__':
    unittest.main()
