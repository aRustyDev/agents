from dataclasses import replace
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_dynamodb_journal as dynamo
import experimental_repository_reservation as reservations
import fixture_effect_broker as broker
import fixture_effect_journal as journal
import fixture_opt_in_writer as opt_in
from test_experimental_dynamodb_journal import FakeClient, ARN, TABLE_ID


ORIGIN = 'https://api.github.com'
ROLE = 'AROAABCDEFGHIJKLMNOP'
INCARNATION = 'b' * 64
OPERATION = 'request_1234567890'
REPOSITORY = broker.binding.Repository(101, 'owner', 'disposable-fixture', 'release', 'OPT_IN')
APPS = tuple(broker.App(i, i + 10, role) for i, role in enumerate(broker._GRANTS, 1))
WRITER = next(app for app in APPS if app.role == 'writer')
POLICY = next(app for app in APPS if app.role == 'policy')


class TestEffectJournal(unittest.TestCase):
    def setUp(self):
        client = FakeClient()
        self.store = dynamo.DynamoJournal(client, table_arn=ARN, table_id=TABLE_ID,
            region='us-east-1', incarnation=INCARNATION, domain=reservations.domain_for_origin(ORIGIN),
            repository_id=REPOSITORY.repository_id)
        client.partition = self.store._partition
        client.entries = [reservations.genesis_entry(ORIGIN, REPOSITORY.repository_id, INCARNATION)]
        self.client = client
        self.principal = reservations.Principal(ROLE)
        self.authority = self.new_authority()
        self.authority.reserve(self.principal, reservations.ReserveRequest(OPERATION, 1))
        self.scope = broker.Reservation(ORIGIN, REPOSITORY.repository_id, OPERATION, 1)
        self.requests = []
        self.executor = broker.FixtureEffectBroker(REPOSITORY, APPS, self.authority, transport=self)

    def new_authority(self):
        return journal.EffectJournal(self.store, repository=REPOSITORY, apps=APPS, origin=ORIGIN,
            allowed_origins=frozenset({ORIGIN}), repository_id=REPOSITORY.repository_id,
            incarnation=INCARNATION, readers=frozenset({ROLE}), reservers=frozenset({ROLE}))

    def request(self, request, credential):
        self.requests.append((request, credential))
        if request.status == 201:
            permissions = json.loads(request.body)['permissions']
            return 201, json.dumps({'token': 'fixture-transient-value',
                'repositories': [{'id': REPOSITORY.repository_id}],
                'permissions': {**permissions, 'metadata': 'read'}}).encode()
        return 204, b''

    def test_exact_writes_and_revocation_share_reservation(self):
        lease = self.executor.mint(self.scope, '1' * 32, WRITER, 'synthetic-app-jwt')
        target = broker.checkpoint.Target('repository_variable', 101, 'OPT_IN', 'set_true', before='false')
        self.executor.write(lease, '2' * 32, target)
        self.executor.revoke(lease, '3' * 32)
        self.assertEqual([req.method for req, _ in self.requests], ['POST', 'PATCH', 'DELETE'])
        self.assertEqual(self.requests[1][0].body, b'{"value":"true"}')
        self.assertEqual(self.requests[1][1], 'fixture-transient-value')
        self.assertNotIn(b'fixture-transient-value', b''.join(self.client.entries))
        restarted = self.new_authority()
        self.assertEqual(restarted.status(self.principal)['reservation']['request_id'], OPERATION)
        self.assertFalse(restarted.reserve(self.principal,
            reservations.ReserveRequest('different_12345678', 2))['reserved'])
        with self.assertRaises(broker.EffectError):
            self.executor.write(lease, '4' * 32, target)

    def test_forged_lease_and_approval_are_denied_before_egress(self):
        fake = broker.Lease(self.scope, POLICY, '1' * 32)
        with self.assertRaises(broker.EffectError):
            self.executor.revoke(fake, '2' * 32)
        self.assertEqual(self.requests, [])
        lease = self.executor.mint(self.scope, '1' * 32, POLICY, 'synthetic-app-jwt')
        with self.assertRaises(broker.EffectError):
            self.executor.write(lease, '2' * 32,
                broker.checkpoint.Target('callback', 101, 'release', 'approve', 12, 1, 13, 14))
        self.executor.write(lease, '2' * 32,
            broker.checkpoint.Target('callback', 101, 'release', 'reject', 12, 1, 13, 14))
        self.assertEqual(self.requests[-1][0].path,
                         '/repos/owner/disposable-fixture/actions/runs/12/deployment_protection_rule')
        self.assertEqual(json.loads(self.requests[-1][0].body), {'environment_name': 'release', 'state': 'rejected'})

    def test_lost_start_response_does_not_send_or_retry(self):
        original = self.authority.start

        def lose_start(effect):
            self.client.fail_after = True
            return original(effect)

        self.authority.start = lose_start
        with self.assertRaises(broker.EffectError):
            self.executor.mint(self.scope, '1' * 32, WRITER, 'synthetic-app-jwt')
        self.client.fail_after = False
        durable = self.new_authority()
        self.assertEqual(durable._effect_state()[-1], '1' * 32)
        self.assertEqual(durable._effect_state()[-2]['1' * 32][0], 'effect_started')
        repeat = broker.FixtureEffectBroker(REPOSITORY, APPS, durable, transport=self)
        for effect_id in ('1' * 32, '2' * 32):
            with self.assertRaises(broker.EffectError):
                repeat.mint(self.scope, effect_id, WRITER, 'synthetic-app-jwt')
        self.assertEqual(self.requests, [])

    def test_lost_response_after_transport_preserves_started_mutation(self):
        class LostReply:
            calls = 0

            def request(self, request, credential):
                self.calls += 1
                raise TimeoutError('provider reply lost')

        transport = LostReply()
        executor = broker.FixtureEffectBroker(REPOSITORY, APPS, self.authority, transport=transport)
        with self.assertRaises(broker.EffectError):
            executor.mint(self.scope, '1' * 32, WRITER, 'synthetic-app-jwt')
        with self.assertRaises(broker.EffectError):
            executor.mint(self.scope, '1' * 32, WRITER, 'synthetic-app-jwt')
        self.assertEqual(transport.calls, 1)
        self.assertEqual(self.new_authority()._effect_state()[-1], '1' * 32)

    def test_lost_observation_response_cannot_repeat_write_with_new_id(self):
        lease = self.executor.mint(self.scope, '1' * 32, WRITER, 'synthetic-app-jwt')
        target = broker.checkpoint.Target('repository_variable', 101, 'OPT_IN', 'set_true', before='false')
        original = self.authority.observe

        def lose_observation(effect, status):
            self.client.fail_after = True
            return original(effect, status)

        self.authority.observe = lose_observation
        with self.assertRaises(broker.EffectError):
            self.executor.write(lease, '2' * 32, target)
        self.client.fail_after = False
        self.executor._authority = self.new_authority()
        with self.assertRaises(broker.EffectError):
            self.executor.write(lease, '3' * 32, target)
        self.assertEqual([req.method for req, _ in self.requests], ['POST', 'PATCH'])

    def test_stale_reservation_and_unsent_claim(self):
        def mint_effect(scope, effect_id, app):
            req = broker._mint_request(101, app)
            digest = broker._request_digest(scope, 'token_mint', app, req, None, None)
            return broker.Effect(scope, effect_id, 'token_mint', digest, app)

        effect = mint_effect(self.scope, '1' * 32, WRITER)
        with self.assertRaises(broker.EffectError):
            self.authority.prepare(mint_effect(replace(self.scope, generation=2), '1' * 32, WRITER))
        self.authority.prepare(effect)
        with self.assertRaises(broker.EffectError):
            self.authority.start(mint_effect(self.scope, effect.effect_id, POLICY))
        self.authority.recover_unsent(effect)
        with self.assertRaises(broker.EffectError):
            self.new_authority().start(effect)
        self.assertEqual(self.new_authority()._effect_state()[-2][effect.effect_id][0], 'effect_unsent')

    def fixture_writer(self, *, wrong_repository=False, wrong_variable=False, lose_patch=False, update=True):
        variable = 'false'
        default_request = self.request

        def request(bound, credential):
            nonlocal variable
            if bound.method == 'GET':
                self.requests.append((bound, credential))
                if bound.path == '/repos/owner/disposable-fixture':
                    value = {'id': 102 if wrong_repository else 101, 'full_name': 'owner/disposable-fixture'}
                else:
                    value = {'name': 'OTHER' if wrong_variable else 'OPT_IN', 'value': variable}
                return 200, json.dumps(value).encode()
            if bound.method == 'PATCH':
                if update:
                    variable = json.loads(bound.body)['value']
                if lose_patch:
                    self.requests.append((bound, credential))
                    raise TimeoutError('fixture patch response lost')
            return default_request(bound, credential)

        self.request = request
        return opt_in.FixtureOptInWriter(self.executor, WRITER)

    def apply_fixture_writer(self, writer):
        return writer.set_enabled(self.scope, True, 'synthetic-app-jwt',
                                  mint_id='1' * 32, write_id='2' * 32, revoke_id='3' * 32)

    def test_writer_observes_before_and_after_and_records_bound_value(self):
        writer = self.fixture_writer()
        self.assertEqual(self.apply_fixture_writer(writer), opt_in.OptInObservation('false', 'true'))
        self.assertEqual([req.method for req, _ in self.requests], ['POST', 'GET', 'GET', 'PATCH', 'GET', 'GET', 'DELETE'])
        self.assertEqual(self.new_authority()._effect_state()[-2]['2' * 32][1].target.before, 'false')
        self.assertIsNotNone(self.new_authority().status(self.principal)['reservation'])

    def test_writer_wrong_repository_or_variable_cannot_patch(self):
        for options in ({'wrong_repository': True}, {'wrong_variable': True}):
            with self.subTest(options=options):
                self.setUp()
                writer = self.fixture_writer(**options)
                with self.assertRaises(broker.EffectError):
                    self.apply_fixture_writer(writer)
                self.assertNotIn('PATCH', [request.method for request, _ in self.requests])

    def test_writer_lost_patch_response_stays_held_and_blocks_retry(self):
        writer = self.fixture_writer(lose_patch=True)
        for _ in range(2):
            with self.assertRaises(broker.EffectError):
                self.apply_fixture_writer(writer)
        self.assertEqual([req.method for req, _ in self.requests], ['POST', 'GET', 'GET', 'PATCH'])
        self.assertEqual(self.new_authority()._effect_state()[-1], '2' * 32)

    def test_writer_rejects_mismatched_readback(self):
        writer = self.fixture_writer(update=False)
        with self.assertRaises(broker.EffectError):
            self.apply_fixture_writer(writer)
        self.assertIsNotNone(self.new_authority().status(self.principal)['reservation'])


if __name__ == '__main__':
    unittest.main()
