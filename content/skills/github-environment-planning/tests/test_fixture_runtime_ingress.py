import base64
import json
import unittest
from types import SimpleNamespace

import test_shared_fixture_journal as fixture
import experimental_aws_ingress as gateway
import fixture_runtime
import fixture_runtime_ingress as ingress
import fixture_effect_broker as broker
import test_shared_fixture_settlement as settlement

API, ACCOUNT, STAGE = 'abcdefghij', '123456789012', 'fixture'


def event(path, body=None, method='POST'):
    return {'httpMethod': method, 'path': path, 'resource': path, 'body': body, 'isBase64Encoded': False,
        'headers': {}, 'multiValueHeaders': None, 'pathParameters': None, 'queryStringParameters': None,
        'multiValueQueryStringParameters': None, 'requestContext': {'apiId': API, 'accountId': ACCOUNT,
        'stage': STAGE, 'httpMethod': method, 'resourcePath': path, 'path': f'/{STAGE}{path}',
        'identity': {'accountId': ACCOUNT, 'caller': fixture.ROLE + ':session',
                     'userArn': f'arn:aws:sts::{ACCOUNT}:assumed-role/operator/session'}}}


class TestIngress(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.runtime = object.__new__(fixture_runtime.FixtureRuntime)
        self.runtime.intake = SimpleNamespace(preflight=lambda *a: self.calls.append(('preflight', a)),
            webhook=lambda *a: self.calls.append(('webhook', a)))
        self.runtime._journal = SimpleNamespace(_authorize=lambda *args: None, _readers=frozenset({fixture.ROLE}),
            _genesis=b'genesis', _shared_state=lambda: (3, (), None, None, None, {}, None))
        self.runtime.set_opt_in = lambda *a: self.calls.append(('opt', a))
        self.runtime.reject = lambda *a: self.calls.append(('reject', a))
        self.handler = ingress.RuntimeIngress(gateway.IngressConfig(API, ACCOUNT, STAGE, frozenset({fixture.ROLE})), self.runtime)

    def test_public_token_and_exact_webhook_bytes(self):
        e = event('/preflight', 'abc.def.ghi')
        self.assertEqual(self.handler.handle(e)['statusCode'], 202)
        first = self.calls[-1][1][1]
        self.handler.handle(e)
        self.assertEqual(self.calls[-1][1][1], first)
        body = b'{"x":"\xff"}'
        e = event('/webhook', base64.b64encode(body).decode())
        e['isBase64Encoded'] = True
        e['headers'] = {'X-GitHub-Delivery': 'delivery', 'X-Hub-Signature-256': 'signature', 'X-GitHub-Event': 'event'}
        e['multiValueHeaders'] = {k: [v] for k, v in e['headers'].items()}
        self.assertEqual(self.handler.handle(e)['statusCode'], 202)
        self.assertEqual(self.calls[-1][1], ('delivery', body, 'signature', 'event'))
        e['multiValueHeaders']['X-GitHub-Event'] = ['event', 'event']
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        self.assertEqual(len(self.calls), 3)

    def test_private_auth_strict_bodies_and_no_secret_response(self):
        e = event('/v1/status', method='GET')
        status = json.loads(self.handler.handle(e)['body'])
        self.assertEqual((status['held'], status['revision'], status['unresolved']), (False, 3, False))
        self.assertIsNone(status['reservation'])
        self.assertEqual(len(status['head']), 64)
        e['requestContext']['identity']['caller'] = 'AROAABCDEFGHIJKLMNOP:other'
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        body = gateway._json({'request_id': fixture.OPERATION, 'expected_revision': 3, 'enabled': True})
        e = event('/v1/opt-in', body)
        self.assertEqual(self.handler.handle(e)['statusCode'], 202)
        e['body'] = '{"enabled":true,"enabled":false}'
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        e = event('/v1/reject', gateway._json({'operation_id': fixture.OPERATION,
                            'delivery_id': '12345678-1234-1234-1234-123456789abc'}))
        self.assertEqual(self.handler.handle(e)['statusCode'], 202)

    def test_status_reports_only_active_release_reservation(self):
        case = fixture.SharedJournalTests()
        case.setUp()
        scope = case.release()
        self.runtime._journal = case.journal
        e = event('/v1/status', method='GET')
        result = self.handler.handle(e)
        self.assertEqual(result['statusCode'], 200)
        status = json.loads(result['body'])
        self.assertEqual(status['reservation'], {'operation_id': scope.operation_id,
            'generation': scope.generation, 'slot': 'release',
            'run': {'run_id': case.key.run_id, 'attempt': case.key.attempt,
                    'delivery_ids': [case.webhook.delivery_id]}})
        self.assertNotIn(case.webhook.payload_digest, result['body'])
        e['requestContext']['identity']['userArn'] = f'arn:aws:sts::{ACCOUNT}:assumed-role/operator/other'
        denied = self.handler.handle(e)
        self.assertEqual(denied['statusCode'], 503)
        self.assertNotIn(scope.operation_id, denied['body'])

    def test_status_writer_reservation_has_no_run(self):
        case = fixture.SharedJournalTests()
        case.setUp()
        scope = case.journal.reserve_writer(case.principal, fixture.reservations.ReserveRequest(fixture.OPERATION, 1))
        self.runtime._journal = case.journal
        result = json.loads(self.handler.handle(event('/v1/status', method='GET'))['body'])
        self.assertEqual(result['reservation'], {'operation_id': scope.operation_id,
                         'generation': scope.generation, 'slot': 'writer', 'run': None})

    def test_context_and_body_fail_closed(self):
        for key, value in (('apiId', 'other'), ('accountId', '000000000000'), ('path', '/fixture/other'),
                           ('resourcePath', '/other'), ('stage', 'other')):
            e = event('/preflight', 'token')
            e['requestContext'][key] = value
            self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        e = event('/preflight', 'token')
        e['queryStringParameters'] = []
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        e = event('/preflight', 'A' * 32769)
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        e = event('/webhook', 'not base64!')
        e['isBase64Encoded'] = True
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        self.assertEqual(self.calls, [])
        self.assertEqual(ingress.lambda_handler({}, None)['statusCode'], 503)

    def test_lost_intake_response_not_acknowledged(self):
        def lose(*args):
            self.calls.append(('possibly committed', args))
            raise TimeoutError('secret internal detail')
        self.runtime.intake.webhook = lose
        e = event('/webhook', '{}')
        e['headers'] = {'x-github-delivery': 'delivery', 'x-hub-signature-256': 'signature', 'x-github-event': 'event'}
        result = self.handler.handle(e)
        self.assertEqual(result['statusCode'], 503)
        self.assertNotIn('secret', result['body'])
        self.assertEqual(len(self.calls), 1)

    def test_settlement_authorization_stale_and_known(self):
        case = settlement.SettlementTests()
        case.setUp()
        scope = case.fixture()
        self.runtime._journal = case.journal
        self.runtime.intake._now = lambda: 4
        self.handler = ingress.RuntimeIngress(gateway.IngressConfig(API, ACCOUNT, STAGE,
            frozenset({fixture.ROLE, settlement.RECOVERY})), self.runtime)
        revision, head = case.head(case.journal)
        body = {'expected_revision': revision, 'expected_head': head, 'operation_id': scope.operation_id,
                'generation': scope.generation, 'kind': 'park'}
        e = event('/v1/settle', gateway._json(body))
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        e['requestContext']['identity']['caller'] = settlement.RECOVERY + ':session'
        body['expected_head'] = '0' * 64
        e['body'] = gateway._json(body)
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        body['expected_head'] = head
        e['body'] = gateway._json(body)
        self.assertEqual(self.handler.handle(e)['statusCode'], 202)
        self.assertIsNone(case.make_verified()._shared_state()[2])

    def test_unresolved_effect_cannot_settle(self):
        case = settlement.SettlementTests()
        case.setUp()
        scope = case.fixture(revoke=False)
        app = settlement.GRAPH
        revoke = broker.Effect(scope, '3' * 32, 'token_revoke', broker._request_digest(
            scope, 'token_revoke', app, broker._REVOKE, '1' * 32, None), app, '1' * 32)
        case.journal.prepare(revoke)
        case.journal.start(revoke)
        self.runtime._journal = case.journal
        self.runtime.intake._now = lambda: 4
        self.handler = ingress.RuntimeIngress(gateway.IngressConfig(API, ACCOUNT, STAGE,
            frozenset({settlement.RECOVERY})), self.runtime)
        revision, head = case.head(case.journal)
        e = event('/v1/settle', gateway._json({'expected_revision': revision, 'expected_head': head,
            'operation_id': scope.operation_id, 'generation': scope.generation, 'kind': 'park'}))
        e['requestContext']['identity']['caller'] = settlement.RECOVERY + ':session'
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        self.assertIsNotNone(case.make_verified()._shared_state()[2])
        self.assertEqual(case.make_verified()._shared_state()[-1], revoke.effect_id)

    def test_expiry_observed_before_rejection_survives_rollback(self):
        case = settlement.SettlementTests()
        case.setUp()
        scope = case.fixture()
        self.runtime._journal = case.journal
        self.runtime.intake._now = lambda: case.identity.expires
        self.handler = ingress.RuntimeIngress(gateway.IngressConfig(API, ACCOUNT, STAGE,
            frozenset({fixture.ROLE, settlement.RECOVERY})), self.runtime)
        revision, head = case.head(case.journal)
        body = {'expected_revision': revision, 'expected_head': head, 'operation_id': scope.operation_id,
                'generation': scope.generation, 'kind': 'park'}
        e = event('/v1/settle', gateway._json(body))
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        self.assertEqual(case.head(case.journal), (revision, head))
        e['requestContext']['identity']['caller'] = settlement.RECOVERY + ':session'
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        new_revision, new_head = case.head(case.journal)
        self.assertEqual(new_revision, revision + 1)
        self.assertTrue(case.make_verified()._shared_state()[4].runs[0].expired)
        self.runtime.intake._now = lambda: 1
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        body.update(expected_revision=new_revision, expected_head=new_head)
        e['body'] = gateway._json(body)
        self.assertEqual(self.handler.handle(e)['statusCode'], 503)
        self.assertIsNotNone(case.make_verified()._shared_state()[2])


if __name__ == '__main__':
    unittest.main()
