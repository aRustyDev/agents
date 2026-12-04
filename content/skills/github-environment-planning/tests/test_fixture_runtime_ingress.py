import base64
import json
import unittest
from types import SimpleNamespace

import test_shared_fixture_journal as fixture
import experimental_aws_ingress as gateway
import fixture_runtime
import fixture_runtime_ingress as ingress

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
        self.runtime._journal = SimpleNamespace(status=lambda principal: {'revision': 3, 'reservation': None})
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
        self.assertEqual(json.loads(self.handler.handle(e)['body']), {'held': False, 'revision': 3})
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


if __name__ == '__main__':
    unittest.main()
