import base64
import copy
import json
from pathlib import Path
import sys
import unittest

ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path[:0] = [str(ASSETS), str(ASSETS / 'infrastructure')]
import experimental_repository_reservation as reservation
import experimental_dynamodb_journal as dynamo
import prepare_reservation_enrollment as enrollment


class ReservationDeploymentTests(unittest.TestCase):
    def setUp(self):
        self.runtime = 'arn:aws:iam::123456789012:role/runtime'
        policy = json.loads((ASSETS / 'infrastructure/journal-foundation.json').read_text())['Resources']['JournalTable']['Properties']['ResourcePolicy']['PolicyDocument']
        policy['Statement'][0]['Condition']['ArnNotEquals']['aws:PrincipalArn'] = self.runtime
        self.args = dict(origin='https://api.github.com', table_arn='arn:aws:dynamodb:us-east-1:123456789012:table/fixture',
                         table_id='aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee', region='us-east-1', incarnation='a' * 64,
                         repository_id=123, runtime_role=self.runtime,
                         initializer_role='arn:aws:iam::123456789012:role/initializer', installed_policy=policy)

    def test_exact_pinned_conditional_genesis(self):
        original = copy.deepcopy(self.args['installed_policy'])
        _, transaction, identity, _ = enrollment.prepare(**self.args)
        head, entry = [x['Put'] for x in transaction['TransactItems']]
        journal = dynamo.DynamoJournal(None, table_arn=self.args['table_arn'], table_id=self.args['table_id'],
            region=self.args['region'], incarnation=self.args['incarnation'],
            domain=reservation.domain_for_origin(self.args['origin']), repository_id=123)
        self.assertEqual(head['Item']['pk']['S'], journal._partition)
        self.assertEqual(entry['Item']['pk'], head['Item']['pk'])
        self.assertEqual(base64.b64decode(entry['Item']['data']['B']), reservation.genesis_entry(self.args['origin'], 123, self.args['incarnation']))
        self.assertTrue(all(x['ConditionExpression'] == 'attribute_not_exists(#pk) AND attribute_not_exists(#sk)' for x in (head, entry)))
        self.assertEqual(identity['Statement'][0]['Condition']['ForAllValues:StringEquals']['dynamodb:LeadingKeys'], [journal._partition])
        self.assertEqual(self.args['installed_policy'], original)

    def test_invalid_baseline_and_origin_denied(self):
        self.args['installed_policy']['Statement'].pop()
        with self.assertRaises(ValueError): enrollment.prepare(**self.args)
        self.args['origin'] = 'http://api.github.com'
        with self.assertRaises(Exception): enrollment.prepare(**self.args)

    def test_runbook_redeploys_stage_for_activation_and_disable(self):
        doc = (ASSETS / 'infrastructure/REPOSITORY-RESERVATION-FIXTURE.md').read_text()
        self.assertIn('aws apigateway create-deployment', doc)
        self.assertIn('--stage-name fixture', doc)
        self.assertIn('To disable the fixture', doc)
        self.assertIn('after every change to `EnableFixture`', doc)
        self.assertIn('reserved concurrency is zero', doc)

    def test_template_defaults_denied_and_two_iam_routes(self):
        t = json.loads((ASSETS / 'infrastructure/reservation-runtime.json').read_text())
        self.assertEqual(t['Parameters']['EnableFixture']['Default'], 'false')
        resources = t['Resources']
        self.assertEqual(resources['Function']['Properties']['ReservedConcurrentExecutions']['Fn::If'][-1], 0)
        self.assertTrue(resources['Api']['Properties']['DisableExecuteApiEndpoint']['Fn::If'][-1])
        methods = [r for r in resources.values() if r['Type'] == 'AWS::ApiGateway::Method']
        self.assertEqual({x['Properties']['HttpMethod'] for x in methods}, {'GET', 'POST'})
        self.assertTrue(all(x['Properties']['AuthorizationType'] == 'AWS_IAM' for x in methods))
        permissions = [r['Properties']['SourceArn']['Fn::Sub'] for r in resources.values() if r['Type'] == 'AWS::Lambda::Permission']
        self.assertEqual(len(permissions), 2)
        self.assertTrue(all('/fixture/' in x and '*' not in x for x in permissions))

if __name__ == '__main__': unittest.main()
