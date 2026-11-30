from dataclasses import asdict
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'assets/release-protection'))
import experimental_aws_ingress as ingress
import experimental_blob_authority as blob
import experimental_checkpoint as checkpoint
import experimental_history_authority as history
import experimental_journal_service as service
import test_experimental_journal_service as service_tests
import test_experimental_dynamodb_journal as dynamo_tests


API = 'abcdefghij'
ACCOUNT = '123456789012'
CONTROLLER = 'AROA' + 'A' * 16
AUDITOR = 'AROA' + 'B' * 16
DOMAIN = 'a' * 64


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def event(path='/v1/head', method='GET', role=CONTROLLER, body=None):
    session = 'test-session'
    return {'resource': path, 'path': path, 'httpMethod': method, 'isBase64Encoded': False,
            'pathParameters': None, 'queryStringParameters': None, 'multiValueQueryStringParameters': None,
            'body': body, 'requestContext': {'apiId': API, 'stage': 'fixture', 'accountId': ACCOUNT,
                'httpMethod': method, 'resourcePath': path, 'path': '/fixture' + path,
                'identity': {'accountId': ACCOUNT, 'caller': role + ':' + session,
                             'userArn': f'arn:aws:sts::{ACCOUNT}:assumed-role/example/{session}'}}}


class IngressTests(unittest.TestCase):
    def setUp(self):
        self.genesis = checkpoint.Record(DOMAIN, 0, 'settled', 'b' * 64)
        self.target = checkpoint.Target('callback', 101, 'release', 'approve', 7, 1, 8, 9)
        self.journal = service_tests.FakeJournal(self.genesis)
        self.authority = history.HistoryAuthority(self.journal, DOMAIN, repository_id=101)
        server = service.DenyRecoveryJournalService(
            self.authority, domain=DOMAIN, repository_id=101, readers=frozenset({CONTROLLER, AUDITOR}),
            reservers=frozenset({CONTROLLER}), allowed_environments=frozenset({'release'}),
            allowed_variables=frozenset({'RELEASE_ENABLED'}))
        self.gateway = ingress.GatewayIngress(ingress.IngressConfig(API, ACCOUNT, 'fixture',
                                                                     frozenset({CONTROLLER, AUDITOR})), server)

    def reserve(self, target=None):
        body = canonical({'expected': json.loads(blob._encode(self.genesis)),
                          'target': asdict(target or self.target)})
        return event('/v1/intents', 'POST', body=body)

    def test_exact_authenticated_routes_and_server_generated_reservation(self):
        self.assertEqual(json.loads(self.gateway.handle(event())['body'])['record']['phase'], 'settled')
        self.assertEqual(self.gateway.handle(event('/v1/history', role=AUDITOR))['statusCode'], 200)
        response = self.gateway.handle(self.reserve())
        self.assertEqual(response['statusCode'], 200)
        record = blob._decode(canonical(json.loads(response['body'])['record']).encode())
        self.assertEqual((record.phase, record.target), ('intent', self.target))
        self.assertEqual(self.authority.read(), record)

    def test_untrusted_identities_and_configured_roles_fail_before_journal(self):
        invalid = []
        e = event(role='AROA' + 'C' * 16); invalid.append(e)
        e = event(); e['requestContext']['identity']['accountId'] = '999999999999'; invalid.append(e)
        e = event(); e['requestContext']['identity']['caller'] = CONTROLLER + ':other'; invalid.append(e)
        e = event(); e['requestContext']['identity']['userArn'] = f'arn:aws:iam::{ACCOUNT}:user/admin'; invalid.append(e)
        e = event(); e['requestContext']['identity'] = None; e['headers'] = {'X-Role': CONTROLLER}; invalid.append(e)
        for item in invalid:
            with self.subTest(item=item):
                self.assertEqual(self.gateway.handle(item)['statusCode'], 403)
        self.assertEqual(self.journal.reads, 0)
        self.assertEqual(self.gateway.handle(event('/v1/intents', 'POST', role=AUDITOR,
                                                   body=self.reserve()['body']))['statusCode'], 503)
        self.assertEqual(self.journal.appends, 0)

    def test_gateway_and_route_confusion_is_denied(self):
        cases = [event('/v1/recoveries', 'POST', body='{}'), event('/v1/head', 'POST', body='{}'),
                 event('/v1/intents', 'GET'), event('/v1/head/')]
        for key, value in (('apiId', 'otherid000'), ('stage', 'other'), ('accountId', '999999999999'),
                           ('path', '/wrong/v1/head'), ('resourcePath', '/v1/intents'), ('httpMethod', 'POST')):
            e = event(); e['requestContext'][key] = value; cases.append(e)
        e = event(); e['queryStringParameters'] = {'operation': 'recover'}; cases.append(e)
        e = event(); e['isBase64Encoded'] = True; cases.append(e)
        for item in cases:
            with self.subTest(item=item):
                self.assertEqual(self.gateway.handle(item)['statusCode'], 403)
        self.assertEqual((self.journal.reads, self.journal.appends), (0, 0))

    def test_caller_cannot_supply_operation_or_impersonate_principal(self):
        req = json.loads(self.reserve()['body'])
        for field in ('operation', 'identity', 'principal', 'replacement', 'journal'):
            bad = dict(req); bad[field] = 'recover'
            self.assertEqual(self.gateway.handle(event('/v1/intents', 'POST', body=canonical(bad)))['statusCode'], 403)
        for body in ('{"expected":{},"expected":{},"target":{}}', '{}', 'x' * 8193):
            self.assertEqual(self.gateway.handle(event('/v1/intents', 'POST', body=body))['statusCode'], 403)
        self.assertEqual(self.journal.appends, 0)

    def test_ambiguous_commit_does_not_return_success_or_retry(self):
        self.journal.fail_after_append = True
        response = self.gateway.handle(self.reserve())
        self.assertEqual(response['statusCode'], 503)
        self.assertNotIn('sensitive', response['body'])
        self.assertEqual(self.journal.appends, 1)
        self.assertEqual(self.authority.read().phase, 'intent')

    def test_default_lambda_handler_is_hard_deny_even_for_forged_events(self):
        # A direct caller could manufacture an event with any IAM context. The
        # default entry point remains disabled until direct invocation exclusion
        # is independently established; event validation itself cannot prove it.
        with mock.patch.object(ingress, 'build', side_effect=AssertionError('must not build')):
            self.assertEqual(ingress.lambda_handler(self.reserve(), None)['statusCode'], 503)

    def test_event_validation_alone_cannot_prove_aws_gateway_invocation(self):
        # Counterexample: every requestContext field here was constructed by
        # the test, as a direct Lambda invoker could do. Only separately
        # enforced invocation policy can make such fields trustworthy.
        forged = event()
        self.assertEqual(self.gateway.handle(forged)['statusCode'], 200)

    def test_build_uses_pinned_dynamodb_and_never_bootstraps(self):
        client = dynamo_tests.FakeClient()
        env = {'ISSUE868_API_ID': API, 'ISSUE868_ACCOUNT_ID': ACCOUNT, 'ISSUE868_STAGE': 'fixture',
               'ISSUE868_READER_ROLE_IDS': CONTROLLER + ',' + AUDITOR, 'ISSUE868_RESERVER_ROLE_IDS': CONTROLLER,
               'ISSUE868_REGION': 'us-east-1', 'ISSUE868_TABLE_ARN': dynamo_tests.ARN,
               'ISSUE868_TABLE_ID': dynamo_tests.TABLE_ID, 'ISSUE868_INCARNATION': 'c' * 64,
               'ISSUE868_DOMAIN': DOMAIN, 'ISSUE868_REPOSITORY_ID': '101',
               'ISSUE868_ENVIRONMENTS': 'release', 'ISSUE868_VARIABLES': 'RELEASE_ENABLED'}
        gateway = ingress.build(env, client)
        client.partition = gateway._service._authority._journal._partition
        self.assertEqual(gateway.handle(event())['statusCode'], 503)
        self.assertEqual(client.write_calls, 0)
        client.entries = [history.enrollment_entry(self.genesis)]
        self.assertEqual(gateway.handle(event())['statusCode'], 200)
        self.assertEqual(gateway.handle(self.reserve())['statusCode'], 200)
        self.assertEqual(client.write_calls, 1)
        for name, bad in [('ISSUE868_ACCOUNT_ID', ''), ('ISSUE868_READER_ROLE_IDS', ''),
                          ('ISSUE868_REPOSITORY_ID', '0101')]:
            with self.subTest(name=name), self.assertRaises(ingress.IngressError):
                ingress.build({**env, name: bad}, client)


if __name__ == '__main__':
    unittest.main()
