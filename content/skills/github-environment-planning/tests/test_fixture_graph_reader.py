import base64
import json
import unittest

import test_shared_fixture_journal as fixture
import fixture_effect_broker as broker


class Transport:
    def __init__(self):
        self.calls = []
        self.fail_get = False
        self.fail_revoke = False

    def request(self, req, credential):
        self.calls.append((req.method, req.path, credential))
        if req.method == 'POST':
            permissions = json.loads(req.body)['permissions']
            return 201, json.dumps({'token': 'secret-token', 'permissions': {**permissions, 'metadata': 'read'},
                                    'repositories': [{'id': 101}]}).encode()
        if req.method == 'DELETE':
            if self.fail_revoke:
                raise TimeoutError('unknown revoke')
            return 204, b''
        if self.fail_get:
            raise TimeoutError('graph read failed')
        if req.path == '/repos/owner/disposable-fixture':
            return 200, b'{"id":101}'
        if '/jobs?' in req.path:
            return 200, json.dumps({'total_count': 1, 'jobs': [{'id': 10, 'run_id': 12, 'run_attempt': 1}]}).encode()
        if '/contents/' in req.path:
            return 200, json.dumps({'type': 'file', 'path': '.github/workflows/test.yml', 'encoding': 'base64',
                                    'size': 3, 'content': base64.b64encode(b'abc').decode()}).encode()
        raise AssertionError('unexpected path')


class GraphReaderTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture.SharedJournalTests()
        self.fixture.setUp()
        self.scope = self.fixture.release()
        self.transport = Transport()
        self.broker = broker.FixtureEffectBroker(fixture.REPOSITORY, fixture.APPS, self.fixture.journal,
                                                 transport=self.transport)

    def test_graph_reader_is_scoped_and_journals_revoke(self):
        with self.broker.graph_reader(self.scope, 'app-jwt', '.github/workflows/test.yml') as reader:
            self.assertEqual(reader.list_jobs(12, 1).total_count, 1)
            self.assertEqual(reader.read_workflow('.github/workflows/test.yml', 'a' * 40), b'abc')
            with self.assertRaises(broker.EffectError):
                reader.list_jobs(13, 1)
            with self.assertRaises(broker.EffectError):
                reader.read_workflow('.github/workflows/other.yml', 'a' * 40)
            with self.assertRaises(broker.EffectError):
                reader._get('/actions/secrets')
        with self.assertRaises(broker.EffectError):
            reader.list_jobs(12, 1)
        state = self.fixture.make()._effect_state()[-2]
        self.assertEqual({x.kind for status, x in state.values() if status == 'effect_observed'}, {'token_mint', 'token_revoke'})
        self.assertNotIn(b'secret-token', b''.join(self.fixture.client.entries))

    def test_reader_error_still_revokes_and_unknown_revoke_holds(self):
        self.transport.fail_get = True
        with self.assertRaises(broker.EffectError):
            with self.broker.graph_reader(self.scope, 'app-jwt', '.github/workflows/test.yml') as reader:
                reader.list_jobs(12, 1)
        self.assertEqual(self.transport.calls[-1][0], 'DELETE')
        self.setUp()
        self.transport.fail_revoke = True
        with self.assertRaises(broker.EffectError):
            with self.broker.graph_reader(self.scope, 'app-jwt', '.github/workflows/test.yml'):
                pass
        self.assertIsNotNone(self.fixture.make()._effect_state()[-1])

    def test_policy_lease_lists_only_reserved_attempt(self):
        lease = self.broker.mint(self.scope, '1' * 32, fixture.POLICY, 'app-jwt')
        self.assertEqual(self.broker.list_attempt_jobs(lease, 12, 1).total_count, 1)
        with self.assertRaises(broker.EffectError):
            self.broker.list_attempt_jobs(lease, 12, 2)
        self.broker.revoke(lease, '2' * 32)
        with self.assertRaises(broker.EffectError):
            self.broker.list_attempt_jobs(lease, 12, 1)

    def test_mutable_inherited_attributes_cannot_retarget(self):
        with self.broker.graph_reader(self.scope, 'app-jwt', '.github/workflows/test.yml', max_jobs=1) as reader:
            reader.prefix = '/repos/attacker/other'
            reader.repository_id = 999
            reader.origin = 'https://attacker.invalid'
            with self.assertRaises(AttributeError):
                reader.max_jobs = 10000
            self.assertEqual(reader.list_jobs(12, 1).total_count, 1)
            self.assertTrue(all(path.startswith('/repos/owner/disposable-fixture')
                                for method, path, _ in self.transport.calls if method == 'GET'))


if __name__ == '__main__':
    unittest.main()
