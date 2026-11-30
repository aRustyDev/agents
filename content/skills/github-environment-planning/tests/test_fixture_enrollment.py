import base64
import copy
import importlib.util
import json
from pathlib import Path
import sys
import unittest


ASSETS = Path(__file__).resolve().parents[1] / 'assets/release-protection'
sys.path.insert(0, str(ASSETS))
spec = importlib.util.spec_from_file_location('fixture_enrollment', ASSETS / 'infrastructure/prepare_fixture_enrollment.py')
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
import experimental_history_authority as history


class FixtureEnrollmentTests(unittest.TestCase):
    def setUp(self):
        self.account = '123456789012'
        self.runtime = f'arn:aws:iam::{self.account}:role/runtime-fixture'
        self.initializer = f'arn:aws:iam::{self.account}:role/initializer-fixture'
        template = json.loads((ASSETS / 'infrastructure/journal-foundation.json').read_text())
        self.policy = template['Resources']['JournalTable']['Properties']['ResourcePolicy']['PolicyDocument']
        statement = self.policy['Statement'][0]
        statement['Condition']['ArnNotEquals']['aws:PrincipalArn'] = self.runtime
        self.args = {'table_arn': f'arn:aws:dynamodb:us-east-1:{self.account}:table/fixture-table',
                     'table_id': 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee', 'region': 'us-east-1',
                     'incarnation': 'a' * 64, 'domain': 'b' * 64, 'repository_id': 123,
                     'snapshot_digest': 'c' * 64, 'runtime_role': self.runtime,
                     'initializer_role': self.initializer, 'installed_policy': self.policy}

    def test_only_conditional_genesis_is_prepared(self):
        original = copy.deepcopy(self.policy)
        temporary, request, identity, probe = fixture.prepare(**self.args)
        self.assertEqual(self.policy, original)
        self.assertEqual(temporary['Statement'][1], original['Statement'][1])
        self.assertEqual(temporary['Statement'][0]['Condition']['ArnNotEquals']['aws:PrincipalArn'],
                         [self.runtime, self.initializer])
        puts = [x['Put'] for x in request['TransactItems']]
        self.assertEqual(len(puts), 2)
        self.assertTrue(all(p['ConditionExpression'] == 'attribute_not_exists(#pk) AND attribute_not_exists(#sk)'
                            for p in puts))
        self.assertEqual(puts[0]['Item']['revision'], {'N': '1'})
        self.assertEqual(puts[0]['Item']['pk'], puts[1]['Item']['pk'])
        entry = base64.b64decode(puts[1]['Item']['data']['B'], validate=True)
        record, recovery = history._decode(entry, 0, '0' * 64)
        self.assertEqual((record.phase, record.domain, record.digest, recovery),
                         ('settled', self.args['domain'], self.args['snapshot_digest'], None))
        stmt = identity['Statement'][0]
        self.assertEqual(stmt['Action'], 'dynamodb:PutItem')
        self.assertEqual(stmt['Resource'], self.args['table_arn'])
        self.assertEqual(stmt['Condition']['ForAllValues:StringEquals']['dynamodb:LeadingKeys'],
                         [puts[0]['Item']['pk']['S']])
        self.assertEqual(stmt['Condition']['Null']['dynamodb:LeadingKeys'], 'false')
        impossible = probe['TransactItems'][0]['Put']
        self.assertEqual(impossible['Item']['pk'], puts[0]['Item']['pk'])
        self.assertEqual(impossible['ConditionExpression'],
                         'attribute_exists(#pk) AND attribute_not_exists(#pk)')

    def test_changed_policy_or_mismatched_fixture_identity_fails_closed(self):
        for mutate in ('runtime', 'same_role', 'region', 'digest', 'extra_statement', 'remove_bulk', 'broaden'):
            args = copy.deepcopy(self.args)
            if mutate == 'runtime': args['runtime_role'] = f'arn:aws:iam::{self.account}:role/wrong'
            elif mutate == 'same_role': args['initializer_role'] = self.runtime
            elif mutate == 'region': args['region'] = 'us-west-2'
            elif mutate == 'digest': args['snapshot_digest'] = 'not-a-digest'
            elif mutate == 'extra_statement': args['installed_policy']['Statement'].append({'Sid': 'unexpected'})
            elif mutate == 'remove_bulk': args['installed_policy']['Statement'].pop()
            else: args['installed_policy']['Statement'][0]['Action'].remove('dynamodb:DeleteItem')
            with self.subTest(mutation=mutate), self.assertRaises(ValueError):
                fixture.prepare(**args)

    def test_prerequisites_default_to_no_invocation_or_initializer_permissions(self):
        obj = json.loads((ASSETS / 'infrastructure/journal-fixture-prerequisites.json').read_text())
        self.assertEqual(obj['Parameters']['EnableRoutes']['Default'], 'disabled')
        self.assertNotIn('Policies', obj['Resources']['InitializerRole']['Properties'])
        for role in ('ActionRole', 'RecoveryRole'):
            conditional = obj['Resources'][role]['Properties']['Policies']['Fn::If']
            self.assertEqual(conditional[0], 'RoutesEnabled')
            self.assertEqual(conditional[2], {'Ref': 'AWS::NoValue'})
        action = obj['Resources']['ActionRole']['Properties']['Policies']['Fn::If'][1][0]
        recovery = obj['Resources']['RecoveryRole']['Properties']['Policies']['Fn::If'][1][0]
        action_routes = action['PolicyDocument']['Statement'][0]['Resource']
        recovery_routes = recovery['PolicyDocument']['Statement'][0]['Resource']
        self.assertTrue(any('POST/v1/intents' in x['Fn::Sub'] for x in action_routes))
        self.assertFalse(any('POST' in x['Fn::Sub'] for x in recovery_routes))
        self.assertTrue(obj['Resources']['ArtifactBucket']['Properties']['VersioningConfiguration']['Status'] == 'Enabled')


if __name__ == '__main__':
    unittest.main()
